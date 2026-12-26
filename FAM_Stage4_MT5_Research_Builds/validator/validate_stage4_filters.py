#!/usr/bin/env python3
"""
FAM Stage 4 — Independent MQL5-vs-Python Filter Validator & Post-MT5 12-Metric Evaluator
=========================================================================================
Two operating modes:

1. --verify-build
   Performs full pre-MT5 verification of the Stage 4 shared source and all 5 .set files:
   - Suite A: Static MQ5 & diff integrity audit against frozen Phase 5.4 base
              (untouched engine check, brace/paren balance, 71-col CSV schema check,
               64-arg FileWrite safety check, zero-lookahead guard syntax check,
               and 5-build .set 220-baseline-parameter identity check).
   - Suite B: Independent MQL5-vs-Python decision parity audit across all 5 builds
              (R0_CONTROL, R1_M14, R2_M14_NO_DBPS, R3_S01, R4_M15_ADX_ONLY) on:
              * New6 all 7,637 raw signals (38,185 evaluations)
              * New6 7,637 raw signals with cross-run M30_ADXSlope5 (6,584 valid M30 rows)
              * New6 all 2,152 opened setups (10,760 evaluations)
   - Suite C: 30 deterministic synthetic edge, boundary, polarity, warmup, invalid-data,
              lookahead-guard, fail-closed/fail-open, and build-isolation tests.
   - Suite D: Computes exact static historical expected reference results across all 5
              builds & all 12 future MT5 evaluation metrics (CSV + JSON outputs).

2. --evaluate-mt5-run
   Evaluates real future MT5 Strategy Tester outputs for any Stage 4 build:
   - Re-verifies 100% of rows in Phase5_SignalGate_<RunID>.csv against independent
     Python rules (active GateDecision AND all 5 counterfactual S4_WouldPass_R0..R4).
   - Computes all 12 required MT5 evaluation metrics (including year-by-year, step
     transitions, D-normalized MAE/MFE, min margin level, max Balance/Equity DD,
     concurrency-freed trades vs R0_CONTROL, and $300 stop censoring diagnostics).
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import pathlib
import re
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


# =============================================================================
# FROZEN STAGE 4 CONSTANTS (ZERO RE-OPTIMIZATION)
# =============================================================================
FROZEN_T01_THR = -1.318500
FROZEN_M15_MAX = 30.000000
FROZEN_M30_MAX = 0.500000
FROZEN_DBPS_MAX = 22.000000
FROZEN_ADX_PERIOD = 14
FROZEN_P54_BASE_MQ5_SHA256 = "64687290f1bf9f44e5808b33b8022feb3bd0653b39553d1d3e8b0134025ff0b0"
FROZEN_P54_BASE_SET_SHA256 = "679279d86f1f2f0b72f25b9cfacc9f6d21d2838db9ce3e7aaf2a2bd44c262441"

BUILDS = {
    "R0_CONTROL":      {"mode_id": 1, "mode_name": "RSI_M5",             "req_m15": False, "req_m30": False, "req_dbps": False},
    "R1_M14":          {"mode_id": 6, "mode_name": "S4_R1_M14",          "req_m15": True,  "req_m30": True,  "req_dbps": True},
    "R2_M14_NO_DBPS":  {"mode_id": 7, "mode_name": "S4_R2_M14_NO_DBPS",  "req_m15": True,  "req_m30": True,  "req_dbps": False},
    "R3_S01":          {"mode_id": 8, "mode_name": "S4_R3_S01",          "req_m15": True,  "req_m30": False, "req_dbps": True},
    "R4_M15_ADX_ONLY": {"mode_id": 9, "mode_name": "S4_R4_M15_ADX_ONLY", "req_m15": True,  "req_m30": False, "req_dbps": False},
}

EXPECTED_71_COLS = [
    # Original 45 Phase 5.4 columns (exact order preserved)
    "SignalID", "SignalTime", "Direction", "PivotKeys",
    "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
    "GannDirection", "GannAligned", "GannCalcMode",
    "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
    "GateDecision", "RejectReason", "FeatureValidity",
    "FeatureAsOfTime", "ConcurrencyStatus", "ExecutionStatus", "SetupID",
    "RunID", "DecisionTime", "RSI_M5_Shift1_Time", "RSI_M5_Shift6_Time",
    "ATR_M1_Shift1_Time", "Gann_M15_LastBarTime", "Gann_M15_BarsUsed",
    "DI_AgainstCount", "DI_WithCount", "DI_ValidTFs", "DI_Valid", "DI_TFMask",
    "WouldAllowIfSlotFree", "ActiveSetupsTotal", "ActiveSameDirSetups",
    "ActiveOppDirSetups", "ActiveSetupIDs",
    "AccountBalance", "AccountEquity", "AccountMargin", "AccountFreeMargin",
    "AccountMarginLevel", "AccountFloatingPnL", "SpreadPoints",
    # 26 Stage 4 columns (46..71)
    "S4_M15_Valid", "S4_M15_Reason", "S4_M15_BarTime", "S4_M15_ADX",
    "S4_M15_DIPlus", "S4_M15_DIMinus", "S4_M15_DIAligned", "S4_M15_ADX_AgainstOnly",
    "S4_M30_Valid", "S4_M30_Reason", "S4_M30_BarTime1", "S4_M30_BarTime6",
    "S4_M30_ADX_S1", "S4_M30_ADX_S6", "S4_M30_ADXSlope5",
    "S4_DBps_Valid", "S4_DBps_Reason", "S4_PreEntry_RawD", "S4_PreEntry_RoundedD",
    "S4_PreEntry_RefPrice", "S4_PreEntry_D_bps",
    "S4_WouldPass_R0", "S4_WouldPass_R1", "S4_WouldPass_R2",
    "S4_WouldPass_R3", "S4_WouldPass_R4",
]


# =============================================================================
# 1. EXACT LINE-BY-LINE MQL5 EMULATOR (MIRRORS FAM_Stage4_Research_Filters.mq5)
# =============================================================================
def _is_valid_num(x: Optional[float]) -> bool:
    if x is None:
        return False
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return False
    return math.isfinite(xf)


def mql5_normalize_double(val: float, digits: int = 2) -> float:
    return round(float(val), digits)


@dataclasses.dataclass
class Mql5GateResult:
    allow: bool
    gate_decision: str
    reject_reason: str
    validity: str
    s4_m15_valid: bool
    s4_m15_reason: str
    s4_m15_di_aligned: float
    s4_m15_adx_against_only: float
    s4_m30_valid: bool
    s4_m30_reason: str
    s4_m30_adx_slope5: float
    s4_dbps_valid: bool
    s4_dbps_reason: str
    s4_d_bps: float
    would_pass_r0: bool
    would_pass_r1: bool
    would_pass_r2: bool
    would_pass_r3: bool
    would_pass_r4: bool


def mql5_eval_stage4_rule(
    req_m15: bool,
    req_m30: bool,
    req_dbps: bool,
    rsi_valid: bool,
    rsi_reason: str,
    rsi_slope: float,
    m15_valid: bool,
    m15_reason: str,
    m15_adx_ag: float,
    m30_valid: bool,
    m30_reason: str,
    m30_slope5: float,
    dbps_valid: bool,
    dbps_reason: str,
    d_bps: float,
    invalid_policy: int = 0,  # 0 = P5_INVALID_REJECT, 1 = P5_INVALID_ALLOW
    thr_t01: float = FROZEN_T01_THR,
    thr_m15: float = FROZEN_M15_MAX,
    thr_m30: float = FROZEN_M30_MAX,
    thr_dbps: float = FROZEN_DBPS_MAX,
) -> Tuple[bool, str, str, str]:
    """Exact line-by-line mirror of MQL5 P5_EvalStage4Rule()."""
    inv_parts = []
    if not rsi_valid:
        inv_parts.append(rsi_reason)
    if req_m15 and not m15_valid:
        inv_parts.append(m15_reason)
    if req_m30 and not m30_valid:
        inv_parts.append(m30_reason)
    if req_dbps and not dbps_valid:
        inv_parts.append(dbps_reason)
    inv = "|".join(inv_parts)

    if inv != "":
        if invalid_policy == 0:  # P5_INVALID_REJECT
            return False, "REJECT_INVALID", inv, inv
        vf_parts = []
        if rsi_valid and not (rsi_slope <= thr_t01):
            vf_parts.append("T01_RSI_M5_GT_THR")
        if req_m15 and m15_valid and not (m15_adx_ag <= thr_m15):
            vf_parts.append("M15_ADX_AG_GT_MAX")
        if req_m30 and m30_valid and not (m30_slope5 <= thr_m30):
            vf_parts.append("M30_ADX_SLOPE5_GT_MAX")
        if req_dbps and dbps_valid and not (d_bps <= thr_dbps):
            vf_parts.append("DBPS_GT_MAX")
        if vf_parts:
            return False, "REJECT_FILTER", "|".join(vf_parts), inv
        return True, "ALLOW_INVALID", "NONE", inv

    fail_parts = []
    if not (rsi_slope <= thr_t01):
        fail_parts.append("T01_RSI_M5_GT_THR")
    if req_m15 and not (m15_adx_ag <= thr_m15):
        fail_parts.append("M15_ADX_AG_GT_MAX")
    if req_m30 and not (m30_slope5 <= thr_m30):
        fail_parts.append("M30_ADX_SLOPE5_GT_MAX")
    if req_dbps and not (d_bps <= thr_dbps):
        fail_parts.append("DBPS_GT_MAX")

    if not fail_parts:
        return True, "ALLOW", "NONE", "VALID"
    return False, "REJECT_FILTER", "|".join(fail_parts), "VALID"


def mql5_emulated_evaluate_signal(
    mode_id: int,
    bullish: bool,
    rsi_slope: Optional[float],
    m15_adx: Optional[float],
    m15_pdi: Optional[float],
    m15_mdi: Optional[float],
    m30_adx_s1: Optional[float] = None,
    m30_adx_s6: Optional[float] = None,
    m30_adx_slope5_direct: Optional[float] = None,
    raw_d: Optional[float] = None,
    valid_d: bool = True,
    ref_price: Optional[float] = None,
    digits: int = 2,
    invalid_policy: int = 0,
    # Optional explicit bar/lookahead guards for synthetic testing
    asof_time: Optional[int] = None,
    m15_t0: Optional[int] = None,
    m15_t1: Optional[int] = None,
    m15_bars: int = 1000,
    m15_bars_calc: int = 1000,
    m30_t0: Optional[int] = None,
    m30_t1: Optional[int] = None,
    m30_t6: Optional[int] = None,
    m30_bars: int = 1000,
    m30_bars_calc: int = 1000,
) -> Mql5GateResult:
    """Exact line-by-line Python mirror of MQL5 P5_EvaluateSignal + P5_ComputeStage4*."""
    # --- T01 RSI_M5 ---
    rsi_valid = _is_valid_num(rsi_slope)
    rsi_reason = "VALID" if rsi_valid else "INVALID_RSI_EMPTY_OR_NAN"
    rsi_val = float(rsi_slope) if rsi_valid else 0.0

    # --- Stage 4 M15_ADX_AgainstOnly ---
    m15_valid = False
    m15_reason = "VALID"
    di_al = 0.0
    adx_ag = 0.0
    if m15_bars <= (1 + FROZEN_ADX_PERIOD):
        m15_reason = "INVALID_M15_ADX_WARMUP_HISTORY"
    elif m15_bars_calc <= (1 + FROZEN_ADX_PERIOD):
        m15_reason = "INVALID_M15_ADX_NOT_CALCULATED"
    elif asof_time is not None and m15_t1 is not None and (
        m15_t1 <= 0 or (m15_t0 is not None and m15_t0 > 0 and m15_t1 >= m15_t0) or (m15_t1 + 900 - 1) > asof_time
    ):
        m15_reason = "INVALID_M15_LOOKAHEAD_GUARD"
    elif not (_is_valid_num(m15_adx) and _is_valid_num(m15_pdi) and _is_valid_num(m15_mdi)):
        m15_reason = "INVALID_M15_ADX_EMPTY_OR_NAN"
    else:
        a, p, m = float(m15_adx), float(m15_pdi), float(m15_mdi)
        if a < 0.0 or a > 100.0 or p < 0.0 or p > 100.0 or m < 0.0 or m > 100.0:
            m15_reason = "INVALID_M15_ADX_OUT_OF_RANGE"
        else:
            di_al = (p - m) if bullish else (m - p)
            adx_ag = a if (di_al < 0.0) else 0.0
            m15_valid = True

    # --- Stage 4 M30_ADXSlope5 ---
    m30_valid = False
    m30_reason = "VALID"
    m30_sl = 0.0
    if m30_bars <= (6 + FROZEN_ADX_PERIOD):
        m30_reason = "INVALID_M30_ADX_WARMUP_HISTORY"
    elif m30_bars_calc <= (6 + FROZEN_ADX_PERIOD):
        m30_reason = "INVALID_M30_ADX_NOT_CALCULATED"
    elif asof_time is not None and m30_t1 is not None and m30_t6 is not None and (
        m30_t1 <= 0 or m30_t6 <= 0 or m30_t6 >= m30_t1
        or (m30_t0 is not None and m30_t0 > 0 and m30_t1 >= m30_t0)
        or (m30_t1 + 1800 - 1) > asof_time
    ):
        m30_reason = "INVALID_M30_LOOKAHEAD_GUARD"
    elif m30_adx_s1 is not None or m30_adx_s6 is not None:
        if not (_is_valid_num(m30_adx_s1) and _is_valid_num(m30_adx_s6)):
            m30_reason = "INVALID_M30_ADX_EMPTY_OR_NAN"
        else:
            a1, a6 = float(m30_adx_s1), float(m30_adx_s6)
            if a1 < 0.0 or a1 > 100.0 or a6 < 0.0 or a6 > 100.0:
                m30_reason = "INVALID_M30_ADX_OUT_OF_RANGE"
            else:
                m30_sl = (a1 - a6) / 5.0
                m30_valid = True
    elif _is_valid_num(m30_adx_slope5_direct):
        m30_sl = float(m30_adx_slope5_direct)
        m30_valid = True
    else:
        m30_reason = "INVALID_M30_ADX_EMPTY_OR_NAN"

    # --- Stage 4 Pre-OrderSend D_bps ---
    dbps_valid = False
    dbps_reason = "VALID"
    d_bps = 0.0
    if not valid_d or not _is_valid_num(raw_d) or float(raw_d) <= 0.0:
        dbps_reason = "INVALID_D_STEP_DISTANCE"
    else:
        rnd_d = mql5_normalize_double(float(raw_d), digits)
        if not _is_valid_num(rnd_d) or rnd_d <= 0.0:
            dbps_reason = "INVALID_ROUNDED_D"
        elif not _is_valid_num(ref_price) or float(ref_price) <= 0.0:
            dbps_reason = "INVALID_DBPS_REF_PRICE"
        else:
            d_bps = 10000.0 * rnd_d / float(ref_price)
            if not _is_valid_num(d_bps) or d_bps <= 0.0:
                dbps_reason = "INVALID_DBPS_VALUE"
            else:
                dbps_valid = True

    # --- Counterfactuals for all 5 builds ---
    wp0, _, _, _ = mql5_eval_stage4_rule(False, False, False, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    wp1, _, _, _ = mql5_eval_stage4_rule(True,  True,  True,  rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    wp2, _, _, _ = mql5_eval_stage4_rule(True,  True,  False, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    wp3, _, _, _ = mql5_eval_stage4_rule(True,  False, True,  rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    wp4, _, _, _ = mql5_eval_stage4_rule(True,  False, False, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)

    # --- Active build decision ---
    if mode_id == 1:  # R0_CONTROL (P5_MODE_RSI_M5 legacy exact path)
        if not rsi_valid:
            if invalid_policy == 0:
                allow, dec, rej, val = False, "REJECT_INVALID", rsi_reason, rsi_reason
            else:
                allow, dec, rej, val = True, "ALLOW_INVALID", "NONE", rsi_reason
        elif rsi_val <= FROZEN_T01_THR:
            allow, dec, rej, val = True, "ALLOW", "NONE", "VALID"
        else:
            allow, dec, rej, val = False, "REJECT_FILTER", "SCORE_ABOVE_THRESHOLD", "VALID"
    elif mode_id == 6:  # R1_M14
        allow, dec, rej, val = mql5_eval_stage4_rule(True, True, True, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    elif mode_id == 7:  # R2_M14_NO_DBPS
        allow, dec, rej, val = mql5_eval_stage4_rule(True, True, False, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    elif mode_id == 8:  # R3_S01
        allow, dec, rej, val = mql5_eval_stage4_rule(True, False, True, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    elif mode_id == 9:  # R4_M15_ADX_ONLY
        allow, dec, rej, val = mql5_eval_stage4_rule(True, False, False, rsi_valid, rsi_reason, rsi_val, m15_valid, m15_reason, adx_ag, m30_valid, m30_reason, m30_sl, dbps_valid, dbps_reason, d_bps, invalid_policy)
    else:
        raise ValueError(f"Unsupported Stage 4 mode_id={mode_id}")

    return Mql5GateResult(
        allow=allow, gate_decision=dec, reject_reason=rej, validity=val,
        s4_m15_valid=m15_valid, s4_m15_reason=m15_reason,
        s4_m15_di_aligned=di_al, s4_m15_adx_against_only=adx_ag,
        s4_m30_valid=m30_valid, s4_m30_reason=m30_reason, s4_m30_adx_slope5=m30_sl,
        s4_dbps_valid=dbps_valid, s4_dbps_reason=dbps_reason, s4_d_bps=d_bps,
        would_pass_r0=wp0, would_pass_r1=wp1, would_pass_r2=wp2,
        would_pass_r3=wp3, would_pass_r4=wp4,
    )


# =============================================================================
# 2. INDEPENDENT PYTHON RESEARCH RULES (EXACT STAGE 1-3 VECTORIZED DEFINITIONS)
# =============================================================================
def python_research_masks(
    df: pd.DataFrame,
    rsi_col: str = "RSI_M5_Slope5",
    dir_col: str = "Direction",
    m15_adx_col: str = "M15_ADX",
    m15_pdi_col: str = "M15_DIPlus",
    m15_mdi_col: str = "M15_DIMinus",
    m30_slope_col: str = "M30_ADXSlope5",
    rounded_d_col: str = "RoundedD",
    ref_px_col: str = "ReferencePrice",
) -> Dict[str, np.ndarray]:
    is_buy = (df[dir_col].astype(str).str.upper() == "BUY").to_numpy()
    rsi = pd.to_numeric(df[rsi_col], errors="coerce").to_numpy(dtype=float)
    adx15 = pd.to_numeric(df[m15_adx_col], errors="coerce").to_numpy(dtype=float)
    pdi15 = pd.to_numeric(df[m15_pdi_col], errors="coerce").to_numpy(dtype=float)
    mdi15 = pd.to_numeric(df[m15_mdi_col], errors="coerce").to_numpy(dtype=float)
    m30_sl = pd.to_numeric(df[m30_slope_col], errors="coerce").to_numpy(dtype=float)
    rnd_d = pd.to_numeric(df[rounded_d_col], errors="coerce").to_numpy(dtype=float)
    ref_px = pd.to_numeric(df[ref_px_col], errors="coerce").to_numpy(dtype=float)

    di_aligned = np.where(is_buy, pdi15 - mdi15, mdi15 - pdi15)
    m15_valid = (
        np.isfinite(adx15) & np.isfinite(pdi15) & np.isfinite(mdi15)
        & (adx15 >= 0.0) & (adx15 <= 100.0)
        & (pdi15 >= 0.0) & (pdi15 <= 100.0)
        & (mdi15 >= 0.0) & (mdi15 <= 100.0)
    )
    m15_adx_ag = np.where(m15_valid, np.where(di_aligned < 0.0, adx15, 0.0), np.nan)
    d_bps = np.where(np.isfinite(rnd_d) & (rnd_d > 0.0) & np.isfinite(ref_px) & (ref_px > 0.0),
                     10000.0 * rnd_d / ref_px, np.nan)

    p_t01 = np.isfinite(rsi) & (rsi <= FROZEN_T01_THR)
    p_m15 = np.isfinite(m15_adx_ag) & (m15_adx_ag <= FROZEN_M15_MAX)
    p_m30 = np.isfinite(m30_sl) & (m30_sl <= FROZEN_M30_MAX)
    p_dbps = np.isfinite(d_bps) & (d_bps <= FROZEN_DBPS_MAX)

    return {
        "R0_CONTROL":      p_t01,
        "R1_M14":          p_t01 & p_m15 & p_m30 & p_dbps,
        "R2_M14_NO_DBPS":  p_t01 & p_m15 & p_m30,
        "R3_S01":          p_t01 & p_m15 & p_dbps,
        "R4_M15_ADX_ONLY": p_t01 & p_m15,
    }


# =============================================================================
# 3. SUITE A: STATIC MQ5, DIFF & .SET INTEGRITY AUDIT
# =============================================================================
def run_static_audit(stage4_dir: pathlib.Path, repo_root: pathlib.Path) -> dict:
    mq5_path = stage4_dir / "src" / "FAM_Stage4_Research_Filters.mq5"
    diff_path = stage4_dir / "diff" / "FAM_P54_vs_Stage4.diff"
    sets_dir = stage4_dir / "sets"

    mq5_bytes = mq5_path.read_bytes()
    mq5_sha = hashlib.sha256(mq5_bytes).hexdigest()
    mq5_text = mq5_bytes.decode("utf-8-sig")
    mq5_lines = mq5_text.splitlines()

    checks = {}

    # A1. Verify frozen Phase 5.4 base exists in git and diff hunks ONLY touch allowed ranges
    base_bytes = subprocess.check_output([
        "git", "show",
        "origin/arena/a9d26105-fam:FAM_Phase_5_4_MT5_Validation/builds/P54_T01_CONTROL/FAM_P54_T01_CONTROL.mq5",
    ], cwd=str(repo_root))
    base_sha = hashlib.sha256(base_bytes).hexdigest()
    checks["frozen_base_sha256_match"] = (base_sha == FROZEN_P54_BASE_MQ5_SHA256)

    diff_text = diff_path.read_text(encoding="utf-8")
    hunk_headers = re.findall(r"^@@ -(\d+),(\d+) \+(\d+),(\d+) @@", diff_text, flags=re.M)
    out_of_scope_hunks = []
    for old_start, old_len, new_start, new_len in hunk_headers:
        os_i, ol_i = int(old_start), int(old_len)
        in_inputs = (1300 <= os_i <= 1340) and (os_i + ol_i <= 1345)
        in_p5_block = (18075 <= os_i <= 19035) and (os_i + ol_i <= 19040)
        if not (in_inputs or in_p5_block):
            out_of_scope_hunks.append((os_i, ol_i))
    checks["all_diff_hunks_inside_p5_only"] = (len(out_of_scope_hunks) == 0 and len(hunk_headers) > 0)
    checks["diff_hunk_count"] = len(hunk_headers)
    checks["out_of_scope_hunks"] = out_of_scope_hunks

    # A2. Confirm untouched core engine segments byte-for-byte identical
    base_lines = base_bytes.decode("utf-8-sig").splitlines()
    seg1_ok = (base_lines[:1303] == mq5_lines[:1303])
    base_idx_enum_end = base_lines.index("enum ENUM_EMA_SLOPE")
    mq5_idx_enum_end = mq5_lines.index("enum ENUM_EMA_SLOPE")
    base_idx_p5_b4 = base_lines.index("#define P5_B4_BETA_LOGATRPCT  0.472152")
    mq5_idx_p5_b4 = mq5_lines.index("#define P5_B4_BETA_LOGATRPCT  0.472152")
    seg2_ok = (base_lines[base_idx_enum_end:base_idx_p5_b4] == mq5_lines[mq5_idx_enum_end:mq5_idx_p5_b4])
    base_idx_dir = base_lines.index("   if(!(bullish ? inp_trade_long_positions : inp_trade_short_positions))")
    mq5_idx_dir = mq5_lines.index("   if(!(bullish ? inp_trade_long_positions : inp_trade_short_positions))")
    seg3_ok = (base_lines[base_idx_dir:] == mq5_lines[mq5_idx_dir:])
    checks["untouched_engine_segments_byte_identical"] = (seg1_ok and seg2_ok and seg3_ok)
    checks["untouched_line_count"] = len(base_lines[:1303]) + (base_idx_p5_b4 - base_idx_enum_end) + len(base_lines[base_idx_dir:])

    # A3. Lexer-safe brace/paren/bracket balance over entire Stage 4 MQ5 file
    def check_balance(code: str) -> Dict[str, int]:
        counts = {"{": 0, "}": 0, "(": 0, ")": 0, "[": 0, "]": 0}
        i, n = 0, len(code)
        in_str = False
        in_chr = False
        in_line_cmt = False
        in_blk_cmt = False
        while i < n:
            c = code[i]
            nxt = code[i + 1] if i + 1 < n else ""
            if in_line_cmt:
                if c == "\n":
                    in_line_cmt = False
            elif in_blk_cmt:
                if c == "*" and nxt == "/":
                    in_blk_cmt = False
                    i += 1
            elif in_str:
                if c == "\\":
                    i += 1
                elif c == '"':
                    in_str = False
            elif in_chr:
                if c == "\\":
                    i += 1
                elif c == "'":
                    in_chr = False
            else:
                if c == "/" and nxt == "/":
                    in_line_cmt = True
                    i += 1
                elif c == "/" and nxt == "*":
                    in_blk_cmt = True
                    i += 1
                elif c == '"':
                    in_str = True
                elif c == "'":
                    in_chr = True
                elif c in counts:
                    counts[c] += 1
            i += 1
        return counts

    bal = check_balance(mq5_text)
    checks["full_file_delimiter_balanced"] = (
        bal["{"] == bal["}"] and bal["("] == bal[")"] and bal["["] == bal["]"]
    )
    checks["delimiter_counts"] = bal

    # A4. Verify CSV header columns (71) == CSV row fields (71) == EXPECTED_71_COLS
    p5_init_idx = [i for i, l in enumerate(mq5_lines) if l.strip() == "bool P5_Init()"][0]
    p5_init_block = "\n".join(mq5_lines[p5_init_idx:p5_init_idx + 120])
    hdr_parts = re.findall(r'hdr\s*\+?=\s*"([^"]+)"', p5_init_block)
    parsed_hdr_cols = "".join(hdr_parts).split(",")

    p5_log_idx = [i for i, l in enumerate(mq5_lines) if l.startswith("void P5_LogGateRow(")][0]
    p5_log_block = "\n".join(mq5_lines[p5_log_idx:p5_log_idx + 150])
    row_section = p5_log_block.split("string row =")[1].split("uint written = FileWriteString")[0]
    row_comma_count = len(re.findall(r'","', row_section))
    parsed_row_fields = 1 + row_comma_count
    checks["csv_header_exact_71_cols"] = (parsed_hdr_cols == EXPECTED_71_COLS)
    checks["csv_row_field_count_matches_71"] = (parsed_row_fields == len(EXPECTED_71_COLS))
    checks["csv_uses_FileWriteString_no_64arg_overflow"] = (
        "FileWriteString(g_p5_gate_file, hdr" in p5_init_block
        and "FileWriteString(g_p5_gate_file, row" in p5_log_block
        and "FileWrite(g_p5_gate_file" not in p5_init_block
        and "FileWrite(g_p5_gate_file" not in p5_log_block
    )

    # A5. Causality syntax checks inside Stage 4 functions
    s4_start = [i for i, l in enumerate(mq5_lines) if "void P5_ComputeStage4M15Adx(" in l][0]
    s4_end = [i for i, l in enumerate(mq5_lines) if "void P5_EvaluateSignal(" in l][0]
    s4_code = "\n".join(mq5_lines[s4_start:s4_end])
    checks["s4_constants_closed_bars_only"] = (
        "#define P5_S4_ADX_SHIFT_NOW   1" in mq5_text
        and "#define P5_S4_ADX_SHIFT_PREV  6" in mq5_text
        and "#define P5_S4_ADX_SLOPE_BARS  5.0" in mq5_text
    )
    checks["s4_no_forming_bar_copybuffer"] = (
        "CopyBuffer(h15, MAIN_LINE,    P5_S4_ADX_SHIFT_NOW" in s4_code
        and "CopyBuffer(h30, MAIN_LINE, P5_S4_ADX_SHIFT_NOW" in s4_code
        and ", 0," not in s4_code
    )
    checks["s4_explicit_lookahead_guards"] = (
        "(m15_t1 + m15_sec - 1) > asof_time" in s4_code
        and "(m30_t1 + m30_sec - 1) > asof_time" in s4_code
    )
    checks["s4_zero_gtf_buffer_mutation"] = ("buffer_" not in s4_code)
    checks["s4_eval_strictly_before_OpenReferenceTrade"] = (
        mq5_text.index("P5_EvaluateSignal(bullish, asof_time, r33.d, r33.validD, p5_ev);")
        < mq5_text.index("bool opened = OpenReferenceTrade(bullish, bar, source);")
    )

    # A6. Verify all 5 .set files against frozen P54_T01_CONTROL.set
    base_set_bytes = subprocess.check_output([
        "git", "show",
        "origin/arena/a9d26105-fam:FAM_Phase_5_4_MT5_Validation/builds/P54_T01_CONTROL/P54_T01_CONTROL.set",
    ], cwd=str(repo_root))
    base_set_sha = hashlib.sha256(base_set_bytes).hexdigest()
    checks["frozen_base_set_sha256_match"] = (base_set_sha == FROZEN_P54_BASE_SET_SHA256)

    def parse_set(raw_bytes: bytes) -> Dict[str, str]:
        out = {}
        for ln in raw_bytes.decode("utf-8-sig").splitlines():
            s = ln.strip()
            if not s or s.startswith(";"):
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
        return out

    base_kv = parse_set(base_set_bytes)
    baseline_keys = [k for k in base_kv if not k.startswith("inp_p5_")]
    set_results = {}
    all_sets_ok = True
    for build_name, cfg in BUILDS.items():
        sp = sets_dir / f"{build_name}.set"
        sb = sp.read_bytes()
        kv = parse_set(sb)
        baseline_diff = [k for k in baseline_keys if kv.get(k) != base_kv.get(k)]
        ok = (
            sb.startswith(b"\xef\xbb\xbf")
            and len(baseline_diff) == 0
            and kv.get("inp_p5_filter_mode") == str(cfg["mode_id"])
            and kv.get("inp_p5_run_tag") == build_name
            and kv.get("inp_p5_threshold") == "-1.318500"
            and kv.get("inp_p5_invalid_policy") == "0"
            and kv.get("inp_p5_log_gate_csv") == "true"
            and kv.get("inp_p5_s4_m15_adx_max") == "30.000000"
            and kv.get("inp_p5_s4_m30_adx_slope5_max") == "0.500000"
            and kv.get("inp_p5_s4_dbps_max") == "22.000000"
            and kv.get("inp_p5_s4_log_features") == "true"
            and kv.get("inp_adx_period") == "14"
        )
        all_sets_ok = all_sets_ok and ok
        set_results[build_name] = {
            "ok": ok,
            "sha256": hashlib.sha256(sb).hexdigest(),
            "baseline_param_count": len(baseline_keys),
            "baseline_diffs": baseline_diff,
            "mode_id": kv.get("inp_p5_filter_mode"),
            "run_tag": kv.get("inp_p5_run_tag"),
        }
    checks["all_5_sets_verified"] = all_sets_ok
    checks["set_details"] = set_results
    checks["stage4_mq5_sha256"] = mq5_sha
    checks["stage4_mq5_lines"] = len(mq5_lines)
    checks["stage4_mq5_bytes"] = len(mq5_bytes)
    checks["compilation_status"] = "NOT_COMPILED_IN_SANDBOX (MetaEditor64 unavailable on Linux)"

    all_passed = all(v for k, v in checks.items() if isinstance(v, bool))
    checks["suite_a_passed"] = all_passed
    return checks


# =============================================================================
# 4. SUITE B: MQL5-VS-PYTHON PARITY ON REAL NEW6 DATA (7,637 RAW + 2,152 OPENED)
# =============================================================================
def run_new6_parity(n6: pd.DataFrame) -> Tuple[dict, pd.DataFrame]:
    rows = []

    datasets = [
        ("New6_ALL_7637_NativeM30", n6, "M30_ADXSlope5"),
        ("New6_ALL_7637_CrossRunM30", n6.assign(
            M30_Merged=n6["M30_ADXSlope5"].combine_first(n6["CrossRun_d6341_M30_ADXSlope5"])
        ), "M30_Merged"),
        ("New6_OPENED_2152", n6[n6["SetupID"] > 0].copy(), "M30_ADXSlope5"),
    ]

    total_evals = 0
    total_mismatches = 0

    for ds_name, df, m30_col in datasets:
        py_masks = python_research_masks(df, m30_slope_col=m30_col)

        bull_arr = (df["Direction"].astype(str).str.upper() == "BUY").to_numpy()
        rsi_arr = pd.to_numeric(df["RSI_M5_Slope5"], errors="coerce").to_numpy(dtype=float)
        adx15_arr = pd.to_numeric(df["M15_ADX"], errors="coerce").to_numpy(dtype=float)
        pdi15_arr = pd.to_numeric(df["M15_DIPlus"], errors="coerce").to_numpy(dtype=float)
        mdi15_arr = pd.to_numeric(df["M15_DIMinus"], errors="coerce").to_numpy(dtype=float)
        m30_arr = pd.to_numeric(df[m30_col], errors="coerce").to_numpy(dtype=float)
        rawd_arr = pd.to_numeric(df["RawD"], errors="coerce").to_numpy(dtype=float)
        validd_arr = df["ValidD"].astype(bool).to_numpy()
        refpx_arr = pd.to_numeric(df["ReferencePrice"], errors="coerce").to_numpy(dtype=float)

        n_rows = len(df)
        for build_name, cfg in BUILDS.items():
            mode_id = cfg["mode_id"]
            mql_allow = np.empty(n_rows, dtype=bool)
            mql_cf = np.empty(n_rows, dtype=bool)
            n_reject_invalid = 0
            n_reject_filter = 0
            n_allow = 0

            cf_attr = f"would_pass_r{build_name[1]}"
            for i in range(n_rows):
                res = mql5_emulated_evaluate_signal(
                    mode_id=mode_id,
                    bullish=bool(bull_arr[i]),
                    rsi_slope=None if math.isnan(rsi_arr[i]) else float(rsi_arr[i]),
                    m15_adx=None if math.isnan(adx15_arr[i]) else float(adx15_arr[i]),
                    m15_pdi=None if math.isnan(pdi15_arr[i]) else float(pdi15_arr[i]),
                    m15_mdi=None if math.isnan(mdi15_arr[i]) else float(mdi15_arr[i]),
                    m30_adx_slope5_direct=None if math.isnan(m30_arr[i]) else float(m30_arr[i]),
                    raw_d=None if math.isnan(rawd_arr[i]) else float(rawd_arr[i]),
                    valid_d=bool(validd_arr[i]),
                    ref_price=None if math.isnan(refpx_arr[i]) else float(refpx_arr[i]),
                    digits=2,
                    invalid_policy=0,
                )
                mql_allow[i] = res.allow
                mql_cf[i] = getattr(res, cf_attr)
                if res.gate_decision == "ALLOW":
                    n_allow += 1
                elif res.gate_decision == "REJECT_INVALID":
                    n_reject_invalid += 1
                elif res.gate_decision == "REJECT_FILTER":
                    n_reject_filter += 1

            py_arr = py_masks[build_name]
            mism_py = int(np.sum(mql_allow != py_arr))
            mism_cf = int(np.sum(mql_allow != mql_cf))
            total_evals += n_rows
            total_mismatches += mism_py + mism_cf

            rows.append({
                "Dataset": ds_name,
                "Build": build_name,
                "ModeID": mode_id,
                "Rows": n_rows,
                "Python_Allow": int(py_arr.sum()),
                "MQL5_Allow": n_allow,
                "MQL5_RejectFilter": n_reject_filter,
                "MQL5_RejectInvalid": n_reject_invalid,
                "Mismatch_MQL5_vs_Python": mism_py,
                "Mismatch_Active_vs_Counterfactual": mism_cf,
                "Parity_Pct": 100.0 * (1.0 - (mism_py + mism_cf) / max(1, n_rows)),
            })

    parity_df = pd.DataFrame(rows)
    summary = {
        "total_evaluations": total_evals,
        "total_mismatches": total_mismatches,
        "suite_b_passed": (total_mismatches == 0),
        "per_dataset_build": rows,
    }
    return summary, parity_df


# =============================================================================
# 5. SUITE C: 30 SYNTHETIC EDGE, BOUNDARY, WARMUP, LOOKAHEAD & ISOLATION TESTS
# =============================================================================
def run_synthetic_tests() -> dict:
    cases = []

    def add_case(name: str, res: Mql5GateResult, exp_allow: bool, exp_dec: str, exp_reason_substr: str = ""):
        ok = (
            res.allow == exp_allow
            and res.gate_decision == exp_dec
            and (exp_reason_substr == "" or exp_reason_substr in res.reject_reason)
        )
        cases.append({
            "case": name,
            "passed": ok,
            "got_allow": res.allow,
            "exp_allow": exp_allow,
            "got_decision": res.gate_decision,
            "exp_decision": exp_dec,
            "got_reason": res.reject_reason,
            "exp_reason_substr": exp_reason_substr,
        })

    base = dict(bullish=True, rsi_slope=-1.50, m15_adx=25.0, m15_pdi=10.0, m15_mdi=20.0,
                m30_adx_s1=22.5, m30_adx_s6=20.0, raw_d=4.40, valid_d=True, ref_price=2000.0)

    # 1-5: Exact threshold boundaries
    add_case("01_R1_all_exact_boundaries_pass",
             mql5_emulated_evaluate_signal(6, **{**base, "rsi_slope": -1.318500, "m15_adx": 30.0, "m30_adx_s1": 22.5, "m30_adx_s6": 20.0, "raw_d": 4.40, "ref_price": 2000.0}),
             True, "ALLOW")
    add_case("02_R1_T01_above_by_1e-6_reject",
             mql5_emulated_evaluate_signal(6, **{**base, "rsi_slope": -1.318499}),
             False, "REJECT_FILTER", "T01_RSI_M5_GT_THR")
    add_case("03_R1_M15_ADX_Ag_above_30_reject",
             mql5_emulated_evaluate_signal(6, **{**base, "m15_adx": 30.000001}),
             False, "REJECT_FILTER", "M15_ADX_AG_GT_MAX")
    add_case("04_R1_M30_Slope5_above_0.50_reject",
             mql5_emulated_evaluate_signal(6, **{**base, "m30_adx_s1": 22.5001, "m30_adx_s6": 20.0}),
             False, "REJECT_FILTER", "M30_ADX_SLOPE5_GT_MAX")
    add_case("05_R1_Dbps_above_22_reject",
             mql5_emulated_evaluate_signal(6, **{**base, "raw_d": 4.41, "ref_price": 2000.0}),
             False, "REJECT_FILTER", "DBPS_GT_MAX")

    # 6-11: Directional DI polarity & high ADX WITH trend
    add_case("06_BUY_high_ADX_WITH_trend_passes",
             mql5_emulated_evaluate_signal(6, **{**base, "bullish": True, "m15_adx": 75.0, "m15_pdi": 40.0, "m15_mdi": 10.0}),
             True, "ALLOW")
    add_case("07_SELL_high_ADX_WITH_trend_passes",
             mql5_emulated_evaluate_signal(6, **{**base, "bullish": False, "m15_adx": 75.0, "m15_pdi": 10.0, "m15_mdi": 40.0}),
             True, "ALLOW")
    add_case("08_SELL_high_ADX_AGAINST_trend_rejects",
             mql5_emulated_evaluate_signal(6, **{**base, "bullish": False, "m15_adx": 35.0, "m15_pdi": 35.0, "m15_mdi": 12.0}),
             False, "REJECT_FILTER", "M15_ADX_AG_GT_MAX")
    add_case("09_BUY_DI_exact_tie_gives_0_passes",
             mql5_emulated_evaluate_signal(6, **{**base, "bullish": True, "m15_adx": 60.0, "m15_pdi": 20.0, "m15_mdi": 20.0}),
             True, "ALLOW")
    add_case("10_SELL_DI_exact_tie_gives_0_passes",
             mql5_emulated_evaluate_signal(6, **{**base, "bullish": False, "m15_adx": 60.0, "m15_pdi": 20.0, "m15_mdi": 20.0}),
             True, "ALLOW")
    add_case("11_negative_M30_ADXSlope5_passes",
             mql5_emulated_evaluate_signal(6, **{**base, "m30_adx_s1": 15.0, "m30_adx_s6": 30.0}),
             True, "ALLOW")

    # 12: Multi-component rejection string completeness
    add_case("12_R1_all_4_fail_logs_all_4_reasons",
             mql5_emulated_evaluate_signal(6, **{**base, "rsi_slope": 0.5, "m15_adx": 45.0, "m30_adx_s1": 30.0, "m30_adx_s6": 20.0, "raw_d": 6.0}),
             False, "REJECT_FILTER", "T01_RSI_M5_GT_THR|M15_ADX_AG_GT_MAX|M30_ADX_SLOPE5_GT_MAX|DBPS_GT_MAX")

    # 13-17: Build-specific isolation
    add_case("13_R0_CONTROL_ignores_high_M15_M30_Dbps",
             mql5_emulated_evaluate_signal(1, **{**base, "m15_adx": 80.0, "m30_adx_s1": 50.0, "m30_adx_s6": 10.0, "raw_d": 15.0}),
             True, "ALLOW")
    add_case("14_R0_CONTROL_ignores_invalid_Stage4_features",
             mql5_emulated_evaluate_signal(1, **{**base, "m15_adx": None, "m30_adx_s1": None, "raw_d": None, "valid_d": False}),
             True, "ALLOW")
    add_case("15_R2_M14_NO_DBPS_ignores_high_and_invalid_Dbps",
             mql5_emulated_evaluate_signal(7, **{**base, "raw_d": None, "valid_d": False}),
             True, "ALLOW")
    add_case("16_R3_S01_ignores_high_and_invalid_M30_Slope",
             mql5_emulated_evaluate_signal(8, **{**base, "m30_adx_s1": None, "m30_adx_s6": None}),
             True, "ALLOW")
    add_case("17_R4_M15_ADX_ONLY_ignores_invalid_M30_and_Dbps",
             mql5_emulated_evaluate_signal(9, **{**base, "m30_adx_s1": None, "m30_adx_s6": None, "raw_d": None, "valid_d": False}),
             True, "ALLOW")

    # 18-24: Warmup & invalid-data Fail-Closed
    add_case("18_M15_warmup_history_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "m15_bars": 15}),
             False, "REJECT_INVALID", "INVALID_M15_ADX_WARMUP_HISTORY")
    add_case("19_M15_not_calculated_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "m15_bars_calc": 15}),
             False, "REJECT_INVALID", "INVALID_M15_ADX_NOT_CALCULATED")
    add_case("20_M30_warmup_history_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "m30_bars": 20}),
             False, "REJECT_INVALID", "INVALID_M30_ADX_WARMUP_HISTORY")
    add_case("21_M30_not_calculated_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "m30_bars_calc": 20}),
             False, "REJECT_INVALID", "INVALID_M30_ADX_NOT_CALCULATED")
    add_case("22_M15_out_of_range_gt100_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "m15_adx": 105.0}),
             False, "REJECT_INVALID", "INVALID_M15_ADX_OUT_OF_RANGE")
    add_case("23_M30_negative_adx_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "m30_adx_s6": -0.1}),
             False, "REJECT_INVALID", "INVALID_M30_ADX_OUT_OF_RANGE")
    add_case("24_Dbps_zero_ref_price_fail_closed",
             mql5_emulated_evaluate_signal(6, **{**base, "ref_price": 0.0}),
             False, "REJECT_INVALID", "INVALID_DBPS_REF_PRICE")

    # 25-27: Strict Zero-Lookahead timestamp guards
    t_1130 = 1700000400
    add_case("25_M15_closed_bar_exact_asof_passes",
             mql5_emulated_evaluate_signal(6, **{**base, "asof_time": t_1130 + 899, "m15_t0": t_1130 + 900, "m15_t1": t_1130}),
             True, "ALLOW")
    add_case("26_M15_forming_bar_lookahead_blocked",
             mql5_emulated_evaluate_signal(6, **{**base, "asof_time": t_1130 + 898, "m15_t0": t_1130 + 900, "m15_t1": t_1130}),
             False, "REJECT_INVALID", "INVALID_M15_LOOKAHEAD_GUARD")
    add_case("27_M30_forming_bar_lookahead_blocked",
             mql5_emulated_evaluate_signal(6, **{**base, "asof_time": t_1130 + 1798, "m30_t0": t_1130 + 1800, "m30_t1": t_1130, "m30_t6": t_1130 - 5 * 1800}),
             False, "REJECT_INVALID", "INVALID_M30_LOOKAHEAD_GUARD")

    # 28-30: Fail-Open safety + RawD->RoundedD rounding parity
    add_case("28_FailOpen_allows_when_all_valid_components_pass",
             mql5_emulated_evaluate_signal(6, **{**base, "m30_adx_s1": None, "invalid_policy": 1}),
             True, "ALLOW_INVALID")
    add_case("29_FailOpen_STILL_rejects_when_valid_T01_fails",
             mql5_emulated_evaluate_signal(6, **{**base, "rsi_slope": 0.25, "m30_adx_s1": None, "invalid_policy": 1}),
             False, "REJECT_FILTER", "T01_RSI_M5_GT_THR")
    add_case("30_RawD_Normalized_to_Digits_parity",
             mql5_emulated_evaluate_signal(6, **{**base, "raw_d": 4.404, "ref_price": 2000.0}),
             True, "ALLOW")

    n_pass = sum(1 for c in cases if c["passed"])
    return {
        "total_cases": len(cases),
        "passed_cases": n_pass,
        "failed_cases": len(cases) - n_pass,
        "suite_c_passed": (n_pass == len(cases)),
        "cases": cases,
    }


# =============================================================================
# 6. 12-METRIC COMPUTATION ENGINE (USED BY BOTH HISTORICAL REF & POST-MT5 CLI!)
# =============================================================================
def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def max_balance_dd(profits: np.ndarray) -> float:
    if len(profits) == 0:
        return 0.0
    cum = np.cumsum(profits)
    peaks = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = peaks - cum
    return float(np.max(np.maximum(0.0, dd)))


def compute_12_metrics_for_subset(
    build_name: str,
    comp_df: pd.DataFrame,
    raw_df: Optional[pd.DataFrame] = None,
    raw_pass_mask: Optional[np.ndarray] = None,
    control_wins: Optional[int] = None,
) -> Tuple[dict, pd.DataFrame, dict]:
    """Computes ALL 12 required Stage 4 metrics consistently."""
    n = len(comp_df)
    is_stop = (comp_df["FinalEvent"].astype(str).str.upper() == "STOP").to_numpy()
    is_win = ~is_stop
    n_stops = int(is_stop.sum())
    n_wins = int(is_win.sum())
    stop_rate = 100.0 * n_stops / n if n > 0 else 0.0
    ci_lo, ci_hi = wilson_ci(n_stops, n)

    profits = pd.to_numeric(comp_df["FinalProfit"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    gross_profit = float(profits[profits > 0].sum())
    gross_loss = float(-profits[profits < 0].sum())
    net_profit = float(profits.sum())
    pf = (gross_profit / gross_loss) if gross_loss > 0 else float("inf")
    bal_dd = max_balance_dd(profits)

    max_dd_money = pd.to_numeric(comp_df.get("MaxDDMoney", pd.Series(dtype=float)), errors="coerce")
    if len(profits) > 0 and len(max_dd_money) == len(profits):
        pre_bal = np.concatenate([[0.0], np.cumsum(profits)[:-1]])
        peaks_pre = np.maximum.accumulate(np.concatenate([[0.0], np.cumsum(profits)]))[:-1]
        eq_trough_dd = peaks_pre - (pre_bal - max_dd_money.fillna(0.0).to_numpy(dtype=float))
        est_eq_dd = float(max(bal_dd, np.max(eq_trough_dd)))
    else:
        est_eq_dd = bal_dd

    ms = pd.to_numeric(comp_df["MaxStep"], errors="coerce").fillna(1).astype(int).to_numpy()
    s1 = n
    s2 = int((ms >= 2).sum())
    s3 = int((ms >= 3).sum())
    s4 = int((ms >= 4).sum())
    s5 = int((ms >= 5).sum())

    def pct(a: int, b: int) -> float:
        return 100.0 * a / b if b > 0 else 0.0

    if "MAE_in_D" in comp_df.columns:
        mae_d = pd.to_numeric(comp_df["MAE_in_D"], errors="coerce")
        mfe_d = pd.to_numeric(comp_df["MFE_in_D"], errors="coerce")
    else:
        atr_d = pd.to_numeric(comp_df["ATRDistance"], errors="coerce").replace(0.0, np.nan)
        mae_d = pd.to_numeric(comp_df["MAEPriceFromFirstFill"], errors="coerce") / atr_d
        mfe_d = pd.to_numeric(comp_df["MFEPriceFromFirstFill"], errors="coerce") / atr_d

    min_margin_col = "MinAccountMarginLevelPct" if "MinAccountMarginLevelPct" in comp_df.columns else "AccountMarginLevel"
    m_vals = pd.to_numeric(comp_df.get(min_margin_col, pd.Series(dtype=float)), errors="coerce")
    m_vals_pos = m_vals[m_vals > 0]
    min_margin_pct = float(m_vals_pos.min()) if len(m_vals_pos) > 0 else float("nan")

    is_buy = (comp_df["Direction"].astype(str).str.upper() == "BUY").to_numpy()
    buy_n, buy_st = int(is_buy.sum()), int((is_buy & is_stop).sum())
    sell_n, sell_st = int((~is_buy).sum()), int(((~is_buy) & is_stop).sum())

    # Metric 12: $300 Stop Censoring diagnostic
    stops_at_s3 = int((is_stop & (ms == 3)).sum())
    stops_at_s4 = int((is_stop & (ms == 4)).sum())
    stops_at_s5 = int((is_stop & (ms == 5)).sum())
    stops_censored_before_s5 = stops_at_s3 + stops_at_s4
    mae_money_stops = pd.to_numeric(comp_df.loc[is_stop, "MAEMoney"], errors="coerce") if n_stops > 0 else pd.Series(dtype=float)
    stops_at_cap_295 = int((mae_money_stops >= 295.0).sum()) if n_stops > 0 else 0

    raw_total = len(raw_df) if raw_df is not None else 0
    raw_pass = int(raw_pass_mask.sum()) if raw_pass_mask is not None else 0
    bypassed_freed = 0
    if raw_df is not None and raw_pass_mask is not None:
        is_byp = (raw_df["GateDecision"].astype(str).str.upper() == "BYPASSED").to_numpy()
        bypassed_freed = int((is_byp & raw_pass_mask).sum())

    yr_rows = []
    if "Year" in comp_df.columns:
        years = sorted(comp_df["Year"].dropna().astype(int).unique())
        for yr in years:
            sub = comp_df[comp_df["Year"] == yr]
            yn = len(sub)
            yst = int((sub["FinalEvent"].astype(str).str.upper() == "STOP").sum())
            yp = pd.to_numeric(sub["FinalProfit"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
            ygp, ygl = float(yp[yp > 0].sum()), float(-yp[yp < 0].sum())
            yr_rows.append({
                "Build": build_name,
                "Year": int(yr),
                "OpenedSetups": yn,
                "Wins": yn - yst,
                "Stops": yst,
                "StopRate_Pct": round(pct(yst, yn), 3),
                "Step4Plus_Count": int((pd.to_numeric(sub["MaxStep"], errors="coerce") >= 4).sum()),
                "Step5_Count": int((pd.to_numeric(sub["MaxStep"], errors="coerce") >= 5).sum()),
                "NetProfit_USD": round(float(yp.sum()), 2),
                "ProfitFactor": round(ygp / ygl, 3) if ygl > 0 else 999.0,
                "MaxBalDD_USD": round(max_balance_dd(yp), 2),
            })
    yearly_df = pd.DataFrame(yr_rows)

    summary = {
        "Build": build_name,
        "ModeID": BUILDS[build_name]["mode_id"],
        "RawSignals_Total": raw_total,
        "RawSignals_PassRule": raw_pass,
        "CompletedSetups": n,
        "PreservedWins": n_wins,
        "PreservedWins_PctOfR0": round(pct(n_wins, control_wins), 2) if control_wins else 100.0,
        "Stops": n_stops,
        "StopRate_Pct": round(stop_rate, 4),
        "StopRate_Wilson95_Lo_Pct": round(100.0 * ci_lo, 4),
        "StopRate_Wilson95_Hi_Pct": round(100.0 * ci_hi, 4),
        "BUY_Setups": buy_n,
        "BUY_Stops": buy_st,
        "SELL_Setups": sell_n,
        "SELL_Stops": sell_st,
        "Step3Plus_Count": s3,
        "Step3Plus_Rate_Pct": round(pct(s3, n), 3),
        "Step4Plus_Count": s4,
        "Step4Plus_Rate_Pct": round(pct(s4, n), 3),
        "Step5_Count": s5,
        "Step5_Rate_Pct": round(pct(s5, n), 3),
        "P_S2_given_S1_Pct": round(pct(s2, s1), 3),
        "P_S3_given_S2_Pct": round(pct(s3, s2), 3),
        "P_S4_given_S3_Pct": round(pct(s4, s3), 3),
        "P_S5_given_S4_Pct": round(pct(s5, s4), 3),
        "P_Stop_given_S4Plus_Pct": round(pct(n_stops - stops_at_s3, s4), 3),
        "P_Stop_given_S5_Pct": round(pct(stops_at_s5, s5), 3),
        "MAE_in_D_Median": round(float(mae_d.median()), 4) if mae_d.notna().any() else float("nan"),
        "MAE_in_D_Mean": round(float(mae_d.mean()), 4) if mae_d.notna().any() else float("nan"),
        "MAE_in_D_P90": round(float(mae_d.quantile(0.90)), 4) if mae_d.notna().any() else float("nan"),
        "MAE_in_D_P95": round(float(mae_d.quantile(0.95)), 4) if mae_d.notna().any() else float("nan"),
        "MFE_in_D_Median": round(float(mfe_d.median()), 4) if mfe_d.notna().any() else float("nan"),
        "MFE_in_D_Mean": round(float(mfe_d.mean()), 4) if mfe_d.notna().any() else float("nan"),
        "MinMarginLevel_Pct": round(min_margin_pct, 2) if math.isfinite(min_margin_pct) else float("nan"),
        "MaxBalDD_USD": round(bal_dd, 2),
        "EstMaxEqDD_SingleSeq_USD": round(est_eq_dd, 2),
        "NetProfit_USD": round(net_profit, 2),
        "GrossProfit_USD": round(gross_profit, 2),
        "GrossLoss_USD": round(gross_loss, 2),
        "ProfitFactor": round(pf, 3) if math.isfinite(pf) else 999.0,
        "BypassedSignals_PassingRule_UpperBound": bypassed_freed,
        "Stops_At_Step3_CensoredPreS4": stops_at_s3,
        "Stops_At_Step4_CensoredPreS5": stops_at_s4,
        "Stops_At_Step5": stops_at_s5,
        "Stops_CensoredBeforeStep5_Count": stops_censored_before_s5,
        "Stops_CensoredBeforeStep5_Pct": round(pct(stops_censored_before_s5, n_stops), 2),
        "Stops_MAE_TruncatedAtCap295Plus": stops_at_cap_295,
    }

    trans = {
        "Build": build_name,
        "S1": s1, "S2": s2, "S3": s3, "S4": s4, "S5": s5, "Stops": n_stops,
        "P_S2_given_S1_Pct": summary["P_S2_given_S1_Pct"],
        "P_S3_given_S2_Pct": summary["P_S3_given_S2_Pct"],
        "P_S4_given_S3_Pct": summary["P_S4_given_S3_Pct"],
        "P_S5_given_S4_Pct": summary["P_S5_given_S4_Pct"],
        "P_Stop_given_S4Plus_Pct": summary["P_Stop_given_S4Plus_Pct"],
        "P_Stop_given_S5_Pct": summary["P_Stop_given_S5_Pct"],
        "MAE_in_D_Median": summary["MAE_in_D_Median"],
        "MAE_in_D_P95": summary["MAE_in_D_P95"],
        "MFE_in_D_Median": summary["MFE_in_D_Median"],
        "Stops_At_Step3_CensoredPreS4": stops_at_s3,
        "Stops_At_Step4_CensoredPreS5": stops_at_s4,
        "Stops_At_Step5": stops_at_s5,
        "Stops_CensoredBeforeStep5_Pct": summary["Stops_CensoredBeforeStep5_Pct"],
    }
    return summary, yearly_df, trans


def run_historical_expected_table(
    n6: pd.DataFrame,
    c2151: pd.DataFrame,
    out_results_dir: pathlib.Path,
) -> dict:
    # Align B1_S0001 (2014.01.03) M15_ADX/DIPlus/DIMinus to direct CopyBuffer (R34B) matching Stage 4 MQ5
    # (RX_Features had NaN on B1_S0001 solely because CopyIndicatorBuffers(MIN_BUFFER_DEPTH=100) skipped M15 on day 1).
    c_eval = c2151.copy()
    n6_op = n6[n6["SetupID"] > 0][["Batch", "SetupID", "M15_ADX", "M15_DIPlus", "M15_DIMinus", "ReferencePrice", "RoundedD"]].copy()
    c_eval = c_eval.merge(n6_op, on=["Batch", "SetupID"], how="left", suffixes=("", "_r34b"))
    for col in ["M15_ADX", "M15_DIPlus", "M15_DIMinus"]:
        c_eval[col] = c_eval[col].combine_first(c_eval[f"{col}_r34b"])
    ref_col = "ReferencePrice_r34b" if "ReferencePrice_r34b" in c_eval.columns else "ReferencePrice"
    rnd_col = "RoundedD_r34b" if "RoundedD_r34b" in c_eval.columns else "RoundedD"
    c_eval["PreEntryRefPrice_Aligned"] = c_eval[ref_col].combine_first(c_eval["FillPrice"])
    c_eval["PreEntryRoundedD_Aligned"] = c_eval[rnd_col].combine_first(c_eval["ATRDistance"])

    c_masks = python_research_masks(
        c_eval,
        rsi_col="Signed_M5_RSISlope5",
        dir_col="Direction",
        m15_adx_col="M15_ADX",
        m15_pdi_col="M15_DIPlus",
        m15_mdi_col="M15_DIMinus",
        m30_slope_col="M30_ADXSlope5",
        rounded_d_col="PreEntryRoundedD_Aligned",
        ref_px_col="PreEntryRefPrice_Aligned",
    )
    n6_merged = n6.assign(M30_Merged=n6["M30_ADXSlope5"].combine_first(n6["CrossRun_d6341_M30_ADXSlope5"]))
    raw_masks_merged = python_research_masks(n6_merged, m30_slope_col="M30_Merged")
    raw_masks_native = python_research_masks(n6, m30_slope_col="M30_ADXSlope5")

    r0_wins = int((c2151["FinalEvent"].astype(str).str.upper() != "STOP").sum())
    summaries = []
    yearly_frames = []
    trans_rows = []

    is_byp = (n6["GateDecision"].astype(str).str.upper() == "BYPASSED").to_numpy()
    byp_r0 = int((is_byp & raw_masks_native["R0_CONTROL"]).sum())
    byp_r3 = int((is_byp & raw_masks_native["R3_S01"]).sum())
    byp_r4 = int((is_byp & raw_masks_native["R4_M15_ADX_ONLY"]).sum())

    for build_name in ["R0_CONTROL", "R1_M14", "R2_M14_NO_DBPS", "R3_S01", "R4_M15_ADX_ONLY"]:
        sub = c_eval[c_masks[build_name]].copy()
        s, ydf, tr = compute_12_metrics_for_subset(
            build_name=build_name,
            comp_df=sub,
            raw_df=n6_merged,
            raw_pass_mask=raw_masks_merged[build_name],
            control_wins=r0_wins,
        )
        if build_name == "R0_CONTROL":
            s["BypassedSignals_PassingRule_UpperBound"] = byp_r0
        elif build_name in ("R1_M14", "R3_S01"):
            s["BypassedSignals_PassingRule_UpperBound"] = byp_r3
        elif build_name in ("R2_M14_NO_DBPS", "R4_M15_ADX_ONLY"):
            s["BypassedSignals_PassingRule_UpperBound"] = byp_r4
        summaries.append(s)
        yearly_frames.append(ydf)
        trans_rows.append(tr)

    sum_df = pd.DataFrame(summaries)
    yr_df = pd.concat(yearly_frames, ignore_index=True)
    tr_df = pd.DataFrame(trans_rows)

    sum_df.to_csv(out_results_dir / "historical_expected_results_summary.csv", index=False)
    yr_df.to_csv(out_results_dir / "historical_expected_results_yearly.csv", index=False)
    tr_df.to_csv(out_results_dir / "historical_expected_step_transitions.csv", index=False)
    return {
        "summary_rows": summaries,
        "step_transitions": trans_rows,
    }


# =============================================================================
# 7. POST-MT5 REAL BACKTEST EVALUATION MODE (--evaluate-mt5-run)
# =============================================================================
def evaluate_mt5_run(
    build_name: str,
    gate_csv: pathlib.Path,
    features_csv: pathlib.Path,
    labels_csv: pathlib.Path,
    control_gate_csv: Optional[pathlib.Path] = None,
    out_json: Optional[pathlib.Path] = None,
) -> dict:
    if build_name not in BUILDS:
        raise ValueError(f"Unknown build {build_name}; choose from {list(BUILDS.keys())}")
    cfg = BUILDS[build_name]

    gate = pd.read_csv(gate_csv)
    feats = pd.read_csv(features_csv)
    lbls = pd.read_csv(labels_csv)

    missing_cols = [c for c in EXPECTED_71_COLS if c not in gate.columns]
    if missing_cols:
        raise RuntimeError(f"Gate CSV missing Stage 4 columns: {missing_cols}")

    mism_active = 0
    mism_cf = {f"R{i}": 0 for i in range(5)}
    for _, row in gate.iterrows():
        bullish = str(row["Direction"]).upper() == "BUY"
        res = mql5_emulated_evaluate_signal(
            mode_id=cfg["mode_id"],
            bullish=bullish,
            rsi_slope=None if pd.isna(row["RSI_M5_Slope5"]) else float(row["RSI_M5_Slope5"]),
            m15_adx=None if pd.isna(row["S4_M15_ADX"]) else float(row["S4_M15_ADX"]),
            m15_pdi=None if pd.isna(row["S4_M15_DIPlus"]) else float(row["S4_M15_DIPlus"]),
            m15_mdi=None if pd.isna(row["S4_M15_DIMinus"]) else float(row["S4_M15_DIMinus"]),
            m30_adx_s1=None if pd.isna(row["S4_M30_ADX_S1"]) else float(row["S4_M30_ADX_S1"]),
            m30_adx_s6=None if pd.isna(row["S4_M30_ADX_S6"]) else float(row["S4_M30_ADX_S6"]),
            raw_d=None if pd.isna(row["S4_PreEntry_RawD"]) else float(row["S4_PreEntry_RawD"]),
            valid_d=(str(row["S4_DBps_Valid"]) == "1"),
            ref_price=None if pd.isna(row["S4_PreEntry_RefPrice"]) else float(row["S4_PreEntry_RefPrice"]),
            digits=2,
            invalid_policy=0,
        )
        logged_would = str(row["WouldAllowIfSlotFree"]).strip()
        if logged_would in ("0", "1") and (logged_would == "1") != res.allow:
            mism_active += 1
        for k, attr in [("R0", "would_pass_r0"), ("R1", "would_pass_r1"), ("R2", "would_pass_r2"),
                        ("R3", "would_pass_r3"), ("R4", "would_pass_r4")]:
            lv = str(row[f"S4_WouldPass_{k}"]).strip()
            if lv in ("0", "1") and (lv == "1") != getattr(res, attr):
                mism_cf[k] += 1

    comp = feats.merge(lbls, on="SetupID", suffixes=("", "_lbl"))
    comp = comp[comp["IsFinalized"] == 1].copy()
    comp["Year"] = pd.to_datetime(comp["Step1FillTime"]).dt.year
    summary, yearly_df, trans = compute_12_metrics_for_subset(
        build_name=build_name,
        comp_df=comp,
        raw_df=gate,
        raw_pass_mask=(gate[f"S4_WouldPass_R{build_name[1]}"].astype(str) == "1").to_numpy(),
    )

    freed_realized = None
    if control_gate_csv is not None:
        ctrl = pd.read_csv(control_gate_csv)
        ctrl_byp_keys = set(
            zip(
                ctrl.loc[ctrl["GateDecision"] == "BYPASSED", "SignalTime"].astype(str),
                ctrl.loc[ctrl["GateDecision"] == "BYPASSED", "Direction"].astype(str),
            )
        )
        opened_keys = gate[gate["SetupID"] > 0].copy()
        opened_keys["Key"] = list(zip(opened_keys["SignalTime"].astype(str), opened_keys["Direction"].astype(str)))
        freed_sids = set(opened_keys.loc[opened_keys["Key"].isin(ctrl_byp_keys), "SetupID"].astype(int))
        freed_comp = comp[comp["SetupID"].isin(freed_sids)]
        freed_realized = {
            "count": int(len(freed_comp)),
            "wins": int((freed_comp["FinalEvent"] != "STOP").sum()),
            "stops": int((freed_comp["FinalEvent"] == "STOP").sum()),
            "net_profit_usd": round(float(freed_comp["FinalProfit"].sum()), 2) if len(freed_comp) > 0 else 0.0,
        }

    result = {
        "build": build_name,
        "gate_csv_rows": int(len(gate)),
        "parity_active_mismatches": mism_active,
        "parity_counterfactual_mismatches": mism_cf,
        "parity_ok": (mism_active == 0 and all(v == 0 for v in mism_cf.values())),
        "metrics_12": summary,
        "step_transitions": trans,
        "yearly": yearly_df.to_dict(orient="records"),
        "concurrency_freed_vs_control": freed_realized,
    }
    if out_json is not None:
        out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


# =============================================================================
# MAIN CLI
# =============================================================================
def main() -> int:
    ap = argparse.ArgumentParser(description="FAM Stage 4 Independent Filter Validator & 12-Metric MT5 Evaluator")
    ap.add_argument("--verify-build", action="store_true", help="Run full pre-MT5 static, parity, synthetic & historical verification")
    ap.add_argument("--stage4-dir", default="FAM_Stage4_MT5_Research_Builds", help="Stage 4 folder path")
    ap.add_argument("--repo-root", default=".", help="Git repository root")
    ap.add_argument("--new6-pkl", default="/tmp/fam_stage3_raw/cache/new6_all_7637.pkl", help="Cached New6 7,637 raw-signal DataFrame")
    ap.add_argument("--comp2151-pkl", default="/tmp/fam_stage3_raw/cache/new6_comp_2151_full.pkl", help="Cached New6 2,151 completed-setup DataFrame")
    ap.add_argument("--evaluate-mt5-run", action="store_true", help="Evaluate real post-MT5 CSV outputs")
    ap.add_argument("--build", choices=list(BUILDS.keys()), help="Build name for --evaluate-mt5-run")
    ap.add_argument("--gate-csv", type=pathlib.Path)
    ap.add_argument("--features-csv", type=pathlib.Path)
    ap.add_argument("--labels-csv", type=pathlib.Path)
    ap.add_argument("--control-gate-csv", type=pathlib.Path, default=None)
    ap.add_argument("--out-json", type=pathlib.Path, default=None)
    args = ap.parse_args()

    if args.evaluate_mt5_run:
        if not (args.build and args.gate_csv and args.features_csv and args.labels_csv):
            ap.error("--evaluate-mt5-run requires --build, --gate-csv, --features-csv, --labels-csv")
        res = evaluate_mt5_run(args.build, args.gate_csv, args.features_csv, args.labels_csv,
                               args.control_gate_csv, args.out_json)
        print(json.dumps(res, indent=2))
        return 0 if res["parity_ok"] else 2

    if args.verify_build:
        repo_root = pathlib.Path(args.repo_root).resolve()
        stage4_dir = (repo_root / args.stage4_dir).resolve()
        out_results = stage4_dir / "results"
        out_results.mkdir(parents=True, exist_ok=True)

        print("=== SUITE A: STATIC MQ5, DIFF & .SET AUDIT ===")
        suite_a = run_static_audit(stage4_dir, repo_root)
        print(f"  Suite A passed: {suite_a['suite_a_passed']} | Hunks: {suite_a['diff_hunk_count']} | Untouched lines: {suite_a['untouched_line_count']}")
        print(f"  Compilation status: {suite_a['compilation_status']}")

        print("=== SUITE B: MQL5-VS-PYTHON PARITY ON NEW6 (7,637 RAW + 2,152 OPENED) ===")
        n6 = pd.read_pickle(args.new6_pkl)
        c2151 = pd.read_pickle(args.comp2151_pkl)
        suite_b, parity_df = run_new6_parity(n6)
        parity_df.to_csv(out_results / "parity_validation_report.csv", index=False)
        print(f"  Suite B passed: {suite_b['suite_b_passed']} | Total evals: {suite_b['total_evaluations']} | Total mismatches: {suite_b['total_mismatches']}")

        print("=== SUITE C: 30 SYNTHETIC EDGE / WARMUP / LOOKAHEAD / ISOLATION TESTS ===")
        suite_c = run_synthetic_tests()
        print(f"  Suite C passed: {suite_c['suite_c_passed']} | Passed: {suite_c['passed_cases']}/{suite_c['total_cases']}")

        print("=== SUITE D: HISTORICAL EXPECTED RESULTS (ALL 5 BUILDS x 12 METRICS) ===")
        suite_d = run_historical_expected_table(n6, c2151, out_results)
        for row in suite_d["summary_rows"]:
            print(
                f"  {row['Build']:16s} | Setups={row['CompletedSetups']:4d} | Wins={row['PreservedWins']:4d} ({row['PreservedWins_PctOfR0']:5.1f}%) "
                f"| Stops={row['Stops']:2d} ({row['StopRate_Pct']:.2f}%) | Net=${row['NetProfit_USD']:+7.2f} | PF={row['ProfitFactor']:5.2f} "
                f"| MaxBalDD=${row['MaxBalDD_USD']:6.2f} | S4+={row['Step4Plus_Rate_Pct']:5.2f}% | S5={row['Step5_Rate_Pct']:4.2f}% "
                f"| CensPreS5={row['Stops_CensoredBeforeStep5_Count']}/{row['Stops']}"
            )

        summary = {
            "overall_passed": bool(suite_a["suite_a_passed"] and suite_b["suite_b_passed"] and suite_c["suite_c_passed"]),
            "suite_a_static": suite_a,
            "suite_b_new6_parity": suite_b,
            "suite_c_synthetic": suite_c,
            "suite_d_historical_expected": suite_d,
        }
        out_json = stage4_dir / "validator" / "validator_output_summary.json"
        out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"\nWrote full validator summary -> {out_json}")
        print(f"OVERALL VALIDATION PASSED: {summary['overall_passed']}")
        return 0 if summary["overall_passed"] else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
