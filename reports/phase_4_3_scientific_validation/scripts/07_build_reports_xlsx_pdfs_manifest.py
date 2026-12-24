#!/usr/bin/env python3
"""
FAM Phase 4.3 — Script 07:
Builds ALL remaining mandatory deliverables:
  - 5 Executive Publication Figures (charts/fig01..fig05)
  - Deliverable 1: FAM_Phase_4_3_Independent_Validation_FA.md
  - Deliverable 2: FAM_Phase_4_3_Independent_Validation_FA.pdf
  - Deliverable 3: FAM_Phase_4_3_Complete_Analysis.xlsx (12 formatted sheets)
  - Deliverable 8: FAM_Phase_4_3_Discrepancy_Report_FA.md
  - Deliverable 11: FAM_Phase_4_3_Data_Manifest.csv (SHA-256 + byte size + exact row/page counts)
  - Deliverable 12: run_all.sh (reproducible execution script)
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
    A4, AMBER, AMBER_BG, BG_LIGHT, GREEN, GREEN_BG, NAVY, RED, RED_BG, TEAL,
    Image, PageBreak, SimpleDocTemplate, Spacer,
    add_page_footer, make_callout, make_styled_table, make_styles, mm, p_fa,
)

ROOT = Path("/home/user/FAM")
OUT_ROOT = ROOT / "reports" / "phase_4_3_scientific_validation"
RES_DIR = OUT_ROOT / "results"
CHART_DIR = OUT_ROOT / "charts"
RAW_ROOT = Path("/tmp/fam_p43_raw")


# ==============================================================================
# 1. FIVE EXECUTIVE PUBLICATION CHARTS
# ==============================================================================
def build_executive_charts(data: dict[str, pd.DataFrame]) -> list[Path]:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "text.parse_math": False,
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.85,
    })
    out_paths = []

    # --- FIG 01: Exact Pivot Identity & Tier-B Logger Divergence ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.6))
    fig.patch.set_facecolor("white")

    tier_df = data["tier_sum"]
    labels = ["Tier-A Exact\nMINOR\n(n=3,653)", "Tier-A Exact\nOther-Scale\n(n=226)", "Tier-B Alt P1/P2\nLogger Divergence\n(n=2,462)"]
    stop_rates = [1.478, 0.000, 2.072]
    cols = ["#0D6E6E", "#2563EB", "#B91C1C"]
    bars = ax1.bar(labels, stop_rates, color=cols, width=0.52, edgecolor="#1E293B", linewidth=0.7)
    ax1.axhline(1.656, color="#334155", linestyle="--", linewidth=1.1, label="Closed Mean Stop Rate (1.656%)")
    for b, v, extra in zip(bars, stop_rates, ["54 stops\n-$4,176", "0 stops\n+$714", "51 stops + 6341\n-$6,540"]):
        ax1.text(b.get_x() + b.get_width() / 2, v + 0.08, f"{v:.2f}%\n({extra})", ha="center", va="bottom", fontsize=7.9, fontweight="bold", color="#0F172A",
                 bbox=dict(boxstyle="round,pad=0.14", facecolor="white", edgecolor="none", alpha=0.88))
    ax1.set_ylim(0, 2.85)
    ax1.set_ylabel("Closed ACCOUNT_STOP Rate (%)", fontsize=9, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Exact 3-Pivot Identity Audit (6,341 Executed Setups)\n100% Exec Pivots Verified in RX_Features & Journal", fontsize=9.5, fontweight="bold", color="#0F2942")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.legend(loc="upper left", fontsize=7.8)

    # Right panel: Era Stability of Tier-B vs Tier-A MINOR + MQL5 Root Cause Annotation
    x_pos = np.arange(2)
    w = 0.34
    a_rates = [1.073, 1.789]
    b_rates = [1.564, 2.363]
    b1 = ax2.bar(x_pos - w / 2, a_rates, width=w, color="#0D6E6E", label="Tier-A Exact MINOR (n=3,653)")
    b2 = ax2.bar(x_pos + w / 2, b_rates, width=w, color="#B91C1C", label="Tier-B Logger Divergence (n=2,461 closed)")
    for bars_g in [b1, b2]:
        for b in bars_g:
            ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.06, f"{b.get_height():.2f}%", ha="center", va="bottom", fontsize=8.2, fontweight="bold")
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(["Era 1: 2014–2019\n(31 stops)", "Era 2: 2020–2026\n(74 stops)"], fontsize=8.8)
    ax2.set_ylim(0, 3.15)
    ax2.set_ylabel("ACCOUNT_STOP Rate (%)", fontsize=9, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Era Stability & MQL5 Root Cause\n99.0% of Tier-B Fails LineClearPass (Fisher p=0.088 vs Tier-A)", fontsize=9.5, fontweight="bold", color="#0F2942")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.legend(loc="upper left", fontsize=7.8)
    ax2.text(0.03, 0.72, "On 3,879 clean exact-3-pivot setups:\nDC_QualityScore MW p = 0.224 (NULL)\nDC_ProminenceScore MW p = 0.158 (NULL)\n=> Phase 4.2 DC score edge was contaminated!",
             transform=ax2.transAxes, fontsize=7.6, color="#7F1D1D",
             bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF2F2", edgecolor="#FCA5A5"))

    plt.tight_layout()
    p1 = CHART_DIR / "fig01_exact_pivot_identity_and_tier_audit.png"
    fig.savefig(p1, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out_paths.append(p1)

    # --- FIG 02: Matching Sensitivity (Covariate SMD Balance + 12-Config Heatmap) ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), gridspec_kw={"width_ratios": [1.0, 1.35]})
    fig.patch.set_facecolor("white")

    bal = data["balance"]
    b365 = bal[bal["WindowDays"] == 365]
    cov_ord = b365[b365["Method"] == "Method_A_NoReplace"].sort_values("SMD_Unmatched", key=lambda s: s.abs(), ascending=True)["Covariate"].tolist()
    y_idx = np.arange(len(cov_ord))
    u_smd = [abs(float(b365[(b365.Method == "Method_A_NoReplace") & (b365.Covariate == c)]["SMD_Unmatched"].iloc[0])) for c in cov_ord]
    a_smd = [abs(float(b365[(b365.Method == "Method_A_NoReplace") & (b365.Covariate == c)]["SMD_Matched"].iloc[0])) for c in cov_ord]
    c_smd = [abs(float(b365[(b365.Method == "Method_C_RegimeControlled_LFO") & (b365.Covariate == c)]["SMD_Matched"].iloc[0])) for c in cov_ord]

    ax1.scatter(u_smd, y_idx, color="#94A3B8", s=55, marker="o", label="Unmatched (105 vs 6,119)", zorder=3)
    ax1.scatter(a_smd, y_idx, color="#D97706", s=60, marker="^", label="Method A: No-Replace Pivot (+-365d)", zorder=4)
    ax1.scatter(c_smd, y_idx, color="#0D6E6E", s=65, marker="s", label="Method C: Regime-Controlled LFO (+-365d)", zorder=5)
    for i in range(len(cov_ord)):
        ax1.plot([c_smd[i], u_smd[i]], [y_idx[i], y_idx[i]], color="#CBD5E1", lw=0.9, zorder=2)
    ax1.axvline(0.10, color="#15803D", linestyle="--", lw=1.1, label="Strict Balance Threshold (|SMD| < 0.10)")
    ax1.set_yticks(y_idx)
    ax1.set_yticklabels(cov_ord, fontsize=7.8)
    ax1.set_xlabel("Absolute Standardized Mean Difference |SMD|", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Covariate Balance Love Plot (+-365d)\nMethod C Cuts Max |SMD| by 47% (0.317 -> 0.167)", fontsize=9.3, fontweight="bold", color="#0F2942")
    ax1.grid(axis="x", linestyle="--", alpha=0.4)
    ax1.legend(loc="lower right", fontsize=7.0)

    # Right panel: 13 Spotlight x 12 (Method x Window) Signed dz Heatmap with '*' for p<0.05!
    sens = data["matching_sens"]
    feats_13 = [
        "M5_Dir_RSISlope5", "M5_Dir_CCISlope5", "H1_BB_Width_ATR", "H1_Dir_BB_Position",
        "H1_Dir_RSI", "H4_Dir_Stoch_K", "Gann_H4_WaveBars_Num", "M30_Dir_MACD_Signal_ATR",
        "Gann_FanAligned_Count_6TF", "M1_ATR", "Has_MID_MAJOR_Reg", "DivPriceSlope", "Has_Any_Hidden_SameP3",
    ]
    cfg_cols = []
    cfg_labels = []
    for wd in [30, 90, 180, 365]:
        for mcode, mfull in [("A", "Method_A_NoReplace"), ("B", "Method_B_WithReplace_DepAdj"), ("C", "Method_C_RegimeControlled_LFO")]:
            cfg_cols.append((mfull, wd))
            cfg_labels.append(f"{mcode}\n±{wd}d")

    mat_dz = np.zeros((len(feats_13), len(cfg_cols)))
    mat_sig = np.zeros((len(feats_13), len(cfg_cols)), dtype=bool)
    for i, f in enumerate(feats_13):
        for j, (mf, wd) in enumerate(cfg_cols):
            sub = sens[(sens["Feature"] == f) & (sens["Method"] == mf) & (sens["WindowDays"] == wd)]
            if len(sub):
                mat_dz[i, j] = float(sub["Cohens_dz"].iloc[0])
                p_use = float(sub["PairedT_DepAdj_p"].iloc[0]) if mf.startswith("Method_B") else float(sub["Wilcoxon_p"].iloc[0])
                mat_sig[i, j] = (p_use < 0.05)

    im = ax2.imshow(mat_dz, cmap="RdBu_r", vmin=-0.45, vmax=0.45, aspect="auto")
    for i in range(len(feats_13)):
        for j in range(len(cfg_cols)):
            v = mat_dz[i, j]
            star = "*" if mat_sig[i, j] else ""
            txt_col = "white" if abs(v) > 0.27 else "#0F172A"
            ax2.text(j, i, f"{v:+.2f}{star}", ha="center", va="center", fontsize=6.4, fontweight="bold" if star else "normal", color=txt_col)
    ax2.set_xticks(range(len(cfg_cols)))
    ax2.set_xticklabels(cfg_labels, fontsize=6.8)
    ax2.set_yticks(range(len(feats_13)))
    ax2.set_yticklabels(feats_13, fontsize=7.6)
    ax2.set_title("B. Spotlight-13 Effect Size (Cohen's dz) Across All 12 Configs\n(* = p<0.05 Wilcoxon [A/C] or Reuse-Adj t [B]; Zero Window Expansion)", fontsize=9.2, fontweight="bold", color="#0F2942")
    cbar = fig.colorbar(im, ax=ax2, fraction=0.032, pad=0.02)
    cbar.set_label("Paired Cohen's dz (Stop - Matched Wins)", fontsize=7.5)

    plt.tight_layout()
    p2 = CHART_DIR / "fig02_matching_sensitivity_12configs_and_smd.png"
    fig.savefig(p2, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out_paths.append(p2)

    # --- FIG 03: Full m=243 BH-FDR Audit & Verdict Forest Plot ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.4), gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor("white")

    stat_df = data["stat_243"]
    spot_feats = [
        "M5_Dir_RSISlope5", "M5_Dir_CCISlope5", "M5_Dir_ROC5_ATR", "Gann_M15_FanDir_Aligned",
        "Gann_H4_WaveBars_Num", "H1_BB_Width_ATR", "H4_Dir_Stoch_K", "H1_Dir_RSI",
        "M1_ATR", "Gann_FanAligned_Count_6TF", "H1_Dir_BB_Position",
        "M30_Dir_MACD_Signal_ATR", "DivPriceSlope", "Has_MID_MAJOR_Reg", "Has_Any_Hidden_SameP3",
    ]
    sp = stat_df.set_index("Feature").loc[spot_feats].reset_index()
    y_p = np.arange(len(sp))[::-1]
    v_cols = {"VALIDATED": "#15803D", "PARTIALLY_VALIDATED": "#D97706", "INCONCLUSIVE": "#6366F1", "REJECTED": "#B91C1C"}

    ax1.axvline(0.0, color="#334155", linestyle="-", lw=1.0)
    for idx, r in sp.iterrows():
        yp = y_p[idx]
        c = v_cols[r["Phase43_Verdict"]]
        ax1.errorbar(r["PairA_dz"], yp + 0.14, xerr=[[r["PairA_dz"] - r["PairA_dz_CI95_Lo"]], [r["PairA_dz_CI95_Hi"] - r["PairA_dz"]]],
                     fmt="o", color=c, ecolor=c, elinewidth=1.4, capsize=3, markersize=6, zorder=4)
        ax1.scatter([r["PairC_LFO_dz"]], [yp - 0.16], color="#0F2942", marker="D", s=34, zorder=5)
        ax1.text(0.68, yp, r["Phase43_Verdict"].replace("_", " "), va="center", ha="left", fontsize=7.0, fontweight="bold", color=c)

    # Legend proxies
    for lbl, col in [("VALIDATED (4 total)", "#15803D"), ("PARTIALLY VALIDATED", "#D97706"), ("INCONCLUSIVE", "#6366F1"), ("REJECTED", "#B91C1C")]:
        ax1.scatter([], [], color=col, marker="o", s=40, label=lbl)
    ax1.scatter([], [], color="#0F2942", marker="D", s=34, label="Method C Regime-LFO dz")

    ax1.set_yticks(y_p)
    ax1.set_yticklabels(sp["Feature"], fontsize=7.8)
    ax1.set_xlim(-0.55, 1.05)
    ax1.set_xlabel("Paired Effect Size Cohen's dz (Stop - Matched Wins, 95% CI)", fontsize=8.6, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Phase 4.3 Independent Scientific Verdicts\n(13 Spotlight + 2 New Validated Discoveries: M5_ROC5 & Gann_M15)", fontsize=9.3, fontweight="bold", color="#0F2942")
    ax1.grid(axis="x", linestyle="--", alpha=0.4)
    ax1.legend(loc="lower left", fontsize=6.9, framealpha=0.92)

    # Right panel: Phase 4.2 m=50 vs Phase 4.3 m=243 BH-FDR Inflation Audit!
    both50 = stat_df[stat_df["In_Phase42_Paired50"] == 1].dropna(subset=["Phase42_Pair50_FDR_q", "PairA_BH_FDR_q"]).copy()
    x42 = both50["Phase42_Pair50_FDR_q"].to_numpy(float)
    y43 = both50["PairA_BH_FDR_q"].to_numpy(float)
    c_dots = [v_cols[v] for v in both50["Phase43_Verdict"]]
    ax2.scatter(x42, y43, c=c_dots, s=46, alpha=0.88, edgecolor="#1E293B", linewidth=0.5, zorder=4)
    ax2.axvline(0.05, color="#B91C1C", linestyle="--", lw=1.1, label="Phase 4.2 q=0.05 (m=50)")
    ax2.axhline(0.05, color="#0D6E6E", linestyle="--", lw=1.1, label="Phase 4.3 q=0.05 (full m=243)")
    ax2.plot([0, 0.5], [0, 0.5], color="#94A3B8", linestyle=":", lw=1.0)
    # Shade false-survival zone: x42 < 0.05 AND y43 >= 0.05
    ax2.fill_between([0, 0.05], 0.05, 0.50, color="#FEF2F2", alpha=0.65, zorder=1)
    n_demoted = int(((x42 < 0.05) & (y43 >= 0.05)).sum())
    ax2.text(0.06, 0.42, f"Post-Selection Bias Zone:\n{n_demoted} features passed Phase 4.2\n(m=50) q<0.05, but FAIL\nfull m=243 BH-FDR!",
             fontsize=7.6, fontweight="bold", color="#991B1B",
             bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#FCA5A5"))
    ax2.set_xlim(-0.005, 0.35)
    ax2.set_ylim(-0.005, 0.50)
    ax2.set_xlabel("Phase 4.2 Paired BH-FDR q (cherry-picked m=50)", fontsize=8.5, fontweight="bold", color="#0F2942")
    ax2.set_ylabel("Phase 4.3 Full-Family BH-FDR q (all m=243)", fontsize=8.5, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Proof of Phase 4.2 Multiple-Testing Bias\n(m=50 vs Full m=243 No-Replacement BH-FDR)", fontsize=9.3, fontweight="bold", color="#0F2942")
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax2.legend(loc="lower right", fontsize=7.3)

    plt.tight_layout()
    p3 = CHART_DIR / "fig03_statistical_verdicts_243_features_fdr.png"
    fig.savefig(p3, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out_paths.append(p3)

    # --- FIG 04: Heavy-Step Risk Matrix & Pre-Entry Risk-Signature Divergence ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 4.9))
    fig.patch.set_facecolor("white")

    tr = data["step_trans"]
    x_s = np.arange(len(tr))
    pnls = tr["ExactStep_TruePnL_USD"].to_numpy(float) / 1000.0
    p_cols = ["#15803D" if v >= 0 else "#B91C1C" for v in pnls]
    bars = ax1.bar(x_s, pnls, color=p_cols, width=0.52, alpha=0.88, edgecolor="#1E293B", lw=0.7, label="Net True PnL ($ thousands)")
    ax1.axhline(0, color="#0F172A", lw=0.9)
    for b, v in zip(bars, pnls):
        off = 0.8 if v >= 0 else -1.8
        ax1.text(b.get_x() + b.get_width() / 2, v + off, f"${v:+.1f}k", ha="center", va="bottom" if v >= 0 else "top", fontsize=8.0, fontweight="bold", color="#0F172A")

    ax1b = ax1.twinx()
    fail_r = tr["Cond_TotalFailure_Given_GE_k_Pct"].to_numpy(float)
    ax1b.plot(x_s, fail_r, color="#0F2942", marker="o", linewidth=2.2, markersize=6.5, label="Cond. Total Failure Rate P(Fail | Step>=k)")
    for i, fr in enumerate(fail_r):
        dx = -0.18 if i == 3 else 0.0
        dy = 2.6 if i != 3 else 2.8
        ax1b.annotate(f"{fr:.1f}%", xy=(i, fr), xytext=(i + dx, fr + dy), ha="center", fontsize=7.8, fontweight="bold", color="#0F2942",
                      bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.85))
    ax1.set_xticks(x_s)
    ax1.set_xticklabels([f"Step {k}\n(n={int(n):,})" for k, n in zip(range(1, 6), tr["N_ExactMaxStep"])], fontsize=8.2)
    ax1.set_ylim(-32, 17)
    ax1b.set_ylim(0, 38)
    ax1.set_ylabel("Exact-Step True PnL ($ Thousands)", fontsize=8.8, fontweight="bold", color="#334155")
    ax1b.set_ylabel("Conditional Total Failure Rate (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Step 1–5 PnL Cliff & Conditional Failure Hazard\nStep 1–3: +$20.5k vs Step 4–5: -$30.5k (Net -$10,001.37)", fontsize=9.2, fontweight="bold", color="#0F2942")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    # Right panel: Pre-Entry Risk Signature Divergence across Targets!
    rk = data["step_risk"].set_index("Feature")
    key_drivers = [
        "M1_Dir_EMA200DistATR", "M5_Dir_EMA50Slope5ATR", "M15_Dir_RSI",
        "M5_Dir_RSISlope5", "Gann_M15_FanDir_Aligned", "M1_ATR", "H4_ATR_Pct",
    ]
    tgts = ["AUC_ReachStep2", "AUC_ReachStep3", "AUC_ReachStep4", "AUC_ReachStep5", "AUC_AccountStop_105", "AUC_MarginStress_lt500"]
    tgt_lbls = ["Reach\nStep 2", "Reach\nStep 3", "Reach\nStep 4", "Reach\nStep 5", "Account\nStop (105)", "Margin\n<500%"]
    # Plot directional separation |AUC - 0.5| + 0.5 so strength is directly comparable, with sign arrow!
    mat_abs = np.zeros((len(key_drivers), len(tgts)))
    mat_raw = np.zeros((len(key_drivers), len(tgts)))
    for i, f in enumerate(key_drivers):
        for j, t in enumerate(tgts):
            v = float(rk.at[f, t])
            mat_raw[i, j] = v
            mat_abs[i, j] = max(v, 1.0 - v)
    im2 = ax2.imshow(mat_abs, cmap="YlGnBu", vmin=0.50, vmax=0.72, aspect="auto")
    for i in range(len(key_drivers)):
        for j in range(len(tgts)):
            vr = mat_raw[i, j]
            va = mat_abs[i, j]
            sgn = "+" if vr >= 0.5 else "-"
            tc = "white" if va > 0.62 else "#0F172A"
            ax2.text(j, i, f"{va:.3f}\n({sgn})", ha="center", va="center", fontsize=7.0, fontweight="bold" if va >= 0.58 else "normal", color=tc)
    ax2.set_xticks(range(len(tgts)))
    ax2.set_xticklabels(tgt_lbls, fontsize=7.8)
    ax2.set_yticks(range(len(key_drivers)))
    ax2.set_yticklabels(key_drivers, fontsize=7.8)
    ax2.set_title("B. Pre-Entry Risk Signature Divergence (|AUC|)\nEarly Steps (M1 EMA200) != Terminal Stop (M5 Slope / ATR)", fontsize=9.2, fontweight="bold", color="#0F2942")
    cbar2 = fig.colorbar(im2, ax=ax2, fraction=0.036, pad=0.02)
    cbar2.set_label("Unsigned ROC-AUC Strength", fontsize=7.5)

    plt.tight_layout()
    p4 = CHART_DIR / "fig04_heavy_step_risk_matrix_and_drivers.png"
    fig.savefig(p4, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out_paths.append(p4)

    # --- FIG 05: Nested Purged + Embargoed Walk-Forward OOS Results ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.7))
    fig.patch.set_facecolor("white")

    wf = data["walkforward"]
    wf_f = wf[(wf["Target"] == "TotalFailure_106") & (wf["Fold"] != "POOLED_OOS_2018_2026")]
    fold_order = ["Fold1_2018_2019", "Fold2_2020_2021H1", "Fold3_2021H2_2022", "Fold4_2023_2024H1", "Fold5_2024H2_2026"]
    fold_lbls = ["2018–19", "2020–21H1", "2021H2–22", "2023–24H1", "2024H2–26"]
    x_f = np.arange(len(fold_order))

    m_styles = [
        ("M1_Single_M5_RSISlope5", "M1: Single M5_RSISlope5", "#0D6E6E", "o", "-"),
        ("M2_Orthogonal_2Factor", "M2: 2-Factor Orthogonal (M5+GannM15)", "#2563EB", "s", "-"),
        ("M3_2Factor_Plus_LogM1ATR", "M3: 2-Factor + Log(M1_ATR)", "#7C3AED", "^", "-"),
        ("M4_Nested_AutoTopK_L2_243", "M4: Blind Auto-Screen TopK (243 -> OVERFITS)", "#DC2626", "x", "--"),
    ]
    for mkey, mlbl, col, mk, ls in m_styles:
        sub = wf_f[wf_f["Model"] == mkey].set_index("Fold").loc[fold_order]
        ax1.plot(x_f, sub["OOS_ROC_AUC"], label=mlbl, color=col, marker=mk, linestyle=ls, linewidth=2.0, markersize=6)
    ax1.axhline(0.50, color="#64748B", linestyle=":", lw=1.2, label="Random Baseline (AUC=0.50)")
    ax1.set_xticks(x_f)
    ax1.set_xticklabels(fold_lbls, fontsize=8.4)
    ax1.set_ylim(0.34, 0.87)
    ax1.set_ylabel("Strict OOS ROC-AUC (TotalFailure n=106)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax1.set_title("A. Fold-by-Fold Purged + 48h-Embargoed Walk-Forward\nParsimonious Validated Factors Beat 243-Feature Blind ML", fontsize=9.2, fontweight="bold", color="#0F2942")
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(loc="lower left", fontsize=7.0, framealpha=0.92)

    # Right panel: Pooled OOS 2018-2026 Performance Comparison (AUC + PR-Lift + Top-20% Capture)
    pool_tf = wf[(wf["Target"] == "TotalFailure_106") & (wf["Fold"] == "POOLED_OOS_2018_2026")].set_index("Model")
    m_keys = [m[0] for m in m_styles]
    m_short = ["M1\nM5 Slope", "M2\n2-Factor", "M3\n2-Fac+ATR", "M4\nAuto243"]
    pr_lifts = [float(pool_tf.at[k, "OOS_PR_Lift"]) for k in m_keys]
    t20_caps = [float(pool_tf.at[k, "Top20Pct_FailCapture_Pct"]) for k in m_keys]
    aucs_p = [float(pool_tf.at[k, "OOS_ROC_AUC"]) for k in m_keys]
    b_cols = ["#0D6E6E", "#2563EB", "#7C3AED", "#DC2626"]
    xb = np.arange(len(m_keys))
    bars = ax2.bar(xb, t20_caps, color=b_cols, width=0.52, alpha=0.86, edgecolor="#1E293B", lw=0.7)
    ax2.axhline(20.0, color="#64748B", linestyle="--", lw=1.1, label="Random Top-20% Capture (20.0%)")
    for b, cap, aucv, prl in zip(bars, t20_caps, aucs_p, pr_lifts):
        ax2.text(b.get_x() + b.get_width() / 2, cap + 0.8, f"{cap:.1f}%\nAUC={aucv:.3f}\nPR={prl:.2f}x", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#0F172A")
    ax2.set_xticks(xb)
    ax2.set_xticklabels(m_short, fontsize=8.4)
    ax2.set_ylim(0, 44)
    ax2.set_ylabel("Top-20% Risk Score Failure Capture (%)", fontsize=8.8, fontweight="bold", color="#0F2942")
    ax2.set_title("B. Pooled OOS 2018–2026 (n=4,693, 83 Failures)\nDisclosure: Internal Stress Test — No Untouched Holdout", fontsize=9.2, fontweight="bold", color="#0F2942")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.legend(loc="upper right", fontsize=7.6)

    plt.tight_layout()
    p5 = CHART_DIR / "fig05_nested_walkforward_purged_embargo.png"
    fig.savefig(p5, dpi=220, bbox_inches="tight")
    plt.close(fig)
    out_paths.append(p5)

    print(f"[07] Generated 5 executive charts: {[p.name for p in out_paths]}")
    return out_paths


# ==============================================================================
# 2. DELIVERABLE 3 — MULTI-SHEET FORMATTED EXCEL WORKBOOK (12 SHEETS)
# ==============================================================================
def build_excel_workbook(xlsx_path: Path, data: dict[str, pd.DataFrame]) -> None:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    hdr_fill = PatternFill("solid", fgColor="0F2942")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    alt_fill = PatternFill("solid", fgColor="F1F5F9")
    thin = Side(style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    verdict_fills = {
        "VALIDATED": PatternFill("solid", fgColor="DCFCE7"),
        "PARTIALLY_VALIDATED": PatternFill("solid", fgColor="FEF3C7"),
        "INCONCLUSIVE": PatternFill("solid", fgColor="E0E7FF"),
        "REJECTED": PatternFill("solid", fgColor="FEE2E2"),
    }

    exec_summary = pd.DataFrame([
        {"Dimension": "Project / Phase", "Value": "FAM Phase 4.3 — Independent Scientific Validation & Exact Signal Identity", "AuditStatus": "COMPLETE"},
        {"Dimension": "Raw Source Commit", "Value": "ea0d114d59b22242039443232e2a006bc98a29a9 + FAM_Research_3_6B_fix2_PNG.mq5", "AuditStatus": "VERIFIED"},
        {"Dimension": "Audited Phase 4.2 Commit", "Value": "f79ac6e5a263600852444a41c48eaeaa6cb3d7ee (read-only reference)", "AuditStatus": "AUDITED"},
        {"Dimension": "Active Working Branch", "Value": "arena/a9d26105-fam (fixed by Arena platform; main untouched; .mq5 untouched)", "AuditStatus": "DISCLOSED"},
        {"Dimension": "Total Executed Setups", "Value": "6,341 (6,235 TP | 105 ACCOUNT_STOP | 1 BROKER_STOP_OUT SetupID=6341)", "AuditStatus": "100% REPRODUCED"},
        {"Dimension": "True Total PnL & Final Balance", "Value": "-$10,001.37 (Closed -$9,876.80 + Setup 6341 -$124.57) -> Final Balance -$1.37", "AuditStatus": "PENNY-EXACT"},
        {"Dimension": "Exact Execution Pivot Identity", "Value": "6,341/6,341 (100.00%) verified in RX_Features + Journal + R33 (MINOR only)", "AuditStatus": "PROVEN"},
        {"Dimension": "DivCand Join Tiers (1,118,248 rows)", "Value": "Tier-A MINOR: 3,653 | Tier-A Other-Scale: 226 | Tier-B Logger Div: 2,462 (99.0% LineClear fail)", "AuditStatus": "PROVEN"},
        {"Dimension": "Phase 4.2 Matching Reuse Audit", "Value": "525 slots = 499 unique wins (473 x1 + 26 x2 unadjusted reuse)", "AuditStatus": "CORRECTED"},
        {"Dimension": "Phase 4.2 Multiple-Testing Audit", "Value": "Tested only m=50 cherry-picked features in paired analysis -> ~4.6x FDR bias vs full m=243", "AuditStatus": "CORRECTED"},
        {"Dimension": "Phase 4.3 Strict Verdicts (m=243)", "Value": "VALIDATED: 4 (2 orthogonal mechanisms) | PARTIALLY: 44 | INCONCLUSIVE: 17 | REJECTED: 178 | EXCLUDED: 2", "AuditStatus": "ISSUED"},
        {"Dimension": "Validated Phase-5 Candidates", "Value": "1) M5 5-Bar Slope (M5_Dir_RSISlope5 anchor, M5_Dir_CCISlope5, M5_Dir_ROC5_ATR) | 2) Gann_M15_FanDir_Aligned", "AuditStatus": "APPROVED_FOR_P5_ONLY"},
        {"Dimension": "Future-Leak Causality Audit", "Value": "0 true leaks across RX/PO/DivCand/Gann; QCNoFutureLeak=0 reproduced 6,341/6,341 (MQL5 L19015/L22876 bug)", "AuditStatus": "PROVEN"},
        {"Dimension": "Nested Purged+Embargoed Walk-Forward", "Value": "Pooled OOS 2018-2026 AUC: M1=0.614, M2=0.623, M3=0.659 vs Blind Auto-243 M4=0.539 (overfits)", "AuditStatus": "STRESS_TESTED"},
        {"Dimension": "Untouched Holdout Disclosure", "Value": "NO untouched post-2026 holdout exists; 2014-2026 inspected in Phase 4.2 -> Prospective OOS required in Phase 5", "AuditStatus": "MANDATORY_WARNING"},
        {"Dimension": "Real-Candle Coverage (Zero Synthetic)", "Value": "138/6,341 (2014.01-2014.05 real ticks, Close err=0.0000); 6,203 missing OHLC (zero synthetic candles made)", "AuditStatus": "VERIFIED"},
    ])

    sheets = [
        ("00_Executive_Summary", exec_summary),
        ("01_Reproduction_Audit", data["repro_audit"]),
        ("02_Pivot_Identity_Summary", data["tier_sum"]),
        ("03_Matching_12Configs", data["match_design"]),
        ("04_Matching_SMD_Balance", data["balance"]),
        ("05_Spotlight_13_Verdicts", data["spot_13"]),
        ("06_All_243_Feature_Stats", data["stat_243"]),
        ("07_Step_Risk_Matrix", data["step_trans"]),
        ("08_Step_Risk_243_Drivers", data["step_risk"]),
        ("09_PostEntry_Mgmt_Only", data["post_entry"]),
        ("10_Causality_And_WalkFwd", data["walkforward"]),
        ("11_Real_OHLC_Parity", data["ohlc_parity"]),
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
                if isinstance(val, str) and val in verdict_fills:
                    c.fill = verdict_fills[val]
                    c.font = Font(name="Calibri", size=9.5, bold=True)
                elif i % 2 == 0:
                    c.fill = alt_fill
                if isinstance(val, float):
                    c.number_format = "0.0000" if abs(val) < 10 else "#,##0.00"

        for j, col_name in enumerate(cols, start=1):
            max_len = max([len(str(col_name))] + [len(str(x)) for x in sdf[col_name].head(60).tolist()])
            ws.column_dimensions[get_column_letter(j)].width = min(max(max_len + 3, 12), 46)

    wb.save(xlsx_path)
    print(f"[07] Saved Deliverable 3: {xlsx_path} ({xlsx_path.stat().st_size:,} bytes, {len(sheets)} sheets)")


# ==============================================================================
# 3. DELIVERABLE 8 — PERSIAN DISCREPANCY & AUDIT REPORT (MARKDOWN)
# ==============================================================================
def build_discrepancy_md(md_path: Path, data: dict[str, pd.DataFrame]) -> None:
    repro = data["repro_audit"]
    repro_lines = ["| # | شاخص / ادعای فاز ۴.۲ | مقدار گزارش‌شده در فاز ۴.۲ | مقدار بازتولید مستقل در فاز ۴.۳ | اختلاف | علت ریشه‌ای و وضعیت |",
                   "|---:|---|---|---|---|---|"]
    for i, r in enumerate(repro.itertuples(index=False), 1):
        repro_lines.append(f"| {i} | {r.Metric} | `{r.Phase_4_2_Reported}` | `{r.Phase_4_3_Reproduced}` | `{r.Difference}` | **{r.AuditStatus}** — {r.RootCause_And_Notes} |")

    md = f"""# گزارش مستقل مغایرت‌ها و خطاهای روش‌شناختی (FAM فاز ۴.۳ در برابر فاز ۴.۲)

**تاریخ تهیه:** 2026-12-15  
**مرجع خام بازتولید:** `ea0d114d59b22242039443232e2a006bc98a29a9` + کد دقیق `FAM_Research_3_6B_fix2_PNG.mq5` (blob `e39e129b`)  
**گزارش ممیزی‌شده:** فاز ۴.۲ (`f79ac6e5a263600852444a41c48eaeaa6cb3d7ee`)  
**شاخه اجرایی:** `arena/a9d26105-fam` (ثابت‌شده توسط پلتفرم Arena؛ شاخه `main` و تمام فایل‌های `.mq5` بدون هرگونه تغییر)

---

## ۱. جمع‌بندی اجرایی ممیزی (چرا ممیزی مستقل فاز ۴.۳ ضروری بود؟)

بازتولید کامل از صفر نشان داد که **اعداد پایه حسابداری و شمارش‌های خام فاز ۴.۲** (`6,341` ستاپ، `6,235` TP، `105` `ACCOUNT_STOP`، `1` `BROKER_STOP_OUT`، سود/زیان `-$9,876.80` بسته و `-$10,001.37` واقعی) **۱۰۰٪ درست و قابل تکرار هستند**. با این حال، ممیزی عمیق کد MQL5 و بازآزمایی آماری فاز ۴.۳ **۱۰ مغایرت یا کاستی روش‌شناختی کلیدی** را آشکار کرد که بدون اصلاح آن‌ها، تعدادی از فرضیه‌های ضعیف یا مصنوعی به اشتباه وارد فاز ۵ می‌شدند.

---

## ۲. جدول کامل بازتولید مستقل شاخص‌های کلیدی (فاز ۴.۲ در برابر فاز ۴.۳)

{chr(10).join(repro_lines)}

---

## ۳. تشریح دقیق ۱۰ مغایرت و کشف جدید فاز ۴.۳

### مغایرت ۱ (بحرانی — هویت پیوت و آلودگی داده‌های `DivCand`):
- **ادعای ضمنی فاز ۴.۲:** اتصال جدول `DivCand` (`1,118,248` ردیف) روی `(P3Time, Side)` منجر به `3,653` تطابق `Tier-A MINOR`، `226` تطابق `Other-Scale` و `2,462` تطابق `Tier-B` شد و روی امتیازهای `DC_QualityScore` و `DC_ProminenceScore` تحلیل صورت گرفت.
- **کشف قطعی فاز ۴.۳ (کدکاوی خط‌به‌خط MQL5):**
  1. **۱۰۰٪ (`6,341/6,341`) پیوت‌های واقعی اجرا** در `RX_Features` با ژورنال (`DIVERGENCE_TXT_SIGNAL`) و `FAM_R33` تطابق کامل دارند و همه `6,341` اجرا صرفاً `DIVERGENCE_TXT_MINOR` بوده‌اند (حتی `226` مورد `Other-Scale` نیز در اجرا `MINOR` بودند!).
  2. بین تابع اجرای زنده `ReferenceFindPattern` (`L16981`) و لاگر تحقیقاتی `ReferenceResearchFindBest` (`L16806`) **۴ تفاوت کدی** وجود دارد (جستجوی نخستین `(i,j)` معتبر در برابر بیشینه `QualityScore`؛ گیت سخت `LineClear` در برابر پرچم غیرفعال؛ قفل هم‌پوشانی `a.pi <= state.active_end`؛ گیت سخت `CheckZoneConfig`).
  3. **۹۹.۰٪ (`2,437/2,461`) ردیف‌های `Tier-B`** به این دلیل دچار واگرایی پیوت `(P1', P2')` شده‌اند که لاگر تحقیقاتی یک واگرایی عریض‌تر (`56.95` در برابر `42.75` کندل) را انتخاب کرده که در تست `LineClearPass` **رد شده است (`0`)**!
  4. **نتیجه مهلک روی امتیازهای `DivCand`:** با حذف `2,462` ردیف آلوده `Tier-B`، روی `3,879` معامله دارای تطابق دقیق سه‌پیوت (`Tier-A`)، هر دو امتیاز **`DC_QualityScore` (`MW p = 0.2239`)** و **`DC_ProminenceScore` (`MW p = 0.1582`) کاملاً بی‌معنی (`REJECTED`)** می‌شوند!

### مغایرت ۲ (بحرانی — تکرار بردها در مطالعه جفت‌سازی ۵۲۵تایی):
- **فاز ۴.۲:** ۵۲۵ اسلات جفت‌شده برای ۱۰۵ استاپ (نسبت ۱:۵) بدون گزارش صریح تکرار و بدون تعدیل واریانس وابستگی ساخته شد.
- **بازتولید فاز ۴.۳:** ممیزی فایل `05_matched_525_stop_win_pairs.csv` نشان داد این ۵۲۵ اسلات تنها شامل **`499` برد یکتا** بوده است (`473` برد یک‌بار و **`26` برد دو بار**) که بدون تعدیل همبستگی کنترل مشترک تحلیل شده بودند.
- **اصلاح فاز ۴.۳:** اجرای ۳ روش مستقل (روش A: بدون جایگذاری بهینه سراسری با `linear_sum_assignment` و **۵۲۵ برد کاملاً یکتا**؛ روش B: با جایگذاری + تعدیل دقیق کوواریانس کنترل مشترک و اندازه نمونه موثر `Kish N_eff`؛ روش C: کنترل رژیم بازار با Leave-Family-Out غیرچرخشی) در ۴ پنجره سخت‌گیرانه `±30, ±90, ±180, ±365` روز بدون هیچ‌گونه گسترش پنهان پنجره.

### مغایرت ۳ (بحرانی — سوگیری پس‌انتخاب `m=50` در برابر `m=243` در اصلاح BH-FDR):
- **فاز ۴.۲:** در بخش جفت‌سازی (`05_match_525_wins_and_build_visual_atlas.py`) تنها **`50` ویژگی دست‌چین‌شده** پس از مشاهده آزمون‌های تک‌متغیره وارد آزمون جفتی و BH-FDR شدند؛ این کار مقادیر `FDR q` را حدود **۴.۶ برابر خوش‌بینانه‌تر** از آزمون کامل `m=243` نشان داد!
- **اثر اصلاح در فاز ۴.۳:** با آزمون کامل هر **`243` ویژگی واجدشرایط** (`2` ویژگی نامعتبر `ChangeOfCharacterFlag` با واریانس صفر و `ExactMatched_DC_QualityScore` با ۳۸.۸٪ نبودداده حذف شدند):
  - **`H1_BB_Width_ATR`** (`PairA q = 0.0633`, `Holm p = 0.608`, `PairC LFO p = 0.071`) به `PARTIALLY_VALIDATED` تنزل یافت.
  - **`H1_Dir_BB_Position`** (`PairA q = 0.0851` + **تغییر علامت بین دوره ۲۰۱۴–۲۰۱۹ و ۲۰۲۰–۲۰۲۶!**) به `INCONCLUSIVE` تنزل یافت.
  - **`H4_Dir_Stoch_K`** (`q = 0.1124`) و **`H1_Dir_RSI`** (`q = 0.1064`, `PairC p = 0.244`) به `PARTIALLY_VALIDATED` تنزل یافتند.
  - **`M30_Dir_MACD_Signal_ATR`** (`q = 0.1234`, `BlockBoot p = 0.059`, `PairC p = 0.051`) به **`REJECTED`** تنزل یافت.
  - در مقابل، ۲ ویژگی جدید که در فهرست ۵۰تایی فاز ۴.۲ اصلاً نبودند (**`M5_Dir_ROC5_ATR`** و **`Gann_M15_FanDir_Aligned`**) از تمامی آزمون‌های سخت‌گیرانه فاز ۴.۳ سربلند بیرون آمدند و **`VALIDATED`** شدند!

### مغایرت ۴ (بحرانی — فروپاشی کامل `DivPriceSlope` زیر کنترل رژیم و داده‌های پرت):
- **فاز ۴.۲:** برای `DivPriceSlope` اندازه اثر تک‌متغیره بزرگ (`d = +0.673`) گزارش شد.
- **فاز ۴.۳:** این اثر **۱۰۰٪ مصنوعی و ناشی از تورم قیمت اسمی طلا (`$1,200 -> $4,600`) و چولگی راست شدید** بود. در روش A (`Wilcoxon p = 0.115`, `q = 0.283`) و روش C کنترل رژیم (**`p = 0.9198`!**) کاملاً نابود شد (`0/12` پیکربندی در Wilcoxon) -> حکم قطعی **`REJECTED`**.

### مغایرت ۵ (مهم — ناپایداری پنجره‌ای `Gann_H4_WaveBars_Num`):
- در پنجره وسیع `±365` روز `Gann_H4_WaveBars_Num` از `PairA BH-FDR q = 0.0451` و `PairC p = 0.0090` عبور می‌کند، اما در پنجره‌های محلی تنگ‌تر (`±30d` و `±90d`) **فرو می‌ریزد (`C90 p = 0.4506`) و حتی در یک پیکربندی تغییر علامت می‌دهد (`7/12` Wilcoxon، `SignConsistent = 0`)**. بنابراین برخلاف ظاهر اولیه، به **`PARTIALLY_VALIDATED` (حساس به پنجره و رژیم)** محدود شد.

### مغایرت ۶ (مهم — ابهام در `ConfirmDelaySec = 60s`):
- **فاز ۴.۲:** ذکر شده بود `ConfirmDelaySec` در ۱۰۰٪ موارد ۶۰ ثانیه است.
- **فاز ۴.۳:** مقدار دقیق **`6,327 / 6,341` (`99.78%`)** برابر `60s` است و در **`14` معامله (`0.22%`)** که پیوت P3 درست پیش از شکاف رول‌اوور روزانه یا آخر هفته قرار داشته، تاخیر تایید بین `120s` تا `180,060s` بوده است.

### مغایرت ۷ (مهم — شمارش دقیق استاپ‌ها در دوره ۱ و ۲):
- بر مبنای `SignalTime`، دوره اول (`2014–2019`) شامل **`31` استاپ از `2,571` معامله (`1.206%`)** و دوره دوم (`2020–2026`) شامل **`74` استاپ از `3,769` معامله (`1.963%`)** است (در برخی ارجاعات روایی `32/73` ذکر شده بود).

### مغایرت ۸ (بسیار مهم — اثبات ریشه کدی باگ `QCNoFutureLeak = 0` / `QCValid = 0`):
- **فاز ۴.۳ (اثبات خط‌به‌خط MQL5):** در خط `19015` (`ReferenceHandleSignal`) زمان کندل بسته‌شده `bar.time` (`t1`) به جای `TimeCurrent()` (`t0`) به عنوان `sn.entry_time` پاس داده می‌شود. سپس در خط `22876` (`Fill_QC`) شرط `if(... || t0 > sn.entry_time)` چون `t0 = M1_FormingBarTime` همیشه ۱ دقیقه جلوتر از `t1` است، در **`6,341 / 6,341` (`100.00%`)** موارد خطای کاذب `bars_strictly_closed = false` -> `QCNoFutureLeak = 0` -> `QCValid = 0` تولید می‌کند؛ در حالی که ممیزی مستقل روی هر ۶ تایم‌فریم ثابت کرد **صفر نشت آینده واقعی (`0 / 98,582` بررسی)** رخ داده است.

### مغایرت ۹ (بسیار مهم — راستی‌آزمایی `EMA20` در برابر `EMA30` و `ATR4` در برابر `ATR14` با تیک واقعی):
- با تجمیع `111,448` کندل واقعی M1 از آرشیو تیک ۲۰۱۴ و مقایسه روی هر `138` معامله پوشش‌داده‌شده، به شکل عددی ثابت شد: `M1 Close` خطای میانه `0.0000 USD`، **`M1_ATR` در دیتاست دقیقاً `ATR(4)`** (`err=0.032 USD`) و **`ATRDistance` دقیقاً `ATR(14) × 2.50`** (`err=0.0024 USD`) است، و PNGها `EMA(30)` رسم می‌کنند در حالی که دیتاست `EMA(20)` دارد (`err=0.0023 USD`).

### مغایرت ۱۰ (بسیار مهم — پرونده کامل `SetupID=6341` و جداسازی از `ACCOUNT_STOP`):
- زیان واقعی `-$124.57` سنت‌به‌سنت از ژورنال بازتولید شد (`Deal #25765: -$61.47` + `Deal #25764: -$63.10` = `-$124.57` -> موجودی نهایی `-$1.37` در سطح مارجین `-4.90%`). ثابت شد `OnDeinit` صرفاً به دلیل `RuntimePositionCount=0` این ورشکستگی واقعی را `EOT_OPEN (0.00)` ثبت کرده بود.

---

## ۴. هشدارهای حاکمیتی که در فاز ۴.۳ به شکل صریح تثبیت شدند
1. **هیچ هولدآوت دست‌نخورده (Untouched Holdout) پس از ۲۰۲۶ وجود ندارد:** کل داده `2014–2026` پیش‌تر در فاز ۴.۲ مشاهده شده است؛ بنابراین نتایج Walk-Forward تو در تو (`AUC = 0.614–0.659`) یک آزمون فشار زمانی بدون نشت داخلی هستند و نه تایید نهایی آینده‌نگر.
2. **هیچ زیرمجموعه تاریخی معادل بک‌تست واقعی MT5 نیست:** فیلترکردن ردیف‌های تاریخی، هم‌پوشانی و قفل هم‌جهت (`894` سیگنال مسدودشده `SAME_DIRECTION_SETUP_ACTIVE`) را بازشبیه‌سازی نمی‌کند.
3. **هیچ تغییری در EA عملیاتی یا `main` اعمال نشده و نباید اعمال شود** تا زمانی که آزمون آینده‌نگر و بک‌تست واقعی MT5 در فاز ۵ انجام گیرد.
"""
    md_path.write_text(md, encoding="utf-8")
    print(f"[07] Saved Deliverable 8: {md_path} ({md_path.stat().st_size:,} bytes)")


# ==============================================================================
# 4. DELIVERABLE 1 — COMPREHENSIVE PERSIAN SCIENTIFIC VALIDATION REPORT (MD)
# ==============================================================================
def build_main_report_md(md_path: Path, data: dict[str, pd.DataFrame]) -> None:
    spot = data["spot_13"]
    stat = data["stat_243"]
    mdes = data["match_design"]
    tr = data["step_trans"]
    wf_pool = data["walkforward"][data["walkforward"]["Fold"] == "POOLED_OOS_2018_2026"]
    caus = data["causality"]
    par = data["ohlc_parity"]

    # Build Spotlight-13 + 2 New Discoveries Markdown table
    all15 = list(spot["Feature"]) + ["M5_Dir_ROC5_ATR", "Gann_M15_FanDir_Aligned"]
    s15 = stat.set_index("Feature").loc[all15].reset_index()
    t15_lines = [
        "| ویژگی (Feature) | خانواده | ROC-AUC | PR-Lift | Univar q (m=243) | PairA dz | PairA q (m=243) | Holm p | BlockBoot p | PairC LFO p | BUY/SELL | Era1/2 | حکم نهایی فاز ۴.۳ | مجوز ورود به فاز ۵؟ |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|:---:|---|---|",
    ]
    for r in s15.itertuples(index=False):
        p5_allow = "بله — کاندید اصلی" if r.Phase43_Verdict == "VALIDATED" else ("فقط پایش/رژیم" if r.Feature in ["M1_ATR", "H1_BB_Width_ATR", "Gann_H4_WaveBars_Num"] else "خیر — کنارگذاری")
        t15_lines.append(
            f"| `{r.Feature}` | {r.Family} | {r.ROC_AUC:.4f} | {r.PR_AUC_Lift:.2f}x | {r.Univar_BH_FDR_q:.4f} | "
            f"{r.PairA_dz:+.3f} | {r.PairA_BH_FDR_q:.4f} | {r.PairA_Holm_p:.4f} | {r.PairA_BlockBoot_p:.3f} | "
            f"{r.PairC_LFO_Wilcoxon_p:.4f} | {'✓' if r.BUY_SELL_SameSign else '✗'} | {'✓' if r.Era_SameSign else '✗'} | "
            f"**{r.Phase43_Verdict}** | {p5_allow} |"
        )

    # Matching 12-config table
    m_lines = [
        "| روش جفت‌سازی | پنجره | اسلات جفت‌شده | کسری (Shortfall) | برد یکتا | برد تکراری | Kish N_eff | میانگین \\|SMD\\| | بیشینه \\|SMD\\| | متعادل (<0.10) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for r in mdes.itertuples(index=False):
        m_lines.append(
            f"| `{r.Method}` | ±{r.WindowDays}d | {r.MatchedSlots}/525 | {r.ShortfallSlots} | {r.UniqueWins} | "
            f"{r.ReusedUniqueWins} | {r.Kish_Effective_Win_N:.1f} | {r.Mean_AbsSMD_12Covs:.3f} | {r.Max_AbsSMD_12Covs:.3f} | {r.Covs_Balanced_lt010} |"
        )

    # Step transition table
    st_lines = [
        "| سطح پله | MaxStep دقیق | رسیده‌به >=k | احتمال رفتن به پله بعد | ACCOUNT_STOP | BROKER_STOP_OUT | ریسک کل مشروط (%) | سود/زیان واقعی ($) | میانه MAE ($) | میانه Underwater (دقیقه) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in tr.itertuples(index=False):
        st_lines.append(
            f"| {r.StepLevel} | {r.N_ExactMaxStep:,} | {r.N_Reached_GE_k:,} | {r.P_Advance_to_NextStep_Pct:.2f}% | "
            f"{r.AccountStops_AtExactStep} | {r.BrokerStopOut_AtExactStep} | {r.Cond_TotalFailure_Given_GE_k_Pct:.2f}% | "
            f"${r.ExactStep_TruePnL_USD:+,.2f} | ${r.Median_MAE_USD:.2f} | {r.Median_Underwater_Min:.1f} |"
        )

    # Walk-forward pooled table
    wf_lines = [
        "| هدف (Target) | مدل پیش از ورود | N_Test (2018–2026) | رویداد مثبت | OOS ROC-AUC | OOS PR-AUC | PR-Lift | لیفت دهک بالا | پوشش ۲۰٪ پرریسک |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in wf_pool.itertuples(index=False):
        wf_lines.append(
            f"| `{r.Target}` | `{r.Model}` | {r.N_Test:,} | {r.Pos_Test} | {r.OOS_ROC_AUC:.4f} | "
            f"{r.OOS_PR_AUC:.5f} | {r.OOS_PR_Lift:.3f}x | {r.Top10Pct_Lift:.2f}x | {r.Top20Pct_FailCapture_Pct:.1f}% |"
        )

    md = f"""# گزارش جامع اعتبارسنجی علمی مستقل و هویت دقیق سیگنال (FAM فاز ۴.۳)

**تاریخ:** 2026-12-15  
**منابع خام قطعی:** کمیت `ea0d114d59b22242039443232e2a006bc98a29a9` + سورس دقیق `FAM_Research_3_6B_fix2_PNG.mq5` (`origin/main`) + آرشیو تیک واقعی `XAUUSD_201401012300_201405011138.zip`  
**گزارش ممیزی‌شده:** فاز ۴.۲ (`f79ac6e5a263600852444a41c48eaeaa6cb3d7ee`)  
**محدودیت محیطی/گیت (افشای الزامی):** در پلتفرم Arena نام شاخه کاری روی `arena/a9d26105-fam` قفل است (امکان ایجاد شاخه `research/fam-4.3-scientific-validation` وجود ندارد)؛ شاخه `main` و تمامی فایل‌های `.mq5` مطلقاً دست‌نخورده باقی مانده‌اند.

---

## ۰. خلاصه اجرایی و حکم علمی نهایی فاز ۴.۳

فاز ۴.۳ به عنوان یک **ممیزی علمی مستقل و سخت‌گیرانه** از صفر روی داده‌های خام و کد منبع MQL5 اجرا شد تا بدون هیچ‌گونه تعصب تاییدی، مشخص شود کدام یافته‌های فاز ۴.۲ واقعاً معتبرند و کدام‌یک محصول آلودگی داده، تکرار نمونه در جفت‌سازی یا سوگیری آزمون‌های متعدد بوده‌اند.

### یافته‌های کلیدی در یک نگاه:
1. **هویت دقیق پیوت‌ها ۱۰۰٪ اثبات شد (`6,341 / 6,341`):** تمام اجراهای بک‌تست منحصراً `DIVERGENCE_TXT_MINOR` (`Left=3, Right=1`) بوده‌اند و پیوت‌های دقیق واقعی `P1/P2/P3` آن‌ها با دقت ۱۰۰٪ در `RX_Features`، ژورنال MT5 و `FAM_R33` ثبت شده است. واگرایی `2,462` ردیف `Tier-B` و `226` ردیف `Other-Scale` در جدول `DivCand` ناشی از **۴ اختلاف کدی بین `ReferenceFindPattern` و `ReferenceResearchFindBest`** است که در **۹۹.۰٪ موارد** لاگر تحقیقاتی یک پیوت عریض‌تر با `LineClearPass=0` انتخاب کرده است. با پاک‌سازی ردیف‌های آلوده، امتیازهای `DC_QualityScore` (`p=0.224`) و `DC_ProminenceScore` (`p=0.158`) **کاملاً بی‌اثر** اثبات شدند.
2. **بازتولید حسابداری ۱۰۰٪ دقیق + کشف `10` مغایرت روش‌شناختی:** `6,341` معامله، `6,235` TP، `105` `ACCOUNT_STOP` پژوهشی (`$300`)، `1` `BROKER_STOP_OUT` واقعی (`SetupID=6341`, زیان `-$124.57` -> موجودی نهایی `-$1.37`)، سود ناخالص `$24,335.56`، زیان ناخالص `-$34,212.36`، `PF واقعی = 0.7087` و افت سرمایه `100.01%`.
3. **اصلاح مطالعه جفت‌سازی (۳ روش × ۴ پنجره بدون گسترش پنهان):** تایید شد ۵۲۵ اسلات فاز ۴.۲ تنها `499` برد یکتا و `26` تکرار تعدیل‌نشده داشته است. در فاز ۴.۳، روش C (بدون جایگذاری + کنترل رژیم طلا/نوسان/روند/ساعت/اسپرد + Leave-Family-Out غیرچرخشی) بیشینه عدم‌تعادل متغیرهای زمینه‌ای (`Max|SMD|`) را **۴۷٪ کاهش داد (`0.317 -> 0.167`)** با صفر کسری نمونه (`525/525` حتی در `±30` روز).
4. **غربالگری کامل هر `243` ویژگی واجدشرایط (اصلاح سوگیری `m=50` فاز ۴.۲):** از میان `243` ویژگی (`2` ویژگی نامعتبر حذف شدند)، تنها **`4` ویژگی (`2` مکانیسم مستقل و عمود بر هم)** حکم قطعی **`VALIDATED`** دریافت کردند:
   - **مکانیسم ۱ (فشار/فرسودگی مومنتوم ۵-کندلی M5 پیش از ورود):** `M5_Dir_RSISlope5` (نماینده اصلی، `PairA BH-FDR q=0.0033`, `Holm p=0.0065`, `Regime-LFO p=0.0011`, `12/12` پنجره)، به همراه دو هم‌خطی آن `M5_Dir_CCISlope5` (`q=0.0074`, `r=0.680`) و کشف جدید `M5_Dir_ROC5_ATR` (`q=0.0096`, `r=0.807`).
   - **مکانیسم ۲ (هم‌راستایی فن گن M15 — کشف جدید کاملاً عمود `r=-0.023`):** `Gann_M15_FanDir_Aligned` (`PairA q=0.0316`, `Regime-LFO p=0.0025`, `BlockBoot p=0.005`, `12/12` پنجره).
   - **تعدیل‌ها و ردهای مهم:** `DivPriceSlope` (`PairC p=0.920`), `M30_Dir_MACD_Signal_ATR` و `Has_MID_MAJOR_Reg` (با وجود Fisher `p=0.026` در آزمون تکی، زیر BH-FDR کامل رد می‌شود) حکم **`REJECTED`**؛ `H1_Dir_BB_Position` (تغییر علامت بین دوره‌ها!) و `Has_Any_Hidden_SameP3` (`n=40`، کم‌توان) حکم **`INCONCLUSIVE`**؛ و `H1_BB_Width_ATR`، `H4_Dir_Stoch_K`، `H1_Dir_RSI`، `M1_ATR` و `Gann_H4_WaveBars_Num` (شکست در پنجره `±90d`) حکم **`PARTIALLY_VALIDATED`** گرفتند.
5. **افتراق ساختاری ریسک پله‌های سنگین:** پله‌های ۱ تا ۳ روی‌هم **`+$20,494.77`** سود و پله‌های ۴ تا ۵ **`-$30,496.14`** زیان ساخته‌اند (`31.02%` نرخ شکست در پله ۵). کشف کلیدی: **محرک ورود به پله ۲–۴** (`M1_Dir_EMA200DistATR`, `AUC=0.597`) با **محرک استاپ نهایی و فشار مارجین** (`M5_Dir_RSISlope5`, `M1_ATR`, `H4_ATR_Pct` با `AUC=0.882` برای مارجین `<500%`) متفاوت است! در تحلیل جداگانه پس از ورود، سرعت رسیدن از پله ۱ به ۲ هیچ پیش‌بینی‌کنندگی ندارد (`AUC=0.496, p=0.894`).
6. **ممیزی نشت آینده و Walk-Forward تو در تو با Purge و Embargo:** صفر نشت واقعی در تمام منابع (`0 / 98,582`)؛ باگ `QCNoFutureLeak=0` ۱۰۰٪ روی خطوط `L19015`/`L22876` بازتولید شد. در Walk-Forward پنج‌دوره‌ای (`2018–2026`, `n=4,693`)، مدل‌های کم‌بعد معتبر **`M1 (0.6138)`**، **`M2 (0.6225)`** و **`M3 (0.6592)`** به صورت پایدار از یادگیری ماشین کور ۲۴۳-ویژگی (`M4 = 0.5386`, بیش‌برازش شدید!) برتر بودند؛ اما توان آن‌ها متوسط (`PR-AUC=0.0328`) است و **هیچ هولدآوت دست‌نخورده پس از ۲۰۲۶ وجود ندارد**.

---

## ۱. ماموریت ۱ — هویت دقیق واگرایی و ریشه‌یابی `Tier-B` و `Other-Scale`

![Exact Pivot Identity Audit](charts/fig01_exact_pivot_identity_and_tier_audit.png)

- **منبع حقیقت قطعی پیوت‌های اجرا:** فایل `RX_Features` دقیقاً `P1/P2/P3` اجرا (زمان، قیمت، RSI) را ضبط می‌کند و روی **`6,341 / 6,341` (`100.00%`)** با پیام `DIVERGENCE_TXT_SIGNAL` ژورنال (`7,237` سیگنال کل = `6,341` اجرا + `894` مسدود هم‌جهت + `2` `OPEN_RETURN_FALSE`) و با `|P3RSI - P1RSI|` در `FAM_R33` منطبق است. تمامی ۶,۳۴۱ معامله در خروجی `FAM_Phase_4_3_Exact_Pivot_Audit.csv` (تحویلی ۴) دارای برچسب دقیق پیوت اجرا هستند و فیلدهای `DivCand` برای `2,462` ردیف `Tier-B` صریحاً **`UNKNOWN`** علامت‌گذاری شده‌اند.
- **۴ تفاوت دقیق کد بین اجرا (`ReferenceFindPattern`, L16981) و لاگر (`ReferenceResearchFindBest`, L16806):**
  1. **هدف انتخاب:** اجرا نخستین جفت معتبر `(i, j)` را برمی‌دارد؛ لاگر بیشینه `QualityScore` را.
  2. **گیت `LineClear`:** در اجرا شرط سخت ورود است؛ در لاگر تنها به شکل ستون `LineClearPass` ثبت می‌شود و مانع انتخاب نمی‌گردد.
  3. **قفل هم‌پوشانی `active_end`:** اجرا اجازه نمی‌دهد `a.pi <= state.active_end` باشد؛ لاگر این محدودیت را ندارد.
  4. **گیت `CheckZoneConfig`:** در اجرا فیلتر سخت است؛ در لاگر غیرفعال است.
- **تفسیر «خطای لاگر در برابر ویژگی سیگنال» برای `Tier-B`:** در **۹۹.۰٪ (`2,437 / 2,461`)** موارد `Tier-B`، لاگر پیوت‌های جایگزین عریض‌تری را برگزیده که `LineClearPass = 0` داشته‌اند. نرخ استاپ `Tier-B` (`2.072%`) در هر دو دوره زمانی بالاتر از `Tier-A MINOR` (`1.478%`) است (`2014–2019`: `1.56%` در برابر `1.07%`؛ `2020–2026`: `2.36%` در برابر `1.79%`)، که می‌تواند نشانگر شلوغی ساختار قیمتی و شکست خط روند قبلی باشد؛ اما شواهد آماری آن مرزی است (`Fisher OR = 1.410, p = 0.0879`؛ لجستیک تعدیل‌شده برای ATR/سال/Span: `OR = 1.454, p = 0.0591`). بنابراین `Tier-B` یک **آرتیفکت لاگر با پیوند ضعیف به شلوغی ساختار** است و هرگز نباید به عنوان تطابق دقیق پیوت استفاده شود.

---

## ۲. ماموریت ۲ — بازتولید مستقل فاز ۴.۲

تمامی ارقام خام، `1,118,248` ردیف `DivCand` (`571,705` Regular و `546,543` Hidden)، `12,882` لگ معاملاتی (`25,764` دیل `#2..#25765`)، `105` فایل PNG، Profit Factor واقعی (`0.7087`), Peak-to-Trough Balance DD (`100.01%`) و شاخص‌های مارجین `FAM_R35D` مستقل از خروجی‌های فاز ۴.۲ بازتولید شدند. جدول کامل ۲۲-سطری مقایسه در تحویلی ۸ (`FAM_Phase_4_3_Discrepancy_Report_FA.md`) و شیت `01_Reproduction_Audit` در فایل اکسل آمده است.

---

## ۳. ماموریت ۳ — اصلاح مطالعه جفت‌سازی (۳ روش × ۴ پنجره)

![Matching Sensitivity and Balance](charts/fig02_matching_sensitivity_12configs_and_smd.png)

{chr(10).join(m_lines)}

- **ممیزی تکرار فاز ۴.۲:** `525` اسلات فاز ۴.۲ = `499` برد یکتا + `26` تکرار دوتایی تعدیل‌نشده.
- **کنترل غیرچرخشی (Leave-Family-Out) در روش C:** برای جلوگیری از جفت‌سازی روی خود ویژگیِ تحت آزمون یا مشتقاتش، در روش C هنگام آزمون ویژگی‌های هر خانواده (`Volatility`, `EMA`, `RSI`, `Spread`, `Pivot`) همان گروه از تابع فاصله حذف شد.
- **بدون کسری نمونه و بدون گسترش پنهان پنجره:** در هر ۴ پنجره (`±30d` تا `±365d`) تمامی ۵۲۵ اسلات بدون هیچ کسری (`Shortfall = 0`) جفت شدند؛ در عین حال روش C `Max|SMD|` را از `0.317` به `0.167` کاهش داد.

---

## ۴. ماموریت ۴ — اعتبارسنجی آماری جامع هر `243` ویژگی واجدشرایط و احکام ۱۳+۲ فرضیه

![Statistical Verdicts and BH-FDR Audit](charts/fig03_statistical_verdicts_243_features_fdr.png)

- **چرا فاز ۴.۲ فقط ۵۰ ویژگی را در جفت‌سازی آزمون کرد؟** در اسکریپت `05` فاز ۴.۲ فهرست ۵۰ ویژگی به صورت دستی پس از مشاهده نتایج تک‌متغیره انتخاب شده بود که سوگیری پس‌انتخاب (Post-Selection Bias) و تضعیف ~۴.۶ برابری BH-FDR ایجاد کرد.
- **حذف شفاف ویژگی‌های نامعتبر (`2` مورد از `245`):** `ChangeOfCharacterFlag` (واریانس صفر — فقط ۱ مقدار یکتا) و `ExactMatched_DC_QualityScore` (۳۸.۸٪ مقدار گمشده `UNKNOWN` روی `Tier-B`).
- **توزیع احکام روی `243` ویژگی واجدشرایط:** **`VALIDATED: 4`** | **`PARTIALLY_VALIDATED: 44`** | **`INCONCLUSIVE: 17`** | **`REJECTED: 178`**.
- **نکته آماری بسیار مهم:** تحت سخت‌گیرانه‌ترین کنترل هم‌زمان (`PairC Regime-LFO BH-FDR` روی هر `243` ویژگی)، **هیچ ویژگی به `q < 0.05` نمی‌رسد** (بهترین‌ها `q ≈ 0.095–0.12` هستند)، که یادآور می‌کند حتی ۴ ویژگی `VALIDATED` دارای اندازه اثر متوسط (`AUC ≈ 0.58–0.61`, `PairC dz ≈ 0.26–0.30`) هستند و نه سیگنال جادویی!

### جدول احکام علمی ۱۳ فرضیه کلیدی فاز ۴.۲ + ۲ کشف جدید معتبر فاز ۴.۳:

{chr(10).join(t15_lines)}

- **ممیزی هم‌خطی ۴ ویژگی `VALIDATED`:** سه ویژگی `M5_Dir_RSISlope5`، `M5_Dir_CCISlope5` و `M5_Dir_ROC5_ATR` همبستگی بالایی دارند (`r = 0.481` تا `0.807`) و یک **مکانیسم واحد (فشار/فرسودگی ۵-کندلی M5)** را می‌سنجند؛ در حالی که **`Gann_M15_FanDir_Aligned`** تقریباً کاملاً عمود بر آن‌هاست (`r = -0.023`). بنابراین فقط **۲ عامل مستقل** برای ورود به فاز ۵ تایید می‌شوند (و نه ۴ عامل مجزا!).

---

## ۵. ماموریت ۵ — پژوهش ریسک پله‌های سنگین (با جداسازی اکید پیش از ورود و پس از ورود)

![Heavy Step Risk Matrix and Drivers](charts/fig04_heavy_step_risk_matrix_and_drivers.png)

{chr(10).join(st_lines)}

- **تفکیک ریسک پیش از ورود (Pre-Entry Only):**
  - پیش‌بینی‌کننده اصلی **ورود به پله ۲ تا ۴، MAE و زمان زیرآب (`TimeUnderwater`)**: جهت و فاصله از روند کوتاه‌مدت EMA (`M1_Dir_EMA200DistATR` برای Step2 `AUC=0.597` و Step3 `AUC=0.595`؛ `M15_Dir_RSI` همبستگی Spearman با MAE برابر `-0.209`).
  - پیش‌بینی‌کننده اصلی **استاپ نهایی (`ACCOUNT_STOP`)**: `M5_Dir_RSISlope5` (`AUC=0.607`), `Gann_M15_FanDir_Aligned` (`0.565` معکوس), و رژیم نوسان اسمی `M1_ATR` (`AUC=0.616`, `PR-Lift=2.98x`).
  - پیش‌بینی‌کننده اصلی **فشار مارجین (`MinMargin < 500%`)**: `H4_ATR_Pct` (`AUC=0.8824`!).
- **تشخیص‌های پس از ورود (صرفاً مدیریت معامله — ممنوع در فیلتر پیش از ورود، فایل `results/04_post_entry_trade_management.csv`):**
  - زمان پله ۱ تا پله ۲ (`Median 12.92 min` در TP در برابر `13.08 min` در شکست، `AUC=0.496, p=0.894`): **کاملاً بی‌ربط به بقا!**
  - زمان پله ۲ تا پله ۳ (`28.8` در برابر `35.3` دقیقه، `p=0.061`) و پله ۳ تا ۴ (`34.9` در برابر `53.4` دقیقه، `p=0.099`): روندهای فرسایشی و طولانی‌تر (نه صرفاً اسپایک‌های ناگهانی) کمی بیشتر به شکست می‌انجامند؛ میانه `TimeUnderwater` در شکست‌ها **`536.7` دقیقه (~۹ ساعت)** در برابر `16.9` دقیقه در TP است.

---

## ۶. ماموریت ۶ — پرونده مستقل `BROKER_STOP_OUT` در `SetupID=6341`

پرونده کامل مستقل این معامله در تحویلی ۹ (**`FAM_Phase_4_3_Broker_StopOut_6341.pdf`**) ارائه شده است:
- **بازتولید سنت‌به‌سنت:** موجودی پیش از ورود `$123.20` -> پله ۱ (`SELL 0.01 @ 4641.575`) بسته در `Ask 4703.045` (`Deal #25765: -$61.47`) + پله ۲ (`SELL 0.02 @ 4671.495`) بسته در `Ask 4703.045` (`Deal #25764: -$63.10`) = **زیان قطعی `-$124.57`** -> موجودی نهایی **`-$1.37 USD`** در سطح مارجین **`-4.90%`** (مارجین موردنیاز `~$27.99`).
- **تفکیک حاکمیتی:** `ACCOUNT_STOP` (`105` مورد، حد `$300` پژوهشی) به صورت اکید از `BROKER_STOP_OUT` (`1` مورد، ورشکستگی واقعی حساب در پله ۲ قبل از رسیدن به `$300`) جدا نگه داشته شد و هر دو در ریسک کل (`TotalFailure = 106`, زیان واقعی `-$10,001.37`) لحاظ گردیدند.

---

## ۷. ماموریت ۷ — بازسازی واقعی کندل‌ها و انطباق اندیکاتورها (سیاست صفر کندل مصنوعی)

تحویلی ۱۰ (**`FAM_Phase_4_3_Visual_Atlas.pdf`**) شامل بازسازی کامل کندل‌های واقعی M1 صرفاً از فایل تیک واقعی `XAUUSD_201401012300_201405011138.zip` (`111,448` کندل M1، پوشش **`138 / 6,341`** معامله = `2.18%`) به همراه اثبات انطباق اندیکاتورهای زنده است:
- **خطای میانه روی `138/138` معامله واقعی:** `M1 Close = 0.0000 USD` | `EMA(20) = 0.0023 USD` | `EMA(200) = 0.0024 USD` | `ATR(14)×2.5 = 0.0024 USD` | `ATR(4) = 0.0323 USD` | `RSI(14) = 0.0321 pts`.
- **تضمین عدم جعل:** برای `6,203` معامله بازه `2014.05.02–2026.02.02` که تاریخچه OHLC/Tick آن‌ها در مخزن و دراپ‌باکس موجود نیست، **هیچ کندل مصنوعی تولید نشد**. برای تکمیل بازسازی تصویری کل ۱۲ سال، خروجی `M1 OHLC Bid+Spread CSV` همان سرور MT5 برای بازه `2014.05.01–2026.02.02` مورد نیاز است.

---

## ۸. ماموریت ۸ — ممیزی نشت آینده و Walk-Forward تو در تو با Purge و Embargo

![Nested Walk-Forward Purged Embargo](charts/fig05_nested_walkforward_purged_embargo.png)

- **نتیجه ممیزی علیت زمان واقعی (`05_future_leak_causality_audit.csv`):** در `98,582` بررسی (ترتیب پیوت‌ها، هر ۶ تایم‌فریم `RX_Features`، `12,882` لگ `PositionOpenDataset`، `23,025` ردیف چندمقیاس و Hidden در `DivCand` با `RightBars=1` روی هر ۴ مقیاس، و `43,410` لنگر `Gann_Signals`)، **صفر نشت آینده واقعی** وجود داشت. پرچم `QCNoFutureLeak=0` (`6,341/6,341`) ۱۰۰٪ به عنوان باگ کدی خطوط `L19015`/`L22876` بازتولید شد.
- **نتایج Walk-Forward تو در تو (۵ فولد زمانی `2018–2026` با Purge معاملات هم‌پوشان + Embargo ۴۸ ساعته):**

{chr(10).join(wf_lines)}

- **درس حیاتی Walk-Forward:** انتخاب خودکار ویژگی از بین ۲۴۳ متغیر (`M4`) به شدت دچار بیش‌برازش (`OOS AUC = 0.5386`, دهک بالا `0.60x`) می‌شود؛ در حالی که دو عامل ساده و معتبر فاز ۴.۳ (`M1: 0.6138`, `M2: 0.6225`) در **هر ۵ دوره زمانی متوالی بالای `0.54`–`0.81`** باقی می‌مانند و افزودن رژیم نوسان (`M3`) `AUC` را به `0.6592` می‌رساند.
- **افشای صریح محدودیت هولدآوت:** هیچ دوره دست‌نخورده (Untouched Holdout) پس از `2026.02.02` در این دیتاست موجود نیست.

---

## ۹. نقشه راه حاکمیتی برای فاز ۵ (چه فرضیه‌هایی مجازند و چه فرضیه‌هایی کنار گذاشته می‌شوند؟)

| دسته تصمیم | فرضیه‌ها / متغیرها | اقدام مجاز در فاز ۵ (پژوهشی — بدون تغییر در EA عملیاتی) |
|---|---|---|
| **مجاز به ورود به فاز ۵ (اولویت اول — `VALIDATED`)** | ۱) `M5_Dir_RSISlope5` (نماینده اصلی خانواده ۵-کندلی M5؛ هم‌خط با `M5_Dir_CCISlope5` و `M5_Dir_ROC5_ATR`)<br>۲) `Gann_M15_FanDir_Aligned` (مکانیسم مستقل دوم، `r=-0.023`) | آزمون صرفاً در **بک‌تست واقعی MT5** (با بازشبیه‌سازی کامل قفل هم‌جهت و مسیر سرمایه) + داده جدید دست‌نخورده پس از `2026.02`؛ بدون بهینه‌سازی بیش‌ازحد آستانه. |
| **مکانیسم ریسک‌سنجی / سایزینگ (نه فیلتر کیفیت سیگنال)** | `M1_ATR`، `H4_ATR_Pct`، قیمت اسمی طلا (`FillPrice`)، `M1_Dir_EMA200DistATR` (پیش‌بینی‌کننده پله ۲–۴) | بررسی در سطح مدیریت ریسک پژوهشی (نه تغییر خودسرانه حجم/پله‌های EA عملیاتی). |
| **پایش مشروط / نیازمند داده تازه (`PARTIALLY_VALIDATED` / `INCONCLUSIVE`)** | `H1_BB_Width_ATR`, `H4_Dir_Stoch_K`, `H1_Dir_RSI`, `Gann_H4_WaveBars_Num`, `H1_Dir_BB_Position`, `Has_Any_Hidden_SameP3` | عدم ورود به قوانین اصلی فیلتر؛ صرفاً رصد روی داده آینده‌نگر جدید. |
| **کنارگذاری قطعی (`REJECTED` / نامعتبر)** | `DivPriceSlope`, `M30_Dir_MACD_Signal_ATR`, `Has_MID_MAJOR_Reg` (زیر FDR کامل), `DC_QualityScore` و `DC_ProminenceScore` (روی تطابق دقیق بی‌اثر), `ChangeOfCharacterFlag` (واریانس صفر), یادگیری ماشین کور ۲۴۳-ویژگی (`M4`), سرعت پله ۱->۲ (`p=0.894`), و `175` ویژگی ردشده دیگر | حذف کامل از فضای فرضیه فاز ۵ برای جلوگیری از داده‌کاوی مجدد. |

---

*تمامی ۱۲ تحویلی الزامی، کدهای بازتولیدپذیر و مانیفست رمزارزی SHA-256 (`FAM_Phase_4_3_Data_Manifest.csv`) در پوشه `reports/phase_4_3_scientific_validation/` ذخیره شده‌اند.*
"""
    md_path.write_text(md, encoding="utf-8")
    print(f"[07] Saved Deliverable 1: {md_path} ({md_path.stat().st_size:,} bytes)")


# ==============================================================================
# 5. DELIVERABLE 2 — PUBLICATION-GRADE PERSIAN RTL VALIDATION REPORT PDF
# ==============================================================================
def build_main_report_pdf(pdf_path: Path, data: dict[str, pd.DataFrame], chart_paths: list[Path]) -> None:
    styles = make_styles()
    doc = SimpleDocTemplate(
        str(pdf_path), pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
        title="FAM Phase 4.3 — Independent Scientific Validation Report (FA)",
    )
    W = A4[0] - 30 * mm
    story = []

    # Page 1: Title, Governance Callout & Executive KPI Summary
    story.append(p_fa("گزارش جامع اعتبارسنجی علمی مستقل و هویت دقیق سیگنال (FAM فاز ۴.۳)", styles["title_fa"], W))
    story.append(p_fa("ممیزی مستقل فاز ۴.۲ (f79ac6e5) از داده‌های خام (ea0d114d59) و کد دقیق FAM_Research_3_6B_fix2_PNG.mq5 | تاریخ: 2026-12-15", styles["subtitle_fa"], W))

    story.append(make_callout(
        "حکم حاکمیتی و افشاهای الزامی: این مطالعه کاملاً پژوهشی است؛ شاخه main و تمامی فایل‌های .mq5 دست‌نخورده‌اند. استاپ ۳۰۰ دلاری (ACCOUNT_STOP) صرفاً پژوهشی است و از BROKER_STOP_OUT واقعی (SetupID=6341) جدا نگه داشته شده است. هیچ هولدآوت دست‌نخورده پس از ۲۰۲۶ وجود ندارد، هیچ کندل مصنوعی تولید نشده است، و به دلیل قفل پلتفرم Arena کار روی شاخه arena/a9d26105-fam انجام شده است.",
        styles, W, bg=AMBER_BG, border_col=AMBER,
    ))
    story.append(Spacer(1, 6))

    story.append(p_fa("۱. جمع‌بندی اجرایی و نتایج ۸ ماموریت ممیزی مستقل", styles["h1_fa"], W))
    exec_rows = [
        ["هویت دقیق پیوت‌ها (ماموریت ۱)", "6,341/6,341 (100%) تطابق دقیق در RX + Journal + R33 (فقط MINOR)", "Tier-B (2,462) = 99.0% خطای LineClear لاگر؛ DC_QualityScore روی تطابق دقیق رد شد (p=0.224)"],
        ["بازتولید مستقل (ماموریت ۲)", "6,341 ستاپ | 105 ACCOUNT_STOP | 1 BROKER_STOP_OUT | -$10,001.37", "PF واقعی=0.7087 | MaxDD=100.01% | ConfirmDelay=60s در 99.78% (نه 100%)"],
        ["اصلاح جفت‌سازی (ماموریت ۳)", "فاز ۴.۲: 499 برد یکتا + 26 تکرار | فاز ۴.۳: 3 روش x 4 پنجره (صفر کسری)", "روش C (کنترل رژیم LFO) Max|SMD| را 47% کاهش داد (0.317 -> 0.167)"],
        ["آزمون کامل 243 ویژگی (ماموریت ۴)", "VALIDATED: 4 | PARTIALLY: 44 | INCONCLUSIVE: 17 | REJECTED: 178", "فقط 2 مکانیسم عمود تایید شد: M5 5-Bar Slope و Gann_M15_FanDir_Aligned"],
        ["ریسک پله‌های سنگین (ماموریت ۵)", "پله 1-3: +$20,495 | پله 4-5: -$30,496 | نرخ شکست پله 5: 31.02%", "پله 2-4 توسط M1 EMA200 و استاپ نهایی توسط M5 Slope/ATR هدایت می‌شود"],
        ["توقف واقعی کارگزار (ماموریت ۶)", "SetupID=6341: -$61.47 + -$63.10 = -$124.57 -> Balance -$1.37 (-4.90%)", "OnDeinit به خطا EOT_OPEN ثبت کرد؛ پرونده کامل در Deliverable 9"],
        ["بازسازی واقعی کندل (ماموریت ۷)", "138/6,341 پوشش تیک واقعی 2014 (Close err=0.0000 USD)", "صفر کندل مصنوعی برای 6,203 ستاپ 2014.05-2026.02؛ ATR4 vs ATR14 اثبات شد"],
        ["نشت آینده و Walk-Forward (ماموریت ۸)", "صفر نشت واقعی (0/98,582) | باگ QCValid=0 روی L19015/L22876 اثبات شد", "Pooled OOS AUC: M1=0.614, M2=0.623, M3=0.659 در برابر Auto-243 M4=0.539"],
    ]
    story.append(make_styled_table(["ماموریت", "یافته عددی دقیق بازتولیدشده", "پیامد علمی و تصمیم حاکمیتی"], exec_rows, [W * 0.24, W * 0.36, W * 0.40], styles, rtl_cols={0, 1, 2}))

    # Page 2: Mission 1 & 3 Figures
    story.append(PageBreak())
    story.append(p_fa("۲. هویت دقیق پیوت‌ها، ریشه‌یابی Tier-B و حساسیت ۱۲ پیکربندی جفت‌سازی", styles["h1_fa"], W))
    story.append(Image(str(chart_paths[0]), width=W, height=W * 0.41))
    story.append(p_fa("شکل ۱: تفکیک سه طبقه تطابق DivCand، ثبات دوره‌ای Tier-B و اثبات بی‌اعتباری امتیازهای DC روی 3,879 معامله پاک.", styles["caption_fa"], W))
    story.append(Spacer(1, 5))
    story.append(Image(str(chart_paths[1]), width=W, height=W * 0.44))
    story.append(p_fa("شکل ۲: نمودار تعادل متغیرهای زمینه‌ای (Love Plot) و نقشه حرارتی اندازه اثر 13 فرضیه کلیدی در 12 پیکربندی (3 روش x 4 پنجره).", styles["caption_fa"], W))

    # Page 3: Mission 4 Statistical Verdicts Table & Figure 3
    story.append(PageBreak())
    story.append(p_fa("۳. اعتبارسنجی آماری جامع ۲۴۳ ویژگی و احکام نهایی ۱۳+۲ فرضیه", styles["h1_fa"], W))
    story.append(Image(str(chart_paths[2]), width=W, height=W * 0.44))
    story.append(p_fa("شکل ۳: نمودار احکام مستقل فاز ۴.۳ (چپ) و اثبات سوگیری آزمون‌های متعدد m=50 در برابر m=243 (راست).", styles["caption_fa"], W))
    story.append(Spacer(1, 4))

    stat = data["stat_243"].set_index("Feature")
    f15 = list(data["spot_13"]["Feature"]) + ["M5_Dir_ROC5_ATR", "Gann_M15_FanDir_Aligned"]
    s_rows = []
    for fn in f15:
        r = stat.loc[fn]
        s_rows.append([
            fn, f"{r['ROC_AUC']:.3f}", f"{r['PairA_dz']:+.3f}", f"{r['PairA_BH_FDR_q']:.4f}",
            f"{r['PairA_Holm_p']:.3f}", f"{r['PairC_LFO_Wilcoxon_p']:.4f}", f"{r['PairA_BlockBoot_p']:.3f}",
            f"{'Y' if r['BUY_SELL_SameSign'] else 'N'}/{'Y' if r['Era_SameSign'] else 'N'}",
            str(r["Phase43_Verdict"]),
        ])
    story.append(make_styled_table(
        ["Feature", "AUC", "PairA dz", "FDR q(243)", "Holm p", "LFO p", "Boot p", "BS/Era", "Verdict"],
        s_rows,
        [W * 0.23, W * 0.07, W * 0.09, W * 0.10, W * 0.08, W * 0.08, W * 0.08, W * 0.08, W * 0.19],
        styles,
    ))

    # Page 4: Mission 5 Heavy Step Risk & Mission 8 Walk-Forward Figures
    story.append(PageBreak())
    story.append(p_fa("۴. پژوهش ریسک پله‌های سنگین و آزمون Walk-Forward تو در تو (Purge + 48h Embargo)", styles["h1_fa"], W))
    story.append(Image(str(chart_paths[3]), width=W, height=W * 0.42))
    story.append(p_fa("شکل ۴: پرتگاه سود/زیان در پله ۴ و ۵ (چپ) و تفاوت ساختاری محرک‌های پله‌های میانی با استاپ نهایی و فشار مارجین (راست).", styles["caption_fa"], W))
    story.append(Spacer(1, 5))
    story.append(Image(str(chart_paths[4]), width=W, height=W * 0.41))
    story.append(p_fa("شکل ۵: مقایسه OOS Walk-Forward (2018-2026) — برتری عوامل معتبر کم‌بعد بر بیش‌برازش مدل ۲۴۳-ویژگی M4.", styles["caption_fa"], W))

    # Page 5: Phase 5 Governance Roadmap & Strict Limitations
    story.append(PageBreak())
    story.append(p_fa("۵. نقشه راه مجاز و غیرمجاز ورود به فاز ۵ (بدون تغییر در EA عملیاتی)", styles["h1_fa"], W))
    p5_rows = [
        ["VALIDATED — مجاز به آزمون فاز ۵ (اولویت ۱)", "M5_Dir_RSISlope5 (نماینده اصلی خانواده M5 5-Bar) + Gann_M15_FanDir_Aligned (عمود r=-0.023)", "فقط در بک‌تست واقعی MT5 + داده دست‌نخورده جدید پس از 2026.02؛ هم‌خط‌های CCI/ROC جداگانه اضافه نشوند."],
        ["مکانیسم ریسک/رژیم (نه کیفیت سیگنال)", "M1_ATR، H4_ATR_Pct، قیمت اسمی طلا، M1_Dir_EMA200DistATR", "تبیین ریسک مکانیکی لات ثابت در طلای $4,600 و پیش‌بینی درگیری در پله ۲–۴."],
        ["PARTIALLY / INCONCLUSIVE — عدم ورود به فیلتر اصلی", "H1_BB_Width_ATR, H4_Dir_Stoch_K, H1_Dir_RSI, Gann_H4_WaveBars, H1_Dir_BB_Position, Hidden (n=40)", "شکست در BH-FDR کامل m=243، افت زیر کنترل رژیم، ناپایداری پنجره ±90d یا تغییر علامت بین دوره‌ها."],
        ["REJECTED — کنارگذاری قطعی", "DivPriceSlope (LFO p=0.92), M30_MACD_Signal, Has_MID_MAJOR (FDR), DC_QualityScore (p=0.22), AutoML-243, سرعت Step1->2", "حذف کامل از فضای فرضیه فاز ۵ برای جلوگیری از داده‌کاوی و بیش‌برازش."],
    ]
    story.append(make_styled_table(["دسته حاکمیتی", "فرضیه‌ها / ویژگی‌ها", "الزام علمی برای فاز ۵"], p5_rows, [W * 0.25, W * 0.37, W * 0.38], styles, rtl_cols={0, 2}))
    story.append(Spacer(1, 8))

    story.append(p_fa("۶. محدودیت‌های بنیادین و شروط عبور به تصمیم عملیاتی", styles["h1_fa"], W))
    lims = [
        "۱) نبود هولدآوت دست‌نخورده (No Untouched Holdout): کل داده 2014–2026 پیش‌تر در فاز ۴.۲ کاوش شده است؛ پیش از هر تصمیم واقعی، اجرای روی بازه آینده‌نگر جدید الزامی است.",
        "۲) عدم معادل‌بودن زیرمجموعه تاریخی با بک‌تست واقعی MT5: حذف برخی سیگنال‌ها، توالی قفل هم‌جهت (894 سیگنال مسدودشده) و مسیر سرمایه را دگرگون می‌کند.",
        "۳) تفکیک همبستگی از علیت: حتی ۴ ویژگی VALIDATED دارای توان تفکیک متوسط (OOS AUC ~ 0.61–0.62, PR-Lift ~ 1.7x) هستند و به تنهایی سیستم مارتینگل لات‌ثابت با زیان -$10,001 را سودده نمی‌کنند.",
        "۴) تکمیل تاریخچه قیمت: برای بازسازی تصویری کامل ۶,۲۰۳ معامله بازه 2014.05–2026.02، استخراج فایل واقعی M1 OHLC Bid+Spread از همان سرور متاتریدر ۵ مورد نیاز است.",
    ]
    for lm in lims:
        story.append(p_fa(lm, styles["bullet_fa"], W))

    doc.build(story, onFirstPage=lambda c, d: add_page_footer(c, d, "FAM Phase 4.3 — Independent Scientific Validation Report (FA)"),
              onLaterPages=lambda c, d: add_page_footer(c, d, "FAM Phase 4.3 — Independent Scientific Validation Report (FA)"))
    print(f"[07] Saved Deliverable 2: {pdf_path} ({pdf_path.stat().st_size:,} bytes)")


# ==============================================================================
# 6. DELIVERABLE 11 — SHA-256 & EXACT RECORD COUNT MANIFEST + RUN SCRIPT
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


def build_manifest_and_runner() -> None:
    # Write run_all.sh (Deliverable 12) FIRST so it's included in the SHA-256 manifest!
    run_sh = OUT_ROOT / "run_all.sh"
    run_sh.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "# FAM Phase 4.3 — Full Independent Reproducible Pipeline\n"
        "# Requires Python 3.11+ with packages listed in requirements.txt\n"
        "PY=\"${PYTHON_BIN:-/tmp/fam_p43_venv/bin/python}\"\n"
        "BASE=\"reports/phase_4_3_scientific_validation/scripts\"\n"
        "\"$PY\" \"$BASE/01_pivot_identity_and_reproduction.py\"\n"
        "\"$PY\" \"$BASE/02_matching_sensitivity_3methods_4windows.py\"\n"
        "\"$PY\" \"$BASE/03_statistical_validation_233_features.py\"\n"
        "\"$PY\" \"$BASE/04_heavy_step_risk_and_broker_stopout.py\"\n"
        "\"$PY\" \"$BASE/05_temporal_leakage_and_walkforward.py\"\n"
        "\"$PY\" \"$BASE/06_real_candle_visual_atlas.py\"\n"
        "\"$PY\" \"$BASE/07_build_reports_xlsx_pdfs_manifest.py\"\n"
        "echo \"[FAM Phase 4.3] All 7 pipeline stages completed successfully.\"\n",
        encoding="utf-8",
    )
    os.chmod(run_sh, 0o755)

    manifest_path = OUT_ROOT / "FAM_Phase_4_3_Data_Manifest.csv"
    rows = []

    # Part A: Raw input sources (external read-only evidence)
    raw_inputs = [
        ("RAW_INPUT_EA_SOURCE", RAW_ROOT / "main_artifacts/FAM_Research_3_6B_fix2_PNG.mq5"),
        ("RAW_INPUT_TICK_ARCHIVE", RAW_ROOT / "main_artifacts/XAUUSD_201401012300_201405011138.zip"),
        ("RAW_INPUT_RX_FEATURES", RAW_ROOT / "extracted/data/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv"),
        ("RAW_INPUT_RX_LABELS", RAW_ROOT / "extracted/data/Files/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv"),
        ("RAW_INPUT_FAM_R33", RAW_ROOT / "extracted/data/Files/FAM_R33_XAUUSD_M0_1388707200_7854.csv"),
        ("RAW_INPUT_FAM_R35D", RAW_ROOT / "extracted/data/Files/FAM_R35D_XAUUSD_M0_1388707200_6922.csv"),
        ("RAW_INPUT_FAM_R36B", RAW_ROOT / "extracted/data/Files/FAM_R36B_FIX2_XAUUSD_1388707200_7479.csv"),
        ("RAW_INPUT_POSITION_OPEN", RAW_ROOT / "extracted/data/Files/PositionOpenDataset_XAUUSD.csv"),
        ("RAW_INPUT_GANN_SIGNALS", RAW_ROOT / "extracted/data/Files/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv"),
        ("RAW_INPUT_DIVCAND", RAW_ROOT / "extracted/divcand/Files/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_DivergenceCandidates.csv"),
        ("RAW_INPUT_JOURNAL", RAW_ROOT / "extracted/data/Files/20261223.log"),
    ]
    for role, p in raw_inputs:
        if p.exists():
            rows.append({
                "Role": role,
                "RelativePath": str(p),
                "Bytes": p.stat().st_size,
                "RecordCount": count_records(p),
                "SHA256": sha256_file(p),
            })

    # Part B: ALL Phase 4.3 Deliverables & Reproducible Artifacts inside reports/phase_4_3_scientific_validation/
    for p in sorted(OUT_ROOT.rglob("*")):
        if not p.is_file():
            continue
        if p.resolve() == manifest_path.resolve():
            continue
        if "__pycache__" in p.parts:
            continue
        rel = str(p.relative_to(ROOT))
        if p.parent == OUT_ROOT:
            role = "PRIMARY_DELIVERABLE"
        elif "scripts" in p.parts:
            role = "REPRODUCIBLE_SCRIPT"
        elif "charts" in p.parts:
            role = "PUBLICATION_CHART"
        else:
            role = "SUPPORTING_RESULT_TABLE"
        rows.append({
            "Role": role,
            "RelativePath": rel,
            "Bytes": p.stat().st_size,
            "RecordCount": count_records(p),
            "SHA256": sha256_file(p),
        })

    mdf = pd.DataFrame(rows)
    mdf.to_csv(manifest_path, index=False)
    print(f"[07] Saved Deliverable 11: {manifest_path} ({len(mdf)} audited files with SHA-256 & record counts!)")


def main() -> None:
    print("[07] Loading all verified Phase 4.3 result tables...")
    data = {
        "repro_audit": pd.read_csv(RES_DIR / "01_phase42_independent_reproduction_audit.csv"),
        "tier_sum": pd.read_csv(RES_DIR / "01_pivot_tier_summary.csv"),
        "match_design": pd.read_csv(RES_DIR / "02_matching_design_summary_12configs.csv"),
        "balance": pd.read_csv(RES_DIR / "02_matching_covariate_balance_smd.csv"),
        "matching_sens": pd.read_csv(OUT_ROOT / "FAM_Phase_4_3_Matching_Sensitivity.csv"),
        "spot_13": pd.read_csv(RES_DIR / "03_spotlight_13_verdicts.csv"),
        "stat_243": pd.read_csv(OUT_ROOT / "FAM_Phase_4_3_Statistical_Validation.csv"),
        "step_trans": pd.read_csv(RES_DIR / "04_step_transition_matrix.csv"),
        "step_risk": pd.read_csv(OUT_ROOT / "FAM_Phase_4_3_Step_Risk_Analysis.csv"),
        "post_entry": pd.read_csv(RES_DIR / "04_post_entry_trade_management.csv"),
        "causality": pd.read_csv(RES_DIR / "05_future_leak_causality_audit.csv"),
        "walkforward": pd.read_csv(RES_DIR / "05_nested_walkforward_purged_embargo.csv"),
        "ohlc_parity": pd.read_csv(RES_DIR / "06_real_ohlc_indicator_parity.csv"),
    }

    chart_paths = build_executive_charts(data)
    build_excel_workbook(OUT_ROOT / "FAM_Phase_4_3_Complete_Analysis.xlsx", data)
    build_discrepancy_md(OUT_ROOT / "FAM_Phase_4_3_Discrepancy_Report_FA.md", data)
    build_main_report_md(OUT_ROOT / "FAM_Phase_4_3_Independent_Validation_FA.md", data)
    build_main_report_pdf(OUT_ROOT / "FAM_Phase_4_3_Independent_Validation_FA.pdf", data, chart_paths)
    build_manifest_and_runner()
    print("[07] SCRIPT 07 COMPLETE — ALL 12 MANDATORY DELIVERABLES BUILT!")


if __name__ == "__main__":
    main()
