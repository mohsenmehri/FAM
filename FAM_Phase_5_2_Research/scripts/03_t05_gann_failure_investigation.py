#!/usr/bin/env python3
"""
FAM Phase 5.2 — Script 03:
Part 3: Deep Forensic Investigation of T05 Gann Failure & 6-TF Gann Analysis

Covers all 6 items of Part 3:
  3.1 Independent audit of GannAligned=1 vs GannAligned=0 across T00, T02, T01, T05
  3.2 Non-linear interaction of RSI and Gann (2D grid + MLE Logistic & OLS interaction tests)
  3.3 Role of Gann across ATR regimes (Fixed T00 quartiles + Normalized ATRRegime)
  3.4 Separate BUY vs SELL analysis & secular bull-trend skew decomposition
  3.5 Entry Filter vs Confirmation Variable (6 architectural roles, clearly tagged REAL vs SIM)
  3.6 Effect of Gann across ALL SIX TIMEFRAMES (M1, M5, M15, M30, H1, H4) + MTF consensus
"""

from __future__ import annotations

import json
import pathlib
import warnings
import numpy as np
import pandas as pd
from scipy import stats, optimize

warnings.filterwarnings("ignore")

REPO_ROOT = pathlib.Path("/home/user/FAM")
CACHE_P52 = pathlib.Path("/tmp/fam_p52_cache")
RES_DIR = REPO_ROOT / "FAM_Phase_5_2_Research" / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

RUNS = ["T00", "T02", "T01", "T05"]
TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def perf(df: pd.DataFrame) -> dict:
    n = len(df)
    if n == 0:
        return {"N": 0, "Stops": 0, "SR_Pct": np.nan, "Step4P_Pct": np.nan,
                "Avg_TP": np.nan, "Net_USD": 0.0, "PF": np.nan, "Exp_USD": np.nan,
                "BUY_Pct": np.nan, "Mean_RSI_Slope": np.nan, "Mean_ATR_M1": np.nan}
    st = int((df["FinalEvent"] == "STOP").sum())
    s4 = int((df["MaxStep"] >= 4).sum())
    tp = df[df["FinalEvent"] == "TP"]
    avg_tp = float(tp["FinalProfit"].mean()) if len(tp) else np.nan
    net = float(df["FinalProfit"].sum())
    gw = float(df.loc[df["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-df.loc[df["FinalProfit"] < 0, "FinalProfit"].sum())
    pf = gw / gl if gl > 0 else (np.inf if gw > 0 else np.nan)
    return {
        "N": n,
        "Stops": st,
        "SR_Pct": round(100.0 * st / n, 3),
        "Step4P_Pct": round(100.0 * s4 / n, 2),
        "Avg_TP": round(avg_tp, 3) if pd.notna(avg_tp) else np.nan,
        "Net_USD": round(net, 2),
        "PF": round(pf, 3) if np.isfinite(pf) else np.nan,
        "Exp_USD": round(net / n, 3),
        "BUY_Pct": round(100.0 * (df["Direction"] == "BUY").mean(), 2),
        "Mean_RSI_Slope": round(float(df["RSI_M5_Slope5"].mean()), 4),
        "Mean_ATR_M1": round(float(df["M1_ATR"].mean()), 4),
    }


def fit_logit_interaction(df: pd.DataFrame) -> dict:
    """Fit MLE logistic regression: P(STOP=1) = sigmoid(b0 + b1*z_rsi + b2*gann + b3*z_rsi*gann)."""
    y = df["IsStop"].values.astype(float)
    rsi = df["RSI_M5_Slope5"].values.astype(float)
    z_rsi = (rsi - rsi.mean()) / rsi.std()
    g = df["Gann_M15_Aligned"].values.astype(float)
    X = np.column_stack([np.ones(len(df)), z_rsi, g, z_rsi * g])
    names = ["Intercept", "z_RSI_M5_Slope5", "Gann_M15_Aligned", "Interaction_RSI_x_Gann"]

    def nll(beta):
        eta = np.clip(X @ beta, -30, 30)
        p = 1.0 / (1.0 + np.exp(-eta))
        return -np.sum(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1)))

    def grad(beta):
        eta = np.clip(X @ beta, -30, 30)
        p = 1.0 / (1.0 + np.exp(-eta))
        return X.T @ (p - y)

    res = optimize.minimize(nll, np.zeros(4), jac=grad, method="BFGS")
    beta = res.x
    eta = np.clip(X @ beta, -30, 30)
    p = 1.0 / (1.0 + np.exp(-eta))
    W = p * (1.0 - p)
    H = (X.T * W) @ X
    cov = np.linalg.inv(H)
    se = np.sqrt(np.diag(cov))
    z_stat = beta / se
    pvals = 2.0 * (1.0 - stats.norm.cdf(np.abs(z_stat)))

    # Also HC3-robust OLS for FinalProfit ($) interaction
    pnl = df["FinalProfit"].values.astype(float)
    b_ols = np.linalg.lstsq(X, pnl, rcond=None)[0]
    resid = pnl - X @ b_ols
    XtX_inv = np.linalg.inv(X.T @ X)
    # HC1 robust covariance
    n_obs, k_p = X.shape
    meat = (X.T * (resid ** 2)) @ X
    cov_hc1 = (n_obs / (n_obs - k_p)) * XtX_inv @ meat @ XtX_inv
    se_ols = np.sqrt(np.diag(cov_hc1))
    t_ols = b_ols / se_ols
    p_ols = 2.0 * (1.0 - stats.norm.cdf(np.abs(t_ols)))

    return {
        "N": int(len(df)),
        "Stops": int(y.sum()),
        "Logit_STOP": {
            names[i]: {"coef": round(float(beta[i]), 4), "se": round(float(se[i]), 4),
                       "z": round(float(z_stat[i]), 3), "p": round(float(pvals[i]), 6)}
            for i in range(4)
        },
        "OLS_HC1_PnL_USD": {
            names[i]: {"coef": round(float(b_ols[i]), 4), "se": round(float(se_ols[i]), 4),
                       "z": round(float(t_ols[i]), 3), "p": round(float(p_ols[i]), 6)}
            for i in range(4)
        },
    }


def main():
    masters = {}
    for r in RUNS:
        df = pd.read_pickle(CACHE_P52 / f"master_{r}.pkl")
        masters[r] = df[df["IsCompleted"] == 1].copy()

    t00 = masters["T00"]
    t01 = masters["T01"]
    t02 = masters["T02"]
    t05 = masters["T05"]

    # Fixed Dev (2014-2025) T00 ATR quartiles (zero 2026 leakage!)
    q25, q50, q75 = np.percentile(t00.loc[t00["Year"] <= 2025, "M1_ATR"], [25, 50, 75])

    # =========================================================================
    # 3.1 Independent audit of GannAligned=1 vs GannAligned=0 across all 4 runs
    # =========================================================================
    print("[3.1] Auditing GannAligned=1 vs GannAligned=0 independently across all 4 runs...")
    ind_rows = []
    for r in RUNS:
        df = masters[r]
        for period_lbl, mask_p in [
            ("Full_2014_2026", pd.Series(True, index=df.index)),
            ("Dev_2014_2025", df["Year"] <= 2025),
            ("Holdout_2026", df["Year"] == 2026),
        ]:
            sub_p = df[mask_p]
            g1 = sub_p[sub_p["Gann_M15_Aligned"] == 1]
            g0 = sub_p[sub_p["Gann_M15_Aligned"] == 0]
            p1 = perf(g1)
            p0 = perf(g0)
            _, fp = stats.fisher_exact([[p1["Stops"], p1["N"] - p1["Stops"]], [p0["Stops"], p0["N"] - p0["Stops"]]]) if (p1["N"] > 0 and p0["N"] > 0) else (np.nan, np.nan)
            for gval, pdct in [(1, p1), (0, p0)]:
                ind_rows.append({
                    "Run": r, "Period": period_lbl, "Gann_M15_Aligned": gval,
                    "Share_Pct": round(100.0 * pdct["N"] / len(sub_p), 2) if len(sub_p) else np.nan,
                    **pdct,
                    "Fisher_p_G1_vs_G0": round(float(fp), 6) if pd.notna(fp) else np.nan,
                })
    ind_df = pd.DataFrame(ind_rows)
    ind_df.to_csv(RES_DIR / "03_gann_independent_4runs.csv", index=False)

    # =========================================================================
    # 3.2 Non-linear interaction of RSI and Gann (2D grid + MLE Logit/OLS)
    # =========================================================================
    print("[3.2] Auditing non-linear RSI x Gann interaction surface & MLE interaction models...")
    rsi_bins = [
        ("1_Extreme (<= -2.50)",             lambda s: s <= -2.50),
        ("2_Strong (-2.50, -2.00]",          lambda s: (s > -2.50) & (s <= -2.00)),
        ("3_Moderate (-2.00, -1.60]",        lambda s: (s > -2.00) & (s <= -1.60)),
        ("4_T01_Borderline (-1.60, -1.3185]",lambda s: (s > -1.60) & (s <= -1.3185)),
        ("5_T02_Only (-1.3185, -0.7618]",    lambda s: (s > -1.3185) & (s <= -0.7618)),
        ("6_T05_Subsidy (-0.7618, +0.1619]", lambda s: (s > -0.7618) & (s <= 0.1619)),
        ("7_StrongPos (> +0.1619)",          lambda s: s > 0.1619),
    ]
    nl_rows = []
    for run_lbl, df_src in [("T00_Full", t00), ("T00_Dev14_25", t00[t00["Year"] <= 2025]), ("T05_Full", t05)]:
        for blbl, bfn in rsi_bins:
            bsub = df_src[bfn(df_src["RSI_M5_Slope5"])]
            for gval in [1, 0]:
                gsub = bsub[bsub["Gann_M15_Aligned"] == gval]
                nl_rows.append({
                    "Dataset": run_lbl, "RSI_Bin": blbl, "Gann_M15_Aligned": gval, **perf(gsub)
                })
    nl_df = pd.DataFrame(nl_rows)
    nl_df.to_csv(RES_DIR / "03_rsi_gann_nonlinear_interaction.csv", index=False)

    # Also test Gann Distance1x1ATR & Zone interaction inside T00 & T05 & T01
    zone_rows = []
    for r_lbl, df_src in [("T00", t00), ("T01", t01), ("T05", t05)]:
        for z_lbl, m in [
            ("Dist1x1_DeepBelow (< -1.5 ATR)", df_src["Gann_M15_DirDist1x1ATR"] < -1.5),
            ("Dist1x1_ModBelow [-1.5, 0.0)",   (df_src["Gann_M15_DirDist1x1ATR"] >= -1.5) & (df_src["Gann_M15_DirDist1x1ATR"] < 0.0)),
            ("Dist1x1_ModAbove [0.0, +1.5)",   (df_src["Gann_M15_DirDist1x1ATR"] >= 0.0) & (df_src["Gann_M15_DirDist1x1ATR"] < 1.5)),
            ("Dist1x1_DeepAbove (>= +1.5 ATR)", df_src["Gann_M15_DirDist1x1ATR"] >= 1.5),
            ("Above1x1_Aligned == 1",          df_src["Gann_M15_Above1x1Aligned"] == 1),
            ("Above1x1_Aligned == 0",          df_src["Gann_M15_Above1x1Aligned"] == 0),
        ]:
            zone_rows.append({"Run": r_lbl, "Gann_Geometry_Stratum": z_lbl, **perf(df_src[m])})
    pd.DataFrame(zone_rows).to_csv(RES_DIR / "03_gann_distance_and_1x1_audit.csv", index=False)

    logit_models = {
        "T00_Full_N6694": fit_logit_interaction(t00),
        "T00_Dev14_25": fit_logit_interaction(t00[t00["Year"] <= 2025]),
        "T01_Full_N2151": fit_logit_interaction(t01),
        "T05_Full_N3457": fit_logit_interaction(t05),
    }
    (RES_DIR / "03_rsi_gann_logit_interaction.json").write_text(json.dumps(logit_models, indent=2), encoding="utf-8")

    # =========================================================================
    # 3.3 Role of Gann Across Different ATR Regimes
    # =========================================================================
    print("[3.3] Auditing Gann across Fixed ATR Quartiles & Normalized ATRRegime...")
    atr_g_rows = []
    for r in RUNS:
        df = masters[r]
        regimes = [
            ("ATR_Q1_Low (<=Q25)",       df["M1_ATR"] <= q25),
            ("ATR_Q2_MidLow (Q25..Q50]", (df["M1_ATR"] > q25) & (df["M1_ATR"] <= q50)),
            ("ATR_Q3_MidHigh (Q50..Q75]",(df["M1_ATR"] > q50) & (df["M1_ATR"] <= q75)),
            ("ATR_Q4_High (>Q75)",       df["M1_ATR"] > q75),
            ("Norm_Compressed (<0.80)",  df["M1_ATRRegime"] < 0.80),
            ("Norm_Normal [0.80,1.20)",  (df["M1_ATRRegime"] >= 0.80) & (df["M1_ATRRegime"] < 1.20)),
            ("Norm_Active [1.20,2.00)",  (df["M1_ATRRegime"] >= 1.20) & (df["M1_ATRRegime"] < 2.00)),
            ("Norm_Spike (>=2.00)",      df["M1_ATRRegime"] >= 2.00),
        ]
        for reg_lbl, m in regimes:
            sub = df[m]
            for gval in [1, 0]:
                gs = sub[sub["Gann_M15_Aligned"] == gval]
                atr_g_rows.append({"Run": r, "ATR_Regime": reg_lbl, "Gann_M15_Aligned": gval, **perf(gs)})
    pd.DataFrame(atr_g_rows).to_csv(RES_DIR / "03_gann_across_atr_regimes.csv", index=False)

    # =========================================================================
    # 3.4 Separate BUY vs SELL Analysis & Secular Bull-Trend Skew
    # =========================================================================
    print("[3.4] Auditing BUY vs SELL separately across runs, Gann alignment & eras...")
    dir_rows = []
    for r in RUNS:
        df = masters[r]
        for d in ["BUY", "SELL"]:
            sub_d = df[df["Direction"] == d]
            dir_rows.append({"Run": r, "Era": "Full_2014_2026", "Direction": d, "Gann_M15_Aligned": "ALL", **perf(sub_d)})
            for gval in [1, 0]:
                dir_rows.append({"Run": r, "Era": "Full_2014_2026", "Direction": d, "Gann_M15_Aligned": str(gval),
                                 **perf(sub_d[sub_d["Gann_M15_Aligned"] == gval])})
            for era_lbl, em in [
                ("2014-2018", (sub_d["Year"] >= 2014) & (sub_d["Year"] <= 2018)),
                ("2019-2022", (sub_d["Year"] >= 2019) & (sub_d["Year"] <= 2022)),
                ("2023-2025", (sub_d["Year"] >= 2023) & (sub_d["Year"] <= 2025)),
                ("2026_YTD",  sub_d["Year"] == 2026),
            ]:
                dir_rows.append({"Run": r, "Era": era_lbl, "Direction": d, "Gann_M15_Aligned": "ALL", **perf(sub_d[em])})
    dir_df = pd.DataFrame(dir_rows)
    dir_df.to_csv(RES_DIR / "03_gann_buy_vs_sell_skew.csv", index=False)

    # Secular Gann_M15_Bullish prevalence by era in T00 (raw signal environment)
    era_bull = []
    for era_lbl, em in [
        ("2014-2018", (t00["Year"] >= 2014) & (t00["Year"] <= 2018)),
        ("2019-2022", (t00["Year"] >= 2019) & (t00["Year"] <= 2022)),
        ("2023-2025", (t00["Year"] >= 2023) & (t00["Year"] <= 2025)),
        ("2026_YTD",  t00["Year"] == 2026),
        ("Full_2014_2026", pd.Series(True, index=t00.index)),
    ]:
        s0 = t00[em]
        s5 = t05[(t05["Year"] >= 2014) if era_lbl == "Full_2014_2026" else (
            (t05["Year"] >= 2014) & (t05["Year"] <= 2018) if era_lbl == "2014-2018" else
            (t05["Year"] >= 2019) & (t05["Year"] <= 2022) if era_lbl == "2019-2022" else
            (t05["Year"] >= 2023) & (t05["Year"] <= 2025) if era_lbl == "2023-2025" else
            (t05["Year"] == 2026)
        )]
        era_bull.append({
            "Era": era_lbl,
            "T00_N": len(s0),
            "T00_BUY_Pct": round(100.0 * (s0["Direction"] == "BUY").mean(), 2),
            "T00_Gann_M15_Bullish_Pct": round(100.0 * s0["Gann_M15_Bullish"].mean(), 2),
            "T00_Gann_H1_Bullish_Pct": round(100.0 * s0["Gann_H1_Bullish"].mean(), 2),
            "T00_Gann_H4_Bullish_Pct": round(100.0 * s0["Gann_H4_Bullish"].mean(), 2),
            "T05_N": len(s5),
            "T05_BUY_Pct": round(100.0 * (s5["Direction"] == "BUY").mean(), 2),
            "T05_BUY_Net": round(float(s5.loc[s5["Direction"] == "BUY", "FinalProfit"].sum()), 2),
            "T05_SELL_Net": round(float(s5.loc[s5["Direction"] == "SELL", "FinalProfit"].sum()), 2),
        })
    pd.DataFrame(era_bull).to_csv(RES_DIR / "03_gann_secular_bull_bias_by_era.csv", index=False)

    # =========================================================================
    # 3.5 Entry Filter vs Confirmation Variable (6 Architectural Roles)
    # =========================================================================
    print("[3.5] Comparing Gann as Standalone Entry Filter vs Additive vs Mandatory vs Conditional Confirmation...")
    roles = [
        ("R0_Control_T01_NoGann", "REAL_MT5", t01, pd.Series(True, index=t01.index),
         "Real MT5 T01 (RSI_M5_Slope5 <= -1.3185, no Gann)"),
        ("R1_Additive_B3_T05", "REAL_MT5", t05, pd.Series(True, index=t05.index),
         "Real MT5 T05 (Additive compensatory B3 score — subsidizes positive RSI on Gann=1)"),
        ("R2_Standalone_Gann_M15_Entry", "STATIC_SIM_ON_T00", t00, t00["Gann_M15_Aligned"] == 1,
         "Gann M15 alone as entry filter on T00 (no RSI gate)"),
        ("R3_Mandatory_AND_T01_GannM15", "STATIC_SIM_ON_T01", t01, t01["Gann_M15_Aligned"] == 1,
         "Hard mandatory AND gate: T01 AND Gann_M15_Aligned==1 (cuts ~52% of T01 trades)"),
        ("R4a_Conditional_Confirm_Borderline16", "STATIC_SIM_ON_T01", t01,
         (t01["RSI_M5_Slope5"] <= -1.60) | (t01["Gann_M15_Aligned"] == 1),
         "Conditional confirmation: allow RSI<=-1.60 unconditionally; require Gann_M15=1 only in borderline (-1.60..-1.3185]"),
        ("R4b_Conditional_Confirm_Borderline20", "STATIC_SIM_ON_T01", t01,
         (t01["RSI_M5_Slope5"] <= -2.00) | (t01["Gann_M15_Aligned"] == 1),
         "Conditional confirmation: allow RSI<=-2.00 unconditionally; require Gann_M15=1 in (-2.00..-1.3185]"),
        ("R5_Conditional_HTF_Veto_H1H4", "STATIC_SIM_ON_T01", t01,
         ~((t01["Gann_H1_Aligned"] == 0) & (t01["Gann_H4_Aligned"] == 0)),
         "Conditional HTF veto: allow T01 unless BOTH H1 and H4 Gann oppose entry"),
        ("R6_Conditional_Rescue_NearT02_GannM15H1", "STATIC_SIM_ON_T00", t00,
         (t00["RSI_M5_Slope5"] <= -1.3185) | ((t00["RSI_M5_Slope5"] <= -0.7618) & (t00["Gann_M15_Aligned"] == 1) & (t00["Gann_H1_Aligned"] == 1)),
         "Conditional rescue on T00: T01 OR (borderline T02 slope confirmed by BOTH M15 & H1 Gann)"),
    ]
    role_rows = []
    for rcode, ev_type, df_src, mask, desc in roles:
        sub_full = df_src[mask]
        sub_dev = sub_full[sub_full["Year"] <= 2025]
        sub_26 = sub_full[sub_full["Year"] == 2026]
        pf_f = perf(sub_full)
        pf_d = perf(sub_dev)
        pf_26 = perf(sub_26)
        role_rows.append({
            "Role_Code": rcode,
            "Evidence_Type": ev_type,
            "Description": desc,
            "Full_N": pf_f["N"], "Full_Stops": pf_f["Stops"], "Full_SR_Pct": pf_f["SR_Pct"],
            "Full_Avg_TP": pf_f["Avg_TP"], "Full_Net_USD": pf_f["Net_USD"], "Full_PF": pf_f["PF"],
            "Full_Exp_USD": pf_f["Exp_USD"], "Full_BUY_Pct": pf_f["BUY_Pct"],
            "Dev14_25_N": pf_d["N"], "Dev14_25_Stops": pf_d["Stops"], "Dev14_25_SR_Pct": pf_d["SR_Pct"],
            "Dev14_25_Net_USD": pf_d["Net_USD"], "Dev14_25_PF": pf_d["PF"], "Dev14_25_Exp_USD": pf_d["Exp_USD"],
            "Y2026_N": pf_26["N"], "Y2026_Stops": pf_26["Stops"], "Y2026_Net_USD": pf_26["Net_USD"], "Y2026_PF": pf_26["PF"],
        })
    role_df = pd.DataFrame(role_rows)
    role_df.to_csv(RES_DIR / "03_gann_role_entry_vs_confirmation.csv", index=False)

    # =========================================================================
    # 3.6 Effect of Gann Across ALL SIX TIMEFRAMES (M1, M5, M15, M30, H1, H4)
    # =========================================================================
    print("[3.6] Auditing exact 6-TF Gann (M1, M5, M15, M30, H1, H4) + MTF consensus across runs...")
    tf_rows = []
    for r in RUNS:
        df = masters[r]
        df_dev = df[df["Year"] <= 2025]
        for tf in TFS:
            col = f"Gann_{tf}_Aligned"
            bcol = f"Gann_{tf}_Bullish"
            g1 = df[df[col] == 1]
            g0 = df[df[col] == 0]
            p1, p0 = perf(g1), perf(g0)
            p1_d, p0_d = perf(df_dev[df_dev[col] == 1]), perf(df_dev[df_dev[col] == 0])
            _, fp = stats.fisher_exact([[p1["Stops"], p1["N"] - p1["Stops"]], [p0["Stops"], p0["N"] - p0["Stops"]]])
            tf_rows.append({
                "Run": r, "Timeframe": tf,
                "Bullish_Prevalence_Pct": round(100.0 * df[bcol].mean(), 2),
                "Aligned_Share_Pct": round(100.0 * df[col].mean(), 2),
                "Aligned_N": p1["N"], "Aligned_BUY_Pct": p1["BUY_Pct"],
                "Aligned_Stops": p1["Stops"], "Aligned_SR_Pct": p1["SR_Pct"],
                "Aligned_AvgTP": p1["Avg_TP"], "Aligned_Net_USD": p1["Net_USD"], "Aligned_PF": p1["PF"], "Aligned_Exp_USD": p1["Exp_USD"],
                "Counter_N": p0["N"], "Counter_BUY_Pct": p0["BUY_Pct"],
                "Counter_Stops": p0["Stops"], "Counter_SR_Pct": p0["SR_Pct"],
                "Counter_AvgTP": p0["Avg_TP"], "Counter_Net_USD": p0["Net_USD"], "Counter_PF": p0["PF"], "Counter_Exp_USD": p0["Exp_USD"],
                "Delta_SR_Aligned_minus_Counter_pp": round(p1["SR_Pct"] - p0["SR_Pct"], 3),
                "Delta_Exp_Aligned_minus_Counter_USD": round(p1["Exp_USD"] - p0["Exp_USD"], 3),
                "Fisher_p_SR": round(float(fp), 6),
                "Dev14_25_Aligned_Net": p1_d["Net_USD"], "Dev14_25_Aligned_PF": p1_d["PF"],
                "Dev14_25_Counter_Net": p0_d["Net_USD"], "Dev14_25_Counter_PF": p0_d["PF"],
            })
    tf_df = pd.DataFrame(tf_rows)
    tf_df.to_csv(RES_DIR / "03_gann_6tf_complete_audit.csv", index=False)

    # MTF Gann Consensus Count (0..6) on T00, T01, T05
    cons_rows = []
    for r in ["T00", "T01", "T05"]:
        df = masters[r]
        for k in range(7):
            sub = df[df["Gann_AlignedCount_6TF"] == k]
            sub_d = sub[sub["Year"] <= 2025]
            pf_f, pf_d = perf(sub), perf(sub_d)
            cons_rows.append({
                "Run": r, "Gann_AlignedCount_6TF": k,
                "Full_N": pf_f["N"], "Full_Stops": pf_f["Stops"], "Full_SR_Pct": pf_f["SR_Pct"],
                "Full_AvgTP": pf_f["Avg_TP"], "Full_Net_USD": pf_f["Net_USD"], "Full_PF": pf_f["PF"],
                "Full_BUY_Pct": pf_f["BUY_Pct"],
                "Dev14_25_N": pf_d["N"], "Dev14_25_Net_USD": pf_d["Net_USD"], "Dev14_25_PF": pf_d["PF"],
            })
    pd.DataFrame(cons_rows).to_csv(RES_DIR / "03_gann_6tf_consensus_counts.csv", index=False)

    # Print key summaries
    print("\n=== [3.1] GannAligned=1 vs 0 Across All 4 Runs (Full 2014-2026) ===")
    print(ind_df[ind_df["Period"] == "Full_2014_2026"][[
        "Run", "Gann_M15_Aligned", "N", "Share_Pct", "BUY_Pct", "Mean_RSI_Slope",
        "Stops", "SR_Pct", "Avg_TP", "Net_USD", "PF", "Fisher_p_G1_vs_G0"
    ]].to_string(index=False))

    print("\n=== [3.2] Non-Linear RSI x Gann Grid on T00 (Full) ===")
    print(nl_df[nl_df["Dataset"] == "T00_Full"][[
        "RSI_Bin", "Gann_M15_Aligned", "N", "Stops", "SR_Pct", "Avg_TP", "Net_USD", "PF"
    ]].to_string(index=False))

    print("\n=== [3.2] MLE Interaction Tests (T00 & T01) ===")
    for k in ["T00_Full_N6694", "T01_Full_N2151"]:
        print(f"  {k} Logit STOP:", logit_models[k]["Logit_STOP"])
        print(f"  {k} OLS PnL:   ", logit_models[k]["OLS_HC1_PnL_USD"])

    print("\n=== [3.5] Gann Architectural Roles (Entry Filter vs Confirmation) ===")
    print(role_df[[
        "Role_Code", "Evidence_Type", "Full_N", "Full_Stops", "Full_SR_Pct", "Full_Net_USD", "Full_PF",
        "Dev14_25_Net_USD", "Dev14_25_PF", "Y2026_Net_USD", "Full_BUY_Pct"
    ]].to_string(index=False))

    print("\n=== [3.6] 6-TF Gann Effect on T01 & T00 ===")
    print(tf_df[tf_df["Run"].isin(["T00", "T01"])][[
        "Run", "Timeframe", "Bullish_Prevalence_Pct", "Aligned_BUY_Pct",
        "Aligned_SR_Pct", "Counter_SR_Pct", "Delta_SR_Aligned_minus_Counter_pp",
        "Aligned_PF", "Counter_PF", "Dev14_25_Aligned_Net", "Dev14_25_Counter_Net", "Fisher_p_SR"
    ]].to_string(index=False))
    print("\n[DONE] Script 03 finished cleanly.")


if __name__ == "__main__":
    main()
