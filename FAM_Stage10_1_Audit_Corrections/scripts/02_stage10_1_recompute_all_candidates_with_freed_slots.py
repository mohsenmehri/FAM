#!/usr/bin/env python3
"""
FAM Stage 10.1 — Script 02: Recompute All 35 Candidates + Baselines WITH Freed Slots Included,
CloseTime-Ordered Balance DD, SignalID-Matched R0 Retention, & Full Unobserved Accounting
==============================================================================================
Covers Independent Audit Items #1, #2, #3, #6 (strict Fail-Closed M5_E200 on D8), & #7.

Outputs in FAM_Stage10_1_Audit_Corrections/results/:
  - 02_stage10_1_primary_all_candidates_with_freed_slots.csv
  - 02_stage10_1_secondary_no_orig_freed_slots.csv
  - 02_stage10_1_top5_reconciliation_and_r0_decomposition.csv
  - 02_stage10_1_unobserved_passing_signals_accounting.csv
  - 02_stage10_1_top5_annual_stability_with_freed_slots.csv
"""

import csv
import gzip
import importlib.util
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage10_1_Audit_Corrections" / "results"
CACHE_PATH = Path("/tmp/stage10_1_audited_cache.json.gz")
S10_S03_PATH = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "scripts" / "03_stage10_candidate_design_and_multicriteria_ranking.py"

_spec = importlib.util.spec_from_file_location("s10_s03_ro", S10_S03_PATH)
s03 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s03)

R0_WINS_DENOM = 1914
R0_STOPS_DENOM = 24

INDEPENDENT_REF_TABLE = {
    "T80_B2_HC4PM30_Plus_SoftEMA20_Gann2":             (1617,  5, 4259.31, 3.394, 629.78),
    "T90_C2_HC4PM30_Plus_SoftEMA21_Gann1":             (1704,  6, 4219.51, 3.018, 687.41),
    "T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1":    (1459,  4, 3663.59, 3.472, 447.64),
    "T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30":    (2008, 11, 3971.13, 2.098, 922.44),
    "T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22": (1945,  9, 4315.38, 2.432, 935.58),
}

TOP5_IDS = list(INDEPENDENT_REF_TABLE.keys())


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


def realized_balance_dd_closetime(comp_trades: List[dict]) -> Tuple[float, float]:
    """Audit Item #2: Strictly ordered by (CloseTime, SignalID)."""
    ordered = sorted(comp_trades, key=lambda r: (r["CloseTime"], r["SignalID"]))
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


def build_strict_failclosed_catalog() -> List[dict]:
    """
    Imports exact Stage 10 candidate rules with ZERO threshold edits, and upgrades any candidate
    using M5_AgainstEMA200_ATR (including D8, B6, C3, D3) to STRICT FAIL-CLOSED S11_M5_E200_Valid.
    """
    cat = s03.build_candidate_catalog()
    # Replace D8 / B6 / C3 / D3 lambdas with explicit fail-closed S11_M5_E200_Valid guards
    for spec in cat:
        cid = spec["CandidateID"]
        if cid == "T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22":
            spec["Fn"] = lambda f: (
                s03.valid_s7(f) and f["S11_M5_E200_Valid"] and s03.dbps_le(f, 26.0) and (
                    (s03.is_orig_band(f) and (s03.hb_core(f) or s03.mild_slp_30_ema(f, 20)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and s03.veto_fullstack(f)))
                    or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and not (f["S7_EMAs_Ag24"] >= 22 and (f["S7_Gann_HTF4_Aligned"] == 0 or f["S11_M5_AgEMA200_ATR"] > 5.0)))
                )
            )
        elif cid == "T80_B6_HC4PM30_NoFS_Plus_SoftEMA20_M5E200":
            spec["Fn"] = lambda f: (
                s03.valid_s7(f) and f["S11_M5_E200_Valid"] and s03.dbps_le(f, 26.0) and (
                    (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)) and (not s03.veto_fullstack(f)))
                    or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S11_M5_AgEMA200_ATR"] <= 3.0)
                )
            )
        elif cid == "T90_C3_HC4PM30_Plus_SoftEMA20_M5E200_3p0":
            spec["Fn"] = lambda f: (
                s03.valid_s7(f) and f["S11_M5_E200_Valid"] and s03.dbps_le(f, 26.0) and (
                    (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
                    or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and f["S7_EMAs_Ag24"] <= 20 and f["S11_M5_AgEMA200_ATR"] <= 3.0)
                )
            )
        elif cid == "T100_D3_HC4PM30_Plus_Soft_NotFS_NotM5E200":
            spec["Fn"] = lambda f: (
                s03.valid_s7(f) and f["S11_M5_E200_Valid"] and s03.dbps_le(f, 26.0) and (
                    (s03.is_orig_band(f) and (s03.hc1_core(f) or s03.exh_ema(f, 20) or s03.mild_slp_30_ema(f, 20)))
                    or (s03.is_relax_band(f, -0.80) and s03.hb_core(f) and (not s03.veto_fullstack(f)) and not (f["S7_EMAs_Ag24"] >= 22 and f["S11_M5_AgEMA200_ATR"] > 4.0))
                )
            )
    return cat


def compute_metrics_row(
    cid: str,
    tier: str,
    family: str,
    num_params: int,
    desc: str,
    eval_scope: str,
    raw_pass_sids: List[int],
    comp_trades: List[dict],
    features: Dict[int, dict],
    observed: Dict[int, dict],
    rollover_sids: Set[int],
    r0_win_sids: Set[int],
    r0_stop_sids: Set[int],
) -> dict:
    # Full 6-bucket accounting of raw_pass_sids (Item #7)
    obs_comp_core = sum(1 for sid in raw_pass_sids if sid in observed and observed[sid]["Complete"] == 1 and observed[sid]["Cohort"] != "FREED_SLOT_FROM_R0_BYPASS")
    obs_comp_fs = sum(1 for sid in raw_pass_sids if sid in observed and observed[sid]["Complete"] == 1 and observed[sid]["Cohort"] == "FREED_SLOT_FROM_R0_BYPASS")
    obs_eot_open = sum(1 for sid in raw_pass_sids if sid in observed and observed[sid]["Complete"] == 0)
    unobs_sids = [sid for sid in raw_pass_sids if sid not in observed]
    unobs_exec_fail = sum(1 for sid in unobs_sids if sid in rollover_sids)
    unobs_bypass = sum(
        1 for sid in unobs_sids
        if sid not in rollover_sids and (
            features[sid]["R0_GateDecision"] == "BYPASSED" or features[sid]["SOFT_GateDecision"] == "BYPASSED"
        )
    )
    unobs_filterspace = len(unobs_sids) - unobs_exec_fail - unobs_bypass
    assert len(raw_pass_sids) == (obs_comp_core + obs_comp_fs + obs_eot_open + unobs_exec_fail + unobs_bypass + unobs_filterspace)

    n = len(comp_trades)
    wins = sum(r["Win"] for r in comp_trades)
    stops = sum(r["Stop"] for r in comp_trades)
    non_stop_losses = n - wins - stops
    s4 = sum(r["S4"] for r in comp_trades)
    s5 = sum(r["S5"] for r in comp_trades)
    stp_s4 = sum(1 for r in comp_trades if r["S4"] == 1 and r["Stop"] == 1)

    # Item #3: True SignalID-matched R0 retention vs new wins/stops
    win_sids = {r["SignalID"] for r in comp_trades if r["Win"] == 1}
    stop_sids = {r["SignalID"] for r in comp_trades if r["Stop"] == 1}
    r0_wins_retained = len(win_sids & r0_win_sids)
    r0_wins_lost = len(r0_win_sids - win_sids)
    new_wins_relax = sum(1 for r in comp_trades if r["Win"] == 1 and r["Band_Relaxed"] == 1 and r["SignalID"] not in r0_win_sids)
    new_wins_fs = sum(1 for r in comp_trades if r["Win"] == 1 and r["Cohort"] == "FREED_SLOT_FROM_R0_BYPASS" and r["SignalID"] not in r0_win_sids)
    new_wins_total = len(win_sids - r0_win_sids)
    assert new_wins_total == new_wins_relax + new_wins_fs

    r0_stops_retained = len(stop_sids & r0_stop_sids)
    r0_stops_eliminated = len(r0_stop_sids - stop_sids)
    new_stops_relax = sum(1 for r in comp_trades if r["Stop"] == 1 and r["Band_Relaxed"] == 1 and r["SignalID"] not in r0_stop_sids)
    new_stops_fs = sum(1 for r in comp_trades if r["Stop"] == 1 and r["Cohort"] == "FREED_SLOT_FROM_R0_BYPASS" and r["SignalID"] not in r0_stop_sids)
    new_stops_total = len(stop_sids - r0_stop_sids)
    assert new_stops_total == new_stops_relax + new_stops_fs

    # All observed Freed Slots in comp_trades (both R0_Bypassed original-band AND R0_Bypassed relaxed-band)
    fs_orig_trades = [r for r in comp_trades if r["Cohort"] == "FREED_SLOT_FROM_R0_BYPASS"]
    fs_all_r0_bypass = [r for r in comp_trades if r["R0_Bypassed"] == 1]

    gp = sum(max(0.0, r["FinalProfit"]) for r in comp_trades)
    gl = sum(max(0.0, -r["FinalProfit"]) for r in comp_trades)
    net = sum(r["FinalProfit"] for r in comp_trades)
    pf = (gp / gl) if gl > 0 else None
    bal_dd, bal_dd_pct = realized_balance_dd_closetime(comp_trades)
    ci_lo, ci_hi = wilson_ci(stops, n)

    maeds = sorted(r["MAED_SetupD"] for r in comp_trades if r["MAED_SetupD"] is not None)
    mfeds = sorted(r["MFED_SetupD"] for r in comp_trades if r["MFED_SetupD"] is not None)
    mls = sorted(r["MinMarginLevel"] for r in comp_trades if r["MinMarginLevel"] is not None and r["MinMarginLevel"] > 0.0)

    r36_ge900 = sum(r["R36_GE900"] for r in comp_trades if r["Stop"] == 1)
    r36_ge3000 = sum(r["R36_GE3000"] for r in comp_trades if r["Stop"] == 1)
    r36_ge10k = sum(r["R36_GE10000"] for r in comp_trades if r["Stop"] == 1)
    r36_eot = sum(r["R36_EOT"] for r in comp_trades if r["Stop"] == 1)
    worst_r36 = max((r["R36_MinGrossLoss"] for r in comp_trades if r["Stop"] == 1), default=0.0)
    sum_r36_loss = sum(r["R36_MinGrossLoss"] for r in comp_trades if r["Stop"] == 1)

    early = [r for r in comp_trades if r["CloseYear"] <= 2020]
    late = [r for r in comp_trades if r["CloseYear"] >= 2021]
    e_net = sum(r["FinalProfit"] for r in early)
    l_net = sum(r["FinalProfit"] for r in late)
    e_stp = sum(r["Stop"] for r in early)
    l_stp = sum(r["Stop"] for r in late)
    e_gp = sum(max(0.0, r["FinalProfit"]) for r in early)
    e_gl = sum(max(0.0, -r["FinalProfit"]) for r in early)
    l_gp = sum(max(0.0, r["FinalProfit"]) for r in late)
    l_gl = sum(max(0.0, -r["FinalProfit"]) for r in late)

    by_year = {y: 0.0 for y in range(2014, 2027)}
    for r in comp_trades:
        by_year[r["CloseYear"]] += r["FinalProfit"]
    pos_years = sum(1 for v in by_year.values() if v > 0.0)
    worst_year = min(by_year, key=by_year.get)

    return {
        "CandidateID": cid,
        "TargetTier": tier,
        "Family": family,
        "NumParams": num_params,
        "EvalScope": eval_scope,
        "RawSignals_Pass": len(raw_pass_sids),
        "Obs_Comp_Core": obs_comp_core,
        "Obs_Comp_FreedSlot_OrigBand": obs_comp_fs,
        "Obs_EOT_Open": obs_eot_open,
        "Unobs_Total": len(unobs_sids),
        "Unobs_ExecFailed_Rollover": unobs_exec_fail,
        "Unobs_ConcurrencyBypass": unobs_bypass,
        "Unobs_FilterSpace_Other": unobs_filterspace,
        "Completed": n,
        "Total_Wins": wins,
        "Total_Wins_Ratio_PctOf_R0": 100.0 * wins / R0_WINS_DENOM,
        "R0_Wins_Retained": r0_wins_retained,
        "True_R0_Win_Retention_Pct": 100.0 * r0_wins_retained / R0_WINS_DENOM,
        "R0_Wins_Lost": r0_wins_lost,
        "New_Wins_Total": new_wins_total,
        "New_Wins_RelaxedBand": new_wins_relax,
        "New_Wins_FreedSlot_OrigBand": new_wins_fs,
        "Stops": stops,
        "NonStopLosses": non_stop_losses,
        "R0_Stops_Retained": r0_stops_retained,
        "R0_Stops_Eliminated": r0_stops_eliminated,
        "New_Stops_RelaxedBand": new_stops_relax,
        "New_Stops_FreedSlot_OrigBand": new_stops_fs,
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
        "MFED_Mean": (sum(mfeds) / len(mfeds)) if mfeds else None,
        "RealizedNet_USD": net,
        "GrossProfit_USD": gp,
        "GrossLoss_USD": gl,
        "PF": pf,
        "BalDD_CloseTime_USD": bal_dd,
        "BalDD_CloseTime_Pct": bal_dd_pct,
        "MinMarginLevel_Lowest_Pct": mls[0] if mls else None,
        "MinMarginLevel_P05_Pct": quantile_sorted(mls, 0.05),
        "MinMarginLevel_Med_Pct": quantile_sorted(mls, 0.50),
        "R36_GE900": r36_ge900,
        "R36_GE3000": r36_ge3000,
        "R36_GE10000": r36_ge10k,
        "R36_EOT": r36_eot,
        "R36_WorstGrossLoss_USD": worst_r36,
        "R36_SumGrossLoss_USD": sum_r36_loss,
        "FreedSlot_OrigBand_Count": len(fs_orig_trades),
        "FreedSlot_OrigBand_Stops": sum(r["Stop"] for r in fs_orig_trades),
        "FreedSlot_OrigBand_Net_USD": sum(r["FinalProfit"] for r in fs_orig_trades),
        "FreedSlot_AllR0Bypass_Count": len(fs_all_r0_bypass),
        "FreedSlot_AllR0Bypass_Stops": sum(r["Stop"] for r in fs_all_r0_bypass),
        "Early14_20_Net": e_net,
        "Early14_20_Stops": e_stp,
        "Early14_20_PF": (e_gp / e_gl) if e_gl > 0 else None,
        "Late21_26_Net": l_net,
        "Late21_26_Stops": l_stp,
        "Late21_26_PF": (l_gp / l_gl) if l_gl > 0 else None,
        "PositiveYears_of_13": pos_years,
        "WorstYear": worst_year,
        "WorstYear_Net_USD": by_year[worst_year],
        "Description": desc,
    }


def score_and_pareto(rows: List[dict]) -> None:
    """Re-compute transparent multi-criteria composite score & tier Pareto frontier."""
    non_ref = [r for r in rows if not r["TargetTier"].startswith("REF_") and not r["TargetTier"].startswith("REAL_")]

    def mm(key: str, higher_better: bool) -> Dict[str, float]:
        vals = [r[key] for r in non_ref if r[key] is not None]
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

    s_wins = mm("Total_Wins", True)
    s_ret = mm("R0_Wins_Retained", True)
    s_stpp = mm("StopPct", False)
    s_s4 = mm("S4Pct", False)
    s_s5 = mm("S5Pct", False)
    s_maed = mm("MAED_Mean", False)
    s_net = mm("RealizedNet_USD", True)
    s_pf = mm("PF", True)
    s_dd = mm("BalDD_CloseTime_USD", False)
    s_r900 = mm("R36_GE900", False)
    s_rwrst = mm("R36_WorstGrossLoss_USD", False)

    for r in rows:
        cid = r["CandidateID"]
        score = (
            14.0 * s_wins[cid]
            + 6.0 * s_ret[cid]
            + 18.0 * s_stpp[cid]
            + 8.0 * s_s4[cid]
            + 6.0 * s_s5[cid]
            + 6.0 * s_maed[cid]
            + 16.0 * s_net[cid]
            + 10.0 * s_pf[cid]
            + 6.0 * s_dd[cid]
            + 6.0 * s_r900[cid]
            + 4.0 * s_rwrst[cid]
            - 50.0 * r["R36_GE10000"]
            - 4.0 * r["FreedSlot_OrigBand_Stops"]
            - (15.0 if (r["Early14_20_Net"] <= 0.0 or r["Late21_26_Net"] <= 0.0) else 0.0)
        )
        r["MultiCriteriaScore_S10_1"] = round(score, 3)

    # Tier Pareto (Total_Wins ↑, StopPct ↓, S4Pct ↓, RealizedNet_USD ↑, BalDD ↓, R36_GE10000 ↓)
    by_tier = defaultdict(list)
    for r in non_ref:
        by_tier[r["TargetTier"]].append(r)
    pareto_ids = set()
    for t_rows in by_tier.values():
        for a in t_rows:
            dominated = False
            for b in t_rows:
                if b["CandidateID"] == a["CandidateID"]:
                    continue
                ge_all = (
                    b["Total_Wins"] >= a["Total_Wins"]
                    and b["StopPct"] <= a["StopPct"]
                    and b["S4Pct"] <= a["S4Pct"]
                    and b["RealizedNet_USD"] >= a["RealizedNet_USD"]
                    and b["BalDD_CloseTime_USD"] <= a["BalDD_CloseTime_USD"]
                    and b["R36_GE10000"] <= a["R36_GE10000"]
                )
                gt_any = (
                    b["Total_Wins"] > a["Total_Wins"]
                    or b["StopPct"] < a["StopPct"]
                    or b["S4Pct"] < a["S4Pct"]
                    or b["RealizedNet_USD"] > a["RealizedNet_USD"]
                    or b["BalDD_CloseTime_USD"] < a["BalDD_CloseTime_USD"]
                    or b["R36_GE10000"] < a["R36_GE10000"]
                )
                if ge_all and gt_any:
                    dominated = True
                    break
            if not dominated:
                pareto_ids.add(a["CandidateID"])
    for r in rows:
        r["IsTierPareto"] = int(r["CandidateID"] in pareto_ids)

    # Overall Rank among the 35 candidates
    ranked_non_ref = sorted(non_ref, key=lambda r: -r["MultiCriteriaScore_S10_1"])
    rank_map = {r["CandidateID"]: i + 1 for i, r in enumerate(ranked_non_ref)}
    for r in rows:
        r["OverallRank_of_35"] = rank_map.get(r["CandidateID"], "")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("[S10.1-02] Loading audited cache & recomputing all 35 candidates + baselines ...")
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features: Dict[int, dict] = {int(k): v for k, v in cache["features"].items()}
    observed: Dict[int, dict] = {int(k): v for k, v in cache["observed"].items()}
    build_exec_sids: Dict[str, List[int]] = cache["build_exec_sids"]
    rollover_sids: Set[int] = set(cache["rollover_sids"])

    r0_win_sids = {sid for sid, r in observed.items() if r["In_R0"] == 1 and r["Complete"] == 1 and r["Win"] == 1}
    r0_stop_sids = {sid for sid, r in observed.items() if r["In_R0"] == 1 and r["Complete"] == 1 and r["Stop"] == 1}
    assert len(r0_win_sids) == R0_WINS_DENOM and len(r0_stop_sids) == R0_STOPS_DENOM

    catalog = build_strict_failclosed_catalog()
    primary_rows: List[dict] = []
    secondary_rows: List[dict] = []

    # 1. Add REAL MT5 EXECUTED BENCHMARKS (exact executed trades of the 6 key real builds!)
    for b_key, cid_lbl, desc in [
        ("S7_R0_CONTROL",   "REAL_MT5_R0_CONTROL",   "Actual executed trades in Machine B S7_R0_CONTROL"),
        ("S7_HC4",          "REAL_MT5_HC4",          "Actual executed trades in Machine B S7_HC4"),
        ("S7_HC6_STEAM",    "REAL_MT5_HC6_STEAM",    "Actual executed trades in Machine B S7_HC6_STEAM"),
        ("S7_HB5",          "REAL_MT5_HB5",          "Actual executed trades in Machine B S7_HB5"),
        ("S7_HHR2",         "REAL_MT5_HHR2",         "Actual executed trades in Machine B S7_HHR2"),
        ("S7_HB5_T01_SOFT", "REAL_MT5_HB5_T01_SOFT", "Actual executed trades in Machine B S7_HB5_T01_SOFT"),
    ]:
        exec_sids = build_exec_sids[b_key]
        comp_exec = [observed[sid] for sid in exec_sids if sid in observed and observed[sid]["Complete"] == 1]
        row = compute_metrics_row(
            cid_lbl, "REAL_MT5_BENCHMARK", "Real_MT5_Executed", 0, desc,
            "REAL_MT5_EXECUTED_TRADE_SET", exec_sids, comp_exec,
            features, observed, rollover_sids, r0_win_sids, r0_stop_sids,
        )
        primary_rows.append(row)

    # 2. Evaluate all 6 Stage 7 rule references + 35 Stage 10 candidates
    for spec in catalog:
        fn = spec["Fn"]
        raw_pass = [sid for sid in range(1, 7638) if fn(features[sid])]
        comp_all = [observed[sid] for sid in raw_pass if sid in observed and observed[sid]["Complete"] == 1]
        comp_no_fs = [r for r in comp_all if r["Cohort"] != "FREED_SLOT_FROM_R0_BYPASS"]

        p_row = compute_metrics_row(
            spec["CandidateID"], spec["TargetTier"], spec["Family"], spec["NumParams"], spec["Description"],
            "HISTORICAL_SUBSET_WITH_FREED_SLOTS_NOT_REAL_MT5", raw_pass, comp_all,
            features, observed, rollover_sids, r0_win_sids, r0_stop_sids,
        )
        s_row = compute_metrics_row(
            spec["CandidateID"], spec["TargetTier"], spec["Family"], spec["NumParams"], spec["Description"],
            "HISTORICAL_SUBSET_EXCL_ORIG_FREED_SLOTS_NOT_REAL_MT5", raw_pass, comp_no_fs,
            features, observed, rollover_sids, r0_win_sids, r0_stop_sids,
        )
        primary_rows.append(p_row)
        secondary_rows.append(s_row)

    score_and_pareto(primary_rows)
    score_and_pareto(secondary_rows)

    # 3. STRICT ASSERTION AGAINST INDEPENDENT AUDIT REFERENCE TABLE (0.00 TOLERANCE!)
    p_by_id = {r["CandidateID"]: r for r in primary_rows}
    s_by_id = {r["CandidateID"]: r for r in secondary_rows}
    reconcil_rows = []
    print("\n=== STAGE 10.1 EXACT RECONCILIATION VS INDEPENDENT REFERENCE TABLE ===")
    for cid, (rw, rs, rnet, rpf, rdd) in INDEPENDENT_REF_TABLE.items():
        r = p_by_id[cid]
        rs_no_fs = s_by_id[cid]
        assert r["Total_Wins"] == rw, f"{cid} Wins mismatch: {r['Total_Wins']} != {rw}"
        assert r["Stops"] == rs, f"{cid} Stops mismatch: {r['Stops']} != {rs}"
        assert abs(r["RealizedNet_USD"] - rnet) < 0.005, f"{cid} Net mismatch: {r['RealizedNet_USD']} != {rnet}"
        assert abs(r["PF"] - rpf) < 0.0005, f"{cid} PF mismatch: {r['PF']} != {rpf}"
        assert abs(r["BalDD_CloseTime_USD"] - rdd) < 0.005, f"{cid} BalDD mismatch: {r['BalDD_CloseTime_USD']} != {rdd}"
        print(f"  OK {cid[:15]:15s}: W={r['Total_Wins']:4d} S={r['Stops']:2d} Net={r['RealizedNet_USD']:7.2f} "
              f"PF={r['PF']:.3f} DD={r['BalDD_CloseTime_USD']:6.2f} | TrueR0Ret={r['R0_Wins_Retained']:4d} ({r['True_R0_Win_Retention_Pct']:.1f}%) "
              f"NewW={r['New_Wins_Total']:3d} | Rank={r['OverallRank_of_35']} Score={r['MultiCriteriaScore_S10_1']:.2f}")
        reconcil_rows.append({
            "CandidateID": cid,
            "AuditRef_Wins": rw, "Recomputed_Wins": r["Total_Wins"],
            "AuditRef_Stops": rs, "Recomputed_Stops": r["Stops"],
            "AuditRef_Net": rnet, "Recomputed_Net": round(r["RealizedNet_USD"], 2),
            "AuditRef_PF": rpf, "Recomputed_PF": round(r["PF"], 3),
            "AuditRef_BalDD": rdd, "Recomputed_BalDD": round(r["BalDD_CloseTime_USD"], 2),
            "ExactMatch_0p00": "PASS",
            "True_R0_Wins_Retained": r["R0_Wins_Retained"],
            "True_R0_Win_Retention_Pct": round(r["True_R0_Win_Retention_Pct"], 2),
            "R0_Wins_Lost": r["R0_Wins_Lost"],
            "New_Wins_RelaxedBand": r["New_Wins_RelaxedBand"],
            "New_Wins_FreedSlot_OrigBand": r["New_Wins_FreedSlot_OrigBand"],
            "New_Wins_Total": r["New_Wins_Total"],
            "Total_Wins_Ratio_PctOf_R0": round(r["Total_Wins_Ratio_PctOf_R0"], 2),
            "R0_Stops_Retained": r["R0_Stops_Retained"],
            "R0_Stops_Eliminated": r["R0_Stops_Eliminated"],
            "New_Stops_RelaxedBand": r["New_Stops_RelaxedBand"],
            "New_Stops_FreedSlot_OrigBand": r["New_Stops_FreedSlot_OrigBand"],
            "S4Pct": round(r["S4Pct"], 3),
            "S5Pct": round(r["S5Pct"], 3),
            "MAED_Mean": round(r["MAED_Mean"], 4),
            "MFED_Med": round(r["MFED_Med"], 4),
            "MinMarginLevel_Lowest_Pct": round(r["MinMarginLevel_Lowest_Pct"], 2),
            "R36_GE900": r["R36_GE900"],
            "R36_GE10000": r["R36_GE10000"],
            "R36_WorstGrossLoss_USD": round(r["R36_WorstGrossLoss_USD"], 2),
            "NoOrigFS_Wins": rs_no_fs["Total_Wins"],
            "NoOrigFS_Stops": rs_no_fs["Stops"],
            "NoOrigFS_Net": round(rs_no_fs["RealizedNet_USD"], 2),
            "NoOrigFS_PF": round(rs_no_fs["PF"], 3),
            "NoOrigFS_BalDD": round(rs_no_fs["BalDD_CloseTime_USD"], 2),
            "Stage10_1_Score_WithFS": r["MultiCriteriaScore_S10_1"],
            "Stage10_1_Rank_of_35_WithFS": r["OverallRank_of_35"],
        })

    write_csv(OUT_DIR / "02_stage10_1_primary_all_candidates_with_freed_slots.csv", primary_rows)
    write_csv(OUT_DIR / "02_stage10_1_secondary_no_orig_freed_slots.csv", secondary_rows)
    write_csv(OUT_DIR / "02_stage10_1_top5_reconciliation_and_r0_decomposition.csv", reconcil_rows)

    # 4. Dedicated Unobserved Passing Signals Accounting Table (Item #7)
    unobs_cols = [
        "CandidateID", "TargetTier", "RawSignals_Pass",
        "Obs_Comp_Core", "Obs_Comp_FreedSlot_OrigBand", "Obs_EOT_Open",
        "Unobs_Total", "Unobs_ExecFailed_Rollover", "Unobs_ConcurrencyBypass", "Unobs_FilterSpace_Other",
    ]
    write_csv(
        OUT_DIR / "02_stage10_1_unobserved_passing_signals_accounting.csv",
        [r for r in primary_rows if r["TargetTier"] != "REAL_MT5_BENCHMARK"],
        fieldnames=unobs_cols,
    )

    # 5. Annual Stability 2014-2026 WITH Freed Slots (by CloseYear) for Top 5 + Real MT5 Benchmarks
    cat_map = {c["CandidateID"]: c["Fn"] for c in catalog}
    annual_rows = []
    annual_targets = [
        ("REAL_MT5_R0_CONTROL",   set(build_exec_sids["S7_R0_CONTROL"])),
        ("REAL_MT5_HC4",          set(build_exec_sids["S7_HC4"])),
        ("REAL_MT5_HC6_STEAM",    set(build_exec_sids["S7_HC6_STEAM"])),
        ("REAL_MT5_HB5",          set(build_exec_sids["S7_HB5"])),
        ("REAL_MT5_HB5_T01_SOFT", set(build_exec_sids["S7_HB5_T01_SOFT"])),
    ] + [
        (cid, {sid for sid in range(1, 7638) if cat_map[cid](features[sid])})
        for cid in TOP5_IDS
    ]
    print("\n=== STAGE 10.1 ANNUAL NET MATRIX (2014–2026, WITH FREED SLOTS, BY CLOSE YEAR) ===")
    hdr = f"{'CandidateID':46s} | " + " ".join(f"{y:6d}" for y in range(2014, 2027)) + " | PosYr"
    print(hdr)
    for lbl, sid_set in annual_targets:
        comp = [observed[s] for s in sid_set if s in observed and observed[s]["Complete"] == 1]
        pos_y = 0
        vals = []
        for y in range(2014, 2027):
            sub = [r for r in comp if r["CloseYear"] == y]
            net = sum(r["FinalProfit"] for r in sub)
            if net > 0:
                pos_y += 1
            vals.append(f"{net:+6.0f}")
            annual_rows.append({
                "CandidateID": lbl, "CloseYear": y,
                "Completed": len(sub),
                "Wins": sum(r["Win"] for r in sub),
                "Stops": sum(r["Stop"] for r in sub),
                "Net_USD": round(net, 2),
                "R36_GE10000": sum(r["R36_GE10000"] for r in sub if r["Stop"] == 1),
            })
        print(f"{lbl:46s} | " + " ".join(vals) + f" | {pos_y:2d}/13")
    write_csv(OUT_DIR / "02_stage10_1_top5_annual_stability_with_freed_slots.csv", annual_rows)

    # Print Top 12 ranked candidates WITH Freed Slots so we see exact impact on ranking!
    ranked = sorted([r for r in primary_rows if r["OverallRank_of_35"] != ""], key=lambda r: r["OverallRank_of_35"])
    print("\n=== TOP 12 RANKED CANDIDATES (STAGE 10.1 WITH FREED SLOTS) ===")
    for r in ranked[:12]:
        print(f"  #{r['OverallRank_of_35']:2d} {r['CandidateID']:48s} Score={r['MultiCriteriaScore_S10_1']:6.2f} "
              f"W={r['Total_Wins']:4d} (RetR0={r['R0_Wins_Retained']:4d}) S={r['Stops']:2d}({r['StopPct']:.2f}%) "
              f"Net={r['RealizedNet_USD']:+7.1f} PF={r['PF']:.2f} DD={r['BalDD_CloseTime_USD']:5.1f} FSs={r['FreedSlot_OrigBand_Stops']}")


if __name__ == "__main__":
    main()
