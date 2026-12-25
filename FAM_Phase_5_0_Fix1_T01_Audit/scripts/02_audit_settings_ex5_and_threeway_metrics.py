#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T01_RSI_30 (New3) Independent Adversarial Audit — Script 02:
1. Full 227-parameter audit: T01 journal vs T01_RSI_30.set vs T00 vs T02.
2. Adversarial EX5 identity, EA version, RunID, and exact threshold (-1.318500 vs -1.3184887) forensics.
3. Three-way headline metrics (T00 vs T02 vs T01) across:
   - Full 12.6Y (2014.01.03 - 2026.08.20)
   - Pre-2026.02.02 EOD (2014.01.03 - 2026.02.02 23:59:59)
   - Pre-2026.02.02 Exact Cutoff (<= 2026.02.02 09:31:00)
   - Post-2026.02.02 Holdout (2026.02.03 - 2026.08.20)
   - Phase 4.3-V Apples-to-Apples OOS Window (2018.01.01 - 2026.02.02)
4. Exact Step 1..5 distribution, Balance DD, R34B Equity DD, and $100k / $10k Margin Stress audit.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT = Path("/home/user/FAM")
OUT = ROOT / "FAM_Phase_5_0_Fix1_T01_Audit" / "results"
OUT.mkdir(parents=True, exist_ok=True)
WORK = Path("/tmp/fam_t01_audit")

T00_DIR = WORK / "t00_extracted" / "Files"
T02_DIR = WORK / "t02_extracted" / "Files"
T01_DIR = WORK / "t01_extracted" / "Files"
SET_T01 = ROOT / "FAM_Research_5_0_Fix1" / "sets" / "T01_RSI_30.set"


def parse_set_file(p: Path) -> dict[str, str]:
    d = {}
    for enc in ("utf-16", "utf-8-sig", "latin-1"):
        try:
            txt = p.read_text(encoding=enc)
            if "=" in txt and "inp_" in txt:
                break
        except Exception:
            continue
    for ln in txt.splitlines():
        s = ln.strip()
        if not s or s.startswith(";") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k.startswith("==="):
            continue
        v = v.split("||")[0].strip()
        d[k] = v
    return d


def parse_journal_inputs_and_meta(log_path: Path) -> tuple[dict[str, str], dict]:
    inputs: dict[str, str] = {}
    meta: dict = {
        "log_file": log_path.name,
        "ex5_filename": None,
        "ex5_bytes_loaded": None,
        "debug_warning_count": 0,
        "input_bytes_loaded": None,
        "agent_build": None,
        "server_symbol": None,
        "initial_deposit": None,
        "leverage": None,
        "ticks_generated": None,
        "m1_bars_generated": None,
        "test_duration": None,
        "final_balance_usd": None,
        "phase5_gate_init": None,
        "phase5_gate_end": None,
        "eot_censor": None,
        "profile_stats_d_full": None,
        "rx_export_done": None,
        "perf_audit_present": False,
        "margin_stopout_lines": 0,
        "failed_order_lines": [],
    }
    in_inputs = False
    with log_path.open("r", encoding="utf-16", errors="replace") as f:
        for ln in f:
            s = ln.rstrip("\r\n")
            if not in_inputs and "started with inputs:" in s:
                in_inputs = True
                inputs = {}  # keep latest (actual run) if aborted run preceded it (as in T00!)
                continue
            if in_inputs:
                parts = s.split("\t")
                msg = parts[-1] if parts else s
                if msg.startswith("  "):
                    kv = msg.strip()
                    if "=" in kv and not kv.startswith("==="):
                        k, v = kv.split("=", 1)
                        inputs[k.strip()] = v.strip()
                    continue
                else:
                    in_inputs = False

            if "debug version of" in s:
                meta["debug_warning_count"] += 1
            if "expert file added:" in s:
                m = re.search(r"expert file added:\s*([^\s]+?)\.\s*(\d+)\s*bytes loaded", s)
                if m:
                    meta["ex5_filename"] = m.group(1)
                    meta["ex5_bytes_loaded"] = int(m.group(2))
            elif "bytes of input parameters loaded" in s:
                m = re.search(r"(\d+)\s*bytes of input parameters loaded", s)
                if m:
                    meta["input_bytes_loaded"] = int(m.group(1))
            elif "authorized (agent build" in s:
                m = re.search(r"agent build (\d+)", s)
                if m:
                    meta["agent_build"] = int(m.group(1))
            elif "generating based on real ticks" in s:
                meta["server_symbol"] = s.split("\t")[-1].strip()
            elif "initial deposit" in s:
                m = re.search(r"initial deposit\s+([\d.]+)\s+USD,\s+leverage\s+(1:\d+)", s)
                if m:
                    meta["initial_deposit"] = float(m.group(1))
                    meta["leverage"] = m.group(2)
            elif "ticks," in s and "bars generated." in s:
                m = re.search(r"(\d+)\s*ticks,\s*(\d+)\s*bars generated.*Test passed in\s*([^\s(]+)", s)
                if m:
                    meta["ticks_generated"] = int(m.group(1))
                    meta["m1_bars_generated"] = int(m.group(2))
                    meta["test_duration"] = m.group(3)
            elif "final balance" in s:
                m = re.search(r"final balance\s+([\d.-]+)\s+USD", s)
                if m:
                    meta["final_balance_usd"] = float(m.group(1))
            elif "PHASE5_GATE_INIT|" in s:
                meta["phase5_gate_init"] = s.split("PHASE5_GATE_INIT|", 1)[1].strip()
            elif "PHASE5_GATE_END|" in s:
                meta["phase5_gate_end"] = s.split("PHASE5_GATE_END|", 1)[1].strip()
            elif "EOT_CENSOR|" in s:
                meta["eot_censor"] = s.split("EOT_CENSOR|", 1)[1].strip()
            elif "PROFILE_STATS|Profile=D_FULL|" in s:
                meta["profile_stats_d_full"] = s.split("PROFILE_STATS|", 1)[1].strip()
            elif "RX|EXPORT_DONE|" in s:
                meta["rx_export_done"] = s.split("RX|EXPORT_DONE|", 1)[1].strip()
            elif "PERF_AUDIT|END|" in s:
                meta["perf_audit_present"] = True
            elif "stop out" in s.lower():
                meta["margin_stopout_lines"] += 1
            elif "failed market" in s.lower() or "failed instant" in s.lower() or "OPEN_REFERENCE_TRADE_FAILED" in s:
                meta["failed_order_lines"].append(s.split("\t")[-1].strip())
    return inputs, meta


def norm_val(v: str) -> str:
    s = str(v).strip()
    if s.lower() in ("true", "false"):
        return s.lower()
    try:
        fv = float(s)
        if math.isfinite(fv):
            return f"{fv:.10f}".rstrip("0").rstrip(".") or "0"
    except Exception:
        pass
    return s


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return (max(0.0, center - half) * 100.0, min(1.0, center + half) * 100.0)


def load_run_tables(d: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    lbl = pd.read_csv(d / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    feat = pd.read_csv(
        d / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv",
        usecols=["SetupID", "SignalTime", "Step1FillTime", "Direction", "FillPrice", "Balance", "Equity", "ATRDistance", "M1_ATR"],
        low_memory=False,
    )
    df = lbl.merge(feat, on="SetupID", suffixes=("", "_F"))
    df["OpenDT"] = pd.to_datetime(df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    df["CloseDT"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")

    r35d_path = next(d.glob("FAM_R35D_*.csv"))
    r35d = pd.read_csv(r35d_path, low_memory=False)
    r34b_path = next(d.glob("FAM_R34B_*.csv"))
    r34b = pd.read_csv(
        r34b_path,
        usecols=["Event", "SetupID", "EventTime", "TF", "AccountEquity", "AccountBalance"],
        low_memory=False,
    )
    r34b = r34b[r34b["TF"] == "PERIOD_CURRENT"].copy()
    r34b["DT"] = pd.to_datetime(pd.to_numeric(r34b["EventTime"], errors="coerce"), unit="s", errors="coerce")
    return df, r35d, r34b


def compute_window_metrics(
    df: pd.DataFrame,
    r35d: pd.DataFrame,
    r34b: pd.DataFrame,
    start_ts: str | None,
    end_ts: str | None,
    eot_pnl_usd: float,
    include_eot_in_window: bool,
) -> dict:
    sub = df.copy()
    if start_ts:
        sub = sub[sub["OpenDT"] >= pd.Timestamp(start_ts)]
    if end_ts:
        sub = sub[sub["OpenDT"] <= pd.Timestamp(end_ts)]

    opened = len(sub)
    comp = sub[sub["FinalEvent"] != "EOT_OPEN"].copy()
    n_comp = len(comp)
    stops = int((comp["FinalEvent"] == "STOP").sum())
    tps = int((comp["FinalEvent"] == "TP").sum())
    sr = (stops / n_comp * 100.0) if n_comp else 0.0
    ci_lo, ci_hi = wilson_ci(stops, n_comp)

    gp = float(comp.loc[comp["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-comp.loc[comp["FinalProfit"] < 0, "FinalProfit"].sum())
    net = float(comp["FinalProfit"].sum())
    pf = gp / gl if gl > 0 else float("inf")
    avg_win = float(comp.loc[comp["FinalEvent"] == "TP", "FinalProfit"].mean()) if tps else 0.0
    avg_loss = float(comp.loc[comp["FinalEvent"] == "STOP", "FinalProfit"].mean()) if stops else 0.0
    be_sr = (avg_win / (avg_win + abs(avg_loss)) * 100.0) if (avg_win > 0 and avg_loss < 0) else 0.0

    # EOT-inclusive
    net_eot = net + (eot_pnl_usd if include_eot_in_window else 0.0)
    gl_eot = gl + (abs(eot_pnl_usd) if (include_eot_in_window and eot_pnl_usd < 0) else 0.0)
    pf_eot = gp / gl_eot if gl_eot > 0 else float("inf")

    # Steps 1..5 on all opened setups in window
    s1 = int(opened)
    s2 = int((sub["MaxStep"] >= 2).sum())
    s3 = int((sub["MaxStep"] >= 3).sum())
    s4 = int((sub["MaxStep"] >= 4).sum())
    s5 = int((sub["MaxStep"] >= 5).sum())

    # Balance DD (realized completed trades sorted by CloseDT)
    cs = comp.sort_values(["CloseDT", "SetupID"]).copy()
    bal = 100000.0 + cs["FinalProfit"].cumsum()
    peak = pd.concat([pd.Series([100000.0]), bal]).cummax().iloc[1:].values
    dd = peak - bal.values
    max_bal_dd = float(dd.max()) if len(dd) else 0.0
    max_bal_dd_pct = float((dd / peak).max() * 100.0) if len(dd) else 0.0

    # R34B Equity DD within window
    rs = r34b.copy()
    if start_ts:
        rs = rs[rs["DT"] >= pd.Timestamp(start_ts)]
    if end_ts:
        rs = rs[rs["DT"] <= pd.Timestamp(end_ts)]
    eq = rs["AccountEquity"].astype(float).values
    if len(eq):
        eq_peak = np.maximum.accumulate(eq)
        eq_dd = eq_peak - eq
        max_eq_dd = float(eq_dd.max())
        max_eq_dd_pct = float((eq_dd / eq_peak).max() * 100.0)
        min_eq_100k = float(eq.min())
    else:
        max_eq_dd = max_eq_dd_pct = 0.0
        min_eq_100k = 100000.0

    # Margin stress ($100k actual & $10k counterfactual) using SetupID + R35D MaxLot/EntryPrice/MaxDD
    # Gold 1:100 leverage, contract size 100 oz -> required margin per lot = Price * 100 / 100 = Price USD!
    # Step cumulative lots in FAM: Step1=0.01, Step2=0.03, Step3=0.07, Step4=0.15, Step5=0.31 (martingale 0.01+0.02+0.04+0.08+0.16)
    # Wait: let's read exact PeakTotalLots from R35D if present, else compute from Step!
    r35_sub = r35d[r35d["SetupID"].isin(sub["SetupID"])].copy()
    lot_col = next((c for c in r35_sub.columns if "Lot" in c or "Vol" in c), None)
    # Join FillPrice and MaxStep from sub
    m_df = sub[["SetupID", "FillPrice", "MaxStep", "MaxDDMoney", "Balance"]].copy()
    # Exact cumulative lot per step in FAM (0.01, 0.02, 0.04, 0.08, 0.16 -> cum 0.01, 0.03, 0.07, 0.15, 0.31)
    cum_lot_map = {1: 0.01, 2: 0.03, 3: 0.07, 4: 0.15, 5: 0.31}
    m_df["CumLots"] = m_df["MaxStep"].map(cum_lot_map).fillna(0.01)
    # Worst-case simultaneous dual-direction margin check + per-setup worst equity
    # Margin per setup at MaxStep (1:100, 100 oz/lot): margin_usd = CumLots * FillPrice * 100 / 100 = CumLots * FillPrice
    m_df["ReqMargin_USD"] = m_df["CumLots"] * m_df["FillPrice"].astype(float)
    m_df["WorstEq_100k"] = m_df["Balance"].astype(float) - m_df["MaxDDMoney"].astype(float).abs()
    m_df["WorstEq_10k"] = (m_df["Balance"].astype(float) - 90000.0) - m_df["MaxDDMoney"].astype(float).abs()
    m_df["ML_100k_Pct"] = (m_df["WorstEq_100k"] / m_df["ReqMargin_USD"]) * 100.0
    m_df["ML_10k_Pct"] = (m_df["WorstEq_10k"] / m_df["ReqMargin_USD"]) * 100.0

    # Also check R34B exact minimum equity shifted to $10k
    min_eq_10k_r34b = min_eq_100k - 90000.0

    return {
        "OpenedSetups": opened,
        "CompletedSetups": n_comp,
        "TP_Wins": tps,
        "Stops": stops,
        "StopRate_Pct": round(sr, 4),
        "StopRate_CI95_Lo": round(ci_lo, 4),
        "StopRate_CI95_Hi": round(ci_hi, 4),
        "Step1": s1,
        "Step2": s2,
        "Step3": s3,
        "Step4": s4,
        "Step5": s5,
        "Step2_Pct": round(s2 / s1 * 100.0, 2) if s1 else 0.0,
        "Step3_Pct": round(s3 / s1 * 100.0, 2) if s1 else 0.0,
        "Deep4Plus_Pct": round(s4 / s1 * 100.0, 4) if s1 else 0.0,
        "Step5_Pct": round(s5 / s1 * 100.0, 4) if s1 else 0.0,
        "GrossProfit_USD": round(gp, 2),
        "GrossLoss_USD": round(gl, 2),
        "Completed_NetPnL_USD": round(net, 2),
        "Completed_PF": round(pf, 4),
        "MT5_NetPnL_InclEOT_USD": round(net_eot, 2),
        "MT5_PF_InclEOT": round(pf_eot, 4),
        "AvgWin_USD": round(avg_win, 4),
        "AvgLoss_USD": round(avg_loss, 4),
        "Breakeven_StopRate_Pct": round(be_sr, 4),
        "MaxBalDD_USD": round(max_bal_dd, 2),
        "MaxBalDD_Pct": round(max_bal_dd_pct, 4),
        "MaxEqDD_R34B_USD": round(max_eq_dd, 2),
        "MaxEqDD_R34B_Pct": round(max_eq_dd_pct, 4),
        "MinEq_100k_R34B_USD": round(min_eq_100k, 2),
        "MinML_100k_Pct": round(float(m_df["ML_100k_Pct"].min()), 2) if len(m_df) else 0.0,
        "PeakReqMargin_SingleSetup_USD": round(float(m_df["ReqMargin_USD"].max()), 2) if len(m_df) else 0.0,
        "MinEq_10k_Counterfactual_USD": round(min_eq_10k_r34b, 2),
        "MinML_10k_Counterfactual_Pct": round(float(m_df["ML_10k_Pct"].min()), 2) if len(m_df) else 0.0,
        "StressEvents_10k_ML_Le_500pct": int((m_df["ML_10k_Pct"] <= 500.0).sum()),
        "StressEvents_10k_ML_Le_100pct": int((m_df["ML_10k_Pct"] <= 100.0).sum()),
        "StressEvents_10k_Eq_Le_0": int((m_df["WorstEq_10k"] <= 0.0).sum()),
    }


def main() -> None:
    set_t01 = parse_set_file(SET_T01)
    inp_t00, meta_t00 = parse_journal_inputs_and_meta(T00_DIR / "20261224.log")
    inp_t02, meta_t02 = parse_journal_inputs_and_meta(T02_DIR / "20261224.log")
    inp_t01, meta_t01 = parse_journal_inputs_and_meta(T01_DIR / "20261225.log")

    # 1. 227-parameter comparison table
    all_keys = list(set_t01.keys())
    for k in inp_t01:
        if k not in all_keys:
            all_keys.append(k)
    cmp_rows = []
    diffs_vs_set = []
    diffs_vs_t00 = []
    diffs_vs_t02 = []
    for k in all_keys:
        v_set = set_t01.get(k, "<MISSING>")
        v_t01 = inp_t01.get(k, "<MISSING>")
        v_t00 = inp_t00.get(k, "<MISSING>")
        v_t02 = inp_t02.get(k, "<MISSING>")
        m_set = norm_val(v_set) == norm_val(v_t01)
        m_t00 = norm_val(v_t00) == norm_val(v_t01)
        m_t02 = norm_val(v_t02) == norm_val(v_t01)
        if not m_set:
            diffs_vs_set.append({"param": k, "set_val": v_set, "t01_val": v_t01})
        if not m_t00:
            diffs_vs_t00.append({"param": k, "t00_val": v_t00, "t01_val": v_t01})
        if not m_t02:
            diffs_vs_t02.append({"param": k, "t02_val": v_t02, "t01_val": v_t01})
        cmp_rows.append({
            "Parameter": k,
            "T01_RSI_30_set": v_set,
            "T01_Actual_Journal": v_t01,
            "T00_Actual_Journal": v_t00,
            "T02_Actual_Journal": v_t02,
            "Match_vs_T01_set": m_set,
            "Match_vs_T00": m_t00,
            "Match_vs_T02": m_t02,
        })
    pd.DataFrame(cmp_rows).to_csv(OUT / "02_inputs_comparison_227.csv", index=False)

    # 2. Load tables & compute exact EOT reconciliation
    df0, r35_0, r34_0 = load_run_tables(T00_DIR)
    df2, r35_2, r34_2 = load_run_tables(T02_DIR)
    df1, r35_1, r34_1 = load_run_tables(T01_DIR)

    eot_0 = round(meta_t00["final_balance_usd"] - 100000.0 - float(df0.loc[df0["FinalEvent"] != "EOT_OPEN", "FinalProfit"].sum()), 2)
    eot_2 = round(meta_t02["final_balance_usd"] - 100000.0 - float(df2.loc[df2["FinalEvent"] != "EOT_OPEN", "FinalProfit"].sum()), 2)
    eot_1 = round(meta_t01["final_balance_usd"] - 100000.0 - float(df1.loc[df1["FinalEvent"] != "EOT_OPEN", "FinalProfit"].sum()), 2)

    windows = [
        ("FULL_12_6Y", None, None, True),
        ("PRE_2026_02_02_EOD", None, "2026-02-02 23:59:59", False),
        ("PRE_2026_02_02_0931", None, "2026-02-02 09:31:00", False),
        ("POST_2026_02_02_HOLDOUT", "2026-02-03 00:00:00", None, True),
        ("OOS_2018_TO_2026_02_02", "2018-01-01 00:00:00", "2026-02-02 23:59:59", False),
    ]

    hl_rows = []
    for wname, st, en, inc_eot in windows:
        m0 = compute_window_metrics(df0, r35_0, r34_0, st, en, eot_0, inc_eot)
        m2 = compute_window_metrics(df2, r35_2, r34_2, st, en, eot_2, inc_eot)
        m1 = compute_window_metrics(df1, r35_1, r34_1, st, en, eot_1, inc_eot)

        # Fisher exact & Risk Ratios (T01 vs T00, T01 vs T02)
        _, p_1v0 = fisher_exact([[m1["Stops"], m1["CompletedSetups"] - m1["Stops"]], [m0["Stops"], m0["CompletedSetups"] - m0["Stops"]]])
        _, p_1v2 = fisher_exact([[m1["Stops"], m1["CompletedSetups"] - m1["Stops"]], [m2["Stops"], m2["CompletedSetups"] - m2["Stops"]]])
        rr_1v0 = (m1["StopRate_Pct"] / m0["StopRate_Pct"]) if m0["StopRate_Pct"] else 0.0
        rr_1v2 = (m1["StopRate_Pct"] / m2["StopRate_Pct"]) if m2["StopRate_Pct"] else 0.0

        for run_tag, m, rr0, p0, rr2, p2 in [
            ("T00_Baseline", m0, 1.0, 1.0, None, None),
            ("T02_RSI_50", m2, round(m2["StopRate_Pct"] / m0["StopRate_Pct"], 4) if m0["StopRate_Pct"] else None,
             round(fisher_exact([[m2["Stops"], m2["CompletedSetups"] - m2["Stops"]], [m0["Stops"], m0["CompletedSetups"] - m0["Stops"]]])[1], 6), 1.0, 1.0),
            ("T01_RSI_30", m1, round(rr_1v0, 4), round(p_1v0, 6), round(rr_1v2, 4), round(p_1v2, 6)),
        ]:
            row = {"Window": wname, "Run": run_tag, **m, "RR_vs_T00": rr0, "FisherP_vs_T00": p0, "RR_vs_T02": rr2, "FisherP_vs_T02": p2}
            hl_rows.append(row)

    hl_df = pd.DataFrame(hl_rows)
    hl_df.to_csv(OUT / "02_threeway_headline_metrics_t00_t02_t01.csv", index=False)

    # Check EOT setup identity across T00, T02, T01
    eot_info = {}
    for tag, d in [("T00", df0), ("T02", df2), ("T01", df1)]:
        e = d[d["FinalEvent"] == "EOT_OPEN"]
        eot_info[tag] = e[["SetupID", "SignalTime", "Direction", "FillPrice", "MaxStep", "FinalEvent", "FinalProfit"]].to_dict(orient="records")

    # Save master JSON
    summary = {
        "inputs_audit": {
            "total_params_set": len(set_t01),
            "total_params_t01_journal": len(inp_t01),
            "exact_match_vs_T01_RSI_30_set": len(diffs_vs_set) == 0 and len(set_t01) == len(inp_t01),
            "diffs_vs_T01_RSI_30_set": diffs_vs_set,
            "diffs_vs_T00": diffs_vs_t00,
            "diffs_vs_T02": diffs_vs_t02,
        },
        "ex5_and_threshold_forensics": {
            "T00_ex5_bytes": meta_t00["ex5_bytes_loaded"],
            "T02_ex5_bytes": meta_t02["ex5_bytes_loaded"],
            "T01_ex5_bytes": meta_t01["ex5_bytes_loaded"],
            "T01_minus_T00_ex5_bytes": meta_t01["ex5_bytes_loaded"] - meta_t00["ex5_bytes_loaded"],
            "T00_input_bytes": meta_t00["input_bytes_loaded"],
            "T02_input_bytes": meta_t02["input_bytes_loaded"],
            "T01_input_bytes": meta_t01["input_bytes_loaded"],
            "T01_threshold_in_set": set_t01.get("inp_p5_threshold"),
            "T01_threshold_in_journal": inp_t01.get("inp_p5_threshold"),
            "User_prompt_threshold_requested": "-1.3184887",
            "Literal_threshold_delta": round(-1.318500 - (-1.3184887), 7),
        },
        "journal_metadata": {"T00": meta_t00, "T02": meta_t02, "T01": meta_t01},
        "eot_reconciliation": {
            "T00_EOT_USD": eot_0,
            "T02_EOT_USD": eot_2,
            "T01_EOT_USD": eot_1,
            "EOT_setups": eot_info,
        },
    }
    (OUT / "02_settings_ex5_and_headline_audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=== 227-PARAMETER AUDIT ===")
    print(f"Total params in T01_RSI_30.set: {len(set_t01)} | T01 Journal: {len(inp_t01)}")
    print(f"Diffs vs T01_RSI_30.set: {len(diffs_vs_set)} -> {diffs_vs_set}")
    print(f"Diffs vs T00 ({len(diffs_vs_t00)}): {diffs_vs_t00}")
    print(f"Diffs vs T02 ({len(diffs_vs_t02)}): {diffs_vs_t02}")
    print(f"\nEX5 bytes: T00={meta_t00['ex5_bytes_loaded']} | T02={meta_t02['ex5_bytes_loaded']} | T01={meta_t01['ex5_bytes_loaded']} (delta={meta_t01['ex5_bytes_loaded']-meta_t00['ex5_bytes_loaded']} bytes)")
    print(f"EOT Reconciliation USD: T00={eot_0}, T02={eot_2}, T01={eot_1}")
    print("\n=== THREE-WAY HEADLINE METRICS (T00 vs T02 vs T01) ===")
    cols = ["Window", "Run", "CompletedSetups", "Stops", "StopRate_Pct", "RR_vs_T00", "FisherP_vs_T00", "Completed_NetPnL_USD", "MT5_NetPnL_InclEOT_USD", "Completed_PF", "MaxBalDD_USD", "MaxEqDD_R34B_USD", "MinEq_10k_Counterfactual_USD"]
    print(hl_df[cols].to_string(index=False))


if __name__ == "__main__":
    main()
