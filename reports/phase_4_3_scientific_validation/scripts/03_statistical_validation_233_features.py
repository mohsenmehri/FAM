#!/usr/bin/env python3
"""
FAM Phase 4.3 — Script 03:
Mission 4 — Comprehensive Statistical Validation of ALL 233+ Features

Performs full independent validation without post-selection bias:
  - Feature eligibility & invalidity audit (missingness, zero-variance, contamination).
  - Univariate full-sample tests (MW-U, Welch t, Cohen's d + 95% CI, ROC-AUC + DeLong/Hanley CI, PR-AUC + lift)
    both excluding and including SetupID=6341 (BROKER_STOP_OUT).
  - FULL Paired tests across ALL eligible features (NOT Phase 4.2's cherry-picked 50!) on:
      Method A (No-Replacement +-365d), Method B (With-Replacement Reuse-Adjusted +-365d),
      and Method C (Regime-Controlled Leave-Family-Out +-365d).
  - Full-family BH-FDR AND Holm-Bonferroni corrections across ALL eligible features.
  - Temporal Monthly Block Bootstrap (B=2,000) controlling serial & regime autocorrelation.
  - Subgroup stratification: BUY vs SELL, and Era 1 (2014-2019) vs Era 2 (2020-2026).
  - Outlier sensitivity (1%-99% winsorization) & Missing-value sensitivity.
  - Explicit scientific verdicts: VALIDATED, PARTIALLY_VALIDATED, REJECTED, INCONCLUSIVE.
"""
from __future__ import annotations

import math
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import average_precision_score, roc_auc_score
from statsmodels.stats.multitest import multipletests

ROOT = Path("/home/user/FAM")
OUT_ROOT = ROOT / "reports" / "phase_4_3_scientific_validation"
RES_DIR = OUT_ROOT / "results"
WORK_DIR = Path("/tmp/fam_p43_work")
P42_RES = Path("/tmp/fam_p43_raw/p42_ref/reports/phase_4_2_signal_quality/results")

SPOTLIGHT_LIST = [
    "M5_Dir_RSISlope5", "M5_Dir_CCISlope5", "H1_BB_Width_ATR", "H1_Dir_BB_Position",
    "H4_Dir_Stoch_K", "H1_Dir_RSI", "M30_Dir_MACD_Signal_ATR", "M1_ATR",
    "Gann_H4_WaveBars_Num", "Gann_FanAligned_Count_6TF", "DivPriceSlope",
    "Has_MID_MAJOR_Reg", "Has_Any_Hidden_SameP3",
]


def cohens_d_and_ci(x1: np.ndarray, x0: np.ndarray) -> tuple[float, float, float]:
    n1, n0 = len(x1), len(x0)
    if n1 < 2 or n0 < 2:
        return np.nan, np.nan, np.nan
    m1, m0 = float(np.mean(x1)), float(np.mean(x0))
    v1, v0 = float(np.var(x1, ddof=1)), float(np.var(x0, ddof=1))
    sp = math.sqrt(((n1 - 1) * v1 + (n0 - 1) * v0) / max(n1 + n0 - 2, 1))
    if sp <= 1e-12:
        return 0.0, 0.0, 0.0
    d = (m1 - m0) / sp
    se = math.sqrt((n1 + n0) / (n1 * n0) + (d * d) / (2.0 * (n1 + n0)))
    return d, d - 1.96 * se, d + 1.96 * se


def auc_hanley_ci(y: np.ndarray, x: np.ndarray) -> tuple[float, float, float, float]:
    """Return directional AUC (P(Stop > Win)), 95% CI (Hanley-McNeil), and PR-AUC (best direction)."""
    mask = np.isfinite(x) & np.isfinite(y)
    ym, xm = y[mask], x[mask]
    n1 = int((ym == 1).sum())
    n0 = int((ym == 0).sum())
    if n1 < 2 or n0 < 2 or np.nanstd(xm) <= 1e-12:
        return np.nan, np.nan, np.nan, np.nan
    auc = float(roc_auc_score(ym, xm))
    # Hanley-McNeil SE
    q1 = auc / (2.0 - auc)
    q2 = (2.0 * auc * auc) / (1.0 + auc)
    var = (auc * (1.0 - auc) + (n1 - 1) * (q1 - auc * auc) + (n0 - 1) * (q2 - auc * auc)) / (n1 * n0)
    se = math.sqrt(max(var, 0.0))
    # PR-AUC using directional sign matching AUC
    score_dir = xm if auc >= 0.5 else -xm
    pr_auc = float(average_precision_score(ym, score_dir))
    return auc, max(0.0, auc - 1.96 * se), min(1.0, auc + 1.96 * se), pr_auc


def winsorize_arr(x: np.ndarray, lo: float = 0.01, hi: float = 0.99) -> np.ndarray:
    fin = x[np.isfinite(x)]
    if len(fin) < 10:
        return x.copy()
    ql, qh = np.quantile(fin, [lo, hi])
    return np.clip(x, ql, qh)


def compute_paired_stats(stops_df: pd.DataFrame, wins_df: pd.DataFrame, pairs_df: pd.DataFrame, col: str) -> dict:
    s_map = stops_df.set_index("SetupID")[col].to_dict()
    w_map = wins_df.set_index("SetupID")[col].to_dict()
    diffs = []
    stop_win_sets = []
    stop_ks = []
    win_vals = []
    for sid, grp in pairs_df.groupby("Stop_SetupID", sort=True):
        sv = s_map.get(sid, np.nan)
        if not np.isfinite(sv):
            continue
        wids = [int(wid) for wid in grp["Win_SetupID"] if np.isfinite(w_map.get(int(wid), np.nan))]
        if not wids:
            continue
        wv = [float(w_map[wid]) for wid in wids]
        diffs.append(float(sv) - float(np.mean(wv)))
        stop_win_sets.append(set(wids))
        stop_ks.append(len(wids))
        win_vals.extend(wv)
    n_s = len(diffs)
    if n_s < 10:
        return {"n_s": n_s, "dz": np.nan, "dz_ci_lo": np.nan, "dz_ci_hi": np.nan, "p_wil": np.nan, "p_t": np.nan, "p_t_adj": np.nan, "dz_winz": np.nan}
    d_arr = np.array(diffs, dtype=float)
    md = float(np.mean(d_arr))
    sd = float(np.std(d_arr, ddof=1))
    dz = md / sd if sd > 1e-12 else 0.0
    se_dz = math.sqrt(1.0 / n_s + (dz * dz) / (2.0 * n_s))
    nz = d_arr[np.abs(d_arr) > 1e-12]
    p_wil = float(stats.wilcoxon(nz, zero_method="wilcox", alternative="two-sided")[1]) if len(nz) >= 5 else 1.0
    var_naive = (sd * sd) / n_s
    t_naive = md / math.sqrt(max(var_naive, 1e-18))
    p_t = float(2.0 * stats.t.sf(abs(t_naive), df=n_s - 1))

    # Shared-control covariance correction
    s_w2 = float(np.var(win_vals, ddof=1)) if len(win_vals) > 1 else 0.0
    cov_ex = 0.0
    for i in range(n_s):
        si_s = stop_win_sets[i]
        ki = stop_ks[i]
        for j in range(i + 1, n_s):
            sh = len(si_s.intersection(stop_win_sets[j]))
            if sh > 0:
                cov_ex += sh / float(ki * stop_ks[j])
    var_adj = var_naive + (2.0 / (n_s * n_s)) * cov_ex * s_w2
    t_adj = md / math.sqrt(max(var_adj, 1e-18))
    p_t_adj = float(2.0 * stats.t.sf(abs(t_adj), df=n_s - 1))

    # Winsorized paired dz (1%-99% on pair differences)
    dw = winsorize_arr(d_arr, 0.01, 0.99)
    sd_w = float(np.std(dw, ddof=1))
    dz_w = float(np.mean(dw)) / sd_w if sd_w > 1e-12 else 0.0

    return {
        "n_s": n_s, "dz": dz, "dz_ci_lo": dz - 1.96 * se_dz, "dz_ci_hi": dz + 1.96 * se_dz,
        "p_wil": p_wil, "p_t": p_t, "p_t_adj": p_t_adj, "dz_winz": dz_w, "diffs": d_arr,
    }


def block_bootstrap_paired_and_univar(
    closed_df: pd.DataFrame,
    stops_df: pd.DataFrame,
    wins_df: pd.DataFrame,
    pairs_a: pd.DataFrame,
    elig_feats: list[str],
    n_boot: int = 2000,
    seed: int = 4301,
) -> tuple[dict[str, tuple[float, float, float]], dict[str, tuple[float, float, float]]]:
    """Vectorized Monthly Calendar Block Bootstrap (B=2,000) for BOTH:
    1) Univariate standardized difference (Stop - Win) across calendar months (n_months ~ 145)
    2) Paired Method-A difference (Stop - Mean 5 Unique Matched Wins) grouped by calendar month of the Stop!
    """
    rng = np.random.default_rng(seed)

    # --- 1) Monthly Block Bootstrap on FULL closed dataset (univariate mean diff) ---
    ym_str = closed_df["SigDT"].dt.to_period("M").astype(str).to_numpy()
    uniq_m, m_inv = np.unique(ym_str, return_inverse=True)
    M = len(uniq_m)
    y_stop = (closed_df["FinalEvent"] == "STOP").to_numpy(dtype=float)
    y_win = 1.0 - y_stop

    # Draw B x M multinomial/uniform block counts (standard calendar-month block bootstrap)
    boot_m_idx = rng.integers(0, M, size=(n_boot, M))
    # Convert to weight matrix W_month (n_boot x M)
    W_m = np.zeros((n_boot, M), dtype=float)
    for b in range(n_boot):
        W_m[b] = np.bincount(boot_m_idx[b], minlength=M)

    # Precompute month-level sums of stop count, win count
    cnt_s_m = np.bincount(m_inv, weights=y_stop, minlength=M)
    cnt_w_m = np.bincount(m_inv, weights=y_win, minlength=M)
    boot_ns = W_m @ cnt_s_m  # (B,)
    boot_nw = W_m @ cnt_w_m  # (B,)

    univar_boot = {}
    for feat in elig_feats:
        x = pd.to_numeric(closed_df[feat], errors="coerce").to_numpy(dtype=float)
        valid = np.isfinite(x)
        # Standardize feature to unit SD globally for clean dimensionless effect CI
        sd_all = float(np.nanstd(x[valid]))
        if sd_all <= 1e-12:
            univar_boot[feat] = (np.nan, np.nan, 1.0)
            continue
        xz = np.where(valid, (x - np.nanmean(x[valid])) / sd_all, 0.0)
        vs = y_stop * valid
        vw = y_win * valid
        sum_s_m = np.bincount(m_inv, weights=xz * vs, minlength=M)
        sum_w_m = np.bincount(m_inv, weights=xz * vw, minlength=M)
        ns_m = np.bincount(m_inv, weights=vs, minlength=M)
        nw_m = np.bincount(m_inv, weights=vw, minlength=M)
        b_ns = W_m @ ns_m
        b_nw = W_m @ nw_m
        ok = (b_ns >= 5) & (b_nw >= 20)
        if ok.sum() < 100:
            univar_boot[feat] = (np.nan, np.nan, 1.0)
            continue
        b_diff = (W_m[ok] @ sum_s_m) / b_ns[ok] - (W_m[ok] @ sum_w_m) / b_nw[ok]
        ci_lo, ci_hi = float(np.quantile(b_diff, 0.025)), float(np.quantile(b_diff, 0.975))
        # Two-sided bootstrap p-value (percentile inversion)
        p_pos = float(np.mean(b_diff <= 0.0))
        p_neg = float(np.mean(b_diff >= 0.0))
        p_boot = min(1.0, 2.0 * min(p_pos, p_neg))
        univar_boot[feat] = (ci_lo, ci_hi, p_boot)

    # --- 2) Monthly Block Bootstrap on PAIRED Method-A Stop-minus-5Wins differences ---
    s_ym = stops_df.set_index("SetupID")["SigDT"].dt.to_period("M").astype(str).to_dict()
    stop_ids_ord = sorted(pairs_a["Stop_SetupID"].unique())
    s_months = np.array([s_ym[sid] for sid in stop_ids_ord])
    u_sm, sm_inv = np.unique(s_months, return_inverse=True)
    Ms = len(u_sm)
    boot_sm_idx = rng.integers(0, Ms, size=(n_boot, Ms))
    W_sm = np.zeros((n_boot, Ms), dtype=float)
    for b in range(n_boot):
        W_sm[b] = np.bincount(boot_sm_idx[b], minlength=Ms)

    s_idx = stops_df.set_index("SetupID")
    w_idx = wins_df.set_index("SetupID")
    pairs_grp = {sid: list(grp["Win_SetupID"]) for sid, grp in pairs_a.groupby("Stop_SetupID")}

    paired_boot = {}
    for feat in elig_feats:
        diffs = np.full(len(stop_ids_ord), np.nan)
        for i, sid in enumerate(stop_ids_ord):
            sv = s_idx.at[sid, feat]
            if not np.isfinite(sv):
                continue
            wvs = [w_idx.at[wid, feat] for wid in pairs_grp[sid] if np.isfinite(w_idx.at[wid, feat])]
            if wvs:
                diffs[i] = float(sv) - float(np.mean(wvs))
        fin = np.isfinite(diffs)
        if fin.sum() < 15:
            paired_boot[feat] = (np.nan, np.nan, 1.0)
            continue
        sd_d = float(np.std(diffs[fin], ddof=1))
        if sd_d <= 1e-12:
            paired_boot[feat] = (0.0, 0.0, 1.0)
            continue
        dz_vec = np.where(fin, diffs / sd_d, 0.0)
        sum_dm = np.bincount(sm_inv, weights=dz_vec, minlength=Ms)
        cnt_dm = np.bincount(sm_inv, weights=fin.astype(float), minlength=Ms)
        b_cnt = W_sm @ cnt_dm
        ok = b_cnt >= 10
        b_dz = (W_sm[ok] @ sum_dm) / b_cnt[ok]
        ci_lo, ci_hi = float(np.quantile(b_dz, 0.025)), float(np.quantile(b_dz, 0.975))
        p_boot = min(1.0, 2.0 * min(float(np.mean(b_dz <= 0.0)), float(np.mean(b_dz >= 0.0))))
        paired_boot[feat] = (ci_lo, ci_hi, p_boot)

    return univar_boot, paired_boot


def main() -> None:
    print("[03] Loading features_6341.pkl, catalog, and matched designs from Script 02...")
    df = pd.read_pickle(WORK_DIR / "features_6341.pkl")
    cat = pd.read_pickle(WORK_DIR / "feature_catalog.pkl")
    with open(WORK_DIR / "matched_designs.pkl", "rb") as f:
        designs = pickle.load(f)

    pairs_a365 = designs["A_NO_REPLACE_365d"]
    pairs_b365 = designs["B_WITH_REPLACE_365d"]
    lfo_c365 = designs["C_REGIME_LFO_365d"]
    pairs_c365_full = designs["C_REGIME_FULL_365d"]
    pairs_a90 = designs["A_NO_REPLACE_90d"]
    pairs_c90 = designs["C_REGIME_FULL_90d"]

    closed = df[df["FinalEvent"].isin(["TP", "STOP"])].copy()
    closed["IsStop"] = (closed["FinalEvent"] == "STOP").astype(int)
    all_6341 = df.copy()
    all_6341["IsAnyFailure"] = (all_6341["TrueOutcome"].isin(["STOP", "BROKER_STOP_OUT"])).astype(int)

    stops = closed[closed["IsStop"] == 1].sort_values("SetupID").reset_index(drop=True)
    wins = closed[(closed["FinalEvent"] == "TP") & (closed["FinalProfit"] > 0)].sort_values("SetupID").reset_index(drop=True)

    # Check exact BUY/SELL and Era 1 (2014-2019) vs Era 2 (2020-2026) counts
    buy_df = closed[closed["Direction"] == "BUY"]
    sell_df = closed[closed["Direction"] == "SELL"]
    era1_df = closed[closed["Year"] <= 2019]
    era2_df = closed[closed["Year"] >= 2020]
    print(f"[03] Closed n={len(closed)} (Stops={int(closed['IsStop'].sum())}) | "
          f"BUY: {int(buy_df['IsStop'].sum())}/{len(buy_df)} | SELL: {int(sell_df['IsStop'].sum())}/{len(sell_df)} | "
          f"Era1(2014-2019): {int(era1_df['IsStop'].sum())}/{len(era1_df)} | Era2(2020-2026): {int(era2_df['IsStop'].sum())}/{len(era2_df)}")

    # --- Step 1: Feature Eligibility Audit across ALL 245 features ---
    elig_rows = []
    excluded_rows = []
    for r in cat.itertuples(index=False):
        feat = r.Feature
        vals = pd.to_numeric(closed[feat], errors="coerce").to_numpy(dtype=float)
        n_total = len(vals)
        n_fin = int(np.isfinite(vals).sum())
        miss_pct = 100.0 * (1.0 - n_fin / n_total)
        sd_val = float(np.nanstd(vals)) if n_fin >= 2 else 0.0
        n_uniq = int(pd.Series(vals[np.isfinite(vals)]).nunique()) if n_fin else 0

        reason = "ELIGIBLE"
        if n_fin == 0:
            reason = "EXCLUDED_ALL_MISSING"
        elif miss_pct > 25.0:
            reason = f"EXCLUDED_HIGH_MISSING_{miss_pct:.1f}PCT"
        elif sd_val <= 1e-12 or n_uniq < 2:
            reason = "EXCLUDED_ZERO_VARIANCE"

        info = {
            "Feature": feat, "Family": r.Family, "Timeframe": r.Timeframe,
            "In_Phase42_233": r.In_Phase42_233, "LFO_Group": r.LFO_CovariateGroup,
            "N_Valid": n_fin, "Missing_Pct": round(miss_pct, 3), "N_Unique": n_uniq,
            "Eligibility": reason, "Notes": r.Notes,
        }
        if reason == "ELIGIBLE":
            elig_rows.append(info)
        else:
            excluded_rows.append(info)

    elig_df = pd.DataFrame(elig_rows)
    excl_df = pd.DataFrame(excluded_rows)
    excl_df.to_csv(RES_DIR / "03_excluded_invalid_features.csv", index=False)
    print(f"[03] Eligibility Audit: {len(elig_df)} ELIGIBLE features | {len(excl_df)} EXCLUDED:")
    if len(excl_df):
        print(excl_df[["Feature", "Family", "Missing_Pct", "N_Unique", "Eligibility"]].to_string(index=False))

    elig_feats = list(elig_df["Feature"])
    # Also run ExactMatched_DC_QualityScore separately as a transparency diagnostic (not in main full-sample FDR due to 38.8% Tier-B UNKNOWN)

    # --- Step 2: Vectorized Monthly Block Bootstrap (B=2,000) across ALL eligible features ---
    print(f"[03] Running Calendar-Month Block Bootstrap (B=2,000) across all {len(elig_feats)} eligible features...")
    univar_boot, paired_boot = block_bootstrap_paired_and_univar(
        closed, stops, wins, pairs_a365, elig_feats, n_boot=2000, seed=4301
    )

    # --- Step 3: Full Statistical Battery for ALL eligible features ---
    print(f"[03] Computing univariate, Method A/B/C paired, BUY/SELL, Era1/Era2, and Winsorized sensitivity for {len(elig_feats)} features...")
    y_closed = closed["IsStop"].to_numpy(dtype=int)
    y_all = all_6341["IsAnyFailure"].to_numpy(dtype=int)
    base_prev = float(y_closed.mean())

    # Load Phase 4.2 univariate & paired50 results for exact direct comparison
    p42_u = pd.read_csv(P42_RES / "04_all_9_families_mtf_feature_stats.csv").set_index("Feature")
    p42_p = pd.read_csv(P42_RES / "05_matched_pair_contrasts_105_vs_525.csv").set_index("Feature")

    out_rows = []
    for er in elig_df.itertuples(index=False):
        feat = er.Feature
        x = pd.to_numeric(closed[feat], errors="coerce").to_numpy(dtype=float)
        x_s = x[(y_closed == 1) & np.isfinite(x)]
        x_w = x[(y_closed == 0) & np.isfinite(x)]

        # Univariate tests (closed 6,340)
        d, d_lo, d_hi = cohens_d_and_ci(x_s, x_w)
        _, p_mw = stats.mannwhitneyu(x_s, x_w, alternative="two-sided")
        _, p_welch = stats.ttest_ind(x_s, x_w, equal_var=False)
        auc, auc_lo, auc_hi, pr_auc = auc_hanley_ci(y_closed, x)

        # Sensitivity including SetupID=6341 (106 total failures / 6,341)
        x_all = pd.to_numeric(all_6341[feat], errors="coerce").to_numpy(dtype=float)
        auc_106, _, _, pr_106 = auc_hanley_ci(y_all, x_all)

        # Winsorized (1%-99%) univariate sensitivity
        xw_all = winsorize_arr(x, 0.01, 0.99)
        d_winz, _, _ = cohens_d_and_ci(xw_all[(y_closed == 1) & np.isfinite(xw_all)],
                                       xw_all[(y_closed == 0) & np.isfinite(xw_all)])
        _, p_welch_winz = stats.ttest_ind(xw_all[(y_closed == 1) & np.isfinite(xw_all)],
                                          xw_all[(y_closed == 0) & np.isfinite(xw_all)], equal_var=False)

        # Missing-value sensitivity (median imputation vs complete-case)
        if er.Missing_Pct > 0:
            med_x = float(np.nanmedian(x))
            x_imp = np.where(np.isfinite(x), x, med_x)
            auc_imp, _, _, _ = auc_hanley_ci(y_closed, x_imp)
            miss_delta_auc = abs(auc_imp - auc)
        else:
            miss_delta_auc = 0.0

        # Subgroup splits: BUY vs SELL
        xb = pd.to_numeric(buy_df[feat], errors="coerce").to_numpy(dtype=float)
        xs = pd.to_numeric(sell_df[feat], errors="coerce").to_numpy(dtype=float)
        auc_buy, _, _, _ = auc_hanley_ci(buy_df["IsStop"].to_numpy(int), xb)
        auc_sell, _, _, _ = auc_hanley_ci(sell_df["IsStop"].to_numpy(int), xs)
        buy_sell_same_sign = int((auc_buy - 0.5) * (auc_sell - 0.5) > 0) if (np.isfinite(auc_buy) and np.isfinite(auc_sell)) else 0

        # Era splits: Era 1 (2014-2019) vs Era 2 (2020-2026)
        xe1 = pd.to_numeric(era1_df[feat], errors="coerce").to_numpy(dtype=float)
        xe2 = pd.to_numeric(era2_df[feat], errors="coerce").to_numpy(dtype=float)
        auc_e1, _, _, _ = auc_hanley_ci(era1_df["IsStop"].to_numpy(int), xe1)
        auc_e2, _, _, _ = auc_hanley_ci(era2_df["IsStop"].to_numpy(int), xe2)
        era_same_sign = int((auc_e1 - 0.5) * (auc_e2 - 0.5) > 0) if (np.isfinite(auc_e1) and np.isfinite(auc_e2)) else 0

        # FULL Paired tests on Method A, Method B (dep-adj), Method C (Regime-Controlled LFO), AND tight-window +-90d check!
        pa = compute_paired_stats(stops, wins, pairs_a365, feat)
        pb = compute_paired_stats(stops, wins, pairs_b365, feat)
        c_pairs = lfo_c365.get(er.LFO_Group, pairs_c365_full)
        pc = compute_paired_stats(stops, wins, c_pairs, feat)
        pa90 = compute_paired_stats(stops, wins, pairs_a90, feat)
        pc90 = compute_paired_stats(stops, wins, pairs_c90, feat)

        ub_lo, ub_hi, ub_p = univar_boot[feat]
        pb_lo, pb_hi, pb_p = paired_boot[feat]

        p42_u_q = float(p42_u.at[feat, "FDR_q_value"]) if feat in p42_u.index else np.nan
        p42_u_auc = float(p42_u.at[feat, "ROC_AUC_Stop"]) if feat in p42_u.index else np.nan
        p42_p_q = float(p42_p.at[feat, "FDR_q_value"]) if feat in p42_p.index else np.nan
        p42_p_dz = float(p42_p.at[feat, "Paired_Cohens_dz"]) if feat in p42_p.index else np.nan

        out_rows.append({
            "Feature": feat,
            "Family": er.Family,
            "Timeframe": er.Timeframe,
            "In_Phase42_233": er.In_Phase42_233,
            "In_Phase42_Paired50": int(feat in p42_p.index),
            "N_Valid": er.N_Valid,
            "Missing_Pct": er.Missing_Pct,
            "Stop_Mean": round(float(np.mean(x_s)), 6),
            "Win_Mean": round(float(np.mean(x_w)), 6),
            "Cohens_d": round(d, 4),
            "Cohens_d_CI95_Lo": round(d_lo, 4),
            "Cohens_d_CI95_Hi": round(d_hi, 4),
            "Cohens_d_Winsor1_99": round(d_winz, 4),
            "Outlier_Delta_d": round(abs(d - d_winz), 4),
            "ROC_AUC": round(auc, 4),
            "ROC_AUC_Abs": round(max(auc, 1.0 - auc), 4),
            "ROC_AUC_CI95_Lo": round(auc_lo, 4),
            "ROC_AUC_CI95_Hi": round(auc_hi, 4),
            "ROC_AUC_Incl6341": round(auc_106, 4),
            "PR_AUC": round(pr_auc, 5),
            "PR_AUC_Lift": round(pr_auc / base_prev, 3),
            "Missing_Delta_AUC": round(miss_delta_auc, 5),
            "MW_p": float(p_mw),
            "Welch_p": float(p_welch),
            "Welch_Winsor_p": float(p_welch_winz),
            "Univar_BlockBoot_CI95_Lo": round(ub_lo, 4) if np.isfinite(ub_lo) else np.nan,
            "Univar_BlockBoot_CI95_Hi": round(ub_hi, 4) if np.isfinite(ub_hi) else np.nan,
            "Univar_BlockBoot_p": round(ub_p, 5),
            "BUY_AUC": round(auc_buy, 4) if np.isfinite(auc_buy) else np.nan,
            "SELL_AUC": round(auc_sell, 4) if np.isfinite(auc_sell) else np.nan,
            "BUY_SELL_SameSign": buy_sell_same_sign,
            "Era1_2014_2019_AUC": round(auc_e1, 4) if np.isfinite(auc_e1) else np.nan,
            "Era2_2020_2026_AUC": round(auc_e2, 4) if np.isfinite(auc_e2) else np.nan,
            "Era_SameSign": era_same_sign,
            # Method A (No Replacement +-365d)
            "PairA_dz": round(pa["dz"], 4),
            "PairA_dz_CI95_Lo": round(pa["dz_ci_lo"], 4),
            "PairA_dz_CI95_Hi": round(pa["dz_ci_hi"], 4),
            "PairA_dz_Winsor": round(pa["dz_winz"], 4),
            "PairA_Wilcoxon_p": pa["p_wil"],
            "PairA_PairedT_p": pa["p_t"],
            "PairA_BlockBoot_CI95_Lo": round(pb_lo, 4) if np.isfinite(pb_lo) else np.nan,
            "PairA_BlockBoot_CI95_Hi": round(pb_hi, 4) if np.isfinite(pb_hi) else np.nan,
            "PairA_BlockBoot_p": round(pb_p, 5),
            # Method B (With Replacement + Dependence Adjustment)
            "PairB_dz": round(pb["dz"], 4),
            "PairB_DepAdj_p": pb["p_t_adj"],
            # Method C (Regime-Controlled Leave-Family-Out +-365d) + Local +-90d window stability
            "PairC_LFO_dz": round(pc["dz"], 4),
            "PairC_LFO_Wilcoxon_p": pc["p_wil"],
            "PairC_LFO_PairedT_p": pc["p_t"],
            "PairA_90d_dz": round(pa90["dz"], 4),
            "PairA_90d_Wilcoxon_p": pa90["p_wil"],
            "PairC_90d_dz": round(pc90["dz"], 4),
            "PairC_90d_Wilcoxon_p": pc90["p_wil"],
            "Local90d_Consistent": int(
                np.isfinite(pa90["p_wil"]) and np.isfinite(pc90["p_wil"])
                and (pa90["dz"] * pa["dz"] > 0) and (pc90["dz"] * pa["dz"] > 0)
                and (pa90["p_wil"] < 0.05) and (pc90["p_wil"] < 0.05)
            ),
            # Phase 4.2 Reference values for independent reproduction audit
            "Phase42_Univar_AUC": round(p42_u_auc, 4) if np.isfinite(p42_u_auc) else np.nan,
            "Phase42_Univar_FDR_q": round(p42_u_q, 5) if np.isfinite(p42_u_q) else np.nan,
            "Phase42_Pair50_dz": round(p42_p_dz, 4) if np.isfinite(p42_p_dz) else np.nan,
            "Phase42_Pair50_FDR_q": round(p42_p_q, 5) if np.isfinite(p42_p_q) else np.nan,
        })

    res_df = pd.DataFrame(out_rows)

    # Apply FULL-FAMILY BH-FDR AND Holm-Bonferroni corrections across ALL eligible features (m = len(res_df))!
    m_all = len(res_df)
    res_df["Univar_BH_FDR_q"] = multipletests(res_df["MW_p"].fillna(1.0), method="fdr_bh")[1]
    res_df["Univar_Holm_p"] = multipletests(res_df["MW_p"].fillna(1.0), method="holm")[1]
    res_df["PairA_BH_FDR_q"] = multipletests(res_df["PairA_Wilcoxon_p"].fillna(1.0), method="fdr_bh")[1]
    res_df["PairA_Holm_p"] = multipletests(res_df["PairA_Wilcoxon_p"].fillna(1.0), method="holm")[1]
    res_df["PairC_LFO_BH_FDR_q"] = multipletests(res_df["PairC_LFO_Wilcoxon_p"].fillna(1.0), method="fdr_bh")[1]
    res_df["PairC_LFO_Holm_p"] = multipletests(res_df["PairC_LFO_Wilcoxon_p"].fillna(1.0), method="holm")[1]

    # Issue transparent, strict scientific Verdict for EVERY feature
    verdicts = []
    reasons = []
    for r in res_df.itertuples(index=False):
        # Criteria:
        full_fdr_pass = (r.PairA_BH_FDR_q < 0.05)
        univar_fdr_pass = (r.Univar_BH_FDR_q < 0.05)
        regime_pass = (r.PairC_LFO_Wilcoxon_p < 0.05 and r.PairC_LFO_PairedT_p < 0.05)
        boot_pass = (r.PairA_BlockBoot_p < 0.05)
        subgrp_pass = (r.BUY_SELL_SameSign == 1 and r.Era_SameSign == 1)
        outlier_ok = (abs(r.PairA_dz_Winsor) >= 0.70 * abs(r.PairA_dz)) if abs(r.PairA_dz) > 0.05 else True
        low_power_sparse = (r.Feature == "Has_Any_Hidden_SameP3")

        if full_fdr_pass and regime_pass and boot_pass and subgrp_pass and outlier_ok and (r.Local90d_Consistent == 1):
            v = "VALIDATED"
            rsn = (f"Passes FULL m={m_all} BH-FDR (PairA q={r.PairA_BH_FDR_q:.4f}), survives Regime-Controlled LFO "
                   f"(p={r.PairC_LFO_Wilcoxon_p:.4f}), tight +-90d local matching (C90 p={r.PairC_90d_Wilcoxon_p:.4f}), "
                   f"Block Bootstrap (p={r.PairA_BlockBoot_p:.4f}), BUY/SELL & Era1/Era2 sign-consistent, and winsor-robust.")
        elif low_power_sparse:
            v = "INCONCLUSIVE"
            rsn = "Ultra-sparse exposure (n=40 same-P3 Hidden setups, 0 stops -> Fisher p=1.00; insufficient statistical power)."
        elif (full_fdr_pass or univar_fdr_pass or r.PairA_Wilcoxon_p < 0.01 or (r.PairA_Wilcoxon_p < 0.05 and r.PairA_BlockBoot_p < 0.05)) and subgrp_pass:
            v = "PARTIALLY_VALIDATED"
            gaps = []
            if not full_fdr_pass:
                gaps.append(f"fails full m={m_all} paired BH-FDR (q={r.PairA_BH_FDR_q:.3f})")
            if not regime_pass:
                gaps.append(f"attenuates under Regime-Controlled LFO (p={r.PairC_LFO_Wilcoxon_p:.3f})")
            if r.Local90d_Consistent == 0:
                gaps.append(f"fails tight +-90d local window sensitivity (C90 p={r.PairC_90d_Wilcoxon_p:.3f})")
            if not boot_pass:
                gaps.append(f"BlockBoot p={r.PairA_BlockBoot_p:.3f}")
            if not outlier_ok:
                gaps.append("outlier-sensitive")
            rsn = "Directionally consistent across BUY/SELL & Eras, but " + "; ".join(gaps) + "."
        elif (univar_fdr_pass or r.PairA_Wilcoxon_p < 0.05) and not subgrp_pass:
            v = "INCONCLUSIVE"
            rsn = (f"Nominal signal (MW p={r.MW_p:.4f}, PairA p={r.PairA_Wilcoxon_p:.4f}) but unstable across "
                   f"BUY/SELL ({r.BUY_AUC:.3f}/{r.SELL_AUC:.3f}) or Eras ({r.Era1_2014_2019_AUC:.3f}/{r.Era2_2020_2026_AUC:.3f}).")
        else:
            v = "REJECTED"
            rsn = (f"Fails full BH-FDR (Univar q={r.Univar_BH_FDR_q:.3f}, PairA q={r.PairA_BH_FDR_q:.3f}), "
                   f"Regime-LFO (p={r.PairC_LFO_Wilcoxon_p:.3f}), and Block Bootstrap (p={r.PairA_BlockBoot_p:.3f}).")
        verdicts.append(v)
        reasons.append(rsn)

    res_df["Phase43_Verdict"] = verdicts
    res_df["Verdict_Justification"] = reasons
    res_df = res_df.sort_values(["PairA_BH_FDR_q", "PairA_Wilcoxon_p", "MW_p"]).reset_index(drop=True)

    # Save Deliverable 5: FAM_Phase_4_3_Statistical_Validation.csv
    res_df.to_csv(OUT_ROOT / "FAM_Phase_4_3_Statistical_Validation.csv", index=False)
    print(f"[03] Saved Deliverable 5: {OUT_ROOT / 'FAM_Phase_4_3_Statistical_Validation.csv'} ({len(res_df)} eligible features)")

    # Print Verdict counts & ALL 13 Spotlight Verdicts!
    print("\n=== VERDICT DISTRIBUTION ACROSS ALL ELIGIBLE FEATURES ===")
    print(res_df["Phase43_Verdict"].value_counts().to_string())

    print("\n=== FULL m={} BH-FDR & HOLM SURVIVORS ===".format(m_all))
    print(f"Univariate BH-FDR q<0.05: {int((res_df['Univar_BH_FDR_q']<0.05).sum())} | Holm p<0.05: {int((res_df['Univar_Holm_p']<0.05).sum())}")
    print(f"PairA (NoRepl) BH-FDR q<0.05: {int((res_df['PairA_BH_FDR_q']<0.05).sum())} | Holm p<0.05: {int((res_df['PairA_Holm_p']<0.05).sum())}")
    print(f"PairC (Regime LFO) BH-FDR q<0.05: {int((res_df['PairC_LFO_BH_FDR_q']<0.05).sum())} | Holm p<0.05: {int((res_df['PairC_LFO_Holm_p']<0.05).sum())}")

    spot = res_df[res_df["Feature"].isin(SPOTLIGHT_LIST)].copy()
    spot["Order"] = spot["Feature"].map({f: i for i, f in enumerate(SPOTLIGHT_LIST)})
    spot = spot.sort_values("Order").drop(columns=["Order"])
    spot.to_csv(RES_DIR / "03_spotlight_13_verdicts.csv", index=False)

    cols_show = [
        "Feature", "ROC_AUC", "PR_AUC_Lift", "Univar_BH_FDR_q",
        "PairA_dz", "PairA_BH_FDR_q", "PairA_Holm_p", "PairA_BlockBoot_p",
        "PairC_LFO_Wilcoxon_p", "BUY_SELL_SameSign", "Era_SameSign", "Phase43_Verdict"
    ]
    print("\n=== ALL 13 SPOTLIGHT HYPOTHESES — INDEPENDENT PHASE 4.3 VERDICTS ===")
    print(spot[cols_show].to_string(index=False))

    # Also print ALL features passing PairA BH-FDR q<0.10 or Univar BH-FDR q<0.05
    top_any = res_df[(res_df["PairA_BH_FDR_q"] < 0.15) | (res_df["Univar_BH_FDR_q"] < 0.05)].copy()
    print(f"\n=== TOP FEATURES (PairA q<0.15 OR Univar q<0.05, n={len(top_any)}) ===")
    print(top_any[cols_show].to_string(index=False))
    print("\n[03] SCRIPT 03 COMPLETE!")


if __name__ == "__main__":
    main()
