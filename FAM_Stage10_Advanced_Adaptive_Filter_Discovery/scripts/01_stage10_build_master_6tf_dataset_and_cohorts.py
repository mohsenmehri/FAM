#!/usr/bin/env python3
"""
Stage 10 — Script 01: Build Master 6-Timeframe Zero-Lookahead Dataset & Observed Trade Universe
==============================================================================================
Strictly Read-Only on origin/main@6760f50a25 (/tmp/stage8_1_raw/extracted/).
Zero synthetic outcomes for untraded signals; NaN/missing values preserved explicitly.

Outputs written to FAM_Stage10_Advanced_Adaptive_Filter_Discovery/results/:
  - 01_master_signals_7637_features.json.gz  (compact internal cache for Scripts 02-04, NOT committed if large — or CSV!)
  - 01_observed_trade_universe_2825.csv      (all 2,825 unique signals executed in >=1 of 11 real MT5 builds)
  - 01_unique_stops_37_full_anatomy.csv      (all 37 unique stopped signals with R36 paths + 6-TF pre-entry features)
  - 01_real_11_builds_benchmark.csv          (exact real MT5 benchmark panel for all 11 builds)
  - 01_dataset_integrity_summary.json        (zero-lookahead, parity vs Stage 8.1/9, coverage audit)
"""

import csv
import gzip
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = Path("/tmp/stage8_1_raw/extracted")
OUT_DIR = REPO_ROOT / "FAM_Stage10_Advanced_Adaptive_Filter_Discovery" / "results"
CACHE_PATH = Path("/tmp/stage10_master_cache.json.gz")

BUILD_ORDER = [
    "S7_R0_CONTROL",
    "S7_R1_REFERENCE",
    "S7_HC1",
    "S7_HC4",
    "S7_HB1",
    "S7_HB5",
    "S7_HHR2",
    "S7_HB4_STEAM",
    "S7_HC6_STEAM",
    "S7_HB1_NO_DBPS",
    "S7_HB5_T01_SOFT",
]
# Canonical deduplication priority matching Stage 9: R0 -> SOFT -> others
PRIORITY = ["S7_R0_CONTROL", "S7_HB5_T01_SOFT"] + [
    b for b in BUILD_ORDER if b not in ("S7_R0_CONTROL", "S7_HB5_T01_SOFT")
]

TF_DUR_SEC = {
    "PERIOD_CURRENT": 60,
    "PERIOD_M5": 300,
    "PERIOD_M15": 900,
    "PERIOD_M30": 1800,
    "PERIOD_H1": 3600,
    "PERIOD_H4": 14400,
}
TF_SHORT = {
    "PERIOD_CURRENT": "M1",
    "PERIOD_M5": "M5",
    "PERIOD_M15": "M15",
    "PERIOD_M30": "M30",
    "PERIOD_H1": "H1",
    "PERIOD_H4": "H4",
}
TFS_6 = ["M1", "M5", "M15", "M30", "H1", "H4"]


def find_one(build: str, pattern: str) -> Path:
    matches = list((RAW_DIR / build).rglob(pattern))
    assert len(matches) == 1, f"{build}/{pattern} -> {len(matches)} matches"
    return matches[0]


def sfloat(val: str) -> Optional[float]:
    s = (val or "").strip()
    if not s or s.upper() in ("NA", "NAN", "NULL", "NONE"):
        return None
    try:
        x = float(s)
        if not math.isfinite(x) or abs(x) >= 1e100:
            return None
        return x
    except ValueError:
        return None


def sint(val: str) -> Optional[int]:
    x = sfloat(val)
    return int(round(x)) if x is not None else None


def dt_to_epoch_utc(s: str) -> int:
    s = s.strip()
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M"):
        try:
            return int(datetime.strptime(s, fmt).replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            continue
    raise ValueError(f"Unparseable datetime: {s}")


def read_csv(path: Path, delimiter: str = ",") -> List[dict]:
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def write_csv(path: Path, rows: List[dict], fieldnames: Optional[List[str]] = None) -> None:
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            clean = {}
            for k in fieldnames:
                v = r.get(k, "")
                if v is None:
                    clean[k] = ""
                elif isinstance(v, float):
                    clean[k] = "" if not math.isfinite(v) else f"{v:.8g}"
                else:
                    clean[k] = v
            w.writerow(clean)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("[01] Loading all 11 real MT5 builds from /tmp/stage8_1_raw/extracted/ ...")

    # 1. Load SignalGate, Labels, R35D, R35C, Features, R36 across all 11 builds
    ref_sg: Dict[int, dict] = {}
    sg_by_build: Dict[str, Dict[int, dict]] = {}
    trades_by_build: Dict[str, Dict[int, dict]] = {}
    r36_by_build: Dict[str, Dict[int, dict]] = {}
    benchmark_rows: List[dict] = []

    for b in BUILD_ORDER:
        sg_rows = read_csv(find_one(b, "Phase5_SignalGate_*.csv"))
        assert len(sg_rows) == 7637, f"{b} SG len={len(sg_rows)}"
        sg_map = {int(r["SignalID"]): r for r in sg_rows}
        sg_by_build[b] = sg_map
        if b == "S7_R0_CONTROL":
            ref_sg = sg_map
        else:
            for sid in range(1, 7638):
                a, c = ref_sg[sid], sg_map[sid]
                assert (a["SignalTime"], a["Direction"], a["PivotKeys"]) == (
                    c["SignalTime"], c["Direction"], c["PivotKeys"]
                ), f"Identity mismatch in {b} SignalID={sid}"

        lb_map = {int(r["SetupID"]): r for r in read_csv(find_one(b, "RX_*_Labels.csv"))}
        r35d_map = {int(r["SetupID"]): r for r in read_csv(find_one(b, "FAM_R35D_*.csv"))}
        ft_map = {int(r["SetupID"]): r for r in read_csv(find_one(b, "RX_*_Features.csv"))}
        r35c_step1 = {}
        r35c_maxstep = defaultdict(int)
        for r in read_csv(find_one(b, "FAM_R35C_*.csv")):
            suid = int(r["SetupID"])
            st = int(r["Step"])
            if st > r35c_maxstep[suid]:
                r35c_maxstep[suid] = st
            if st == 1:
                r35c_step1[suid] = r
        r36_setup = {int(r["SetupID"]): r for r in read_csv(find_one(b, "FAM_R36B_FIX2_*.csv"))}

        b_trades: Dict[int, dict] = {}
        b_r36: Dict[int, dict] = {}
        for sid, r in sg_map.items():
            if r["ExecutionStatus"] != "OPENED":
                continue
            suid = int(r["SetupID"])
            lb = lb_map[suid]
            d = r35d_map[suid]
            c1 = r35c_step1[suid]
            ft = ft_map[suid]
            max_step = int(lb["MaxStep"])
            assert max_step == r35c_maxstep[suid], f"{b} SetupID={suid} MaxStep mismatch"
            fe = lb["FinalEvent"]
            complete = fe in ("TP", "STOP", "EMA")
            assert (int(lb["IsCensored"]) == 0) == complete
            fp = float(lb["FinalProfit"])
            setup_d = float(c1["SetupD"])
            atr_d = float(ft["ATRDistance"])
            assert setup_d > 0 and atr_d > 0
            mae_p = sfloat(d["MAEPriceFromFirstFill"])
            mfe_p = sfloat(d["MFEPriceFromFirstFill"])
            min_ml = sfloat(d["MinAccountMarginLevelPct"])
            mae_d_setup = (mae_p / setup_d) if mae_p is not None else None
            mfe_d_setup = (mfe_p / setup_d) if mfe_p is not None else None
            mae_d_atr = (mae_p / atr_d) if mae_p is not None else None
            mfe_d_atr = (mfe_p / atr_d) if mfe_p is not None else None
            st_dt = r["SignalTime"]
            rec = {
                "Build": b,
                "SignalID": sid,
                "SetupID": suid,
                "SignalTime": st_dt,
                "Year": int(st_dt[:4]),
                "Month": f"{st_dt[:4]}-{st_dt[5:7]}",
                "Direction": r["Direction"],
                "FinalEvent": fe,
                "Complete": complete,
                "Win": complete and (fp > 0.0),
                "Stop": complete and (fe == "STOP"),
                "FinalProfit": fp,
                "MaxStep": max_step,
                "S4": complete and (max_step >= 4),
                "S5": complete and (max_step >= 5),
                "SetupD": setup_d,
                "ATRDistance": atr_d,
                "MAE_Price": mae_p,
                "MFE_Price": mfe_p,
                "MAED_SetupD": mae_d_setup,
                "MFED_SetupD": mfe_d_setup,
                "MAED_ATRD": mae_d_atr,
                "MFED_ATRD": mfe_d_atr,
                "MinMarginLevel": min_ml,
                "CloseTime": lb["CloseTime"],
                "Step1FillTime": lb["Step1FillTime"],
            }
            b_trades[sid] = rec
            if suid in r36_setup:
                sh = r36_setup[suid]
                min_gross = float(sh["MinGross"])
                min_gross_loss = max(0.0, -min_gross)
                start_msc = int(sh["StartMsc"])
                end_msc = int(sh["EndMsc"])
                b_r36[sid] = {
                    "Build": b,
                    "SignalID": sid,
                    "SetupID": suid,
                    "Status": sh["Status"],
                    "InitialStep": int(sh["InitialStep"]),
                    "FinalStep": int(sh["FinalStep"]),
                    "PostStopProgressed": int(sh["FinalStep"]) > int(sh["InitialStep"]),
                    "MinGross": min_gross,
                    "MinGrossLoss": min_gross_loss,
                    "LastGross": float(sh["LastGross"]),
                    "MinutesObserved": (end_msc - start_msc) / 60000.0,
                    "Samples": int(sh["Samples"]),
                    "TotalVolume": float(sh["TotalVolume"]),
                    "BalanceAtCapture": float(sh["BalanceAtCapture"]),
                    "EquityAtCapture": float(sh["EquityAtCapture"]),
                    "MarginAtCapture": float(sh["MarginAtCapture"]),
                    "R36_EOT": sh["Status"] == "EOT_CENSORED",
                    "R36_GE900": min_gross_loss >= 900.0,
                    "R36_GE3000": min_gross_loss >= 3000.0,
                    "R36_GE10000": min_gross_loss >= 10000.0,
                }
        assert len(b_trades) == len(lb_map) == len(r35d_map)
        assert set(b_r36.keys()) == {sid for sid, t in b_trades.items() if t["Stop"]}
        trades_by_build[b] = b_trades
        r36_by_build[b] = b_r36

        comp = [t for t in b_trades.values() if t["Complete"]]
        wins = [t for t in comp if t["Win"]]
        stops = [t for t in comp if t["Stop"]]
        gp = sum(max(0.0, t["FinalProfit"]) for t in comp)
        gl = sum(max(0.0, -t["FinalProfit"]) for t in comp)
        s4 = sum(1 for t in comp if t["S4"])
        s5 = sum(1 for t in comp if t["S5"])
        stp_s4 = sum(1 for t in comp if t["S4"] and t["Stop"])
        maed_vals = sorted(t["MAED_SetupD"] for t in comp if t["MAED_SetupD"] is not None)
        shs = list(b_r36.values())
        benchmark_rows.append({
            "Build": b,
            "Scope": "REAL_MT5_BACKTEST",
            "Opened": len(b_trades),
            "Completed": len(comp),
            "EOT": len(b_trades) - len(comp),
            "ProfitWins": len(wins),
            "Stops": len(stops),
            "StopPct": 100.0 * len(stops) / len(comp),
            "S4": s4,
            "S4Pct": 100.0 * s4 / len(comp),
            "S5": s5,
            "S5Pct": 100.0 * s5 / len(comp),
            "P_S5_given_S4": 100.0 * s5 / s4 if s4 else None,
            "P_STOP_given_S4": 100.0 * stp_s4 / s4 if s4 else None,
            "MAED_SetupD_Median": maed_vals[len(maed_vals) // 2],
            "MAE_GE6D_Pct": 100.0 * sum(1 for x in maed_vals if x >= 6.0) / len(maed_vals),
            "MAE_GE11D_Pct": 100.0 * sum(1 for x in maed_vals if x >= 11.0) / len(maed_vals),
            "RealizedNet_USD": sum(t["FinalProfit"] for t in comp),
            "PF_Completed": gp / gl if gl > 0 else None,
            "R36_GE900": sum(1 for s in shs if s["R36_GE900"]),
            "R36_GE3000": sum(1 for s in shs if s["R36_GE3000"]),
            "R36_GE10000": sum(1 for s in shs if s["R36_GE10000"]),
            "R36_EOT": sum(1 for s in shs if s["R36_EOT"]),
            "R36_WorstGrossLoss_USD": max((s["MinGrossLoss"] for s in shs), default=0.0),
        })
        print(f"  {b:18s}: open={len(b_trades):4d} comp={len(comp):4d} win={len(wins):4d} stop={len(stops):2d} r36>=10k={benchmark_rows[-1]['R36_GE10000']}")

    # 2. Extract 100% Zero-Lookahead Pre-Entry Feature Matrix for ALL 7,637 signals from New S7_R0_CONTROL
    print("[01] Extracting full 6-TF pre-entry features (SignalGate + FAM_R34B + GannSignal + PivotKeys)...")
    features: Dict[int, dict] = {}
    pv_re = re.compile(
        r"P1=([^|]+)\|([^|;]+)\|([^;]+);P2=([^|]+)\|([^|;]+)\|([^;]+);P3=([^|]+)\|([^|;]+)\|([^;]+)"
    )

    # First pass: SignalGate + PivotKeys
    for sid in range(1, 7638):
        r = ref_sg[sid]
        sign = 1.0 if r["Direction"] == "BUY" else -1.0
        ref_price = sfloat(r["ReferencePrice"])
        atr_m1 = sfloat(r["ATR_M1"])
        st_epoch = dt_to_epoch_utc(r["SignalTime"])
        dec_epoch = dt_to_epoch_utc(r["DecisionTime"])
        asof_epoch = dt_to_epoch_utc(r["FeatureAsOfTime"])
        assert st_epoch <= dec_epoch and asof_epoch <= dec_epoch

        f = {
            "SignalID": sid,
            "SignalTime": r["SignalTime"],
            "DecisionTime": r["DecisionTime"],
            "Year": int(r["SignalTime"][:4]),
            "Month": f"{r['SignalTime'][:4]}-{r['SignalTime'][5:7]}",
            "HourUTC": int(r["SignalTime"][11:13]),
            "Weekday": datetime.strptime(r["SignalTime"], "%Y.%m.%d %H:%M:%S").weekday(),
            "Direction": r["Direction"],
            "DirSign": sign,
            "ReferencePrice": ref_price,
            "ATR_M1": atr_m1,
            "ATR_M1_bps": (1e4 * atr_m1 / ref_price) if (atr_m1 and ref_price) else None,
            "SpreadPoints": sfloat(r["SpreadPoints"]),
            # Core T01 & RSI M5
            "RSI_M5_Shift1": sfloat(r["RSI_M5_Shift1"]),
            "RSI_M5_Shift6": sfloat(r["RSI_M5_Shift6"]),
            "RSI_M5_Slope5": sfloat(r["RSI_M5_Slope5"]),
            "RSI_M5_Valid": (sfloat(r["RSI_M5_Slope5"]) is not None) and ("INVALID_RSI" not in r["FeatureValidity"]),
            # Stage 4 Gate Features (with strict validity flags)
            "S4_M15_Valid": sint(r["S4_M15_Valid"]) == 1,
            "S4_M15_ADX": sfloat(r["S4_M15_ADX"]) if sint(r["S4_M15_Valid"]) == 1 else None,
            "S4_M15_DIAligned": sfloat(r["S4_M15_DIAligned"]) if sint(r["S4_M15_Valid"]) == 1 else None,
            "S4_M15_ADX_AgainstOnly": sfloat(r["S4_M15_ADX_AgainstOnly"]) if sint(r["S4_M15_Valid"]) == 1 else None,
            "S4_M30_Valid": sint(r["S4_M30_Valid"]) == 1,
            "S4_M30_ADX_S1": sfloat(r["S4_M30_ADX_S1"]) if sint(r["S4_M30_Valid"]) == 1 else None,
            "S4_M30_ADXSlope5": sfloat(r["S4_M30_ADXSlope5"]) if sint(r["S4_M30_Valid"]) == 1 else None,
            "S4_DBps_Valid": sint(r["S4_DBps_Valid"]) == 1,
            "S4_PreEntry_D_bps": sfloat(r["S4_PreEntry_D_bps"]) if sint(r["S4_DBps_Valid"]) == 1 else None,
            # Stage 7 Gate Features (with strict validity flags)
            "S7_EMAs_Valid": sint(r["S7_EMAs_Valid"]) == 1,
            "S7_EMAs_Ag24": sint(r["S7_EMAs_Ag24"]) if sint(r["S7_EMAs_Valid"]) == 1 else None,
            "S7_HTF_E200_Valid": sint(r["S7_HTF_E200_Valid"]) == 1,
            "S7_HTF_PriceAgEMA200": sint(r["S7_HTF_PriceAgEMA200"]) if sint(r["S7_HTF_E200_Valid"]) == 1 else None,
            "S7_H4_Valid": sint(r["S7_H4_Valid"]) == 1,
            "S7_H4_ADX": sfloat(r["S7_H4_ADX"]) if sint(r["S7_H4_Valid"]) == 1 else None,
            "S7_H4_DIAligned": sfloat(r["S7_H4_DIAligned"]) if sint(r["S7_H4_Valid"]) == 1 else None,
            "S7_H4_ADX_AgainstOnly": sfloat(r["S7_H4_ADX_AgainstOnly"]) if sint(r["S7_H4_Valid"]) == 1 else None,
            "S7_Gann_HTF4_Valid": sint(r["S7_Gann_HTF4_Valid"]) == 1,
            "S7_Gann_HTF4_Aligned": sint(r["S7_Gann_HTF4_Aligned"]) if sint(r["S7_Gann_HTF4_Valid"]) == 1 else None,
            "S7_Gann_M15": sint(r["S7_Gann_M15"]) if sint(r["S7_Gann_HTF4_Valid"]) == 1 else None,
            "S7_Gann_M30": sint(r["S7_Gann_M30"]) if sint(r["S7_Gann_HTF4_Valid"]) == 1 else None,
            "S7_Gann_H1": sint(r["S7_Gann_H1"]) if sint(r["S7_Gann_HTF4_Valid"]) == 1 else None,
            "S7_Gann_H4": sint(r["S7_Gann_H4"]) if sint(r["S7_Gann_HTF4_Valid"]) == 1 else None,
            "DI_Valid": sint(r["DI_Valid"]) == 1,
            "DI_AgainstCount": sint(r["DI_AgainstCount"]) if sint(r["DI_Valid"]) == 1 else None,
            "DI_WithCount": sint(r["DI_WithCount"]) if sint(r["DI_Valid"]) == 1 else None,
            # Concurrency snapshot from R0 (diagnostic only — never used as static filter without live state)
            "R0_ActiveTotal": sint(r["ActiveSetupsTotal"]),
            "R0_ActiveSameDir": sint(r["ActiveSameDirSetups"]),
            "R0_ActiveOppDir": sint(r["ActiveOppDirSetups"]),
            "R0_GateDecision": r["GateDecision"],
            "R0_ExecStatus": r["ExecutionStatus"],
            "R0_RejectReason": r["RejectReason"],
            "SOFT_GateDecision": sg_by_build["S7_HB5_T01_SOFT"][sid]["GateDecision"],
            "SOFT_ExecStatus": sg_by_build["S7_HB5_T01_SOFT"][sid]["ExecutionStatus"],
            "SOFT_RejectReason": sg_by_build["S7_HB5_T01_SOFT"][sid]["RejectReason"],
            "HB5_GateDecision": sg_by_build["S7_HB5"][sid]["GateDecision"],
            "HB5_ExecStatus": sg_by_build["S7_HB5"][sid]["ExecutionStatus"],
            "_asof_epoch": asof_epoch,
            "_dec_epoch": dec_epoch,
        }

        # Parse per-TF EMA against counts from S7_EMAs_TFCounts (format: M1|M5|M15|M30|H1|H4)
        tfc = (r.get("S7_EMAs_TFCounts") or "").strip().split("|")
        if f["S7_EMAs_Valid"] and len(tfc) == 6:
            vals = [sint(x) for x in tfc]
            for tf_name, v in zip(TFS_6, vals):
                f[f"{tf_name}_EMA_AgCnt4"] = v
            f["LTF_EMA_Ag12"] = sum(vals[:3]) if all(v is not None for v in vals[:3]) else None
            f["HTF_EMA_Ag12"] = sum(vals[3:]) if all(v is not None for v in vals[3:]) else None
            f["HTF4_EMA_Ag16"] = sum(vals[2:]) if all(v is not None for v in vals[2:]) else None
        else:
            for tf_name in TFS_6:
                f[f"{tf_name}_EMA_AgCnt4"] = None
            f["LTF_EMA_Ag12"] = None
            f["HTF_EMA_Ag12"] = None
            f["HTF4_EMA_Ag16"] = None

        # Existing Stage 7 counterfactual flags
        for col in r:
            if col.startswith("S7_WouldPass_"):
                f[col] = sint(r[col])

        # Divergence Pivot Geometry (100% present on all 7,637 signals, zero lookahead)
        m = pv_re.match(r["PivotKeys"])
        assert m is not None, f"Bad PivotKeys on SignalID={sid}"
        p1t = dt_to_epoch_utc(m.group(1))
        p2t = dt_to_epoch_utc(m.group(4))
        p3t = dt_to_epoch_utc(m.group(7))
        assert p1t <= p2t <= p3t <= st_epoch
        p1p, p1r = float(m.group(2)), float(m.group(3))
        p2p, p2r = float(m.group(5)), float(m.group(6))
        p3p, p3r = float(m.group(8)), float(m.group(9))
        gap12 = (p2t - p1t) / 60.0
        gap23 = (p3t - p2t) / 60.0
        span = (p3t - p1t) / 60.0
        f["Div_Gap12_Min"] = gap12
        f["Div_Gap23_Min"] = gap23
        f["Div_Span_Min"] = span
        f["Div_GapSymmetry"] = (min(gap12, gap23) / max(gap12, gap23)) if max(gap12, gap23) > 0 else None
        f["Div_Gap23_Frac"] = (gap23 / span) if span > 0 else None
        dp13 = abs(p3p - p1p)
        dp12 = abs(p2p - p1p)
        dp23 = abs(p3p - p2p)
        dr13 = abs(p3r - p1r)
        dr23 = abs(p3r - p2r)
        f["Div_PriceSpread_P1P3_ATR"] = (dp13 / atr_m1) if (atr_m1 and atr_m1 > 0) else None
        f["Div_PriceSpread_P2P3_ATR"] = (dp23 / atr_m1) if (atr_m1 and atr_m1 > 0) else None
        f["Div_PriceSpread_P1P3_bps"] = (1e4 * dp13 / ref_price) if (ref_price and ref_price > 0) else None
        f["Div_PriceAccel_23_vs_12"] = (dp23 / dp12) if dp12 > 1e-6 else None
        f["Div_RSISpread_P1P3"] = dr13
        f["Div_RSISpread_P2P3"] = dr23
        f["Div_RSI_P1_Extremity"] = (50.0 - p1r) if sign > 0 else (p1r - 50.0)
        f["Div_RSI_P3_Extremity"] = (50.0 - p3r) if sign > 0 else (p3r - 50.0)
        f["Div_RefPrice_Rebound_ATR"] = (sign * (ref_price - p3p) / atr_m1) if (ref_price is not None and atr_m1 and atr_m1 > 0) else None
        f["Div_PriceSlope_ATR_PerHr"] = ((dp13 / atr_m1) / (span / 60.0)) if (atr_m1 and atr_m1 > 0 and span > 0) else None

        features[sid] = f

    # Second pass: FAM_R34B SIGNAL_OBS (6 TFs x 7,637 = 45,822 rows) with strict zero-lookahead check
    r34b_path = find_one("S7_R0_CONTROL", "FAM_R34B_*.csv")
    r34b_sig_rows = 0
    r34b_la_rejected = 0
    cur_idx = 0
    with r34b_path.open("r", encoding="utf-8-sig", errors="replace") as f_in:
        rdr = csv.DictReader(f_in)
        for row in rdr:
            if row["Event"] != "SIGNAL_OBS":
                continue
            sid = (cur_idx // 6) + 1
            cur_idx += 1
            r34b_sig_rows += 1
            ft = features[sid]
            ev_time = int(row["EventTime"])
            assert ev_time == dt_to_epoch_utc(ft["SignalTime"])
            assert row["Side"] == ft["Direction"]
            tf_raw = row["TF"]
            tf = TF_SHORT[tf_raw]
            dur = TF_DUR_SEC[tf_raw]
            closed_bar = sint(row["ClosedBar"]) or 0
            time_ok = row["TimeOK"].strip().lower() == "true"
            core_ok = row["CoreReadOK"].strip().lower() == "true"
            zero_la_ok = (closed_bar > 0) and (closed_bar + dur - 1 <= ft["_asof_epoch"])
            if not zero_la_ok:
                r34b_la_rejected += 1
            valid = time_ok and core_ok and zero_la_ok

            sign = ft["DirSign"]
            ref_p = ft["ReferencePrice"]
            adx = sfloat(row["ADX"]) if valid else None
            dip = sfloat(row["DIPlus"]) if valid else None
            dim = sfloat(row["DIMinus"]) if valid else None
            atr = sfloat(row["ATR"]) if valid else None
            rsi = sfloat(row["RSI"]) if valid else None
            rsi6 = sfloat(row["RSI_Shift6"]) if valid else None
            e20 = sfloat(row["EMA20"]) if valid else None
            e50 = sfloat(row["EMA50"]) if valid else None
            e100 = sfloat(row["EMA100"]) if valid else None
            e200 = sfloat(row["EMA200"]) if valid else None
            bbu = sfloat(row["BBUpper"]) if valid else None
            bbl = sfloat(row["BBLower"]) if valid else None

            di_signed = ((dip - dim) * sign) if (dip is not None and dim is not None) else None
            adx_ag = (adx if di_signed < 0 else 0.0) if (adx is not None and di_signed is not None) else None
            adx_with = (adx if di_signed >= 0 else 0.0) if (adx is not None and di_signed is not None) else None
            # Directional RSI slope: negative means turning IN FAVOR of our mean-reversion? Wait:
            # Check sign of RSI_M5_Slope5 in SignalGate!
            # For BUY (falling knife): RSI_Shift1 < RSI_Shift6 -> raw slope < 0? Wait: let's store BOTH raw AND signed!
            rsi_slope_signed = ((rsi - rsi6) * sign) if (rsi is not None and rsi6 is not None) else None
            rsi_signed = ((rsi - 50.0) * sign) if rsi is not None else None
            atr_bps = (1e4 * atr / ref_p) if (atr is not None and ref_p) else None

            # Directional distance against EMA20/50/100/200 in ATR units: positive = price is AGAINST our trade direction relative to EMA
            # BUY wants price ABOVE EMA -> if EMA > RefPrice, (EMA - RefPrice)*1 / ATR > 0 (against!)
            # SELL wants price BELOW EMA -> if EMA < RefPrice, (EMA - RefPrice)*(-1) / ATR > 0 (against!)
            ag_e20 = ((e20 - ref_p) * sign / atr) if (e20 is not None and ref_p is not None and atr and atr > 0) else None
            ag_e50 = ((e50 - ref_p) * sign / atr) if (e50 is not None and ref_p is not None and atr and atr > 0) else None
            ag_e100 = ((e100 - ref_p) * sign / atr) if (e100 is not None and ref_p is not None and atr and atr > 0) else None
            ag_e200 = ((e200 - ref_p) * sign / atr) if (e200 is not None and ref_p is not None and atr and atr > 0) else None

            # EMA Stack against: EMA20 vs EMA50, EMA50 vs EMA100, EMA100 vs EMA200 all ordered against trade direction (0..3)
            ema_stack_ag = None
            if None not in (e20, e50, e100, e200):
                # For BUY: bearish stack is e20 < e50 < e100 < e200 => (e50-e20)*sign > 0
                ema_stack_ag = int((e50 - e20) * sign > 0) + int((e100 - e50) * sign > 0) + int((e200 - e100) * sign > 0)
            ema_fan_ag_atr = ((e200 - e20) * sign / atr) if (e200 is not None and e20 is not None and atr and atr > 0) else None

            # Directional Bollinger Band stretch: positive = stretched AGAINST trade (below BBL for BUY -> Wait: BUY fades drop, so below BBL is oversold!)
            # Define AgainstBB = (MidBB - RefPrice) * sign / (HalfBBWidth): > +1 means beyond outer adverse band
            bb_ag_pos = None
            bb_width_atr = None
            if bbu is not None and bbl is not None and bbu > bbl and ref_p is not None:
                mid = 0.5 * (bbu + bbl)
                half = 0.5 * (bbu - bbl)
                bb_ag_pos = (mid - ref_p) * sign / half
                if atr and atr > 0:
                    bb_width_atr = (bbu - bbl) / atr

            ft[f"{tf}_ADX"] = adx
            ft[f"{tf}_AgainstDI"] = (-di_signed) if di_signed is not None else None
            ft[f"{tf}_ADXAgainst"] = adx_ag
            ft[f"{tf}_ADXWith"] = adx_with
            ft[f"{tf}_ATRbps"] = atr_bps
            ft[f"{tf}_SignedRSI"] = rsi_signed
            ft[f"{tf}_SignedRSISlope5"] = rsi_slope_signed
            ft[f"{tf}_AgainstEMA20_ATR"] = ag_e20
            ft[f"{tf}_AgainstEMA50_ATR"] = ag_e50
            ft[f"{tf}_AgainstEMA100_ATR"] = ag_e100
            ft[f"{tf}_AgainstEMA200_ATR"] = ag_e200
            ft[f"{tf}_EMAStackAgainst3"] = ema_stack_ag
            ft[f"{tf}_EMAFan200vs20_ATR"] = ema_fan_ag_atr
            ft[f"{tf}_AgainstBB_Z"] = bb_ag_pos
            ft[f"{tf}_BBWidth_ATR"] = bb_width_atr

    assert r34b_sig_rows == 6 * 7637, f"Expected 45822 SIGNAL_OBS rows, got {r34b_sig_rows}"

    # Cross-TF composites from R34B (strictly pre-entry)
    for sid in range(1, 7638):
        ft = features[sid]
        stacks = [ft.get(f"{tf}_EMAStackAgainst3") for tf in TFS_6]
        ft["EMAStackAgainst18"] = sum(stacks) if all(x is not None for x in stacks) else None
        htf_stacks = [ft.get(f"{tf}_EMAStackAgainst3") for tf in ("M15", "M30", "H1", "H4")]
        ft["HTF4_EMAStackAgainst12"] = sum(htf_stacks) if all(x is not None for x in htf_stacks) else None
        # Mean against EMA200 distance across M5/M15/M30/H1/H4
        e200_vals = [ft.get(f"{tf}_AgainstEMA200_ATR") for tf in ("M5", "M15", "M30", "H1", "H4")]
        valid_e200 = [x for x in e200_vals if x is not None]
        ft["Mean5TF_AgainstEMA200_ATR"] = (sum(valid_e200) / len(valid_e200)) if len(valid_e200) == 5 else None
        ft["Max5TF_AgainstEMA200_ATR"] = max(valid_e200) if len(valid_e200) == 5 else None
        # HTF ADX Against max/mean (M15, M30, H1, H4)
        htf_adx_ag = [ft.get(f"{tf}_ADXAgainst") for tf in ("M15", "M30", "H1", "H4")]
        ft["HTF4_MaxADXAgainst"] = max(htf_adx_ag) if all(x is not None for x in htf_adx_ag) else None
        ft["HTF4_MeanADXAgainst"] = (sum(htf_adx_ag) / 4.0) if all(x is not None for x in htf_adx_ag) else None
        # Count of TFs where ADXAgainst >= 25
        all_adx_ag = [ft.get(f"{tf}_ADXAgainst") for tf in TFS_6]
        ft["TFs_ADXAgainst_GE25"] = sum(1 for x in all_adx_ag if x >= 25.0) if all(x is not None for x in all_adx_ag) else None
        ft["TFs_ADXAgainst_GE20"] = sum(1 for x in all_adx_ag if x >= 20.0) if all(x is not None for x in all_adx_ag) else None

    # Third pass: GannSignal.csv (45,822 rows, all 6 TFs)
    gann_path = find_one("S7_R0_CONTROL", "*GannSignal*.csv")
    sg_key_to_sid = {(ref_sg[sid]["SignalTime"], ref_sg[sid]["Direction"]): sid for sid in range(1, 7638)}
    gann_rows_cnt = 0
    gann_la_viol = 0
    for r in read_csv(gann_path, delimiter=";"):
        sid = sg_key_to_sid[(r["SignalTime"], r["Side"])]
        ft = features[sid]
        asof_ep = dt_to_epoch_utc(r["AsOfTime"])
        if asof_ep > ft["_dec_epoch"]:
            gann_la_viol += 1
            continue
        tf = r["Timeframe"]
        valid = sint(r["Valid"]) == 1
        sign = ft["DirSign"]
        gann_rows_cnt += 1
        if valid:
            bull = sint(r["PrimaryFanBullish"])
            above = sint(r["Above1x1"])
            dist = sfloat(r["SignedDistance1x1ATR"])
            slope = sfloat(r["SlopePricePerBar"])
            atr14 = sfloat(r["ATR14"])
            # Aligned with trade direction: BUY wants bullish fan (bull==1) & above 1x1; SELL wants bearish (bull==0) & below 1x1
            fan_aligned = (1 if bull == 1 else 0) if sign > 0 else (1 if bull == 0 else 0)
            pos_aligned = (1 if above == 1 else 0) if sign > 0 else (1 if above == 0 else 0)
            # Against1x1 distance in ATR: positive = price is on adverse side of 1x1 line
            ag_dist = (-dist * sign) if dist is not None else None
            ag_slope = (-slope * sign / atr14) if (slope is not None and atr14 and atr14 > 0) else None
        else:
            fan_aligned = pos_aligned = ag_dist = ag_slope = None
        ft[f"{tf}_Gann_FanAligned"] = fan_aligned
        ft[f"{tf}_Gann_AboveAligned"] = pos_aligned
        ft[f"{tf}_Gann_Against1x1_ATR"] = ag_dist
        ft[f"{tf}_Gann_AgainstSlope_ATR"] = ag_slope

    assert gann_rows_cnt == 6 * 7637 and gann_la_viol == 0
    for sid in range(1, 7638):
        ft = features[sid]
        fans6 = [ft.get(f"{tf}_Gann_FanAligned") for tf in TFS_6]
        ft["Gann6TF_FanAligned"] = sum(fans6) if all(x is not None for x in fans6) else None
        pos6 = [ft.get(f"{tf}_Gann_AboveAligned") for tf in TFS_6]
        ft["Gann6TF_PosAligned"] = sum(pos6) if all(x is not None for x in pos6) else None
        htf_dist = [ft.get(f"{tf}_Gann_Against1x1_ATR") for tf in ("M15", "M30", "H1", "H4")]
        ft["GannHTF4_MeanAgainst1x1_ATR"] = (sum(htf_dist) / 4.0) if all(x is not None for x in htf_dist) else None
        # Drop internal helper keys
        ft.pop("_asof_epoch", None)
        ft.pop("_dec_epoch", None)

    # 3. Build Canonical Observed Trade Universe (2,825 unique executed signals) + Cross-Run Consistency Audit
    print("[01] Building canonical observed trade universe (zero synthetic outcomes for 4,812 untraded signals)...")
    observed_rows: List[dict] = []
    cross_run_profit_maxdiff = 0.0
    cross_run_event_diffs = 0
    cross_run_step_diffs = 0
    unique_stops_rows: List[dict] = []
    stop_instances_total = 0

    for sid in range(1, 7638):
        runs_open = [b for b in BUILD_ORDER if sid in trades_by_build[b]]
        if not runs_open:
            continue
        # Cross-run verification
        events = {trades_by_build[b][sid]["FinalEvent"] for b in runs_open}
        steps = {trades_by_build[b][sid]["MaxStep"] for b in runs_open}
        profs = [trades_by_build[b][sid]["FinalProfit"] for b in runs_open]
        if len(events) > 1:
            cross_run_event_diffs += 1
        if len(steps) > 1:
            cross_run_step_diffs += 1
        cross_run_profit_maxdiff = max(cross_run_profit_maxdiff, max(profs) - min(profs))

        # Canonical pick by PRIORITY
        canon_b = next(b for b in PRIORITY if sid in trades_by_build[b])
        t = trades_by_build[canon_b][sid]
        ft = features[sid]
        in_r0 = sid in trades_by_build["S7_R0_CONTROL"]
        in_soft = sid in trades_by_build["S7_HB5_T01_SOFT"]
        in_hb5 = sid in trades_by_build["S7_HB5"]
        in_hc4 = sid in trades_by_build["S7_HC4"]
        in_hc6 = sid in trades_by_build["S7_HC6_STEAM"]
        in_hhr2 = sid in trades_by_build["S7_HHR2"]
        rsi_sl = ft["RSI_M5_Slope5"]
        is_orig_band = (rsi_sl is not None) and (rsi_sl <= -1.3185)
        is_relax_band = (rsi_sl is not None) and (-1.3185 < rsi_sl <= -0.80)
        is_r0_bypassed = (ft["R0_GateDecision"] == "BYPASSED")

        # Cohort tag
        if in_r0 and in_soft:
            cohort = "R0_AND_SOFT_SHARED"
        elif in_r0 and not in_soft:
            cohort = "R0_REMOVED_BY_SOFT"
        elif (not in_r0) and in_soft and is_relax_band:
            cohort = "SOFT_RELAXED_BAND"
        elif (not in_r0) and is_r0_bypassed:
            cohort = "FREED_SLOT_FROM_R0_BYPASS"
        else:
            cohort = "OTHER_OBSERVED"

        r36 = r36_by_build[canon_b].get(sid)
        if t["Stop"]:
            stop_instances_total += sum(1 for b in runs_open if trades_by_build[b][sid]["Stop"])
            # Also verify R36 identity across runs where stopped
            r36_vals = [r36_by_build[b][sid]["MinGross"] for b in runs_open if sid in r36_by_build[b]]
            assert max(r36_vals) - min(r36_vals) < 1e-6, f"R36 mismatch on SignalID={sid}"

        obs_rec = {
            "SignalID": sid,
            "SignalTime": t["SignalTime"],
            "Year": t["Year"],
            "Month": t["Month"],
            "Direction": t["Direction"],
            "CanonicalBuild": canon_b,
            "RunsOpenedCount": len(runs_open),
            "RunsOpenedList": "|".join(runs_open),
            "Cohort": cohort,
            "In_R0": int(in_r0),
            "In_SOFT": int(in_soft),
            "In_HB5": int(in_hb5),
            "In_HC4": int(in_hc4),
            "In_HC6_STEAM": int(in_hc6),
            "In_HHR2": int(in_hhr2),
            "Band_Original": int(is_orig_band),
            "Band_Relaxed": int(is_relax_band),
            "R0_Bypassed": int(is_r0_bypassed),
            "FinalEvent": t["FinalEvent"],
            "Complete": int(t["Complete"]),
            "Win": int(t["Win"]),
            "Stop": int(t["Stop"]),
            "FinalProfit": t["FinalProfit"],
            "MaxStep": t["MaxStep"],
            "S4": int(t["S4"]),
            "S5": int(t["S5"]),
            "SetupD": t["SetupD"],
            "ATRDistance": t["ATRDistance"],
            "MAED_SetupD": t["MAED_SetupD"],
            "MFED_SetupD": t["MFED_SetupD"],
            "MAED_ATRD": t["MAED_ATRD"],
            "MinMarginLevel": t["MinMarginLevel"],
            "R36_Status": r36["Status"] if r36 else "",
            "R36_InitialStep": r36["InitialStep"] if r36 else None,
            "R36_FinalStep": r36["FinalStep"] if r36 else None,
            "R36_Progressed": int(r36["PostStopProgressed"]) if r36 else None,
            "R36_MinGross": r36["MinGross"] if r36 else None,
            "R36_MinGrossLoss": r36["MinGrossLoss"] if r36 else 0.0,
            "R36_MinutesObserved": r36["MinutesObserved"] if r36 else None,
            "R36_EOT": int(r36["R36_EOT"]) if r36 else 0,
            "R36_GE900": int(r36["R36_GE900"]) if r36 else 0,
            "R36_GE3000": int(r36["R36_GE3000"]) if r36 else 0,
            "R36_GE10000": int(r36["R36_GE10000"]) if r36 else 0,
        }
        observed_rows.append(obs_rec)

        if t["Stop"]:
            stop_rec = dict(obs_rec)
            # Add all key pre-entry features for the 37 unique stop forensic table
            for k, v in ft.items():
                if k not in stop_rec:
                    stop_rec[k] = v
            unique_stops_rows.append(stop_rec)

    assert len(observed_rows) == 2825, f"Expected 2825 observed, got {len(observed_rows)}"
    assert len(unique_stops_rows) == 37, f"Expected 37 unique stops, got {len(unique_stops_rows)}"
    assert stop_instances_total == 98, f"Expected 98 stop instances, got {stop_instances_total}"
    assert cross_run_event_diffs == 0 and cross_run_step_diffs == 0
    assert cross_run_profit_maxdiff <= 0.05

    unique_stops_rows.sort(key=lambda r: float(r["R36_MinGross"]))

    # Save CSV deliverables
    write_csv(OUT_DIR / "01_real_11_builds_benchmark.csv", benchmark_rows)
    write_csv(OUT_DIR / "01_observed_trade_universe_2825.csv", observed_rows)
    write_csv(OUT_DIR / "01_unique_stops_37_full_anatomy.csv", unique_stops_rows)

    cohort_counts = Counter(r["Cohort"] for r in observed_rows)
    summary = {
        "source_commit": "6760f50a25ca86918c1ee4ed02419fec223f528f",
        "total_raw_signals": 7637,
        "unique_observed_executed": len(observed_rows),
        "unique_observed_completed": sum(r["Complete"] for r in observed_rows),
        "unique_observed_eot": sum(1 - r["Complete"] for r in observed_rows),
        "untraded_unknown_signals": 7637 - len(observed_rows),
        "unique_stopped_signals": len(unique_stops_rows),
        "total_stop_instances_11builds": stop_instances_total,
        "r36_catastrophic_ge10000_signal_ids": [r["SignalID"] for r in unique_stops_rows if r["R36_GE10000"]],
        "cross_run_event_diffs": cross_run_event_diffs,
        "cross_run_step_diffs": cross_run_step_diffs,
        "cross_run_profit_maxdiff_usd": round(cross_run_profit_maxdiff, 6),
        "r34b_signal_obs_rows": r34b_sig_rows,
        "r34b_lookahead_rejected_rows": r34b_la_rejected,
        "gann_6tf_rows": gann_rows_cnt,
        "gann_lookahead_violations": gann_la_viol,
        "total_feature_columns_per_signal": len(features[1]),
        "cohort_counts": dict(cohort_counts),
    }
    (OUT_DIR / "01_dataset_integrity_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    # Save compact gzipped cache in /tmp for blazing-fast Scripts 02-04
    cache_obj = {
        "features": {str(k): v for k, v in features.items()},
        "observed": {str(r["SignalID"]): r for r in observed_rows},
        "trades_by_build": {
            b: {str(sid): t for sid, t in td.items()} for b, td in trades_by_build.items()
        },
        "r36_by_build": {
            b: {str(sid): s for sid, s in sd.items()} for b, sd in r36_by_build.items()
        },
        "sg_gate_by_build": {
            b: {
                str(sid): (r["GateDecision"], r["ExecutionStatus"], r["RejectReason"])
                for sid, r in m.items()
            }
            for b, m in sg_by_build.items()
        },
    }
    with gzip.open(CACHE_PATH, "wt", encoding="utf-8") as gz:
        json.dump(cache_obj, gz)

    print("\n=== SCRIPT 01 COMPLETE ===")
    print(json.dumps(summary, indent=2))
    print(f"Cache written to {CACHE_PATH} ({CACHE_PATH.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
