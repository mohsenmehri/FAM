#!/usr/bin/env python3
"""
FAM Phase 4.3 — Script 02:
Mission 3 — Independent Matching Sensitivity Study (3 Methods x 4 Strict Time Windows)

Methods:
  A. Strict 1:5 Matching WITHOUT Replacement (globally optimal via linear_sum_assignment; zero win reuse).
  B. 1:5 Matching WITH Replacement + explicit reuse-dependence correction (Kish N_eff & shared-control covariance SE).
  C. Regime-Controlled 1:5 Matching WITHOUT Replacement (Gold Price, Volatility, Trend, Hour/Session, Spread, Pivot Geometry)
     with strict Leave-Family-Out (LFO) non-circular covariate variants when testing features in each family.

Windows tested strictly WITHOUT silent expansion: +-30d, +-90d, +-180d, +-365d.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fam_features import build_preentry_feature_matrix

ROOT = Path("/home/user/FAM")
OUT_ROOT = ROOT / "reports" / "phase_4_3_scientific_validation"
RES_DIR = OUT_ROOT / "results"
WORK_DIR = Path("/tmp/fam_p43_work")
P42_RES = Path("/tmp/fam_p43_raw/p42_ref/reports/phase_4_2_signal_quality/results")

WINDOWS = [30, 90, 180, 365]
K_MATCH = 5
INF_COST = 1e6

# Base pivot-geometry covariates (for Methods A & B, mirroring Phase 4.2 structure without touching tested indicators)
BASE_PIVOT_COVS = [
    ("DivGap12", 1.0), ("DivGap23", 1.0), ("DivSpan", 1.2),
    ("P1RSI_Ext", 1.0), ("P2RSI_Ext", 1.0), ("P3RSI_Ext", 1.0),
    ("P1P2_ATR", 0.9), ("P2P3_ATR", 0.9), ("P1P3_ATR", 1.0),
    ("HourSin", 0.6), ("HourCos", 0.6),
]

# Full Regime-Controlled covariates for Method C (tagged with exclusion group for strict non-circularity!)
REGIME_COVS_TAGGED = [
    ("LogFillPrice", 1.6, "PriceLevel"),
    ("LogM1ATR_Pct", 1.3, "Volatility"),
    ("LogH1ATR", 1.2, "Volatility"),
    ("TrendAgainstCount", 1.2, "EMA"),
    ("H1_Dir_EMA200DistATR", 0.9, "EMA"),
    ("SpreadEntry", 0.8, "Spread"),
    ("HourSin", 0.7, "Time"),
    ("HourCos", 0.7, "Time"),
    ("DivGap12", 0.9, "Pivot"),
    ("DivGap23", 0.9, "Pivot"),
    ("DivSpan", 1.0, "Pivot"),
    ("P1RSI_Ext", 0.8, "RSI"),
    ("P2RSI_Ext", 0.8, "RSI"),
    ("P3RSI_Ext", 0.8, "RSI"),
    ("P1P3_ATR", 0.9, "Volatility"),
]

BALANCE_COVS = [
    "LogFillPrice", "M1_ATR", "M1_ATR_Pct", "H1_ATR", "SpreadEntry",
    "EntryHour", "TrendAgainstCount", "DivSpan", "DivGap12", "DivGap23",
    "P3RSI_Ext", "P1P3_ATR",
]

SPOTLIGHT_13 = [
    ("M5_Dir_RSISlope5", "RSI"),
    ("M5_Dir_CCISlope5", "CCI"),
    ("H1_BB_Width_ATR", "BB"),
    ("H1_Dir_BB_Position", "BB"),
    ("H4_Dir_Stoch_K", "Stochastic"),
    ("H1_Dir_RSI", "RSI"),
    ("M30_Dir_MACD_Signal_ATR", "MACD"),
    ("M1_ATR", "Volatility"),
    ("Gann_H4_WaveBars_Num", "Gann"),
    ("Gann_FanAligned_Count_6TF", "Gann"),
    ("DivPriceSlope", "Pivot"),
    ("Has_MID_MAJOR_Reg", "MultiScale"),
    ("Has_Any_Hidden_SameP3", "MultiScale"),
]


def standardize_matrix(df: pd.DataFrame, cols: list[str], ref_stats: dict | None = None) -> tuple[np.ndarray, dict]:
    X = np.zeros((len(df), len(cols)), dtype=float)
    stats_out = {}
    for j, c in enumerate(cols):
        vals = pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=float)
        if ref_stats is None:
            med = float(np.nanmedian(vals)) if np.any(np.isfinite(vals)) else 0.0
            iqr = float(np.nanpercentile(vals, 75) - np.nanpercentile(vals, 25)) if np.any(np.isfinite(vals)) else 1.0
            sd = float(np.nanstd(vals)) if np.any(np.isfinite(vals)) else 1.0
            scale = sd if sd > 1e-9 else (iqr / 1.349 if iqr > 1e-9 else 1.0)
            stats_out[c] = (med, scale)
        else:
            med, scale = ref_stats[c]
        v = np.where(np.isfinite(vals), vals, med)
        X[:, j] = np.clip((v - med) / scale, -6.0, 6.0)
    return X, (stats_out if ref_stats is None else ref_stats)


def build_cost_matrix(stops: pd.DataFrame, wins: pd.DataFrame, cov_weights: list[tuple[str, float]],
                      window_days: int, time_weight: float = 0.35) -> np.ndarray:
    """Compute exact (n_stops x n_wins) pairwise distance matrix; INF_COST if direction differs or |dt| > window_days."""
    cols = [c for c, _ in cov_weights]
    wts = np.array([w for _, w in cov_weights], dtype=float)
    Xs, ref = standardize_matrix(stops, cols, None)
    Xw, _ = standardize_matrix(wins, cols, ref)

    # Weighted Euclidean distance
    # Shape: (n_stops, n_wins)
    diff_sq = np.zeros((len(stops), len(wins)), dtype=float)
    for j, w in enumerate(wts):
        d = Xs[:, j : j + 1] - Xw[:, j : j + 1].T
        diff_sq += (w * w) * (d * d)
    dist = np.sqrt(diff_sq)

    # Add mild temporal proximity tie-breaker inside window
    t_s = stops["SigEpochDays"].to_numpy(dtype=float)[:, None]
    t_w = wins["SigEpochDays"].to_numpy(dtype=float)[None, :]
    abs_dt = np.abs(t_s - t_w)
    dist = dist + time_weight * (abs_dt / float(max(window_days, 1)))

    # Hard feasibility mask: exact Direction match + strict |dt| <= window_days
    dir_ok = (stops["Direction"].to_numpy()[:, None] == wins["Direction"].to_numpy()[None, :])
    time_ok = (abs_dt <= float(window_days))
    feasible = dir_ok & time_ok
    cost = np.where(feasible, dist, INF_COST)
    return cost


def match_without_replacement(stops: pd.DataFrame, wins: pd.DataFrame, cost: np.ndarray, k: int = 5) -> pd.DataFrame:
    """Globally optimal 1:k matching WITHOUT replacement via linear_sum_assignment.
    Strictly drops infeasible slots (cost >= INF_COST/2) without expanding window."""
    n_s, n_w = cost.shape
    # Replicate each stop row k times -> (n_s * k, n_w)
    big_cost = np.repeat(cost, k, axis=0)
    # Pad columns with dummy unmatched slots (cost = INF_COST * 0.9) if n_s*k > n_w
    # Even when n_s*k <= n_w, some stops may have <k feasible wins; those get assigned INF_COST and are dropped!
    if big_cost.shape[0] > big_cost.shape[1]:
        pad = np.full((big_cost.shape[0], big_cost.shape[0] - big_cost.shape[1]), INF_COST)
        big_cost_pad = np.hstack([big_cost, pad])
    else:
        big_cost_pad = big_cost

    row_ind, col_ind = linear_sum_assignment(big_cost_pad)
    rows = []
    stop_ids = stops["SetupID"].to_numpy()
    win_ids = wins["SetupID"].to_numpy()
    t_s = stops["SigEpochDays"].to_numpy()
    t_w = wins["SigEpochDays"].to_numpy()
    for r, c in zip(row_ind, col_ind):
        if c >= n_w:
            continue
        val = big_cost[r, c]
        if val >= INF_COST * 0.5:
            continue
        si = r // k
        rows.append({
            "StopIdx": int(si),
            "WinIdx": int(c),
            "Stop_SetupID": int(stop_ids[si]),
            "Win_SetupID": int(win_ids[c]),
            "MatchDist": float(val),
            "AbsDeltaDays": float(abs(t_s[si] - t_w[c])),
        })
    pairs = pd.DataFrame(rows)
    if len(pairs):
        pairs = pairs.sort_values(["Stop_SetupID", "MatchDist"]).reset_index(drop=True)
        pairs["MatchRank"] = pairs.groupby("Stop_SetupID").cumcount() + 1
    return pairs


def match_with_replacement(stops: pd.DataFrame, wins: pd.DataFrame, cost: np.ndarray, k: int = 5) -> pd.DataFrame:
    """1:k matching WITH replacement inside strict window (drops slots if <k feasible wins exist)."""
    n_s, n_w = cost.shape
    stop_ids = stops["SetupID"].to_numpy()
    win_ids = wins["SetupID"].to_numpy()
    t_s = stops["SigEpochDays"].to_numpy()
    t_w = wins["SigEpochDays"].to_numpy()
    rows = []
    for si in range(n_s):
        row_c = cost[si]
        feas = np.where(row_c < INF_COST * 0.5)[0]
        if len(feas) == 0:
            continue
        order = feas[np.argsort(row_c[feas])[:k]]
        for rank, wi in enumerate(order, 1):
            rows.append({
                "StopIdx": int(si),
                "WinIdx": int(wi),
                "Stop_SetupID": int(stop_ids[si]),
                "Win_SetupID": int(win_ids[wi]),
                "MatchRank": rank,
                "MatchDist": float(row_c[wi]),
                "AbsDeltaDays": float(abs(t_s[si] - t_w[wi])),
            })
    return pd.DataFrame(rows)


def compute_smd(stop_vals: np.ndarray, ctrl_vals: np.ndarray, ctrl_weights: np.ndarray | None = None) -> float:
    s = stop_vals[np.isfinite(stop_vals)]
    if ctrl_weights is None:
        c = ctrl_vals[np.isfinite(ctrl_vals)]
        if len(s) < 2 or len(c) < 2:
            return np.nan
        ms, mc = float(np.mean(s)), float(np.mean(c))
        vs, vc = float(np.var(s, ddof=1)), float(np.var(c, ddof=1))
    else:
        mask = np.isfinite(ctrl_vals) & np.isfinite(ctrl_weights) & (ctrl_weights > 0)
        c = ctrl_vals[mask]
        w = ctrl_weights[mask]
        if len(s) < 2 or len(c) < 2:
            return np.nan
        ms = float(np.mean(s))
        mc = float(np.average(c, weights=w))
        vs = float(np.var(s, ddof=1))
        vc = float(np.average((c - mc) ** 2, weights=w))
    pooled = math.sqrt(max(0.5 * (vs + vc), 1e-12))
    return (ms - mc) / pooled


def paired_test_with_dependence_adjustment(
    stops_df: pd.DataFrame, wins_df: pd.DataFrame, pairs_df: pd.DataFrame, col: str
) -> dict:
    """Compute paired Stop-minus-MatchedWins contrast with:
    1) Standard paired Wilcoxon & paired t-test / Cohen's dz
    2) Exact Abadie-Imbens / shared-control covariance-adjusted SE & p-value (when winners are reused!)
    """
    if len(pairs_df) == 0:
        return {"n_stops": 0, "dz": np.nan, "p_wilcoxon": np.nan, "p_t_naive": np.nan, "p_t_dep_adj": np.nan, "mean_diff": np.nan}

    s_map = stops_df.set_index("SetupID")[col].to_dict()
    w_map = wins_df.set_index("SetupID")[col].to_dict()

    # Group matches by Stop_SetupID
    diffs = []
    stop_win_sets = []
    stop_ks = []
    win_vals_used = []

    for sid, grp in pairs_df.groupby("Stop_SetupID", sort=True):
        sv = s_map.get(sid, np.nan)
        if not np.isfinite(sv):
            continue
        wids = [int(wid) for wid in grp["Win_SetupID"] if np.isfinite(w_map.get(int(wid), np.nan))]
        if not wids:
            continue
        wvals = [float(w_map[wid]) for wid in wids]
        diffs.append(float(sv) - float(np.mean(wvals)))
        stop_win_sets.append(set(wids))
        stop_ks.append(len(wids))
        win_vals_used.extend(wvals)

    n_s = len(diffs)
    if n_s < 5:
        return {"n_stops": n_s, "dz": np.nan, "p_wilcoxon": np.nan, "p_t_naive": np.nan, "p_t_dep_adj": np.nan, "mean_diff": np.nan}

    d_arr = np.array(diffs, dtype=float)
    mean_d = float(np.mean(d_arr))
    sd_d = float(np.std(d_arr, ddof=1))
    dz = mean_d / sd_d if sd_d > 1e-12 else 0.0

    # Paired Wilcoxon
    nz = d_arr[np.abs(d_arr) > 1e-12]
    if len(nz) >= 5:
        _, p_wil = stats.wilcoxon(nz, zero_method="wilcox", alternative="two-sided")
    else:
        p_wil = 1.0

    # Naive paired t-test
    var_naive = (sd_d ** 2) / n_s
    t_naive = mean_d / math.sqrt(max(var_naive, 1e-18))
    p_t_naive = float(2.0 * stats.t.sf(abs(t_naive), df=n_s - 1))

    # Exact shared-control covariance adjustment:
    # Cov(Delta_i, Delta_j) = (|M_i \cap M_j| / (k_i * k_j)) * sigma_W^2
    # So Var(mean_Delta) = var_naive + (2 / n_s^2) * sum_{i<j} (shared_ij / (k_i * k_j)) * s_W^2
    s_w2 = float(np.var(win_vals_used, ddof=1)) if len(win_vals_used) > 1 else 0.0
    cov_extra = 0.0
    for i in range(n_s):
        si_set = stop_win_sets[i]
        ki = stop_ks[i]
        for j in range(i + 1, n_s):
            sh = len(si_set.intersection(stop_win_sets[j]))
            if sh > 0:
                cov_extra += sh / float(ki * stop_ks[j])
    var_adj = var_naive + (2.0 / (n_s * n_s)) * cov_extra * s_w2
    se_adj = math.sqrt(max(var_adj, 1e-18))
    t_adj = mean_d / se_adj
    p_t_adj = float(2.0 * stats.t.sf(abs(t_adj), df=n_s - 1))

    return {
        "n_stops": n_s,
        "mean_diff": mean_d,
        "dz": dz,
        "p_wilcoxon": float(p_wil),
        "p_t_naive": p_t_naive,
        "p_t_dep_adj": p_t_adj,
        "var_inflation_factor": float(var_adj / max(var_naive, 1e-18)),
    }


def main() -> None:
    print("[02] Loading master_6341.pkl and engineering ALL 245 pre-entry features...")
    master = pd.read_pickle(WORK_DIR / "master_6341.pkl")
    df, cat_df = build_preentry_feature_matrix(master)
    df.to_pickle(WORK_DIR / "features_6341.pkl")
    cat_df.to_pickle(WORK_DIR / "feature_catalog.pkl")
    print(f"[02] Engineered features_6341.pkl: {df.shape} | Catalog: {len(cat_df)} features "
          f"({int(cat_df['In_Phase42_233'].sum())} core-233 + {int((cat_df['In_Phase42_233']==0).sum())} pivot/multiscale)")

    # Verify Phase 4.2 525 matching reuse statistics directly
    p42_pairs = pd.read_csv(P42_RES / "05_matched_525_stop_win_pairs.csv")
    vc42 = p42_pairs["Win_SetupID"].value_counts()
    print(f"[02] Phase 4.2 Reuse Audit: slots={len(p42_pairs)}, unique_wins={len(vc42)}, "
          f"used_once={int((vc42==1).sum())}, reused_twice={int((vc42==2).sum())}, max_reuse={int(vc42.max())}")

    # Closed sample: 105 ACCOUNT_STOP vs 6,235 TP wins (with FinalProfit > 0)
    closed = df[df["FinalEvent"].isin(["TP", "STOP"])].copy()
    stops = closed[closed["FinalEvent"] == "STOP"].sort_values("SetupID").reset_index(drop=True)
    wins = closed[(closed["FinalEvent"] == "TP") & (closed["FinalProfit"] > 0)].sort_values("SetupID").reset_index(drop=True)
    print(f"[02] Closed sample: {len(stops)} Stops vs {len(wins)} profitable TP Wins (excluded {len(closed[closed['FinalEvent']=='TP']) - len(wins)} non-positive TP rows)")

    # Unmatched baseline SMDs
    baseline_smd = {c: compute_smd(stops[c].to_numpy(float), wins[c].to_numpy(float)) for c in BALANCE_COVS}

    design_summary_rows = []
    balance_rows = []
    sensitivity_rows = []
    saved_designs = {}

    # Precompute Leave-Family-Out Method C covariate subsets (so testing a family NEVER controls for that family!)
    lfo_groups_needed = ["NONE", "Volatility", "EMA", "Spread", "RSI", "Pivot"]

    for win_days in WINDOWS:
        print(f"\n[02] === Window +- {win_days} days ===")
        # Build base pivot cost matrix for A & B
        cost_ab = build_cost_matrix(stops, wins, BASE_PIVOT_COVS, window_days=win_days)

        # Method A: Strict WITHOUT replacement
        pairs_a = match_without_replacement(stops, wins, cost_ab, k=K_MATCH)
        # Method B: WITH replacement
        pairs_b = match_with_replacement(stops, wins, cost_ab, k=K_MATCH)

        # Method C: Regime-Controlled WITHOUT replacement (full + LFO variants!)
        c_full_covs = [(c, w) for c, w, _ in REGIME_COVS_TAGGED]
        cost_c_full = build_cost_matrix(stops, wins, c_full_covs, window_days=win_days)
        pairs_c_full = match_without_replacement(stops, wins, cost_c_full, k=K_MATCH)

        lfo_pairs_c = {"NONE": pairs_c_full}
        for grp in lfo_groups_needed:
            if grp == "NONE":
                continue
            sub_covs = [(c, w) for c, w, tag in REGIME_COVS_TAGGED if tag != grp]
            cost_sub = build_cost_matrix(stops, wins, sub_covs, window_days=win_days)
            lfo_pairs_c[grp] = match_without_replacement(stops, wins, cost_sub, k=K_MATCH)

        saved_designs[f"A_NO_REPLACE_{win_days}d"] = pairs_a
        saved_designs[f"B_WITH_REPLACE_{win_days}d"] = pairs_b
        saved_designs[f"C_REGIME_FULL_{win_days}d"] = pairs_c_full
        if win_days == 365:
            saved_designs["C_REGIME_LFO_365d"] = lfo_pairs_c

        for m_name, p_df in [
            ("Method_A_NoReplace", pairs_a),
            ("Method_B_WithReplace_DepAdj", pairs_b),
            ("Method_C_RegimeControlled_LFO", pairs_c_full),
        ]:
            # Compute sample size, shortfall, reuse, Kish N_eff
            slots = len(p_df)
            target_slots = len(stops) * K_MATCH
            shortfall = target_slots - slots
            per_stop_cnt = p_df.groupby("Stop_SetupID").size() if slots else pd.Series(dtype=int)
            stops_any = int(len(per_stop_cnt))
            stops_full5 = int((per_stop_cnt == K_MATCH).sum())
            stops_zero = len(stops) - stops_any

            if slots:
                # Control weights for Kish N_eff: each matched win gets weight 1/k_i per stop it matches
                k_map = per_stop_cnt.to_dict()
                w_contrib = p_df["Stop_SetupID"].map(lambda sid: 1.0 / k_map[sid])
                win_weights = p_df.assign(w=w_contrib).groupby("Win_SetupID")["w"].sum()
                unique_wins = int(len(win_weights))
                vc = p_df["Win_SetupID"].value_counts()
                reused_wins = int((vc > 1).sum())
                max_reuse = int(vc.max())
                kish_neff = float((win_weights.sum() ** 2) / (win_weights ** 2).sum())
                med_dt = float(p_df["AbsDeltaDays"].median())
                mean_dist = float(p_df["MatchDist"].mean())
            else:
                unique_wins = reused_wins = max_reuse = 0
                kish_neff = 0.0
                med_dt = mean_dist = np.nan
                win_weights = pd.Series(dtype=float)

            # Covariate balance SMDs before vs after matching
            wins_idx = wins.set_index("SetupID")
            stops_matched_df = stops[stops["SetupID"].isin(per_stop_cnt.index)] if slots else stops.iloc[:0]
            smds_after = []
            for cov in BALANCE_COVS:
                smd_pre = baseline_smd[cov]
                if slots:
                    w_ids_ord = win_weights.index.to_numpy()
                    w_vals = wins_idx.loc[w_ids_ord, cov].to_numpy(float)
                    w_wts = win_weights.to_numpy(float)
                    smd_post = compute_smd(stops_matched_df[cov].to_numpy(float), w_vals, w_wts)
                else:
                    smd_post = np.nan
                smds_after.append(abs(smd_post) if np.isfinite(smd_post) else np.nan)
                balance_rows.append({
                    "Method": m_name,
                    "WindowDays": win_days,
                    "Covariate": cov,
                    "SMD_Unmatched": round(smd_pre, 4),
                    "SMD_Matched": round(smd_post, 4) if np.isfinite(smd_post) else np.nan,
                    "AbsSMD_Reduction_Pct": round(100.0 * (abs(smd_pre) - abs(smd_post)) / max(abs(smd_pre), 1e-6), 1) if np.isfinite(smd_post) else np.nan,
                    "Balanced_AbsSMD_lt_010": int(abs(smd_post) < 0.10) if np.isfinite(smd_post) else 0,
                })

            max_abs_smd = float(np.nanmax(smds_after)) if smds_after else np.nan
            mean_abs_smd = float(np.nanmean(smds_after)) if smds_after else np.nan
            bal_pass_cnt = int(sum(1 for v in smds_after if np.isfinite(v) and v < 0.10))

            design_summary_rows.append({
                "Method": m_name,
                "WindowDays": win_days,
                "TargetSlots": target_slots,
                "MatchedSlots": slots,
                "ShortfallSlots": shortfall,
                "StopsMatchedAny": stops_any,
                "StopsMatchedFull5": stops_full5,
                "StopsZeroMatch": stops_zero,
                "UniqueWins": unique_wins,
                "ReusedUniqueWins": reused_wins,
                "MaxWinReuse": max_reuse,
                "Kish_Effective_Win_N": round(kish_neff, 2),
                "Median_AbsDeltaDays": round(med_dt, 2) if np.isfinite(med_dt) else np.nan,
                "Mean_MatchDist": round(mean_dist, 4) if np.isfinite(mean_dist) else np.nan,
                "Mean_AbsSMD_12Covs": round(mean_abs_smd, 4),
                "Max_AbsSMD_12Covs": round(max_abs_smd, 4),
                "Covs_Balanced_lt010": f"{bal_pass_cnt}/{len(BALANCE_COVS)}",
            })
            print(f"  {m_name:30s} | slots={slots:3d}/525 (shortfall={shortfall:3d}, full5={stops_full5:3d}/105) | "
                  f"uniq={unique_wins:3d} reused={reused_wins:2d} N_eff={kish_neff:5.1f} | "
                  f"Mean|SMD|={mean_abs_smd:.3f} Max|SMD|={max_abs_smd:.3f} (Bal<0.10: {bal_pass_cnt}/12)")

            # Run all 13 spotlight hypotheses on this Method x Window (using strict LFO pair set for Method C!)
            for feat, lfo_grp in SPOTLIGHT_13:
                use_pairs = lfo_pairs_c.get(lfo_grp, pairs_c_full) if m_name == "Method_C_RegimeControlled_LFO" else p_df
                res = paired_test_with_dependence_adjustment(stops, wins, use_pairs, feat)
                sensitivity_rows.append({
                    "Method": m_name,
                    "WindowDays": win_days,
                    "Feature": feat,
                    "LFO_ExcludedGroup": lfo_grp if (m_name == "Method_C_RegimeControlled_LFO" and lfo_grp in lfo_pairs_c) else "NONE",
                    "StopsTested": res["n_stops"],
                    "MatchedSlots": len(use_pairs),
                    "UniqueWins": int(use_pairs["Win_SetupID"].nunique()) if len(use_pairs) else 0,
                    "MeanDiff_StopMinusWin": round(res["mean_diff"], 6) if np.isfinite(res["mean_diff"]) else np.nan,
                    "Cohens_dz": round(res["dz"], 4) if np.isfinite(res["dz"]) else np.nan,
                    "Wilcoxon_p": res["p_wilcoxon"],
                    "PairedT_Naive_p": res["p_t_naive"],
                    "PairedT_DepAdj_p": res["p_t_dep_adj"],
                    "VarInflationFactor": round(res.get("var_inflation_factor", 1.0), 4),
                    "Nominal_Sig_p05": int(np.isfinite(res["p_wilcoxon"]) and res["p_wilcoxon"] < 0.05 and res["p_t_dep_adj"] < 0.05),
                })

    design_df = pd.DataFrame(design_summary_rows)
    balance_df = pd.DataFrame(balance_rows)
    sens_df = pd.DataFrame(sensitivity_rows)

    # Save Deliverable 6 + detailed supporting tables
    sens_df.to_csv(OUT_ROOT / "FAM_Phase_4_3_Matching_Sensitivity.csv", index=False)
    design_df.to_csv(RES_DIR / "02_matching_design_summary_12configs.csv", index=False)
    balance_df.to_csv(RES_DIR / "02_matching_covariate_balance_smd.csv", index=False)

    import pickle
    with open(WORK_DIR / "matched_designs.pkl", "wb") as f:
        pickle.dump(saved_designs, f)

    # Print spotlight stability summary across ALL 12 Method x Window configs!
    print("\n=== SPOTLIGHT 13 SENSITIVITY ACROSS ALL 12 (METHOD x WINDOW) CONFIGURATIONS ===")
    piv = sens_df.groupby("Feature").agg(
        Configs_pWil_lt05=("Wilcoxon_p", lambda s: int((s < 0.05).sum())),
        Configs_DepAdj_lt05=("PairedT_DepAdj_p", lambda s: int((s < 0.05).sum())),
        Min_dz=("Cohens_dz", "min"),
        Max_dz=("Cohens_dz", "max"),
        MethodA_365_p=("Wilcoxon_p", lambda s: float(s.iloc[9])),   # A 365
        MethodB_365_pAdj=("PairedT_DepAdj_p", lambda s: float(s.iloc[10])), # B 365
        MethodC_365_p=("Wilcoxon_p", lambda s: float(s.iloc[11])),  # C 365
        MethodC_90_p=("Wilcoxon_p", lambda s: float(s.iloc[5])),    # C 90
    ).reset_index()
    # Clean exact extraction by merge instead of positional iloc
    p_a365 = sens_df[(sens_df.Method == "Method_A_NoReplace") & (sens_df.WindowDays == 365)][["Feature", "Cohens_dz", "Wilcoxon_p"]].rename(columns={"Cohens_dz": "A365_dz", "Wilcoxon_p": "A365_p"})
    p_b365 = sens_df[(sens_df.Method == "Method_B_WithReplace_DepAdj") & (sens_df.WindowDays == 365)][["Feature", "PairedT_DepAdj_p", "VarInflationFactor"]].rename(columns={"PairedT_DepAdj_p": "B365_pDepAdj", "VarInflationFactor": "B365_VIF"})
    p_c365 = sens_df[(sens_df.Method == "Method_C_RegimeControlled_LFO") & (sens_df.WindowDays == 365)][["Feature", "Cohens_dz", "Wilcoxon_p"]].rename(columns={"Cohens_dz": "C365_dz", "Wilcoxon_p": "C365_p"})
    p_c90  = sens_df[(sens_df.Method == "Method_C_RegimeControlled_LFO") & (sens_df.WindowDays == 90)][["Feature", "Cohens_dz", "Wilcoxon_p"]].rename(columns={"Cohens_dz": "C90_dz", "Wilcoxon_p": "C90_p"})
    stab = sens_df.groupby("Feature").agg(
        Sig12_Wil=("Wilcoxon_p", lambda s: f"{int((s < 0.05).sum())}/12"),
        Sig12_DepAdj=("PairedT_DepAdj_p", lambda s: f"{int((s < 0.05).sum())}/12"),
        SignConsistent=("Cohens_dz", lambda s: int((s > 0).all() or (s < 0).all())),
    ).reset_index()
    stab = stab.merge(p_a365, on="Feature").merge(p_b365, on="Feature").merge(p_c365, on="Feature").merge(p_c90, on="Feature")
    stab.to_csv(RES_DIR / "02_spotlight_13_matching_stability.csv", index=False)
    print(stab.to_string(index=False))
    print("\n[02] SCRIPT 02 COMPLETE!")


if __name__ == "__main__":
    main()
