#!/usr/bin/env python3
"""
Stage 10 — Script 03: Candidate Adaptive Filter Design (4 Retention Tiers) & Multi-Criteria Ranking
===================================================================================================
Covers Tasks 7 & 8.
Strictly evaluates ONLY real observed outcomes from the 11 Machine B backtests (ZERO synthetic trades).
Explicitly distinguishes:
  - REAL_MT5_BACKTEST benchmarks (actual end-to-end MT5 execution from the 11 builds)
  - HISTORICAL_SUBSET evaluations on observed trades (NOT a real MT5 backtest — concurrency can shift!)
  - Explicit Unobserved Passing Signal breakdown (Rollover / Concurrency-Bypassed / Filter-Space Unobserved)
  - R36 single-setup modeled gross path risk (NOT a full account-level margin simulation!)

Outputs written to FAM_Stage10_Advanced_Adaptive_Filter_Discovery/results/:
  - 03_stage10_all_candidates_multicriteria_table.csv
  - 03_stage10_pareto_by_tier.csv
  - 03_stage10_candidate_definitions.json
"""

import csv
import gzip
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "results"
CACHE_PATH = Path("/tmp/stage10_master_cache.json.gz")

R0_WINS_DENOM = 1914  # Realized ProfitWins in New Machine B S7_R0_CONTROL


def write_csv(path: Path, rows: List[dict], fieldnames: Optional[List[str]] = None) -> None:
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            clean = {}
            for k in fieldnames:
                v = r.get(k, "")
                if v is None:
                    clean[k] = ""
                elif isinstance(v, float):
                    clean[k] = "" if not math.isfinite(v) else f"{v:.8g}"
                else:
                    clean[k] = v
            w.writerow(clean)


def wilson_ci(k: int, n: int, z: float = 1.95996398454) -> Tuple[Optional[float], Optional[float]]:
    if n <= 0:
        return None, None
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)
    return max(0.0, 100.0 * (center - half)), min(100.0, 100.0 * (center + half))


def quantile_sorted(xs: List[float], q: float) -> Optional[float]:
    if not xs:
        return None
    idx = q * (len(xs) - 1)
    lo = int(math.floor(idx))
    hi = min(len(xs) - 1, lo + 1)
    return xs[lo] + (idx - lo) * (xs[hi] - xs[lo])


def realized_balance_dd(comp_trades: List[dict]) -> Tuple[float, float]:
    ordered = sorted(comp_trades, key=lambda r: (r["SignalTime"], r["SignalID"]))
    bal = 100000.0
    peak = bal
    max_dd = 0.0
    max_dd_pct = 0.0
    for r in ordered:
        bal += r["FinalProfit"]
        if bal > peak:
            peak = bal
        dd = peak - bal
        if dd > max_dd:
            max_dd = dd
            max_dd_pct = 100.0 * dd / peak
    return max_dd, max_dd_pct


# ==============================================================================
# ATOMIC ZERO-LOOKAHEAD PRE-ENTRY BUILDING BLOCKS (ALL MQL5-IMPLEMENTABLE!)
# ==============================================================================
def valid_core(f: dict) -> bool:
    return bool(f["RSI_M5_Valid"] and f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_DBps_Valid"])


def valid_s7(f: dict) -> bool:
    return bool(valid_core(f) and f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_H4_Valid"] and f["S7_Gann_HTF4_Valid"])


def is_orig_band(f: dict) -> bool:
    return bool(f["RSI_M5_Valid"] and f["RSI_M5_Slope5"] <= -1.3185)


def is_relax_band(f: dict, t_soft: float = -0.80) -> bool:
    return bool(f["RSI_M5_Valid"] and (-1.3185 < f["RSI_M5_Slope5"] <= t_soft))


def hc1_core(f: dict) -> bool:
    return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and (f["S4_M15_DIAligned"] >= 0.0 or f["S4_M30_ADXSlope5"] <= 0.50))


def exh_ema(f: dict, ema_lim: int = 20, adx_lim: float = 38.0) -> bool:
    return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S7_EMAs_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= adx_lim and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_EMAs_Ag24"] <= ema_lim)


def hb_core(f: dict) -> bool:
    if not (f["S4_M15_Valid"] and f["S4_M30_Valid"]):
        return False
    m15 = f["S4_M15_ADX_AgainstOnly"]
    m30 = f["S4_M30_ADXSlope5"]
    with_m15 = f["S4_M15_DIAligned"] >= 0.0
    return bool((m15 <= 38.0 and m30 <= 0.50) or with_m15 or (m15 <= 20.0 and m30 <= 1.20))


def mild_slp_20(f: dict) -> bool:
    return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 20.0 and f["S4_M30_ADXSlope5"] <= 1.20)


def mild_slp_30_ema(f: dict, ema_lim: int = 20) -> bool:
    return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S7_EMAs_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S4_M30_ADXSlope5"] <= 1.20 and f["S7_EMAs_Ag24"] <= ema_lim)


def hhr2_core(f: dict) -> bool:
    if not (f["S4_M15_Valid"] and f["S4_M30_Valid"]):
        return False
    m15 = f["S4_M15_ADX_AgainstOnly"]
    m30 = f["S4_M30_ADXSlope5"]
    return bool(m15 <= 40.0 and not (m15 > 30.0 and m30 > 0.50))


# Steamroller Vetoes (strictly pre-entry)
def veto_steam_p(f: dict) -> bool:
    """Original HC6_STEAM veto."""
    return bool(f["S7_EMAs_Valid"] and f["S7_H4_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 23 and f["S7_H4_ADX_AgainstOnly"] >= 20.0 and f["S7_HTF_PriceAgEMA200"] >= 3)


def veto_fullstack(f: dict) -> bool:
    """Generalized Full-Stack Steamroller Veto: kills 4/4 >=$10k R36 paths & 13/37 stops!"""
    return bool(f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_Gann_HTF4_Valid"] and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0)


def veto_heavy_e23_e200_3(f: dict) -> bool:
    """Heavy-Stack Veto: kills BOTH Freed-Slot stops (1861, 3444) + 3/4 >=$10k (and 4/4 with FullStack)!"""
    return bool(f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 23 and f["S7_HTF_PriceAgEMA200"] >= 3)


def veto_heavy_e22_e200_3(f: dict) -> bool:
    """Broad Heavy-Stack Veto: kills 4/4 >=$10k + 14/18 >=$900 + 23/37 stops + 2/2 Freed-Slot stops!"""
    return bool(f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] >= 3)


def veto_heavy_e23_e200_3_or_fs(f: dict) -> bool:
    return veto_heavy_e23_e200_3(f) or veto_fullstack(f)


def veto_fs_or_steamp(f: dict) -> bool:
    return veto_fullstack(f) or veto_steam_p(f)


def dbps_le(f: dict, lim: float) -> bool:
    return bool(f["S4_DBps_Valid"] and f["S4_PreEntry_D_bps"] <= lim)


def build_candidate_catalog() -> List[dict]:
    """
    Pre-specified catalog of 32 interpretable, low-complexity adaptive candidates across 4 Target Retention Tiers:
      - Tier 1 (~70% R0 wins: ~1,280–1,430 wins)
      - Tier 2 (~80% R0 wins: ~1,480–1,620 wins)
      - Tier 3 (~90% R0 wins: ~1,650–1,820 wins)
      - Tier 4 (>100% R0 wins: >1,914 wins)
    Plus 6 Stage 7 baseline rules evaluated on the exact same observed-subset scope for apples-to-apples comparison.
    """
    cat: List[dict] = []

    def add(cid: str, tier: str, family: str, desc: str, fn: Callable[[dict], bool], num_params: int) -> None:
        cat.append({
            "CandidateID": cid,
            "TargetTier": tier,
            "Family": family,
            "NumParams": num_params,
            "Description": desc,
            "Fn": fn,
        })

    # --- REFERENCE STAGE 7 BASELINES (evaluated on exact same observed-subset pool for comparison) ---
    add("REF_R0_CONTROL", "REF_BASELINE", "Stage7_Ref", "Original R0: RSI_M5_Slope5 <= -1.3185", lambda f: f["S7_WouldPass_R0"] == 1, 1)
    add("REF_HC4", "REF_BASELINE", "Stage7_Ref", "Stage7 HC4: OrigBand & D<=22 & (HC1_core | ExhEMA20)", lambda f: f["S7_WouldPass_HC4"] == 1, 4)
    add("REF_HC6_STEAM", "REF_BASELINE", "Stage7_Ref", "Stage7 HC6_STEAM: HC4 & NOT SteamP", lambda f: f["S7_WouldPass_HC6_STEAM"] == 1, 5)
    add("REF_HB5", "REF_BASELINE", "Stage7_Ref", "Stage7 HB5: OrigBand & D<=26 & HB_core", lambda f: f["S7_WouldPass_HB5"] == 1, 4)
    add("REF_HHR2", "REF_BASELINE", "Stage7_Ref", "Stage7 HHR2: OrigBand & D<=26 & M15<=40 & NOT(M15>30 & M30>0.5)", lambda f: f["S7_WouldPass_HHR2"] == 1, 4)
    add("REF_HB5_T01_SOFT", "REF_BASELINE", "Stage7_Ref", "Stage7 HB5_T01_SOFT: RSI<=-0.80 & D<=26 & HB_core", lambda f: f["S7_WouldPass_HB5_T01_SOFT"] == 1, 4)

    # ==========================================================================
    # TIER 1: ~70% R0 WINS (~1,280 – 1,440 wins) — Ultra-Clean Low-Stop Cores
    # ==========================================================================
    add("T70_A1_HC4P_Orig", "T1_70pct", "HC4Plus_Orig",
        "OrigBand & D<=26 & (HC1_core | ExhEMA20 | MildSlp20)",
        lambda f: valid_s7(f) and is_orig_band(f) and dbps_le(f, 26.0) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_20(f)), 4)

    add("T70_A2_HC4P_M30EMA20", "T1_70pct", "HC4Plus_Orig",
        "OrigBand & D<=26 & (HC1_core | ExhEMA20 | MildSlp30_EMA20)",
        lambda f: valid_s7(f) and is_orig_band(f) and dbps_le(f, 26.0) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)), 4)

    add("T70_A3_HC4P_M30_NoFS", "T1_70pct", "HC4Plus_Steam",
        "T70_A2 & NOT FullStack(EMA24>=22 & E200==4 & Gann4==0)",
        lambda f: valid_s7(f) and is_orig_band(f) and dbps_le(f, 26.0) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_fullstack(f)), 5)

    add("T70_A4_HC6_Plus_CleanSoft_Gann2", "T1_70pct", "TwoBand_UltraSafe",
        "(OrigBand: HC4P & NOT SteamP & NOT FS) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=2)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_20(f)) and (not veto_fs_or_steamp(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 2)
        ), 5)

    add("T70_A5_HC4P_NoE23E3_Plus_SoftGann2", "T1_70pct", "TwoBand_UltraSafe",
        "(OrigBand: HC4P_M30 & NOT(EMA24>=23 & E200>=3)) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=2)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_heavy_e23_e200_3_or_fs(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 2)
        ), 5)

    add("T70_A6_HC4P_NoE22E3_Plus_SoftGann1", "T1_70pct", "TwoBand_UltraSafe",
        "(OrigBand: HC4P_M30 & NOT(EMA24>=22 & E200>=3)) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_heavy_e22_e200_3(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 5)

    add("T70_A7_HB5_NoFS_OrigOnly", "T1_70pct", "HB5_Steam",
        "OrigBand & HB5 & NOT FullStack(EMA24>=22 & E200==4 & Gann4==0)",
        lambda f: valid_s7(f) and is_orig_band(f) and dbps_le(f, 26.0) and hb_core(f) and (not veto_fullstack(f)), 5)

    # ==========================================================================
    # TIER 2: ~80% R0 WINS (~1,470 – 1,640 wins) — High-Efficiency Adaptive Hybrids
    # ==========================================================================
    add("T80_B1_HC4P_Plus_SoftEMA20_Gann2", "T2_80pct", "TwoBand_HC4P_Gann",
        "(OrigBand: HC4P) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=2)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_20(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 2)
        ), 5)

    add("T80_B2_HC4PM30_Plus_SoftEMA20_Gann2", "T2_80pct", "TwoBand_HC4P_Gann",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=2)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 2)
        ), 5)

    add("T80_B3_HC4PM30_NoFS_Plus_SoftEMA20_Gann1", "T2_80pct", "TwoBand_SteamGuard",
        "(OrigBand: HC4P_M30 & NOT FS) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_fullstack(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 6)

    add("T80_B4_HC4P_NoE23E3_Plus_SoftEMA21_Gann1", "T2_80pct", "TwoBand_FreedSafe",
        "(OrigBand: HC4P_M30 & NOT(EMA24>=23 & E200>=3 | FS)) OR (RelaxBand: HB5 & EMA24<=21 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_heavy_e23_e200_3_or_fs(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 6)

    add("T80_B5_HC4P_Plus_SoftRSI100_EMA20_Gann1", "T2_80pct", "TwoBand_RSITight",
        "(OrigBand: HC4P_M30) OR (RelaxBand RSI<=-1.00: HB5 & EMA24<=20 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -1.00) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 6)

    add("T80_B6_HC4PM30_NoFS_Plus_SoftEMA20_M5E200", "T2_80pct", "TwoBand_EMA200",
        "(OrigBand: HC4P_M30 & NOT FS) OR (RelaxBand: HB5 & EMA24<=20 & M5_AgEMA200<=3.0)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_fullstack(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 3.0)
        ), 6)

    add("T80_B7_Unified_HB5_NoE22E3_BothBands", "T2_80pct", "Unified_SingleRule",
        "Unified Single Rule: RSI<=-0.80 & D<=26 & HB_core & NOT(EMA24>=22 & E200>=3)",
        lambda f: valid_s7(f) and f["RSI_M5_Slope5"] <= -0.80 and dbps_le(f, 26.0) and hb_core(f) and (not veto_heavy_e22_e200_3(f)), 5)

    add("T80_B8_Unified_HC4PM30_NoE22E3_BothBands", "T2_80pct", "Unified_SingleRule",
        "Unified Single Rule: RSI<=-0.80 & D<=26 & (HC1 | ExhEMA20 | MildSlp30_EMA20) & NOT(EMA24>=22 & E200>=3)",
        lambda f: valid_s7(f) and f["RSI_M5_Slope5"] <= -0.80 and dbps_le(f, 26.0) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_heavy_e22_e200_3(f)), 5)

    add("T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1", "T2_80pct", "TwoBand_FreedSafe",
        "(OrigBand: HC4P_M30 & NOT SteamP) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=1) [0/2 FreedSlot stops!]",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_steam_p(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 6)

    # ==========================================================================
    # TIER 3: ~90% R0 WINS (~1,650 – 1,850 wins) — High-Retention Low-Risk Hybrids
    # ==========================================================================
    add("T90_C1_HC4P_Plus_SoftEMA20_Gann1", "T3_90pct", "TwoBand_HC4P_Gann",
        "(OrigBand: HC4P) OR (RelaxBand: HB5 & EMA24<=20 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_20(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 5)

    add("T90_C2_HC4PM30_Plus_SoftEMA21_Gann1", "T3_90pct", "TwoBand_HC4P_Gann",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & EMA24<=21 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 5)

    add("T90_C3_HC4PM30_Plus_SoftEMA20_M5E200_3p0", "T3_90pct", "TwoBand_EMA200",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & EMA24<=20 & M5_AgEMA200<=3.0)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 3.0)
        ), 5)

    add("T90_C4_HC4P_Plus_SoftEMA21", "T3_90pct", "TwoBand_HC4P_EMA",
        "(OrigBand: HC4P) OR (RelaxBand: HB5 & EMA24<=21)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_20(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 21)
        ), 4)

    add("T90_C5_HC4PM30_Plus_SoftEMA21", "T3_90pct", "TwoBand_HC4P_EMA",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & EMA24<=21)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 21)
        ), 4)

    add("T90_C6_HC4PM30_Plus_SoftGann1", "T3_90pct", "TwoBand_HC4P_Gann",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 4)

    add("T90_C7_Unified_HB5_NoFS_BothBands", "T3_90pct", "Unified_SingleRule",
        "Unified Single Rule: RSI<=-0.80 & D<=26 & HB_core & NOT FullStack(EMA24>=22 & E200==4 & Gann4==0)",
        lambda f: valid_s7(f) and f["RSI_M5_Slope5"] <= -0.80 and dbps_le(f, 26.0) and hb_core(f) and (not veto_fullstack(f)), 5)

    add("T90_C8_Unified_HB5_NoE23E3_FS_BothBands", "T3_90pct", "Unified_SingleRule",
        "Unified Single Rule: RSI<=-0.80 & D<=26 & HB_core & NOT(EMA24>=23 & E200>=3) & NOT FullStack",
        lambda f: valid_s7(f) and f["RSI_M5_Slope5"] <= -0.80 and dbps_le(f, 26.0) and hb_core(f) and (not veto_heavy_e23_e200_3_or_fs(f)), 5)

    add("T90_C9_HC4PM30_NoFS_Plus_SoftNotFS_GannOrEMA", "T3_90pct", "TwoBand_SteamGuard",
        "(OrigBand: HC4P_M30 & NOT FS) OR (RelaxBand: HB5 & (EMA24<=21 | Gann4>=1) & NOT FS)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_fullstack(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (f["S7_EMAs_Ag24"] <= 21 or f["S7_Gann_HTF4_Aligned"] >= 1) and (not veto_fullstack(f)))
        ), 6)

    add("T90_C10_HC4PM30_NoSteamP_Plus_SoftNotFS", "T3_90pct", "TwoBand_FreedSafe",
        "(OrigBand: HC4P_M30 & NOT SteamP) OR (RelaxBand: HB5 & NOT FullStack) [0/2 FreedSlot stops!]",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)) and (not veto_steam_p(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (not veto_fullstack(f)))
        ), 6)

    # ==========================================================================
    # TIER 4: >100% R0 WINS (>1,914 wins!) — Net Signal Expansion Above R0!
    # ==========================================================================
    add("T100_D1_HC4PM30_Plus_Soft_EMA21_OR_Gann1", "T4_GT100pct", "TwoBand_Expansion",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & (EMA24<=21 | Gann4>=1))",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (f["S7_EMAs_Ag24"] <= 21 or f["S7_Gann_HTF4_Aligned"] >= 1))
        ), 5)

    add("T100_D2_HC4PM30_Plus_Soft_NotFullStack", "T4_GT100pct", "TwoBand_Expansion",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & NOT FullStack(EMA24>=22 & E200==4 & Gann4==0))",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (not veto_fullstack(f)))
        ), 5)

    add("T100_D3_HC4PM30_Plus_Soft_NotFS_NotM5E200", "T4_GT100pct", "TwoBand_Expansion",
        "(OrigBand: HC4P_M30) OR (RelaxBand: HB5 & NOT FullStack & NOT(EMA24>=22 & M5_AgEMA200>4.0))",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (not veto_fullstack(f)) and not (f["S7_EMAs_Ag24"] >= 22 and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] > 4.0))
        ), 6)

    add("T100_D4_HC4PM30_M15_38_Gann1_Plus_Soft_EMA21_OR_Gann1", "T4_GT100pct", "TwoBand_Expansion",
        "(OrigBand: HC4P_M30 | (M15<=38 & M30<=0.5 & Gann4>=1)) OR (RelaxBand: HB5 & (EMA24<=21 | Gann4>=1))",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20) or (f["S4_M15_ADX_AgainstOnly"] <= 38.0 and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_Gann_HTF4_Aligned"] >= 1)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (f["S7_EMAs_Ag24"] <= 21 or f["S7_Gann_HTF4_Aligned"] >= 1))
        ), 6)

    add("T100_D5_HB5_No6971_Plus_Soft_NotFullStack", "T4_GT100pct", "TwoBand_Expansion",
        "(OrigBand: HB5 & NOT(M15>30 & EMA24>=22 & Gann4==0)) OR (RelaxBand: HB5 & NOT FullStack)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and hb_core(f) and (
            (is_orig_band(f) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and f["S7_EMAs_Ag24"] >= 22 and f["S7_Gann_HTF4_Aligned"] == 0))
            or (is_relax_band(f, -0.80) and (not veto_fullstack(f)))
        ), 5)

    add("T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30", "T4_GT100pct", "TwoBand_Expansion",
        "(OrigBand: (HB5 | MildSlp30_EMA20) & NOT(M15>30 & FullStack)) OR (RelaxBand: HB5 & NOT FullStack)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hb_core(f) or mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and veto_fullstack(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and (not veto_fullstack(f)))
        ), 5)

    add("T100_D7_HHR2_NoFS_Plus_Soft_EMA21_Gann1", "T4_GT100pct", "TwoBand_HHR2_Hybrid",
        "(OrigBand: HHR2 & NOT FullStack & NOT(M30>1.2 & EMA24>20)) OR (RelaxBand: HB5 & EMA24<=21 & Gann4>=1)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and hhr2_core(f) and (not veto_fullstack(f)) and not (f["S4_M30_ADXSlope5"] > 1.20 and f["S7_EMAs_Ag24"] > 20))
            or (is_relax_band(f, -0.80) and hb_core(f) and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] >= 1)
        ), 6)

    add("T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22", "T4_GT100pct", "Unified_Expansion",
        "RSI<=-0.80 & D<=26 & (HB_core | (OrigBand & MildSlp30_EMA20)) & NOT(RelaxBand & FullStack) & NOT(OrigBand & M15>30 & FullStack)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hb_core(f) or mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and veto_fullstack(f)))
            or (is_relax_band(f, -0.80) and hb_core(f) and not (f["S7_EMAs_Ag24"] >= 22 and (f["S7_Gann_HTF4_Aligned"] == 0 or (f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] > 5.0))))
        ), 6)

    add("T100_D9_HB5_NoE23E3_FS_Plus_SoftNotFS_Plus_M30", "T4_GT100pct", "TwoBand_FreedSafe_Exp",
        "(OrigBand: (HC4P_M30 | (M15<=38 & M30<=0.5 & Gann4>=1)) & NOT(E24>=23 & E200>=3 & H4Ag>=15)) OR (RelaxBand: HB5 & (EMA24<=21 | Gann4>=1) & NOT FS)",
        lambda f: valid_s7(f) and dbps_le(f, 26.0) and (
            (is_orig_band(f) and (hc1_core(f) or exh_ema(f, 20) or mild_slp_30_ema(f, 20) or (f["S4_M15_ADX_AgainstOnly"] <= 38.0 and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_Gann_HTF4_Aligned"] >= 1)) and not (f["S7_EMAs_Ag24"] >= 23 and f["S7_HTF_PriceAgEMA200"] >= 3 and f["S7_H4_ADX_AgainstOnly"] >= 15.0))
            or (is_relax_band(f, -0.80) and hb_core(f) and (f["S7_EMAs_Ag24"] <= 21 or f["S7_Gann_HTF4_Aligned"] >= 1) and (not veto_fullstack(f)))
        ), 6)

    return cat


def evaluate_candidate(
    spec: dict,
    features: Dict[int, dict],
    observed: Dict[int, dict],
    all_rollover_sids: set,
) -> dict:
    fn = spec["Fn"]
    # 1. Evaluate over ALL 7,637 raw signals to audit Unobserved Passing Signals honestly!
    raw_pass_sids = [sid for sid in range(1, 7638) if fn(features[sid])]
    obs_pass = [observed[sid] for sid in raw_pass_sids if sid in observed]
    unobs_sids = [sid for sid in raw_pass_sids if sid not in observed]

    unobs_rollover = sum(1 for sid in unobs_sids if sid in all_rollover_sids)
    unobs_r0_bypass = sum(
        1 for sid in unobs_sids
        if sid not in all_rollover_sids and (
            features[sid]["R0_GateDecision"] == "BYPASSED" or features[sid]["SOFT_GateDecision"] == "BYPASSED"
        )
    )
    unobs_filterspace = len(unobs_sids) - unobs_rollover - unobs_r0_bypass

    # 2. Separate primary observed core (R0 ∪ SOFT_relaxed) vs Original-Band Freed Slots (8 signals)
    comp_all = [r for r in obs_pass if r["Complete"] == 1]
    comp_no_orig_fs = [r for r in comp_all if r["Cohort"] != "FREED_SLOT_FROM_R0_BYPASS"]
    freed_obs = [r for r in comp_all if r["R0_Bypassed"] == 1]
    freed_stops = sum(r["Stop"] for r in freed_obs)

    # Compute full metrics on comp_no_orig_fs (exact clean two-band union without mixing concurrency-only freed slots)
    # AND also report full observed (incl. observed freed slots)
    n = len(comp_no_orig_fs)
    wins = sum(r["Win"] for r in comp_no_orig_fs)
    stops = sum(r["Stop"] for r in comp_no_orig_fs)
    s4 = sum(r["S4"] for r in comp_no_orig_fs)
    s5 = sum(r["S5"] for r in comp_no_orig_fs)
    stp_s4 = sum(1 for r in comp_no_orig_fs if r["S4"] == 1 and r["Stop"] == 1)
    gp = sum(max(0.0, r["FinalProfit"]) for r in comp_no_orig_fs)
    gl = sum(max(0.0, -r["FinalProfit"]) for r in comp_no_orig_fs)
    net = sum(r["FinalProfit"] for r in comp_no_orig_fs)
    pf = (gp / gl) if gl > 0 else None
    bal_dd, bal_dd_pct = realized_balance_dd(comp_no_orig_fs)
    ci_lo, ci_hi = wilson_ci(stops, n)

    maeds = sorted(r["MAED_SetupD"] for r in comp_no_orig_fs if r["MAED_SetupD"] is not None)
    mfeds = sorted(r["MFED_SetupD"] for r in comp_no_orig_fs if r["MFED_SetupD"] is not None)
    r36_ge900 = sum(r["R36_GE900"] for r in comp_no_orig_fs if r["Stop"] == 1)
    r36_ge3000 = sum(r["R36_GE3000"] for r in comp_no_orig_fs if r["Stop"] == 1)
    r36_ge10k = sum(r["R36_GE10000"] for r in comp_no_orig_fs if r["Stop"] == 1)
    r36_eot = sum(r["R36_EOT"] for r in comp_no_orig_fs if r["Stop"] == 1)
    worst_r36 = max((r["R36_MinGrossLoss"] for r in comp_no_orig_fs if r["Stop"] == 1), default=0.0)
    sum_r36_loss = sum(r["R36_MinGrossLoss"] for r in comp_no_orig_fs if r["Stop"] == 1)

    # Full observed incl. the 8 original-band freed slots (for stress view!)
    stops_incl_fs = sum(r["Stop"] for r in comp_all)
    net_incl_fs = sum(r["FinalProfit"] for r in comp_all)
    wins_incl_fs = sum(r["Win"] for r in comp_all)

    # Band decomposition
    wins_orig = sum(r["Win"] for r in comp_no_orig_fs if r["Band_Original"] == 1)
    stops_orig = sum(r["Stop"] for r in comp_no_orig_fs if r["Band_Original"] == 1)
    wins_relax = sum(r["Win"] for r in comp_no_orig_fs if r["Band_Relaxed"] == 1)
    stops_relax = sum(r["Stop"] for r in comp_no_orig_fs if r["Band_Relaxed"] == 1)

    # Temporal stability (Early 2014-2020 vs Late 2021-2026 & annual)
    early = [r for r in comp_no_orig_fs if r["Year"] <= 2020]
    late = [r for r in comp_no_orig_fs if r["Year"] >= 2021]
    e_net = sum(r["FinalProfit"] for r in early)
    l_net = sum(r["FinalProfit"] for r in late)
    e_stp = sum(r["Stop"] for r in early)
    l_stp = sum(r["Stop"] for r in late)
    e_gp = sum(max(0.0, r["FinalProfit"]) for r in early)
    e_gl = sum(max(0.0, -r["FinalProfit"]) for r in early)
    l_gp = sum(max(0.0, r["FinalProfit"]) for r in late)
    l_gl = sum(max(0.0, -r["FinalProfit"]) for r in late)

    by_year = defaultdict(float)
    for y in range(2014, 2027):
        by_year[y] = 0.0
    for r in comp_no_orig_fs:
        by_year[r["Year"]] += r["FinalProfit"]
    pos_years = sum(1 for y, v in by_year.items() if v > 0.0)
    worst_year_net = min(by_year.values())
    worst_year = min(by_year, key=by_year.get)

    return {
        "CandidateID": spec["CandidateID"],
        "TargetTier": spec["TargetTier"],
        "Family": spec["Family"],
        "NumParams": spec["NumParams"],
        "EvalScope": "HISTORICAL_OBSERVED_SUBSET_NOT_REAL_MT5",
        "RawSignals_Pass": len(raw_pass_sids),
        "Unobs_Total": len(unobs_sids),
        "Unobs_Rollover": unobs_rollover,
        "Unobs_ConcurrencyBypass": unobs_r0_bypass,
        "Unobs_FilterSpace_BlindSpot": unobs_filterspace,
        "Completed": n,
        "ProfitWins": wins,
        "Wins_PctOf_R0": 100.0 * wins / R0_WINS_DENOM,
        "OrigBand_Wins": wins_orig,
        "OrigBand_Stops": stops_orig,
        "RelaxBand_Wins": wins_relax,
        "RelaxBand_Stops": stops_relax,
        "Stops": stops,
        "StopPct": (100.0 * stops / n) if n else None,
        "StopCI95_Lo": ci_lo,
        "StopCI95_Hi": ci_hi,
        "S4": s4,
        "S4Pct": (100.0 * s4 / n) if n else None,
        "S5": s5,
        "S5Pct": (100.0 * s5 / n) if n else None,
        "P_S5_given_S4": (100.0 * s5 / s4) if s4 else None,
        "P_STOP_given_S4": (100.0 * stp_s4 / s4) if s4 else None,
        "MAED_Med": quantile_sorted(maeds, 0.50),
        "MAED_Mean": (sum(maeds) / len(maeds)) if maeds else None,
        "MAED_P95": quantile_sorted(maeds, 0.95),
        "MAE_GE6D_Pct": (100.0 * sum(1 for x in maeds if x >= 6.0) / len(maeds)) if maeds else None,
        "MAE_GE11D_Pct": (100.0 * sum(1 for x in maeds if x >= 11.0) / len(maeds)) if maeds else None,
        "MFED_Med": quantile_sorted(mfeds, 0.50),
        "RealizedNet_USD": net,
        "PF": pf,
        "RealizedBalDD_USD": bal_dd,
        "RealizedBalDD_Pct": bal_dd_pct,
        "R36_GE900": r36_ge900,
        "R36_GE3000": r36_ge3000,
        "R36_GE10000": r36_ge10k,
        "R36_EOT": r36_eot,
        "R36_WorstGrossLoss_USD": worst_r36,
        "R36_SumGrossLoss_USD": sum_r36_loss,
        "FreedSlot_Obs_Passed": len(freed_obs),
        "FreedSlot_Stops_Admitted": freed_stops,
        "InclOrigFS_Wins": wins_incl_fs,
        "InclOrigFS_Stops": stops_incl_fs,
        "InclOrigFS_Net_USD": net_incl_fs,
        "Early14_20_Net": e_net,
        "Early14_20_Stops": e_stp,
        "Early14_20_PF": (e_gp / e_gl) if e_gl > 0 else None,
        "Late21_26_Net": l_net,
        "Late21_26_Stops": l_stp,
        "Late21_26_PF": (l_gp / l_gl) if l_gl > 0 else None,
        "PositiveYears_of_13": pos_years,
        "WorstYear": worst_year,
        "WorstYear_Net_USD": worst_year_net,
        "Description": spec["Description"],
    }


def add_multicriteria_scores_and_pareto(rows: List[dict]) -> None:
    """
    Transparent multi-criteria composite score balancing ALL 8 required objectives:
      1. ProfitWins (higher better)
      2. StopPct (lower better)
      3. S4Pct & S5Pct (lower better)
      4. MAED_Mean & MAE_GE11D_Pct (lower better)
      5. RealizedNet_USD (higher better)
      6. PF (higher better)
      7. R36 modeled tail risk (R36_GE10000 == 0 hard bonus, R36_GE900 lower, WorstGrossLoss lower)
      8. Freed-Slot stop safety + Early/Late dual-half profitability
    """
    non_ref = [r for r in rows if r["TargetTier"] != "REF_BASELINE"]
    def minmax(key: str, higher_better: bool) -> Dict[str, float]:
        vals = [r[key] for r in rows if r[key] is not None]
        lo, hi = min(vals), max(vals)
        span = (hi - lo) if hi > lo else 1.0
        out = {}
        for r in rows:
            v = r[key]
            if v is None:
                out[r["CandidateID"]] = 0.0
            else:
                z = (v - lo) / span
                out[r["CandidateID"]] = z if higher_better else (1.0 - z)
        return out

    s_wins = minmax("ProfitWins", True)
    s_stp = minmax("StopPct", False)
    s_s4 = minmax("S4Pct", False)
    s_s5 = minmax("S5Pct", False)
    s_mae = minmax("MAED_Mean", False)
    s_net = minmax("RealizedNet_USD", True)
    s_pf = minmax("PF", True)
    s_r36_900 = minmax("R36_GE900", False)
    s_dd = minmax("RealizedBalDD_USD", False)

    for r in rows:
        cid = r["CandidateID"]
        cat_penalty = 0.35 * r["R36_GE10000"]  # Severe penalty for any >=$10k R36 catastrophic path
        fs_penalty = 0.04 * r["FreedSlot_Stops_Admitted"]
        dual_bonus = 0.05 if (r["Early14_20_Net"] > 0 and r["Late21_26_Net"] > 0) else 0.0
        score = (
            0.16 * s_wins[cid]
            + 0.16 * s_stp[cid]
            + 0.08 * s_s4[cid]
            + 0.08 * s_s5[cid]
            + 0.07 * s_mae[cid]
            + 0.16 * s_net[cid]
            + 0.12 * s_pf[cid]
            + 0.10 * s_r36_900[cid]
            + 0.07 * s_dd[cid]
            + dual_bonus
            - cat_penalty
            - fs_penalty
        )
        r["MultiCriteria_Score"] = round(100.0 * score, 2)

    # Pareto frontier across (ProfitWins ↑, Stops ↓, RealizedNet_USD ↑, R36_GE10000 ↓, S4Pct ↓)
    # Computed across all candidates (excluding REF_BASELINE or including all? Compute BOTH global & within-tier!)
    for r in rows:
        dom = False
        for o in non_ref:
            if o["CandidateID"] == r["CandidateID"]:
                continue
            ge_all = (
                o["ProfitWins"] >= r["ProfitWins"]
                and o["Stops"] <= r["Stops"]
                and o["RealizedNet_USD"] >= r["RealizedNet_USD"]
                and o["R36_GE10000"] <= r["R36_GE10000"]
                and o["R36_GE900"] <= r["R36_GE900"]
            )
            gt_any = (
                o["ProfitWins"] > r["ProfitWins"]
                or o["Stops"] < r["Stops"]
                or o["RealizedNet_USD"] > r["RealizedNet_USD"]
                or o["R36_GE10000"] < r["R36_GE10000"]
                or o["R36_GE900"] < r["R36_GE900"]
            )
            if ge_all and gt_any:
                dom = True
                break
        r["Pareto_NonDominated_Global"] = int(not dom)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features = {int(k): v for k, v in cache["features"].items()}
    observed = {int(k): v for k, v in cache["observed"].items()}
    sg_gate = {b: {int(k): v for k, v in gm.items()} for b, gm in cache["sg_gate_by_build"].items()}

    # Exact set of all 242 deterministic Machine B rollover EXECUTION_FAILED SignalIDs
    all_rollover_sids = set()
    for b, gm in sg_gate.items():
        for sid, (_, ex, _) in gm.items():
            if ex == "EXECUTION_FAILED":
                all_rollover_sids.add(sid)
    assert len(all_rollover_sids) == 242

    catalog = build_candidate_catalog()
    rows = [evaluate_candidate(spec, features, observed, all_rollover_sids) for spec in catalog]
    add_multicriteria_scores_and_pareto(rows)

    write_csv(OUT_DIR / "03_stage10_all_candidates_multicriteria_table.csv", rows)

    pareto_rows = [r for r in rows if r["TargetTier"] != "REF_BASELINE" and r["Pareto_NonDominated_Global"] == 1]
    pareto_rows.sort(key=lambda r: (r["TargetTier"], -r["MultiCriteria_Score"]))
    write_csv(OUT_DIR / "03_stage10_pareto_by_tier.csv", pareto_rows)

    defs_out = [
        {k: v for k, v in s.items() if k != "Fn"}
        for s in catalog
    ]
    (OUT_DIR / "03_stage10_candidate_definitions.json").write_text(
        json.dumps(defs_out, indent=2), encoding="utf-8"
    )

    # Print formatted overview grouped by tier
    for tier in ["REF_BASELINE", "T1_70pct", "T2_80pct", "T3_90pct", "T4_GT100pct"]:
        sub = [r for r in rows if r["TargetTier"] == tier]
        sub.sort(key=lambda r: -r["MultiCriteria_Score"])
        print(f"\n=== {tier} ({len(sub)} candidates) ===")
        print(f"{'CandidateID':42s} {'Wins':>5s} {'%R0':>6s} {'Stp':>3s} {'Stp%':>5s} {'S4%':>5s} {'S5%':>4s} {'MAE':>5s} {'Net$':>8s} {'PF':>5s} {'DD$':>6s} {'R900':>4s} {'R10k':>4s} {'FSs':>3s} {'UnbF':>4s} {'E$':>7s} {'L$':>7s} {'Scr':>5s} {'Par':>3s}")
        for r in sub:
            pf_s = f"{r['PF']:.2f}" if r["PF"] is not None else "INF"
            print(
                f"{r['CandidateID']:42s} {r['ProfitWins']:5d} {r['Wins_PctOf_R0']:5.1f}% "
                f"{r['Stops']:3d} {r['StopPct']:5.2f} {r['S4Pct']:5.2f} {r['S5Pct']:4.2f} "
                f"{r['MAED_Mean']:5.2f} {r['RealizedNet_USD']:+8.1f} {pf_s:>5s} {r['RealizedBalDD_USD']:6.1f} "
                f"{r['R36_GE900']:4d} {r['R36_GE10000']:4d} {r['FreedSlot_Stops_Admitted']:3d} "
                f"{r['Unobs_FilterSpace_BlindSpot']:4d} {r['Early14_20_Net']:+7.1f} {r['Late21_26_Net']:+7.1f} "
                f"{r['MultiCriteria_Score']:5.1f} {'*' if r['Pareto_NonDominated_Global'] else ' ':>3s}"
            )


if __name__ == "__main__":
    main()
