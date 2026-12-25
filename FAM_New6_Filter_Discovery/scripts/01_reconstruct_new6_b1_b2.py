#!/usr/bin/env python3
"""
FAM New6 Filter Discovery — Script 01: Direct GitHub New6 Verification & B1+B2 Reconstruction
Tasks 1, 2, 3:
  1. Directly verify & extract origin/main:New6/Files.{z01,z02,zip} from GitHub checkout (read-only).
  2. Reconstruct B1 (RunTag=1388707200) and B2 (RunTag=1593302400) preserving exact origin & original IDs.
  3. Build full leak-free, scale-invariant master datasets for:
       - ALL 7,637 raw signals (B1=3,224 + B2=4,413)
       - ALL 2,152 executed setups (B1=936 + B2=1,216; 2,151 completed + 1 EOT_OPEN)
  4. Verify 100% reconciliation against ground-truth metrics & zero lookahead.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_New6_Filter_Discovery"
RES_DIR = OUT_ROOT / "results"
TMP_ROOT = pathlib.Path("/tmp/fam_new6_raw")
EXTRACTED_FILES = TMP_ROOT / "extracted" / "Files"

RES_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_extracted_from_github() -> Dict:
    """Verify origin/main:New6 blobs directly from Git and extract cleanly if needed."""
    main_commit = subprocess.check_output(
        ["git", "rev-parse", "origin/main"], cwd=REPO_ROOT
    ).decode().strip()
    ls_out = subprocess.check_output(
        ["git", "ls-tree", "-r", "-l", "origin/main", "New6"], cwd=REPO_ROOT
    ).decode().strip().splitlines()

    blobs = []
    split_dir = TMP_ROOT / "split"
    split_dir.mkdir(parents=True, exist_ok=True)
    for line in ls_out:
        parts = line.split()
        blob_sha1 = parts[2]
        blob_size = int(parts[3])
        rel_path = parts[4]
        fname = pathlib.Path(rel_path).name
        dest = split_dir / fname
        if not dest.exists() or dest.stat().st_size != blob_size:
            raw = subprocess.check_output(
                ["git", "cat-file", "blob", f"origin/main:{rel_path}"], cwd=REPO_ROOT
            )
            dest.write_bytes(raw)
        blobs.append({
            "repo_path": rel_path,
            "git_blob_sha1": blob_sha1,
            "size_bytes": blob_size,
            "sha256": sha256_file(dest),
        })

    combined_zip = TMP_ROOT / "combined.zip"
    if not combined_zip.exists():
        subprocess.check_call(
            ["zip", "-s", "0", str(split_dir / "Files.zip"), "--out", str(combined_zip)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # Verify CRC32 of combined.zip
    with zipfile.ZipFile(combined_zip, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt CRC32 in zip member: {bad}"
        member_count = len([m for m in zf.infolist() if not m.is_dir()])
        if not EXTRACTED_FILES.exists():
            zf.extractall(TMP_ROOT / "extracted")

    # Audit extracted files & detect B2-overwritten single-name CSVs
    all_files = sorted([p for p in EXTRACTED_FILES.rglob("*") if p.is_file()])
    single_name_overwritten = [
        "PositionOpenDataset_XAUUSD.csv",
        "PositionOpenIndicatorStats_XAUUSD.csv",
        "PositionOpenSummary_XAUUSD.txt",
        "Step1_OutcomeComparison_XAUUSD.csv",
        "Step1_OutcomeComparison_Summary_XAUUSD.csv",
        "StepPlacementResearch_XAUUSD.csv",
        "MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv",
        "ProfileStats_XAUUSD_D_FULL.csv",
    ]
    overwritten_audit = []
    for fname in single_name_overwritten:
        p = EXTRACTED_FILES / fname
        if p.exists():
            overwritten_audit.append({
                "file": fname,
                "size_bytes": p.stat().st_size,
                "status": "OVERWRITTEN_BY_B2_EXCLUDED_FROM_B1_B2_MASTER",
            })

    return {
        "origin_main_commit": main_commit,
        "archive_blobs": blobs,
        "crc32_errors": 0,
        "zip_file_members": member_count,
        "extracted_file_count": len(all_files),
        "single_name_b2_overwritten_excluded": overwritten_audit,
    }


def parse_pivot_keys(series: pd.Series) -> pd.DataFrame:
    pat = re.compile(
        r"P1=([^|]+)\|([^|]+)\|([^;]+);"
        r"P2=([^|]+)\|([^|]+)\|([^;]+);"
        r"P3=([^|]+)\|([^|]+)\|([^;]+)"
    )
    rows = []
    for val in series.astype(str):
        m = pat.match(val.strip())
        if m:
            rows.append((
                m.group(1) + ":00", float(m.group(2)), float(m.group(3)),
                m.group(4) + ":00", float(m.group(5)), float(m.group(6)),
                m.group(7) + ":00", float(m.group(8)), float(m.group(9)),
            ))
        else:
            rows.append((None, np.nan, np.nan, None, np.nan, np.nan, None, np.nan, np.nan))
    return pd.DataFrame(
        rows,
        columns=[
            "PK_P1Time", "PK_P1Price", "PK_P1RSI",
            "PK_P2Time", "PK_P2Price", "PK_P2RSI",
            "PK_P3Time", "PK_P3Price", "PK_P3RSI",
        ],
        index=series.index,
    )


def pivot_gann_6tf(gann_df: pd.DataFrame, sg_df: pd.DataFrame) -> pd.DataFrame:
    """Pivot GannSignal.csv (6 rows per SignalTime) into 1 wide row per SignalID within batch."""
    g = gann_df.copy()
    g.columns = [c.lstrip("\ufeff") for c in g.columns]
    # Validate causal timestamps
    assert (pd.to_datetime(g.loc[g["Valid"] == 1, "Anchor2Time"]) <= pd.to_datetime(g.loc[g["Valid"] == 1, "SignalTime"])).all(), \
        "Gann Anchor2Time lookahead detected!"

    # Map SignalTime + Side -> exact row index in sg_df
    # Note: Verify exact uniqueness of (SignalTime, Side) in sg_df within batch
    assert not sg_df.duplicated(subset=["SignalTime", "Direction"]).any(), "Duplicate (SignalTime, Direction) in SignalGate"

    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    base = sg_df[["OrigSignalID", "SignalTime", "Direction"]].copy()
    dir_sign = np.where(base["Direction"] == "BUY", 1.0, -1.0)

    for tf in tfs:
        sub = g[g["Timeframe"] == tf].copy()
        assert len(sub) == len(sg_df), f"Gann {tf} len mismatch: {len(sub)} vs {len(sg_df)}"
        sub = sub.rename(columns={"Side": "Direction"})
        keep_cols = [
            "SignalTime", "Direction", "Valid", "PrimaryFanBullish", "Above1x1",
            "SignedDistance1x1ATR", "SlopePricePerBar", "ATR14", "AnchorAgeBars",
            "WaveBars", "Zone",
        ]
        sub = sub[keep_cols].copy()
        m = base[["SignalTime", "Direction"]].merge(sub, on=["SignalTime", "Direction"], how="left", validate="one_to_one")
        valid = m["Valid"].fillna(0).astype(int)
        bull = m["PrimaryFanBullish"].astype(float)
        # Trade-direction aligned Gann fan: 1 if (BUY & Bull==1) or (SELL & Bull==0), NaN if invalid
        aligned = np.where(
            valid == 1,
            np.where(((base["Direction"] == "BUY") & (bull == 1)) | ((base["Direction"] == "SELL") & (bull == 0)), 1.0, 0.0),
            np.nan,
        )
        above_dir = np.where(
            valid == 1,
            np.where(((base["Direction"] == "BUY") & (m["Above1x1"] == 1)) | ((base["Direction"] == "SELL") & (m["Above1x1"] == 0)), 1.0, 0.0),
            np.nan,
        )
        dist_dir = np.where(valid == 1, dir_sign * pd.to_numeric(m["SignedDistance1x1ATR"], errors="coerce"), np.nan)
        atr14 = pd.to_numeric(m["ATR14"], errors="coerce").replace(0, np.nan)
        slope_atr_dir = np.where(valid == 1, dir_sign * pd.to_numeric(m["SlopePricePerBar"], errors="coerce") / atr14, np.nan)

        base[f"Gann_{tf}_Valid"] = valid.values
        base[f"Gann_{tf}_Aligned"] = aligned
        base[f"Gann_{tf}_Above1x1_Dir"] = above_dir
        base[f"Gann_{tf}_Dist1x1ATR_Dir"] = dist_dir
        base[f"Gann_{tf}_SlopeATR_Dir"] = slope_atr_dir
        base[f"Gann_{tf}_AnchorAgeBars"] = np.where(valid == 1, pd.to_numeric(m["AnchorAgeBars"], errors="coerce"), np.nan)
        base[f"Gann_{tf}_WaveBars"] = np.where(valid == 1, pd.to_numeric(m["WaveBars"], errors="coerce"), np.nan)
        base[f"Gann_{tf}_Zone"] = m["Zone"].values

    al_all = [f"Gann_{tf}_Aligned" for tf in tfs]
    al_htf = [f"Gann_{tf}_Aligned" for tf in ["M15", "M30", "H1", "H4"]]
    dist_htf = [f"Gann_{tf}_Dist1x1ATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]

    base["Gann_Valid_Count"] = base[[f"Gann_{tf}_Valid" for tf in tfs]].sum(axis=1)
    base["Gann_Aligned_Count"] = base[al_all].sum(axis=1, min_count=1)
    base["Gann_Against_Count"] = base["Gann_Valid_Count"] - base["Gann_Aligned_Count"]
    base["Gann_HTF_Aligned_Count"] = base[al_htf].sum(axis=1, min_count=1)
    base["Gann_HTF_Against_Count"] = base[[f"Gann_{tf}_Valid" for tf in ["M15", "M30", "H1", "H4"]]].sum(axis=1) - base["Gann_HTF_Aligned_Count"]
    base["Gann_HTF_MeanDist1x1ATR_Dir"] = base[dist_htf].mean(axis=1)

    return base.drop(columns=["SignalTime", "Direction"])


def match_divergence_candidates(sg_df: pd.DataFrame, dc_path: pathlib.Path) -> pd.DataFrame:
    """
    Stream DivergenceCandidates.csv and join onto ALL raw signals in sg_df.
    Priority 1: Exact (ConfirmationTime==SignalTime, Side==Direction, P1Time, P2Time, P3Time) -> DC_ExactPivotMatch=1
    Priority 2: Exact (ConfirmationTime==SignalTime, Side==Direction) closest (P3Price, P1Price) -> DC_ExactPivotMatch=0
    Strictly enforces ConfirmationTime <= SignalTime (zero lookahead).
    """
    key_df = sg_df[[
        "OrigSignalID", "SignalTime", "Direction",
        "PK_P1Time", "PK_P2Time", "PK_P3Time", "PK_P1Price", "PK_P3Price",
    ]].copy()
    sig_set = set(zip(key_df["SignalTime"], key_df["Direction"]))

    use_cols = [
        "ConfirmationTime", "Side", "P1Time", "P2Time", "P3Time", "P1Price", "P3Price",
        "PatternType", "PivotScale", "RSILag1", "RSILag2", "RSILag3",
        "Gap12", "Gap23", "Span", "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread",
        "PromP1ATR14", "PromP2ATR14", "PromP3ATR14", "MinPromATR14", "GapSymmetry",
        "LineClearPass", "LegacyFiltersPass", "LegacyZonePass",
        "QualityScore", "PriceScore", "RSIScore", "ProminenceScore", "SymmetryScore", "ZoneScore",
    ]
    kept = []
    for chunk in pd.read_csv(dc_path, sep=";", usecols=use_cols, chunksize=200_000, low_memory=False):
        mask = [k in sig_set for k in zip(chunk["ConfirmationTime"], chunk["Side"])]
        if any(mask):
            kept.append(chunk.loc[mask].copy())
    cand = pd.concat(kept, ignore_index=True) if kept else pd.DataFrame(columns=use_cols)

    scale_rank_map = {"SUPER_MINOR": 1, "MINOR": 2, "MID_MAJOR": 3, "MAJOR": 4}
    cand["DC_PivotScaleRank"] = cand["PivotScale"].map(scale_rank_map).fillna(0).astype(int)

    m = key_df.merge(
        cand,
        left_on=["SignalTime", "Direction"],
        right_on=["ConfirmationTime", "Side"],
        how="left",
    )
    m["DC_Matched"] = m["QualityScore"].notna().astype(int)
    m["DC_ExactPivotMatch"] = (
        (m["PK_P1Time"] == m["P1Time"]) &
        (m["PK_P2Time"] == m["P2Time"]) &
        (m["PK_P3Time"] == m["P3Time"])
    ).astype(int)
    # Count how many pivot scales confirmed this exact pivot triple
    exact_scale_counts = (
        m[m["DC_ExactPivotMatch"] == 1]
        .groupby("OrigSignalID")["PivotScale"]
        .nunique()
        .rename("DC_ExactScaleCount")
    )
    exact_max_scale = (
        m[m["DC_ExactPivotMatch"] == 1]
        .groupby("OrigSignalID")["DC_PivotScaleRank"]
        .max()
        .rename("DC_ExactMaxScaleRank")
    )

    m["_pdiff"] = (m["PK_P3Price"] - m["P3Price"]).abs().fillna(1e9) + (m["PK_P1Price"] - m["P1Price"]).abs().fillna(1e9)
    m = m.sort_values(
        ["OrigSignalID", "DC_ExactPivotMatch", "_pdiff", "DC_PivotScaleRank", "QualityScore"],
        ascending=[True, False, True, False, False],
    )
    best = m.drop_duplicates(subset=["OrigSignalID"], keep="first").copy()
    best = best.merge(exact_scale_counts, on="OrigSignalID", how="left")
    best = best.merge(exact_max_scale, on="OrigSignalID", how="left")
    best["DC_ExactScaleCount"] = best["DC_ExactScaleCount"].fillna(0).astype(int)
    best["DC_ExactMaxScaleRank"] = best["DC_ExactMaxScaleRank"].fillna(0).astype(int)

    rename_map = {
        "PatternType": "DC_PatternType",
        "PivotScale": "DC_PivotScale",
        "RSILag1": "DC_RSILag1",
        "RSILag2": "DC_RSILag2",
        "RSILag3": "DC_RSILag3",
        "Gap12": "DC_Gap12",
        "Gap23": "DC_Gap23",
        "Span": "DC_Span",
        "PriceSpreadATR4": "DC_PriceSpreadATR4",
        "PriceSpreadATR14": "DC_PriceSpreadATR14",
        "RSISpread": "DC_RSISpread",
        "PromP1ATR14": "DC_PromP1ATR14",
        "PromP2ATR14": "DC_PromP2ATR14",
        "PromP3ATR14": "DC_PromP3ATR14",
        "MinPromATR14": "DC_MinPromATR14",
        "GapSymmetry": "DC_GapSymmetry",
        "LineClearPass": "DC_LineClearPass",
        "LegacyFiltersPass": "DC_LegacyFiltersPass",
        "LegacyZonePass": "DC_LegacyZonePass",
        "QualityScore": "DC_QualityScore",
        "PriceScore": "DC_PriceScore",
        "RSIScore": "DC_RSIScore",
        "ProminenceScore": "DC_ProminenceScore",
        "SymmetryScore": "DC_SymmetryScore",
        "ZoneScore": "DC_ZoneScore",
    }
    out_cols = ["OrigSignalID", "DC_Matched", "DC_ExactPivotMatch", "DC_ExactScaleCount", "DC_ExactMaxScaleRank", "DC_PivotScaleRank"] + list(rename_map.keys())
    return best[out_cols].rename(columns=rename_map)


def compute_closedt_maxdd(df_comp: pd.DataFrame) -> Tuple[float, str, str]:
    """Exact CloseDT realized balance MaxDD matching validator_audit_v4."""
    if len(df_comp) == 0:
        return 0.0, "", ""
    s = df_comp.sort_values(["CloseTime_dt", "GlobalSetupSeq"]).reset_index(drop=True)
    eq = s["FinalProfit"].cumsum().values
    # Include initial 0 equity before first close
    eq_full = np.concatenate([[0.0], eq])
    running_peak = np.maximum.accumulate(eq_full)
    dd = running_peak - eq_full
    idx = int(np.argmax(dd))
    max_dd = float(dd[idx])
    if idx == 0:
        return 0.0, "", ""
    trough_dt = str(s.loc[idx - 1, "CloseTime"])
    peak_idx = int(np.argmax(eq_full[: idx + 1]))
    peak_dt = "START" if peak_idx == 0 else str(s.loc[peak_idx - 1, "CloseTime"])
    return max_dd, peak_dt, trough_dt


def engineer_setup_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create leak-free, trade-direction-aligned, scale-invariant entry features."""
    out = df.copy()
    dir_sign = np.where(out["Direction"] == "BUY", 1.0, -1.0)
    out["DirSign"] = dir_sign
    out["IsBUY"] = (out["Direction"] == "BUY").astype(int)

    # Targets
    out["IsCompleted"] = (out["FinalEvent"] != "EOT_OPEN").astype(int)
    out["Y_Stop"] = (out["FinalEvent"] == "STOP").astype(int)
    out["Y_TP"] = (out["FinalEvent"] == "TP").astype(int)
    out["Y_Step2Plus"] = (out["MaxStep"] >= 2).astype(int)
    out["Y_Step3Plus"] = (out["MaxStep"] >= 3).astype(int)
    out["Y_Step4Plus"] = (out["MaxStep"] >= 4).astype(int)
    out["Y_Step4Exact"] = (out["MaxStep"] == 4).astype(int)
    out["Y_Step5"] = (out["MaxStep"] >= 5).astype(int)
    # Ordinal risk severity: 0=Clean TP (Step1-3), 1=Step4 TP Survivor, 2=Step5 TP Survivor, 3=STOP
    out["Y_RiskOrdinal"] = np.where(
        out["Y_Stop"] == 1, 3,
        np.where(out["Y_Step5"] == 1, 2, np.where(out["Y_Step4Plus"] == 1, 1, 0))
    )

    # Scale-invariant volatility & execution friction
    fill_px = pd.to_numeric(out["FillPrice"], errors="coerce").replace(0, np.nan)
    atr_d = pd.to_numeric(out["ATRDistance"], errors="coerce").replace(0, np.nan)
    out["D_bps"] = (atr_d / fill_px) * 10000.0
    out["Spread_bps"] = (pd.to_numeric(out["SpreadPoints"], errors="coerce") * 0.01 / fill_px) * 10000.0
    out["SpreadToD_Calc"] = (pd.to_numeric(out["SpreadPoints"], errors="coerce") * 0.01) / atr_d
    # Verify R33 RawD_bps
    out["RawD_bps"] = (pd.to_numeric(out["R33_RawD"], errors="coerce") / pd.to_numeric(out["ReferencePrice"], errors="coerce").replace(0, np.nan)) * 10000.0

    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    for tf in tfs:
        atr_tf = pd.to_numeric(out[f"{tf}_ATR"], errors="coerce").replace(0, np.nan)
        out[f"{tf}_ATR_bps"] = (atr_tf / fill_px) * 10000.0
        out[f"{tf}_RSI_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_RSI"], errors="coerce") - 50.0)
        out[f"{tf}_RSISlope5_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_RSISlope5"], errors="coerce")
        out[f"{tf}_EMA200DistATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_EMA200DistATR"], errors="coerce")
        out[f"{tf}_EMA20Slope5ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_EMA20Slope5ATR"], errors="coerce")
        out[f"{tf}_EMA50Slope5ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_EMA50Slope5ATR"], errors="coerce")
        out[f"{tf}_EMA200Slope5ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_EMA200Slope5ATR"], errors="coerce")
        out[f"{tf}_EMAGap2050ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_EMAGap2050ATR"], errors="coerce")
        out[f"{tf}_EMAGap50200ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_EMAGap50200ATR"], errors="coerce")
        out[f"{tf}_CCI_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_CCI"], errors="coerce")
        out[f"{tf}_CCISlope5_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_CCISlope5"], errors="coerce")
        out[f"{tf}_ROC5_ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_ROC5_ATR"], errors="coerce")
        out[f"{tf}_ROC10_ATR_Dir"] = dir_sign * pd.to_numeric(out[f"{tf}_ROC10_ATR"], errors="coerce")
        out[f"{tf}_MACD_Main_ATR_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_MACD_Main"], errors="coerce") / atr_tf)
        out[f"{tf}_MACD_Hist_ATR_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_MACD_Hist"], errors="coerce") / atr_tf)
        out[f"{tf}_BB_Pos_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_BB_Position"], errors="coerce") - 0.5)
        out[f"{tf}_Stoch_K_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_Stoch_K"], errors="coerce") - 50.0)
        out[f"{tf}_Stoch_D_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_Stoch_D"], errors="coerce") - 50.0)
        out[f"{tf}_WPR_Dir"] = dir_sign * (pd.to_numeric(out[f"{tf}_WPR"], errors="coerce") + 50.0)
        # Directional-hostile ADX: ADX when DI is against trade, else 0; plus signed ADX = ADX * sign(DI_Aligned)
        di_al = pd.to_numeric(out[f"{tf}_DI_Aligned"], errors="coerce")
        adx = pd.to_numeric(out[f"{tf}_ADX"], errors="coerce")
        out[f"{tf}_ADX_DirSigned"] = np.where(di_al >= 0, adx, -adx)
        out[f"{tf}_ADX_AgainstOnly"] = np.where(di_al < 0, adx, 0.0)
        # EMA200 aligned flag (1=price on trade side of EMA200, 0=counter)
        out[f"{tf}_EMA200_Aligned"] = (out[f"{tf}_EMA200DistATR_Dir"] >= 0).astype(float)
        out.loc[out[f"{tf}_EMA200DistATR_Dir"].isna(), f"{tf}_EMA200_Aligned"] = np.nan

    # Cross-TF ATR ratios (scale-invariant)
    out["ATR_Ratio_M1_M5"] = pd.to_numeric(out["M1_ATR"], errors="coerce") / pd.to_numeric(out["M5_ATR"], errors="coerce").replace(0, np.nan)
    out["ATR_Ratio_M1_M15"] = pd.to_numeric(out["M1_ATR"], errors="coerce") / pd.to_numeric(out["M15_ATR"], errors="coerce").replace(0, np.nan)
    out["ATR_Ratio_M1_H1"] = pd.to_numeric(out["M1_ATR"], errors="coerce") / pd.to_numeric(out["H1_ATR"], errors="coerce").replace(0, np.nan)
    out["ATR_Ratio_M5_H1"] = pd.to_numeric(out["M5_ATR"], errors="coerce") / pd.to_numeric(out["H1_ATR"], errors="coerce").replace(0, np.nan)
    out["ATR_Ratio_M15_H4"] = pd.to_numeric(out["M15_ATR"], errors="coerce") / pd.to_numeric(out["H4_ATR"], errors="coerce").replace(0, np.nan)
    out["D_to_M5_ATR"] = atr_d / pd.to_numeric(out["M5_ATR"], errors="coerce").replace(0, np.nan)
    out["D_to_M15_ATR"] = atr_d / pd.to_numeric(out["M15_ATR"], errors="coerce").replace(0, np.nan)
    out["D_to_H1_ATR"] = atr_d / pd.to_numeric(out["H1_ATR"], errors="coerce").replace(0, np.nan)

    # Multi-TF Aggregates (DI, EMA200, ADX, Oscillators)
    di_all = [f"{tf}_DI_Aligned" for tf in tfs]
    di_htf = [f"{tf}_DI_Aligned" for tf in ["M15", "M30", "H1", "H4"]]
    di_ltf = [f"{tf}_DI_Aligned" for tf in ["M1", "M5"]]
    out["DI_HTF_AgainstCount"] = (out[di_htf] < 0).sum(axis=1)
    out["DI_LTF_AgainstCount"] = (out[di_ltf] < 0).sum(axis=1)
    out["DI_MeanAligned_6TF"] = out[di_all].mean(axis=1)
    out["DI_MeanAligned_HTF"] = out[di_htf].mean(axis=1)
    out["DI_MinAligned_6TF"] = out[di_all].min(axis=1)
    out["DI_MinAligned_HTF"] = out[di_htf].min(axis=1)
    out["DI_SumAgainstMag_6TF"] = (-out[di_all].clip(upper=0)).sum(axis=1)
    out["DI_SumAgainstMag_HTF"] = (-out[di_htf].clip(upper=0)).sum(axis=1)

    ema_al = [f"{tf}_EMA200_Aligned" for tf in tfs]
    ema_htf = [f"{tf}_EMA200_Aligned" for tf in ["M15", "M30", "H1", "H4"]]
    out["EMA200_AgainstCount_6TF"] = (out[ema_al] == 0).sum(axis=1)
    out["EMA200_AgainstCount_HTF"] = (out[ema_htf] == 0).sum(axis=1)
    out["EMA200_MeanDistATR_Dir_6TF"] = out[[f"{tf}_EMA200DistATR_Dir" for tf in tfs]].mean(axis=1)
    out["EMA200_MeanDistATR_Dir_HTF"] = out[[f"{tf}_EMA200DistATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["EMA200_MinDistATR_Dir_HTF"] = out[[f"{tf}_EMA200DistATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].min(axis=1)
    out["EMA20Slope_MeanDir_HTF"] = out[[f"{tf}_EMA20Slope5ATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["EMA50Slope_MeanDir_HTF"] = out[[f"{tf}_EMA50Slope5ATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["EMAGap2050_MeanDir_HTF"] = out[[f"{tf}_EMAGap2050ATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)

    out["ADX_Mean_6TF"] = out[[f"{tf}_ADX" for tf in tfs]].mean(axis=1)
    out["ADX_Mean_HTF"] = out[[f"{tf}_ADX" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["ADX_Max_HTF"] = out[[f"{tf}_ADX" for tf in ["M15", "M30", "H1", "H4"]]].max(axis=1)
    out["ADX_DirSigned_Mean_6TF"] = out[[f"{tf}_ADX_DirSigned" for tf in tfs]].mean(axis=1)
    out["ADX_DirSigned_Mean_HTF"] = out[[f"{tf}_ADX_DirSigned" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["ADX_AgainstOnly_Mean_6TF"] = out[[f"{tf}_ADX_AgainstOnly" for tf in tfs]].mean(axis=1)
    out["ADX_AgainstOnly_Mean_HTF"] = out[[f"{tf}_ADX_AgainstOnly" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)

    out["RSI_Dir_Mean_HTF"] = out[[f"{tf}_RSI_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["RSI_Dir_Min_HTF"] = out[[f"{tf}_RSI_Dir" for tf in ["M15", "M30", "H1", "H4"]]].min(axis=1)
    out["RSISlope5_Dir_Mean_HTF"] = out[[f"{tf}_RSISlope5_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["CCI_Dir_Mean_HTF"] = out[[f"{tf}_CCI_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["BB_Pos_Dir_Mean_HTF"] = out[[f"{tf}_BB_Pos_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["ROC5_ATR_Dir_Mean_HTF"] = out[[f"{tf}_ROC5_ATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)
    out["MACD_Hist_ATR_Dir_Mean_HTF"] = out[[f"{tf}_MACD_Hist_ATR_Dir" for tf in ["M15", "M30", "H1", "H4"]]].mean(axis=1)

    # Exact reproduction of 6,341 report's 5-flag severe counter-trend pressure count (for Task 10 comparison!)
    # From r04_filters_adaptive_wf_stats.py — verify flags explicitly in script 04 too!
    f1 = (out["M15_RSI_Dir"] < -15.0).astype(int)
    f2 = (out["M30_CCI_Dir"] < -120.0).astype(int)
    f3 = (out["M15_BB_Pos_Dir"] < -0.40).astype(int)
    f4 = (out["H1_DI_Aligned"] < -10.0).astype(int)
    f5 = (out["M30_EMA20Slope5ATR_Dir"] < -0.05).astype(int)
    out["BadFlags5_Proxy"] = f1 + f2 + f3 + f4 + f5

    # Divergence & Pivot symmetric scale-invariant features
    out["P1P3_RSI_Delta"] = (pd.to_numeric(out["P3RSI"], errors="coerce") - pd.to_numeric(out["P1RSI"], errors="coerce")).abs()
    out["P1P2_RSI_Delta"] = (pd.to_numeric(out["P2RSI"], errors="coerce") - pd.to_numeric(out["P1RSI"], errors="coerce")).abs()
    out["P2P3_RSI_Delta"] = (pd.to_numeric(out["P3RSI"], errors="coerce") - pd.to_numeric(out["P2RSI"], errors="coerce")).abs()
    out["P1P3_Price_Abs"] = (pd.to_numeric(out["P3Price"], errors="coerce") - pd.to_numeric(out["P1Price"], errors="coerce")).abs()
    out["P1P3_Price_M1ATR"] = out["P1P3_Price_Abs"] / pd.to_numeric(out["M1_ATR"], errors="coerce").replace(0, np.nan)
    out["P1P3_Price_to_D"] = out["P1P3_Price_Abs"] / atr_d
    out["P1P3_Price_bps"] = (out["P1P3_Price_Abs"] / fill_px) * 10000.0
    out["P3_RSI_Extremeness"] = np.where(
        out["Direction"] == "BUY",
        50.0 - pd.to_numeric(out["P3RSI"], errors="coerce"),
        pd.to_numeric(out["P3RSI"], errors="coerce") - 50.0,
    )
    out["P1_RSI_Extremeness"] = np.where(
        out["Direction"] == "BUY",
        50.0 - pd.to_numeric(out["P1RSI"], errors="coerce"),
        pd.to_numeric(out["P1RSI"], errors="coerce") - 50.0,
    )
    out["P3_PriceDistToFill_ATR"] = dir_sign * (fill_px - pd.to_numeric(out["P3Price"], errors="coerce")) / pd.to_numeric(out["M1_ATR"], errors="coerce").replace(0, np.nan)
    out["DivGap_Min"] = out[["DivGap12", "DivGap23"]].min(axis=1)
    out["DivGap_Max"] = out[["DivGap12", "DivGap23"]].max(axis=1)
    out["DivGap_Symmetry_RX"] = out["DivGap_Min"] / out["DivGap_Max"].replace(0, np.nan)

    # Market structure & Room & Candle directional-aligned
    rpos = pd.to_numeric(out["RangePositionSinceBOS"], errors="coerce")
    out["Dir_RangePosSinceBOS"] = np.where(
        rpos < 0, np.nan,
        np.where(out["Direction"] == "BUY", rpos, 1.0 - rpos),
    )
    out["RoomRatio_H1"] = pd.to_numeric(out["RoomAgainstATR_H1"], errors="coerce") / (
        pd.to_numeric(out["RoomWithATR_H1"], errors="coerce").abs() + 0.1
    )
    out["RoomRatio_H4"] = pd.to_numeric(out["RoomAgainstATR_H4"], errors="coerce") / (
        pd.to_numeric(out["RoomWithATR_H4"], errors="coerce").abs() + 0.1
    )
    out["RoomMin_H1H4"] = out[["RoomAgainstATR_H1", "RoomAgainstATR_H4"]].min(axis=1)
    out["SignalCLV_Dir"] = np.where(
        out["Direction"] == "BUY",
        pd.to_numeric(out["SignalCLV"], errors="coerce"),
        1.0 - pd.to_numeric(out["SignalCLV"], errors="coerce"),
    )
    out["H1_CandleDir_Aligned"] = (dir_sign * pd.to_numeric(out["H1_EntryCandleDir"], errors="coerce"))
    out["H4_CandleDir_Aligned"] = (dir_sign * pd.to_numeric(out["H4_EntryCandleDir"], errors="coerce"))
    out["H1_CandleCLV_Dir"] = np.where(
        out["Direction"] == "BUY",
        pd.to_numeric(out["H1_EntryCandleCLV"], errors="coerce"),
        1.0 - pd.to_numeric(out["H1_EntryCandleCLV"], errors="coerce"),
    )
    out["H4_CandleCLV_Dir"] = np.where(
        out["Direction"] == "BUY",
        pd.to_numeric(out["H4_EntryCandleCLV"], errors="coerce"),
        1.0 - pd.to_numeric(out["H4_EntryCandleCLV"], errors="coerce"),
    )
    # Time / Era tags
    st = pd.to_datetime(out["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
    ct = pd.to_datetime(out["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    out["Step1FillTime_dt"] = st
    out["CloseTime_dt"] = ct
    out["EntryYear"] = st.dt.year
    out["Era"] = np.where(
        st.dt.year <= 2018, "Era1_2014_2018",
        np.where(st.dt.year <= 2022, "Era2_2019_2022",
                 np.where(st.dt.year <= 2025, "Era3_2023_2025", "Holdout_2026"))
    )
    return out


def main() -> None:
    print("[01] Verifying & extracting origin/main:New6 ...")
    gh_meta = ensure_extracted_from_github()

    batches = [
        ("B1", "1388707200", "1388708522_42748140", "8575", "8323", "7352", "7813"),
        ("B2", "1593302400", "1593381900_43222578", "247930", "247710", "247053", "247271"),
    ]

    raw_parts = []
    setup_parts = []
    batch_audit = []

    for bname, tag, mtag, sg_suf, r33_suf, r35d_suf, r36b_suf in batches:
        sg = pd.read_csv(EXTRACTED_FILES / f"Phase5_SignalGate_P54_T01_CONTROL_XAUUSD_RSI_M5_M1RB_{tag}_{sg_suf}.csv")
        r33 = pd.read_csv(EXTRACTED_FILES / f"FAM_R33_XAUUSD_M0_{tag}_{r33_suf}.csv")
        gann = pd.read_csv(EXTRACTED_FILES / f"FAM_MT5Research_TESTER_123456_XAUUSD_{mtag}_GannSignal.csv", sep=";")
        feat = pd.read_csv(EXTRACTED_FILES / f"RX_XAUUSD_RX_{tag}_XAUUSD_Features.csv")
        lab = pd.read_csv(EXTRACTED_FILES / f"RX_XAUUSD_RX_{tag}_XAUUSD_Labels.csv")
        r35d = pd.read_csv(EXTRACTED_FILES / f"FAM_R35D_XAUUSD_M0_{tag}_{r35d_suf}.csv")
        r36b = pd.read_csv(EXTRACTED_FILES / f"FAM_R36B_FIX2_XAUUSD_{tag}_{r36b_suf}.csv")
        dc_path = EXTRACTED_FILES / f"FAM_MT5Research_TESTER_123456_XAUUSD_{mtag}_DivergenceCandidates.csv"

        for d in (sg, r33, gann, feat, lab, r35d, r36b):
            d.columns = [c.lstrip("\ufeff") for c in d.columns]

        # Preserve original IDs & source provenance explicitly
        sg = sg.rename(columns={"SignalID": "OrigSignalID", "SetupID": "OrigSetupID", "RunID": "SG_RunID"})
        sg["SourceBatch"] = bname
        sg["SourceRunTag"] = tag
        sg["GlobalSignalKey"] = [f"{bname}_SIG{int(x):04d}" for x in sg["OrigSignalID"]]

        # Parse PivotKeys for all raw signals
        pk = parse_pivot_keys(sg["PivotKeys"])
        sg = pd.concat([sg, pk], axis=1)

        # Verify 100% row-level alignment between SG and R33
        assert len(sg) == len(r33), f"{bname}: SG vs R33 row count mismatch"
        assert (sg["SignalTime"].astype(str).values == r33["SignalBar"].astype(str).values).all(), f"{bname}: SG vs R33 timestamp mismatch"
        r33_pref = r33.add_prefix("R33_")
        sg = pd.concat([sg.reset_index(drop=True), r33_pref.reset_index(drop=True)], axis=1)

        # Join 6-TF Gann onto ALL raw signals
        gann_wide = pivot_gann_6tf(gann, sg)
        sg = sg.merge(gann_wide, on="OrigSignalID", how="left", validate="one_to_one")

        # Join DivergenceCandidates onto ALL raw signals
        dc_matched = match_divergence_candidates(sg, dc_path)
        sg = sg.merge(dc_matched, on="OrigSignalID", how="left", validate="one_to_one")

        # Raw-signal derived features available on all 7,637 signals
        dir_sign_raw = np.where(sg["Direction"] == "BUY", 1.0, -1.0)
        ref_px = pd.to_numeric(sg["ReferencePrice"], errors="coerce").replace(0, np.nan)
        sg["RawD_bps"] = (pd.to_numeric(sg["R33_RawD"], errors="coerce") / ref_px) * 10000.0
        sg["Raw_SpreadToD"] = (pd.to_numeric(sg["SpreadPoints"], errors="coerce") * 0.01) / pd.to_numeric(sg["R33_RoundedD"], errors="coerce").replace(0, np.nan)
        sg["Raw_RSI15_Dir"] = dir_sign_raw * (pd.to_numeric(sg["R33_RSI15"], errors="coerce") - 50.0)
        sg["Raw_RSI30_Dir"] = dir_sign_raw * (pd.to_numeric(sg["R33_RSI30"], errors="coerce") - 50.0)
        sg["Raw_CloseVsEMA200_M5_Dir"] = dir_sign_raw * (
            pd.to_numeric(sg["R33_Close5"], errors="coerce") - pd.to_numeric(sg["R33_EMA200_5"], errors="coerce")
        ) / pd.to_numeric(sg["ATR_M1"], errors="coerce").replace(0, np.nan)
        sg["Raw_P1P3_RSI_Delta"] = (sg["PK_P3RSI"] - sg["PK_P1RSI"]).abs()
        sg["Raw_P1P3_Price_bps"] = ((sg["PK_P3Price"] - sg["PK_P1Price"]).abs() / ref_px) * 10000.0

        # Prepare Executed Setups within batch (strictly joined by OrigSetupID!)
        feat = feat.rename(columns={"SetupID": "OrigSetupID", "PositionID": "OrigPositionID", "RunID": "RX_RunID"})
        lab = lab.rename(columns={"SetupID": "OrigSetupID", "PositionID": "OrigPositionID", "RunID": "RX_LabRunID"})
        r35d = r35d.rename(columns={"SetupID": "OrigSetupID"})
        r36b = r36b.rename(columns={"SetupID": "OrigSetupID"})

        assert (feat["OrigSetupID"].values == lab["OrigSetupID"].values).all(), f"{bname}: Feat vs Lab SetupID order mismatch"
        assert set(feat["OrigSetupID"]) == set(r35d["OrigSetupID"]), f"{bname}: Feat vs R35D SetupID set mismatch"
        assert set(r36b["OrigSetupID"]) == set(lab.loc[lab["FinalEvent"] == "STOP", "OrigSetupID"]), f"{bname}: R36B vs STOP mismatch"

        # Drop overlapping columns from lab before merging
        lab_keep = [c for c in lab.columns if c not in ("OrigPositionID", "Step1FillTime")]
        setup = feat.merge(lab[lab_keep], on="OrigSetupID", how="inner", validate="one_to_one")
        setup = setup.merge(r35d.add_prefix("R35D_"), left_on="OrigSetupID", right_on="R35D_OrigSetupID", how="inner", validate="one_to_one")
        setup = setup.merge(r36b.add_prefix("R36B_"), left_on="OrigSetupID", right_on="R36B_OrigSetupID", how="left", validate="one_to_one")

        # Join SG + R33 + Gann + DivCand onto Executed Setups by OrigSetupID (strictly within batch!)
        sg_open = sg[sg["ExecutionStatus"] == "OPENED"].copy()
        assert len(sg_open) == len(setup), f"{bname}: SG OPENED vs RX_Features mismatch"
        assert set(sg_open["OrigSetupID"]) == set(setup["OrigSetupID"]), f"{bname}: SG OPENED SetupID set mismatch"

        # Keep non-duplicate columns from sg_open
        sg_add_cols = [
            "OrigSetupID", "OrigSignalID", "SourceBatch", "SourceRunTag", "GlobalSignalKey", "SG_RunID",
            "PivotKeys", "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
            "GannDirection", "GannAligned", "GannCalcMode", "ATR_M1", "ReferencePrice",
            "RiskScore", "Threshold", "GateDecision", "RejectReason", "DecisionTime",
            "DI_ValidTFs", "DI_Valid", "ActiveSetupsTotal", "ActiveSameDirSetups", "ActiveOppDirSetups",
            "AccountBalance", "AccountEquity", "AccountMarginLevel", "AccountFloatingPnL",
        ] + [c for c in sg_open.columns if c.startswith(("R33_", "Gann_", "DC_", "PK_"))]
        # deduplicate while preserving order
        sg_add_cols = list(dict.fromkeys([c for c in sg_add_cols if c in sg_open.columns]))
        setup = setup.merge(sg_open[sg_add_cols], on="OrigSetupID", how="inner", validate="one_to_one")
        setup["GlobalSetupKey"] = [f"{bname}_S{int(x):04d}" for x in setup["OrigSetupID"]]

        # Also link executed outcome back onto sg (all 7,637 raw signals)
        outcome_cols = setup[["OrigSignalID", "GlobalSetupKey", "MaxStep", "FinalEvent", "FinalProfit", "IsCensored", "CloseTime"]].copy()
        sg = sg.merge(outcome_cols, on="OrigSignalID", how="left", validate="one_to_one")

        batch_audit.append({
            "SourceBatch": bname,
            "SourceRunTag": tag,
            "RawSignals": int(len(sg)),
            "ConcurrencyBypassed": int((sg["GateDecision"] == "BYPASSED").sum()),
            "FilterRejected": int((sg["GateDecision"] == "REJECT_FILTER").sum()),
            "GateAllowed": int((sg["GateDecision"] == "ALLOW").sum()),
            "ExecutionFailed": int((sg["ExecutionStatus"] == "EXECUTION_FAILED").sum()),
            "OpenedSetups": int(len(setup)),
            "CompletedSetups": int((setup["FinalEvent"] != "EOT_OPEN").sum()),
            "EOT_OpenSetups": int((setup["FinalEvent"] == "EOT_OPEN").sum()),
            "TP_Count": int((setup["FinalEvent"] == "TP").sum()),
            "Stop_Count": int((setup["FinalEvent"] == "STOP").sum()),
            "Step4Plus_Count": int((setup["MaxStep"] >= 4).sum()),
            "Step5_Count": int((setup["MaxStep"] >= 5).sum()),
            "Completed_NetPnL_USD": round(float(setup.loc[setup["FinalEvent"] != "EOT_OPEN", "FinalProfit"].sum()), 2),
            "FirstSignalTime": str(sg["SignalTime"].min()),
            "LastSignalTime": str(sg["SignalTime"].max()),
            "FirstOpenTime": str(setup["Step1FillTime"].min()),
            "LastCloseTime": str(setup.loc[setup["FinalEvent"] != "EOT_OPEN", "CloseTime"].max()),
            "DC_ExactMatch_Raw": int(sg["DC_ExactPivotMatch"].sum()),
            "DC_AnyMatch_Raw": int(sg["DC_Matched"].sum()),
            "DC_ExactMatch_Opened": int(setup["DC_ExactPivotMatch"].sum()),
            "DC_AnyMatch_Opened": int(setup["DC_Matched"].sum()),
        })

        raw_parts.append(sg)
        setup_parts.append(setup)

    raw_df = pd.concat(raw_parts, ignore_index=True)
    raw_df["SignalTime_dt"] = pd.to_datetime(raw_df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    raw_df = raw_df.sort_values(["SignalTime_dt", "SourceBatch", "OrigSignalID"]).reset_index(drop=True)
    raw_df["GlobalSignalSeq"] = np.arange(1, len(raw_df) + 1)

    setup_df = pd.concat(setup_parts, ignore_index=True)
    setup_df["Step1FillTime_dt"] = pd.to_datetime(setup_df["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
    setup_df = setup_df.sort_values(["Step1FillTime_dt", "SourceBatch", "OrigSetupID"]).reset_index(drop=True)
    setup_df["GlobalSetupSeq"] = np.arange(1, len(setup_df) + 1)

    # Check B1 -> B2 boundary (zero open setups crossing!)
    b1_last_close = pd.to_datetime(setup_df.loc[setup_df["SourceBatch"] == "B1", "CloseTime"], format="%Y.%m.%d %H:%M:%S").max()
    b2_first_open = setup_df.loc[setup_df["SourceBatch"] == "B2", "Step1FillTime_dt"].min()
    assert b1_last_close < b2_first_open, f"Boundary overlap! B1 last close {b1_last_close} >= B2 first open {b2_first_open}"

    # Engineer leak-free scale-invariant features
    setup_df = engineer_setup_features(setup_df)

    # Strict reconciliation against known ground truth
    comp = setup_df[setup_df["IsCompleted"] == 1].copy()
    gp = float(comp.loc[comp["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-comp.loc[comp["FinalProfit"] < 0, "FinalProfit"].sum())
    net_comp = float(comp["FinalProfit"].sum())
    pf_comp = gp / gl
    exp_comp = net_comp / len(comp)
    maxdd, dd_peak, dd_trough = compute_closedt_maxdd(comp)
    eot_row = setup_df[setup_df["IsCompleted"] == 0]
    eot_floating = float(eot_row["R35D_LastFloatingPricePlusSwap"].iloc[0]) if len(eot_row) else 0.0

    # Verify zero lookahead on closed shift-1 bars
    for tf in ["M1", "M5", "M15", "M30", "H1", "H4"]:
        assert (setup_df[f"{tf}_Shift"] == 1).all(), f"{tf}_Shift != 1"
        assert (setup_df[f"{tf}_Forming"] == 0).all(), f"{tf}_Forming != 0"
        assert (pd.to_datetime(setup_df[f"{tf}_BarTime"]) < setup_df["Step1FillTime_dt"]).all(), f"{tf}_BarTime lookahead!"

    assert len(raw_df) == 7637, f"Expected 7637 raw signals, got {len(raw_df)}"
    assert len(setup_df) == 2152, f"Expected 2152 opened setups, got {len(setup_df)}"
    assert len(comp) == 2151, f"Expected 2151 completed setups, got {len(comp)}"
    assert int(comp["Y_Stop"].sum()) == 25, f"Expected 25 stops, got {comp['Y_Stop'].sum()}"
    assert abs(net_comp - 1446.87) < 0.02, f"Net mismatch: {net_comp}"
    assert abs(maxdd - 1080.89) < 0.02, f"MaxDD mismatch: {maxdd}"

    # Raw signal breakdown by SignalGate bucket (Task 2)
    raw_bucket_rows = []
    for bucket_name, mask in [
        ("ALL_RAW_7637", np.ones(len(raw_df), dtype=bool)),
        ("OPENED_2152", raw_df["ExecutionStatus"] == "OPENED"),
        ("REJECT_FILTER_5219", raw_df["GateDecision"] == "REJECT_FILTER"),
        ("CONCURRENCY_BYPASSED_265", raw_df["GateDecision"] == "BYPASSED"),
        ("EXECUTION_FAILED_1", raw_df["ExecutionStatus"] == "EXECUTION_FAILED"),
    ]:
        sub = raw_df[mask]
        raw_bucket_rows.append({
            "Bucket": bucket_name,
            "N": int(len(sub)),
            "Pct_of_Raw": round(100.0 * len(sub) / len(raw_df), 3),
            "B1_N": int((sub["SourceBatch"] == "B1").sum()),
            "B2_N": int((sub["SourceBatch"] == "B2").sum()),
            "BUY_Pct": round(100.0 * (sub["Direction"] == "BUY").mean(), 2) if len(sub) else np.nan,
            "Med_RSI_M5_Slope5": round(float(sub["RSI_M5_Slope5"].median()), 4) if len(sub) else np.nan,
            "Med_DI_AgainstCount": round(float(sub["DI_AgainstCount"].median()), 2) if len(sub) else np.nan,
            "Pct_DI_All6_Against": round(100.0 * (sub["DI_AgainstCount"] == 6).mean(), 2) if len(sub) else np.nan,
            "Pct_Gann_M15_Aligned": round(100.0 * (sub["Gann_M15_Aligned"] == 1).mean(), 2) if len(sub) else np.nan,
            "Med_Gann_Aligned_6TF": round(float(sub["Gann_Aligned_Count"].median()), 2) if len(sub) else np.nan,
            "Med_RawD_bps": round(float(sub["RawD_bps"].median()), 3) if len(sub) else np.nan,
            "Med_SpreadPoints": round(float(sub["SpreadPoints"].median()), 2) if len(sub) else np.nan,
            "Med_DC_QualityScore": round(float(sub["DC_QualityScore"].median()), 2) if len(sub) else np.nan,
            "Pct_DC_ExactPivot": round(100.0 * sub["DC_ExactPivotMatch"].mean(), 2) if len(sub) else np.nan,
        })
    raw_bucket_df = pd.DataFrame(raw_bucket_rows)
    raw_bucket_df.to_csv(RES_DIR / "01_raw_7637_signal_buckets.csv", index=False)

    # Yearly breakdown of 2,151 completed setups
    yearly_rows = []
    for yr, sub in comp.groupby("EntryYear"):
        ygp = float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].sum())
        ygl = float(-sub.loc[sub["FinalProfit"] < 0, "FinalProfit"].sum())
        ynet = float(sub["FinalProfit"].sum())
        ymdd, _, _ = compute_closedt_maxdd(sub)
        raw_yr = raw_df[raw_df["SignalTime_dt"].dt.year == yr]
        yearly_rows.append({
            "Year": int(yr),
            "Batch": "+".join(sorted(sub["SourceBatch"].unique())),
            "RawSignals": int(len(raw_yr)),
            "Completed_N": int(len(sub)),
            "BUY_Pct": round(100.0 * sub["IsBUY"].mean(), 2),
            "Stops": int(sub["Y_Stop"].sum()),
            "StopRate_Pct": round(100.0 * sub["Y_Stop"].mean(), 3),
            "Step4Plus": int(sub["Y_Step4Plus"].sum()),
            "Step4Plus_Pct": round(100.0 * sub["Y_Step4Plus"].mean(), 3),
            "Step5": int(sub["Y_Step5"].sum()),
            "Step5_Pct": round(100.0 * sub["Y_Step5"].mean(), 3),
            "NetProfit_USD": round(ynet, 2),
            "PF": round(ygp / ygl, 4) if ygl > 0 else np.inf,
            "Expectancy_USD": round(ynet / len(sub), 4),
            "MaxDD_USD": round(ymdd, 2),
            "Med_FillPrice": round(float(sub["FillPrice"].median()), 2),
            "Med_D_USD": round(float(sub["ATRDistance"].median()), 3),
            "Med_D_bps": round(float(sub["D_bps"].median()), 3),
            "Med_SpreadToD": round(float(sub["SpreadToLadderD"].median()), 3),
        })
    yearly_df = pd.DataFrame(yearly_rows)
    yearly_df.to_csv(RES_DIR / "01_new6_yearly_reconciliation.csv", index=False)

    # Save batch & reconciliation summary
    batch_df = pd.DataFrame(batch_audit)
    batch_df.to_csv(RES_DIR / "01_b1_b2_batch_reconstruction.csv", index=False)

    recon = {
        "github_verification": gh_meta,
        "b1_to_b2_boundary": {
            "b1_last_close_time": str(b1_last_close),
            "b2_first_open_time": str(b2_first_open),
            "gap_hours": round((b2_first_open - b1_last_close).total_seconds() / 3600.0, 2),
            "open_setups_crossing_boundary": 0,
        },
        "reconciled_totals": {
            "raw_signals_total": int(len(raw_df)),
            "concurrency_bypassed": int((raw_df["GateDecision"] == "BYPASSED").sum()),
            "filter_rejected": int((raw_df["GateDecision"] == "REJECT_FILTER").sum()),
            "gate_allowed": int((raw_df["GateDecision"] == "ALLOW").sum()),
            "execution_failed": int((raw_df["ExecutionStatus"] == "EXECUTION_FAILED").sum()),
            "execution_failed_key": raw_df.loc[raw_df["ExecutionStatus"] == "EXECUTION_FAILED", "GlobalSignalKey"].tolist(),
            "opened_setups": int(len(setup_df)),
            "completed_setups": int(len(comp)),
            "eot_open_setups": int(len(eot_row)),
            "eot_open_key": eot_row["GlobalSetupKey"].tolist(),
            "eot_open_maxstep": eot_row["MaxStep"].astype(int).tolist(),
            "eot_open_last_floating_usd": round(eot_floating, 2),
            "tp_count": int(comp["Y_TP"].sum()),
            "stop_count": int(comp["Y_Stop"].sum()),
            "stop_rate_completed_pct": round(100.0 * comp["Y_Stop"].mean(), 4),
            "step4_exact_count": int(comp["Y_Step4Exact"].sum()),
            "step4_exact_rate_pct": round(100.0 * comp["Y_Step4Exact"].mean(), 4),
            "step4plus_count": int(comp["Y_Step4Plus"].sum()),
            "step4plus_rate_pct": round(100.0 * comp["Y_Step4Plus"].mean(), 4),
            "step5_count": int(comp["Y_Step5"].sum()),
            "step5_rate_pct": round(100.0 * comp["Y_Step5"].mean(), 4),
            "gross_profit_completed_usd": round(gp, 2),
            "gross_loss_completed_usd": round(gl, 2),
            "net_profit_completed_usd": round(net_comp, 2),
            "net_profit_total_incl_eot_usd": round(net_comp + eot_floating, 2),
            "pf_completed": round(pf_comp, 6),
            "expectancy_completed_usd": round(exp_comp, 6),
            "closedt_maxdd_usd": round(maxdd, 2),
            "closedt_maxdd_peak": dd_peak,
            "closedt_maxdd_trough": dd_trough,
            "causality_shift1_closed_verified": True,
            "forming_columns_excluded_from_filters": True,
        },
    }
    with open(RES_DIR / "01_new6_reconstruction_audit.json", "w", encoding="utf-8") as f:
        json.dump(recon, f, indent=2, ensure_ascii=False)

    # Save master pickles to /tmp for fast downstream scripts
    raw_df.to_pickle(TMP_ROOT / "master_raw_7637.pkl")
    setup_df.to_pickle(TMP_ROOT / "master_setups_2152.pkl")

    print("\n=== [01] RECONSTRUCTION COMPLETE & 100% RECONCILED ===")
    print(json.dumps(recon["reconciled_totals"], indent=2))
    print("\n--- Batch Breakdown ---")
    print(batch_df.to_string(index=False))
    print("\n--- Raw 7,637 Signal Buckets ---")
    print(raw_bucket_df.to_string(index=False))
    print("\n--- Yearly Breakdown (2,151 Completed) ---")
    print(yearly_df.to_string(index=False))


if __name__ == "__main__":
    main()
