#!/usr/bin/env python3
"""
FAM Phase 4.3-V — Script 05:
Builds ALL remaining mandatory Phase 4.3-V deliverables:
  - 5 Publication-Grade Adversarial Verification Charts (charts/v_fig01..v_fig05)
  - FAM_Phase_4_3V_Model_Comparison.xlsx (10 formatted sheets)
  - FAM_Phase_5_Research_Backtest_Specification_FA.md (MQL5-ready spec; ZERO .mq5 edits!)
  - FAM_Phase_4_3V_Final_Verification_FA.md
  - FAM_Phase_4_3V_Final_Verification_FA.pdf (Persian RTL publication PDF)
  - run_all.sh + FAM_Phase_4_3V_SHA256_Manifest.csv
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdf_rtl_utils import (
    A4, AMBER, AMBER_BG, GREEN, GREEN_BG, NAVY, RED, RED_BG, TEAL,
    Image, PageBreak, SimpleDocTemplate, Spacer,
    add_page_footer, make_callout, make_styled_table, make_styles, mm, p_fa,
)

ROOT = Path("/home/user/FAM")
OUT_ROOT = ROOT / "reports" / "phase_4_3v_final_verification"
RES_DIR = OUT_ROOT / "results"
CHART_DIR = OUT_ROOT / "charts"
RAW_ROOT = Path("/tmp/fam_p43_raw")


# ==============================================================================
# 1. FIVE ADVERSARIAL VERIFICATION CHARTS
# ==============================================================================
def build_charts(d: dict[str, pd.DataFrame]) -> list[Path]:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "text.parse_math": False,
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.85,
    })
    out = []

    # --- V-FIG 01: Mission 1 Pivot Identity Confidence & 226 Other-Scale Audit ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.5))
    fig.patch.set_facecolor("white")

    lvls = [
        "L1: Raw Tick\n(2014 Bid)",
        "L2A: Common+\nDC MINOR",
        "L2B: Common+\nOther-Scale",
        "L3: Common\nOrigin Only",
    ]
    cnts = [138, 3569, 218, 2416]
    cols = ["#15803D", "#0D6E6E", "#2563EB", "#D97706"]
    bars = ax1.bar(lvls, cnts, color=cols, width=0.55, edgecolor="#1E293B", lw=0.7)
    for b, c in zip(bars, cnts):
        ax1.text(b.get_x() + b.get_width() / 2, c + 70, f"{c:,}\n({100*c/6341:.1f}%)", ha="center", va="bottom", fontsize=8.0, fontweight="bold")
    ax1.tick_params(axis="x", labelsize=7.8)
    ax1.set_ylim(0, 4250)
    ax1.set_ylabel("Number of Executed Setups (Total = 6,341)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Pivot Identity Confidence Hierarchy (Independent vs Common-Origin)\n100% RX==Journal==R33 Common-Origin | 138/138 Raw Tick Verified", fontsize=9.0, fontweight="bold", color="#0F2942")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    # Right: Breakdown of 226 Other-Scale & 2,462 vs 2,461 Tier-B Resolution
    cats = ["Tier-A MINOR\n(Closed)", "Tier-A Other-Scale\n(91.6% MINOR LC=0)", "Tier-B Closed\n(2,410 TP + 51 STOP)", "Tier-B Open StopOut\n(SetupID=6341)"]
    vals = [3653, 226, 2461, 1]
    c2 = ["#0D6E6E", "#2563EB", "#B91C1C", "#7C3AED"]
    b2 = ax2.barh(cats[::-1], vals[::-1], color=c2[::-1], height=0.52, edgecolor="#1E293B", lw=0.7)
    for b, v in zip(b2, vals[::-1]):
        ax2.text(v + 55, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", ha="left", fontsize=8.4, fontweight="bold")
    ax2.set_xlim(0, 4450)
    ax2.set_xlabel("Executed Setups", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Exact Resolution of 2,462 vs 2,461 Tier-B & 226 Other-Scale\n2,461 Closed + 1 BROKER_STOP_OUT (S6341) = 2,462 Total Tier-B", fontsize=9.0, fontweight="bold", color="#0F2942")
    ax2.grid(axis="x", linestyle="--", alpha=0.4)
    ax2.text(0.46, 0.04, "226 Other-Scale Proof: 100% MINOR;\n207/226 (91.6%) Minor_LineClear=0,\nMAJOR/MID matched exact 3 candles.",
             transform=ax2.transAxes, fontsize=7.0, color="#1E3A8A",
             bbox=dict(boxstyle="round,pad=0.28", facecolor="#EFF6FF", edgecolor="#93C5FD"))

    plt.tight_layout()
    p1 = CHART_DIR / "v_fig01_exact_signal_identity_and_tiers.png"
    fig.savefig(p1, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out.append(p1)

    # --- V-FIG 02: Mission 2 M5 RSI Slope Economic Anatomy & Mechanism Decomposition ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.6))
    fig.patch.set_facecolor("white")

    an = d["m5_anat"]
    an_all = an[(an["Side"] == "ALL") & (an["SlopeRegime"] != "ALL")].copy()
    x_lbl = ["<= -1.5\nFresh Flush\n(n=1,595)", "-1.5..-0.5\nMod. Dip\n(n=2,201)", "-0.5..0.0\nFlat/Stall\n(n=1,091)", "0.0..+1.0\nBounced\n(n=1,153)", "> +1.0\nLate Chase\n(n=300)"]
    sr = an_all["StopRate_Pct"].to_numpy(float)
    pn = an_all["NetPnL_USD"].to_numpy(float) / 1000.0
    c_sr = ["#15803D", "#0D6E6E", "#D97706", "#B91C1C", "#991B1B"]
    b1 = ax1.bar(x_lbl, sr, color=c_sr, width=0.55, edgecolor="#1E293B", lw=0.7)
    ax1.axhline(1.656, color="#334155", linestyle="--", lw=1.1, label="Closed Mean Stop Rate (1.66%)")
    for b, v, pval in zip(b1, sr, pn):
        ax1.text(b.get_x() + b.get_width() / 2, v + 0.08, f"{v:.2f}%\n(${pval:+.1f}k)", ha="center", va="bottom", fontsize=7.6, fontweight="bold")
    ax1.set_ylim(0, 3.15)
    ax1.set_ylabel("Closed ACCOUNT_STOP Rate (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. M5_Dir_RSISlope5 Economic Anatomy (n=6,340)\nFresh Counter-Trend Flush (0.88%) vs Already-Bounced (2.43%)", fontsize=9.1, fontweight="bold", color="#0F2942")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.legend(loc="upper left", fontsize=7.8)

    # Right: Mechanism Decomposition AUC + 95% CI
    mc = d["m5_mech"].copy()
    mc_lbls = [
        "Full Signed Linear\nM5_Dir_RSISlope5",
        "Negative Half\nmin(Slope, 0)",
        "Positive Half\nmax(Slope, 0)",
        "Binary Reversal\n(Slope > 0)",
        "Extreme Reversal\n(Slope>0 & RSI<50)",
        "RSI Level Only\nM5_Dir_RSI",
        "Speed Magnitude\n|M5_RSISlope5|",
    ]
    aucs = [float(x) for x in mc["ROC_AUC"]]
    order_m = [0, 2, 1, 3, 6, 5, 4]
    y_m = np.arange(len(order_m))[::-1]
    for i, idx in enumerate(order_m):
        r = mc.iloc[idx]
        lo, hi = [float(z) for z in r["AUC_CI95"].strip("[]").split(",")]
        v = float(r["ROC_AUC"])
        col = "#15803D" if v >= 0.60 else ("#D97706" if v >= 0.53 else "#B91C1C")
        ax2.errorbar(v, y_m[i], xerr=[[v - lo], [hi - v]], fmt="o", color=col, ecolor=col, elinewidth=1.6, capsize=3.5, markersize=6.5)
        ax2.text(hi + 0.008, y_m[i], f"{v:.3f}", va="center", fontsize=7.8, fontweight="bold", color=col)
    ax2.axvline(0.50, color="#334155", linestyle="--", lw=1.0)
    ax2.set_yticks(y_m)
    ax2.set_yticklabels(mc_lbls, fontsize=7.8)
    ax2.set_xlim(0.34, 0.72)
    ax2.set_xlabel("ROC-AUC on ACCOUNT_STOP (95% Bootstrap CI)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Mechanism Decomposition (Piecewise LRT p=0.296 -> Linear)\nDriven by Negative-Half Slope Gradient, NOT Level or Speed", fontsize=9.1, fontweight="bold", color="#0F2942")
    ax2.grid(axis="x", linestyle="--", alpha=0.4)

    plt.tight_layout()
    p2 = CHART_DIR / "v_fig02_m5_rsi_anatomy_and_mechanism.png"
    fig.savefig(p2, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out.append(p2)

    # --- V-FIG 03: Mission 3 Gann M15 Stratified Stability & 2x2 RSI x Gann Interaction ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.5))
    fig.patch.set_facecolor("white")

    gt = d["gann_strat"]
    slices = ["ALL_6341", "Side_BUY", "Side_SELL", "Era1_2014_2019", "Era2_2020_2026"]
    s_lbls = ["All\n(6,341)", "BUY\n(80% Al.)", "SELL\n(17% Al.)", "2014–19\nEra 1", "2020–26\nEra 2"]
    al1 = [float(gt[(gt["Slice"] == s) & (gt["Gann_M15_Aligned"] == 1)]["StopRate_Pct"].iloc[0]) for s in slices]
    al0 = [float(gt[(gt["Slice"] == s) & (gt["Gann_M15_Aligned"] == 0)]["StopRate_Pct"].iloc[0]) for s in slices]
    xs = np.arange(len(slices))
    w = 0.35
    b_1 = ax1.bar(xs - w / 2, al1, width=w, color="#0D6E6E", label="Gann M15 Aligned = 1 (n=2,990)")
    b_0 = ax1.bar(xs + w / 2, al0, width=w, color="#B91C1C", label="Gann M15 Not Aligned = 0 (n=3,351)")
    for bg in [b_1, b_0]:
        for b in bg:
            ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.05, f"{b.get_height():.2f}%", ha="center", va="bottom", fontsize=7.4, fontweight="bold")
    ax1.set_xticks(xs)
    ax1.set_xticklabels(s_lbls, fontsize=8.2)
    ax1.set_ylim(0, 3.05)
    ax1.set_ylabel("ACCOUNT_STOP Rate (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Gann M15 1200-Bar Donchian Rule Across BUY/SELL & Eras\nConsistent Direction (9/13 yrs) — BUT 83% SELL Asymmetry!", fontsize=9.1, fontweight="bold", color="#0F2942")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.legend(loc="upper left", fontsize=7.5)

    # Right: 2x2 Interaction (M5_Dir_RSISlope5 <=0 vs >0) x (Gann M15 = 1 vs 0)
    ix = d["rsi_gann_2x2"]
    cells = [
        ("RSI<=0 &\nGann=1\n(n=2,343)", 0, 1.0, "#15803D"),
        ("RSI<=0 &\nGann=0\n(n=2,544)", 0, 0.0, "#D97706"),
        ("RSI>0 &\nGann=1\n(n=646)", 1, 1.0, "#EA580C"),
        ("RSI>0 &\nGann=0\n(n=807)", 1, 0.0, "#B91C1C"),
    ]
    c_lbls = [c[0] for c in cells]
    c_sr = [float(ix[(ix["RSI_SlopePos"] == c[1]) & (ix["Gann_M15_FanDir_Aligned"] == c[2])]["StopRate_Pct"].iloc[0]) for c in cells]
    c_r4 = [float(ix[(ix["RSI_SlopePos"] == c[1]) & (ix["Gann_M15_FanDir_Aligned"] == c[2])]["Reach4_Pct"].iloc[0]) for c in cells]
    c_col = [c[3] for c in cells]
    bx = ax2.bar(c_lbls, c_sr, color=c_col, width=0.52, edgecolor="#1E293B", lw=0.7)
    for b, sr_v, r4_v in zip(bx, c_sr, c_r4):
        ax2.text(b.get_x() + b.get_width() / 2, sr_v + 0.07, f"{sr_v:.2f}%\n(Step4: {r4_v:.1f}%)", ha="center", va="bottom", fontsize=7.7, fontweight="bold")
    ax2.set_ylim(0, 3.25)
    ax2.set_ylabel("ACCOUNT_STOP Rate (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Orthogonal 2x2 Risk Stratification (r = -0.023)\n2.65x Stop-Rate Spread: 0.98% (Best) -> 2.60% (Worst)", fontsize=9.1, fontweight="bold", color="#0F2942")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    p3 = CHART_DIR / "v_fig03_gann_m15_forensics_and_2x2.png"
    fig.savefig(p3, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out.append(p3)

    # --- V-FIG 04: Mission 4 Proof of ATR & Margin Stress Account-State Confounding ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.7))
    fig.patch.set_facecolor("white")

    mc4 = d["margin_conf"].set_index("Variable")
    v_show = ["M1_ATR_USD", "ATR_Over_Price_Pct", "D_Over_Price_Pct", "GoldPrice", "BalanceBeforeEntry", "M5_Dir_RSISlope5", "Gann_M15_FanDir_Aligned"]
    v_lbls = ["M1_ATR ($)", "ATR/Price (%)", "D/Price (%)", "GoldPrice ($)", "Balance (inv)", "M5_RSISlope5", "Gann_M15 (inv)"]
    # Convert inverse predictors (Balance, Gann) to unsigned AUC (>0.50) for honest magnitude comparison!
    def u_auc(v):
        return max(float(v), 1.0 - float(v)) if pd.notna(v) else np.nan

    m500_full = [u_auc(mc4.at[k, "AUC_MarginStress_lt500_Full"]) for k in v_show]
    m2k_wy = [u_auc(mc4.at[k, "AUC_MarginStress_lt2000_WithinYear"]) for k in v_show]
    x4 = np.arange(len(v_show))
    w = 0.36
    b1 = ax1.bar(x4 - w / 2, m500_full, width=w, color="#B91C1C", alpha=0.88, label="Raw MarginStress <500% (Confounded, n=7 in Jan 2026)")
    b2 = ax1.bar(x4 + w / 2, m2k_wy, width=w, color="#0D6E6E", alpha=0.90, label="Within-Year MarginStress <2000% (Decoupled)")
    ax1.axhline(0.50, color="#334155", linestyle="--", lw=1.0)
    for b in b1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.015, f"{b.get_height():.2f}", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color="#7F1D1D")
    for b in b2:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.015, f"{b.get_height():.2f}", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color="#0F2942")
    ax1.set_xticks(x4)
    ax1.set_xticklabels(v_lbls, fontsize=7.6, rotation=18, ha="right")
    ax1.set_ylim(0.45, 1.10)
    ax1.set_ylabel("Unsigned ROC-AUC Strength", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. MarginStress Confounding Exposed (AUC 0.969 -> 0.538!)\nAll 7 <500% Events Happened in Final 13 Days (Bal <$909)", fontsize=9.0, fontweight="bold", color="#0F2942")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.legend(loc="upper right", fontsize=7.0)

    # Right: ACCOUNT_STOP Full vs Within-Year Stratified AUC (Regime Confounding vs Invariant Signal!)
    st_full = [u_auc(mc4.at[k, "AUC_ACCOUNT_STOP_Full"]) for k in v_show]
    st_wy = [u_auc(mc4.at[k, "AUC_ACCOUNT_STOP_WithinYear"]) for k in v_show]
    b3 = ax2.bar(x4 - w / 2, st_full, width=w, color="#64748B", alpha=0.85, label="Full 12-Yr Unadjusted ACCOUNT_STOP AUC")
    b4 = ax2.bar(x4 + w / 2, st_wy, width=w, color="#2563EB", alpha=0.90, label="Within-Year Stratified AUC (Removes Secular Trend)")
    ax2.axhline(0.50, color="#334155", linestyle="--", lw=1.0)
    for b in b3:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.004, f"{b.get_height():.3f}", ha="center", va="bottom", fontsize=6.7, color="#334155")
    for b in b4:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.004, f"{b.get_height():.3f}", ha="center", va="bottom", fontsize=6.8, fontweight="bold", color="#1E3A8A")
    ax2.set_xticks(x4)
    ax2.set_xticklabels(v_lbls, fontsize=7.6, rotation=18, ha="right")
    ax2.set_ylim(0.48, 0.66)
    ax2.set_ylabel("Unsigned ACCOUNT_STOP ROC-AUC", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_title("B. ACCOUNT_STOP: Secular Decay vs Regime-Invariant Signal\nATR Drops 0.616->0.552 | M5_RSISlope5 Holds 0.607->0.599!", fontsize=9.0, fontweight="bold", color="#0F2942")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.legend(loc="upper right", fontsize=7.2)

    plt.tight_layout()
    p4 = CHART_DIR / "v_fig04_atr_margin_confounding_proof.png"
    fig.savefig(p4, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out.append(p4)

    # --- V-FIG 05: Mission 6 Strict OOS Retention Curves (B0..B5, Train-Only Cutoffs) ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.7))
    fig.patch.set_facecolor("white")

    rt = d["retention"]
    b0_fr = float(rt[rt["Model"] == "B0_Baseline_NoFilter"]["TotalFailRate_Pct"].iloc[0])
    b0_r4 = float(rt[rt["Model"] == "B0_Baseline_NoFilter"]["ReachStep4_Pct"].iloc[0])

    m_styles = [
        ("B1_RSI_M5", "B1: M5 RSI (GO — 5/5 folds)", "#0D6E6E", "o", "-"),
        ("B3_RSI_Plus_Gann", "B3: RSI + Gann M15 (GO — Best 70-80%)", "#2563EB", "s", "-"),
        ("B4_RSI_Gann_NormATR", "B4: +NormATR (CONDITIONAL GO)", "#7C3AED", "^", "--"),
        ("B5_RSI_Gann_M1EMA200", "B5: +M1 EMA200 (NO-GO — Dilutes B3)", "#D97706", "d", ":"),
    ]
    for mk, ml, col, mkr, ls in m_styles:
        sub = rt[rt["Model"] == mk].sort_values("Target_Retention_Pct")
        ax1.plot(sub["Target_Retention_Pct"], sub["TotalFailRate_Pct"], label=ml, color=col, marker=mkr, linestyle=ls, lw=2.0, markersize=6)
        ax2.plot(sub["Target_Retention_Pct"], sub["ReachStep4_Pct"], label=ml, color=col, marker=mkr, linestyle=ls, lw=2.0, markersize=6)

    # Plot B2 natural operating point as standalone X marker!
    b2_50 = rt[(rt["Model"] == "B2_Gann_M15") & (rt["Target_Retention_Pct"] == 50)].iloc[0]
    ax1.scatter([b2_50["Actual_Retention_Pct"]], [b2_50["TotalFailRate_Pct"]], color="#DC2626", marker="X", s=85, zorder=6, label="B2: Gann Only (NO-GO — Binary 46.3%)")
    ax2.scatter([b2_50["Actual_Retention_Pct"]], [b2_50["ReachStep4_Pct"]], color="#DC2626", marker="X", s=85, zorder=6, label="B2: Gann Only (Binary 46.3%)")

    ax1.axhline(b0_fr, color="#334155", linestyle="--", lw=1.1, label=f"B0 Baseline Fail Rate ({b0_fr:.2f}%)")
    ax2.axhline(b0_r4, color="#334155", linestyle="--", lw=1.1, label=f"B0 Baseline ReachStep4 ({b0_r4:.2f}%)")

    ax1.set_xticks([30, 50, 70, 80, 90, 95])
    ax2.set_xticks([30, 50, 70, 80, 90, 95])
    ax1.set_xlabel("Train-Only Target Signal Retention (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_xlabel("Train-Only Target Signal Retention (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_ylabel("Strict OOS Total Failure Rate (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_ylabel("Strict OOS ReachStep4 Rate (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Strict OOS Failure Rate vs Retention (2018–2026)\nTrain-Only Cutoffs | Historical Subset != MT5 Backtest", fontsize=9.0, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Strict OOS Heavy-Step Exposure (ReachStep4 %)\nB3 Consistently Achieves Lowest Step-4 Exposure (70–80%)", fontsize=9.0, fontweight="bold", color="#0F2942")
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(loc="lower right", fontsize=6.9, framealpha=0.92)
    ax2.legend(loc="lower right", fontsize=6.9, framealpha=0.92)

    plt.tight_layout()
    p5 = CHART_DIR / "v_fig05_oos_retention_b0_b5_curves.png"
    fig.savefig(p5, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out.append(p5)

    print(f"[05] Generated 5 verification charts: {[p.name for p in out]}")
    return out


# ==============================================================================
# 2. DELIVERABLE: FAM_Phase_4_3V_Model_Comparison.xlsx (10 FORMATTED SHEETS)
# ==============================================================================
def build_excel(xlsx_path: Path, d: dict[str, pd.DataFrame]) -> None:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    hdr_fill = PatternFill("solid", fgColor="0F2942")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    alt_fill = PatternFill("solid", fgColor="F1F5F9")
    thin = Side(style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    v_fills = {
        "GO FOR RESEARCH BACKTEST": PatternFill("solid", fgColor="DCFCE7"),
        "CONDITIONAL GO": PatternFill("solid", fgColor="FEF3C7"),
        "NO-GO": PatternFill("solid", fgColor="FEE2E2"),
        "VALIDATED": PatternFill("solid", fgColor="DCFCE7"),
        "PARTIALLY_VALIDATED": PatternFill("solid", fgColor="FEF3C7"),
        "REJECTED": PatternFill("solid", fgColor="FEE2E2"),
    }

    sheets = [
        ("00_Model_Verdicts_B0_B5", d["model_sum"]),
        ("01_OOS_Retention_30_to_95", d["retention"]),
        ("02_WalkForward_Folds", d["wf_folds"]),
        ("03_TrainOnly_Coefs", d["wf_coefs"]),
        ("04_Phase5_Frozen_Spec", d["p5_spec"]),
        ("05_M5_RSI_Anatomy_Mech", d["m5_mech"]),
        ("06_Gann_M15_Stratified", d["gann_strat"]),
        ("07_Margin_Confounding", d["margin_conf"]),
        ("08_Boot10k_MultiTest", d["boot10k"]),
        ("09_Feature_Provenance_245", d["provenance"]),
    ]

    for sname, sdf in sheets:
        ws = wb.create_sheet(title=sname[:31])
        ws.freeze_panes = "A2"
        cols = list(sdf.columns)
        ws.append(cols)
        for j in range(1, len(cols) + 1):
            c = ws.cell(1, j)
            c.fill = hdr_fill
            c.font = hdr_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = bdr
        ws.row_dimensions[1].height = 26

        for i, row in enumerate(sdf.itertuples(index=False), start=2):
            ws.append([None if (isinstance(v, float) and np.isnan(v)) else v for v in row])
            for j, val in enumerate(row, start=1):
                c = ws.cell(i, j)
                c.font = Font(name="Calibri", size=9.5)
                c.border = bdr
                if isinstance(val, str) and val in v_fills:
                    c.fill = v_fills[val]
                    c.font = Font(name="Calibri", size=9.5, bold=True)
                elif i % 2 == 0:
                    c.fill = alt_fill
                if isinstance(val, float):
                    c.number_format = "0.0000" if abs(val) < 10 else "#,##0.00"

        for j, col_name in enumerate(cols, start=1):
            max_len = max([len(str(col_name))] + [len(str(x)) for x in sdf[col_name].head(60).tolist()])
            ws.column_dimensions[get_column_letter(j)].width = min(max(max_len + 3, 12), 48)

    wb.save(xlsx_path)
    print(f"[05] Saved {xlsx_path.name} ({xlsx_path.stat().st_size:,} bytes, {len(sheets)} sheets)")


# ==============================================================================
# 3. DELIVERABLE: FAM_Phase_5_Research_Backtest_Specification_FA.md
# ==============================================================================
def build_phase5_spec_md(path: Path, d: dict[str, pd.DataFrame]) -> None:
    md = """# مشخصات دقیق فنی و پروتکل اجرای بک‌تست پژوهشی MT5 (FAM فاز ۵)

**تاریخ تهیه:** 2026-12-15  
**وضعیت حاکمیتی:** **صرفاً مشخصات پژوهشی برای اجرای بک‌تست واقعی MT5 — هیچ فایل `.mq5` هنوز تغییر داده نشده و هیچ تاییدی برای حساب لایو صادر نشده است.**  
**محدودیت تغییرناپذیر:** لات، حجم پله‌ها، فاصله پله‌ها (`ATRDistance = ATR(14)*2.5`)، سطوح TP، استاپ پژوهشی `$300` (`ACCOUNT_STOP`)، و منطق مدیریت خروج به هیچ عنوان تغییر نخواهند کرد. تنها لایه مجاز به آزمایش، یک **گیت فیلتر پیش از ورود (Pre-Entry Risk Gate)** در کنار Baseline `M0` است.

---

## ۱. احکام رسمی ورود مدل‌ها به بک‌تست واقعی فاز ۵

| مدل | ویژگی‌های پیش از ورود | حکم فاز ۴.۳-V | اولویت در فاز ۵ |
|---|---|---|---|
| **`B0` (`M0_Baseline`)** | بدون فیلتر (کنترل اجباری) | **`GO FOR RESEARCH BACKTEST`** | کنترل اجباری در تمام تست‌ها |
| **`B1` (`M1_RSI_M5`)** | `M5_Dir_RSISlope5` (تک‌متغیره، صفر وابستگی به کندل باز) | **`GO FOR RESEARCH BACKTEST`** | **اولویت ۱ (ساده‌ترین و پایدارترین ۵/۵ فولد)** |
| **`B3` (`M2_RSI_Plus_Gann`)** | `M5_Dir_RSISlope5` + `Gann_M15_FanDir_Aligned` (عمود `r=-0.023`) | **`GO FOR RESEARCH BACKTEST`** | **اولویت ۱ (بهترین عملکرد در حفظ ۷۰–۸۰٪ و کاهش پله ۴/۵)** |
| **`B4` (`M3_RSI_Gann_NormATR`)** | `B3` + `ln(100 * M1_ATR4 / EntryPrice)` (نرمال‌شده به قیمت طلا) | **`CONDITIONAL GO`** | بازوی حساسیت ثانویه (فقط پس از `B1`/`B3`؛ هرگز ATR اسمی دلاری نباشد) |
| **`B2` (`Gann_M15` تنها)** | `Gann_M15_FanDir_Aligned` | **`NO-GO`** | ردشده (باینری با افت ۸۳٪ فروش و `OOS AUC=0.527`) |
| **`B5` (`B3 + M1_EMA200`)** | `B3` + `M1_Dir_EMA200DistATR` | **`NO-GO`** | ردشده برای فیلتر استاپ (وزن نزدیک به صفر `+0.0064` و تضعیف `B3`) |

---

## ۲. فرمول‌های دقیق، ضرایب قفل‌شده و آستانه‌های قطعی (بدون بهینه‌سازی مجدد)

تمامی ضرایب زیر روی کل دیتای توسعه‌ای بسته (`2014–2026`, `N=6,340`, `105` استاپ) با رگرسیون لجستیک `L2 (C=1.0)` قفل شده‌اند. در فاز ۵ **هیچ بهینه‌سازی (Optimization) روی ضرایب انجام نمی‌شود**؛ صرفاً سطوح حفظ قفل‌شده (`50% / 70% / 80%`) آزموده می‌شوند.

### الف) مدل `B1_RSI_M5` (فرمول مستقیم بدون نیاز به لجستیک — تک‌متغیره یکنوا)
- **فرمول دقیق MQL5:**
  ```mql5
  // Strictly completed closed M5 bars: shift=1 and shift=6 (ZERO forming bar!)
  double rsi_m5_1 = GetIndicatorBuffer(h_rsi_m5, 1);  // iRSI(_Symbol, PERIOD_M5, 14, PRICE_CLOSE)
  double rsi_m5_6 = GetIndicatorBuffer(h_rsi_m5, 6);
  double raw_slope = (rsi_m5_1 - rsi_m5_6) / 5.0;     // Units: RSI points per closed M5 bar
  double dir_sign  = (is_bullish ? 1.0 : -1.0);
  double m5_dir_rsi_slope5 = dir_sign * raw_slope;
  ```
- **قانون ورود (Pass Gate):** سیگنال مجاز است اگر **`m5_dir_rsi_slope5 <= tau_B1`** باشد (مقادیر منفی‌تر = شتاب تازه خلاف جهت پیش از واگرایی = ریسک کمتر!).
- **آستانه‌های قفل‌شده برای جدول تست MT5:**
  - حالت تهاجمی (`Keep ~50%`): **`tau_B1 = -0.7597`** (یا امتیاز Log-Odds: `z_B1 = -3.898490 + 0.298675 * m5_dir_rsi_slope5 <= -4.125407`)
  - حالت متعادل (`Keep ~70%`): **`tau_B1 = -0.2217`** (`z_B1 <= -3.964694`)
  - حالت محافظه‌کار (`Keep ~80%`): **`tau_B1 = +0.1106`** (`z_B1 <= -3.865443`)

### ب) مدل `B3_RSI_Plus_Gann` (۲ عامل عمود — اولویت ۱ برای حفظ ۷۰٪ تا ۸۰٪)
- **فرمول دقیق `Gann_M15_FanDir_Aligned` (نسخه قفل‌شده بدون کندل باز `M15 shift=1` برای پایداری حداکثری — ۹۷.۸۳٪ تطابق با `M1_REBUILD` و ۱۰۰٪ بدون نوسان میان‌کندلی؛ با گزینه سوئیچ `inp_p5_gann_use_m1_rebuild` جهت راستی‌آزمایی انطباق دقیق!):**
  ```mql5
  // Pure 1200-bar M15 Macro Donchian Range Regime Classifier (L53726-54013 exact math)
  // Does NOT require computing SmartFit angles or fan rays!
  bool ComputePrimaryFanBullishM15(const bool use_m1_rebuild, const datetime asof_time)
  {
     const int lb = 1200;
     MqlRates r[];
     ArraySetAsSeries(r, false); // chronological: 0=oldest .. n-1=newest
     int start_shift = (use_m1_rebuild ? 0 : 1); // shift=1 strictly closed M15 bar (recommended default!)
     int n = CopyRates(_Symbol, PERIOD_M15, start_shift, lb + 1, r);
     if(n < 20) return true; // fallback neutral if insufficient history
     if(use_m1_rebuild)
     {
        // Rebuild r[n-1] strictly from closed M1 bars <= asof_time (exact L54094-54116 parity)
        // [Identical to GannResearchExportAtSignal M1_REBUILD loop]
     }
     int startIdx = MathMax(0, n - 1 - lb);
     // 1) Bullish anchor uB1 = last absolute Low in [startIdx .. n-1]
     int uB1 = startIdx; double uP1 = r[startIdx].low;
     for(int i = startIdx; i < n; i++) if(r[i].low <= uP1) { uP1 = r[i].low; uB1 = i; }
     int bPeak = uB1; double pPeak = uP1;
     if(uB1 < n - 1) {
        pPeak = r[uB1 + 1].high; bPeak = uB1 + 1;
        for(int i = uB1 + 1; i < n; i++) if(r[i].high >= pPeak) { pPeak = r[i].high; bPeak = i; }
     }
     bool uValid = ((bPeak - uB1) >= 5 && pPeak > uP1);

     // 2) Bearish anchor dB1 = last absolute High in [startIdx .. n-1]
     int dB1 = startIdx; double dP1 = r[startIdx].high;
     for(int i = startIdx; i < n; i++) if(r[i].high >= dP1) { dP1 = r[i].high; dB1 = i; }
     int bTrough = dB1; double pTrough = dP1;
     if(dB1 < n - 1) {
        pTrough = r[dB1 + 1].low; bTrough = dB1 + 1;
        for(int i = dB1 + 1; i < n; i++) if(r[i].low <= pTrough) { pTrough = r[i].low; bTrough = i; }
     }
     bool dValid = ((bTrough - dB1) >= 5 && pTrough < dP1);

     bool isAutoBull = true;
     double close_now = r[n - 1].close;
     if(uValid && dValid) {
        double midRange = 0.5 * (dP1 + uP1);
        if(uB1 > dB1) {
           double postLowHigh = uP1;
           for(int i = uB1; i < n; i++) if(r[i].high > postLowHigh) postLowHigh = r[i].high;
           isAutoBull = (((n - 1) - uB1) >= 15 && postLowHigh > uP1 + (dP1 - uP1) * 0.15);
        } else {
           isAutoBull = (close_now >= midRange);
        }
     } else if(dValid && !uValid) {
        isAutoBull = false;
     }
     return isAutoBull;
  }
  int gann_m15_aligned = ((is_bullish && isAutoBull) || (!is_bullish && !isAutoBull)) ? 1 : 0;
  ```
- **فرمول امتیاز ریسک قفل‌شده `B3`:**
  ```mql5
  double z_B3 = -3.691674 + 0.292184 * m5_dir_rsi_slope5 - 0.516725 * (double)gann_m15_aligned;
  // Pass Gate: allow entry iff z_B3 <= tau_B3
  ```
  - *(معادل جبری خوانا: `m5_dir_rsi_slope5 - 1.7685 * gann_m15_aligned <= tau_equiv` — یعنی هم‌راستایی گن M15 معادل ۱.۷۷ واحد امتیاز به شیب RSI M5 کمک می‌کند و از حذف افراطی معاملات SELL جلوگیری می‌کند.)*
- **آستانه‌های قفل‌شده `z_B3`:**
  - `Keep ~50%`: **`z_B3 <= -4.161084`**
  - `Keep ~70%` (**نقطه تعادل پیشنهادی اول**): **`z_B3 <= -3.917483`**
  - `Keep ~80%` (**نقطه تعادل پیشنهادی دوم**): **`z_B3 <= -3.800858`**

### ج) مدل `B4_RSI_Gann_NormATR` (`CONDITIONAL GO` — فقط بازوی حساسیت ثانویه!)
- **فرمول قفل‌شده (مطلقاً بدون ATR اسمی دلاری و بدون Balance/Equity!):**
  ```mql5
  double atr4_m1 = GetIndicatorBuffer(h_atr4_m1, 1); // iATR(_Symbol, PERIOD_M1, 4), shift=1
  double px_ref  = iClose(_Symbol, PERIOD_M1, 1);
  double log_atr_pct = MathLog(MathMax(1e-6, 100.0 * atr4_m1 / px_ref));
  double z_B4 = -2.101939 + 0.242476 * m5_dir_rsi_slope5 - 0.500525 * (double)gann_m15_aligned + 0.472152 * log_atr_pct;
  ```
- **آستانه‌های قفل‌شده `z_B4`:** `Keep ~50%: <= -4.214664` | `Keep ~70%: <= -3.955958` | `Keep ~80%: <= -3.790664`.

---

## ۳. تنظیمات الزامی و ماتریس اجرای بک‌تست واقعی MT5 (فاز ۵)

1. **شرایط ثابت محیطی MT5:** نماد `XAUUSD M1`، مدل `Every tick based on real ticks`، همان بروکر/اسپرد و همان سرمایه اولیه `$10,000` و استاپ پژوهشی `$300` (با ثبت جداگانه هر `BROKER_STOP_OUT`).
2. **اجبار بازتولید دقیق قفل هم‌جهت (`SAME_DIRECTION_SETUP_ACTIVE`):** گیت فیلتر باید **پیش از ثبت معامله** در `ReferenceHandleSignal` قرار گیرد تا اثر واقعی آزادشدن ظرفیت برای سیگنال بعدی (`894` سیگنال مسدودشده تاریخی) در بک‌تست واقعی MT5 اندازه‌گیری شود.
3. **ماتریس ۶-اجرایی حداقلی (بدون بهینه‌سازی پارامتر):**
   - `Run 0`: `M0_Baseline` (بازتولید کامل Baseline فعلی به عنوان کنترل)
   - `Run 1`: `B1_RSI_M5` @ `Keep 50%` (`tau = -0.7597`)
   - `Run 2`: `B1_RSI_M5` @ `Keep 70%` (`tau = -0.2217`)
   - `Run 3`: `B3_RSI_Plus_Gann` (`M15 shift=1`) @ `Keep 70%` (`z <= -3.917483`)
   - `Run 4`: `B3_RSI_Plus_Gann` (`M15 shift=1`) @ `Keep 80%` (`z <= -3.800858`)
   - `Run 5` (حساسیت ثانویه): `B4_RSI_Gann_NormATR` @ `Keep 70%` (`z <= -3.955958`) + آزمون تطابق `Run 3B` با `M1_REBUILD=true`.
4. **بخش اجباری آینده‌نگر (Prospective Untouched OOS):** تمام ۶ اجرا باید **روی بازه جدید دست‌نخورده پس از `2026.02.02` (مثلاً `2026.02.03` تا تاریخ روز `2026.12.15`)** نیز به صورت کاملاً جداگانه اجرا شوند!

---

## ۴. معیارهای قبولی (Go/No-Go) پس از اجرای بک‌تست واقعی فاز ۵

مدل تنها در صورتی برای بررسی مرحله بعدی (تحقیق مدیریت سرمایه / سایزینگ) پذیرفته می‌شود که در **بک‌تست واقعی MT5** هم‌زمان شرایط زیر را احراز کند:
1. کاهش واقعی نرخ `ACCOUNT_STOP` و `ReachStep4/5` نسبت به `M0_Baseline` در **هر دو جهت BUY و SELL** (بدون حذف غیرمتعادل بیش از ۵۵٪ یک جهت در سطح حفظ ۷۰٪).
2. حفظ بهبود در بازه دست‌نخورده پس از `2026.02.02` (عدم فروپاشی OOS واقعی).
3. عدم افزایش افت سرمایه واقعی (`Balance/Equity Max DD`) نسبت به `M0_Baseline`.
4. تطابق ۱۰۰٪ شمارش‌ها و صفر نشت آینده در لاگ `RX_Features` و ژورنال جدید.
"""
    path.write_text(md, encoding="utf-8")
    print(f"[05] Saved {path.name} ({path.stat().st_size:,} bytes)")


# ==============================================================================
# 4. DELIVERABLE: FAM_Phase_4_3V_Final_Verification_FA.md
# ==============================================================================
def build_main_md(path: Path, d: dict[str, pd.DataFrame]) -> None:
    ms = d["model_sum"]
    rt = d["retention"]
    mc = d["margin_conf"]
    bt = d["boot10k"]

    # Model comparison summary table
    ms_lines = [
        "| مدل | ویژگی‌ها | OOS ROC-AUC (95% CI) | OOS PR-Lift | ΔAUC vs B1 | فولد >0.55 | حکم رسمی فاز ۵ |",
        "|---|---|---|---:|---:|:---:|---|",
    ]
    for r in ms.itertuples(index=False):
        ms_lines.append(
            f"| `{r.Model}` | {r.Features} | `{r.OOS_ROC_AUC:.4f}` `{r.OOS_ROC_AUC_CI95}` | {r.OOS_PR_Lift:.3f}x | "
            f"{r.Delta_OOS_AUC_vs_B1:+.4f} | {r.Folds_AUC_gt_055} | **{r.Phase5_Readiness_Verdict}** |"
        )

    # Retention 50/70/80/90 table
    rt_sub = rt[(rt["Model"] == "B0_Baseline_NoFilter") | (rt["Target_Retention_Pct"].isin([30, 50, 70, 80, 90, 95]))]
    rt_lines = [
        "| مدل | هدف حفظ | سیگنال حفظ‌شده (%) | شکست حذف‌شده | برد حذف‌شده | پله۴ (%) | پله۵ (%) | نرخ شکست (%) | PF زیرمجموعه | سود/زیان ($) | میانگین ($) | DD توالی ($) | سال‌های بهبود (از ۹) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for r in rt_sub.itertuples(index=False):
        rt_lines.append(
            f"| `{r.Model}` | {r.Target_Retention_Pct}% | {r.Retained_N:,} ({r.Actual_Retention_Pct:.1f}%) | "
            f"{r.Removed_TotalFailures} | {r.Removed_TP_Wins:,} | {r.ReachStep4_Pct:.2f}% | {r.ReachStep5_Pct:.2f}% | "
            f"{r.TotalFailRate_Pct:.3f}% | {r.Subset_ProfitFactor:.4f} | ${r.Subset_NetPnL_USD:+,.2f} | "
            f"${r.Subset_AvgTrade_USD:+.2f} | ${r.Subset_HistSeq_MaxDD_USD_NotValidBalanceSim:,.2f} | {r.Years_Improved_Of_9} |"
        )

    # Margin confounding table
    mc_lines = [
        "| متغیر | AUC Margin<500% (کل) | AUC Margin<500% (فقط ۲۰۲۶) | AUC Margin<2000% (درون‌سالی) | AUC STOP (کل) | AUC STOP (درون‌سالی) | LRT p کنترل‌شده (STOP) | OR/SD کنترل‌شده |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in mc.itertuples(index=False):
        a26 = f"{r.AUC_MarginStress_lt500_Within2026Only:.4f}" if pd.notna(r.AUC_MarginStress_lt500_Within2026Only) else "N/A"
        mc_lines.append(
            f"| `{r.Variable}` | {r.AUC_MarginStress_lt500_Full:.4f} | {a26} | {r.AUC_MarginStress_lt2000_WithinYear:.4f} | "
            f"{r.AUC_ACCOUNT_STOP_Full:.4f} | {r.AUC_ACCOUNT_STOP_WithinYear:.4f} | {r.ACCOUNT_STOP_CtrlLRT_p:.6f} | {r.ACCOUNT_STOP_Ctrl_OR1SD:.3f} |"
        )

    md = f"""# گزارش نهایی راستی‌آزمایی مستقل و آمادگی ورود به فاز ۵ (FAM Phase 4.3-V)

**تاریخ:** 2026-12-15  
**منبع داده خام:** `ea0d114d59b22242039443232e2a006bc98a29a9` + سورس دقیق `FAM_Research_3_6B_fix2_PNG.mq5`  
**کمیت ممیزی‌شده فاز ۴.۳:** `373abba9bd758ec3440eceaff9d893b254c40e6f`  
**شاخه اجرایی:** `arena/a9d26105-fam` (`main` و تمامی فایل‌های `.mq5` مطلقاً بدون تغییر)

---

## ۰. جمع‌بندی خصمانه (چه چیزهایی تایید شد و چه خطاها/مغایرت‌هایی کشف شد؟)

این ممیزی خصمانه بدون پذیرش پیشینی هیچ‌یک از ادعاهای فاز ۴.۳ اجرا شد و **۶ کشف حیاتی** را روشن ساخت که بدون آن‌ها ورود به فاز ۵ با ریسک جدی همراه بود:

1. **تفکیک «سازگاری منشأ مشترک» از «تایید مستقل خارجی» در هویت `6,341` پیوت:** تطابق `6,341/6,341` میان `RX_Features`، ژورنال MT5 و `FAM_R33` **تطابق سه منبع مستقل نیست**؛ هر سه از یک ساختار حافظه‌ای واحد (`pattern` در خطوط `L18031/18039/18071`) می‌خوانند! تایید واقعاً مستقل خارجی فقط برای **`138` معامله (`2.18%`)** دارای تیک واقعی ۲۰۱۴ ممکن است (`138/138` تطابق دقیق ویک Bid با خطای `$0.0000`، `138/138` اکسترمم دقیق `Left=3, Right=1` و خطای میانه Wilder RSI معادل `0.0792` با `MatchBars=3`).
2. **حل قطعی اختلاف `2,462` در برابر `2,461` (Tier-B) و وضعیت `226` مورد Other-Scale:** مجموع `Tier-B` برابر `2,462` ستاپ است (`2,461` بسته [`2,410 TP + 51 STOP`] + **`1` توقف کارگزار `SetupID=6341`** که خودش نیز `Minor_LineClearPass=0` داشت -> مجموعاً `2,438/2,462` یا `99.03%`). در تمامی `226` مورد Other-Scale نیز اجرای واقعی ۱۰۰٪ `MINOR` بوده و `207/226` (`91.6%`) در لاگر `MINOR` دچار `LineClearPass=0` شده بودند.
3. **اثبات مکانیسم واقعی `M5_Dir_RSISlope5`:** برخلاف تصور «واکنش تند یا سطح RSI»، سطح `M5_Dir_RSI` کاملاً بی‌اثر (`AUC=0.4795`) و سرعت `|Slope|` برعکس است (`AUC=0.4146`). عامل واقعی **گرادیان خطی نیمه منفی شیب ۵-کندلی M5** (`min(Slope, 0)` با `AUC=0.6050`) است: واگرایی‌هایی که پس از یک **موج تند و تازه خلاف جهت** (`<= -1.5`, `n=1,595`) رخ می‌دهند نرخ استاپ **`0.878%`** دارند، در حالی که سیگنال‌هایی که M5 آن‌ها پیشاپیش صاف یا برگردانده شده (`0.0..+1.0`, `n=1,153`) نرخ استاپ **`2.428%` (۲.۷۷ برابر بدتر!)** دارند. همچنین `CCI`، `ROC5` و `ROC10` **صفر ارزش افزوده** روی `ACCOUNT_STOP` اضافه می‌کنند (`LRT p = 0.364–0.729`).
4. **کشف ماهیت واقعی و عدم تقارن `Gann_M15_FanDir_Aligned`:** کدکاوی خط‌به‌خط `L53726–54013` اثبات کرد این ویژگی **هیچ ربطی به زاویه‌های گن ندارد**؛ بلکه یک **دسته‌بند روند کلان ۱۲۰۰-کندلی M15 (~۲.۵ هفته Donchian)** است (با بازتولید `138/138 = 100%` روی تیک ۲۰۱۴ و `97.83%` توافق با کندل کاملاً بسته `shift=1` و صفر نشت/Repaint). **کشف هشداردهنده:** به دلیل روند صعودی ۱۲ ساله طلا، `Gann_M15` در `79.9%` خریدها و فقط **`17.0%` فروش‌ها** هم‌راستاست! بنابراین استفاده منفرد از آن (`B2`) **`83%` فروش‌ها را حذف می‌کند و در OOS شکست می‌خورد (`AUC=0.5273` -> حکم `NO-GO`)**، اما ترکیب خطی‌اش با `M5_Dir_RSISlope5` در مدل **`B3`** (`LRT p=0.0095`, `OOS AUC=0.6151`) بهترین عملکرد را در حفظ `70–80%` ایجاد می‌کند.
5. **افشای کامل آمیختگی (Confounding) `AUC = 0.969` در `M1_ATR` و Margin Stress:** هر **`7 / 7` (`100%`)** رویداد `MarginStress < 500%` در **۱۳ روز پایانی بک‌تست (`2026.01.20–2026.02.02`)** رخ داده‌اند که موجودی حساب از `$10,000` به **`$909 -> $108`** سقوط کرده و طلا به `$4,641–$5,398` رسیده بود (`Balance` به تنهایی `inv-AUC = 0.9985` و `GoldPrice = 0.9987` دارد!). با کنترل درون‌سالی، `M1_ATR` روی `MarginStress < 2000%` از `0.969` به **`0.5382`** و روی `ACCOUNT_STOP` از `0.6161` به **`0.5521`** سقوط می‌کند؛ در حالی که **`M5_Dir_RSISlope5` با `0.5988` درون‌سالی (`Ctrl LRT p = 0.00032`) عملاً هیچ افتی نمی‌کند!**
6. **رفع خطای گزارش `Bootstrap p = 0.000` و ممیزی آزمون‌های چندبعدی:** با فرمول دقیق Phipson-Smyth `(k+1)/(B+1)` در `B = 10,000` تکرار (`p_min = 0.000100`): `M5_Dir_RSISlope5` به `k = 0/10,000` (`p < 0.0001`) می‌رسد و از بونفرونی تعداد آزمون موثر Li-Ji (`M_eff = 98.0`, `alpha = 0.00051`) به راحتی عبور می‌کند؛ در حالی که `Gann_M15` (`p_PS = 0.0146`, `PairA p = 0.000778`) از بونفرونی چندبعدی عبور نمی‌کند و نیازمند تایید OOS آینده‌نگر در فاز ۵ است.

---

## ۱. ممیزی هویت دقیق سیگنال (ماموریت ۱)

![Pivot Identity Confidence Hierarchy](charts/v_fig01_exact_signal_identity_and_tiers.png)

- **مسیر جریان داده در MQL5:** `ReferenceFindPattern` (`L16981`) یک ساختار `pattern` می‌سازد -> همان ساختار به `R33Capture` (`L18031`)، ژورنال `DIVERGENCE_TXT_SIGNAL` (`L18039` با ۳ رقم اعشار قیمت و دقت کامل RSI) و `g_live_div_*` (`L18071` -> `RX_Features` با ۲ رقم قیمت و ۴ رقم RSI، حداکثر خطای گردکردن `$0.0050` و `0.00005` RSI) منتقل می‌شود.
- **توزیع سطوح اطمینان روی تمام `6,341` ستاپ (`results/01_per_setup_pivot_confidence_6341.csv`):**
  - **سطح ۱ — تایید مستقل خارجی روی تیک واقعی ۲۰۱۴ (`138` ستاپ = `2.18%`):** `138/138` تطابق دقیق ویک Bid (`Median err = $0.0000`)، `138/138` اکسترمم دقیق `Left=3, Right=1`، `0.0792` خطای Wilder RSI با `MatchBars=3`.
  - **سطح ۲A — منشأ مشترک + تایید اسکنر مستقل `DivCand MINOR` (`3,569` ستاپ غیرتیکی + `84` تیکی = `3,653` کل).**
  - **سطح ۲B — منشأ مشترک + تایید اسکنر مستقل `DivCand Other-Scale` (`218` غیرتیکی + `8` تیکی = `226` کل):** در اجرا ۱۰۰٪ `MINOR` بوده و `207/226` (`91.6%`) در ردیف `MINOR` لاگر `LineClearPass=0` داشته‌اند، در حالی که مقیاس‌های `MAJOR/MID_MAJOR` دقیقاً همان ۳ کندل را ثبت کرده‌اند.
  - **سطح ۳ — صرفاً سازگاری منشأ مشترک (`2,416` غیرتیکی + `46` تیکی = `2,462` کل Tier-B):** برابر `2,461` بسته (`2,410 TP + 51 STOP`) به علاوه `1` توقف کارگزار `SetupID=6341` (که آن هم `Minor_LineClearPass=0` داشت -> `2,438/2,462`).

---

## ۲. کالبدشکافی مومنتوم RSI M5 (ماموریت ۲)

![M5 RSI Momentum Anatomy](charts/v_fig02_m5_rsi_anatomy_and_mechanism.png)

- **فرمول استخراج‌شده از کد (`L13354–13652`):** `M5_Dir_RSISlope5 = dir_sign * (iRSI(M5,14,shift=1) - iRSI(M5,14,shift=6)) / 5.0` (فقط کندل‌های بسته‌شده؛ بازه ۲۵ دقیقه؛ `dir_sign = +1` برای BUY و `-1` برای SELL).
- **حساسیت بازه `k = 1, 3, 5, 10` روی `138` معامله تیک واقعی ۲۰۱۴ (خطای انطباق `k=5` برابر `0.0047` واحد/کندل!):** برای `ReachStep4+` در ۲۰۱۴: `k=1` (`AUC=0.688`)، `k=3` (`0.764`)، `k=5` (`0.743`) و **`k=10` سقوط به `0.539`!** (روی کل `6,340` ستاپ نیز `M5_Dir_ROC10_ATR` به `AUC=0.5118` سقوط می‌کند -> پنجره موثر دقیقاً میان‌مدت کوتاه `15–25` دقیقه است).
- **رفتار RSI از P3 تا تایید:** میانه برگشت جهتی RSI از پیوت P3 تا کندل تایید در تیک ۲۰۱۴ برابر `+5.13` واحد است (در `STOP_001` تنها `+1.10` واحد بود!).
- **هم‌خطی و مقایسه هدف‌ها (`VIF` در بلوک M5: `RSI=4.25, ROC5=3.93, CCI=2.42`):** برای `ACCOUNT_STOP`: `M5_Dir_RSISlope5` (`0.6071`) به تنهایی `CCI` (`LRT p=0.364`), `ROC5` (`p=0.729`) و `ROC10` (`p=0.472`) را پوشش می‌دهد؛ روی `ReachStep4` (`0.5321`) و `ReachStep5` (`0.5503`) اثر ضعیف‌تر اما هم‌جهت است.

---

## ۳. کالبدشکافی Gann M15 (ماموریت ۳)

![Gann M15 Forensics](charts/v_fig03_gann_m15_forensics_and_2x2.png)

- **اثبات عدم Repaint و عدم نشت آینده:** در `6,341/6,341` معامله، `Anchor1Time <= AsOfTime` و `Anchor2Time <= AsOfTime` بوده، `AnchorAgeBars == 0` در `0/6,341` رخ داده (میانه عمر لنگر `718` کندل M15 = ~۷.۵ روز معاملاتی!) و نوسان درون‌کندلی `0/1` است. روی `138` معامله تیک ۲۰۱۴، بازتولید ما **`138/138` (`100%`)** با `M1_REBUILD` و **`135/138` (`97.83%`)** با کندل کاملاً بسته `M15 shift=1` تطابق دارد.
- **مقایسه کامل Aligned در برابر Not-Aligned (`n=6,341`):**
  - `Aligned = 1` (`n=2,990`): پله ۴ `9.93%` | پله ۵ `3.48%` | استاپ `1.204%` (`36` استاپ + `6341`) | سود/زیان `-$2,480.29` (`PF=0.7923`).
  - `Not Aligned = 0` (`n=3,351`): پله ۴ `12.77%` | پله ۵ `5.07%` | استاپ `2.059%` (`69` استاپ) | سود/زیان `-$7,521.08` (`PF=0.6455`).
  - **پایداری:** در هر دو جهت (`BUY`: `1.32%` در برابر `2.45%`؛ `SELL`: `0.71%` و `PF=1.22` در برابر `1.97%`)، در هر دو دوره و در **`9 / 13` سال** بهتر است؛ اما به علت روند صعودی طلا `83%` فروش‌ها `Not Aligned` هستند.
- **ارزش افزوده نسبت به RSI M5:** آزمون `LRT` روی هر سه هدف معنی‌دار است (`ReachStep4 p=0.00048`, `ReachStep5 p=0.0021`, `ACCOUNT_STOP p=0.0095`)، اما فاصله اطمینان ۹۵٪ `ΔAUC` روی `105` استاپ هنوز از صفر می‌گذرد (`+0.0224 [-0.0174, +0.0585]`). در ماتریس ۲×۲، نرخ استاپ از **`0.982%`** (بهترین سلول) به **`2.602%`** (بدترین سلول — ۲.۶۵ برابر) می‌رسد.

---

## ۴. آمیختگی ATR، وضعیت حساب و Margin Stress (ماموریت ۴)

![ATR and Margin Confounding](charts/v_fig04_atr_margin_confounding_proof.png)

{chr(10).join(mc_lines)}

- **نتیجه‌گیری قطعی ماموریت ۴:** `AUC = 0.9685` برای `M1_ATR` روی `MarginStress < 500%` **محصول آمیختگی وضعیت حساب و رژیم ۲۰۲۶ بود** و به هیچ وجه نشانه کیفیت سیگنال نیست. روی `ACCOUNT_STOP` نیز پس از کنترل وضعیت حساب، قیمت طلا و سال، `M1_ATR` به `Within-Year AUC = 0.5521` (`OR=1.122`) و `ATR/Price` به `0.5453` (`OR=1.180`, `p=0.0068`) تنزل می‌یابند؛ یعنی تنها اثر باقیمانده کوچکِ رژیم نوسان دارند و **نباید جایگزین `M5_Dir_RSISlope5` (`Within-Year 0.5988, p=0.00032`) شوند.**

---

## ۵. بازتولید آماری، افزایش ۲۳۳ -> ۲۴۳، بوت‌استرپ ۱۰,۰۰۰ و آزمون چندبعدی (ماموریت ۵)

- **تطابق بازتولید مستقل از صفر (`243` ویژگی):** حداکثر اختلاف `MW_p = 0.00e+00` و `AUC = 4.98e-05` (صرفاً گردکردن ۴ رقمی CSV).
- **علت دقیق افزایش `233 -> 243`:** `233` ویژگی هسته فاز ۴.۲ (منهای `1` ویژگی واریانس صفر `ChangeOfCharacterFlag` = `232`) به علاوه **`12` ویژگی پیوت و چندمقیاس** افزوده‌شده در فاز ۴.۳ (منهای `1` ویژگی `ExactMatched_DC_QualityScore` با ۳۸.۸٪ `UNKNOWN` = `11`) -> **`232 + 11 = 243`** (تمام ۲۵۴ ردیف در `FAM_Phase_4_3V_Feature_Provenance.csv`).
- **ممیزی عدم نشت Test و بوت‌استرپ دقیق (`B = 10,000`):** تمام Imputation، مقیاس‌بندی، ضرایب و آستانه‌ها صرفاً در Train برازش شده‌اند. با `Phipson-Smyth (k+1)/(B+1)` در `B=10,000` (`p_min = 0.000100`): `M5_Dir_RSISlope5` (`k=0 -> p=0.000100`)، `M5_Dir_ROC5_ATR` (`k=0 -> p=0.000100`)، `M5_Dir_CCISlope5` (`k=2 -> p=0.000300`) و `Gann_M15` (`k=145 -> p=0.014599`).
- **تعداد آزمون موثر Li & Ji (2005):** روی ماتریس همبستگی `243×243`، **`M_eff = 98.0`** (`simpleM 99.5% = 155`). `M5_Dir_RSISlope5` (`p=2.7e-5`) حتی بونفرونی `M_eff` (`0.00051`) را با ضریب ۱۹× رد می‌کند.

---

## ۶. مقایسه مدل‌های ریسک پیش از ورود `B0..B5` و تحلیل حفظ سیگنال (ماموریت ۶ و ۷)

![OOS Retention Curves B0-B5](charts/v_fig05_oos_retention_b0_b5_curves.png)

### الف) خلاصه OOS سخت‌گیرانه (`2018–2026`, `N=4,693`, `83` شکست، `Purged + 48h Embargo`) و احکام فاز ۵:

{chr(10).join(ms_lines)}

### ب) جدول کامل حفظ سیگنال (`30%` تا `95%` — آستانه‌ها ۱۰۰٪ از Train؛ *زیرمجموعه تاریخی معادل بک‌تست واقعی MT5 یا شبیه‌سازی معتبر موجودی نیست!*):

{chr(10).join(rt_lines)}

---

*مشخصات کامل اجرایی MQL5، ضرایب قفل‌شده و ماتریس تست‌های MT5 در فایل **`FAM_Phase_5_Research_Backtest_Specification_FA.md`** و فهرست رمزارزی تمامی فایل‌ها در **`FAM_Phase_4_3V_SHA256_Manifest.csv`** ثبت شده‌اند.*
"""
    path.write_text(md, encoding="utf-8")
    print(f"[05] Saved {path.name} ({path.stat().st_size:,} bytes)")


# ==============================================================================
# 5. DELIVERABLE: FAM_Phase_4_3V_Final_Verification_FA.pdf (PERSIAN RTL PDF)
# ==============================================================================
def build_main_pdf(pdf_path: Path, d: dict[str, pd.DataFrame], charts: list[Path]) -> None:
    styles = make_styles()
    doc = SimpleDocTemplate(
        str(pdf_path), pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
        title="FAM Phase 4.3-V — Final Independent Verification & Phase 5 Readiness (FA)",
    )
    W = A4[0] - 30 * mm
    story = []

    # Page 1: Title, Governance Callout, and 7-Mission Adversarial Verdict Table
    story.append(p_fa("گزارش نهایی راستی‌آزمایی مستقل و آمادگی ورود به فاز ۵ (FAM فاز ۴.۳-V)", styles["title_fa"], W))
    story.append(p_fa("ممیزی خصمانه کمیت فاز ۴.۳ (373abba9) از داده‌های خام (ea0d114d59) و کد MQL5 | تاریخ: 2026-12-15", styles["subtitle_fa"], W))

    story.append(make_callout(
        "محدودیت‌های حاکمیتی: main و تمام فایل‌های .mq5 دست‌نخورده‌اند؛ هیچ تاییدی برای حساب لایو صادر نشده است؛ استاپ ۳۰۰ دلاری صرفاً پژوهشی است؛ داده ۲۰۱۴–۲۰۲۶ هولدآوت دست‌نخورده نیست؛ و جداول حفظ سیگنال زیرمجموعه تاریخی صرفاً ابزار رتبه‌بندی بوده و معادل بک‌تست واقعی MT5 یا شبیه‌سازی معتبر موجودی حساب نیستند.",
        styles, W, bg=AMBER_BG, border_col=AMBER,
    ))
    story.append(Spacer(1, 5))

    story.append(p_fa("۱. خلاصه احکام ممیزی خصمانه در ۷ محور کلیدی", styles["h1_fa"], W))
    sum_rows = [
        ["۱. هویت دقیق سیگنال", "6,341/6,341 سازگاری منشأ مشترک (pattern) | 138/138 تایید مستقل تیک ۲۰۱۴", "Tier-B: 2,461 بسته + 1 توقف کارگزار (S6341) = 2,462 | Other-Scale: 226 (91.6% LC=0)"],
        ["۲. مومنتوم RSI M5", "(iRSI(M5,14,1)-iRSI(M5,14,6))/5 * dir | گرادیان خطی نیمه منفی", "موج تازه (<= -1.5): استاپ 0.88% در برابر برگشته (0..+1): 2.43% | CCI/ROC صفر ارزش افزوده"],
        ["۳. گن M15", "قانون 1200-کندلی Donchian (بدون زاویه) | 100% تطابق، 97.8% با shift=1", "صفر Repaint/نشت | هشدار: 83% فروش‌ها NotAligned -> منفرد NO-GO، ترکیب در B3 GO"],
        ["۴. آمیختگی ATR/مارجین", "هر 7 مورد Margin<500% در ۱۳ روز آخر 2026 (Balance < $909)!", "M1_ATR درون‌سالی: Margin<2000% = 0.538، STOP = 0.552 | M5_RSISlope5 پایدار 0.599!"],
        ["۵. بازتولید و آزمون متعدد", "232 (از 233) + 11 (از 12) = 243 | Max Diff=0.00 | M_eff (Li-Ji)=98.0", "B=10,000 Phipson-Smyth: M5 p<0.0001 (عبور از Bonf) | Gann p=0.0146"],
        ["۶. مدل‌های B0..B5 (OOS)", "Purged+48h Embargo (2018-2026, n=4,693) با آستانه‌های ۱۰۰٪ Train", "B1: AUC=0.603 (5/5 فولد) | B3: AUC=0.615 (بهترین 70-80%) | B2: 0.527 | B5: تضعیف B3"],
        ["۷. حکم آمادگی فاز ۵", "GO: B0, B1, B3 | CONDITIONAL GO: B4 | NO-GO: B2, B5", "ضرایب و کد MQL5 در FAM_Phase_5_Research_Backtest_Specification_FA.md قفل شد"],
    ]
    story.append(make_styled_table(["محور ممیزی", "یافته قطعی بازتولیدشده", "مغایرت اصلاح‌شده / پیامد فاز ۵"], sum_rows, [W * 0.22, W * 0.39, W * 0.39], styles, rtl_cols={0, 1, 2}))

    # Page 2: Mission 1 & Mission 2 Charts
    story.append(PageBreak())
    story.append(p_fa("۲. تفکیک سطح اطمینان هویت پیوت و کالبدشکافی مکانیسم M5_Dir_RSISlope5", styles["h1_fa"], W))
    story.append(Image(str(charts[0]), width=W, height=W * 0.39))
    story.append(p_fa("شکل ۱: سلسله‌مراتب اعتماد هویت پیوت (چپ) و حل قطعی اختلاف 2,462/2,461 در Tier-B و وضعیت 226 مورد Other-Scale (راست).", styles["caption_fa"], W))
    story.append(Spacer(1, 5))
    story.append(Image(str(charts[1]), width=W, height=W * 0.40))
    story.append(p_fa("شکل ۲: آناتومی اقتصادی ۵ رژیم M5_Dir_RSISlope5 (چپ) و اثبات این‌که گرادیان نیمه منفی شیب (و نه سطح یا سرعت) محرک اصلی است (راست).", styles["caption_fa"], W))

    # Page 3: Mission 3 & Mission 4 Charts
    story.append(PageBreak())
    story.append(p_fa("۳. کالبدشکافی Gann M15 و افشای آمیختگی وضعیت حساب در MarginStress (AUC=0.969)", styles["h1_fa"], W))
    story.append(Image(str(charts[2]), width=W, height=W * 0.39))
    story.append(p_fa("شکل ۳: ثبات Gann M15 در خرید/فروش و دوره‌ها همراه با عدم تقارن ۸۳٪ فروش (چپ) و تفکیک ۲.۶۵ برابری ریسک در ماتریس ۲×۲ (راست).", styles["caption_fa"], W))
    story.append(Spacer(1, 5))
    story.append(Image(str(charts[3]), width=W, height=W * 0.41))
    story.append(p_fa("شکل ۴: افشای کامل آمیختگی ATR با سقوط موجودی ژانویه ۲۰۲۶ (چپ) و افت ATR درون‌سالی در برابر پایداری M5_Dir_RSISlope5 (راست).", styles["caption_fa"], W))

    # Page 4: Mission 6 & 7 Retention Curves + Model Verdicts Table
    story.append(PageBreak())
    story.append(p_fa("۴. مقایسه OOS مدل‌های B0 تا B5 (آستانه Train-Only) و احکام رسمی آمادگی فاز ۵", styles["h1_fa"], W))
    story.append(Image(str(charts[4]), width=W, height=W * 0.41))
    story.append(p_fa("شکل ۵: منحنی‌های OOS نرخ شکست و پله ۴ در سطوح حفظ ۳۰٪ تا ۹۵٪ (آستانه‌های صرفاً Train؛ زیرمجموعه تاریخی != بک‌تست واقعی MT5).", styles["caption_fa"], W))
    story.append(Spacer(1, 5))

    ms = d["model_sum"]
    m_rows = []
    for r in ms.itertuples(index=False):
        m_rows.append([
            r.Model, f"{r.OOS_ROC_AUC:.4f}", r.OOS_ROC_AUC_CI95, f"{r.OOS_PR_Lift:.3f}x",
            f"{r.Delta_OOS_AUC_vs_B1:+.4f}", r.Folds_AUC_gt_055, r.Phase5_Readiness_Verdict,
        ])
    story.append(make_styled_table(
        ["Model", "OOS AUC", "95% CI", "PR-Lift", "dAUC vs B1", ">0.55", "Phase 5 Verdict"],
        m_rows,
        [W * 0.22, W * 0.09, W * 0.16, W * 0.09, W * 0.10, W * 0.07, W * 0.27],
        styles,
    ))
    story.append(Spacer(1, 6))

    # Compact key retention rows (50%, 70%, 80%)
    short_m = {
        "B0_Baseline_NoFilter": "B0 Baseline",
        "B1_RSI_M5": "B1 RSI M5",
        "B2_Gann_M15": "B2 Gann M15",
        "B3_RSI_Plus_Gann": "B3 RSI+Gann",
        "B4_RSI_Gann_NormATR": "B4 +NormATR",
        "B5_RSI_Gann_M1EMA200": "B5 +M1EMA200",
    }
    rt = d["retention"]
    rk = rt[(rt["Model"] == "B0_Baseline_NoFilter") | (rt["Target_Retention_Pct"].isin([50, 70, 80]))]
    rk = rk[~((rk["Model"] == "B2_Gann_M15") & (rk["Target_Retention_Pct"].isin([70, 80])))]
    r_rows = []
    for r in rk.itertuples(index=False):
        r_rows.append([
            f"{short_m.get(r.Model, r.Model)} @{r.Target_Retention_Pct}%",
            f"{r.Retained_N:,} ({r.Actual_Retention_Pct:.0f}%)",
            f"-{r.Removed_TotalFailures} / -{r.Removed_TP_Wins:,}",
            f"{r.ReachStep4_Pct:.1f}% / {r.ReachStep5_Pct:.1f}%",
            f"{r.TotalFailRate_Pct:.2f}%",
            f"{r.Subset_ProfitFactor:.3f}",
            f"${r.Subset_NetPnL_USD:+,.0f}",
            r.Years_Improved_Of_9,
        ])
    story.append(make_styled_table(
        ["Model @Ret", "Retained", "Rem Fail/Win", "Step4 / Step5", "Fail%", "Sub PF", "Sub PnL", "Yrs+"],
        r_rows,
        [W * 0.21, W * 0.13, W * 0.14, W * 0.13, W * 0.08, W * 0.09, W * 0.13, W * 0.09],
        styles,
    ))

    # Page 5: Mission 5 Bootstrap B=10,000 + Frozen Phase 5 Parameters + 6-Run MT5 Protocol
    story.append(PageBreak())
    story.append(p_fa("۵. بازتولید آماری (B=10,000)، مشخصات قفل‌شده MQL5 و ماتریس ۶-گانه فاز ۵", styles["h1_fa"], W))

    bt = d["boot10k"]
    bt4 = bt[bt["Phase43_Verdict"] == "VALIDATED"]
    b_rows = []
    for r in bt4.itertuples(index=False):
        b_rows.append([
            r.Feature,
            f"{r.RiskOriented_AUC:.4f} {r.AUC_CI95}",
            f"{r.PR_Lift:.2f}x {r.PR_CI95}",
            f"{r.BlockBoot_B2000_PhipsonSmyth_p:.4f}",
            f"{r.BlockBoot_B10000_k}/10k ({r.BlockBoot_B10000_PhipsonSmyth_p:.4f})",
        ])
    story.append(make_styled_table(
        ["4 VALIDATED Features (243 Repro)", "ROC-AUC (95% CI)", "PR-Lift & PR-AUC CI", "p (B=2k)", "k & p_PS (B=10,000)"],
        b_rows,
        [W * 0.25, W * 0.22, W * 0.23, W * 0.10, W * 0.20],
        styles,
    ))
    story.append(Spacer(1, 6))

    story.append(p_fa("الف) ضرایب قفل‌شده MQL5 (بدون بهینه‌سازی مجدد و بدون تغییر فایل‌های .mq5 فعلی):", styles["h2_fa"], W))
    sp_rows = [
        ["B1_RSI_M5 (GO — اولویت ۱)", "M5_Dir_RSISlope5 = dir * (iRSI(M5,14,1) - iRSI(M5,14,6)) / 5.0", "Keep 50%: <= -0.7597 | Keep 70%: <= -0.2217 | Keep 80%: <= +0.1106"],
        ["B3_RSI_Plus_Gann (GO — اولویت ۱)", "z_B3 = -3.691674 + 0.292184*M5_Slope - 0.516725*GannM15_Aligned (shift=1)", "Keep 50%: <= -4.1611 | Keep 70%: <= -3.9175 | Keep 80%: <= -3.8009"],
        ["B4_RSI_Gann_NormATR (COND. GO)", "z_B4 = -2.101939 + 0.242476*M5 - 0.500525*Gann + 0.472152*ln(100*ATR4/Px)", "فقط بازوی حساسیت ثانویه (Keep 70%: <= -3.9560) — هرگز ATR دلاری نباشد!"],
        ["B2 & B5 (NO-GO)", "B2: افت 83% SELL و OOS AUC=0.527 | B5: وزن +0.0064 و تضعیف B3", "حذف قطعی از صف پیاده‌سازی فیلتر پیش از ورود در فاز ۵"],
    ]
    story.append(make_styled_table(["مدل و حکم", "فرمول دقیق قفل‌شده MQL5", "آستانه‌های قفل‌شده و شرط اجرا"], sp_rows, [W * 0.24, W * 0.42, W * 0.34], styles, rtl_cols={0, 2}))
    story.append(Spacer(1, 6))

    story.append(p_fa("ب) ماتریس حداقل ۶-اجرایی الزامی در Strategy Tester واقعی MT5 (فاز ۵):", styles["h2_fa"], W))
    mt_rows = [
        ["Run 0: M0_Baseline", "بدون فیلتر (کنترل)", "بازتولید کامل Baseline روی 2014-2026 + بازه جدید پس از 2026.02.02"],
        ["Run 1 & 2: B1_RSI_M5", "Keep 50% (-0.7597) & 70% (-0.2217)", "سنجش اثر واقعی قفل هم‌جهت، افت سرمایه واقعی و نرخ استاپ بدون کندل باز"],
        ["Run 3 & 4: B3_RSI_Plus_Gann", "Keep 70% (-3.9175) & 80% (-3.8009)", "اجرای M15 shift=1 + آزمون انطباق M1_REBUILD و کنترل تعادل BUY/SELL"],
        ["Run 5: B4_NormATR (ثانویه)", "Keep 70% (-3.9560) — فقط نرمال‌شده", "بررسی ارزش افزوده فیلتر نوسان دم‌توزیع نسبت به B3 روی تیک واقعی"],
    ]
    story.append(make_styled_table(["اجرا در MT5", "تنظیم قفل‌شده", "هدف راستی‌آزمایی در بک‌تست واقعی"], mt_rows, [W * 0.24, W * 0.30, W * 0.46], styles, rtl_cols={2}))
    story.append(Spacer(1, 6))

    story.append(make_callout(
        "شرط عبور به هرگونه تصمیم بعدی: کاهش واقعی نرخ استاپ و ReachStep4/5 در هر دو جهت BUY و SELL، بهبود بدون فروپاشی در بازه دست‌نخورده پس از 2026.02.02، و عدم افزایش Balance/Equity Max DD نسبت به M0_Baseline. هیچ‌یک از نتایج فعلی مجوز اجرای لایو نیستند.",
        styles, W, bg=GREEN_BG, border_col=GREEN,
    ))

    doc.build(story, onFirstPage=lambda c, doc_: add_page_footer(c, doc_, "FAM Phase 4.3-V — Final Independent Verification & Phase 5 Readiness (FA)"),
              onLaterPages=lambda c, doc_: add_page_footer(c, doc_, "FAM Phase 4.3-V — Final Independent Verification & Phase 5 Readiness (FA)"))
    print(f"[05] Saved {pdf_path.name} ({pdf_path.stat().st_size:,} bytes)")


# ==============================================================================
# 6. RUNNER & SHA-256 MANIFEST
# ==============================================================================
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_records(p: Path) -> str:
    suf = p.suffix.lower()
    try:
        if suf == ".csv":
            with open(p, "rb") as f:
                n = sum(1 for _ in f)
            return f"{max(n - 1, 0)} data rows ({n} lines)"
        elif suf == ".pdf":
            doc = pymupdf.open(str(p))
            n = len(doc)
            doc.close()
            return f"{n} pages"
        elif suf == ".xlsx":
            wb = openpyxl.load_workbook(str(p), read_only=True)
            n = len(wb.sheetnames)
            wb.close()
            return f"{n} sheets"
        elif suf in (".md", ".py", ".sh", ".txt", ".mq5"):
            with open(p, "rb") as f:
                n = sum(1 for _ in f)
            return f"{n} lines"
        elif suf == ".png":
            return "1 image (PNG)"
        elif suf == ".zip":
            import zipfile
            with zipfile.ZipFile(p) as z:
                return f"{len(z.namelist())} archive members"
    except Exception as e:
        return f"err:{e}"
    return "binary"


def build_runner_and_manifest() -> None:
    run_sh = OUT_ROOT / "run_all.sh"
    run_sh.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "# FAM Phase 4.3-V — Full Reproducible Adversarial Verification Pipeline\n"
        "PY=\"${PYTHON_BIN:-/tmp/fam_p43_venv/bin/python}\"\n"
        "BASE=\"reports/phase_4_3v_final_verification/scripts\"\n"
        "\"$PY\" \"$BASE/01_exact_signal_identity_and_provenance.py\"\n"
        "\"$PY\" \"$BASE/02_m5_rsi_and_gann_m15_forensics.py\"\n"
        "\"$PY\" \"$BASE/03_atr_margin_confounding_and_stat_repro.py\"\n"
        "\"$PY\" \"$BASE/04_preentry_risk_models_and_retention.py\"\n"
        "\"$PY\" \"$BASE/05_build_phase_4_3v_deliverables.py\"\n"
        "echo \"[FAM Phase 4.3-V] All 5 verification stages completed successfully.\"\n",
        encoding="utf-8",
    )
    os.chmod(run_sh, 0o755)

    mpath = OUT_ROOT / "FAM_Phase_4_3V_SHA256_Manifest.csv"
    rows = []
    raw_inputs = [
        ("RAW_SOURCE_MQ5", RAW_ROOT / "main_artifacts/FAM_Research_3_6B_fix2_PNG.mq5"),
        ("RAW_SOURCE_TICK_ZIP", RAW_ROOT / "main_artifacts/XAUUSD_201401012300_201405011138.zip"),
        ("RAW_SOURCE_RX_FEATURES", RAW_ROOT / "extracted/data/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv"),
        ("RAW_SOURCE_RX_LABELS", RAW_ROOT / "extracted/data/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv"),
        ("RAW_SOURCE_FAM_R33", RAW_ROOT / "extracted/data/Files/FAM_R33_XAUUSD_M0_1388707200_7854.csv"),
        ("RAW_SOURCE_FAM_R35D", RAW_ROOT / "extracted/data/Files/FAM_R35D_XAUUSD_M0_1388707200_6922.csv"),
        ("RAW_SOURCE_GANN", RAW_ROOT / "extracted/data/Files/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv"),
        ("RAW_SOURCE_DIVCAND", RAW_ROOT / "extracted/divcand/Files/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_DivergenceCandidates.csv"),
        ("RAW_SOURCE_JOURNAL", RAW_ROOT / "extracted/data/Files/20261223.log"),
    ]
    for role, p in raw_inputs:
        if p.exists():
            rows.append({
                "Role": role, "Path": str(p), "Bytes": p.stat().st_size,
                "RecordCount": count_records(p), "SHA256": sha256_file(p),
            })

    for p in sorted(OUT_ROOT.rglob("*")):
        if not p.is_file() or p.resolve() == mpath.resolve() or "__pycache__" in p.parts:
            continue
        rel = str(p.relative_to(ROOT))
        role = (
            "PRIMARY_DELIVERABLE" if p.parent == OUT_ROOT else
            "REPRODUCIBLE_SCRIPT" if "scripts" in p.parts else
            "VERIFICATION_CHART" if "charts" in p.parts else
            "SUPPORTING_RESULT_TABLE"
        )
        rows.append({
            "Role": role, "Path": rel, "Bytes": p.stat().st_size,
            "RecordCount": count_records(p), "SHA256": sha256_file(p),
        })

    mdf = pd.DataFrame(rows)
    mdf.to_csv(mpath, index=False)
    print(f"[05] Saved {mpath.name} ({len(mdf)} audited files with SHA-256 & exact record counts!)")


def main() -> None:
    d = {
        "provenance": pd.read_csv(OUT_ROOT / "FAM_Phase_4_3V_Feature_Provenance.csv"),
        "margin_conf": pd.read_csv(OUT_ROOT / "FAM_Phase_4_3V_Margin_Confounding.csv"),
        "retention": pd.read_csv(OUT_ROOT / "FAM_Phase_4_3V_Retention_Analysis.csv"),
        "m5_anat": pd.read_csv(RES_DIR / "02_m5_rsi_slope_regime_anatomy.csv"),
        "m5_mech": pd.read_csv(RES_DIR / "02_m5_rsi_mechanism_decomposition.csv"),
        "gann_strat": pd.read_csv(RES_DIR / "02_gann_m15_aligned_vs_not_full_stratified.csv"),
        "rsi_gann_2x2": pd.read_csv(RES_DIR / "02_rsi_x_gann_2x2_interaction.csv"),
        "boot10k": pd.read_csv(RES_DIR / "03_bootstrap_resolution_10k_and_auc_pr_cis.csv"),
        "model_sum": pd.read_csv(RES_DIR / "04_model_comparison_summary_and_verdicts.csv"),
        "wf_folds": pd.read_csv(RES_DIR / "04_walkforward_fold_metrics_b0_b5.csv"),
        "wf_coefs": pd.read_csv(RES_DIR / "04_walkforward_train_only_coefficients.csv"),
        "p5_spec": pd.read_csv(RES_DIR / "04_phase5_frozen_dev_specifications.csv"),
    }

    charts = build_charts(d)
    build_excel(OUT_ROOT / "FAM_Phase_4_3V_Model_Comparison.xlsx", d)
    build_phase5_spec_md(OUT_ROOT / "FAM_Phase_5_Research_Backtest_Specification_FA.md", d)
    build_main_md(OUT_ROOT / "FAM_Phase_4_3V_Final_Verification_FA.md", d)
    build_main_pdf(OUT_ROOT / "FAM_Phase_4_3V_Final_Verification_FA.pdf", d, charts)
    build_runner_and_manifest()
    print("[05] SCRIPT 05 COMPLETE — ALL PHASE 4.3-V DELIVERABLES BUILT!")


if __name__ == "__main__":
    main()
