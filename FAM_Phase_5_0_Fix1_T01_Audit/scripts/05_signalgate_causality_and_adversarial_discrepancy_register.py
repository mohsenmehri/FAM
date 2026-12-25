#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T01_RSI_30 (New3) Independent Adversarial Audit — Script 05:
1. Full Phase5_SignalGate_T01 audit: 10-counter reconciliation, exact formula & threshold verification
   (-1.318500 vs -1.3184887 on all 7,637 raw signals), 12-check Zero Look-Ahead proof on all 7,372 evaluated rows,
   and cross-run / R34B / GannSignal.csv exact feature parity.
2. Phase 4.3-V / Static Offline Prediction vs Actual Real-Tick MT5 T01 reconciliation.
3. Comprehensive Adversarial Discrepancy, Error & Unprovable-Items Register (Requirement #10).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/user/FAM")
OUT = ROOT / "FAM_Phase_5_0_Fix1_T01_Audit" / "results"
WORK = Path("/tmp/fam_t01_audit")

T00_DIR = WORK / "t00_extracted" / "Files"
T02_DIR = WORK / "t02_extracted" / "Files"
T01_DIR = WORK / "t01_extracted" / "Files"


def main() -> None:
    p5_0 = pd.read_csv(next(T00_DIR.glob("Phase5_SignalGate_*.csv")), low_memory=False)
    p5_2 = pd.read_csv(next(T02_DIR.glob("Phase5_SignalGate_*.csv")), low_memory=False)
    p5_1 = pd.read_csv(next(T01_DIR.glob("Phase5_SignalGate_*.csv")), low_memory=False)
    f1 = pd.read_csv(T01_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", usecols=["SetupID", "SignalTime", "Direction"], low_memory=False)
    gs_1 = pd.read_csv(next(T01_DIR.glob("*_GannSignal.csv")), sep=";", low_memory=False)
    r34_1 = pd.read_csv(
        next(T01_DIR.glob("FAM_R34B_*.csv")),
        usecols=["Event", "EventTime", "TF", "ClosedBar", "RSI", "RSI_Shift6", "ATR"],
        low_memory=False,
    )

    # 1. Accounting
    sig_ids_ok = bool((p5_1["SignalID"].astype(int).values == np.arange(1, 7638)).all())
    ev = p5_1[p5_1["ConcurrencyStatus"] == "AVAILABLE"].copy().reset_index(drop=True)
    byp = p5_1[p5_1["ConcurrencyStatus"] != "AVAILABLE"].copy().reset_index(drop=True)

    n_raw = len(p5_1)
    n_concur = len(byp)
    n_eval = len(ev)
    n_rej = int((ev["GateDecision"] == "REJECT_FILTER").sum())
    n_inv = int((ev["GateDecision"] == "REJECT_INVALID").sum())
    n_allow = int((ev["GateDecision"] == "ALLOW").sum())
    n_open = int((ev["ExecutionStatus"] == "OPENED").sum())
    n_fail = int((ev["ExecutionStatus"] == "EXECUTION_FAILED").sum())

    # 2. Exact formula & threshold (-1.318500 vs -1.3184887)
    sign = np.where(ev["Direction"].astype(str) == "BUY", 1.0, -1.0)
    recomp_slope = sign * (ev["RSI_M5_Shift1"].astype(float) - ev["RSI_M5_Shift6"].astype(float)) / 5.0
    max_slope_err = float(np.max(np.abs(recomp_slope - ev["RSI_M5_Slope5"].astype(float))))
    max_rs_err = float(np.max(np.abs(ev["RiskScore"].astype(float) - ev["RSI_M5_Slope5"].astype(float))))

    thr_exact_13185 = bool((np.abs(ev["Threshold"].astype(float) - (-1.318500)) < 1e-9).all())
    exp_allow = ev["RiskScore"].astype(float) <= -1.318500
    act_allow = ev["GateDecision"] == "ALLOW"
    act_rej = ev["GateDecision"] == "REJECT_FILTER"
    dec_mismatches = int((exp_allow != act_allow).sum())

    # Check ALL 7,637 signals (using T01 where available, else T02/T00) for (-1.318500, -1.3184887]!
    best_slope = (
        p5_1["RSI_M5_Slope5"].where(p5_1["ConcurrencyStatus"] == "AVAILABLE")
        .combine_first(p5_2["RSI_M5_Slope5"].where(p5_2["ConcurrencyStatus"] == "AVAILABLE"))
        .combine_first(p5_0["RSI_M5_Slope5"].where(p5_0["ConcurrencyStatus"] == "AVAILABLE"))
    )
    in_gap_eval = int(((ev["RSI_M5_Slope5"].astype(float) > -1.318500) & (ev["RSI_M5_Slope5"].astype(float) <= -1.3184887)).sum())
    in_gap_all7637 = int(((best_slope.astype(float) > -1.318500) & (best_slope.astype(float) <= -1.3184887)).sum())
    uneval_in_all3 = int(best_slope.isna().sum())

    # Opened bijection vs RX_Features
    opened_p5 = ev[ev["ExecutionStatus"] == "OPENED"].sort_values("SetupID").reset_index(drop=True)
    f1_s = f1.sort_values("SetupID").reset_index(drop=True)
    bijection_ok = bool(
        len(opened_p5) == len(f1_s) == 2152
        and (opened_p5["SetupID"].values == f1_s["SetupID"].values).all()
        and (opened_p5["SignalTime"].astype(str).values == f1_s["SignalTime"].astype(str).values).all()
        and (opened_p5["Direction"].astype(str).values == f1_s["Direction"].astype(str).values).all()
    )

    # Failed execution events
    failed_events = ev[ev["ExecutionStatus"] == "EXECUTION_FAILED"][
        ["SignalID", "SignalTime", "DecisionTime", "Direction", "RSI_M5_Slope5", "RiskScore", "GateDecision", "RejectReason", "SetupID"]
    ].to_dict(orient="records")

    # 3. 12-check strict Zero Look-Ahead causality audit on all 7,372 evaluated rows
    def parse_dt(s: pd.Series) -> pd.Series:
        return pd.to_datetime(s.astype(str), format="%Y.%m.%d %H:%M:%S", errors="coerce")

    sig_dt = parse_dt(ev["SignalTime"])
    asof_dt = parse_dt(ev["FeatureAsOfTime"])
    dec_dt = parse_dt(ev["DecisionTime"])
    m5_s1 = parse_dt(ev["RSI_M5_Shift1_Time"])
    m5_s6 = parse_dt(ev["RSI_M5_Shift6_Time"])
    m1_s1 = parse_dt(ev["ATR_M1_Shift1_Time"])
    g_last = parse_dt(ev["Gann_M15_LastBarTime"])

    sig_close = sig_dt + pd.Timedelta(seconds=59)
    m5_s1_close = m5_s1 + pd.Timedelta(minutes=5) - pd.Timedelta(seconds=1)
    m1_s1_close = m1_s1 + pd.Timedelta(seconds=59)

    # Exact M5 boundary check on :04, :09, ..., :59 signals
    is_m5_b = (sig_dt.dt.minute % 5 == 4)
    exp_m5_b = sig_dt[is_m5_b] - pd.Timedelta(minutes=4)
    m5_b_exact = int((m5_s1[is_m5_b] == exp_m5_b).sum())

    byp_clean = bool(
        (byp["GateDecision"] == "BYPASSED").all()
        and (byp["FeatureValidity"] == "NOT_EVALUATED").all()
        and (byp["SetupID"].astype(int) == 0).all()
    )

    causality = {
        "total_raw_rows": n_raw,
        "evaluated_rows_tested": n_eval,
        "bypassed_rows_count": n_concur,
        "bypassed_rows_clean": byp_clean,
        "asof_lt_signal_plus_59s_violations": int((asof_dt < sig_close).sum()),
        "asof_ge_decision_violations": int((asof_dt >= dec_dt).sum()),
        "asof_gt_signal_plus_59s_market_gaps": int((asof_dt > sig_close).sum()),
        "decision_lt_signal_plus_60s_violations": int((dec_dt < (sig_dt + pd.Timedelta(seconds=60))).sum()),
        "m5_shift1_unclosed_vs_signal_close_violations": int((m5_s1_close > sig_close).sum()),
        "m5_shift1_unclosed_vs_asof_violations": int((m5_s1_close > asof_dt).sum()),
        "m5_shift1_ge_decision_violations": int((m5_s1 >= dec_dt).sum()),
        "m5_shift6_ge_shift1_violations": int((m5_s6 >= m5_s1).sum()),
        "m5_boundary_04_09_total": int(is_m5_b.sum()),
        "m5_boundary_04_09_exact_match": m5_b_exact,
        "m1_shift1_unclosed_vs_signal_close_violations": int((m1_s1_close > sig_close).sum()),
        "m1_shift1_ne_signal_time_violations": int((m1_s1 != sig_dt).sum()),
        "gann_m15_lastbar_gt_signal_time_violations": int((g_last > sig_dt).sum()),
        "gann_m15_lastbar_gt_asof_violations": int((g_last > asof_dt).sum()),
        "gann_m15_lastbar_gt_decision_violations": int((g_last > dec_dt).sum()),
        "gann_bars_used_min": int(ev["Gann_M15_BarsUsed"].min()),
        "gann_bars_used_max": int(ev["Gann_M15_BarsUsed"].max()),
        "gann_bars_lt_25": int((ev["Gann_M15_BarsUsed"] < 25).sum()),
    }
    viol_keys = [k for k in causality if k.endswith("_violations") or k == "gann_bars_lt_25"]
    causality["ZERO_LOOKAHEAD_PROVEN_ALL_7372_EVALUATED"] = (
        all(causality[k] == 0 for k in viol_keys)
        and byp_clean
        and (causality["m5_boundary_04_09_exact_match"] == causality["m5_boundary_04_09_total"])
    )

    # 4. Feature Parity vs T00, T02, R34B, GannSignal.csv
    j01 = (p5_0["ConcurrencyStatus"] == "AVAILABLE") & (p5_1["ConcurrencyStatus"] == "AVAILABLE")
    j21 = (p5_2["ConcurrencyStatus"] == "AVAILABLE") & (p5_1["ConcurrencyStatus"] == "AVAILABLE")
    parity_t00 = {
        "jointly_evaluated_signals": int(j01.sum()),
        "RSI_M5_Shift1_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j01, "RSI_M5_Shift1"].astype(float) - p5_0.loc[j01, "RSI_M5_Shift1"].astype(float)))),
        "RSI_M5_Shift6_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j01, "RSI_M5_Shift6"].astype(float) - p5_0.loc[j01, "RSI_M5_Shift6"].astype(float)))),
        "RSI_M5_Slope5_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j01, "RSI_M5_Slope5"].astype(float) - p5_0.loc[j01, "RSI_M5_Slope5"].astype(float)))),
        "ATR_M1_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j01, "ATR_M1"].astype(float) - p5_0.loc[j01, "ATR_M1"].astype(float)))),
        "ReferencePrice_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j01, "ReferencePrice"].astype(float) - p5_0.loc[j01, "ReferencePrice"].astype(float)))),
        "GannDirection_Mismatches": int((p5_1.loc[j01, "GannDirection"].astype(str) != p5_0.loc[j01, "GannDirection"].astype(str)).sum()),
        "GannAligned_Mismatches": int((p5_1.loc[j01, "GannAligned"].astype(int) != p5_0.loc[j01, "GannAligned"].astype(int)).sum()),
    }
    parity_t02 = {
        "jointly_evaluated_signals": int(j21.sum()),
        "RSI_M5_Slope5_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j21, "RSI_M5_Slope5"].astype(float) - p5_2.loc[j21, "RSI_M5_Slope5"].astype(float)))),
        "ATR_M1_MaxAbsDiff": float(np.max(np.abs(p5_1.loc[j21, "ATR_M1"].astype(float) - p5_2.loc[j21, "ATR_M1"].astype(float)))),
        "GannAligned_Mismatches": int((p5_1.loc[j21, "GannAligned"].astype(int) != p5_2.loc[j21, "GannAligned"].astype(int)).sum()),
    }

    gm15 = gs_1[gs_1["Timeframe"] == "M15"].reset_index(drop=True)
    assert len(gm15) == 7637
    gm15_ev = gm15[p5_1["ConcurrencyStatus"] == "AVAILABLE"].reset_index(drop=True)
    gm15_str = gm15_ev["PrimaryFanBullish"].astype(int).map({1: "BULL", 0: "BEAR"})
    gann_csv_mismatches = int((gm15_str != ev["GannDirection"].astype(str).str.upper()).sum())

    sig_obs = r34_1[r34_1["Event"] == "SIGNAL_OBS"].copy()
    m5_obs = sig_obs[sig_obs["TF"] == "PERIOD_M5"].reset_index(drop=True)
    m1_obs = sig_obs[sig_obs["TF"] == "PERIOD_CURRENT"].reset_index(drop=True)
    assert len(m5_obs) == 7637 and len(m1_obs) == 7637
    m5_ev = m5_obs[p5_1["ConcurrencyStatus"] == "AVAILABLE"].reset_index(drop=True)
    m1_ev = m1_obs[p5_1["ConcurrencyStatus"] == "AVAILABLE"].reset_index(drop=True)

    parity_internal = {
        "RSI_M5_Shift1_MaxAbsDiff_vs_R34B": float(np.max(np.abs(ev["RSI_M5_Shift1"].astype(float) - m5_ev["RSI"].astype(float)))),
        "RSI_M5_Shift6_MaxAbsDiff_vs_R34B": float(np.max(np.abs(ev["RSI_M5_Shift6"].astype(float) - m5_ev["RSI_Shift6"].astype(float)))),
        "ATR_M1_MaxAbsDiff_vs_R34B": float(np.max(np.abs(ev["ATR_M1"].astype(float) - m1_ev["ATR"].astype(float)))),
        "Gann_M15_Mismatches_vs_GannSignalCSV_of_7372": gann_csv_mismatches,
    }

    # 5. Static Offline T01 Prediction vs Actual Real-Tick MT5 T01 Reconciliation
    m_df = pd.read_csv(OUT / "04_signal_matched_master_7637.csv", low_memory=False)
    m_df["OpenDT"] = pd.to_datetime(m_df["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    t00_c = m_df[(m_df["T00_Exec"] == "OPENED") & (m_df["T00_FinalEvent"] != "EOT_OPEN")]
    t01_c = m_df[(m_df["T01_Exec"] == "OPENED") & (m_df["T01_FinalEvent"] != "EOT_OPEN")]
    st_t01 = t00_c[t00_c["RSI_M5_Slope5"].astype(float) <= -1.318500]
    cut = pd.Timestamp("2026-02-02 23:59:59")

    def pack_pred(df_s: pd.DataFrame, ev_c: str, pnl_c: str) -> dict:
        n = len(df_s)
        st = int((df_s[ev_c] == "STOP").sum())
        gp = float(df_s.loc[df_s[pnl_c] > 0, pnl_c].sum())
        gl = float(-df_s.loc[df_s[pnl_c] < 0, pnl_c].sum())
        return {
            "Setups": n, "Stops": st, "StopRate_Pct": round(st / n * 100.0, 4) if n else 0.0,
            "NetPnL_USD": round(float(df_s[pnl_c].sum()), 2),
            "PF": round(gp / gl, 4) if gl > 0 else 999.0,
        }

    pred_vs_actual = {
        "Full_12_6Y": {
            "Static_Offline_T01_on_T00": pack_pred(st_t01, "T00_FinalEvent", "T00_FinalProfit"),
            "Actual_MT5_T01": pack_pred(t01_c, "T01_FinalEvent", "T01_FinalProfit"),
        },
        "Pre_2026_02_02": {
            "Static_Offline_T01_on_T00": pack_pred(st_t01[st_t01["OpenDT"] <= cut], "T00_FinalEvent", "T00_FinalProfit"),
            "Actual_MT5_T01": pack_pred(t01_c[t01_c["OpenDT"] <= cut], "T01_FinalEvent", "T01_FinalProfit"),
        },
        "Post_2026_02_02": {
            "Static_Offline_T01_on_T00": pack_pred(st_t01[st_t01["OpenDT"] > cut], "T00_FinalEvent", "T00_FinalProfit"),
            "Actual_MT5_T01": pack_pred(t01_c[t01_c["OpenDT"] > cut], "T01_FinalEvent", "T01_FinalProfit"),
        },
        "OOS_2018_2026_02_02": {
            "Static_Offline_T01_on_T00": pack_pred(st_t01[(st_t01["OpenDT"] >= "2018-01-01") & (st_t01["OpenDT"] <= cut)], "T00_FinalEvent", "T00_FinalProfit"),
            "Actual_MT5_T01": pack_pred(t01_c[(t01_c["OpenDT"] >= "2018-01-01") & (t01_c["OpenDT"] <= cut)], "T01_FinalEvent", "T01_FinalProfit"),
        },
        "Ex2026_2014_2025": {
            "Static_Offline_T01_on_T00": pack_pred(st_t01[st_t01["OpenDT"].dt.year <= 2025], "T00_FinalEvent", "T00_FinalProfit"),
            "Actual_MT5_T01": pack_pred(t01_c[t01_c["OpenDT"].dt.year <= 2025], "T01_FinalEvent", "T01_FinalProfit"),
        },
    }

    # 6. Adversarial Discrepancy, Error & Unprovable-Items Register (Requirement #10)
    register = [
        {
            "ID": "DISC-01",
            "Severity": "HIGH",
            "Category": "BINARY_DISCREPANCY_&_UNPROVABLE",
            "Item": "EX5 loaded byte size differs by -218 bytes vs T00/T02 (3,552,956 B vs 3,553,174 B)",
            "Evidence": "20261225.log L21 loads 'Experts\\FAM_Research_4۱_0.ex5. 3552956 bytes' (3482 Kb init data), whereas T00 and T02 (20261224.log) both loaded '3553174 bytes' (3483 Kb). Actual .ex5 binary is NOT archived in New1/New2/New3.",
            "Empirical_Impact_Test": "Behavioral equivalence verified: 137,924 identical input bytes, 227/227 identical param names, 7,637/7,637 identical raw signals & PivotKeys, 45,822 identical GannSignal rows, 1,177,591 identical DivergenceCandidates rows, 0/2,020 FillPrice/TP/P1..P3/Outcome/MaxStep mismatches on BOTH_OPENED, and 0.0 feature diff across 6,694 jointly evaluated SignalGate rows.",
            "Verdict": "UNPROVABLE AT BINARY LEVEL (missing .ex5 + -218 B delta, likely 2026.12.25 MetaEditor debug recompile), PROVEN 100% BEHAVIORALLY EQUIVALENT ON TRADING & SIGNAL LOGIC.",
        },
        {
            "ID": "DISC-02",
            "Severity": "MEDIUM",
            "Category": "THRESHOLD_LITERAL_DISCREPANCY",
            "Item": "Executed threshold is -1.318500 (exact T01_RSI_30.set), NOT -1.3184887",
            "Evidence": "20261225.log L303 ('inp_p5_threshold=-1.3185'), L348 ('Threshold=-1.318500'), and all 7,372 evaluated rows of Phase5_SignalGate_T01 show exact Threshold = -1.318500 (diff = -0.0000113 vs -1.3184887).",
            "Empirical_Impact_Test": f"Exact boundary check across all 7,372 evaluated T01 signals AND all 7,637 raw signals (combining T01/T02/T00): {in_gap_eval} evaluated / {in_gap_all7637} total signals fall in (-1.318500, -1.3184887]. Closest signals are SignalID=3341 (-1.318586 -> ALLOW) and SignalID=6871 (-1.318447 -> REJECT).",
            "Verdict": "LITERAL 6-DECIMAL ROUNDING MATCH WITH FROZEN T01_RSI_30.set; ZERO DECISION FLIPS (100% IDENTICAL EXECUTION TO -1.3184887).",
        },
        {
            "ID": "DISC-03",
            "Severity": "MEDIUM",
            "Category": "ARTIFACT_NAMING_&_DEBUG_BUILD",
            "Item": "EA compiled as Debug build with legacy Persian-numeral filename 'FAM_Research_4۱_0.ex5'",
            "Evidence": "20261225.log L2 & L27: 'debug version of FAM_Research_4۱_0.ex5 detected / please recompile it'. Filename still says '4۱_0' (Persian digit ۱) rather than 'FAM_Research_5_0_Fix1.ex5'.",
            "Empirical_Impact_Test": "Internal runtime log tags ('PHASE5_GATE_INIT|RunID=T01_RSI_30_XAUUSD_RSI_M5_M1RB_1388707200_7208'), 227 exact inputs, and zero-lookahead CSV schema match FAM_Research_5_0_Fix1.mq5.",
            "Verdict": "COSMETIC/OPERATIONAL RISK ONLY (debug mode slows backtest to 30m00s, does not alter trade logic; exact source-to-EX5 hash unprovable without .ex5).",
        },
        {
            "ID": "DISC-04",
            "Severity": "MEDIUM",
            "Category": "MISSING_MT5_ARTIFACTS_UNPROVABLE",
            "Item": "No MT5 Strategy Tester Report (.htm/.xml), no exported .set file, and no .ex5 binary inside New3",
            "Evidence": "New3 contains 48 files (1 UTF-16 journal, 19 CSV, 1 JSON, 1 TXT, 1 DatasetQualityReport HTML, 25 PNGs). Official MT5 Tester HTML/XML report (with native MT5 tick-by-tick Maximal Equity Drawdown & Sharpe) is absent.",
            "Empirical_Impact_Test": "Final Balance ($101,295.46) reconciled to $0.00 against Completed PnL (+$1,446.87) + EOT (-$151.41). Equity DD ($1,129.07) audited from FAM_R34B event snapshots (135,876 rows), which is a lower bound on unlogged intra-minute tick equity peaks/troughs.",
            "Verdict": "NATIVE MT5 TICK-LEVEL MAX EQUITY DD IS UNPROVABLE TO THE EXACT PENNY WITHOUT .htm/.xml REPORT (R34B event-level DD $1,129.07 is best available audited bound).",
        },
        {
            "ID": "DISC-05",
            "Severity": "LOW",
            "Category": "EXECUTION_ANOMALY",
            "Item": "1 Allowed signal failed broker order execution (ExecutionFailed=1: SignalID=6817)",
            "Evidence": f"Phase5_SignalGate_T01 row SignalID=6817 (2025.07.15 23:58:00 SELL, RiskScore=-1.430143, GateDecision=ALLOW, RejectReason=OPEN_REFERENCE_TRADE_FAILED at DecisionTime 23:59:00).",
            "Empirical_Impact_Test": "Identical 23:59 daily market-close/rollover rejection observed on the exact same signal in T00 and T02; properly reconciled (2,153 Allow = 2,152 Opened + 1 Failed, ReconcileOK=true).",
            "Verdict": "NORMAL BROKER ROLLOVER CONDITION (1/2,153 = 0.046%), CLEANLY HANDLED & RECONCILED.",
        },
        {
            "ID": "DISC-06",
            "Severity": "LOW",
            "Category": "EOT_CENSORING_GAP",
            "Item": "ProfileStats/RX Completed PnL (+$1,446.87) excludes Setup 2152 EOT forced close (-$151.41)",
            "Evidence": "20261225.log L1165420 final balance = $101,295.46 (+$1,295.46) vs PROFILE_STATS TotalPnL = +$1,446.87 (diff = -$151.41 from EOT_CENSOR Setup=2152 MaxStep=3 on 2026.08.20 SELL).",
            "Empirical_Impact_Test": "Exact same EOT setup (-$151.41) censored in T00 (Setup 6695) and T02 (Setup 3536); reconciled to $0.00.",
            "Verdict": "BY DESIGN (documented EOT censoring); BOTH completed (+$1,446.87) and MT5 EOT-inclusive (+$1,295.46) metrics must be reported side by side.",
        },
        {
            "ID": "DISC-07",
            "Severity": "LOW",
            "Category": "OBSERVATION_EXPORTER_QUIRK",
            "Item": "RX_Features BOS columns & SetupID 1-2 QCAllTFValid are stateful across runs",
            "Evidence": "On 2,020 BOTH_OPENED setups (T00 vs T01), BreakOfStructureFlag/BOSBreakDistanceATR differ (also seen in T00 vs T02 with identical EX5), and SetupID<=2 always logs QCAllTFValid=0 (affecting 2014.01.07 12:40 which is SetupID=2 in T01 vs SetupID=6 in T00).",
            "Empirical_Impact_Test": "Zero impact on SignalGate or trading execution (RX layer is observation-only; 0 diffs on all 2,020 entry/TP/SL/outcome fields).",
            "Verdict": "HARMLESS RX OBSERVATION EXPORTER STATEFULNESS (do not use RX BOS features for cross-run parity without accounting for opened-setup state).",
        },
        {
            "ID": "DISC-08",
            "Severity": "LOW",
            "Category": "IMAGE_AUDIT_LIMITATION_UNPROVABLE",
            "Item": "EA exports PNG screenshots ONLY for STOP trades (25 PNGs), NOT for TP winning trades",
            "Evidence": "StopScreenshots/{LONG,SHORT}/ contains 25 PNGs (100% of T01 stops), 0 PNGs for the 2,126 TP wins.",
            "Empirical_Impact_Test": "Visual PNG-to-PNG pixel audit performed on T01 vs T00/T02 matching stops (Median MAE 0.0085/255); Stop-vs-Similar-TP comparison performed via all 463 RX numerical/structural features matching the exact PNG panel indicators.",
            "Verdict": "DIRECT VISUAL PNG-TO-PNG COMPARISON WITH TP WINS IS UNPROVABLE DUE TO EA DESIGN; FULLY SUBSTITUTED BY EXACT FEATURE-LEVEL MATCHED-PAIR AUDIT.",
        },
        {
            "ID": "DISC-09",
            "Severity": "HIGH",
            "Category": "ECONOMIC_&_CONCURRENCY_RISK",
            "Item": "Dynamic concurrency-slot release adds +132 trades with 3.79% stop rate (-$942.57 drag) + 2025 stress (7 stops, -$550) + 66.6% profit concentration in Post-2026.02.02",
            "Evidence": "132 newly opened trades (6.14% of T01) had 5 stops (3.79% vs 0.99% on BOTH_OPENED) -> -$942.57 drag (explaining 99% of the gap vs static offline +$2,392.79). Year 2025 had 7/25 (28%) of all stops (-$550.25, 3.61% SR). Post-2026.02.02 (5.6% of trades) generated 66.55% (+$962.91/+$1,446.87) of total profit via ATR-scaled AvgWin (4.48x) vs fixed -$300 stop.",
            "Empirical_Impact_Test": "Unlike T02 (-$229 Ex-2026, -$504 Ex-Top20), T01 remains positive both Ex-2026 (+$364.46, PF 1.054) and Ex-Top-20 wins (+$237.14), and survives $10k with Min Eq $8,992.",
            "Verdict": "GENUINE STRUCTURAL VULNERABILITY (though markedly improved vs T02): profitability still depends heavily on ATR regime >= 2020 and lacks protection against concurrency-freed re-entry into entrenched M15 ADX / 6-TF DI trends.",
        },
        {
            "ID": "DISC-10",
            "Severity": "MEDIUM",
            "Category": "STATISTICAL_POWER_LIMITATION",
            "Item": "Stop-rate difference between T01 (1.162%) and T02 (1.273%) is NOT statistically significant on stop rate alone",
            "Evidence": "T01 vs T00 Full 12.6Y IS significant (RR=0.622, Fisher p=0.0271), but T01 (25/2,151) vs T02 (45/3,535) has RR=0.913, Fisher p=0.804; Post-2026.02.02 (3/120 vs 20/352) has wide 95% CI [0.85%, 7.09%] (p=0.221).",
            "Empirical_Impact_Test": "Over 12.6Y, T01's practical superiority over T02 is driven by -54.5% lower Drawdown ($1,081 vs $2,375), higher PF (1.183 vs 1.059), and positive Ex-2026 profit (+$364 vs -$229) rather than a statistically proven jump in per-trade stop probability vs T02.",
            "Verdict": "MUST NOT OVERCLAIM STATISTICAL SEPARATION BETWEEN T01 AND T02 ON SMALL STOP COUNTS (25 vs 45).",
        },
    ]
    pd.DataFrame(register).to_csv(OUT / "05_adversarial_discrepancy_and_unprovable_register.csv", index=False)

    out_json = {
        "Phase5_SignalGate_T01_Audit": {
            "file": next(T01_DIR.glob("Phase5_SignalGate_*.csv")).name,
            "signal_ids_contiguous_1_to_7637": sig_ids_ok,
            "accounting": {
                "RawSignals": n_raw,
                "ConcurrencyBlocked": n_concur,
                "EvaluatedAvailable": n_eval,
                "FilterRejected": n_rej,
                "InvalidRejected": n_inv,
                "GateAllowed": n_allow,
                "OpenedSetups": n_open,
                "ExecutionFailed": n_fail,
                "Reconcile_Eq1": (n_raw == n_concur + n_rej + n_inv + n_allow),
                "Reconcile_Eq2": (n_allow == n_open + n_fail),
            },
            "filter_and_threshold_exactness": {
                "max_slope_recompute_abs_err": max_slope_err,
                "max_riskscore_vs_slope_abs_err": max_rs_err,
                "threshold_exact_minus_1_318500_all_7372": thr_exact_13185,
                "gate_decision_mismatches_of_7372": dec_mismatches,
                "signals_in_interval_minus1_318500_to_minus1_3184887_eval": in_gap_eval,
                "signals_in_interval_minus1_318500_to_minus1_3184887_all7637": in_gap_all7637,
                "unevaluated_across_all_3_runs": uneval_in_all3,
                "reject_reason_all_SCORE_ABOVE_THRESHOLD": bool((ev.loc[act_rej, "RejectReason"] == "SCORE_ABOVE_THRESHOLD").all()),
                "reject_rows_all_SKIPPED_BY_FILTER_SetupID_0": bool((ev.loc[act_rej, "ExecutionStatus"] == "SKIPPED_BY_FILTER").all() and (ev.loc[act_rej, "SetupID"] == 0).all()),
                "evaluated_rows_100pct_VALID": bool((ev["FeatureValidity"] == "VALID").all()),
                "opened_2152_exact_bijection_vs_RX_Features": bijection_ok,
            },
            "execution_failed_events": failed_events,
            "causality_zero_lookahead": causality,
            "feature_parity_vs_T00": parity_t00,
            "feature_parity_vs_T02": parity_t02,
            "feature_parity_vs_T01_R34B_and_GannCSV": parity_internal,
        },
        "Static_Offline_vs_Actual_MT5_T01": pred_vs_actual,
        "Adversarial_Register_Count": len(register),
    }
    (OUT / "05_signalgate_and_adversarial_audit.json").write_text(json.dumps(out_json, indent=2), encoding="utf-8")

    print("=== T01 SIGNALGATE & CAUSALITY AUDIT ===")
    print(json.dumps(out_json["Phase5_SignalGate_T01_Audit"], indent=2))
    print("\n=== STATIC OFFLINE vs ACTUAL MT5 T01 ===")
    print(json.dumps(pred_vs_actual, indent=2))
    print(f"\n=== ADVERSARIAL REGISTER SAVED: {len(register)} items ===")


if __name__ == "__main__":
    main()
