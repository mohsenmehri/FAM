#!/usr/bin/env python3
"""Reproduce R34B fill-snapshot and Gann causal/OOS screens for Phase 4.2."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
CSV = ROOT / "exports/backtest_new_20261223/csv"
OUT = ROOT / "reports/phase_4_2_signal_quality/results"
OUT.mkdir(parents=True, exist_ok=True)

def auc_rank(pos, neg):
    pos = pd.Series(pos).dropna()
    neg = pd.Series(neg).dropna()
    if not len(pos) or not len(neg):
        return np.nan
    both = pd.concat([pos, neg], ignore_index=True)
    ranks = both.rank(method="average").to_numpy()
    u = ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2
    return float(u / (len(pos) * len(neg)))

def main():
    labels = pd.read_csv(CSV / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv")
    labels["SetupID"] = labels.SetupID.astype(str)
    outcome = labels.set_index("SetupID").FinalEvent.to_dict()

    # Stream R34B parts. Keep only actual FILL_OBS snapshots.
    frames = []
    qc = {"fill_obs": 0, "time_ok_true": 0, "core_read_ok_true": 0,
          "future_closed_bar": 0, "future_forming_bar": 0}
    parts = sorted((CSV / "FAM_R34B_parts").glob("*.csv"))
    for part in parts:
        for chunk in pd.read_csv(part, chunksize=100000, low_memory=False):
            chunk = chunk[chunk.Event.eq("FILL_OBS")].copy()
            if chunk.empty:
                continue
            qc["fill_obs"] += len(chunk)
            qc["time_ok_true"] += chunk.TimeOK.astype(str).str.lower().isin(["true", "1"]).sum()
            qc["core_read_ok_true"] += chunk.CoreReadOK.astype(str).str.lower().isin(["true", "1"]).sum()
            qc["future_closed_bar"] += (pd.to_numeric(chunk.ClosedBar, errors="coerce") >
                                         pd.to_numeric(chunk.ObservedAt, errors="coerce")).sum()
            qc["future_forming_bar"] += (pd.to_numeric(chunk.FormingBar, errors="coerce") >
                                          pd.to_numeric(chunk.ObservedAt, errors="coerce")).sum()
            chunk["SetupID"] = chunk.SetupID.astype(str)
            chunk["FinalEvent"] = chunk.SetupID.map(outcome)
            chunk = chunk[chunk.FinalEvent.isin(["STOP", "TP"])]
            side_sign = np.where(chunk.Side.eq("BUY"), 1.0, -1.0)
            atr = pd.to_numeric(chunk.ATR, errors="coerce")
            close = pd.to_numeric(chunk.Close, errors="coerce")
            ema20 = pd.to_numeric(chunk.EMA20, errors="coerce")
            ema50 = pd.to_numeric(chunk.EMA50, errors="coerce")
            ema200 = pd.to_numeric(chunk.EMA200, errors="coerce")
            plus = pd.to_numeric(chunk.DIPlus, errors="coerce")
            minus = pd.to_numeric(chunk.DIMinus, errors="coerce")
            upper = pd.to_numeric(chunk.BBUpper, errors="coerce")
            lower = pd.to_numeric(chunk.BBLower, errors="coerce")
            chunk["DIaligned"] = side_sign * (plus - minus)
            chunk["EMADistATR"] = side_sign * (close - ema200) / atr
            chunk["EMAGap20_50_ATR"] = side_sign * (ema20 - ema50) / atr
            chunk["EMAGap50_200_ATR"] = side_sign * (ema50 - ema200) / atr
            chunk["BBPosition"] = (close - lower) / (upper - lower)
            frames.append(chunk[["Step", "TF", "FinalEvent", "RSI", "RSI_Shift6",
                                 "ATR", "ADX", "DIaligned", "EMADistATR",
                                 "EMAGap20_50_ATR", "EMAGap50_200_ATR", "BBPosition"]])
    snap = pd.concat(frames, ignore_index=True)
    features = ["RSI", "RSI_Shift6", "ATR", "ADX", "DIaligned", "EMADistATR",
                "EMAGap20_50_ATR", "EMAGap50_200_ATR", "BBPosition"]
    med = snap.groupby(["Step", "TF", "FinalEvent"])[features].median().reset_index()
    med.to_csv(OUT / "r34b_fill_snapshot_medians.csv", index=False)
    auc_rows = []
    for (step, tf), g in snap.groupby(["Step", "TF"]):
        stop, tp = g[g.FinalEvent.eq("STOP")], g[g.FinalEvent.eq("TP")]
        for feature in features:
            auc_rows.append({"Step": step, "TF": tf, "Feature": feature,
                             "StopN": stop[feature].notna().sum(),
                             "TPN": tp[feature].notna().sum(),
                             "AUC_Stop": auc_rank(stop[feature], tp[feature])})
    pd.DataFrame(auc_rows).to_csv(OUT / "r34b_fill_snapshot_auc.csv", index=False)

    # Gann rows are joined to executed setups by exact SignalTime + Side.
    f = pd.read_csv(CSV / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", low_memory=False)
    f["SetupID"] = f.SetupID.astype(str)
    f["JoinKey"] = f.SignalTime.astype(str) + "|" + f.Direction.astype(str)
    f["Year"] = pd.to_datetime(f.SignalTime).dt.year
    f = f.merge(labels[["SetupID", "FinalEvent", "ReachedStep4", "ReachedStep5", "FinalProfit"]],
                on="SetupID", validate="one_to_one")
    f["JoinKey"] = f.SignalTime.astype(str) + "|" + f.Direction.astype(str)
    g = pd.read_csv(CSV / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv",
                    sep=";", low_memory=False)
    g["JoinKey"] = g.SignalTime.astype(str) + "|" + g.Side.astype(str)
    g = g.merge(f[["JoinKey", "FeatureAsOfTime", "Year", "FinalEvent", "ReachedStep4",
                   "ReachedStep5", "FinalProfit"]], on="JoinKey", how="inner")
    g["AsOfTimeParsed"] = pd.to_datetime(g.AsOfTime, format="%Y.%m.%d %H:%M:%S", errors="coerce")
    g["FeatureAsOfParsed"] = pd.to_datetime(g.FeatureAsOfTime, format="%Y.%m.%d %H:%M:%S", errors="coerce")
    qc["gann_matched_rows"] = len(g)
    qc["gann_future_asof"] = int((g.AsOfTimeParsed > g.FeatureAsOfParsed).sum())
    g["StopFlag"] = g.FinalEvent.eq("STOP").astype(int)
    auc_rows = []
    for (tf, period), z in g.assign(Period=np.where(g.Year.le(2018), "TRAIN_2014_2018", "TEST_2019_2026")).groupby(["Timeframe", "Period"]):
        for feature in ["AnchorAgeBars", "SignedDistance1x1ATR", "Above1x1", "PrimaryFanBullish"]:
            auc_rows.append({"Timeframe": tf, "Period": period, "Feature": feature,
                             "N": len(z), "Stops": int(z.StopFlag.sum()),
                             "AUC_Stop": auc_rank(z.loc[z.StopFlag.eq(1), feature],
                                                 z.loc[z.StopFlag.eq(0), feature])})
    pd.DataFrame(auc_rows).to_csv(OUT / "gann_stop_auc_train_test.csv", index=False)
    with open(OUT / "phase_4_2_qc_summary.json", "w", encoding="utf-8") as fh:
        json.dump(qc, fh, ensure_ascii=False, indent=2)
    print(json.dumps(qc, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
