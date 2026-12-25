#!/usr/bin/env python3
"""
FAM Phase 5.0-Fix1 T01_RSI_30 (New3) Independent Adversarial Audit — Script 06:
1. Generates 4 publication-grade diagnostic charts in charts/.
2. Builds a styled 12-sheet Excel workbook: FAM_Phase_5_0_Fix1_T01_Audit_Workbook.xlsx.
3. Exports directly-inspectable T01 standalone CSVs & <= 1.75 MB header-preserving text chunks
   in extracted_csvs/ + CHATGPT_AUDIT_INDEX.md (idempotent; every file < 2.0 MB).
4. Writes the complete adversarial Persian audit report:
   FAM_Phase_5_0_Fix1_T01_Audit_Report_FA.md.
5. Writes and self-verifies FAM_Phase_5_0_Fix1_T01_SHA256_Manifest.csv.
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
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

ROOT = Path("/home/user/FAM")
PKG = ROOT / "FAM_Phase_5_0_Fix1_T01_Audit"
RES = PKG / "results"
CHR = PKG / "charts"
EXT = PKG / "extracted_csvs"
CHR.mkdir(parents=True, exist_ok=True)

WORK = Path("/tmp/fam_t01_audit")
T00_DIR = WORK / "t00_extracted" / "Files"
T02_DIR = WORK / "t02_extracted" / "Files"
T01_DIR = WORK / "t01_extracted" / "Files"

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
    meta = []
    with src.open("r", encoding="utf-8-sig", errors="replace") as f:
        l1 = f.readline()
        header = f.readline() if l1.strip().lower().startswith("sep=") else l1
        part = 1
        cur = [header]
        cur_b = len(header.encode("utf-8"))
        r0 = 1

        def flush():
            nonlocal part, cur, cur_b, r0
            op = dst_dir / f"{prefix}_part{part:02d}.csv"
            op.write_text("".join(cur), encoding="utf-8")
            nd = len(cur) - 1
            r1 = r0 + nd - 1 if nd > 0 else r0 - 1
            meta.append({"file": op.relative_to(PKG).as_posix(), "bytes": op.stat().st_size, "data_rows": nd, "row_range": f"{r0}..{r1}"})
            part += 1
            cur = [header]
            cur_b = len(header.encode("utf-8"))
            r0 = r1 + 1

        for ln in f:
            lb = len(ln.encode("utf-8"))
            if len(cur) > 1 and (cur_b + lb) > max_bytes:
                flush()
            cur.append(ln)
            cur_b += lb
        if len(cur) > 1 or part == 1:
            flush()
    return meta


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

    def load_curve(d: Path) -> pd.DataFrame:
        c = pd.read_csv(d / "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv", usecols=["SetupID", "CloseTime", "FinalEvent", "FinalProfit"])
        c = c[c["FinalEvent"] != "EOT_OPEN"].copy()
        c["DT"] = pd.to_datetime(c["CloseTime"], format="%Y.%m.%d %H:%M:%S")
        c = c.sort_values(["DT", "SetupID"])
        c["Bal"] = 100000.0 + c["FinalProfit"].cumsum()
        c["DD"] = c["Bal"] - c["Bal"].cummax()
        return c

    c0 = load_curve(T00_DIR)
    c2 = load_curve(T02_DIR)
    c1 = load_curve(T01_DIR)
    cutoff = pd.Timestamp("2026-02-02 23:59:59")

    # --- FIG 01: Three-way Equity & Drawdown ---
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 8.2), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    ax1.plot(c0["DT"], c0["Bal"], color="#ef4444", lw=1.6, alpha=0.85, label="T00 Baseline (OFF) — Completed: $89,330.78 (-$10,669 | 125 Stops | DD $10,958)")
    ax1.plot(c2["DT"], c2["Bal"], color="#38bdf8", lw=1.8, alpha=0.9, label="T02 RSI_50 (<= -0.7597) — Completed: $100,837.96 (+$838 | 45 Stops | DD $2,375)")
    ax1.plot(c1["DT"], c1["Bal"], color="#22c55e", lw=2.3, label="T01 RSI_30 (<= -1.3185) — Completed: $101,446.87 (+$1,447 | 25 Stops | DD $1,081)")
    ax1.axhline(100000.0, color="#94a3b8", ls="--", lw=1.0, alpha=0.8)
    ax1.axvline(cutoff, color="#f59e0b", ls=":", lw=1.8, label="2026.02.02 Cutoff (T01 Pre: +$484 | Post: +$963 | Ex-2026: +$364)")
    ax1.set_title("FAM 5.0 Fix1 Real-Tick MT5 Balance & Drawdown: T00 vs T02 vs T01 ($100,000 Research Capital)", fontsize=12.5, fontweight="bold")
    ax1.set_ylabel("Realized Balance (USD)")
    ax1.legend(loc="lower left", fontsize=8.8, facecolor="#0f172a", edgecolor="#475569")
    ax1.grid(True)

    ax2.fill_between(c0["DT"], c0["DD"], 0, color="#ef4444", alpha=0.28, label="T00 DD (Max -$10,958)")
    ax2.fill_between(c2["DT"], c2["DD"], 0, color="#38bdf8", alpha=0.45, label="T02 DD (Max -$2,375, -78.3%)")
    ax2.fill_between(c1["DT"], c1["DD"], 0, color="#22c55e", alpha=0.72, label="T01 DD (Max -$1,081, -90.1%)")
    ax2.axvline(cutoff, color="#f59e0b", ls=":", lw=1.8)
    ax2.set_ylabel("Drawdown (USD)")
    ax2.set_xlabel("Date (2014.01 – 2026.08)")
    ax2.legend(loc="lower left", fontsize=8.8, facecolor="#0f172a", edgecolor="#475569")
    ax2.grid(True)
    fig.tight_layout()
    fig.savefig(CHR / "fig01_threeway_equity_and_drawdown_t00_t02_t01.png", dpi=150)
    plt.close(fig)

    # --- FIG 02: Three-way Annual PnL, Stops, T01 ATR Scaling & Breakeven ---
    ann = pd.read_csv(RES / "03_annual_threeway_t00_t02_t01.csv").iloc[:13].copy()
    yrs = ann["Period"].tolist()
    x = np.arange(len(yrs))
    w = 0.27
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.2))

    ax = axes[0, 0]
    ax.bar(x - w, ann["T00_NetPnL"], w, color="#ef4444", alpha=0.82, label="T00")
    ax.bar(x, ann["T02_NetPnL"], w, color="#38bdf8", alpha=0.88, label="T02")
    ax.bar(x + w, ann["T01_NetPnL"], w, color="#22c55e", alpha=0.95, label="T01")
    ax.axhline(0, color="#cbd5e1", lw=0.9)
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("Annual Completed Net PnL (USD): T00 vs T02 vs T01", fontweight="bold")
    ax.set_ylabel("Net PnL (USD)")
    ax.legend(facecolor="#0f172a")
    ax.grid(True, axis="y")

    ax = axes[0, 1]
    ax.bar(x - w, ann["T00_Stops"], w, color="#ef4444", alpha=0.82, label="T00 (125)")
    ax.bar(x, ann["T02_Stops"], w, color="#38bdf8", alpha=0.88, label="T02 (45)")
    ax.bar(x + w, ann["T01_Stops"], w, color="#22c55e", alpha=0.95, label="T01 (25 — 0 in 2015/19/22, 7 in 2025!)")
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("Annual Stop Count (-$300): T00 vs T02 vs T01", fontweight="bold")
    ax.set_ylabel("Stops")
    ax.legend(loc="upper left", fontsize=8.5, facecolor="#0f172a")
    ax.grid(True, axis="y")

    ax = axes[1, 0]
    ax.plot(x, ann["T01_AvgWin"], "o-", color="#22c55e", lw=2.2, label="T01 Avg Win (USD)")
    ax_r = ax.twinx()
    ax_r.plot(x, ann["T01_AvgATR_M1"], "s--", color="#f59e0b", lw=2.0, label="Avg M1 ATR (USD)")
    ax_r.set_ylabel("Avg M1 ATR (USD)", color="#f59e0b")
    ax_r.tick_params(axis="y", colors="#f59e0b")
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("T01 AvgWin vs M1 ATR Scaling (r = 0.9953)", fontweight="bold")
    ax.set_ylabel("T01 Avg Win per TP (USD)", color="#22c55e")
    ax.grid(True)

    ax = axes[1, 1]
    ax.plot(x, ann["T01_Breakeven_SR_Pct"], "o-", color="#a855f7", lw=2.2, label="T01 Breakeven Stop Rate (%)")
    ax.plot(x, ann["T01_StopRate_Pct"], "s-", color="#22c55e", lw=2.1, label="T01 Actual Stop Rate (%)")
    ax.plot(x, ann["T02_StopRate_Pct"], "^--", color="#38bdf8", lw=1.5, alpha=0.85, label="T02 Actual Stop Rate (%)")
    ax.fill_between(x, ann["T01_StopRate_Pct"], ann["T01_Breakeven_SR_Pct"],
                    where=(ann["T01_Breakeven_SR_Pct"] >= ann["T01_StopRate_Pct"]), color="#22c55e", alpha=0.22, interpolate=True)
    ax.fill_between(x, ann["T01_StopRate_Pct"], ann["T01_Breakeven_SR_Pct"],
                    where=(ann["T01_Breakeven_SR_Pct"] < ann["T01_StopRate_Pct"]), color="#ef4444", alpha=0.22, interpolate=True)
    ax.set_xticks(x); ax.set_xticklabels(yrs, rotation=45)
    ax.set_title("T01 Breakeven vs Actual Stop Rate (2025 Spike vs 2026 Edge)", fontweight="bold")
    ax.set_ylabel("Stop Rate (%)")
    ax.legend(loc="upper left", fontsize=8.5, facecolor="#0f172a")
    ax.grid(True)
    fig.tight_layout()
    fig.savefig(CHR / "fig02_threeway_annual_pnl_stops_and_2026_atr_scaling.png", dpi=150)
    plt.close(fig)

    # --- FIG 03: Exact Causal Waterfall (T00 -> T01) & Cohort Stop Rates ---
    s04 = json.loads((RES / "04_signal_matching_concurrency_and_25_stops_summary.json").read_text(encoding="utf-8"))
    wf = s04["Waterfall_T00_to_T01_Full"]
    labels = [
        "T00 Base\n(-$10,669)",
        "+105 Stops\nRemoved\n(+$32,142)",
        "-4,566 Wins\nRemoved\n(-$19,071)",
        "4 Displaced\n& PathDiff\n(-$13)",
        "+127 New\nFreed Wins\n(+$588)",
        "-5 New\nFreed Stops\n(-$1,531)",
        "T01 Final\n(+$1,447)",
    ]
    vals = [
        wf["T00_Completed"]["NetPnL"],
        -wf["Removed_By_Filter"]["Stop_PnL"],
        -wf["Removed_By_Filter"]["TP_PnL"],
        -wf["Removed_By_ConcurrencyShift"]["NetPnL"] + wf["Both_Opened"]["PathDivergent_PnL_Delta"],
        wf["New_Concurrency_Freed"]["TP_PnL"],
        wf["New_Concurrency_Freed"]["Stop_PnL"],
        wf["T01_Completed"]["NetPnL"],
    ]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8), gridspec_kw={"width_ratios": [1.55, 1]})
    cols = ["#ef4444", "#22c55e", "#f97316", "#94a3b8", "#38bdf8", "#dc2626", "#10b981"]
    bars = ax1.bar(range(len(vals)), vals, color=cols, edgecolor="#0f172a")
    ax1.axhline(0, color="#cbd5e1", lw=1.0)
    ax1.set_xticks(range(len(labels))); ax1.set_xticklabels(labels, fontsize=8.4)
    ax1.set_ylim(-23000, 36500)
    ax1.set_title("Exact Causal PnL Bridge ($0.00 Err): T00 (-$10,669) -> T01 (+$1,447)", fontweight="bold")
    ax1.set_ylabel("USD")
    ax1.grid(True, axis="y")
    for b, v in zip(bars, vals):
        txt = f"+${v:,.0f}" if v >= 0 else f"-${abs(v):,.0f}"
        ax1.text(b.get_x() + b.get_width() / 2, v + (800 if v >= 0 else -1950), txt, ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    cohorts = ["T00 All\n(6,694)", "Filter\nRejected\n(4,671)", "Both\nOpened\n(2,019)", "T01 New\nFreed\n(132)", "T01 All\n(2,151)"]
    sr_v = [1.867, 2.248, 0.991, 3.788, 1.162]
    c_cols = ["#94a3b8", "#ef4444", "#22c55e", "#f59e0b", "#38bdf8"]
    b2 = ax2.bar(range(len(cohorts)), sr_v, color=c_cols)
    ax2.set_xticks(range(len(cohorts))); ax2.set_xticklabels(cohorts, fontsize=9)
    ax2.set_ylim(0, 4.35)
    ax2.set_title("Stop Rate by Causal Signal Cohort (%)", fontweight="bold")
    ax2.set_ylabel("Stop Rate (%)")
    ax2.grid(True, axis="y")
    for b, v in zip(b2, sr_v):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.09, f"{v:.2f}%", ha="center", fontsize=9, fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHR / "fig03_t01_causal_waterfall_and_concurrency_drag.png", dpi=150)
    plt.close(fig)

    # --- FIG 04: 25 T01 Stops Anatomy & Statistical Comparison vs Similar/Deep TP Wins ---
    s25 = pd.read_csv(RES / "04_25_t01_stops_and_png_forensics.csv")
    disc = pd.read_csv(RES / "04_stops_vs_similar_wins_feature_discrimination.csv").set_index("Feature")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), gridspec_kw={"width_ratios": [1.05, 1.25]})
    style_map = {
        "EXISTING_T00_STOP": ("o", 70, "#ffffff", "Existing T00 Stop (20)"),
        "NEW_FREED_IN_T02_AND_T01": ("D", 105, "#f59e0b", "Freed in T02 & T01 (4)"),
        "BRAND_NEW_T01_CONCURRENCY_FREED_STOP": ("*", 210, "#fde047", "Brand-New T01-Only Freed (1: S1649)"),
    }
    for orig, (mk, sz, ec, lbl_o) in style_map.items():
        sub = s25[s25["Origin"] == orig]
        colors_pt = ["#ef4444" if g == 0 else "#38bdf8" for g in sub["GannAligned"]]
        ax1.scatter(sub["RSI_M5_Slope5"], sub["ATR_M1"], c=colors_pt, s=sz, marker=mk, edgecolors=ec, lw=1.1, label=lbl_o)
    ax1.axvline(-1.3185, color="#f59e0b", ls="--", lw=1.5, label="T01 Threshold (-1.318500)")
    ax1.scatter([], [], c="#ef4444", s=55, label="Fill Red = GannAligned 0 (15/25 = 60%)")
    ax1.scatter([], [], c="#38bdf8", s=55, label="Fill Blue = GannAligned 1 (10/25 = 40%)")
    ax1.set_title("Anatomy of All 25 T01 Stops (Origin, Gann & ATR)", fontweight="bold")
    ax1.set_xlabel("M5 RSI Slope5 (T01 RiskScore)")
    ax1.set_ylabel("M1 ATR at Signal (USD)")
    ax1.legend(loc="upper left", fontsize=7.8, facecolor="#0f172a")
    ax1.grid(True)

    # Right panel: Normalized relative comparison of key significant discriminators (25 Stops vs 75 Matched TP vs 189 Deep Step4-5 TP)
    feats_show = [
        ("M15_ADX", "M15 ADX\n(p=0.0075)", 40.0),
        ("DI_AgainstCount", "DI Against /6\n(p=0.046)", 6.0),
        ("CounterEMA200", "CounterEMA200\n(p=0.044)", 1.0),
        ("RoomAgainstATR_H4", "H4 Room ATR\n(p=0.021)", 5.0),
        ("ATR_M1", "M1 ATR (USD)\n(p=0.0004 vs Deep)", 2.5),
    ]
    y = np.arange(len(feats_show))
    h = 0.25
    v_stop = [disc.loc[f, "Stops25_Mean"] / sc * 100.0 for f, _, sc in feats_show]
    v_mat = [disc.loc[f, "MatchedTP_Mean"] / sc * 100.0 for f, _, sc in feats_show]
    v_deep = [disc.loc[f, "DeepStep45_TP_Mean"] / sc * 100.0 for f, _, sc in feats_show]

    ax2.barh(y - h, v_stop, h, color="#ef4444", alpha=0.92, label="25 T01 Stops (Mean)")
    ax2.barh(y, v_mat, h, color="#38bdf8", alpha=0.88, label="75 Matched Similar TP Wins")
    ax2.barh(y + h, v_deep, h, color="#22c55e", alpha=0.88, label="189 Deep Step 4-5 Recovery TP Wins")
    ax2.set_yticks(y); ax2.set_yticklabels([lbl for _, lbl, _ in feats_show], fontsize=8.8)
    ax2.set_ylim(5.15, -0.55)
    ax2.set_xlim(0, 122)
    ax2.set_xlabel("Relative Scale (% of Reference Cap — Exact Means Labeled)")
    ax2.set_title("25 T01 Stops vs Similar & Deep-Recovery Successful Trades", fontweight="bold")
    for i, (f, _, sc) in enumerate(feats_show):
        ax2.text(v_stop[i] + 1.5, i - h, f"{disc.loc[f, 'Stops25_Mean']:.2f}", va="center", fontsize=8, color="#fca5a5", fontweight="bold")
        ax2.text(v_mat[i] + 1.5, i, f"{disc.loc[f, 'MatchedTP_Mean']:.2f}", va="center", fontsize=8, color="#7dd3fc")
        ax2.text(v_deep[i] + 1.5, i + h, f"{disc.loc[f, 'DeepStep45_TP_Mean']:.2f}", va="center", fontsize=8, color="#86efac")
    ax2.legend(loc="lower center", ncol=3, fontsize=7.6, facecolor="#0f172a", edgecolor="#475569")
    ax2.grid(True, axis="x")

    fig.tight_layout()
    fig.savefig(CHR / "fig04_25_stops_vs_similar_tp_wins_forensics.png", dpi=150)
    plt.close(fig)


def build_excel_workbook() -> Path:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    hdr_fill = PatternFill("solid", fgColor="1E293B")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    diff_fill = PatternFill("solid", fgColor="FEF3C7")
    high_fill = PatternFill("solid", fgColor="FEE2E2")
    med_fill = PatternFill("solid", fgColor="FEF3C7")
    low_fill = PatternFill("solid", fgColor="E0F2FE")
    pass_fill = PatternFill("solid", fgColor="DCFCE7")

    def add_df_sheet(title: str, df: pd.DataFrame, highlight_col: str | None = None) -> None:
        ws = wb.create_sheet(title=title[:31])
        ws.freeze_panes = "A2"
        # Header
        for ci, col in enumerate(df.columns, 1):
            cell = ws.cell(row=1, column=ci, value=str(col))
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 24

        # Rows
        for ri, row in enumerate(df.itertuples(index=False), 2):
            row_fill = None
            if highlight_col and highlight_col in df.columns:
                hv = str(row[df.columns.get_loc(highlight_col)])
                if hv == "HIGH":
                    row_fill = high_fill
                elif hv == "MEDIUM":
                    row_fill = med_fill
                elif hv == "LOW":
                    row_fill = low_fill
                elif hv == "False":
                    row_fill = diff_fill
                elif hv == "True":
                    row_fill = None
            for ci, val in enumerate(row, 1):
                if isinstance(val, (float, np.floating)) and (np.isnan(val) or np.isinf(val)):
                    val = None
                elif isinstance(val, (np.integer,)):
                    val = int(val)
                elif isinstance(val, (np.bool_,)):
                    val = bool(val)
                cell = ws.cell(row=ri, column=ci, value=val)
                if row_fill is not None:
                    cell.fill = row_fill

        ws.auto_filter.ref = f"A1:{get_column_letter(len(df.columns))}{len(df) + 1}"
        # Auto column width (capped)
        for ci, col in enumerate(df.columns, 1):
            max_len = max([len(str(col))] + [len(str(v)) for v in df.iloc[:200, ci - 1].tolist()])
            ws.column_dimensions[get_column_letter(ci)].width = min(max(max_len + 3, 11), 46)

    # Sheet 1: Executive Summary
    exec_rows = [
        ("Audit Target", "FAM Research 5.0 Fix1 — T01_RSI_30 (origin/main:New3)", "Independent Adversarial Forensic Audit"),
        ("Reference Baselines", "T00_Baseline (New1) & T02_RSI_50 (New2)", "$100,000 Research Capital, XAUUSD M1 Real Ticks"),
        ("Archive Integrity (CRC32)", "48 / 48 PASS (FAIL=0) | 109.90 MB -> 954.97 MB", "23 Non-PNG + 25 Valid 1600x3690 Stop PNGs"),
        ("227-Parameter Match vs T01_RSI_30.set", "227 / 227 EXACT MATCH (0 Diffs)", "Exact 3 diffs vs T00, exact 2 diffs vs T02"),
        ("RunID", "T01_RSI_30_XAUUSD_RSI_M5_M1RB_1388707200_7208", "Mode=RSI_M5, GannMode=M1_REBUILD, ReconcileOK=true"),
        ("EX5 Identity & Discrepancy", "FAM_Research_4۱_0.ex5 (Debug, 3,552,956 B)", "FLAG DISC-01: -218 B vs T00/T02 (3,553,174 B); 100% behaviorally identical on trades"),
        ("Exact Threshold Check", "-1.318500 executed (T01_RSI_30.set exact)", "FLAG DISC-02: -0.0000113 vs -1.3184887; 0 / 7,637 decision flips"),
        ("Zero Look-Ahead Proof", "PROVEN on ALL 7,372 evaluated rows (0 violations)", "1,327/1,327 M5 :04/:09 boundary exact; 7,372/7,372 GannSignal parity"),
        ("Full 12.6Y Completed Net PnL / PF", "+$1,446.87 (PF 1.1830) vs T02 +$837.96 / T00 -$10,669.22", "+$12,116.09 vs T00 | +$608.91 (+72.7%) vs T02"),
        ("MT5 Final Balance (Incl. EOT -$151.41)", "$101,295.46 (+$1,295.46, PF 1.1608)", "$0.00 Reconciliation Error vs Journal"),
        ("Full 12.6Y Stops & Stop Rate", "25 Stops (1.1623%) vs T02 45 (1.273%) / T00 125 (1.867%)", "-80.0% Stops vs T00 (RR=0.622, Fisher p=0.0271)"),
        ("Max Balance DD / R34B Equity DD", "$1,080.89 / $1,129.07 (-90.1% vs T00, -54.5% vs T02)", "$10k Survival: Min Equity $8,991.97 (0 stress events)"),
        ("Pre-2026.02.02 (12.1Y) / Ex-2026 (2014-25)", "Pre: +$483.96 (22 stops, PF 1.069) | Ex-2026: +$364.46", "FIRST real MT5 config positive WITHOUT 2026 (T02 was -$229.31)"),
        ("Post-2026.02.02 Holdout (6.5M)", "+$962.91 (+$811.50 incl. EOT) | ONLY 3 Stops (2.50%) | PF 2.066", "66.55% of total profit still comes from Post-2026 (ATR 4.48x scaling)"),
        ("Concurrency-Freed New Trades (vs T00)", "132 Trades (6.14% of T01) | 5 Stops (3.79% SR!) | -$942.57 Drag", "All 5 freed stops Pre-2026; explains 99% of gap vs static +$2,392.79"),
        ("25 Stops vs Similar TP Wins", "100% CounterEMA200 | Higher M15_ADX (p=0.0075) | DI_Against 6/6", "Lower H4 Room ATR (p=0.021) | 3.6x higher ATR vs Deep Step4-5 TP"),
        ("Adversarial Discrepancies Logged", "10 Items (2 HIGH, 4 MEDIUM, 4 LOW)", "See Sheet 11_Discrepancy_Register"),
    ]
    add_df_sheet("01_Executive_Summary", pd.DataFrame(exec_rows, columns=["Audit_Dimension", "T01_RSI_30_Verified_Result", "Adversarial_Note_&_Comparison"]))

    # Sheet 2..12 from verified results CSVs/JSONs
    add_df_sheet("02_Headline_T00_T02_T01", pd.read_csv(RES / "02_threeway_headline_metrics_t00_t02_t01.csv"))
    add_df_sheet("03_Inputs_227_Audit", pd.read_csv(RES / "02_inputs_comparison_227.csv"), highlight_col="Match_vs_T00")
    add_df_sheet("04_Annual_ThreeWay", pd.read_csv(RES / "03_annual_threeway_t00_t02_t01.csv"))
    add_df_sheet("05_Monthly_152M", pd.read_csv(RES / "03_monthly_152m_threeway_t00_t02_t01.csv"))

    # Sheet 6: Waterfalls
    s04 = json.loads((RES / "04_signal_matching_concurrency_and_25_stops_summary.json").read_text(encoding="utf-8"))
    wf_rows = []
    for lbl, key in [
        ("T00_to_T01_Full", "Waterfall_T00_to_T01_Full"),
        ("T00_to_T01_Pre0202", "Waterfall_T00_to_T01_Pre0202"),
        ("T00_to_T01_Post0202", "Waterfall_T00_to_T01_Post0202"),
        ("T02_to_T01_Full", "Waterfall_T02_to_T01_Full"),
        ("T02_to_T01_Pre0202", "Waterfall_T02_to_T01_Pre0202"),
        ("T02_to_T01_Post0202", "Waterfall_T02_to_T01_Post0202"),
    ]:
        w = s04[key]
        base_k = "T00_Completed" if "T00_" in lbl else "T02_Completed"
        wf_rows.append({
            "Comparison_Window": lbl,
            "Base_N": w[base_k]["N"], "Base_Stops": w[base_k]["Stop_N"], "Base_NetPnL": w[base_k]["NetPnL"],
            "RemovedFilter_N": w["Removed_By_Filter"]["N"], "RemovedFilter_StopsSaved": w["Removed_By_Filter"]["Stop_N"],
            "RemovedFilter_StopSavings_USD": -w["Removed_By_Filter"]["Stop_PnL"],
            "RemovedFilter_WinsSacrificed_USD": -w["Removed_By_Filter"]["TP_PnL"],
            "Pure_Filter_Lift_USD": w["Bridge_Check"]["Pure_Filter_Lift_USD"],
            "RemovedConcurShift_N": w["Removed_By_ConcurrencyShift"]["N"], "RemovedConcurShift_PnL": -w["Removed_By_ConcurrencyShift"]["NetPnL"],
            "NewFreed_N": w["New_Concurrency_Freed"]["N"], "NewFreed_TP_N": w["New_Concurrency_Freed"]["TP_N"],
            "NewFreed_TP_PnL": w["New_Concurrency_Freed"]["TP_PnL"], "NewFreed_Stops": w["New_Concurrency_Freed"]["Stop_N"],
            "NewFreed_Stop_PnL": w["New_Concurrency_Freed"]["Stop_PnL"], "NewFreed_StopRate_Pct": w["New_Concurrency_Freed"]["StopRate_Pct"],
            "NewFreed_Net_Drag_USD": w["New_Concurrency_Freed"]["NetPnL"],
            "PathDivergent_N": w["Both_Opened"]["PathDivergent_Count"], "PathDivergent_Delta": w["Both_Opened"]["PathDivergent_PnL_Delta"],
            "T01_N": w["T01_Completed"]["N"], "T01_Stops": w["T01_Completed"]["Stop_N"], "T01_Actual_NetPnL": w["T01_Completed"]["NetPnL"],
            "Reconcile_Diff_USD": w["Bridge_Check"]["Reconcile_Diff_USD"],
        })
    add_df_sheet("06_Causal_Waterfalls", pd.DataFrame(wf_rows))
    add_df_sheet("07_New_Concurrency_132", pd.read_csv(RES / "04_t01_new_concurrency_freed_trades.csv"))
    add_df_sheet("08_25_Stops_PNG_Audit", pd.read_csv(RES / "04_25_t01_stops_and_png_forensics.csv"))
    add_df_sheet("09_Stops_vs_Similar_TP", pd.read_csv(RES / "04_25_stops_vs_75_matched_similar_tp_wins.csv"))
    add_df_sheet("10_Feature_Discrimination", pd.read_csv(RES / "04_stops_vs_similar_wins_feature_discrimination.csv"))
    add_df_sheet("11_Discrepancy_Register", pd.read_csv(RES / "05_adversarial_discrepancy_and_unprovable_register.csv"), highlight_col="Severity")
    add_df_sheet("12_CRC32_Manifest_New3", pd.read_csv(RES / "01_t01_crc32_manifest.csv"))

    out_xlsx = PKG / "FAM_Phase_5_0_Fix1_T01_Audit_Workbook.xlsx"
    wb.save(out_xlsx)
    return out_xlsx


def export_t01_csvs_and_chunks() -> dict:
    if EXT.exists():
        shutil.rmtree(EXT)
    st_dir = EXT / "standalone"
    ch_dir = EXT / "chunks"
    st_dir.mkdir(parents=True, exist_ok=True)
    ch_dir.mkdir(parents=True, exist_ok=True)

    standalone_files = [
        "FAM_R33_XAUUSD_M0_1388707200_6996.csv",
        "FAM_R35C_XAUUSD_M0_1388707200_5648.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_SetupLifecycleEvents.csv",
        "FAM_R35D_XAUUSD_M0_1388707200_6311.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv",
        "Limits_FAM_R35C_XAUUSD_M0_1388707200_5648.csv",
        "PositionOpenIndicatorStats_XAUUSD.csv",
        "FAM_R36B_FIX2_XAUUSD_1388707200_6553.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_Manifest.json",
        "PositionOpenSummary_XAUUSD.txt",
        "MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv",
        "Step1_OutcomeComparison_Summary_XAUUSD.csv",
        "ProfileStats_XAUUSD_D_FULL.csv",
        "RX_XAUUSD_RX_1388707200_XAUUSD_DatasetQualityReport.html",
    ]
    st_meta = []
    for fn in standalone_files:
        shutil.copy2(T01_DIR / fn, st_dir / fn)
        st_meta.append({"file": (st_dir / fn).relative_to(PKG).as_posix(), "bytes": (st_dir / fn).stat().st_size, "coverage": "100% COMPLETE"})

    chunk_specs = [
        ("Phase5_SignalGate_T01_RSI_30_XAUUSD_RSI_M5_M1RB_1388707200_7208.csv", "Phase5_SignalGate_T01", "Phase5_SignalGate_T01"),
        ("StepPlacementResearch_XAUUSD.csv", "StepPlacementResearch_T01", "StepPlacementResearch_T01"),
        ("Step1_OutcomeComparison_XAUUSD.csv", "Step1_OutcomeComparison_T01", "Step1_OutcomeComparison_T01"),
        ("RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv", "RX_Features_T01", "RX_Features_T01"),
    ]
    comp_chunks = {}
    for src_fn, sub, pref in chunk_specs:
        comp_chunks[sub] = split_csv_to_chunks(T01_DIR / src_fn, ch_dir / sub, pref)

    slices = {}

    # 1) PositionOpenDataset all 4,251 rows core cols
    po = pd.read_csv(T01_DIR / "PositionOpenDataset_XAUUSD.csv", skiprows=1, low_memory=False)
    core_cols = [c for c in [
        "RecordID", "SetupID", "PositionID", "StepNo", "OpenTime", "Signal", "SignalSource",
        "FillPrice", "PlannedEntryLevel", "DollarStopUSD", "TP1", "TP2", "TP3", "TP4", "TP5",
        "EMA200_At_Open", "SessionName", "SetupFinalEvent", "SetupFinalStop", "SetupFinalTarget",
        "SetupMaxStep", "SetupMaxDDMoney", "SetupMaxDDPct", "SpreadPoints",
    ] if c in po.columns]
    for c in po.columns[:28]:
        if c not in core_cols:
            core_cols.append(c)
    tmp_po = WORK / "po_t01_core.csv"
    po[core_cols].to_csv(tmp_po, index=False)
    slices["PositionOpenDataset_T01_All4251_CoreCols"] = split_csv_to_chunks(tmp_po, ch_dir / "PositionOpenDataset_CoreCols_T01", "PositionOpen_T01_CoreCols")
    tmp_po.unlink()

    # 2) GannSignal M15 all 7,637 rows
    gs = pd.read_csv(next(T01_DIR.glob("*_GannSignal.csv")), sep=";", low_memory=False)
    tmp_gs = WORK / "gs_t01_m15.csv"
    gs[gs["Timeframe"] == "M15"].to_csv(tmp_gs, index=False)
    slices["GannSignal_T01_All7637_M15"] = split_csv_to_chunks(tmp_gs, ch_dir / "GannSignal_M15_T01", "GannSignal_T01_M15")
    tmp_gs.unlink()

    # 3) FAM_R34B all 15,274 M1 + M5 SIGNAL_OBS rows
    tmp_r34 = WORK / "r34_t01_m1m5.csv"
    with (next(T01_DIR.glob("FAM_R34B_*.csv"))).open("r", encoding="utf-8-sig", errors="replace") as f, \
         tmp_r34.open("w", encoding="utf-8") as fo:
        hdr = f.readline()
        fo.write(hdr)
        ci = {c: i for i, c in enumerate(hdr.strip().split(","))}
        ev_i, tf_i = ci["Event"], ci["TF"]
        for ln in f:
            ps = ln.split(",")
            if ps[ev_i] == "SIGNAL_OBS" and ps[tf_i] in ("PERIOD_CURRENT", "PERIOD_M5"):
                fo.write(ln)
    slices["FAM_R34B_T01_All15274_M1_M5_SIGNAL_OBS"] = split_csv_to_chunks(tmp_r34, ch_dir / "FAM_R34B_M1M5_SignalObs_T01", "FAM_R34B_T01_M1M5_SIGOBS")
    tmp_r34.unlink()

    # 4) Journal 20261225.log UTF-8 audit extract
    j_dir = ch_dir / "Journal_20261225_T01_UTF8"
    j_dir.mkdir(parents=True, exist_ok=True)
    j_out = j_dir / "20261225_T01_Init_227Inputs_25Stops_Summary_PerfAudit.txt"
    markers = (
        "PHASE5_GATE_INIT", "PHASE5_GATE_END", "PROFILE_STATS|", "R33_END|", "R34_END|", "RX|EXPORT_DONE|",
        "EOT_CENSOR|", "ACCOUNT_STOP", "DOLLAR_STOP", "STOP_SCREENSHOT",
        "final balance", "Test passed in", "PERF_AUDIT|", "failed market", "failed instant", "stop out", "OPEN_REFERENCE_TRADE_FAILED",
    )
    j_lines = []
    with (T01_DIR / "20261225.log").open("r", encoding="utf-16", errors="replace") as f:
        for i, ln in enumerate(f, 1):
            s = ln.rstrip("\r\n")
            if i <= 360 or i >= 1165410 or any(k in s for k in markers):
                j_lines.append(f"L{i}: {s}")
    j_out.write_text("\n".join(j_lines) + "\n", encoding="utf-8")
    slices["Journal_20261225_T01_UTF8"] = [{"file": j_out.relative_to(PKG).as_posix(), "bytes": j_out.stat().st_size, "data_rows": len(j_lines), "row_range": "Init/227 Inputs/25 Stops/ExecFailed/Summary/PerfAudit/EOT"}]

    # 5) Idempotent chunking of 04_signal_matched_master_7637.csv
    m_p = RES / "04_signal_matched_master_7637.csv"
    m_tmp = WORK / "04_signal_matched_master_7637.csv"
    if m_p.exists():
        shutil.copy2(m_p, m_tmp)
        m_p.unlink()
    if m_tmp.exists():
        slices["SignalMatched_Master_7637_ThreeWay_Chunks"] = split_csv_to_chunks(m_tmp, ch_dir / "SignalMatched_Master_7637", "SignalMatched_Master_7637")

    # Write CHATGPT_AUDIT_INDEX.md
    idx_lines = [
        "# فهرست فایل‌های CSV، اکسل و قطعات متنی ممیزی مستقل و خصمانه T01_RSI_30 (New3)",
        "",
        "تمام فایل‌های این بسته زیر `2.0 MB` با فرمت UTF-8 و تکرار سطر هدر در تمام قطعات برای بررسی مستقیم آماده هستند.",
        "",
        "## ۱. گزارش فارسی و فایل اکسل ۱۲ شیتی",
        "- `FAM_Phase_5_0_Fix1_T01_Audit_Report_FA.md` — گزارش جامع ممیزی مستقل و خصمانه",
        "- `FAM_Phase_5_0_Fix1_T01_Audit_Workbook.xlsx` — فایل Excel ۱۲ شیتی شامل خلاصه اجرایی، مقایسه ۲۲۷ پارامتر، سه‌گانه T00/T02/T01، سالانه، ۱۵۲ ماه، پل‌های علی، ۱۳۲ معامله جدید، ۲۵ استاپ، ۷۵ جفت برد مشابه، آزمون تفکیک ۲۸ ویژگی، رجیستر ۱۰ مغایرت و مانیفست CRC32",
        "",
        "## ۲. جداول تحلیلی ممیزی (`results/`)",
        "- `results/01_t01_crc32_manifest.csv` — مانیفست کامل CRC32 + SHA-256 هر ۴۸ فایل `New3`",
        "- `results/02_inputs_comparison_227.csv` — مقایسه تک‌تک ۲۲۷ پارامتر با `T01_RSI_30.set`، `T00` و `T02`",
        "- `results/02_threeway_headline_metrics_t00_t02_t01.csv` — مقایسه سه‌گانه در ۵ پنجره زمانی",
        "- `results/03_annual_threeway_t00_t02_t01.csv` و `results/03_monthly_152m_threeway_t00_t02_t01.csv` — مقایسه سه‌گانه سالانه و ۱۵۲ ماه",
        "- `results/04_t01_new_concurrency_freed_trades.csv` — جدول کامل هر ۱۳۲ معامله آزادشده از هم‌زمانی",
        "- `results/04_25_t01_stops_and_png_forensics.csv` — ممیزی هر ۲۵ استاپ و هر ۲۵ فایل PNG",
        "- `results/04_25_stops_vs_75_matched_similar_tp_wins.csv` و `results/04_stops_vs_similar_wins_feature_discrimination.csv` — مقایسه ۲۵ استاپ با معاملات موفق مشابه و بازیابی‌های عمیق پله ۴–۵",
        "- `results/05_adversarial_discrepancy_and_unprovable_register.csv` — رجیستر کامل ۱۰ مغایرت، خطای احتمالی و مورد غیرقابل اثبات",
        "",
        "## ۳. فایل‌های CSV مستقل ۱۰۰٪ کامل استخراج‌شده از `New3` (`extracted_csvs/standalone/`)",
        "| فایل | حجم (بایت) | پوشش |",
        "|---|---|---|",
    ]
    for m in st_meta:
        idx_lines.append(f"| `{m['file']}` | `{m['bytes']:,}` | {m['coverage']} |")

    idx_lines += [
        "",
        "## ۴. فایل‌های بزرگ ۱۰۰٪ کامل تقسیم‌شده به قطعات کوچک (`extracted_csvs/chunks/`)",
        "| دیتاست | قطعات | فایل‌ها و بازه سطر |",
        "|---|---|---|",
    ]
    for k, items in comp_chunks.items():
        tot_b = sum(x["bytes"] for x in items)
        tot_r = sum(x["data_rows"] for x in items)
        idx_lines.append(f"| **{k}** (`100% کامل`، `{tot_r:,}` سطر، `{tot_b/1e6:.2f} MB`) | `{len(items)}` | " + ", ".join(f"`{Path(x['file']).name}` ({x['row_range']})" for x in items) + " |")

    idx_lines += [
        "",
        "## ۵. برش‌های کامل ممیزی از فایل‌های فوق‌حجیم `New3` و جدول تطبیق ۷,۶۳۷ سیگنال",
        "| بخش | فایل | حجم (بایت) | سطرها / بازه |",
        "|---|---|---|---|",
    ]
    for k, items in slices.items():
        for x in items:
            idx_lines.append(f"| **{k}** | `{x['file']}` | `{x['bytes']:,}` | `{x['data_rows']:,}` ({x['row_range']}) |")

    (EXT / "CHATGPT_AUDIT_INDEX.md").write_text("\n".join(idx_lines) + "\n", encoding="utf-8")
    return {"standalone": st_meta, "complete_chunks": comp_chunks, "slices": slices}


def write_persian_report() -> None:
    md = """# گزارش ممیزی مستقل و خصمانه بک‌تست واقعی ۱۲.۶ ساله — `T01_RSI_30` (`New3`) در برابر `T00` (`New1`) و `T02` (`New2`)

- **آرشیو هدف (`T01`):** `https://github.com/mohsenmehri/FAM/tree/main/New3` (`Files.z01`, `Files.z02`, `Files.zip` — `48/48 CRC32 PASS` — دست‌نخورده)
- **مراجع مقایسه:** `T00_Baseline` (`origin/main:New1`, `155/155 CRC32 PASS`) و `T02_RSI_50` (`origin/main:New2`, `68/68 CRC32 PASS`) — همگی روی سرمایه پژوهشی `$100,000`
- **شاخه انتشار (بدون هیچ تغییری در کد معاملاتی، تنظیمات یا `main`):** `arena/a9d26105-fam`

---

## ۱. خلاصه اجرایی و حکم ممیزی خصمانه

| بند ممیزی | وضعیت | حکم مستند و شواهد عددی |
|---|---|---|
| **۱. استخراج ۳ پارت `New3` و CRC32** | **✅ PASS** | هر **`48/48`** فایل تست **CRC32 PASS (`FAIL=0`)** شدند (`109.90 MB` فشرده → `954.97 MB` استخراج‌شده؛ ۲۳ فایل غیرتصویری + ۲۵ تصویر PNG معتبر `1600×3690`؛ تک‌اجرای کاملاً تمیز بدون residual). |
| **۲. تطبیق کل ۲۲۷ پارامتر با `T01_RSI_30.set`** | **✅ PASS** | تطابق **`227/227` (`0` اختلاف)** با `FAM_Research_5_0_Fix1/sets/T01_RSI_30.set`. نسبت به `T00` دقیقاً ۳ پارامتر و نسبت به `T02` دقیقاً ۲ پارامتر تغییر کرده‌اند (`inp_p5_threshold=-1.3185`, `inp_p5_run_tag=T01_RSI_30`). |
| **۳. هویت EX5، نسخه EA، RunID و آستانه `-1.3184887`** | **⚠️ PASS مشروط (۲ پرچم خصمانه)** | ۱) **پرچم `DISC-01` (مهم):** باینری `Experts\FAM_Research_4۱_0.ex5` (نسخه Debug) در `New3` با حجم **`3,552,956` بایت** بارگذاری شده که **`-218` بایت کوچک‌تر** از `T00`/`T02` (`3,553,174` بایت) است و فایل `.ex5` در آرشیو نیست → **هویت باینری بیت‌به‌بیت غیرقابل اثبات است**، اما **یکسانی رفتاری ۱۰۰٪** روی `7,637` سیگنال خام، `45,822` سطر گن، `1,177,591` واگرایی و `2,020` معامله مشترک (`0` تغییر قیمت/TP/نتیجه/پله) اثبات شد.<br>۲) **پرچم `DISC-02`:** آستانه دقیق اجراشده **`-1.318500`** (دقیقاً مطابق `T01_RSI_30.set`) است و **نه `-1.3184887`** (تفاوت `-0.0000113`)؛ اما در کل ۱۲.۶ سال (**`0` سیگنال از `7,372` ارزیابی‌شده و `0` از کل `7,637` سیگنال**) در بازه `(-1.318500, -1.3184887]` قرار ندارند → **صفر تغییر تصمیم (`100%` هم‌ارز با `-1.3184887`)**. |
| **۴. عملکرد سه‌گانه (`T00` → `T02` → `T01`)** | **✅ بهترین عملکرد واقعی MT5** | استاپ‌ها: `125 → 45 →` **`25` (`-80.0%` vs `T00`, `-44.4%` vs `T02`)** \| نرخ استاپ: `1.867% → 1.273% →` **`1.162%`** (`RR=0.622`, `p=0.0271`) \| سود تکمیل‌شده: `-$10,669 → +$838 →` **`+$1,446.87` (`PF 1.183`)** \| سود MT5 (با EOT `-$151.41`): **`+$1,295.46` (`Bal $101,295.46`, خطای `$0.00`)** \| Max Bal DD: `$10,958 → $2,375 →` **`$1,080.89` (`-90.1%` vs `T00`, `-54.5%` vs `T02`)**. |
| **۵. معاملات آزادشده هم‌زمانی و ریسک‌های ساختاری** | **⚠️ نقاط ضعف واقعی و شفاف** | ۱) **`132` معامله جدید آزادشده هم‌زمانی (`6.14%` معاملات `T01`)** دارای نرخ استاپ بسیار بالای **`3.788%`** (`5` استاپ) و **کشش منفی `-$942.57`** (تمام ۵ استاپ پیش از `2026.02.02`!) بودند که **۹۹٪ فاصله** با پیش‌بینی ایستای `+$2,392.79` را توضیح می‌دهد.<br>۲) **فشار سال `2025`:** `7` استاپ از کل `25` استاپ (`28%`) در `2025` رخ داد (`3.61%`, `-$550.25`).<br>۳) **تمرکز سود 2026:** همچنان **`66.55%`** سود (`+$962.91` از `+$1,446.87`) از پس از `2026.02.02` می‌آید؛ اما برخلاف `T02` (`-$229` بدون 2026)، **`T01` اولین پیکربندی واقعی MT5 است که هم بدون کل 2026 (`+$364.46`, `PF 1.054`) و هم با حذف ۲۰ برد برتر کل ۱۲.۶ سال (`+$237.14`) مثبت می‌ماند!** |

---

## ۲. بررسی استخراج ۳ پارت `New3` و صحت CRC32 (بند ۱)

مانیفست کامل هر ۴۸ فایل در `results/01_t01_crc32_manifest.csv` ثبت شده است:
- **پارت‌های آرشیو `New3` (دست‌نخورده روی `origin/main`):**
  - `Files.z01`: `52,428,800` بایت | SHA-256: `0b712a10...` (ثبت کامل در `01_archive_inventory_summary.json`)
  - `Files.z02`: `52,428,800` بایت
  - `Files.zip`: `5,044,178` بایت | **مجموع فشرده:** `109,901,778` بایت (`109.90 MB`) → **استخراج‌شده:** `954,968,708` بایت (`954.97 MB`)
- **نتیجه CRC32:** **`48 / 48` PASS (`0` FAIL)**. شامل ۱ ژورنال UTF-16 (`20261225.log`, `1,165,473` خط)، ۱۹ فایل CSV، ۱ JSON، ۱ TXT، ۱ HTML کیفیت دیتاست و **۲۵ تصویر PNG استاپ**.
- **غیاب فایل‌های استاندارد MT5 (ثبت‌شده در `DISC-04`):** گزارش HTML/XML استراتژی تستر MT5، فایل `.set` و باینری `.ex5` در `New3` وجود ندارند.

---

## ۳. تطبیق ۲۲۷ پارامتر و ممیزی خصمانه هویت EX5، RunID و آستانه (بندهای ۲ و ۳)

جدول کامل مقایسه ۲۲۷ پارامتر در `results/02_inputs_comparison_227.csv`:
- **تطابق با `T01_RSI_30.set`:** **`227 / 227` (`0` اختلاف)**؛ بایت‌های پارامتر ورودی در هر سه تست دقیقاً **`137,924` بایت** است.
- **تفاوت‌های دقیق ورودی نسبت به `T00` (دقیقاً ۳ مورد) و `T02` (دقیقاً ۲ مورد):**
  - `inp_p5_filter_mode`: `T00=0` → `T02=1` → **`T01=1` (`RSI_M5`)**
  - `inp_p5_threshold`: `T00=-0.2217` → `T02=-0.7597` → **`T01=-1.3185`**
  - `inp_p5_run_tag`: `T00=T00_Baseline` → `T02=T02_RSI_50` → **`T01=T01_RSI_30`**
- **اثبات RunID و نسخه منطقی EA:**
  - `RunID`: **`T01_RSI_30_XAUUSD_RSI_M5_M1RB_1388707200_7208`** (مشترک در `PHASE5_GATE_INIT`، `PHASE5_GATE_END` و نام فایل `Phase5_SignalGate_T01_RSI_30_XAUUSD_RSI_M5_M1RB_1388707200_7208.csv`).
  - سرور و تیک: `LiteFinance-MT5-Demo` | `XAUUSD, M1` | `real ticks` | **`556,507,598` تیک** و **`4,131,559` بار M1** (کاملاً برابر با `T00` و `T02`) | اهرم `1:100` | موجودی `$100,000.00`.
- **یافته‌های خصمانه بند ۳ (کاملاً شفاف):**
  1. **اختلاف `-218` بایتی EX5 (`DISC-01`):** فایل بارگذاری‌شده در `20261225.log` برابر `Experts\FAM_Research_4۱_0.ex5` (نسخه Debug، نام‌گذاری میراثی با رقم فارسی `۱`) با حجم **`3,552,956` بایت** است، در حالی که `T00` و `T02` در `20261224.log` هر دو **`3,553,174` بایت** بودند. چون فایل `.ex5` ضمیمه نیست، علت دقیق این `-218` بایت (احتمالاً کامپایل مجدد Debug در `2026.12.25`) در سطح باینری **غیرقابل اثبات** است؛ اما آزمون هم‌ارزی رفتاری روی کل دیتاست ثابت کرد **`0` اختلاف** در `7,637` سیگنال خام و پیوت‌ها، **`0` اختلاف** در `45,822` سطر `GannSignal` و `1,177,591` سطر `DivergenceCandidates`، و **`0` اختلاف** در `FillPrice`/`TP`/`P1..P3`/`Outcome`/`MaxStep` روی کل `2,020` معامله مشترک (`BOTH_OPENED`) وجود دارد.
  2. **آستانه `-1.318500` در برابر `-1.3184887` (`DISC-02`):** ژورنال (`L303`, `L348`) و هر `7,372/7,372` سطر ارزیابی‌شده در `Phase5_SignalGate_T01` آستانه دقیق **`-1.318500`** (دقیقاً مطابق فایل فریز‌شده `T01_RSI_30.set`) را نشان می‌دهند و نه `-1.3184887`. با بررسی هر `7,372` سیگنال ارزیابی‌شده (و کل `7,637` سیگنال با ترکیب `T00`/`T02`/`T01`)، **دقیقاً `0` سیگنال** در بازه `(-1.318500, -1.3184887]` قرار دارد (نزدیک‌ترین‌ها: `SignalID=3341` با `-1.318586 -> ALLOW` و `SignalID=6871` با `-1.318447 -> REJECT`)؛ بنابراین تصمیم گیت ۱۰۰٪ با `-1.3184887` یکسان است.
  3. **اثبات صفر خطا و Zero Look-Ahead در `Phase5_SignalGate_T01` (`results/05_signalgate_and_adversarial_audit.json`):** خطای `RiskScore` در برابر `RSI_M5_Slope5` = **`0.0`**، خطای تصمیم از `7,372` سطر = **`0`**، تطابق ویژگی‌ها با `T00` (`6,694` سطر) و `T02` (`7,177` سطر) = **`0.0`**، تطابق `Gann_M15` با `GannSignal.csv` = **`7,372/7,372` (`0` خطا)**، و **`0` نقض علیت** در تمام ۱۲ آزمون (`1,327/1,327` مرز دقیق M5 `:04/:09`).

---

## ۴. مقایسه جامع سه‌گانه (`T00` در برابر `T02` و `T01`) و تفکیک `2026.02.02` (بندهای ۴، ۶ و ۹)

| شاخص | کل ۱۲.۶ سال (`T00` / `T02` / **`T01`**) | پیش از `2026.02.02` (`T00` / `T02` / **`T01`**) | پس از `2026.02.02` (`T00` / `T02` / **`T01`**) |
|---|---|---|---|
| **ستاپ بازشده (تکمیل‌شده)** | 6,695 (6,694) / 3,536 (3,535) / **2,152 (2,151)** *(32.1%)* | 6,342 / 3,350 / **2,031** *(32.0%)* | 353 (352) / 186 (185) / **121 (120)** *(34.1%)* |
| **استاپ (`-$300`)** | 125 / 45 / **25** *(-80.0% vs T00, -44.4% vs T02)* | 105 / 38 / **22** *(-79.0%)* | 20 / 7 / **3** *(-85.0%)* |
| **نرخ استاپ (`%` و 95% CI)** | 1.867% / 1.273% / **1.162%** *(0.79–1.71%)* | 1.656% / 1.134% / **1.083%** *(0.72–1.63%)* | 5.682% / 3.784% / **2.500%** *(0.85–7.09%)* |
| **`RR` و `Fisher p` در برابر `T00`** | — / `0.682 (p=0.028)` / **`0.622 (p=0.0271)`** | — / `0.685 (p=0.051)` / **`0.654 (p=0.0756)`** | — / `0.666 (p=0.410)` / **`0.440 (p=0.2207)`** |
| **پله ۱ / ۲ / ۳ / ۴ / ۵ (`T01`)** | **2,152 / 1,244 (57.8%) / 574 (26.7%) / 210 (9.76%) / 69 (3.21%)** | **2,031 / 1,179 / 541 / 201 / 68** | **121 / 65 / 33 / 9 / 1** |
| **نرخ `Deep4+` (`T00`/`T02`/`T01`)** | 11.29% / 10.15% / **9.76%** | 11.43% / 10.33% / **9.90%** | 8.78% / 6.99% / **7.44%** |
| **سود خالص تکمیل‌شده (`Completed`)** | -$10,669.22 / +$837.96 / **+$1,446.87** | -$9,756.50 / +$38.64 / **+$483.96** *(09:31: +$457.42)* | -$912.72 / +$799.32 / **+$962.91** |
| **سود خالص MT5 (با EOT `-$151.41`)** | -$10,820.63 / +$686.55 / **+$1,295.46** *(Bal $101,295.46)* | -$9,756.50 / +$38.64 / **+$483.96** | -$1,064.13 / +$647.91 / **+$811.50** |
| **Profit Factor (`Completed` / با EOT)** | 0.728 / 1.059 / **1.183 (1.161)** | 0.705 / 1.003 / **1.069** *(09:31: 1.065)* | 0.853 / 1.379 / **2.066 (1.849)** |
| **میانگین برد (`AvgWin`) / سربه‌سر** | $4.19 / $4.16 / **$4.24** *(BE 1.38%)* | $3.56 / $3.51 / **$3.56** *(BE 1.16%)* | $15.92 / $16.33 / **$15.95** *(BE 5.03%)* |
| **Max Balance DD (`$` / `%`)** | $10,958 / $2,375 / **$1,080.89 (1.08%)** | $10,103 / $2,375 / **$1,080.89 (1.08%)** | $1,847 / $1,034 / **$636.57 (0.63%)** |
| **Max Equity DD (`R34B`, `$` / `%`)** | $10,968 / $2,441 / **$1,129.07 (1.13%)** | $10,305 / $2,441 / **$1,129.07 (1.13%)** | $1,857 / $1,072 / **$659.93 (0.65%)** |
| **Margin Stress (`$100k` Min ML / Peak Margin)** | 64,103% / 70,912% / **100,147%** (`Peak $992`) | 64,294% / 77,275% / **100,147%** | 64,103% / 70,912% / **151,148%** |
| **آزمون بقا روی `$10,000` (Min Eq / Stress<=500%)** | **-$763 (توقف حساب)** / $7,670 (0) / **$8,991.97 (Min ML 9,593%, 0 استرس)** | -$100 / $7,670 / **$8,991.97** | -$763 / $9,870 / **$10,482.33** |

- **نکات کلیدی تفکیک زمانی و سالانه (`results/03_annual_threeway_t00_t02_t01.csv`):**
  - **بدون کل سال `2026` (`2014–2025`):** `T00 = -$8,429.62` | `T02 = -$229.31` | **`T01 = +$364.46` (`21` استاپ، `1.043%`, `PF = 1.054`)** — نخستین تست واقعی MT5 مثبت بدون تکیه بر 2026!
  - **سال‌های بدون استاپ در `T01`:** **`2015`** (`+$261.28`), **`2019`** (`+$326.99`) و **`2022`** (`+$647.47`, `PF 85.4`) و ۵ ماه از ۸ ماه `2026` (`02, 05, 06, 07, 08`).
  - **آسیب‌پذیری واقعی `2025`:** سال `2025` با **`7` استاپ (`3.608%`, `-$550.25`)** بدترین سال اخیر `T01` بود (`28%` کل استاپ‌های ۱۲.۶ سال؛ `6` استاپ مشترک با `T00` و `1` استاپ آزادشده هم‌زمانی در سقوط `2025.10.21`).
  - **آزمون مقاومت به معاملات پرت:** حتی با حذف **۲۰ برد برتر کل ۱۲.۶ سال**، `T01` همچنان مثبت (**`+$237.14`**) می‌ماند (در حالی که `T02` به `-$504.06` سقوط می‌کرد). با این حال همچنان **`66.55%`** سود کل (`+$962.91` از `+$1,446.87`) در `5.58%` معاملات Post-`2026.02.02` به‌واسطه همبستگی `r = 0.9953` میان `AvgATR_M1` و `AvgWin` (`4.48x` رشد برد در برابر استاپ ثابت `-$300`) ایجاد شده و در `AvgWin` دوره قبل (`$3.56`)، دوره Post به `-$486.83` زیان می‌رسید.

---

## ۵. حسابداری کامل سیگنال‌ها، خطاهای اجرا و سهم معاملات آزادشده از هم‌زمانی (بندهای ۵ و ۸)

### الف) حسابداری کامل `7,637` سیگنال خام در `T01` (`ReconcileOK=true`, `WriteErrors=0`):
- **سیگنال خام (`RawSignals`):** `7,637` (یکسانی ۱۰۰٪ در `SignalTime`، `Direction` و `PivotKeys` با `T00` و `T02`)
- **مسدودشده هم‌زمانی (`ConcurrencyBlocked`):** `265` (در `T00`: `939`؛ در `T02`: `458`)
- **ارزیابی‌شده (`Evaluated`):** `7,372` (`100% VALID`) = **ردشده توسط فیلتر (`FilterRejected`):** `5,219` + **مجاز (`GateAllowed`):** `2,153`
- **ستاپ‌های بازشده (`OpenedSetups`):** `2,152` (`2,151` تکمیل‌شده + `1` EOT `SetupID=2152` با `-$151.41`) + **خطای اجرا (`ExecutionFailed`):** **`1`** (`SignalID=6817`, `2025.07.15 23:58 SELL`, رول‌اوور `23:59` یکسان با `T00`/`T02`).

### ب) پل علی سنت‌به‌سنت (`$0.00` خطای آشتی!) و اثر دقیق معاملات آزادشده هم‌زمانی:

| رسته علی سیگنال‌ها | `T00 → T01` (کل ۱۲.۶ سال) | `T00 → T01` (پیش از `2026.02.02`) | `T00 → T01` (پس از `2026.02.02`) | `T02 → T01` (کل ۱۲.۶ سال) |
|---|---|---|---|---|
| **نقطه شروع (مرجع تکمیل‌شده)** | `6,694` \| `125` استاپ \| **`-$10,669.22`** | `6,342` \| `105` \| `-$9,756.50` | `352` \| `20` \| `-$912.72` | `3,535` \| `45` \| **`+$837.96`** |
| **استاپ‌های حذف‌شده توسط فیلتر** | **`-105` استاپ (`84.0%`!) → `+$32,142.11`** | `-88` → `+$26,906.03` | `-17` → `+$5,236.08` | **`-21` استاپ → `+$6,405.53`** |
| **بردهای سالم حذف‌شده توسط فیلتر** | `-4,566` برد → **`-$19,070.66`** | `-4,347` → `-$15,622.32` | `-219` → `-$3,448.34` | `-1,396` → **`-$5,692.81`** |
| **ارزش خالص فیلتر بدون هم‌زمانی** | **`+$13,071.45`** | `+$11,283.71` | `+$1,787.74` | **`+$712.72`** |
| **معاملات جابه‌جاشده با هم‌زمانی + PathDiff** | `-4` برد (`-$12.93`) + `+$0.14` | `-$12.93` + `+$0.14` | `$0.00` | `-1` برد (`-$3.56`) + `+$0.07` |
| **معاملات جدید آزادشده هم‌زمانی — تعداد و سهم** | **`132` معامله (`6.14%` کل `T01`)** | **`129` معامله (`6.35%`)** | **`3` معامله (`2.50%`)** | **`34` معامله جدید نسبت به `T02`** |
| ↳ بردهای جدید آزادشده | `127` TP → **`+$588.02`** | `124` TP → `+$500.13` | `3` TP → `+$87.89` | `33` TP → `+$200.69` |
| ↳ استاپ‌های جدید آزادشده (و نرخ استاپ رسته!) | **`+5` استاپ (`3.788%` SR!) → `-$1,530.59`** | **`+5` (`3.876%`!) → `-$1,530.59`** | **`0` استاپ (`0.00%`)** | **`+1` استاپ (`2.94%`) → `-$301.01`** |
| ↳ **اثر خالص معاملات آزادشده روی سود** | **`-$942.57` کشش منفی!** | **`-$1,030.46` کشش منفی!** | **`+$87.89` مثبت** | **`-$100.32` کشش منفی** |
| **نقطه پایان: `T01` واقعی MT5 (خطای آشتی)** | **`2,151` \| `25` استاپ \| `+$1,446.87` (`$0.00`)** | **`2,031` \| `22` \| `+$483.96` (`$0.00`)** | **`120` \| `3` \| `+$962.91` (`$0.00`)** | **`2,151` \| `25` \| `+$1,446.87` (`$0.00`)** |

> **جمع‌بندی بند ۸:** اگر اثر دینامیک آزادسازی ظرفیت هم‌زمانی وجود نداشت (`2,019` معامله مشترک `BOTH_OPENED`)، `T01` نرخ استاپ **`0.9906%`** (`20` استاپ) و سود **`+$2,389.44`** ثبت می‌کرد (تقریباً دقیقاً برابر با پیش‌بینی ایستای `+$2,392.79`). معاملات آزادشده (`132` مورد) **نرخ استاپ `3.8` برابری (`3.79%` در برابر `0.99%`)** داشتند و `-$942.57` از سود را کم کردند؛ اما حاشیه سود `T01` به‌قدری قوی بود که حتی پس از این کشش منفی نیز در هر سه پنجره Full، Pre و Ex-2026 سودده ماند.

---

## ۶. مقایسه تمام ۲۵ استاپ `T01` و تصاویر آن‌ها با معاملات موفق مشابه (بند ۷)

جدول کامل ۲۵ استاپ در `results/04_25_t01_stops_and_png_forensics.csv`، جفت‌سازی ۷۵ برد مشابه در `results/04_25_stops_vs_75_matched_similar_tp_wins.csv` و آزمون ۲۸ ویژگی در `results/04_stops_vs_similar_wins_feature_discrimination.csv`:

1. **ممیزی ۲۵ تصویر PNG و منشأ استاپ‌ها:** هر **`25/25`** PNG سالم (`1600×3690`) هستند. شامل **`20`** استاپ مشترک با `T00` (میانه اختلاف پیکسلی `0.00845/255`؛ چارت کاملاً یکسان)، **`4`** استاپ آزادشده مشترک با `T02` (`S59`, `S678`, `S1761`, `S1972`) و تنها **`1`** استاپ کاملاً جدید منحصربه‌فرد در `T01` (**`#13 / SetupID 1649`**, `2024.04.11 18:26 SELL`, `-$301.01`, پله ۵).
   *(محدودیت ثبت‌شده در `DISC-08`: اکسپرت تنها برای استاپ‌ها PNG تولید می‌کند و برای معاملات TP تصویری ذخیره نمی‌شود؛ لذا مقایسه استاپ‌ها با بردهای مشابه از طریق کل `463` ویژگی عددی/ساختاری معادل پنل‌های PNG انجام شد و ۳ تصویر کلیدی `#1649`, `#1972`, `#2059` نیز مستقیماً به‌صورت بصری بررسی شدند.)*
2. **چه عواملی ۲۵ استاپ `T01` را از ۷۵ معامله موفق هم‌جهت و هم‌شرایط (`Matched TP` با `RSI_Slope5`، `ATR_M1` و `GannAligned` مشابه) و ۱۸۹ بازیابی عمیق پله ۴–۵ (`Deep Step4-5 TP`) متمایز می‌کند؟**

| شاخص ساختاری (قابل رؤیت در پنل‌های PNG) | میانگین / میانه ۲۵ استاپ `T01` | ۷۵ برد مشابه هم‌شرایط (`Matched TP`) | ۱۸۹ بازیابی عمیق پله ۴–۵ (`Deep TP`) | کل ۲,۱۲۶ برد `T01` | آزمون Mann-Whitney (`p`) |
|---|---|---|---|---|---|
| **`M15_ADX`** *(قدرت روند M15)* | **33.59 / 32.95** | 27.50 / 25.46 | 28.55 / 26.60 | 29.33 / 26.98 | **`p = 0.0075`** *(vs Matched)* |
| **`RoomAgainstATR_H4`** *(فضای مانور H4)* | **2.58 / 2.18 ATR** | 4.32 / 3.81 ATR | 4.34 / 3.36 ATR | 4.40 / 3.52 ATR | **`p = 0.0205`** *(vs Matched)* |
| **`DI_AgainstCount`** *(تعداد تایم‌فریم DI مخالف از ۶)* | **5.08 / 6.0 از 6** | 4.44 / 5.0 از 6 | 4.46 / 5.0 از 6 | 4.37 / 5.0 از 6 | **`p = 0.0460`** *(vs Matched)* |
| **`CounterEMA200`** *(خلاف EMA200 M1)* | **100.0% (`25/25`)** | 85.3% | 92.1% | 90.7% *(0 استاپ در 198 معامله هم‌جهت!)* | **`p = 0.0442`** *(vs Matched)* |
| **`ATR_M1`** *(نوسان مطلق M1)* | **2.26 / $0.89** | 1.98 / $0.78 *(تطبیق‌شده)* | **0.62 / $0.43** *(3.6x کمتر!)* | 0.85 / $0.51 | **`p = 0.00036`** *(vs Deep TP!)* |
| **`GannAligned = 0`** *(خلاف گن M15)* | **60.0% (`15/25`)** *(Post: 2/3)* | — *(تطبیق‌شده)* | 47.6% | 49.4% | — |

- **تأیید بصری مستقیم از تصاویر PNG (`#1649`, `#1972`, `#2059`):** در هر سه تصویر مشاهده‌شده، جدول EMA **`22` تا `24` میانگین متحرک از `24` را خلاف معامله** نشان می‌دهد و پنل شتاب روند **`M15 ADX = 44.5` تا `58.2` با `DI` کامل مخالف** دارد. به بیان دقیق، معاملات موفق مشابه (به‌ویژه ۱۸۹ بازیابی عمیق پله ۴–۵) در محیط‌هایی با **`M15 ADX` پایین‌تر (`~26`), فضای تنفس H4 بیشتر (`~3.8 ATR`) و `ATR_M1` پایین‌تر (`$0.43`)** رخ داده‌اند که اجازه بازگشت به TP پیش از برخورد به سقف ثابت `-$300` را داده است.

---

## ۷. رجیستر کامل مغایرت‌ها، خطاهای احتمالی و موارد غیرقابل اثبات (بند ۱۰)

جزئیات کامل در `results/05_adversarial_discrepancy_and_unprovable_register.csv` و شیت `11_Discrepancy_Register` اکسل:

| شناسه | شدت | دسته | خلاصه مغایرت / مورد غیرقابل اثبات | حکم ممیزی |
|---|---|---|---|---|
| **`DISC-01`** | **HIGH** | باینری / غیرقابل اثبات | حجم EX5 بارگذاری‌شده `3,552,956` B است (`-218` بایت کمتر از `3,553,174` B در `T00`/`T02`) و فایل `.ex5` در `New3` نیست. | **هویت باینری غیرقابل اثبات**؛ یکسانی رفتاری ۱۰۰٪ معاملاتی و سیگنالی اثبات شد. |
| **`DISC-02`** | **MEDIUM** | مغایرت عددی آستانه | آستانه واقعی اجراشده **`-1.318500`** (`T01_RSI_30.set`) است و نه `-1.3184887` (`Δ = -0.0000113`). | **صفر تغییر تصمیم** (`0/7,637` سیگنال در بازه اختلاف). |
| **`DISC-03`** | **MEDIUM** | نام‌گذاری / Debug | باینری همچنان Debug با نام `FAM_Research_4۱_0.ex5` (رقم فارسی `۱`) است. | ریسک عملیاتی/سرعتی؛ بدون اثر بر منطق اجرا. |
| **`DISC-04`** | **MEDIUM** | فایل‌های غایب / غیرقابل اثبات | نبود گزارش HTML/XML تستر MT5، `.set` و `.ex5` در `New3`. | Max Equity DD تیک‌به‌تیک بومی MT5 غیرقابل اثبات؛ کران پایین R34B (`$1,129.07`) ممیزی شد. |
| **`DISC-05`** | **LOW** | خطای اجرای سفارش | `1` سیگنال مجاز (`SignalID=6817`, `2025.07.15 23:58`) در `23:59` رد سفارش شد (`OPEN_REFERENCE_TRADE_FAILED`). | عادی (رول‌اوور بروکر، یکسان در `T00`/`T02`) و آشتی‌شده (`ReconcileOK=true`). |
| **`DISC-06`** | **LOW** | سانسور پایان تست | `PROFILE_STATS` (`+$1,446.87`) ستاپ باز EOT (`Setup 2152`, `-$151.41`) را لحاظ نمی‌کند (`final balance $101,295.46`). | مطابق طراحی؛ هر دو عدد باید همزمان گزارش شوند. |
| **`DISC-07`** | **LOW** | وضعیت‌مندی RX | ستون‌های `BOS` و `QCAllTFValid` در `SetupID <= 2` در اکسپورتر مشاهده‌ای `RX` به تعداد ستاپ‌های بازشده وابسته‌اند. | بی‌اثر بر گیت و اجرا (اکسپورتر صرفاً مشاهده‌ای). |
| **`DISC-08`** | **LOW** | محدودیت تصویر PNG | عدم ذخیره PNG برای معاملات موفق `TP` (صرفاً ۲۵ PNG برای استاپ‌ها). | مقایسه بصری مستقیم با TP غیرقابل اثبات؛ با مقایسه ۴۶۳ ویژگی عددی جبران شد. |
| **`DISC-09`** | **HIGH** | ریسک اقتصادی/ساختاری | کشش هم‌زمانی `-$942.57` (`3.79%` SR روی `132` معامله)، استرس `2025` (`7` استاپ، `-$550`) و `66.55%` تمرکز سود در Post-2026. | ریسک ساختاری واقعی که باید در تحلیل علمی لحاظ شود (اگرچه بسیار سالم‌تر از `T02`). |
| **`DISC-10`** | **MEDIUM** | توان آماری | تفاوت نرخ استاپ `T01` (`1.162%`) در برابر `T02` (`1.273%`) به‌تنهایی معنادار آماری نیست (`Fisher p = 0.804`). | برتری عملی `T01` بر `T02` در نصف‌شدن DD، `PF` بالاتر و سود مثبت Ex-2026 است و نباید به معنای جدایی آماری قطعی نرخ استاپ تفسیر شود. |

---

## ۸. دسترسی مستقیم به تمام خروجی‌ها (Excel، CSV، نمودارها، اسکریپت‌ها و SHA-256)

- **اکسل ۱۲ شیتی:** `FAM_Phase_5_0_Fix1_T01_Audit_Workbook.xlsx`
- **راهنمای CSVهای مستقیم زیر `2 MB`:** `extracted_csvs/CHATGPT_AUDIT_INDEX.md`
- **نمودارها (`charts/`):** `fig01` تا `fig04`
- **اسکریپت‌های بازتولیدپذیر (`scripts/`):** `01` تا `06`
- **مانیفست رمزنگاری SHA-256:** `FAM_Phase_5_0_Fix1_T01_SHA256_Manifest.csv`
"""
    (PKG / "FAM_Phase_5_0_Fix1_T01_Audit_Report_FA.md").write_text(md, encoding="utf-8")


def write_and_verify_manifest() -> int:
    mf = PKG / "FAM_Phase_5_0_Fix1_T01_SHA256_Manifest.csv"
    files = sorted(
        p for p in PKG.rglob("*")
        if p.is_file() and p != mf and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    rows = [(p.relative_to(ROOT).as_posix(), p.stat().st_size, sha256_file(p)) for p in files]
    with mf.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["relative_path", "bytes", "sha256"])
        w.writerows(rows)
    for rel, sz, h in rows:
        p = ROOT / rel
        assert p.stat().st_size == sz and sha256_file(p) == h
    return len(rows)


def main() -> None:
    print("[06] Generating 4 publication charts...")
    build_charts()
    print("[06] Building 12-sheet Excel workbook...")
    xlsx = build_excel_workbook()
    print(f"  -> {xlsx.name}: {xlsx.stat().st_size:,} bytes")
    print("[06] Exporting T01 standalone CSVs & <= 1.75 MB text chunks...")
    export_t01_csvs_and_chunks()
    print("[06] Writing adversarial Persian report...")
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
