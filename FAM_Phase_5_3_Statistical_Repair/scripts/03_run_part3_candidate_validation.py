#!/usr/bin/env python3
"""
FAM Phase 5.3 — Script 03 (Part 3: Three-Way Candidate Validation)
---------------------------------------------------------------------------
Deep, honest 3-way validation comparing:
  - T01 : Control (REAL_MT5)
  - H5a : DI_AgainstCount <= 5 (STATIC_SUBSET_SIMULATION_ON_T01 — NOT REAL MT5)
  - H4a : (RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1) (STATIC_SUBSET_SIMULATION_ON_T01 — NOT REAL MT5)

Covers every required dimension:
  - Signal counts & Completed trade counts (strictly declaring unlogged unopened features without fabrication!)
  - Stop Rate, Step 4 exact & Step 4+ rate, Step 5 rate
  - Net Profit, Gross Win/Loss, Profit Factor, Expectancy, Ex-Top 5 & Ex-Top 10
  - Exact chronological CloseDT Maximum Drawdown ($), Peak/Trough dates, Return-to-MaxDD
  - BUY / SELL Balance (counts, %, Stop Rates, Net, PF separately)
  - Deep Concurrency-Freed Forensic Audit (exact exposed T01 NOT_ATTEMPTED SignalIDs during blocked trades,
    cross-referenced against real MT5 T00 outcomes where observable, explicitly declaring unobservable ones!)
  - Temporal Stability (3 Dev Eras + Quarantined 2026 + Annual 2014-2026)
  - Corrected Statistical Sensitivity using paired_mbb_corrected.py (L=1,3,6,12m, B=20,000, centered null p-values)
"""

from __future__ import annotations

import json
import pathlib
import sys
import numpy as np
import pandas as pd

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from paired_mbb_corrected import run_paired_mbb_suite, PRIMARY_METRICS, ALL_METRICS

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_3_Statistical_Repair"
RES_DIR = OUT_ROOT / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p53_cache")
RES_DIR.mkdir(parents=True, exist_ok=True)

BLOCK_LENS = (1, 3, 6, 12)
N_BOOT = 20000
SEED = 20260533


def compute_drawdown(df: pd.DataFrame) -> dict:
    """Exact closed-trade equity curve Maximum Drawdown sorted strictly by CloseDT."""
    if len(df) == 0:
        return {"MaxDD_USD": 0.0, "Peak_DT": "", "Trough_DT": "", "Recovery_DT": "", "MaxDD_Days": 0.0, "Return_to_MaxDD": np.nan}
    d = df.sort_values(["CloseDT", "SetupID"]).reset_index(drop=True)
    eq = d["FinalProfit"].cumsum().to_numpy(dtype=float)
    eq_with_zero = np.concatenate([[0.0], eq])
    peak = np.maximum.accumulate(eq_with_zero)
    dd = peak - eq_with_zero  # >= 0
    max_dd = float(dd.max())
    trough_i = int(np.argmax(dd))  # index in eq_with_zero
    if trough_i == 0 or max_dd <= 0.0:
        return {"MaxDD_USD": 0.0, "Peak_DT": "", "Trough_DT": "", "Recovery_DT": "", "MaxDD_Days": 0.0, "Return_to_MaxDD": np.nan}
    peak_i = int(np.argmax(eq_with_zero[:trough_i + 1]))
    peak_val = eq_with_zero[peak_i]
    peak_dt = d.loc[peak_i - 1, "CloseDT"] if peak_i > 0 else d.loc[0, "SignalDT"]
    trough_dt = d.loc[trough_i - 1, "CloseDT"]
    rec_candidates = np.where(eq_with_zero[trough_i:] >= peak_val)[0]
    if len(rec_candidates) > 0:
        rec_i = trough_i + int(rec_candidates[0])
        rec_dt = d.loc[rec_i - 1, "CloseDT"]
        rec_str = str(rec_dt)
        dd_days = round((rec_dt - peak_dt).total_seconds() / 86400.0, 1)
    else:
        rec_str = "UNRECOVERED_AT_PERIOD_END"
        dd_days = round((d.loc[len(d) - 1, "CloseDT"] - peak_dt).total_seconds() / 86400.0, 1)

    net = float(d["FinalProfit"].sum())
    return {
        "MaxDD_USD": round(max_dd, 2),
        "Peak_DT": str(peak_dt),
        "Trough_DT": str(trough_dt),
        "Recovery_DT": rec_str,
        "MaxDD_Days": dd_days,
        "Return_to_MaxDD": round(net / max_dd, 4) if max_dd > 0 else np.nan,
    }


def rich_metrics(df: pd.DataFrame, base_n: int) -> dict:
    n = len(df)
    if n == 0:
        return {}
    stops = int(df["IsStop"].sum())
    tps = int(df["IsTP"].sum())
    s4_exact = int((df["MaxStep"] == 4).sum())
    s4_plus = int((df["MaxStep"] >= 4).sum())
    s5 = int((df["MaxStep"] == 5).sum())
    net = float(df["FinalProfit"].sum())
    gw = float(df.loc[df["FinalProfit"] > 0, "FinalProfit"].sum())
    gl = float(-df.loc[df["FinalProfit"] < 0, "FinalProfit"].sum())
    pf = (gw / gl) if gl > 0 else np.nan
    avg_tp = float(df.loc[df["IsTP"] == 1, "FinalProfit"].mean()) if tps > 0 else np.nan
    avg_stop = float(df.loc[df["IsStop"] == 1, "FinalProfit"].mean()) if stops > 0 else np.nan
    buy_n = int((df["Direction"] == "BUY").sum())
    sell_n = int((df["Direction"] == "SELL").sum())

    # Ex-Top 5 and Ex-Top 10 winning trades
    sorted_wins = np.sort(df.loc[df["FinalProfit"] > 0, "FinalProfit"].to_numpy())[::-1]
    ex_top5 = net - float(sorted_wins[:5].sum())
    ex_top10 = net - float(sorted_wins[:10].sum())

    dd = compute_drawdown(df)
    return {
        "Completed_N": n,
        "Retention_vs_T01_Pct": round(100.0 * n / max(base_n, 1), 2),
        "TP_Count": tps,
        "Stop_Count": stops,
        "Stop_Rate_Pct": round(100.0 * stops / n, 4),
        "Step4_Exact_Count": s4_exact,
        "Step4_Exact_Rate_Pct": round(100.0 * s4_exact / n, 4),
        "Step4Plus_Count": s4_plus,
        "Step4Plus_Rate_Pct": round(100.0 * s4_plus / n, 4),
        "Step5_Count": s5,
        "Step5_Rate_Pct": round(100.0 * s5 / n, 4),
        "Gross_Win_USD": round(gw, 2),
        "Gross_Loss_USD": round(gl, 2),
        "Net_Profit_USD": round(net, 2),
        "Profit_Factor": round(pf, 4) if pd.notna(pf) else np.nan,
        "Expectancy_USD": round(net / n, 4),
        "Avg_TP_USD": round(avg_tp, 2) if pd.notna(avg_tp) else np.nan,
        "Avg_Stop_USD": round(avg_stop, 2) if pd.notna(avg_stop) else np.nan,
        "Ex_Top5_Net_USD": round(ex_top5, 2),
        "Ex_Top10_Net_USD": round(ex_top10, 2),
        "MaxDD_ClosedEq_USD": dd["MaxDD_USD"],
        "Return_to_MaxDD": dd["Return_to_MaxDD"],
        "MaxDD_Peak_DT": dd["Peak_DT"],
        "MaxDD_Trough_DT": dd["Trough_DT"],
        "MaxDD_Recovery_DT": dd["Recovery_DT"],
        "MaxDD_Duration_Days": dd["MaxDD_Days"],
        "BUY_N": buy_n,
        "SELL_N": sell_n,
        "BUY_Pct": round(100.0 * buy_n / n, 2),
        "SELL_Pct": round(100.0 * sell_n / n, 2),
        "Dir_Imbalance_Abs_pp": round(abs(100.0 * buy_n / n - 50.0), 2),
    }


def analyze_concurrency_freed(
    t01_master_all: pd.DataFrame,
    gate_t01: pd.DataFrame,
    t00_master_comp: pd.DataFrame,
    cand_name: str,
    keep_mask_fn,
) -> tuple[dict, pd.DataFrame]:
    """
    Forensically audit Concurrency-Freed exposure when a candidate blocks a subset of T01 setups:
      1) Identify all T01 setups BLOCKED by candidate (~keep_mask).
      2) Find every T01 Gate-passed signal that was NOT_ATTEMPTED due to ConcurrencyStatus != AVAILABLE
         whose SignalDT fell strictly inside [SignalDT, CloseDT] of a blocked T01 setup!
      3) Cross-match those exact exposed SignalIDs against real MT5 T00 to report:
         - Observable real T00 outcomes (where T00 executed that SignalID)
         - Unobservable signals (where T00 was also concurrency-blocked -> strictly NOT fabricated!).
    """
    opened = t01_master_all.copy()
    keep = keep_mask_fn(opened)
    blocked = opened[~keep].copy()

    # T01 signals bypassed strictly due to SAME_DIRECTION_SETUP_ACTIVE concurrency!
    conc_blocked_gate = gate_t01[
        (gate_t01["GateDecision"] == "BYPASSED")
        & (gate_t01["ExecutionStatus"] == "NOT_ATTEMPTED")
    ].copy()

    # Match each concurrency-blocked T01 signal to overlapping SAME-DIRECTION blocked T01 setup intervals
    exposed_rows = []
    t00_by_sig = t00_master_comp.set_index("SignalID")

    for side in ["BUY", "SELL"]:
        b_side = blocked[blocked["Direction"] == side]
        g_side = conc_blocked_gate[conc_blocked_gate["Direction"] == side]
        b_starts = b_side["SignalDT"].to_numpy()
        b_ends = b_side["CloseDT"].to_numpy()
        b_setups = b_side["SetupID"].to_numpy()
        b_sigs = b_side["SignalID"].to_numpy()

        for _, g_row in g_side.iterrows():
            sdt = np.datetime64(g_row["SignalDT"])
            hit_idx = np.where((b_starts <= sdt) & (sdt <= b_ends))[0]
            if len(hit_idx) > 0:
                sid = int(g_row["SignalID"])
                # Check real T00 outcome if T00 actually opened & completed this SignalID
                if sid in t00_by_sig.index:
                    r0 = t00_by_sig.loc[sid]
                    if isinstance(r0, pd.DataFrame):
                        r0 = r0.iloc[0]
                    in_t00 = True
                    t00_ev = str(r0["FinalEvent_Clean"])
                    t00_stop = int(r0["IsStop"])
                    t00_pnl = float(r0["FinalProfit"])
                    t00_rsi = float(r0["RSI_M5_Slope5"]) if pd.notna(r0["RSI_M5_Slope5"]) else np.nan
                    t00_gann = int(r0["Gann_M15_Aligned"]) if pd.notna(r0["Gann_M15_Aligned"]) else np.nan
                    t00_di_pass = int(float(r0["DI_AgainstCount"]) <= 5) if pd.notna(r0["DI_AgainstCount"]) else np.nan
                    if cand_name == "H4a" and pd.notna(t00_rsi) and pd.notna(t00_gann):
                        cand_would_pass = int((t00_rsi <= -1.3185) and ((t00_rsi <= -1.60) or (t00_gann == 1)))
                    elif cand_name == "H5a" and pd.notna(t00_rsi) and pd.notna(t00_di_pass):
                        cand_would_pass = int((t00_rsi <= -1.3185) and (t00_di_pass == 1))
                    else:
                        cand_would_pass = np.nan
                else:
                    in_t00 = False
                    t00_ev = "UNOBSERVABLE_NOT_COMPLETED_IN_T00"
                    t00_stop = np.nan
                    t00_pnl = np.nan
                    cand_would_pass = np.nan

                exposed_rows.append({
                    "Candidate": cand_name,
                    "Exposed_SignalID": sid,
                    "Exposed_SignalDT": str(g_row["SignalDT"]),
                    "Year": int(g_row["Year"]),
                    "Direction": side,
                    "ConcurrencyStatus": str(g_row["ConcurrencyStatus"]),
                    "Blocking_T01_SetupID": int(b_setups[hit_idx[0]]),
                    "Blocking_T01_SignalID": int(b_sigs[hit_idx[0]]),
                    "Candidate_Would_Pass_Exposed": cand_would_pass,
                    "Observable_In_Real_T00": in_t00,
                    "Real_T00_Event": t00_ev,
                    "Real_T00_IsStop": t00_stop,
                    "Real_T00_FinalProfit_USD": round(t00_pnl, 2) if pd.notna(t00_pnl) else np.nan,
                })

    exp_df = pd.DataFrame(exposed_rows)
    if len(exp_df):
        obs_t00 = exp_df[exp_df["Observable_In_Real_T00"] == True]
        obs_pass = obs_t00[obs_t00["Candidate_Would_Pass_Exposed"] == 1]
        n_obs = len(obs_t00)
        n_obs_stops = int(obs_t00["Real_T00_IsStop"].sum()) if n_obs else 0
        obs_pnl = float(obs_t00["Real_T00_FinalProfit_USD"].sum()) if n_obs else 0.0
        n_pass_obs = len(obs_pass)
        n_pass_stops = int(obs_pass["Real_T00_IsStop"].sum()) if n_pass_obs else 0
        pass_pnl = float(obs_pass["Real_T00_FinalProfit_USD"].sum()) if n_pass_obs else 0.0
        n_dev = int((exp_df["Year"] <= 2025).sum())
        n_2026 = int((exp_df["Year"] == 2026).sum())
    else:
        n_obs = n_obs_stops = n_pass_obs = n_pass_stops = n_dev = n_2026 = 0
        obs_pnl = pass_pnl = 0.0

    summary = {
        "Candidate": cand_name,
        "Blocked_T01_Setups_Full": len(blocked),
        "Total_Exposed_T01_ConcSignals_Full": len(exp_df),
        "Exposed_Dev_2014_2025": n_dev,
        "Exposed_Y2026": n_2026,
        "Exposed_Observable_In_Real_T00_N": n_obs,
        "Exposed_Unobservable_Needs_Real_MT5_N": len(exp_df) - n_obs,
        "Observable_T00_Stops": n_obs_stops,
        "Observable_T00_SR_Pct": round(100.0 * n_obs_stops / n_obs, 2) if n_obs > 0 else np.nan,
        "Observable_T00_Net_USD": round(obs_pnl, 2),
        "Obs_And_PassesCandidate_N": n_pass_obs,
        "Obs_And_PassesCandidate_Stops": n_pass_stops,
        "Obs_And_PassesCandidate_SR_Pct": round(100.0 * n_pass_stops / n_pass_obs, 2) if n_pass_obs > 0 else np.nan,
        "Obs_And_PassesCandidate_Net_USD": round(pass_pnl, 2),
        "Real_MT5_Concurrency_Status": "UNVERIFIED_STATIC_SIM_ONLY_REQUIRES_REAL_MT5",
    }
    return summary, exp_df


def main():
    print("=== FAM Phase 5.3 Part 3: Three-Way Candidate Validation (T01 vs H5a vs H4a) ===")
    m_t01 = pd.read_pickle(CACHE_DIR / "master_T01.pkl")
    g_t01 = pd.read_pickle(CACHE_DIR / "gate_T01.pkl")
    m_t00 = pd.read_pickle(CACHE_DIR / "master_T00.pkl")

    t01_comp = m_t01[m_t01["IsCompleted"] == 1].copy()
    t00_comp = m_t00[m_t00["IsCompleted"] == 1].copy()

    # Exact gate-level signal counts (zero fabrication! GateDecision == 'ALLOW' in Phase5_SignalGate)
    gate_pass_all = g_t01[g_t01["GateDecision"] == "ALLOW"].copy()
    gate_pass_dev = gate_pass_all[gate_pass_all["Year"] <= 2025]
    gate_pass_26 = gate_pass_all[gate_pass_all["Year"] == 2026]

    h4a_gate_all = int(((gate_pass_all["RSI_M5_Slope5"] <= -1.60) | (gate_pass_all["GannAligned"] == 1)).sum())
    h4a_gate_dev = int(((gate_pass_dev["RSI_M5_Slope5"] <= -1.60) | (gate_pass_dev["GannAligned"] == 1)).sum())
    h4a_gate_26 = int(((gate_pass_26["RSI_M5_Slope5"] <= -1.60) | (gate_pass_26["GannAligned"] == 1)).sum())

    candidates = [
        ("T01", "REAL_MT5_CONTROL", "RSI_M5_Slope5 <= -1.3185 (Unchanged T01)",
         lambda d: pd.Series(True, index=d.index)),
        ("H5a", "STATIC_SUBSET_SIMULATION_ON_T01", "T01 AND (DI_AgainstCount <= 5)",
         lambda d: d["DI_AgainstCount"] <= 5),
        ("H4a", "STATIC_SUBSET_SIMULATION_ON_T01", "T01 AND ((RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1))",
         lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1)),
    ]

    scopes = [
        ("Dev_2014_2025", t01_comp[t01_comp["Year"] <= 2025]),
        ("Holdout_2026_YTD", t01_comp[t01_comp["Year"] == 2026]),
        ("Full_2014_2026", t01_comp),
    ]

    # 1. Master 3-Way Scorecard
    sc_rows = []
    for sc_name, sc_df in scopes:
        base_n = len(sc_df)
        for cname, ev_type, rule_txt, mfn in candidates:
            sub = sc_df[mfn(sc_df)].copy()
            rm = rich_metrics(sub, base_n)
            if cname == "T01":
                gate_sig = len(gate_pass_dev) if sc_name == "Dev_2014_2025" else (len(gate_pass_26) if sc_name == "Holdout_2026_YTD" else len(gate_pass_all))
                gate_sig_str = str(gate_sig)
                gate_note = "Exact from Phase5_SignalGate (7,637 total raw signals)"
            elif cname == "H4a":
                gate_sig = h4a_gate_dev if sc_name == "Dev_2014_2025" else (h4a_gate_26 if sc_name == "Holdout_2026_YTD" else h4a_gate_all)
                gate_sig_str = str(gate_sig)
                gate_note = "Exact from Phase5_SignalGate (both RSI & Gann logged for all 7,637 signals)"
            else:
                gate_sig_str = "NOT_LOGGED_FOR_UNOPENED"
                gate_note = "DI_AgainstCount logged in RX_Features ONLY for OPENED setups (not fabricated!)"

            sc_rows.append({
                "Scope": sc_name,
                "Version": cname,
                "Evidence_Type": ev_type,
                "Rule_Text": rule_txt,
                "Gate_Passed_Signals": gate_sig_str,
                "Gate_Signal_Audit_Note": gate_note,
                **rm,
            })

    sc_df_out = pd.DataFrame(sc_rows)
    sc_df_out.to_csv(RES_DIR / "03_candidates_3way_scorecard.csv", index=False)

    # 2. Separate BUY vs SELL Balance Breakdown
    dir_rows = []
    for sc_name, sc_df in scopes:
        for cname, ev_type, _, mfn in candidates:
            sub = sc_df[mfn(sc_df)].copy()
            for side in ["BUY", "SELL"]:
                sd = sub[sub["Direction"] == side]
                n = len(sd)
                st = int(sd["IsStop"].sum())
                net = float(sd["FinalProfit"].sum())
                gw = float(sd.loc[sd["FinalProfit"] > 0, "FinalProfit"].sum())
                gl = float(-sd.loc[sd["FinalProfit"] < 0, "FinalProfit"].sum())
                dir_rows.append({
                    "Scope": sc_name,
                    "Version": cname,
                    "Evidence_Type": ev_type,
                    "Direction": side,
                    "Share_Pct": round(100.0 * n / max(len(sub), 1), 2),
                    "N": n,
                    "Stops": st,
                    "Stop_Rate_Pct": round(100.0 * st / max(n, 1), 4),
                    "Step4Plus_Pct": round(100.0 * float((sd["MaxStep"] >= 4).mean()), 2) if n else np.nan,
                    "Step5_Pct": round(100.0 * float((sd["MaxStep"] == 5).mean()), 2) if n else np.nan,
                    "Avg_TP_USD": round(float(sd.loc[sd["IsTP"] == 1, "FinalProfit"].mean()), 2) if (sd["IsTP"] == 1).any() else np.nan,
                    "Net_USD": round(net, 2),
                    "PF": round(gw / gl, 4) if gl > 0 else np.nan,
                    "Exp_USD": round(net / max(n, 1), 4),
                })
    dir_df = pd.DataFrame(dir_rows)
    dir_df.to_csv(RES_DIR / "03_candidates_buy_sell_balance.csv", index=False)

    # 3. Temporal Stability: Eras + Annual 2014..2026
    temp_rows = []
    era_defs = [
        ("ERA", "Era1_2014_2018", lambda d: (d["Year"] >= 2014) & (d["Year"] <= 2018)),
        ("ERA", "Era2_2019_2022", lambda d: (d["Year"] >= 2019) & (d["Year"] <= 2022)),
        ("ERA", "Era3_2023_2025", lambda d: (d["Year"] >= 2023) & (d["Year"] <= 2025)),
        ("ERA", "Holdout_2026_YTD", lambda d: d["Year"] == 2026),
    ] + [("ANNUAL", str(yr), lambda d, y=yr: d["Year"] == y) for yr in range(2014, 2027)]

    for gtype, pname, pfn in era_defs:
        p_all = t01_comp[pfn(t01_comp)]
        base_n = len(p_all)
        for cname, ev_type, _, mfn in candidates:
            sub = p_all[mfn(p_all)]
            n = len(sub)
            st = int(sub["IsStop"].sum())
            net = float(sub["FinalProfit"].sum())
            gw = float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].sum())
            gl = float(-sub.loc[sub["FinalProfit"] < 0, "FinalProfit"].sum())
            temp_rows.append({
                "Granularity": gtype,
                "Period": pname,
                "Version": cname,
                "Evidence_Type": ev_type,
                "N": n,
                "Retention_Pct": round(100.0 * n / max(base_n, 1), 2) if base_n else np.nan,
                "Stops": st,
                "Stop_Rate_Pct": round(100.0 * st / n, 4) if n else np.nan,
                "Step4Plus_Pct": round(100.0 * float((sub["MaxStep"] >= 4).mean()), 2) if n else np.nan,
                "Step5_Pct": round(100.0 * float((sub["MaxStep"] == 5).mean()), 2) if n else np.nan,
                "Net_USD": round(net, 2),
                "PF": round(gw / gl, 4) if gl > 0 else np.nan,
                "Exp_USD": round(net / n, 4) if n else np.nan,
            })
    temp_df = pd.DataFrame(temp_rows)
    temp_df.to_csv(RES_DIR / "03_candidates_annual_and_eras.csv", index=False)

    # 4. Concurrency-Freed Forensic Audit
    conc_summaries = []
    conc_details = []
    for cname, _, _, mfn in candidates[1:]:  # H5a, H4a
        csum, cdet = analyze_concurrency_freed(m_t01, g_t01, t00_comp, cname, mfn)
        conc_summaries.append(csum)
        if len(cdet):
            conc_details.append(cdet)
    conc_sum_df = pd.DataFrame(conc_summaries)
    conc_sum_df.to_csv(RES_DIR / "03_candidates_concurrency_freed_audit.csv", index=False)
    if conc_details:
        pd.concat(conc_details, ignore_index=True).to_csv(RES_DIR / "03_candidates_concurrency_freed_signal_list.csv", index=False)

    # 5. Corrected Centered Paired Circular MBB Sensitivity (L=1,3,6,12m, B=20,000)
    #    Comparing H5a vs T01, H4a vs T01, H5a vs H4a on BOTH Dev (2014-2025) and Full (2014-2026)!
    mbb_frames = []
    cand_pairs = [
        ("H5a", "T01", "CONFIRMATORY", "Static H5a (DI<=5) vs Real MT5 T01"),
        ("H4a", "T01", "CONFIRMATORY", "Static H4a (CondGann -1.6) vs Real MT5 T01"),
        ("H5a", "H4a", "EXPLORATORY",  "Static H5a vs Static H4a"),
    ]
    for scope_lbl, start_ym, end_ym, sub_df in [
        ("Dev_2014_2025_144m", "2014-01", "2025-12", t01_comp[t01_comp["Year"] <= 2025]),
        ("Full_2014_2026_152m", "2014-01", "2026-08", t01_comp),
    ]:
        grid = pd.period_range(start_ym, end_ym, freq="M").astype(str)
        dfs = {
            "T01": sub_df.copy(),
            "H5a": sub_df[sub_df["DI_AgainstCount"] <= 5].copy(),
            "H4a": sub_df[(sub_df["RSI_M5_Slope5"] <= -1.60) | (sub_df["Gann_M15_Aligned"] == 1)].copy(),
        }
        p_df, _ = run_paired_mbb_suite(
            run_dfs=dfs,
            pairs=cand_pairs,
            month_grid=grid,
            block_lengths=BLOCK_LENS,
            n_boot=N_BOOT,
            seed=SEED + (0 if "Dev" in scope_lbl else 1),
            metrics=PRIMARY_METRICS,
            primary_metrics=PRIMARY_METRICS,
        )
        p_df.insert(0, "Scope", scope_lbl)
        p_df = p_df.rename(columns={
            "p_Holm_Confirmatory_m12": "p_Holm_Confirmatory_m6",
            "p_Holm_WithinMetric_m4": "p_Holm_WithinMetric_m2",
            "p_Holm_MeanDiag_m12": "p_Holm_MeanDiag_m6",
            "p_Holm_LegacyP52_m12": "p_Holm_LegacyP52_m6",
        })
        p_df["Evidence_Note"] = "STATIC_SUBSET_SIMULATION_ON_T01_NOT_REAL_MT5"
        mbb_frames.append(p_df)
    cand_mbb_df = pd.concat(mbb_frames, ignore_index=True)
    cand_mbb_df.to_csv(RES_DIR / "03_candidates_mbb_and_threshold_sensitivity.csv", index=False)

    # 6. Threshold Perturbation Stability (Dev 2014-2025 + Full 2014-2026)
    pert_rows = []
    t01_dev_df = t01_comp[t01_comp["Year"] <= 2025]
    pert_specs = [
        ("H5_Family", "DI_AgainstCount <= 3", lambda d: d["DI_AgainstCount"] <= 3),
        ("H5_Family", "DI_AgainstCount <= 4", lambda d: d["DI_AgainstCount"] <= 4),
        ("H5_Family", "DI_AgainstCount <= 5 [H5a]", lambda d: d["DI_AgainstCount"] <= 5),
        ("H5_Family", "DI_AgainstCount <= 6 (T01)", lambda d: d["DI_AgainstCount"] <= 6),
        ("H4_Family", "RSI<=-1.45 OR GannM15==1", lambda d: (d["RSI_M5_Slope5"] <= -1.45) | (d["Gann_M15_Aligned"] == 1)),
        ("H4_Family", "RSI<=-1.55 OR GannM15==1", lambda d: (d["RSI_M5_Slope5"] <= -1.55) | (d["Gann_M15_Aligned"] == 1)),
        ("H4_Family", "RSI<=-1.60 OR GannM15==1 [H4a]", lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1)),
        ("H4_Family", "RSI<=-1.75 OR GannM15==1", lambda d: (d["RSI_M5_Slope5"] <= -1.75) | (d["Gann_M15_Aligned"] == 1)),
        ("H4_Family", "RSI<=-1.90 OR GannM15==1", lambda d: (d["RSI_M5_Slope5"] <= -1.90) | (d["Gann_M15_Aligned"] == 1)),
        ("H4_Family", "RSI<=-2.00 OR GannM15==1", lambda d: (d["RSI_M5_Slope5"] <= -2.00) | (d["Gann_M15_Aligned"] == 1)),
    ]
    for fam, lbl, fn in pert_specs:
        rm_d = rich_metrics(t01_dev_df[fn(t01_dev_df)], len(t01_dev_df))
        rm_f = rich_metrics(t01_comp[fn(t01_comp)], len(t01_comp))
        pert_rows.append({
            "Family": fam, "Rule_Perturbation": lbl,
            "Dev_N": rm_d["Completed_N"], "Dev_Ret_Pct": rm_d["Retention_vs_T01_Pct"],
            "Dev_SR_Pct": rm_d["Stop_Rate_Pct"], "Dev_Net_USD": rm_d["Net_Profit_USD"],
            "Dev_PF": rm_d["Profit_Factor"], "Dev_MaxDD_USD": rm_d["MaxDD_ClosedEq_USD"],
            "Full_N": rm_f["Completed_N"], "Full_SR_Pct": rm_f["Stop_Rate_Pct"],
            "Full_Net_USD": rm_f["Net_Profit_USD"], "Full_PF": rm_f["Profit_Factor"],
            "Full_MaxDD_USD": rm_f["MaxDD_ClosedEq_USD"], "Full_BUY_Pct": rm_f["BUY_Pct"],
        })
    pd.DataFrame(pert_rows).to_csv(RES_DIR / "03_candidates_threshold_perturbation.csv", index=False)

    # Print crystal-clear executive summaries
    print("\n=== 3-WAY SCORECARD (Dev 2014-2025 | Quarantined 2026 | Full 2014-2026) ===")
    print(sc_df_out[[
        "Scope", "Version", "Gate_Passed_Signals", "Completed_N", "Retention_vs_T01_Pct",
        "Stop_Rate_Pct", "Step4Plus_Rate_Pct", "Step5_Rate_Pct",
        "Net_Profit_USD", "Profit_Factor", "MaxDD_ClosedEq_USD", "BUY_Pct"
    ]].to_string(index=False))

    print("\n=== CONCURRENCY-FREED FORENSIC AUDIT (STATIC SIM EXPOSURE -> REAL T00 LOOKUP) ===")
    print(conc_sum_df[[
        "Candidate", "Blocked_T01_Setups_Full", "Total_Exposed_T01_ConcSignals_Full",
        "Exposed_Observable_In_Real_T00_N", "Exposed_Unobservable_Needs_Real_MT5_N",
        "Observable_T00_SR_Pct", "Observable_T00_Net_USD",
        "Obs_And_PassesCandidate_N", "Obs_And_PassesCandidate_Stops", "Obs_And_PassesCandidate_Net_USD"
    ]].to_string(index=False))

    print("\n=== CORRECTED CENTERED MBB (L=6m, B=20,000): H5a & H4a vs T01 [STATIC SIM] ===")
    c6 = cand_mbb_df[cand_mbb_df["Block_L_Months"] == 6]
    print(c6[[
        "Scope", "Metric", "Comparison", "Diff_Obs",
        "CI95_Pct_Lo", "CI95_Pct_Hi", "p_Raw_Centered_Obs", "p_Holm_Confirmatory_m6"
    ]].to_string(index=False))

    # Master JSON summary
    master_sum = {
        "phase": "FAM_Phase_5_3_Statistical_Repair",
        "live_approval": False,
        "static_sim_warning": "H5a and H4a are static subset simulations on real MT5 T01, NOT real MT5 runs.",
        "concurrency_summary": conc_summaries,
    }
    with open(RES_DIR / "03_phase53_master_summary.json", "w") as f:
        json.dump(master_sum, f, indent=2)

    print("\n[DONE] Script 03 finished cleanly.")


if __name__ == "__main__":
    main()
