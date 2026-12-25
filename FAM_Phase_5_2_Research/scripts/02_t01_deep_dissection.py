#!/usr/bin/env python3
"""
FAM Phase 5.2 — Script 02:
Part 2: Deep Structural Dissection of T01 (Priority #1)

Covers all 7 items of Part 2 on real MT5 T01 (N=2,151 completed) & T00 (N=6,694 completed),
explicitly separating 2014-2025 (Development) vs 2014-2026 (Full Real MT5):
  2.1 RSI_M5_Slope5 distribution in TP vs STOP
  2.2 RSI behavior across all 6 timeframes (M1, M5, M15, M30, H1, H4)
  2.3 Pivot quality & divergence geometry (RX_Features 100% + DivergenceCandidates matched)
  2.4 ATR & pivot distances (raw + scale-invariant normalized ATR)
  2.5 Conditions for entering Step 4 & Step 5 (and Step 4-5 survivors vs casualties)
  2.6 Healthy cohorts rejected by T01 (inside T00 \ T01)
  2.7 Losing cohorts still entering T01 (inside real MT5 T01)
"""

from __future__ import annotations

import json
import pathlib
import warnings
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")

REPO_ROOT = pathlib.Path("/home/user/FAM")
CACHE_P52 = pathlib.Path("/tmp/fam_p52_cache")
RES_DIR = REPO_ROOT / "FAM_Phase_5_2_Research" / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    ok = np.isfinite(p)
    out = np.full_like(p, np.nan)
    if ok.sum() == 0:
        return out
    pv = p[ok]
    m = len(pv)
    order = np.argsort(pv)
    adj = np.empty(m, dtype=float)
    rmin = 1.0
    for rev_i, idx in enumerate(order[::-1]):
        rank = m - rev_i
        rmin = min(rmin, min(1.0, pv[idx] * m / rank))
        adj[idx] = rmin
    out[ok] = adj
    return out


def perf_dict(df: pd.DataFrame) -> dict:
    n = len(df)
    if n == 0:
        return {
            "N": 0, "Stops": 0, "StopRate_Pct": np.nan, "Step4Plus_Pct": np.nan,
            "Step5_Pct": np.nan, "Avg_TP_USD": np.nan, "Net_USD": 0.0,
            "PF": np.nan, "Exp_USD": np.nan,
        }
    st = int((df["FinalEvent"] == "STOP").sum())
    s4 = int((df["MaxStep"] >= 4).sum())
    s5 = int((df["MaxStep"] == 5).sum())
    tp_df = df[df["FinalEvent"] == "TP"]
    avg_tp = float(tp_df["FinalProfit"].mean()) if len(tp_df) > 0 else np.nan
    net = float(df["FinalProfit"].sum())
    gw = float(df.loc[df["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-df.loc[df["FinalProfit"] < 0, "FinalProfit"].sum())
    pf = gw / gl if gl > 0 else (np.inf if gw > 0 else np.nan)
    return {
        "N": n,
        "Stops": st,
        "StopRate_Pct": round(100.0 * st / n, 3),
        "Step4Plus_Pct": round(100.0 * s4 / n, 2),
        "Step5_Pct": round(100.0 * s5 / n, 2),
        "Avg_TP_USD": round(avg_tp, 3) if pd.notna(avg_tp) else np.nan,
        "Net_USD": round(net, 2),
        "PF": round(pf, 3) if np.isfinite(pf) else np.nan,
        "Exp_USD": round(net / n, 3),
    }


def mwu_auc(x_pos: np.ndarray, x_neg: np.ndarray) -> dict:
    """Compare positive event (e.g. STOP or Step4+) vs negative (TP or Step1-3)."""
    a = x_pos[np.isfinite(x_pos)]
    b = x_neg[np.isfinite(x_neg)]
    if len(a) < 3 or len(b) < 3:
        return {"N_Pos": len(a), "N_Neg": len(b), "Mean_Pos": np.nan, "Med_Pos": np.nan,
                "Mean_Neg": np.nan, "Med_Neg": np.nan, "AUC": np.nan, "RankBiserial_r": np.nan,
                "MWU_p": np.nan, "KS_p": np.nan}
    u, p_mwu = stats.mannwhitneyu(a, b, alternative="two-sided")
    auc = float(u / (len(a) * len(b)))
    rb = 2.0 * auc - 1.0
    _, p_ks = stats.ks_2samp(a, b)
    return {
        "N_Pos": int(len(a)),
        "N_Neg": int(len(b)),
        "Mean_Pos": round(float(np.mean(a)), 4),
        "Med_Pos": round(float(np.median(a)), 4),
        "Mean_Neg": round(float(np.mean(b)), 4),
        "Med_Neg": round(float(np.median(b)), 4),
        "AUC": round(auc, 4),
        "RankBiserial_r": round(rb, 4),
        "MWU_p": round(float(p_mwu), 6),
        "KS_p": round(float(p_ks), 6),
    }


def dual_period_perf(df: pd.DataFrame, label: str, group: str, extra: dict | None = None) -> dict:
    full = perf_dict(df)
    dev = perf_dict(df[df["Year"] <= 2025])
    y26 = perf_dict(df[df["Year"] == 2026])
    row = {"Group": group, "Cohort": label}
    if extra:
        row.update(extra)
    for k, v in full.items():
        row[f"Full_{k}"] = v
    for k in ["N", "Stops", "StopRate_Pct", "Step4Plus_Pct", "Avg_TP_USD", "Net_USD", "PF", "Exp_USD"]:
        row[f"Dev14_25_{k}"] = dev[k]
    for k in ["N", "Stops", "StopRate_Pct", "Net_USD", "PF"]:
        row[f"Y2026_{k}"] = y26[k]
    return row


def main():
    t00 = pd.read_pickle(CACHE_P52 / "master_T00.pkl")
    t01 = pd.read_pickle(CACHE_P52 / "master_T01.pkl")
    t00_c = t00[t00["IsCompleted"] == 1].copy()
    t01_c = t01[t01["IsCompleted"] == 1].copy()
    t01_dev = t01_c[t01_c["Year"] <= 2025].copy()

    # Exact rejected pool in T00: completed T00 setups with RSI_M5_Slope5 > -1.3185 (or not in T01 Gate ALLOW)
    g01 = pd.read_pickle(CACHE_P52 / "gate_T01.pkl").set_index("SignalID")
    t00_c["T01_GateDecision"] = t00_c["SignalID"].map(g01["GateDecision"])
    t00_rej = t00_c[t00_c["T01_GateDecision"] == "REJECT_FILTER"].copy()
    print(f"Loaded T00 completed={len(t00_c):,} | T01 completed={len(t01_c):,} (Dev14-25={len(t01_dev):,}) | T00 Rejected by T01={len(t00_rej):,}")

    # =========================================================================
    # 2.1 RSI_M5_Slope5 Distribution in TP vs STOP (T01 & full T00 spectrum)
    # =========================================================================
    print("[2.1] Auditing RSI_M5_Slope5 distribution in TP vs STOP...")
    bins_t01 = [
        ("B1_Extreme (<= -3.50)",       t01_c["RSI_M5_Slope5"] <= -3.50),
        ("B2_Deep (-3.50, -2.50]",      (t01_c["RSI_M5_Slope5"] > -3.50) & (t01_c["RSI_M5_Slope5"] <= -2.50)),
        ("B3_Strong (-2.50, -2.00]",    (t01_c["RSI_M5_Slope5"] > -2.50) & (t01_c["RSI_M5_Slope5"] <= -2.00)),
        ("B4_Moderate (-2.00, -1.60]",  (t01_c["RSI_M5_Slope5"] > -2.00) & (t01_c["RSI_M5_Slope5"] <= -1.60)),
        ("B5_Borderline (-1.60, -1.3185]", (t01_c["RSI_M5_Slope5"] > -1.60) & (t01_c["RSI_M5_Slope5"] <= -1.3185)),
    ]
    bins_t00 = [
        ("T00_Extreme (<= -3.50)",       t00_c["RSI_M5_Slope5"] <= -3.50),
        ("T00_Deep (-3.50, -2.50]",      (t00_c["RSI_M5_Slope5"] > -3.50) & (t00_c["RSI_M5_Slope5"] <= -2.50)),
        ("T00_Strong (-2.50, -2.00]",    (t00_c["RSI_M5_Slope5"] > -2.50) & (t00_c["RSI_M5_Slope5"] <= -2.00)),
        ("T00_Moderate (-2.00, -1.60]",  (t00_c["RSI_M5_Slope5"] > -2.00) & (t00_c["RSI_M5_Slope5"] <= -1.60)),
        ("T00_Borderline (-1.60, -1.3185]", (t00_c["RSI_M5_Slope5"] > -1.60) & (t00_c["RSI_M5_Slope5"] <= -1.3185)),
        ("T00_Rej_NearT02 (-1.3185, -0.7618]", (t00_c["RSI_M5_Slope5"] > -1.3185) & (t00_c["RSI_M5_Slope5"] <= -0.7618)),
        ("T00_Rej_MildNeg (-0.7618, 0.00]",    (t00_c["RSI_M5_Slope5"] > -0.7618) & (t00_c["RSI_M5_Slope5"] <= 0.00)),
        ("T00_Rej_MildPos (0.00, +1.00]",      (t00_c["RSI_M5_Slope5"] > 0.00) & (t00_c["RSI_M5_Slope5"] <= 1.00)),
        ("T00_Rej_StrongPos (> +1.00)",        t00_c["RSI_M5_Slope5"] > 1.00),
    ]
    slope_rows = []
    for lbl, m in bins_t01:
        slope_rows.append(dual_period_perf(t01_c[m], lbl, "Real_MT5_T01"))
    for lbl, m in bins_t00:
        slope_rows.append(dual_period_perf(t00_c[m], lbl, "Real_MT5_T00_Spectrum"))
    slope_df = pd.DataFrame(slope_rows)
    slope_df.to_csv(RES_DIR / "02_t01_rsi_slope_bins.csv", index=False)

    # Exact distribution stats TP vs STOP
    slope_dist = {}
    for name, df_src in [("T01_Full", t01_c), ("T01_Dev14_25", t01_dev), ("T00_Full", t00_c)]:
        sp = df_src.loc[df_src["IsStop"] == 1, "RSI_M5_Slope5"].values
        tp = df_src.loc[df_src["IsStop"] == 0, "RSI_M5_Slope5"].values
        d = mwu_auc(sp, tp)
        d["STOP_Quantiles_p10_25_50_75_90"] = [round(float(x), 4) for x in np.percentile(sp, [10, 25, 50, 75, 90])]
        d["TP_Quantiles_p10_25_50_75_90"] = [round(float(x), 4) for x in np.percentile(tp, [10, 25, 50, 75, 90])]
        slope_dist[name] = d

    # =========================================================================
    # 2.2 RSI Behavior Across All 6 Timeframes (M1, M5, M15, M30, H1, H4)
    # =========================================================================
    print("[2.2] Auditing RSI level, extremity & direction-signed slope across all 6 TFs...")
    rsi6_rows = []
    for scope_name, df_src in [("T01_Full", t01_c), ("T01_Dev14_25", t01_dev), ("T00_Full", t00_c)]:
        for tf in TFS:
            for feat_type, col in [
                ("Dir_RSISlope5", f"Dir_{tf}_RSISlope5"),
                ("Dir_RSI_Extremity", f"Dir_{tf}_RSI_Extremity"),
                ("Raw_RSI", f"{tf}_RSI"),
            ]:
                st = mwu_auc(
                    df_src.loc[df_src["IsStop"] == 1, col].values,
                    df_src.loc[df_src["IsStop"] == 0, col].values,
                )
                st_s4 = mwu_auc(
                    df_src.loc[df_src["MaxStep"] >= 4, col].values,
                    df_src.loc[df_src["MaxStep"] < 4, col].values,
                )
                rsi6_rows.append({
                    "Scope": scope_name, "Timeframe": tf, "Feature_Type": feat_type, "Column": col,
                    **{f"STOP_{k}": v for k, v in st.items()},
                    "Step4Plus_AUC": st_s4["AUC"], "Step4Plus_MWU_p": st_s4["MWU_p"],
                })
        # Multi-TF RSI count composites
        for col in ["RSI_SlopeNegCount_6TF", "RSI_SlopeStrongNegCount_6TF", "Mean_Dir_RSISlope5_6TF", "Mean_Dir_RSISlope5_HTF"]:
            st = mwu_auc(
                df_src.loc[df_src["IsStop"] == 1, col].values,
                df_src.loc[df_src["IsStop"] == 0, col].values,
            )
            st_s4 = mwu_auc(
                df_src.loc[df_src["MaxStep"] >= 4, col].values,
                df_src.loc[df_src["MaxStep"] < 4, col].values,
            )
            rsi6_rows.append({
                "Scope": scope_name, "Timeframe": "MTF_6TF", "Feature_Type": "Composite", "Column": col,
                **{f"STOP_{k}": v for k, v in st.items()},
                "Step4Plus_AUC": st_s4["AUC"], "Step4Plus_MWU_p": st_s4["MWU_p"],
            })

    rsi6_df = pd.DataFrame(rsi6_rows)
    for sc in rsi6_df["Scope"].unique():
        mask = rsi6_df["Scope"] == sc
        rsi6_df.loc[mask, "STOP_BH_FDR_q"] = np.round(bh_fdr(rsi6_df.loc[mask, "STOP_MWU_p"].values), 6)
    rsi6_df.to_csv(RES_DIR / "02_t01_rsi_6tf_audit.csv", index=False)

    # Also stratify T01 by MTF RSI slope negative count (0..6) & H1/H4 RSI slope sign
    mtf_rsi_strata = []
    for k_lbl, m in [
        ("RSI_NegCount_1_2 (Weak MTF)", t01_c["RSI_SlopeNegCount_6TF"] <= 2),
        ("RSI_NegCount_3 (Split MTF)", t01_c["RSI_SlopeNegCount_6TF"] == 3),
        ("RSI_NegCount_4 (Broad MTF)", t01_c["RSI_SlopeNegCount_6TF"] == 4),
        ("RSI_NegCount_5_6 (Full 6-TF Exhaustion)", t01_c["RSI_SlopeNegCount_6TF"] >= 5),
        ("M15_RSISlope <= 0 (Aligned M15)", t01_c["Dir_M15_RSISlope5"] <= 0),
        ("M15_RSISlope > 0 (Opposing M15)", t01_c["Dir_M15_RSISlope5"] > 0),
        ("H1_RSISlope <= 0 (Aligned H1)", t01_c["Dir_H1_RSISlope5"] <= 0),
        ("H1_RSISlope > 0 (Opposing H1)", t01_c["Dir_H1_RSISlope5"] > 0),
        ("H4_RSISlope <= 0 (Aligned H4)", t01_c["Dir_H4_RSISlope5"] <= 0),
        ("H4_RSISlope > 0 (Opposing H4)", t01_c["Dir_H4_RSISlope5"] > 0),
    ]:
        mtf_rsi_strata.append(dual_period_perf(t01_c[m], k_lbl, "T01_MTF_RSI_Alignment"))
    pd.DataFrame(mtf_rsi_strata).to_csv(RES_DIR / "02_t01_rsi_6tf_strata.csv", index=False)

    # =========================================================================
    # 2.3 Pivot Quality & Divergence Geometry
    # =========================================================================
    print("[2.3] Auditing Pivot Quality & Divergence Geometry (RX_Features 100% + DC 61.2%)...")
    piv_cols = [
        ("RX_100pct", "DivGap12"),
        ("RX_100pct", "DivGap23"),
        ("RX_100pct", "DivSpan"),
        ("RX_100pct", "DivGapRatio"),
        ("RX_100pct", "PriceDivStrength"),
        ("RX_100pct", "RSIDivStrength"),
        ("RX_100pct", "DivPriceSlope"),
        ("RX_100pct", "DivRSISlope"),
        ("RX_100pct", "DivergenceAngle"),
        ("RX_100pct", "ConfirmationAfterP3"),
        ("RX_100pct", "RSIReclaimAfterP3"),
        ("RX_100pct", "PivotPriceSpan_ATR_M1"),
        ("RX_100pct", "PivotPriceSpan_D"),
        ("RX_100pct", "PivotP2P3_ATR_M1"),
        ("RX_100pct", "RSI_P1P3_Diff_Dir"),
        ("DC_61pct",  "DC_QualityScore"),
        ("DC_61pct",  "DC_PriceScore"),
        ("DC_61pct",  "DC_RSIScore"),
        ("DC_61pct",  "DC_ProminenceScore"),
        ("DC_61pct",  "DC_SymmetryScore"),
        ("DC_61pct",  "DC_ZoneScore"),
        ("DC_61pct",  "DC_MinPromATR14"),
        ("DC_61pct",  "DC_GapSymmetry"),
        ("DC_61pct",  "DC_PriceSpreadATR14"),
    ]
    piv_rows = []
    for scope_name, df_src in [("T01_Full", t01_c), ("T01_Dev14_25", t01_dev), ("T00_Full", t00_c)]:
        for src, col in piv_cols:
            st = mwu_auc(
                df_src.loc[df_src["IsStop"] == 1, col].values,
                df_src.loc[df_src["IsStop"] == 0, col].values,
            )
            s4 = mwu_auc(
                df_src.loc[df_src["MaxStep"] >= 4, col].values,
                df_src.loc[df_src["MaxStep"] < 4, col].values,
            )
            cov = 100.0 * df_src[col].notna().mean()
            piv_rows.append({
                "Scope": scope_name, "Source": src, "Feature": col, "Coverage_Pct": round(cov, 2),
                **{f"STOP_{k}": v for k, v in st.items()},
                "Step4Plus_AUC": s4["AUC"], "Step4Plus_MWU_p": s4["MWU_p"],
            })
    piv_df = pd.DataFrame(piv_rows)
    for sc in piv_df["Scope"].unique():
        mask = piv_df["Scope"] == sc
        piv_df.loc[mask, "STOP_BH_FDR_q"] = np.round(bh_fdr(piv_df.loc[mask, "STOP_MWU_p"].values), 6)
    piv_df.to_csv(RES_DIR / "02_t01_pivot_geometry_audit.csv", index=False)

    # PivotScale & Confirmation categorical strata in T01
    piv_strata = []
    for sc_val in ["MAJOR", "MID_MAJOR", "MINOR", "SUPER_MINOR"]:
        piv_strata.append(dual_period_perf(t01_c[t01_c["DC_PivotScale"] == sc_val], f"DC_PivotScale={sc_val}", "PivotScale_Matched"))
    piv_strata.append(dual_period_perf(t01_c[t01_c["DC_PivotScale"].isna()], "DC_Unmatched (39%)", "PivotScale_Matched"))
    for v in [0, 1]:
        piv_strata.append(dual_period_perf(t01_c[t01_c["ConfirmationAfterP3"] == v], f"ConfirmationAfterP3={v}", "Binary_Geometry"))
        piv_strata.append(dual_period_perf(t01_c[t01_c["RSIReclaimAfterP3"] == v], f"RSIReclaimAfterP3={v}", "Binary_Geometry"))
    pd.DataFrame(piv_strata).to_csv(RES_DIR / "02_t01_pivot_geometry_strata.csv", index=False)

    # =========================================================================
    # 2.4 ATR & Pivot Distances (Raw + Scale-Invariant Normalized ATR)
    # =========================================================================
    print("[2.4] Auditing Raw ATR, Normalized ATRRegime, Ratios & Execution Friction...")
    atr_cols = [
        ("Raw_ATR", "M1_ATR"), ("Raw_ATR", "M5_ATR"), ("Raw_ATR", "M15_ATR"),
        ("Raw_ATR", "M30_ATR"), ("Raw_ATR", "H1_ATR"), ("Raw_ATR", "H4_ATR"),
        ("Raw_ATR", "ATRDistance"),
        ("Norm_ATR", "M1_ATRRegime"), ("Norm_ATR", "M5_ATRRegime"),
        ("Norm_ATR", "M15_ATRRegime"), ("Norm_ATR", "M30_ATRRegime"),
        ("Norm_ATR", "H1_ATRRegime"), ("Norm_ATR", "H4_ATRRegime"),
        ("Norm_Ratio", "ATR_Ratio_M1_H1"), ("Norm_Ratio", "ATR_Ratio_M5_H1"),
        ("Norm_Ratio", "ATR_Ratio_M1_H4"), ("Norm_Ratio", "ATR_Ratio_M5_H4"),
        ("Friction_Dist", "SpreadToLadderD"), ("Friction_Dist", "SpreadATRNorm"),
        ("Friction_Dist", "CandleATRNorm"), ("Friction_Dist", "PivotPriceSpan_ATR_M1"),
        ("Friction_Dist", "PivotPriceSpan_D"),
    ]
    atr_rows = []
    for scope_name, df_src in [("T01_Full", t01_c), ("T01_Dev14_25", t01_dev), ("T00_Full", t00_c)]:
        for fam, col in atr_cols:
            st = mwu_auc(
                df_src.loc[df_src["IsStop"] == 1, col].values,
                df_src.loc[df_src["IsStop"] == 0, col].values,
            )
            s4 = mwu_auc(
                df_src.loc[df_src["MaxStep"] >= 4, col].values,
                df_src.loc[df_src["MaxStep"] < 4, col].values,
            )
            atr_rows.append({
                "Scope": scope_name, "Category": fam, "Feature": col,
                **{f"STOP_{k}": v for k, v in st.items()},
                "Step4Plus_AUC": s4["AUC"], "Step4Plus_MWU_p": s4["MWU_p"],
            })
    atr_df = pd.DataFrame(atr_rows)
    for sc in atr_df["Scope"].unique():
        mask = atr_df["Scope"] == sc
        atr_df.loc[mask, "STOP_BH_FDR_q"] = np.round(bh_fdr(atr_df.loc[mask, "STOP_MWU_p"].values), 6)
    atr_df.to_csv(RES_DIR / "02_t01_atr_and_distances_audit.csv", index=False)

    # Structural ATRRegime & SpreadToLadderD strata in T01
    atr_strata = []
    for lbl, m in [
        ("M1_ATRRegime < 0.80 (Compressed)",          t01_c["M1_ATRRegime"] < 0.80),
        ("M1_ATRRegime [0.80, 1.20) (Normal)",        (t01_c["M1_ATRRegime"] >= 0.80) & (t01_c["M1_ATRRegime"] < 1.20)),
        ("M1_ATRRegime [1.20, 2.00) (Active)",        (t01_c["M1_ATRRegime"] >= 1.20) & (t01_c["M1_ATRRegime"] < 2.00)),
        ("M1_ATRRegime >= 2.00 (Spike)",              t01_c["M1_ATRRegime"] >= 2.00),
        ("M5_ATRRegime < 0.80 (Compressed)",          t01_c["M5_ATRRegime"] < 0.80),
        ("M5_ATRRegime [0.80, 1.20) (Normal)",        (t01_c["M5_ATRRegime"] >= 0.80) & (t01_c["M5_ATRRegime"] < 1.20)),
        ("M5_ATRRegime [1.20, 2.00) (Active)",        (t01_c["M5_ATRRegime"] >= 1.20) & (t01_c["M5_ATRRegime"] < 2.00)),
        ("M5_ATRRegime >= 2.00 (Spike)",              t01_c["M5_ATRRegime"] >= 2.00),
        ("SpreadToLadderD <= 0.10 (Low Friction)",    t01_c["SpreadToLadderD"] <= 0.10),
        ("SpreadToLadderD (0.10, 0.20] (Mid Friction)", (t01_c["SpreadToLadderD"] > 0.10) & (t01_c["SpreadToLadderD"] <= 0.20)),
        ("SpreadToLadderD > 0.20 (High Friction)",    t01_c["SpreadToLadderD"] > 0.20),
        ("ATR_Ratio_M1_H1 < 0.12 (Quiet M1 vs H1)",   t01_c["ATR_Ratio_M1_H1"] < 0.12),
        ("ATR_Ratio_M1_H1 [0.12, 0.20) (Balanced)",   (t01_c["ATR_Ratio_M1_H1"] >= 0.12) & (t01_c["ATR_Ratio_M1_H1"] < 0.20)),
        ("ATR_Ratio_M1_H1 >= 0.20 (M1 Surge vs H1)",  t01_c["ATR_Ratio_M1_H1"] >= 0.20),
    ]:
        atr_strata.append(dual_period_perf(t01_c[m], lbl, "T01_Normalized_ATR_Strata"))
    pd.DataFrame(atr_strata).to_csv(RES_DIR / "02_t01_atr_strata.csv", index=False)

    # =========================================================================
    # 2.5 Conditions for Entering Step 4 and Step 5 (and Step 4-5 STOP vs TP!)
    # =========================================================================
    print("[2.5] Auditing Step 4 & Step 5 entry conditions and Step 4-5 STOP vs TP drivers...")
    step_profile_rows = []
    stage_masks = [
        ("Step_1_TP",    (t01_c["MaxStep"] == 1) & (t01_c["IsTP"] == 1)),
        ("Step_2_TP",    (t01_c["MaxStep"] == 2) & (t01_c["IsTP"] == 1)),
        ("Step_3_TP",    (t01_c["MaxStep"] == 3) & (t01_c["IsTP"] == 1)),
        ("Step_3_STOP",  (t01_c["MaxStep"] == 3) & (t01_c["IsStop"] == 1)),
        ("Step_4_TP",    (t01_c["MaxStep"] == 4) & (t01_c["IsTP"] == 1)),
        ("Step_4_STOP",  (t01_c["MaxStep"] == 4) & (t01_c["IsStop"] == 1)),
        ("Step_5_TP",    (t01_c["MaxStep"] == 5) & (t01_c["IsTP"] == 1)),
        ("Step_5_STOP",  (t01_c["MaxStep"] == 5) & (t01_c["IsStop"] == 1)),
    ]
    prof_cols = [
        "RSI_M5_Slope5", "Dir_M15_RSISlope5", "Dir_H1_RSISlope5", "M1_ATR", "M1_ATRRegime",
        "M5_ATRRegime", "ATRDistance", "SpreadToLadderD", "RoomAgainstATR_H1", "RoomAgainstATR_H4",
        "DI_AgainstCount", "TrendAgainstCount", "M5_DIGap", "Dir_M15_EMA200DistATR",
        "CounterEMA200", "Gann_M15_Aligned", "Gann_H1_Aligned", "Gann_AlignedCount_6TF",
        "DivSpan", "DivergenceAngle", "MaxDDMoney", "MFEMoney", "MAEMoney",
    ]
    for lbl, m in stage_masks:
        sub = t01_c[m]
        rec = {"Stage": lbl, "N": len(sub), "Pct_of_T01": round(100.0 * len(sub) / len(t01_c), 2),
               "Net_USD": round(float(sub["FinalProfit"].sum()), 2),
               "Mean_PnL": round(float(sub["FinalProfit"].mean()), 3) if len(sub) else np.nan}
        for c in prof_cols:
            rec[f"Mean_{c}"] = round(float(sub[c].mean()), 4) if len(sub) and sub[c].notna().any() else np.nan
        step_profile_rows.append(rec)
    pd.DataFrame(step_profile_rows).to_csv(RES_DIR / "02_t01_step_stage_profiles.csv", index=False)

    # Feature discrimination for 3 key Step 4/5 transitions in T01
    step45_feats = [
        "RSI_M5_Slope5", "Dir_M1_RSISlope5", "Dir_M15_RSISlope5", "Dir_M30_RSISlope5", "Dir_H1_RSISlope5", "Dir_H4_RSISlope5",
        "M1_ATR", "M5_ATR", "M15_ATR", "H1_ATR", "ATRDistance",
        "M1_ATRRegime", "M5_ATRRegime", "M15_ATRRegime", "H1_ATRRegime", "ATR_Ratio_M1_H1", "SpreadToLadderD",
        "RoomAgainstATR_H1", "RoomAgainstATR_H4", "RoomWithATR_H1", "RoomWithATR_H4", "RoomAgainst_Min_H1H4",
        "DI_AgainstCount", "TrendAgainstCount", "M5_DIGap", "M15_DIGap", "H1_DIGap",
        "M5_ADX", "M15_ADX", "H1_ADX", "CounterEMA200", "Dir_M5_EMA200DistATR", "Dir_M15_EMA200DistATR", "Dir_H1_EMA200DistATR",
        "BreakOfStructureFlag", "StructureEventDirectionMatch", "Dir_RangePositionSinceBOS", "BOSBreakDistanceATR",
        "Gann_M15_Aligned", "Gann_H1_Aligned", "Gann_H4_Aligned", "Gann_AlignedCount_6TF",
        "DivSpan", "DivGapRatio", "RSIDivStrength", "PriceDivStrength", "DivergenceAngle", "PivotPriceSpan_ATR_M1",
    ]
    t01_s45 = t01_c[t01_c["MaxStep"] >= 4]
    step_disc_rows = []
    for c in step45_feats:
        d_s4 = mwu_auc(t01_c.loc[t01_c["MaxStep"] >= 4, c].values, t01_c.loc[t01_c["MaxStep"] < 4, c].values)
        d_s5 = mwu_auc(t01_c.loc[t01_c["MaxStep"] == 5, c].values, t01_c.loc[t01_c["MaxStep"] < 5, c].values)
        d_cond_stop = mwu_auc(t01_s45.loc[t01_s45["IsStop"] == 1, c].values, t01_s45.loc[t01_s45["IsStop"] == 0, c].values)
        d_stop = mwu_auc(t01_c.loc[t01_c["IsStop"] == 1, c].values, t01_c.loc[t01_c["IsStop"] == 0, c].values)
        step_disc_rows.append({
            "Feature": c,
            "Step4Plus_vs_Step1_3_AUC": d_s4["AUC"], "Step4Plus_p": d_s4["MWU_p"],
            "Step4Plus_Mean": d_s4["Mean_Pos"], "Step1_3_Mean": d_s4["Mean_Neg"],
            "Step5_vs_NonStep5_AUC": d_s5["AUC"], "Step5_p": d_s5["MWU_p"],
            "InsideStep45_STOP_vs_TP_AUC": d_cond_stop["AUC"], "InsideStep45_STOP_p": d_cond_stop["MWU_p"],
            "Overall_T01_STOP_vs_TP_AUC": d_stop["AUC"], "Overall_T01_STOP_p": d_stop["MWU_p"],
        })
    step_disc_df = pd.DataFrame(step_disc_rows)
    step_disc_df["Step4Plus_BH_FDR_q"] = np.round(bh_fdr(step_disc_df["Step4Plus_p"].values), 6)
    step_disc_df["Overall_STOP_BH_FDR_q"] = np.round(bh_fdr(step_disc_df["Overall_T01_STOP_p"].values), 6)
    step_disc_df.to_csv(RES_DIR / "02_t01_step4_step5_anatomy.csv", index=False)

    # =========================================================================
    # 2.6 Healthy Cohorts Rejected by T01 (Inside T00_Rejected, N=4,675)
    # =========================================================================
    print("[2.6] Identifying Healthy Cohorts Rejected by T01 (inside T00 \\ T01, N=4,675)...")
    # Fixed T00 ATR quartiles (computed strictly on T00 2014-2025 to avoid 2026 leakage!)
    q25, q50, q75 = np.percentile(t00_c.loc[t00_c["Year"] <= 2025, "M1_ATR"], [25, 50, 75])

    rej_slices = [
        ("ALL_T00_Rejected_By_T01", pd.Series(True, index=t00_rej.index)),
        ("Rej_NearT02_Slope (-1.3185, -0.7618]", t00_rej["RSI_M5_Slope5"] <= -0.7618),
        ("Rej_MildNeg_Slope (-0.7618, 0.00]", (t00_rej["RSI_M5_Slope5"] > -0.7618) & (t00_rej["RSI_M5_Slope5"] <= 0.0)),
        ("Rej_PosSlope (> 0.00)", t00_rej["RSI_M5_Slope5"] > 0.0),
        ("Rej_NearT02 & Gann_M15_Aligned=1", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["Gann_M15_Aligned"] == 1)),
        ("Rej_NearT02 & Gann_M15_Aligned=0", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["Gann_M15_Aligned"] == 0)),
        ("Rej_NearT02 & Gann_H1_Aligned=1", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["Gann_H1_Aligned"] == 1)),
        ("Rej_NearT02 & RoomAgainst_H1>=3", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["RoomAgainstATR_H1"] >= 3.0)),
        ("Rej_NearT02 & RoomAgainst_H4>=3", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["RoomAgainstATR_H4"] >= 3.0)),
        ("Rej_NearT02 & DI_AgainstCount<=3", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["DI_AgainstCount"] <= 3)),
        ("Rej_NearT02 & CounterEMA200==0", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["CounterEMA200"] == 0)),
        ("Rej_NearT02 & M1_ATR > Q75_Dev", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["M1_ATR"] > q75)),
        ("Rej_NearT02 & M1_ATRRegime>=1.2", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["M1_ATRRegime"] >= 1.2)),
        ("Rej_NearT02 & SpreadToD<=0.12", (t00_rej["RSI_M5_Slope5"] <= -0.7618) & (t00_rej["SpreadToLadderD"] <= 0.12)),
        ("Rej_ALL & CounterEMA200==0 (With-EMA200)", t00_rej["CounterEMA200"] == 0),
        ("Rej_ALL & DI_AgainstCount<=2", t00_rej["DI_AgainstCount"] <= 2),
        ("Rej_ALL & TrendAgainstCount==0", t00_rej["TrendAgainstCount"] == 0),
        ("Rej_ALL & M1_ATR > Q75_Dev", t00_rej["M1_ATR"] > q75),
        ("Rej_ALL & RoomAgainst_H1>=5 & RoomAgainst_H4>=5", (t00_rej["RoomAgainstATR_H1"] >= 5.0) & (t00_rej["RoomAgainstATR_H4"] >= 5.0)),
        ("Rej_ALL & BUY", t00_rej["Direction"] == "BUY"),
        ("Rej_ALL & SELL", t00_rej["Direction"] == "SELL"),
        ("Rej_ALL & Session=London", t00_rej["IsLondon"] == 1),
        ("Rej_ALL & Session=NewYork", t00_rej["IsNewYork"] == 1),
        ("Rej_ALL & Session=Asia", t00_rej["IsAsia"] == 1),
        ("Rej_ALL & Session=Overlap", t00_rej["IsOverlap"] == 1),
    ]
    rej_rows = [dual_period_perf(t00_rej[m], lbl, "T00_Rejected_By_T01") for lbl, m in rej_slices]
    rej_df = pd.DataFrame(rej_rows)
    rej_df["Healthy_Both_Dev_And_Full"] = (
        (rej_df["Dev14_25_Net_USD"] > 0) & (rej_df["Full_Net_USD"] > 0) & (rej_df["Dev14_25_N"] >= 50)
    )
    rej_df.to_csv(RES_DIR / "02_t01_rejected_healthy_cohorts.csv", index=False)

    # =========================================================================
    # 2.7 Losing Cohorts Still Entering T01 (Inside real MT5 T01, N=2,151)
    # =========================================================================
    print("[2.7] Identifying Losing Cohorts Still Entering T01 (inside real MT5 T01, N=2,151)...")
    t01_slices = [
        ("ALL_Real_MT5_T01 (Control)", pd.Series(True, index=t01_c.index)),
        ("T01_LowATR_Q1_Dev (M1_ATR <= Q25)", t01_c["M1_ATR"] <= q25),
        ("T01_MidLowATR_Q2_Dev (Q25..Q50]", (t01_c["M1_ATR"] > q25) & (t01_c["M1_ATR"] <= q50)),
        ("T01_MidHighATR_Q3_Dev (Q50..Q75]", (t01_c["M1_ATR"] > q50) & (t01_c["M1_ATR"] <= q75)),
        ("T01_HighATR_Q4_Dev (M1_ATR > Q75)", t01_c["M1_ATR"] > q75),
        ("T01_Compressed_M1_ATRRegime < 0.85", t01_c["M1_ATRRegime"] < 0.85),
        ("T01_Spike_M1_ATRRegime >= 2.0", t01_c["M1_ATRRegime"] >= 2.0),
        ("T01_HighFriction_SpreadToD > 0.20", t01_c["SpreadToLadderD"] > 0.20),
        ("T01_Cramped_RoomAgainst_H1 < 2.0", t01_c["RoomAgainstATR_H1"] < 2.0),
        ("T01_Cramped_RoomAgainst_H4 < 2.0", t01_c["RoomAgainstATR_H4"] < 2.0),
        ("T01_DualCramped_H1_or_H4 < 2.0", (t01_c["RoomAgainstATR_H1"] < 2.0) | (t01_c["RoomAgainstATR_H4"] < 2.0)),
        ("T01_OpenRoom_H1>=2 & H4>=2", (t01_c["RoomAgainstATR_H1"] >= 2.0) & (t01_c["RoomAgainstATR_H4"] >= 2.0)),
        ("T01_Extreme_DI_AgainstCount >= 5", t01_c["DI_AgainstCount"] >= 5),
        ("T01_Extreme_DI_AgainstCount == 6", t01_c["DI_AgainstCount"] == 6),
        ("T01_Low_DI_AgainstCount <= 4", t01_c["DI_AgainstCount"] <= 4),
        ("T01_Extreme_TrendAgainst >= 4", t01_c["TrendAgainstCount"] >= 4),
        ("T01_Extreme_TrendAgainst >= 5", t01_c["TrendAgainstCount"] >= 5),
        ("T01_Low_TrendAgainst <= 3", t01_c["TrendAgainstCount"] <= 3),
        ("T01_CounterEMA200 == 1", t01_c["CounterEMA200"] == 1),
        ("T01_WithEMA200 (CounterEMA200 == 0)", t01_c["CounterEMA200"] == 0),
        ("T01_DeepCounter_M15_EMA200Dist < -4.0", t01_c["Dir_M15_EMA200DistATR"] < -4.0),
        ("T01_DeepCounter_H1_EMA200Dist < -3.0", t01_c["Dir_H1_EMA200DistATR"] < -3.0),
        ("T01_DoubleHostile (DI>=5 & CounterEMA200=1)", (t01_c["DI_AgainstCount"] >= 5) & (t01_c["CounterEMA200"] == 1)),
        ("T01_Structure_BOS_Flag == 1", t01_c["BreakOfStructureFlag"] == 1),
        ("T01_Structure_BOS_Flag == 0", t01_c["BreakOfStructureFlag"] == 0),
        ("T01_Structure_NoBOS_Match == 0", t01_c["StructureEventDirectionMatch"] == 0),
        ("T01_Structure_BadRangePos (> 0.65)", t01_c["Dir_RangePositionSinceBOS"] > 0.65),
        ("T01_Gann_M15_Aligned == 1", t01_c["Gann_M15_Aligned"] == 1),
        ("T01_Gann_M15_Aligned == 0", t01_c["Gann_M15_Aligned"] == 0),
        ("T01_Gann_H1_Aligned == 0 & H4_Aligned == 0", (t01_c["Gann_H1_Aligned"] == 0) & (t01_c["Gann_H4_Aligned"] == 0)),
        ("T01_BorderlineSlope (-1.60..-1.3185] & Gann_M15=0", (t01_c["RSI_M5_Slope5"] > -1.60) & (t01_c["Gann_M15_Aligned"] == 0)),
        ("T01_BUY", t01_c["Direction"] == "BUY"),
        ("T01_SELL", t01_c["Direction"] == "SELL"),
        ("T01_Session_Asia", t01_c["IsAsia"] == 1),
        ("T01_Session_London", t01_c["IsLondon"] == 1),
        ("T01_Session_NewYork", t01_c["IsNewYork"] == 1),
        ("T01_Session_Overlap", t01_c["IsOverlap"] == 1),
        ("T01_M5_DIGap < 10", t01_c["M5_DIGap"] < 10.0),
        ("T01_M5_DIGap >= 10", t01_c["M5_DIGap"] >= 10.0),
    ]
    t01_los_rows = [dual_period_perf(t01_c[m], lbl, "Real_MT5_T01_Cohorts") for lbl, m in t01_slices]
    t01_los_df = pd.DataFrame(t01_los_rows)
    t01_los_df["Losing_Both_Dev_And_Full"] = (
        (t01_los_df["Dev14_25_Net_USD"] < 0) & (t01_los_df["Full_Net_USD"] < 0) & (t01_los_df["Dev14_25_N"] >= 40)
    )
    t01_los_df.to_csv(RES_DIR / "02_t01_admitted_losing_cohorts.csv", index=False)

    summary = {
        "T00_Dev14_25_M1_ATR_Quartiles": {"Q25": round(float(q25), 4), "Q50": round(float(q50), 4), "Q75": round(float(q75), 4)},
        "RSI_M5_Slope5_Dist_TP_vs_STOP": slope_dist,
        "Healthy_Rejected_Count": int(rej_df["Healthy_Both_Dev_And_Full"].sum()),
        "Losing_Admitted_Count": int(t01_los_df["Losing_Both_Dev_And_Full"].sum()),
    }
    (RES_DIR / "02_t01_dissection_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== [2.1] T01 RSI_M5_Slope5 Structural Bins ===")
    print(slope_df[slope_df["Group"] == "Real_MT5_T01"][[
        "Cohort", "Full_N", "Full_Stops", "Full_StopRate_Pct", "Full_Net_USD", "Full_PF",
        "Dev14_25_N", "Dev14_25_Stops", "Dev14_25_Net_USD", "Dev14_25_PF"
    ]].to_string(index=False))

    print("\n=== [2.2] Top 6-TF RSI STOP Discriminators in T01 (Full) ===")
    r_sub = rsi6_df[rsi6_df["Scope"] == "T01_Full"].sort_values("STOP_MWU_p").head(10)
    print(r_sub[["Timeframe", "Feature_Type", "STOP_AUC", "STOP_RankBiserial_r", "STOP_MWU_p", "STOP_BH_FDR_q", "Step4Plus_AUC"]].to_string(index=False))

    print("\n=== [2.5] Top Step4+ & STOP Drivers in T01 ===")
    print(step_disc_df.sort_values("Overall_T01_STOP_p").head(12)[[
        "Feature", "Step4Plus_vs_Step1_3_AUC", "Step4Plus_p", "InsideStep45_STOP_vs_TP_AUC",
        "Overall_T01_STOP_vs_TP_AUC", "Overall_T01_STOP_p", "Overall_STOP_BH_FDR_q"
    ]].to_string(index=False))

    print("\n=== [2.6] Healthy Cohorts Rejected by T01 (Dev14-25 > 0 & Full > 0, N>=50) ===")
    print(rej_df[rej_df["Healthy_Both_Dev_And_Full"]][[
        "Cohort", "Full_N", "Full_Stops", "Full_StopRate_Pct", "Full_Net_USD", "Full_PF",
        "Dev14_25_N", "Dev14_25_Net_USD", "Dev14_25_PF"
    ]].to_string(index=False))

    print("\n=== [2.7] Losing Cohorts Still Entering T01 (Dev14-25 < 0 & Full < 0, N>=40) ===")
    print(t01_los_df[t01_los_df["Losing_Both_Dev_And_Full"]][[
        "Cohort", "Full_N", "Full_Stops", "Full_StopRate_Pct", "Full_Net_USD", "Full_PF",
        "Dev14_25_N", "Dev14_25_Stops", "Dev14_25_Net_USD", "Dev14_25_PF"
    ]].to_string(index=False))
    print("\n[DONE] Script 02 finished cleanly.")


if __name__ == "__main__":
    main()
