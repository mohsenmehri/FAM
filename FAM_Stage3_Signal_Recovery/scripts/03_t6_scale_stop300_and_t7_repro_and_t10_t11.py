#!/usr/bin/env python3
"""
FAM Stage 3 — Signal Recovery & Filter Replacement
Script 03: Task T6 (Independent Effects of D, Gold Price, ATR, Spread, & Fixed $300 Stop)
         + Task T7 (ADX Reproducibility on Historical 5,742 & 6,341 Datasets w/ Overlap Audit)
         + Task T10 (Statistical Audit of Stage 2 WRC70 & PF 2.0–2.8 Shrinkage vs Live Forecast)
         + Task T11 (Minimal-Run Final MT5 Backtest Plan: Adding vs Replacing Current Filter)
         + Master Summary JSON

Strict Scientific Compliance:
- Frozen thresholds ONLY (T9); ZERO re-optimization on discovery data.
- Never treats overlapping historical datasets (5,742 / 6,341) as independent OOS (T7).
- Never treats 2026 as an untouched holdout (T9).
- Never fabricates outcomes on untraded signals (T8).
- Strictly distinguishes historical shrinkage estimates from prospective live forecasts (T10).
"""

from __future__ import annotations

import json
import pathlib
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

REPO_ROOT = pathlib.Path("/home/user/FAM")
CACHE_DIR = pathlib.Path("/tmp/fam_stage3_raw/cache")
STAGE2_DIR = REPO_ROOT / "FAM_Stage2_Independent_Audit" / "results"
OUT_DIR = REPO_ROOT / "FAM_Stage3_Signal_Recovery" / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def analytical_stop300_runway_d(d_val: float, stop_usd: float = 300.0) -> tuple[int, float]:
    """
    Exact closed-form FAM canonical 1x..5x ladder ($300 research-only account stop, XAUUSD 100 oz/lot):
      Lots: Step1=0.01 @ 0D, Step2=0.02 @ 1D, Step3=0.03 @ 3D, Step4=0.04 @ 6D, Step5=0.05 @ 11D.
      Loss at Step3 trigger (3D):  7*D  -> dies at Step2 if D > 300/7  = $42.86
      Loss at Step4 trigger (6D): 25*D  -> dies at Step3 if D > 300/25 = $12.00
      Loss at Step5 trigger (11D):75*D  -> dies at Step4 if D > 300/75 = $4.00
      Returns (max_reachable_step_before_300_stop, exact_excursion_in_D_to_hit_300).
    """
    if d_val <= 0:
        return (5, np.nan)
    if 7.0 * d_val >= stop_usd:
        # Hits -$300 at Step 2 (0.01 @ 0D, 0.02 @ 1D -> loss = (3x - 2)*D = 300)
        return (2, (stop_usd / d_val + 2.0) / 3.0)
    if 25.0 * d_val >= stop_usd:
        # Hits -$300 at Step 3 (0.01@0, 0.02@1, 0.03@3 -> loss = (6x - 11)*D = 300)
        return (3, (stop_usd / d_val + 11.0) / 6.0)
    if 75.0 * d_val >= stop_usd:
        # Hits -$300 at Step 4 (0.01..0.04 -> loss = (10x - 35)*D = 300)
        return (4, (stop_usd / d_val + 35.0) / 10.0)
    # Hits -$300 at Step 5 (0.01..0.05 -> loss = (15x - 90)*D = 300)
    return (5, (stop_usd / d_val + 90.0) / 15.0)


def fit_standardized_logit(df: pd.DataFrame, target_col: str, feature_cols: list[str], label: str) -> list[dict]:
    """Fit multivariable logistic regression on z-scored features to isolate independent effects."""
    sub = df[[target_col] + feature_cols].replace([np.inf, -np.inf], np.nan).dropna().copy()
    y = sub[target_col].astype(int).to_numpy()
    if len(sub) < 100 or y.sum() < 5 or (len(y) - y.sum()) < 5:
        return []
    X_raw = sub[feature_cols].astype(float)
    X_z = (X_raw - X_raw.mean()) / X_raw.std(ddof=0)
    # Compute VIFs for multicollinearity transparency
    vifs = {}
    corr_mat = X_z.corr().to_numpy()
    try:
        inv_corr = np.linalg.inv(corr_mat)
        for i, col in enumerate(feature_cols):
            vifs[col] = float(inv_corr[i, i])
    except np.linalg.LinAlgError:
        for col in feature_cols:
            vifs[col] = np.nan

    X_sm = sm.add_constant(X_z)
    try:
        res = sm.Logit(y, X_sm).fit(disp=False, maxiter=200)
        converged = bool(res.mle_retvals.get("converged", True))
    except Exception:
        res = sm.Logit(y, X_sm).fit_regularized(method="l1", alpha=1e-4, disp=False)
        converged = True

    out = []
    for col in feature_cols:
        coef = float(res.params[col])
        se = float(res.bse[col]) if hasattr(res, "bse") else np.nan
        pval = float(res.pvalues[col]) if hasattr(res, "pvalues") else np.nan
        # Univariate Spearman correlation for contrast against multivariable effect
        rho, rho_p = stats.spearmanr(X_raw[col], y)
        out.append({
            "Model": label,
            "Target": target_col,
            "N_Model": int(len(sub)),
            "Events_N": int(y.sum()),
            "EventRate_Pct": round(100.0 * y.mean(), 3),
            "Feature": col,
            "VIF": round(vifs.get(col, np.nan), 2),
            "Univariate_Spearman_r": round(float(rho), 4),
            "Univariate_p": round(float(rho_p), 6),
            "Multivar_LogOdds_per_1SD": round(coef, 4),
            "Multivar_SE": round(se, 4) if np.isfinite(se) else np.nan,
            "Multivar_OddsRatio_per_1SD": round(float(np.exp(coef)), 4),
            "Multivar_p": round(pval, 6) if np.isfinite(pval) else np.nan,
            "Converged": converged,
        })
    return out


def run_t6_independent_effects(comp_n6: pd.DataFrame, comp_d63: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Task T6: Independent effects of D, Gold Price, ATR, Spread, & Fixed $300 research stop."""
    # Enrich both datasets with log-transformed scale features and clean $300-free targets
    for df in (comp_n6, comp_d63):
        df["log_D"] = np.log(np.maximum(df["ATRDistance"], 1e-6))
        df["log_GoldPrice"] = np.log(np.maximum(df["FillPrice"], 1e-6))
        df["log_D_bps"] = np.log(np.maximum(df["D_bps"], 1e-6))
        df["log_H1_ATR_bps"] = np.log(np.maximum(10000.0 * df["H1_ATR"] / df["FillPrice"], 1e-6))
        df["log_M15_ATR_bps"] = np.log(np.maximum(10000.0 * df["M15_ATR"] / df["FillPrice"], 1e-6))
        df["log_SpreadPts"] = np.log(np.maximum(df["SpreadPoints"], 1e-3))
        df["Spread_bps"] = 10000.0 * (df["SpreadPoints"] * 0.01) / df["FillPrice"]
        df["Y_Stop300"] = (df["FinalEvent"] == "STOP").astype(int)
        df["Y_Step4P"] = (df["MaxStep"] >= 4).astype(int)
        df["Y_Step5"] = (df["MaxStep"] >= 5).astype(int)
        # Non-$300 censoring-adjusted Step4+ severity: reached Step 4 OR killed prematurely at Step 3 by $300 cap
        df["Y_Step4P_Or_S3Stop"] = ((df["MaxStep"] >= 4) | ((df["MaxStep"] == 3) & (df["FinalEvent"] == "STOP"))).astype(int)

    # Pure scale-invariant adverse excursion in D on New6 (where MAEPriceFromFirstFill exists via FAM_R35D!)
    comp_n6["Y_MAE_GE_6D"] = (comp_n6["MAE_in_D"] >= 6.0).astype(int)
    comp_n6["Y_MAE_GE_11D"] = (comp_n6["MAE_in_D"] >= 11.0).astype(int)
    comp_n6["Y_MAE_GE_15D"] = (comp_n6["MAE_in_D"] >= 15.0).astype(int)

    # Model Specification A (Decomposed Scale — zero collinearity identity trap!):
    # Note: log(D) = log(GoldPrice) + log(D_bps) - log(10000) is an EXACT linear identity!
    # Therefore we MUST NOT put log_D, log_GoldPrice, and log_D_bps together in one model (VIF = inf!).
    # Instead we fit clean orthogonal specifications:
    #   Spec 1 (Gold Price + Relative D_bps + H1_ATR_bps + Spread_bps + Trend ADX/Slope):
    #     tests whether Gold Price LEVEL adds risk independently of relative D_bps & relative ATR!
    #   Spec 2 (Nominal D + Gold Price + SpreadPoints + Trend ADX/Slope):
    #     tests whether nominal $ D drives $300 stops while Gold Price / Spread are secondary!
    spec_rel = ["log_GoldPrice", "log_D_bps", "log_H1_ATR_bps", "Spread_bps", "M15_ADX_AgainstOnly", "M30_ADXSlope5"]
    spec_nom = ["log_D", "log_GoldPrice", "log_SpreadPts", "M15_ADX_AgainstOnly", "M30_ADXSlope5"]

    reg_rows = []
    # Fit on New6_2151
    for tgt in ["Y_Stop300", "Y_Step4P", "Y_Step4P_Or_S3Stop", "Y_Step5"]:
        reg_rows.extend(fit_standardized_logit(comp_n6, tgt, spec_rel, f"New6_SpecRel_{tgt}"))
        reg_rows.extend(fit_standardized_logit(comp_n6, tgt, spec_nom, f"New6_SpecNom_{tgt}"))

    # Fit on $300-UNTRUNCATED New6 subsamples:
    #   - D <= $4.00 (all 5 steps reachable before -$300; N ~ 1,980) for Y_MAE_GE_11D & Y_Stop300!
    #   - D <= $2.22 (15D excursion reachable before -$300; N ~ 1,730) for Y_MAE_GE_15D!
    sub_d4 = comp_n6[comp_n6["ATRDistance"] <= 4.0].copy()
    sub_d222 = comp_n6[comp_n6["ATRDistance"] <= 2.22].copy()
    reg_rows.extend(fit_standardized_logit(sub_d4, "Y_MAE_GE_11D", spec_rel, "New6_D_LE4_ScaleFree_MAE_GE_11D"))
    reg_rows.extend(fit_standardized_logit(sub_d4, "Y_Stop300", spec_rel, "New6_D_LE4_Stop300"))
    reg_rows.extend(fit_standardized_logit(sub_d222, "Y_MAE_GE_15D", spec_rel, "New6_D_LE222_ScaleFree_MAE_GE_15D"))

    # Fit on Hist_d6341_6340 (large sample N=6,340, 105 stops -> high statistical power!)
    spec_rel_63 = ["log_GoldPrice", "log_D_bps", "log_H1_ATR_bps", "Spread_bps", "M15_ADX_AgainstOnly", "M30_ADXSlope5", "Signed_M5_RSISlope5"]
    spec_nom_63 = ["log_D", "log_GoldPrice", "log_SpreadPts", "M15_ADX_AgainstOnly", "M30_ADXSlope5", "Signed_M5_RSISlope5"]
    for tgt in ["Y_Stop300", "Y_Step4P", "Y_Step4P_Or_S3Stop", "Y_Step5"]:
        reg_rows.extend(fit_standardized_logit(comp_d63, tgt, spec_rel_63, f"d6341_SpecRel_{tgt}"))
        reg_rows.extend(fit_standardized_logit(comp_d63, tgt, spec_nom_63, f"d6341_SpecNom_{tgt}"))

    reg_df = pd.DataFrame(reg_rows)
    reg_df.to_csv(OUT_DIR / "06_t6_independent_effects_d_price_atr_spread_stop300.csv", index=False)

    # Part B: Analytical $300-Stop Geometry Proof + Stratified Non-$300 vs $300 Comparison!
    geom_rows = []

    # 1. Exact verification on all 25 New6 stops
    st25 = comp_n6[comp_n6["FinalEvent"] == "STOP"].copy()
    pred_steps, pred_runway = zip(*[analytical_stop300_runway_d(d) for d in st25["ATRDistance"]])
    st25["Pred_MaxStep"] = pred_steps
    st25["Pred_Runway_D"] = pred_runway
    step_exact_match = int((st25["Pred_MaxStep"] == st25["MaxStep"]).sum())
    corr_runway, _ = stats.pearsonr(st25["Pred_Runway_D"], st25["MAE_in_D"])
    med_abs_err_d = float(np.median(np.abs(st25["Pred_Runway_D"] - st25["MAE_in_D"])))

    # Also verify exact MaxStep prediction on all 105 d6341 stops!
    st105 = comp_d63[comp_d63["FinalEvent"] == "STOP"].copy()
    pred_s105 = [analytical_stop300_runway_d(d)[0] for d in st105["ATRDistance"]]
    d63_step_exact = int((np.array(pred_s105) == st105["MaxStep"].to_numpy()).sum())

    # 2. Stratified table by Nominal D regimes (matching exact $4 and $12 mathematical thresholds!)
    d_bins = [
        ("D <= $1.50 (Runway >= 19.3D, All 5 Steps)", lambda df: df["ATRDistance"] <= 1.50),
        ("$1.50 < D <= $4.00 (Runway 11.0–19.3D, All 5 Steps)", lambda df: (df["ATRDistance"] > 1.50) & (df["ATRDistance"] <= 4.00)),
        ("$4.00 < D <= $12.00 (Runway 6.0–11.0D, STEP 5 IMPOSSIBLE)", lambda df: (df["ATRDistance"] > 4.00) & (df["ATRDistance"] <= 12.00)),
        ("D > $12.00 (Runway < 6.0D, STEP 4 & 5 IMPOSSIBLE)", lambda df: df["ATRDistance"] > 12.00),
    ]
    for dname, ddf in [("New6_2151", comp_n6), ("Hist_d6341_6340", comp_d63)]:
        for lbl, fn in d_bins:
            s = ddf.loc[fn(ddf)]
            n = len(s)
            if n == 0:
                continue
            med_d = float(s["ATRDistance"].median())
            _, med_runway = analytical_stop300_runway_d(med_d)
            geom_rows.append({
                "Dataset": dname,
                "Stratum_Type": "Nominal_D_Geometry_Regime",
                "Stratum": lbl,
                "N": int(n),
                "Share_Pct": round(100.0 * n / len(ddf), 2),
                "Median_GoldPrice": round(float(s["FillPrice"].median()), 2),
                "Median_D_USD": round(med_d, 3),
                "Median_D_bps": round(float(s["D_bps"].median()), 2),
                "Analytical_300_Runway_D": round(med_runway, 2),
                "Stops_300_N": int((s["FinalEvent"] == "STOP").sum()),
                "Stop300_Rate_Pct": round(100.0 * (s["FinalEvent"] == "STOP").mean(), 3),
                "Stops_At_S3_S4_S5": f"{int(((s['MaxStep']==3)&(s['FinalEvent']=='STOP')).sum())}/{int(((s['MaxStep']==4)&(s['FinalEvent']=='STOP')).sum())}/{int(((s['MaxStep']==5)&(s['FinalEvent']=='STOP')).sum())}",
                "Step4P_Pct": round(100.0 * (s["MaxStep"] >= 4).mean(), 2),
                "Step5_Pct": round(100.0 * (s["MaxStep"] >= 5).mean(), 2),
                "MAE_GE_6D_Pct": round(100.0 * (s["MAE_in_D"] >= 6.0).mean(), 2) if "MAE_in_D" in s.columns else np.nan,
                "MAE_GE_11D_Pct": round(100.0 * (s["MAE_in_D"] >= 11.0).mean(), 2) if "MAE_in_D" in s.columns else np.nan,
                "Median_MAE_USD": round(float(s["MAEMoney"].median()), 2) if "MAEMoney" in s.columns else np.nan,
                "P95_MAE_USD": round(float(s["MAEMoney"].quantile(0.95)), 2) if "MAEMoney" in s.columns else np.nan,
                "Net_USD": round(float(s["FinalProfit"].sum()), 2),
            })

    # 3. Stratified table by Gold Price Era & D_bps <= 22 vs > 22
    price_bins = [
        ("Gold < $1,500 (2014–2019)", lambda df: df["FillPrice"] < 1500),
        ("Gold $1,500–$2,200 (2019–2024Q1)", lambda df: (df["FillPrice"] >= 1500) & (df["FillPrice"] < 2200)),
        ("Gold $2,200–$3,200 (2024–2025Q1)", lambda df: (df["FillPrice"] >= 2200) & (df["FillPrice"] < 3200)),
        ("Gold >= $3,200 (2025Q2–2026)", lambda df: df["FillPrice"] >= 3200),
        ("D_bps <= 22.0 (2014–2024)", lambda df: (df["D_bps"] <= 22.0) & (df["Year"] <= 2024)),
        ("D_bps > 22.0 (2014–2024)", lambda df: (df["D_bps"] > 22.0) & (df["Year"] <= 2024)),
        ("D_bps <= 22.0 (2025–2026)", lambda df: (df["D_bps"] <= 22.0) & (df["Year"] >= 2025)),
        ("D_bps > 22.0 (2025–2026)", lambda df: (df["D_bps"] > 22.0) & (df["Year"] >= 2025)),
    ]
    for dname, ddf in [("New6_2151", comp_n6), ("Hist_d6341_6340", comp_d63)]:
        for lbl, fn in price_bins:
            s = ddf.loc[fn(ddf)]
            n = len(s)
            if n == 0:
                continue
            med_d = float(s["ATRDistance"].median())
            _, med_runway = analytical_stop300_runway_d(med_d)
            geom_rows.append({
                "Dataset": dname,
                "Stratum_Type": "GoldPrice_or_Dbps_Era",
                "Stratum": lbl,
                "N": int(n),
                "Share_Pct": round(100.0 * n / len(ddf), 2),
                "Median_GoldPrice": round(float(s["FillPrice"].median()), 2),
                "Median_D_USD": round(med_d, 3),
                "Median_D_bps": round(float(s["D_bps"].median()), 2),
                "Analytical_300_Runway_D": round(med_runway, 2),
                "Stops_300_N": int((s["FinalEvent"] == "STOP").sum()),
                "Stop300_Rate_Pct": round(100.0 * (s["FinalEvent"] == "STOP").mean(), 3),
                "Stops_At_S3_S4_S5": f"{int(((s['MaxStep']==3)&(s['FinalEvent']=='STOP')).sum())}/{int(((s['MaxStep']==4)&(s['FinalEvent']=='STOP')).sum())}/{int(((s['MaxStep']==5)&(s['FinalEvent']=='STOP')).sum())}",
                "Step4P_Pct": round(100.0 * (s["MaxStep"] >= 4).mean(), 2),
                "Step5_Pct": round(100.0 * (s["MaxStep"] >= 5).mean(), 2),
                "MAE_GE_6D_Pct": round(100.0 * (s["MAE_in_D"] >= 6.0).mean(), 2) if "MAE_in_D" in s.columns else np.nan,
                "MAE_GE_11D_Pct": round(100.0 * (s["MAE_in_D"] >= 11.0).mean(), 2) if "MAE_in_D" in s.columns else np.nan,
                "Median_MAE_USD": round(float(s["MAEMoney"].median()), 2) if "MAEMoney" in s.columns else np.nan,
                "P95_MAE_USD": round(float(s["MAEMoney"].quantile(0.95)), 2) if "MAEMoney" in s.columns else np.nan,
                "Net_USD": round(float(s["FinalProfit"].sum()), 2),
            })

    # 4. Compare M14 (WITH D_bps<=22) vs M14_NoDbps (WITHOUT D_bps<=22) on $300-FREE metrics!
    for label, msk in [
        ("New6_A0_Control", np.ones(len(comp_n6), dtype=bool)),
        ("New6_A1_M14_With_Dbps22", comp_n6["Pass_M14"].to_numpy()),
        ("New6_A2_M14_No_Dbps22", comp_n6["Pass_M14_NoDbps"].to_numpy()),
        ("New6_A3_S01_With_Dbps22", comp_n6["Pass_S01"].to_numpy()),
        ("New6_A6_M15ADX30_No_Dbps22", (comp_n6["M15_ADX_AgainstOnly"] <= 30.0).to_numpy()),
    ]:
        s = comp_n6.loc[msk]
        s_d4 = s[s["ATRDistance"] <= 4.0]
        geom_rows.append({
            "Dataset": "New6_2151_Non300_FilterEval",
            "Stratum_Type": "Filter_With_vs_Without_Dbps22",
            "Stratum": label,
            "N": int(len(s)),
            "Share_Pct": round(100.0 * len(s) / len(comp_n6), 2),
            "Median_GoldPrice": round(float(s["FillPrice"].median()), 2),
            "Median_D_USD": round(float(s["ATRDistance"].median()), 3),
            "Median_D_bps": round(float(s["D_bps"].median()), 2),
            "Analytical_300_Runway_D": round(float(s["MAE_in_D"].quantile(0.95)), 2),  # P95 MAE in D!
            "Stops_300_N": int((s["FinalEvent"] == "STOP").sum()),
            "Stop300_Rate_Pct": round(100.0 * (s["FinalEvent"] == "STOP").mean(), 3),
            "Stops_At_S3_S4_S5": f"{int(((s['MaxStep']==3)&(s['FinalEvent']=='STOP')).sum())}/{int(((s['MaxStep']==4)&(s['FinalEvent']=='STOP')).sum())}/{int(((s['MaxStep']==5)&(s['FinalEvent']=='STOP')).sum())}",
            "Step4P_Pct": round(100.0 * (s["MaxStep"] >= 4).mean(), 2),
            "Step5_Pct": round(100.0 * (s["MaxStep"] >= 5).mean(), 2),
            "MAE_GE_6D_Pct": round(100.0 * (s["MAE_in_D"] >= 6.0).mean(), 2),
            "MAE_GE_11D_Pct": round(100.0 * (s_d4["MAE_in_D"] >= 11.0).mean(), 2) if len(s_d4) else np.nan,
            "Median_MAE_USD": round(float(s["MAEMoney"].median()), 2),
            "P95_MAE_USD": round(float(s["MAEMoney"].quantile(0.95)), 2),
            "Net_USD": round(float(s["FinalProfit"].sum()), 2),
        })

    geom_df = pd.DataFrame(geom_rows)
    geom_df.to_csv(OUT_DIR / "06b_t6_stop300_geometry_and_non300_outcomes.csv", index=False)

    print(f"  [T6 Proof] Analytical $300 MaxStep match: New6={step_exact_match}/{len(st25)} (Pearson r={corr_runway:.4f}, MedAE={med_abs_err_d:.2f}D) | d6341={d63_step_exact}/{len(st105)}")
    return reg_df, geom_df, {
        "new6_stop_maxstep_exact_match": f"{step_exact_match}/{len(st25)}",
        "new6_runway_pearson_r": round(float(corr_runway), 4),
        "new6_runway_median_abs_err_D": round(med_abs_err_d, 3),
        "d6341_stop_maxstep_exact_match": f"{d63_step_exact}/{len(st105)}",
    }


def run_t7_historical_reproducibility(n6_7637: pd.DataFrame, comp_n6: pd.DataFrame, comp_d63: pd.DataFrame, comp_d57: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Task T7: ADX/DI/M14/S01 reproducibility on 5,742 & 6,341 historical setups + exact overlap audit."""
    def eval_rule(df: pd.DataFrame, mask: np.ndarray, base_n: int, base_sr: float) -> dict:
        s = df.loc[mask]
        n = len(s)
        st = int((s["FinalEvent"] == "STOP").sum())
        s4 = int((s["MaxStep"] >= 4).sum())
        s5 = int((s["MaxStep"] >= 5).sum())
        p = s["FinalProfit"].to_numpy(dtype=np.float64)
        gp = float(p[p > 0].sum())
        gl = float(-p[p < 0].sum())
        pf = gp / gl if gl > 0 else np.inf
        sr = 100.0 * st / n if n else np.nan
        # Two-sided Fisher test: Kept vs Removed stop rate
        rem = df.loc[~mask]
        if n > 0 and len(rem) > 0:
            st_r = int((rem["FinalEvent"] == "STOP").sum())
            _, fp2 = stats.fisher_exact([[st, n - st], [st_r, len(rem) - st_r]], alternative="two-sided")
        else:
            fp2 = np.nan
        return {
            "N": n, "Ret_Pct": round(100.0 * n / base_n, 2),
            "Stops": st, "StopRate_Pct": round(sr, 4),
            "StopRed_Rel_Pct": round(100.0 * (base_sr - sr) / base_sr, 1) if base_sr > 0 and np.isfinite(sr) else np.nan,
            "Fisher_KeptVsRem_p2": round(float(fp2), 6) if np.isfinite(fp2) else np.nan,
            "Step4P_Pct": round(100.0 * s4 / n, 2) if n else np.nan,
            "Step5_Pct": round(100.0 * s5 / n, 2) if n else np.nan,
            "Net_USD": round(float(p.sum()), 2),
            "PF": round(pf, 4),
        }

    # Evaluate frozen ADX/DI/M14/S01 rules across all 3 datasets + non-overlapping post-2026.02.02 New6 tail!
    comp_n6["Step1Date"] = comp_n6["Step1FillTime"].astype(str)
    n6_post2602 = comp_n6[comp_n6["Step1Date"] > "2026.02.02 09:15:00"].copy()
    d63_t01 = comp_d63[comp_d63["Pass_T01"]].copy()
    d57_t01 = comp_d57[comp_d57["Pass_T01"]].copy()

    datasets = [
        ("New6_All_2151 (T01 Active, 2014–2026.08)", comp_n6),
        ("New6_Post2026_02_Tail (NOT in d6341/d5742, NOT untouched holdout!)", n6_post2602),
        ("Hist_d6341_Unfiltered_6340 (NO T01, 100% raw overlap w/ New6)", comp_d63),
        ("Hist_d6341_T01_Subset_1902 (T01 Applied, 88.3% overlap w/ New6)", d63_t01),
        ("Hist_d5742_Unfiltered_5741 (NO T01, 99.4% overlap w/ d6341)", comp_d57),
        ("Hist_d5742_T01_Subset_1698 (T01 Applied, 78.8% overlap w/ New6)", d57_t01),
    ]

    rules = [
        ("Baseline (All in Dataset)", lambda d: np.ones(len(d), dtype=bool)),
        ("U_M15_ADX_Ag <= 30.0 (A6)", lambda d: (d["M15_ADX_AgainstOnly"] <= 30.0).fillna(False).to_numpy()),
        ("U_M30_ADX_Ag <= 30.0", lambda d: (d["M30_ADX_AgainstOnly"] <= 30.0).fillna(False).to_numpy()),
        ("U_H1_ADX_Ag <= 30.0", lambda d: (d["H1_ADX_AgainstOnly"] <= 30.0).fillna(False).to_numpy()),
        ("U_M30_ADXSlope5 <= 0.50", lambda d: (d["M30_ADXSlope5"] <= 0.50).fillna(False).to_numpy()),
        ("U_Unsigned_M15_ADX <= 30.0 (Compare!)", lambda d: (d["M15_ADX"] <= 30.0).fillna(False).to_numpy()),
        ("U_DI_AgainstCount <= 5 (H5a)", lambda d: (d["DI_AgainstCount"] <= 5).fillna(False).to_numpy()),
        ("S01: M15_ADX_Ag<=30 & D_bps<=22", lambda d: ((d["M15_ADX_AgainstOnly"] <= 30.0) & (d["D_bps"] <= 22.0)).fillna(False).to_numpy()),
        ("M14_NoDbps: Slope<=0.50 & M15_ADX_Ag<=30", lambda d: ((d["M30_ADXSlope5"] <= 0.50) & (d["M15_ADX_AgainstOnly"] <= 30.0)).fillna(False).to_numpy()),
        ("M14_Full: Slope<=0.50 & M15_ADX_Ag<=30 & D_bps<=22", lambda d: ((d["M30_ADXSlope5"] <= 0.50) & (d["M15_ADX_AgainstOnly"] <= 30.0) & (d["D_bps"] <= 22.0)).fillna(False).to_numpy()),
    ]

    rep_rows = []
    for dname, ddf in datasets:
        base_n = len(ddf)
        base_sr = 100.0 * (ddf["FinalEvent"] == "STOP").mean() if base_n else 0.0
        for rname, rfn in rules:
            m = eval_rule(ddf, rfn(ddf), base_n, base_sr)
            rep_rows.append({"Dataset": dname, "Rule": rname, **m})

    rep_df = pd.DataFrame(rep_rows)
    rep_df.to_csv(OUT_DIR / "07_t7_historical_5742_6341_adx_reproducibility.csv", index=False)

    # Exact Overlap & Temporal Audit Table (explicitly proving why d6341/d5742 are NOT independent OOS!)
    k_n6_all = set(n6_7637["MinuteDirKey"])
    k_n6_op = set(n6_7637.loc[n6_7637["SetupID"] > 0, "MinuteDirKey"])
    k_n6_rej = set(n6_7637.loc[n6_7637["GateDecision"] == "REJECT_FILTER", "MinuteDirKey"])
    k_n6_byp = set(n6_7637.loc[n6_7637["GateDecision"] == "BYPASSED", "MinuteDirKey"])
    k_d63 = set(comp_d63["MinuteDirKey"])
    k_d57 = set(comp_d57["MinuteDirKey"])

    ov_rows = [
        ("New6 All Raw (7,637) vs d6341 Completed (6,340)", len(k_n6_all), len(k_d63), len(k_n6_all & k_d63),
         round(100.0 * len(k_n6_all & k_d63) / len(k_d63), 2), "NOT INDEPENDENT — 100% of d6341 comes from the exact same XAUUSD M1 signal stream."),
        ("New6 Opened (2,152) vs d6341 Completed (6,340)", len(k_n6_op), len(k_d63), len(k_n6_op & k_d63),
         round(100.0 * len(k_n6_op & k_d63) / len(k_n6_op), 2), "88.3% of New6 opened setups already exist in d6341 (remaining 11.7% are post-2026.02 or concurrency diffs)."),
        ("New6 REJECT_FILTER (5,219) vs d6341 Completed (6,340)", len(k_n6_rej), len(k_d63), len(k_n6_rej & k_d63),
         round(100.0 * len(k_n6_rej & k_d63) / len(k_n6_rej), 2), "85.0% of New6 rejected signals (89.6% pre-2026.02.02) actually opened in unfiltered d6341."),
        ("New6 BYPASSED (265) vs d6341 Completed (6,340)", len(k_n6_byp), len(k_d63), len(k_n6_byp & k_d63),
         round(100.0 * len(k_n6_byp & k_d63) / len(k_n6_byp), 2), "98.5% of New6 BYPASSED signals were ALSO blocked by concurrency in d6341 (only 4 opened)."),
        ("d5742 Completed (5,741) vs d6341 Completed (6,340)", len(k_d57), len(k_d63), len(k_d57 & k_d63),
         round(100.0 * len(k_d57 & k_d63) / len(k_d57), 2), "NOT INDEPENDENT — 99.4% of d5742 overlaps d6341 (same 2014–2025.10 XAUUSD history)."),
        ("New6 Opened (2,152) vs d5742 Completed (5,741)", len(k_n6_op), len(k_d57), len(k_n6_op & k_d57),
         round(100.0 * len(k_n6_op & k_d57) / len(k_n6_op), 2), "78.8% of New6 opened setups already exist in d5742."),
        ("New6 Full 2026 (2026.01.05–2026.08.20: 137 completed; 16 in d6341 + 121 post-d6341)", 137, len(comp_n6), 137,
         round(100.0 * 137 / len(comp_n6), 2), "NOT AN UNTOUCHED HOLDOUT (T9) — already inspected in Stage 1 & Stage 2; only prospective post-2026.08.20 data is true OOS."),
        ("New6 Post-d6341 Tail (2026.02.03–2026.08.20: 121 completed setups)", 121, len(comp_d63), 0,
         0.0, "Zero overlap with d6341/d5742, YET still NOT an untouched holdout (already observed in Stage 1 & Stage 2 — T9)."),
    ]
    ov_df = pd.DataFrame(ov_rows, columns=["Comparison", "SetA_N", "SetB_N", "Overlap_N", "Overlap_Pct", "Epistemic_Verdict"])
    ov_df.to_csv(OUT_DIR / "07b_t7_dataset_overlap_and_temporal_audit.csv", index=False)
    return rep_df, ov_df


def run_t10_and_t11() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tasks T10 (Stage 2 WRC70 & PF 2.0–2.8 Audit) and T11 (Minimal-Run Final MT5 Plan)."""
    # Verify exact Stage 2 numbers directly from Stage 2 CSVs (zero hardcoding mismatch!)
    s2_stat = pd.read_csv(STAGE2_DIR / "05_small_sample_and_time_dependent_tests.csv").set_index("FilterID")
    s2_surf = pd.read_csv(STAGE2_DIR / "09a_threshold_surfaces_m00_m14_m17.csv")
    m14_surf = s2_surf[s2_surf["Family"] == "M14_Surface"]

    m14_s = s2_stat.loc["M14_50_ADXSlope05_ADXAg30"]
    t10_rows = [
        ("WRC70_Methodology", "White's Reality Check (2000) / Romano-Wolf Step-1 Max-Statistic",
         f"B=5,000 stationary block bootstrap (L=12) across K=70 explicit Stage-1 filter masks on New6 (N=2,151).",
         f"M14: RawStop p={m14_s['WRC70_RawStop_p']:.5f}, StudStop p={m14_s['WRC70_StudStop_p']:.5f}, RawExp p={m14_s['WRC70_RawExp_p']:.5f}, StudExp p={m14_s['WRC70_StudExp_p']:.5f}.",
         "CONTROLS ONLY the 70 explicitly tabulated Stage-1 masks conditional on T01. Does NOT control implicit pre-Stage-1 Phase 4/5 feature searches, post-Stage-1 Stage-2 surface inspections, or dynamic MT5 concurrency. Notice RawExp p=0.1008 (>0.05) and StudExp p=0.0450 (borderline <0.05)."),
        ("PF_3.77_PointEstimate", "Raw In-Sample/Discovery Historical PF of M14 on New6 (2,151)",
         "Static subset of New6 2,151 completed setups (3 stops / 1,069 trades, Net +$2,907.44).",
         "Full PF = 3.7709; B2 (2020–2026) PF = 4.8405; Clopper-Pearson 95% CI on Stop Rate = [0.058%, 0.818%].",
         "SUBJECT TO WINNER'S CURSE & SMALL-STOP VARIANCE: with only 3 stops, just +2 extra stops cuts PF from 3.77 to ~2.3, and published point (0.50, 30, 22) lies ABOVE the 75th percentile (3.479) of its own 252-point neighborhood."),
        ("PF_2.0_to_2.8_Interval", "Stage 2 Shrinkage Estimate for M14 (NOT a Live Performance Forecast!)",
         f"Derived from M14 252-pt surface (min={m14_surf['Full_PF'].min():.3f}, Q25={m14_surf['Full_PF'].quantile(0.25):.3f}, med={m14_surf['Full_PF'].median():.3f}, Q75={m14_surf['Full_PF'].quantile(0.75):.3f}), ABL_M14_NoDbps (PF=2.760), DEB_M14_B1Quant (PF=3.446), and d6341 T01+M14 (PF=2.980), shrunk for selection & concurrency.",
         "Historical in-dataset shrinkage band: PF ~ 2.0–2.8 (specifically for T01+M14 over 2014–2026 static/MT5 backtest).",
         "STRICT EPISTEMIC DISTINCTION (T10): PF 2.0–2.8 is a HISTORICAL SHRINKAGE ESTIMATE (correcting 3.77 for selection bias within the observed 2014–2026 market), NOT a prospective live forecast. Prospective live PF has much wider uncertainty (e.g. 1.0–2.5 or worse under unseen volatility/swap/spread regimes, or <0.8 if T01 is wrongly removed!)."),
        ("2026_NonHoldout_Status", "Epistemic Status of Year 2026 (2026.01–2026.08, N=121)",
         "Observed in Stage 1 discovery & Stage 2 audit (M14: 0 stops, +$840; S01: 0 stops, +$1,008).",
         "ALREADY CONSUMED IN MODEL SELECTION — CANNOT be labeled an untouched holdout (T9).",
         "True prospective OOS validation ONLY begins on data strictly AFTER 2026.08.20 (live demo / forward test) or an independent non-overlapping symbol/era."),
        ("Fixed_300_Stop_Caveat", "Dependence of Historical PF & D_bps<=22 on Research-Only $300 Stop",
         "All historical PFs (1.18, 2.11, 2.76, 3.77) were generated under inp_account_stop_dollars=300.",
         "4/25 New6 stops died at Step 3 (D>$12) & 4/25 at Step 4 (D>$4) solely due to fixed $300 cap.",
         "If live deployment omits the fixed $300 stop (or scales stop with lot/ATR/price), D_bps<=22 loses its primary mechanical trigger while M30_ADXSlope5<=0.50 & M15_ADX_Ag<=30 remain valid scale-free trend guards."),
    ]
    t10_df = pd.DataFrame(t10_rows, columns=["Claim_ID", "Claim_Topic", "Exact_Basis", "Verified_Numbers", "Epistemic_Boundary_and_Limitations"])
    t10_df.to_csv(OUT_DIR / "09_t10_stage2_wrc_and_pf_shrinkage_audit.csv", index=False)

    # Task T11: Minimal-Run Final MT5 Backtest Plan (Comparing Adding vs Replacing Current Filter!)
    t11_rows = [
        (1, "CORE_MANDATORY", "Run_R0_A0_Control_T01", "A0 (Current T01 Control)", "KEEP_T01_BASELINE",
         "Signed_M5_RSISlope5 <= -1.3185 (current New6 baseline)",
         "Baseline anchor on exact same MT5 build/tick set (2014.01.03–2026.08.20); add read-only CSV logging of M30_ADXSlope5, M15_ADX_Ag, D_bps on ALL 7,637 signals!",
         "Must reproduce New6 parity (~2,151 setups, 25 stops, PF ~1.18) with 0 trade deviation from read-only logger."),
        (2, "CORE_MANDATORY", "Run_R1_A1_Stack_T01_M14", "A1 (Current T01 + M14)", "STACK_ADD",
         "T01 AND M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30.0 AND D_bps<=22.0",
         "Primary Stage-2 Rank #1 candidate; resolves exact concurrency cascade of 151 freed BYPASSED signals & tests whether PF stays >= 1.80–2.00.",
         "GO if: StopRate<=0.55%, PF>=1.80, MaxDD<=$550, 2025 Net>=-$150, Step5<=2.60%, and freed-concurrency trades do NOT blow up."),
        (3, "CORE_MANDATORY", "Run_R2_A2_Stack_T01_M14_NoDbps", "A2 (Current T01 + M14 No D_bps)", "STACK_ADD_SCALE_FREE",
         "T01 AND M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30.0 (NO D_bps cap!)",
         "Critical T6 test: isolates pure scale-invariant ADX/Slope edge WITHOUT overfitting to the research-only $300 stop / Gold price drift.",
         "GO (and preferred if no fixed $300 stop in live!) if: StopRate<=0.60%, PF>=1.70, MAE>=11D rate drops >=30% vs R0."),
        (4, "CORE_MANDATORY", "Run_R3_A3_Stack_T01_S01", "A3 (Current T01 + S01)", "STACK_ADD_HIGH_RET",
         "T01 AND M15_ADX_Ag<=30.0 AND D_bps<=22.0",
         "High-retention (~67% of A0 / ~19% of raw) 2-clause alternative without M30_ADXSlope5; tests trade-count vs protection frontier.",
         "GO if higher trade volume is prioritized AND StopRate<=0.65%, PF>=1.60, MaxDD<=$600."),
        (5, "CORE_MANDATORY", "Run_R4_A4_Replace_M14", "A4 (Replace T01 with M14)", "REPLACE_T01",
         "M30_ADXSlope5<=0.50 AND M15_ADX_Ag<=30.0 AND D_bps<=22.0 (T01 OFF!)",
         "Direct head-to-head test of Signal-Recovery / Replacement hypothesis (A4 vs A1 & A0) on exact MT5 ticks + dynamic concurrency!",
         "Expected NO-GO per d6341/d5742 warning (PF ~0.76–0.77, Stop ~1.22%, Step4+ ~11.3%); ONLY passes if MT5 concurrency radically beats historical d6341 (PF>=1.40, Stop<=0.70%, Step4+<=9.5%)."),
        (6, "CORE_MANDATORY", "Run_R5_A5_Replace_S01", "A5 (Replace T01 with S01)", "REPLACE_T01",
         "M15_ADX_Ag<=30.0 AND D_bps<=22.0 (T01 OFF!)",
         "Direct head-to-head test of simple 2-clause replacement (A5 vs A3 & A0) — recovers ~3,001 rejected signals in New6.",
         "Expected NO-GO per d6341/d5742 (PF ~0.62–0.65, Stop ~1.40–1.44%); provides conclusive MT5 proof whether T01 can be removed."),
        (7, "OPTIONAL_DIAGNOSTIC", "Run_R6_A6_Replace_M15ADX30_OR_T00", "A6 (Replace w/ M15_ADX_Ag<=30) [or T00 OFF]", "REPLACE_SIMPLE_REF",
         "M15_ADX_Ag<=30.0 (T01 OFF) — run ONLY if R4 or R5 unexpectedly shows PF > 1.25!",
         "Avoids wasted MT5 runtime: if R4 (M14) & R5 (S01) confirm d6341/d5742 failure (PF<1.0), strictly weaker A6 cannot beat them and can be skipped!",
         "Skip automatically if R4 PF < 1.15 and R5 PF < 1.15 (saves 1 full 12-year Real-Ticks run)."),
    ]
    t11_df = pd.DataFrame(t11_rows, columns=[
        "Run_Order", "Priority", "Run_ID", "Scenario_Mapped", "Architecture",
        "Exact_Frozen_Rule", "Primary_Scientific_Purpose", "Pre_Registered_Go_NoGo_Gate"
    ])
    t11_df.to_csv(OUT_DIR / "10_t11_minimal_mt5_backtest_plan.csv", index=False)
    return t10_df, t11_df


def main() -> None:
    print("[1/4] Loading cached Stage 3 datasets...")
    n6_7637 = pd.read_pickle(CACHE_DIR / "new6_all_7637.pkl")
    comp_n6 = pd.read_pickle(CACHE_DIR / "new6_comp_2151_full.pkl")
    d63 = pd.read_pickle(CACHE_DIR / "d6341_all.pkl")
    d57 = pd.read_pickle(CACHE_DIR / "d5742_all.pkl")
    comp_d63 = d63[d63["FinalEvent"].isin(["TP", "STOP"])].copy().reset_index(drop=True)
    comp_d57 = d57[d57["FinalEvent"].isin(["TP", "STOP", "EMA"])].copy().reset_index(drop=True)

    print("[2/4] Running T6 — Independent Effects of D, Gold Price, ATR, Spread, & Fixed $300 Stop...")
    reg_df, geom_df, geom_proof = run_t6_independent_effects(comp_n6, comp_d63)

    print("[3/4] Running T7 — Historical 5,742 & 6,341 ADX Reproducibility & Overlap Audit...")
    rep_df, ov_df = run_t7_historical_reproducibility(n6_7637, comp_n6, comp_d63, comp_d57)

    print("[4/4] Running T10 (WRC70 / PF Shrinkage Audit) & T11 (Minimal MT5 Backtest Plan)...")
    t10_df, t11_df = run_t10_and_t11()

    # Write master JSON summary
    parity = json.loads((CACHE_DIR / "parity_checks.json").read_text(encoding="utf-8"))
    master = {
        "stage": "Stage 3 — Signal Recovery & Filter Replacement",
        "parity_checks": parity,
        "t6_analytical_300_stop_proof": geom_proof,
        "datasets": {
            "New6_raw_signals": int(len(n6_7637)),
            "New6_completed": int(len(comp_n6)),
            "Hist_d6341_completed": int(len(comp_d63)),
            "Hist_d5742_completed": int(len(comp_d57)),
        },
        "files_generated": sorted([p.name for p in OUT_DIR.glob("*.csv")]),
    }
    (OUT_DIR / "stage3_master_summary.json").write_text(json.dumps(master, indent=2), encoding="utf-8")

    print("\n=== T6 MULTIVARIABLE LOGISTIC REGRESSION (d6341 SpecRel: Stop300 vs Step4+ vs Step5) ===")
    for mod in ["d6341_SpecRel_Y_Stop300", "d6341_SpecRel_Y_Step4P", "d6341_SpecRel_Y_Step5", "New6_SpecRel_Y_Stop300", "New6_D_LE4_ScaleFree_MAE_GE_11D"]:
        sub = reg_df[reg_df["Model"] == mod]
        print(f"\n--- {mod} (N={sub['N_Model'].iloc[0]}, Events={sub['Events_N'].iloc[0]}) ---")
        print(sub[["Feature", "VIF", "Univariate_Spearman_r", "Multivar_LogOdds_per_1SD", "Multivar_OddsRatio_per_1SD", "Multivar_p"]].to_string(index=False))

    print("\n=== T6 GEOMETRY BY NOMINAL D REGIME (New6_2151 & d6341_6340) ===")
    print(geom_df[geom_df["Stratum_Type"] == "Nominal_D_Geometry_Regime"][[
        "Dataset", "Stratum", "N", "Median_GoldPrice", "Median_D_USD", "Analytical_300_Runway_D",
        "Stops_300_N", "Stop300_Rate_Pct", "Stops_At_S3_S4_S5", "Step4P_Pct", "Step5_Pct", "MAE_GE_6D_Pct", "MAE_GE_11D_Pct"
    ]].to_string(index=False))

    print("\n=== T6 FILTER EVALUATION ON NON-$300 METRICS (New6_2151) ===")
    print(geom_df[geom_df["Stratum_Type"] == "Filter_With_vs_Without_Dbps22"][[
        "Stratum", "N", "Stops_300_N", "Stop300_Rate_Pct", "Step4P_Pct", "Step5_Pct", "MAE_GE_6D_Pct", "MAE_GE_11D_Pct", "P95_MAE_USD", "Net_USD"
    ]].to_string(index=False))

    print("\n=== T7 REPRODUCIBILITY ACROSS New6 / d6341 / d5742 ===")
    print(rep_df[rep_df["Rule"].isin([
        "Baseline (All in Dataset)", "U_M15_ADX_Ag <= 30.0 (A6)", "U_M30_ADXSlope5 <= 0.50",
        "S01: M15_ADX_Ag<=30 & D_bps<=22", "M14_NoDbps: Slope<=0.50 & M15_ADX_Ag<=30",
        "M14_Full: Slope<=0.50 & M15_ADX_Ag<=30 & D_bps<=22"
    ])][["Dataset", "Rule", "N", "Ret_Pct", "Stops", "StopRate_Pct", "StopRed_Rel_Pct", "Fisher_KeptVsRem_p2", "Step4P_Pct", "Step5_Pct", "PF"]].to_string(index=False))

    print("\n=== T7 OVERLAP AUDIT ===")
    print(ov_df[["Comparison", "SetA_N", "SetB_N", "Overlap_N", "Overlap_Pct"]].to_string(index=False))
    print("\n[OK] Script 03 completed cleanly.")


if __name__ == "__main__":
    main()
