#!/usr/bin/env python3
"""Module 3: Unbiased Real-Time Divergence Quality Audit (Section 4, All 9 Required Families).

Generates:
  - 09_divergence_quality_9features.csv (Zero-leakage Train/Val/Test/2025 AUCs, Inside-D AUCs,
    Multivariate Logistic partial effects controlling for log(D)+Direction+Year with BH-FDR,
    and Direct MarketEdge 60m/240m signal quality correlation!)
  - 10_line_clear_market_edge_audit.csv (Direct raw MarketEdge comparison of LineClearPass=1 vs 0
    across all REGULAR research candidates including 167,238 MINOR REGULAR!)
"""
from __future__ import annotations

import pathlib
from typing import List, Tuple

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import minimize
from sklearn.metrics import roc_auc_score


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    q = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if not ok.any():
        return q
    pv = p[ok]
    m = len(pv)
    order = np.argsort(pv)
    ranked = pv[order]
    adj = ranked * m / np.arange(1, m + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)
    out = np.empty(m)
    out[order] = adj
    q[ok] = out
    return q


def logistic_partial_test(df_sub: pd.DataFrame, feat_s: pd.Series, target_col: str) -> Tuple[float, float, float, float]:
    """Fit binary logistic regression: Target ~ z(feat) + log(D) + IsBuy + Year_c.

    Returns (beta_1sd, odds_ratio_1sd, wald_z, p_value) for standardized feature.
    """
    tmp = pd.DataFrame({
        "x": pd.to_numeric(feat_s, errors="coerce"),
        "logD": np.log(df_sub["D"].clip(lower=1e-4)),
        "buy": df_sub["IsBuy"].astype(float),
        "yr": (df_sub["Year"] - 2020.0) / 5.0,
        "y": df_sub[target_col].astype(float),
    }).dropna()
    if len(tmp) < 100 or tmp["x"].std() < 1e-12 or tmp["y"].nunique() < 2:
        return np.nan, np.nan, np.nan, np.nan
    xz = (tmp["x"] - tmp["x"].mean()) / tmp["x"].std()
    X = np.column_stack([np.ones(len(tmp)), xz.to_numpy(), tmp["logD"].to_numpy(), tmp["buy"].to_numpy(), tmp["yr"].to_numpy()])
    y = tmp["y"].to_numpy()

    def nll(w: np.ndarray) -> float:
        z = np.clip(X @ w, -30.0, 30.0)
        return float(np.sum(np.logaddexp(0.0, z) - y * z) + 1e-6 * np.sum(w[1:] ** 2))

    def grad(w: np.ndarray) -> np.ndarray:
        z = np.clip(X @ w, -30.0, 30.0)
        p = 1.0 / (1.0 + np.exp(-z))
        g = X.T @ (p - y)
        g[1:] += 2e-6 * w[1:]
        return g

    res = minimize(nll, np.zeros(X.shape[1]), jac=grad, method="BFGS")
    w = res.x
    z_lin = np.clip(X @ w, -30.0, 30.0)
    p_hat = 1.0 / (1.0 + np.exp(-z_lin))
    W = p_hat * (1.0 - p_hat)
    H = (X.T * W) @ X + np.diag([0.0] + [2e-6] * (X.shape[1] - 1))
    try:
        cov = np.linalg.inv(H)
        se = float(np.sqrt(max(cov[1, 1], 1e-18)))
    except np.linalg.LinAlgError:
        return np.nan, np.nan, np.nan, np.nan
    beta = float(w[1])
    z_val = beta / se
    p_val = float(2.0 * stats.norm.sf(abs(z_val)))
    return round(beta, 4), round(float(np.exp(beta)), 4), round(z_val, 3), round(p_val, 6)


def run_divergence_quality_audit(df: pd.DataFrame, lc_me_summary: pd.DataFrame, out_dir: pathlib.Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Evaluate all 9 required real-time divergence quality feature families without prior bias."""
    # Construct feature registry covering all 9 Section-4 families + structural reference benchmarks
    f_specs: List[Tuple[str, str, pd.Series, str]] = [
        # Family 1: RSI Divergence Strength
        ("1_RSI_Strength", "RSISpread_abs (|P3_RSI - P1_RSI|)", df["RSISpread_abs"], "RealTime_ClosedPivot"),
        ("1_RSI_Strength", "RSI_Leg23_abs (|P3_RSI - P2_RSI|)", (pd.to_numeric(df["P3RSI"], errors="coerce") - pd.to_numeric(df["P2RSI"], errors="coerce")).abs(), "RealTime_ClosedPivot"),
        # Family 2: Pivot Prominence
        ("2_Pivot_Prominence", "MinPromATR14", pd.to_numeric(df["MinPromATR14"], errors="coerce"), "RealTime_ClosedPivot"),
        ("2_Pivot_Prominence", "PromP3ATR14", pd.to_numeric(df["PromP3ATR14"], errors="coerce"), "RealTime_ClosedPivot"),
        # Family 3: Price Displacement / ATR
        ("3_Price_Displacement", "PriceSpreadATR14", pd.to_numeric(df["PriceSpreadATR14"], errors="coerce"), "RealTime_ClosedPivot"),
        ("3_Price_Displacement", "PriceSpreadATR4", pd.to_numeric(df["PriceSpreadATR4"], errors="coerce"), "RealTime_ClosedPivot"),
        # Family 4: Pivot Symmetry
        ("4_Pivot_Symmetry", "GapSymmetry (min/max Gap)", pd.to_numeric(df["GapSymmetry"], errors="coerce"), "RealTime_ClosedPivot"),
        ("4_Pivot_Symmetry", "DivSpan (P3-P1 bars)", pd.to_numeric(df["Span"], errors="coerce"), "RealTime_ClosedPivot"),
        ("4_Pivot_Symmetry", "Gap12 (P2-P1 bars)", pd.to_numeric(df["Gap12"], errors="coerce"), "RealTime_ClosedPivot"),
        ("4_Pivot_Symmetry", "Gap23 (P3-P2 bars)", pd.to_numeric(df["Gap23"], errors="coerce"), "RealTime_ClosedPivot"),
        # Family 5: M5 / M15 / H1 Trend Alignment
        ("5_MTF_Trend", "M5_DI_Signed (shift=1)", df["M5_DI_Signed"], "RealTime_MTF_Shift1"),
        ("5_MTF_Trend", "M15_DI_Signed (shift=1)", df["M15_DI_Signed"], "RealTime_MTF_Shift1"),
        ("5_MTF_Trend", "M30_DI_Signed (shift=1)", df["M30_DI_Signed"], "RealTime_MTF_Shift1"),
        ("5_MTF_Trend", "H1_DI_Signed (shift=1)", df["H1_DI_Signed"], "RealTime_MTF_Shift1"),
        ("5_MTF_Trend", "H4_DI_Signed (shift=1)", df["H4_DI_Signed"], "RealTime_MTF_Shift1"),
        ("5_MTF_Trend", "M15_ADX (shift=1)", pd.to_numeric(df["M15_ADX"], errors="coerce"), "RealTime_MTF_Shift1"),
        ("5_MTF_Trend", "H1_ADX (shift=1)", pd.to_numeric(df["H1_ADX"], errors="coerce"), "RealTime_MTF_Shift1"),
        # Family 6: EMA200 Distance
        ("6_EMA200_Distance", "M1_EMA200Dist_Signed (ATR)", df["M1_EMA200Dist_Signed"], "RealTime_MTF_Shift1"),
        ("6_EMA200_Distance", "M5_EMA200Dist_Signed (ATR)", df["M5_EMA200Dist_Signed"], "RealTime_MTF_Shift1"),
        ("6_EMA200_Distance", "M15_EMA200Dist_Signed (ATR)", df["M15_EMA200Dist_Signed"], "RealTime_MTF_Shift1"),
        ("6_EMA200_Distance", "H1_EMA200Dist_Signed (ATR)", df["H1_EMA200Dist_Signed"], "RealTime_MTF_Shift1"),
        ("6_EMA200_Distance", "TargetEMA200_Dist_in_D", df["TargetEMA200_Dist_in_D"], "RealTime_PreOrder"),
        # Family 7: Gann Alignment
        ("7_Gann_Alignment", "Gann_Aligned_Count (0..6 TFs)", pd.to_numeric(df["Gann_Aligned_Count"], errors="coerce"), "RealTime_AsOf_Signal"),
        ("7_Gann_Alignment", "Gann_M1_Aligned (0/1)", pd.to_numeric(df["Gann_M1_Aligned"], errors="coerce"), "RealTime_AsOf_Signal"),
        ("7_Gann_Alignment", "Gann_M1_Dist1x1ATR_Signed", np.where(df["IsBuy"], 1.0, -1.0) * pd.to_numeric(df["Gann_M1_Dist1x1ATR"], errors="coerce"), "RealTime_AsOf_Signal"),
        # Family 8: RSI Pivot Lag
        ("8_RSI_Pivot_Lag", "RSILag3 (P3 bar - P3 RSI bar)", df["RSILag3_int"].astype(float), "RealTime_ClosedPivot"),
        ("8_RSI_Pivot_Lag", "RSILag1 (P1 bar - P1 RSI bar)", pd.to_numeric(df["RSILag1"], errors="coerce"), "RealTime_ClosedPivot"),
        ("8_RSI_Pivot_Lag", "RSILag2 (P2 bar - P2 RSI bar)", pd.to_numeric(df["RSILag2"], errors="coerce"), "RealTime_ClosedPivot"),
        # Reference Structural Risk Features (for scale comparison)
        ("0_Ref_LadderScale", "D_bps (D / GoldPrice * 1e4)", df["D_bps"], "RealTime_PreOrder"),
        ("0_Ref_LadderScale", "D_USD (BaseATRDistance)", df["D"], "RealTime_PreOrder"),
        ("0_Ref_LadderScale", "SpreadToD (Spread / D)", df["SpreadToD"], "RealTime_PreOrder"),
    ]

    m_tr = df["Year"] <= 2018
    m_val = (df["Year"] >= 2019) & (df["Year"] <= 2021)
    m_te = (df["Year"] >= 2022) & (df["Year"] <= 2024)
    m_25 = df["Year"] == 2025
    m_d13 = (df["D"] >= 1.0) & (df["D"] < 3.0)

    def directional_auc(ser: pd.Series, target: pd.Series, train_mask: pd.Series, eval_mask: pd.Series) -> Tuple[float, str]:
        ok_tr = train_mask & ser.notna()
        if ok_tr.sum() < 50 or ser[ok_tr].nunique() < 2 or target[ok_tr].nunique() < 2:
            return np.nan, "?"
        raw_tr = roc_auc_score(target[ok_tr], ser[ok_tr])
        sgn = 1.0 if raw_tr >= 0.5 else -1.0
        dir_lbl = "+" if sgn > 0 else "-"
        ok_ev = eval_mask & ser.notna()
        if ok_ev.sum() < 30 or ser[ok_ev].nunique() < 2 or target[ok_ev].nunique() < 2:
            return np.nan, dir_lbl
        return round(float(roc_auc_score(target[ok_ev], sgn * ser[ok_ev])), 4), dir_lbl

    rows = []
    for fam, fname, raw_ser, causal_tag in f_specs:
        ser = pd.Series(raw_ser, index=df.index, dtype=float)
        # Direction learned strictly on Train (2014-2018) for zero-leakage OOS AUC!
        auc_s4_tr, dir_s4 = directional_auc(ser, df["IsStep4"], m_tr, m_tr)
        auc_s4_val, _ = directional_auc(ser, df["IsStep4"], m_tr, m_val)
        auc_s4_te, _ = directional_auc(ser, df["IsStep4"], m_tr, m_te)
        auc_s4_25, _ = directional_auc(ser, df["IsStep4"], m_tr, m_25)
        auc_s4_d13, _ = directional_auc(ser, df["IsStep4"], m_tr, m_d13)

        auc_s5_tr, dir_s5 = directional_auc(ser, df["IsStep5"], m_tr, m_tr)
        auc_s5_oos, _ = directional_auc(ser, df["IsStep5"], m_tr, ~m_tr)
        auc_s5_d13, _ = directional_auc(ser, df["IsStep5"], m_tr, m_d13)

        auc_st_oos, dir_st = directional_auc(ser, df["IsStop"], m_tr, ~m_tr)

        # Multivariate Logistic controlling for log(D), Direction, Year on full 5,742
        b_s4, or_s4, z_s4, p_s4 = logistic_partial_test(df, ser, "IsStep4")
        b_s5, or_s5, z_s5, p_s5 = logistic_partial_test(df, ser, "IsStep5")
        b_st, or_st, z_st, p_st = logistic_partial_test(df, ser, "IsStop")

        # Direct MarketEdge forward signal quality (60m & 240m bps)
        ok_me = ser.notna() & df["bps_60m"].notna()
        rho_60, p_rho_60 = stats.spearmanr(ser[ok_me], df.loc[ok_me, "bps_60m"]) if ok_me.sum() > 50 else (np.nan, np.nan)
        ok_me240 = ser.notna() & df["bps_240m"].notna()
        rho_240, _ = stats.spearmanr(ser[ok_me240], df.loc[ok_me240, "bps_240m"]) if ok_me240.sum() > 50 else (np.nan, np.nan)
        # Q4 - Q1 bps_60m spread
        if ok_me.sum() > 100 and ser[ok_me].nunique() >= 4:
            q25, q75 = np.percentile(ser[ok_me], [25, 75])
            bps_hi = float(df.loc[ok_me & (ser >= q75), "bps_60m"].mean())
            bps_lo = float(df.loc[ok_me & (ser <= q25), "bps_60m"].mean())
            q4_q1_bps = round(bps_hi - bps_lo, 3)
        else:
            q4_q1_bps = np.nan

        rows.append({
            "Family": fam,
            "Feature": fname,
            "CausalityStatus": causal_tag,
            "Valid_N": int(ser.notna().sum()),
            "RiskDir_S4_Train": dir_s4,
            "AUC_S4_Train14_18": auc_s4_tr,
            "AUC_S4_Val19_21": auc_s4_val,
            "AUC_S4_Test22_24": auc_s4_te,
            "AUC_S4_Stress2025": auc_s4_25,
            "AUC_S4_Inside_D13": auc_s4_d13,
            "AUC_S5_Train14_18": auc_s5_tr,
            "AUC_S5_OOS19_25": auc_s5_oos,
            "AUC_S5_Inside_D13": auc_s5_d13,
            "AUC_Stop_OOS19_25": auc_st_oos,
            "Logit_S4_Beta1SD_ctrlD": b_s4,
            "Logit_S4_OR1SD_ctrlD": or_s4,
            "Logit_S4_z_ctrlD": z_s4,
            "Logit_S4_p_ctrlD": p_s4,
            "Logit_S5_p_ctrlD": p_s5,
            "Logit_Stop_p_ctrlD": p_st,
            "MarketEdge_Rho_60m": round(float(rho_60), 4) if pd.notna(rho_60) else np.nan,
            "MarketEdge_p_60m": round(float(p_rho_60), 6) if pd.notna(p_rho_60) else np.nan,
            "MarketEdge_Rho_240m": round(float(rho_240), 4) if pd.notna(rho_240) else np.nan,
            "MarketEdge_Q4minusQ1_60m_bps": q4_q1_bps,
        })

    q_df = pd.DataFrame(rows)
    q_df["Logit_S4_qBH_ctrlD"] = np.round(bh_fdr(q_df["Logit_S4_p_ctrlD"].to_numpy()), 6)
    q_df["Logit_S5_qBH_ctrlD"] = np.round(bh_fdr(q_df["Logit_S5_p_ctrlD"].to_numpy()), 6)
    q_df["Logit_Stop_qBH_ctrlD"] = np.round(bh_fdr(q_df["Logit_Stop_p_ctrlD"].to_numpy()), 6)
    q_df["MarketEdge_qBH_60m"] = np.round(bh_fdr(q_df["MarketEdge_p_60m"].to_numpy()), 6)
    q_df.to_csv(out_dir / "09_divergence_quality_9features.csv", index=False)

    # Family 9: Direct Dual Line-Clear Validity Audit from raw MarketEdge (LineClearPass=1 vs 0)
    lc_out = lc_me_summary.copy()
    # Add two-sample Welch z-test comparing LineClearPass=1 vs LineClearPass=0 within each PivotScale at 60m & 240m
    z_rows = []
    for scale in sorted(lc_out["PivotScale"].unique()):
        s1 = lc_out[(lc_out["PivotScale"] == scale) & (lc_out["LineClearPass"] == 1)]
        s0 = lc_out[(lc_out["PivotScale"] == scale) & (lc_out["LineClearPass"] == 0)]
        if len(s1) == 1 and len(s0) == 1:
            r1, r0 = s1.iloc[0], s0.iloc[0]
            for h in ["15m", "60m", "240m"]:
                m1, sd1, n1 = r1[f"MeanBps_{h}"], r1[f"StdBps_{h}"], r1[f"N_{h}"]
                m0, sd0, n0 = r0[f"MeanBps_{h}"], r0[f"StdBps_{h}"], r0[f"N_{h}"]
                se = np.sqrt((sd1 ** 2) / max(1, n1) + (sd0 ** 2) / max(1, n0))
                z = (m1 - m0) / se if se > 0 else np.nan
                p = float(2.0 * stats.norm.sf(abs(z))) if pd.notna(z) else np.nan
                z_rows.append({
                    "PivotScale": scale, "Horizon": h,
                    "LC1_N": int(n1), "LC1_MeanBps": m1, "LC1_PosPct": r1[f"PosPct_{h}"],
                    "LC0_N": int(n0), "LC0_MeanBps": m0, "LC0_PosPct": r0[f"PosPct_{h}"],
                    "Diff_LC1_minus_LC0_Bps": round(m1 - m0, 4),
                    "Welch_z": round(float(z), 3), "Welch_p": round(p, 6),
                })
    z_df = pd.DataFrame(z_rows)
    # Merge comparison columns cleanly into lc_out or save both sections stacked with Section tag
    lc_out.insert(0, "TableSection", "RawSummary_ByScaleAndLineClear")
    z_df.insert(0, "TableSection", "WelchTest_LC1_vs_LC0")
    combined_lc = pd.concat([lc_out, z_df], ignore_index=True)
    combined_lc.to_csv(out_dir / "10_line_clear_market_edge_audit.csv", index=False)

    return q_df, combined_lc
