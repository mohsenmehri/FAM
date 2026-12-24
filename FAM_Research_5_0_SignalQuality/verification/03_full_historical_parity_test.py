#!/usr/bin/env python3
"""
FAM Phase 5.0 — Verification Script 03:
100% Historical Parity Audit across ALL 6,341 setups (2014-2026) +
Raw-Tick Causal M1->M5 & M1->M15 (M1_REBUILD vs M15_CLOSED) Parity Audit on ALL 138 2014 real-tick setups.

Outputs:
  - FAM_Research_5_0_SignalQuality/FAM_Phase_5_0_Parity_Test.csv (6,341 rows, full setup-by-setup audit)
  - FAM_Research_5_0_SignalQuality/verification/03_parity_summary.json (exact aggregate stats & every discrepancy)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/user/FAM")
OUT_CSV = ROOT / "FAM_Research_5_0_SignalQuality" / "FAM_Phase_5_0_Parity_Test.csv"
OUT_JSON = ROOT / "FAM_Research_5_0_SignalQuality" / "verification" / "03_parity_summary.json"

P5_B3_INTERCEPT = -3.691674
P5_B3_BETA_RSI = 0.292184
P5_B3_BETA_GANN = -0.516725
P5_B4_INTERCEPT = -2.101939
P5_B4_BETA_RSI = 0.242476
P5_B4_BETA_GANN = -0.500525
P5_B4_BETA_LOGATRPCT = 0.472152

THR_B1 = {"30": -1.3185, "50": -0.7597, "70": -0.2217, "80": 0.1106}
THR_B3 = {"50": -4.161084, "70": -3.917483, "80": -3.800858}
THR_B4_70 = -3.955958


def wilder_rsi_14(closes: np.ndarray) -> np.ndarray:
    n = len(closes)
    out = np.full(n, np.nan)
    if n < 15:
        return out
    diff = np.diff(closes)
    gains = np.where(diff > 0, diff, 0.0)
    losses = np.where(diff < 0, -diff, 0.0)
    ag = np.mean(gains[:14])
    al = np.mean(losses[:14])
    out[14] = 100.0 if al == 0.0 else 100.0 - 100.0 / (1.0 + ag / al)
    for i in range(15, n):
        ag = (ag * 13.0 + gains[i - 1]) / 14.0
        al = (al * 13.0 + losses[i - 1]) / 14.0
        out[i] = 100.0 if al == 0.0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def compute_gann_anchor_dir(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, lb: int = 1200) -> tuple[bool, bool, str]:
    n = len(closes)
    if n < 25:
        return False, False, "INVALID_GANN_INSUFFICIENT_HISTORY"
    s = max(0, n - 1 - lb)
    # Last absolute low in [s .. n-1]
    uB1 = s
    uP1 = lows[s]
    for i in range(s, n):
        if lows[i] <= uP1:
            uP1 = lows[i]
            uB1 = i
    bPeak, pPeak = uB1, uP1
    if uB1 < n - 1:
        bPeak = uB1 + 1
        pPeak = highs[bPeak]
        for i in range(uB1 + 1, n):
            if highs[i] >= pPeak:
                pPeak = highs[i]
                bPeak = i
    uValid = ((bPeak - uB1) >= 5 and pPeak > uP1)

    # Last absolute high in [s .. n-1]
    dB1 = s
    dP1 = highs[s]
    for i in range(s, n):
        if highs[i] >= dP1:
            dP1 = highs[i]
            dB1 = i
    bTrough, pTrough = dB1, dP1
    if dB1 < n - 1:
        bTrough = dB1 + 1
        pTrough = lows[bTrough]
        for i in range(dB1 + 1, n):
            if lows[i] <= pTrough:
                pTrough = lows[i]
                bTrough = i
    dValid = ((bTrough - dB1) >= 5 and pTrough < dP1)

    if not uValid and not dValid:
        return False, False, "INVALID_GANN_NO_VALID_FAN"
    if uValid and dValid:
        mid = 0.5 * (dP1 + uP1)
        if uB1 > dB1:
            post_hi = float(np.max(highs[uB1:n]))
            is_bull = (((n - 1) - uB1) >= 15 and post_hi > uP1 + (dP1 - uP1) * 0.15)
        else:
            is_bull = (closes[n - 1] >= mid)
    elif uValid:
        is_bull = True
    else:
        is_bull = False

    if not ((is_bull and uValid) or ((not is_bull) and dValid)):
        return False, False, "INVALID_GANN_NO_ACTIVE_FAN"
    return True, is_bull, "VALID"


def main() -> None:
    feat = pd.read_pickle("/tmp/fam_p43_work/features_6341.pkl")
    rx = pd.read_csv("/tmp/fam_p43_raw/extracted/data/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)
    gann_csv = pd.read_csv("/tmp/fam_p43_raw/extracted/data/Files/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv", sep=";", low_memory=False)
    gm15 = gann_csv[gann_csv["Timeframe"] == "M15"].copy()
    gm15["SigDT"] = pd.to_datetime(gm15["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    gm15["AsOfDT"] = pd.to_datetime(gm15["AsOfTime"], format="%Y.%m.%d %H:%M:%S")

    # Merge exact 6,341 executed setups
    df = feat[["SetupID", "SignalTime", "Direction", "TrueOutcome", "M5_Dir_RSISlope5", "Gann_M15_FanDir_Aligned", "M1_ATR_Pct"]].merge(
        rx[["SetupID", "FillPrice", "PlannedEntry", "CandleClose", "SpreadPoints", "M1_ATR", "M5_RSI", "M5_RSISlope5"]],
        on="SetupID",
        how="inner",
    )
    assert len(df) == 6341, f"Expected 6,341 setups, got {len(df)}"
    df["SigDT"] = pd.to_datetime(df["SignalTime"])
    df = df.merge(
        gm15[["SigDT", "Side", "AsOfDT", "Valid", "PrimaryFanBullish"]].rename(
            columns={"Side": "Direction", "Valid": "GannCSV_Valid", "PrimaryFanBullish": "GannCSV_PrimaryBull"}
        ),
        on=["SigDT", "Direction"],
        how="left",
    )
    assert len(df) == 6341 and df["GannCSV_PrimaryBull"].notna().all(), "Expected 1:1 GannSignal M15 join for all 6,341 setups!"

    is_buy = (df["Direction"] == "BUY").to_numpy()
    dir_sign = np.where(is_buy, 1.0, -1.0)

    # 1. RSI M5 exact parity
    df["EA_RSI_Slope5"] = dir_sign * df["M5_RSISlope5"].astype(float)
    df["RSI_Slope_AbsDiff"] = np.abs(df["EA_RSI_Slope5"] - df["M5_Dir_RSISlope5"].astype(float))

    # 2. Gann M15 CSV exact parity
    df["GannCSV_Aligned"] = np.where(is_buy, df["GannCSV_PrimaryBull"] == 1, df["GannCSV_PrimaryBull"] == 0).astype(int)
    df["Gann_CSV_Match_Train"] = (df["GannCSV_Aligned"] == df["Gann_M15_FanDir_Aligned"].astype(int)).astype(int)

    # 3. Exact B1 / B3 / B4 scores & decisions
    df["B1_Allow_30"] = (df["EA_RSI_Slope5"] <= THR_B1["30"]).astype(int)
    df["B1_Allow_30_ExactQ30"] = (df["EA_RSI_Slope5"] <= -1.3184887).astype(int)
    df["B1_Allow_50"] = (df["EA_RSI_Slope5"] <= THR_B1["50"]).astype(int)
    df["B1_Allow_70"] = (df["EA_RSI_Slope5"] <= THR_B1["70"]).astype(int)
    df["B1_Allow_80"] = (df["EA_RSI_Slope5"] <= THR_B1["80"]).astype(int)

    df["B3_Z_Train"] = P5_B3_INTERCEPT + P5_B3_BETA_RSI * df["M5_Dir_RSISlope5"] + P5_B3_BETA_GANN * df["Gann_M15_FanDir_Aligned"]
    df["B3_Z_EA_M1Rebuild"] = P5_B3_INTERCEPT + P5_B3_BETA_RSI * df["EA_RSI_Slope5"] + P5_B3_BETA_GANN * df["GannCSV_Aligned"]
    df["B3_Z_AbsDiff"] = np.abs(df["B3_Z_EA_M1Rebuild"] - df["B3_Z_Train"])
    df["B3_Allow_50"] = (df["B3_Z_EA_M1Rebuild"] <= THR_B3["50"]).astype(int)
    df["B3_Allow_70"] = (df["B3_Z_EA_M1Rebuild"] <= THR_B3["70"]).astype(int)
    df["B3_Allow_80"] = (df["B3_Z_EA_M1Rebuild"] <= THR_B3["80"]).astype(int)

    # 4. B4 ReferencePrice parity: Train(FillPrice) vs PlannedEntry vs EstLiveQuote(Ask/Bid) vs CandleClose!
    df["EstLiveQuote_AskBid"] = np.where(is_buy, df["CandleClose"] + df["SpreadPoints"] * 0.01, df["CandleClose"])
    log_fill = np.log((100.0 * df["M1_ATR"] / df["FillPrice"]).clip(lower=1e-6))
    log_plan = np.log((100.0 * df["M1_ATR"] / df["PlannedEntry"]).clip(lower=1e-6))
    log_live = np.log((100.0 * df["M1_ATR"] / df["EstLiveQuote_AskBid"]).clip(lower=1e-6))
    log_cc   = np.log((100.0 * df["M1_ATR"] / df["CandleClose"]).clip(lower=1e-6))

    df["B4_Z_Train_FillPrice"]  = P5_B4_INTERCEPT + P5_B4_BETA_RSI * df["M5_Dir_RSISlope5"] + P5_B4_BETA_GANN * df["Gann_M15_FanDir_Aligned"] + P5_B4_BETA_LOGATRPCT * log_fill
    df["B4_Z_EA_LiveQuote"]     = P5_B4_INTERCEPT + P5_B4_BETA_RSI * df["EA_RSI_Slope5"] + P5_B4_BETA_GANN * df["GannCSV_Aligned"] + P5_B4_BETA_LOGATRPCT * log_live
    df["B4_Z_Alt_PlannedEntry"] = P5_B4_INTERCEPT + P5_B4_BETA_RSI * df["EA_RSI_Slope5"] + P5_B4_BETA_GANN * df["GannCSV_Aligned"] + P5_B4_BETA_LOGATRPCT * log_plan
    df["B4_Z_Alt_CandleClose"]  = P5_B4_INTERCEPT + P5_B4_BETA_RSI * df["EA_RSI_Slope5"] + P5_B4_BETA_GANN * df["GannCSV_Aligned"] + P5_B4_BETA_LOGATRPCT * log_cc

    df["B4_AbsDiff_PlannedEntry_vs_Train"] = np.abs(df["B4_Z_Alt_PlannedEntry"] - df["B4_Z_Train_FillPrice"])
    df["B4_AbsDiff_LiveQuote_vs_Train"]   = np.abs(df["B4_Z_EA_LiveQuote"] - df["B4_Z_Train_FillPrice"])
    df["B4_AbsDiff_CandleClose_vs_Train"] = np.abs(df["B4_Z_Alt_CandleClose"] - df["B4_Z_Train_FillPrice"])
    df["B4_Allow70_Train"]        = (df["B4_Z_Train_FillPrice"] <= THR_B4_70).astype(int)
    df["B4_Allow70_PlannedEntry"] = (df["B4_Z_Alt_PlannedEntry"] <= THR_B4_70).astype(int)
    df["B4_Allow70_LiveQuote"]    = (df["B4_Z_EA_LiveQuote"] <= THR_B4_70).astype(int)
    df["B4_Allow70_CandleClose"]  = (df["B4_Z_Alt_CandleClose"] <= THR_B4_70).astype(int)
    df["B4_Flip_PlannedEntry"]    = (df["B4_Allow70_PlannedEntry"] != df["B4_Allow70_Train"]).astype(int)
    df["B4_Flip_LiveQuote"]       = (df["B4_Allow70_LiveQuote"] != df["B4_Allow70_Train"]).astype(int)
    df["B4_Flip_CandleClose"]     = (df["B4_Allow70_CandleClose"] != df["B4_Allow70_Train"]).astype(int)

    # 5. RAW-TICK CAUSAL PARITY ON ALL 138 2014 REAL-TICK SETUPS (M5 RSI + Gann M1_REBUILD vs M15_CLOSED)!
    m1 = pd.read_pickle("/tmp/fam_p43_work/m1_ohlc_2014.pkl").sort_index()
    m1_times = m1.index
    m1_open = m1["Open"].to_numpy(float)
    m1_high = m1["High"].to_numpy(float)
    m1_low = m1["Low"].to_numpy(float)
    m1_close = m1["Close"].to_numpy(float)

    # Resample M5 and M15 Bid OHLC strictly chronological
    m5 = m1.resample("5min", label="left", closed="left").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
    m5["rsi14"] = wilder_rsi_14(m5["Close"].to_numpy(float))
    m15 = m1.resample("15min", label="left", closed="left").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()

    m5_idx = m5.index
    m15_idx = m15.index
    m15_h = m15["High"].to_numpy(float)
    m15_l = m15["Low"].to_numpy(float)
    m15_c = m15["Close"].to_numpy(float)
    m5_rsi = m5["rsi14"].to_numpy(float)

    # Initialize raw-tick columns as NaN / empty
    df["In_2014_RealTick_Window"] = 0
    df["Tick_RSI_Slope5"] = np.nan
    df["Tick_RSI_AbsDiff"] = np.nan
    df["Tick_Gann_M1Rebuild_Bull"] = np.nan
    df["Tick_Gann_M1Rebuild_MatchCSV"] = np.nan
    df["Tick_Gann_M15Closed_Bull"] = np.nan
    df["Tick_Gann_M15Closed_MatchM1Rebuild"] = np.nan
    df["Tick_B3_Allow70_M15Closed"] = np.nan
    df["Tick_B3_70_Flip_M15Closed_vs_M1Rebuild"] = np.nan
    df["Parity_Discrepancy_Flag"] = ""

    max_m1_time = m1_times[-1]
    tick_rows = df[df["SigDT"] <= max_m1_time].index.tolist()
    gann_m15_closed_diffs = []

    for idx in tick_rows:
        sig_dt = df.at[idx, "SigDT"]
        asof_dt = df.at[idx, "AsOfDT"]
        buy = (df.at[idx, "Direction"] == "BUY")
        ds = 1.0 if buy else -1.0
        df.at[idx, "In_2014_RealTick_Window"] = 1

        # A) M5 RSI shift=1 & shift=6 (strictly closed: m5_open + 5min - 1s <= asof_dt)
        # Find last M5 bar whose end <= asof_dt
        m5_ends = m5_idx + pd.Timedelta(seconds=299)
        pos5 = int(np.searchsorted(m5_ends, asof_dt, side="right")) - 1
        if pos5 >= 5 and np.isfinite(m5_rsi[pos5]) and np.isfinite(m5_rsi[pos5 - 5]):
            ts = ds * (m5_rsi[pos5] - m5_rsi[pos5 - 5]) / 5.0
            df.at[idx, "Tick_RSI_Slope5"] = ts
            df.at[idx, "Tick_RSI_AbsDiff"] = abs(ts - float(df.at[idx, "M5_Dir_RSISlope5"]))

        # B) Gann M15 — Mode 0: M1_REBUILD (exact port of P5_ComputeGannM15)
        pos15 = int(np.searchsorted(m15_idx, asof_dt, side="right")) - 1
        start15 = max(0, pos15 - 1259)
        h_arr = m15_h[start15:pos15 + 1].copy()
        l_arr = m15_l[start15:pos15 + 1].copy()
        c_arr = m15_c[start15:pos15 + 1].copy()
        bar_open = m15_idx[pos15]
        if bar_open <= asof_dt < bar_open + pd.Timedelta(minutes=15):
            # Strictly causal M1 bars in [bar_open .. asof_dt]
            i0 = int(np.searchsorted(m1_times, bar_open, side="left"))
            i1 = int(np.searchsorted(m1_times, asof_dt, side="right"))
            if i1 > i0:
                h_arr[-1] = float(np.max(m1_high[i0:i1]))
                l_arr[-1] = float(np.min(m1_low[i0:i1]))
                c_arr[-1] = float(m1_close[i1 - 1])
        ok_rb, bull_rb, _ = compute_gann_anchor_dir(h_arr, l_arr, c_arr, lb=1200)
        assert ok_rb, f"Unexpected M1_REBUILD invalid on SetupID={df.at[idx, 'SetupID']}"
        df.at[idx, "Tick_Gann_M1Rebuild_Bull"] = int(bull_rb)
        m_rb = int(int(bull_rb) == int(df.at[idx, "GannCSV_PrimaryBull"]))
        df.at[idx, "Tick_Gann_M1Rebuild_MatchCSV"] = m_rb

        # C) Gann M15 — Mode 1: M15_CLOSED (strictly completed M15 bars <= asof_dt)
        pos15_cl = pos15 if (bar_open + pd.Timedelta(seconds=899) <= asof_dt) else (pos15 - 1)
        s_cl = max(0, pos15_cl - 1259)
        ok_cl, bull_cl, _ = compute_gann_anchor_dir(m15_h[s_cl:pos15_cl + 1], m15_l[s_cl:pos15_cl + 1], m15_c[s_cl:pos15_cl + 1], lb=1200)
        assert ok_cl
        df.at[idx, "Tick_Gann_M15Closed_Bull"] = int(bull_cl)
        m_cl = int(int(bull_cl) == int(bull_rb))
        df.at[idx, "Tick_Gann_M15Closed_MatchM1Rebuild"] = m_cl

        g_al_cl = int(buy == bull_cl)
        z_cl = P5_B3_INTERCEPT + P5_B3_BETA_RSI * float(df.at[idx, "EA_RSI_Slope5"]) + P5_B3_BETA_GANN * g_al_cl
        allow70_cl = int(z_cl <= THR_B3["70"])
        df.at[idx, "Tick_B3_Allow70_M15Closed"] = allow70_cl
        flip_cl = int(allow70_cl != int(df.at[idx, "B3_Allow_70"]))
        df.at[idx, "Tick_B3_70_Flip_M15Closed_vs_M1Rebuild"] = flip_cl

        if m_cl == 0:
            gann_m15_closed_diffs.append({
                "SetupID": int(df.at[idx, "SetupID"]),
                "SignalTime": str(df.at[idx, "SignalTime"]),
                "Direction": str(df.at[idx, "Direction"]),
                "M1_REBUILD_Bull": int(bull_rb),
                "M15_CLOSED_Bull": int(bull_cl),
                "B3_70_Flip": flip_cl,
            })

    # Tag ANY discrepancy on every single row!
    flags = []
    for r in df.itertuples(index=False):
        f = []
        if r.RSI_Slope_AbsDiff > 1e-6:
            f.append("RSI_SLOPE_DIFF")
        if r.Gann_CSV_Match_Train == 0:
            f.append("GANN_CSV_MISMATCH")
        if r.B1_Allow_30 != r.B1_Allow_30_ExactQ30:
            f.append("B1_30_ROUNDING_BOUNDARY")
        if r.B4_Flip_LiveQuote == 1:
            f.append("B4_LIVEQUOTE_FLIP")
        if r.B4_Flip_CandleClose == 1:
            f.append("B4_CANDLECLOSE_FLIP_AVOIDED")
        if r.In_2014_RealTick_Window == 1:
            if r.Tick_Gann_M1Rebuild_MatchCSV == 0:
                f.append("TICK_GANN_M1REBUILD_MISMATCH")
            if r.Tick_Gann_M15Closed_MatchM1Rebuild == 0:
                f.append("TICK_GANN_M15CLOSED_VS_M1REBUILD_DIFF")
        flags.append("|".join(f) if f else "EXACT_PARITY")
    df["Parity_Discrepancy_Flag"] = flags

    # Save full 6,341-row parity audit CSV!
    out_cols = [
        "SetupID", "SignalTime", "Direction", "TrueOutcome",
        "M5_Dir_RSISlope5", "EA_RSI_Slope5", "RSI_Slope_AbsDiff",
        "Gann_M15_FanDir_Aligned", "GannCSV_Aligned", "Gann_CSV_Match_Train",
        "B1_Allow_30", "B1_Allow_50", "B1_Allow_70", "B1_Allow_80",
        "B3_Z_Train", "B3_Z_EA_M1Rebuild", "B3_Z_AbsDiff",
        "B3_Allow_50", "B3_Allow_70", "B3_Allow_80",
        "M1_ATR", "FillPrice", "PlannedEntry", "EstLiveQuote_AskBid", "CandleClose",
        "B4_Z_Train_FillPrice", "B4_Z_Alt_PlannedEntry", "B4_Z_EA_LiveQuote", "B4_Z_Alt_CandleClose",
        "B4_AbsDiff_PlannedEntry_vs_Train", "B4_AbsDiff_LiveQuote_vs_Train", "B4_AbsDiff_CandleClose_vs_Train",
        "B4_Allow70_Train", "B4_Allow70_PlannedEntry", "B4_Flip_PlannedEntry", "B4_Flip_LiveQuote", "B4_Flip_CandleClose",
        "In_2014_RealTick_Window", "Tick_RSI_Slope5", "Tick_RSI_AbsDiff",
        "Tick_Gann_M1Rebuild_Bull", "Tick_Gann_M1Rebuild_MatchCSV",
        "Tick_Gann_M15Closed_Bull", "Tick_Gann_M15Closed_MatchM1Rebuild",
        "Tick_B3_70_Flip_M15Closed_vs_M1Rebuild", "Parity_Discrepancy_Flag",
    ]
    df[out_cols].to_csv(OUT_CSV, index=False)

    # Exact summary JSON
    t2014 = df[df["In_2014_RealTick_Window"] == 1]
    summary = {
        "N_Total_Setups": int(len(df)),
        "N_2014_RealTick_Setups": int(len(t2014)),
        "RSI_M5_Max_AbsDiff_6341": float(df["RSI_Slope_AbsDiff"].max()),
        "Gann_CSV_Match_Train_6341": f"{int(df['Gann_CSV_Match_Train'].sum())}/{len(df)}",
        "B1_30_Rounding_vs_ExactQ30_Diffs": int((df["B1_Allow_30"] != df["B1_Allow_30_ExactQ30"]).sum()),
        "B1_Retained_6341": {k: int(df[f"B1_Allow_{k}"].sum()) for k in ["30", "50", "70", "80"]},
        "B3_Z_Max_AbsDiff_6341": float(df["B3_Z_AbsDiff"].max()),
        "B3_Retained_6341": {k: int(df[f"B3_Allow_{k}"].sum()) for k in ["50", "70", "80"]},
        "B4_ActualTickQuote_PlannedEntry_Max_AbsDiff_Z": float(df["B4_AbsDiff_PlannedEntry_vs_Train"].max()),
        "B4_ActualTickQuote_PlannedEntry_Decision_Flips_6341": int(df["B4_Flip_PlannedEntry"].sum()),
        "B4_EstLiveQuote_Max_AbsDiff_Z": float(df["B4_AbsDiff_LiveQuote_vs_Train"].max()),
        "B4_EstLiveQuote_Median_AbsDiff_Z": float(df["B4_AbsDiff_LiveQuote_vs_Train"].median()),
        "B4_EstLiveQuote_Decision_Flips_6341": int(df["B4_Flip_LiveQuote"].sum()),
        "B4_CandleClose_Max_AbsDiff_Z": float(df["B4_AbsDiff_CandleClose_vs_Train"].max()),
        "B4_CandleClose_Decision_Flips_6341": int(df["B4_Flip_CandleClose"].sum()),
        "B4_Retained_70_6341": int(df["B4_Allow70_LiveQuote"].sum()),
        "Tick2014_RSI_Median_AbsDiff": float(t2014["Tick_RSI_AbsDiff"].median()),
        "Tick2014_Gann_M1Rebuild_Match_GannCSV": f"{int(t2014['Tick_Gann_M1Rebuild_MatchCSV'].sum())}/{len(t2014)}",
        "Tick2014_Gann_M15Closed_Match_M1Rebuild": f"{int(t2014['Tick_Gann_M15Closed_MatchM1Rebuild'].sum())}/{len(t2014)}",
        "Tick2014_B3_70_Flips_M15Closed_vs_M1Rebuild": int(t2014["Tick_B3_70_Flip_M15Closed_vs_M1Rebuild"].sum()),
        "Tick2014_M15Closed_vs_M1Rebuild_Diff_Details": gann_m15_closed_diffs,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("[03] === FULL HISTORICAL & REAL-TICK PARITY AUDIT SUMMARY ===")
    print(json.dumps(summary, indent=2))
    print(f"[03] Saved {OUT_CSV.name} ({len(df):,} rows, {OUT_CSV.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
