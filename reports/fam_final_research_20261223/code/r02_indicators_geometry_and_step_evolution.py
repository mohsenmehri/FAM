"""
r02_indicators_geometry_and_step_evolution.py
Covers Tasks 3, 4, and 5:
  - Task 3: Full 6-TF (M1..H4) Indicator & Market Structure Screen (RSI, ADX, DI, EMA, BB, CCI, MACD, Stoch, WPR, ROC, Gann, BOS/CHoCH/OB/Room)
            with STRICT IS (2014-2019) vs OOS (2020-2026) + Holdout (2025-2026) separation, separate BH-FDR, and Frozen-IS predictive lift.
  - Task 4: Complete Divergence Geometry, Pivot Distance, Strength, Angle, Confirmation Lag & Pivot Quality audit (RX_Features + DivergenceCandidates + Sweeps).
  - Task 5: Full Step 1 -> Step 2 -> Step 3 -> Step 4 -> Step 5 mid-flight indicator evolution (PositionOpenDataset 12,882 rows + StepPlacementResearch).
"""
from __future__ import annotations

import pathlib
import warnings
import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.metrics import roc_auc_score, log_loss
from scipy import stats

from r00_common_loader import TFS, bh_fdr, read_smart_csv

warnings.filterwarnings("ignore")


def _fit_logit_controlled(sub: pd.DataFrame, feat_col: str, target_col: str, mean_std_ctrl=None):
    """Fit Target ~ z(Feature) + z(log_D_bps) + z(log_Price). Returns (beta, z, p, model, scalers)."""
    tmp = sub[[feat_col, "D_bps", "FillPrice", target_col]].copy()
    tmp[feat_col] = pd.to_numeric(tmp[feat_col], errors="coerce")
    tmp["log_Dbps"] = np.log(np.clip(tmp["D_bps"].values, 1e-3, None))
    tmp["log_Price"] = np.log(np.clip(tmp["FillPrice"].values, 1.0, None))
    tmp = tmp.replace([np.inf, -np.inf], np.nan).dropna()
    if len(tmp) < 100 or tmp[target_col].sum() < 8 or tmp[feat_col].std() < 1e-12:
        return None
    if mean_std_ctrl is None:
        mu_f, sd_f = float(tmp[feat_col].mean()), float(tmp[feat_col].std())
        mu_d, sd_d = float(tmp["log_Dbps"].mean()), float(tmp["log_Dbps"].std())
        mu_p, sd_p = float(tmp["log_Price"].mean()), float(tmp["log_Price"].std())
    else:
        mu_f, sd_f, mu_d, sd_d, mu_p, sd_p = mean_std_ctrl

    X = pd.DataFrame({
        "const": 1.0,
        "f": np.clip((tmp[feat_col].values - mu_f) / max(sd_f, 1e-9), -6.0, 6.0),
        "d": (tmp["log_Dbps"].values - mu_d) / max(sd_d, 1e-9),
        "p": (tmp["log_Price"].values - mu_p) / max(sd_p, 1e-9),
    })
    y = tmp[target_col].values.astype(float)
    try:
        res = sm.Logit(y, X).fit(disp=False, maxiter=80)
        res_base = sm.Logit(y, X[["const", "d", "p"]]).fit(disp=False, maxiter=80)
        return {
            "n": len(tmp),
            "events": int(y.sum()),
            "beta": float(res.params["f"]),
            "or": float(np.exp(np.clip(res.params["f"], -5, 5))),
            "z": float(res.tvalues["f"]),
            "p": float(res.pvalues["f"]),
            "model_full": res,
            "model_base": res_base,
            "scalers": (mu_f, sd_f, mu_d, sd_d, mu_p, sd_p),
        }
    except Exception:
        return None


def _eval_frozen_is(oos_sub: pd.DataFrame, feat_col: str, target_col: str, is_fit: dict) -> Tuple[float, float]:
    tmp = oos_sub[[feat_col, "D_bps", "FillPrice", target_col]].copy()
    tmp[feat_col] = pd.to_numeric(tmp[feat_col], errors="coerce")
    tmp["log_Dbps"] = np.log(np.clip(tmp["D_bps"].values, 1e-3, None))
    tmp["log_Price"] = np.log(np.clip(tmp["FillPrice"].values, 1.0, None))
    tmp = tmp.replace([np.inf, -np.inf], np.nan).dropna()
    if len(tmp) < 50 or tmp[target_col].nunique() < 2:
        return np.nan, np.nan
    mu_f, sd_f, mu_d, sd_d, mu_p, sd_p = is_fit["scalers"]
    X = pd.DataFrame({
        "const": 1.0,
        "f": np.clip((tmp[feat_col].values - mu_f) / max(sd_f, 1e-9), -6.0, 6.0),
        "d": (tmp["log_Dbps"].values - mu_d) / max(sd_d, 1e-9),
        "p": (tmp["log_Price"].values - mu_p) / max(sd_p, 1e-9),
    })
    y = tmp[target_col].values.astype(float)
    p_full = np.clip(is_fit["model_full"].predict(X).values, 1e-6, 1 - 1e-6)
    p_base = np.clip(is_fit["model_base"].predict(X[["const", "d", "p"]]).values, 1e-6, 1 - 1e-6)
    dll = float(log_loss(y, p_base) - log_loss(y, p_full))  # >0 = improvement
    dauc = float(roc_auc_score(y, p_full) - roc_auc_score(y, p_base))
    return dll, dauc


def _screen_feature_set(df: pd.DataFrame, feature_specs: list[tuple[str, str, str]], targets: list[str]) -> pd.DataFrame:
    is_df = df[df["Year"] <= 2019]
    oos_df = df[df["Year"] >= 2020]
    oos_20_24 = df[(df["Year"] >= 2020) & (df["Year"] <= 2024)]
    hold_25_26 = df[df["Year"] >= 2025]

    all_rows = []
    for target in targets:
        t_rows = []
        for family, tf_tag, col in feature_specs:
            if col not in df.columns:
                continue
            f_is = _fit_logit_controlled(is_df, col, target)
            f_oos = _fit_logit_controlled(oos_df, col, target)
            f_2024 = _fit_logit_controlled(oos_20_24, col, target)
            f_2526 = _fit_logit_controlled(hold_25_26, col, target)
            f_all = _fit_logit_controlled(df, col, target)

            dll, dauc = (np.nan, np.nan)
            if f_is is not None:
                dll, dauc = _eval_frozen_is(oos_df, col, target, f_is)

            sign_match = (
                1 if (f_is is not None and f_oos is not None and np.sign(f_is["beta"]) == np.sign(f_oos["beta"]))
                else (0 if (f_is is not None and f_oos is not None) else np.nan)
            )
            t_rows.append({
                "EvidenceTier": "TIER1_IS_OOS_STATISTICAL_SCREEN",
                "Target": target,
                "Family": family,
                "TF": tf_tag,
                "Feature": col,
                "IS_14_19_Beta": round(f_is["beta"], 4) if f_is else np.nan,
                "IS_14_19_OR": round(f_is["or"], 3) if f_is else np.nan,
                "IS_14_19_p": f_is["p"] if f_is else np.nan,
                "OOS_20_26_Beta": round(f_oos["beta"], 4) if f_oos else np.nan,
                "OOS_20_26_OR": round(f_oos["or"], 3) if f_oos else np.nan,
                "OOS_20_26_p": f_oos["p"] if f_oos else np.nan,
                "OOS_20_24_p": f_2024["p"] if f_2024 else np.nan,
                "Holdout_25_26_Beta": round(f_2526["beta"], 4) if f_2526 else np.nan,
                "Holdout_25_26_p": f_2526["p"] if f_2526 else np.nan,
                "Full_Beta": round(f_all["beta"], 4) if f_all else np.nan,
                "Full_p": f_all["p"] if f_all else np.nan,
                "SignMatch_IS_OOS": sign_match,
                "FrozenIS_OOS_DeltaLogLoss": round(dll, 6) if np.isfinite(dll) else np.nan,
                "FrozenIS_OOS_DeltaAUC": round(dauc, 4) if np.isfinite(dauc) else np.nan,
            })
        tdf = pd.DataFrame(t_rows)
        tdf["IS_14_19_qBH"] = bh_fdr(tdf["IS_14_19_p"].values)
        tdf["OOS_20_26_qBH"] = bh_fdr(tdf["OOS_20_26_p"].values)
        tdf["Holdout_25_26_qBH"] = bh_fdr(tdf["Holdout_25_26_p"].values)
        tdf["Full_qBH"] = bh_fdr(tdf["Full_p"].values)

        # Two-stage conditional BH-FDR: screen IS p < 0.05, then BH-FDR on OOS only for screened features
        screened = tdf["IS_14_19_p"] < 0.05
        tdf["TwoStage_OOS_qBH"] = np.nan
        if screened.sum() > 0:
            tdf.loc[screened, "TwoStage_OOS_qBH"] = bh_fdr(tdf.loc[screened, "OOS_20_26_p"].values)

        def verdict(r):
            if pd.isna(r["IS_14_19_p"]) or pd.isna(r["OOS_20_26_p"]):
                return "INSUFFICIENT_DATA"
            in_is = r["IS_14_19_p"] < 0.05
            rep_oos_uncond = (r["SignMatch_IS_OOS"] == 1) and (r["OOS_20_26_qBH"] < 0.05)
            rep_oos_2stage = (r["SignMatch_IS_OOS"] == 1) and pd.notna(r["TwoStage_OOS_qBH"]) and (r["TwoStage_OOS_qBH"] < 0.05)
            pos_ll = pd.notna(r["FrozenIS_OOS_DeltaLogLoss"]) and (r["FrozenIS_OOS_DeltaLogLoss"] > 0)
            if in_is and rep_oos_uncond and pos_ll:
                return "CONFIRMED_IS_AND_OOS_UNCOND"
            if in_is and rep_oos_2stage and pos_ll:
                return "REPLICATED_TWO_STAGE"
            if (not in_is) and rep_oos_uncond:
                return "OOS_ONLY_NOT_IN_IS"
            if in_is and (not rep_oos_2stage):
                return "REJECTED_IS_ONLY_FAILED_OOS"
            if r["Full_qBH"] < 0.05:
                return "REJECTED_POOLED_ARTIFACT"
            return "REJECTED_NO_EFFECT"

        tdf["ReplicationVerdict"] = tdf.apply(verdict, axis=1)
        all_rows.append(tdf)
    return pd.concat(all_rows, ignore_index=True)


def run_step1_to_step5_evolution(data_root: pathlib.Path, out_dir: pathlib.Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Task 5: Full indicator evolution across Steps 1 -> 2 -> 3 -> 4 -> 5 using PositionOpenDataset (12,882 rows) + StepPlacementResearch."""
    # Identify exact column names in PositionOpenDataset
    pos_hdr = read_smart_csv(data_root / "PositionOpenDataset_XAUUSD.csv").head(0)
    avail = set(pos_hdr.columns)

    wanted_base = [
        "SetupID", "StepNo", "Signal", "FillPrice", "SetupFinalEvent", "SetupFinalStop",
        "SetupMaxStep", "SetupFinalProfit", "TrendAgainstCount", "DI_AgainstCount", "SpreadToLadderD",
    ]
    tf_metrics = [
        "RSI", "ADX", "CCI", "DI_PLUS", "DI_MINUS", "DI_GAP", "ATR", "ATR_PCT_PRICE",
        "EMA200_DIST_ATR", "MACD_HIST", "STOCH_K", "BB_WIDTH_ATR", "BB_POSITION", "WPR",
    ]
    use_cols = [c for c in wanted_base if c in avail]
    for tf in TFS:
        for m in tf_metrics:
            c = f"{tf}_{m}"
            if c in avail:
                use_cols.append(c)

    pos = read_smart_csv(data_root / "PositionOpenDataset_XAUUSD.csv", usecols=use_cols)
    pos["DirSign"] = np.where(pos["Signal"] == "BUY", 1.0, -1.0)
    # Create directional signed versions at every step open (+ = WITH trade, - = AGAINST trade)
    for tf in TFS:
        if f"{tf}_DI_PLUS" in pos.columns and f"{tf}_DI_MINUS" in pos.columns:
            pos[f"{tf}_DI_Signed"] = pos["DirSign"] * (pos[f"{tf}_DI_PLUS"] - pos[f"{tf}_DI_MINUS"])
        if f"{tf}_EMA200_DIST_ATR" in pos.columns:
            pos[f"{tf}_EMA200Dist_Signed"] = pos["DirSign"] * pos[f"{tf}_EMA200_DIST_ATR"]
        if f"{tf}_MACD_HIST" in pos.columns:
            pos[f"{tf}_MACD_Signed"] = pos["DirSign"] * pos[f"{tf}_MACD_HIST"]
        if f"{tf}_CCI" in pos.columns:
            pos[f"{tf}_CCI_Signed"] = pos["DirSign"] * pos[f"{tf}_CCI"]
        if f"{tf}_RSI" in pos.columns:
            pos[f"{tf}_RSI_Signed"] = pos["DirSign"] * (pos[f"{tf}_RSI"] - 50.0)
        if f"{tf}_STOCH_K" in pos.columns:
            pos[f"{tf}_Stoch_Signed"] = pos["DirSign"] * (pos[f"{tf}_STOCH_K"] - 50.0)
        if f"{tf}_BB_POSITION" in pos.columns:
            pos[f"{tf}_BBPos_Signed"] = pos["DirSign"] * (pos[f"{tf}_BB_POSITION"] - 0.5)

    # Merge StepPlacementResearch execution/slippage/time metrics per (SetupID, StepNo)
    sp = read_smart_csv(
        data_root / "StepPlacementResearch_XAUUSD.csv",
        usecols=[
            "SetupID", "StepNo", "AdverseFillVsPlannedATR", "StepGapFromPrevATR",
            "RecoveryToActualBEATR", "MinutesSincePrevStep", "FillBarATRNorm",
            "SweepDepthATR", "CloseBackInsidePriorRange",
        ],
    )
    pos = pos.merge(sp, on=["SetupID", "StepNo"], how="left")

    # Classify each setup outcome cohort cleanly
    pos["Cohort"] = np.where(
        pos["SetupFinalStop"] == 1, "3_STOP_105",
        np.where(pos["SetupMaxStep"] >= 4, "2_DEEP_S4S5_SURVIVOR", "1_CLEAN_WIN_S1_S3"),
    )

    track_cols = [
        "TrendAgainstCount", "DI_AgainstCount", "SpreadToLadderD",
        "AdverseFillVsPlannedATR", "MinutesSincePrevStep", "RecoveryToActualBEATR", "FillBarATRNorm",
    ]
    for tf in TFS:
        for suf in ["ADX", "DI_Signed", "EMA200Dist_Signed", "RSI_Signed", "CCI_Signed", "MACD_Signed", "Stoch_Signed", "BBPos_Signed", "BB_WIDTH_ATR", "ATR_PCT_PRICE"]:
            c = f"{tf}_{suf}"
            if c in pos.columns:
                track_cols.append(c)

    # Table A: Mean & Median of every indicator at Step 1..5 by Outcome Cohort
    evo_rows = []
    for step_no in [1, 2, 3, 4, 5]:
        s_all = pos[pos["StepNo"] == step_no]
        for cohort in ["ALL_AT_STEP", "1_CLEAN_WIN_S1_S3", "2_DEEP_S4S5_SURVIVOR", "3_STOP_105"]:
            sub = s_all if cohort == "ALL_AT_STEP" else s_all[s_all["Cohort"] == cohort]
            if len(sub) == 0:
                continue
            row = {
                "EvidenceTier": "TIER1_REAL_BACKTEST_MIDFLIGHT",
                "StepNo": step_no,
                "Cohort": cohort,
                "N_Positions": len(sub),
            }
            for c in track_cols:
                vals = pd.to_numeric(sub[c], errors="coerce").dropna()
                row[f"{c}_Mean"] = round(float(vals.mean()), 4) if len(vals) else np.nan
            evo_rows.append(row)
    evo_df = pd.DataFrame(evo_rows)
    evo_df.to_csv(out_dir / "07_step1_to_step5_indicator_evolution.csv", index=False)

    # Table B: Paired Within-Setup Deterioration Delta (Step_k - Step_1) comparing Stops vs Survivors!
    step1_ref = pos[pos["StepNo"] == 1].set_index("SetupID")
    delta_rows = []
    key_mid = [
        "TrendAgainstCount", "DI_AgainstCount", "AdverseFillVsPlannedATR", "MinutesSincePrevStep", "RecoveryToActualBEATR",
        "M1_ADX", "M5_ADX", "M15_ADX", "M30_ADX", "H1_ADX", "H4_ADX",
        "M1_DI_Signed", "M5_DI_Signed", "M15_DI_Signed", "M30_DI_Signed", "H1_DI_Signed", "H4_DI_Signed",
        "M1_EMA200Dist_Signed", "M5_EMA200Dist_Signed", "M15_EMA200Dist_Signed", "H1_EMA200Dist_Signed",
        "M5_RSI_Signed", "M15_RSI_Signed", "H1_RSI_Signed",
        "M5_CCI_Signed", "M15_CCI_Signed", "M15_MACD_Signed", "H1_MACD_Signed",
        "M5_Stoch_Signed", "M15_Stoch_Signed", "M5_BBPos_Signed", "M15_BBPos_Signed",
        "M1_BB_WIDTH_ATR", "M5_BB_WIDTH_ATR", "M15_BB_WIDTH_ATR",
    ]
    key_mid = [c for c in key_mid if c in pos.columns]

    for step_k in [2, 3, 4, 5]:
        sk = pos[pos["StepNo"] == step_k].set_index("SetupID")
        common_ids = sk.index.intersection(step1_ref.index)
        sk = sk.loc[common_ids]
        s1 = step1_ref.loc[common_ids]
        is_stop = (sk["SetupFinalStop"] == 1).values
        for col in key_mid:
            v_k = pd.to_numeric(sk[col], errors="coerce")
            v_1 = pd.to_numeric(s1[col], errors="coerce")
            dlt = v_k - v_1
            st_val = v_k[is_stop].dropna()
            sv_val = v_k[~is_stop].dropna()
            st_dlt = dlt[is_stop].dropna()
            sv_dlt = dlt[~is_stop].dropna()
            if len(st_val) < 5 or len(sv_val) < 10:
                continue
            _, p_lvl = stats.mannwhitneyu(st_val, sv_val, alternative="two-sided")
            _, p_dlt = stats.mannwhitneyu(st_dlt, sv_dlt, alternative="two-sided")
            # AUC of single feature at Step k for predicting ultimate Stop among setups reaching Step k
            valid_mask = v_k.notna().values
            auc_k = roc_auc_score(is_stop[valid_mask], v_k.values[valid_mask])
            auc_k = max(auc_k, 1.0 - auc_k)
            delta_rows.append({
                "EvidenceTier": "TIER1_REAL_BACKTEST_MIDFLIGHT",
                "StepNo": step_k,
                "Indicator": col,
                "N_Stops_AtStep": len(st_val),
                "N_Survivors_AtStep": len(sv_val),
                "Stop_Mean_AtStep": round(float(st_val.mean()), 4),
                "Survivor_Mean_AtStep": round(float(sv_val.mean()), 4),
                "Diff_StopMinusSurv_AtStep": round(float(st_val.mean() - sv_val.mean()), 4),
                "Stop_Delta_From_S1": round(float(st_dlt.mean()), 4),
                "Survivor_Delta_From_S1": round(float(sv_dlt.mean()), 4),
                "MWU_p_Level": float(p_lvl),
                "MWU_p_DeltaFromS1": float(p_dlt),
                "SingleFeature_StopAUC_AtStep": round(float(auc_k), 4),
            })
    delta_df = pd.DataFrame(delta_rows)
    delta_df["MWU_qBH_Level"] = bh_fdr(delta_df["MWU_p_Level"].values)
    delta_df["MWU_qBH_DeltaFromS1"] = bh_fdr(delta_df["MWU_p_DeltaFromS1"].values)
    delta_df.to_csv(out_dir / "07b_midflight_deterioration_stop_vs_survivor.csv", index=False)
    return evo_df, delta_df


def run_indicators_geometry_and_evolution(df: pd.DataFrame, data_root: pathlib.Path, out_dir: pathlib.Path) -> dict:
    # Task 3 feature catalog: ALL 6 TFs x ALL indicator families + Gann + Market Structure
    t3_specs = []
    per_tf_families = [
        ("RSI", "RSI_Signed"),
        ("ADX", "ADX"),
        ("DI", "DI_Signed"),
        ("DI", "DI_Aligned"),
        ("EMA", "EMA200Dist_Signed"),
        ("EMA", "EMA20Slope_Signed"),
        ("EMA", "EMA200Slope_Signed"),
        ("EMA", "EMAGap2050_Signed"),
        ("EMA", "EMAGap50200_Signed"),
        ("EMA", "EMACompressionATR"),
        ("Bollinger", "BB_Width_ATR"),
        ("Bollinger", "BBPos_Signed"),
        ("CCI", "CCI_Signed"),
        ("MACD", "MACD_Hist_Signed"),
        ("MACD", "MACD_Main_Signed"),
        ("Stochastic", "Stoch_Signed"),
        ("WPR", "WPR"),
        ("Momentum_ROC", "ROC5_Signed"),
        ("Volatility", "ATRRegime"),
        ("Gann", "Gann_Aligned"),
        ("Gann", "Gann_Dist1x1_Signed"),
    ]
    for tf in TFS:
        for fam, suf in per_tf_families:
            col = f"Gann_{tf}_Aligned" if suf == "Gann_Aligned" else (
                f"Gann_{tf}_Dist1x1_Signed" if suf == "Gann_Dist1x1_Signed" else f"{tf}_{suf}"
            )
            t3_specs.append((fam, tf, col))

    # Cross-TF Aggregates & Market Structure
    agg_specs = [
        ("MTF_Aggregate", "ALL6", "TrendAgainstCount"),
        ("MTF_Aggregate", "ALL6", "TrendWithCount"),
        ("MTF_Aggregate", "ALL6", "DI_AgainstCount"),
        ("MTF_Aggregate", "ALL6", "DI_WithCount"),
        ("MTF_Aggregate", "ALL6", "MTFEMA200Align"),
        ("MTF_Aggregate", "ALL6", "MTFDIAlign"),
        ("Gann", "ALL6", "Gann_Aligned_Count"),
        ("Gann", "ALL6", "Gann_Against_Count"),
        ("Gann", "ALL6", "Gann_FanAligned_Count"),
        ("MarketStructure", "M1", "BreakOfStructureFlag"),
        ("MarketStructure", "M1", "ChangeOfCharacterFlag"),
        ("MarketStructure", "M1", "StructureEventDirectionMatch"),
        ("MarketStructure", "M1", "BOSBreakDistanceATR"),
        ("MarketStructure", "M1", "RangePositionSinceBOS"),
        ("MarketStructure", "M1", "OBInTol"),
        ("MarketStructure", "H1", "RoomAgainstATR_H1"),
        ("MarketStructure", "H1", "RoomWithATR_H1"),
        ("MarketStructure", "H4", "RoomAgainstATR_H4"),
        ("MarketStructure", "H4", "RoomWithATR_H4"),
        ("Execution_Spread", "M1", "SpreadToLadderD"),
        ("Execution_Spread", "M1", "SpreadATRNorm"),
        ("Candle_Action", "M1", "SignalCLV"),
        ("Candle_Action", "M1", "SignalBodyRatio"),
        ("Candle_Action", "M1", "CandleATRNorm"),
    ]
    t3_specs.extend(agg_specs)

    t3_df = _screen_feature_set(df, t3_specs, ["IsStep4Plus", "IsStep5", "IsStop"])
    t3_df.to_csv(out_dir / "05_mtf_6tf_indicators_is_oos_fdr.csv", index=False)

    # Task 4: Complete Divergence Geometry & Pivot Quality Screen
    t4_specs = [
        ("Pivot_Distance", "M1", "DivGap12"),
        ("Pivot_Distance", "M1", "DivGap23"),
        ("Pivot_Distance", "M1", "DivSpan"),
        ("Pivot_Distance", "M1", "DivGapRatio"),
        ("Pivot_Distance", "M1", "GapSymmetry"),
        ("Div_Strength", "M1", "PriceDivStrength"),
        ("Div_Strength", "M1", "RSIDivStrength"),
        ("Div_Strength", "M1", "DC_RSISpread"),
        ("Div_Strength", "M1", "PriceSpreadATR4"),
        ("Div_Strength", "M1", "PriceSpreadATR14"),
        ("Div_Angle_Slope", "M1", "DivPriceSlope"),
        ("Div_Angle_Slope", "M1", "DivRSISlope"),
        ("Div_Angle_Slope", "M1", "DivergenceAngle"),
        ("Confirmation_Lag", "M1", "ConfirmationAfterP3"),
        ("Confirmation_Lag", "M1", "RSIReclaimAfterP3"),
        ("Confirmation_Lag", "M1", "BarsSinceSignal"),
        ("Confirmation_Lag", "M1", "RSILag1"),
        ("Confirmation_Lag", "M1", "RSILag2"),
        ("Confirmation_Lag", "M1", "RSILag3"),
        ("Pivot_Quality", "M1", "PromP1ATR14"),
        ("Pivot_Quality", "M1", "PromP2ATR14"),
        ("Pivot_Quality", "M1", "PromP3ATR14"),
        ("Pivot_Quality", "M1", "MinPromATR14"),
        ("Pivot_Quality", "M1", "LineClearPass"),
        ("Pivot_Quality", "M1", "LegacyZonePass"),
        ("Pivot_Quality", "M1", "QualityScore"),
        ("Pivot_Quality", "M1", "PriceScore"),
        ("Pivot_Quality", "M1", "RSIScore"),
        ("Pivot_Quality", "M1", "ProminenceScore"),
        ("Pivot_Quality", "M1", "SymmetryScore"),
        ("Pivot_Quality", "M1", "ZoneScore"),
        ("Liquidity_Sweep", "M1", "AdverseFillVsPlannedATR"),
        ("Liquidity_Sweep", "M1", "SweepDepthATR"),
        ("Liquidity_Sweep", "M1", "CloseBackInsidePriorRange"),
        ("Liquidity_Sweep", "M1", "SweepRejectionWickRatio"),
        ("Liquidity_Sweep", "M1", "FillBarTickVolumeZ20"),
    ]
    t4_df = _screen_feature_set(df, t4_specs, ["IsStep4Plus", "IsStep5", "IsStop"])
    t4_df.to_csv(out_dir / "06_divergence_geometry_is_oos_fdr.csv", index=False)

    # Task 5: Step 1 -> Step 5 Evolution
    evo_df, delta_df = run_step1_to_step5_evolution(data_root, out_dir)
    return {"t3": t3_df, "t4": t4_df, "evo": evo_df, "delta": delta_df}


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from r00_common_loader import build_or_load_master

    data_root = pathlib.Path("/tmp/fam_new_backtest/extracted/Files")
    cache_dir = pathlib.Path("/tmp/fam_final_research_build/cache")
    out_dir = pathlib.Path("/tmp/fam_final_research_build/results")
    df, _ = build_or_load_master(data_root, cache_dir)
    res = run_indicators_geometry_and_evolution(df, data_root, out_dir)

    print("=== TASK 3 (6-TF INDICATORS): VERDICT CROSSTAB ===")
    print(pd.crosstab(res["t3"]["Target"], res["t3"]["ReplicationVerdict"]).to_string())
    print("\n=== TASK 3 CONFIRMED/REPLICATED FEATURES (IsStep4Plus) ===")
    c4 = res["t3"][(res["t3"]["Target"]=="IsStep4Plus") & (res["t3"]["ReplicationVerdict"].isin(["CONFIRMED_IS_AND_OOS_UNCOND","REPLICATED_TWO_STAGE"]))].sort_values("OOS_20_26_p")
    print(c4[["Family","TF","Feature","IS_14_19_Beta","IS_14_19_p","OOS_20_26_Beta","OOS_20_26_p","OOS_20_26_qBH","Holdout_25_26_p","FrozenIS_OOS_DeltaAUC","ReplicationVerdict"]].head(25).to_string(index=False))

    print("\n=== TASK 3 CONFIRMED/REPLICATED FEATURES (IsStop) ===")
    cs = res["t3"][(res["t3"]["Target"]=="IsStop") & (res["t3"]["ReplicationVerdict"].isin(["CONFIRMED_IS_AND_OOS_UNCOND","REPLICATED_TWO_STAGE"]))].sort_values("OOS_20_26_p")
    print(cs[["Family","TF","Feature","IS_14_19_Beta","IS_14_19_p","OOS_20_26_Beta","OOS_20_26_p","OOS_20_26_qBH","Holdout_25_26_p","FrozenIS_OOS_DeltaAUC","ReplicationVerdict"]].head(15).to_string(index=False))

    print("\n=== TASK 4 (DIVERGENCE GEOMETRY): VERDICT CROSSTAB ===")
    print(pd.crosstab(res["t4"]["Target"], res["t4"]["ReplicationVerdict"]).to_string())
    print("\n=== TASK 4 TOP FEATURES (p<0.05 in IS or OOS) ===")
    g4 = res["t4"][(res["t4"]["Target"]=="IsStep4Plus") & ((res["t4"]["IS_14_19_p"]<0.05) | (res["t4"]["OOS_20_26_p"]<0.05))].sort_values("OOS_20_26_p")
    print(g4[["Family","Feature","IS_14_19_Beta","IS_14_19_p","OOS_20_26_Beta","OOS_20_26_p","OOS_20_26_qBH","FrozenIS_OOS_DeltaAUC","ReplicationVerdict"]].to_string(index=False))

    print("\n=== TASK 5 (MID-FLIGHT STEP 3 & STEP 4 TOP STOP PREDICTORS) ===")
    d34 = res["delta"][res["delta"]["StepNo"].isin([2, 3, 4])].sort_values(["StepNo", "SingleFeature_StopAUC_AtStep"], ascending=[True, False])
    for sk in [2, 3, 4]:
        print(f"\n-- Top 8 Stop Predictors at Step {sk} --")
        print(d34[d34["StepNo"]==sk][["Indicator","Stop_Mean_AtStep","Survivor_Mean_AtStep","Stop_Delta_From_S1","Survivor_Delta_From_S1","MWU_qBH_Level","SingleFeature_StopAUC_AtStep"]].head(8).to_string(index=False))
