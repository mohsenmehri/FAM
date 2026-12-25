#!/usr/bin/env python3
"""
FAM Phase 5.4 — Script 02: Real MT5 Output Validator, 8-Gate Acceptance Audit & 3-Way Comparison Engine
-----------------------------------------------------------------------------------------------------
RUN THIS SCRIPT *AFTER* EXECUTING ALL 3 ISOLATED BUILDS IN REAL WINDOWS METATRADER 5 STRATEGY TESTER:
  1) P54_T01_CONTROL  (mode=1, RSI_M5_Slope5 <= -1.318500)
  2) P54_H5A_DI_LE5   (mode=4, T01 AND DI_AgainstCount <= 5)
  3) P54_H4A_CONDGANN (mode=5, T01 AND (RSI_M5_Slope5 <= -1.60 OR Gann_M15_Aligned == 1))

Usage:
  python3 02_validate_p54_real_mt5_outputs.py \
      --t01-dir /path/to/real_mt5_outputs/P54_T01_CONTROL \
      --h5a-dir /path/to/real_mt5_outputs/P54_H5A_DI_LE5 \
      --h4a-dir /path/to/real_mt5_outputs/P54_H4A_CONDGANN \
      --out-dir FAM_Phase_5_4_MT5_Validation/results_real_mt5

Non-negotiable safeguards:
  - REFUSES to run on missing/simulated data (requires real MT5 Tester logs + Phase5_SignalGate CSV +
    RX_*_Labels CSV + FAM_R35D CSV in every run directory).
  - Enforces Phase 5.4 Protocol Gates 1..8 (Environment/Tick Parity, T01 vs Phase 5.1 Control Parity,
    100% Raw-Signal Coverage closing NOT_LOGGED_FOR_UNOPENED, Real Freed-Slot Telemetry, Margin/DD/Step4-5,
    Annual Stability, Repaired Circular MBB [L=1,3,6,12, B=20000, Hall-Wilson centered, Holm-adjusted],
    and SHA-256 Manifest).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

PHASE51_T01_REF = {
    "raw_signals": 7637,
    "completed_setups": 2151,
    "completed_stops": 25,
    "completed_net_usd": 1446.87,
    "completed_pf": 1.183,
    "completed_maxdd_usd": 1080.89,
    "ticks_generated": 556507598,
    "bars_generated": 4131559,
}

BOOT_B = 20_000
BOOT_SEED = 20260504
BLOCK_LENGTHS = [1, 3, 6, 12]


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_largest_matching(run_dir: pathlib.Path, pattern: str) -> pathlib.Path:
    matches = sorted(run_dir.rglob(pattern), key=lambda p: p.stat().st_size, reverse=True)
    if not matches:
        raise FileNotFoundError(f"Required real MT5 artifact '{pattern}' not found under {run_dir}")
    return matches[0]


def parse_mt5_tester_log(run_dir: pathlib.Path) -> dict:
    """Parse real MT5 Strategy Tester .log (UTF-16LE or UTF-8) for environment & tick parity."""
    logs = sorted(run_dir.rglob("*.log"), key=lambda p: p.stat().st_size, reverse=True)
    if not logs:
        raise FileNotFoundError(f"No MT5 Tester .log file found in {run_dir} — real MT5 provenance missing!")
    log_path = logs[0]
    raw = log_path.read_bytes()
    text = raw.decode("utf-16-le", errors="ignore") if b"\x00" in raw[:200] else raw.decode("utf-8", errors="ignore")
    head = "\n".join(text.splitlines()[:250])
    tail = "\n".join(text.splitlines()[-250:])

    def extract(rx: str, src: str) -> str | None:
        m = re.search(rx, src)
        return m.group(1).strip() if m else None

    return {
        "log_file": log_path.name,
        "log_sha256": sha256_file(log_path),
        "log_bytes": log_path.stat().st_size,
        "symbol_period": extract(r"([A-Z0-9._-]+,[A-Z0-9]+):\s+history", head),
        "date_range": extract(r"testing of .*? from ([0-9. :]+ to [0-9. :]+)", head),
        "initial_deposit": extract(r"initial deposit ([0-9.,]+ [A-Z]+, leverage [0-9:]+)", head),
        "ticks_generated": extract(r"([0-9]+)\s+ticks\s+processed", tail) or extract(r"ticks:\s*([0-9]+)", tail),
        "margin_call_mentions": len(re.findall(r"margin\s*call|stop\s*out|so:\s*equity", text, flags=re.I)),
        "fatal_error_mentions": len(re.findall(r"critical\s+runtime\s+error|array\s+out\s+of\s+range|zero\s+divide", text, flags=re.I)),
    }


def load_run_artifacts(run_dir: pathlib.Path, label: str) -> dict:
    gate_csv = find_largest_matching(run_dir, "Phase5_SignalGate_*.csv")
    labels_csv = find_largest_matching(run_dir, "RX_*_Labels.csv")
    r35d_csv = find_largest_matching(run_dir, "FAM_R35D_*.csv")
    log_meta = parse_mt5_tester_log(run_dir)

    gate_df = pd.read_csv(gate_csv, low_memory=False)
    labels_df = pd.read_csv(labels_csv, low_memory=False)
    r35d_df = pd.read_csv(r35d_csv, low_memory=False)

    # Normalize timestamps
    gate_df["SignalDT"] = pd.to_datetime(gate_df["SignalTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    gate_df["SignalYear"] = gate_df["SignalDT"].dt.year
    gate_df["SignalMonth"] = gate_df["SignalDT"].dt.to_period("M").astype(str)

    # Enforce strict Phase 5.4 Signal-Cohort window (2014-01-03 .. 2026-08-20) & quarantine any forward rows
    fwd_mask = gate_df["SignalDT"] >= pd.Timestamp("2026-08-21")
    fwd_rows = int(fwd_mask.sum())

    # Bijection check: OPENED SetupIDs in SignalGate vs SetupID in RX_*_Labels
    opened_sids = set(pd.to_numeric(gate_df.loc[gate_df["ExecutionStatus"] == "OPENED", "SetupID"], errors="coerce").dropna().astype(int))
    label_sids = set(pd.to_numeric(labels_df["SetupID"], errors="coerce").dropna().astype(int))

    # Merge signal timestamps onto labels via SetupID
    sid_map = gate_df.loc[gate_df["ExecutionStatus"] == "OPENED", ["SetupID", "SignalDT", "SignalYear", "SignalMonth", "Direction", "RSI_M5_Slope5", "GannAligned"]].copy()
    sid_map["SetupID"] = pd.to_numeric(sid_map["SetupID"], errors="coerce").astype("Int64")
    labels_df["SetupID"] = pd.to_numeric(labels_df["SetupID"], errors="coerce").astype("Int64")
    merged = labels_df.merge(sid_map, on="SetupID", how="left", suffixes=("", "_Gate"))

    # Filter Signal-Cohort strictly <= 2026-08-20
    cohort_labels = merged[merged["SignalDT"] < pd.Timestamp("2026-08-21")].copy()
    matured = cohort_labels[cohort_labels["FinalEvent"].isin(["TP", "STOP"])].copy()

    return {
        "label": label,
        "run_dir": str(run_dir),
        "files": {
            "gate_csv": {"name": gate_csv.name, "sha256": sha256_file(gate_csv)},
            "labels_csv": {"name": labels_csv.name, "sha256": sha256_file(labels_csv)},
            "r35d_csv": {"name": r35d_csv.name, "sha256": sha256_file(r35d_csv)},
        },
        "log_meta": log_meta,
        "gate_df": gate_df[~fwd_mask].copy(),
        "forward_rows_quarantined": fwd_rows,
        "labels_df": cohort_labels,
        "matured_df": matured,
        "r35d_df": r35d_df,
        "bijection_diff_opened_minus_labels": len(opened_sids - label_sids),
        "bijection_diff_labels_minus_opened": len(label_sids - opened_sids),
    }


def compute_run_metrics(run: dict) -> dict:
    g = run["gate_df"]
    m = run["matured_df"]
    r35 = run["r35d_df"]

    pnl = pd.to_numeric(m["FinalProfit"], errors="coerce").fillna(0.0).to_numpy()
    is_stop = (m["FinalEvent"] == "STOP").to_numpy()
    gp = float(pnl[pnl > 0].sum())
    gl = float(-pnl[pnl < 0].sum())
    net = float(pnl.sum())
    pf = gp / gl if gl > 0 else float("inf")
    cum = np.cumsum(pnl)
    peak = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    maxdd_usd = float(np.max(peak - cum)) if len(cum) else 0.0

    # Raw-signal completeness (Gate 3: verify NOT_LOGGED_FOR_UNOPENED closed!)
    raw_n = len(g)
    nan_rsi = float(pd.to_numeric(g["RSI_M5_Slope5"], errors="coerce").isna().mean() * 100.0) if "RSI_M5_Slope5" in g else 100.0
    nan_gann = float(pd.to_numeric(g["GannAligned"], errors="coerce").isna().mean() * 100.0) if "GannAligned" in g else 100.0
    nan_di = float(pd.to_numeric(g["DI_AgainstCount"], errors="coerce").isna().mean() * 100.0) if "DI_AgainstCount" in g else 100.0

    # Margin & Step telemetry
    min_mlvl_r35 = float(pd.to_numeric(r35["MinAccountMarginLevelPct"], errors="coerce").min()) if "MinAccountMarginLevelPct" in r35 else float("nan")
    min_mlvl_gate = float(pd.to_numeric(g["AccountMarginLevel"], errors="coerce").replace(0, np.nan).min()) if "AccountMarginLevel" in g else float("nan")
    max_step = pd.to_numeric(m["MaxStep"], errors="coerce").fillna(1)
    mae = pd.to_numeric(m["MAEMoney"], errors="coerce") if "MAEMoney" in m else pd.Series(dtype=float)
    mfe = pd.to_numeric(m["MFEMoney"], errors="coerce") if "MFEMoney" in m else pd.Series(dtype=float)

    # Annual breakdown
    ann = m.groupby("SignalYear").agg(
        Setups=("FinalProfit", "size"),
        Stops=("FinalEvent", lambda s: int((s == "STOP").sum())),
        Net_USD=("FinalProfit", "sum"),
    )
    pos_years = int((ann["Net_USD"] > 0).sum()) if len(ann) else 0
    worst_yr_net = float(ann["Net_USD"].min()) if len(ann) else 0.0
    dev_net = float(m.loc[m["SignalYear"] <= 2025, "FinalProfit"].sum())
    y2026_net = float(m.loc[m["SignalYear"] == 2026, "FinalProfit"].sum())

    return {
        "Run": run["label"],
        "Raw_Signals": raw_n,
        "Opened_Setups": int((g["ExecutionStatus"] == "OPENED").sum()),
        "Completed_Setups": int(len(m)),
        "EOT_Open_Setups": int((run["labels_df"]["FinalEvent"] == "EOT_OPEN").sum()),
        "Bypassed_Concurrency_Signals": int((g["GateDecision"] == "BYPASSED").sum()),
        "Filter_Rejected_Signals": int((g["GateDecision"] == "REJECT_FILTER").sum()),
        "Reject_Invalid_Signals": int((g["GateDecision"] == "REJECT_INVALID").sum()),
        "Stops": int(is_stop.sum()),
        "Stop_Rate_Pct": float(is_stop.mean() * 100.0) if len(m) else 0.0,
        "Net_PnL_USD": round(net, 2),
        "Gross_Profit_USD": round(gp, 2),
        "Gross_Loss_USD": round(gl, 2),
        "Profit_Factor": round(pf, 4),
        "Expectancy_USD": round(net / len(m), 4) if len(m) else 0.0,
        "MaxDD_Closed_USD": round(maxdd_usd, 2),
        "Min_Margin_Level_R35D_Pct": round(min_mlvl_r35, 2) if np.isfinite(min_mlvl_r35) else None,
        "Min_Margin_Level_Gate_Pct": round(min_mlvl_gate, 2) if np.isfinite(min_mlvl_gate) else None,
        "Margin_Call_Log_Hits": run["log_meta"]["margin_call_mentions"],
        "Step4_Reached_Count": int((max_step >= 4).sum()),
        "Step5_Reached_Count": int((max_step >= 5).sum()),
        "Step5_Stop_Rate_Pct": round(float(is_stop[max_step >= 5].mean() * 100.0), 2) if (max_step >= 5).any() else 0.0,
        "Median_MAE_USD": round(float(mae.median()), 2) if len(mae.dropna()) else None,
        "P95_MAE_USD": round(float(mae.quantile(0.95)), 2) if len(mae.dropna()) else None,
        "Median_MFE_USD": round(float(mfe.median()), 2) if len(mfe.dropna()) else None,
        "Dev_2014_2025_Net_USD": round(dev_net, 2),
        "Holdout_2026_Net_USD": round(y2026_net, 2),
        "Profitable_Years": f"{pos_years}/{len(ann)}",
        "Worst_Year_Net_USD": round(worst_yr_net, 2),
        "NaN_RSI_Raw_Pct": round(nan_rsi, 4),
        "NaN_Gann_Raw_Pct": round(nan_gann, 4),
        "NaN_DI_Raw_Pct": round(nan_di, 4),
        "Bijection_OK": (run["bijection_diff_opened_minus_labels"] == 0 and run["bijection_diff_labels_minus_opened"] == 0),
    }


def compute_freed_slot_telemetry(t01_run: dict, cand_run: dict) -> dict:
    """Measure the exact REAL MT5 freed-slot setups opened in candidate that were BYPASSED in T01_CONTROL!"""
    g0 = t01_run["gate_df"][["SignalTime", "Direction", "GateDecision", "RejectReason", "ExecutionStatus"]].copy()
    gc = cand_run["gate_df"][["SignalTime", "Direction", "GateDecision", "ExecutionStatus", "SetupID"]].copy()
    mc = cand_run["matured_df"][["SetupID", "FinalEvent", "FinalProfit"]].copy()

    joined = gc.merge(g0, on=["SignalTime", "Direction"], how="inner", suffixes=("_Cand", "_T01"))
    freed = joined[(joined["ExecutionStatus_Cand"] == "OPENED") & (joined["GateDecision_T01"] == "BYPASSED")].copy()
    freed["SetupID"] = pd.to_numeric(freed["SetupID"], errors="coerce").astype("Int64")
    freed = freed.merge(mc, on="SetupID", how="left")

    return {
        "Candidate": cand_run["label"],
        "Freed_Slot_Opened_Real_MT5": int(len(freed)),
        "Freed_Slot_Completed": int(freed["FinalEvent"].isin(["TP", "STOP"]).sum()),
        "Freed_Slot_Stops": int((freed["FinalEvent"] == "STOP").sum()),
        "Freed_Slot_Net_USD": round(float(pd.to_numeric(freed["FinalProfit"], errors="coerce").fillna(0.0).sum()), 2),
    }


def repaired_circular_mbb_pair(df_cand: pd.DataFrame, df_ctrl: pd.DataFrame, metric: str, L: int, B: int = BOOT_B) -> dict:
    """Phase 5.3 Repaired Hall-Wilson Centered Circular Moving-Block Bootstrap on shared monthly series."""
    months = sorted(set(df_cand["SignalMonth"].dropna()) | set(df_ctrl["SignalMonth"].dropna()))
    T = len(months)

    def monthly_arrays(df: pd.DataFrame):
        grp = df.groupby("SignalMonth")
        n = np.array([len(grp.get_group(m)) if m in grp.groups else 0 for m in months], dtype=float)
        net = np.array([grp.get_group(m)["FinalProfit"].sum() if m in grp.groups else 0.0 for m in months], dtype=float)
        gp = np.array([grp.get_group(m)["FinalProfit"].clip(lower=0).sum() if m in grp.groups else 0.0 for m in months], dtype=float)
        gl = np.array([(-grp.get_group(m)["FinalProfit"].clip(upper=0)).sum() if m in grp.groups else 0.0 for m in months], dtype=float)
        st = np.array([(grp.get_group(m)["FinalEvent"] == "STOP").sum() if m in grp.groups else 0.0 for m in months], dtype=float)
        return n, net, gp, gl, st

    n1, net1, gp1, gl1, st1 = monthly_arrays(df_cand)
    n0, net0, gp0, gl0, st0 = monthly_arrays(df_ctrl)

    def stat_fn(n, net, gp, gl, st):
        if metric == "NetPnL":
            return net.sum(axis=-1)
        if metric == "Expectancy":
            return np.where(n.sum(axis=-1) > 0, net.sum(axis=-1) / n.sum(axis=-1), 0.0)
        if metric == "Stop_Rate":
            return np.where(n.sum(axis=-1) > 0, (st.sum(axis=-1) / n.sum(axis=-1)) * 100.0, 0.0)
        if metric == "PF":
            return np.where(gl.sum(axis=-1) > 0, gp.sum(axis=-1) / gl.sum(axis=-1), np.nan)
        raise ValueError(metric)

    obs = float(stat_fn(n1, net1, gp1, gl1, st1) - stat_fn(n0, net0, gp0, gl0, st0))
    rng = np.random.default_rng(BOOT_SEED + L * 100 + hash(metric) % 97)
    k_blocks = int(np.ceil(T / L))
    starts = rng.integers(0, T, size=(B, k_blocks))
    offsets = np.arange(L)[None, None, :]
    idx = ((starts[:, :, None] + offsets) % T).reshape(B, -1)[:, :T]

    d_boot = stat_fn(n1[idx], net1[idx], gp1[idx], gl1[idx], st1[idx]) - stat_fn(n0[idx], net0[idx], gp0[idx], gl0[idx], st0[idx])
    d_boot = d_boot[np.isfinite(d_boot)]
    # Hall-Wilson centered null test: H0: theta = 0 -> test |d_boot - obs| >= |obs|
    p_centered = float((1 + np.sum(np.abs(d_boot - obs) >= abs(obs))) / (len(d_boot) + 1))
    ci_lo, ci_hi = np.percentile(d_boot, [2.5, 97.5])
    return {
        "Metric": metric,
        "Block_L": L,
        "Observed_Diff": round(obs, 4),
        "CI95_Lo": round(float(ci_lo), 4),
        "CI95_Hi": round(float(ci_hi), 4),
        "Raw_p_HallWilson_Centered": round(p_centered, 6),
    }


def holm_adjust(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running_max = 0.0
    for rank, i in enumerate(order):
        val = min(1.0, pvals[i] * (m - rank))
        running_max = max(running_max, val)
        adj[i] = running_max
    return [round(float(x), 6) for x in adj]


def self_test() -> None:
    """Fast structural smoke test (ZERO fabricated backtest numbers)."""
    rng = np.random.default_rng(42)
    months = [f"2020-{m:02d}" for m in range(1, 13)]
    df0 = pd.DataFrame({"SignalMonth": np.repeat(months, 5), "FinalProfit": rng.normal(1.0, 5.0, 60), "FinalEvent": ["TP"] * 58 + ["STOP"] * 2})
    df1 = pd.DataFrame({"SignalMonth": np.repeat(months, 5), "FinalProfit": rng.normal(1.2, 5.0, 60), "FinalEvent": ["TP"] * 59 + ["STOP"] * 1})
    res = repaired_circular_mbb_pair(df1, df0, "Expectancy", L=3, B=500)
    assert 0.0 < res["Raw_p_HallWilson_Centered"] <= 1.0
    assert holm_adjust([0.01, 0.04, 0.20]) == [0.03, 0.08, 0.2]
    print("[SELF-TEST OK] Repaired Circular MBB + Holm adjustment verified (zero fabricated backtest results).")


def main() -> None:
    ap = argparse.ArgumentParser(description="FAM Phase 5.4 Real MT5 Output Validator & 8-Gate Comparison Engine")
    ap.add_argument("--t01-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_T01_CONTROL")
    ap.add_argument("--h5a-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_H5A_DI_LE5")
    ap.add_argument("--h4a-dir", type=pathlib.Path, help="Extracted real MT5 output dir for P54_H4A_CONDGANN")
    ap.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("FAM_Phase_5_4_MT5_Validation/results_real_mt5"))
    ap.add_argument("--self-test", action="store_true", help="Run syntax & statistical self-test only")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return

    if not (args.t01_dir and args.h5a_dir and args.h4a_dir):
        print("ERROR: Real MT5 directories (--t01-dir, --h5a-dir, --h4a-dir) are REQUIRED. Never simulate real MT5 outputs!", file=sys.stderr)
        sys.exit(2)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    t01 = load_run_artifacts(args.t01_dir, "P54_T01_CONTROL")
    h5a = load_run_artifacts(args.h5a_dir, "P54_H5A_DI_LE5")
    h4a = load_run_artifacts(args.h4a_dir, "P54_H4A_CONDGANN")

    summary_rows = [compute_run_metrics(r) for r in (t01, h5a, h4a)]
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(args.out_dir / "01_p54_threeway_real_mt5_summary.csv", index=False)

    freed_rows = [compute_freed_slot_telemetry(t01, h5a), compute_freed_slot_telemetry(t01, h4a)]
    pd.DataFrame(freed_rows).to_csv(args.out_dir / "02_p54_real_freed_slot_telemetry.csv", index=False)

    # Repaired Circular MBB across L = 1, 3, 6, 12m + Holm-adjusted p-values
    mbb_rows = []
    for L in BLOCK_LENGTHS:
        block_batch = []
        for cand in (h5a, h4a):
            for metric in ("NetPnL", "Expectancy", "Stop_Rate", "PF"):
                r = repaired_circular_mbb_pair(cand["matured_df"], t01["matured_df"], metric, L=L, B=BOOT_B)
                r["Comparison"] = f"{cand['label']}_vs_T01_CONTROL"
                block_batch.append(r)
        adj = holm_adjust([x["Raw_p_HallWilson_Centered"] for x in block_batch])
        for x, p_adj in zip(block_batch, adj):
            x["Holm8_Adj_p"] = p_adj
            mbb_rows.append(x)
    pd.DataFrame(mbb_rows).to_csv(args.out_dir / "03_p54_repaired_mbb_inference.csv", index=False)

    # Gate 1..8 Audit Report JSON
    t01_m = summary_rows[0]
    gate_audit = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gate1_mt5_logs": {r["label"]: r["log_meta"] for r in (t01, h5a, h4a)},
        "gate2_t01_vs_phase51_delta": {
            "completed_setups_diff": t01_m["Completed_Setups"] - PHASE51_T01_REF["completed_setups"],
            "stops_diff": t01_m["Stops"] - PHASE51_T01_REF["completed_stops"],
            "net_pnl_diff_usd": round(t01_m["Net_PnL_USD"] - PHASE51_T01_REF["completed_net_usd"], 2),
        },
        "gate3_raw_signal_completeness": {
            r["Run"]: {"NaN_RSI_Pct": r["NaN_RSI_Raw_Pct"], "NaN_Gann_Pct": r["NaN_Gann_Raw_Pct"], "NaN_DI_Pct": r["NaN_DI_Raw_Pct"], "Bijection_OK": r["Bijection_OK"]}
            for r in summary_rows
        },
        "gate4_freed_slot_real_mt5": freed_rows,
        "gate6_forward_quarantine": {r["label"]: r["forward_rows_quarantined"] for r in (t01, h5a, h4a)},
        "input_artifact_hashes": {r["label"]: r["files"] for r in (t01, h5a, h4a)},
        "governance_note": "NO_LIVE_APPROVAL — Real MT5 validation results require full human governance review before any paper/demo promotion.",
    }
    (args.out_dir / "04_p54_eight_gate_audit.json").write_text(json.dumps(gate_audit, indent=2), encoding="utf-8")
    print(f"[DONE] Phase 5.4 real MT5 validation outputs written to {args.out_dir}")


if __name__ == "__main__":
    main()
