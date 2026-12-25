#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T02 Comprehensive Independent Audit — Script 06:
1. Generates 4 publication-grade diagnostic charts in FAM_Phase_5_0_Fix1_T02_Audit/charts/:
   - fig01_equity_and_drawdown_t00_vs_t02.png
   - fig02_annual_pnl_stops_and_2026_atr_scaling.png
   - fig03_signal_matching_waterfall_and_concurrency_effect.png
   - fig04_45_stops_anatomy_and_frozen_next_test_matrix.png
2. Exports directly-inspectable T02 standalone CSVs & <= 1.75 MB header-preserving text chunks
   in FAM_Phase_5_0_Fix1_T02_Audit/extracted_csvs/ + CHATGPT_AUDIT_INDEX.md.
3. Writes the comprehensive Persian independent audit report:
   FAM_Phase_5_0_Fix1_T02_Audit/FAM_Phase_5_0_Fix1_T02_Audit_Report_FA.md
4. Writes and verifies FAM_Phase_5_0_Fix1_T02_Audit/FAM_Phase_5_0_Fix1_T02_SHA256_Manifest.csv.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path("/home/user/FAM")
PKG = ROOT / "FAM_Phase_5_0_Fix1_T02_Audit"
RES = PKG / "results"
CHR = PKG / "charts"
EXT = PKG / "extracted_csvs"
CHR.mkdir(parents=True, exist_ok=True)

T00_DIR = Path("/tmp/fam_t02_audit/t00_extracted/Files")
T02_DIR = Path("/tmp/fam_t02_audit/t02_extracted/Files")

CHUNK_MAX_BYTES = 1_750_000


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def split_csv_to_chunks(src: Path, dst_dir: Path, prefix: str, max_bytes: int = CHUNK_MAX_BYTES) -> list[dict]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for old in dst_dir.glob(f"{prefix}_part*.csv"):
        old.unlink()
    chunks_meta = []
    with src.open("r", encoding="utf-8-sig", errors="replace") as f:
        l1 = f.readline()
        header = f.readline() if l1.strip().lower().startswith("sep=") else l1
        part = 1
        cur_lines = [header]
        cur_bytes = len(header.encode("utf-8"))
        row_start = 1

        def flush():
            nonlocal part, cur_lines, cur_bytes, row_start
            out_p = dst_dir / f"{prefix}_part{part:02d}.csv"
            out_p.write_text("".join(cur_lines), encoding="utf-8")
            n_data = len(cur_lines) - 1
            row_end = row_start + n_data - 1 if n_data > 0 else row_start - 1
            chunks_meta.append({
                "file": out_p.relative_to(PKG).as_posix(),
                "bytes": out_p.stat().st_size,
                "data_rows": n_data,
                "row_range": f"{row_start}..{row_end}",
            })
            part += 1
            cur_lines = [header]
            cur_bytes = len(header.encode("utf-8"))
            row_start = row_end + 1

        for ln in f:
            lb = len(ln.encode("utf-8"))
            if len(cur_lines) > 1 and (cur_bytes + lb) > max_bytes:
                flush()
            cur_lines.append(ln)
            cur_bytes += lb
        if len(cur_lines) > 1 or part == 1:
            flush()
    return chunks_meta


def build_charts() -> None:
    plt.rcParams.update({
        "figure.facecolor": "#0f172a",
        "axes.facecolor": "#1e293b",
        "axes.edgecolor": "#475569",
        "axes.labelcolor": "#e2e8f0",
        "text.color": "#e2e8f0",
        "text.parse_math": False,
        "xtick.color": "#cbd5e1",
        "ytick.color": "#cbd5e1",
        "grid.color": "#334155",
        "grid.alpha": 0.6,
        "font.size": 10,
    })

    # Load data
    t00_lbl = pd.read_csv(T00_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    t02_lbl = pd.read_csv(T02_DIR / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", low_memory=False)
    ann = pd.read_csv(RES / "03_annual_comparison_t00_vs_t02.csv")
    ann_yr = ann.iloc[:13].copy()
    s45 = pd.read_csv(RES / "04_45_remaining_stops_and_png_forensics.csv")
    nt = pd.read_csv(RES / "05_frozen_next_test_matrix_t00_to_t09.csv")
    wf = json.loads((RES / "04_signal_matching_and_45_stops_summary.json").read_text(encoding="utf-8"))

    # --- FIG 01: Equity & Drawdown Curves (T00 vs T02) ---
    c0 = t00_lbl[t00_lbl["FinalEvent"] != "EOT_OPEN"].copy()
    c0["DT"] = pd.to_datetime(c0["CloseTime"], format="%Y.%m.%d %H:%M:%S")
    c0 = c0.sort_values(["DT", "SetupID"])
    c0["Bal"] = 100000.0 + c0["FinalProfit"].cumsum()
    c0["DD"] = c0["Bal"] - c0["Bal"].cummax()

    c2 = t02_lbl[t02_lbl["FinalEvent"] != "EOT_OPEN"].copy()
    c2["DT"] = pd.to_datetime(c2["CloseTime"], format="%Y.%m.%d %H:%M:%S")
    c2 = c2.sort_values(["DT", "SetupID"])
    c2["Bal"] = 100000.0 + c2["FinalProfit"].cumsum()
    c2["DD"] = c2["Bal"] - c2["Bal"].cummax()

    cutoff = pd.Timestamp("2026-02-02 23:59:59")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    ax1.plot(c0["DT"], c0["Bal"], color="#ef4444", lw=1.8, label="T00 Baseline (OFF) — Final Completed: $89,330.78 (-$10,669.22 | 125 Stops)")
    ax1.plot(c2["DT"], c2["Bal"], color="#22c55e", lw=2.0, label="T02 RSI_50 (B1 <= -0.7597) — Final Completed: $100,837.96 (+$837.96 | 45 Stops)")
    ax1.axhline(100000.0, color="#94a3b8", ls="--", lw=1.0, alpha=0.8)
    ax1.axvline(cutoff, color="#f59e0b", ls=":", lw=1.8, label="2026.02.02 Cutoff (Pre: +$38.64 | Post: +$799.32)")
    ax1.set_title("FAM 5.0 Fix1 Real-Tick MT5 Balance & Drawdown: T00 Baseline vs T02 RSI_50 ($100,000 Research Capital)", fontsize=12.5, fontweight="bold")
    ax1.set_ylabel("Realized Balance (USD)")
    ax1.legend(loc="lower left", facecolor="#0f172a", edgecolor="#475569")
    ax1.grid(True)

    ax2.fill_between(c0["DT"], c0["DD"], 0, color="#ef4444", alpha=0.35, label="T00 Drawdown (Max -$10,958)")
    ax2.fill_between(c2["DT"], c2["DD"], 0, color="#22c55e", alpha=0.55, label="T02 Drawdown (Max -$2,375, -78.3%)")
    ax2.axvline(cutoff, color="#f59e0b", ls=":", lw=1.8)
    ax2.set_ylabel("Drawdown (USD)")
    ax2.set_xlabel("Date (2014.01 – 2026.08)")
    ax2.legend(loc="lower left", facecolor="#0f172a", edgecolor="#475569")
    ax2.grid(True)
    fig.tight_layout()
    fig.savefig(CHR / "fig01_equity_and_drawdown_t00_vs_t02.png", dpi=150)
    plt.close(fig)

    # --- FIG 02: Annual PnL, Stops & 2026 ATR/AvgWin Asymmetry ---
    yrs = ann_yr["Period"].tolist()
    x = np.arange(len(yrs))
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))

    ax = axes[0, 0]
    w = 0.38
    ax.bar(x - w / 2, ann_yr["T00_NetPnL"], w, color="#ef4444", alpha=0.85, label="T00 Net PnL")
    ax.bar(x + w / 2, ann_yr["T02_NetPnL"], w, color="#22c55e", alpha=0.9, label="T02 Net PnL")
    ax.axhline(0, color="#94a3b8", lw=0.9)
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("Annual Completed Net PnL (USD): T00 vs T02")
    ax.set_ylabel("Net PnL (USD)")
    ax.legend(facecolor="#0f172a")
    ax.grid(True, axis="y")

    ax = axes[0, 1]
    ax.bar(x - w / 2, ann_yr["T00_Stops"], w, color="#f97316", alpha=0.85, label="T00 Stops (125)")
    ax.bar(x + w / 2, ann_yr["T02_Stops"], w, color="#38bdf8", alpha=0.9, label="T02 Stops (45)")
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("Annual Research Stop Count (-$300): T00 vs T02")
    ax.set_ylabel("Stops")
    ax.legend(facecolor="#0f172a")
    ax.grid(True, axis="y")

    ax = axes[1, 0]
    ax.plot(x, ann_yr["T02_AvgWin"], "o-", color="#22c55e", lw=2.2, label="T02 Avg Win (USD)")
    ax_r = ax.twinx()
    ax_r.plot(x, ann_yr["T02_AvgATR_M1"], "s--", color="#f59e0b", lw=2.0, label="Avg M1 ATR (USD)")
    ax_r.set_ylabel("Avg M1 ATR (USD)", color="#f59e0b")
    ax_r.tick_params(axis="y", colors="#f59e0b")
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("Root Cause of 2026 Profit Concentration: AvgWin vs M1 ATR (r = 0.9953)")
    ax.set_ylabel("Avg Win per TP (USD)", color="#22c55e")
    ax.grid(True)

    ax = axes[1, 1]
    ax.plot(x, ann_yr["T02_Breakeven_StopRate_Pct"], "o-", color="#a855f7", lw=2.2, label="Breakeven Stop Rate (AvgWin / (AvgWin + $300))")
    ax.plot(x, ann_yr["T02_StopRate_Pct"], "s-", color="#22c55e", lw=2.0, label="T02 Actual Stop Rate (%)")
    ax.plot(x, ann_yr["T00_StopRate_Pct"], "^--", color="#ef4444", lw=1.6, alpha=0.8, label="T00 Actual Stop Rate (%)")
    ax.fill_between(x, ann_yr["T02_StopRate_Pct"], ann_yr["T02_Breakeven_StopRate_Pct"],
                    where=(ann_yr["T02_Breakeven_StopRate_Pct"] >= ann_yr["T02_StopRate_Pct"]),
                    color="#22c55e", alpha=0.2, interpolate=True)
    ax.fill_between(x, ann_yr["T02_StopRate_Pct"], ann_yr["T02_Breakeven_StopRate_Pct"],
                    where=(ann_yr["T02_Breakeven_StopRate_Pct"] < ann_yr["T02_StopRate_Pct"]),
                    color="#ef4444", alpha=0.2, interpolate=True)
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("Breakeven Stop Rate vs Actual Stop Rate (Fixed -$300 Stop)")
    ax.set_ylabel("Stop Rate (%)")
    ax.legend(loc="upper left", fontsize=8.5, facecolor="#0f172a")
    ax.grid(True)

    fig.tight_layout()
    fig.savefig(CHR / "fig02_annual_pnl_stops_and_2026_atr_scaling.png", dpi=150)
    plt.close(fig)

    # --- FIG 03: Exact Causal PnL Waterfall & Concurrency-Freed Impact ---
    wfull = wf["Waterfall_Full"]["PnL_Waterfall_USD"]
    labels = [
        "T00 Base\n(-$10,669)",
        "+87 Stops\nRemoved\n(+$26,656)",
        "-3,258 Wins\nRemoved\n(-$13,878)",
        "4 Displaced\n& PathDiff\n(-$13)",
        "+183 New\nFreed Wins\n(+$892)",
        "-7 New\nFreed Stops\n(-$2,149)",
        "T02 Final\n(+$838)",
    ]
    vals = [
        wfull["T00_Completed_NetPnL"],
        wfull["Plus_Filter_Removed_Stops_Saved"],
        wfull["Minus_Filter_Removed_HealthyWins_Sacrificed"],
        wfull["Plus_ConcurShift_Removed_T00_Net"] + wfull["Plus_PathDivergent_Delta"],
        wfull["Plus_NewFreed_Wins_Gained"],
        wfull["Minus_NewFreed_Stops_Incurred"],
        wfull["Equals_T02_Completed_NetPnL"],
    ]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.8), gridspec_kw={"width_ratios": [1.5, 1]})
    colors = ["#ef4444", "#22c55e", "#f97316", "#94a3b8", "#38bdf8", "#dc2626", "#10b981"]
    bars = ax1.bar(range(len(vals)), vals, color=colors, edgecolor="#0f172a")
    ax1.axhline(0, color="#cbd5e1", lw=1.0)
    ax1.set_xticks(range(len(labels))); ax1.set_xticklabels(labels, fontsize=8.5)
    ax1.set_title("Exact Causal PnL Bridge: T00 (-$10,669) -> T02 (+$838)", fontweight="bold")
    ax1.set_ylabel("USD")
    ax1.set_ylim(-16500, 30500)
    ax1.grid(True, axis="y")
    for b, v in zip(bars, vals):
        txt = f"+${v:,.0f}" if v >= 0 else f"-${abs(v):,.0f}"
        ax1.text(b.get_x() + b.get_width() / 2, v + (650 if v >= 0 else -1450), txt, ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    # Right panel: Stop Rate across causal cohorts!
    cohorts = ["T00 All\n(6,694)", "Filter\nRejected\n(3,345)", "Both\nOpened\n(3,345)", "T02 New\nFreed\n(190)", "T02 All\n(3,535)"]
    sr_vals = [1.867, 2.601, 1.136, 3.684, 1.273]
    c_cols = ["#94a3b8", "#ef4444", "#22c55e", "#f59e0b", "#38bdf8"]
    b2 = ax2.bar(range(len(cohorts)), sr_vals, color=c_cols)
    ax2.set_xticks(range(len(cohorts))); ax2.set_xticklabels(cohorts, fontsize=9)
    ax2.set_title("Stop Rate by Causal Signal Cohort (%)", fontweight="bold")
    ax2.set_ylabel("Stop Rate (%)")
    ax2.grid(True, axis="y")
    for b, v in zip(b2, sr_vals):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.08, f"{v:.2f}%", ha="center", fontsize=9, fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHR / "fig03_signal_matching_waterfall_and_concurrency_effect.png", dpi=150)
    plt.close(fig)

    # --- FIG 04: 45 Remaining Stops Anatomy & Frozen Next-Test Matrix (T00..T09) ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), gridspec_kw={"width_ratios": [1, 1.35]})

    # Left: Scatter of 45 remaining stops (RSI_M5_Slope5 vs ATR_M1, colored by GannAligned & marker by Origin)
    for ga, col, lbl_g in [(0, "#ef4444", "GannAligned = 0 (30/45 = 66.7%)"), (1, "#38bdf8", "GannAligned = 1 (15/45 = 33.3%)")]:
        sub_ex = s45[(s45["GannAligned"] == ga) & (s45["Origin"] == "EXISTING_T00_STOP")]
        sub_nw = s45[(s45["GannAligned"] == ga) & (s45["Origin"] == "NEW_CONCURRENCY_FREED_STOP")]
        ax1.scatter(sub_ex["RSI_M5_Slope5"], sub_ex["ATR_M1"], c=col, s=65, marker="o", alpha=0.85, edgecolors="#ffffff", lw=0.6, label=f"{lbl_g} [Existing]")
        if len(sub_nw):
            ax1.scatter(sub_nw["RSI_M5_Slope5"], sub_nw["ATR_M1"], c=col, s=110, marker="D", edgecolors="#f59e0b", lw=1.4, label=f"Gann={ga} [New Freed]")
    ax1.axvline(-0.7597, color="#f59e0b", ls="--", lw=1.5, label="T02 Threshold (-0.7597)")
    ax1.axvline(-1.3185, color="#22c55e", ls=":", lw=1.7, label="T01 Threshold (-1.3185, blocks 21/45)")
    ax1.set_title("Anatomy of All 45 Remaining T02 Stops", fontweight="bold")
    ax1.set_xlabel("M5 RSI Slope5 (T02 RiskScore)")
    ax1.set_ylabel("M1 ATR at Signal (USD)")
    ax1.legend(loc="upper left", fontsize=7.8, facecolor="#0f172a")
    ax1.grid(True)

    # Right: Frozen Next-Test Matrix (T00..T09) Static Full vs Ex-2026 NetPnL!
    nt_plot = nt[nt["RunTag"] != "T09_Gann_Parity_70"].copy()
    y_pos = np.arange(len(nt_plot))
    h = 0.36
    ax2.barh(y_pos - h / 2, nt_plot["Static_Full_NetPnL"], h, color="#22c55e", alpha=0.9, label="Static Full 12.6Y NetPnL (USD)")
    ax2.barh(y_pos + h / 2, nt_plot["Static_Ex2026_2014_2025_NetPnL"], h, color="#38bdf8", alpha=0.85, label="Static Ex-2026 (2014-2025) NetPnL (USD)")
    ax2.axvline(0, color="#e2e8f0", lw=1.1)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([f"{r['RunTag']}\n(PF={r['Static_Full_PF']:.2f}, Stops={r['Static_Full_Stops']})" for _, r in nt_plot.iterrows()], fontsize=8.5)
    ax2.invert_yaxis()
    ax2.set_title("Frozen Next-Test Matrix (T00..T08, Zero Coefficient Changes)", fontweight="bold")
    ax2.set_xlabel("Static Counterfactual Net PnL (USD)")
    ax2.legend(loc="center left", bbox_to_anchor=(0.01, 0.72), fontsize=8.5, facecolor="#0f172a")
    ax2.grid(True, axis="x")

    fig.tight_layout()
    fig.savefig(CHR / "fig04_45_stops_anatomy_and_frozen_next_test_matrix.png", dpi=150)
    plt.close(fig)


def export_t02_csvs_and_chunks() -> dict:
    if EXT.exists():
        shutil.rmtree(EXT)
    EXT.mkdir(parents=True, exist_ok=True)
    st_dir = EXT / "standalone"
    ch_dir = EXT / "chunks"
    st_dir.mkdir(parents=True, exist_ok=True)
    ch_dir.mkdir(parents=True, exist_ok=True)

    standalone_files = [
        "FAM_R33_XAUUSD_M0_1388707200_7453.csv",
        "FAM_R35C_XAUUSD_M0_1388707200_5531.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_SetupLifecycleEvents.csv",
        "FAM_R35D_XAUUSD_M0_1388707200_6621.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv",
        "Limits_FAM_R35C_XAUUSD_M0_1388707200_5531.csv",
        "PositionOpenIndicatorStats_XAUUSD.csv",
        "FAM_R36B_FIX2_XAUUSD_1388707200_7009.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_Manifest.json",
        "PositionOpenSummary_XAUUSD.txt",
        "MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv",
        "Step1_OutcomeComparison_Summary_XAUUSD.csv",
        "ProfileStats_XAUUSD_D_FULL.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_DatasetQualityReport.html",
    ]
    st_meta = []
    for fn in standalone_files:
        shutil.copy2(T02_DIR / fn, st_dir / fn)
        st_meta.append({"file": (st_dir / fn).relative_to(PKG).as_posix(), "bytes": (st_dir / fn).stat().st_size, "coverage": "100% COMPLETE"})

    chunk_specs = [
        ("Phase5_SignalGate_T02_RSI_50_XAUUSD_RSI_M5_M1RB_1388707200_7642.csv", "Phase5_SignalGate_T02", "Phase5_SignalGate_T02"),
        ("StepPlacementResearch_XAUUSD.csv", "StepPlacementResearch_T02", "StepPlacementResearch_T02"),
        ("Step1_OutcomeComparison_XAUUSD.csv", "Step1_OutcomeComparison_T02", "Step1_OutcomeComparison_T02"),
        ("RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", "RX_Features_T02", "RX_Features_T02"),
    ]
    comp_chunks = {}
    for src_fn, sub, pref in chunk_specs:
        comp_chunks[sub] = split_csv_to_chunks(T02_DIR / src_fn, ch_dir / sub, pref)

    # Focused slices for giant T02 files
    slices = {}

    # 1) PositionOpenDataset all 7,049 rows core cols
    po = pd.read_csv(T02_DIR / "PositionOpenDataset_XAUUSD.csv", skiprows=1, low_memory=False)
    core_cols = [c for c in [
        "RecordID", "SetupID", "PositionID", "StepNo", "OpenTime", "Signal", "SignalSource",
        "FillPrice", "PlannedEntryLevel", "DollarStopUSD", "TP1", "TP2", "TP3", "TP4", "TP5",
        "EMA200_At_Open", "SessionName", "SetupFinalEvent", "SetupFinalStop", "SetupFinalTarget",
        "SetupMaxStep", "SetupMaxDDMoney", "SetupMaxDDPct", "SpreadPoints",
    ] if c in po.columns]
    for c in po.columns[:28]:
        if c not in core_cols:
            core_cols.append(c)
    tmp_po = Path("/tmp/fam_t02_audit/po_t02_core.csv")
    po[core_cols].to_csv(tmp_po, index=False)
    slices["PositionOpenDataset_T02_All7049_CoreCols"] = split_csv_to_chunks(tmp_po, ch_dir / "PositionOpenDataset_CoreCols_T02", "PositionOpen_T02_CoreCols")
    tmp_po.unlink()

    # 2) GannSignal M15 all 7,637 rows
    gs = pd.read_csv(T02_DIR / "FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_181874281_GannSignal.csv", sep=";", low_memory=False)
    tmp_gs = Path("/tmp/fam_t02_audit/gs_t02_m15.csv")
    gs[gs["Timeframe"] == "M15"].to_csv(tmp_gs, index=False)
    slices["GannSignal_T02_All7637_M15"] = split_csv_to_chunks(tmp_gs, ch_dir / "GannSignal_M15_T02", "GannSignal_T02_M15")
    tmp_gs.unlink()

    # 3) FAM_R34B all 15,274 M1 + M5 SIGNAL_OBS rows
    tmp_r34 = Path("/tmp/fam_t02_audit/r34_t02_m1m5.csv")
    with (T02_DIR / "FAM_R34B_XAUUSD_M0_1388707200_7249.csv").open("r", encoding="utf-8-sig", errors="replace") as f, \
         tmp_r34.open("w", encoding="utf-8") as fo:
        hdr = f.readline()
        fo.write(hdr)
        ci = {c: i for i, c in enumerate(hdr.strip().split(","))}
        ev_i, tf_i = ci["Event"], ci["TF"]
        for ln in f:
            ps = ln.split(",")
            if ps[ev_i] == "SIGNAL_OBS" and ps[tf_i] in ("PERIOD_CURRENT", "PERIOD_M5"):
                fo.write(ln)
    slices["FAM_R34B_T02_All15274_M1_M5_SIGNAL_OBS"] = split_csv_to_chunks(tmp_r34, ch_dir / "FAM_R34B_M1M5_SignalObs_T02", "FAM_R34B_T02_M1M5_SIGOBS")
    tmp_r34.unlink()

    # 4) Journal 20261224.log UTF-8 audit extract (Header, 227 Inputs, All 45 Stops, ExecFailed 6817, Summary, PerfAudit, EOT)
    j_dir = ch_dir / "Journal_20261224_T02_UTF8"
    j_dir.mkdir(parents=True, exist_ok=True)
    j_out = j_dir / "20261224_T02_Init_227Inputs_45Stops_Summary_PerfAudit.txt"
    markers = (
        "PHASE5_GATE_", "PROFILE_STATS|", "R33_END|", "R34_END|", "RX|EXPORT_DONE|",
        "EOT_CENSOR|", "ACCOUNT_STOP", "DOLLAR_STOP", "STOP_SCREENSHOT",
        "final balance", "Test passed in", "PERF_AUDIT|", "failed market", "failed instant", "stop out",
    )
    j_lines = []
    with (T02_DIR / "20261224.log").open("r", encoding="utf-16", errors="replace") as f:
        for i, ln in enumerate(f, 1):
            s = ln.rstrip("\r\n")
            if i <= 380 or i >= 1877690 or any(k in s for k in markers):
                j_lines.append(f"L{i}: {s}")
    j_out.write_text("\n".join(j_lines) + "\n", encoding="utf-8")
    slices["Journal_20261224_T02_UTF8"] = [{"file": j_out.relative_to(PKG).as_posix(), "bytes": j_out.stat().st_size, "data_rows": len(j_lines), "row_range": "Init/227 Inputs/45 Stops/ExecFailed/Summary/PerfAudit/EOT"}]

    # Also split 04_signal_matched_master_7637.csv if > 1.8 MB so EVERY file in the entire package is < 2 MB (idempotent!)
    m_p = RES / "04_signal_matched_master_7637.csv"
    m_tmp = Path("/tmp/fam_t02_audit/04_signal_matched_master_7637.csv")
    if m_p.exists():
        shutil.copy2(m_p, m_tmp)
        m_p.unlink()
    if m_tmp.exists():
        slices["SignalMatched_Master_7637_Chunks"] = split_csv_to_chunks(m_tmp, ch_dir / "SignalMatched_Master_7637", "SignalMatched_Master_7637")

    # Write CHATGPT_AUDIT_INDEX.md
    idx_lines = [
        "# فهرست فایل‌های CSV و قطعات متنی ممیزی مستقل T02 (ChatGPT / Human Audit Index)",
        "",
        "تمام فایل‌های این بسته زیر `2.0 MB` با فرمت UTF-8 و تکرار سطر هدر در تمام قطعات آماده بررسی مستقیم از روی GitHub هستند.",
        "",
        "## ۱. جداول تحلیلی و خروجی‌های ممیزی (`results/`)",
        "- `results/01_t02_crc32_manifest.csv` و `results/01_t00_crc32_manifest.csv` — مانیفست کامل CRC32 + SHA-256 هر ۶۸ فایل `New2` و ۱۵۵ فایل `New1`",
        "- `results/02_inputs_comparison_227.csv` — مقایسه تک‌تک ۲۲۷ پارامتر ورودی T02 با `T02_RSI_50.set` و `T00`",
        "- `results/02_headline_metrics_t00_vs_t02.csv` — مقایسه کامل شاخص‌ها در ۴ پنجره (کل ۱۲.۶ سال، پیش از `2026.02.02`، برش `09:31`، پس از `2026.02.02`)",
        "- `results/03_annual_comparison_t00_vs_t02.csv` و `results/03_monthly_comparison_152m_t00_vs_t02.csv` — مقایسه کامل سالانه (`2014..2026` + تفکیک `2026`) و ۱۵۲ ماه",
        "- `results/03_era_regime_decomposition.csv` و `results/03_step_level_pnl_pre_vs_post.csv` — کالبدشکافی تمرکز سود در 2026 و مکانیسم ATR در برابر استاپ ثابت `$300`",
        "- `results/04_45_remaining_stops_and_png_forensics.csv` — جدول کامل هر ۴۵ استاپ باقی‌مانده T02 و ممیزی هر ۴۵ تصویر PNG",
        "- `results/04_t02_new_concurrency_freed_trades.csv` و `results/04_both_opened_path_divergent.csv` — جدول کامل ۱۹۰ معامله جدید آزادشده هم‌زمانی و ۴ معامله اختلاف جزئی",
        "- `results/05_frozen_next_test_matrix_t00_to_t09.csv` — ماتریس مقایسه تمام ۱۰ فایل `.set` فریز‌شده (`T00..T09`) برای انتخاب تست بعدی بدون تغییر ضرایب",
        "",
        "## ۲. فایل‌های CSV مستقل ۱۰۰٪ کامل استخراج‌شده از `New2` (`extracted_csvs/standalone/`)",
        "| فایل | حجم (بایت) | پوشش |",
        "|---|---|---|",
    ]
    for m in st_meta:
        idx_lines.append(f"| `{m['file']}` | `{m['bytes']:,}` | {m['coverage']} |")

    idx_lines += [
        "",
        "## ۳. فایل‌های بزرگ ۱۰۰٪ کامل تقسیم‌شده به قطعات کوچک (`extracted_csvs/chunks/`)",
        "| دیتاست | قطعات | فایل‌ها و بازه سطر |",
        "|---|---|---|",
    ]
    for k, items in comp_chunks.items():
        tot_b = sum(x["bytes"] for x in items)
        tot_r = sum(x["data_rows"] for x in items)
        idx_lines.append(f"| **{k}** (`100% کامل`، `{tot_r:,}` سطر، `{tot_b/1e6:.2f} MB`) | `{len(items)}` | " + ", ".join(f"`{Path(x['file']).name}` ({x['row_range']})" for x in items) + " |")

    idx_lines += [
        "",
        "## ۴. برش‌های کامل ممیزی از فایل‌های فوق‌حجیم `New2` و جدول تطبیق ۷,۶۳۷ سیگنال",
        "| بخش | فایل | حجم (بایت) | سطرها / بازه |",
        "|---|---|---|---|",
    ]
    for k, items in slices.items():
        for x in items:
            idx_lines.append(f"| **{k}** | `{x['file']}` | `{x['bytes']:,}` | `{x['data_rows']:,}` ({x['row_range']}) |")

    (EXT / "CHATGPT_AUDIT_INDEX.md").write_text("\n".join(idx_lines) + "\n", encoding="utf-8")
    return {"standalone": st_meta, "complete_chunks": comp_chunks, "slices": slices}


def write_persian_report() -> None:
    md = """# گزارش ممیزی جامع و مستقل بک‌تست واقعی ۱۲.۶ ساله — FAM Research 5.0 Fix1 (`T02_RSI_50`) در برابر مرجع (`T00_Baseline`)

- **مرجع (`T00`):** `https://github.com/mohsenmehri/FAM/tree/main/New1` (`Files.z01..Files.zip` — `155/155 CRC32 PASS` — سرمایه پژوهشی `$100,000`)
- **تست ممیزی‌شده (`T02`):** `https://github.com/mohsenmehri/FAM/tree/main/New2` (`new3.z01..new3.zip` — `68/68 CRC32 PASS` — سرمایه پژوهشی `$100,000`)
- **شاخه انتشار (بدون هیچ تغییری در کد اصلی یا `main`):** `arena/a9d26105-fam`

---

## ۱. خلاصه اجرایی و حکم ممیزی

| حوزه ممیزی | وضعیت | نتیجه کلیدی |
|---|---|---|
| **صحت آرشیوها و CRC32** | **✅ PASS** | `New2 (T02)`: **`68/68` فایل CRC32 PASS** (`128.76 MB` فشرده → `1,166.95 MB` استخراج‌شده، تک‌اجرای کاملاً تمیز بدون فایل residual، شامل `45` تصویر PNG معتبر `1600×3690`). `New1 (T00)`: `155/155` CRC32 PASS. |
| **صحت تنظیمات و فعال بودن T02** | **✅ PASS** | تطابق **`227/227` (`0` اختلاف)** با `T02_RSI_50.set` و **`220/220` (`0` اختلاف)** در ورودی‌های پایه با `T00`. تنها ۳ پارامتر Phase 5 تغییر کرده‌اند: `inp_p5_filter_mode=1 (RSI_M5)`، `inp_p5_threshold=-0.759700`، `inp_p5_run_tag=T02_RSI_50`. تیک‌ها (`556,507,598`) و بارهای M1 (`4,131,559`) کاملاً یکسان‌اند. |
| **صحت `Phase5_SignalGate` و نبود Look-Ahead** | **✅ PASS** | **`0` خطای فرمول/آستانه روی کل `7,179` سیگنال ارزیابی‌شده**، `ReconcileOK=true`، `WriteErrors=0`، تطابق **`7,179/7,179` (`100%`) با `GannSignal.csv`**، اختلاف `0.0` در `ATR_M1` و `RSI_M5_Slope5` نسبت به `T00` (`6,694` سیگنال مشترک)، و **`0` نقض علیت (Zero Look-Ahead)** روی کل `7,179` سطر (`1,292/1,292` مرز دقیق M5 `:04/:09`). |
| **عملکرد کاهش ریسک و بقا** | **✅ بهبود بزرگ و معنادار** | کاهش استاپ‌ها از **`125` به `45` (`-64.0%`)**، کاهش نرخ استاپ از **`1.867%` به `1.273%` (`-31.8%` نسبی، `RiskRatio = 0.682`, `Fisher p = 0.0278`)**، کاهش Max Balance DD از **`$10,958` به `$2,375` (`-78.3%`)** و تغییر سود خالص از **`-$10,669.22` (`PF 0.728`) به `+$837.96` (`PF 1.059`, مانده نهایی MT5 `$100,686.55`, سود خالص MT5 `+$686.55`)** — معادل **`+$11,507.18` بهبود خالص**. |
| **هشدار علمی حیاتی (تمرکز سود در 2026 و کشش هم‌زمانی)** | **⚠️ نیازمند دقت علمی** | ۱) **`95.39%` سود خالص کل ۱۲.۶ سال (`+$799.32` از `+$837.96`) در ۶.۵ ماه پایانی پس از `2026.02.02` (`5.2%` معاملات)** رقم خورده است؛ در `12.1` سال پیش از آن (`2014–2026.02.02`)، T02 عملاً **سربه‌سر (`+$38.64`, `PF = 1.0032`)** بوده است (زیان `-$1,581.60` در دوره کم‌نوسان `2014–2017` در برابر سود `+$1,620.24` در `2018–2026.02.02`).<br>۲) **آزاد شدن ظرفیت هم‌زمانی (`190` معامله جدید)** دارای نرخ استاپ بسیار بالای **`3.68%`** (`7` استاپ جدید) بوده و **`-$1,257.84` کشش منفی** ایجاد کرده که علت دقیق فاصله نتیجه واقعی MT5 با پیش‌بینی استاتیک فاز `4.3-V` است. |

---

## ۲. بررسی CRC32، استخراج آرشیوها و تأیید تنظیمات T02 (وظایف ۱ و ۲)

- **آرشیو `New2 (T02)`:** ۳ پارت Split-ZIP (`new3.z01`: `50 MB` SHA-256 `234a1415...`, `new3.z02`: `50 MB` `7346ff81...`, `new3.zip`: `22.8 MB` `e404e9e9...` — مجموع `128,755,902` بایت) با **`68/68` CRC32 PASS** (`0` خطا). شامل ۱ ژورنال (`20261224.log`, `435.34 MB`, `1,877,760` خط)، ۱۹ فایل CSV، ۱ فایل TXT، ۱ فایل HTML، ۱ فایل JSON و **۴۵ تصویر استاپ PNG**. فایل گزارش MT5 (`.htm`/`.xml`) و `.set` در آرشیو نبودند و تمام اطلاعات از ژورنال و CSVها راستی‌آزمایی شدند.
- **تأیید محیط اجرا و ۲۲۷ ورودی (`02_inputs_comparison_227.csv`):**
  - باینری: `Experts\FAM_Research_4۱_0.ex5` (`3,553,174` بایت، نسخه Debug دقیقاً یکسان با `T00`؛ هویت داخلی `FAM_Research_5_0_Fix1`).
  - سرور و داده: `LiteFinance-MT5-Demo` | `XAUUSD, M1` | `real ticks` (`556,507,598` تیک و `4,131,559` بار M1 — **یکسان با `T00`**) | اهرم `1:100` | موجودی اولیه **`100,000.00 USD`** | بازه `2014.01.01–2026.08.21`.
  - **`0` اختلاف از `227` ورودی** نسبت به `FAM_Research_5_0_Fix1/sets/T02_RSI_50.set` و **`0` اختلاف از `220` ورودی پایه** نسبت به `T00`.
  - خط پایان رسمی گیت در ژورنال:
    `PHASE5_GATE_END|RunID=T02_RSI_50_XAUUSD_RSI_M5_M1RB_1388707200_7642|Mode=RSI_M5|RawSignals=7637|ConcurrencyBlocked=458|FilterRejected=3642|InvalidRejected=0|GateAllowed=3537|OpenedSetups=3536|ExecutionFailed=1|AllocatedUnfilled=0|RowsWritten=7637|WriteErrors=0|ReconcileOK=true`.

---

## ۳. مقایسه جامع شاخص‌های عملکرد، پله‌ها، Drawdown و ریسک مارجین (وظیفه ۳)

| شاخص | کل ۱۲.۶ سال — `T00` | کل ۱۲.۶ سال — `T02` | پیش از `2026.02.02` — `T00` | پیش از `2026.02.02` — `T02` | پس از `2026.02.02` — `T00` | پس از `2026.02.02` — `T02` |
|---|---:|---:|---:|---:|---:|---:|
| **ستاپ‌های بازشده (تکمیل‌شده)** | 6,695 (6,694) | **3,536 (3,535)** *(52.8%)* | 6,342 (6,342) | **3,350 (3,350)** *(52.8%)* | 353 (352) | **186 (185)** *(52.7%)* |
| **تعداد استاپ (`-$300`)** | 125 | **45** *(-64.0%)* | 105 | **38** *(-63.8%)* | 20 | **7** *(-65.0%)* |
| **نرخ استاپ (`%` و 95% CI)** | 1.867% *(1.57–2.22)* | **1.273%** *(0.95–1.70)* | 1.656% *(1.37–2.00)* | **1.134%** *(0.83–1.55)* | 5.682% *(3.71–8.61)* | **3.784%** *(1.84–7.60)* |
| **نسبت ریسک (`RR`) و `Fisher p`** | — | **RR=0.682** (`p=0.0278`) | — | **RR=0.685** (`p=0.0509`) | — | **RR=0.666** (`p=0.410`) |
| **پله ۱ / ۲ / ۳ / ۴ / ۵** | 6695/3952/1874/756/278 | **3536/2064/966/359/124** | 6342/3757/1786/725/274 | **3350/1964/916/346/123** | 353/195/88/31/4 | **186/100/50/13/1** |
| **نرخ پله ۴+ (`Deep4+`) / پله ۵** | 11.29% / 4.15% | **10.15% / 3.51%** | 11.43% / 4.32% | **10.33% / 3.67%** | 8.78% / 1.13% | **6.99% / 0.54%** |
| **سود ناخالص / زیان ناخالص** | $28,559.58 / $39,228.80 | **$15,110.26 / $14,272.30** | $23,272.94 / $33,029.44 | **$12,202.75 / $12,164.11** | $5,286.64 / $6,199.36 | **$2,907.51 / $2,108.19** |
| **سود خالص تکمیل‌شده (`Completed`)** | -$10,669.22 | **+$837.96** *(+$11,507.18)* | -$9,756.50 | **+$38.64** *(+$9,795.14)* | -$912.72 | **+$799.32** *(+$1,712.04)* |
| **سود خالص MT5 (با EOT `-$151.41`)** | -$10,820.63 | **+$686.55** *(+$11,507.18)* | -$9,756.50 | **+$38.64** | -$1,064.13 | **+$647.91** *(+$1,712.04)* |
| **Profit Factor (تکمیل‌شده / با EOT)** | 0.728 / 0.725 | **1.059 / 1.048** | 0.705 / 0.705 | **1.003 / 1.003** | 0.853 / 0.832 | **1.379 / 1.287** |
| **میانگین برد (`AvgWin`) / باخت** | $4.19 / -$305.49 | **$4.16 / -$303.97** | $3.56 / -$304.66 | **$3.51 / -$304.49** | $15.92 / -$309.85 | **$16.33 / -$301.17** |
| **نرخ استاپ سربه‌سر (`Breakeven SR`)** | 1.353% | **1.350%** | 1.157% | **1.138%** | 4.886% | **5.145%** |
| **Max Balance DD (`$` / `%` از `$100k`)** | $10,958.47 (10.94%) | **$2,374.77 (2.37%)** *(-78.3%)* | $10,102.91 (10.08%) | **$2,374.77 (2.37%)** | $1,846.71 (1.83%) | **$1,034.45 (1.03%)** |
| **Max Equity DD (`R34B`, `$` / `%`)** | $10,967.56 (10.95%) | **$2,441.23 (2.44%)** *(-77.7%)* | $10,304.54 (10.28%) | **$2,441.23 (2.44%)** | $1,856.65 (2.04%) | **$1,072.00 (1.06%)** |
| **کمینه سطح مارجین در `$100k`** | 64,103% | **70,912%** *(0 مورد <10,000%)* | 64,294% | **77,275%** | 64,103% | **70,912%** |
| **آزمون بقا روی `$10,000` (شبیه‌سازی)** | **توقف حساب (Min Eq -$763)** | **بقا ۱۰۰٪ (Min Eq +$7,670 | Min ML 7,031% | 0 استرس <500%)** | **Stop-Out** | **Min Eq +$7,670** | — | **Min Eq +$9,870** |

> **نکته آشتی سنت‌به‌سنت:** ستاپ پایانی EOT در هر دو اجرا دقیقاً همان معامله SELL تاریخ `2026.08.20` (`SetupID 6695` در `T00` و `SetupID 3536` در `T02`، پله ۳ با `-$151.41` زیان بسته‌شدن اجباری پایان تست) است: `+$837.96 - $151.41 = +$686.55` → مانده نهایی **`$100,686.55`** (دقیقاً مطابق ژورنال با خطای `$0.00`).

---

## ۴. تحلیل سالانه، ماهانه و تفکیک کامل دوره پس از `2026.02.02` (وظیفه ۴)

فایل کامل ۱۵۲ ماه در `results/03_monthly_comparison_152m_t00_vs_t02.csv` و جدول سالانه در `results/03_annual_comparison_t00_vs_t02.csv` منتشر شده است:

| دوره / سال | `T00` ستاپ | `T00` استاپ | `T00` سود خالص | `T02` ستاپ | `T02` استاپ | `T02` نرخ استاپ | `T02` سربه‌سر | `T02 AvgWin` | `T02` سود خالص | `T02` تجمعی | `T02 PF` | میانگین طلا / ATR M1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **2014** | 420 | 7 | -$1,250.59 | 227 | 5 | 2.20% | 0.65% | $2.02 | **-$1,096.24** | -$1,096.24 | 0.30 | $1,268 / $0.39 |
| **2015** | 442 | 5 | -$839.04 | 222 | 1 | 0.45% | 0.60% | $1.82 | **+$103.16** | -$993.08 | 1.27 | $1,165 / $0.45 |
| **2016** | 425 | 6 | -$740.68 | 222 | 3 | 1.35% | 0.65% | $2.01 | **-$479.10** | -$1,472.18 | 0.53 | $1,245 / $0.48 |
| **2017** | 361 | 5 | -$1,220.83 | 203 | 1 | 0.49% | 0.31% | $0.94 | **-$109.42** | -$1,581.60 | 0.78 | $1,258 / $0.35 |
| **2018** | 432 | 2 | +$219.92 | 235 | 2 | 0.85% | 0.46% | $1.38 | **-$279.85** | -$1,861.45 | 0.61 | $1,273 / $0.32 |
| **2019** | 491 | 6 | -$844.39 | 263 | 2 | 0.76% | 0.68% | $2.06 | **-$63.01** | -$1,924.46 | 0.90 | $1,376 / $0.37 |
| **2020** | 515 | 13 | -$1,621.35 | 279 | 3 | 1.08% | 1.33% | $4.22 | **+$222.02** | -$1,702.44 | 1.24 | $1,778 / $0.89 |
| **2021** | 573 | 2 | +$1,311.64 | 302 | 1 | 0.33% | 1.18% | $3.57 | **+$773.66** | -$928.78 | 3.57 | $1,796 / $0.57 |
| **2022** | 633 | 10 | -$1,194.25 | 324 | 2 | 0.62% | 1.00% | $3.04 | **+$379.20** | -$549.58 | 1.62 | $1,794 / $0.63 |
| **2023** | 644 | 10 | -$1,125.45 | 328 | 4 | 1.22% | 0.98% | $3.01 | **-$242.16** | -$791.74 | 0.81 | $1,939 / $0.57 |
| **2024** | 663 | 10 | -$246.83 | 366 | 4 | 1.09% | 1.39% | $4.32 | **+$339.34** | -$452.40 | 1.27 | $2,387 / $0.85 |
| **2025** | 689 | 21 | -$877.77 | 354 | 9 | 2.54% | 2.75% | $8.52 | **+$223.09** | -$229.31 | 1.08 | $3,437 / $1.52 |
| **2026 (کل)** | 406 | 28 | -$2,239.60 | 210 | 8 | 3.81% | 5.41% | $17.21 | **+$1,067.27** | **+$837.96** | **1.44** | $4,555 / $3.36 |
| ↳ `2026.01.01–02.02` | 54 | 8 | -$1,326.88 | 25 | 1 | 4.00% | 7.30% | $23.69 | **+$267.95** | *(Pre)* | **1.89** | $4,672 / $5.54 |
| ↳ `2026.02.03–08.20` | 352 | 20 | -$912.72 | 185 | 7 | 3.78% | 5.14% | $16.33 | **+$799.32** | *(Post)* | **1.38** | $4,540 / $3.06 |

- **تعداد سال‌های مثبت:** `T02` در **`7` سال از `13` سال** (و **۶ سال از ۷ سالِ `2020–2026`**) مثبت بوده است، در مقایسه با فقط **`2` سال از `13`** برای `T00`.
- **روند ماهانه `2026-01` تا `2026-08`:** سه ماهِ بدون استاپ (`2026-02`: `+$585.21`، `2026-06`: `+$338.45`، `2026-07`: `+$325.40` — مجموع `+$1,249.06` با `0` استاپ!) و `2026-01` (`+$241.41`، `1` استاپ در برابر `8` استاپ `T00`!) موتور اصلی سود 2026 بودند؛ در مقابل، `2026-03` با `3` استاپ (`-$512.82`) و `2026-08` با `1` استاپ (`-$135.23`) بخش مهمی از سود میانه راه را پس گرفتند.

---

## ۵. تطبیق دقیق سیگنال‌ها با زمان، جهت و پیوت‌ها و پل علی سود/استاپ (وظایف ۵ و ۶)

تطبیق کامل **هر `7,637` سیگنال خام** با کلید مرکب `(SignalTime, Direction, PivotKeys)` و پیوت‌های `P1..P3` (`results/04_signal_matching_and_45_stops_summary.json` و قطعات `SignalMatched_Master_7637`):

- **اثبات یکسانی ۱۰۰٪ جریان سیگنال خام و پیوت‌ها:**
  - `SignalTime`، `Direction` و `PivotKeys` روی **`7,637/7,637`** سیگنال کاملاً یکسان‌اند.
  - `GannSignal` (`45,823` خط) و `DivergenceCandidates` (`1,177,592` خط) تعداد ردیف دقیقاً یکسان دارند.
  - روی هر **`3,346`** ستاپِ مشترک (`BOTH_OPENED`)، تعداد اختلاف در `P1Time`, `P2Time`, `P3Time`, `P1Price`, `P2Price`, `P3Price` دقیقاً **`0 / 3,346`** است.
- **بررسی تغییر مسیر معاملات مشترک (`BOTH_OPENED_PATH_DIVERGENT`):** تنها **`4` معامله از `3,346`** اختلاف بسیار ناچیز `+$0.02` تا `+$0.10` در پله ۱ (`+$0.24` کل ۱۲.۶ سال) داشته‌اند و **دقیقاً `0` تغییر نتیجه (`TP ↔ STOP`) یا `MaxStep`** رخ داده است → **صفر تداخل پنهان بین ستاپ‌ها**.

### پل علی دقیق سود و استاپ از `T00` (`-$10,669.22` | `125` استاپ) به `T02` (`+$837.96` | `45` استاپ):

| رسته علی سیگنال‌ها | تعداد کل (`7,637`) | بردهای TP | استاپ‌ها | نرخ استاپ رسته | اثر دقیق روی سود `T02 - T00` | اثر روی تعداد استاپ |
|---|---:|---:|---:|---:|---:|---:|
| **نقطه شروع: کل `T00` (تکمیل‌شده)** | **6,695** *(6,694)* | 6,569 | **125** | 1.867% | **-$10,669.22** | **125** |
| **۱. استاپ‌های حذف‌شده توسط فیلتر T02** | **87** | 0 | **-87** | *(حذف `69.6%` کل استاپ‌ها!)* | **+$26,656.42** *(+$22,568 Pre / +$4,089 Post)* | **-87** |
| **۲. معاملات سالم (TP) حذف‌شده توسط فیلتر T02** | **3,258** | -3,258 | 0 | *(نرخ استاپ کل حذف‌شده‌ها = `2.60%`!)* | **-$13,878.33** *(-$11,399 Pre / -$2,479 Post)* | 0 |
| **۳. معاملات T00 جابه‌جاشده با هم‌زمانی (`CONCURRENCY_SHIFT`)** | **4** | -4 | 0 | 0.00% | **-$13.33** | 0 |
| **۴. معاملات جدید آزادشده از هم‌زمانی — بردهای جدید** | **183** | +183 | 0 | — | **+$891.58** *(+$789 Pre / +$103 Post)* | 0 |
| **۵. معاملات جدید آزادشده از هم‌زمانی — استاپ‌های جدید** | **7** | 0 | **+7** | **3.684%** *(190 معامله جدید!)* | **-$2,149.42** *(-$2,149 Pre / $0 Post)* | **+7** |
| **۶. تفاوت جزئی ۴ معامله مشترک (`PathDivergent`)** | 4 *(از 3,346)* | — | 0 | — | **+$0.24** | 0 |
| **نتیجه نهایی: کل `T02` (تکمیل‌شده)** | **3,536** *(3,535)* | 3,490 | **45** | **1.273%** | **+$837.96** *(خطای آشتی: `$0.02`)* | **45** *(آشتی دقیق)* |

> **کشف بسیار مهم درباره معاملات جدید آزادشده هم‌زمانی (`T02_NEW_CONCURRENCY_FREED`):**
> `190` معامله‌ای که در `T00` به‌دلیل فعال‌بودن ستاپ هم‌جهت مسدود بودند اما با حذف ستاپ قبلی در `T02` آزاد و باز شدند، نرخ استاپ **`3.684%`** (`7/190` — بیش از ۳ برابر نرخ استاپ `1.136%` در معاملات مشترک!) و **زیان خالص `-$1,257.84`** (تمام `7` استاپ پیش از `2026.02.02`: `-$1,360.53` Pre و `+$102.69` بدون استاپ در Post) داشتند!
> **علت بازارشناختی:** سیگنال مسدودشده هم‌زمانی معمولاً زمانی تولید می‌شود که ستاپ هم‌جهت قبلی هنوز بسته نشده و بازار در حال حرکت رونددارِ خلاف جهت است؛ حذف ستاپ اول باعث می‌شود اکسپرت ۱ تا ۳ ساعت بعد در ادامه **همان موج رونددارِ مخرب** با واگرایی دوم وارد شود!

---

## ۶. کالبدشکافی دقیق ۴۵ استاپ باقی‌مانده و بررسی تصاویر PNG آن‌ها (وظیفه ۷)

جدول کامل تک‌تک ۴۵ استاپ و متادیتای PNG در `results/04_45_remaining_stops_and_png_forensics.csv` ثبت شده است:

- **صحت ۴۵ تصویر PNG:** هر **`45/45`** فایل PNG در `StopScreenshots/{LONG,SHORT}/` موجود، سالم (`PIL verify PASS`) و با ابعاد یکسان **`1600×3690`** پیکسل هستند.
- **منشأ ۴۵ استاپ و مقایسه تصاویر با `T00`:**
  - **`38` استاپ موجود در `T00` (`EXISTING_T00_STOP`):** میانه اختلاف پیکسلی (`Pixel MAE`) با تصویر متناظر در `T00` برابر **`0.0082` از `255` (`99.997%` تطابق پیکسلی)** است؛ تنها علت تفاوت SHA-256 تغییر ارقام `SetupID` و شماره استاپ در عنوان تصویر است.
  - **`7` استاپ کاملاً جدید ناشی از آزاد شدن ظرفیت هم‌زمانی (`NEW_CONCURRENCY_FREED_STOP`):** همگی پیش از `2026.02.02` (`2014.05.27 S86 BUY`، `2018.12.20 S1103 SELL`، `2019.05.30 S1242 SELL`، `2023.10.13 S2538 SELL`، `2024.08.05 S2825 BUY`، `2024.09.20 S2876 SELL`، `2025.10.21 S3256 BUY`) — ۶ مورد در پله ۵ و مورد هفتم (`2025.10.21` با `ATR_M1=$7.92`) در پله ۳.
- **توزیع ساختاری و بصری ۴۵ استاپ (تأییدشده با مشاهده مستقیم تصاویر PNG):**
  - **جهت:** `26` فروش (`SELL`) و `19` خرید (`BUY`).
  - **پله نهایی:** **`33` مورد پله ۵** (همگی `2014–2025` به‌جز ۱ مورد در `2026`)، **`7` مورد پله ۴** و **`5` مورد پله ۳** (از جمله ۶ مورد از ۷ استاپ پس از `2026.02.02` که به‌دلیل `ATR` بسیار بالا زودهنگام در پله ۳ و ۴ به `-$300` رسیدند؛ نمونه بصری تاییدشده: `#3394 SELL 2026.03.31` با `S1=4615.05`, `S3=4659.95`, `ATR=$7.77`, `22/24 EMA AGAINST` و `Gann M15 BULL`).
  - **هم‌سویی با گن M15 (`GannAligned`):** **`30 / 45` (`66.67%`)** از کل ۴۵ استاپ باقی‌مانده و **`6 / 7` (`85.7%`)** از استاپ‌های پس از `2026.02.02` **خلاف روند گن M15 (`GannAligned = 0`)** بوده‌اند!
  - **نزدیکی به آستانه `T02` (`-0.7597`):** **`19 / 45` (`42.2%`)** در فاصله `<= 0.50` واحد زیر آستانه بوده‌اند (`RiskScore` بین `-0.7846` تا `-4.3422`، میانه `-1.3357`).
  - **میزان پوشش توسط تست‌های فریز‌شده دیگر (بدون تغییر ضرایب):**
    - `T05_RSI_Gann_50`: مسدودکردن **`23 / 45` (`51.1%`)** از استاپ‌های باقی‌مانده `T02` (شامل `3/7` استاپ جدید هم‌زمانی).
    - `T01_RSI_30`: مسدودکردن **`21 / 45` (`46.7%`)** از استاپ‌های باقی‌مانده `T02` (شامل `3/7` استاپ جدید هم‌زمانی).
    - `T08_RSI_Gann_ATR_70`: مسدودکردن `14 / 45` (`31.1%`).

---

## ۷. ممیزی کامل `Phase5_SignalGate`، صحت فیلتر و اثبات نبود Look-Ahead (وظیفه ۸)

ممیزی کامل `Phase5_SignalGate_T02_RSI_50_XAUUSD_RSI_M5_M1RB_1388707200_7642.csv` (`results/05_signalgate_and_next_test_audit.json`):

1. **آشتی کامل ۱۰ شمارنده:** `SignalID` پیوسته `1..7637` | `ConcurrencyBlocked = 458` (`BYPASSED / NOT_EVALUATED / SetupID=0`) | `Evaluated = 7,179` (`100% VALID`) = `FilterRejected (3,642, SKIPPED_BY_FILTER, SCORE_ABOVE_THRESHOLD)` + `GateAllowed (3,537)` = `OpenedSetups (3,536)` + `ExecutionFailed (1)` (`SignalID=6817`, `2025.07.15 23:58 SELL`, `RiskScore=-1.430143`, رد سفارش rollover بروکر در `23:59`). تطابق `3,536/3,536` یک‌به‌یک با `RX_Features`.
2. **صحت ۱۰۰٪ فرمول و آستانه روی هر `7,179` سطر ارزیابی‌شده:**
   - حداکثر خطای بازمحاسبه `RSI_M5_Slope5 = sign * (Shift1 - Shift6) / 5`: `6.0e-7` (صرفاً گردشدن ۶ رقم).
   - حداکثر اختلاف `RiskScore` با `RSI_M5_Slope5`: **`0.0`**.
   - آستانه `-0.759700` روی `7,179/7,179` سطر و **تعداد خطای تصمیم `ALLOW (<= -0.7597)` در برابر `REJECT_FILTER (> -0.7597)`: دقیقاً `0 / 7,179`** (نمونه مرز دقیق: `-0.759398 -> REJECT_FILTER`, `-0.760093 -> ALLOW`).
3. **تطابق ویژگی‌ها:** روی هر `6,694` سیگنال مشترک ارزیابی‌شده بین `T00` و `T02`: اختلاف **`0.0`** در تمام ویژگی‌های عددی و **`0`** اختلاف در `GannDirection`/`GannAligned`. همچنین **`7,179/7,179` (`0` اختلاف)** تطابق `Gann_M15` با `GannSignal.csv` و **`0.0`** اختلاف `ATR_M1` با `FAM_R34B`.
4. **اثبات قطعی نبود Look-Ahead (`ZERO_LOOKAHEAD_PROVEN_ALL_7179_EVALUATED = true`):**
   - `0` نقض در `SignalTime + 59 <= FeatureAsOfTime < DecisionTime` (در ۱۴ گپ بازار/آخر هفته کندل‌های بسته‌شده قبلی استفاده شده‌اند).
   - `0` نقض در بسته بودن `RSI_M5_Shift1` پیش از `SignalTime+59` و `DecisionTime` (`1,292/1,292` مرز دقیق `:04/:09/.../:59`).
   - `0` نقض در `RSI_M5_Shift6 < Shift1`، `ATR_M1_Shift1 == SignalTime`، و `Gann_M15_LastBarTime <= SignalTime <= AsOfTime < DecisionTime` (`Gann_M15_BarsUsed` بین `144` تا `1,260`).

---

## ۸. مقایسه پیش‌بینی تاریخی فاز `4.3-V` با نتیجه واقعی MT5 (وظیفه ۹)

| مقایسه | بازه زمانی | ستاپ‌ها | استاپ‌ها | نرخ استاپ | سود خالص | PF | علت دقیق تفاوت |
|---|---|---:|---:|---:|---:|---:|---|
| **پیش‌بینی OOS فاز `4.3-V` (`Purged WF`)** | `2018.01–2026.02` | 2,325 *(49.5%)* | 22 | 0.946% | **+$2,589.79** | 1.376 | برش ایستا بدون چرخه هم‌زمانی MT5 |
| **شبیه‌سازی ایستای `T02` روی `T00`** | `2018.01–2026.02.02` | 2,336 | 22 | 0.942% | **+$2,683.83** | 1.390 | تقریباً یکسان با پیش‌بینی `4.3-V` |
| **اجرای واقعی MT5 `T02`** | `2018.01–2026.02.02` | **2,476** *(+140)* | **28** *(+6)* | **1.131%** | **+$1,620.24** | **1.186** | `+6` استاپ جدید آزادشده هم‌زمانی (`~-$1,064`) |
| **شبیه‌سازی ایستای `T02` روی `T00` (کل Pre)** | `2014.01–2026.02.02` | 3,171 *(50.0%)* | 31 | 0.978% | **+$1,403.96** | 1.141 | اضافه شدن دوره ضعیف `2014–2017` (`-$1,280`) |
| **اجرای واقعی MT5 `T02` (کل Pre)** | `2014.01–2026.02.02` | **3,350** *(+179)* | **38** *(+7)* | **1.134%** | **+$38.64** | **1.003** | `-$1,360.53` کشش ۱۸۱ معامله جدید آزادشده هم‌زمانی (`+7` استاپ) + `-$13.33` جابه‌جایی ۴ معامله |
| **شبیه‌سازی ایستای `T02` (Post Holdout)** | `2026.02.03–08.20` | 176 | 7 | 3.977% | **+$696.63** | 1.330 | — |
| **اجرای واقعی MT5 `T02` (Post Holdout)** | `2026.02.03–08.20` | **185** *(+9)* | **7** *(0)* | **3.784%** | **+$799.32** | **1.379** | `9` معامله جدید هم‌زمانی همگی TP شدند (`+$102.69`, `0` استاپ!) |

**نتیجه کلیدی تطابق پیش‌بینی با واقعیت:** قدرت واقعی فیلتر در کاهش نسبی نرخ استاپ در هر دو دوره **کاملاً مطابق پیش‌بینی فاز `4.3-V` در MT5 تأیید شد** (`RiskRatio = 0.685` در Pre و `0.666` در Post Holdout — پایداری شگفت‌انگیز OOS!). اما **سود خالص واقعی در MT5 به میزان دقیقاً `-$1,365` کمتر از شبیه‌سازی ایستای `2014–2026.02` بود** که **۱۰۰٪ آن ناشی از اثر دینامیک آزادسازی ظرفیت هم‌زمانی (`+181` معامله جدید با `7` استاپ)** است.

---

## ۹. علت دقیق تمرکز سود در بخش انتهایی 2026 (وظیفه ۱۰)

ممیزی کمی (`results/03_2026_concentration_forensics.json`) نشان داد **`95.39%` سود خالص کل ۱۲.۶ سال (`+$799.32` از `+$837.96`)** در ۶.۵ ماه پس از `2026.02.02` (`5.23%` معاملات) و **کل `2026` (`+$1,067.27`)** به‌دلیل **چهار مکانیسم کاملاً قابل اندازه‌گیری** رقم خورده است (و نه باگ یا نشت داده):

1. **مکانیسم اصلی — عدم تقارن ساختاریِ «TP متناسب با ATR در برابر استاپ ثابت `$300`» (`r = 0.9953`!):**
   - همبستگی سالانه بین `AvgATR_M1` و `AvgWinUSD` در `T02` برابر **`r = 0.9953`** (ماهانه روی ۱۵۲ ماه: `r = 0.9572`) است.
   - در سیستم FAM فواصل پله‌ها و اهداف `TP1..TP3` با `ATR_M1` مقیاس می‌شوند، اما حد ضرر حساب **ثابت اسمی `-$300`** باقی می‌ماند.
   - در `2014–2019` (طلا `~$1,268`, `ATR_M1 = $0.39`)، `AvgWin` تنها **`$1.72`** بود → نرخ استاپ سربه‌سر **`0.56%`** (عملاً دست‌نیافتنی، منجر به زیان `-$1,924.46`).
   - در `2026.02.03–08.20` (طلا `~$4,540`, `ATR_M1 = $3.06`, **`4.39x`** بیشتر از کل دوره قبل)، `AvgWin` **`4.66x`** جهش کرد (از `$3.51` به **`$16.33`**؛ پله ۲ از `$5.51` به **`$29.11`** و پله ۳ از `$5.48` به **`$20.72`**!) → در نتیجه نرخ استاپ سربه‌سر از **`1.14%` به `5.14%`** صعود کرد!
   - **آزمون خلاف‌واقع (Counterfactual Proof):** اگر `AvgWin` در دوره پس از `2026.02.02` همان `$3.51` دوره قبل می‌ماند، `T02` در این دوره **`-$1,484.26` زیان** می‌کرد (نه `+$799.32` سود!). تجزیه عددی دقیق: اثر جهش `4.66x` اندازه بردها = **`+$2,283.58`** منهای اثر افزایش نرخ استاپ نوسانی (`3.78%` در برابر `1.13%`) = **`-$1,476.18`** → خالص **`+$807 ≈ +$799.32`**.
2. **ثبات واقعی فیلتر در رژیم نوسان انفجاری 2026:** در شرایطی که در `T00` نرخ استاپ `2026.02–08` به `5.68%` (بالاتر از سربه‌سر `4.89%` → زیان `-$912.72`) رسید، `T02` دقیقاً همان کاهش نسبی **`-33.4%`** را حفظ کرد (`3.78%` در برابر سربه‌سر `5.14%` → حاشیه ایمنی **`+1.36` واحد درصد** و `Expectancy = +$4.32` در برابر `+$0.01` در دوره پیشین!).
3. **نقش صفرِ استاپ‌های جدید هم‌زمانی در Post-2026:** برخلاف `2014–2025` که `7` استاپ جدید هم‌زمانی `-$1,361` از سود `T02` را بلعیدند، در `2026.02–08` هر ۹ معامله آزادشده TP شدند (`+$102.69`, `0` استاپ).
4. **تمرکز شدید روی معدودی معاملات بزرگ و ۳ ماه بدون استاپ (هشدار شکنندگی!):**
   - تنها **۱۰ معامله برتر Post-2026** مجموعاً **`+$661.42`** ساخته‌اند؛ با حذف آن‌ها سود Post-2026 به `+$137.90` افت می‌کند، و با حذف **۲۰ معامله برتر کل ۱۲.۶ سال** سود کل `T02` از `+$837.96` به **`-$504.06`** منفی می‌شود! همچنین **`2026-02`** به‌تنهایی (`+$585.21`, `0` استاپ) معادل `70%` کل سود ۱۲.۶ سال است.

---

## ۱۰. پیشنهاد مستند برای انتخاب تست بعدی — بدون هیچ تغییر در ضرایب فیلتر (وظیفه ۱۱)

مقایسه جامع تمام فایل‌های `.set` فریز‌شده (`T00..T09`) بدون تغییر حتی یک رقم از ضرایب (`results/05_frozen_next_test_matrix_t00_to_t09.csv`):

| تست فریز‌شده (`.set`) | نگهداری ایستا | استاپ کل (نرخ) | سود ایستا کل (`PF`) | Max Bal DD | سود بدون 2026 (`2014–2025`) | سود Post-2026 (`استاپ`) | استاپ‌های `T02` مسدودشده (از `45`) | ارزیابی برای تست بعدی |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **`T01_RSI_30.set`** | **30.2%** | **20 (0.99%)** | **+$2,392.79 (1.375)** | **$787** | **+$1,398.27** | **+$875.02 (3)** | **21 / 45** *(3/7 جدید)* | **🥇 اولویت ۱ (پیشنهاد اصلی)** |
| `T02_RSI_50.set` *(اجراشده)* | 50.0% | 38 (1.14%) | +$2,100.59 (1.174) | $1,690 | +$1,157.12 | +$696.63 (7) | — | مرجع اجراشده (`+$838` واقعی) |
| **`T05_RSI_Gann_50.set`** | **50.1%** | **37 (1.10%)** | **+$1,129.60 (1.094)** | **$1,574** | **+$447.12** | **+$386.34 (7)** | **23 / 45** *(3/7 جدید)* | **🥈 اولویت ۲ (کنترل A/B گن در ۵۰٪)** |
| `T06_RSI_Gann_70.set` | 70.1% | 67 (1.43%) | -$2,573.81 (0.880) | $2,891 | -$2,317.79 | -$373.78 (13) | 0 / 45 | ❌ رد (زیان‌ده حتی پیش از هم‌زمانی) |
| `T03_RSI_70.set` | 70.0% | 74 (1.58%) | -$3,795.58 (0.837) | $4,446 | -$3,432.79 | +$191.16 (12) | 0 / 45 | ❌ رد (زیان‌ده) |
| `T07_RSI_Gann_80.set` | 80.1% | 84 (1.57%) | -$4,939.57 (0.815) | $5,215 | -$3,955.68 | -$536.37 (15) | 0 / 45 | ❌ رد (زیان‌ده) |
| `T08_RSI_Gann_ATR_70.set` | 68.6% | 62 (1.35%) | -$5,321.84 (0.731) | $5,578 | -$4,895.95 | -$12.80 (6) | 14 / 45 | ❌ رد (جریمه ATR بردهای 2026 را می‌کشد!) |
| `T04_RSI_80.set` | 80.2% | 91 (1.70%) | -$6,316.81 (0.779) | $6,600 | -$5,269.60 | -$285.15 (15) | 0 / 45 | ❌ رد (زیان‌ده) |

### جمع‌بندی پیشنهاد مستند برای اجرای بعدی در MT5 (با همان `$100,000`، پوشه خالی `Common\Files` و ذخیره گزارش HTML/XML):
1. **🥇 تست بعدی پیشنهادی شماره ۱: `T01_RSI_30.set` (`inp_p5_filter_mode=1`, `inp_p5_threshold=-1.318500`, صفر تغییر در ضرایب)**
   - **چرا `T01` بر تمام گزینه‌های دیگر برتری قطعی دارد؟**
     - تنها تنظیم فریز‌شده که نرخ استاپ را **به زیر `1.0%` (`0.990%`, فقط `20` استاپ ایستا)** می‌رساند و همزمان **`AvgWin` را بالا نگه می‌دارد (`$4.22`)**.
     - بالاترین `PF` (`1.375`)، کمترین Drawdown (`$787` — نصف `T02`) و **تنها تستی که حتی با حذف کامل سال `2026` سود قابل‌توجه `+$1,398.27` در `2014–2025` می‌سازد** (پاسخ مستقیم به آسیب‌پذیری تمرکز سود در 2026!) در حالی که در Post-`2026.02.02` نیز بهترین نتیجه (`+$875.02`, فقط `3` استاپ) را ثبت کرده است.
     - حاشیه سود ایستای `+$2,393` آن به‌اندازه کافی بزرگ است که حتی پس از کسر کشش منفی معاملات آزادشده هم‌زمانی نیز شانس واقعی سودآوری پایدار در MT5 را داشته باشد.
2. **🥈 تست بعدی پیشنهادی شماره ۲ (در صورت اجرای دو تست): `T05_RSI_Gann_50.set` (`inp_p5_filter_mode=2`, `inp_p5_threshold=-4.161084`)**
   - بهترین آزمون A/B کنترل‌شده در **همان ۵۰٪ نگهداری `T02`** برای سنجش مستقیم اثر `Gann M15` در دنیای واقعی MT5 (مسدودسازی `23/45` استاپ `T02` و `6/7` استاپ Post-2026). اما با توجه به کشف ممیزی ما درباره **مبادله `AvgWin` در گن** (`GannAligned=1` دارای `AvgWin = $3.51` در برابر `$4.80` برای `GannAligned=0` است که سود ایستای `T05` را به `+$1,130` کاهش می‌دهد)، احتمال آنکه کشش هم‌زمانی سود `T05` را نزدیک سربه‌سر کند از `T01` بیشتر است؛ لذا **`T01` اولویت نخست** و **`T05` اولویت دوم** است.
3. **چرا تست‌های ۷۰٪ و ۸۰٪ (`T03`, `T04`, `T06`, `T07`, `T08`, `T09`) اکنون نباید اجرا شوند؟** زیرا نرخ استاپ آن‌ها (`1.35%–1.70%`) همچنان بالاتر از نرخ سربه‌سر ۱۲ ساله است و حتی پیش از اثر منفی هم‌زمانی، `-$2,574` تا `-$6,317` زیان‌ده‌اند؛ به‌ویژه `T08` به‌علت جریمه‌کردن `Log_M1_ATR_Pct` معاملات سودآور نوسان بالای `2025–2026` را حذف می‌کند.

---

## ۱۱. نمودارها و دسترسی مستقیم به CSVها روی GitHub

- نمودارهای تحلیلی: `charts/fig01_equity_and_drawdown_t00_vs_t02.png` تا `fig04_45_stops_anatomy_and_frozen_next_test_matrix.png`.
- راهنمای کامل فایل‌های CSV مستقل و قطعات زیر `2 MB`: `extracted_csvs/CHATGPT_AUDIT_INDEX.md`.
- مانیفست رمزنگاری SHA-256 کل بسته: `FAM_Phase_5_0_Fix1_T02_SHA256_Manifest.csv`.
"""
    (PKG / "FAM_Phase_5_0_Fix1_T02_Audit_Report_FA.md").write_text(md, encoding="utf-8")


def write_and_verify_manifest() -> int:
    mf = PKG / "FAM_Phase_5_0_Fix1_T02_SHA256_Manifest.csv"
    files = sorted(
        p for p in PKG.rglob("*")
        if p.is_file() and p != mf and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    rows = [(p.relative_to(ROOT).as_posix(), p.stat().st_size, sha256_file(p)) for p in files]
    with mf.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["relative_path", "bytes", "sha256"])
        w.writerows(rows)
    # Self-verify
    for rel, sz, h in rows:
        p = ROOT / rel
        assert p.stat().st_size == sz and sha256_file(p) == h
    return len(rows)


def main() -> None:
    print("[06] Generating 4 diagnostic charts...")
    build_charts()
    print("[06] Exporting T02 standalone CSVs & <= 1.75 MB text chunks...")
    export_t02_csvs_and_chunks()
    print("[06] Writing comprehensive Persian audit report...")
    write_persian_report()
    print("[06] Writing & verifying SHA-256 manifest...")
    n = write_and_verify_manifest()
    tot_b = sum(p.stat().st_size for p in PKG.rglob("*") if p.is_file())
    max_f = max((p.stat().st_size, p.relative_to(PKG).as_posix()) for p in PKG.rglob("*") if p.is_file())
    print(f"[06] DONE! {n} audited files + manifest ({n+1} total) in {PKG.name}/")
    print(f"[06] Total package size: {tot_b:,} bytes ({tot_b/1e6:.2f} MB)")
    print(f"[06] Largest single file: {max_f[0]:,} bytes ({max_f[0]/1e6:.2f} MB) -> {max_f[1]}")


if __name__ == "__main__":
    main()
