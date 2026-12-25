#!/usr/bin/env python3
"""
Phase 5.1 — Script 03: Four-Way Stop Overlap Audit (Task 6), Common vs Concurrency-Freed
Setups & Static-vs-Actual Waterfalls (Task 8), and Exact T05-vs-T02 Economic Paradox Bridge.

Outputs:
  - FAM_Phase_5_1_Stop_Overlap.csv (top-level required deliverable)
  - results/03_stop_overlap_summary.json
  - results/03_static_vs_actual_and_concurrency.csv
  - results/03_pairwise_economic_bridges.csv
  - results/03_t05_vs_t02_paradox_decomposition.json
"""
from __future__ import annotations

import json
import pathlib
from typing import Dict, Any, List, Tuple

import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_DIR = REPO_ROOT / "FAM_Phase_5_1_Four_Way_Audit"
RES_DIR = OUT_DIR / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p51_cache")

RUNS = ["T00", "T02", "T01", "T05"]


def load_run_universe(run_code: str) -> pd.DataFrame:
    rdir = CACHE_DIR / run_code
    sg = pd.read_csv(sorted(rdir.glob("Phase5_SignalGate_*.csv"))[0], encoding="utf-8-sig")
    lb = pd.read_csv(sorted(rdir.glob("RX_*_Labels.csv"))[0], encoding="utf-8-sig")
    ft = pd.read_csv(
        sorted(rdir.glob("RX_*_Features.csv"))[0],
        encoding="utf-8-sig",
        usecols=["SetupID", "RoomAgainstATR_H4", "CounterEMA200", "M1_ADX", "M5_ADX", "M15_ADX", "H4_ATR", "M1_ATR"],
    )
    spr = pd.read_csv(
        sorted(rdir.glob("StepPlacementResearch_*.csv"))[0],
        skiprows=1,
        encoding="utf-8-sig",
        usecols=["SetupID", "StepNo", "BaseATRDistance"],
    )
    spr1 = spr[spr["StepNo"] == 1][["SetupID", "BaseATRDistance"]].drop_duplicates("SetupID")

    sg["SetupID_int"] = pd.to_numeric(sg["SetupID"], errors="coerce")
    lb["SetupID"] = lb["SetupID"].astype(int)
    ft["SetupID"] = ft["SetupID"].astype(int)
    spr1["SetupID"] = spr1["SetupID"].astype(int)

    lb_enr = lb[["SetupID", "Step1FillTime", "CloseTime", "MaxStep", "FinalEvent", "FinalProfit", "IsCensored"]].merge(
        ft, on="SetupID", how="left"
    ).merge(spr1, on="SetupID", how="left")

    u = sg.merge(lb_enr, left_on="SetupID_int", right_on="SetupID", how="left", suffixes=("", "_lbl"))

    # Unified status per raw signal
    def classify_status(row: pd.Series) -> str:
        ex = row["ExecutionStatus"]
        if ex == "OPENED":
            if row["IsCensored"] == 1:
                return "EOT_CENSORED"
            return str(row["FinalEvent"])  # TP or STOP
        if ex == "SKIPPED_BY_FILTER":
            return "REJECT_FILTER"
        if ex == "NOT_ATTEMPTED":
            return "BYPASSED_CONCURRENCY"
        if ex == "EXECUTION_FAILED":
            return "EXECUTION_FAILED"
        return str(ex)

    u["UnifiedStatus"] = u.apply(classify_status, axis=1)
    return u


def main() -> None:
    uni: Dict[str, pd.DataFrame] = {r: load_run_universe(r) for r in RUNS}

    # Verify 100% 4-way SignalID / DecisionTime / Direction alignment across all 7,637 raw signals
    ref = uni["T00"][["SignalID", "SignalTime", "DecisionTime", "Direction", "PivotKeys"]].copy()
    for r in ["T02", "T01", "T05"]:
        cur = uni[r][["SignalID", "SignalTime", "DecisionTime", "Direction", "PivotKeys"]]
        assert ref.equals(cur), f"Signal universe mismatch between T00 and {r}!"
    print("[03] Verified 100% SignalID/DecisionTime/Direction/PivotKeys alignment across all 7,637 raw signals (T00, T02, T01, T05).")

    # Build wide 4-way signal master table
    master = ref.copy()
    master["DecisionDT"] = pd.to_datetime(master["DecisionTime"], format="%Y.%m.%d %H:%M:%S")
    master["Year"] = master["DecisionDT"].dt.year

    # Common deterministic signal features (verified 100% identical on AVAILABLE rows; take first non-null across runs)
    for col in ["RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5", "GannDirection", "GannAligned", "ATR_M1", "ReferencePrice"]:
        vals = pd.concat([uni[r][col] for r in RUNS], axis=1)
        master[col] = vals.bfill(axis=1).iloc[:, 0]

    # Reconstruct offline deterministic B1 (RSI_M5) and B3 (RSI_GANN_M15) scores for ALL signals where features exist
    # Note: Phase5_SignalGate logs RiskScore on AVAILABLE rows; we can also compute exact formula from RSI_M5_Slope5 & GannAligned!
    for r in RUNS:
        u = uni[r]
        master[f"{r}_GateDecision"] = u["GateDecision"]
        master[f"{r}_Concurrency"] = u["ConcurrencyStatus"]
        master[f"{r}_ExecStatus"] = u["ExecutionStatus"]
        master[f"{r}_Status"] = u["UnifiedStatus"]
        master[f"{r}_SetupID"] = u["SetupID_int"]
        master[f"{r}_RiskScore"] = u["RiskScore"]
        master[f"{r}_MaxStep"] = u["MaxStep"]
        master[f"{r}_PnL"] = u["FinalProfit"]
        master[f"{r}_BaseATRDist"] = u["BaseATRDistance"]
        master[f"{r}_RoomH4"] = u["RoomAgainstATR_H4"]
        master[f"{r}_CounterEMA200"] = u["CounterEMA200"]
        master[f"{r}_M5_ADX"] = u["M5_ADX"]

    # Check formula exactness on AVAILABLE rows for static filter simulation
    # T02: RiskScore <= -0.759700 where RiskScore = Dir_RSI_M5_Slope5 (let's verify sign!)
    avail_t02 = uni["T02"][uni["T02"]["ConcurrencyStatus"] == "AVAILABLE"]
    dir_sign = np.where(avail_t02["Direction"] == "BUY", 1.0, -1.0)
    # Verify exact relationship between RSI_M5_Slope5 and T02 RiskScore
    diff_plus = np.max(np.abs(avail_t02["RiskScore"] - avail_t02["RSI_M5_Slope5"]))
    diff_dir = np.max(np.abs(avail_t02["RiskScore"] - dir_sign * avail_t02["RSI_M5_Slope5"]))
    diff_neg_dir = np.max(np.abs(avail_t02["RiskScore"] - (-dir_sign * avail_t02["RSI_M5_Slope5"])))
    print(f"[03] T02 RiskScore formula check: |RS-slope|={diff_plus:.8f}, |RS-dir*slope|={diff_dir:.8f}, |RS+dir*slope|={diff_neg_dir:.8f}")

    # Verify T05 RiskScore formula on T05 AVAILABLE rows
    avail_t05 = uni["T05"][uni["T05"]["ConcurrencyStatus"] == "AVAILABLE"]
    # B3 = -4.161084 threshold; check formula: -3.997499 * GannAligned + dir_term
    # We know B3 = 0.08823529...*something or z-score? Actually let's check directly from T05 source/logged scores!
    # Even better: check if T00's 6,694 completed setups have T05 RiskScore logged in T05, or compute exact B3 from MQ5!
    t00_comp_mask = master["T00_Status"].isin(["TP", "STOP"])
    print(
        "[03] Coverage of T00 completed setups (6,694) with logged RiskScore:",
        {r: int(master.loc[t00_comp_mask, f"{r}_RiskScore"].notna().sum()) for r in ["T02", "T01", "T05"]},
    )

    # Fit exact linear coefficients of B1 & B3 from logged AVAILABLE rows (should have max residual < 1e-5!)
    # B1 (T02/T01): RiskScore = f(RSI_M5_Slope5, Direction)
    # B3 (T05): RiskScore = c0 + c1 * (dir_slope) + c2 * GannAligned
    # RSI_M5_Slope5 in Phase5_SignalGate is ALREADY direction-signed (|T02_RiskScore - RSI_M5_Slope5| == 0.00000000)!
    master["Dir_RSI_M5_Slope5"] = master["RSI_M5_Slope5"]

    # Check B1 exactness on T02 AVAILABLE
    b1_ok = master["T02_RiskScore"].notna()
    X1 = np.column_stack([np.ones(b1_ok.sum()), master.loc[b1_ok, "Dir_RSI_M5_Slope5"]])
    c_b1, _, _, _ = np.linalg.lstsq(X1, master.loc[b1_ok, "T02_RiskScore"], rcond=None)
    res_b1 = float(np.max(np.abs(X1 @ c_b1 - master.loc[b1_ok, "T02_RiskScore"])))

    b3_ok = master["T05_RiskScore"].notna()
    X3 = np.column_stack([np.ones(b3_ok.sum()), master.loc[b3_ok, "Dir_RSI_M5_Slope5"], master.loc[b3_ok, "GannAligned"]])
    c_b3, _, _, _ = np.linalg.lstsq(X3, master.loc[b3_ok, "T05_RiskScore"], rcond=None)
    res_b3 = float(np.max(np.abs(X3 @ c_b3 - master.loc[b3_ok, "T05_RiskScore"])))
    print(f"[03] Exact formula fit: B1 coeffs={c_b1.round(6)} max_resid={res_b1:.8f} | B3 coeffs={c_b3.round(6)} max_resid={res_b3:.8f}")
    assert res_b1 < 1e-4 and res_b3 < 1e-4, "Formula reconstruction residual too high!"

    # Compute exact static offline scores for ALL 6,694 T00 completed setups (using T00's exact logged features!)
    t00_dir_slope = uni["T00"]["RSI_M5_Slope5"]
    t00_gann_al = uni["T00"]["GannAligned"]
    master["Static_B1_Score"] = c_b1[0] + c_b1[1] * t00_dir_slope
    master["Static_B3_Score"] = c_b3[0] + c_b3[1] * t00_dir_slope + c_b3[2] * t00_gann_al

    # Double-check 100.0% decision agreement on AVAILABLE rows where both T00 and filter ran
    thresholds = {"T02": (-0.759700, "Static_B1_Score"), "T01": (-1.318500, "Static_B1_Score"), "T05": (-4.161084, "Static_B3_Score")}
    for r, (thr, scol) in thresholds.items():
        both_av = (master["T00_Concurrency"] == "AVAILABLE") & (master[f"{r}_Concurrency"] == "AVAILABLE")
        pred_allow = master.loc[both_av, scol] <= thr
        actual_allow = master.loc[both_av, f"{r}_GateDecision"] == "ALLOW"
        disagree = int((pred_allow != actual_allow).sum())
        print(f"[03] Static formula vs actual {r} GateDecision on {both_av.sum():,} shared AVAILABLE rows: disagreements={disagree}")
        assert disagree == 0, f"Static formula disagreed on {disagree} rows for {r}!"

    # =========================================================================
    # TASK 6: COMPLETE FOUR-WAY STOP OVERLAP AUDIT
    # =========================================================================
    stop_any = (
        (master["T00_Status"] == "STOP")
        | (master["T02_Status"] == "STOP")
        | (master["T01_Status"] == "STOP")
        | (master["T05_Status"] == "STOP")
    )
    df_stops = master[stop_any].copy().reset_index(drop=True)
    for r in RUNS:
        df_stops[f"IsStop_{r}"] = (df_stops[f"{r}_Status"] == "STOP").astype(int)

    df_stops["Stop_Runs_Count"] = df_stops[[f"IsStop_{r}" for r in RUNS]].sum(axis=1)
    df_stops["Stop_Pattern"] = df_stops.apply(
        lambda row: "+".join([r for r in RUNS if row[f"IsStop_{r}"] == 1]), axis=1
    )
    df_stops["T05_Stop_Category"] = np.where(
        df_stops["IsStop_T05"] == 0,
        "NOT_IN_T05",
        np.where(
            df_stops["Stop_Runs_Count"] == 4,
            "CORE_ALL_4_RUNS",
            np.where(
                df_stops["Stop_Runs_Count"] == 1,
                "UNIQUE_TO_T05_ONLY",
                np.where(
                    df_stops["IsStop_T00"] == 0,
                    "T05_CONCURRENCY_FREED_NOT_IN_T00",
                    "SHARED_SUBSET_WITH_T00",
                ),
            ),
        ),
    )
    # First non-null RoomH4 / CounterEMA200 / M5_ADX / BaseATRDist across runs where opened
    for feat_sfx in ["RoomH4", "CounterEMA200", "M5_ADX", "BaseATRDist"]:
        vals = pd.concat([df_stops[f"{r}_{feat_sfx}"] for r in RUNS], axis=1)
        df_stops[f"Feat_{feat_sfx}"] = vals.bfill(axis=1).iloc[:, 0]

    # Export clean top-level FAM_Phase_5_1_Stop_Overlap.csv
    stop_export_cols = [
        "SignalID", "DecisionTime", "Year", "Direction",
        "Stop_Runs_Count", "Stop_Pattern", "T05_Stop_Category",
        "IsStop_T00", "IsStop_T02", "IsStop_T01", "IsStop_T05",
        "T00_Status", "T02_Status", "T01_Status", "T05_Status",
        "T00_PnL", "T02_PnL", "T01_PnL", "T05_PnL",
        "T00_MaxStep", "T02_MaxStep", "T01_MaxStep", "T05_MaxStep",
        "RSI_M5_Slope5", "Dir_RSI_M5_Slope5", "GannAligned", "GannDirection", "ATR_M1",
        "T02_RiskScore", "T05_RiskScore",
        "Feat_BaseATRDist", "Feat_RoomH4", "Feat_CounterEMA200", "Feat_M5_ADX",
    ]
    df_stops[stop_export_cols].to_csv(OUT_DIR / "FAM_Phase_5_1_Stop_Overlap.csv", index=False)

    # Stop overlap summary statistics
    pattern_counts = df_stops["Stop_Pattern"].value_counts().to_dict()
    t05_stops = df_stops[df_stops["IsStop_T05"] == 1]
    t05_vs_others = {}
    for other in ["T00", "T02", "T01"]:
        both = int(((df_stops["IsStop_T05"] == 1) & (df_stops[f"IsStop_{other}"] == 1)).sum())
        t05_only = int(((df_stops["IsStop_T05"] == 1) & (df_stops[f"IsStop_{other}"] == 0)).sum())
        other_only = int(((df_stops["IsStop_T05"] == 0) & (df_stops[f"IsStop_{other}"] == 1)).sum())
        t05_only_reasons = df_stops.loc[(df_stops["IsStop_T05"] == 1) & (df_stops[f"IsStop_{other}"] == 0), f"{other}_Status"].value_counts().to_dict()
        other_only_reasons = df_stops.loc[(df_stops["IsStop_T05"] == 0) & (df_stops[f"IsStop_{other}"] == 1), "T05_Status"].value_counts().to_dict()
        t05_vs_others[other] = {
            "both_stop": both,
            "t05_stop_other_not": t05_only,
            "t05_only_other_status": t05_only_reasons,
            "other_stop_t05_not": other_only,
            "other_only_t05_status": other_only_reasons,
            "jaccard_index": round(both / (both + t05_only + other_only), 4),
        }

    # All-pairs stop overlap matrix
    pair_overlap = {}
    for i, r1 in enumerate(RUNS):
        for r2 in RUNS[i + 1 :]:
            b = int(((df_stops[f"IsStop_{r1}"] == 1) & (df_stops[f"IsStop_{r2}"] == 1)).sum())
            o1 = int(((df_stops[f"IsStop_{r1}"] == 1) & (df_stops[f"IsStop_{r2}"] == 0)).sum())
            o2 = int(((df_stops[f"IsStop_{r1}"] == 0) & (df_stops[f"IsStop_{r2}"] == 1)).sum())
            pair_overlap[f"{r1}_vs_{r2}"] = {"both": b, f"{r1}_only": o1, f"{r2}_only": o2, "jaccard": round(b / (b + o1 + o2), 4)}

    stop_summary = {
        "union_total_unique_stop_signals": int(len(df_stops)),
        "per_run_stop_counts": {r: int(df_stops[f"IsStop_{r}"].sum()) for r in RUNS},
        "pattern_counts": pattern_counts,
        "t05_category_counts": t05_stops["T05_Stop_Category"].value_counts().to_dict(),
        "t05_vs_others": t05_vs_others,
        "all_pairs_overlap": pair_overlap,
        "t05_unique_stops_details": t05_stops[t05_stops["Stop_Runs_Count"] == 1][
            ["SignalID", "DecisionTime", "Year", "Direction", "T00_Status", "T02_Status", "T01_Status", "T05_PnL", "T05_MaxStep", "Dir_RSI_M5_Slope5", "GannAligned", "ATR_M1"]
        ].to_dict("records"),
        "t05_not_in_t00_stops_details": t05_stops[t05_stops["IsStop_T00"] == 0][
            ["SignalID", "DecisionTime", "Year", "Direction", "T00_Status", "T02_Status", "T01_Status", "T05_PnL", "T05_MaxStep", "Dir_RSI_M5_Slope5", "GannAligned", "ATR_M1"]
        ].to_dict("records"),
    }
    (RES_DIR / "03_stop_overlap_summary.json").write_text(json.dumps(stop_summary, indent=2), encoding="utf-8")

    # =========================================================================
    # TASK 8A: STATIC OFFLINE vs ACTUAL MT5 & COMMON vs CONCURRENCY-FREED (vs T00)
    # =========================================================================
    t00_comp = master[t00_comp_mask].copy()
    t00_net = float(t00_comp["T00_PnL"].sum())
    t00_stops = int((t00_comp["T00_Status"] == "STOP").sum())

    conc_rows: List[Dict[str, Any]] = []
    for r in ["T02", "T01", "T05"]:
        thr, scol = thresholds[r]
        # 1. Static offline simulation on T00's 6,694 completed setups
        st_keep = t00_comp[t00_comp[scol] <= thr]
        st_rej = t00_comp[t00_comp[scol] > thr]
        st_keep_gp = float(st_keep.loc[st_keep["T00_PnL"] > 0, "T00_PnL"].sum())
        st_keep_gl = float(st_keep.loc[st_keep["T00_PnL"] < 0, "T00_PnL"].sum())
        st_keep_net = float(st_keep["T00_PnL"].sum())
        st_keep_pf = st_keep_gp / abs(st_keep_gl) if st_keep_gl < 0 else float("inf")
        st_keep_stops = int((st_keep["T00_Status"] == "STOP").sum())
        st_rej_stops = int((st_rej["T00_Status"] == "STOP").sum())
        st_rej_tp = int((st_rej["T00_Status"] == "TP").sum())
        st_rej_net = float(st_rej["T00_PnL"].sum())

        # 2. Actual MT5 decomposition vs T00 (on completed setups)
        r_comp_mask = master[f"{r}_Status"].isin(["TP", "STOP"])
        both_open = master[t00_comp_mask & r_comp_mask]
        r_only = master[(~t00_comp_mask) & r_comp_mask]
        t00_only = master[t00_comp_mask & (~r_comp_mask)]

        # Breakdown of r_only (why NOT in T00 completed?)
        r_freed = r_only[r_only["T00_Status"] == "BYPASSED_CONCURRENCY"]
        r_from_t00_ef = r_only[r_only["T00_Status"] == "EXECUTION_FAILED"]
        assert len(r_freed) + len(r_from_t00_ef) == len(r_only), f"{r}: unexpected r_only T00 statuses: {r_only['T00_Status'].value_counts().to_dict()}"

        # Breakdown of t00_only (why NOT in r completed?)
        t00_rej_by_filter = t00_only[t00_only[f"{r}_Status"] == "REJECT_FILTER"]
        t00_byp_by_conc = t00_only[t00_only[f"{r}_Status"] == "BYPASSED_CONCURRENCY"]
        t00_ef_in_r = t00_only[t00_only[f"{r}_Status"] == "EXECUTION_FAILED"]
        assert len(t00_rej_by_filter) + len(t00_byp_by_conc) + len(t00_ef_in_r) == len(t00_only)

        # Residual execution drift on BOTH_OPENED
        exec_drift = float((both_open[f"{r}_PnL"] - both_open["T00_PnL"]).sum())
        n_drift_rows = int((np.abs(both_open[f"{r}_PnL"] - both_open["T00_PnL"]) > 1e-6).sum())
        # Verify exact $0.00 waterfall: T00_Net + (-t00_rej_net) + (-t00_byp_net) + (-t00_ef_net) + exec_drift + r_freed_net + r_from_t00_ef_net == R_Actual_Net
        r_actual_net = float(master.loc[r_comp_mask, f"{r}_PnL"].sum())
        reconstructed = (
            t00_net
            - float(t00_rej_by_filter["T00_PnL"].sum())
            - float(t00_byp_by_conc["T00_PnL"].sum())
            - float(t00_ef_in_r["T00_PnL"].sum())
            + exec_drift
            + float(r_freed[f"{r}_PnL"].sum())
            + float(r_from_t00_ef[f"{r}_PnL"].sum())
        )
        assert abs(reconstructed - r_actual_net) < 0.01, f"{r}: waterfall residual {reconstructed - r_actual_net}"

        # Static vs Actual gap
        static_vs_actual_net_gap = r_actual_net - st_keep_net
        # Exact bridge from Static Keep -> Actual MT5:
        # Actual_Net = Static_Keep_Net + exec_drift + r_freed_net + r_from_t00_ef_net - (t00_byp_that_passed_gate) - (t00_ef_that_passed_gate)
        # Note: t00_byp_by_conc might contain some rows that would have failed gate AND some that would have passed gate!
        byp_would_pass = t00_byp_by_conc[t00_byp_by_conc[scol] <= thr]
        byp_would_rej = t00_byp_by_conc[t00_byp_by_conc[scol] > thr]
        ef_would_pass = t00_ef_in_r[t00_ef_in_r[scol] <= thr]
        bridge_check = (
            st_keep_net
            + exec_drift
            + float(r_freed[f"{r}_PnL"].sum())
            + float(r_from_t00_ef[f"{r}_PnL"].sum())
            - float(byp_would_pass["T00_PnL"].sum())
            - float(ef_would_pass["T00_PnL"].sum())
        )
        assert abs(bridge_check - r_actual_net) < 0.01, f"{r}: static-to-actual bridge residual {bridge_check - r_actual_net}"

        def bucket_stats(df_b: pd.DataFrame, run_col_prefix: str) -> Dict[str, Any]:
            n = int(len(df_b))
            st = int((df_b[f"{run_col_prefix}_Status"] == "STOP").sum())
            tp = int((df_b[f"{run_col_prefix}_Status"] == "TP").sum())
            s4 = int((df_b[f"{run_col_prefix}_MaxStep"] >= 4).sum())
            pnl = float(df_b[f"{run_col_prefix}_PnL"].sum())
            gp = float(df_b.loc[df_b[f"{run_col_prefix}_PnL"] > 0, f"{run_col_prefix}_PnL"].sum())
            gl = float(df_b.loc[df_b[f"{run_col_prefix}_PnL"] < 0, f"{run_col_prefix}_PnL"].sum())
            return {
                "n": n, "tp": tp, "stop": st,
                "stop_pct": round(100.0 * st / n, 4) if n else 0.0,
                "s4_pct": round(100.0 * s4 / n, 4) if n else 0.0,
                "net": round(pnl, 2), "gp": round(gp, 2), "gl": round(gl, 2),
                "avg_tp": round(float(df_b.loc[df_b[f"{run_col_prefix}_Status"] == "TP", f"{run_col_prefix}_PnL"].mean()), 4) if tp else 0.0,
                "avg_atr": round(float(df_b["ATR_M1"].mean()), 4) if n else 0.0,
            }

        bs_common = bucket_stats(both_open, r)
        bs_freed = bucket_stats(r_freed, r)
        bs_t00_ef = bucket_stats(r_from_t00_ef, r)
        bs_byp_pass = bucket_stats(byp_would_pass, "T00")

        conc_rows.append({
            "Run": r,
            # Static Offline on T00 Completed (6,694)
            "Static_Keep_N": int(len(st_keep)),
            "Static_Keep_TP": int((st_keep["T00_Status"] == "TP").sum()),
            "Static_Keep_STOP": st_keep_stops,
            "Static_Keep_StopRate_Pct": round(100.0 * st_keep_stops / len(st_keep), 4),
            "Static_Keep_Net_USD": round(st_keep_net, 2),
            "Static_Keep_PF": round(st_keep_pf, 6),
            "Static_Reject_N": int(len(st_rej)),
            "Static_Reject_TP": st_rej_tp,
            "Static_Reject_STOP": st_rej_stops,
            "Static_Reject_Net_USD": round(st_rej_net, 2),
            # Actual MT5 Completed
            "Actual_Completed_N": int(r_comp_mask.sum()),
            "Actual_Completed_STOP": int((master.loc[r_comp_mask, f"{r}_Status"] == "STOP").sum()),
            "Actual_Completed_Net_USD": round(r_actual_net, 2),
            "Actual_Minus_Static_Net_USD": round(static_vs_actual_net_gap, 2),
            # Common vs Concurrency-Freed Decomposition
            "Common_BothOpened_N": bs_common["n"],
            "Common_TP": bs_common["tp"],
            "Common_STOP": bs_common["stop"],
            "Common_StopRate_Pct": bs_common["stop_pct"],
            "Common_Step4Plus_Pct": bs_common["s4_pct"],
            "Common_Net_USD": bs_common["net"],
            "Common_AvgTP_USD": bs_common["avg_tp"],
            "Common_AvgATR_M1": bs_common["avg_atr"],
            "Common_ExecDrift_Rows": n_drift_rows,
            "Common_ExecDrift_USD": round(exec_drift, 2),
            "ConcFreed_N": bs_freed["n"],
            "ConcFreed_TP": bs_freed["tp"],
            "ConcFreed_STOP": bs_freed["stop"],
            "ConcFreed_StopRate_Pct": bs_freed["stop_pct"],
            "ConcFreed_Step4Plus_Pct": bs_freed["s4_pct"],
            "ConcFreed_Net_USD": bs_freed["net"],
            "ConcFreed_GrossProfit_USD": bs_freed["gp"],
            "ConcFreed_GrossLoss_USD": bs_freed["gl"],
            "ConcFreed_AvgTP_USD": bs_freed["avg_tp"],
            "ConcFreed_AvgATR_M1": bs_freed["avg_atr"],
            "From_T00_ExecFail_N": bs_t00_ef["n"],
            "From_T00_ExecFail_Net_USD": bs_t00_ef["net"],
            "ConcLost_PassedGate_N": bs_byp_pass["n"],
            "ConcLost_PassedGate_STOP": bs_byp_pass["stop"],
            "ConcLost_PassedGate_Net_USD": bs_byp_pass["net"],
            "ConcLost_Total_In_T00_N": int(len(t00_byp_by_conc)),
            "ConcLost_WouldHaveRejected_N": int(len(byp_would_rej)),
            "ExecFail_In_Run_PassedGate_N": int(len(ef_would_pass)),
            "ExecFail_In_Run_PassedGate_Net_USD": round(float(ef_would_pass["T00_PnL"].sum()), 2),
            "Net_Concurrency_Effect_Actual_Minus_Static_USD": round(static_vs_actual_net_gap, 2),
            "Bridge_Residual_USD": round(bridge_check - r_actual_net, 6),
        })

    df_conc = pd.DataFrame(conc_rows)
    df_conc.to_csv(RES_DIR / "03_static_vs_actual_and_concurrency.csv", index=False)

    # =========================================================================
    # TASK 8B: EXACT PAIRWISE ECONOMIC BRIDGES (ESPECIALLY T05 vs T02 PARADOX!)
    # =========================================================================
    pairs: List[Tuple[str, str]] = [("T05", "T02"), ("T05", "T01"), ("T01", "T02")]
    bridge_rows: List[Dict[str, Any]] = []
    paradox_detail: Dict[str, Any] = {}

    for rA, rB in pairs:
        mA = master[f"{rA}_Status"].isin(["TP", "STOP"])
        mB = master[f"{rB}_Status"].isin(["TP", "STOP"])
        both = master[mA & mB]
        onlyA = master[mA & (~mB)]
        onlyB = master[(~mA) & mB]

        netA = float(master.loc[mA, f"{rA}_PnL"].sum())
        netB = float(master.loc[mB, f"{rB}_PnL"].sum())
        diff_total = netA - netB

        drift_both = float((both[f"{rA}_PnL"] - both[f"{rB}_PnL"]).sum())
        net_onlyA = float(onlyA[f"{rA}_PnL"].sum())
        net_onlyB = float(onlyB[f"{rB}_PnL"].sum())
        assert abs((drift_both + net_onlyA - net_onlyB) - diff_total) < 0.01

        # Sub-buckets of onlyA by rB status, and onlyB by rA status
        for bucket_name, df_sub, side_run, other_run in [
            (f"SHARED_BOTH_OPENED ({rA}∩{rB})", both, rA, rB),
            (f"ONLY_{rA}_ALL", onlyA, rA, rB),
            (f"ONLY_{rA}_B_REJECTED_BY_FILTER", onlyA[onlyA[f"{rB}_Status"] == "REJECT_FILTER"], rA, rB),
            (f"ONLY_{rA}_B_BYPASSED_CONC", onlyA[onlyA[f"{rB}_Status"] == "BYPASSED_CONCURRENCY"], rA, rB),
            (f"ONLY_{rA}_B_EXEC_FAILED", onlyA[onlyA[f"{rB}_Status"] == "EXECUTION_FAILED"], rA, rB),
            (f"ONLY_{rB}_ALL", onlyB, rB, rA),
            (f"ONLY_{rB}_A_REJECTED_BY_FILTER", onlyB[onlyB[f"{rA}_Status"] == "REJECT_FILTER"], rB, rA),
            (f"ONLY_{rB}_A_BYPASSED_CONC", onlyB[onlyB[f"{rA}_Status"] == "BYPASSED_CONCURRENCY"], rB, rA),
            (f"ONLY_{rB}_A_EXEC_FAILED", onlyB[onlyB[f"{rA}_Status"] == "EXECUTION_FAILED"], rB, rA),
        ]:
            n = int(len(df_sub))
            tp_m = df_sub[f"{side_run}_Status"] == "TP"
            st_m = df_sub[f"{side_run}_Status"] == "STOP"
            n_tp = int(tp_m.sum())
            n_st = int(st_m.sum())
            tp_pnl = float(df_sub.loc[tp_m, f"{side_run}_PnL"].sum())
            st_pnl = float(df_sub.loc[st_m, f"{side_run}_PnL"].sum())
            tot_pnl = tp_pnl + st_pnl
            contrib_to_A_minus_B = drift_both if "SHARED" in bucket_name else (tot_pnl if side_run == rA else -tot_pnl)
            bridge_rows.append({
                "Pair": f"{rA}_minus_{rB}",
                "Bucket": bucket_name,
                "Evaluated_In_Run": side_run,
                "N_Completed": n,
                "TP_Count": n_tp,
                "STOP_Count": n_st,
                "Stop_Rate_Pct": round(100.0 * n_st / n, 4) if n else 0.0,
                "Step4Plus_Pct": round(100.0 * float((df_sub[f"{side_run}_MaxStep"] >= 4).sum()) / n, 4) if n else 0.0,
                "TP_PnL_USD": round(tp_pnl, 2),
                "STOP_PnL_USD": round(st_pnl, 2),
                "Bucket_Net_USD": round(tot_pnl, 2),
                "Contrib_To_A_Minus_B_USD": round(contrib_to_A_minus_B, 2),
                "Avg_TP_USD": round(tp_pnl / n_tp, 4) if n_tp else 0.0,
                "Avg_STOP_USD": round(st_pnl / n_st, 4) if n_st else 0.0,
                "Avg_ATR_M1": round(float(df_sub["ATR_M1"].mean()), 4) if n else 0.0,
                "Median_ATR_M1": round(float(df_sub["ATR_M1"].median()), 4) if n else 0.0,
                "Avg_BaseATRDist": round(float(df_sub[f"{side_run}_BaseATRDist"].mean()), 4) if n else 0.0,
                "Pct_GannAligned": round(100.0 * float(df_sub["GannAligned"].mean()), 2) if n else 0.0,
                "Avg_RoomAgainstATR_H4": round(float(df_sub[f"{side_run}_RoomH4"].mean()), 4) if n else 0.0,
                "Pct_CounterEMA200": round(100.0 * float(df_sub[f"{side_run}_CounterEMA200"].mean()), 2) if n else 0.0,
                "Pct_In_2026": round(100.0 * float((df_sub["Year"] == 2026).mean()), 2) if n else 0.0,
            })

        if (rA, rB) == ("T05", "T02"):
            # Deep-dive T05 vs T02 paradox decomposition (by Period & by Event & by ATR/Gann mechanism)
            tpA = float(master.loc[master["T05_Status"] == "TP", "T05_PnL"].sum())
            tpB = float(master.loc[master["T02_Status"] == "TP", "T02_PnL"].sum())
            stA = float(master.loc[master["T05_Status"] == "STOP", "T05_PnL"].sum())
            stB = float(master.loc[master["T02_Status"] == "STOP", "T02_PnL"].sum())

            # Period decomposition of T05 - T02
            p_decomp = {}
            for pname, pmask in [("2014_2025", master["Year"] <= 2025), ("2026_YTD", master["Year"] == 2026)]:
                a_sub = master[mA & pmask]
                b_sub = master[mB & pmask]
                p_decomp[pname] = {
                    "T05_N": int(len(a_sub)), "T02_N": int(len(b_sub)),
                    "T05_STOP": int((a_sub["T05_Status"] == "STOP").sum()),
                    "T02_STOP": int((b_sub["T02_Status"] == "STOP").sum()),
                    "T05_TP_PnL": round(float(a_sub.loc[a_sub["T05_Status"] == "TP", "T05_PnL"].sum()), 2),
                    "T02_TP_PnL": round(float(b_sub.loc[b_sub["T02_Status"] == "TP", "T02_PnL"].sum()), 2),
                    "T05_STOP_PnL": round(float(a_sub.loc[a_sub["T05_Status"] == "STOP", "T05_PnL"].sum()), 2),
                    "T02_STOP_PnL": round(float(b_sub.loc[b_sub["T02_Status"] == "STOP", "T02_PnL"].sum()), 2),
                    "T05_Net": round(float(a_sub["T05_PnL"].sum()), 2),
                    "T02_Net": round(float(b_sub["T02_PnL"].sum()), 2),
                    "Delta_T05_minus_T02_Net": round(float(a_sub["T05_PnL"].sum() - b_sub["T02_PnL"].sum()), 2),
                    "Delta_TP_PnL": round(float(a_sub.loc[a_sub["T05_Status"] == "TP", "T05_PnL"].sum() - b_sub.loc[b_sub["T02_Status"] == "TP", "T02_PnL"].sum()), 2),
                    "Delta_STOP_PnL": round(float(a_sub.loc[a_sub["T05_Status"] == "STOP", "T05_PnL"].sum() - b_sub.loc[b_sub["T02_Status"] == "STOP", "T02_PnL"].sum()), 2),
                    "T05_Avg_ATR_M1": round(float(a_sub["ATR_M1"].mean()), 4),
                    "T02_Avg_ATR_M1": round(float(b_sub["ATR_M1"].mean()), 4),
                    "T05_Avg_BaseATRDist": round(float(a_sub["T05_BaseATRDist"].mean()), 4),
                    "T02_Avg_BaseATRDist": round(float(b_sub["T02_BaseATRDist"].mean()), 4),
                    "T05_Avg_TP_USD": round(float(a_sub.loc[a_sub["T05_Status"] == "TP", "T05_PnL"].mean()), 4),
                    "T02_Avg_TP_USD": round(float(b_sub.loc[b_sub["T02_Status"] == "TP", "T02_PnL"].mean()), 4),
                }

            # Exact price-volume decomposition of TP revenue gap: (N_TP_A - N_TP_B)*Avg_TP_B + N_TP_A*(Avg_TP_A - Avg_TP_B)
            n_tp_a = int((master["T05_Status"] == "TP").sum())
            n_tp_b = int((master["T02_Status"] == "TP").sum())
            avg_tp_a = tpA / n_tp_a
            avg_tp_b = tpB / n_tp_b
            tp_count_effect = (n_tp_a - n_tp_b) * avg_tp_b
            tp_yield_effect = n_tp_a * (avg_tp_a - avg_tp_b)

            # Same for STOP PnL gap
            n_st_a = int((master["T05_Status"] == "STOP").sum())
            n_st_b = int((master["T02_Status"] == "STOP").sum())
            avg_st_a = stA / n_st_a
            avg_st_b = stB / n_st_b
            st_count_effect = (n_st_a - n_st_b) * avg_st_b
            st_severity_effect = n_st_a * (avg_st_a - avg_st_b)

            paradox_detail = {
                "total_gap_T05_minus_T02_USD": round(diff_total, 2),
                "event_decomposition": {
                    "delta_TP_PnL_USD": round(tpA - tpB, 2),
                    "delta_STOP_PnL_USD": round(stA - stB, 2),
                    "tp_volume_effect_fewer_TPs_USD": round(tp_count_effect, 2),
                    "tp_unit_yield_compression_effect_USD": round(tp_yield_effect, 2),
                    "stop_count_savings_2_fewer_stops_USD": round(st_count_effect, 2),
                    "stop_unit_severity_effect_USD": round(st_severity_effect, 2),
                    "reconcile_sum_USD": round(tp_count_effect + tp_yield_effect + st_count_effect + st_severity_effect, 2),
                },
                "set_decomposition": {
                    "shared_both_opened_N": int(len(both)),
                    "shared_exec_drift_USD": round(drift_both, 2),
                    "only_T05_N": int(len(onlyA)),
                    "only_T05_Net_USD": round(net_onlyA, 2),
                    "only_T02_N": int(len(onlyB)),
                    "only_T02_Net_USD": round(net_onlyB, 2),
                    "contrib_only_T05_minus_only_T02_USD": round(net_onlyA - net_onlyB, 2),
                    "reconcile_sum_USD": round(drift_both + net_onlyA - net_onlyB, 2),
                },
                "period_decomposition": p_decomp,
            }

    df_bridge = pd.DataFrame(bridge_rows)
    df_bridge.to_csv(RES_DIR / "03_pairwise_economic_bridges.csv", index=False)
    (RES_DIR / "03_t05_vs_t02_paradox_decomposition.json").write_text(json.dumps(paradox_detail, indent=2), encoding="utf-8")

    # Console reporting
    print("\n" + "=" * 110)
    print("[03] TASK 6 — FOUR-WAY STOP OVERLAP SUMMARY")
    print("=" * 110)
    print(f"Union of all stops across T00/T02/T01/T05: {len(df_stops)} unique SignalIDs")
    print("Per-run stops:", stop_summary["per_run_stop_counts"])
    print("Exact Venn patterns:", pattern_counts)
    print("T05 Stop Categories:", stop_summary["t05_category_counts"])
    print("T05 vs Others:", json.dumps(t05_vs_others, indent=2))

    print("\n" + "=" * 110)
    print("[03] TASK 8A — STATIC OFFLINE vs ACTUAL MT5 & COMMON vs CONCURRENCY-FREED")
    print("=" * 110)
    c_cols = [
        "Run", "Static_Keep_N", "Static_Keep_STOP", "Static_Keep_Net_USD", "Static_Keep_PF",
        "Actual_Completed_N", "Actual_Completed_STOP", "Actual_Completed_Net_USD", "Actual_Minus_Static_Net_USD",
        "Common_BothOpened_N", "Common_STOP", "Common_StopRate_Pct", "Common_Net_USD",
        "ConcFreed_N", "ConcFreed_STOP", "ConcFreed_StopRate_Pct", "ConcFreed_Net_USD",
        "ConcLost_PassedGate_N", "ConcLost_PassedGate_STOP", "ConcLost_PassedGate_Net_USD",
    ]
    print(df_conc[c_cols].to_string(index=False))

    print("\n" + "=" * 110)
    print("[03] TASK 8B — T05 vs T02 ECONOMIC PARADOX BRIDGE (-$1,062.99)")
    print("=" * 110)
    print(json.dumps(paradox_detail, indent=2))
    print("\nPairwise Bridge Table (T05_minus_T02):")
    b_sub = df_bridge[df_bridge["Pair"] == "T05_minus_T02"]
    print(b_sub[["Bucket", "N_Completed", "TP_Count", "STOP_Count", "Stop_Rate_Pct", "TP_PnL_USD", "STOP_PnL_USD", "Bucket_Net_USD", "Contrib_To_A_Minus_B_USD", "Avg_TP_USD", "Avg_ATR_M1", "Avg_BaseATRDist", "Pct_GannAligned"]].to_string(index=False))
    print("[03] DONE.")


if __name__ == "__main__":
    main()
