#!/usr/bin/env python3
"""
FAM Stage 10.1 — Script 01: Audited Dataset Construction, Warmup/Invalid/Fail-Closed Policy,
D6 vs D8 Exact Decomposition, and R36 Temporal Availability Audit
=============================================================================================
Read-only against /tmp/stage8_1_raw/extracted/ (all 11 real Machine B MT5 builds) and Stage 10 cache.
Makes ZERO modifications to main or any previous stage directory.

Outputs in FAM_Stage10_1_Audit_Corrections/results/:
  - 01_stage10_1_warmup_invalid_policy_audit.csv
  - 01_stage10_1_d6_vs_d8_full_decomposition.csv
  - 01_stage10_1_r36_temporal_availability_audit.csv
  - 01_stage10_1_dataset_integrity.json
And writes enriched cache to /tmp/stage10_1_audited_cache.json.gz (includes exact CloseTime,
Step1FillTime, MinMarginLevel, R36 StartMsc/EndMsc/MinGrossMsc/EndTime/MinGrossTime, and
strict Fail-Closed M5_AgainstEMA200_ATR validity).
"""

import csv
import gzip
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = Path("/tmp/stage8_1_raw/extracted")
S10_CACHE = Path("/tmp/stage10_master_cache.json.gz")
OUT_DIR = REPO_ROOT / "FAM_Stage10_1_Audit_Corrections" / "results"
OUT_CACHE = Path("/tmp/stage10_1_audited_cache.json.gz")

BUILD_ORDER = [
    "S7_R0_CONTROL", "S7_R1_REFERENCE", "S7_HC1", "S7_HC4", "S7_HB1",
    "S7_HB5", "S7_HHR2", "S7_HB4_STEAM", "S7_HC6_STEAM",
    "S7_HB1_NO_DBPS", "S7_HB5_T01_SOFT",
]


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


def find_one(build: str, pattern: str) -> Path:
    matches = list((RAW_ROOT / build).rglob(pattern))
    assert len(matches) == 1, f"{build}/{pattern} -> {len(matches)} matches"
    return matches[0]


def msc_to_mt5_str(msc: int) -> str:
    return datetime.fromtimestamp(msc / 1000.0, tz=timezone.utc).strftime("%Y.%m.%d %H:%M:%S")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("[S10.1-01] Loading Stage 10 master cache + raw 11-build timestamps & M5 R34B audit ...")

    with gzip.open(S10_CACHE, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features: Dict[int, dict] = {int(k): v for k, v in cache["features"].items()}
    observed: Dict[int, dict] = {int(k): v for k, v in cache["observed"].items()}

    # ------------------------------------------------------------------
    # 1. Extract exact CloseTime, Step1FillTime, MinMarginLevel, R36 timestamps
    #    AND actual per-build executed SignalID sets across all 11 real builds
    # ------------------------------------------------------------------
    close_meta = {}      # (build, sid) -> dict
    r36_meta = {}        # (build, sid) -> dict
    build_exec_sids: Dict[str, List[int]] = {}
    rollover_sids = set()

    for b in BUILD_ORDER:
        gate_p = find_one(b, "Phase5_SignalGate_*.csv")
        lbl_p = find_one(b, "RX_*_Labels.csv")
        r35d_p = find_one(b, "FAM_R35D_*.csv")
        r36_p = find_one(b, "FAM_R36B_FIX2_*.csv")

        setup_to_sid = {}
        opened_sids = []
        with gate_p.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                sid = int(row["SignalID"])
                if row["ExecutionStatus"] == "EXECUTION_FAILED" or row["RejectReason"] == "OPEN_REFERENCE_TRADE_FAILED":
                    rollover_sids.add(sid)
                if row["ExecutionStatus"] == "OPENED":
                    st = int(row["SetupID"])
                    setup_to_sid[st] = sid
                    opened_sids.append(sid)
        build_exec_sids[b] = opened_sids

        r35d_by_st = {}
        with r35d_p.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                r35d_by_st[int(row["SetupID"])] = row

        with lbl_p.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                st = int(row["SetupID"])
                if st in setup_to_sid:
                    sid = setup_to_sid[st]
                    d_row = r35d_by_st.get(st, {})
                    ml_s = (d_row.get("MinAccountMarginLevelPct", "") or "").strip()
                    ml = float(ml_s) if ml_s else None
                    close_meta[(b, sid)] = {
                        "CloseTime": row["CloseTime"].strip(),
                        "Step1FillTime": row["Step1FillTime"].strip(),
                        "FinalEvent": row["FinalEvent"].strip(),
                        "FinalProfit": float(row["FinalProfit"]),
                        "MinMarginLevel": ml,
                        "IsCensored": int(row["IsCensored"]),
                    }

        with r36_p.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                st = int(row["SetupID"])
                if st in setup_to_sid:
                    sid = setup_to_sid[st]
                    start_msc = int(row["StartMsc"])
                    end_msc = int(row["EndMsc"])
                    min_msc = int(row["MinGrossMsc"])
                    tgt_msc = int(row["TargetHitMsc"])
                    r36_meta[(b, sid)] = {
                        "Status": row["Status"].strip(),
                        "StartMsc": start_msc,
                        "EndMsc": end_msc,
                        "MinGrossMsc": min_msc,
                        "TargetHitMsc": tgt_msc,
                        "StartTime": msc_to_mt5_str(start_msc),
                        "EndTime": msc_to_mt5_str(end_msc),
                        "MinGrossTime": msc_to_mt5_str(min_msc),
                        "TargetHitTime": msc_to_mt5_str(tgt_msc) if tgt_msc > 0 else "",
                        "MinGross": float(row["MinGross"]),
                        "MinGrossLoss": max(0.0, -float(row["MinGross"])),
                    }

    # Attach exact CloseTime & R36 timestamps to canonical observed universe
    cross_year_trades = 0
    for sid, rec in observed.items():
        cb = rec["CanonicalBuild"]
        cm = close_meta[(cb, sid)]
        rec["CloseTime"] = cm["CloseTime"]
        rec["CloseYear"] = int(cm["CloseTime"][:4]) if cm["CloseTime"] else None
        rec["CloseMonth"] = f"{cm['CloseTime'][:4]}-{cm['CloseTime'][5:7]}" if cm["CloseTime"] else None
        rec["Step1FillTime"] = cm["Step1FillTime"]
        assert abs(cm["FinalProfit"] - rec["FinalProfit"]) < 1e-6
        if rec["Complete"] == 1:
            assert rec["CloseTime"] != "", f"Missing CloseTime on completed sid={sid}"
            if rec["CloseYear"] != rec["Year"]:
                cross_year_trades += 1
        if rec["Stop"] == 1:
            rm = r36_meta[(cb, sid)]
            rec["R36_StartMsc"] = rm["StartMsc"]
            rec["R36_EndMsc"] = rm["EndMsc"]
            rec["R36_MinGrossMsc"] = rm["MinGrossMsc"]
            rec["R36_TargetHitMsc"] = rm["TargetHitMsc"]
            rec["R36_StartTime"] = rm["StartTime"]
            rec["R36_EndTime"] = rm["EndTime"]
            rec["R36_MinGrossTime"] = rm["MinGrossTime"]
            rec["R36_TargetHitTime"] = rm["TargetHitTime"]
            assert rm["Status"] == rec["R36_Status"]
        else:
            rec["R36_StartMsc"] = None
            rec["R36_EndMsc"] = None
            rec["R36_MinGrossMsc"] = None
            rec["R36_TargetHitMsc"] = None
            rec["R36_StartTime"] = ""
            rec["R36_EndTime"] = ""
            rec["R36_MinGrossTime"] = ""
            rec["R36_TargetHitTime"] = ""

    # ------------------------------------------------------------------
    # 2. Strict Fail-Closed M5_AgainstEMA200_ATR audit from raw R34B + SignalGate
    # ------------------------------------------------------------------
    sg_r0_p = find_one("S7_R0_CONTROL", "Phase5_SignalGate_*.csv")
    r34b_r0_p = find_one("S7_R0_CONTROL", "FAM_R34B_*.csv")

    with sg_r0_p.open("r", encoding="utf-8-sig") as f:
        sg_r0 = {int(r["SignalID"]): r for r in csv.DictReader(f)}

    m5_raw = {}
    cur = 0
    with r34b_r0_p.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["Event"] != "SIGNAL_OBS":
                continue
            sid = (cur // 6) + 1
            cur += 1
            if row["TF"] == "PERIOD_M5":
                m5_raw[sid] = row
    assert len(m5_raw) == 7637

    m5_valid_cnt = 0
    m5_parity_max_err = 0.0
    for sid in range(1, 7638):
        f = features[sid]
        mr = m5_raw[sid]
        sgr = sg_r0[sid]
        time_ok = mr["TimeOK"].strip().lower() == "true"
        core_ok = mr["CoreReadOK"].strip().lower() == "true"
        closed_bar = int(mr["ClosedBar"])
        asof_ep = int(datetime.strptime(sgr["FeatureAsOfTime"].strip(), "%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
        no_la = (closed_bar > 0) and (closed_bar + 300 - 1 <= asof_ep)
        e200 = float(mr["EMA200"]) if mr["EMA200"] else None
        atr = float(mr["ATR"]) if mr["ATR"] else None
        ref_px = float(sgr["S4_PreEntry_RefPrice"]) if sgr["S4_PreEntry_RefPrice"] else None
        s11_m5_ok = (
            time_ok and core_ok and no_la
            and e200 is not None and math.isfinite(e200) and e200 > 0.0
            and atr is not None and math.isfinite(atr) and atr > 0.0
            and ref_px is not None and math.isfinite(ref_px) and ref_px > 0.0
        )
        if s11_m5_ok:
            m5_valid_cnt += 1
            sign = 1.0 if f["Direction"] == "BUY" else -1.0
            val = ((e200 - ref_px) * sign) / atr
            f["S11_M5_E200_Valid"] = True
            f["S11_M5_EMA200"] = e200
            f["S11_M5_ATR"] = atr
            f["S11_M5_AgEMA200_ATR"] = val
            if f["M5_AgainstEMA200_ATR"] is not None:
                m5_parity_max_err = max(m5_parity_max_err, abs(val - f["M5_AgainstEMA200_ATR"]))
        else:
            f["S11_M5_E200_Valid"] = False
            f["S11_M5_EMA200"] = None
            f["S11_M5_ATR"] = None
            f["S11_M5_AgEMA200_ATR"] = None
        # Also store exact Stage 7 reason strings from raw SignalGate
        f["S7_EMAs_Reason"] = sgr["S7_EMAs_Reason"]
        f["S7_H4_Reason"] = sgr["S7_H4_Reason"]
        f["S7_Gann_HTF4_Reason"] = sgr["S7_Gann_HTF4_Reason"]
        f["R0_ExecutionStatus"] = sgr["ExecutionStatus"]

    assert m5_valid_cnt == 7637 and m5_parity_max_err < 1e-12, f"M5 audit failed: {m5_valid_cnt}, {m5_parity_max_err}"

    # ------------------------------------------------------------------
    # 3. Export Warmup / Invalid / Fail-Closed Policy Audit CSV (Item #6)
    # ------------------------------------------------------------------
    policy_rows = []
    feature_specs = [
        ("RSI_M5_Slope5", "PERIOD_M5", "shift=1 vs shift=6, RSI(14)", "Bars(M5) > 6+14", "R0,HB5,SOFT,B2,C2,B9,D6,D8",
         lambda f: f["RSI_M5_Valid"], lambda f: "VALID" if f["RSI_M5_Valid"] else "INVALID_RSI"),
        ("S4_M15_ADX_AgainstOnly", "PERIOD_M15", "shift=1, ADX(14)", "Bars(M15) > 1+14", "HB5,SOFT,B2,C2,B9,D6,D8",
         lambda f: f["S4_M15_Valid"], lambda f: "VALID" if f["S4_M15_Valid"] else "INVALID_M15"),
        ("S4_M30_ADXSlope5", "PERIOD_M30", "shift=1 minus shift=6, ADX(14)", "Bars(M30) > 6+14", "HB5,SOFT,B2,C2,B9,D6,D8",
         lambda f: f["S4_M30_Valid"], lambda f: "VALID" if f["S4_M30_Valid"] else "INVALID_M30"),
        ("S4_PreEntry_D_bps", "PERIOD_M1+Tick", "Pre-OrderSend RawD/RefPrice*1e4", "RawD>0 & RefPrice>0", "HB5,SOFT,B2,C2,B9,D6,D8",
         lambda f: f["S4_DBps_Valid"], lambda f: "VALID" if f["S4_DBps_Valid"] else "INVALID_DBPS"),
        ("S7_EMAs_Ag24", "M1,M5,M15,M30,H1,H4", "shift=1, EMA(20/50/100/200) x 6TF vs RefPrice", "Bars(TF) > 1+200 on all 6 TFs (bottleneck: H4 EMA200)", "B2,C2,B9,D6,D8",
         lambda f: f["S7_EMAs_Valid"], lambda f: f["S7_EMAs_Reason"]),
        ("S7_HTF_PriceAgEMA200", "M15,M30,H1,H4", "shift=1, EMA(200) x 4 HTF vs RefPrice", "Bars(TF) > 1+200 on M15..H4", "B9,D6,D8",
         lambda f: f["S7_HTF_E200_Valid"], lambda f: f["S7_EMAs_Reason"]),
        ("S7_H4_ADX_AgainstOnly", "PERIOD_H4", "shift=1, ADX(14)", "Bars(H4) > 1+14", "B9",
         lambda f: f["S7_H4_Valid"], lambda f: f["S7_H4_Reason"]),
        ("S7_Gann_HTF4_Aligned", "M15,M30,H1,H4", "Causal M1-rebuilt or closed-bar Gann Fan (lookback=100)", "Bars(TF) >= 40 + causal M1 rebuild OK", "B2,C2,B9,D6,D8",
         lambda f: f["S7_Gann_HTF4_Valid"], lambda f: f["S7_Gann_HTF4_Reason"]),
        ("S11_M5_AgEMA200_ATR", "PERIOD_M5", "shift=1, ((EMA200 - RefPrice)*DirSign) / ATR(inp_atr_period=4)", "Bars(M5) > 1+200 & Bars(M5) > 1+inp_atr_period & ATR>0 & EMA200>0", "D8",
         lambda f: f["S11_M5_E200_Valid"], lambda f: "VALID" if f["S11_M5_E200_Valid"] else "INVALID_M5_E200"),
    ]
    for fname, tf_scope, formula, warmup_req, used_by, vfn, rfn in feature_specs:
        inv_sids = [sid for sid in range(1, 7638) if not vfn(features[sid])]
        reason_cnt = Counter(rfn(features[sid]) for sid in inv_sids)
        policy_rows.append({
            "Feature": fname,
            "TimeframeScope": tf_scope,
            "ExactPreEntryFormula": formula,
            "WarmupAndValidityCondition": warmup_req,
            "RequiredByStage11Builds": used_by,
            "FailClosedPolicy_InvalidReject": "REJECT_INVALID (allow=false, NO numeric fallback to 0)",
            "ValidCount_of_7637": 7637 - len(inv_sids),
            "InvalidCount_of_7637": len(inv_sids),
            "InvalidSignalID_RangeOrList": (f"{inv_sids[0]}..{inv_sids[-1]}" if len(inv_sids) > 10 else ",".join(map(str, inv_sids))),
            "InvalidReasonsBreakdown": "; ".join(f"{k}:{v}" for k, v in sorted(reason_cnt.items())),
        })
    write_csv(OUT_DIR / "01_stage10_1_warmup_invalid_policy_audit.csv", policy_rows)

    # ------------------------------------------------------------------
    # 4. Export D6 vs D8 Exact Full Decomposition (Item #5)
    # ------------------------------------------------------------------
    def valid_s7(f: dict) -> bool:
        return bool(f["RSI_M5_Valid"] and f["S4_M15_Valid"] and f["S4_M30_Valid"] and f["S4_DBps_Valid"]
                    and f["S7_EMAs_Valid"] and f["S7_HTF_E200_Valid"] and f["S7_Gann_HTF4_Valid"])

    def hb_core(f: dict) -> bool:
        m15, m30, wm15 = f["S4_M15_ADX_AgainstOnly"], f["S4_M30_ADXSlope5"], f["S4_M15_DIAligned"] >= 0.0
        return bool((m15 <= 38.0 and m30 <= 0.50) or wm15 or (m15 <= 20.0 and m30 <= 1.20))

    def mild30_ema20(f: dict) -> bool:
        return bool(f["S4_M15_ADX_AgainstOnly"] <= 30.0 and f["S4_M30_ADXSlope5"] <= 1.20 and f["S7_EMAs_Ag24"] <= 20)

    def fullstack(f: dict) -> bool:
        return bool(f["S7_EMAs_Ag24"] >= 22 and f["S7_HTF_PriceAgEMA200"] == 4 and f["S7_Gann_HTF4_Aligned"] == 0)

    def pass_d6(f: dict) -> bool:
        if not (valid_s7(f) and f["S4_PreEntry_D_bps"] <= 26.0):
            return False
        rsi = f["RSI_M5_Slope5"]
        if rsi <= -1.3185:
            return (hb_core(f) or mild30_ema20(f)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and fullstack(f))
        if -1.3185 < rsi <= -0.80:
            return hb_core(f) and (not fullstack(f))
        return False

    def pass_d8(f: dict) -> bool:
        if not (valid_s7(f) and f["S11_M5_E200_Valid"] and f["S4_PreEntry_D_bps"] <= 26.0):
            return False
        rsi = f["RSI_M5_Slope5"]
        if rsi <= -1.3185:
            return (hb_core(f) or mild30_ema20(f)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and fullstack(f))
        if -1.3185 < rsi <= -0.80:
            return hb_core(f) and not (
                f["S7_EMAs_Ag24"] >= 22 and (f["S7_Gann_HTF4_Aligned"] == 0 or f["S11_M5_AgEMA200_ATR"] > 5.0)
            )
        return False

    # Pure intermediate rule D6_Plus_Only_M5E200 (keeps E200==4 intact, adds ONLY M5_AgEMA200_ATR>5.0)
    def pass_d6_only_m5(f: dict) -> bool:
        if not (valid_s7(f) and f["S11_M5_E200_Valid"] and f["S4_PreEntry_D_bps"] <= 26.0):
            return False
        rsi = f["RSI_M5_Slope5"]
        if rsi <= -1.3185:
            return (hb_core(f) or mild30_ema20(f)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and fullstack(f))
        if -1.3185 < rsi <= -0.80:
            return hb_core(f) and (not fullstack(f)) and not (f["S7_EMAs_Ag24"] >= 22 and f["S11_M5_AgEMA200_ATR"] > 5.0)
        return False

    # Pure intermediate rule D6_Drop_E200_Only (drops E200==4 on RelaxBand, does NOT add M5_AgEMA200_ATR>5.0)
    def pass_d6_drop_e200(f: dict) -> bool:
        if not (valid_s7(f) and f["S4_PreEntry_D_bps"] <= 26.0):
            return False
        rsi = f["RSI_M5_Slope5"]
        if rsi <= -1.3185:
            return (hb_core(f) or mild30_ema20(f)) and not (f["S4_M15_ADX_AgainstOnly"] > 30.0 and fullstack(f))
        if -1.3185 < rsi <= -0.80:
            return hb_core(f) and not (f["S7_EMAs_Ag24"] >= 22 and f["S7_Gann_HTF4_Aligned"] == 0)
        return False

    d6_only = [sid for sid in range(1, 7638) if pass_d6(features[sid]) and not pass_d8(features[sid])]
    d8_only = [sid for sid in range(1, 7638) if pass_d8(features[sid]) and not pass_d6(features[sid])]
    assert len(d8_only) == 0, "D8 must be a strict subset of D6"

    s_drop_only, s_m5_only, s_both = [], [], []
    for sid in d6_only:
        f = features[sid]
        c_drop = (f["S7_EMAs_Ag24"] >= 22 and f["S7_Gann_HTF4_Aligned"] == 0 and f["S7_HTF_PriceAgEMA200"] < 4)
        c_m5 = (f["S7_EMAs_Ag24"] >= 22 and f["S11_M5_AgEMA200_ATR"] > 5.0)
        if c_drop and c_m5:
            s_both.append(sid)
        elif c_drop:
            s_drop_only.append(sid)
        elif c_m5:
            s_m5_only.append(sid)
        else:
            raise AssertionError(f"Unclassified D6\\D8 sid={sid}")

    def summarize_slice(name: str, desc: str, sids: List[int]) -> dict:
        comp = [observed[s] for s in sids if s in observed and observed[s]["Complete"] == 1]
        unobs = [s for s in sids if s not in observed]
        wins = sum(r["Win"] for r in comp)
        stops = sum(r["Stop"] for r in comp)
        net = sum(r["FinalProfit"] for r in comp)
        r900 = sum(r["R36_GE900"] for r in comp if r["Stop"] == 1)
        r10k = sum(r["R36_GE10000"] for r in comp if r["Stop"] == 1)
        stop_sids = [r["SignalID"] for r in comp if r["Stop"] == 1]
        return {
            "Component": name,
            "ExactBooleanCondition": desc,
            "RawSignals": len(sids),
            "ObsCompleted": len(comp),
            "Unobserved": len(unobs),
            "Wins": wins,
            "Stops": stops,
            "Net_USD": net,
            "R36_GE900": r900,
            "R36_GE10000": r10k,
            "StopSignalIDs": ",".join(map(str, stop_sids)),
        }

    d6_d8_rows = [
        summarize_slice(
            "TOTAL_D6_MINUS_D8",
            "RelaxBand & HB_core & D<=26 & !FullStack & [ (EMA24>=22 & Gann4==0 & E200<4) OR (EMA24>=22 & M5_AgEMA200_ATR>5.0) ]",
            d6_only,
        ),
        summarize_slice(
            "DIFF_1_ONLY_DROP_HTF_E200_EQ4",
            "RelaxBand & HB_core & D<=26 & EMA24>=22 & Gann4==0 & HTF_E200<4 & M5_AgEMA200_ATR<=5.0 (purely dropping E200==4)",
            s_drop_only,
        ),
        summarize_slice(
            "DIFF_2_ONLY_M5_AG_EMA200_GT5",
            "RelaxBand & HB_core & D<=26 & EMA24>=22 & Gann4>=1 & M5_AgEMA200_ATR>5.0 (purely M5_AgEMA200_ATR>5.0)",
            s_m5_only,
        ),
        summarize_slice(
            "DIFF_3_OVERLAP_BOTH",
            "RelaxBand & HB_core & D<=26 & EMA24>=22 & Gann4==0 & HTF_E200<4 & M5_AgEMA200_ATR>5.0 (both conditions fire)",
            s_both,
        ),
        summarize_slice(
            "CONTROL_D6_FULL",
            "D6 full rule (including Freed Slots)",
            [s for s in range(1, 7638) if pass_d6(features[s])],
        ),
        summarize_slice(
            "HYPOTHETICAL_D6_DROP_E200_ONLY",
            "D6 minus DIFF_1 & DIFF_3 (NO M5 feature at all)",
            [s for s in range(1, 7638) if pass_d6_drop_e200(features[s])],
        ),
        summarize_slice(
            "HYPOTHETICAL_D6_PURE_M5_ABLATION",
            "D6 minus DIFF_2 & DIFF_3 (TRUE single-feature M5_AgEMA200_ATR<=5.0 ablation; NOT deployed as D8)",
            [s for s in range(1, 7638) if pass_d6_only_m5(features[s])],
        ),
        summarize_slice(
            "CONTROL_D8_FULL",
            "D8 full rule (Stage 10 frozen definition + strict Fail-Closed S11_M5_E200_Valid)",
            [s for s in range(1, 7638) if pass_d8(features[s])],
        ),
    ]
    write_csv(OUT_DIR / "01_stage10_1_d6_vs_d8_full_decomposition.csv", d6_d8_rows)

    # ------------------------------------------------------------------
    # 5. Export R36 Temporal Availability Audit across ALL 37 unique stops (Item #4)
    # ------------------------------------------------------------------
    r36_rows = []
    for sid, rec in sorted(observed.items()):
        if rec["Stop"] != 1:
            continue
        sig_y = rec["Year"]
        cls_y = rec["CloseYear"]
        end_y = int(rec["R36_EndTime"][:4])
        min_y = int(rec["R36_MinGrossTime"][:4])
        # First outer WF test year Y (2018..2026) where R36 path was ALREADY RESOLVED strictly before Y.01.01 00:00:00
        if rec["R36_Status"] == "MODEL_TARGET_HIT":
            first_leakfree_y = max(2018, end_y + 1)
            available_in_any_wf_train = first_leakfree_y <= 2026
        else:
            # EOT_CENSORED: path never hit model target before 2026-08-20 -> NEVER resolved prior to any 2018..2026 boundary!
            first_leakfree_y = None
            available_in_any_wf_train = False
        leaked_in_stage10_wf = (
            (rec["R36_Status"] == "EOT_CENSORED" and sig_y <= 2025)
            or (rec["R36_Status"] == "MODEL_TARGET_HIT" and end_y > sig_y and sig_y <= 2025)
        )
        r36_rows.append({
            "SignalID": sid,
            "CanonicalBuild": rec["CanonicalBuild"],
            "Cohort": rec["Cohort"],
            "SignalTime": rec["SignalTime"],
            "CloseTime": rec["CloseTime"],
            "FinalProfit": rec["FinalProfit"],
            "R36_Status": rec["R36_Status"],
            "R36_MinGross": rec["R36_MinGross"],
            "R36_MinGrossLoss": rec["R36_MinGrossLoss"],
            "R36_GE900": rec["R36_GE900"],
            "R36_GE10000": rec["R36_GE10000"],
            "R36_MinGrossTime": rec["R36_MinGrossTime"],
            "R36_EndTime": rec["R36_EndTime"],
            "SignalYear": sig_y,
            "CloseYear": cls_y,
            "R36_EndYear": end_y,
            "LeakedInStage10_WF": int(leaked_in_stage10_wf),
            "FirstLeakFree_WF_TestYear": first_leakfree_y if available_in_any_wf_train else "NEVER_BEFORE_2026_EOT",
        })
    write_csv(OUT_DIR / "01_stage10_1_r36_temporal_availability_audit.csv", r36_rows)

    # Save enriched audited cache for Stage 10.1 Scripts 02 & 03 and Stage 11 validator
    out_obj = {
        "features": {str(k): v for k, v in features.items()},
        "observed": {str(k): v for k, v in observed.items()},
        "build_exec_sids": build_exec_sids,
        "rollover_sids": sorted(rollover_sids),
    }
    with gzip.open(OUT_CACHE, "wt", encoding="utf-8") as gz:
        json.dump(out_obj, gz)

    integrity = {
        "RawSignalsTotal": 7637,
        "ObservedUniqueTotal": len(observed),
        "ObservedCompletedTotal": sum(1 for r in observed.values() if r["Complete"] == 1),
        "ObservedEOTOpenTotal": sum(1 for r in observed.values() if r["Complete"] == 0),
        "UniqueStopsTotal": len(r36_rows),
        "CrossYearCompletedTrades": cross_year_trades,
        "StopsWithStage10_WF_R36Leakage": sum(r["LeakedInStage10_WF"] for r in r36_rows),
        "M5_AgEMA200_ATR_ValidCount": m5_valid_cnt,
        "M5_AgEMA200_ATR_MaxParityErr": m5_parity_max_err,
        "D6_Minus_D8_RawCount": len(d6_only),
        "D6_Minus_D8_OnlyDropE200": len(s_drop_only),
        "D6_Minus_D8_OnlyM5Gt5": len(s_m5_only),
        "D6_Minus_D8_OverlapBoth": len(s_both),
        "RolloverSignalsUnion": len(rollover_sids),
    }
    (OUT_DIR / "01_stage10_1_dataset_integrity.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print("[S10.1-01] DONE:", json.dumps(integrity, indent=2))


if __name__ == "__main__":
    main()
