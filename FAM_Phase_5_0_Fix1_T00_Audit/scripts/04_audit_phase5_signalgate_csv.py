#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T00 Baseline Audit — Script 04:
Deep independent forensic audit of the REAL MT5 Phase5_SignalGate CSV:
  Files/Phase5_SignalGate_T00_Baseline_XAUUSD_OFF_M1RB_1388707200_7728.csv (7,637 rows)

Audits:
  1. Completeness, schema (28 cols), SignalID contiguity (1..7637), RunID consistency,
     exact 10-counter reconciliation vs PHASE5_GATE_END (full 7,637 run AND <= 2026.02.02 09:31 7,237 slice),
     plus 100% concurrency status cross-check against FAM_R33 (939/939 BYPASSED vs 6,698/6,698 AVAILABLE).
  2. Zero dropped/filtered signals in T00 OFF mode + exact forensics of all 3 EXECUTION_FAILED rows.
  3. Strict ZERO-LOOKAHEAD / CAUSALITY verification on ALL 6,698 evaluated rows (100% of AVAILABLE signals)
     and timestamp sanity on all 7,637 rows:
       - FeatureAsOfTime == SignalTime + 59s
       - DecisionTime >= SignalTime + 60s
       - RSI_M5_Shift1_Time + 299 <= FeatureAsOfTime and < DecisionTime
       - RSI_M5_Shift6_Time < RSI_M5_Shift1_Time
       - ATR_M1_Shift1_Time + 59 <= FeatureAsOfTime and == SignalTime
       - Gann_M15_LastBarTime <= FeatureAsOfTime
       - Gann_M15_BarsUsed warmup profile (<25, <1200, >=1200)
  4. Feature accuracy verification across ALL 6,698 real MT5 evaluated signals against:
       - FAM_R34B (SIGNAL_OBS PERIOD_M5 & PERIOD_CURRENT)
       - GannSignal.csv (M15 PrimaryFanBullish across all 12.6 years!)
       - RX_Features (SetupID bijection 1..6695, M5_RSISlope5, M1_ATR, B1/B3/B4 & exact 13/6341 B4 ATR audit!)

Outputs:
  - FAM_Phase_5_0_Fix1_T00_Audit/results/04_phase5_signalgate_audit.json
  - FAM_Phase_5_0_Fix1_T00_Audit/results/04_phase5_feature_parity_discrepancies.csv
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/user/FAM")
NEW1_DIR = Path("/tmp/fam_t00_audit/new1_extracted/Files")
RES = ROOT / "FAM_Phase_5_0_Fix1_T00_Audit" / "results"


def to_epoch(s: pd.Series) -> np.ndarray:
    return pd.to_datetime(s, format="%Y.%m.%d %H:%M:%S").astype("datetime64[s]").astype("int64").to_numpy()


def main() -> None:
    p5_path = NEW1_DIR / "Phase5_SignalGate_T00_Baseline_XAUUSD_OFF_M1RB_1388707200_7728.csv"
    p5_aborted = NEW1_DIR / "Phase5_SignalGate_T00_Baseline_XAUUSD_OFF_M1RB_1388707200_7948.csv"
    r33_path = NEW1_DIR / "FAM_R33_XAUUSD_M0_1388707200_7523.csv"
    r34_path = NEW1_DIR / "FAM_R34B_XAUUSD_M0_1388707200_7295.csv"
    rx_path = NEW1_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv"
    gann_path = NEW1_DIR / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_170760500_GannSignal.csv"

    p5 = pd.read_csv(p5_path, low_memory=False)
    r33 = pd.read_csv(r33_path, low_memory=False)
    rx = pd.read_csv(rx_path, low_memory=False)
    gann = pd.read_csv(gann_path, sep=";", low_memory=False)
    gm15 = gann[gann["Timeframe"] == "M15"].reset_index(drop=True)

    n = len(p5)
    assert n == 7637 and len(r33) == 7637 and len(gm15) == 7637
    sig_ids_ok = bool((p5["SignalID"].to_numpy() == np.arange(1, n + 1)).all())
    run_ids = p5["RunID"].unique().tolist()
    assert len(run_ids) == 1
    aborted_lines = p5_aborted.read_text(encoding="utf-8-sig").splitlines()

    # Cross-check ConcurrencyStatus vs FAM_R33 Result across ALL 7,637 rows!
    r33_is_concur = r33["Result"].astype(str).str.startswith("GATE_").to_numpy()
    p5_is_concur = (p5["ConcurrencyStatus"].astype(str) != "AVAILABLE").to_numpy()
    concur_r33_exact = bool((r33_is_concur == p5_is_concur).all())
    r33_sig_time_exact = bool((r33["SignalBar"].astype(str).to_numpy() == p5["SignalTime"].astype(str).to_numpy()).all())
    r33_side_exact = bool((r33["Side"].astype(str).to_numpy() == p5["Direction"].astype(str).to_numpy()).all())

    def summarize_slice(df: pd.DataFrame) -> dict:
        gd = df["GateDecision"].value_counts(dropna=False).to_dict()
        rr = df["RejectReason"].fillna("NONE").value_counts(dropna=False).to_dict()
        fv = df["FeatureValidity"].value_counts(dropna=False).to_dict()
        cs = df["ConcurrencyStatus"].value_counts(dropna=False).to_dict()
        es = df["ExecutionStatus"].value_counts(dropna=False).to_dict()
        raw = int(len(df))
        concur = int((df["ConcurrencyStatus"] != "AVAILABLE").sum())
        opened = int((df["ExecutionStatus"] == "OPENED").sum())
        exec_fail = int((df["ExecutionStatus"] == "EXECUTION_FAILED").sum())
        alloc_unf = int((df["ExecutionStatus"] == "ALLOCATED_UNFILLED").sum())
        gate_allowed = opened + exec_fail + alloc_unf
        return {
            "RawSignals": raw,
            "ConcurrencyBlocked": concur,
            "GateAllowed": gate_allowed,
            "OpenedSetups": opened,
            "ExecutionFailed": exec_fail,
            "AllocatedUnfilled": alloc_unf,
            "GateDecision_counts": {str(k): int(v) for k, v in gd.items()},
            "RejectReason_counts": {str(k): int(v) for k, v in rr.items()},
            "FeatureValidity_counts": {str(k): int(v) for k, v in fv.items()},
            "ConcurrencyStatus_counts": {str(k): int(v) for k, v in cs.items()},
            "ExecutionStatus_counts": {str(k): int(v) for k, v in es.items()},
            "Reconcile_Eq1_Raw_Eq_Concur_Plus_Allowed": (raw == concur + gate_allowed),
            "Reconcile_Eq2_Allowed_Eq_Opened_Plus_Failed": (gate_allowed == opened + exec_fail + alloc_unf),
        }

    full_slice = summarize_slice(p5)
    pre_so_slice = summarize_slice(p5.iloc[:7237])
    exec_failed_rows = p5[(p5["ConcurrencyStatus"] == "AVAILABLE") & (p5["ExecutionStatus"] != "OPENED")][
        ["SignalID", "SignalTime", "DecisionTime", "Direction", "GateDecision", "ExecutionStatus", "SetupID"]
    ].to_dict(orient="records")

    # Verify all 939 BYPASSED rows have strictly clean NOT_EVALUATED / NOT_ATTEMPTED / SetupID==0
    byp = p5[p5["ConcurrencyStatus"] != "AVAILABLE"]
    bypassed_clean = bool(
        (byp["GateDecision"] == "BYPASSED").all()
        and (byp["FeatureValidity"] == "NOT_EVALUATED").all()
        and (byp["ExecutionStatus"] == "NOT_ATTEMPTED").all()
        and (byp["SetupID"] == 0).all()
    )

    # 2. Strict ZERO-LOOKAHEAD / CAUSALITY PROOF on ALL 6,698 evaluated rows!
    avail_mask = (p5["ConcurrencyStatus"] == "AVAILABLE").to_numpy()
    p5_ev = p5[avail_mask].reset_index(drop=True)
    gm15_ev = gm15[avail_mask].reset_index(drop=True)
    n_ev = len(p5_ev)
    assert n_ev == 6698
    assert (p5_ev["FeatureValidity"] == "VALID").all()

    t_sig_all = to_epoch(p5["SignalTime"])
    t_asof_all = to_epoch(p5["FeatureAsOfTime"])
    t_dec_all = to_epoch(p5["DecisionTime"])

    t_sig = to_epoch(p5_ev["SignalTime"])
    t_asof = to_epoch(p5_ev["FeatureAsOfTime"])
    t_dec = to_epoch(p5_ev["DecisionTime"])
    t_m5_1 = to_epoch(p5_ev["RSI_M5_Shift1_Time"])
    t_m5_6 = to_epoch(p5_ev["RSI_M5_Shift6_Time"])
    t_m1_1 = to_epoch(p5_ev["ATR_M1_Shift1_Time"])
    t_gann = to_epoch(p5_ev["Gann_M15_LastBarTime"])

    post_so_ev = p5.iloc[7237:]
    post_so_ev = post_so_ev[post_so_ev["ConcurrencyStatus"] == "AVAILABLE"]

    causality = {
        "total_raw_rows": n,
        "evaluated_rows_tested": n_ev,
        "bypassed_rows_clean": bypassed_clean,
        "all_7637_asof_lt_signal_plus_59s_violations": int(np.sum(t_asof_all < t_sig_all + 59)),
        "all_7637_asof_ge_decision_violations": int(np.sum(t_asof_all >= t_dec_all)),
        "all_7637_asof_gt_signal_plus_59s_market_or_weekend_gaps": int(np.sum(t_asof_all > t_sig_all + 59)),
        "all_7637_decision_lt_signal_plus_60s_violations": int(np.sum(t_dec_all < t_sig_all + 60)),
        "all_7637_decision_gt_signal_plus_60s_delayed_ticks": int(np.sum(t_dec_all > t_sig_all + 60)),
        "max_decision_delay_sec": int(np.max(t_dec_all - (t_sig_all + 60))),
        "m5_shift1_unclosed_vs_signal_close_violations": int(np.sum((t_m5_1 + 299) > (t_sig + 59))),
        "m5_shift1_unclosed_vs_asof_violations": int(np.sum((t_m5_1 + 299) > t_asof)),
        "m5_shift1_ge_decision_violations": int(np.sum(t_m5_1 >= t_dec)),
        "m5_shift6_ge_shift1_violations": int(np.sum(t_m5_6 >= t_m5_1)),
        "m5_boundary_04_09_total": int(np.sum(((t_sig // 60) % 5) == 4)),
        "m5_boundary_04_09_exact_match": int(np.sum((((t_sig // 60) % 5) == 4) & (t_m5_1 == t_sig - 240))),
        "m1_shift1_unclosed_vs_signal_close_violations": int(np.sum((t_m1_1 + 59) > (t_sig + 59))),
        "m1_shift1_unclosed_vs_asof_violations": int(np.sum((t_m1_1 + 59) > t_asof)),
        "m1_shift1_ne_signal_time_violations": int(np.sum(t_m1_1 != t_sig)),
        "gann_m15_lastbar_gt_signal_time_violations": int(np.sum(t_gann > t_sig)),
        "gann_m15_lastbar_gt_asof_violations": int(np.sum(t_gann > t_asof)),
        "gann_m15_lastbar_gt_decision_violations": int(np.sum(t_gann > t_dec)),
        "gann_bars_used_min": int(p5_ev["Gann_M15_BarsUsed"].min()),
        "gann_bars_used_max": int(p5_ev["Gann_M15_BarsUsed"].max()),
        "gann_bars_lt_25": int((p5_ev["Gann_M15_BarsUsed"] < 25).sum()),
        "gann_bars_lt_1200_count": int((p5_ev["Gann_M15_BarsUsed"] < 1200).sum()),
        "gann_bars_lt_1200_last_date": str(p5_ev[p5_ev["Gann_M15_BarsUsed"] < 1200]["SignalTime"].max()),
        "gann_bars_ge_1200_post_2026_02_02_all": bool((post_so_ev["Gann_M15_BarsUsed"] >= 1200).all()),
        "ZERO_LOOKAHEAD_PROVEN_ALL_6698_EVALUATED": False,
    }
    causality["ZERO_LOOKAHEAD_PROVEN_ALL_6698_EVALUATED"] = (
        causality["all_7637_asof_lt_signal_plus_59s_violations"] == 0
        and causality["all_7637_asof_ge_decision_violations"] == 0
        and causality["all_7637_decision_lt_signal_plus_60s_violations"] == 0
        and causality["m5_shift1_unclosed_vs_signal_close_violations"] == 0
        and causality["m5_shift1_unclosed_vs_asof_violations"] == 0
        and causality["m5_shift1_ge_decision_violations"] == 0
        and causality["m5_shift6_ge_shift1_violations"] == 0
        and causality["m1_shift1_unclosed_vs_signal_close_violations"] == 0
        and causality["m1_shift1_unclosed_vs_asof_violations"] == 0
        and causality["m1_shift1_ne_signal_time_violations"] == 0
        and causality["gann_m15_lastbar_gt_signal_time_violations"] == 0
        and causality["gann_m15_lastbar_gt_asof_violations"] == 0
        and causality["gann_m15_lastbar_gt_decision_violations"] == 0
    )

    # 3. Feature Parity across ALL 6,698 evaluated rows vs FAM_R34B (SIGNAL_OBS) & GannSignal.csv!
    sig_m5, sig_m1 = {}, {}
    with r34_path.open("r", encoding="utf-8-sig", errors="replace") as f:
        hdr = f.readline().strip().split(",")
        ci = {c: i for i, c in enumerate(hdr)}
        for ln in f:
            parts = ln.rstrip("\n").split(",")
            if parts[ci["Event"]] != "SIGNAL_OBS":
                continue
            key = (int(parts[ci["EventTime"]]), parts[ci["Side"]])
            tf = parts[ci["TF"]]
            if tf == "PERIOD_M5":
                sig_m5[key] = (int(parts[ci["ClosedBar"]]), float(parts[ci["RSI"]]), float(parts[ci["RSI_Shift6"]]))
            elif tf == "PERIOD_CURRENT":
                sig_m1[key] = (int(parts[ci["ClosedBar"]]), float(parts[ci["ATR"]]))

    rsi1_diff = np.empty(n_ev)
    rsi6_diff = np.empty(n_ev)
    slope_diff = np.empty(n_ev)
    atr_diff = np.empty(n_ev)
    cb5_mismatch = cb1_mismatch = 0
    gann_mismatch_rows = []

    p5_rsi1 = p5_ev["RSI_M5_Shift1"].to_numpy(float)
    p5_rsi6 = p5_ev["RSI_M5_Shift6"].to_numpy(float)
    p5_slope = p5_ev["RSI_M5_Slope5"].to_numpy(float)
    p5_atr = p5_ev["ATR_M1"].to_numpy(float)
    p5_dir = p5_ev["Direction"].astype(str).to_numpy()
    p5_gdir = p5_ev["GannDirection"].astype(str).to_numpy()
    p5_gal = p5_ev["GannAligned"].to_numpy(int)

    gm15_bull = gm15_ev["PrimaryFanBullish"].to_numpy(int)
    gm15_sig = gm15_ev["SignalTime"].astype(str).to_numpy()

    for i in range(n_ev):
        key = (int(t_sig[i]), p5_dir[i])
        cb5, r1, r6 = sig_m5[key]
        cb1, a1 = sig_m1[key]
        if cb5 != int(t_m5_1[i]):
            cb5_mismatch += 1
        if cb1 != int(t_m1_1[i]):
            cb1_mismatch += 1
        rsi1_diff[i] = abs(p5_rsi1[i] - r1)
        rsi6_diff[i] = abs(p5_rsi6[i] - r6)
        ds = 1.0 if p5_dir[i] == "BUY" else -1.0
        exp_slope = ds * (r1 - r6) / 5.0
        slope_diff[i] = abs(p5_slope[i] - exp_slope)
        atr_diff[i] = abs(p5_atr[i] - a1)

        assert gm15_sig[i] == str(p5_ev["SignalTime"].iloc[i]), f"Gann alignment mismatch at ev row {i}"
        exp_gdir = "BULL" if gm15_bull[i] == 1 else "BEAR"
        exp_gal = 1 if ((p5_dir[i] == "BUY" and gm15_bull[i] == 1) or (p5_dir[i] == "SELL" and gm15_bull[i] == 0)) else 0
        if p5_gdir[i] != exp_gdir or p5_gal[i] != exp_gal:
            gann_mismatch_rows.append({
                "SignalID": int(p5_ev["SignalID"].iloc[i]),
                "SignalTime": str(p5_ev["SignalTime"].iloc[i]),
                "Direction": p5_dir[i],
                "P5_GannDir": p5_gdir[i],
                "CSV_GannDir": exp_gdir,
                "P5_GannAligned": int(p5_gal[i]),
                "CSV_GannAligned": exp_gal,
                "Gann_M15_BarsUsed": int(p5_ev["Gann_M15_BarsUsed"].iloc[i]),
                "SetupID": int(p5_ev["SetupID"].iloc[i]),
            })

    # 4. SetupID bijection & RX_Features parity across ALL 6,695 opened setups!
    p5_opened = p5[p5["ExecutionStatus"] == "OPENED"].reset_index(drop=True)
    assert len(p5_opened) == len(rx) == 6695
    sid_bijection_ok = bool((p5_opened["SetupID"].to_numpy() == rx["SetupID"].to_numpy()).all())
    dir_bijection_ok = bool((p5_opened["Direction"].astype(str).to_numpy() == rx["Direction"].astype(str).to_numpy()).all())

    ds_rx = np.where(rx["Direction"].astype(str).to_numpy() == "BUY", 1.0, -1.0)
    rx_dir_slope = ds_rx * rx["M5_RSISlope5"].to_numpy(float)
    p5_op_slope = p5_opened["RSI_M5_Slope5"].to_numpy(float)
    p5_op_atr = p5_opened["ATR_M1"].to_numpy(float)
    p5_op_refp = p5_opened["ReferencePrice"].to_numpy(float)
    p5_op_gal = p5_opened["GannAligned"].to_numpy(int)

    # B1, B3, B4 parity on 6,341 pre-SO setups!
    b1_flips = {str(th): int(np.sum((rx_dir_slope[:6341] <= th) != (p5_op_slope[:6341] <= th))) for th in [-1.3185, -0.7597, -0.2217, 0.1106]}
    z_b3_rx = -3.691674 + 0.292184 * rx_dir_slope[:6341] - 0.516725 * p5_op_gal[:6341]
    z_b3_p5 = -3.691674 + 0.292184 * p5_op_slope[:6341] - 0.516725 * p5_op_gal[:6341]
    b3_flips = {str(th): int(np.sum((z_b3_rx <= th) != (z_b3_p5 <= th))) for th in [-4.161084, -3.917483, -3.800858]}

    z_b4_rx = -2.101939 + 0.242476 * rx_dir_slope[:6341] - 0.500525 * p5_op_gal[:6341] + 0.472152 * np.log(np.maximum(1e-6, 100.0 * rx["M1_ATR"].to_numpy(float)[:6341] / rx["FillPrice"].to_numpy(float)[:6341]))
    z_b4_p5 = -2.101939 + 0.242476 * p5_op_slope[:6341] - 0.500525 * p5_op_gal[:6341] + 0.472152 * np.log(np.maximum(1e-6, 100.0 * p5_op_atr[:6341] / p5_op_refp[:6341]))
    b4_flips_6341 = int(np.sum((z_b4_rx <= -3.955958) != (z_b4_p5 <= -3.955958)))
    b4_flip_sids = rx["SetupID"].to_numpy()[:6341][(z_b4_rx <= -3.955958) != (z_b4_p5 <= -3.955958)].tolist()

    pd.DataFrame(gann_mismatch_rows).to_csv(RES / "04_phase5_feature_parity_discrepancies.csv", index=False)

    summary = {
        "file_audited": p5_path.name,
        "aborted_run1_csv": {"filename": p5_aborted.name, "lines": len(aborted_lines), "data_rows": len(aborted_lines) - 1},
        "schema_columns_count": int(len(p5.columns)),
        "signal_ids_contiguous_1_to_7637": sig_ids_ok,
        "unique_run_id": run_ids[0],
        "cross_check_vs_FAM_R33_all_7637": {
            "SignalTime_exact_7637": r33_sig_time_exact,
            "Direction_exact_7637": r33_side_exact,
            "ConcurrencyBlocked_exact_7637": concur_r33_exact,
        },
        "full_run_7637_accounting": full_slice,
        "pre_stopout_7237_accounting": pre_so_slice,
        "execution_failed_events_all_3": exec_failed_rows,
        "zero_lookahead_causality_audit": causality,
        "feature_parity_vs_R34B_and_GannCSV_all_6698_evaluated": {
            "RSI_M5_Shift1_MaxAbsDiff": float(np.max(rsi1_diff)),
            "RSI_M5_Shift6_MaxAbsDiff": float(np.max(rsi6_diff)),
            "RSI_M5_Slope5_MaxAbsDiff": float(np.max(slope_diff)),
            "ATR_M1_MaxAbsDiff_vs_R34B": float(np.max(atr_diff)),
            "M5_ClosedBar_Mismatches_vs_R34B": cb5_mismatch,
            "M1_ClosedBar_Mismatches_vs_R34B": cb1_mismatch,
            "Gann_M15_Exact_Matches_6698": f"{n_ev - len(gann_mismatch_rows)}/{n_ev}",
            "Gann_M15_Mismatch_Count": len(gann_mismatch_rows),
            "Gann_M15_Mismatches_Sample": gann_mismatch_rows[:10],
        },
        "setup_id_bijection_and_RX_parity_6695": {
            "SetupID_1_to_6695_Exact_Bijection": sid_bijection_ok,
            "Direction_Exact_Bijection": dir_bijection_ok,
            "MaxAbsDiff_M5_Slope5_vs_RX_6695": float(np.max(np.abs(p5_op_slope - rx_dir_slope))),
            "MaxAbsDiff_ATR_M1_vs_RX2dec_6695": float(np.max(np.abs(p5_op_atr - rx["M1_ATR"].to_numpy(float)))),
            "MaxAbsDiff_RefPrice_vs_PlannedEntry_6695": float(np.max(np.abs(p5_op_refp - rx["PlannedEntry"].to_numpy(float)))),
            "B1_Flips_RealMT5_vs_RX_6341": b1_flips,
            "B3_Flips_RealMT5_vs_RX_6341": b3_flips,
            "B4_70_Flips_RealMT5_vs_RX2dec_6341": b4_flips_6341,
            "B4_70_Flip_SetupIDs_6341": b4_flip_sids,
        },
    }
    (RES / "04_phase5_signalgate_audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
