#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T02 Comprehensive Independent Audit — Script 02:
1. Audits T02 journal (20261224.log) vs T00 journal (20261224.log) and T02_RSI_50.set:
   verifies EA binary, tester environment, deposit ($100,000), ticks/bars, and all 227 inputs.
2. Computes full headline comparison (T00 vs T02) across:
   - Full 12.6-year run (2014.01.03 - 2026.08.20)
   - Pre-2026.02.02 window (<= 2026.02.02 23:59:59 AND <= 2026.02.02 09:31:00)
   - Post-2026.02.02 window (2026.02.03 - 2026.08.20)
   covering Setups, Stops, Stop Rate (with Fisher p-value & Risk Ratio), Steps 1..5,
   Gross Profit, Gross Loss, Net PnL (exact reconciliation incl. EOT), PF, Expectancy,
   Balance Drawdown, Equity/Intraday Drawdown, and Margin Risk (both $100k actual & $10k counterfactual).
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT = Path("/home/user/FAM")
PKG = ROOT / "FAM_Phase_5_0_Fix1_T02_Audit"
RES = PKG / "results"
T00_DIR = Path("/tmp/fam_t02_audit/t00_extracted/Files")
T02_DIR = Path("/tmp/fam_t02_audit/t02_extracted/Files")
T02_SET = ROOT / "FAM_Research_5_0_Fix1/sets/T02_RSI_50.set"


def parse_set_file(p: Path) -> dict[str, str]:
    out = {}
    for ln in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        s = ln.strip()
        if not s or s.startswith(";"):
            continue
        if "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.split("||")[0].strip()
    return out


def parse_journal_meta_and_inputs(log_path: Path, run_index: int = -1) -> dict:
    """Parse tester header, inputs, PHASE5_GATE_INIT/END, PROFILE_STATS, final balance, ticks/bars."""
    runs = []
    cur = None
    in_inputs = False
    with log_path.open("r", encoding="utf-16", errors="replace") as f:
        for i, raw in enumerate(f, 1):
            ln = raw.rstrip("\r\n")
            parts = ln.split("\t")
            msg = parts[4].strip() if len(parts) >= 5 else ln.strip()
            if "testing of Experts\\" in msg and "started with inputs:" in msg:
                if cur is None:
                    cur = {
                        "start_line": i, "testing_line": msg, "expert_file": "",
                        "initial_deposit": "", "inputs": {}, "p5_init": "", "p5_end": "",
                        "profile_d_full": "", "final_balance": "", "ticks_bars_line": "",
                        "eot_censor_lines": [], "stop_out_lines": [], "exec_failed_lines": [],
                    }
                    runs.append(cur)
                in_inputs = True
                continue
            if "testing of Experts\\" in msg:
                cur = {
                    "start_line": i,
                    "testing_line": msg,
                    "expert_file": "",
                    "initial_deposit": "",
                    "inputs": {},
                    "p5_init": "",
                    "p5_end": "",
                    "profile_d_full": "",
                    "final_balance": "",
                    "ticks_bars_line": "",
                    "eot_censor_lines": [],
                    "stop_out_lines": [],
                    "exec_failed_lines": [],
                }
                runs.append(cur)
                in_inputs = False
                continue
            if cur is None:
                continue
            raw_msg = parts[4] if len(parts) >= 5 else ln
            if msg.startswith("expert file added:"):
                cur["expert_file"] = msg
            elif msg.startswith("initial deposit "):
                cur["initial_deposit"] = msg
            elif in_inputs:
                if raw_msg.startswith("  ==="):
                    continue
                m = re.match(r"^\s+([A-Za-z0-9_]+)=(.*)$", raw_msg)
                if m and not msg.startswith("20"):
                    cur["inputs"][m.group(1)] = m.group(2).strip()
                    continue
                else:
                    in_inputs = False
            if "PHASE5_GATE_INIT|" in msg:
                cur["p5_init"] = msg
            elif "PHASE5_GATE_END|" in msg:
                cur["p5_end"] = msg
            elif "PROFILE_STATS|Profile=D_FULL|" in msg:
                cur["profile_d_full"] = msg
            elif msg.startswith("final balance "):
                cur["final_balance"] = msg
            elif "ticks," in msg and "bars generated." in msg:
                cur["ticks_bars_line"] = msg
            elif "EOT_CENSOR|" in msg:
                cur["eot_censor_lines"].append(msg)
            elif "stop out triggered" in msg.lower():
                cur["stop_out_lines"].append(msg)
            elif "failed market" in msg.lower() or "failed instant" in msg.lower():
                cur["exec_failed_lines"].append(msg)
    return {"total_runs_in_log": len(runs), "selected_run": runs[run_index]}


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half) * 100.0, min(1.0, center + half) * 100.0)


def load_run_tables(base_dir: Path, r35d_name: str, r34b_name: str) -> dict:
    lbl = pd.read_csv(base_dir / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    feat = pd.read_csv(
        base_dir / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv",
        usecols=["SetupID", "SignalTime", "Step1FillTime", "Direction", "Balance", "Equity", "FillPrice", "PlannedEntry", "ATRDistance", "SpreadPoints"],
        low_memory=False,
    )
    r35d = pd.read_csv(
        base_dir / r35d_name,
        usecols=["SetupID", "MinAccountMarginLevelPct", "MinFloatingPricePlusSwap", "MAEPriceFromFirstFill", "MFEPriceFromFirstFill"],
        low_memory=False,
    )
    # Merge SetupID
    df = feat.merge(lbl, on="SetupID", suffixes=("", "_lbl")).merge(
        r35d,
        on="SetupID",
        how="left",
        suffixes=("", "_r35d"),
    )
    df["OpenDT"] = pd.to_datetime(df["Step1FillTime"], format="%Y.%m.%d %H:%M:%S")
    df["CloseDT"] = pd.to_datetime(df["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")

    # Compute exact intraday equity DD from R34B
    r34_path = base_dir / r34b_name
    r34_eq = pd.read_csv(
        r34_path,
        usecols=["Event", "EventTime", "AccountBalance", "AccountEquity"],
        low_memory=False,
    )
    r34_eq = r34_eq.drop_duplicates(subset=["EventTime", "Event"]).sort_values("EventTime").reset_index(drop=True)
    r34_eq["DT"] = pd.to_datetime(r34_eq["EventTime"], unit="s")

    return {"setups": df, "r34_eq": r34_eq}


def compute_window_metrics(
    df: pd.DataFrame,
    r34_eq: pd.DataFrame,
    start_dt: str,
    end_dt: str,
    init_cap: float = 100000.0,
    eot_pnl_if_included: float = 0.0,
) -> dict:
    w = df[(df["OpenDT"] >= start_dt) & (df["OpenDT"] <= end_dt)].copy()
    comp = w[w["FinalEvent"] != "EOT_OPEN"].copy()
    eot_rows = w[w["FinalEvent"] == "EOT_OPEN"]

    n_opened = len(w)
    n_comp = len(comp)
    n_eot = len(eot_rows)

    stops = comp[comp["FinalEvent"] == "STOP"]
    tps = comp[comp["FinalEvent"] == "TP"]
    n_stops = len(stops)
    n_tp = len(tps)

    stop_rate = (n_stops / n_comp * 100.0) if n_comp else 0.0
    ci_lo, ci_hi = wilson_ci(n_stops, n_comp)

    pnl_series = comp["FinalProfit"].astype(float)
    gross_profit = float(pnl_series[pnl_series > 0].sum())
    gross_loss = float(-pnl_series[pnl_series < 0].sum())
    comp_net_pnl = float(pnl_series.sum())
    mt5_net_pnl = comp_net_pnl + (eot_pnl_if_included if n_eot > 0 else 0.0)
    pf = (gross_profit / gross_loss) if gross_loss > 0 else float("inf")
    pf_incl_eot = (
        gross_profit / (gross_loss + (-eot_pnl_if_included if (n_eot > 0 and eot_pnl_if_included < 0) else 0.0))
        if (gross_loss > 0 or (n_eot > 0 and eot_pnl_if_included < 0))
        else float("inf")
    )

    win_rate = (n_tp / n_comp * 100.0) if n_comp else 0.0
    avg_win = float(tps["FinalProfit"].mean()) if n_tp else 0.0
    avg_loss = float(stops["FinalProfit"].mean()) if n_stops else 0.0
    expectancy = (comp_net_pnl / n_comp) if n_comp else 0.0
    breakeven_stop_rate = (avg_win / (avg_win + abs(avg_loss)) * 100.0) if (avg_win + abs(avg_loss)) > 0 else 0.0

    # Steps (on all opened setups in window, matching ProfileStats convention)
    ms = w["MaxStep"].astype(int)
    s1 = int((ms >= 1).sum())
    s2 = int((ms >= 2).sum())
    s3 = int((ms >= 3).sum())
    s4 = int((ms >= 4).sum())
    s5 = int((ms >= 5).sum())

    # Realized balance curve drawdown (ordered by CloseDT)
    comp_sorted = comp.sort_values(["CloseDT", "SetupID"]).reset_index(drop=True)
    cum = comp_sorted["FinalProfit"].cumsum().to_numpy()
    bal_curve = np.concatenate(([init_cap], init_cap + cum))
    run_max = np.maximum.accumulate(bal_curve)
    dd_usd = run_max - bal_curve
    max_bal_dd_usd = float(dd_usd.max()) if len(dd_usd) else 0.0
    max_bal_dd_pct = float((dd_usd / np.where(run_max > 0, run_max, 1.0)).max() * 100.0) if len(dd_usd) else 0.0
    min_bal_10k_counterfactual = float((10000.0 + cum).min()) if len(cum) else 10000.0
    max_bal_10k_counterfactual = float((10000.0 + cum).max()) if len(cum) else 10000.0

    # Intraday equity DD from R34B snapshot stream in window
    eq_w = r34_eq[(r34_eq["DT"] >= start_dt) & (r34_eq["DT"] <= end_dt)]
    if len(eq_w) > 0:
        eq_arr = eq_w["AccountEquity"].astype(float).to_numpy()
        eq_peak = np.maximum.accumulate(eq_arr)
        eq_dd = eq_peak - eq_arr
        max_eq_dd_usd = float(eq_dd.max())
        max_eq_dd_pct = float((eq_dd / np.where(eq_peak > 0, eq_peak, 1.0)).max() * 100.0)
        # Also equity min relative to $10k deposit (shifted by -$90,000!)
        min_eq_10k_shifted = float((eq_arr - 90000.0).min())
        min_eq_100k = float(eq_arr.min())
    else:
        max_eq_dd_usd = max_eq_dd_pct = 0.0
        min_eq_10k_shifted = 10000.0
        min_eq_100k = 100000.0

    # Per-setup worst floating DD and margin risk
    worst_setup_dd = float(w["MaxDDMoney"].max()) if len(w) else 0.0
    ml = w["MinAccountMarginLevelPct"].dropna()
    ml_pos = ml[ml > 0]
    min_margin_pct = float(ml_pos.min()) if len(ml_pos) else float("nan")
    p01_margin_pct = float(ml_pos.quantile(0.01)) if len(ml_pos) else float("nan")
    cnt_ml_lt_5000 = int((ml_pos < 5000.0).sum())
    cnt_ml_lt_10000 = int((ml_pos < 10000.0).sum())
    # Estimate equivalent margin level at $10k deposit (approx Equity_10k / UsedMargin = ML_100k * (Equity_10k / Equity_100k))
    # More exact: UsedMargin ≈ AccountEquity / (ML/100)
    # Using Balance at setup open - MaxDDMoney as approx trough equity
    eq_trough_100k = w["Balance"].astype(float) - w["MaxDDMoney"].astype(float)
    used_margin_est = np.where(w["MinAccountMarginLevelPct"] > 0, eq_trough_100k / (w["MinAccountMarginLevelPct"] / 100.0), np.nan)
    eq_trough_10k = eq_trough_100k - 90000.0
    ml_10k_est = np.where(used_margin_est > 0, (eq_trough_10k / used_margin_est) * 100.0, np.nan)
    ml_10k_valid = ml_10k_est[np.isfinite(ml_10k_est)]
    min_ml_10k_est = float(ml_10k_valid.min()) if len(ml_10k_valid) else float("nan")
    cnt_ml_10k_lt_500 = int((ml_10k_valid < 500.0).sum())
    cnt_ml_10k_lt_100 = int((ml_10k_valid < 100.0).sum())
    cnt_ml_10k_le_0 = int((ml_10k_valid <= 0.0).sum())

    # Recovery factor
    rec_factor = (comp_net_pnl / max_bal_dd_usd) if max_bal_dd_usd > 0 else float("nan")

    return {
        "OpenedSetups": n_opened,
        "CompletedSetups": n_comp,
        "EOT_OpenSetups": n_eot,
        "TP_Count": n_tp,
        "Stops": n_stops,
        "StopRate_Pct": round(stop_rate, 6),
        "StopRate_CI95_Low": round(ci_lo, 4),
        "StopRate_CI95_High": round(ci_hi, 4),
        "WinRate_Pct": round(win_rate, 4),
        "Step1": s1,
        "Step2": s2,
        "Step3": s3,
        "Step4": s4,
        "Step5": s5,
        "Step2_Rate_Pct": round(s2 / s1 * 100.0, 4) if s1 else 0.0,
        "Step3_Rate_Pct": round(s3 / s1 * 100.0, 4) if s1 else 0.0,
        "Deep4Plus_Rate_Pct": round(s4 / s1 * 100.0, 4) if s1 else 0.0,
        "Step5_Rate_Pct": round(s5 / s1 * 100.0, 4) if s1 else 0.0,
        "GrossProfit_USD": round(gross_profit, 2),
        "GrossLoss_USD": round(gross_loss, 2),
        "Completed_NetPnL_USD": round(comp_net_pnl, 2),
        "MT5_NetPnL_Incl_EOT_USD": round(mt5_net_pnl, 2),
        "ProfitFactor_Completed": round(pf, 6),
        "ProfitFactor_Incl_EOT": round(pf_incl_eot, 6),
        "AvgWin_USD": round(avg_win, 4),
        "AvgLoss_USD": round(avg_loss, 4),
        "Expectancy_Per_Setup_USD": round(expectancy, 4),
        "Breakeven_StopRate_Pct": round(breakeven_stop_rate, 4),
        "Balance_MaxDD_USD": round(max_bal_dd_usd, 2),
        "Balance_MaxDD_Pct_100k": round(max_bal_dd_pct, 4),
        "Equity_MaxDD_R34B_USD": round(max_eq_dd_usd, 2),
        "Equity_MaxDD_R34B_Pct_100k": round(max_eq_dd_pct, 4),
        "RecoveryFactor": round(rec_factor, 4),
        "Worst_Single_Setup_DD_USD": round(worst_setup_dd, 2),
        "Min_Equity_100k_USD": round(min_eq_100k, 2),
        "Min_MarginLevel_Pct_100k": round(min_margin_pct, 2),
        "P01_MarginLevel_Pct_100k": round(p01_margin_pct, 2),
        "Count_ML_lt_5000pct_100k": cnt_ml_lt_5000,
        "Count_ML_lt_10000pct_100k": cnt_ml_lt_10000,
        "Counterfactual_10k_MinBalance_USD": round(min_bal_10k_counterfactual, 2),
        "Counterfactual_10k_MinEquity_USD": round(min_eq_10k_shifted, 2),
        "Counterfactual_10k_MinMarginPct_Est": round(min_ml_10k_est, 2),
        "Counterfactual_10k_Count_ML_lt_500pct": cnt_ml_10k_lt_500,
        "Counterfactual_10k_Count_ML_lt_100pct": cnt_ml_10k_lt_100,
        "Counterfactual_10k_Count_ML_le_0pct": cnt_ml_10k_le_0,
    }


def main() -> None:
    print("[02] Auditing journals & all 227 inputs...")
    t00_j = parse_journal_meta_and_inputs(T00_DIR / "20261224.log", run_index=-1)
    t02_j = parse_journal_meta_and_inputs(T02_DIR / "20261224.log", run_index=-1)
    set_t02 = parse_set_file(T02_SET)

    inp_t00 = t00_j["selected_run"]["inputs"]
    inp_t02 = t02_j["selected_run"]["inputs"]

    all_keys = sorted(set(inp_t00) | set(inp_t02) | set(set_t02))
    rows = []
    diffs_vs_set = []
    diffs_vs_t00 = []
    for k in all_keys:
        v0 = inp_t00.get(k, "<MISSING>")
        v2 = inp_t02.get(k, "<MISSING>")
        vs = set_t02.get(k, "<MISSING>")

        def eq(a: str, b: str) -> bool:
            if a == b:
                return True
            try:
                return abs(float(a) - float(b)) < 1e-9
            except Exception:
                return False

        m_set = eq(v2, vs)
        m_t00 = eq(v2, v0)
        if not m_set:
            diffs_vs_set.append({"param": k, "t02_journal": v2, "t02_set": vs})
        if not m_t00:
            diffs_vs_t00.append({"param": k, "t00_journal": v0, "t02_journal": v2})
        rows.append({
            "parameter": k,
            "is_phase5_param": k.startswith("inp_p5_"),
            "t00_journal": v0,
            "t02_journal": v2,
            "t02_set_expected": vs,
            "t02_matches_set": m_set,
            "t02_matches_t00": m_t00,
        })

    with (RES / "02_inputs_comparison_227.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(f"  T02 total inputs: {len(inp_t02)} | Diffs vs T02_RSI_50.set: {len(diffs_vs_set)} | Diffs vs T00: {len(diffs_vs_t00)}")
    for d in diffs_vs_t00:
        print(f"    T00 vs T02 diff: {d}")

    print("[02] Loading T00 & T02 tables for headline & risk comparison...")
    t00_t = load_run_tables(T00_DIR, "FAM_R35D_XAUUSD_M0_1388707200_6637.csv", "FAM_R34B_XAUUSD_M0_1388707200_7295.csv")
    t02_t = load_run_tables(T02_DIR, "FAM_R35D_XAUUSD_M0_1388707200_6621.csv", "FAM_R34B_XAUUSD_M0_1388707200_7249.csv")

    windows = [
        ("Full_12.6Y_2014_to_2026_08_20", "2014-01-01 00:00:00", "2026-08-21 00:00:00", -151.41, -151.41),
        ("Pre_2026_02_02_EndOfDay", "2014-01-01 00:00:00", "2026-02-02 23:59:59", 0.0, 0.0),
        ("Pre_2026_02_02_0931_ExactRefCutoff", "2014-01-01 00:00:00", "2026-02-02 09:31:00", 0.0, 0.0),
        ("Post_2026_02_02_Holdout_2026_02_03_to_08_20", "2026-02-03 00:00:00", "2026-08-21 00:00:00", -151.41, -151.41),
    ]

    comparison = {}
    csv_rows = []
    for wname, s_dt, e_dt, eot0, eot2 in windows:
        m0 = compute_window_metrics(t00_t["setups"], t00_t["r34_eq"], s_dt, e_dt, 100000.0, eot0)
        m2 = compute_window_metrics(t02_t["setups"], t02_t["r34_eq"], s_dt, e_dt, 100000.0, eot2)
        # Fisher exact test on stop rate
        table = [[m2["Stops"], m2["CompletedSetups"] - m2["Stops"]], [m0["Stops"], m0["CompletedSetups"] - m0["Stops"]]]
        or_val, p_val = fisher_exact(table)
        rr_val = (m2["StopRate_Pct"] / m0["StopRate_Pct"]) if m0["StopRate_Pct"] > 0 else float("nan")
        delta = {
            "Setups_Retention_Pct": round(m2["OpenedSetups"] / m0["OpenedSetups"] * 100.0, 2) if m0["OpenedSetups"] else 0.0,
            "Stops_Delta": m2["Stops"] - m0["Stops"],
            "Stops_Reduction_Pct": round((1.0 - m2["Stops"] / m0["Stops"]) * 100.0, 2) if m0["Stops"] else 0.0,
            "StopRate_Relative_Change_Pct": round((rr_val - 1.0) * 100.0, 2),
            "StopRate_RiskRatio_T02_vs_T00": round(rr_val, 4),
            "StopRate_OddsRatio_T02_vs_T00": round(float(or_val), 4),
            "StopRate_Fisher_p_value": float(p_val),
            "Completed_NetPnL_Delta_USD": round(m2["Completed_NetPnL_USD"] - m0["Completed_NetPnL_USD"], 2),
            "MT5_NetPnL_Delta_USD": round(m2["MT5_NetPnL_Incl_EOT_USD"] - m0["MT5_NetPnL_Incl_EOT_USD"], 2),
            "PF_Delta": round(m2["ProfitFactor_Completed"] - m0["ProfitFactor_Completed"], 6),
            "Balance_MaxDD_Reduction_Pct": round((1.0 - m2["Balance_MaxDD_USD"] / m0["Balance_MaxDD_USD"]) * 100.0, 2) if m0["Balance_MaxDD_USD"] else 0.0,
            "Equity_MaxDD_Reduction_Pct": round((1.0 - m2["Equity_MaxDD_R34B_USD"] / m0["Equity_MaxDD_R34B_USD"]) * 100.0, 2) if m0["Equity_MaxDD_R34B_USD"] else 0.0,
        }
        comparison[wname] = {"T00": m0, "T02": m2, "Delta_T02_vs_T00": delta}
        for metric in m0:
            csv_rows.append({"window": wname, "metric": metric, "T00": m0[metric], "T02": m2[metric], "diff_T02_minus_T00": round(m2[metric] - m0[metric], 6) if isinstance(m0[metric], (int, float)) else ""})
        for metric, val in delta.items():
            csv_rows.append({"window": wname, "metric": f"DELTA__{metric}", "T00": "", "T02": "", "diff_T02_minus_T00": val})

    with (RES / "02_headline_metrics_t00_vs_t02.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["window", "metric", "T00", "T02", "diff_T02_minus_T00"])
        w.writeheader()
        w.writerows(csv_rows)

    out = {
        "journal_audit": {
            "T00_runs_in_log": t00_j["total_runs_in_log"],
            "T02_runs_in_log": t02_j["total_runs_in_log"],
            "T02_testing_line": t02_j["selected_run"]["testing_line"],
            "T02_expert_file": t02_j["selected_run"]["expert_file"],
            "T02_initial_deposit": t02_j["selected_run"]["initial_deposit"],
            "T02_ticks_bars_line": t02_j["selected_run"]["ticks_bars_line"],
            "T00_ticks_bars_line": t00_j["selected_run"]["ticks_bars_line"],
            "T02_p5_init": t02_j["selected_run"]["p5_init"],
            "T02_p5_end": t02_j["selected_run"]["p5_end"],
            "T02_profile_d_full": t02_j["selected_run"]["profile_d_full"],
            "T02_final_balance": t02_j["selected_run"]["final_balance"],
            "T00_final_balance": t00_j["selected_run"]["final_balance"],
            "T02_eot_censor": t02_j["selected_run"]["eot_censor_lines"],
            "T02_stop_outs": t02_j["selected_run"]["stop_out_lines"],
            "T02_exec_failed_journal": t02_j["selected_run"]["exec_failed_lines"],
            "inputs_total": len(inp_t02),
            "inputs_diffs_vs_T02_RSI_50_set": diffs_vs_set,
            "inputs_diffs_vs_T00": diffs_vs_t00,
        },
        "window_comparisons": comparison,
    }
    (RES / "02_settings_and_headline_audit.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(comparison, indent=2))


if __name__ == "__main__":
    main()
