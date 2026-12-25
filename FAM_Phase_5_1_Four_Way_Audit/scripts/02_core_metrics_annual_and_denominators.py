#!/usr/bin/env python3
"""
Phase 5.1 — Script 02: Core Four-Way Metrics, Uniform Denominators, Step Progression,
Drawdown & Capital Separation ($100k vs $10k), Annual (2014-2026) & Period Splits.

Covers Phase 5.1 Tasks: 2, 3, 4, 5, 11.
Outputs:
  - FAM_Phase_5_1_Annual_Comparison.csv (top-level required deliverable)
  - results/02_core_metrics_fourway.csv
  - results/02_core_metrics_and_denominators.json
  - results/02_step_progression_fourway.csv
  - results/02_period_splits_fourway.csv
  - results/02_drawdown_and_capital_audit.csv
"""
from __future__ import annotations

import json
import math
import pathlib
from typing import Dict, Any, List

import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_DIR = REPO_ROOT / "FAM_Phase_5_1_Four_Way_Audit"
RES_DIR = OUT_DIR / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p51_cache")

RUN_ORDER = ["T00", "T02", "T01", "T05"]
RUN_LABELS = {
    "T00": "T00_Baseline_OFF",
    "T02": "T02_RSI_Only_50",
    "T01": "T01_RSI_Only_30",
    "T05": "T05_RSI_Gann_50",
}
INITIAL_CAPITAL_RESEARCH = 100_000.0
INITIAL_CAPITAL_HISTORICAL_REF = 10_000.0


def pick_largest(rdir: pathlib.Path, pattern: str) -> pathlib.Path:
    cands = list(rdir.glob(pattern))
    assert cands, f"No file matching {pattern} in {rdir}"
    return max(cands, key=lambda p: p.stat().st_size)


def load_run_tables(run_code: str) -> Dict[str, Any]:
    rdir = CACHE_DIR / run_code
    sg = pd.read_csv(pick_largest(rdir, "Phase5_SignalGate_*.csv"), encoding="utf-8-sig")
    lb = pd.read_csv(pick_largest(rdir, "RX_*_Labels.csv"), encoding="utf-8-sig")
    r34 = pd.read_csv(
        pick_largest(rdir, "FAM_R34B_*.csv"),
        encoding="utf-8-sig",
        usecols=["Event", "SetupID", "Step", "EventTime", "AccountEquity", "AccountBalance"],
    )
    r35d = pd.read_csv(
        pick_largest(rdir, "FAM_R35D_*.csv"),
        encoding="utf-8-sig",
        usecols=["SetupID", "Status", "MinFloatingPricePlusSwap", "MaxFloatingPricePlusSwap", "MinAccountMarginLevelPct", "LastFloatingPricePlusSwap"],
    )

    sg_open = sg[sg["ExecutionStatus"] == "OPENED"].copy()
    sg_open["SetupID"] = sg_open["SetupID"].astype(int)
    lb["SetupID"] = lb["SetupID"].astype(int)
    assert len(sg_open) == len(lb), f"{run_code}: sg_open={len(sg_open)} vs lb={len(lb)}"

    m = sg_open[
        [
            "SetupID", "SignalID", "SignalTime", "DecisionTime", "Direction",
            "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
            "GannDirection", "GannAligned", "ATR_M1", "RiskScore", "Threshold",
        ]
    ].merge(lb, on="SetupID", how="inner")
    assert len(m) == len(lb)
    m = m.sort_values("SetupID").reset_index(drop=True)
    m["DecisionDT"] = pd.to_datetime(m["DecisionTime"], format="%Y.%m.%d %H:%M:%S")
    m["CloseDT"] = pd.to_datetime(m["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    m["Year"] = m["DecisionDT"].dt.year
    m["CloseYear"] = m["CloseDT"].dt.year
    return {"sg": sg, "lb": lb, "m": m, "r34": r34, "r35d": r35d}


def compute_subset_metrics(df_all: pd.DataFrame, eot_forced_pnl: float = 0.0, include_eot_in_mt5: bool = False) -> Dict[str, Any]:
    """Compute rigorous metrics with explicit Opened vs Completed vs Censored separation."""
    n_opened = int(len(df_all))
    df_comp = df_all[df_all["IsCensored"] == 0].copy()
    df_cens = df_all[df_all["IsCensored"] == 1].copy()
    n_comp = int(len(df_comp))
    n_cens = int(len(df_cens))

    n_tp = int((df_comp["FinalEvent"] == "TP").sum())
    n_stop = int((df_comp["FinalEvent"] == "STOP").sum())
    assert n_tp + n_stop == n_comp, f"Unexpected FinalEvent in completed: {df_comp['FinalEvent'].value_counts().to_dict()}"

    pnl = df_comp["FinalProfit"].astype(float)
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    zero_pnl = pnl[pnl == 0]

    # Note: distinguish FinalEvent==TP vs pnl>0 in case any TP closed negative/zero due to swap!
    tp_pnl = df_comp.loc[df_comp["FinalEvent"] == "TP", "FinalProfit"].astype(float)
    stop_pnl = df_comp.loc[df_comp["FinalEvent"] == "STOP", "FinalProfit"].astype(float)
    tp_neg_count = int((tp_pnl <= 0).sum())
    stop_pos_count = int((stop_pnl >= 0).sum())

    gross_profit = float(wins.sum())
    gross_loss = float(losses.sum())  # negative
    net_comp = float(pnl.sum())
    pf_comp = (gross_profit / abs(gross_loss)) if gross_loss < 0 else float("inf")

    # Event-based gross/avg (TP vs STOP)
    avg_tp_pnl = float(tp_pnl.mean()) if len(tp_pnl) else 0.0
    avg_stop_pnl = float(stop_pnl.mean()) if len(stop_pnl) else 0.0

    # Sign-based Avg Win / Avg Loss (standard trading definition)
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(losses.mean()) if len(losses) else 0.0
    med_win = float(wins.median()) if len(wins) else 0.0
    med_loss = float(losses.median()) if len(losses) else 0.0
    max_win = float(wins.max()) if len(wins) else 0.0
    worst_loss = float(losses.min()) if len(losses) else 0.0
    win_loss_ratio = (avg_win / abs(avg_loss)) if avg_loss < 0 else float("inf")
    expectancy_comp = (net_comp / n_comp) if n_comp else 0.0

    # MT5 Total (including EOT forced close if applicable to this slice)
    eot_adj = eot_forced_pnl if (include_eot_in_mt5 and n_cens > 0) else 0.0
    net_mt5 = net_comp + eot_adj
    gp_mt5 = gross_profit + (eot_adj if eot_adj > 0 else 0.0)
    gl_mt5 = gross_loss + (eot_adj if eot_adj < 0 else 0.0)
    pf_mt5 = (gp_mt5 / abs(gl_mt5)) if gl_mt5 < 0 else float("inf")

    # Step progression counts
    s1_only_comp = int((df_comp["MaxStep"] == 1).sum())
    s2p_comp = int((df_comp["MaxStep"] >= 2).sum())
    s3p_comp = int((df_comp["MaxStep"] >= 3).sum())
    s4p_comp = int((df_comp["MaxStep"] >= 4).sum())
    s5_comp = int((df_comp["MaxStep"] >= 5).sum())

    s2p_open = int((df_all["MaxStep"] >= 2).sum())
    s3p_open = int((df_all["MaxStep"] >= 3).sum())
    s4p_open = int((df_all["MaxStep"] >= 4).sum())
    s5_open = int((df_all["MaxStep"] >= 5).sum())

    def pct(num: int, den: int) -> float:
        return (100.0 * num / den) if den > 0 else 0.0

    # Realized balance DD within this subset (chronological by CloseDT, tie-break SetupID)
    if n_comp > 0:
        ordered = df_comp.sort_values(["CloseDT", "SetupID"])
        eq_curve = np.concatenate([[0.0], np.cumsum(ordered["FinalProfit"].to_numpy(dtype=float))])
        if include_eot_in_mt5 and n_cens > 0:
            eq_curve = np.concatenate([eq_curve, [eq_curve[-1] + eot_forced_pnl]])
        peaks = np.maximum.accumulate(eq_curve)
        dd_abs = peaks - eq_curve
        max_dd_usd = float(dd_abs.max())
        dd_pct_100k = 100.0 * max_dd_usd / INITIAL_CAPITAL_RESEARCH
        dd_pct_10k = 100.0 * max_dd_usd / INITIAL_CAPITAL_HISTORICAL_REF
        # Relative DD to running peak balance on $100k
        bal_100k = INITIAL_CAPITAL_RESEARCH + eq_curve
        bal_peaks_100k = np.maximum.accumulate(bal_100k)
        rel_dd_100k_pct = float(np.max(100.0 * (bal_peaks_100k - bal_100k) / bal_peaks_100k))
    else:
        max_dd_usd = dd_pct_100k = dd_pct_10k = rel_dd_100k_pct = 0.0

    return {
        "Opened": n_opened,
        "Completed": n_comp,
        "Censored_EOT": n_cens,
        "TP": n_tp,
        "STOP": n_stop,
        "Positive_Trades": int(len(wins)),
        "Negative_Trades": int(len(losses)),
        "Zero_PnL_Trades": int(len(zero_pnl)),
        "TP_NonPositive_Count": tp_neg_count,
        "STOP_NonNegative_Count": stop_pos_count,
        "TP_Rate_Completed_Pct": round(pct(n_tp, n_comp), 4),
        "Stop_Rate_Completed_Pct": round(pct(n_stop, n_comp), 4),
        "Stop_Rate_Opened_Pct": round(pct(n_stop, n_opened), 4),
        "Win_Rate_Sign_Completed_Pct": round(pct(len(wins), n_comp), 4),
        "Gross_Profit_Completed_USD": round(gross_profit, 2),
        "Gross_Loss_Completed_USD": round(gross_loss, 2),
        "Net_PnL_Completed_USD": round(net_comp, 2),
        "PF_Completed": round(pf_comp, 6) if math.isfinite(pf_comp) else None,
        "EOT_Forced_Close_USD": round(eot_adj, 2),
        "Net_PnL_MT5_Total_USD": round(net_mt5, 2),
        "PF_MT5_Total": round(pf_mt5, 6) if math.isfinite(pf_mt5) else None,
        "Avg_Win_Sign_USD": round(avg_win, 4),
        "Avg_Loss_Sign_USD": round(avg_loss, 4),
        "Avg_TP_Event_USD": round(avg_tp_pnl, 4),
        "Avg_STOP_Event_USD": round(avg_stop_pnl, 4),
        "Median_Win_USD": round(med_win, 4),
        "Median_Loss_USD": round(med_loss, 4),
        "Max_Single_Win_USD": round(max_win, 2),
        "Worst_Single_Loss_USD": round(worst_loss, 2),
        "Win_Loss_Ratio": round(win_loss_ratio, 6) if math.isfinite(win_loss_ratio) else None,
        "Expectancy_Completed_USD": round(expectancy_comp, 4),
        "Step1_Only_Comp": s1_only_comp,
        "Step2Plus_Comp": s2p_comp,
        "Step3Plus_Comp": s3p_comp,
        "Step4Plus_Comp": s4p_comp,
        "Step5_Comp": s5_comp,
        "Step2Plus_Rate_Comp_Pct": round(pct(s2p_comp, n_comp), 4),
        "Step3Plus_Rate_Comp_Pct": round(pct(s3p_comp, n_comp), 4),
        "Step4Plus_Rate_Comp_Pct": round(pct(s4p_comp, n_comp), 4),
        "Step5_Rate_Comp_Pct": round(pct(s5_comp, n_comp), 4),
        "Step2Plus_Rate_Open_Pct": round(pct(s2p_open, n_opened), 4),
        "Step3Plus_Rate_Open_Pct": round(pct(s3p_open, n_opened), 4),
        "Step4Plus_Rate_Open_Pct": round(pct(s4p_open, n_opened), 4),
        "Step5_Rate_Open_Pct": round(pct(s5_open, n_opened), 4),
        "Stop_Given_Step4Plus_Pct": round(pct(n_stop, s4p_comp), 4),
        "Stop_Given_Step5_Pct": round(pct(n_stop, s5_comp), 4),
        "Realized_Balance_MaxDD_USD": round(max_dd_usd, 2),
        "Realized_Balance_MaxDD_Pct_100k": round(dd_pct_100k, 4),
        "Realized_Balance_MaxDD_RelPeak_Pct_100k": round(rel_dd_100k_pct, 4),
        "Realized_Balance_MaxDD_Pct_10k_Ref": round(dd_pct_10k, 4),
    }


def compute_drawdown_audit(run_code: str, m: pd.DataFrame, r34: pd.DataFrame, r35d: pd.DataFrame, final_bal_mt5: float) -> Dict[str, Any]:
    """Compute exact realized balance DD (chronological by CloseDT + EOT) and R34B observed equity DD lower bound."""
    comp = m[m["IsCensored"] == 0].sort_values(["CloseDT", "SetupID"]).copy()
    eot_pnl = round((final_bal_mt5 - INITIAL_CAPITAL_RESEARCH) - float(comp["FinalProfit"].sum()), 2)

    # Full realized balance curve (Completed + EOT)
    times = list(comp["CloseTime"].astype(str)) + ["2026.08.20 23:59:57 (EOT)"]
    pnls = list(comp["FinalProfit"].astype(float)) + [eot_pnl]
    bal = np.concatenate([[INITIAL_CAPITAL_RESEARCH], INITIAL_CAPITAL_RESEARCH + np.cumsum(pnls)])
    t_labels = ["2014.01.01 00:00:00 (START)"] + times

    peaks = np.maximum.accumulate(bal)
    dd_usd = peaks - bal
    trough_idx = int(np.argmax(dd_usd))
    peak_idx = int(np.argmax(bal[: trough_idx + 1]))
    max_bal_dd_usd = float(dd_usd[trough_idx])
    peak_bal = float(bal[peak_idx])
    trough_bal = float(bal[trough_idx])
    max_bal_dd_rel_pct_100k = 100.0 * max_bal_dd_usd / peak_bal
    min_bal_ever = float(bal.min())
    max_bal_ever = float(bal.max())
    net_mt5 = final_bal_mt5 - INITIAL_CAPITAL_RESEARCH
    rec_factor_mt5 = (net_mt5 / max_bal_dd_usd) if max_bal_dd_usd > 0 else float("nan")

    # R34B Observed Equity DD lower bound (sampled at EA events)
    r34_valid = r34.dropna(subset=["AccountEquity", "AccountBalance"]).copy()
    eq_vals = r34_valid["AccountEquity"].astype(float).to_numpy()
    eq_times = r34_valid["EventTime"].astype(str).to_numpy()
    eq_peaks = np.maximum.accumulate(eq_vals)
    eq_dd_usd = eq_peaks - eq_vals
    eq_trough_idx = int(np.argmax(eq_dd_usd))
    eq_peak_idx = int(np.argmax(eq_vals[: eq_trough_idx + 1]))
    max_eq_dd_usd = float(eq_dd_usd[eq_trough_idx])
    eq_peak_val = float(eq_vals[eq_peak_idx])
    eq_trough_val = float(eq_vals[eq_trough_idx])
    max_eq_dd_rel_pct_100k = 100.0 * max_eq_dd_usd / eq_peak_val
    min_eq_ever = float(eq_vals.min())

    # R35D worst single-setup floating loss & min margin level
    worst_setup_float = float(r35d["MinFloatingPricePlusSwap"].min())
    min_margin_pct = float(r35d.loc[r35d["MinAccountMarginLevelPct"] > 0, "MinAccountMarginLevelPct"].min())

    # Would a $10,000 fixed-lot account survive? (hypothetical arithmetic check only — NOT a new backtest)
    hyp_10k_min_bal = INITIAL_CAPITAL_HISTORICAL_REF + (min_bal_ever - INITIAL_CAPITAL_RESEARCH)
    hyp_10k_min_eq_lb = INITIAL_CAPITAL_HISTORICAL_REF + (min_eq_ever - INITIAL_CAPITAL_RESEARCH)

    return {
        "Run": run_code,
        "Research_Capital_USD": INITIAL_CAPITAL_RESEARCH,
        "MT5_Final_Balance_USD": round(final_bal_mt5, 2),
        "Completed_Net_PnL_USD": round(float(comp["FinalProfit"].sum()), 2),
        "EOT_Forced_Close_USD": round(eot_pnl, 2),
        "MT5_Net_PnL_USD": round(net_mt5, 2),
        "Reconciliation_Residual_USD": round((float(comp["FinalProfit"].sum()) + eot_pnl) - net_mt5, 6),
        "Realized_Bal_Peak_USD": round(peak_bal, 2),
        "Realized_Bal_Peak_Time": t_labels[peak_idx],
        "Realized_Bal_Trough_USD": round(trough_bal, 2),
        "Realized_Bal_Trough_Time": t_labels[trough_idx],
        "Realized_Bal_MaxDD_USD": round(max_bal_dd_usd, 2),
        "Realized_Bal_MaxDD_Pct_of_100k_Init": round(100.0 * max_bal_dd_usd / INITIAL_CAPITAL_RESEARCH, 4),
        "Realized_Bal_MaxDD_RelPeak_Pct_100k": round(max_bal_dd_rel_pct_100k, 4),
        "Realized_Bal_MaxDD_Pct_of_10k_Ref": round(100.0 * max_bal_dd_usd / INITIAL_CAPITAL_HISTORICAL_REF, 4),
        "Realized_Bal_RecoveryFactor_MT5": round(rec_factor_mt5, 4),
        "R34B_Obs_Equity_Rows": int(len(r34_valid)),
        "R34B_Obs_Equity_Peak_USD": round(eq_peak_val, 2),
        "R34B_Obs_Equity_Peak_Time": str(eq_times[eq_peak_idx]),
        "R34B_Obs_Equity_Trough_USD": round(eq_trough_val, 2),
        "R34B_Obs_Equity_Trough_Time": str(eq_times[eq_trough_idx]),
        "R34B_Obs_Equity_MaxDD_LB_USD": round(max_eq_dd_usd, 2),
        "R34B_Obs_Equity_MaxDD_LB_Pct_of_100k_Init": round(100.0 * max_eq_dd_usd / INITIAL_CAPITAL_RESEARCH, 4),
        "R34B_Obs_Equity_MaxDD_LB_RelPeak_Pct_100k": round(max_eq_dd_rel_pct_100k, 4),
        "R34B_Obs_Equity_MaxDD_LB_Pct_of_10k_Ref": round(100.0 * max_eq_dd_usd / INITIAL_CAPITAL_HISTORICAL_REF, 4),
        "R35D_Worst_Single_Setup_Floating_USD": round(worst_setup_float, 2),
        "R35D_Min_Margin_Level_Pct_100k": round(min_margin_pct, 2),
        "Hypothetical_10k_Min_Realized_Bal_USD": round(hyp_10k_min_bal, 2),
        "Hypothetical_10k_Min_Obs_Equity_LB_USD": round(hyp_10k_min_eq_lb, 2),
        "MT5_HTML_XML_Maximal_Equity_DD_Status": "MISSING_UNPROVABLE_NO_TESTER_REPORT_IN_ARCHIVES",
    }


def main() -> None:
    ident = json.loads((RES_DIR / "01_fourway_archive_crc32_and_identity.json").read_text(encoding="utf-8"))

    core_rows: List[Dict[str, Any]] = []
    step_rows: List[Dict[str, Any]] = []
    annual_rows: List[Dict[str, Any]] = []
    period_rows: List[Dict[str, Any]] = []
    dd_rows: List[Dict[str, Any]] = []
    full_json: Dict[str, Any] = {"runs": {}, "reconciliation_all_zero": True}

    for run_code in RUN_ORDER:
        tbls = load_run_tables(run_code)
        sg, m, r34, r35d = tbls["sg"], tbls["m"], tbls["r34"], tbls["r35d"]
        final_bal_mt5 = float(ident["journals"][run_code]["journal_final_balance_usd"])

        # Signal funnel (Task 2 & 11)
        total_signals = int(len(sg))
        n_bypassed = int((sg["ConcurrencyStatus"] == "SAME_DIRECTION_SETUP_ACTIVE").sum())
        n_available = int((sg["ConcurrencyStatus"] == "AVAILABLE").sum())
        n_rejected = int((sg["GateDecision"] == "REJECT_FILTER").sum())
        n_allowed = int(sg["GateDecision"].isin(["ALLOW", "PASS_OFF"]).sum())
        n_exec_failed = int((sg["ExecutionStatus"] == "EXECUTION_FAILED").sum())
        n_opened = int((sg["ExecutionStatus"] == "OPENED").sum())
        assert total_signals == 7637
        assert n_bypassed + n_available == total_signals
        assert n_rejected + n_allowed == n_available
        assert n_opened + n_exec_failed == n_allowed

        comp_net = float(m.loc[m["IsCensored"] == 0, "FinalProfit"].sum())
        eot_forced_pnl = round((final_bal_mt5 - INITIAL_CAPITAL_RESEARCH) - comp_net, 2)
        assert abs(eot_forced_pnl - (-151.41)) < 1e-6, f"{run_code}: unexpected EOT forced close {eot_forced_pnl}"

        # Overall metrics
        met = compute_subset_metrics(m, eot_forced_pnl=eot_forced_pnl, include_eot_in_mt5=True)
        dd_info = compute_drawdown_audit(run_code, m, r34, r35d, final_bal_mt5)
        dd_rows.append(dd_info)
        if abs(dd_info["Reconciliation_Residual_USD"]) > 1e-6:
            full_json["reconciliation_all_zero"] = False

        row = {
            "Run": run_code,
            "Run_Label": RUN_LABELS[run_code],
            "Archive": ident["archives"][run_code]["folder"],
            "EX5_Bytes": ident["journals"][run_code]["ex5_bytes"],
            "Total_Raw_Signals": total_signals,
            "Concurrency_Bypassed": n_bypassed,
            "Available_At_Gate": n_available,
            "Filter_Rejected": n_rejected,
            "Filter_Reject_Rate_Of_Avail_Pct": round(100.0 * n_rejected / n_available, 4),
            "Gate_Allowed": n_allowed,
            "Execution_Failed": n_exec_failed,
            **met,
            "MT5_Final_Balance_USD": dd_info["MT5_Final_Balance_USD"],
            "R34B_Obs_Equity_MaxDD_LB_USD": dd_info["R34B_Obs_Equity_MaxDD_LB_USD"],
            "R34B_Obs_Equity_MaxDD_LB_Pct_100k": dd_info["R34B_Obs_Equity_MaxDD_LB_Pct_of_100k_Init"],
            "R34B_Obs_Equity_MaxDD_LB_Pct_10k_Ref": dd_info["R34B_Obs_Equity_MaxDD_LB_Pct_of_10k_Ref"],
            "Realized_Bal_RecoveryFactor_MT5": dd_info["Realized_Bal_RecoveryFactor_MT5"],
            "Reconciliation_Residual_USD": dd_info["Reconciliation_Residual_USD"],
        }
        core_rows.append(row)
        full_json["runs"][run_code] = {"core": row, "drawdown": dd_info}

        # Detailed per-MaxStep breakdown (Task 3)
        comp = m[m["IsCensored"] == 0]
        n_comp = len(comp)
        for st in [1, 2, 3, 4, 5]:
            sub = comp[comp["MaxStep"] == st]
            sub_open = m[m["MaxStep"] == st]
            n_st = int(len(sub))
            n_st_tp = int((sub["FinalEvent"] == "TP").sum())
            n_st_stop = int((sub["FinalEvent"] == "STOP").sum())
            st_pnl = float(sub["FinalProfit"].sum())
            st_tp_pnl = float(sub.loc[sub["FinalEvent"] == "TP", "FinalProfit"].sum())
            st_stop_pnl = float(sub.loc[sub["FinalEvent"] == "STOP", "FinalProfit"].sum())
            step_rows.append({
                "Run": run_code,
                "MaxStep": st,
                "Opened_Count": int(len(sub_open)),
                "Completed_Count": n_st,
                "Censored_Count": int(len(sub_open) - n_st),
                "Share_Of_Completed_Pct": round(100.0 * n_st / n_comp, 4),
                "TP_Count": n_st_tp,
                "STOP_Count": n_st_stop,
                "Stop_Rate_Within_MaxStep_Pct": round(100.0 * n_st_stop / n_st, 4) if n_st else 0.0,
                "Net_PnL_USD": round(st_pnl, 2),
                "TP_PnL_USD": round(st_tp_pnl, 2),
                "STOP_PnL_USD": round(st_stop_pnl, 2),
                "Avg_PnL_Per_Setup_USD": round(st_pnl / n_st, 4) if n_st else 0.0,
            })

        # Annual breakdown 2014-2026 (Task 5) — grouped by Signal Decision Year (standard entry cohort)
        for yr in range(2014, 2027):
            sub_yr = m[m["Year"] == yr]
            sg_yr = sg[pd.to_datetime(sg["DecisionTime"], format="%Y.%m.%d %H:%M:%S").dt.year == yr]
            yr_met = compute_subset_metrics(sub_yr, eot_forced_pnl=eot_forced_pnl, include_eot_in_mt5=(yr == 2026))
            annual_rows.append({
                "Year": yr,
                "Run": run_code,
                "Raw_Signals": int(len(sg_yr)),
                "Concurrency_Bypassed": int((sg_yr["ConcurrencyStatus"] == "SAME_DIRECTION_SETUP_ACTIVE").sum()),
                "Filter_Rejected": int((sg_yr["GateDecision"] == "REJECT_FILTER").sum()),
                "Execution_Failed": int((sg_yr["ExecutionStatus"] == "EXECUTION_FAILED").sum()),
                **yr_met,
            })

        # Period splits: 2014-2025 vs 2026, and Pre vs Post 2026.02.02 (Task 5)
        splits = [
            ("2014_2025", m["Year"] <= 2025, False),
            ("2026_YTD", m["Year"] == 2026, True),
            ("PRE_2026_02_02", m["DecisionDT"] < pd.Timestamp("2026-02-02 00:00:00"), False),
            ("POST_2026_02_02", m["DecisionDT"] >= pd.Timestamp("2026-02-02 00:00:00"), True),
            ("2026_JAN_PRE_0202", (m["Year"] == 2026) & (m["DecisionDT"] < pd.Timestamp("2026-02-02 00:00:00")), False),
            ("FULL_2014_2026", pd.Series(True, index=m.index), True),
        ]
        for sp_name, mask, inc_eot in splits:
            sp_met = compute_subset_metrics(m[mask], eot_forced_pnl=eot_forced_pnl, include_eot_in_mt5=inc_eot)
            period_rows.append({"Period": sp_name, "Run": run_code, **sp_met})

    # Verify annual sum reconciliation == overall completed Net PnL & counts ($0.00!)
    df_core = pd.DataFrame(core_rows)
    df_step = pd.DataFrame(step_rows)
    df_ann = pd.DataFrame(annual_rows).sort_values(["Year", "Run"]).reset_index(drop=True)
    df_per = pd.DataFrame(period_rows)
    df_dd = pd.DataFrame(dd_rows)

    for run_code in RUN_ORDER:
        ann_sum = float(df_ann.loc[df_ann["Run"] == run_code, "Net_PnL_Completed_USD"].sum())
        core_net = float(df_core.loc[df_core["Run"] == run_code, "Net_PnL_Completed_USD"].iloc[0])
        assert abs(ann_sum - core_net) < 0.02, f"{run_code}: annual sum {ann_sum} vs core {core_net}"

    # Write outputs
    df_core.to_csv(RES_DIR / "02_core_metrics_fourway.csv", index=False)
    df_step.to_csv(RES_DIR / "02_step_progression_fourway.csv", index=False)
    df_ann.to_csv(OUT_DIR / "FAM_Phase_5_1_Annual_Comparison.csv", index=False)
    df_per.to_csv(RES_DIR / "02_period_splits_fourway.csv", index=False)
    df_dd.to_csv(RES_DIR / "02_drawdown_and_capital_audit.csv", index=False)
    (RES_DIR / "02_core_metrics_and_denominators.json").write_text(
        json.dumps(full_json, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Print executive console summary
    print("=" * 110)
    print("[02] FOUR-WAY CORE METRICS (UNIFORM DENOMINATORS — $0.00 RECONCILED)")
    print("=" * 110)
    disp_cols = [
        "Run", "Opened", "Completed", "Censored_EOT", "Execution_Failed", "TP", "STOP",
        "Stop_Rate_Completed_Pct", "Step4Plus_Rate_Comp_Pct", "Step5_Rate_Comp_Pct",
        "Net_PnL_Completed_USD", "PF_Completed", "Net_PnL_MT5_Total_USD", "PF_MT5_Total",
        "Avg_Win_Sign_USD", "Avg_Loss_Sign_USD", "Realized_Balance_MaxDD_USD", "R34B_Obs_Equity_MaxDD_LB_USD",
    ]
    print(df_core[disp_cols].to_string(index=False))
    print("\n[02] PERIOD SPLITS (2014-2025 vs 2026 & PRE/POST 2026.02.02):")
    p_cols = ["Period", "Run", "Completed", "TP", "STOP", "Stop_Rate_Completed_Pct", "Step4Plus_Rate_Comp_Pct", "Net_PnL_Completed_USD", "PF_Completed", "Net_PnL_MT5_Total_USD"]
    print(df_per[p_cols].to_string(index=False))
    print("\n[02] DRAWDOWN & CAPITAL AUDIT ($100k Research vs $10k Historical Ref):")
    dd_cols = ["Run", "Realized_Bal_MaxDD_USD", "Realized_Bal_MaxDD_Pct_of_100k_Init", "Realized_Bal_MaxDD_Pct_of_10k_Ref", "R34B_Obs_Equity_MaxDD_LB_USD", "R34B_Obs_Equity_MaxDD_LB_Pct_of_100k_Init", "R34B_Obs_Equity_MaxDD_LB_Pct_of_10k_Ref", "Hypothetical_10k_Min_Realized_Bal_USD", "Hypothetical_10k_Min_Obs_Equity_LB_USD"]
    print(df_dd[dd_cols].to_string(index=False))
    print("[02] DONE.")


if __name__ == "__main__":
    main()
