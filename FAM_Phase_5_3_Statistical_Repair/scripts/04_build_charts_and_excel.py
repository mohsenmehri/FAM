#!/usr/bin/env python3
"""
FAM Phase 5.3 — Script 04 (Charts & Styled Executive Excel Workbook)
---------------------------------------------------------------------------
Generates:
  - 6 publication-grade 220-DPI figures in FAM_Phase_5_3_Statistical_Repair/charts/
  - FAM_Phase_5_3_Comparison.xlsx (9 cleanly formatted, autofitted, color-coded sheets)
"""

from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

plt.rcParams["text.parse_math"] = False
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.8

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_3_Statistical_Repair"
RES_DIR = OUT_ROOT / "results"
CHART_DIR = OUT_ROOT / "charts"
CACHE_DIR = pathlib.Path("/tmp/fam_p53_cache")
CHART_DIR.mkdir(parents=True, exist_ok=True)

NAVY = "#0F172A"
BLUE = "#1D4ED8"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#475569"
LIGHT_BG = "#F8FAFC"


def make_fig01_p52_vs_p53():
    """Phase 5.2 (Uncentered) vs Phase 5.3 (Hall-Wilson Centered) Holm-12 p-value comparison."""
    df = pd.read_csv(RES_DIR / "01_mbb_p52_vs_p53_diff_audit.csv")
    d6 = df[(df["Block_L_Months"] == 6) & (df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY")].copy()
    d6["Label"] = d6["Metric"].str.replace("_Pct", "").str.replace("_USD", "") + "\n" + d6["Comparison"]
    d6 = d6.sort_values(["Metric", "Comparison"]).reset_index(drop=True)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.4), gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor("white")

    # Left: L=6m side-by-side Holm-12 p-values
    y = np.arange(len(d6))
    h = 0.36
    ax1.barh(y + h / 2, d6["P52_Adj_p"].clip(upper=0.55), height=h, color="#94A3B8", label="Phase 5.2 (Uncentered p, Holm-12)")
    colors_p53 = [RED if fl else (TEAL if p < 0.05 else "#64748B") for fl, p in zip(d6["Significance_Flipped_05"], d6["P53_Adj_p_Centered_Obs"])]
    ax1.barh(y - h / 2, d6["P53_Adj_p_Centered_Obs"].clip(upper=0.55), height=h, color=colors_p53, label="Phase 5.3 (Centered Null p, Holm-12)")
    ax1.axvline(0.05, color=RED, linestyle="--", linewidth=1.3, label="alpha = 0.05 threshold")
    ax1.set_yticks(y)
    ax1.set_yticklabels(d6["Label"], fontsize=8.2)
    ax1.set_xlim(0, 0.62)
    ax1.set_xlabel("Holm-12 Adjusted p-value (capped at 0.55 for visibility)", fontsize=9)
    ax1.set_title("Primary Block L = 6m: Phase 5.2 vs Phase 5.3 (Red = Sig Flip)", fontsize=10.5, fontweight="bold", color=NAVY)
    ax1.grid(axis="x", alpha=0.25)
    for i, row in d6.iterrows():
        p53 = row["P53_Adj_p_Centered_Obs"]
        tag = " [FLIP!]" if row["Significance_Flipped_05"] else (" [SIG]" if p53 < 0.05 else "")
        ax1.text(min(p53, 0.55) + 0.008, i - h / 2, f"{p53:.4f}{tag}", va="center", fontsize=7.6,
                 color=RED if row["Significance_Flipped_05"] else (TEAL if p53 < 0.05 else SLATE), fontweight="bold" if row["Significance_Flipped_05"] else "normal")
    ax1.legend(loc="lower right", fontsize=8, frameon=True)

    # Right: Block-length sensitivity heatmap (L=1,3,6,12) for Phase 5.3 Confirmatory Holm-12
    boot = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_Bootstrap_Results.csv")
    c = boot[boot["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"].copy()
    c["Test"] = c["Metric"].str.replace("_Pct", "").str.replace("_USD", "") + " | " + c["Comparison"]
    piv = c.pivot(index="Test", columns="Block_L_Months", values="p_Holm_Confirmatory_m12")
    order = sorted(piv.index)
    piv = piv.loc[order, [1, 3, 6, 12]]

    # Color map: green if <0.05, amber if 0.05..0.10, red/gray if >0.10
    mat = np.zeros((len(piv), 4, 3))
    for r_i, idx in enumerate(piv.index):
        for c_i, col in enumerate([1, 3, 6, 12]):
            v = piv.loc[idx, col]
            if v < 0.01:
                mat[r_i, c_i] = [0.05, 0.58, 0.53]
            elif v < 0.05:
                mat[r_i, c_i] = [0.30, 0.78, 0.65]
            elif v < 0.10:
                mat[r_i, c_i] = [0.99, 0.85, 0.45]
            else:
                mat[r_i, c_i] = [0.95, 0.82, 0.82]

    ax2.imshow(mat, aspect="auto")
    ax2.set_xticks(range(4))
    ax2.set_xticklabels(["L=1m", "L=3m", "L=6m", "L=12m"], fontsize=9, fontweight="bold")
    ax2.set_yticks(range(len(piv)))
    ax2.set_yticklabels(piv.index, fontsize=7.8)
    ax2.set_title("Phase 5.3 Holm-12 Block Sensitivity (Green < 0.05)", fontsize=10.5, fontweight="bold", color=NAVY)
    for r_i, idx in enumerate(piv.index):
        for c_i, col in enumerate([1, 3, 6, 12]):
            v = piv.loc[idx, col]
            txt_c = "white" if v < 0.01 else NAVY
            ax2.text(c_i, r_i, f"{v:.4f}", ha="center", va="center", fontsize=8, fontweight="bold" if v < 0.05 else "normal", color=txt_c)

    fig.suptitle("FAM Phase 5.3 Part 1: Paired Circular MBB Statistical Repair (B = 20,000, Ratio-of-Sums)", fontsize=12, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(CHART_DIR / "fig01_mbb_p52_vs_p53_repair.png", dpi=220)
    plt.close(fig)


def make_fig02_mbb_forest():
    """Forest plot of 95% Percentile CIs across L = 1, 3, 6, 12m for the 4 Confirmatory Pairs."""
    boot = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_Bootstrap_Results.csv")
    c = boot[boot["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"].copy()

    metrics = [
        ("Stop_Rate_Pct", "Stop Rate Diff (pp) [Lower is Better]"),
        ("Expectancy_USD", "Expectancy Diff (USD/trade) [Higher is Better]"),
        ("Profit_Factor", "Profit Factor Diff [Higher is Better]"),
    ]
    pairs = ["T01_vs_T00", "T02_vs_T00", "T05_vs_T00", "T05_vs_T02"]
    l_colors = {1: "#94A3B8", 3: "#3B82F6", 6: NAVY, 12: TEAL}
    offsets = {1: 0.24, 3: 0.08, 6: -0.08, 12: -0.24}

    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.8), sharey=True)
    fig.patch.set_facecolor("white")

    for ax, (met, title) in zip(axes, metrics):
        sub = c[c["Metric"] == met]
        ax.axvline(0.0, color=RED, linestyle="--", linewidth=1.1, alpha=0.8)
        for p_i, pair in enumerate(pairs):
            for L in [1, 3, 6, 12]:
                r = sub[(sub["Comparison"] == pair) & (sub["Block_L_Months"] == L)].iloc[0]
                yy = p_i + offsets[L]
                sig = r["p_Holm_Confirmatory_m12"] < 0.05
                ax.plot([r["CI95_Pct_Lo"], r["CI95_Pct_Hi"]], [yy, yy], color=l_colors[L], linewidth=2.2 if L == 6 else 1.5)
                ax.scatter([r["Diff_Obs"]], [yy], color=l_colors[L], s=34 if L == 6 else 22,
                           marker="o" if sig else "x", zorder=4, label=f"L={L}m" if (p_i == 0 and met == "Stop_Rate_Pct") else None)
        ax.set_title(title, fontsize=9.8, fontweight="bold", color=NAVY)
        ax.grid(axis="x", alpha=0.25)
        ax.set_yticks(range(len(pairs)))
        ax.set_yticklabels(pairs, fontsize=9.5, fontweight="bold")
        ax.invert_yaxis()

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=9, frameon=True, title="Block Length L (Circle = Holm-12 < 0.05, Cross = Non-Sig)")
    fig.suptitle("Paired Circular MBB 95% Percentile CIs & Block-Length Sensitivity (L = 1, 3, 6, 12m)", fontsize=11.8, fontweight="bold", color=NAVY, y=0.98)
    plt.tight_layout(rect=[0, 0.11, 1, 0.94])
    fig.savefig(CHART_DIR / "fig02_mbb_block_sensitivity_ci.png", dpi=220)
    plt.close(fig)


def make_fig03_duration_and_purge():
    """Empirical Pre-OOS Trade Duration CDF + Frozen Embargo + Per-Fold Removed Boundary Trades."""
    m_t01 = pd.read_pickle(CACHE_DIR / "master_T01.pkl")
    pre = m_t01[(m_t01["IsCompleted"] == 1) & (m_t01["CloseDT"] < pd.Timestamp("2019-01-01"))]
    wf = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_WalkForward_Results.csv")
    f_t01 = wf[(wf["Row_Type"] == "FOLD_OOS") & (wf["Track"] == "T01_Control")].copy()
    audit = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_Purge_Audit.csv")
    a192 = audit[audit["Run_Context"] == "T01_Sensitivity_MaxEmbargo_192h"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.7))
    fig.patch.set_facecolor("white")

    # Left: Empirical CDF on log-hours scale (explicit plain tick labels — no mathtext!)
    from matplotlib.ticker import FixedLocator, FixedFormatter
    durs = np.sort(pre["Duration_Hours"].to_numpy())
    cdf = np.arange(1, len(durs) + 1) / len(durs) * 100.0
    ax1.plot(durs, cdf, color=BLUE, linewidth=2.0, label=f"Pre-OOS 2014-2018 (N={len(durs)})")
    ax1.set_xscale("log")
    ticks = [0.1, 0.5, 1.0, 5.0, 24.0, 72.0, 192.0]
    ax1.xaxis.set_major_locator(FixedLocator(ticks))
    ax1.xaxis.set_major_formatter(FixedFormatter(["0.1h", "0.5h", "1h", "5h", "24h", "72h", "192h"]))
    ax1.xaxis.set_minor_locator(FixedLocator([]))
    ax1.axvline(58.94, color=AMBER, linestyle=":", linewidth=1.6, label="Pre-OOS P99 = 58.9h (2.46d)")
    ax1.axvline(72.0, color=TEAL, linestyle="--", linewidth=2.0, label="Frozen Primary Embargo = 72h (99.1%)")
    ax1.axvline(190.45, color=RED, linestyle="-.", linewidth=1.6, label="Pre-OOS Max = 190.5h (7.94d)")
    ax1.set_xlabel("Trade Duration (Hours, log scale)", fontsize=9.5)
    ax1.set_ylabel("Empirical Cumulative % of Completed Trades", fontsize=9.5)
    ax1.set_title("Pre-OOS Trade Duration Distribution & Frozen Embargo", fontsize=10.5, fontweight="bold", color=NAVY)
    ax1.grid(True, which="both", alpha=0.22)
    ax1.legend(loc="lower right", fontsize=8.2, frameon=True)

    # Right: Per-Fold Boundary Exclusions (72h Primary vs 192h Max)
    yrs = f_t01["Outer_Test_Year"].astype(str).tolist()
    x = np.arange(len(yrs))
    tr72 = f_t01["Train_Embargoed_N"].to_numpy()
    va72 = f_t01["Val_Embargoed_N"].to_numpy()
    tot192 = [len(a192[a192["Outer_Test_Year"] == int(y)]) for y in yrs]

    w = 0.28
    ax2.bar(x - w, tr72, width=w, color=BLUE, label="Train Tail Embargoed (72h)")
    ax2.bar(x, va72, width=w, color=TEAL, label="Val Tail Embargoed (72h)")
    ax2.bar(x + w, tot192, width=w, color=AMBER, alpha=0.85, label="Total Train+Val Removed (192h Max)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(yrs, fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("Removed Boundary-Proximate Trades (Count)", fontsize=9.5)
    ax2.set_title("Per-Fold Purged/Embargoed Trades (T01 Open-At-Midnight = 0)", fontsize=10.5, fontweight="bold", color=NAVY)
    ax2.grid(axis="y", alpha=0.25)
    ax2.legend(loc="upper right", fontsize=8.2, frameon=True)
    for i in range(len(yrs)):
        ax2.text(x[i] + w, tot192[i] + 0.15, str(tot192[i]), ha="center", va="bottom", fontsize=8, color=NAVY, fontweight="bold")

    fig.suptitle("FAM Phase 5.3 Part 2: Empirical Embargo Derivation & Zero-Leakage Boundary Audit", fontsize=11.8, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig03_duration_and_purge_audit.png", dpi=220)
    plt.close(fig)


def make_fig04_purged_wf():
    """Fold-by-Fold Purged+72h Embargoed OOS Net PnL + Embargo Sensitivity Panel."""
    wf = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_WalkForward_Results.csv")
    sens = pd.read_csv(RES_DIR / "02_wf_embargo_sensitivity.csv")
    f = wf[wf["Row_Type"] == "FOLD_OOS"].copy()

    yrs = ["2019", "2020", "2021", "2022", "2023", "2024", "2025"]
    tracks = [
        ("T01_Control", "T01 Control [REAL MT5]", SLATE),
        ("Nested_Select_H5a_H4a", "Nested Select {H5a,H4a} [SIM]", BLUE),
        ("Gated_H5a_Only", "Gated H5a Only [SIM]", TEAL),
        ("Gated_H4a_Only", "Gated H4a Only [SIM]", AMBER),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.0), gridspec_kw={"width_ratios": [1.45, 1.0]})
    fig.patch.set_facecolor("white")

    x = np.arange(len(yrs))
    w = 0.20
    for idx, (tk, lbl, col) in enumerate(tracks):
        sub = f[f["Track"] == tk].set_index("Outer_Test_Year").loc[yrs]
        ax1.bar(x + (idx - 1.5) * w, sub["OOS_Net_USD"].to_numpy(), width=w, color=col, label=lbl)
    ax1.axhline(0.0, color=NAVY, linewidth=0.9)
    ax1.set_xticks(x)
    ax1.set_xticklabels(yrs, fontsize=9.5, fontweight="bold")
    ax1.set_ylabel("Outer OOS Net Profit (USD)", fontsize=9.5)
    ax1.set_title("Fold-by-Fold Purged + 72h Embargoed OOS Net (2019-2025)", fontsize=10.5, fontweight="bold", color=NAVY)
    ax1.grid(axis="y", alpha=0.25)
    ax1.legend(loc="lower left", fontsize=8.0, frameon=True)

    # Right: Embargo Sensitivity across all 6 configs
    cfgs = [
        ("E00_PurgeOnly_0h", "0h\n(Purge)"),
        ("E01_PreOOS_P99_60h", "60h\n(P99)"),
        ("E02_Primary_Frozen_72h", "72h\n(Primary)"),
        ("E03_Conservative_Max_192h", "192h\n(Max)"),
        ("E04_TwoSided_72h", "72h\n(2-Sided)"),
        ("E05_TwoSided_Max_192h", "192h\n(2-Sided)"),
    ]
    xs = np.arange(len(cfgs))
    for tk, lbl, col in tracks:
        vals = [sens[(sens["Embargo_Config"] == c[0]) & (sens["Track"] == tk)]["Pooled_OOS_Net_USD"].iloc[0] for c in cfgs]
        ax2.plot(xs, vals, marker="o", linewidth=2.1, markersize=5.5, color=col, label=lbl)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([c[1] for c in cfgs], fontsize=8.3, fontweight="bold")
    ax2.set_ylabel("Pooled 7-Fold OOS Net Profit (USD)", fontsize=9.5)
    ax2.set_title("Embargo Sensitivity: Pooled OOS Invariance", fontsize=10.5, fontweight="bold", color=NAVY)
    ax2.grid(True, alpha=0.25)
    ax2.set_ylim(1050, 1980)

    fig.suptitle("FAM Phase 5.3 Part 2: Purged Nested Walk-Forward Results (Zero 2026 Leakage)", fontsize=11.8, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig04_purged_wf_fold_by_fold.png", dpi=220)
    plt.close(fig)


def make_fig05_equity_and_dd():
    """Exact CloseDT Equity Curves & Underwater Drawdowns for T01 [REAL MT5] vs H5a & H4a [STATIC SIM]."""
    m_t01 = pd.read_pickle(CACHE_DIR / "master_T01.pkl")
    comp = m_t01[m_t01["IsCompleted"] == 1].sort_values(["CloseDT", "SetupID"]).copy()

    series_defs = [
        ("T01 Control [REAL MT5]", comp, SLATE, 2.0, "-"),
        ("H5a: DI_Against <= 5 [STATIC SIM]", comp[comp["DI_AgainstCount"] <= 5], TEAL, 2.2, "-"),
        ("H4a: RSI<=-1.60 OR GannM15 [STATIC SIM]", comp[(comp["RSI_M5_Slope5"] <= -1.60) | (comp["Gann_M15_Aligned"] == 1)], AMBER, 2.0, "--"),
    ]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.2, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.55, 1.0]})
    fig.patch.set_facecolor("white")

    q_start = pd.Timestamp("2026-01-01")
    q_end = comp["CloseDT"].max() + pd.Timedelta(days=15)

    for lbl, df, col, lw, ls in series_defs:
        dt = df["CloseDT"]
        eq = df["FinalProfit"].cumsum().to_numpy()
        peak = np.maximum.accumulate(np.maximum(0.0, eq))
        dd = eq - peak  # <= 0
        ax1.plot(dt, eq, label=f"{lbl} (Full Net: ${eq[-1]:,.0f})", color=col, linewidth=lw, linestyle=ls)
        ax2.plot(dt, dd, label=f"{lbl.split('[')[0].strip()} (MaxDD: ${-dd.min():,.0f})", color=col, linewidth=lw * 0.9, linestyle=ls)

    for ax in (ax1, ax2):
        ax.axvspan(q_start, q_end, color="#FEF3C7", alpha=0.55, label="Quarantined 2026 YTD" if ax is ax1 else None)
        ax.axvline(q_start, color=RED, linestyle=":", linewidth=1.2)
        ax.grid(True, alpha=0.25)

    ax1.axhline(0.0, color=NAVY, linewidth=0.8)
    ax1.set_ylabel("Cumulative Closed-Trade Equity (USD)", fontsize=9.5)
    ax1.set_title("Exact CloseDT Equity Curves (2014-2026) — Static Simulation Clearly Separated From Real MT5", fontsize=10.8, fontweight="bold", color=NAVY)
    ax1.legend(loc="upper left", fontsize=8.5, frameon=True)

    ax2.set_ylabel("Underwater Drawdown (USD)", fontsize=9.5)
    ax2.set_xlabel("Close Date (CloseDT)", fontsize=9.5)
    ax2.set_title("Chronological Underwater Drawdown Curve (Peak-to-Trough USD)", fontsize=10.2, fontweight="bold", color=NAVY)
    ax2.legend(loc="lower left", fontsize=8.5, frameon=True)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    plt.tight_layout()
    fig.savefig(CHART_DIR / "fig05_candidates_equity_and_dd.png", dpi=220)
    plt.close(fig)


def make_fig06_tradeoffs_and_concurrency():
    """3-Panel Candidate Diagnostic: Era Stability, BUY/SELL Symmetry, Concurrency-Freed Risk."""
    eras = pd.read_csv(RES_DIR / "03_candidates_annual_and_eras.csv")
    eras = eras[eras["Granularity"] == "ERA"]
    sc = pd.read_csv(RES_DIR / "03_candidates_3way_scorecard.csv")
    sc_full = sc[sc["Scope"] == "Full_2014_2026"].set_index("Version")
    conc = pd.read_csv(RES_DIR / "03_candidates_concurrency_freed_audit.csv").set_index("Candidate")

    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(14.0, 4.7), gridspec_kw={"width_ratios": [1.3, 1.0, 1.0]})
    fig.patch.set_facecolor("white")

    # Panel 1: Era Net Profit Stability
    ep = ["Era1_2014_2018", "Era2_2019_2022", "Era3_2023_2025", "Holdout_2026_YTD"]
    ep_lbl = ["Era 1\n14-18", "Era 2\n19-22", "Era 3\n23-25", "2026\nYTD"]
    x = np.arange(len(ep))
    w = 0.25
    for idx, (ver, col, nm) in enumerate([("T01", SLATE, "T01 [MT5]"), ("H5a", TEAL, "H5a [SIM]"), ("H4a", AMBER, "H4a [SIM]")]):
        vals = [eras[(eras["Period"] == p) & (eras["Version"] == ver)]["Net_USD"].iloc[0] for p in ep]
        ax1.bar(x + (idx - 1) * w, vals, width=w, color=col, label=nm)
    ax1.axhline(0, color=NAVY, linewidth=0.9)
    ax1.set_xticks(x)
    ax1.set_xticklabels(ep_lbl, fontsize=8.8, fontweight="bold")
    ax1.set_ylabel("Net Profit (USD)", fontsize=9)
    ax1.set_title("Chronological Era Stability", fontsize=10.2, fontweight="bold", color=NAVY)
    ax1.grid(axis="y", alpha=0.25)
    ax1.legend(loc="upper left", fontsize=8, frameon=True)

    # Panel 2: BUY/SELL Share & Stop Rate Symmetry (Full 2014-2026)
    vers = ["T01", "H5a", "H4a"]
    buy_pct = [sc_full.loc[v, "BUY_Pct"] for v in vers]
    sell_pct = [sc_full.loc[v, "SELL_Pct"] for v in vers]
    x2 = np.arange(3)
    ax2.bar(x2 - 0.16, buy_pct, width=0.30, color=BLUE, label="BUY %")
    ax2.bar(x2 + 0.16, sell_pct, width=0.30, color="#EC4899", label="SELL %")
    ax2.axhline(50.0, color=NAVY, linestyle="--", linewidth=1.0)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(["T01\n[MT5]", "H5a\n[SIM]", "H4a\n[SIM]"], fontsize=9, fontweight="bold")
    ax2.set_ylim(0, 72)
    ax2.set_ylabel("Directional Share (%)", fontsize=9)
    ax2.set_title("BUY / SELL Symmetry (2014-2026)", fontsize=10.2, fontweight="bold", color=NAVY)
    ax2.grid(axis="y", alpha=0.25)
    ax2.legend(loc="upper right", fontsize=8)
    for i in range(3):
        ax2.text(x2[i] - 0.16, buy_pct[i] + 1.0, f"{buy_pct[i]:.1f}%", ha="center", fontsize=8, fontweight="bold", color=BLUE)
        ax2.text(x2[i] + 0.16, sell_pct[i] + 1.0, f"{sell_pct[i]:.1f}%", ha="center", fontsize=8, fontweight="bold", color="#BE185D")

    # Panel 3: Concurrency-Freed Unobservable Risk (Needs Real MT5!)
    cands = ["H5a", "H4a"]
    obs = [conc.loc[c, "Exposed_Observable_In_Real_T00_N"] for c in cands]
    unobs = [conc.loc[c, "Exposed_Unobservable_Needs_Real_MT5_N"] for c in cands]
    x3 = np.arange(2)
    ax3.bar(x3, obs, width=0.45, color=TEAL, label="Observable in Real T00")
    ax3.bar(x3, unobs, bottom=obs, width=0.45, color=RED, alpha=0.82, label="UNOBSERVABLE (Needs Real MT5!)")
    ax3.set_xticks(x3)
    ax3.set_xticklabels(["H5a\n(DI<=5)", "H4a\n(CondGann)"], fontsize=9.5, fontweight="bold")
    ax3.set_ylabel("Exposed Concurrency-Freed Signals", fontsize=9)
    ax3.set_title("Concurrency-Freed Risk Exposure", fontsize=10.2, fontweight="bold", color=NAVY)
    ax3.grid(axis="y", alpha=0.25)
    ax3.legend(loc="upper right", fontsize=7.8)
    for i, c in enumerate(cands):
        tot = obs[i] + unobs[i]
        ax3.text(x3[i], tot + 2.2, f"Total: {tot}\n({unobs[i]} Unobs.)", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=RED)
    ax3.set_ylim(0, 118)

    fig.suptitle("FAM Phase 5.3 Part 3: Candidate Tradeoffs — Stability, Directional Balance & Concurrency Risk", fontsize=11.6, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig06_candidates_3way_radar_risk.png", dpi=220)
    plt.close(fig)


def write_styled_sheet(wb: Workbook, title: str, df: pd.DataFrame, highlight_col: str | None = None):
    ws = wb.create_sheet(title=title[:31])
    ws.views.sheetView[0].showGridLines = True

    hdr_fill = PatternFill("solid", fgColor="0F172A")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    cell_font = Font(name="Calibri", size=9.5, color="0F172A")
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    warn_fill = PatternFill("solid", fgColor="FEE2E2")
    ok_fill = PatternFill("solid", fgColor="DCFCE7")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    cols = list(df.columns)
    for c_idx, col_name in enumerate(cols, start=1):
        cell = ws.cell(row=1, column=c_idx, value=str(col_name))
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 24

    for r_idx, row in enumerate(df.itertuples(index=False), start=2):
        row_flag = None
        if highlight_col and highlight_col in cols:
            hv = row[cols.index(highlight_col)]
            if hv is True or str(hv).upper() == "TRUE":
                row_flag = "WARN"
        for c_idx, val in enumerate(row, start=1):
            if pd.isna(val):
                out_v = ""
            elif isinstance(val, (np.integer,)):
                out_v = int(val)
            elif isinstance(val, (np.floating,)):
                out_v = float(val)
            elif isinstance(val, (np.bool_, bool)):
                out_v = bool(val)
            else:
                out_v = str(val)
            cell = ws.cell(row=r_idx, column=c_idx, value=out_v)
            cell.font = cell_font
            cell.border = border
            if isinstance(out_v, (int, float)) and not isinstance(out_v, bool):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            if row_flag == "WARN":
                cell.fill = warn_fill
            elif r_idx % 2 == 1:
                cell.fill = zebra_fill

    # Autofit column widths cleanly
    for c_idx, col_name in enumerate(cols, start=1):
        max_len = max([len(str(col_name))] + [len(str(v)) for v in df.iloc[:, c_idx - 1].head(250)])
        ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 3, 11), 44)
    ws.freeze_panes = "A2"


def build_excel_workbook():
    wb = Workbook()
    wb.remove(wb.active)

    # Sheet 1: Executive Governance & Reload Summary
    reload_df = pd.read_csv(RES_DIR / "01_data_reload_crc32_audit.csv")
    exec_rows = [
        {"Section": "GOVERNANCE", "Item": "Phase", "Value": "FAM Phase 5.3 — Statistical Repair, Purged Nested WF & Candidate Validation"},
        {"Section": "GOVERNANCE", "Item": "Live Approval Status", "Value": "NO LIVE APPROVAL — Strictly Research & Statistical Validation"},
        {"Section": "GOVERNANCE", "Item": "EA / .mq5 / .set Changes", "Value": "ZERO (100% Read-Only on Real Phase 5.1 MT5 Split-ZIP Data)"},
        {"Section": "PART 1 REPAIR", "Item": "Bootstrap Method", "Value": "Paired Circular MBB (B=20,000, L=1,3,6,12m), Ratio-of-Sums, Hall-Wilson Centered Null p-value, Global Holm-12"},
        {"Section": "PART 1 REPAIR", "Item": "Significance Flips vs Phase 5.2", "Value": "8 Flips across L=3,6,12m (3 Flips at Primary L=6m: PF T01_vs_T00, PF T05_vs_T00, Exp T05_vs_T00 -> ALL NON-SIG)"},
        {"Section": "PART 1 REPAIR", "Item": "Rock-Solid Real MT5 Findings", "Value": "Stop Rate (T01, T02, T05 vs T00) & Expectancy (T01, T02 vs T00) remain Holm-12 < 0.05 across ALL L=1,3,6,12m"},
        {"Section": "PART 2 PURGED WF", "Item": "Frozen Pre-OOS Embargo", "Value": "72h (3.0d > Pre-OOS P99=58.94h, 99.1% coverage); audited at 0h, 60h, 72h, 192h (Max), & Two-Sided"},
        {"Section": "PART 2 PURGED WF", "Item": "Boundary Purge/Embargo Audit", "Value": "T00: 5 cross-year open trades; T01: 0 midnight-open purges, 19 embargoed at 72h (36 at 192h); 0/14 WF flips"},
        {"Section": "PART 2 PURGED WF", "Item": "Pooled OOS 2019-2025 (72h)", "Value": "T01=$1,316.52 (PF 1.31) | Nested=$1,644.68 (PF 1.59) | Gated H4a=$1,771.92 (PF 1.52) | Gated H5a=$1,395.69 (PF 1.50)"},
        {"Section": "PART 3 CANDIDATES", "Item": "Evidence Distinction", "Value": "T01 = REAL MT5 CONTROL; H5a & H4a = STATIC SUBSET SIMULATION ON T01 (NOT REAL MT5 EXECUTION)"},
        {"Section": "PART 3 CANDIDATES", "Item": "H5a (DI_Against <= 5)", "Value": "Full Net $2,246.52 (PF 1.59, SR 0.787%, MaxDD $766, BUY 49.9%), BUT 97 Concurrency-Freed signals (93 unobservable!)"},
        {"Section": "PART 3 CANDIDATES", "Item": "H4a (RSI<=-1.60 OR GannM15)", "Value": "Full Net $2,231.62 (PF 1.38, SR 0.966%, MaxDD $829, Ret 86.7%), 39 Concurrency-Freed (2.49x less!), BUT +4.5pp BUY tilt"},
        {"Section": "NEXT GATE", "Item": "Mandatory Phase 5.4 Requirement", "Value": "Real MT5 Full Backtest (2014-2026.08) + Untouched Forward Window (2026.08.21+) before any live consideration"},
    ]
    write_styled_sheet(wb, "01_Exec_Summary", pd.DataFrame(exec_rows))
    write_styled_sheet(wb, "01b_MT5_Reload_CRC32", reload_df)
    write_styled_sheet(wb, "02_P52_vs_P53_Diff", pd.read_csv(RES_DIR / "01_mbb_p52_vs_p53_diff_audit.csv"), highlight_col="Significance_Flipped_05")
    write_styled_sheet(wb, "03_MBB_Full_L1_3_6_12", pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_Bootstrap_Results.csv"))
    write_styled_sheet(wb, "04_Purged_WF_7Folds", pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_WalkForward_Results.csv"))
    write_styled_sheet(wb, "04b_Embargo_Sensitivity", pd.read_csv(RES_DIR / "02_wf_embargo_sensitivity.csv"))
    write_styled_sheet(wb, "05_Purge_Embargo_Audit", pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_Purge_Audit.csv"))
    write_styled_sheet(wb, "06_Candidates_3Way", pd.read_csv(RES_DIR / "03_candidates_3way_scorecard.csv"))
    write_styled_sheet(wb, "07_BUY_SELL_and_Eras", pd.read_csv(RES_DIR / "03_candidates_buy_sell_balance.csv"))
    write_styled_sheet(wb, "07b_Annual_and_Eras", pd.read_csv(RES_DIR / "03_candidates_annual_and_eras.csv"))
    write_styled_sheet(wb, "08_Concurrency_Risk", pd.read_csv(RES_DIR / "03_candidates_concurrency_freed_audit.csv"))
    write_styled_sheet(wb, "09_Cand_MBB_Perturb", pd.read_csv(RES_DIR / "03_candidates_mbb_and_threshold_sensitivity.csv"))
    write_styled_sheet(wb, "09b_Threshold_Perturb", pd.read_csv(RES_DIR / "03_candidates_threshold_perturbation.csv"))

    out_xlsx = OUT_ROOT / "FAM_Phase_5_3_Comparison.xlsx"
    wb.save(out_xlsx)
    print(f"Saved Excel workbook: {out_xlsx.name} ({len(wb.sheetnames)} sheets)")


def main():
    print("=== FAM Phase 5.3 Script 04: Building 6 Publication Charts + Styled Excel Workbook ===")
    make_fig01_p52_vs_p53()
    make_fig02_mbb_forest()
    make_fig03_duration_and_purge()
    make_fig04_purged_wf()
    make_fig05_equity_and_dd()
    make_fig06_tradeoffs_and_concurrency()
    print("Generated all 6 PNG figures in charts/")
    build_excel_workbook()
    print("[DONE] Script 04 finished cleanly.")


if __name__ == "__main__":
    main()
