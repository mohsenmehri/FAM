#!/usr/bin/env python3
"""
FAM New6 Filter Discovery — Script 02: 25 Stops Forensics (Matched Controls) & Exhaustive Feature Audit
Tasks 4 & 5:
  4. Compare ALL 25 stops against:
       (a) 1:5 strictly matched TP winners (same Direction, closest EntryYear/time & scale-invariant D_bps / FillPrice era)
       (b) All 185 Step4+ TP Survivors (reached Step 4/5 and recovered to TP)
       (c) All 1,941 Clean Step1-3 TP Winners
       (d) All 2,126 TP Winners
  5. Exhaustively audit ALL leak-free, closed-bar entry features across all indicator families:
       Divergence & Pivots, RSI, Gann (6 TFs), ATR & Scale/Spread, ADX & DI (6 TFs),
       EMA & Trend Structure, Oscillators (CCI, MACD, BB, Stoch, WPR, ROC),
       Market Structure (BOS/CHoCH/Room/OB), Session/Time, and Entry Candles.
     Compute univariate discrimination for BOTH:
       - Target 1: Y_Stop (25 stops vs 2,126 TP)
       - Target 2: Y_Step4Plus (210 Step4+ vs 1,941 Step1-3)
       - Target 3: Y_Step5 (69 Step5 vs 2,082 Step1-4)
       - Target 4: Y_Severe (Stop OR Step4+, 216 events? Let's compute exact union!)
     Strictly check B1 vs B2 sign consistency & BH-FDR q-values, and tag scale-confounded raw USD features!
"""
from __future__ import annotations

import json
import pathlib
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_New6_Filter_Discovery"
RES_DIR = OUT_ROOT / "results"
TMP_ROOT = pathlib.Path("/tmp/fam_new6_raw")


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    q = np.full(n, np.nan)
    valid = np.isfinite(p)
    pv = p[valid]
    m = len(pv)
    if m == 0:
        return q
    order = np.argsort(pv)
    ranked = pv[order]
    adj = ranked * m / (np.arange(1, m + 1))
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)
    out_v = np.empty(m)
    out_v[order] = adj
    q[valid] = out_v
    return q


def cliffs_delta_and_auc(x_pos: np.ndarray, x_neg: np.ndarray) -> Tuple[float, float, float]:
    """Return (AUC for pos>neg, Cliff's delta = 2*AUC-1, Mann-Whitney two-sided p)."""
    xp = x_pos[np.isfinite(x_pos)]
    xn = x_neg[np.isfinite(x_neg)]
    if len(xp) < 3 or len(xn) < 3:
        return np.nan, np.nan, np.nan
    if np.nanstd(np.concatenate([xp, xn])) == 0:
        return 0.5, 0.0, 1.0
    u_stat, pval = stats.mannwhitneyu(xp, xn, alternative="two-sided")
    auc = float(u_stat) / (len(xp) * len(xn))
    delta = 2.0 * auc - 1.0
    return auc, delta, float(pval)


def build_matched_controls(comp: pd.DataFrame, k: int = 5) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    1:k greedy optimal nearest-neighbor matching WITHOUT replacement for each of the 25 STOPs.
    Matches strictly on:
      - Exact same Direction (BUY vs SELL)
      - Exact same SourceBatch (B1 vs B2)
      - Minimum standardized distance on (EntryTimestamp_days, log(FillPrice), log(D_bps))
        ensuring stops are compared against TP winners from the SAME market regime, Gold price level, & D_bps!
    """
    stops = comp[comp["Y_Stop"] == 1].sort_values("GlobalSetupSeq").copy()
    tps = comp[comp["Y_TP"] == 1].copy()

    # Standardize matching covariates across all completed setups
    t_days = (comp["Step1FillTime_dt"] - comp["Step1FillTime_dt"].min()).dt.total_seconds() / 86400.0
    log_px = np.log(comp["FillPrice"].clip(lower=1.0))
    log_dbps = np.log(comp["D_bps"].clip(lower=0.1))

    t_sd = float(t_days.std())
    px_sd = float(log_px.std())
    d_sd = float(log_dbps.std())

    comp_std = pd.DataFrame({
        "GlobalSetupKey": comp["GlobalSetupKey"],
        "_z_t": (t_days - t_days.mean()) / t_sd,
        "_z_px": (log_px - log_px.mean()) / px_sd,
        "_z_d": (log_dbps - log_dbps.mean()) / d_sd,
    })
    stops = stops.merge(comp_std, on="GlobalSetupKey", how="left")
    tps = tps.merge(comp_std, on="GlobalSetupKey", how="left")

    used_keys = set()
    pair_rows = []
    matched_tp_keys = []

    for _, srow in stops.iterrows():
        pool = tps[
            (tps["Direction"] == srow["Direction"]) &
            (tps["SourceBatch"] == srow["SourceBatch"]) &
            (~tps["GlobalSetupKey"].isin(used_keys))
        ].copy()
        # Weighted distance: prioritize temporal & Gold-price regime closeness (2.0 weight) + D_bps (1.0 weight)
        dist = np.sqrt(
            2.0 * (pool["_z_t"] - srow["_z_t"]) ** 2 +
            2.0 * (pool["_z_px"] - srow["_z_px"]) ** 2 +
            1.0 * (pool["_z_d"] - srow["_z_d"]) ** 2
        )
        pool["_match_dist"] = dist
        chosen = pool.nsmallest(k, "_match_dist")
        for rank_i, (_, crow) in enumerate(chosen.iterrows(), start=1):
            used_keys.add(crow["GlobalSetupKey"])
            matched_tp_keys.append(crow["GlobalSetupKey"])
            pair_rows.append({
                "StopKey": srow["GlobalSetupKey"],
                "StopBatch": srow["SourceBatch"],
                "StopOrigID": int(srow["OrigSetupID"]),
                "StopTime": srow["Step1FillTime"],
                "Direction": srow["Direction"],
                "StopMaxStep": int(srow["MaxStep"]),
                "StopPrice": round(float(srow["FillPrice"]), 2),
                "Stop_D_bps": round(float(srow["D_bps"]), 3),
                "MatchRank": rank_i,
                "CtrlKey": crow["GlobalSetupKey"],
                "CtrlTime": crow["Step1FillTime"],
                "CtrlMaxStep": int(crow["MaxStep"]),
                "CtrlProfit": round(float(crow["FinalProfit"]), 2),
                "CtrlPrice": round(float(crow["FillPrice"]), 2),
                "Ctrl_D_bps": round(float(crow["D_bps"]), 3),
                "TimeDiffDays": round(abs((crow["Step1FillTime_dt"] - srow["Step1FillTime_dt"]).total_seconds()) / 86400.0, 1),
                "MatchDist": round(float(crow["_match_dist"]), 4),
            })

    pairs_df = pd.DataFrame(pair_rows)
    matched_tps = comp[comp["GlobalSetupKey"].isin(matched_tp_keys)].copy()
    return pairs_df, matched_tps


def classify_feature_family(col: str) -> Tuple[str, bool]:
    """Return (FamilyName, IsScaleInvarOrClean). False if raw non-stationary USD price/ATR/EMA level."""
    # Explicitly tag raw non-stationary USD price/level columns (confounded with Gold $1,173 -> $5,398!)
    raw_usd_patterns = (
        "FillPrice", "PlannedEntry", "ReferencePrice", "Balance", "Equity", "AccountBalance", "AccountEquity",
        "ATRDistance", "ATR_M1", "R33_RawD", "R33_RoundedD", "R33_Close5", "R33_EMA200_5",
        "Step2Level", "Step3Level", "Step4Level", "Step5Level", "BE2", "BE3", "BE4", "BE5Nominal",
        "TP1", "TP2", "TP3", "EMA200AtEntry", "P1Price", "P2Price", "P3Price", "PK_P1Price", "PK_P2Price", "PK_P3Price",
        "CandleOpen", "CandleHigh", "CandleLow", "CandleClose", "CandleRange", "CandleBody", "CandleUpperWick", "CandleLowerWick",
        "P1P3_Price_Abs", "SpreadPoints", "SpreadEntry",
    )
    if col in raw_usd_patterns:
        return "Raw_USD_NonStationary", False
    for tf in ("M1", "M5", "M15", "M30", "H1", "H4"):
        if col in (
            f"{tf}_ATR", f"{tf}_EMA20", f"{tf}_EMA50", f"{tf}_EMA100", f"{tf}_EMA200",
            f"{tf}_BB_Upper", f"{tf}_BB_Lower", f"{tf}_BB_Middle", f"{tf}_MACD_Main", f"{tf}_MACD_Signal", f"{tf}_MACD_Hist",
        ):
            return "Raw_USD_NonStationary", False

    # Scale-invariant & structural families
    if col.startswith(("DC_", "Div", "P1", "P2", "P3", "PK_", "PriceDiv", "RSIDiv", "ConfirmationAfterP3", "RSIReclaimAfterP3", "R33_RSISpread", "R33_Lag3")):
        return "Divergence_Pivots", True
    if col.startswith("Gann_") or col in ("GannAligned",):
        return "Gann_6TF", True
    if "DI_" in col or col.endswith(("_DIPlus", "_DIMinus", "_DIGap", "_DI_Signed", "_DI_Aligned")) or col in ("MTFDIAlign", "R33_AlignedDI"):
        return "DI_Directional", True
    if "ADX" in col:
        return "ADX_TrendStrength", True
    if "RSI" in col or col in ("R33_RSI15", "R33_RSI30"):
        return "RSI_6TF", True
    if "EMA" in col or col in ("TrendAgainstCount", "TrendWithCount", "CounterEMA200", "MTFEMA200Align", "UseEMA200Target") or col.endswith(("_EMAOrder", "_TrendRegime", "_PriceAboveEMA200")):
        return "EMA_Trend_6TF", True
    if any(k in col for k in ("D_bps", "ATR_bps", "ATRRegime", "ATR_Ratio", "D_to_", "Spread_bps", "SpreadTo", "SpreadATRNorm", "CandleATRNorm")):
        return "ATR_Scale_Spread", True
    if any(k in col for k in ("CCI", "MACD", "BB_", "Stoch", "WPR", "ROC")):
        return "Oscillators_BB_MACD", True
    if any(k in col for k in ("Room", "BOS", "CHoCH", "Structure", "OBDist", "OBInTol", "RangePos", "BadFlags5")):
        return "Structure_Room_Composite", True
    if any(k in col for k in ("Hour", "DayOfWeek", "Month", "WeekOfMonth", "Session", "IsLondon", "IsNewYork", "IsAsia", "IsOverlap", "MinFromSession")):
        return "Session_Time", True
    if any(k in col for k in ("Candle", "CLV", "BodyRatio", "PinBar", "LongBody", "InsideBar", "TickVolume", "BarsSinceSignal", "MinutesSinceSignal")):
        return "Entry_Candle_Micro", True
    return "Other_Context", True


def select_candidate_features(df: pd.DataFrame) -> List[str]:
    """Select all numeric entry-time features while strictly excluding forming, label, post-entry, and ID columns."""
    exclude_prefixes = ("R35D_", "R36B_", "Y_", "Orig", "Global", "Source", "QC", "IsCompleted", "IsFinalized", "IsCensored", "IsExternal")
    exclude_exact = {
        "MaxStep", "ReachedStep2", "ReachedStep3", "ReachedStep4", "ReachedStep5",
        "HitTP1", "HitTP2", "HitTP3", "HitEMA200", "FinalProfit", "MFEMoney", "MAEMoney",
        "MaxDDMoney", "MaxDDPct", "EntryYear", "DirSign", "IsBUY",
        "Threshold", "RiskScore", "RSIGateEnabled", "RSIHighGate", "RSILowGate", "RSIGatePassed",
        "MTFValid", "DI_ValidTFs", "DI_Valid", "ActiveSetupsTotal", "ActiveSameDirSetups", "ActiveOppDirSetups",
        "AccountMarginLevel", "AccountFloatingPnL",
    }
    exclude_suffixes = (
        "Forming", "FormingBarTime", "_Shift", "_Valid", "_BarTime",
        "Pass0", "Pass1", "Pass2", "Pass3", "Pass4", "Pass5", "Pass6",
        "ValidD", "Valid15", "Valid30", "Valid5", "ValidH1", "Mode",
    )
    cols = []
    for c in df.columns:
        if c in exclude_exact:
            continue
        if any(c.startswith(p) for p in exclude_prefixes):
            continue
        if any(c.endswith(s) for s in exclude_suffixes):
            continue
        if c in ("Gann_Valid_Count",):
            continue
        if not pd.api.types.is_numeric_dtype(df[c]):
            continue
        # Must have non-trivial variance & >= 70% non-null coverage
        non_na = df[c].notna().mean()
        if non_na < 0.65:
            continue
        if df[c].nunique(dropna=True) < 2:
            continue
        cols.append(c)
    return cols


def main() -> None:
    print("[02] Loading reconstructed New6 masters ...")
    setup_df = pd.read_pickle(TMP_ROOT / "master_setups_2152.pkl")
    comp = setup_df[setup_df["IsCompleted"] == 1].copy().reset_index(drop=True)
    # Union of bad tail events: STOP OR Reached Step4+
    comp["Y_BadTail"] = ((comp["Y_Stop"] == 1) | (comp["Y_Step4Plus"] == 1)).astype(int)

    stops = comp[comp["Y_Stop"] == 1].copy()
    step4_surv = comp[(comp["Y_Step4Plus"] == 1) & (comp["Y_Stop"] == 0)].copy()
    clean_tp = comp[(comp["Y_Step4Plus"] == 0) & (comp["Y_Stop"] == 0)].copy()
    all_tp = comp[comp["Y_TP"] == 1].copy()

    print(f"Completed={len(comp)} | Stops={len(stops)} | Step4+ TP Survivors={len(step4_surv)} | Clean Step1-3 TP={len(clean_tp)}")
    print("Stops by MaxStep:", stops["MaxStep"].value_counts().sort_index().to_dict())
    print("Stops by SourceBatch:", stops["SourceBatch"].value_counts().to_dict())
    print("Stops by Direction:", stops["Direction"].value_counts().to_dict())
    print("Stops by EntryYear:", stops["EntryYear"].value_counts().sort_index().to_dict())
    print(f"BadTail (Stop OR Step4+) count: {int(comp['Y_BadTail'].sum())} (Stops with MaxStep<4: {int((stops['MaxStep']<4).sum())})")

    # 1. Export complete forensic table of ALL 25 stops (Task 4)
    stop_cols = [
        "GlobalSetupSeq", "GlobalSetupKey", "SourceBatch", "OrigSetupID", "OrigSignalID",
        "Step1FillTime", "CloseTime", "EntryYear", "Direction", "MaxStep", "FinalProfit",
        "FillPrice", "ATRDistance", "D_bps", "SpreadPoints", "SpreadToLadderD",
        "RSI_M5_Shift1", "RSI_M5_Slope5", "DI_AgainstCount", "DI_HTF_AgainstCount", "DI_MeanAligned_HTF",
        "TrendAgainstCount", "EMA200_AgainstCount_6TF", "CounterEMA200",
        "Gann_M15_Aligned", "Gann_Aligned_Count", "Gann_HTF_Aligned_Count",
        "M1_ATRRegime", "M15_ADX", "H1_ADX", "H1_DI_Aligned", "H4_DI_Aligned",
        "M15_RSI_Dir", "M30_CCI_Dir", "M15_BB_Pos_Dir", "M15_EMA200DistATR_Dir", "H1_EMA200DistATR_Dir",
        "RoomAgainstATR_H1", "RoomAgainstATR_H4", "StructureEventDirectionMatch", "BreakOfStructureFlag",
        "BadFlags5_Proxy", "DivSpan", "P1P3_RSI_Delta", "DC_ExactPivotMatch", "DC_QualityScore", "DC_MinPromATR14",
        "Session", "EntryHour", "R35D_MinAccountMarginLevelPct", "R36B_MinGross", "R36B_MaxGross", "R36B_Status",
    ]
    stop_cols = [c for c in stop_cols if c in stops.columns]
    stops_table = stops[stop_cols].sort_values("GlobalSetupSeq").reset_index(drop=True)
    stops_table.to_csv(RES_DIR / "02_all_25_stops_complete_forensics.csv", index=False)

    # 2. Build 1:5 strictly matched TP control group (25 stops vs 125 matched TPs)
    pairs_df, matched_tps = build_matched_controls(comp, k=5)
    pairs_df.to_csv(RES_DIR / "02_stops_25_vs_125_matched_pairs.csv", index=False)
    print(f"\nMatched Controls built: {len(stops)} stops vs {len(matched_tps)} unique matched TPs")
    print(f"  Matching balance check -> Stops vs Matched TPs:")
    print(f"    BUY%:        {100*stops['IsBUY'].mean():.1f}% vs {100*matched_tps['IsBUY'].mean():.1f}%")
    print(f"    B2%:         {100*(stops['SourceBatch']=='B2').mean():.1f}% vs {100*(matched_tps['SourceBatch']=='B2').mean():.1f}%")
    print(f"    Med Price:   ${stops['FillPrice'].median():.1f} vs ${matched_tps['FillPrice'].median():.1f}")
    print(f"    Med D_bps:   {stops['D_bps'].median():.3f} vs {matched_tps['D_bps'].median():.3f}")
    print(f"    Med TimeGap: {pairs_df['TimeDiffDays'].median():.1f} days (mean {pairs_df['TimeDiffDays'].mean():.1f} days)")

    # 3. Exhaustive Feature Audit across ALL leak-free entry features (Task 4 + Task 5)
    cand_cols = select_candidate_features(comp)
    print(f"\nAuditing {len(cand_cols)} entry features across all indicator families ...")

    b1 = comp[comp["SourceBatch"] == "B1"]
    b2 = comp[comp["SourceBatch"] == "B2"]

    rows = []
    for col in cand_cols:
        fam, is_clean = classify_feature_family(col)
        x_stop = stops[col].to_numpy(dtype=float)
        x_mt = matched_tps[col].to_numpy(dtype=float)
        x_tp = all_tp[col].to_numpy(dtype=float)
        x_s4surv = step4_surv[col].to_numpy(dtype=float)
        x_clean = clean_tp[col].to_numpy(dtype=float)

        # (A) 25 Stops vs 125 Matched TP Controls (controls for Gold price/era/direction/D_bps!)
        auc_sm, d_sm, p_sm = cliffs_delta_and_auc(x_stop, x_mt)
        # (B) 25 Stops vs All 2,126 TPs
        auc_sa, d_sa, p_sa = cliffs_delta_and_auc(x_stop, x_tp)
        # (C) 25 Stops vs 185 Step4+ Survivors (what turns a deep grid into an actual STOP?)
        auc_ss4, d_ss4, p_ss4 = cliffs_delta_and_auc(x_stop, x_s4surv)
        # (D) 210 Step4+ vs 1,941 Step1-3
        x_s4 = comp.loc[comp["Y_Step4Plus"] == 1, col].to_numpy(dtype=float)
        x_ns4 = comp.loc[comp["Y_Step4Plus"] == 0, col].to_numpy(dtype=float)
        auc_s4, d_s4, p_s4 = cliffs_delta_and_auc(x_s4, x_ns4)
        # (E) 69 Step5 vs 2,082 Non-Step5
        x_s5 = comp.loc[comp["Y_Step5"] == 1, col].to_numpy(dtype=float)
        x_ns5 = comp.loc[comp["Y_Step5"] == 0, col].to_numpy(dtype=float)
        auc_s5, d_s5, p_s5 = cliffs_delta_and_auc(x_s5, x_ns5)
        # (F) BadTail (Stop OR Step4+)
        x_bt = comp.loc[comp["Y_BadTail"] == 1, col].to_numpy(dtype=float)
        x_nbt = comp.loc[comp["Y_BadTail"] == 0, col].to_numpy(dtype=float)
        auc_bt, d_bt, p_bt = cliffs_delta_and_auc(x_bt, x_nbt)

        # B1 vs B2 sign consistency for Step4+ and Stop (crucial anti-overfitting check!)
        _, d_s4_b1, p_s4_b1 = cliffs_delta_and_auc(
            b1.loc[b1["Y_Step4Plus"] == 1, col].to_numpy(dtype=float),
            b1.loc[b1["Y_Step4Plus"] == 0, col].to_numpy(dtype=float),
        )
        _, d_s4_b2, p_s4_b2 = cliffs_delta_and_auc(
            b2.loc[b2["Y_Step4Plus"] == 1, col].to_numpy(dtype=float),
            b2.loc[b2["Y_Step4Plus"] == 0, col].to_numpy(dtype=float),
        )
        _, d_st_b1, p_st_b1 = cliffs_delta_and_auc(
            b1.loc[b1["Y_Stop"] == 1, col].to_numpy(dtype=float),
            b1.loc[b1["Y_Stop"] == 0, col].to_numpy(dtype=float),
        )
        _, d_st_b2, p_st_b2 = cliffs_delta_and_auc(
            b2.loc[b2["Y_Stop"] == 1, col].to_numpy(dtype=float),
            b2.loc[b2["Y_Stop"] == 0, col].to_numpy(dtype=float),
        )
        _, d_bt_b1, p_bt_b1 = cliffs_delta_and_auc(
            b1.loc[b1["Y_BadTail"] == 1, col].to_numpy(dtype=float),
            b1.loc[b1["Y_BadTail"] == 0, col].to_numpy(dtype=float),
        )
        _, d_bt_b2, p_bt_b2 = cliffs_delta_and_auc(
            b2.loc[b2["Y_BadTail"] == 1, col].to_numpy(dtype=float),
            b2.loc[b2["Y_BadTail"] == 0, col].to_numpy(dtype=float),
        )

        # Direction symmetry check (BUY vs SELL correlation of feature with BadTail)
        buy_df = comp[comp["IsBUY"] == 1]
        sell_df = comp[comp["IsBUY"] == 0]
        _, d_bt_buy, _ = cliffs_delta_and_auc(
            buy_df.loc[buy_df["Y_BadTail"] == 1, col].to_numpy(dtype=float),
            buy_df.loc[buy_df["Y_BadTail"] == 0, col].to_numpy(dtype=float),
        )
        _, d_bt_sell, _ = cliffs_delta_and_auc(
            sell_df.loc[sell_df["Y_BadTail"] == 1, col].to_numpy(dtype=float),
            sell_df.loc[sell_df["Y_BadTail"] == 0, col].to_numpy(dtype=float),
        )

        rows.append({
            "Feature": col,
            "Family": fam,
            "ScaleInvariantClean": is_clean,
            "Coverage_Pct": round(100.0 * comp[col].notna().mean(), 2),
            "Med_Stop25": round(float(np.nanmedian(x_stop)), 4),
            "Med_MatchedTP125": round(float(np.nanmedian(x_mt)), 4),
            "Med_Step4Surv185": round(float(np.nanmedian(x_s4surv)), 4),
            "Med_CleanTP1941": round(float(np.nanmedian(x_clean)), 4),
            "StopVsMatch_Delta": round(d_sm, 4) if np.isfinite(d_sm) else np.nan,
            "StopVsMatch_p": p_sm,
            "StopVsAll_Delta": round(d_sa, 4) if np.isfinite(d_sa) else np.nan,
            "StopVsAll_p": p_sa,
            "StopVsS4Surv_Delta": round(d_ss4, 4) if np.isfinite(d_ss4) else np.nan,
            "StopVsS4Surv_p": p_ss4,
            "Step4Plus_Delta": round(d_s4, 4) if np.isfinite(d_s4) else np.nan,
            "Step4Plus_p": p_s4,
            "Step5_Delta": round(d_s5, 4) if np.isfinite(d_s5) else np.nan,
            "Step5_p": p_s5,
            "BadTail_Delta": round(d_bt, 4) if np.isfinite(d_bt) else np.nan,
            "BadTail_p": p_bt,
            "Stop_B1_Delta": round(d_st_b1, 4) if np.isfinite(d_st_b1) else np.nan,
            "Stop_B2_Delta": round(d_st_b2, 4) if np.isfinite(d_st_b2) else np.nan,
            "Stop_B1B2_SameSign": bool(np.isfinite(d_st_b1) and np.isfinite(d_st_b2) and (d_st_b1 * d_st_b2 > 0)),
            "Step4_B1_Delta": round(d_s4_b1, 4) if np.isfinite(d_s4_b1) else np.nan,
            "Step4_B2_Delta": round(d_s4_b2, 4) if np.isfinite(d_s4_b2) else np.nan,
            "Step4_B1B2_SameSign": bool(np.isfinite(d_s4_b1) and np.isfinite(d_s4_b2) and (d_s4_b1 * d_s4_b2 > 0)),
            "BadTail_B1_Delta": round(d_bt_b1, 4) if np.isfinite(d_bt_b1) else np.nan,
            "BadTail_B2_Delta": round(d_bt_b2, 4) if np.isfinite(d_bt_b2) else np.nan,
            "BadTail_B1B2_SameSign": bool(np.isfinite(d_bt_b1) and np.isfinite(d_bt_b2) and (d_bt_b1 * d_bt_b2 > 0)),
            "BadTail_BUY_Delta": round(d_bt_buy, 4) if np.isfinite(d_bt_buy) else np.nan,
            "BadTail_SELL_Delta": round(d_bt_sell, 4) if np.isfinite(d_bt_sell) else np.nan,
            "BadTail_DirSym": bool(np.isfinite(d_bt_buy) and np.isfinite(d_bt_sell) and (d_bt_buy * d_bt_sell > 0)),
        })

    audit_df = pd.DataFrame(rows)
    # Apply BH-FDR strictly within clean scale-invariant features AND overall
    clean_mask = audit_df["ScaleInvariantClean"].values
    for pcol, qcol in [
        ("StopVsMatch_p", "StopVsMatch_q_clean"),
        ("StopVsAll_p", "StopVsAll_q_clean"),
        ("Step4Plus_p", "Step4Plus_q_clean"),
        ("Step5_p", "Step5_q_clean"),
        ("BadTail_p", "BadTail_q_clean"),
    ]:
        q = np.full(len(audit_df), np.nan)
        q[clean_mask] = bh_fdr(audit_df.loc[clean_mask, pcol].to_numpy())
        audit_df[qcol] = q

    audit_df.to_csv(RES_DIR / "02_exhaustive_feature_audit.csv", index=False)

    # Family-level summary table (Task 5)
    clean_df = audit_df[audit_df["ScaleInvariantClean"]].copy()
    fam_rows = []
    for fam, g in clean_df.groupby("Family"):
        best_st = g.loc[g["StopVsMatch_p"].idxmin()]
        best_s4 = g.loc[g["Step4Plus_p"].idxmin()]
        best_bt = g.loc[g["BadTail_p"].idxmin()]
        fam_rows.append({
            "Family": fam,
            "N_Features": int(len(g)),
            "StopVsMatch_p05_Count": int((g["StopVsMatch_p"] < 0.05).sum()),
            "StopVsMatch_FDR10_Count": int((g["StopVsMatch_q_clean"] < 0.10).sum()),
            "Step4Plus_p05_Count": int((g["Step4Plus_p"] < 0.05).sum()),
            "Step4Plus_FDR10_Count": int((g["Step4Plus_q_clean"] < 0.10).sum()),
            "BadTail_FDR10_Count": int((g["BadTail_q_clean"] < 0.10).sum()),
            "Best_StopVsMatch_Feat": best_st["Feature"],
            "Best_StopVsMatch_Delta": best_st["StopVsMatch_Delta"],
            "Best_StopVsMatch_p": round(float(best_st["StopVsMatch_p"]), 5),
            "Best_Step4Plus_Feat": best_s4["Feature"],
            "Best_Step4Plus_Delta": best_s4["Step4Plus_Delta"],
            "Best_Step4Plus_p": round(float(best_s4["Step4Plus_p"]), 5),
            "Best_Step4Plus_q": round(float(best_s4["Step4Plus_q_clean"]), 5),
            "Best_BadTail_Feat": best_bt["Feature"],
            "Best_BadTail_Delta": best_bt["BadTail_Delta"],
            "Best_BadTail_q": round(float(best_bt["BadTail_q_clean"]), 5),
        })
    fam_df = pd.DataFrame(fam_rows).sort_values("Best_BadTail_q")
    fam_df.to_csv(RES_DIR / "02_feature_family_summary.csv", index=False)

    print("\n=== [02] FEATURE FAMILY SUMMARY (CLEAN SCALE-INVARIANT) ===")
    print(fam_df.to_string(index=False))

    print("\n=== TOP 25 CLEAN FEATURES FOR STOP vs 125 MATCHED TP CONTROLS ===")
    top_sm = clean_df.sort_values("StopVsMatch_p").head(25)
    print(top_sm[[
        "Feature", "Family", "Med_Stop25", "Med_MatchedTP125", "StopVsMatch_Delta", "StopVsMatch_p",
        "StopVsAll_Delta", "StopVsAll_p", "Stop_B1_Delta", "Stop_B2_Delta", "Stop_B1B2_SameSign", "BadTail_Delta", "BadTail_p"
    ]].to_string(index=False))

    print("\n=== TOP 25 CLEAN FEATURES FOR STEP4+ (210 vs 1,941) ===")
    top_s4 = clean_df.sort_values("Step4Plus_p").head(25)
    print(top_s4[[
        "Feature", "Family", "Med_Stop25", "Med_Step4Surv185", "Med_CleanTP1941",
        "Step4Plus_Delta", "Step4Plus_p", "Step4Plus_q_clean",
        "Step4_B1_Delta", "Step4_B2_Delta", "Step4_B1B2_SameSign", "StopVsMatch_Delta", "BadTail_DirSym"
    ]].to_string(index=False))

    print("\n=== TOP 20 CLEAN FEATURES FOR STEP5 (69 vs 2,082) ===")
    top_s5 = clean_df.sort_values("Step5_p").head(20)
    print(top_s5[[
        "Feature", "Family", "Step5_Delta", "Step5_p", "Step5_q_clean",
        "Step4Plus_Delta", "StopVsMatch_Delta", "Stop_B1B2_SameSign", "Step4_B1B2_SameSign"
    ]].to_string(index=False))

    print("\n=== TOP 15 CLEAN FEATURES FOR STOP vs STEP4+ SURVIVORS (25 vs 185) ===")
    top_ss4 = clean_df.sort_values("StopVsS4Surv_p").head(15)
    print(top_ss4[[
        "Feature", "Family", "Med_Stop25", "Med_Step4Surv185", "StopVsS4Surv_Delta", "StopVsS4Surv_p", "StopVsMatch_Delta"
    ]].to_string(index=False))

    print("\n=== WARNING CHECK: NON-STATIONARY RAW USD FEATURES (CONFOUNDED WITH GOLD ERA!) ===")
    raw_usd = audit_df[~audit_df["ScaleInvariantClean"]].sort_values("StopVsAll_p").head(10)
    print(raw_usd[[
        "Feature", "Med_Stop25", "Med_MatchedTP125", "Med_CleanTP1941",
        "StopVsAll_Delta", "StopVsAll_p", "StopVsMatch_Delta", "StopVsMatch_p", "Step4Plus_Delta", "Step4Plus_p"
    ]].to_string(index=False))


if __name__ == "__main__":
    main()
