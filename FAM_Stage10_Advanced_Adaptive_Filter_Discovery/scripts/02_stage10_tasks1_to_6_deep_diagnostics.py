#!/usr/bin/env python3
"""
Stage 10 — Script 02: Deep Diagnostics for Tasks 1–6
=====================================================
Reads /tmp/stage10_master_cache.json.gz produced by Script 01.
Pure Python 3.11 standard library — exact tie-corrected Mann-Whitney U, BH-FDR,
Holm-Bonferroni, Wilson 95% CI, Early (2014-2020) vs Late (2021-2026) splits.
Zero synthetic outcomes for untraded signals.

Outputs written to FAM_Stage10_Advanced_Adaptive_Filter_Discovery/results/:
  - 02_task1_soft_relaxed_band_feature_tests.csv
  - 02_task1_soft_relaxed_strata.csv
  - 02_task2_lost_r0_611_feature_tests.csv
  - 02_task2_lost_r0_recovery_pockets.csv
  - 02_task3_stage7_mechanism_decomposition.csv
  - 02_task4_6tf_directional_matrix.csv
  - 02_task4_divergence_geometry_matrix.csv
  - 02_task5_37_stops_and_4_catastrophic_r36_taxonomy.csv
  - 02_task6_concurrency_and_freed_slot_audit.csv
  - 02_task6_freed_slot_signals_detail.csv
"""

import csv
import gzip
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "results"
CACHE_PATH = Path("/tmp/stage10_master_cache.json.gz")

TFS_6 = ["M1", "M5", "M15", "M30", "H1", "H4"]
BUILD_ORDER = [
    "S7_R0_CONTROL", "S7_R1_REFERENCE", "S7_HC1", "S7_HC4", "S7_HB1", "S7_HB5",
    "S7_HHR2", "S7_HB4_STEAM", "S7_HC6_STEAM", "S7_HB1_NO_DBPS", "S7_HB5_T01_SOFT",
]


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


def mann_whitney_u(x: List[float], y: List[float]) -> Tuple[Optional[float], Optional[float]]:
    """
    Two-sided tie-corrected Mann-Whitney U test.
    Returns (AUC_x_gt_y, two_sided_p_value) using exact normal approx with tie & continuity correction.
    """
    nx, ny = len(x), len(y)
    if nx < 3 or ny < 5:
        return None, None
    tagged = [(v, 0) for v in x] + [(v, 1) for v in y]
    tagged.sort(key=lambda t: t[0])
    n = nx + ny
    rank_sum_x = 0.0
    tie_term = 0.0
    i = 0
    while i < n:
        j = i + 1
        while j < n and tagged[j][0] == tagged[i][0]:
            j += 1
        t = j - i
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            if tagged[k][1] == 0:
                rank_sum_x += avg_rank
        if t > 1:
            tie_term += t * (t * t - 1)
        i = j
    u_x = rank_sum_x - nx * (nx + 1) / 2.0
    auc = u_x / (nx * ny)
    mu = 0.5 * nx * ny
    var = (nx * ny / 12.0) * ((n + 1.0) - tie_term / (n * (n - 1.0)))
    if var <= 0.0:
        return auc, 1.0
    z = (abs(u_x - mu) - 0.5) / math.sqrt(var)
    z = max(0.0, z)
    p = math.erfc(z / math.sqrt(2.0))
    return auc, min(1.0, max(0.0, p))


def bh_fdr(pvals: List[Optional[float]]) -> List[Optional[float]]:
    valid = [(i, p) for i, p in enumerate(pvals) if p is not None and math.isfinite(p)]
    out: List[Optional[float]] = [None] * len(pvals)
    if not valid:
        return out
    valid.sort(key=lambda t: t[1])
    m = len(valid)
    q_sorted = [0.0] * m
    running_min = 1.0
    for rank_idx in range(m - 1, -1, -1):
        rank = rank_idx + 1
        val = valid[rank_idx][1] * m / rank
        running_min = min(running_min, val)
        q_sorted[rank_idx] = min(1.0, max(0.0, running_min))
    for (orig_i, _), q in zip(valid, q_sorted):
        out[orig_i] = q
    return out


def holm_bonferroni(pvals: List[Optional[float]]) -> List[Optional[float]]:
    valid = [(i, p) for i, p in enumerate(pvals) if p is not None and math.isfinite(p)]
    out: List[Optional[float]] = [None] * len(pvals)
    if not valid:
        return out
    valid.sort(key=lambda t: t[1])
    m = len(valid)
    running_max = 0.0
    for rank_idx, (orig_i, p) in enumerate(valid):
        val = p * (m - rank_idx)
        running_max = max(running_max, val)
        out[orig_i] = min(1.0, max(0.0, running_max))
    return out


def quantile_sorted(xs: List[float], q: float) -> Optional[float]:
    if not xs:
        return None
    idx = q * (len(xs) - 1)
    lo = int(math.floor(idx))
    hi = min(len(xs) - 1, lo + 1)
    return xs[lo] + (idx - lo) * (xs[hi] - xs[lo])


def eval_subset(obs_list: List[dict]) -> dict:
    comp = [r for r in obs_list if r["Complete"] == 1]
    n = len(comp)
    wins = sum(r["Win"] for r in comp)
    stops = sum(r["Stop"] for r in comp)
    non_stop_losses = sum(1 for r in comp if (r["Win"] == 0 and r["Stop"] == 0))
    s4 = sum(r["S4"] for r in comp)
    s5 = sum(r["S5"] for r in comp)
    stp_s4 = sum(1 for r in comp if r["S4"] == 1 and r["Stop"] == 1)
    gp = sum(max(0.0, r["FinalProfit"]) for r in comp)
    gl = sum(max(0.0, -r["FinalProfit"]) for r in comp)
    net = sum(r["FinalProfit"] for r in comp)
    maeds = sorted(r["MAED_SetupD"] for r in comp if r["MAED_SetupD"] is not None)
    mfeds = sorted(r["MFED_SetupD"] for r in comp if r["MFED_SetupD"] is not None)
    ci_lo, ci_hi = wilson_ci(stops, n)
    r36_ge900 = sum(r["R36_GE900"] for r in comp if r["Stop"] == 1)
    r36_ge3000 = sum(r["R36_GE3000"] for r in comp if r["Stop"] == 1)
    r36_ge10k = sum(r["R36_GE10000"] for r in comp if r["Stop"] == 1)
    r36_eot = sum(r["R36_EOT"] for r in comp if r["Stop"] == 1)
    worst_r36 = max((r["R36_MinGrossLoss"] for r in comp if r["Stop"] == 1), default=0.0)

    early = [r for r in comp if r["Year"] <= 2020]
    late = [r for r in comp if r["Year"] >= 2021]
    early_net = sum(r["FinalProfit"] for r in early)
    late_net = sum(r["FinalProfit"] for r in late)
    early_stops = sum(r["Stop"] for r in early)
    late_stops = sum(r["Stop"] for r in late)
    early_wins = sum(r["Win"] for r in early)
    late_wins = sum(r["Win"] for r in late)

    return {
        "Opened": len(obs_list),
        "Completed": n,
        "ProfitWins": wins,
        "Stops": stops,
        "NonStopLosses": non_stop_losses,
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
        "PF": (gp / gl) if gl > 0 else None,
        "R36_GE900": r36_ge900,
        "R36_GE3000": r36_ge3000,
        "R36_GE10000": r36_ge10k,
        "R36_EOT": r36_eot,
        "R36_WorstGrossLoss_USD": worst_r36,
        "Early14_20_Wins": early_wins,
        "Early14_20_Stops": early_stops,
        "Early14_20_Net": early_net,
        "Late21_26_Wins": late_wins,
        "Late21_26_Stops": late_stops,
        "Late21_26_Net": late_net,
    }


def scan_features(
    obs_list: List[dict],
    features: Dict[int, dict],
    numeric_cols: List[str],
    cohort_name: str,
) -> List[dict]:
    comp = [r for r in obs_list if r["Complete"] == 1]
    stops = [r for r in comp if r["Stop"] == 1]
    wins = [r for r in comp if r["Win"] == 1]
    stops_e = [r for r in stops if r["Year"] <= 2020]
    wins_e = [r for r in wins if r["Year"] <= 2020]
    stops_l = [r for r in stops if r["Year"] >= 2021]
    wins_l = [r for r in wins if r["Year"] >= 2021]

    rows = []
    for col in numeric_cols:
        xs = [float(features[r["SignalID"]][col]) for r in stops if features[r["SignalID"]].get(col) is not None]
        ys = [float(features[r["SignalID"]][col]) for r in wins if features[r["SignalID"]].get(col) is not None]
        auc, pval = mann_whitney_u(xs, ys)
        xs_e = [float(features[r["SignalID"]][col]) for r in stops_e if features[r["SignalID"]].get(col) is not None]
        ys_e = [float(features[r["SignalID"]][col]) for r in wins_e if features[r["SignalID"]].get(col) is not None]
        auc_e, _ = mann_whitney_u(xs_e, ys_e)
        xs_l = [float(features[r["SignalID"]][col]) for r in stops_l if features[r["SignalID"]].get(col) is not None]
        ys_l = [float(features[r["SignalID"]][col]) for r in wins_l if features[r["SignalID"]].get(col) is not None]
        auc_l, _ = mann_whitney_u(xs_l, ys_l)
        same_dir = (
            auc is not None and auc_e is not None and auc_l is not None
            and ((auc_e - 0.5) * (auc_l - 0.5) > 0)
        )
        rows.append({
            "Cohort": cohort_name,
            "Feature": col,
            "N_Stop": len(xs),
            "N_Win": len(ys),
            "Median_Stop": statistics.median(xs) if xs else None,
            "Median_Win": statistics.median(ys) if ys else None,
            "Mean_Stop": (sum(xs) / len(xs)) if xs else None,
            "Mean_Win": (sum(ys) / len(ys)) if ys else None,
            "AUC_Stop": auc,
            "Abs_AUC_Dev": abs(auc - 0.5) if auc is not None else None,
            "Nominal_p": pval,
            "Early14_20_Stops": len(xs_e),
            "Early14_20_AUC": auc_e,
            "Late21_26_Stops": len(xs_l),
            "Late21_26_AUC": auc_l,
            "EarlyLate_SameDirection": int(same_dir),
        })
    pvals = [r["Nominal_p"] for r in rows]
    qs = bh_fdr(pvals)
    holms = holm_bonferroni(pvals)
    for r, q, h in zip(rows, qs, holms):
        r["BH_FDR_q"] = q
        r["Holm_p"] = h
    rows.sort(key=lambda r: -(r["Abs_AUC_Dev"] if r["Abs_AUC_Dev"] is not None else -1.0))
    return rows


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("[02] Loading cached master dataset from Script 01 ...")
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features = {int(k): v for k, v in cache["features"].items()}
    observed = {int(k): v for k, v in cache["observed"].items()}
    trades_by_build = {b: {int(k): v for k, v in td.items()} for b, td in cache["trades_by_build"].items()}
    sg_gate = {b: {int(k): v for k, v in gm.items()} for b, gm in cache["sg_gate_by_build"].items()}

    # Identify all strictly pre-entry numeric feature columns (exclude identifiers, concurrency, counterfactuals, metadata)
    skip_prefixes = ("S7_WouldPass_", "R0_", "SOFT_", "HB5_")
    skip_exact = {
        "SignalID", "SignalTime", "DecisionTime", "Year", "Month", "Direction", "DirSign",
        "RSI_M5_Valid", "S4_M15_Valid", "S4_M30_Valid", "S4_DBps_Valid", "S7_EMAs_Valid",
        "S7_HTF_E200_Valid", "S7_H4_Valid", "S7_Gann_HTF4_Valid", "DI_Valid",
    }
    sample_ft = features[100]
    numeric_cols = sorted(
        k for k, v in sample_ft.items()
        if k not in skip_exact
        and not k.startswith(skip_prefixes)
        and isinstance(v, (int, float))
        and not isinstance(v, bool)
    )
    print(f"[02] Pre-entry numeric features scanned: {len(numeric_cols)}")

    all_obs = list(observed.values())
    r0_obs = [r for r in all_obs if r["In_R0"] == 1]
    soft_obs = [r for r in all_obs if r["In_SOFT"] == 1]
    soft_rel = [r for r in all_obs if r["Cohort"] == "SOFT_RELAXED_BAND"]
    r0_rem = [r for r in all_obs if r["Cohort"] == "R0_REMOVED_BY_SOFT"]
    r0_rem_hb5fail = [r for r in r0_rem if features[r["SignalID"]]["SOFT_RejectReason"] == "HB5_CORE_FAIL"]

    assert len(soft_rel) == 840 and len(r0_rem) == 611 and len(r0_rem_hb5fail) == 546

    # =========================================================================
    # TASK 1: Complete Anatomy of the 840 New T01_SOFT Trades (816 Wins vs 11 Stops)
    # =========================================================================
    print("[02] Task 1: Scanning 840 SOFT_relaxed_band trades (816 wins vs 11 stops)...")
    t1_feats = scan_features(soft_rel, features, numeric_cols, "SOFT_RELAXED_BAND_840")
    write_csv(OUT_DIR / "02_task1_soft_relaxed_band_feature_tests.csv", t1_feats)

    def ft_of(r: dict) -> dict:
        return features[r["SignalID"]]

    t1_strata_defs: List[Tuple[str, Callable[[dict], bool]]] = [
        ("ALL_SOFT_RELAXED_840", lambda f: True),
        ("EMA24_LE_18", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 18),
        ("EMA24_LE_20", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("EMA24_LE_21", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 21),
        ("EMA24_GT_20", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] > 20),
        ("EMA24_GE_22", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] >= 22),
        ("Gann_HTF4_GE_1", lambda f: f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 1),
        ("Gann_HTF4_GE_2", lambda f: f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 2),
        ("Gann_HTF4_EQ_0", lambda f: f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] == 0),
        ("E200_LE_2", lambda f: f["S7_HTF_PriceAgEMA200"] is not None and f["S7_HTF_PriceAgEMA200"] <= 2),
        ("E200_LE_3", lambda f: f["S7_HTF_PriceAgEMA200"] is not None and f["S7_HTF_PriceAgEMA200"] <= 3),
        ("E200_EQ_4", lambda f: f["S7_HTF_PriceAgEMA200"] is not None and f["S7_HTF_PriceAgEMA200"] == 4),
        ("DI_Ag_LE_4", lambda f: f["DI_AgainstCount"] is not None and f["DI_AgainstCount"] <= 4),
        ("M5_AgEMA200_LE_3p0", lambda f: f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 3.0),
        ("M5_AgEMA200_LE_2p5", lambda f: f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 2.5),
        ("EMA24_LE_20_AND_Gann_GE_1", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 1),
        ("EMA24_LE_21_AND_Gann_GE_1", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 1),
        ("EMA24_LE_21_AND_M5E200_LE_3p0", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 21 and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 3.0),
        ("EMA24_LE_20_AND_M5E200_LE_3p0", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20 and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 3.0),
        ("NOT_FullStack_EMA22_E200_4", lambda f: not (f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] is not None and f["S7_HTF_PriceAgEMA200"] >= 3)),
        ("NOT_FullStack_EMA22_AND_Gann0", lambda f: not (f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] >= 22 and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] == 0)),
        ("RSI_Band_-1p3185_to_-1p00", lambda f: f["RSI_M5_Slope5"] is not None and f["RSI_M5_Slope5"] <= -1.00),
        ("RSI_Band_-1p00_to_-0p80", lambda f: f["RSI_M5_Slope5"] is not None and f["RSI_M5_Slope5"] > -1.00),
        ("RSI_LE_-1p00_AND_EMA24_LE_20", lambda f: f["RSI_M5_Slope5"] is not None and f["RSI_M5_Slope5"] <= -1.00 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("EMA24_LE_20_AND_Gann_GE_1_AND_M5E200_LE_3p5", lambda f: f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 1 and f["M5_AgainstEMA200_ATR"] is not None and f["M5_AgainstEMA200_ATR"] <= 3.5),
        ("HC1_core_inside_SOFT_relaxed", lambda f: f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and (f["S4_M15_DIAligned"] >= 0.0 or f["S4_M30_ADXSlope5"] <= 0.50)),
        ("HC1_core_AND_EMA24_LE_20_inside_SOFT_relaxed", lambda f: f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and (f["S4_M15_DIAligned"] >= 0.0 or f["S4_M30_ADXSlope5"] <= 0.50) and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HC1_core_AND_Gann_GE_1_AND_EMA24_LE_21", lambda f: f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and (f["S4_M15_DIAligned"] >= 0.0 or f["S4_M30_ADXSlope5"] <= 0.50) and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 21 and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 1),
    ]
    t1_strata_rows = []
    for name, fn in t1_strata_defs:
        sub = [r for r in soft_rel if fn(ft_of(r))]
        t1_strata_rows.append({"Stratum": name, **eval_subset(sub)})
    write_csv(OUT_DIR / "02_task1_soft_relaxed_strata.csv", t1_strata_rows)

    # =========================================================================
    # TASK 2: Recovery Feasibility of the 582 Lost R0 Wins (ALL 611 Removed Setups!)
    # =========================================================================
    print("[02] Task 2: Scanning ALL 611 R0_removed_by_SOFT trades (582 wins + 19 stops + 10 losses)...")
    t2_feats_all = scan_features(r0_rem, features, numeric_cols, "R0_REMOVED_ALL_611")
    t2_feats_hb5 = scan_features(r0_rem_hb5fail, features, numeric_cols, "R0_REMOVED_HB5_CORE_FAIL_546")
    write_csv(OUT_DIR / "02_task2_lost_r0_611_feature_tests.csv", t2_feats_all + t2_feats_hb5)

    t2_pocket_defs: List[Tuple[str, Callable[[dict], bool]]] = [
        ("ALL_R0_REMOVED_611", lambda f: True),
        ("Reason_HB5_CORE_FAIL_546", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL"),
        ("Reason_DBPS_GT_26_only_32", lambda f: f["SOFT_RejectReason"] == "DBPS_GT_26"),
        ("Reason_DBPS_AND_HB5FAIL_13", lambda f: f["SOFT_RejectReason"] == "DBPS_GT_26|HB5_CORE_FAIL"),
        ("Reason_CONCURRENCY_20", lambda f: f["SOFT_GateDecision"] == "BYPASSED"),
        ("HHR2_WouldPass_inside_611", lambda f: f["S7_WouldPass_HHR2"] == 1),
        ("HB5Fail_AND_EMA24_LE_18", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 18),
        ("HB5Fail_AND_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HB5Fail_AND_EMA24_GT_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] > 20),
        ("HB5Fail_AND_E200_LE_2", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_HTF_PriceAgEMA200"] is not None and f["S7_HTF_PriceAgEMA200"] <= 2),
        ("HB5Fail_AND_E200_EQ_0", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_HTF_PriceAgEMA200"] is not None and f["S7_HTF_PriceAgEMA200"] == 0),
        ("HB5Fail_AND_Gann_HTF4_GE_2", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 2),
        ("HB5Fail_AND_M15Ag_LE_30", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0),
        ("HB5Fail_AND_M15Ag_GT_30", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M15_ADX_AgainstOnly"] > 30.0),
        ("HB5Fail_AND_M15Ag_LE_30_AND_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HB5Fail_AND_M15Ag_LE_30_AND_EMA24_LE_18", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 18),
        ("HB5Fail_AND_M15Ag_LE_30_AND_M30Sl_LE_1p2", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S4_M30_ADXSlope5"] <= 1.20),
        ("HB5Fail_AND_M15Ag_LE_30_AND_M30Sl_LE_1p2_AND_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S4_M30_ADXSlope5"] <= 1.20 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HB5Fail_AND_M30Sl_LE_0p5_AND_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M30_Valid"] and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HB5Fail_AND_M15Ag_38to45_M30Sl_LE_0p5_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S4_M15_Valid"] and f["S4_M30_Valid"] and 38.0 < f["S4_M15_ADX_AgainstOnly"] <= 45.0 and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HB5Fail_AND_EMA24_LE_16_AND_Gann_GE_2", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 16 and f["S7_Gann_HTF4_Aligned"] is not None and f["S7_Gann_HTF4_Aligned"] >= 2),
        ("HB5Fail_AND_H4Ag_LE_15_AND_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["S7_H4_Valid"] and f["S7_H4_ADX_AgainstOnly"] <= 15.0 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("HB5Fail_AND_DI_Ag_LE_4_AND_EMA24_LE_20", lambda f: f["SOFT_RejectReason"] == "HB5_CORE_FAIL" and f["DI_AgainstCount"] is not None and f["DI_AgainstCount"] <= 4 and f["S7_EMAs_Ag24"] is not None and f["S7_EMAs_Ag24"] <= 20),
        ("DBPS_26_to_35_AND_HB5_Core", lambda f: f["SOFT_RejectReason"] == "DBPS_GT_26" and f["S4_PreEntry_D_bps"] is not None and f["S4_PreEntry_D_bps"] <= 35.0),
    ]
    t2_pockets_rows = []
    for name, fn in t2_pocket_defs:
        sub = [r for r in r0_rem if fn(ft_of(r))]
        t2_pockets_rows.append({"RecoveryPocket": name, **eval_subset(sub)})
    write_csv(OUT_DIR / "02_task2_lost_r0_recovery_pockets.csv", t2_pockets_rows)

    # =========================================================================
    # TASK 3: Atomic Mechanism Decomposition of HC4, HC6_STEAM, HB5, HHR2, T01_SOFT
    # =========================================================================
    print("[02] Task 3: Atomic decomposition of HC4, HC6_STEAM, HB5, HHR2, T01_SOFT ...")
    def hc1_core(f: dict) -> bool:
        return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 30.0 and (f["S4_M15_DIAligned"] >= 0.0 or f["S4_M30_ADXSlope5"] <= 0.50))

    def exh_ema20(f: dict) -> bool:
        return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S7_EMAs_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 38.0 and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_EMAs_Ag24"] <= 20)

    def hb_m15_38_hiema(f: dict) -> bool:
        return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S7_EMAs_Valid"] and 30.0 < f["S4_M15_ADX_AgainstOnly"] <= 38.0 and f["S4_M30_ADXSlope5"] <= 0.50 and f["S7_EMAs_Ag24"] > 20)

    def hb_mild_slp(f: dict) -> bool:
        return bool(f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_M15_ADX_AgainstOnly"] <= 20.0 and 0.50 < f["S4_M30_ADXSlope5"] <= 1.20 and f["S4_M15_DIAligned"] < 0.0)

    def steam_p(f: dict) -> bool:
        return bool(f["S7_EMAs_Valid"] and f["S7_H4_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 23 and f["S7_H4_ADX_AgainstOnly"] >= 20.0 and f["S7_HTF_PriceAgEMA200"] >= 3)

    def steam_g(f: dict) -> bool:
        return bool(f["S7_EMAs_Valid"] and f["S7_H4_Valid"] and f["S7_Gann_HTF4_Valid"] and f["S7_EMAs_Ag24"] >= 23 and f["S7_H4_ADX_AgainstOnly"] >= 20.0 and f["S7_Gann_HTF4_Aligned"] <= 1)

    def steam_fullstack(f: dict) -> bool:
        return bool(f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_Gann_HTF4_Valid"] and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0)

    def steam_ema23_e200_3(f: dict) -> bool:
        return bool(f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 23 and f["S7_HTF_PriceAgEMA200"] >= 3)

    def dbps_ok(f: dict, lim: float) -> bool:
        return bool(f["S4_DBps_Valid"] and f["S4_PreEntry_D_bps"] <= lim)

    mech_slices = [
        ("ORIG_01_HC1_Core_DBps22", r0_obs, lambda f: dbps_ok(f, 22.0) and hc1_core(f)),
        ("ORIG_02_HC4_ExhEMA20_AddOn_over_HC1", r0_obs, lambda f: dbps_ok(f, 22.0) and (not hc1_core(f)) and exh_ema20(f)),
        ("ORIG_03_HB5_M15_30to38_EMAgt20_AddOn", r0_obs, lambda f: dbps_ok(f, 22.0) and (not hc1_core(f)) and hb_m15_38_hiema(f)),
        ("ORIG_04_HB5_MildSlp_AddOn_over_HC1", r0_obs, lambda f: dbps_ok(f, 22.0) and (not hc1_core(f)) and hb_mild_slp(f)),
        ("ORIG_05_HB5_DBps_22to26_AddOn", r0_obs, lambda f: f["S4_DBps_Valid"] and 22.0 < f["S4_PreEntry_D_bps"] <= 26.0 and f["S7_WouldPass_HB5"] == 1),
        ("ORIG_06_HHR2_Extra_over_HB5", r0_obs, lambda f: f["S7_WouldPass_HHR2"] == 1 and f["S7_WouldPass_HB5"] == 0),
        ("ORIG_07_R0_Rejected_By_HHR2_AND_HB5", r0_obs, lambda f: f["S7_WouldPass_HHR2"] == 0 and f["S7_WouldPass_HB5"] == 0),
        ("ORIG_VETO_SteamP_Inside_HB5", r0_obs, lambda f: f["S7_WouldPass_HB5"] == 1 and steam_p(f)),
        ("ORIG_VETO_SteamG_Inside_HB5", r0_obs, lambda f: f["S7_WouldPass_HB5"] == 1 and steam_g(f)),
        ("ORIG_VETO_FullStack_EMA22_E200_4_Gann0_Inside_HB5", r0_obs, lambda f: f["S7_WouldPass_HB5"] == 1 and steam_fullstack(f)),
        ("ORIG_VETO_EMA23_E200_3_Inside_HB5", r0_obs, lambda f: f["S7_WouldPass_HB5"] == 1 and steam_ema23_e200_3(f)),
        ("ORIG_VETO_FullStack_OR_SteamP_Inside_HB5", r0_obs, lambda f: f["S7_WouldPass_HB5"] == 1 and (steam_fullstack(f) or steam_p(f))),
        ("RELAX_01_All_SOFT_Relaxed_840", soft_rel, lambda f: True),
        ("RELAX_02_EMA24_LE_20", soft_rel, lambda f: f["S7_EMAs_Valid"] and f["S7_EMAs_Ag24"] <= 20),
        ("RELAX_03_EMA24_GT_20", soft_rel, lambda f: f["S7_EMAs_Valid"] and f["S7_EMAs_Ag24"] > 20),
        ("RELAX_VETO_SteamP", soft_rel, lambda f: steam_p(f)),
        ("RELAX_VETO_FullStack_EMA22_E200_4_Gann0", soft_rel, lambda f: steam_fullstack(f)),
        ("RELAX_VETO_EMA23_E200_3", soft_rel, lambda f: steam_ema23_e200_3(f)),
        ("RELAX_KEEP_Not_FullStack_AND_Not_SteamP", soft_rel, lambda f: not (steam_fullstack(f) or steam_p(f))),
        ("RELAX_KEEP_Not_EMA22_E200_3", soft_rel, lambda f: not (f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] >= 3)),
        ("RELAX_KEEP_EMA24_LE_20_AND_Gann_GE_1", soft_rel, lambda f: f["S7_EMAs_Valid"] and f["S7_Gann_HTF4_Valid"] and f["S7_EMAs_Ag24"] <= 20 and f["S7_Gann_HTF4_Aligned"] >= 1),
        ("ALL_OBS_2824_VETO_FullStack_EMA22_E200_4_Gann0", all_obs, lambda f: steam_fullstack(f)),
        ("ALL_OBS_2824_VETO_EMA22_AND_E200_GE3", all_obs, lambda f: f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] >= 3),
        ("ALL_OBS_2824_VETO_EMA23_AND_E200_GE3", all_obs, lambda f: steam_ema23_e200_3(f)),
        ("ALL_OBS_2824_VETO_SteamP_Original_HC6", all_obs, lambda f: steam_p(f)),
    ]
    t3_rows = []
    for name, pool, fn in mech_slices:
        sub = [r for r in pool if fn(ft_of(r))]
        t3_rows.append({"MechanismSlice": name, **eval_subset(sub)})
    write_csv(OUT_DIR / "02_task3_stage7_mechanism_decomposition.csv", t3_rows)

    # =========================================================================
    # TASK 4: 6-Timeframe Directional Matrix & Divergence Geometry Matrix
    # =========================================================================
    print("[02] Task 4: Computing 6-TF directional EMA/ADX/DI/RSI/Gann/BB + Divergence Geometry matrices...")
    tf_families = [
        "EMA_AgCnt4", "EMAStackAgainst3", "AgainstEMA20_ATR", "AgainstEMA50_ATR",
        "AgainstEMA100_ATR", "AgainstEMA200_ATR", "EMAFan200vs20_ATR",
        "ADX", "AgainstDI", "ADXAgainst", "SignedRSI", "SignedRSISlope5",
        "Gann_FanAligned", "Gann_AboveAligned", "Gann_Against1x1_ATR",
        "AgainstBB_Z", "ATRbps",
    ]
    t4_rows = []
    cohorts_for_t4 = [
        ("ALL_OBSERVED_2824", all_obs),
        ("R0_1976", r0_obs),
        ("SOFT_RELAXED_840", soft_rel),
        ("R0_REMOVED_611", r0_rem),
    ]
    for cname, pool in cohorts_for_t4:
        comp = [r for r in pool if r["Complete"] == 1]
        stp = [r for r in comp if r["Stop"] == 1]
        win = [r for r in comp if r["Win"] == 1]
        stp_e = [r for r in stp if r["Year"] <= 2020]
        win_e = [r for r in win if r["Year"] <= 2020]
        stp_l = [r for r in stp if r["Year"] >= 2021]
        win_l = [r for r in win if r["Year"] >= 2021]
        for fam in tf_families:
            for tf in TFS_6:
                col = f"{tf}_{fam}"
                xs = [float(features[r["SignalID"]][col]) for r in stp if features[r["SignalID"]].get(col) is not None]
                ys = [float(features[r["SignalID"]][col]) for r in win if features[r["SignalID"]].get(col) is not None]
                auc, pv = mann_whitney_u(xs, ys)
                ae, _ = mann_whitney_u(
                    [float(features[r["SignalID"]][col]) for r in stp_e if features[r["SignalID"]].get(col) is not None],
                    [float(features[r["SignalID"]][col]) for r in win_e if features[r["SignalID"]].get(col) is not None],
                )
                al, _ = mann_whitney_u(
                    [float(features[r["SignalID"]][col]) for r in stp_l if features[r["SignalID"]].get(col) is not None],
                    [float(features[r["SignalID"]][col]) for r in win_l if features[r["SignalID"]].get(col) is not None],
                )
                t4_rows.append({
                    "Cohort": cname,
                    "Family": fam,
                    "TF": tf,
                    "Feature": col,
                    "N_Stop": len(xs),
                    "N_Win": len(ys),
                    "Median_Stop": statistics.median(xs) if xs else None,
                    "Median_Win": statistics.median(ys) if ys else None,
                    "AUC_Stop": auc,
                    "Nominal_p": pv,
                    "Early_AUC": ae,
                    "Late_AUC": al,
                    "EarlyLate_Consistent": int(ae is not None and al is not None and (ae - 0.5) * (al - 0.5) > 0),
                })
    t4_qs = bh_fdr([r["Nominal_p"] for r in t4_rows])
    for r, q in zip(t4_rows, t4_qs):
        r["BH_FDR_q"] = q
    write_csv(OUT_DIR / "02_task4_6tf_directional_matrix.csv", t4_rows)

    div_cols = [c for c in numeric_cols if c.startswith("Div_")]
    t4_div_rows = []
    for cname, pool in cohorts_for_t4:
        t4_div_rows.extend(scan_features(pool, features, div_cols, cname))
    write_csv(OUT_DIR / "02_task4_divergence_geometry_matrix.csv", t4_div_rows)

    # =========================================================================
    # TASK 5: Clinical Taxonomy of ALL 37 Unique Stops & The 4 >=$10k R36 Paths
    # =========================================================================
    print("[02] Task 5: Clinical taxonomy of all 37 unique stops & 4 catastrophic >=$10k R36 paths...")
    stops_37 = [r for r in all_obs if r["Stop"] == 1]
    non_stops = [r for r in all_obs if r["Complete"] == 1 and r["Stop"] == 0]
    assert len(stops_37) == 37

    stops_37.sort(key=lambda r: -r["R36_MinGrossLoss"])
    t5_rows = []
    for r in stops_37:
        f = ft_of(r)
        # Assign structural stop regime taxonomy strictly from pre-entry features
        ema24 = f["S7_EMAs_Ag24"]
        e200 = f["S7_HTF_PriceAgEMA200"]
        gann4 = f["S7_Gann_HTF4_Aligned"]
        dbps = f["S4_PreEntry_D_bps"]
        if ema24 is not None and ema24 >= 22 and e200 == 4 and gann4 == 0:
            regime = "A_FULL_STACK_STEAMROLLER_E24ge22_E200eq4_Gann0"
        elif ema24 is not None and ema24 >= 22 and (e200 is not None and e200 >= 3):
            regime = "B_HEAVY_EMA_STACK_E24ge22_E200ge3"
        elif dbps is not None and dbps > 26.0:
            regime = "C_HIGH_VOL_LARGE_D_DBPS_GT26"
        elif ema24 is not None and ema24 <= 12 and (e200 is not None and e200 <= 1):
            regime = "D_ALIGNED_REGIME_SHOCK_NOISE"
        else:
            regime = "E_INTERMEDIATE_TRANSITION"

        severity = (
            "1_CATASTROPHIC_R36_GE10K_EOT" if r["R36_GE10000"] == 1
            else ("2_SEVERE_R36_900_TO_9999" if r["R36_GE900"] == 1 else "3_MODERATE_R36_LT900")
        )
        t5_rows.append({
            "SignalID": r["SignalID"],
            "SignalTime": r["SignalTime"],
            "Direction": r["Direction"],
            "Cohort": r["Cohort"],
            "SeverityTier": severity,
            "PreEntryRegime": regime,
            "RunsStoppedCount": sum(1 for b in BUILD_ORDER if r["SignalID"] in trades_by_build[b] and trades_by_build[b][r["SignalID"]]["Stop"]),
            "RunsOpenedList": r["RunsOpenedList"],
            "Band_Relaxed": r["Band_Relaxed"],
            "R0_Bypassed": r["R0_Bypassed"],
            "InitialStep": r["R36_InitialStep"],
            "FinalStep": r["R36_FinalStep"],
            "R36_Status": r["R36_Status"],
            "R36_MinGrossLoss_USD": r["R36_MinGrossLoss"],
            "R36_HoursObserved": (r["R36_MinutesObserved"] / 60.0) if r["R36_MinutesObserved"] is not None else None,
            "RSI_M5_Slope5": f["RSI_M5_Slope5"],
            "S4_M15_ADX_Ag": f["S4_M15_ADX_AgainstOnly"],
            "S4_M30_ADXSlope5": f["S4_M30_ADXSlope5"],
            "S4_D_bps": dbps,
            "S7_EMAs_Ag24": ema24,
            "LTF_EMA_Ag12": f["LTF_EMA_Ag12"],
            "HTF_EMA_Ag12": f["HTF_EMA_Ag12"],
            "EMAStackAgainst18": f["EMAStackAgainst18"],
            "S7_HTF_E200": e200,
            "S7_H4_ADX_Ag": f["S7_H4_ADX_AgainstOnly"],
            "S7_Gann_HTF4": gann4,
            "Gann6TF_FanAligned": f["Gann6TF_FanAligned"],
            "DI_AgainstCount": f["DI_AgainstCount"],
            "M5_AgainstEMA200_ATR": f["M5_AgainstEMA200_ATR"],
            "M15_AgainstEMA200_ATR": f["M15_AgainstEMA200_ATR"],
            "H4_AgainstEMA200_ATR": f["H4_AgainstEMA200_ATR"],
            "Div_PriceSpread_P1P3_ATR": f["Div_PriceSpread_P1P3_ATR"],
            "Div_RSISpread_P1P3": f["Div_RSISpread_P1P3"],
            "Div_Span_Min": f["Div_Span_Min"],
            "Vetoed_By_SteamP_HC6": int(steam_p(f)),
            "Vetoed_By_FullStack_E22_E200_4_G0": int(steam_fullstack(f)),
            "Vetoed_By_E22_E200_GE3": int(ema24 is not None and e200 is not None and ema24 >= 22 and e200 >= 3),
            "Vetoed_By_E23_E200_GE3": int(steam_ema23_e200_3(f)),
        })
    write_csv(OUT_DIR / "02_task5_37_stops_and_4_catastrophic_r36_taxonomy.csv", t5_rows)

    # =========================================================================
    # TASK 6: Concurrency & Freed-Slot Stop Prevention Audit Across All 11 Builds
    # =========================================================================
    print("[02] Task 6: Auditing concurrency & all observed Freed-Slot signals across 11 builds...")
    freed_by_build_rows = []
    unique_freed_sids = set()
    for b in BUILD_ORDER:
        if b == "S7_R0_CONTROL":
            continue
        fs_trades = [
            observed[sid] for sid in trades_by_build[b]
            if features[sid]["R0_GateDecision"] == "BYPASSED"
        ]
        for r in fs_trades:
            unique_freed_sids.add(r["SignalID"])
        fs_comp = [r for r in fs_trades if r["Complete"] == 1]
        fs_stops = [r for r in fs_comp if r["Stop"] == 1]
        freed_by_build_rows.append({
            "Build": b,
            "FreedSlot_Opened": len(fs_trades),
            "FreedSlot_Completed": len(fs_comp),
            "FreedSlot_Wins": sum(r["Win"] for r in fs_comp),
            "FreedSlot_Stops": len(fs_stops),
            "FreedSlot_StopIDs": "|".join(str(r["SignalID"]) for r in fs_stops),
            "FreedSlot_Net_USD": sum(r["FinalProfit"] for r in fs_comp),
            "FreedSlot_S4": sum(r["S4"] for r in fs_comp),
            "FreedSlot_S5": sum(r["S5"] for r in fs_comp),
            "FreedSlot_R36_WorstGrossLoss": max((r["R36_MinGrossLoss"] for r in fs_stops), default=0.0),
        })
    # Also add concurrency-state audit on R0 (OppDir active vs no active setup)
    for label, cond in [
        ("R0_NoOtherSetupActive", lambda f: f["R0_ActiveTotal"] == 0),
        ("R0_OppDirSetupActive", lambda f: f["R0_ActiveOppDir"] > 0),
    ]:
        sub = [r for r in r0_obs if cond(ft_of(r))]
        st = eval_subset(sub)
        freed_by_build_rows.append({
            "Build": label,
            "FreedSlot_Opened": st["Opened"],
            "FreedSlot_Completed": st["Completed"],
            "FreedSlot_Wins": st["ProfitWins"],
            "FreedSlot_Stops": st["Stops"],
            "FreedSlot_StopIDs": (f"StopPct={st['StopPct']:.3f}%" if st["StopPct"] is not None else "NA"),
            "FreedSlot_Net_USD": st["RealizedNet_USD"],
            "FreedSlot_S4": st["S4"],
            "FreedSlot_S5": st["S5"],
            "FreedSlot_R36_WorstGrossLoss": st["R36_WorstGrossLoss_USD"],
        })
    write_csv(OUT_DIR / "02_task6_concurrency_and_freed_slot_audit.csv", freed_by_build_rows)

    freed_detail_rows = []
    for sid in sorted(unique_freed_sids):
        r = observed[sid]
        f = ft_of(r)
        freed_detail_rows.append({
            "SignalID": sid,
            "SignalTime": r["SignalTime"],
            "Direction": r["Direction"],
            "Band_Relaxed": r["Band_Relaxed"],
            "FinalEvent": r["FinalEvent"],
            "Win": r["Win"],
            "Stop": r["Stop"],
            "FinalProfit": r["FinalProfit"],
            "MaxStep": r["MaxStep"],
            "MAED_SetupD": r["MAED_SetupD"],
            "R36_MinGrossLoss": r["R36_MinGrossLoss"],
            "RunsOpenedList": r["RunsOpenedList"],
            "RSI_M5_Slope5": f["RSI_M5_Slope5"],
            "S4_M15_ADX_Ag": f["S4_M15_ADX_AgainstOnly"],
            "S4_M30_ADXSlope5": f["S4_M30_ADXSlope5"],
            "S4_D_bps": f["S4_PreEntry_D_bps"],
            "S7_EMAs_Ag24": f["S7_EMAs_Ag24"],
            "S7_HTF_E200": f["S7_HTF_PriceAgEMA200"],
            "S7_H4_ADX_Ag": f["S7_H4_ADX_AgainstOnly"],
            "S7_Gann_HTF4": f["S7_Gann_HTF4_Aligned"],
            "DI_AgainstCount": f["DI_AgainstCount"],
            "M5_AgainstEMA200_ATR": f["M5_AgainstEMA200_ATR"],
            "Vetoed_By_SteamP": int(steam_p(f)),
            "Vetoed_By_FullStack": int(steam_fullstack(f)),
            "Vetoed_By_E22_E200_GE3": int(f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] >= 3),
            "Vetoed_By_E23_E200_GE3": int(steam_ema23_e200_3(f)),
        })
    write_csv(OUT_DIR / "02_task6_freed_slot_signals_detail.csv", freed_detail_rows)

    # Print crisp executive summary of Tasks 1-6 to stdout!
    print("\n=== TASK 1: TOP 10 FEATURES IN SOFT_RELAXED_BAND (816 WINS vs 11 STOPS) ===")
    for r in t1_feats[:10]:
        print(f"  {r['Feature']:28s} | AUC={r['AUC_Stop']:.3f} (E={r['Early14_20_AUC']:.3f} L={r['Late21_26_AUC']:.3f} same={r['EarlyLate_SameDirection']}) | p={r['Nominal_p']:.4g} q={r['BH_FDR_q']:.3f} | medS={r['Median_Stop']:.2f} vs medW={r['Median_Win']:.2f}")

    print("\n=== TASK 1: KEY STRATA IN SOFT_RELAXED_BAND (840) ===")
    for r in t1_strata_rows:
        if r["Stratum"] in (
            "ALL_SOFT_RELAXED_840", "EMA24_LE_20", "EMA24_LE_21", "EMA24_GT_20",
            "Gann_HTF4_GE_1", "EMA24_LE_20_AND_Gann_GE_1", "EMA24_LE_21_AND_Gann_GE_1",
            "EMA24_LE_20_AND_M5E200_LE_3p0", "NOT_FullStack_EMA22_E200_4", "NOT_FullStack_EMA22_AND_Gann0",
            "HC1_core_AND_EMA24_LE_20_inside_SOFT_relaxed", "HC1_core_AND_Gann_GE_1_AND_EMA24_LE_21"
        ):
            pf_s = f"{r['PF']:.2f}" if r["PF"] is not None else "INF"
            print(f"  {r['Stratum']:46s} | N={r['Completed']:3d} W={r['ProfitWins']:3d} Stp={r['Stops']:2d}({r['StopPct']:4.2f}%) S4={r['S4Pct']:4.1f}% Net=${r['RealizedNet_USD']:+7.2f} PF={pf_s:>5s} R36>=10k={r['R36_GE10000']} | E=${r['Early14_20_Net']:+6.1f}({r['Early14_20_Stops']}s) L=${r['Late21_26_Net']:+6.1f}({r['Late21_26_Stops']}s)")

    print("\n=== TASK 2: LOST R0 RECOVERY POCKETS (ALL 611 REMOVED SETUPS) ===")
    for r in t2_pockets_rows:
        pf_s = f"{r['PF']:.2f}" if r["PF"] is not None else "INF"
        print(f"  {r['RecoveryPocket']:56s} | N={r['Completed']:3d} W={r['ProfitWins']:3d} Stp={r['Stops']:2d}({(r['StopPct'] or 0):5.2f}%) Net=${r['RealizedNet_USD']:+8.2f} PF={pf_s:>5s} R36>=10k={r['R36_GE10000']} | E=${r['Early14_20_Net']:+7.1f}({r['Early14_20_Stops']}s) L=${r['Late21_26_Net']:+7.1f}({r['Late21_26_Stops']}s)")

    print("\n=== TASK 3: STAGE 7 ATOMIC MECHANISM DECOMPOSITION ===")
    for r in t3_rows:
        pf_s = f"{r['PF']:.2f}" if r["PF"] is not None else "INF"
        print(f"  {r['MechanismSlice']:50s} | N={r['Completed']:4d} W={r['ProfitWins']:4d} Stp={r['Stops']:2d}({(r['StopPct'] or 0):5.2f}%) S4={r['S4Pct'] or 0:5.2f}% Net=${r['RealizedNet_USD']:+8.2f} PF={pf_s:>5s} R36>=900={r['R36_GE900']:2d} >=10k={r['R36_GE10000']}")

    print("\n=== TASK 5: 37 UNIQUE STOPS REGIME TAXONOMY ===")
    by_reg = Counter(r["PreEntryRegime"] for r in t5_rows)
    by_reg_10k = Counter(r["PreEntryRegime"] for r in t5_rows if r["SeverityTier"].startswith("1_"))
    by_reg_900 = Counter(r["PreEntryRegime"] for r in t5_rows if r["SeverityTier"] in ("1_CATASTROPHIC_R36_GE10K_EOT", "2_SEVERE_R36_900_TO_9999"))
    for reg, cnt in sorted(by_reg.items()):
        print(f"  {reg:48s}: stops={cnt:2d}/37 | R36>=900: {by_reg_900[reg]:2d}/18 | R36>=10k: {by_reg_10k[reg]}/4")

    print(f"\n=== TASK 6: UNIQUE OBSERVED FREED-SLOT SIGNALS ({len(freed_detail_rows)} total) ===")
    for r in freed_detail_rows:
        print(f"  SID={r['SignalID']:>4d} {r['SignalTime']} Rel={r['Band_Relaxed']} {r['FinalEvent']:4s} Net=${r['FinalProfit']:+7.2f} EMA24={str(r['S7_EMAs_Ag24']):>4s} E200={str(r['S7_HTF_E200']):>4s} H4Ag={str(r['S7_H4_ADX_Ag']):>5s} Gann4={str(r['S7_Gann_HTF4']):>4s} | Veto: StmP={r['Vetoed_By_SteamP']} FS={r['Vetoed_By_FullStack']} E22E3={r['Vetoed_By_E22_E200_GE3']} E23E3={r['Vetoed_By_E23_E200_GE3']}")


if __name__ == "__main__":
    main()
