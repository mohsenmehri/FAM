#!/usr/bin/env python3
"""Reproduce the core Phase 4.2 FAM signal-quality screens.

Run from repository root:
  python reports/phase_4_2_signal_quality/scripts/phase_4_2_reproduce.py

Dependencies: pandas, numpy
All filters are Tier-2 historical screens. This script does not change EA code
and must not be used to authorize live trading.
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
CSV = ROOT / "exports/backtest_new_20261223/csv"
OUT = ROOT / "reports/phase_4_2_signal_quality/results"
ATLAS = ROOT / "reports/phase_4_2_signal_quality/stop_atlas"
OUT.mkdir(parents=True, exist_ok=True)
ATLAS.mkdir(parents=True, exist_ok=True)

FEATURES = "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv"
LABELS = "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv"
R33 = "FAM_R33_XAUUSD_M0_1388707200_7854.csv"
R35D = "FAM_R35D_XAUUSD_M0_1388707200_6922.csv"
R36B = "FAM_R36B_FIX2_XAUUSD_1388707200_7479.csv"
GANN = "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv"

def read_csv(name, **kwargs):
    return pd.read_csv(CSV / name, low_memory=False, **kwargs)

def pf(s):
    wins = s[s > 0].sum()
    losses = -s[s < 0].sum()
    return wins / losses if losses > 0 else np.nan

def metrics(df, denom=None):
    n = len(df)
    return {
        "N": n,
        "KeepPct": n / denom if denom else np.nan,
        "Stops": int((df.FinalEvent == "STOP").sum()),
        "StopRate": float((df.FinalEvent == "STOP").mean()) if n else np.nan,
        "Step4": int(df.ReachedStep4.sum()),
        "Step4Rate": float(df.ReachedStep4.mean()) if n else np.nan,
        "Step5": int(df.ReachedStep5.sum()),
        "Step5Rate": float(df.ReachedStep5.mean()) if n else np.nan,
        "NetPnL": float(df.FinalProfit.sum()),
        "AvgPnL": float(df.FinalProfit.mean()) if n else np.nan,
        "PF": pf(df.FinalProfit),
    }

def main():
    f = read_csv(FEATURES)
    l = read_csv(LABELS)
    r = read_csv(R33)
    f["SignalTime"] = f.SignalTime.astype(str)
    f["Direction"] = f.Direction.astype(str)
    l["SetupID"] = l.SetupID.astype(str)
    f["SetupID"] = f.SetupID.astype(str)
    d = f.merge(l, on="SetupID", suffixes=("", "_label"), validate="one_to_one")
    d["Year"] = pd.to_datetime(d.SignalTime).dt.year
    d["ReachedStep4"] = d.ReachedStep4.astype(int)
    d["ReachedStep5"] = d.ReachedStep5.astype(int)
    train = d[d.Year <= 2018].copy()
    test = d[d.Year >= 2019].copy()

    r["SignalBar"] = r.SignalBar.astype(str)
    r["Side"] = r.Side.astype(str)
    r["JoinKey"] = r.SignalBar + "|" + r.Side
    d["JoinKey"] = d.SignalTime + "|" + d.Direction
    joined = d.merge(r, on="JoinKey", how="left", suffixes=("", "_r33"), validate="one_to_one")
    rows = []
    for name, flag in [("M0_BASELINE", None)] + [(f"R33_Pass{i}", f"Pass{i}") for i in range(1, 7)]:
        for period, frame in [("TRAIN_2014_2018", train), ("TEST_2019_2026", test)]:
            if flag is None:
                sub = frame
            else:
                q = frame[["JoinKey"]].merge(r[["JoinKey", flag]], on="JoinKey", how="left")
                keep = q[flag].astype(str).str.lower().eq("true").to_numpy()
                sub = frame.loc[keep]
            m = metrics(sub, len(frame))
            rows.append({"Candidate": name, "Period": period, **m})
    pd.DataFrame(rows).to_csv(OUT / "reproduced_R33_passes.csv", index=False)

    # D normalizations; SpreadATRNorm = spread / ATR.
    d["D"] = pd.to_numeric(d.ATRDistance, errors="coerce")
    d["D_bps"] = d.D / pd.to_numeric(d.FillPrice, errors="coerce") * 10000
    d["D_ATR"] = d.D / pd.to_numeric(d.M1_ATR, errors="coerce")
    d["D_spread"] = d.D_ATR / pd.to_numeric(d.SpreadATRNorm, errors="coerce")
    d_train, d_test = d[d.Year <= 2018], d[d.Year >= 2019]
    d_rows = []
    for key in ["D", "D_bps", "D_ATR", "D_spread"]:
        threshold = d_train[key].median()
        sub = d_test[d_test[key] <= threshold]
        d_rows.append({"Feature": key, "TrainMedianThreshold": threshold,
                       "TestKeep": len(sub), "TestKeepPct": len(sub)/len(d_test),
                       "Stops": int((sub.FinalEvent == "STOP").sum()),
                       "Step4": int(sub.ReachedStep4.sum()),
                       "Step5": int(sub.ReachedStep5.sum()),
                       "NetPnL": float(sub.FinalProfit.sum())})
    pd.DataFrame(d_rows).to_csv(OUT / "reproduced_D_normalization.csv", index=False)

    # Stop event table + five nearest positive TP comparisons.
    r35 = read_csv(R35D)
    r36 = read_csv(R36B)
    f["D_bps"] = pd.to_numeric(f.ATRDistance, errors="coerce") / pd.to_numeric(f.FillPrice, errors="coerce") * 10000
    tf = ["M1", "M5", "M15", "M30", "H1"]
    base = ["RSI", "ADX", "DI_Signed", "EMA200DistATR", "BB_Position", "MACD_Hist"]
    feature_cols = ["D_bps", "SpreadATRNorm", "CandleATRNorm", "DivGap12", "DivGap23",
                    "DivSpan", "DivGapRatio", "PriceDivStrength", "RSIDivStrength",
                    "DivergenceAngle"] + [t + "_" + x for t in tf for x in base]
    x = f[feature_cols].apply(pd.to_numeric, errors="coerce")
    scale = x.std(ddof=0).replace(0, 1).fillna(1)
    z = (x - x.mean()) / scale
    d = d.reset_index(drop=True)
    z = z.reset_index(drop=True)
    stop_idx = d.index[d.FinalEvent.eq("STOP")].to_list()
    tp_idx = d.index[d.FinalEvent.eq("TP") & d.FinalProfit.gt(0)].to_list()
    r35["SetupID"] = r35.SetupID.astype(str)
    r36["SetupID"] = r36.SetupID.astype(str)
    r35 = r35.set_index("SetupID")
    r36 = r36.set_index("SetupID")
    stop_rows, match_rows = [], []
    for si in stop_idx:
        s = d.iloc[si]
        cand = [j for j in tp_idx if d.iloc[j].Direction == s.Direction
                and abs(int(d.iloc[j].Year) - int(s.Year)) <= 3]
        if len(cand) < 5:
            cand = [j for j in tp_idx if d.iloc[j].Direction == s.Direction]
        delta = z.iloc[cand].to_numpy() - z.iloc[si].to_numpy()
        dist = np.sqrt(np.nanmean(delta * delta, axis=1))
        order = np.argsort(dist)[:5]
        sr = r35.loc[s.SetupID] if s.SetupID in r35.index else None
        xr = r36.loc[s.SetupID] if s.SetupID in r36.index else None
        stop_rows.append({
            "SetupID": s.SetupID, "SignalTime": s.SignalTime, "Direction": s.Direction,
            "FinalPnL": s.FinalProfit, "MaxStep": s.MaxStep,
            "MAEPrice": sr.get("MAEPriceFromFirstFill", np.nan) if sr is not None else np.nan,
            "MFEPrice": sr.get("MFEPriceFromFirstFill", np.nan) if sr is not None else np.nan,
            "UnderwaterMinutes": sr.get("UnderwaterObservedMsc", np.nan)/60000 if sr is not None else np.nan,
            "LongestUnderwaterMinutes": sr.get("LongestUnderwaterObservedMsc", np.nan)/60000 if sr is not None else np.nan,
            "MinAccountMarginLevelPct": sr.get("MinAccountMarginLevelPct", np.nan) if sr is not None else np.nan,
            "VirtualMinGross": xr.get("MinGross", np.nan) if xr is not None else np.nan,
        })
        for rank, ix in enumerate(order, 1):
            j = cand[ix]
            c = d.iloc[j]
            match_rows.append({"StopSetupID": s.SetupID, "StopTime": s.SignalTime,
                "Direction": s.Direction, "StopFinalPnL": s.FinalProfit,
                "MatchedRank": rank, "MatchedSetupID": c.SetupID,
                "MatchedTime": c.SignalTime, "MatchedFinalPnL": c.FinalProfit,
                "MatchedMaxStep": c.MaxStep, "SimilarityDistance": float(dist[ix]),
                "MatchedYearDelta": int(c.Year) - int(s.Year)})
    pd.DataFrame(stop_rows).to_csv(ATLAS / "StopAtlas_105_Events_reproduced.csv", index=False)
    pd.DataFrame(match_rows).to_csv(ATLAS / "StopAtlas_525_SimilarTrades_reproduced.csv", index=False)

    # StepPlacement medians; conditional snapshots, not entry-time predictors.
    sp = pd.read_csv(CSV / "StepPlacementResearch_XAUUSD.csv", skiprows=1, low_memory=False)
    cols = [c for c in ["M1_RSI", "M1_ADX", "M1_ATR", "M1_EMA200DistATR",
                        "FillBarATRNorm", "FillBarBodyRatio", "FillBarCLV",
                        "SweepDepthATR", "BOSBreakDistanceATR", "OBDistPct"] if c in sp]
    sp.groupby("StepNo")[cols].median().to_csv(OUT / "step_placement_medians.csv")

    print("Core Phase 4.2 reproduction complete.")
    print("Important: R33 screens are Tier-2 only; no live/operational approval.")
    print("Visual screenshot review and full 1.1M candidate-level reconstruction are separate pending tasks.")

if __name__ == "__main__":
    main()
