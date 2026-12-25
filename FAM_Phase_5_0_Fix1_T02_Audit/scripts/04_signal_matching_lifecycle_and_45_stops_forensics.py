#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T02 Comprehensive Independent Audit — Script 04:
1. Matches T00 and T02 strictly by (SignalTime, Direction, PivotKeys & P1/P2/P3 pivot times/prices),
   never by SetupID alone. Verifies raw signal & pivot identity across all 7,637 raw signals.
2. Classifies all 7,637 raw signals into exact causal categories:
   - BOTH_OPENED (identical vs path-divergent outcomes)
   - T00_ONLY_FILTER_REJECTED (removed healthy wins vs removed stops)
   - T00_ONLY_CONCURRENCY_SHIFT (displaced by newly freed earlier T02 setups)
   - T02_NEW_CONCURRENCY_FREED (brand-new trades opened in T02 due to freed same-direction capacity)
   - BOTH_CONCURRENCY_BLOCKED / EXECUTION_FAILED
   Produces an exact penny-accurate PnL & Stop waterfall bridge from T00 (-$10,669.22, 125 stops)
   to T02 (+$837.96, 45 stops) for Full, Pre-2026.02.02, and Post-2026.02.02 windows!
3. Deep forensic audit of ALL 45 remaining T02 stops + all 45 StopScreenshots PNGs
   (image integrity, dimensions, T00 timestamp/pivot counterpart matching, pixel/SHA-256 comparison,
   feature anatomy, Gann alignment, distance from threshold, and frozen-filter catch matrix).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path("/home/user/FAM")
PKG = ROOT / "FAM_Phase_5_0_Fix1_T02_Audit"
RES = PKG / "results"
T00_DIR = Path("/tmp/fam_t02_audit/t00_extracted/Files")
T02_DIR = Path("/tmp/fam_t02_audit/t02_extracted/Files")


def load_enriched_gate(base_dir: Path, p5_name: str, r33_name: str, r35d_name: str) -> pd.DataFrame:
    p5 = pd.read_csv(base_dir / p5_name, low_memory=False)
    r33 = pd.read_csv(base_dir / r33_name, low_memory=False)
    lbl = pd.read_csv(base_dir / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    feat = pd.read_csv(
        base_dir / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv",
        usecols=[
            "SetupID", "Step1FillTime", "FillPrice", "PlannedEntry", "Balance", "Equity",
            "P1Time", "P2Time", "P3Time", "P1Price", "P2Price", "P3Price", "ATRDistance", "TP1",
        ],
        low_memory=False,
    )
    r35d = pd.read_csv(base_dir / r35d_name, usecols=["SetupID", "MinAccountMarginLevelPct", "UnderwaterObservedMsc"], low_memory=False)

    # Merge R33 pivot info (same 7,637 row order)
    assert len(p5) == len(r33) == 7637
    p5["R33_Time"] = r33["SignalTime"] if "SignalTime" in r33.columns else r33.iloc[:, 0]
    for c in ["P1Time", "P2Time", "P3Time", "P1Price", "P2Price", "P3Price"]:
        if c in r33.columns:
            p5[f"R33_{c}"] = r33[c]

    setups = feat.merge(lbl, on="SetupID", suffixes=("", "_lbl")).merge(r35d, on="SetupID", how="left")
    # Merge Setup outcome onto OPENED rows (SetupID > 0)
    m = p5.merge(setups, on="SetupID", how="left", suffixes=("", "_rx"))
    return m


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_png_name(fn: str) -> dict:
    # Inspect naming pattern dynamically
    m = re.search(r"S(?:etup)?[_]?(\d+)", fn, re.IGNORECASE)
    sid = int(m.group(1)) if m else -1
    return {"filename": fn, "parsed_setup_id": sid}


def main() -> None:
    print("[04] Loading enriched T00 & T02 SignalGate + RX + R33 tables...")
    g0 = load_enriched_gate(
        T00_DIR,
        "Phase5_SignalGate_T00_Baseline_XAUUSD_OFF_M1RB_1388707200_7728.csv",
        "FAM_R33_XAUUSD_M0_1388707200_7523.csv",
        "FAM_R35D_XAUUSD_M0_1388707200_6637.csv",
    )
    g2 = load_enriched_gate(
        T02_DIR,
        "Phase5_SignalGate_T02_RSI_50_XAUUSD_RSI_M5_M1RB_1388707200_7642.csv",
        "FAM_R33_XAUUSD_M0_1388707200_7453.csv",
        "FAM_R35D_XAUUSD_M0_1388707200_6621.csv",
    )

    # 1. Verify raw signal & pivot identity across ALL 7,637 signals!
    raw_sig_time_exact = bool((g0["SignalTime"] == g2["SignalTime"]).all())
    raw_dir_exact = bool((g0["Direction"] == g2["Direction"]).all())
    raw_pivotkeys_exact = bool((g0["PivotKeys"].astype(str) == g2["PivotKeys"].astype(str)).all())

    # Also verify GannSignal & DivergenceCandidates row counts match
    gs0_lines = sum(1 for _ in (T00_DIR / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_170760500_GannSignal.csv").open("rb"))
    gs2_lines = sum(1 for _ in (T02_DIR / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_181874281_GannSignal.csv").open("rb"))
    dc0_lines = sum(1 for _ in (T00_DIR / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_170760500_DivergenceCandidates.csv").open("rb"))
    dc2_lines = sum(1 for _ in (T02_DIR / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_181874281_DivergenceCandidates.csv").open("rb"))

    # Also check composite key uniqueness (SignalTime, Direction, PivotKeys)
    key0 = g0["SignalTime"].astype(str) + "|" + g0["Direction"].astype(str) + "|" + g0["PivotKeys"].astype(str)
    key2 = g2["SignalTime"].astype(str) + "|" + g2["Direction"].astype(str) + "|" + g2["PivotKeys"].astype(str)
    assert key0.nunique() == 7637 and (key0 == key2).all()

    # Check BOTH_OPENED pivot time/price exactness (P1..P3 from RX_Features)
    both_open_mask = (g0["ExecutionStatus"] == "OPENED") & (g2["ExecutionStatus"] == "OPENED")
    pivot_exact_on_both = {}
    for pc in ["P1Time", "P2Time", "P3Time", "P1Price", "P2Price", "P3Price"]:
        a = g0.loc[both_open_mask, pc]
        b = g2.loc[both_open_mask, pc]
        if pc.endswith("Time"):
            pivot_exact_on_both[pc] = int((a.astype(str) != b.astype(str)).sum())
        else:
            pivot_exact_on_both[pc] = int((np.abs(a.astype(float) - b.astype(float)) > 1e-6).sum())

    # 2. Build master 7,637 matched signal table!
    m = pd.DataFrame({
        "SignalID": g0["SignalID"],
        "SignalTime": g0["SignalTime"],
        "OpenDT": pd.to_datetime(g0["SignalTime"], format="%Y.%m.%d %H:%M:%S"),
        "Direction": g0["Direction"],
        "PivotKeys": g0["PivotKeys"],
        # T00 state
        "T00_Concurrency": g0["ConcurrencyStatus"],
        "T00_Gate": g0["GateDecision"],
        "T00_Exec": g0["ExecutionStatus"],
        "T00_SetupID": g0["SetupID"],
        "T00_FillTime": g0["Step1FillTime"],
        "T00_FillPrice": g0["FillPrice"],
        "T00_MaxStep": g0["MaxStep"],
        "T00_FinalEvent": g0["FinalEvent"],
        "T00_CloseTime": g0["CloseTime"],
        "T00_FinalProfit": g0["FinalProfit"].fillna(0.0),
        "T00_MaxDDMoney": g0["MaxDDMoney"],
        # T02 state
        "T02_Concurrency": g2["ConcurrencyStatus"],
        "T02_Gate": g2["GateDecision"],
        "T02_RejectReason": g2["RejectReason"],
        "T02_Exec": g2["ExecutionStatus"],
        "T02_SetupID": g2["SetupID"],
        "T02_FillTime": g2["Step1FillTime"],
        "T02_FillPrice": g2["FillPrice"],
        "T02_MaxStep": g2["MaxStep"],
        "T02_FinalEvent": g2["FinalEvent"],
        "T02_CloseTime": g2["CloseTime"],
        "T02_FinalProfit": g2["FinalProfit"].fillna(0.0),
        "T02_MaxDDMoney": g2["MaxDDMoney"],
        # Features (prefer T02 when evaluated, fallback to T00 when evaluated!)
        "RSI_M5_Shift1": g2["RSI_M5_Shift1"].combine_first(g0["RSI_M5_Shift1"]),
        "RSI_M5_Shift6": g2["RSI_M5_Shift6"].combine_first(g0["RSI_M5_Shift6"]),
        "RSI_M5_Slope5": g2["RSI_M5_Slope5"].combine_first(g0["RSI_M5_Slope5"]),
        "T02_RiskScore": g2["RiskScore"],
        "GannDirection": g2["GannDirection"].combine_first(g0["GannDirection"]),
        "GannAligned": g2["GannAligned"].combine_first(g0["GannAligned"]),
        "ATR_M1": g2["ATR_M1"].combine_first(g0["ATR_M1"]),
        "ReferencePrice": g2["ReferencePrice"].combine_first(g0["ReferencePrice"]),
        "T02_MinMarginPct": g2["MinAccountMarginLevelPct"],
        "T00_MinMarginPct": g0["MinAccountMarginLevelPct"],
    })
    m["Year"] = m["OpenDT"].dt.year
    m["IsPostCutoff"] = m["OpenDT"] > pd.Timestamp("2026-02-02 23:59:59")
    # Compute signed B1 score for ALL rows that had RSI evaluated in either run
    m["Signed_B1_Score"] = np.where(m["Direction"] == "BUY", m["RSI_M5_Slope5"], -m["RSI_M5_Slope5"])

    # Assign exact causal category!
    def classify(r) -> str:
        e0, e2 = r["T00_Exec"], r["T02_Exec"]
        if e0 == "OPENED" and e2 == "OPENED":
            same_ev = (r["T00_FinalEvent"] == r["T02_FinalEvent"])
            same_step = (r["T00_MaxStep"] == r["T02_MaxStep"])
            same_pnl = abs(float(r["T00_FinalProfit"]) - float(r["T02_FinalProfit"])) <= 0.015
            if same_ev and same_step and same_pnl:
                return "BOTH_OPENED_IDENTICAL"
            return "BOTH_OPENED_PATH_DIVERGENT"
        if e0 == "OPENED" and e2 != "OPENED":
            if r["T02_Gate"] == "REJECT_FILTER":
                return "T00_ONLY_FILTER_REJECTED"
            if r["T02_Concurrency"] != "AVAILABLE":
                return "T00_ONLY_CONCURRENCY_SHIFT"
            return f"T00_ONLY_OTHER_{r['T02_Exec']}"
        if e0 != "OPENED" and e2 == "OPENED":
            if r["T00_Concurrency"] != "AVAILABLE":
                return "T02_NEW_CONCURRENCY_FREED"
            return f"T02_NEW_OTHER_{r['T00_Exec']}"
        # Neither opened
        if e0 == "EXECUTION_FAILED" or e2 == "EXECUTION_FAILED":
            return "NEITHER_OPENED_EXEC_FAILED"
        if r["T02_Gate"] == "REJECT_FILTER":
            return "NEITHER_OPENED_T00_CONCUR_T02_REJECTED"
        return "NEITHER_OPENED_BOTH_CONCURRENCY"

    m["CausalCategory"] = m.apply(classify, axis=1)
    m["PnL_Delta_T02_minus_T00"] = m["T02_FinalProfit"] - m["T00_FinalProfit"]

    # Save full 7,637 matched signal table!
    m.to_csv(RES / "04_signal_matched_master_7637.csv", index=False)

    # Summarize causal breakdown & EXACT PnL/Stop waterfall for Full, Pre, Post!
    def summarize_waterfall(sub: pd.DataFrame) -> dict:
        cat_counts = sub["CausalCategory"].value_counts().to_dict()

        def stats_for(mask, col_ev, col_pnl):
            s = sub[mask]
            comp = s[s[col_ev] != "EOT_OPEN"]
            tp = comp[comp[col_ev] == "TP"]
            st = comp[comp[col_ev] == "STOP"]
            eot = s[s[col_ev] == "EOT_OPEN"]
            return {
                "count": int(len(s)),
                "completed": int(len(comp)),
                "tp_count": int(len(tp)),
                "tp_pnl": round(float(tp[col_pnl].sum()), 2),
                "stop_count": int(len(st)),
                "stop_pnl": round(float(st[col_pnl].sum()), 2),
                "eot_count": int(len(eot)),
                "net_completed_pnl": round(float(comp[col_pnl].sum()), 2),
                "stop_rate_pct": round(len(st) / len(comp) * 100.0, 4) if len(comp) else 0.0,
            }

        t00_open = sub["T00_Exec"] == "OPENED"
        t02_open = sub["T02_Exec"] == "OPENED"

        both_id = sub["CausalCategory"] == "BOTH_OPENED_IDENTICAL"
        both_div = sub["CausalCategory"] == "BOTH_OPENED_PATH_DIVERGENT"
        rem_filt = sub["CausalCategory"] == "T00_ONLY_FILTER_REJECTED"
        rem_conc = sub["CausalCategory"] == "T00_ONLY_CONCURRENCY_SHIFT"
        new_freed = sub["CausalCategory"] == "T02_NEW_CONCURRENCY_FREED"

        s_t00 = stats_for(t00_open, "T00_FinalEvent", "T00_FinalProfit")
        s_t02 = stats_for(t02_open, "T02_FinalEvent", "T02_FinalProfit")
        s_both_id = stats_for(both_id, "T02_FinalEvent", "T02_FinalProfit")
        s_both_div_t00 = stats_for(both_div, "T00_FinalEvent", "T00_FinalProfit")
        s_both_div_t02 = stats_for(both_div, "T02_FinalEvent", "T02_FinalProfit")
        s_rem_filt = stats_for(rem_filt, "T00_FinalEvent", "T00_FinalProfit")
        s_rem_conc = stats_for(rem_conc, "T00_FinalEvent", "T00_FinalProfit")
        s_new_freed = stats_for(new_freed, "T02_FinalEvent", "T02_FinalProfit")

        # Exact PnL Waterfall from T00 Completed NetPnL to T02 Completed NetPnL:
        # T02 = T00 - (Removed_Filter_TP_PnL) - (Removed_Filter_Stop_PnL) - (Removed_ConcurShift_PnL) + (New_Freed_PnL) + (PathDiv_Delta)
        wf_removed_filter_stops_saved = -s_rem_filt["stop_pnl"]
        wf_removed_filter_wins_lost = -s_rem_filt["tp_pnl"]
        wf_removed_concur_shift_net = -s_rem_conc["net_completed_pnl"]
        wf_new_freed_wins_gained = s_new_freed["tp_pnl"]
        wf_new_freed_stops_incurred = s_new_freed["stop_pnl"]
        wf_path_div_delta = round(s_both_div_t02["net_completed_pnl"] - s_both_div_t00["net_completed_pnl"], 2)
        wf_check = round(
            s_t00["net_completed_pnl"]
            + wf_removed_filter_stops_saved
            + wf_removed_filter_wins_lost
            + wf_removed_concur_shift_net
            + wf_new_freed_wins_gained
            + wf_new_freed_stops_incurred
            + wf_path_div_delta,
            2,
        )
        wf_reconcile_err = round(wf_check - s_t02["net_completed_pnl"], 2)

        # Exact Stop Waterfall from T00 Stops to T02 Stops:
        st_check = (
            s_t00["stop_count"]
            - s_rem_filt["stop_count"]
            - s_rem_conc["stop_count"]
            + s_new_freed["stop_count"]
            + (s_both_div_t02["stop_count"] - s_both_div_t00["stop_count"])
        )

        return {
            "category_counts": cat_counts,
            "T00_All_Opened": s_t00,
            "T02_All_Opened": s_t02,
            "BOTH_OPENED_IDENTICAL": s_both_id,
            "BOTH_OPENED_PATH_DIVERGENT_T00": s_both_div_t00,
            "BOTH_OPENED_PATH_DIVERGENT_T02": s_both_div_t02,
            "T00_ONLY_FILTER_REJECTED": s_rem_filt,
            "T00_ONLY_CONCURRENCY_SHIFT": s_rem_conc,
            "T02_NEW_CONCURRENCY_FREED": s_new_freed,
            "PnL_Waterfall_USD": {
                "T00_Completed_NetPnL": s_t00["net_completed_pnl"],
                "Plus_Filter_Removed_Stops_Saved": round(wf_removed_filter_stops_saved, 2),
                "Minus_Filter_Removed_HealthyWins_Sacrificed": round(wf_removed_filter_wins_lost, 2),
                "Plus_ConcurShift_Removed_T00_Net": round(wf_removed_concur_shift_net, 2),
                "Plus_NewFreed_Wins_Gained": round(wf_new_freed_wins_gained, 2),
                "Minus_NewFreed_Stops_Incurred": round(wf_new_freed_stops_incurred, 2),
                "Plus_PathDivergent_Delta": wf_path_div_delta,
                "Equals_T02_Completed_NetPnL": s_t02["net_completed_pnl"],
                "Reconcile_Error_USD": wf_reconcile_err,
            },
            "Stop_Waterfall": {
                "T00_Stops": s_t00["stop_count"],
                "Minus_Filter_Removed_Stops": -s_rem_filt["stop_count"],
                "Minus_ConcurShift_Removed_Stops": -s_rem_conc["stop_count"],
                "Plus_NewFreed_Stops": s_new_freed["stop_count"],
                "Plus_PathDivergent_Stop_Delta": s_both_div_t02["stop_count"] - s_both_div_t00["stop_count"],
                "Equals_T02_Stops": s_t02["stop_count"],
                "Reconcile_OK": bool(st_check == s_t02["stop_count"]),
            },
        }

    wf_full = summarize_waterfall(m)
    wf_pre = summarize_waterfall(m[~m["IsPostCutoff"]])
    wf_post = summarize_waterfall(m[m["IsPostCutoff"]])

    # Inspect ALL path-divergent rows (if any!)
    path_div_df = m[m["CausalCategory"] == "BOTH_OPENED_PATH_DIVERGENT"].copy()
    path_div_df.to_csv(RES / "04_both_opened_path_divergent.csv", index=False)

    # Save T02_NEW_CONCURRENCY_FREED table
    new_freed_df = m[m["CausalCategory"] == "T02_NEW_CONCURRENCY_FREED"].copy()
    new_freed_df.to_csv(RES / "04_t02_new_concurrency_freed_trades.csv", index=False)

    # 3. DEEP FORENSIC AUDIT OF ALL 45 REMAINING T02 STOPS + ALL 45 PNG SCREENSHOTS!
    t00_png_dir = T00_DIR / "StopScreenshots"
    t02_png_dir = T02_DIR / "StopScreenshots"
    t00_pngs = sorted(t00_png_dir.rglob("*.png"))
    t02_pngs = sorted(t02_png_dir.rglob("*.png"))

    def map_pngs_by_setup(png_list: list[Path]) -> dict[int, Path]:
        mp = {}
        for p in png_list:
            ms = re.findall(r"_S(\d+)_", p.name)
            if ms:
                mp[int(ms[-1])] = p
        return mp

    t00_png_map = map_pngs_by_setup(t00_pngs)
    t02_png_map = map_pngs_by_setup(t02_pngs)
    print(f"  PNGs found: T00={len(t00_pngs)} (mapped={len(t00_png_map)}), T02={len(t02_pngs)} (mapped={len(t02_png_map)})")
    if t02_pngs:
        print(f"  Sample T02 PNG name: {t02_pngs[0].relative_to(t02_png_dir)}")

    stops45 = m[(m["T02_Exec"] == "OPENED") & (m["T02_FinalEvent"] == "STOP")].copy().reset_index(drop=True)
    assert len(stops45) == 45

    r36_t02 = pd.read_csv(T02_DIR / "FAM_R36B_FIX2_XAUUSD_1388707200_7009.csv", low_memory=False)
    stops45 = stops45.merge(
        r36_t02[["SetupID", "TotalVolume", "WeightedEntry", "MinGross", "MaxGross", "BalanceAtCapture", "EquityAtCapture", "MarginAtCapture"]],
        left_on="T02_SetupID",
        right_on="SetupID",
        how="left",
    )

    def read_set_thresh(fn: str) -> float:
        for ln in (ROOT / "FAM_Research_5_0_Fix1/sets" / fn).read_text(encoding="utf-8-sig").splitlines():
            if ln.startswith("inp_p5_threshold="):
                return float(ln.split("=")[1].split("||")[0].strip())
        return float("nan")

    th_t01 = read_set_thresh("T01_RSI_30.set")
    th_t02 = read_set_thresh("T02_RSI_50.set")
    th_t03 = read_set_thresh("T03_RSI_70.set")
    th_t04 = read_set_thresh("T04_RSI_80.set")
    th_t05 = read_set_thresh("T05_RSI_Gann_50.set")
    th_t06 = read_set_thresh("T06_RSI_Gann_70.set")
    th_t07 = read_set_thresh("T07_RSI_Gann_80.set")
    th_t08 = read_set_thresh("T08_RSI_Gann_ATR_70.set")

    png_records = []
    for idx, r in stops45.iterrows():
        s2 = int(r["T02_SetupID"])
        s0 = int(r["T00_SetupID"]) if pd.notna(r["T00_SetupID"]) else 0
        p2 = t02_png_map.get(s2)
        p0 = t00_png_map.get(s0) if s0 > 0 else None

        p2_ok = False
        p2_w = p2_h = p2_bytes = 0
        p2_sha = ""
        p2_name = p2.relative_to(t02_png_dir).as_posix() if p2 else "<MISSING>"
        if p2 and p2.exists():
            p2_bytes = p2.stat().st_size
            p2_sha = sha256_file(p2)
            with Image.open(p2) as im:
                p2_w, p2_h = im.size
                im.verify()
                p2_ok = True

        p0_name = p0.relative_to(t00_png_dir).as_posix() if p0 else ""
        p0_sha = sha256_file(p0) if (p0 and p0.exists()) else ""
        sha_same = bool(p2_sha and p0_sha and p2_sha == p0_sha)
        pix_mae = float("nan")
        if p2 and p0 and p2.exists() and p0.exists():
            a2 = np.asarray(Image.open(p2).convert("RGB"), dtype=np.float32)
            a0 = np.asarray(Image.open(p0).convert("RGB"), dtype=np.float32)
            if a2.shape == a0.shape:
                pix_mae = float(np.mean(np.abs(a2 - a0)))

        dt_open = pd.to_datetime(r["T02_FillTime"], format="%Y.%m.%d %H:%M:%S")
        dt_close = pd.to_datetime(r["T02_CloseTime"], format="%Y.%m.%d %H:%M:%S")
        dur_min = round((dt_close - dt_open).total_seconds() / 60.0, 2)

        origin = (
            "EXISTING_T00_STOP"
            if (r["T00_Exec"] == "OPENED" and r["T00_FinalEvent"] == "STOP")
            else ("NEW_CONCURRENCY_FREED_STOP" if r["CausalCategory"] == "T02_NEW_CONCURRENCY_FREED" else f"OTHER_{r['CausalCategory']}")
        )

        rs = float(r["RSI_M5_Slope5"])
        ga = int(r["GannAligned"])
        atr = float(r["ATR_M1"])
        refp = float(r["ReferencePrice"])
        log_atr_pct = float(np.log(max(1e-6, 100.0 * atr / refp)))
        b3_score = -3.691674 + 0.292184 * rs - 0.516725 * ga
        b4_score = -2.101939 + 0.242476 * rs - 0.500525 * ga + 0.472152 * log_atr_pct

        png_records.append({
            "StopRank": idx + 1,
            "T02_SetupID": s2,
            "T00_SetupID": s0,
            "SignalID": int(r["SignalID"]),
            "SignalTime": r["SignalTime"],
            "FillTime": r["T02_FillTime"],
            "CloseTime": r["T02_CloseTime"],
            "Duration_Min": dur_min,
            "Year": int(r["Year"]),
            "IsPostCutoff": bool(r["IsPostCutoff"]),
            "Direction": r["Direction"],
            "Origin": origin,
            "T00_Status": f"{r['T00_Concurrency']}|{r['T00_Exec']}|{r['T00_FinalEvent']}",
            "MaxStep": int(r["T02_MaxStep"]),
            "FillPrice": round(float(r["T02_FillPrice"]), 3),
            "FinalProfit_USD": round(float(r["T02_FinalProfit"]), 2),
            "MaxDDMoney_USD": round(float(r["T02_MaxDDMoney"]), 2),
            "MinMarginLevelPct_100k": round(float(r["T02_MinMarginPct"]), 2) if pd.notna(r["T02_MinMarginPct"]) else np.nan,
            "RSI_M5_Shift1": round(float(r["RSI_M5_Shift1"]), 4),
            "RSI_M5_Shift6": round(float(r["RSI_M5_Shift6"]), 4),
            "RSI_M5_Slope5": round(rs, 6),
            "T02_RiskScore": round(float(r["T02_RiskScore"]), 6),
            "HeadroomBelow_T02_Thresh": round(th_t02 - float(r["T02_RiskScore"]), 4),
            "GannDirection": str(r["GannDirection"]),
            "GannAligned": ga,
            "ATR_M1": round(atr, 5),
            "B3_Score": round(b3_score, 6),
            "B4_Score": round(b4_score, 6),
            "Blocked_by_T01_RSI30": bool(rs > th_t01),
            "Blocked_by_T05_RSIGann50": bool(b3_score > th_t05),
            "Blocked_by_T06_RSIGann70": bool(b3_score > th_t06),
            "Blocked_by_T08_RSIGannATR70": bool(b4_score > th_t08),
            "T02_PNG_File": p2_name,
            "T02_PNG_Valid": p2_ok,
            "T02_PNG_Dims": f"{p2_w}x{p2_h}",
            "T02_PNG_Bytes": p2_bytes,
            "T02_PNG_SHA256": p2_sha,
            "T00_PNG_File": p0_name,
            "PNG_SHA256_Identical_to_T00": sha_same,
            "PNG_Pixel_MAE_vs_T00": round(pix_mae, 4) if np.isfinite(pix_mae) else np.nan,
        })

    stops45_out = pd.DataFrame(png_records)
    stops45_out.to_csv(RES / "04_45_remaining_stops_and_png_forensics.csv", index=False)

    # Summary JSON
    s45_summary = {
        "raw_signal_stream_identity": {
            "RawSignals_Count_T00_and_T02": 7637,
            "SignalTime_Exact_All_7637": raw_sig_time_exact,
            "Direction_Exact_All_7637": raw_dir_exact,
            "PivotKeys_Exact_All_7637": raw_pivotkeys_exact,
            "GannSignal_Lines_T00_vs_T02": [gs0_lines, gs2_lines],
            "DivergenceCandidates_Lines_T00_vs_T02": [dc0_lines, dc2_lines],
            "BOTH_OPENED_Count": int(both_open_mask.sum()),
            "BOTH_OPENED_P1_P2_P3_Mismatches": pivot_exact_on_both,
        },
        "Waterfall_Full": wf_full,
        "Waterfall_Pre_2026_02_02": wf_pre,
        "Waterfall_Post_2026_02_02": wf_post,
        "Remaining_45_Stops_Summary": {
            "Total_T02_Stops": 45,
            "PNG_Files_Present_and_Valid": int(stops45_out["T02_PNG_Valid"].sum()),
            "PNG_Dimensions_Unique": stops45_out["T02_PNG_Dims"].unique().tolist(),
            "Origin_Counts": stops45_out["Origin"].value_counts().to_dict(),
            "Direction_Counts": stops45_out["Direction"].value_counts().to_dict(),
            "Pre_vs_Post_0202_Counts": {"Pre_2026_02_02": int((~stops45_out["IsPostCutoff"]).sum()), "Post_2026_02_02": int(stops45_out["IsPostCutoff"].sum())},
            "MaxStep_Counts": stops45_out["MaxStep"].value_counts().sort_index().to_dict(),
            "Year_Counts": stops45_out["Year"].value_counts().sort_index().to_dict(),
            "GannAligned_Counts": stops45_out["GannAligned"].value_counts().sort_index().to_dict(),
            "Gann_Counter_Pct": round(float((stops45_out["GannAligned"] == 0).mean() * 100.0), 2),
            "RiskScore_Min_Median_Max": [round(float(stops45_out["T02_RiskScore"].min()), 4), round(float(stops45_out["T02_RiskScore"].median()), 4), round(float(stops45_out["T02_RiskScore"].max()), 4)],
            "NearThreshold_Within_0.5_Count": int((stops45_out["HeadroomBelow_T02_Thresh"] <= 0.5).sum()),
            "Blocked_by_T01_RSI30_Count": int(stops45_out["Blocked_by_T01_RSI30"].sum()),
            "Blocked_by_T05_RSIGann50_Count": int(stops45_out["Blocked_by_T05_RSIGann50"].sum()),
            "Blocked_by_T06_RSIGann70_Count": int(stops45_out["Blocked_by_T06_RSIGann70"].sum()),
            "Blocked_by_T08_RSIGannATR70_Count": int(stops45_out["Blocked_by_T08_RSIGannATR70"].sum()),
            "Existing_Stops_With_T00_PNG_Match": int((stops45_out["T00_PNG_File"] != "").sum()),
            "PNG_SHA256_Identical_Count": int(stops45_out["PNG_SHA256_Identical_to_T00"].sum()),
            "PNG_Pixel_MAE_Median_on_Existing": round(float(stops45_out["PNG_Pixel_MAE_vs_T00"].dropna().median()), 4),
            "Median_Duration_Min": round(float(stops45_out["Duration_Min"].median()), 2),
            "Min_Max_Duration_Min": [round(float(stops45_out["Duration_Min"].min()), 2), round(float(stops45_out["Duration_Min"].max()), 2)],
        },
    }
    (RES / "04_signal_matching_and_45_stops_summary.json").write_text(json.dumps(s45_summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== RAW SIGNAL IDENTITY ===")
    print(json.dumps(s45_summary["raw_signal_stream_identity"], indent=2))
    print("\n=== FULL PnL & STOP WATERFALL (T00 -> T02) ===")
    print(json.dumps(wf_full["PnL_Waterfall_USD"], indent=2))
    print(json.dumps(wf_full["Stop_Waterfall"], indent=2))
    print("\n=== PRE-2026.02.02 WATERFALL ===")
    print(json.dumps(wf_pre["PnL_Waterfall_USD"], indent=2))
    print(json.dumps(wf_pre["Stop_Waterfall"], indent=2))
    print("\n=== POST-2026.02.02 WATERFALL ===")
    print(json.dumps(wf_post["PnL_Waterfall_USD"], indent=2))
    print(json.dumps(wf_post["Stop_Waterfall"], indent=2))
    print("\n=== 45 REMAINING STOPS SUMMARY ===")
    print(json.dumps(s45_summary["Remaining_45_Stops_Summary"], indent=2))
    print(f"\n=== PATH-DIVERGENT COUNT: {len(path_div_df)} ===")
    if len(path_div_df):
        print(path_div_df[["SignalID", "SignalTime", "Direction", "T00_SetupID", "T00_MaxStep", "T00_FinalEvent", "T00_FinalProfit", "T02_SetupID", "T02_MaxStep", "T02_FinalEvent", "T02_FinalProfit"]].to_string(index=False))


if __name__ == "__main__":
    main()
