#!/usr/bin/env python3
"""
FAM Stage 5 & 6 — Script 02: Unified Cross-Run Signal Matrix (7,637 signals),
Multi-TF Gann & Multi-Scale Divergence Enrichment, Removed Healthy Trades Autopsy,
Freed-Slot Autopsy, and Full 6-TF Stop Forensics (All 26 Unique Real MT5 Stops).
"""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
RAW_ROOT = pathlib.Path("/tmp/fam_s56_raw")
CACHE_DIR = RAW_ROOT / "cache"
OUT_ROOT = REPO_ROOT / "FAM_Stage5_6_Adaptive_Hybrid_Research"
RES_DIR = OUT_ROOT / "results"

BUILDS = ["R0_CONTROL", "R1_M14", "R2_M14_NO_DBPS", "R3_S01", "R4_M15_ADX_ONLY"]
TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def load_gann_for_signals(sg_r0: pd.DataFrame) -> pd.DataFrame:
    """Load B1 + B2 GannSignal.csv and pivot 6-TF alignment features keyed by (Batch, SignalTime, Side)."""
    b0 = RAW_ROOT / "extracted" / "R0_CONTROL" / "R0_CONTROL"
    g_files = sorted(b0.glob("FAM_MT5Research_*_GannSignal.csv"))
    assert len(g_files) == 2, f"Expected 2 GannSignal files, found {len(g_files)}"
    parts = []
    for p in g_files:
        batch = "B1" if "_1388" in p.name else "B2"
        g = pd.read_csv(p, sep=";", encoding="utf-8-sig")
        g["Batch"] = batch
        parts.append(g)
    gann = pd.concat(parts, ignore_index=True)
    gann["Side"] = gann["Side"].astype(str).str.strip().str.upper()
    gann["Timeframe"] = gann["Timeframe"].astype(str).str.strip().str.upper()

    # Compute direction-aligned Gann flags:
    # BUY aligned: PrimaryFanBullish==1 (or Above1x1==1)
    # SELL aligned: PrimaryFanBullish==0 (or Above1x1==0)
    is_buy = gann["Side"] == "BUY"
    gann["FanAligned"] = np.where(
        gann["Valid"] == 1,
        np.where(is_buy, (gann["PrimaryFanBullish"] == 1).astype(int), (gann["PrimaryFanBullish"] == 0).astype(int)),
        np.nan,
    )
    gann["Above1x1Aligned"] = np.where(
        gann["Valid"] == 1,
        np.where(is_buy, (gann["Above1x1"] == 1).astype(int), (gann["Above1x1"] == 0).astype(int)),
        np.nan,
    )
    gann["SignedDistAligned"] = np.where(
        gann["Valid"] == 1,
        np.where(is_buy, gann["SignedDistance1x1ATR"], -gann["SignedDistance1x1ATR"]),
        np.nan,
    )

    # Deduplicate (Batch, SignalTime, Side, Timeframe) keeping last valid
    gann = gann.drop_duplicates(subset=["Batch", "SignalTime", "Side", "Timeframe"], keep="last")

    # Pivot by Timeframe
    piv_fan = gann.pivot(index=["Batch", "SignalTime", "Side"], columns="Timeframe", values="FanAligned")
    piv_fan.columns = [f"Gann_{c}_FanAligned" for c in piv_fan.columns]
    piv_abv = gann.pivot(index=["Batch", "SignalTime", "Side"], columns="Timeframe", values="Above1x1Aligned")
    piv_abv.columns = [f"Gann_{c}_1x1Aligned" for c in piv_abv.columns]
    piv_dst = gann.pivot(index=["Batch", "SignalTime", "Side"], columns="Timeframe", values="SignedDistAligned")
    piv_dst.columns = [f"Gann_{c}_SignedDistATR" for c in piv_dst.columns]
    piv_zn = gann.pivot(index=["Batch", "SignalTime", "Side"], columns="Timeframe", values="Zone")
    piv_zn.columns = [f"Gann_{c}_Zone" for c in piv_zn.columns]

    out = pd.concat([piv_fan, piv_abv, piv_dst, piv_zn], axis=1).reset_index()
    fan_cols_6 = [f"Gann_{tf}_FanAligned" for tf in TFS if f"Gann_{tf}_FanAligned" in out.columns]
    fan_cols_htf = [f"Gann_{tf}_FanAligned" for tf in ["M15", "M30", "H1", "H4"] if f"Gann_{tf}_FanAligned" in out.columns]
    abv_cols_htf = [f"Gann_{tf}_1x1Aligned" for tf in ["M15", "M30", "H1", "H4"] if f"Gann_{tf}_1x1Aligned" in out.columns]
    out["Gann_FanAlignedCount_6TF"] = out[fan_cols_6].sum(axis=1, min_count=1)
    out["Gann_FanAlignedCount_HTF4"] = out[fan_cols_htf].sum(axis=1, min_count=1)
    out["Gann_1x1AlignedCount_HTF4"] = out[abv_cols_htf].sum(axis=1, min_count=1)
    return out


def stream_match_divergence_candidates(sg_r0: pd.DataFrame) -> pd.DataFrame:
    """
    Stream the 559MB DivergenceCandidates CSVs (B1 + B2) in chunks and match to the 7,637
    raw signals via (Batch, SignalTime/ConfirmationTime, Side) and PivotKeys!
    Extracts multi-scale pivot agreement & divergence geometry/quality scores.
    """
    b0 = RAW_ROOT / "extracted" / "R0_CONTROL" / "R0_CONTROL"
    dc_files = sorted(b0.glob("FAM_MT5Research_*_DivergenceCandidates.csv"))
    assert len(dc_files) == 2, f"Expected 2 DivergenceCandidates files, found {len(dc_files)}"

    # Build lookup sets of valid (Batch, TimeStr, Side) using SignalTime (P3 Confirmation) and SignalTime+60s (DecisionTime)
    sig_dt = pd.to_datetime(sg_r0["SignalTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    dec_dt = pd.to_datetime(sg_r0["DecisionTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    # SignalTime in Phase5_SignalGate is the bar time of confirmation (e.g. 11:54:00 -> ConfirmationTime 11:54:00 or 11:55:00)
    target_times_by_batch: Dict[str, set] = {"B1": set(), "B2": set()}
    for b, st, dt in zip(sg_r0["Batch"], sg_r0["SignalTime"], sg_r0["DecisionTime"]):
        target_times_by_batch[b].add(str(st))
        target_times_by_batch[b].add(str(dt)[:16] + ":00")
        # Also +/- 1 minute around SignalTime in case of confirmation bar offset
        ts = pd.to_datetime(st, format="%Y.%m.%d %H:%M:%S", errors="coerce")
        if pd.notna(ts):
            target_times_by_batch[b].add((ts + pd.Timedelta(minutes=1)).strftime("%Y.%m.%d %H:%M:%S"))
            target_times_by_batch[b].add((ts - pd.Timedelta(minutes=1)).strftime("%Y.%m.%d %H:%M:%S"))

    usecols = [
        "ConfirmationTime", "P3PivotTime", "Side", "PatternType", "PivotScale",
        "P1Time", "P2Time", "P3Time", "Gap12", "Gap23", "Span",
        "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread", "MinPromATR14", "GapSymmetry",
        "LineClearPass", "LegacyFiltersPass", "LegacyZonePass",
        "QualityScore", "PriceScore", "RSIScore", "ProminenceScore", "SymmetryScore", "ZoneScore",
    ]
    matched_chunks = []
    for p in dc_files:
        batch = "B1" if "_1388" in p.name else "B2"
        tset = target_times_by_batch[batch]
        for ch in pd.read_csv(p, sep=";", usecols=usecols, chunksize=200_000, encoding="utf-8-sig"):
            sub = ch.loc[ch["ConfirmationTime"].isin(tset)].copy()
            if len(sub):
                sub["Batch"] = batch
                matched_chunks.append(sub)

    dc = pd.concat(matched_chunks, ignore_index=True) if matched_chunks else pd.DataFrame(columns=usecols + ["Batch"])
    dc["Side"] = dc["Side"].astype(str).str.strip().str.upper()

    # Exact match key 1: (Batch, ConfirmationTime, Side) == (Batch, SignalTime, Side)
    # Also compute aggregate per (Batch, ConfirmationTime, Side): how many PivotScales agree!
    def agg_dc(g: pd.DataFrame) -> pd.Series:
        scales = sorted(set(g["PivotScale"].astype(str)))
        # Prefer REGULAR pattern if present (FAM uses regular divergence!)
        reg = g[g["PatternType"].astype(str).str.upper() == "REGULAR"]
        best_pool = reg if len(reg) else g
        best = best_pool.sort_values("QualityScore", ascending=False).iloc[0]
        reg_scales = sorted(set(reg["PivotScale"].astype(str)))
        return pd.Series({
            "DC_TotalCandCount": len(g),
            "DC_RegularCount": len(reg),
            "DC_UniqueScalesCount": len(reg_scales) if len(reg_scales) else len(scales),
            "DC_ScalesList": "|".join(reg_scales if len(reg_scales) else scales),
            "DC_HasSuperMinor": int("SUPER_MINOR" in reg_scales),
            "DC_HasMinor": int("MINOR" in reg_scales),
            "DC_HasMidMajor": int("MID_MAJOR" in reg_scales),
            "DC_HasMajor": int("MAJOR" in reg_scales),
            "DC_HasMidMajorOrMajor": int(("MID_MAJOR" in reg_scales) or ("MAJOR" in reg_scales)),
            "DC_BestQualityScore": float(best["QualityScore"]),
            "DC_MaxQualityScore": float(best_pool["QualityScore"].max()),
            "DC_PriceScore": float(best["PriceScore"]),
            "DC_RSIScore": float(best["RSIScore"]),
            "DC_ProminenceScore": float(best["ProminenceScore"]),
            "DC_SymmetryScore": float(best["SymmetryScore"]),
            "DC_ZoneScore": float(best["ZoneScore"]),
            "DC_PriceSpreadATR14": float(best["PriceSpreadATR14"]),
            "DC_RSISpread": float(best["RSISpread"]),
            "DC_MinPromATR14": float(best["MinPromATR14"]),
            "DC_GapSymmetry": float(best["GapSymmetry"]),
            "DC_LineClearPass": int(best["LineClearPass"]),
            "DC_LegacyFiltersPass": int(best["LegacyFiltersPass"]),
        })

    dc_agg = dc.groupby(["Batch", "ConfirmationTime", "Side"], sort=False).apply(agg_dc, include_groups=False).reset_index()
    return dc_agg


def main() -> int:
    RES_DIR.mkdir(parents=True, exist_ok=True)
    sg = {b: pd.read_pickle(CACHE_DIR / f"sg_{b}.pkl") for b in BUILDS}
    joined = {b: pd.read_pickle(CACHE_DIR / f"joined_{b}.pkl") for b in BUILDS}

    print("=== [1/6] Verifying 100.00% SignalID Identity Across All 5 Runs (Item #4) ===")
    base = sg["R0_CONTROL"][[
        "GlobalSignalID", "Batch", "SignalID", "SignalTime", "DecisionTime", "Direction", "PivotKeys",
        "RSI_M5_Slope5", "ActiveSetupsTotal", "SpreadPoints",
        "S4_M15_Valid", "S4_M15_ADX", "S4_M15_DIPlus", "S4_M15_DIMinus", "S4_M15_DIAligned", "S4_M15_ADX_AgainstOnly",
        "S4_M30_Valid", "S4_M30_ADX_S1", "S4_M30_ADX_S6", "S4_M30_ADXSlope5",
        "S4_DBps_Valid", "S4_PreEntry_RawD", "S4_PreEntry_RoundedD", "S4_PreEntry_RefPrice", "S4_PreEntry_D_bps",
        "S4_WouldPass_R0", "S4_WouldPass_R1", "S4_WouldPass_R2", "S4_WouldPass_R3", "S4_WouldPass_R4",
    ]].copy()
    base["Direction"] = base["Direction"].astype(str).str.strip().str.upper()

    for b in BUILDS[1:]:
        sb = sg[b]
        assert len(sb) == len(base) == 7637, f"Row count mismatch for {b}"
        assert (sb["GlobalSignalID"].values == base["GlobalSignalID"].values).all(), f"GlobalSignalID mismatch in {b}"
        assert (sb["SignalTime"].values == base["SignalTime"].values).all(), f"SignalTime mismatch in {b}"
        assert (sb["Direction"].astype(str).str.upper().values == base["Direction"].values).all(), f"Direction mismatch in {b}"
        assert (sb["PivotKeys"].astype(str).values == base["PivotKeys"].astype(str).values).all(), f"PivotKeys mismatch in {b}"
    print("  VERIFIED 100.000% (7,637/7,637 x 5 = 38,185 rows): Exact match on GlobalSignalID, SignalTime, Direction, PivotKeys!")

    # Attach exact per-run GateDecision, ExecutionStatus, SetupID, FinalEvent, FinalProfit, MaxStep, MAE, MFE, IsCensored
    for b in BUILDS:
        short = b.split("_")[0]  # R0, R1, R2, R3, R4
        sb = sg[b][["GlobalSignalID", "GateDecision", "ExecutionStatus", "SetupID", "GlobalSetupID", "ActiveSetupsTotal"]].copy()
        jb = joined[b][["GlobalSignalID", "FinalEvent", "FinalProfit", "MaxStep", "MAEMoney", "MFEMoney", "IsCensored", "ATRDistance", "Step1FillTime", "CloseTime"]].copy()
        sb = sb.merge(jb, on="GlobalSignalID", how="left", validate="one_to_one")
        rename_map = {c: f"{short}_{c}" for c in sb.columns if c != "GlobalSignalID"}
        base = base.merge(sb.rename(columns=rename_map), on="GlobalSignalID", how="left", validate="one_to_one")

    # Clause fail indicators (exact Stage 4 formulas!)
    base["Fail_M15ADX30"] = (base["S4_M15_ADX_AgainstOnly"] > 30.0).astype(int)
    base["Fail_M30Slope05"] = (base["S4_M30_ADXSlope5"] > 0.5).astype(int)
    base["Fail_DBps22"] = (base["S4_PreEntry_D_bps"] > 22.0).astype(int)
    base["Fail_T01_RSI"] = (base["RSI_M5_Slope5"] < 0.0).astype(int)  # Check exact T01 gate behavior!

    # Canonical Observed Real-MT5 Outcome (NEVER fabricating unexecuted signals!)
    def classify_observed(row) -> Tuple[str, str, float, int, float, float]:
        # Priority: R0 observed -> else Freed-Slot observed in R1/R2/R3/R4 -> else NEVER_EXECUTED
        if pd.notna(row["R0_FinalEvent"]):
            src = "R0_CENSORED" if int(row["R0_IsCensored"]) == 1 else "R0_REALIZED"
            return src, str(row["R0_FinalEvent"]), float(row["R0_FinalProfit"]), int(row["R0_MaxStep"]), float(row["R0_MAEMoney"]), float(row["R0_MFEMoney"])
        for sh in ["R1", "R2", "R3", "R4"]:
            if pd.notna(row[f"{sh}_FinalEvent"]):
                src = f"FREED_SLOT_CENSORED_{sh}" if int(row[f"{sh}_IsCensored"]) == 1 else "FREED_SLOT_REALIZED"
                return src, str(row[f"{sh}_FinalEvent"]), float(row[f"{sh}_FinalProfit"]), int(row[f"{sh}_MaxStep"]), float(row[f"{sh}_MAEMoney"]), float(row[f"{sh}_MFEMoney"])
        # Determine why never executed in R0!
        r0_gd = str(row["R0_GateDecision"]).upper()
        if r0_gd == "BYPASSED":
            return "NEVER_EXECUTED_CONCURRENCY_BUSY", "", np.nan, -1, np.nan, np.nan
        elif r0_gd == "REJECT_FILTER":
            return "NEVER_EXECUTED_T01_RSI_REJECTED", "", np.nan, -1, np.nan, np.nan
        elif r0_gd == "REJECT_INVALID":
            return "NEVER_EXECUTED_INVALID", "", np.nan, -1, np.nan, np.nan
        return f"NEVER_EXECUTED_{r0_gd}", "", np.nan, -1, np.nan, np.nan

    obs_res = base.apply(classify_observed, axis=1, result_type="expand")
    obs_res.columns = ["ObservedOutcomeStatus", "Canonical_FinalEvent", "Canonical_FinalProfit", "Canonical_MaxStep", "Canonical_MAEMoney", "Canonical_MFEMoney"]
    base = pd.concat([base, obs_res], axis=1)

    print("  ObservedOutcomeStatus counts across all 7,637 raw signals:")
    print(base["ObservedOutcomeStatus"].value_counts().to_string())

    print("\n=== [2/6] Enriching All 7,637 Signals with 6-TF Gann & Multi-Scale DivergenceCandidates ===")
    gann_piv = load_gann_for_signals(sg["R0_CONTROL"])
    base = base.merge(
        gann_piv, left_on=["Batch", "SignalTime", "Direction"], right_on=["Batch", "SignalTime", "Side"],
        how="left", validate="one_to_one"
    ).drop(columns=["Side"], errors="ignore")
    print(f"  Gann 6-TF matched: {base['Gann_FanAlignedCount_6TF'].notna().sum()} / {len(base)} ({100.0*base['Gann_FanAlignedCount_6TF'].notna().mean():.2f}%)")

    dc_agg = stream_match_divergence_candidates(sg["R0_CONTROL"])
    # Try matching on SignalTime first, then SignalTime+1min for any unmatched!
    m1 = base[["GlobalSignalID", "Batch", "SignalTime", "Direction"]].merge(
        dc_agg, left_on=["Batch", "SignalTime", "Direction"], right_on=["Batch", "ConfirmationTime", "Side"],
        how="left",
    )
    unm = m1["DC_TotalCandCount"].isna()
    if unm.any():
        ts_plus1 = (pd.to_datetime(m1.loc[unm, "SignalTime"], format="%Y.%m.%d %H:%M:%S") + pd.Timedelta(minutes=1)).dt.strftime("%Y.%m.%d %H:%M:%S")
        m2 = pd.DataFrame({
            "GlobalSignalID": m1.loc[unm, "GlobalSignalID"].values,
            "Batch": m1.loc[unm, "Batch"].values,
            "ConfirmationTime": ts_plus1.values,
            "Side": m1.loc[unm, "Direction"].values,
        }).merge(dc_agg, on=["Batch", "ConfirmationTime", "Side"], how="left")
        dc_cols = [c for c in dc_agg.columns if c not in ("Batch", "ConfirmationTime", "Side")]
        m1.loc[unm, dc_cols] = m2[dc_cols].values
    dc_cols = [c for c in dc_agg.columns if c not in ("Batch", "ConfirmationTime", "Side")]
    base = base.merge(m1[["GlobalSignalID"] + dc_cols], on="GlobalSignalID", how="left", validate="one_to_one")
    print(f"  DivergenceCandidates matched: {base['DC_TotalCandCount'].notna().sum()} / {len(base)} ({100.0*base['DC_TotalCandCount'].notna().mean():.2f}%)")

    # Save DELIVERABLE #4: FAM_All_Signals_CrossRun_Matrix.csv!
    base.to_csv(OUT_ROOT / "FAM_All_Signals_CrossRun_Matrix.csv", index=False)
    base.to_pickle(CACHE_DIR / "all_signals_matrix.pkl")
    print(f"  Saved Deliverable #4: FAM_All_Signals_CrossRun_Matrix.csv ({len(base)} rows x {len(base.columns)} cols)")

    print("\n=== [3/6] Item #5: Autopsy of ALL R0 Winning/Healthy Trades Removed by R1, R2, R3, R4 ===")
    r0_real = joined["R0_CONTROL"].loc[joined["R0_CONTROL"]["IsCensored"].astype(int) == 0].copy()
    r0_real = r0_real.merge(
        base[["GlobalSignalID", "Fail_M15ADX30", "Fail_M30Slope05", "Fail_DBps22",
              "Gann_FanAlignedCount_6TF", "Gann_FanAlignedCount_HTF4", "Gann_1x1AlignedCount_HTF4",
              "Gann_M15_FanAligned", "Gann_M30_FanAligned", "Gann_H1_FanAligned", "Gann_H4_FanAligned",
              "Gann_M15_SignedDistATR", "Gann_H1_SignedDistATR", "Gann_H4_SignedDistATR"] + dc_cols],
        on="GlobalSignalID", how="left", validate="one_to_one"
    )
    r0_real.to_pickle(CACHE_DIR / "r0_real_enriched.pkl")

    # Exact 8-way Venn decomposition of the 3 Stage 4 clauses on ALL 2,151 R0 realized setups!
    venn_rows = []
    for f_adx in (0, 1):
        for f_slp in (0, 1):
            for f_db in (0, 1):
                sub = r0_real[(r0_real["Fail_M15ADX30"] == f_adx) & (r0_real["Fail_M30Slope05"] == f_slp) & (r0_real["Fail_DBps22"] == f_db)]
                n = len(sub)
                wins = int((sub["FinalProfit"] > 0).sum())
                tps = int((sub["FinalEvent"].str.upper() == "TP").sum())
                stops = int((sub["FinalEvent"].str.upper() == "STOP").sum())
                s4p = int((sub["MaxStep"] >= 4).sum())
                s5 = int((sub["MaxStep"] >= 5).sum())
                net = round(float(sub["FinalProfit"].sum()), 2) if n else 0.0
                avg_win = round(float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].mean()), 2) if wins else 0.0
                venn_rows.append({
                    "Fail_M15ADX30": f_adx, "Fail_M30Slope05": f_slp, "Fail_DBps22": f_db,
                    "RegionLabel": (
                        "PASS_ALL_3 (In R1)" if (f_adx == 0 and f_slp == 0 and f_db == 0)
                        else "+".join([k for k, v in [("M15ADX>30", f_adx), ("M30Slope>0.5", f_slp), ("DBps>22", f_db)] if v])
                    ),
                    "R0_Realized_Count": n, "TP_Count": tps, "ProfitWins_GT0": wins,
                    "STOP_Count": stops, "StopRate_Pct": round(100.0 * stops / n, 3) if n else 0.0,
                    "Step4Plus_Count": s4p, "Step4Plus_Rate_Pct": round(100.0 * s4p / n, 2) if n else 0.0,
                    "Step5_Count": s5, "Step5_Rate_Pct": round(100.0 * s5 / n, 2) if n else 0.0,
                    "NetProfit_USD": net, "AvgProfitWin_USD": avg_win,
                    "Pass_R1": int(f_adx == 0 and f_slp == 0 and f_db == 0),
                    "Pass_R2": int(f_adx == 0 and f_slp == 0),
                    "Pass_R3": int(f_adx == 0 and f_db == 0),
                    "Pass_R4": int(f_adx == 0),
                })
    venn_df = pd.DataFrame(venn_rows)
    venn_df.to_csv(RES_DIR / "02b_r0_filter_clause_venn_breakdown.csv", index=False)
    print("\n  Exact 8-way Venn Decomposition of R0 Realized Setups (2,151 setups, 25 stops):")
    print(venn_df[["RegionLabel", "R0_Realized_Count", "ProfitWins_GT0", "STOP_Count", "StopRate_Pct", "Step4Plus_Rate_Pct", "Step5_Rate_Pct", "NetProfit_USD"]].to_string(index=False))

    # Detailed autopsy of removed healthy trades per filter (R1..R4)
    rem_rows = []
    r0_healthy = r0_real[r0_real["FinalProfit"] > 0.0]
    r0_stops = r0_real[r0_real["FinalEvent"].str.upper() == "STOP"]
    for sh, col in [("R1_M14", "S4_WouldPass_R1"), ("R2_M14_NO_DBPS", "S4_WouldPass_R2"), ("R3_S01", "S4_WouldPass_R3"), ("R4_M15_ADX_ONLY", "S4_WouldPass_R4")]:
        rem_h = r0_healthy[r0_healthy[col] == 0]
        kept_h = r0_healthy[r0_healthy[col] == 1]
        rem_s = r0_stops[r0_stops[col] == 0]
        rem_rows.append({
            "Build": sh,
            "R0_TotalHealthy_GT0": len(r0_healthy),
            "Kept_Healthy_GT0": len(kept_h),
            "Kept_Healthy_Pct": round(100.0 * len(kept_h) / len(r0_healthy), 2),
            "Removed_Healthy_GT0": len(rem_h),
            "Removed_Healthy_Pct": round(100.0 * len(rem_h) / len(r0_healthy), 2),
            "Removed_Healthy_TotalProfit_USD": round(float(rem_h["FinalProfit"].sum()), 2),
            "Removed_Healthy_MeanProfit_USD": round(float(rem_h["FinalProfit"].mean()), 2),
            "Removed_Healthy_Step1_Count": int((rem_h["MaxStep"] == 1).sum()),
            "Removed_Healthy_Step1_Pct": round(100.0 * (rem_h["MaxStep"] == 1).mean(), 2),
            "Removed_Healthy_Step4Plus_Pct": round(100.0 * (rem_h["MaxStep"] >= 4).mean(), 2),
            "Removed_Healthy_Median_MAE_USD": round(float(rem_h["MAEMoney"].median()), 2),
            "Removed_Healthy_Median_M15ADX_Ag": round(float(rem_h["S4_M15_ADX_AgainstOnly"].median()), 2),
            "Removed_Healthy_Median_M30Slope": round(float(rem_h["S4_M30_ADXSlope5"].median()), 2),
            "Removed_Healthy_Median_DBps": round(float(rem_h["S4_PreEntry_D_bps"].median()), 2),
            "Removed_Healthy_GannHTF_Mean": round(float(rem_h["Gann_FanAlignedCount_HTF4"].mean()), 2),
            "Removed_Healthy_DCQuality_Mean": round(float(rem_h["DC_BestQualityScore"].mean()), 2),
            "Removed_R0_Stops": len(rem_s),
            "HealthyRemoved_Per_StopRemoved": round(len(rem_h) / len(rem_s), 2) if len(rem_s) else 999.0,
        })
    rem_df = pd.DataFrame(rem_rows)
    rem_df.to_csv(RES_DIR / "02a_r0_healthy_trades_removed_autopsy.csv", index=False)
    print("\n  Autopsy of R0 Healthy Trades Removed by R1..R4:")
    print(rem_df[["Build", "Kept_Healthy_Pct", "Removed_Healthy_GT0", "Removed_Healthy_TotalProfit_USD", "Removed_Healthy_Step1_Pct", "Removed_R0_Stops", "HealthyRemoved_Per_StopRemoved"]].to_string(index=False))

    print("\n=== [4/6] Item #6: Complete Autopsy of ALL Freed-Slot Recovered Trades ===")
    # Identify EVERY unique GlobalSignalID that was BYPASSED in R0_CONTROL and OPENED in any of R1..R4!
    r0_byp = set(base.loc[base["R0_GateDecision"].astype(str).str.upper() == "BYPASSED", "GlobalSignalID"])
    freed_gsids = sorted(set(
        gs for b in BUILDS[1:] for gs in joined[b]["GlobalSignalID"] if gs in r0_byp
    ))
    print(f"  Total UNIQUE Freed-Slot Signals opened across R1..R4: {len(freed_gsids)}")

    # For each Freed-Slot signal, locate WHICH R0 setup was actively open at DecisionTime (blocking it in R0)!
    r0_j = joined["R0_CONTROL"].copy()
    freed_rows = []
    for gs in freed_gsids:
        row_m = base.loc[base["GlobalSignalID"] == gs].iloc[0]
        dec_t = pd.to_datetime(row_m["DecisionTime"], format="%Y.%m.%d %H:%M:%S")
        # Find active R0 setup in same Batch where FillDT <= dec_t <= CloseDT (or EOT)
        r0_cand = r0_j[(r0_j["Batch"] == row_m["Batch"]) & (r0_j["FillDT"] <= dec_t) & ((r0_j["CloseDT"] >= dec_t) | r0_j["CloseDT"].isna())]
        blk = r0_cand.iloc[0] if len(r0_cand) else None

        # Grab canonical executed setup row from first run that executed it
        exec_runs = [b for b in BUILDS[1:] if gs in set(joined[b]["GlobalSignalID"])]
        j_ex = joined[exec_runs[0]].loc[joined[exec_runs[0]]["GlobalSignalID"] == gs].iloc[0]

        freed_rows.append({
            "GlobalSignalID": gs,
            "Batch": row_m["Batch"],
            "DecisionTime": row_m["DecisionTime"],
            "Direction": row_m["Direction"],
            "ExecutedInRuns": "|".join([b.split("_")[0] for b in exec_runs]),
            "FinalEvent": j_ex["FinalEvent"],
            "FinalProfit_USD": round(float(j_ex["FinalProfit"]), 2),
            "MaxStep": int(j_ex["MaxStep"]),
            "MAEMoney_USD": round(float(j_ex["MAEMoney"]), 2),
            "MFEMoney_USD": round(float(j_ex["MFEMoney"]), 2),
            "ATRDistance_D": round(float(j_ex["ATRDistance"]), 2),
            "S4_M15_ADX_AgainstOnly": round(float(row_m["S4_M15_ADX_AgainstOnly"]), 3),
            "S4_M30_ADXSlope5": round(float(row_m["S4_M30_ADXSlope5"]), 3),
            "S4_PreEntry_D_bps": round(float(row_m["S4_PreEntry_D_bps"]), 3),
            "Gann_HTF4_Aligned": row_m["Gann_FanAlignedCount_HTF4"],
            "DC_QualityScore": row_m["DC_BestQualityScore"],
            "Blocking_R0_GlobalSetupID": blk["GlobalSetupID"] if blk is not None else "",
            "Blocking_R0_GlobalSignalID": blk["GlobalSignalID"] if blk is not None else "",
            "Blocking_R0_FillTime": blk["Step1FillTime"] if blk is not None else "",
            "Blocking_R0_CloseTime": blk["CloseTime"] if blk is not None else "",
            "Blocking_R0_Direction": blk["Direction"] if blk is not None else "",
            "Blocking_R0_FinalEvent": blk["FinalEvent"] if blk is not None else "",
            "Blocking_R0_FinalProfit_USD": round(float(blk["FinalProfit"]), 2) if blk is not None else np.nan,
            "Blocking_R0_MaxStep": int(blk["MaxStep"]) if blk is not None else -1,
            "Blocking_R0_RejectedBy": "|".join([sh for sh in ["R1", "R2", "R3", "R4"] if blk is not None and int(blk[f"S4_WouldPass_{sh}"]) == 0]),
        })
    freed_df = pd.DataFrame(freed_rows)
    freed_df.to_csv(RES_DIR / "02c_freed_slot_trades_full_autopsy.csv", index=False)
    print(freed_df[["GlobalSignalID", "DecisionTime", "Direction", "ExecutedInRuns", "FinalEvent", "FinalProfit_USD", "MaxStep", "Blocking_R0_GlobalSetupID", "Blocking_R0_FinalEvent", "Blocking_R0_FinalProfit_USD", "Blocking_R0_RejectedBy"]].to_string(index=False))

    print("\n=== [5/6] Item #7: Full 6-TF Forensic Autopsy of ALL 26 Unique Real MT5 Stops ===")
    # Gather ALL 26 unique real stops: 25 from R0 + 1 Freed-Slot (B1_SIG1861) from R1!
    stops_r0 = joined["R0_CONTROL"].loc[joined["R0_CONTROL"]["FinalEvent"].astype(str).str.upper() == "STOP"].copy()
    stops_r0["StopSource"] = "R0_CONTROL"
    stops_fs = joined["R1_M14"].loc[
        (joined["R1_M14"]["FinalEvent"].astype(str).str.upper() == "STOP")
        & (~joined["R1_M14"]["GlobalSignalID"].isin(set(stops_r0["GlobalSignalID"])))
    ].copy()
    stops_fs["StopSource"] = "FREED_SLOT_R1_R2_R3_R4"
    all_stops = pd.concat([stops_r0, stops_fs], ignore_index=True).sort_values("FillDT").reset_index(drop=True)
    assert len(all_stops) == 26, f"Expected 26 unique stops, got {len(all_stops)}"

    # Merge Gann + DC + cross-run execution flags!
    all_stops = all_stops.merge(
        base[["GlobalSignalID", "Fail_M15ADX30", "Fail_M30Slope05", "Fail_DBps22",
              "R0_FinalEvent", "R1_FinalEvent", "R2_FinalEvent", "R3_FinalEvent", "R4_FinalEvent",
              "Gann_FanAlignedCount_6TF", "Gann_FanAlignedCount_HTF4", "Gann_1x1AlignedCount_HTF4",
              "Gann_M1_FanAligned", "Gann_M5_FanAligned", "Gann_M15_FanAligned", "Gann_M30_FanAligned", "Gann_H1_FanAligned", "Gann_H4_FanAligned",
              "Gann_M15_SignedDistATR", "Gann_M30_SignedDistATR", "Gann_H1_SignedDistATR", "Gann_H4_SignedDistATR"] + dc_cols],
        on="GlobalSignalID", how="left", validate="one_to_one"
    )

    # Match PNG screenshots for ALL 26 unique stops!
    png_index: Dict[str, List[Tuple[str, str]]] = {}
    for b in BUILDS:
        for p in sorted((RAW_ROOT / "extracted" / b / b / "StopScreenshots").rglob("*.png")):
            # Extract SIGYYYYMMDD_HHMMSS from filename!
            m = re.search(r"SIG(\d{8}_\d{6})", p.name)
            if m:
                png_index.setdefault(m.group(1), []).append((b, str(p)))

    stop_forensic_rows = []
    png_map_rows = []
    for idx, r in all_stops.iterrows():
        sig_key = pd.to_datetime(r["FillDT"]).strftime("%Y%m%d_%H%M%S")
        # Also try SignalTime (1 min earlier) from base!
        bm = base.loc[base["GlobalSignalID"] == r["GlobalSignalID"]].iloc[0]
        sig_key_s = pd.to_datetime(bm["SignalTime"], format="%Y.%m.%d %H:%M:%S").strftime("%Y%m%d_%H%M%S")
        matches = png_index.get(sig_key_s) or png_index.get(sig_key) or []
        if not matches:
            # Fuzzy +/- 2 min match on date prefix
            dt_s = pd.to_datetime(bm["SignalTime"], format="%Y.%m.%d %H:%M:%S")
            for k, v in png_index.items():
                dt_k = pd.to_datetime(k, format="%Y%m%d_%H%M%S")
                if abs((dt_k - dt_s).total_seconds()) <= 180:
                    matches = v
                    break
        best_png_build, best_png_path = matches[0] if matches else ("", "")

        # Which runs executed this stop & which filters blocked it!
        exec_in = [sh for sh in ["R0", "R1", "R2", "R3", "R4"] if str(r[f"{sh}_FinalEvent"]).upper() == "STOP"]
        blocked_by = [sh for sh in ["R1", "R2", "R3", "R4"] if int(r[f"S4_WouldPass_{sh}"]) == 0]
        clauses_trig = [k for k, v in [
            ("M15_ADX_Ag>30", int(r["Fail_M15ADX30"])),
            ("M30_Slope>0.5", int(r["Fail_M30Slope05"])),
            ("D_bps>22", int(r["Fail_DBps22"])),
        ] if v == 1]

        # Build direction-aligned metrics across 6 TFs!
        is_buy = str(r["Direction"]).upper() == "BUY"
        row_out: Dict[str, Any] = {
            "StopNo": idx + 1,
            "GlobalSignalID": r["GlobalSignalID"],
            "Batch": r["Batch"],
            "StopSource": r["StopSource"],
            "SignalTime": bm["SignalTime"],
            "Step1FillTime": r["Step1FillTime"],
            "CloseTime": r["CloseTime"],
            "Year": int(r["Year"]),
            "Direction": r["Direction"],
            "FinalProfit_USD": round(float(r["FinalProfit"]), 2),
            "MaxStep": int(r["MaxStep"]),
            "CensoredPreStep5": int(int(r["MaxStep"]) < 5),
            "MAEMoney_USD": round(float(r["MAEMoney"]), 2),
            "MFEMoney_USD": round(float(r["MFEMoney"]), 2),
            "ATRDistance_D": round(float(r["ATRDistance"]), 2),
            "MAE_in_D": round(float(r["MAEPriceFromFirstFill"] / r["ATRDistance"]), 3) if r["ATRDistance"] > 0 else np.nan,
            "Duration_Hours": round(float((r["CloseDT"] - r["FillDT"]).total_seconds() / 3600.0), 2),
            "Underwater_Hours": round(float(r["UnderwaterObservedMsc"] / 3_600_000.0), 2),
            "ExecutedInRuns": "|".join(exec_in),
            "BlockedByFilters": "|".join(blocked_by) if blocked_by else "SURVIVED_ALL_4",
            "ClausesTriggered": "|".join(clauses_trig) if clauses_trig else "NONE_SURVIVED_R1",
            "S4_M15_ADX": round(float(r["S4_M15_ADX"]), 2),
            "S4_M15_DIAligned": int(r["S4_M15_DIAligned"]),
            "S4_M15_ADX_AgainstOnly": round(float(r["S4_M15_ADX_AgainstOnly"]), 2),
            "S4_M30_ADXSlope5": round(float(r["S4_M30_ADXSlope5"]), 2),
            "S4_PreEntry_D_bps": round(float(r["S4_PreEntry_D_bps"]), 2),
            # Divergence geometry
            "PriceDivStrength": round(float(r["PriceDivStrength"]), 4) if pd.notna(r["PriceDivStrength"]) else np.nan,
            "RSIDivStrength": round(float(r["RSIDivStrength"]), 4) if pd.notna(r["RSIDivStrength"]) else np.nan,
            "DivSpan": r["DivSpan"],
            "DC_QualityScore": round(float(r["DC_BestQualityScore"]), 2) if pd.notna(r["DC_BestQualityScore"]) else np.nan,
            "DC_UniqueScales": r["DC_UniqueScalesCount"],
            "DC_ScalesList": r["DC_ScalesList"],
            # Gann 6-TF
            "Gann_Aligned6TF": r["Gann_FanAlignedCount_6TF"],
            "Gann_AlignedHTF4": r["Gann_FanAlignedCount_HTF4"],
            "Gann_1x1AlignedHTF4": r["Gann_1x1AlignedCount_HTF4"],
            "Gann_H1_SignedDistATR": round(float(r["Gann_H1_SignedDistATR"]), 3) if pd.notna(r["Gann_H1_SignedDistATR"]) else np.nan,
            "Gann_H4_SignedDistATR": round(float(r["Gann_H4_SignedDistATR"]), 3) if pd.notna(r["Gann_H4_SignedDistATR"]) else np.nan,
            # Room & EMA200
            "CounterEMA200": r["CounterEMA200"],
            "MTFEMA200Align": r["MTFEMA200Align"],
            "RoomAgainstATR_H1": round(float(r["RoomAgainstATR_H1"]), 3) if pd.notna(r["RoomAgainstATR_H1"]) else np.nan,
            "RoomAgainstATR_H4": round(float(r["RoomAgainstATR_H4"]), 3) if pd.notna(r["RoomAgainstATR_H4"]) else np.nan,
            "PNG_MatchedCount": len(matches),
            "PNG_PrimaryBuild": best_png_build,
            "PNG_PrimaryFile": pathlib.Path(best_png_path).name if best_png_path else "",
            "PNG_PrimaryPath": best_png_path,
        }
        # Full 6-TF Indicator Snapshot: RSI, ADX, DI_Against, ADXSlope5, ATR, EMA20Slope, MACD_Hist, CCI, BB_Pos, Stoch_K
        for tf in TFS:
            dip, dim = float(r.get(f"{tf}_DIPlus", np.nan)), float(r.get(f"{tf}_DIMinus", np.nan))
            di_against = (dim - dip) if is_buy else (dip - dim)
            adx_v = float(r.get(f"{tf}_ADX", np.nan))
            row_out[f"{tf}_RSI"] = round(float(r.get(f"{tf}_RSI", np.nan)), 2)
            row_out[f"{tf}_ADX"] = round(adx_v, 2)
            row_out[f"{tf}_DI_AgainstSpread"] = round(di_against, 2)
            row_out[f"{tf}_ADXSlope5"] = round(float(r.get(f"{tf}_ADXSlope5", np.nan)), 2)
            row_out[f"{tf}_ATR"] = round(float(r.get(f"{tf}_ATR", np.nan)), 3)
            row_out[f"{tf}_EMA20Slope5ATR"] = round(float(r.get(f"{tf}_EMA20Slope5ATR", np.nan)), 3)
            row_out[f"{tf}_EMA200DistATR"] = round(float(r.get(f"{tf}_EMA200DistATR", np.nan)), 3)
            row_out[f"{tf}_MACD_Hist"] = round(float(r.get(f"{tf}_MACD_Hist", np.nan)), 4)
            row_out[f"{tf}_CCI"] = round(float(r.get(f"{tf}_CCI", np.nan)), 1)
            row_out[f"{tf}_BB_Pos"] = round(float(r.get(f"{tf}_BB_Position", np.nan)), 3)
            row_out[f"{tf}_Stoch_K"] = round(float(r.get(f"{tf}_Stoch_K", np.nan)), 1)

        stop_forensic_rows.append(row_out)
        png_map_rows.append({
            "StopNo": idx + 1, "GlobalSignalID": r["GlobalSignalID"], "Step1FillTime": r["Step1FillTime"],
            "Direction": r["Direction"], "ExecutedInRuns": "|".join(exec_in),
            "BlockedByFilters": row_out["BlockedByFilters"], "PNG_MatchedCount": len(matches),
            "PNG_PrimaryBuild": best_png_build, "PNG_PrimaryPath": best_png_path,
        })

    stops_df = pd.DataFrame(stop_forensic_rows)
    stops_df.to_csv(RES_DIR / "02d_all_26_unique_stops_forensics_6tf.csv", index=False)
    pd.DataFrame(png_map_rows).to_csv(RES_DIR / "02f_stop_screenshots_mapping.csv", index=False)

    print(f"  Matched PNGs for {int((stops_df['PNG_MatchedCount'] > 0).sum())}/26 unique stops (100% expected)!")
    print("\n  ALL 26 UNIQUE REAL MT5 STOPS SUMMARY:")
    print(stops_df[["StopNo", "GlobalSignalID", "Step1FillTime", "Direction", "MaxStep", "FinalProfit_USD", "ExecutedInRuns", "ClausesTriggered", "S4_M15_ADX_AgainstOnly", "S4_M30_ADXSlope5", "S4_PreEntry_D_bps", "H1_ADX", "H4_ADX", "Gann_AlignedHTF4"]].to_string(index=False))

    print("\n=== [6/6] Simpler-Filter Collateral Analysis on the 4 R1-Surviving Stops + All 26 Stops ===")
    # Evaluate single-clause simpler filters on R0 realized + B1_SIG1861 to quantify stops removed vs collateral healthy trades!
    pool26 = pd.concat([r0_real, stops_fs.merge(
        base[["GlobalSignalID", "Fail_M15ADX30", "Fail_M30Slope05", "Fail_DBps22",
              "Gann_FanAlignedCount_6TF", "Gann_FanAlignedCount_HTF4", "Gann_1x1AlignedCount_HTF4",
              "Gann_M15_FanAligned", "Gann_M30_FanAligned", "Gann_H1_FanAligned", "Gann_H4_FanAligned",
              "Gann_M15_SignedDistATR", "Gann_H1_SignedDistATR", "Gann_H4_SignedDistATR"] + dc_cols],
        on="GlobalSignalID", how="left"
    )], ignore_index=True)

    # Direction-aligned helper columns for simpler filter testing
    is_b = pool26["Direction"].str.upper() == "BUY"
    for tf in TFS:
        pool26[f"{tf}_ADX_Ag"] = np.where(
            is_b,
            np.where(pool26[f"{tf}_DIMinus"] > pool26[f"{tf}_DIPlus"], pool26[f"{tf}_ADX"], 0.0),
            np.where(pool26[f"{tf}_DIPlus"] > pool26[f"{tf}_DIMinus"], pool26[f"{tf}_ADX"], 0.0),
        )
        pool26[f"{tf}_EMA20Slope_Ag"] = np.where(is_b, -pool26[f"{tf}_EMA20Slope5ATR"], pool26[f"{tf}_EMA20Slope5ATR"])
        pool26[f"{tf}_EMA200Dist_Ag"] = np.where(is_b, -pool26[f"{tf}_EMA200DistATR"], pool26[f"{tf}_EMA200DistATR"])

    simple_tests = [
        ("M15_ADX_Ag <= 30 (R4)", pool26["S4_M15_ADX_AgainstOnly"] <= 30.0),
        ("M15_ADX_Ag <= 25", pool26["S4_M15_ADX_AgainstOnly"] <= 25.0),
        ("M30_ADX_Ag <= 30", pool26["M30_ADX_Ag"] <= 30.0),
        ("M30_ADX_Ag <= 25", pool26["M30_ADX_Ag"] <= 25.0),
        ("H1_ADX_Ag <= 30", pool26["H1_ADX_Ag"] <= 30.0),
        ("H1_ADX_Ag <= 25", pool26["H1_ADX_Ag"] <= 25.0),
        ("H4_ADX_Ag <= 30", pool26["H4_ADX_Ag"] <= 30.0),
        ("M30_ADXSlope5 <= 0.5", pool26["S4_M30_ADXSlope5"] <= 0.5),
        ("M15_ADXSlope5 <= 0.5", pool26["M15_ADXSlope5"] <= 0.5),
        ("H1_ADXSlope5 <= 0.5", pool26["H1_ADXSlope5"] <= 0.5),
        ("D_bps <= 22.0", pool26["S4_PreEntry_D_bps"] <= 22.0),
        ("D_bps <= 18.0", pool26["S4_PreEntry_D_bps"] <= 18.0),
        ("Gann_HTF4_Aligned >= 1", pool26["Gann_FanAlignedCount_HTF4"] >= 1),
        ("Gann_HTF4_Aligned >= 2", pool26["Gann_FanAlignedCount_HTF4"] >= 2),
        ("Gann_H1_FanAligned == 1", pool26["Gann_H1_FanAligned"] == 1),
        ("Not_CounterEMA200 (CounterEMA200==0)", pool26["CounterEMA200"] == 0),
        ("M15_EMA20Slope_Ag <= 0.20", pool26["M15_EMA20Slope_Ag"] <= 0.20),
        ("H1_EMA20Slope_Ag <= 0.15", pool26["H1_EMA20Slope_Ag"] <= 0.15),
    ]
    r0_only_mask = pool26["GlobalSignalID"].isin(set(r0_real["GlobalSignalID"]))
    r0_h_tot = int((r0_only_mask & (pool26["FinalProfit"] > 0)).sum())
    r0_s_tot = int((r0_only_mask & (pool26["FinalEvent"].str.upper() == "STOP")).sum())
    r1_surv_ids = set(stops_df.loc[stops_df["ClausesTriggered"] == "NONE_SURVIVED_R1", "GlobalSignalID"])

    sf_rows = []
    for label, pass_mask in simple_tests:
        rej = ~pass_mask.fillna(False)
        r0_rej_s = int((r0_only_mask & rej & (pool26["FinalEvent"].str.upper() == "STOP")).sum())
        r0_rej_h = int((r0_only_mask & rej & (pool26["FinalProfit"] > 0)).sum())
        r0_keep_s4p = int((r0_only_mask & pass_mask.fillna(False) & (pool26["MaxStep"] >= 4)).sum())
        r0_keep_n = int((r0_only_mask & pass_mask.fillna(False)).sum())
        r0_keep_net = round(float(pool26.loc[r0_only_mask & pass_mask.fillna(False), "FinalProfit"].sum()), 2)
        surv4_caught = int((rej & pool26["GlobalSignalID"].isin(r1_surv_ids)).sum())
        sf_rows.append({
            "SimpleFilter": label,
            "R0_Kept_Setups": r0_keep_n,
            "R0_Healthy_Retained_Pct": round(100.0 * (r0_h_tot - r0_rej_h) / r0_h_tot, 2),
            "R0_Stops_Removed_of25": r0_rej_s,
            "R0_Stops_Remaining_of25": r0_s_tot - r0_rej_s,
            "R1_4SurvivingStops_Caught_of4": surv4_caught,
            "Collateral_Healthy_Removed": r0_rej_h,
            "HealthyLost_Per_StopRemoved": round(r0_rej_h / r0_rej_s, 1) if r0_rej_s > 0 else 999.0,
            "Kept_Step4Plus_Rate_Pct": round(100.0 * r0_keep_s4p / r0_keep_n, 2) if r0_keep_n else 0.0,
            "R0_Subset_Net_USD": r0_keep_net,
        })
    sf_df = pd.DataFrame(sf_rows)
    sf_df.to_csv(RES_DIR / "02e_stop_simpler_filter_collateral_analysis.csv", index=False)
    print("\n  Simpler-Filter Collateral & R1-Surviving-4-Stop Catch Table:")
    print(sf_df.to_string(index=False))

    print("\nSCRIPT 02 COMPLETED SUCCESSFULLY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
