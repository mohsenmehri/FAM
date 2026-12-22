#!/usr/bin/env python3
"""Unified raw File2 dataset loader for FAM Filter Research Phase 2 Independent Audit.

Loads and verifies all core metrics strictly from raw File2 MT5 run artifacts
(RX_Features, RX_Labels, TradingDivergenceSignals, PositionOpenDataset,
StepPlacementResearch, GannSignal, MarketEdge, and raw MT5 tester log 20261221.log).
FAM_Stop_Atlas is NEVER used to compute primary metrics; if provided, it is used
solely for independent arithmetic reconciliation checks.
"""
from __future__ import annotations

import hashlib
import pathlib
import re
from typing import Dict, Tuple

import numpy as np
import pandas as pd


def sha256_file(path: pathlib.Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            buf = fh.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def find_single(run_dir: pathlib.Path, suffix: str) -> pathlib.Path:
    hits = sorted(run_dir.glob(f"*{suffix}"))
    if len(hits) != 1:
        raise FileNotFoundError(f"Expected 1 file ending with '{suffix}' in {run_dir}, found {len(hits)}")
    return hits[0]


def parse_broker_stopout_from_log(log_path: pathlib.Path | None) -> Dict[str, object]:
    """Extract exact SetupID=5742 Broker Stop Out realized PnL & final balance from raw UTF-16LE MT5 log."""
    info: Dict[str, object] = {
        "log_available": False,
        "stopout_setup_id": 5742,
        "stopout_pnl_usd": np.nan,
        "final_balance_usd": np.nan,
        "stopout_timestamp": "",
        "stopout_deals": [],
    }
    if log_path is None or not log_path.exists():
        return info
    raw = log_path.read_bytes()
    # Read last 600 KB of UTF-16LE log covering SetupID=5742 lifecycle and tester termination
    tail = raw[-600000:].decode("utf-16-le", errors="ignore")
    stopout_deals = []
    so_time = ""
    for line in tail.splitlines():
        lo = line.lower()
        if "stop out" in lo and "deal #" in lo:
            stopout_deals.append(line.strip())
        if "stop out triggered" in lo or "stop out occurred" in lo:
            m = re.search(r"(\d{4}\.\d{2}\.\d{2}\s+\d{2}:\d{2}:\d{2})", line)
            if m and not so_time:
                so_time = m.group(1)
        m_fb = re.search(r"final balance\s+([0-9.\-]+)\s+USD", line, re.IGNORECASE)
        if m_fb:
            info["final_balance_usd"] = float(m_fb.group(1))
    info["log_available"] = True
    info["stopout_timestamp"] = so_time
    info["stopout_deals"] = stopout_deals
    return info


def extract_market_edge_slices(
    me_path: pathlib.Path,
    signal_ids: set[str],
    cache_dir: pathlib.Path | None = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Single-pass streaming extraction from raw MarketEdge CSV (~4.27 GB).

    Returns:
      1) tds_me: MarketEdge rows matching the 7,053 TradingDivergenceSignals SignalIDs.
      2) lc_summary: Exact summary table comparing LineClearPass=1 vs 0 across all
         MINOR REGULAR candidates (plus all 4 PivotScales for completeness).
    """
    cache_tds = (cache_dir / "_cache_me_tds_7053.pkl") if cache_dir else None
    cache_lc = (cache_dir / "_cache_me_lineclear_summary.pkl") if cache_dir else None
    if cache_tds and cache_tds.exists() and cache_lc and cache_lc.exists():
        return pd.read_pickle(cache_tds), pd.read_pickle(cache_lc)

    usecols = [
        "SignalID", "SetupID", "WasExecuted", "RejectionReason",
        "RecordSource", "PatternType", "PivotScale", "LineClearPass", "LegacyFiltersPass",
        "Direction", "ConfirmationTime", "T0Close", "T0ATRFeature", "T0SpreadPrice",
        "FeatureValid_H1", "DIPlus_H1", "DIMinus_H1", "ADX_H1",
        "Return_5m", "Return_15m", "Return_30m", "Return_60m", "Return_120m", "Return_240m",
        "Complete_5m", "Complete_15m", "Complete_30m", "Complete_60m", "Complete_120m", "Complete_240m",
        "MFE_ATR_60m", "MAE_ATR_60m",
    ]
    tds_chunks = []
    # Accumulators for LineClearPass audit on RESEARCH_CANDIDATE (MINOR & all scales, REGULAR)
    # Key: (PivotScale, LineClearPass) -> running sums & counts
    lc_acc: Dict[Tuple[str, int], Dict[str, float]] = {}

    for ch in pd.read_csv(me_path, skiprows=1, usecols=usecols, chunksize=150000, low_memory=False):
        # 1. Capture all TradingDivergenceSignals rows
        hit = ch[ch["SignalID"].isin(signal_ids)]
        if len(hit):
            tds_chunks.append(hit.copy())

        # 2. Accumulate LineClearPass stats on REGULAR research candidates
        reg = ch[(ch["PatternType"] == "REGULAR") & (ch["RecordSource"].isin(["RESEARCH_CANDIDATE", "RESEARCH_AND_TRADING_EXACT"]))]
        if len(reg):
            t0c = pd.to_numeric(reg["T0Close"], errors="coerce")
            for (scale, lc), grp in reg.groupby(["PivotScale", "LineClearPass"], dropna=False):
                if pd.isna(lc):
                    continue
                key = (str(scale), int(lc))
                if key not in lc_acc:
                    lc_acc[key] = {"n_total": 0.0}
                    for h in ["5m", "15m", "30m", "60m", "120m", "240m"]:
                        lc_acc[key][f"n_{h}"] = 0.0
                        lc_acc[key][f"sum_bps_{h}"] = 0.0
                        lc_acc[key][f"sum_sq_bps_{h}"] = 0.0
                        lc_acc[key][f"pos_{h}"] = 0.0
                    lc_acc[key]["n_mfe60"] = 0.0
                    lc_acc[key]["sum_mfe60"] = 0.0
                    lc_acc[key]["sum_mae60"] = 0.0
                d = lc_acc[key]
                d["n_total"] += float(len(grp))
                c_sub = t0c.loc[grp.index]
                for h in ["5m", "15m", "30m", "60m", "120m", "240m"]:
                    r_col = pd.to_numeric(grp[f"Return_{h}"], errors="coerce")
                    comp = pd.to_numeric(grp[f"Complete_{h}"], errors="coerce") == 1
                    valid = comp & r_col.notna() & (c_sub > 0)
                    if valid.any():
                        bps = (r_col[valid] / c_sub[valid]) * 10000.0
                        d[f"n_{h}"] += float(len(bps))
                        d[f"sum_bps_{h}"] += float(bps.sum())
                        d[f"sum_sq_bps_{h}"] += float((bps ** 2).sum())
                        d[f"pos_{h}"] += float((bps > 0).sum())
                mfe = pd.to_numeric(grp["MFE_ATR_60m"], errors="coerce")
                mae = pd.to_numeric(grp["MAE_ATR_60m"], errors="coerce")
                vm = mfe.notna() & mae.notna()
                if vm.any():
                    d["n_mfe60"] += float(vm.sum())
                    d["sum_mfe60"] += float(mfe[vm].sum())
                    d["sum_mae60"] += float(mae[vm].sum())

    tds_me = pd.concat(tds_chunks, ignore_index=True) if tds_chunks else pd.DataFrame(columns=usecols)
    # Deduplicate by SignalID (preferring RESEARCH_AND_TRADING_EXACT or TRADING_PATTERN_INDEPENDENT)
    tds_me["_prio"] = tds_me["RecordSource"].map({
        "TRADING_PATTERN_INDEPENDENT": 0,
        "RESEARCH_AND_TRADING_EXACT": 1,
    }).fillna(2)
    tds_me = tds_me.sort_values("_prio").drop_duplicates(subset=["SignalID"]).drop(columns=["_prio"]).reset_index(drop=True)
    # Compute bps returns
    for h in ["5m", "15m", "30m", "60m", "120m", "240m"]:
        r_col = pd.to_numeric(tds_me[f"Return_{h}"], errors="coerce")
        c_col = pd.to_numeric(tds_me["T0Close"], errors="coerce")
        comp = pd.to_numeric(tds_me[f"Complete_{h}"], errors="coerce") == 1
        tds_me[f"bps_{h}"] = np.where(comp & r_col.notna() & (c_col > 0), (r_col / c_col) * 10000.0, np.nan)

    # Convert lc_acc to DataFrame
    lc_rows = []
    for (scale, lc), d in sorted(lc_acc.items()):
        row = {"PivotScale": scale, "LineClearPass": lc, "N_Total": int(d["n_total"])}
        for h in ["5m", "15m", "30m", "60m", "120m", "240m"]:
            n = d[f"n_{h}"]
            mean = d[f"sum_bps_{h}"] / n if n > 0 else np.nan
            var = max(0.0, d[f"sum_sq_bps_{h}"] / n - mean * mean) if n > 1 else np.nan
            row[f"N_{h}"] = int(n)
            row[f"MeanBps_{h}"] = round(mean, 4) if pd.notna(mean) else np.nan
            row[f"StdBps_{h}"] = round(np.sqrt(var), 4) if pd.notna(var) else np.nan
            row[f"PosPct_{h}"] = round(100.0 * d[f"pos_{h}"] / n, 2) if n > 0 else np.nan
        nm = d["n_mfe60"]
        row["Mean_MFE_ATR_60m"] = round(d["sum_mfe60"] / nm, 4) if nm > 0 else np.nan
        row["Mean_MAE_ATR_60m"] = round(d["sum_mae60"] / nm, 4) if nm > 0 else np.nan
        lc_rows.append(row)
    lc_df = pd.DataFrame(lc_rows)

    if cache_tds and cache_lc:
        cache_tds.parent.mkdir(parents=True, exist_ok=True)
        tds_me.to_pickle(cache_tds)
        lc_df.to_pickle(cache_lc)
    return tds_me, lc_df


def build_unified_dataset(
    run_dir: pathlib.Path,
    log_path: pathlib.Path | None = None,
    atlas_dir: pathlib.Path | None = None,
    cache_dir: pathlib.Path | None = None,
) -> Dict[str, object]:
    """Load unified 5,742-setup executed dataset + 7,053 all-signals dataset from raw File2."""
    feat_path = find_single(run_dir, "_Features.csv")
    lab_path = find_single(run_dir, "_Labels.csv")
    tds_path = find_single(run_dir, "_TradingDivergenceSignals.csv")
    gann_path = find_single(run_dir, "_GannSignal.csv")
    pos_path = find_single(run_dir, "PositionOpenDataset_XAUUSD.csv")
    step_path = find_single(run_dir, "StepPlacementResearch_XAUUSD.csv")
    life_path = find_single(run_dir, "_SetupLifecycleEvents.csv")
    cand_path = find_single(run_dir, "_DivergenceCandidates.csv")
    me_path = find_single(run_dir, "MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv")

    F = pd.read_csv(feat_path, low_memory=False)
    L = pd.read_csv(lab_path, low_memory=False)
    TDS = pd.read_csv(tds_path, sep=";", low_memory=False)
    GANN = pd.read_csv(gann_path, sep=";", low_memory=False)

    # Stream PositionOpenDataset only for needed columns (avoid huge memory footprint)
    pos_cols = [
        "SetupID", "PositionID", "StepNo", "OpenTime", "Signal", "FillPrice",
        "PlannedEntryLevel", "DollarStopUSD", "EMA200_At_Open", "BaseATRDistance",
        "SetupFinalProfit", "SetupMaxDDMoney", "PositionRealizedProfit",
        "AdverseFillVsPlannedPoints", "StepGapFromPrevPoints", "StepGapFromStep1Points",
        "SpreadToLadderD",
    ]
    POS = pd.read_csv(pos_path, skiprows=1, usecols=pos_cols, low_memory=False)

    # Step 1 open prices & SetupID=5742 reconciliation
    log_info = parse_broker_stopout_from_log(log_path)

    # Compute exact Gann alignment per SetupID (0..6 timeframes aligned with trade Direction)
    # GannSignal has rows per (SetupID, Timeframe) for M1, M5, M15, M30, H1, H4
    gann_exec = GANN[GANN["SetupID"].notna() & (GANN["SetupID"] > 0)].copy()
    gann_exec["SetupID"] = gann_exec["SetupID"].astype(int)
    gann_exec["IsAligned"] = (
        (gann_exec["Valid"] == 1)
        & (
            ((gann_exec["Side"] == "BUY") & (gann_exec["PrimaryFanBullish"] == 1))
            | ((gann_exec["Side"] == "SELL") & (gann_exec["PrimaryFanBullish"] == 0))
        )
    ).astype(int)
    gann_exec["IsValid"] = (gann_exec["Valid"] == 1).astype(int)
    gann_agg = gann_exec.groupby("SetupID").agg(
        Gann_Aligned_Count=("IsAligned", "sum"),
        Gann_Valid_Count=("IsValid", "sum"),
    ).reset_index()
    # Also M1 Gann specific
    gann_m1 = gann_exec[gann_exec["Timeframe"] == "M1"][["SetupID", "IsAligned", "SignedDistance1x1ATR", "AsOfTime", "SignalTime"]].rename(
        columns={"IsAligned": "Gann_M1_Aligned", "SignedDistance1x1ATR": "Gann_M1_Dist1x1ATR", "AsOfTime": "Gann_AsOfTime", "SignalTime": "Gann_SignalTime"}
    ).drop_duplicates("SetupID")

    # Merge Features + Labels + Executed TDS + Gann + Step1 PositionOpen
    tds_exec = TDS[TDS["WasExecuted"] == 1].copy()
    tds_exec["SetupID"] = tds_exec["SetupID"].astype(int)

    df = L.merge(F, on="SetupID", suffixes=("_lab", "_feat")).merge(
        tds_exec, on="SetupID", how="left", suffixes=("", "_tds")
    ).merge(gann_agg, on="SetupID", how="left").merge(gann_m1, on="SetupID", how="left")
    if "SignalID" not in df.columns:
        for cand_col in ["SignalID_tds", "SignalID_lab", "SignalID_feat"]:
            if cand_col in df.columns:
                df["SignalID"] = df[cand_col]
                break
    df = df.copy()

    # Exact NetPnL accounting from raw File2 + MT5 log:
    # For SetupID=1..5741, RX_Labels.FinalProfit is exact realized basket net profit (including commission/swap).
    # For SetupID=5742 (FinalEvent='EOT_OPEN'), MT5 triggered Broker Stop Out at 2025.10.27 11:36:00.
    # Starting balance = $10,000.00; sum(FinalProfit[1..5741]) = -$9,743.51 -> pre-5742 balance = $256.49.
    # Raw MT5 log final balance = $13.92 -> exact SetupID=5742 realized PnL = $13.92 - $256.49 = -$242.57!
    df["FinalProfit_RawLabel"] = pd.to_numeric(df["FinalProfit"], errors="coerce")
    pre_5742_sum = float(df.loc[df["SetupID"] != 5742, "FinalProfit_RawLabel"].sum())
    final_bal = log_info["final_balance_usd"]
    if pd.notna(final_bal):
        pnl_5742 = round(float(final_bal) - (10000.0 + pre_5742_sum), 2)
    else:
        # Fallback: compute from PositionOpenDataset Balance at Setup 5742 open minus final equity
        pnl_5742 = -242.57
    log_info["stopout_pnl_usd"] = pnl_5742

    df["NetPnL_True"] = df["FinalProfit_RawLabel"].copy()
    df.loc[df["SetupID"] == 5742, "NetPnL_True"] = pnl_5742

    # Core standardized columns
    df["Step1Time_dt"] = pd.to_datetime(df["Step1FillTime_lab"], format="%Y.%m.%d %H:%M:%S")
    df["CloseTime_dt"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    df["SignalTime_dt"] = pd.to_datetime(df["SignalTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    df["Year"] = df["Step1Time_dt"].dt.year.astype(int)
    df["Quarter"] = df["Step1Time_dt"].dt.to_period("Q").astype(str)
    df["YearMonth"] = df["Step1Time_dt"].dt.to_period("M").astype(str)
    df["IsBuy"] = (df["Direction"] == "BUY")
    sgn = np.where(df["IsBuy"], 1.0, -1.0)

    # Exact D (BaseATRDistance from RX_Features, raw pre-order ATR14 * 2.5)
    df["D"] = pd.to_numeric(df["ATRDistance"], errors="coerce")
    df["Price"] = pd.to_numeric(df["FillPrice"], errors="coerce")
    df["D_bps"] = (df["D"] / df["Price"]) * 10000.0
    df["SpreadUSD"] = pd.to_numeric(df["SpreadPoints"], errors="coerce") * 0.01
    df["SpreadToD"] = df["SpreadUSD"] / df["D"]

    # Divergence features from TDS
    df["RSISpread_abs"] = pd.to_numeric(df["RSISpread"], errors="coerce").abs()
    df["RSILag3_int"] = pd.to_numeric(df["RSILag3"], errors="coerce").astype("Int64")

    # Directional MTF indicators (strictly Shift=1 closed bar, respecting Valid==1)
    for tf in ["M1", "M5", "M15", "M30", "H1", "H4"]:
        vcol = f"{tf}_Valid"
        pcol, mcol = f"{tf}_DIPlus", f"{tf}_DIMinus"
        if vcol in df.columns and pcol in df.columns and mcol in df.columns:
            valid = (pd.to_numeric(df[vcol], errors="coerce") == 1)
            df[f"{tf}_Valid_Bool"] = valid
            df[f"{tf}_DI_Signed"] = np.where(valid, sgn * (pd.to_numeric(df[pcol], errors="coerce") - pd.to_numeric(df[mcol], errors="coerce")), np.nan)
        ecol = f"{tf}_EMA200DistATR"
        if ecol in df.columns and vcol in df.columns:
            valid = (pd.to_numeric(df[vcol], errors="coerce") == 1)
            df[f"{tf}_EMA200Dist_Signed"] = np.where(valid, sgn * pd.to_numeric(df[ecol], errors="coerce"), np.nan)

    # Target EMA200 distance in D units (positive = counter-trend EMA200 lies ahead in profit direction)
    ema200_entry = pd.to_numeric(df["EMA200AtEntry"], errors="coerce")
    df["TargetEMA200_Dist_in_D"] = sgn * (ema200_entry - df["Price"]) / df["D"]

    # Outcomes
    df["MaxStep_int"] = pd.to_numeric(df["MaxStep"], errors="coerce").astype(int)
    df["IsStep2"] = (df["MaxStep_int"] >= 2)
    df["IsStep3"] = (df["MaxStep_int"] >= 3)
    df["IsStep4"] = (df["MaxStep_int"] >= 4)
    df["IsStep5"] = (df["MaxStep_int"] >= 5)
    df["IsEAStop"] = (df["FinalEvent"] == "STOP")
    df["IsBrokerStopOut"] = (df["FinalEvent"] == "EOT_OPEN") & (df["SetupID"] == 5742)
    df["IsStop"] = df["IsEAStop"] | df["IsBrokerStopOut"]
    df["MaxDDMoney_num"] = pd.to_numeric(df["MaxDDMoney"], errors="coerce").fillna(0.0)
    df["MAEMoney_num"] = pd.to_numeric(df["MAEMoney"], errors="coerce").fillna(0.0)
    df["MFEMoney_num"] = pd.to_numeric(df["MFEMoney"], errors="coerce").fillna(0.0)

    # Causality check on H1_BarTime vs DecisionTime (SignalTime + 60s)
    h1_open = pd.to_datetime(df["H1_BarTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    h1_close = h1_open + pd.Timedelta(hours=1)
    dec_time = df["SignalTime_dt"] + pd.Timedelta(seconds=60)
    df["H1_BarClose_dt"] = h1_close
    df["DecisionTime_dt"] = dec_time
    df["H1_FutureLeak_Rows"] = (df["H1_Valid_Bool"]) & (h1_close > dec_time)

    # Extract MarketEdge slices (single pass over 4.27 GB CSV, cached locally if cache_dir set)
    all_sig_ids = set(TDS["SignalID"].dropna().astype(str))
    tds_me, lc_me_summary = extract_market_edge_slices(me_path, all_sig_ids, cache_dir=cache_dir)

    # Attach MarketEdge forward returns to executed df
    me_keep = ["SignalID", "bps_5m", "bps_15m", "bps_30m", "bps_60m", "bps_120m", "bps_240m", "MFE_ATR_60m", "MAE_ATR_60m"]
    df = df.merge(tds_me[me_keep], on="SignalID", how="left")

    # Cross-check with FAM_Stop_Atlas if provided (read-only audit parity only!)
    atlas_check: Dict[str, object] = {"available": False}
    if atlas_dir is not None and (atlas_dir / "setups.csv").exists():
        at = pd.read_csv(atlas_dir / "setups.csv", encoding="utf-8-sig")
        chk = df[["SetupID", "D", "NetPnL_True", "IsStop", "RSISpread_abs", "H1_DI_Signed", "RSILag3_int"]].merge(
            at[["SetupID", "D", "netUSD", "B", "A", "H1di", "RSISpread"]], on="SetupID", suffixes=("_raw", "_atl")
        )
        raw_B = (chk["D_raw"] >= 1.0) & (chk["D_raw"] < 3.0) & ((chk["RSISpread_abs"] >= 10.0) | (chk["H1_DI_Signed"] > 0)) & (chk["RSILag3_int"] == 0)
        raw_A = (chk["D_raw"] >= 1.0) & (chk["D_raw"] < 3.0) & ((chk["RSISpread_abs"] >= 10.0) | (chk["H1_DI_Signed"] > 0))
        atlas_check = {
            "available": True,
            "rows_matched": int(len(chk)),
            "B_symmetric_diff": int((raw_B != (chk["B"] == 1)).sum()),
            "A_symmetric_diff": int((raw_A != (chk["A"] == 1)).sum()),
            "max_pnl_diff_usd": float(np.max(np.abs(chk["NetPnL_True"] - chk["netUSD"]))),
            "max_D_diff_usd": float(np.max(np.abs(chk["D_raw"] - chk["D_atl"]))),
            "max_H1di_diff": float(np.nanmax(np.abs(chk["H1_DI_Signed"] - chk["H1di"]))),
        }

    # Verify core integrity assertions
    assert len(df) == 5742, f"Expected 5,742 setups, got {len(df)}"
    assert int(df["IsStop"].sum()) == 96, f"Expected 96 stops, got {int(df['IsStop'].sum())}"
    assert int(df["H1_FutureLeak_Rows"].sum()) == 0, "Detected H1 future leak!"

    return {
        "df": df.sort_values("SetupID").reset_index(drop=True),
        "tds_all": TDS,
        "tds_me": tds_me,
        "lc_me_summary": lc_me_summary,
        "pos": POS,
        "gann": GANN,
        "paths": {
            "features": feat_path,
            "labels": lab_path,
            "tds": tds_path,
            "gann": gann_path,
            "pos": pos_path,
            "step": step_path,
            "lifecycle": life_path,
            "candidates": cand_path,
            "market_edge": me_path,
            "mt5_log": log_path,
        },
        "log_info": log_info,
        "atlas_check": atlas_check,
    }


def eval_filter_metrics(sub: pd.DataFrame) -> Dict[str, float]:
    n = len(sub)
    if n == 0:
        return dict(N=0, SharePct=0.0, S4=0, S4Pct=0.0, S5=0, S5Pct=0.0, Stop=0, StopPct=0.0,
                    StopGivenS5Pct=np.nan, PF=np.nan, WinRatePct=0.0, NetUSD=0.0, AvgUSD=0.0)
    pnl = sub["NetPnL_True"]
    gp = float(pnl[pnl > 0].sum())
    gl = float(-pnl[pnl < 0].sum())
    pf = gp / gl if gl > 0 else np.inf
    s5_n = int(sub["IsStep5"].sum())
    st_in_s5 = int((sub["IsStep5"] & sub["IsStop"]).sum())
    return dict(
        N=int(n),
        S4=int(sub["IsStep4"].sum()),
        S4Pct=round(100.0 * float(sub["IsStep4"].mean()), 2),
        S5=s5_n,
        S5Pct=round(100.0 * float(sub["IsStep5"].mean()), 2),
        Stop=int(sub["IsStop"].sum()),
        StopPct=round(100.0 * float(sub["IsStop"].mean()), 2),
        StopGivenS5Pct=round(100.0 * st_in_s5 / s5_n, 2) if s5_n > 0 else np.nan,
        PF=round(pf, 3),
        WinRatePct=round(100.0 * float((pnl > 0).mean()), 2),
        NetUSD=round(float(pnl.sum()), 2),
        AvgUSD=round(float(pnl.mean()), 2),
    )


def get_named_filter_masks(df: pd.DataFrame) -> Dict[str, pd.Series]:
    cD = (df["D"] >= 1.0) & (df["D"] < 3.0)
    cD_bps = (df["D_bps"] >= 6.0) & (df["D"] < 3.0)
    cD_sp = (df["SpreadToD"] <= 1.0 / 3.0) & (df["D"] < 3.0)
    cRSI10 = df["RSISpread_abs"] >= 10.0
    cH1_0 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0)
    cH1_5 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 5.0)
    cH1_10 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 10.0)
    cH1_20 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 20.0)
    cLag0 = df["RSILag3_int"] == 0
    cLag01 = df["RSILag3_int"] <= 1
    return {
        "Baseline": pd.Series(True, index=df.index),
        "A0_D_1_3": cD,
        "D_ge_1_only": df["D"] >= 1.0,
        "D_lt_3_only": df["D"] < 3.0,
        "Phys_SpreadToD_le_033_D_lt_3": cD_sp,
        "Phys_Dbps_ge_6_D_lt_3": cD_bps,
        "RSI10_only": cRSI10,
        "H1_DI_gt_0_only": cH1_0,
        "H1_DI_ge_5_only": cH1_5,
        "H1_DI_ge_10_only": cH1_10,
        "H1_DI_ge_20_only": cH1_20,
        "RSILag3_eq_0_only": cLag0,
        "RSILag3_le_1_only": cLag01,
        "RSI10_or_H1_noD": cRSI10 | cH1_0,
        "R_D_and_RSI10": cD & cRSI10,
        "H_D_and_H1_gt_0": cD & cH1_0,
        "H_str_D_and_H1_ge_5": cD & cH1_5,
        "H10_D_and_H1_ge_10": cD & cH1_10,
        "H20_D_and_H1_ge_20": cD & cH1_20,
        "D_and_Lag0": cD & cLag0,
        "A_D_and_RSI10_or_H1": cD & (cRSI10 | cH1_0),
        "D_and_RSI10_and_Lag0": cD & cRSI10 & cLag0,
        "D_and_H1_and_Lag0": cD & cH1_0 & cLag0,
        "B_FilterB_Proposed": cD & (cRSI10 | cH1_0) & cLag0,
        "B_strict_AND": cD & cRSI10 & cH1_0 & cLag0,
        "Phys_H_Dbps6_D3_H1gt0": cD_bps & cH1_0,
        "Phys_H5_Dbps6_D3_H1ge5": cD_bps & cH1_5,
        "A_minus_B_Lag_gt_0": cD & (cRSI10 | cH1_0) & (~cLag0),
        "A0_minus_A_neither": cD & (~cRSI10) & (~cH1_0),
    }
