#!/usr/bin/env python3
"""
FAM Phase 5.2 — Script 05:
Build 7 Publication-Grade 300-DPI Charts & 14-Sheet Institutional Excel Workbook
(FAM_Phase_5_2_Feature_Analysis.xlsx)

All offline filter charts & tables carry explicit [STATIC SIMULATION ON T01 — NOT REAL MT5] labels.
"""

from __future__ import annotations

import json
import pathlib
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore")

plt.rcParams.update({
    "text.parse_math": False,
    "font.family": "DejaVu Sans",
    "font.size": 9.0,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.0,
    "xtick.labelsize": 8.2,
    "ytick.labelsize": 8.2,
    "legend.fontsize": 8.0,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": "white",
    "axes.facecolor": "#fbfcfe",
})

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_2_Research"
RES_DIR = OUT_ROOT / "results"
CHART_DIR = OUT_ROOT / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)

NAVY = "#16324f"
BLUE = "#2563eb"
GREEN = "#15803d"
RED = "#dc2626"
AMBER = "#d97706"
SLATE = "#64748b"
PURPLE = "#7c3aed"
TEAL = "#0f766e"


def fmt_usd(v: float, signed: bool = True, dec: int = 0) -> str:
    if pd.isna(v):
        return "N/A"
    if signed:
        sign = "+" if v > 0 else ("-" if v < 0 else "")
        return f"{sign}${abs(v):,.{dec}f}"
    return f"-${abs(v):,.{dec}f}" if v < 0 else f"${v:,.{dec}f}"


def build_fig01():
    """Fig 1: Paired MBB L=1,3,6,12 Stop Rate CIs vs Invalid Fisher/Holm + SignalID Overlap & Monthly ACF."""
    corr = pd.read_csv(OUT_ROOT / "FAM_Phase_5_2_Statistical_Correction.csv")
    tax = pd.read_csv(RES_DIR / "01_signalid_paired_taxonomy.csv")
    acf = pd.read_csv(RES_DIR / "01_autocorrelation_and_dependence.csv")

    sr = corr[corr["Metric"] == "Stop_Rate_Pct"].copy()
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.9), gridspec_kw={"width_ratios": [1.35, 1.0, 0.95]})

    # Panel A: MBB L=1,3,6,12 CIs on Stop Rate Diff
    ax = axes[0]
    y_pos = np.arange(len(sr))[::-1]
    offsets = {1: 0.24, 3: 0.08, 6: -0.08, 12: -0.24}
    cols_L = {1: "#94a3b8", 3: BLUE, 6: GREEN, 12: PURPLE}
    for L in [1, 3, 6, 12]:
        lo = sr[f"MBB_L{L}_CI95_Lo"].values
        hi = sr[f"MBB_L{L}_CI95_Hi"].values
        mid = sr["Diff_A_minus_B"].values
        ys = y_pos + offsets[L]
        ax.hlines(ys, lo, hi, color=cols_L[L], lw=2.3, label=f"Paired MBB L={L}m")
        ax.scatter(mid, ys, color=cols_L[L], s=26, zorder=4)
    ax.axvline(0.0, color=RED, ls="--", lw=1.2, alpha=0.8)
    ax.set_yticks(y_pos)
    lbls = []
    for _, r in sr.iterrows():
        tag = "[CONF]" if r["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY" else "[EXPL]"
        lbls.append(f"{r['Comparison'].replace('_vs_', ' vs ')} {tag}\n(P5.1 Holm={r['Phase51_Fisher_Holm6_FAILED_05']:.2f})")
    ax.set_yticklabels(lbls, fontsize=7.8)
    ax.set_xlabel("Stop Rate Difference A - B (percentage points)")
    ax.set_title("A. Paired MBB (L=1,3,6,12m) vs Failed P5.1 Fisher/Holm")
    ax.legend(loc="upper right", frameon=True, facecolor="white", fontsize=7.4)
    ax.set_xlim(-1.45, 0.88)

    # Panel B: Shared SignalID Overlap % & Concurrency-Freed Risk Ratio
    ax = axes[1]
    sub_t = tax[tax["Comparison"].isin(["T01_vs_T00", "T02_vs_T00", "T05_vs_T00"])].copy()
    x = np.arange(len(sub_t))
    w = 0.36
    b1 = ax.bar(x - w/2, sub_t["Shared_StopRate_Pct"], w, color=BLUE, label="Shared SignalIDs (94-97%)")
    b2 = ax.bar(x + w/2, sub_t["OnlyA_ConcFreedInB_SR_Pct"], w, color=RED, label="Concurrency-Freed Trades")
    for bar, rr in zip(b2, sub_t["ConcFreed_RiskRatio_vs_Shared"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.16,
                f"{bar.get_height():.2f}%\n({rr:.1f}x)", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=RED)
    for bar, ov in zip(b1, sub_t["Overlap_Pct_of_A"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.16,
                f"{bar.get_height():.2f}%\n({ov:.0f}% ovl)", ha="center", va="bottom", fontsize=7.3, color=NAVY)
    ax.set_xticks(x)
    ax.set_xticklabels(["T01 vs T00", "T02 vs T00", "T05 vs T00"])
    ax.set_ylabel("Completed Stop Rate (%)")
    ax.set_ylim(0, 7.1)
    ax.set_title("B. Shared-Trade Dependence & Concurrency Trap")
    ax.legend(loc="upper left", frameon=True, facecolor="white", fontsize=7.4)

    # Panel C: Monthly Autocorrelation (ACF lags 1, 2, 3, 6, 12)
    ax = axes[2]
    lags = [1, 2, 3, 6, 12]
    lx = np.arange(len(lags))
    for run_c, series, col, mk, lb in [
        ("T00", "MeanATR", AMBER, "s", "T00 Monthly ATR (Q12 p<1e-6)"),
        ("T00", "Stops",   RED,   "o", "T00 Monthly Stops (Q12 p<1e-6)"),
        ("T01", "Stops",   GREEN, "^", "T01 Monthly Stops (Q12 p=0.013)"),
        ("T01", "NetPnL",  SLATE, "d", "T01 Monthly NetPnL (NS)"),
    ]:
        row = acf[(acf["Run"] == run_c) & (acf["Monthly_Series"] == series)].iloc[0]
        vals = [row[f"ACF_Lag{k}"] for k in lags]
        ax.plot(lx, vals, marker=mk, lw=2.0, color=col, label=lb)
    ax.axhline(0, color="black", lw=0.8)
    ax.axhline(1.96/np.sqrt(152), color=SLATE, ls=":", lw=1.0)
    ax.axhline(-1.96/np.sqrt(152), color=SLATE, ls=":", lw=1.0)
    ax.set_xticks(lx)
    ax.set_xticklabels([f"Lag {k}m" for k in lags])
    ax.set_ylabel("Autocorrelation (ACF)")
    ax.set_ylim(-0.25, 1.02)
    ax.set_title("C. Monthly ACF (Why L=3,6,12m MBB)")
    ax.legend(loc="upper right", frameon=True, facecolor="white", fontsize=7.1)

    fig.suptitle("Part 1 — Independent Statistical Correction Audit (Real MT5 Runs T00/T02/T01/T05 | 152 Months)",
                 fontsize=11.5, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig01_stat_correction_mbb_and_signal_taxonomy.png", dpi=300)
    plt.close(fig)


def build_fig02():
    """Fig 2: Part 2.1-2.2 — Non-Monotonic RSI_M5_Slope5 U-Shape in T01 + 6-TF RSI STOP AUC Heatmap."""
    sb = pd.read_csv(RES_DIR / "02_t01_rsi_slope_bins.csv")
    r6 = pd.read_csv(RES_DIR / "02_t01_rsi_6tf_audit.csv")

    t01_b = sb[sb["Group"] == "Real_MT5_T01"].copy()
    fig, axes = plt.subplots(1, 2, figsize=(14.0, 4.7), gridspec_kw={"width_ratios": [1.25, 1.0]})

    # Panel A: T01 RSI_M5_Slope5 Bins (Dev14-25 & Full Net + Stop Rate)
    ax = axes[0]
    x = np.arange(len(t01_b))
    w = 0.36
    b_dev = ax.bar(x - w/2, t01_b["Dev14_25_Net_USD"], w,
                   color=[GREEN if v > 0 else RED for v in t01_b["Dev14_25_Net_USD"]], alpha=0.88, label="Dev 2014-2025 Net ($)")
    b_ful = ax.bar(x + w/2, t01_b["Full_Net_USD"], w,
                   color=[TEAL if v > 0 else "#f97316" for v in t01_b["Full_Net_USD"]], alpha=0.88, label="Full 2014-2026 Net ($)")
    ax.axhline(0, color="black", lw=0.9)
    for bar in b_dev:
        v = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, v + (35 if v >= 0 else -55),
                fmt_usd(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=7.3, fontweight="bold")
    ax2 = ax.twinx()
    ax2.plot(x, t01_b["Full_StopRate_Pct"], color=NAVY, marker="o", lw=2.0, ls="--", label="Full Stop Rate (%)")
    for xi, sr_v in zip(x, t01_b["Full_StopRate_Pct"]):
        ax2.text(xi, sr_v + 0.12, f"{sr_v:.2f}%", ha="center", va="bottom", fontsize=7.5, color=NAVY, fontweight="bold")
    ax2.set_ylabel("Stop Rate (%)", color=NAVY)
    ax2.set_ylim(0, 2.85)
    ax2.spines["top"].set_visible(False)

    short_lbls = ["<= -3.50\n(Extreme)\nN=144", "(-3.5,-2.5]\n(Deep)\nN=380", "(-2.5,-2.0]\n(Sweet Spot)\nN=463",
                  "(-2.0,-1.6]\n(Moderate)\nN=605", "(-1.6,-1.32]\n(Borderline)\nN=559"]
    ax.set_xticks(x)
    ax.set_xticklabels(short_lbls, fontsize=7.8)
    ax.set_ylabel("Completed Net PnL (USD)")
    ax.set_ylim(-600, 1450)
    ax.set_title("A. Non-Monotonic RSI_M5_Slope5 U-Shape Inside Real MT5 T01")
    h2, l2 = ax2.get_legend_handles_labels()
    leg_h = [
        Patch(facecolor=GREEN, label="Dev 2014-2025 Net (Green+/Red-)"),
        Patch(facecolor=TEAL, label="Full 2014-2026 Net (Teal+/Org-)"),
    ] + h2
    ax.legend(handles=leg_h, loc="upper left", frameon=True, facecolor="white", fontsize=7.4)

    # Panel B: 6-Timeframe RSI Heatmap (AUC for STOP in T01 Full vs T00 Full)
    ax = axes[1]
    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    ftypes = [("T01_Full", "Dir_RSISlope5", "T01 Dir Slope5"),
              ("T01_Full", "Dir_RSI_Extremity", "T01 Extremity"),
              ("T00_Full", "Dir_RSISlope5", "T00 Dir Slope5"),
              ("T00_Full", "Dir_RSI_Extremity", "T00 Extremity")]
    mat = np.zeros((len(tfs), len(ftypes)))
    pmat = np.ones((len(tfs), len(ftypes)))
    for j, (sc, ft, _) in enumerate(ftypes):
        sub = r6[(r6["Scope"] == sc) & (r6["Feature_Type"] == ft)].set_index("Timeframe")
        for i, tf in enumerate(tfs):
            mat[i, j] = sub.loc[tf, "STOP_AUC"]
            pmat[i, j] = sub.loc[tf, "STOP_MWU_p"]
    im = ax.imshow(mat, cmap="RdBu_r", vmin=0.33, vmax=0.67, aspect="auto")
    ax.set_xticks(np.arange(len(ftypes)))
    ax.set_xticklabels([x[2] for x in ftypes], fontsize=8.0)
    ax.set_yticks(np.arange(len(tfs)))
    ax.set_yticklabels(tfs, fontsize=8.5, fontweight="bold")
    for i in range(len(tfs)):
        for j in range(len(ftypes)):
            stars = "**" if pmat[i, j] < 0.01 else ("*" if pmat[i, j] < 0.05 else "")
            txt_col = "white" if abs(mat[i, j] - 0.5) > 0.10 else "#111827"
            ax.text(j, i, f"{mat[i,j]:.3f}{stars}", ha="center", va="center", fontsize=8.2, fontweight="bold", color=txt_col)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("ROC-AUC for STOP (>0.5 Higher = More Stops)", fontsize=7.8)
    ax.grid(False)
    ax.set_title("B. Six-Timeframe RSI STOP Discrimination (*p<0.05, **p<0.01)")

    fig.suptitle("Part 2.1 & 2.2 — T01 RSI_M5_Slope5 U-Shape & Six-Timeframe RSI Audit (Real MT5 Data)",
                 fontsize=11.3, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig02_t01_rsi_6tf_and_slope_distribution.png", dpi=300)
    plt.close(fig)


def build_fig03():
    """Fig 3: Part 2.3-2.5 — Step4/5 vs STOP Drivers + PivotScale & Normalized M1_ATRRegime Strata."""
    s45 = pd.read_csv(RES_DIR / "02_t01_step4_step5_anatomy.csv")
    ps = pd.read_csv(RES_DIR / "02_t01_pivot_geometry_strata.csv")
    atr_st = pd.read_csv(RES_DIR / "02_t01_atr_strata.csv")

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8), gridspec_kw={"width_ratios": [1.35, 1.0, 1.0]})

    # Panel A: Step4+ vs Inside-Step4/5 STOP vs Overall STOP AUC
    ax = axes[0]
    feats = ["M5_ATR", "M1_ATR", "RoomAgainstATR_H4", "DI_AgainstCount", "StructureEventDirectionMatch",
             "Dir_M30_RSISlope5", "M15_ADX", "SpreadToLadderD", "TrendAgainstCount", "Dir_H1_EMA200DistATR"]
    sub = s45[s45["Feature"].isin(feats)].copy()
    sub["AbsDev"] = (sub["Overall_T01_STOP_vs_TP_AUC"] - 0.5).abs()
    sub = sub.sort_values("AbsDev", ascending=True)
    y = np.arange(len(sub))
    ax.axvline(0.0, color="black", lw=0.9)
    ax.barh(y + 0.18, (sub["Step4Plus_vs_Step1_3_AUC"] - 0.5) * 2, 0.32, color=SLATE, alpha=0.65, label="Reach Step 4+ vs Step 1-3")
    ax.barh(y - 0.18, (sub["InsideStep45_STOP_vs_TP_AUC"] - 0.5) * 2, 0.32,
            color=[RED if v > 0.5 else BLUE for v in sub["InsideStep45_STOP_vs_TP_AUC"]], alpha=0.9, label="Inside Step 4-5: STOP vs TP")
    ax.set_yticks(y)
    ax.set_yticklabels(sub["Feature"], fontsize=7.8)
    ax.set_xlabel("Rank-Biserial r = 2*AUC - 1 (+ Higher Risk, - Protective)")
    ax.set_xlim(-0.42, 0.44)
    ax.set_title("A. Step 4-5 Entry vs Step 4-5 Blowout Drivers (T01)")
    ax.legend(handles=[
        Patch(facecolor=SLATE, alpha=0.65, label="Reach Step 4+ vs Step 1-3"),
        Patch(facecolor=RED, alpha=0.9, label="Step 4-5 STOP: Higher Risk (+)"),
        Patch(facecolor=BLUE, alpha=0.9, label="Step 4-5 STOP: Protective (-)"),
    ], loc="lower right", frameon=True, facecolor="white", fontsize=7.1)

    # Panel B: PivotScale (DivergenceCandidates 71.9% matched in T01)
    ax = axes[1]
    ps_sub = ps[ps["Cohort"].isin(["DC_PivotScale=MAJOR", "DC_PivotScale=MID_MAJOR", "DC_PivotScale=MINOR", "DC_Unmatched (39%)"])].copy()
    x = np.arange(len(ps_sub))
    w = 0.36
    b1 = ax.bar(x - w/2, ps_sub["Dev14_25_Net_USD"], w, color=[GREEN if v > 0 else RED for v in ps_sub["Dev14_25_Net_USD"]], label="Dev 2014-2025")
    b2 = ax.bar(x + w/2, ps_sub["Full_Net_USD"], w, color=[TEAL if v > 0 else "#f97316" for v in ps_sub["Full_Net_USD"]], label="Full 2014-2026")
    ax.axhline(0, color="black", lw=0.9)
    for bar in b2:
        v = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, v + (60 if v >= 0 else -90),
                fmt_usd(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=7.3, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([f"MAJOR\nN=990\nSR 0.61%", f"MID_MAJ\nN=405\nSR 1.48%", f"MINOR\nN=147\nSR 1.36%", f"Unmatch\nN=605\nSR 1.82%"], fontsize=7.6)
    ax.set_ylabel("Completed Net PnL (USD)")
    ax.set_ylim(-1350, 2750)
    ax.set_title("B. Pivot Scale Quality in T01 (DC Match 71.9%)")
    ax.legend(loc="upper right", frameon=True, facecolor="white", fontsize=7.4)

    # Panel C: Normalized M1_ATRRegime Strata in T01
    ax = axes[2]
    ar = atr_st[atr_st["Cohort"].str.startswith("M1_ATRRegime")].copy()
    x = np.arange(len(ar))
    b1 = ax.bar(x - w/2, ar["Dev14_25_Net_USD"], w, color=[GREEN if v > 0 else RED for v in ar["Dev14_25_Net_USD"]], label="Dev 2014-2025")
    b2 = ax.bar(x + w/2, ar["Full_Net_USD"], w, color=[TEAL if v > 0 else "#f97316" for v in ar["Full_Net_USD"]], label="Full 2014-2026")
    ax.axhline(0, color="black", lw=0.9)
    for bar in b1:
        v = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, v + (45 if v >= 0 else -65),
                fmt_usd(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=7.3, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(["<0.80\nCompr.\nN=320", "[0.8,1.2)\nNormal\nN=841", "[1.2,2.0)\nActive\nN=791", ">=2.0\nSpike\nN=199"], fontsize=7.6)
    ax.set_ylabel("Completed Net PnL (USD)")
    ax.set_ylim(-900, 1650)
    ax.set_title("C. Scale-Invariant M1_ATRRegime in T01")
    ax.legend(handles=[
        Patch(facecolor=GREEN, label="Dev 2014-2025 (+ / Red -)"),
        Patch(facecolor=TEAL, label="Full 2014-2026 (+ / Org -)"),
    ], loc="upper right", frameon=True, facecolor="white", fontsize=7.3)

    fig.suptitle("Part 2.3–2.5 — Step 4–5 Escalation Physics, Pivot Scale & Normalized ATR Inside Real MT5 T01",
                 fontsize=11.3, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig03_t01_pivot_atr_and_step45_anatomy.png", dpi=300)
    plt.close(fig)


def build_fig04():
    """Fig 4: Part 2.6-2.7 — Healthy Cohorts Rejected by T01 vs Losing Cohorts Still Entering T01."""
    rej = pd.read_csv(RES_DIR / "02_t01_rejected_healthy_cohorts.csv")
    adm = pd.read_csv(RES_DIR / "02_t01_admitted_losing_cohorts.csv")

    fig, axes = plt.subplots(1, 2, figsize=(14.8, 4.9))

    # Left: Healthy Rejected Cohorts inside T00 \ T01
    ax = axes[0]
    rh = rej[rej["Healthy_Both_Dev_And_Full"]].sort_values("Dev14_25_Net_USD", ascending=True).copy()
    y = np.arange(len(rh))
    h = 0.36
    ax.barh(y + h/2, rh["Dev14_25_Net_USD"], h, color=GREEN, alpha=0.9, label="Dev 2014-2025 Net ($)")
    ax.barh(y - h/2, rh["Full_Net_USD"], h, color=TEAL, alpha=0.85, label="Full 2014-2026 Net ($)")
    for yi, (_, r) in zip(y, rh.iterrows()):
        ax.text(max(r["Dev14_25_Net_USD"], r["Full_Net_USD"]) + 25, yi,
                f"N={r['Full_N']} | SR={r['Full_StopRate_Pct']:.2f}% | Dev PF={r['Dev14_25_PF']:.2f}",
                va="center", fontsize=7.4, color=NAVY)
    ax.set_yticks(y)
    ax.set_yticklabels([c.replace("Rej_NearT02 & ", "NearT02 & ") for c in rh["Cohort"]], fontsize=8.0)
    ax.set_xlabel("Completed Net PnL (USD)")
    ax.set_xlim(0, 2320)
    ax.set_title("A. Healthy Cohorts Rejected by T01 (Inside T00 \\ T01, Total -$13,059)")
    ax.legend(loc="lower right", frameon=True, facecolor="white", fontsize=7.5)

    # Right: Losing Cohorts Still Entering Real MT5 T01
    ax = axes[1]
    al = adm[adm["Losing_Both_Dev_And_Full"]].sort_values("Dev14_25_Net_USD", ascending=False).copy()
    y = np.arange(len(al))
    ax.barh(y + h/2, al["Dev14_25_Net_USD"], h, color=RED, alpha=0.9, label="Dev 2014-2025 Net ($)")
    ax.barh(y - h/2, al["Full_Net_USD"], h, color="#f97316", alpha=0.85, label="Full 2014-2026 Net ($)")
    for yi, (_, r) in zip(y, al.iterrows()):
        ax.text(min(r["Dev14_25_Net_USD"], r["Full_Net_USD"]) - 20, yi,
                f"N={r['Full_N']} | SR={r['Full_StopRate_Pct']:.2f}% | PF={r['Dev14_25_PF']:.2f}",
                va="center", ha="right", fontsize=7.3, color=NAVY)
    ax.set_yticks(y)
    ax.set_yticklabels([c.replace("T01_", "") for c in al["Cohort"]], fontsize=7.8)
    ax.set_xlabel("Completed Net PnL (USD)")
    ax.set_xlim(-1740, 40)
    ax.set_title("B. Losing Structural Pockets Still Entering Real MT5 T01")
    ax.legend(loc="lower left", frameon=True, facecolor="white", fontsize=7.5)

    fig.suptitle("Part 2.6 & 2.7 — T01 Selection Leakage: Discarded Healthy Cohorts vs Admitted Losing Pockets",
                 fontsize=11.3, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    plt.subplots_adjust(wspace=0.48)
    fig.savefig(CHART_DIR / "fig04_t01_rejected_healthy_vs_admitted_losing.png", dpi=300)
    plt.close(fig)


def build_fig05():
    """Fig 5: Part 3 — 4-Panel T05 Gann Forensic Investigation."""
    nl = pd.read_csv(RES_DIR / "03_rsi_gann_nonlinear_interaction.csv")
    dr = pd.read_csv(RES_DIR / "03_gann_buy_vs_sell_skew.csv")
    tf6 = pd.read_csv(RES_DIR / "03_gann_6tf_complete_audit.csv")
    rl = pd.read_csv(RES_DIR / "03_gann_role_entry_vs_confirmation.csv")

    fig, axes = plt.subplots(2, 2, figsize=(14.8, 9.2))

    # Panel A: Non-linear RSI x Gann Net PnL on T00
    ax = axes[0, 0]
    t00_nl = nl[nl["Dataset"] == "T00_Full"].copy()
    bins = list(dict.fromkeys(t00_nl["RSI_Bin"]))
    g1 = t00_nl[t00_nl["Gann_M15_Aligned"] == 1].set_index("RSI_Bin").reindex(bins)
    g0 = t00_nl[t00_nl["Gann_M15_Aligned"] == 0].set_index("RSI_Bin").reindex(bins)
    x = np.arange(len(bins))
    w = 0.37
    ax.bar(x - w/2, g1["Net_USD"], w, color=BLUE, label="Gann_M15_Aligned = 1")
    ax.bar(x + w/2, g0["Net_USD"], w, color=RED, alpha=0.82, label="Gann_M15_Aligned = 0")
    ax.axhline(0, color="black", lw=0.9)
    ax.axvspan(4.5, 5.5, color="#fef3c7", alpha=0.7, zorder=0)
    ax.text(5.0, 1200, "T05 B3 Subsidy\nZone (-$2,975!)", ha="center", va="top", fontsize=7.6, fontweight="bold", color="#b45309")
    short_b = ["<=-2.5", "(-2.5,-2.0]", "(-2.0,-1.6]", "(-1.6,-1.32]\nT01 Border", "(-1.32,-0.76]\nT02 Only", "(-0.76,+0.16]\nT05 Subsidy", ">+0.16"]
    ax.set_xticks(x)
    ax.set_xticklabels(short_b, fontsize=7.4)
    ax.set_ylabel("Completed Net PnL on T00 (USD)")
    ax.set_title("A. Non-Linear RSI x Gann Interaction (Logit Int p=0.036 in T01)")
    ax.legend(loc="lower left", frameon=True, facecolor="white", fontsize=7.8)

    # Panel B: BUY vs SELL x GannAligned across T00, T02, T01, T05
    ax = axes[0, 1]
    sub_d = dr[(dr["Era"] == "Full_2014_2026") & (dr["Gann_M15_Aligned"].isin(["1", "0"])) & (dr["Run"].isin(["T02", "T01", "T05"]))].copy()
    cells = [("BUY", "1", BLUE, "BUY & Gann=1"), ("BUY", "0", "#93c5fd", "BUY & Gann=0"),
             ("SELL", "1", GREEN, "SELL & Gann=1"), ("SELL", "0", "#f87171", "SELL & Gann=0")]
    runs_p = ["T02", "T01", "T05"]
    x = np.arange(len(runs_p))
    w = 0.19
    for idx_c, (d_v, g_v, col, lb) in enumerate(cells):
        vals = [sub_d[(sub_d["Run"] == r) & (sub_d["Direction"] == d_v) & (sub_d["Gann_M15_Aligned"] == g_v)]["Net_USD"].iloc[0] for r in runs_p]
        bars = ax.bar(x + (idx_c - 1.5) * w, vals, w, color=col, label=lb)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width()/2, v + (40 if v >= 0 else -55),
                    fmt_usd(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=7.0, fontweight="bold")
    ax.axhline(0, color="black", lw=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(["T02 (50% BUY)", "T01 (50% BUY)", "T05 (67.3% BUY!)"])
    ax.set_ylabel("Completed Net PnL (USD)")
    ax.set_ylim(-1580, 1580)
    ax.set_title("B. Direction x Gann: T05 Loss in BUY & Gann=1 (-$1,265)")
    ax.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", fontsize=7.4)

    # Panel C: 6-Timeframe Gann Bullish Bias (80.5%-86.4%) & Stop Rates on T01
    ax = axes[1, 0]
    t1_6 = tf6[tf6["Run"] == "T01"].copy()
    x = np.arange(len(t1_6))
    w = 0.35
    ax.bar(x - w/2, t1_6["Aligned_SR_Pct"], w, color=GREEN, alpha=0.88, label="T01 Gann=1 Stop Rate (%)")
    ax.bar(x + w/2, t1_6["Counter_SR_Pct"], w, color=RED, alpha=0.82, label="T01 Gann=0 Stop Rate (%)")
    ax2 = ax.twinx()
    ax2.plot(x, t1_6["Bullish_Prevalence_Pct"], color=AMBER, marker="D", lw=2.3, label="Gann Bullish Prevalence (%)")
    for xi, bp in zip(x, t1_6["Bullish_Prevalence_Pct"]):
        ax2.text(xi, bp + 1.4, f"{bp:.1f}%", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#b45309")
    ax2.set_ylabel("Bullish Prevalence Across 13 Years (%)", color="#b45309")
    ax2.set_ylim(50, 100)
    ax2.spines["top"].set_visible(False)
    ax.set_xticks(x)
    ax.set_xticklabels(t1_6["Timeframe"], fontweight="bold")
    ax.set_ylabel("Completed Stop Rate in T01 (%)")
    ax.set_ylim(0, 2.2)
    ax.set_title("C. 6-TF Gann Audit: 80–86% Code-Induced Bullish Bias (Lines 54884–54897)")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", frameon=True, facecolor="white", fontsize=7.3)

    # Panel D: Entry Filter vs Conditional Confirmation Roles
    ax = axes[1, 1]
    rl_p = rl[rl["Role_Code"] != "R6_Conditional_Rescue_NearT02_GannM15H1"].copy()
    y = np.arange(len(rl_p))[::-1]
    h = 0.36
    ax.barh(y + h/2, rl_p["Dev14_25_Net_USD"], h, color=[GREEN if v > 0 else RED for v in rl_p["Dev14_25_Net_USD"]], label="Dev 2014-2025 Net ($)")
    ax.barh(y - h/2, rl_p["Full_Net_USD"], h, color=[BLUE if v > 0 else "#f97316" for v in rl_p["Full_Net_USD"]], alpha=0.82, label="Full 2014-2026 Net ($)")
    ax.axvline(0, color="black", lw=0.9)
    short_r = [
        "R0: T01 Control [REAL MT5]",
        "R1: T05 Additive B3 [REAL MT5]",
        "R2: Standalone Gann [SIM T00]",
        "R3: Mandatory T01&Gann [SIM T01]",
        "R4a: Cond. Border -1.6 [SIM T01]",
        "R4b: Cond. Border -2.0 [SIM T01]",
        "R5: Cond. HTF H1/H4 [SIM T01]",
    ]
    ax.set_yticks(y)
    ax.set_yticklabels(short_r, fontsize=7.7)
    ax.set_xlabel("Completed Net PnL (USD)")
    ax.set_title("D. Gann Roles: Entry/Mandatory vs Conditional [SIM != MT5]")
    ax.legend(loc="lower left", frameon=True, facecolor="white", fontsize=7.4)

    fig.suptitle("Part 3 — T05 Gann Failure Forensics: Non-Linear Interaction, Code Bullish Bias & 6-TF Comparison",
                 fontsize=11.6, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(CHART_DIR / "fig05_t05_gann_forensics_4panel.png", dpi=300)
    plt.close(fig)


def build_fig06():
    """Fig 6: Parts 4-5 — Pre-Specified Hypothesis Scorecard & Threshold Sensitivity [STATIC SIM ON T01]."""
    exp = pd.read_csv(OUT_ROOT / "FAM_Phase_5_2_Filter_Experiments.csv")
    sens = pd.read_csv(RES_DIR / "04_threshold_sensitivity.csv")

    fig, axes = plt.subplots(1, 2, figsize=(15.2, 5.5), gridspec_kw={"width_ratios": [1.35, 1.0]})

    # Left: Key Hypotheses Scorecard (Control + Representatives of H1..H5)
    ax = axes[0]
    pick = [
        "H0_Control",
        "H5a_DI_NotAll6Against",
        "H4a_CondGann_Borderline16_M15",
        "H4b_CondGann_Borderline20_M15",
        "H4c_CondGann_M5Confirm_Border16",
        "H5b_DI_LE5_AND_H1EMA_GE_m3",
        "H2a_NormATR_M1Regime_GE080",
        "H1c_Struct_TrendAgainst_LE4",
        "H3b_Room_H4_GE2",
        "H3d_Room_H4_GE3",
        "H4_Ref_Mandatory_GannM15",
        "H4d_CondGann_HTFVeto_H1H4",
        "H1d_Struct_NoActiveBOS",
    ]
    sub = exp.set_index("Hyp_ID").reindex(pick).reset_index()
    y = np.arange(len(sub))[::-1]
    h = 0.27
    ax.barh(y + h, sub["Dev14_25_Net_USD"], h, color=BLUE, label="Dev 2014-2025 Net ($)")
    ax.barh(y, sub["Dev14_25_ExTop10_Net"], h, color=AMBER, label="Dev Ex-Top 10 Wins ($)")
    ax.barh(y - h, sub["Holdout_2026_Net_USD"], h, color=GREEN, label="Quarantined 2026 YTD ($)")
    ax.axvline(0, color="black", lw=0.9)
    ax.axvline(364.46, color=NAVY, ls=":", lw=1.1, alpha=0.7)

    ylbls = []
    for _, r in sub.iterrows():
        tag = "[CTRL]" if r["Hyp_ID"] == "H0_Control" else ("[PASS 6/6]" if str(r["Decision"]).startswith("PASS") else "[REJ]")
        ylbls.append(f"{r['Hyp_ID']} {tag}")
    ax.set_yticks(y)
    ax.set_yticklabels(ylbls, fontsize=7.5)
    for tick, (_, r) in zip(ax.get_yticklabels(), sub.iterrows()):
        if str(r["Decision"]).startswith("PASS"):
            tick.set_color(GREEN)
            tick.set_fontweight("bold")
        elif r["Hyp_ID"] == "H0_Control":
            tick.set_color(NAVY)
            tick.set_fontweight("bold")
    ax.set_xlabel("Completed Net PnL (USD)")
    ax.set_title("A. Pre-Specified Hypotheses [STATIC SIM ON T01 — NOT REAL MT5]")
    ax.legend(loc="upper left", frameon=True, facecolor="white", fontsize=7.4)

    # Right: Threshold Perturbation Stability (Plateau vs Cliff Edge)
    ax = axes[1]
    # Normalize each perturbation sweep onto x = [0..1] relative sweep index for visual comparison
    curves = [
        ("H4a_CondGann_Borderline16_M15", GREEN, "o", "H4a CondGann Border (-1.45..-2.00): SMOOTH PLATEAU"),
        ("H5b_DI_LE5_AND_H1EMA_GE_m3",    BLUE,  "s", "H5b DI<=5 & H1EMA (-2.0..-4.0): SMOOTH"),
        ("H3b_Room_H4_GE2",               TEAL,  "^", "H3b RoomAgainst H4 (1.4..3.0): MONOTONIC (Fails WF)"),
        ("H2a_NormATR_M1Regime_GE080",    RED,   "D", "H2a M1_ATRRegime (0.6..1.0): CLIFF-EDGE CRASH!"),
    ]
    for hid, col, mk, lb in curves:
        sc = sens[sens["Hyp_ID"] == hid].reset_index(drop=True)
        xs = np.linspace(0, 100, len(sc))
        ax.plot(xs, sc["Dev14_25_Net_USD"], marker=mk, lw=2.2, color=col, label=lb)
        dy = -75 if hid == "H2a_NormATR_M1Regime_GE080" else (-68 if hid == "H3b_Room_H4_GE2" else 42)
        va = "top" if dy < 0 else "bottom"
        for xi, yi, tv in zip(xs, sc["Dev14_25_Net_USD"], sc["Threshold_Value"]):
            ax.text(xi, yi + dy, str(tv), ha="center", va=va, fontsize=6.9, color=col, fontweight="bold")
    ax.axhline(364.46, color=NAVY, ls="--", lw=1.2, label="H0 Control Dev 2014-2025 (+$364)")
    ax.axhline(0.0, color="black", lw=0.8)
    ax.set_xlabel("Perturbation Sweep Position (Looser -> Stricter, %)")
    ax.set_ylabel("Dev 2014-2025 Static Net PnL (USD)")
    ax.set_ylim(-380, 1580)
    ax.set_title("B. Threshold Perturbation Stress Test (Plateau vs Cliff-Edge)")
    ax.legend(loc="lower left", frameon=True, facecolor="white", fontsize=7.1)

    fig.suptitle("Parts 4 & 5 — Hypothesis Experiments & Sensitivity [STATIC SUBSET SIMULATION — NOT REAL MT5 | ZERO LIVE APPROVAL]",
                 fontsize=11.0, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig06_hypothesis_experiments_and_sensitivity.png", dpi=300)
    plt.close(fig)


def build_fig07():
    """Fig 7: Part 5 — True Nested Walk-Forward OOS (2019-2025) & 4-Era Sub-Period Matrix."""
    wf = pd.read_csv(OUT_ROOT / "FAM_Phase_5_2_WalkForward.csv")
    sp = pd.read_csv(RES_DIR / "04_subperiod_matrix.csv")

    fig, axes = plt.subplots(1, 2, figsize=(15.0, 4.9), gridspec_kw={"width_ratios": [1.15, 1.15]})

    # Left: Nested Walk-Forward Cumulative OOS PnL (2019-2025)
    ax = axes[0]
    wf_y = wf[wf["WF_Type"] == "NESTED_OUTER_OOS"].copy()
    wf_y["Outer_Test_Year"] = wf_y["Outer_Test_Year"].astype(int)
    fams = [
        ("H0_Control",         NAVY,  "o", "-",  "H0 Control (Real MT5 T01: +$1,317)"),
        ("H5_DI_EMA200",       GREEN, "s", "-",  "H5 DI+EMA200 Nested WF (+$1,722, 7 stops)"),
        ("H4_ConditionalGann", BLUE,  "^", "-",  "H4 Cond. Gann Nested WF (+$1,640, 10 stops)"),
        ("H3_RoomAgainstATR",  RED,   "d", "--", "H3 RoomAgainstATR Nested WF (+$771, FAILED)"),
    ]
    for fam, col, mk, ls, lb in fams:
        sub = wf_y[wf_y["Family"] == fam].sort_values("Outer_Test_Year")
        cum = np.cumsum(sub["OOS_Test_Net_USD"].values)
        ax.plot(sub["Outer_Test_Year"], cum, marker=mk, lw=2.3, ls=ls, color=col, label=lb)
        ax.text(sub["Outer_Test_Year"].iloc[-1] + 0.08, cum[-1], fmt_usd(cum[-1]),
                va="center", fontsize=7.6, fontweight="bold", color=col)
    ax.axhline(0, color="black", lw=0.8)
    ax.text(2019.05, 1950, "Note: H1_MarketStructure & H2_NormalizedATR\nfell back 7/7 years to H0_Control on Inner Val!",
            fontsize=7.6, bbox=dict(boxstyle="round,pad=0.35", facecolor="#fef3c7", edgecolor=AMBER))
    ax.set_xlim(2018.8, 2025.85)
    ax.set_ylim(0, 2320)
    ax.set_xlabel("Unseen Outer Test Year (Inner Train -> 2Y Inner Val -> 1Y Outer OOS)")
    ax.set_ylabel("Cumulative Nested OOS Net PnL (USD)")
    ax.set_title("A. True Nested Walk-Forward OOS (2019–2025, Zero 2026 Leakage)")
    ax.legend(loc="lower right", frameon=True, facecolor="white", fontsize=7.4)

    # Right: 4-Era Sub-Period Expectancy Heatmap (2014-2018, 2019-2022, 2023-2025, Quarantined 2026)
    ax = axes[1]
    pick = [
        "H0_Control",
        "H5a_DI_NotAll6Against",
        "H4a_CondGann_Borderline16_M15",
        "H4b_CondGann_Borderline20_M15",
        "H4c_CondGann_M5Confirm_Border16",
        "H1c_Struct_TrendAgainst_LE4",
        "H2a_NormATR_M1Regime_GE080",
        "H3b_Room_H4_GE2",
        "H4_Ref_Mandatory_GannM15",
    ]
    eras = ["Era1_2014_2018", "Era2_2019_2022", "Era3_2023_2025", "Holdout_2026_YTD"]
    piv_net = sp[sp["Hyp_ID"].isin(pick)].pivot(index="Hyp_ID", columns="Period", values="Net_USD").reindex(pick)[eras]
    piv_exp = sp[sp["Hyp_ID"].isin(pick)].pivot(index="Hyp_ID", columns="Period", values="Exp_USD").reindex(pick)[eras]

    im = ax.imshow(piv_exp.values, cmap="RdYlGn", vmin=-2.0, vmax=3.0, aspect="auto")
    ax.set_xticks(np.arange(len(eras)))
    ax.set_xticklabels(["2014–2018\n(Dev Era 1)", "2019–2022\n(Dev Era 2)", "2023–2025\n(Dev Era 3)", "2026 YTD\n(Quarantined)"], fontsize=8.0)
    ax.set_yticks(np.arange(len(pick)))
    ax.set_yticklabels(pick, fontsize=7.6)
    for i in range(len(pick)):
        for j in range(len(eras)):
            nv = piv_net.values[i, j]
            ev = piv_exp.values[i, j]
            tc = "white" if (ev < -1.1 or ev > 2.2) else "#111827"
            ax.text(j, i, f"{fmt_usd(nv)}\n({fmt_usd(ev, dec=2)}/t)", ha="center", va="center",
                    fontsize=7.2, fontweight="bold", color=tc)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Expectancy ($ / completed trade)", fontsize=7.8)
    ax.grid(False)
    ax.set_title("B. Sub-Period Net & Expectancy Matrix [STATIC SIM ON T01]")

    fig.suptitle("Part 5 — Nested Walk-Forward & Chronological Era Stability (Zero Live Approval | MT5 Retest Mandatory)",
                 fontsize=11.1, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHART_DIR / "fig07_nested_walkforward_and_subperiods.png", dpi=300)
    plt.close(fig)


def style_sheet(ws, df: pd.DataFrame, title: str, subtitle: str = ""):
    hdr_fill = PatternFill("solid", fgColor="16324F")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=12, bold=True, color="16324F")
    sub_font = Font(name="Calibri", size=9.5, italic=True, color="475569")
    zebra = PatternFill("solid", fgColor="F8FAFC")
    pass_fill = PatternFill("solid", fgColor="DCFCE7")
    rej_fill = PatternFill("solid", fgColor="FEE2E2")
    thin = Side(style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws["A1"] = title
    ws["A1"].font = title_font
    row_start = 3
    if subtitle:
        ws["A2"] = subtitle
        ws["A2"].font = sub_font
        row_start = 4

    for c_idx, col_name in enumerate(df.columns, 1):
        cell = ws.cell(row=row_start, column=c_idx, value=str(col_name))
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = bdr

    for r_i, row in enumerate(df.itertuples(index=False), row_start + 1):
        is_pass = any(isinstance(v, str) and v.startswith("PASS_") for v in row)
        is_rej = any(isinstance(v, str) and v == "REJECTED" for v in row)
        for c_idx, val in enumerate(row, 1):
            if isinstance(val, (np.floating, float)) and (np.isnan(val) or np.isinf(val)):
                val = None
            elif isinstance(val, (np.integer,)):
                val = int(val)
            elif isinstance(val, (np.bool_,)):
                val = bool(val)
            cell = ws.cell(row=r_i, column=c_idx, value=val)
            cell.font = Font(name="Calibri", size=9.5)
            cell.border = bdr
            if is_pass:
                cell.fill = pass_fill
            elif is_rej and c_idx == len(df.columns):
                cell.fill = rej_fill
            elif (r_i - row_start) % 2 == 0:
                cell.fill = zebra
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    ws.freeze_panes = ws.cell(row=row_start + 1, column=2)
    ws.auto_filter.ref = f"A{row_start}:{get_column_letter(len(df.columns))}{row_start + len(df)}"
    for c_idx, col_name in enumerate(df.columns, 1):
        max_len = max([len(str(col_name))] + [len(str(x)) for x in df.iloc[:200, c_idx - 1].tolist()])
        ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 3, 11), 44)


def build_excel():
    print("[Excel] Building 14-sheet FAM_Phase_5_2_Feature_Analysis.xlsx...")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    sheets = [
        ("01_Stat_Correction_MBB",
         pd.read_csv(OUT_ROOT / "FAM_Phase_5_2_Statistical_Correction.csv"),
         "FAM Phase 5.2 — Part 1: Corrected Statistical Inference (Paired MBB L=1,3,6,12m + Confirmatory vs Exploratory)",
         "Replaces invalid unpaired Fisher/Holm from Phase 5.1 (non-destructive). Seed=20260502, B=10,000, 152 calendar months."),
        ("01b_Phase51_Erratum",
         pd.read_csv(RES_DIR / "01_phase51_erratum_table.csv"),
         "Non-Destructive Erratum Addendum for Phase 5.1 Statistical Claims",
         "Zero modifications made to any Phase 5.1 file."),
        ("01c_SignalID_Taxonomy",
         pd.read_csv(RES_DIR / "01_signalid_paired_taxonomy.csv"),
         "7,637-SignalID Paired Status Classification, Outcome Concordance & Concurrency-Freed Coupling",
         "Shared SignalIDs show 0 discordant events across all 6 pairs (93.9%-98.4% overlap)."),
        ("01d_ACF_SingleRun_CI",
         pd.concat([
             pd.read_csv(RES_DIR / "01_autocorrelation_and_dependence.csv").assign(Section="Monthly_ACF"),
             pd.read_csv(RES_DIR / "01_single_run_mbb_cis.csv").assign(Section="SingleRun_MBB_CI"),
         ], ignore_index=True),
         "Monthly Temporal Autocorrelation (Lags 1-12) & Single-Run MBB 95% CIs (L=1,3,6,12m)",
         "Demonstrates strong multi-month volatility & stop autocorrelation and widens single-run PF CIs across L=3,6,12m."),
        ("02a_T01_RSI_Slope_6TF",
         pd.concat([
             pd.read_csv(RES_DIR / "02_t01_rsi_slope_bins.csv").assign(Table="RSI_M5_Slope5_Bins"),
             pd.read_csv(RES_DIR / "02_t01_rsi_6tf_audit.csv").assign(Table="RSI_6TF_Audit"),
         ], ignore_index=True),
         "Part 2.1 & 2.2 — T01 RSI_M5_Slope5 Distribution & Six-Timeframe RSI (M1..H4) Audit",
         "All multi-TF RSI slopes & extremities are properly direction-signed."),
        ("02b_T01_Pivot_ATR_Audit",
         pd.concat([
             pd.read_csv(RES_DIR / "02_t01_pivot_geometry_audit.csv").assign(Table="Pivot_Geometry"),
             pd.read_csv(RES_DIR / "02_t01_atr_and_distances_audit.csv").assign(Table="ATR_and_Distances"),
         ], ignore_index=True),
         "Part 2.3 & 2.4 — T01 Pivot Quality, Divergence Geometry (RX 100% + DC Matched) & Normalized ATR",
         "Includes scale-invariant M1..H4 ATRRegime, M1/H1 ATR ratio, and SpreadToLadderD."),
        ("02c_T01_Step45_Anatomy",
         pd.read_csv(RES_DIR / "02_t01_step4_step5_anatomy.csv"),
         "Part 2.5 — Conditions Entering Step 4/5 & Inside Step 4-5 STOP vs TP Drivers (Real MT5 T01)",
         "Separates reaching Step 4-5 from turning into a -$300 STOP once inside Step 4-5."),
        ("02d_T01_RejHealthy_AdmLose",
         pd.concat([
             pd.read_csv(RES_DIR / "02_t01_rejected_healthy_cohorts.csv"),
             pd.read_csv(RES_DIR / "02_t01_admitted_losing_cohorts.csv"),
         ], ignore_index=True),
         "Part 2.6 & 2.7 — Healthy Cohorts Rejected by T01 (T00\\T01) & Losing Pockets Still Entering T01",
         "Dual-period audit (Dev 2014-2025 vs Full 2014-2026)."),
        ("03a_T05_Gann_Ind_NonLin",
         pd.concat([
             pd.read_csv(RES_DIR / "03_gann_independent_4runs.csv").assign(Table="Independent_4Runs"),
             pd.read_csv(RES_DIR / "03_rsi_gann_nonlinear_interaction.csv").assign(Table="RSI_x_Gann_2D_Grid"),
         ], ignore_index=True),
         "Part 3.1 & 3.2 — Independent Gann Audit & Non-Linear RSI x Gann Interaction Surface",
         "Reveals T05's -$2,975 B3 subsidy zone (-0.76..+0.16) and significant Logit/OLS interaction inside T01 (p=0.036/0.042)."),
        ("03b_T05_Gann_ATR_Dir_6TF",
         pd.concat([
             pd.read_csv(RES_DIR / "03_gann_6tf_complete_audit.csv").assign(Table="Gann_6TF_Audit"),
             pd.read_csv(RES_DIR / "03_gann_role_entry_vs_confirmation.csv").assign(Table="Gann_Architectural_Roles"),
             pd.read_csv(RES_DIR / "03_gann_secular_bull_bias_by_era.csv").assign(Table="Secular_Bull_Bias"),
         ], ignore_index=True),
         "Part 3.3–3.6 — Six-Timeframe Gann Audit, Code-Induced 80-86% Bullish Bias & Entry vs Confirmation Roles",
         "Root-cause verified in FAM_Research_5_0_Fix1.mq5 lines 54884-54897 (read-only). Offline roles labeled STATIC_SIM."),
        ("04a_Filter_Experiments_25",
         pd.read_csv(OUT_ROOT / "FAM_Phase_5_2_Filter_Experiments.csv"),
         "Part 4 & 5 — All 25 Pre-Specified Hypotheses Scorecard [STATIC SIM ON T01 — NOT REAL MT5]",
         "Strict 6-gate anti-overfitting protocol on Dev 2014-2025 + Quarantined 2026. ZERO LIVE APPROVAL."),
        ("04b_Nested_WalkForward",
         pd.read_csv(OUT_ROOT / "FAM_Phase_5_2_WalkForward.csv"),
         "Part 5 — True Nested Walk-Forward (Inner Train -> 2Y Inner Val -> Outer OOS 2019-2025)",
         "Zero 2026 leakage. Fallbacks to H0_Control logged explicitly. [STATIC SIM ON T01 — NOT REAL MT5]."),
        ("04c_Threshold_Sensitivity",
         pd.read_csv(RES_DIR / "04_threshold_sensitivity.csv"),
         "Part 5 — Threshold Sensitivity Perturbation Stress Tests (±10%..±30%)",
         "Separates smooth plateaus (H4a, H5b) from cliff-edge overfitting (H2a M1_ATRRegime). [STATIC SIM]."),
        ("04d_SubPeriods_Annual_Rej",
         pd.concat([
             pd.read_csv(RES_DIR / "04_subperiod_matrix.csv").assign(Table="SubPeriod_Matrix"),
             pd.read_csv(RES_DIR / "04_rejected_hypotheses_register.csv").assign(Table="Rejected_Register"),
         ], ignore_index=True),
         "Part 5 — Chronological Sub-Periods (2014-18, 2019-22, 2023-25, 2026) & Complete Rejected Hypotheses Register",
         "All 20 rejected hypotheses documented transparently with exact failed gates."),
    ]

    for sname, df, title, sub in sheets:
        ws = wb.create_sheet(title=sname[:31])
        style_sheet(ws, df, title, sub)

    # Also add a clean Annual 2014-2026 pivot sheet for Control + Top Candidates!
    ann = pd.read_csv(RES_DIR / "04_annual_performance_all_hypotheses.csv")
    key_h = ["H0_Control", "H5a_DI_NotAll6Against", "H4a_CondGann_Borderline16_M15",
             "H4b_CondGann_Borderline20_M15", "H4c_CondGann_M5Confirm_Border16",
             "H1c_Struct_TrendAgainst_LE4", "H2a_NormATR_M1Regime_GE080", "H3b_Room_H4_GE2", "H4_Ref_Mandatory_GannM15"]
    piv = ann[ann["Hyp_ID"].isin(key_h)].pivot(index=["Year", "Period_Role"], columns="Hyp_ID", values="Net_USD")[key_h].reset_index()
    ws_a = wb.create_sheet(title="04e_Annual_2014_2026_Net")
    style_sheet(ws_a, piv, "Part 5 — Annual Net PnL (2014-2026) Across Control & Key Hypotheses [STATIC SIM ON T01]",
                "2026 YTD is quarantined single-shot holdout; 2014-2025 is development universe.")

    out_xlsx = OUT_ROOT / "FAM_Phase_5_2_Feature_Analysis.xlsx"
    wb.save(out_xlsx)
    print(f"[Excel] Saved {out_xlsx.name} ({out_xlsx.stat().st_size:,} B, {len(wb.sheetnames)} sheets)")


if __name__ == "__main__":
    print("[Charts] Generating 7 publication-grade 300-DPI charts...")
    build_fig01()
    build_fig02()
    build_fig03()
    build_fig04()
    build_fig05()
    build_fig06()
    build_fig07()
    build_excel()
    print("[DONE] Script 05 finished cleanly.")
