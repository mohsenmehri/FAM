"""
r00_common_loader.py
Unified, zero-leakage loader & Phase-2.1-hardened statistical utilities for the
FAM Comprehensive Research Study (6,341 setups, 105 research stops, 2014-01 to 2026-02).
"""
from __future__ import annotations

import hashlib
import pathlib
import re
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]


def read_smart_csv(path: pathlib.Path, usecols=None, sep: str | None = None) -> pd.DataFrame:
    with open(path, "rb") as fh:
        l1 = fh.readline().decode("utf-8", errors="replace").strip()
    skip = 1 if (l1.lower().startswith("\ufeffsep=") or l1.lower().startswith("sep=")) else 0
    if sep is None:
        with open(path, "rb") as fh:
            for _ in range(skip):
                fh.readline()
            hdr = fh.readline().decode("utf-8", errors="replace")
        sep = ";" if hdr.count(";") > hdr.count(",") else ","
    return pd.read_csv(path, encoding="utf-8-sig", skiprows=skip, sep=sep, usecols=usecols, low_memory=False)


def parse_journal_setup6341_and_summary(log_path: pathlib.Path) -> Dict[str, float | str]:
    raw = log_path.read_bytes()
    enc = "utf-16-le" if b"\x00" in raw[:4000] else "utf-8"
    tail = raw[-1_200_000:].decode(enc, errors="replace")
    final_bal = np.nan
    stopout_time = ""
    stopout_pct = np.nan
    for line in tail.splitlines():
        m_bal = re.search(r"final balance\s+([+-]?\d+(?:\.\d+)?)\s+USD", line)
        if m_bal:
            final_bal = float(m_bal.group(1))
        m_so = re.search(r"(\d{4}\.\d{2}\.\d{2}\s+\d{2}:\d{2}:\d{2})\s+position stop out triggered at\s+([+-]?\d+(?:\.\d+)?)%", line)
        if m_so:
            stopout_time = m_so.group(1)
            stopout_pct = float(m_so.group(2))
    return {
        "final_balance_usd": final_bal,
        "broker_stopout_time": stopout_time,
        "broker_stopout_margin_pct": stopout_pct,
        "initial_deposit_usd": 10000.0,
    }


def _join_gann_signals(feat: pd.DataFrame, gann_path: pathlib.Path) -> pd.DataFrame:
    gann = pd.read_csv(
        gann_path,
        sep=";",
        usecols=[
            "SignalTime", "Side", "Timeframe", "Valid", "Above1x1",
            "PrimaryFanBullish", "SignedDistance1x1ATR", "Zone", "SlopePricePerBar", "WaveBars",
        ],
        low_memory=False,
    )
    gann = gann.drop_duplicates(subset=["SignalTime", "Side", "Timeframe"], keep="first")
    dir_sign = np.where(gann["Side"] == "BUY", 1.0, -1.0)
    # Alignment: BUY wants price above 1x1 (Above1x1==1) and bullish fan; SELL wants Below 1x1 (Above1x1==0) and bearish fan
    gann["Aligned_1x1"] = np.where(
        gann["Valid"] == 1,
        np.where(((gann["Side"] == "BUY") & (gann["Above1x1"] == 1)) | ((gann["Side"] == "SELL") & (gann["Above1x1"] == 0)), 1.0, 0.0),
        np.nan,
    )
    gann["Aligned_Fan"] = np.where(
        gann["Valid"] == 1,
        np.where(((gann["Side"] == "BUY") & (gann["PrimaryFanBullish"] == 1)) | ((gann["Side"] == "SELL") & (gann["PrimaryFanBullish"] == 0)), 1.0, 0.0),
        np.nan,
    )
    gann["Dist1x1_Signed"] = np.where(gann["Valid"] == 1, dir_sign * pd.to_numeric(gann["SignedDistance1x1ATR"], errors="coerce"), np.nan)

    base = feat[["SetupID", "SignalTime", "Direction"]].copy()
    for tf in TFS:
        sub = gann[gann["Timeframe"] == tf][["SignalTime", "Side", "Aligned_1x1", "Aligned_Fan", "Dist1x1_Signed"]].rename(
            columns={
                "Side": "Direction",
                "Aligned_1x1": f"Gann_{tf}_Aligned",
                "Aligned_Fan": f"Gann_{tf}_FanAligned",
                "Dist1x1_Signed": f"Gann_{tf}_Dist1x1_Signed",
            }
        )
        base = base.merge(sub, on=["SignalTime", "Direction"], how="left")

    al_cols = [f"Gann_{tf}_Aligned" for tf in TFS]
    fan_cols = [f"Gann_{tf}_FanAligned" for tf in TFS]
    base["Gann_Aligned_Count"] = base[al_cols].sum(axis=1, min_count=1)
    base["Gann_Against_Count"] = base[al_cols].notna().sum(axis=1) - base["Gann_Aligned_Count"]
    base["Gann_FanAligned_Count"] = base[fan_cols].sum(axis=1, min_count=1)
    return base.drop(columns=["SignalTime", "Direction"])


def _join_divergence_candidates(feat: pd.DataFrame, dc_path: pathlib.Path) -> pd.DataFrame:
    """
    Stream the 528 MB DivergenceCandidates.csv and match each of the 6,341 executed setups:
      Priority 1: Exact (ConfirmationTime==SignalTime, Side, P1Time, P2Time, P3Time)
      Priority 2: Exact (ConfirmationTime==SignalTime, Side) with minimum |P3Price-feat.P3Price| + |P1Price-feat.P1Price|
    """
    key_df = feat[["SetupID", "SignalTime", "Direction", "P1Time", "P2Time", "P3Time", "P1Price", "P3Price"]].copy()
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
    for chunk in pd.read_csv(dc_path, sep=";", usecols=use_cols, chunksize=250_000, low_memory=False):
        mask = [k in sig_set for k in zip(chunk["ConfirmationTime"], chunk["Side"])]
        if any(mask):
            kept.append(chunk.loc[mask].copy())
    cand = pd.concat(kept, ignore_index=True)

    # Merge on (SignalTime==ConfirmationTime, Direction==Side) and pick best match per SetupID
    m = key_df.merge(
        cand,
        left_on=["SignalTime", "Direction"],
        right_on=["ConfirmationTime", "Side"],
        how="left",
        suffixes=("", "_dc"),
    )
    m["_exact_piv"] = (
        (m["P1Time"] == m["P1Time_dc"]) &
        (m["P2Time"] == m["P2Time_dc"]) &
        (m["P3Time"] == m["P3Time_dc"])
    ).astype(int)
    m["_pdiff"] = (m["P3Price"] - m["P3Price_dc"]).abs().fillna(1e9) + (m["P1Price"] - m["P1Price_dc"]).abs().fillna(1e9)
    m = m.sort_values(["SetupID", "_exact_piv", "_pdiff", "QualityScore"], ascending=[True, False, True, False])
    best = m.drop_duplicates(subset=["SetupID"], keep="first")

    out_cols = [
        "SetupID", "_exact_piv", "PatternType", "PivotScale",
        "RSILag1", "RSILag2", "RSILag3",
        "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread",
        "PromP1ATR14", "PromP2ATR14", "PromP3ATR14", "MinPromATR14", "GapSymmetry",
        "LineClearPass", "LegacyFiltersPass", "LegacyZonePass",
        "QualityScore", "PriceScore", "RSIScore", "ProminenceScore", "SymmetryScore", "ZoneScore",
    ]
    res = best[out_cols].rename(columns={"_exact_piv": "DC_ExactPivotMatch", "RSISpread": "DC_RSISpread"})
    return res


def _join_step1_placement(step_path: pathlib.Path) -> pd.DataFrame:
    cols = [
        "SetupID", "StepNo", "AdverseFillVsPlannedPoints", "AdverseFillVsPlannedATR",
        "FillBarATRNorm", "FillBarBodyRatio", "FillBarCLV", "FillBarTickVolumeRatio20", "FillBarTickVolumeZ20",
        "BarsSinceSwingHigh", "BarsSinceSwingLow", "DistToSwingHighATR", "DistToSwingLowATR",
        "SweptPriorHigh", "SweptPriorLow", "SweepDepthATR", "CloseBackInsidePriorRange", "SweepRejectionWickRatio",
    ]
    sp = read_smart_csv(step_path, usecols=cols)
    sp1 = sp[sp["StepNo"] == 1].drop(columns=["StepNo"]).drop_duplicates(subset=["SetupID"], keep="first")
    return sp1


def build_or_load_master(data_root: pathlib.Path, cache_dir: pathlib.Path) -> Tuple[pd.DataFrame, Dict[str, object]]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_pkl = cache_dir / "master_6341_v1.pkl"
    meta_json = cache_dir / "meta_v1.json"
    if cache_pkl.exists() and meta_json.exists():
        import json
        df = pd.read_pickle(cache_pkl)
        meta = json.loads(meta_json.read_text(encoding="utf-8"))
        return df, meta

    feat = read_smart_csv(data_root / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv")
    lbl = read_smart_csv(data_root / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv")
    r35d = read_smart_csv(data_root / "FAM_R35D_XAUUSD_M0_1388707200_6922.csv")
    r36b = read_smart_csv(data_root / "FAM_R36B_FIX2_XAUUSD_1388707200_7479.csv")
    log_info = parse_journal_setup6341_and_summary(data_root / "20261223.log")

    # Drop duplicate join columns from labels
    lbl_drop = [c for c in ["RunID", "PositionID", "Step1FillTime"] if c in lbl.columns]
    df = feat.merge(lbl.drop(columns=lbl_drop), on="SetupID", how="inner")
    assert len(df) == 6341, f"Expected 6341 setups, got {len(df)}"

    # Merge FAM_R35D (tick-by-tick MAE/MFE/underwater/margin)
    r35d_ren = r35d.rename(columns={"Status": "R35D_Status"})
    df = df.merge(r35d_ren, on="SetupID", how="left")

    # Merge FAM_R36B_FIX2 (tick-by-tick Post-$300 Virtual Loss Tracking for all 105 stops)
    r36_cols = {c: f"R36B_{c}" for c in r36b.columns if c != "SetupID"}
    df = df.merge(r36b.rename(columns=r36_cols), on="SetupID", how="left")

    # Merge Gann 6-TF (100% match)
    gann_df = _join_gann_signals(feat, data_root / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv")
    df = df.merge(gann_df, on="SetupID", how="left")

    # Merge DivergenceCandidates (100% signal match)
    dc_df = _join_divergence_candidates(feat, data_root / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_DivergenceCandidates.csv")
    df = df.merge(dc_df, on="SetupID", how="left")

    # Merge Step-1 placement & liquidity sweep metrics
    sp1_df = _join_step1_placement(data_root / "StepPlacementResearch_XAUUSD.csv")
    df = df.merge(sp1_df, on="SetupID", how="left")

    # Map StopScreenshot PNG filenames (105/105)
    png_map = {}
    for p in sorted((data_root / "StopScreenshots").rglob("*.png")):
        m = re.search(r"_S(\d+)_", p.name)
        if m:
            png_map[int(m.group(1))] = str(p)
    df["StopScreenshotPath"] = df["SetupID"].map(png_map)

    # Timestamps & Calendar
    df["SignalTime_dt"] = pd.to_datetime(df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    df["Step1Time_dt"] = pd.to_datetime(df["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
    df["CloseTime_dt"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S")
    df["Year"] = df["Step1Time_dt"].dt.year
    df["CloseYear"] = df["CloseTime_dt"].dt.year
    df["CloseYearMonth"] = df["CloseTime_dt"].dt.strftime("%Y-%m")
    df["DurationMin"] = (df["CloseTime_dt"] - df["Step1Time_dt"]).dt.total_seconds() / 60.0
    df["UnderwaterMin"] = pd.to_numeric(df["UnderwaterObservedMsc"], errors="coerce") / 60000.0
    df["LongestUnderwaterMin"] = pd.to_numeric(df["LongestUnderwaterObservedMsc"], errors="coerce") / 60000.0
    df["PostStopVirtualDurHours"] = (
        (pd.to_numeric(df["R36B_EndMsc"], errors="coerce") - pd.to_numeric(df["R36B_StartMsc"], errors="coerce")) / 3_600_000.0
    )

    # Core Target Flags & True PnL Reconciliation (including SetupID=6341 broker stopout)
    df["IsStop"] = (df["FinalEvent"] == "STOP").astype(int)
    df["IsStep4Plus"] = (df["ReachedStep4"] == 1).astype(int)
    df["IsStep5"] = (df["ReachedStep5"] == 1).astype(int)
    df["IsWin"] = (df["FinalEvent"] == "TP").astype(int)
    df["IsBuy"] = (df["Direction"] == "BUY").astype(int)
    df["DirSign"] = np.where(df["Direction"] == "BUY", 1.0, -1.0)

    # Real backtest PnL: RX_Labels FinalProfit sums to -9876.80; SetupID=6341 (IsCensored=1) was broker-stopped at -1.37 final balance => -124.57
    sum_labels = float(df["FinalProfit"].sum())
    setup6341_loss = float(log_info["final_balance_usd"] - log_info["initial_deposit_usd"] - sum_labels)
    df["NetPnL_Labels"] = pd.to_numeric(df["FinalProfit"], errors="coerce").fillna(0.0)
    df["NetPnL_True"] = df["NetPnL_Labels"].copy()
    df.loc[df["IsCensored"] == 1, "NetPnL_True"] = setup6341_loss

    # Normalized D & Physical Scale-Invariant Features (Task 7)
    df["D"] = pd.to_numeric(df["ATRDistance"], errors="coerce")
    df["D_bps"] = 10000.0 * df["D"] / df["FillPrice"]
    df["SpreadUSD"] = pd.to_numeric(df["SpreadPoints"], errors="coerce") * 0.01  # XAUUSD 100 pts = $1.00 (verify vs SpreadToLadderD)
    # Check exact point size from SpreadToLadderD = SpreadUSD / D
    ratio_check = (df["SpreadUSD"] / df["D"].replace(0, np.nan)) / df["SpreadToLadderD"].replace(0, np.nan)
    pt_scale = float(np.nanmedian(ratio_check))
    if not np.isfinite(pt_scale) or abs(pt_scale - 1.0) > 0.2:
        df["SpreadUSD"] = df["SpreadToLadderD"] * df["D"]
    df["Spread_over_D"] = pd.to_numeric(df["SpreadToLadderD"], errors="coerce")
    df["D_over_Spread"] = df["D"] / df["SpreadUSD"].replace(0, np.nan)
    for tf in TFS:
        atr_c = f"{tf}_ATR"
        if atr_c in df.columns:
            df[f"D_over_{tf}_ATR"] = df["D"] / pd.to_numeric(df[atr_c], errors="coerce").replace(0, np.nan)
        # Signed directional indicator conventions (+ = WITH trade direction, - = AGAINST trade direction)
        if f"{tf}_EMA200DistATR" in df.columns:
            # EMA200DistATR is (Close - EMA200)/ATR; multiply by DirSign so + = price on WITH-trend side of EMA200
            df[f"{tf}_EMA200Dist_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_EMA200DistATR"], errors="coerce")
        if f"{tf}_MACD_Hist" in df.columns:
            df[f"{tf}_MACD_Hist_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_MACD_Hist"], errors="coerce")
            df[f"{tf}_MACD_Main_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_MACD_Main"], errors="coerce")
        if f"{tf}_CCI" in df.columns:
            df[f"{tf}_CCI_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_CCI"], errors="coerce")
        if f"{tf}_RSI" in df.columns:
            df[f"{tf}_RSI_Signed"] = df["DirSign"] * (pd.to_numeric(df[f"{tf}_RSI"], errors="coerce") - 50.0)
        if f"{tf}_Stoch_K" in df.columns:
            df[f"{tf}_Stoch_Signed"] = df["DirSign"] * (pd.to_numeric(df[f"{tf}_Stoch_K"], errors="coerce") - 50.0)
        if f"{tf}_BB_Position" in df.columns:
            df[f"{tf}_BBPos_Signed"] = df["DirSign"] * (pd.to_numeric(df[f"{tf}_BB_Position"], errors="coerce") - 0.5)
        if f"{tf}_EMA20Slope5ATR" in df.columns:
            df[f"{tf}_EMA20Slope_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_EMA20Slope5ATR"], errors="coerce")
        if f"{tf}_EMA200Slope5ATR" in df.columns:
            df[f"{tf}_EMA200Slope_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_EMA200Slope5ATR"], errors="coerce")
        if f"{tf}_EMAGap2050ATR" in df.columns:
            df[f"{tf}_EMAGap2050_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_EMAGap2050ATR"], errors="coerce")
        if f"{tf}_EMAGap50200ATR" in df.columns:
            df[f"{tf}_EMAGap50200_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_EMAGap50200ATR"], errors="coerce")
        if f"{tf}_ROC5_ATR" in df.columns:
            df[f"{tf}_ROC5_Signed"] = df["DirSign"] * pd.to_numeric(df[f"{tf}_ROC5_ATR"], errors="coerce")

    # Ladder geometric loss at Step 5 (nominal distance from Step1 to Step5 = 1 + 2 + 3 + 5 = 11*D -> wait: check exact Step levels!)
    df["Step1ToStep2_D"] = (df["FillPrice"] - df["Step2Level"]).abs() / df["D"].replace(0, np.nan)
    df["Step1ToStep5_USD"] = (df["FillPrice"] - df["Step5Level"]).abs()
    df["Step1ToStep5_in_D"] = df["Step1ToStep5_USD"] / df["D"].replace(0, np.nan)
    # Theoretical floating loss at Step 5 fill (0.01*d5 + 0.02*(d5-d2) + 0.04*(d5-d3) + 0.08*(d5-d4)) * 100 oz/lot
    d2 = (df["FillPrice"] - df["Step2Level"]).abs()
    d3 = (df["FillPrice"] - df["Step3Level"]).abs()
    d4 = (df["FillPrice"] - df["Step4Level"]).abs()
    d5 = (df["FillPrice"] - df["Step5Level"]).abs()
    df["TheoreticalLossAtStep3Fill_USD"] = (0.01 * d3 + 0.02 * (d3 - d2)) * 100.0
    df["TheoreticalLossAtStep4Fill_USD"] = (0.01 * d4 + 0.02 * (d4 - d2) + 0.04 * (d4 - d3)) * 100.0
    df["TheoreticalLossAtStep5Fill_USD"] = (0.01 * d5 + 0.02 * (d5 - d2) + 0.04 * (d5 - d3) + 0.08 * (d5 - d4)) * 100.0

    # Gold Price Regime
    df["PriceRegime"] = pd.cut(
        df["FillPrice"],
        bins=[0, 1500, 2000, 2700, 3800, 100000],
        labels=["1_Low(<$1500)", "2_Mid($1500-$2000)", "3_High($2000-$2700)", "4_Bull($2700-$3800)", "5_Parabolic(>$3800)"],
    ).astype(str)

    # Strict temporal split tag (IS: 2014-2019, OOS: 2020-2024, Holdout: 2025-2026)
    df["PeriodSplit"] = np.where(
        df["Year"] <= 2019, "IS_2014_2019",
        np.where(df["Year"] <= 2024, "OOS_2020_2024", "Holdout_2025_2026"),
    )

    meta = {
        **log_info,
        "n_setups": int(len(df)),
        "n_stops": int(df["IsStop"].sum()),
        "n_censored": int(df["IsCensored"].sum()),
        "sum_labels_pnl": round(sum_labels, 2),
        "setup6341_broker_stopout_loss": round(setup6341_loss, 2),
        "sum_true_pnl": round(float(df["NetPnL_True"].sum()), 2),
        "gann_match_pct": round(100.0 * float(df["Gann_Aligned_Count"].notna().mean()), 2),
        "dc_match_pct": round(100.0 * float(df["QualityScore"].notna().mean()), 2),
        "dc_exact_pivot_pct": round(100.0 * float(df["DC_ExactPivotMatch"].mean()), 2),
        "r36b_coverage": int(df["R36B_MinGross"].notna().sum()),
        "png_coverage": int(df["StopScreenshotPath"].notna().sum()),
    }
    import json
    df.to_pickle(cache_pkl)
    meta_json.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return df, meta


# ==============================================================================
# PHASE-2.1 HARDENED METHODOLOGICAL UTILITIES
# ==============================================================================

def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    q = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if ok.sum() == 0:
        return q
    pv = p[ok]
    m = len(pv)
    order = np.argsort(pv)
    ranked = pv[order]
    adj = np.empty(m, dtype=float)
    prev = 1.0
    for i in range(m - 1, -1, -1):
        val = min(prev, ranked[i] * m / (i + 1))
        adj[i] = val
        prev = val
    out = np.empty(m, dtype=float)
    out[order] = np.clip(adj, 0.0, 1.0)
    q[ok] = out
    return q


def closed_max_dd_closetime(df: pd.DataFrame, pnl_col: str = "NetPnL_True") -> Tuple[float, float]:
    """Chronological CloseTime atomic aggregation drawdown (Phase 2.1 Fix 1)."""
    if len(df) == 0:
        return 0.0, 0.0
    grp = df.groupby("CloseTime_dt", sort=True)[pnl_col].sum().values
    eq = 10000.0 + np.cumsum(grp)
    eq_full = np.concatenate([[10000.0], eq])
    peaks = np.maximum.accumulate(eq_full)
    dd_usd = peaks - eq_full
    dd_pct = np.where(peaks > 0, 100.0 * dd_usd / peaks, 0.0)
    return float(np.max(dd_usd)), float(np.max(dd_pct))


def event_driven_overlap_dd(df: pd.DataFrame, pnl_col: str = "NetPnL_True", dd_col: str = "MaxDDMoney") -> Tuple[float, float]:
    """True Open+Close event-driven worst concurrent floating DD bound (Phase 2.1 Fix 1)."""
    if len(df) == 0:
        return 0.0, 0.0
    events = []
    for sid, ot, ct, pnl, mdd in zip(
        df["SetupID"].values,
        df["Step1Time_dt"].values,
        df["CloseTime_dt"].values,
        df[pnl_col].values,
        df[dd_col].fillna(0.0).values,
    ):
        events.append((ot, 0, int(sid), float(pnl), float(mdd)))  # OPEN first at identical timestamp
        events.append((ct, 1, int(sid), float(pnl), float(mdd)))  # CLOSE second
    events.sort(key=lambda x: (x[0], x[1], x[2]))

    closed_eq = 10000.0
    peak_eq = 10000.0
    active_mdd: Dict[int, float] = {}
    max_dd_usd = 0.0
    max_dd_pct = 0.0

    for _, etype, sid, pnl, mdd in events:
        if etype == 0:
            active_mdd[sid] = max(0.0, mdd)
            worst_eq = closed_eq - sum(active_mdd.values())
        else:
            # Check worst moment right before close while overlapping positions are open
            worst_eq = closed_eq - sum(active_mdd.values())
            dd_now = peak_eq - worst_eq
            if dd_now > max_dd_usd:
                max_dd_usd = dd_now
            if peak_eq > 0:
                max_dd_pct = max(max_dd_pct, 100.0 * dd_now / peak_eq)
            active_mdd.pop(sid, None)
            closed_eq += pnl
            if closed_eq > peak_eq:
                peak_eq = closed_eq
            worst_eq = closed_eq - sum(active_mdd.values())
        dd_now = peak_eq - worst_eq
        if dd_now > max_dd_usd:
            max_dd_usd = dd_now
        if peak_eq > 0:
            max_dd_pct = max(max_dd_pct, 100.0 * dd_now / peak_eq)
    return float(max_dd_usd), float(max_dd_pct)


def sample_stationary_bootstrap_indices(T: int, L: float, B: int, rng: np.random.Generator) -> np.ndarray:
    """Politis & Romano (1994) Stationary Bootstrap index matrix (B x T)."""
    if L <= 1:
        return rng.integers(0, T, size=(B, T))
    p = 1.0 / float(L)
    idx = np.empty((B, T), dtype=np.int32)
    idx[:, 0] = rng.integers(0, T, size=B)
    for t in range(1, T):
        restart = rng.random(B) < p
        idx[:, t] = np.where(restart, rng.integers(0, T, size=B), (idx[:, t - 1] + 1) % T)
    return idx


def sample_mbb_indices(T: int, L: int, B: int, rng: np.random.Generator) -> np.ndarray:
    """Moving Block Bootstrap index matrix (B x T)."""
    if L <= 1:
        return rng.integers(0, T, size=(B, T))
    n_blocks = int(np.ceil(T / L))
    max_start = T - L + 1
    starts = rng.integers(0, max_start, size=(B, n_blocks))
    offsets = np.arange(L, dtype=np.int32)
    idx = (starts[:, :, None] + offsets[None, None, :]).reshape(B, n_blocks * L)[:, :T]
    return idx


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(4 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()
