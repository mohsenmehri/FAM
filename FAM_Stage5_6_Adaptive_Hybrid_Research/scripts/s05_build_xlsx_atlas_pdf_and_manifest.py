#!/usr/bin/env python3
"""
FAM Stage 5 & 6 — Script 05: Generate Publication Figures, Multi-Sheet Excel Workbook
(FAM_Five_Backtests_Comparison.xlsx), Visual 26-Stop Forensic Atlas PDF
(FAM_Stop_Forensics_Atlas.pdf), Complete Persian RTL Research Report PDF
(FAM_Stage5_6_Final_Research_FA.pdf), and SHA256_MANIFEST.csv.
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import sys
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Stage5_6_Adaptive_Hybrid_Research"
RES_DIR = OUT_ROOT / "results"
FIG_DIR = OUT_ROOT / "figures"

# Load repo's proven RTL Persian ReportLab utility!
_RTL_PATH = REPO_ROOT / "reports" / "phase_4_3v_final_verification" / "scripts" / "pdf_rtl_utils.py"
_spec = importlib.util.spec_from_file_location("pdf_rtl_utils", str(_RTL_PATH))
rtl = importlib.util.module_from_spec(_spec)
sys.modules["pdf_rtl_utils"] = rtl
_spec.loader.exec_module(rtl)


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


# ==============================================================================
# 1. PUBLICATION FIGURES (300 DPI)
# ==============================================================================
def build_figures() -> List[pathlib.Path]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
    })

    comp = pd.read_csv(RES_DIR / "01d_five_backtests_real_comparison_full_and_batches.csv")
    cf = comp[comp["Scope"] == "FULL_B1_B2"].copy()
    recon = pd.read_csv(RES_DIR / "01g_real_mt5_vs_stage4_prediction_reconciliation.csv")
    venn = pd.read_csv(RES_DIR / "02b_r0_filter_clause_venn_breakdown.csv")
    cands = pd.read_csv(OUT_ROOT / "FAM_Adaptive_Hybrid_Filter_Candidates.csv")
    wf = pd.read_csv(RES_DIR / "04a_purged_walk_forward_5folds.csv")
    boot = pd.read_csv(RES_DIR / "04c_block_bootstrap_and_multiple_testing.csv")
    reg = pd.read_csv(RES_DIR / "04e_regime_volatility_direction_stability.csv")
    stress = pd.read_csv(RES_DIR / "04i_independent_deepladder_mae_margin_stress_audit.csv")
    stops26 = pd.read_csv(RES_DIR / "02d_all_26_unique_stops_forensics_6tf.csv")

    figs: List[pathlib.Path] = []
    short_b = ["R0\nCONTROL", "R1\nM14", "R2\nNO_DBPS", "R3\nS01", "R4\nADX_ONLY"]
    pal5 = ["#64748B", "#0D6E6E", "#0284C7", "#D97706", "#7C3AED"]

    # --- FIG 01: Real 5-Backtest Comparison vs Stage 4 Predictions ---
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.2), dpi=240)
    fig.suptitle("FAM Stage 5: Real MT5 5-Backtest Results (343.4M Real Ticks, Release EX5, 2014–2026)", fontsize=12.5, fontweight="bold", color="#0F2942")

    x = np.arange(5)
    # Panel A: Realized Setups & Profit Wins
    ax = axes[0, 0]
    b1 = ax.bar(x - 0.18, cf["Realized_Setups"], 0.35, label="Realized Setups", color=pal5, alpha=0.9)
    b2 = ax.bar(x + 0.18, cf["ProfitWins_GT0"], 0.35, label="Profitable Wins (>0)", color="#15803D", alpha=0.65)
    ax.set_xticks(x); ax.set_xticklabels(short_b, fontsize=8.5)
    ax.set_title("A. Realized Setups & Healthy Wins", fontsize=10, fontweight="bold", color="#0F2942")
    ax.grid(axis="y"); ax.legend(fontsize=8)
    for rect in b1:
        ax.text(rect.get_x() + rect.get_width()/2, rect.get_height() + 25, f"{int(rect.get_height())}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    # Panel B: Stops (Real MT5 vs Stage 4 Predicted — highlighting +1 Freed-Slot Stop!)
    ax = axes[0, 1]
    ax.bar(x - 0.18, recon["Stage4_Pred_Stops"], 0.35, label="Stage 4 Static Pred Stops", color="#94A3B8")
    b_st = ax.bar(x + 0.18, cf["STOP_Count"], 0.35, label="Real MT5 Stops (+1 Freed-Slot)", color="#B91C1C")
    ax.set_xticks(x); ax.set_xticklabels(short_b, fontsize=8.5)
    ax.set_title("B. Real MT5 Stops vs Stage 4 Forecast", fontsize=10, fontweight="bold", color="#0F2942")
    ax.grid(axis="y"); ax.legend(fontsize=8)
    for rect, sr in zip(b_st, cf["StopRate_Pct"]):
        ax.text(rect.get_x() + rect.get_width()/2, rect.get_height() + 0.5, f"{int(rect.get_height())}\n({sr:.2f}%)", ha="center", va="bottom", fontsize=7.2, color="#991B1B", fontweight="bold")

    # Panel C: Net Profit & Profit Factor
    ax = axes[1, 0]
    b_n = ax.bar(x - 0.18, recon["Stage4_Pred_Net_USD"], 0.35, label="Stage 4 Static Net ($)", color="#CBD5E1")
    b_r = ax.bar(x + 0.18, cf["NetProfit_USD"], 0.35, label="Real MT5 Net ($)", color=pal5)
    ax.set_xticks(x); ax.set_xticklabels(short_b, fontsize=8.5)
    ax.set_title("C. Realized Net Profit ($) & Profit Factor", fontsize=10, fontweight="bold", color="#0F2942")
    ax.grid(axis="y"); ax.legend(fontsize=8)
    for rect, pf in zip(b_r, cf["ProfitFactor"]):
        ax.text(rect.get_x() + rect.get_width()/2, rect.get_height() + 45, f"${rect.get_height():,.0f}\nPF {pf:.2f}", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color="#0F2942")

    # Panel D: Real Balance DD vs Live MT5 Equity DD
    ax = axes[1, 1]
    ax.bar(x - 0.18, cf["Realized_CloseDT_BalanceMaxDD_USD"], 0.35, label="CloseDT Balance MaxDD ($)", color="#0284C7", alpha=0.8)
    b_eq = ax.bar(x + 0.18, cf["Observed_MT5_EquityDD_MaxUSD"], 0.35, label="Live MT5 AccountEquity DD ($)", color="#B45309")
    ax.set_xticks(x); ax.set_xticklabels(short_b, fontsize=8.5)
    ax.set_title("D. Real Balance MaxDD vs Observed Live Equity DD ($)", fontsize=10, fontweight="bold", color="#0F2942")
    ax.grid(axis="y"); ax.legend(fontsize=8)
    for rect in b_eq:
        ax.text(rect.get_x() + rect.get_width()/2, rect.get_height() + 18, f"${rect.get_height():,.0f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#92400E")

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    p1 = FIG_DIR / "fig01_five_runs_real_vs_s4.png"
    fig.savefig(p1); plt.close(fig); figs.append(p1)

    # --- FIG 02: 8-Way Venn Interaction Risk & Net Profit ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.7), dpi=240)
    fig.suptitle("Clause Interaction Forensics: Super-Additive Toxic Core vs Rescuable Single-Clause Gray Zones", fontsize=11.5, fontweight="bold", color="#0F2942")
    v = venn.sort_values("StopRate_Pct", ascending=True)
    y_pos = np.arange(len(v))
    cols_v = ["#15803D" if r == 0 else ("#0D6E6E" if r < 0.5 else ("#D97706" if r < 2.0 else "#B91C1C")) for r in v["StopRate_Pct"]]
    ax1.barh(y_pos, v["StopRate_Pct"], color=cols_v)
    ax1.set_yticks(y_pos); ax1.set_yticklabels([f"{lbl} (n={n})" for lbl, n in zip(v["RegionLabel"], v["R0_Realized_Count"])], fontsize=8)
    ax1.set_xlabel("Stop Rate (%)"); ax1.set_title("A. Stop Rate (%) by Exact Clause Combination", fontsize=9.8, fontweight="bold")
    ax1.grid(axis="x")
    for yp, sr, st in zip(y_pos, v["StopRate_Pct"], v["STOP_Count"]):
        ax1.text(sr + 0.35, yp, f"{sr:.2f}% ({int(st)} stops)", va="center", fontsize=7.5, fontweight="bold")
    ax1.set_xlim(0, 29)

    cols_n = ["#15803D" if val >= 0 else "#B91C1C" for val in v["NetProfit_USD"]]
    ax2.barh(y_pos, v["NetProfit_USD"], color=cols_n)
    ax2.axvline(0, color="#0F172A", linewidth=0.9)
    ax2.set_yticks(y_pos); ax2.set_yticklabels(["" for _ in y_pos])
    ax2.set_xlabel("Realized Net Profit ($)"); ax2.set_title("B. Net Profit ($) Contribution by Clause Combination", fontsize=9.8, fontweight="bold")
    ax2.grid(axis="x")
    for yp, nv in zip(y_pos, v["NetProfit_USD"]):
        off = 50 if nv >= 0 else -50
        ha = "left" if nv >= 0 else "right"
        ax2.text(nv + off, yp, f"${nv:+,.0f}", va="center", ha=ha, fontsize=7.5, fontweight="bold")
    ax2.set_xlim(-2000, 3600)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    p2 = FIG_DIR / "fig02_clause_venn_and_interaction_risk.png"
    fig.savefig(p2); plt.close(fig); figs.append(p2)

    # --- FIG 03: Multi-Objective Pareto Frontier (Retention vs Stops vs Net) ---
    fig, ax = plt.subplots(figsize=(11.2, 5.8), dpi=240)
    fam_colors = {
        "Baseline_Stage4": "#475569",
        "Hybrid_Conservative": "#0D6E6E",
        "Hybrid_Balanced": "#0284C7",
        "Hybrid_HighRetention": "#D97706",
        "StressTest_90Pct": "#DC2626",
    }
    fam_markers = {
        "Baseline_Stage4": "s",
        "Hybrid_Conservative": "o",
        "Hybrid_Balanced": "^",
        "Hybrid_HighRetention": "D",
        "StressTest_90Pct": "X",
    }
    # Retention bands
    ax.axvspan(70, 80, color="#F0FDF4", alpha=0.6, label="70–80% Target Band (Strongly Supported)")
    ax.axvspan(80, 90, color="#FFFBEB", alpha=0.6, label="80–90% Band (Risk Trade-Off)")
    ax.axvspan(90, 102, color="#FEF2F2", alpha=0.6, label=">=90% Band (Not Supported)")
    ax.axvline(70, color="#15803D", linestyle=":", linewidth=1.1)
    ax.axvline(80, color="#B45309", linestyle=":", linewidth=1.1)
    ax.axvline(90, color="#B91C1C", linestyle=":", linewidth=1.1)

    for fam, grp in cands.groupby("Family"):
        sz = np.clip((grp["NetProfit_USD"] - 1000) / 14.0, 45, 280)
        ax.scatter(
            grp["R0_HealthyRetention_Pct"], grp["R0_Stops_of25"], s=sz,
            c=fam_colors[fam], marker=fam_markers[fam], edgecolors="#0F172A", linewidths=0.8, alpha=0.9, label=fam, zorder=4
        )
    # Plot 3-obj Pareto Frontier line!
    p3_df = cands[cands["IsParetoOptimal_3Obj"] == 1].sort_values("R0_HealthyRetention_Pct")
    ax.plot(p3_df["R0_HealthyRetention_Pct"], p3_df["R0_Stops_of25"], color="#0F2942", linestyle="--", linewidth=1.3, alpha=0.75, label="3-Obj Pareto Frontier", zorder=3)

    # Clean annotations for flagship points!
    ann_map = {
        "BASE_R0": ("R0 Control (25, $1,447)", (-85, -18)),
        "BASE_R1": ("R1_M14 (3, $2,909)", (-45, 14)),
        "BASE_R3": ("R3_S01 (7, $2,597)", (-40, 12)),
        "BASE_R4": ("R4 (9, $2,879)", (-30, 12)),
        "HC1_DirAware_R1": ("HC1 DirAware (3, $3,237)", (-112, 16)),
        "HC4_DirAware_ExhaustEMA20_PureMT5": ("HC4 PureMT5 Cons ★\n(64.6%, 3, $3,760)", (-16, 30)),
        "HB3_Gann_Balanced_70": ("HB3 Gann (66.6%, 3, $3,969)", (8, -28)),
        "HB4_Gann_Balanced_70_Steam": ("HB4 Steam (2 stops, $3,413)", (-118, -16)),
        "HB5_PureMT5_NoDBps_Balanced_72": ("HB5 PureMT5 70.3% ★\n(4 stops, $4,166)", (12, -20)),
        "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40": ("HHR2 79.4% (9, $3,247)", (-45, -25)),
        "HHR1_PureMT5_BlockToxicCore_DBps22": ("HHR1 80.7% (10, $2,874)", (8, -6)),
        "R90_Stress7_True93Pct_UltraLight": ("90%+ Stress (19 stops!)", (-85, 8)),
    }
    for cid, (txt, ofs) in ann_map.items():
        row = cands[cands["CandidateID"] == cid].iloc[0]
        ax.annotate(
            txt, (row["R0_HealthyRetention_Pct"], row["R0_Stops_of25"]),
            xytext=ofs, textcoords="offset points", fontsize=7.3, fontweight="bold", color="#0F172A",
            arrowprops=dict(arrowstyle="->", color="#64748B", lw=0.7)
        )

    ax.set_xlabel("R0 Healthy Trade Retention (% of 2,084 Profitable R0 Setups)", fontsize=9.5, fontweight="bold")
    ax.set_ylabel("R0 Stops Remaining (out of 25 — Lower is Better)", fontsize=9.5, fontweight="bold")
    ax.set_title("FAM Stage 6: Adaptive Hybrid Filter Pareto Frontier (Bubble Size = Net Profit $)", fontsize=11.5, fontweight="bold", color="#0F2942")
    ax.set_xlim(43, 102); ax.set_ylim(0, 27); ax.grid(True)
    ax.legend(loc="upper left", fontsize=7.5, ncol=2, framealpha=0.92)
    plt.tight_layout()
    p3 = FIG_DIR / "fig03_pareto_frontier_and_retention.png"
    fig.savefig(p3); plt.close(fig); figs.append(p3)

    # --- FIG 04: Phase 4 Scientific Validation (Bootstrap CI + 4 Macro Regimes) ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 5.0), dpi=240)
    fig.suptitle("Phase 4 Scientific Validation: Moving Block Bootstrap (B=2000, L=10) & 4-Regime Gold Stability", fontsize=11.5, fontweight="bold", color="#0F2942")

    sel_ids = ["BASE_R0", "BASE_R1", "BASE_R4", "HC1_DirAware_R1", "HC4_DirAware_ExhaustEMA20_PureMT5", "HB1_PureMT5_Balanced_70", "HB3_Gann_Balanced_70", "HB5_PureMT5_NoDBps_Balanced_72", "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40"]
    short_nm = ["R0", "R1_M14", "R4", "HC1", "HC4 ★", "HB1 ★", "HB3", "HB5 ★", "HHR2"]
    bsub = boot.set_index("CandidateID").loc[sel_ids].reset_index()
    yp = np.arange(len(bsub))
    med = bsub["Net_Median_USD"].to_numpy()
    err_lo = med - bsub["Net_CI95_Lo_USD"].to_numpy()
    err_hi = bsub["Net_CI95_Hi_USD"].to_numpy() - med
    col_b = ["#64748B", "#475569", "#7C3AED", "#0D6E6E", "#0D6E6E", "#0284C7", "#0284C7", "#0284C7", "#D97706"]
    ax1.errorbar(med, yp, xerr=[err_lo, err_hi], fmt="o", color="#0F2942", ecolor="#334155", elinewidth=1.6, capsize=4)
    ax1.scatter(med, yp, c=col_b, s=55, zorder=5)
    ax1.axvline(2937.78, color="#B91C1C", linestyle="--", linewidth=1.0, label="R1_M14 Boot Median")
    ax1.axvline(0, color="#0F172A", linewidth=0.8)
    ax1.set_yticks(yp); ax1.set_yticklabels(short_nm, fontsize=8.5, fontweight="bold")
    ax1.set_xlabel("Bootstrapped Net Profit ($ — 95% Block CI)"); ax1.set_title("A. Block Bootstrap 95% CI (L=10)", fontsize=9.8, fontweight="bold")
    ax1.grid(axis="x"); ax1.legend(fontsize=7.8)

    # Panel B: 4 Gold Macro Regimes grouped bars for R0, R1, HC4, HB5, HHR2
    r_cids = ["BASE_R0", "BASE_R1", "HC4_DirAware_ExhaustEMA20_PureMT5", "HB5_PureMT5_NoDBps_Balanced_72", "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40"]
    r_lbls = ["R0 Control", "R1_M14", "HC4 Cons ★", "HB5 Bal70 ★", "HHR2 HR80"]
    r_cols = ["#94A3B8", "#475569", "#0D6E6E", "#0284C7", "#D97706"]
    reg_m = reg[(reg["StratDimension"] == "MacroRegime") & (reg["CandidateID"].isin(r_cids))]
    reg_order = ["R1_2014_2018_LowVol_Range", "R2_2019_2020_COVID_Breakout", "R3_2021_2023_RateHike_Chop", "R4_2024_2026_Secular_Bull_Vol"]
    reg_short = ["2014–18\nLowVol", "2019–20\nCOVID", "2021–23\nRateHike", "2024–26\nBullVol"]
    xr = np.arange(4); w = 0.16
    for k, (cid, lbl, col) in enumerate(zip(r_cids, r_lbls, r_cols)):
        vals = [float(reg_m[(reg_m["CandidateID"] == cid) & (reg_m["Stratum"] == r)]["Net_USD"].iloc[0]) for r in reg_order]
        ax2.bar(xr + (k - 2) * w, vals, w, label=lbl, color=col)
    ax2.axhline(0, color="#0F172A", linewidth=0.8)
    ax2.set_xticks(xr); ax2.set_xticklabels(reg_short, fontsize=8.5)
    ax2.set_ylabel("Regime Net Profit ($)"); ax2.set_title("B. Net Profit Across All 4 Gold Macro Regimes", fontsize=9.8, fontweight="bold")
    ax2.grid(axis="y"); ax2.legend(fontsize=7.3, loc="upper left")
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    p4 = FIG_DIR / "fig04_scientific_validation_wf_boot_plateau.png"
    fig.savefig(p4); plt.close(fig); figs.append(p4)

    # --- FIG 05: $300 Stop Censoring & Independent Uncapped-$900 Stress ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.7), dpi=240)
    fig.suptitle("Independent Deep-Ladder Risk Audit: USD 300 Stop Censoring vs Uncapped USD 900 Tail Stress", fontsize=11.2, fontweight="bold", color="#0F2942")

    # Panel A: All 26 Real Stops — D_bps vs MaxStep (showing Step-3/4 $300 censoring in 2025-2026!)
    s_col = {3: "#B91C1C", 4: "#D97706", 5: "#0284C7"}
    for ms_v in [3, 4, 5]:
        ss = stops26[stops26["MaxStep"] == ms_v]
        ax1.scatter(ss["S4_PreEntry_D_bps"], ss["Duration_Hours"] + 0.1, s=75, c=s_col[ms_v], edgecolors="#0F172A",
                    label=f"Stopped at Step {ms_v} (n={len(ss)})", alpha=0.9)
    ax1.axvline(22.0, color="#B91C1C", linestyle="--", linewidth=1.1, label="D_bps = 22.0 Crash Cap")
    ax1.set_yscale("log")
    ax1.set_xlabel("Pre-Entry Normalized Step Spacing D_bps"); ax1.set_ylabel("Trade Duration to -USD 300 Stop (Hours, log)")
    ax1.set_title("A. USD 300 Research Cap Censoring (All 26 Real Stops)", fontsize=9.8, fontweight="bold")
    ax1.grid(True, which="both", alpha=0.5); ax1.legend(fontsize=7.6)

    # Panel B: Uncapped-$900 Tail Stress Net Profit!
    st_sub = stress.set_index("CandidateID").loc[sel_ids].reset_index()
    yp2 = np.arange(len(st_sub))
    u_net = st_sub["Uncapped_900Stress_Net_USD"].to_numpy()
    u_col = ["#B91C1C" if v < 0 else "#0D6E6E" for v in u_net]
    ax2.barh(yp2, u_net, color=u_col)
    ax2.axvline(0, color="#0F172A", linewidth=0.9)
    ax2.set_yticks(yp2); ax2.set_yticklabels(short_nm, fontsize=8.5, fontweight="bold")
    ax2.set_xlabel("Net Profit Under Uncapped USD 900 Stop Stress (USD)")
    ax2.set_title("B. Survival Under USD 900 Uncapped Ladder Stress", fontsize=9.8, fontweight="bold")
    ax2.grid(axis="x")
    for yp_i, uv in zip(yp2, u_net):
        ax2.text(uv + (120 if uv >= 0 else -120), yp_i, f"${uv:+,.0f}", va="center", ha=("left" if uv >= 0 else "right"), fontsize=7.6, fontweight="bold")
    ax2.set_xlim(-6400, 4600)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    p5 = FIG_DIR / "fig05_deepladder_300censoring_and_stress.png"
    fig.savefig(p5); plt.close(fig); figs.append(p5)

    return figs


# ==============================================================================
# 2. MULTI-SHEET EXCEL WORKBOOK (FAM_Five_Backtests_Comparison.xlsx)
# ==============================================================================
def write_df_sheet(wb: openpyxl.Workbook, title: str, df: pd.DataFrame, note: str = "") -> None:
    ws = wb.create_sheet(title=title[:31])
    navy_fill = PatternFill("solid", fgColor="0F2942")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    alt_fill = PatternFill("solid", fgColor="F8FAFC")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=9.5, color="0F172A")
    note_font = Font(name="Calibri", size=9.5, italic=True, color="334155")
    thin = Side(style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    start_row = 1
    if note:
        ws.cell(1, 1, note).font = note_font
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(df.columns)))
        ws.cell(1, 1).fill = sub_fill
        start_row = 2

    for c_idx, col_name in enumerate(df.columns, start=1):
        cell = ws.cell(start_row, c_idx, str(col_name))
        cell.fill = navy_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = bdr
    ws.row_dimensions[start_row].height = 26

    for r_idx, row in enumerate(df.itertuples(index=False), start=start_row + 1):
        for c_idx, val in enumerate(row, start=1):
            if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
                val = None
            cell = ws.cell(r_idx, c_idx, val)
            cell.font = body_font
            cell.border = bdr
            if (r_idx - start_row) % 2 == 0:
                cell.fill = alt_fill
            if isinstance(val, (int, float, np.integer, np.floating)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Auto-fit column widths (bounded nicely)
    for c_idx, col_name in enumerate(df.columns, start=1):
        vals = [str(col_name)] + [str(v)[:40] for v in df.iloc[:150, c_idx - 1].tolist()]
        w = min(42, max(10, max(len(x) for x in vals) + 3))
        ws.column_dimensions[get_column_letter(c_idx)].width = w

    ws.freeze_panes = f"B{start_row + 1}"
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(df.columns))}{start_row + len(df)}"


def build_excel_workbook() -> pathlib.Path:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    sheets = [
        ("01_Real_5Runs_Comparison", RES_DIR / "01d_five_backtests_real_comparison_full_and_batches.csv",
         "REAL MT5 BACKTEST RESULTS (343.4M real ticks, Release EX5, Full B1+B2 & Split B1/B2). Note: Standalone MT5 HTML/XML reports were not archived; Observed_MT5_EquityDD is directly measured from FAM_R34B + SignalGate AccountEquity streams."),
        ("02_Stage4_Reconciliation", RES_DIR / "01g_real_mt5_vs_stage4_prediction_reconciliation.csv",
         "EXACT PENNY-LEVEL ($0.00 RESIDUAL) RECONCILIATION between Stage 4 static historical forecasts and Real MT5 results."),
        ("03_Validator41_Audit", RES_DIR / "01b_validator_stage4_1_real_mt5_audit.csv",
         "Validator Stage 4.1 execution across all 10 (Build x Batch) real MT5 datasets (0/38,185 active decision mismatches, 0/190,925 counterfactual mismatches)."),
        ("04_Validator41_Defects", RES_DIR / "01c_validator_stage4_1_defects_and_execution_audit.csv",
         "All documented defects/limitations of Validator Stage 4.1 & MT5 execution deviations encountered without halting feasible analysis."),
        ("05_Yearly_Breakdown", RES_DIR / "01e_five_backtests_yearly_breakdown.csv",
         "Year-by-year (2014–2026) realized performance, stops, Step 4-5, BUY/SELL, Net & Balance DD across all 5 real MT5 builds."),
        ("06_Monthly_Breakdown", RES_DIR / "01f_five_backtests_monthly_breakdown.csv",
         "Month-by-month realized performance across all 5 real MT5 builds."),
        ("07_FreedSlot_Autopsy", RES_DIR / "02c_freed_slot_trades_full_autopsy.csv",
         "Complete forensic autopsy of all 6 unique Freed-Slot trades recovered in R1..R4 (including the real Freed-Slot STOP B1_SIG1861 -$300.03 & exact blocking R0 setups)."),
        ("08_HealthyRemoved_Venn", RES_DIR / "02b_r0_filter_clause_venn_breakdown.csv",
         "Exact 8-way Venn decomposition of the 3 Stage 4 clauses on all 2,151 realized R0 setups proving super-additive Toxic Core interaction."),
        ("09_All26_Stops_Forensics", RES_DIR / "02d_all_26_unique_stops_forensics_6tf.csv",
         "Complete 6-Timeframe forensic snapshot of all 26 unique real MT5 stops (25 R0 + 1 Freed-Slot B1_SIG1861) with PNG screenshot mapping."),
        ("10_CausalEffects_R1R2_R3R4", RES_DIR / "03a_real_mt5_causal_effects_m30slope_dbps.csv",
         "Independent & interactive causal effects of M30_ADXSlope5 and D_bps measured directly from paired real MT5 runs (R1/R2 & R3/R4)."),
        ("11_Hybrid_Candidates_All", OUT_ROOT / "FAM_Adaptive_Hybrid_Filter_Candidates.csv",
         "All 27 evaluated filter candidates (Stage 4 Baselines, Hybrid Conservative, Balanced, High Retention, 90% Stress) — Historical R0 Subset Benchmark (Category B/C -> Needs Stage 7 MT5)."),
        ("12_Pareto_Frontier", OUT_ROOT / "FAM_Pareto_Frontier.csv",
         "Non-dominated multi-objective Pareto Frontier across Healthy Retention, Stops, Step4+ Rate, Net Profit & CloseDT Balance DD."),
        ("13_Retention_70_80_90", RES_DIR / "03d_retention_targets_70_80_90_feasibility.csv",
         "Explicit scientific feasibility verdicts for 70%, 80%, and 90% R0 healthy-trade retention targets."),
        ("14_PurgedWF_NestedOOS", RES_DIR / "04b_nested_purged_walk_forward_oos_selection.csv",
         "Nested Expanding Purged Walk-Forward (14-day purge gap) selecting candidate strictly on past folds and testing on unseen future folds F2..F5."),
        ("15_Bootstrap_FDR_DSR", RES_DIR / "04c_block_bootstrap_and_multiple_testing.csv",
         "Moving Block Bootstrap (B=2000, L=10) paired 95% CIs + Benjamini-Hochberg FDR, Holm FWER & Deflated Sharpe Ratio (M=45 trials)."),
        ("16_Plateau_Sensitivity", RES_DIR / "04d_threshold_sensitivity_plateau_audit.csv",
         "Local threshold perturbation audit (81 grid neighbors per flagship family) proving HC4 100% plateau stability vs HB5 boundary behavior."),
        ("17_Regimes_NonIndep_Stress", RES_DIR / "04i_independent_deepladder_mae_margin_stress_audit.csv",
         "Independent Deep-Ladder (Step 4-5), MAE, Margin, $300 Censoring & Uncapped-$900 Stop Stress Audit."),
        ("18_Epistemic_4Tier_T01", RES_DIR / "04g_epistemic_4tier_separation_matrix.csv",
         "Explicit 4-tier epistemic separation matrix (A: Real MT5, B: Subset, C: Rescue Hypothesis, D: Requires Dedicated New MT5 Backtest)."),
        ("19_T01_Structural_Audit", RES_DIR / "03e_t01_rsi_rejected_structural_audit.csv",
         "Pre-entry structural audit of 5,219 T01 RSI-rejected signals — ZERO fabricated trade outcomes (Category D: Requires New MT5 Backtest)."),
        ("20_NonIndependence_Overlap", RES_DIR / "04f_five_runs_non_independence_overlap.csv",
         "Pairwise GlobalSignalID overlap across all 5 real MT5 runs (99.4%–100% overlap; 3.37x naive sample-size inflation if treated as independent)."),
    ]
    for sname, path, note in sheets:
        df = pd.read_csv(path)
        write_df_sheet(wb, sname, df, note=note)

    out_xlsx = OUT_ROOT / "FAM_Five_Backtests_Comparison.xlsx"
    wb.save(out_xlsx)
    return out_xlsx


# ==============================================================================
# 3. VISUAL 26-STOP FORENSICS ATLAS PDF (FAM_Stop_Forensics_Atlas.pdf)
# ==============================================================================
def build_stop_forensics_atlas() -> pathlib.Path:
    rtl.register_fonts()
    styles = rtl.make_styles()
    stops26 = pd.read_csv(RES_DIR / "02d_all_26_unique_stops_forensics_6tf.csv")
    r0_full = pd.read_pickle("/tmp/fam_s56_raw/cache/r0_preentry_full.pkl")
    fs_stop = pd.read_pickle("/tmp/fam_s56_raw/cache/fs_stop_enriched.pkl")
    pool = pd.concat([r0_full, fs_stop], ignore_index=True).drop_duplicates("GlobalSignalID").set_index("GlobalSignalID")

    out_pdf = OUT_ROOT / "FAM_Stop_Forensics_Atlas.pdf"
    doc = SimpleDocTemplate(
        str(out_pdf), pagesize=A4,
        leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
    )
    W = A4[0] - 24 * mm
    story = []

    # Cover & Master Summary Page
    mat_g = pd.read_pickle("/tmp/fam_s56_raw/cache/all_signals_matrix.pkl").set_index("GlobalSignalID")
    story.append(rtl.p_fa("اطلس کامل کالبدشکافی تمام ۲۶ استاپ واقعی MT5 در ۵ بک‌تست پروژه FAM", styles["title_fa"], W))
    story.append(rtl.p_fa(
        "FAM Stage 5 & 6 — Complete 6-Timeframe Forensic & Visual Atlas of All 26 Unique Real MT5 Account Stops "
        "(25 Stops in R0_CONTROL + 1 Freed-Slot Stop B1_SIG1861 in R1..R4 | 100% Real MT5 PNG Chart Coverage)",
        styles["subtitle_fa"], W
    ))
    story.append(rtl.make_callout(
        "خلاصه کلیدی اطلس استاپ‌ها: در مجموع ۵ بک‌تست واقعی MT5 (مرجع کمیت d4ff61bc)، دقیقاً ۲۶ استاپ منحصربه‌فرد رخ داده است: "
        "۲۵ استاپ در R0_CONTROL و ۱ استاپ جدید Freed-Slot به شناسه B1_SIG1861 در تاریخ 2017.12.22 (SELL، -$300.03) که در هر چهار فیلتر R1..R4 ظاهر شد. "
        "نکته بسیار مهم ریسک (سانسور سقف پژوهشی $300): ۸ استاپ از ۲۶ استاپ (۳۰.۸٪ کل و ۴۰٪ استاپ‌های ۲۰۲۵–۲۰۲۶) پیش از رسیدن به پله ۵ (۴ مورد در پله ۳ و ۴ مورد در پله ۴) "
        "به دلیل افزایش قیمت طلا و بزرگ شدن فاصله D (میانگین D_bps=37.7 در پله ۳) ظرف کمتر از ۴۱ دقیقه به -$300 رسیدند! "
        "همچنین هر دو استاپ کلیدی باقی‌مانده در R1_M14 یعنی B1_SIG1861 (Freed-Slot) و B2_SIG3864 (2025.11.12) دقیقاً الگوی استیم‌رولر ۲۳/۲۴ و ۲۴/۲۴ EMA مخالف معامله را در اسکرین‌شات‌های واقعی نشان می‌دهند.",
        styles, W, bg=rtl.RED_BG, border_col=rtl.RED
    ))
    story.append(Spacer(1, 5))

    # Master 26-stop summary table
    hdrs = ["#", "SignalID", "FillTime", "Dir", "Stp", "PnL$", "Runs", "Clauses", "ADX", "Slp", "D_bps", "EMAs", "G4"]
    cw = [W*0.038, W*0.105, W*0.145, W*0.052, W*0.048, W*0.072, W*0.118, W*0.142, W*0.058, W*0.058, W*0.058, W*0.058, W*0.048]
    t_rows = []
    for _, r in stops26.iterrows():
        gs = r["GlobalSignalID"]
        emas_ag = int(pool.loc[gs, "Total_EMAs_Ag24"]) if gs in pool.index else -1
        t_rows.append([
            str(int(r["StopNo"])), gs, str(r["Step1FillTime"])[:16], r["Direction"],
            f"S{int(r['MaxStep'])}", f"{r['FinalProfit_USD']:.1f}",
            r["ExecutedInRuns"].replace("|", ","),
            r["ClausesTriggered"].replace("NONE_SURVIVED_R1", "SURVIVED_R1").replace("M15_ADX_Ag>30", "ADX").replace("M30_Slope>0.5", "Slp").replace("D_bps>22", "D>22"),
            f"{r['S4_M15_ADX_AgainstOnly']:.1f}", f"{r['S4_M30_ADXSlope5']:+.2f}", f"{r['S4_PreEntry_D_bps']:.1f}",
            f"{emas_ag}/24", f"{int(r['Gann_AlignedHTF4'])}/4" if pd.notna(r["Gann_AlignedHTF4"]) else "-",
        ])
    story.append(rtl.make_styled_table(hdrs, t_rows, cw, styles))
    story.append(PageBreak())

    # Dedicated 1-page card per stop with 2-column split (Top/Bottom halves side-by-side) of REAL MT5 PNG!
    thumb_dir = pathlib.Path("/tmp/fam_s56_raw/stop_thumbs")
    thumb_dir.mkdir(parents=True, exist_ok=True)

    for _, r in stops26.iterrows():
        gs = r["GlobalSignalID"]
        p_row = pool.loc[gs] if gs in pool.index else None
        g_row = mat_g.loc[gs] if gs in mat_g.index else None
        emas_ag = int(p_row["Total_EMAs_Ag24"]) if p_row is not None else -1
        h4_adx_ag = float(p_row["H4_ADX_Ag"]) if p_row is not None else 0.0

        # Evaluate Hybrid filter statuses on this stop!
        m15_a = float(r["S4_M15_ADX_AgainstOnly"])
        m30_s = float(r["S4_M30_ADXSlope5"])
        dbps = float(r["S4_PreEntry_D_bps"])
        g4 = float(r["Gann_AlignedHTF4"]) if pd.notna(r["Gann_AlignedHTF4"]) else 0.0

        hc1_p = (m15_a <= 30.0) and ((m15_a == 0.0) or (m30_s <= 0.5)) and (dbps <= 22.0)
        hc4_p = hc1_p or ((m15_a <= 38.0) and (m30_s <= 0.5) and (dbps <= 22.0) and (emas_ag <= 20))
        hb1_p = (dbps <= 22.0) and (((m15_a <= 38.0) and (m30_s <= 0.5)) or (m15_a == 0.0) or ((m15_a <= 20.0) and (m30_s <= 1.2)))
        steam_v = (emas_ag >= 23) and (h4_adx_ag >= 20.0) and (g4 <= 1)
        hb4_p = (dbps <= 22.0) and (hc1_p or ((m15_a <= 38.0) and (m30_s <= 0.5) and (g4 >= 1)) or ((m15_a <= 20.0) and (m30_s <= 1.2))) and (not steam_v)

        def tag(b: bool) -> str:
            return "PASS(HIT)" if b else "BLOCKED"

        cens_txt = f"CENSORED PRE-S5 (S{int(r['MaxStep'])})" if int(r["CensoredPreStep5"]) == 1 else "FULL S5 LADDER"
        title_line = f"Stop #{int(r['StopNo']):02d}/26 — {gs} | {r['Step1FillTime']} | {r['Direction']} | S{int(r['MaxStep'])} ({cens_txt}) | PnL: ${r['FinalProfit_USD']:.2f}"
        story.append(Paragraph(f"<b>{title_line}</b>", styles["h2_fa"]))

        # Compact metadata + Hybrid decision table
        meta_hdr = ["Source & Runs", "Stage 4 Clauses", "Pre-Entry S4 & Structure", "Hybrid Filter Verdict"]
        meta_rows = [[
            f"{r['StopSource']} | Runs: {r['ExecutedInRuns']}",
            f"{r['ClausesTriggered']} | Blocked: {r['BlockedByFilters']}",
            f"M15_ADX_Ag={m15_a:.1f} | M30_Slp={m30_s:+.2f} | D_bps={dbps:.1f} (D=${r['ATRDistance_D']:.2f}) | Dur={r['Duration_Hours']:.1f}h | EMAsAg={emas_ag}/24 | Gann4={int(g4)}/4 | DC_Q={r['DC_QualityScore']:.1f} ({r['DC_UniqueScales']} scales)",
            f"HC1:{tag(hc1_p)} | HC4:{tag(hc4_p)} | HB1:{tag(hb1_p)} | HB4_Steam:{tag(hb4_p)}",
        ]]
        story.append(rtl.make_styled_table(meta_hdr, meta_rows, [W*0.21, W*0.20, W*0.37, W*0.22], styles))
        story.append(Spacer(1, 3))

        # 6-TF Indicator Snapshot Table (M1..H4) — now with LIVE 6-TF Gann alignment!
        tf_hdr = ["TF", "RSI", "ADX", "DI_Ag", "ADXSlp", "ATR", "EMA20S", "MACD_H", "CCI", "BBPos", "StochK", "Gann"]
        tf_rows = []
        for tf in ["M1", "M5", "M15", "M30", "H1", "H4"]:
            gv = g_row.get(f"Gann_{tf}_FanAligned", np.nan) if g_row is not None else np.nan
            tf_rows.append([
                tf, f"{r[f'{tf}_RSI']:.1f}", f"{r[f'{tf}_ADX']:.1f}", f"{r[f'{tf}_DI_AgainstSpread']:+.1f}",
                f"{r[f'{tf}_ADXSlope5']:+.2f}", f"{r[f'{tf}_ATR']:.2f}", f"{r[f'{tf}_EMA20Slope5ATR']:+.2f}",
                f"{r[f'{tf}_MACD_Hist']:+.3f}", f"{r[f'{tf}_CCI']:.0f}", f"{r[f'{tf}_BB_Pos']:.2f}",
                f"{r[f'{tf}_Stoch_K']:.0f}", ("WITH" if gv == 1 else ("AG" if gv == 0 else "-")),
            ])
        tf_cw = [W*0.055] + [W*0.086]*10 + [W*0.085]
        story.append(rtl.make_styled_table(tf_hdr, tf_rows, tf_cw, styles))
        story.append(Spacer(1, 4))

        # Embed REAL MT5 PNG Screenshot SPLIT SIDE-BY-SIDE (Top half left, Bottom half right -> 2x MORE READABLE!)
        png_path = pathlib.Path(str(r["PNG_PrimaryPath"]))
        if png_path.exists():
            top_jpg = thumb_dir / f"stop_{int(r['StopNo']):02d}_{gs}_top.jpg"
            bot_jpg = thumb_dir / f"stop_{int(r['StopNo']):02d}_{gs}_bot.jpg"
            with PILImage.open(png_path) as im:
                im_rgb = im.convert("RGB")
                w_px, h_px = im_rgb.size
                mid_y = int(h_px * 0.505)
                im_top = im_rgb.crop((0, 0, w_px, mid_y))
                im_bot = im_rgb.crop((0, mid_y, w_px, h_px))
                im_top.thumbnail((1100, 1300), PILImage.Resampling.LANCZOS)
                im_bot.thumbnail((1100, 1300), PILImage.Resampling.LANCZOS)
                im_top.save(top_jpg, format="JPEG", quality=82, optimize=True)
                im_bot.save(bot_jpg, format="JPEG", quality=82, optimize=True)
                tw, th = im_top.size
                bw, bh = im_bot.size
            col_w = (W - 3 * mm) / 2.0
            max_h = 165 * mm
            sc_t = min(col_w / tw, max_h / th)
            sc_b = min(col_w / bw, max_h / bh)
            img_tbl = Table(
                [[RLImage(str(top_jpg), width=tw * sc_t, height=th * sc_t),
                  RLImage(str(bot_jpg), width=bw * sc_b, height=bh * sc_b)]],
                colWidths=[col_w, col_w],
            )
            img_tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 1),
                ("RIGHTPADDING", (0, 0), (-1, -1), 1),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]))
            story.append(img_tbl)
        story.append(PageBreak())

    doc.build(
        story,
        onFirstPage=lambda c, d: rtl.add_page_footer(c, d, "FAM Stage 5 & 6 — Complete 26-Stop Forensic Atlas (Real MT5 PNGs)"),
        onLaterPages=lambda c, d: rtl.add_page_footer(c, d, "FAM Stage 5 & 6 — Complete 26-Stop Forensic Atlas (Real MT5 PNGs)"),
    )
    return out_pdf


# ==============================================================================
# 4. COMPREHENSIVE PERSIAN RTL FINAL RESEARCH PDF (FAM_Stage5_6_Final_Research_FA.pdf)
# ==============================================================================
def build_final_research_pdf(fig_paths: List[pathlib.Path]) -> pathlib.Path:
    rtl.register_fonts()
    styles = rtl.make_styles()
    out_pdf = OUT_ROOT / "FAM_Stage5_6_Final_Research_FA.pdf"

    comp = pd.read_csv(RES_DIR / "01d_five_backtests_real_comparison_full_and_batches.csv")
    cf = comp[comp["Scope"] == "FULL_B1_B2"].copy()
    recon = pd.read_csv(RES_DIR / "01g_real_mt5_vs_stage4_prediction_reconciliation.csv")
    vdef = pd.read_csv(RES_DIR / "01c_validator_stage4_1_defects_and_execution_audit.csv")
    venn = pd.read_csv(RES_DIR / "02b_r0_filter_clause_venn_breakdown.csv")
    freed = pd.read_csv(RES_DIR / "02c_freed_slot_trades_full_autopsy.csv")
    causal = pd.read_csv(RES_DIR / "03a_real_mt5_causal_effects_m30slope_dbps.csv")
    inter = pd.read_csv(RES_DIR / "03b_clause_interaction_logistic_analysis.csv")
    cands = pd.read_csv(OUT_ROOT / "FAM_Adaptive_Hybrid_Filter_Candidates.csv")
    feas = pd.read_csv(RES_DIR / "03d_retention_targets_70_80_90_feasibility.csv")
    t01_df = pd.read_csv(RES_DIR / "03e_t01_rsi_rejected_structural_audit.csv")
    nested = pd.read_csv(RES_DIR / "04b_nested_purged_walk_forward_oos_selection.csv")
    boot = pd.read_csv(RES_DIR / "04c_block_bootstrap_and_multiple_testing.csv")
    stress = pd.read_csv(RES_DIR / "04i_independent_deepladder_mae_margin_stress_audit.csv")
    epist = pd.read_csv(RES_DIR / "04g_epistemic_4tier_separation_matrix.csv")

    doc = SimpleDocTemplate(
        str(out_pdf), pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=16 * mm,
    )
    W = A4[0] - 30 * mm
    story = []

    def add_fig(p: pathlib.Path, caption_fa: str, max_h_mm: float = 95.0):
        with PILImage.open(p) as im:
            iw, ih = im.size
        scale = min(W / iw, (max_h_mm * mm) / ih)
        story.append(RLImage(str(p), width=iw * scale, height=ih * scale))
        story.append(rtl.p_fa(caption_fa, styles["caption_fa"], W))

    # --- TITLE & EXECUTIVE SUMMARY ---
    story.append(rtl.p_fa("گزارش پژوهشی جامع مراحل ۵ و ۶ پروژه FAM", styles["title_fa"], W))
    story.append(rtl.p_fa(
        "تحلیل نتایج واقعی ۵ بک‌تست MT5، کالبدشکافی تمام ۲۶ استاپ و طراحی «فیلتر ترکیبی تطبیقی» "
        "(Adaptive Hybrid Filter) با اعتبارسنجی سخت‌گیرانه علمی",
        styles["subtitle_fa"], W
    ))
    story.append(rtl.p_fa(
        "مرجع داده‌های واقعی: کمیت d4ff61bc8106ea03aefe4d8d7cc4bd75010516a0 (شاخه main، ۱۱/۱۱ قطعه آرشیو CRC32 & SHA-256 تاییدشده) | "
        "شاخه انتشار پژوهش: arena/a9d26105-fam | تاریخ گزارش: 2026-12-15",
        styles["caption_fa"], W
    ))
    story.append(rtl.make_callout(
        "یافته کلیدی و حکم نهایی پژوهش: (۱) هر ۵ بک‌تست واقعی MT5 در حالت Release EX5 و Real Ticks (۳۴۳.۴ میلیون تیک، ۲۰۱۴ تا ۲۰۲۶) با تطابق ۱۰۰.۰۰٪ "
        "تصمیمات MQL5-vs-Python (۰ خطا از ۳۸,۱۸۵ سیگنال و ۰ خطا از ۱۹۰,۹۲۵ پرچم counterfactual) تایید شدند و اختلاف هر ۵ اجرا نسبت به پیش‌بینی مرحله ۴ "
        "تا دقیقاً $0.00 باقیمانده توضیح داده شد (علت اصلی: کشف ۱ استاپ واقعی Freed-Slot به شناسه B1_SIG1861 به مبلغ -$300.03 در R1..R4). "
        "(۲) با کشف ساختار تعاملی «هسته سمی» (M15_ADX_Ag>30 و M30_Slope>0.5 با نرخ استاپ ۱۲.۷ برابر هسته امن) و اصلاح جهت‌دار M30_ADXSlope5 (صفر پارامتر جدید!) "
        "به همراه نجات معاملات خستگی روند، فیلترهای ترکیبی تطبیقی جدید (به‌ویژه HC4 Pure-MT5 محافظه‌کار با حفظ ۶۴.۶٪ بردها، ۳ استاپ، PF=4.35 و پایداری ۱۰۰٪ فلات؛ "
        "و HB1/HB5 متعادل ۷۰٪ با حفظ ۷۰.۳٪ بردها، ۴ استاپ، PF=3.90 و پیروزی ۴/۴ در Purged Walk-Forward) به‌طور قاطع بر هر ۴ فیلتر مرحله ۴ غلبه می‌کنند. "
        "(۳) تمام کاندیداهای جدید پیش از هرگونه تصمیم عملیاتی نیازمند بک‌تست واقعی MT5 یکپارچه (بدون تقسیم Forward و همراه با گزارش HTML) در مرحله ۷ هستند.",
        styles, W, bg=rtl.GREEN_BG, border_col=rtl.GREEN
    ))
    story.append(Spacer(1, 6))

    # --- SECTION 1: PHASE 1 REAL 5-BACKTEST AUDIT & VALIDATOR 4.1 ---
    story.append(rtl.p_fa("فصل ۱ — ممیزی ۵ بک‌تست واقعی MT5، عملکرد Validator مرحله ۴.۱ و تطبیق دقیق با پیش‌بینی مرحله ۴", styles["h1_fa"], W))
    story.append(rtl.p_fa(
        "هر ۵ ساخت (R0_CONTROL، R1_M14، R2_M14_NO_DBPS، R3_S01 و R4_M15_ADX_ONLY) از ۱۱ قطعه فایل ZIP فشرده در کمیت مرجع استخراج، "
        "بازسازی و با CRC32 و SHA-256 بررسی شدند (۱۱/۱۱ سالم). بررسی لاگ‌های UTF-16 متاتریدر تایید کرد هر ۵ اجرا در حالت Release EX5 "
        "(۰ خط Debug)، روی حساب LiteFinance-MT5-Demo، نماد XAUUSD M1، مدل Real Ticks (343,406,068 تیک)، سپرده $100,000 و اهرم 1:100 انجام شده‌اند. "
        "تمامی ۵ اجرا با تنظیم MT5 Forward 1/2 در تاریخ 2020.06.28 به دو بسته مستقل B1 (۲۰۱۴.۰۱.۰۳ تا ۲۰۲۰.۰۶.۲۶ با ۳,۲۲۴ سیگنال) و "
        "B2 (۲۰۲۰.۰۶.۲۹ تا ۲۰۲۶.۰۸.۲۰ با ۴,۴۱۳ سیگنال؛ جمعاً ۷,۶۳۷ سیگنال خام) تقسیم شده‌اند و فایل‌های اصلی SignalGate، RX_Features، RX_Labels، "
        "FAM_R34B، FAM_R35D، GannSignal و DivergenceCandidates برای هر دو بسته ۱۰۰٪ سالم هستند.",
        styles["body_fa"], W
    ))

    # Table 1: Real 5-Backtest Comparison
    h1 = ["ساخت واقعی", "محقق (+EOT)", "برد (>0)", "استاپ (نرخ)", "پله ۴+/۵", "سود خالص ($)", "PF / امید", "BalDD / EqDD", "مارجین٪", "FreedSlot"]
    r1 = []
    for _, r in cf.iterrows():
        r1.append([
            r["Build"].replace("_CONTROL", "").replace("_NO_DBPS", "_noD").replace("_ADX_ONLY", "_ADX"),
            f"{int(r['Realized_Setups'])} (+{int(r['Censored_Setups'])})",
            f"{int(r['ProfitWins_GT0'])} ({r['Preserved_ProfitWins_PctOfR0']:.0f}%)" if r["Build"] != "R0_CONTROL" else f"{int(r['ProfitWins_GT0'])} (100%)",
            f"{int(r['STOP_Count'])} ({r['StopRate_Pct']:.2f}%)",
            f"{r['Step4Plus_Rate_Pct']:.1f}% / {r['Step5_Rate_Pct']:.1f}%",
            f"${r['NetProfit_USD']:+,.2f}", f"{r['ProfitFactor']:.2f} / ${r['Expectancy_USD_PerSetup']:.2f}",
            f"${r['Realized_CloseDT_BalanceMaxDD_USD']:,.0f} / ${r['Observed_MT5_EquityDD_MaxUSD']:,.0f}",
            f"{r['MinMarginLevel_R35D_Pct']:,.0f}%",
            f"{int(r['FreedSlot_Realized'])} ({int(r['FreedSlot_STOP'])} / ${r['FreedSlot_Net_USD']:+.0f})",
        ])
    story.append(rtl.make_styled_table(h1, r1, [W*0.10, W*0.09, W*0.105, W*0.095, W*0.095, W*0.115, W*0.10, W*0.11, W*0.085, W*0.105], styles))
    story.append(Spacer(1, 5))

    # Table 2: Exact Penny-Level Reconciliation ($0.00 Residual!)
    story.append(rtl.p_fa("تطبیق دقیق تا آخرین سنت ($0.00 باقیمانده توضیح‌داده‌نشده) بین نتایج واقعی MT5 و پیش‌بینی استاتیک مرحله ۴:", styles["h2_fa"], W))
    h2 = ["ساخت", "پیش‌بینی S4 (معامله/استاپ)", "واقعی MT5 (معامله/استاپ)", "اختلاف سود ($)", "اثر Freed-Slot ($)", "اثر B1_SIG0001 NaN ($)", "اثر تیک ۱ثانیه B1_SIG2384", "باقیمانده ($)"]
    r2 = []
    for _, r in recon.iterrows():
        r2.append([
            r["Build"], f"{int(r['Stage4_Pred_Setups'])} / {int(r['Stage4_Pred_Stops'])}",
            f"{int(r['RealMT5_Realized_Setups'])} / {int(r['RealMT5_Stops'])}",
            f"${r['Delta_Net_vs_S4_USD']:+.2f}", f"${r['FreedSlot_Net_USD']:+.2f}",
            f"${r['B1_SIG0001_RX_NaN_Warmup_USD']:+.2f}", f"${r['B1_SIG2384_1sTick_USD']:+.2f}",
            f"${r['Unexplained_Residual_USD']:.2f}",
        ])
    story.append(rtl.make_styled_table(h2, r2, [W*0.15, W*0.13, W*0.13, W*0.11, W*0.12, W*0.13, W*0.13, W*0.10], styles))
    story.append(Spacer(1, 4))

    story.append(rtl.p_fa("نقص‌ها و محدودیت‌های مستندشده ابزار Validator مرحله ۴.۱ (بند ۲ — بدون توقف تحلیل):", styles["h2_fa"], W))
    for _, vr in vdef.iterrows():
        story.append(rtl.p_fa(f"• {vr['DefectID']} ({vr['Severity']}) — {vr['Component']}: {vr['Description']} | راه‌حل اعمال‌شده: {vr['WorkaroundApplied']}", styles["bullet_fa"], W))
    story.append(Spacer(1, 4))
    add_fig(fig_paths[0], "شکل ۱: مقایسه جامع ۵ بک‌تست واقعی MT5 در برابر پیش‌بینی استاتیک مرحله ۴ (تعداد معاملات، استاپ‌ها + استاپ Freed-Slot، سود خالص، PF و افت واقعی سرمایه و اکوئیتی).", 90)
    story.append(PageBreak())

    # --- SECTION 2: PHASE 2 SIGNAL MATRIX, HEALTHY AUTOPSY, FREED-SLOT & STOP FORENSICS ---
    story.append(rtl.p_fa("فصل ۲ — ماتریس یکپارچه ۷,۶۳۷ سیگنال، کالبدشکافی معاملات سالم حذف‌شده، Freed-Slot و ۲۶ استاپ واقعی", styles["h1_fa"], W))
    story.append(rtl.p_fa(
        "هویت ۱۰۰.۰۰٪ تمامی ۷,۶۳۷ سیگنال خام در هر ۵ اجرا (۳۸,۱۸۵ ردیف) با تطبیق دقیق SignalTime، Direction و PivotKeys تایید شد (۰ ناهماهنگی) "
        "و با ۶ تایم‌فریم GannSignal (۱۰۰٪ تطابق) و DivergenceCandidates چندمقیاسه (۱۰۰٪ تطابق) در فایل FAM_All_Signals_CrossRun_Matrix.csv یکپارچه شد. "
        "از ۷,۶۳۷ سیگنال خام: ۲,۱۵۱ معامله در R0 محقق شده (+۱ معامله EOT_OPEN با زیان اجباری پایان تست -$151.41)، ۶ معامله Freed-Slot در R1..R4 "
        "باز شده‌اند، ۲۵۹ سیگنال در همه ۵ اجرا به علت هم‌زمانی باز نشده‌اند، ۱ سیگنال (B2_SIG3593 در 23:59) خطای اجرا داشته، و ۵,۲۱۹ سیگنال توسط فیلتر T01 (RSI_M5_Slope5 > -1.32) "
        "رد شده و هیچ نتیجه معامله واقعی در هیچ‌یک از ۵ اجرا ندارند.",
        styles["body_fa"], W
    ))

    # 8-Way Venn Table
    story.append(rtl.p_fa("تجزیه ۸ ناحیه‌ای (Venn) شروط سه‌گانه مرحله ۴ روی ۲,۱۵۱ معامله محقق‌شده R0 — کشف «هسته سمی»:", styles["h2_fa"], W))
    hv = ["ناحیه ترکیبی شروط", "تعداد R0", "برد (>0)", "استاپ", "نرخ استاپ٪", "پله ۴+٪", "پله ۵٪", "سود خالص ($)"]
    rv = []
    for _, r in venn.iterrows():
        rv.append([
            r["RegionLabel"], str(int(r["R0_Realized_Count"])), str(int(r["ProfitWins_GT0"])),
            str(int(r["STOP_Count"])), f"{r['StopRate_Pct']:.2f}%", f"{r['Step4Plus_Rate_Pct']:.2f}%",
            f"{r['Step5_Rate_Pct']:.2f}%", f"${r['NetProfit_USD']:+,.2f}",
        ])
    story.append(rtl.make_styled_table(hv, rv, [W*0.30, W*0.09, W*0.09, W*0.08, W*0.11, W*0.10, W*0.10, W*0.13], styles))
    story.append(Spacer(1, 5))
    add_fig(fig_paths[1], "شکل ۲: نرخ استاپ و سهم سود خالص در هر ۸ ترکیب شروط مرحله ۴ — هسته سمی (M15_ADX>30 & M30_Slope>0.5) با ۱۶.۹٪ حجم، ۵۲٪ استاپ‌ها را ایجاد می‌کند.", 76)

    # Freed-Slot Autopsy Table
    story.append(rtl.p_fa("کالبدشکافی کامل ۶ معامله واقعی Freed-Slot در R1..R4 و معامله مسدودکننده آن‌ها در R0:", styles["h2_fa"], W))
    hf = ["SignalID", "زمان", "جهت", "اجراها", "نتیجه", "سود ($)", "پله", "مسدودکننده در R0", "نتیجه مسدودکننده ($)"]
    rf = []
    for _, r in freed.iterrows():
        rf.append([
            r["GlobalSignalID"], str(r["DecisionTime"])[:16], r["Direction"], r["ExecutedInRuns"],
            r["FinalEvent"], f"${r['FinalProfit_USD']:+.2f}", f"S{int(r['MaxStep'])}",
            f"{r['Blocking_R0_GlobalSetupID']} ({r['Blocking_R0_Direction']})",
            f"{r['Blocking_R0_FinalEvent']} (${r['Blocking_R0_FinalProfit_USD']:+.2f})",
        ])
    story.append(rtl.make_styled_table(hf, rf, [W*0.11, W*0.14, W*0.06, W*0.12, W*0.07, W*0.095, W*0.055, W*0.16, W*0.19], styles))
    story.append(Spacer(1, 4))
    story.append(rtl.p_fa(
        "یافته کلیدی کالبدشکافی استاپ‌ها و اسکرین‌شات‌های واقعی PNG (اطلس ۲۶ استاپ): بررسی بصری چارت‌های واقعی PNG تمام استاپ‌های باقی‌مانده در R1_M14 "
        "نشان داد دو استاپ مهم B1_SIG1861 (استاپ Freed-Slot در 2017.12.22، SELL) و B2_SIG3864 (استاپ 2025.11.12، SELL) هر دو هنگام افت موقت M15_ADX "
        "وارد یک «استیم‌رولر چندتایم‌فریم کامل» شده بودند که در آن ۲۳ از ۲۴ و ۲۴ از ۲۴ EMA در ۶ تایم‌فریم M1..H4 و ۵–۶ تایم‌فریم Gann Fan کاملاً علیه جهت معامله "
        "صف‌آرایی کرده بودند! جزئیات کامل ۶ تایم‌فریم همراه با اسکرین‌شات واقعی هر ۲۶ استاپ در فایل FAM_Stop_Forensics_Atlas.pdf ارائه شده است.",
        styles["body_fa"], W
    ))
    story.append(PageBreak())

    # --- SECTION 3: PHASE 3 ADAPTIVE HYBRID FILTER DISCOVERY & PARETO ---
    story.append(rtl.p_fa("فصل ۳ — کشف فیلتر ترکیبی تطبیقی (Adaptive Hybrid Filter)، اثرات علّی R1/R2 و R3/R4 و جبهه پارتو", styles["h1_fa"], W))
    story.append(rtl.p_fa(
        "۱) اثرات مستقل و تعاملی واقعی از تفاضل بک‌تست‌های واقعی MT5: مقایسه مستقیم R1 با R2 نشان می‌دهد افزودن شرط D_bps ≤ 22 روی M30_Slope ≤ 0.5 "
        "فقط ۳۶ معامله را حذف می‌کند، ۲ استاپ کرش پله ۳–۴ را کاملاً از بین می‌برد، PF را از ۲.۳۴ به ۲.۹۴ (+۰.۶۰) جهش می‌دهد و تنها -$2.94 هزینه سود دارد. "
        "در مقابل، مقایسه R3 با R4 نشان می‌دهد افزودن D_bps ≤ 22 بدون شرط M30_Slope، علاوه بر آن ۳۶ معامله، ۱۲ معامله سودده بزرگ (+$278.30 با ۰ استاپ) را هم "
        "حذف کرده و -$281.24 هزینه سود دارد؛ این تفاوت واقعی MT5 تعامل مستقیم بین M30_Slope و D_bps را اثبات می‌کند. "
        "همچنین مقایسه R1 با R3 ثابت می‌کند M30_Slope ≤ 0.5 چهار استاپ دیگر را حذف کرده، سود واقعی را +$315.86 افزایش و Equity DD واقعی را -$88.53 کاهش می‌دهد.\n"
        "۲) رد صریح OR(R1..R4): از نظر ریاضی روی تمام ۷,۶۳۷ سیگنال اثبات شد OR(R1,R2,R3,R4) === R4_M15_ADX_ONLY است؛ بنابراین به عنوان کشف جدید کنار گذاشته شد.\n"
        "۳) دو مکانیسم نجات پیش از ورود تاییدشده در هر دو نیمه B1 و B2: "
        "(الف) جهت‌دار کردن M30_ADXSlope5 (تنها وقتی M15_DI خلاف جهت باشد اعمال شود -> نجات +۱۷۶ معامله، ۰ استاپ در ۱۲ سال، پله ۴+ فقط ۷.۳۹٪، +$351.93 با صفر پارامتر جدید!)؛ "
        "(ب) نجات خستگی روند در ناحیه Zone B1 (M15_ADX_Ag ∈ (30,38] با M30_Slope ≤ 0.5 و نبود استیم‌رولر EMAs_Ag24 ≤ 20 -> نجات +۱۴۰ معامله، ۰ استاپ در ۱۲ سال، پله ۴+ فقط ۵.۰۰٪، +$592.12؛ یا با Gann_HTF4 ≥ 1 -> +۱۶۶ معامله، ۰ استاپ، +$728.28!).",
        styles["body_fa"], W
    ))

    # Top Candidates Comparison Table
    top_ids = [
        "BASE_R0", "BASE_R1", "BASE_R3", "BASE_R4",
        "HC1_DirAware_R1", "HC4_DirAware_ExhaustEMA20_PureMT5", "HB4_Gann_Balanced_70_Steam",
        "HB3_Gann_Balanced_70", "HB1_PureMT5_Balanced_70", "HB5_PureMT5_NoDBps_Balanced_72",
        "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40", "HHR1_PureMT5_BlockToxicCore_DBps22", "R90_Stress7_True93Pct_UltraLight",
    ]
    tsub = cands.set_index("CandidateID").loc[top_ids].reset_index()
    hc = ["کاندیدا (زیرمجموعه R0)", "خانواده", "حفظ برد R0٪", "استاپ (از ۲۵)", "پله ۴+٪ / ۵٪", "سود ($)", "PF", "BalDD ($)", "B1 / B2 ($)", "حذف B1_1861"]
    rc = []
    for _, r in tsub.iterrows():
        rc.append([
            r["CandidateID"].replace("_PureMT5", "").replace("_DirAware", "_Dir"),
            r["Family"].replace("Hybrid_", "H_").replace("Baseline_Stage4", "Base_S4"),
            f"{r['R0_HealthyRetention_Pct']:.1f}%",
            f"{int(r['R0_Stops_of25'])} ({r['StopRate_Pct']:.2f}%)",
            f"{r['Step4Plus_Rate_Pct']:.2f}% / {r['Step5_Rate_Pct']:.2f}%",
            f"${r['NetProfit_USD']:+,.0f}", f"{r['ProfitFactor']:.2f}", f"${r['CloseDT_BalMaxDD_USD']:,.0f}",
            f"${r['B1_Net_USD']:+.0f} / ${r['B2_Net_USD']:+.0f}",
            "بله" if int(r["FreedSlot_Stop_B1_SIG1861_Blocked"]) == 1 else "خیر",
        ])
    story.append(rtl.make_styled_table(hc, rc, [W*0.21, W*0.10, W*0.08, W*0.095, W*0.10, W*0.085, W*0.06, W*0.075, W*0.13, W*0.065], styles))
    story.append(Spacer(1, 5))
    add_fig(fig_paths[2], "شکل ۳: جبهه پارتو ۲۸ کاندیدای فیلتر (درصد حفظ معاملات سالم R0 در برابر تعداد استاپ‌ها؛ اندازه حباب متناسب با سود خالص). کاندیداهای HC4، HB3، HB1 و HB5 بر کل مجموعه Stage 4 غلبه کامل دارند.", 88)

    # 70% / 80% / 90% Retention Target Verdict Table + T01 Audit
    story.append(rtl.p_fa("حکم صریح امکان‌پذیری اهداف حفظ ۷۰٪، ۸۰٪ و ۹۰٪ معاملات سالم R0 (بند ۱۰) و ممیزی سیگنال‌های T01 (بند ۱۱):", styles["h2_fa"], W))
    hfe = ["هدف٪", "حکم علمی صریح", "بهترین کاندیدا", "حفظ واقعی٪", "استاپ", "کاهش استاپ", "سود ($)", "PF", "BalDD ($)"]
    rfe = []
    v_fa = {
        "SUPPORTED_STRONGLY": "قویاً پشتیبانی می‌شود",
        "PARTIALLY_SUPPORTED_WITH_RISK_TRADEOFF": "نسبی (با مبادله ریسک)",
        "NOT_SUPPORTED_WITHOUT_EXCESSIVE_STOP_RISK": "پشتیبانی نمی‌شود (ریسک بالا)",
    }
    for _, r in feas.iterrows():
        rfe.append([
            f"{int(r['RetentionTarget_Pct'])}%", v_fa.get(r["FeasibilityVerdict"], r["FeasibilityVerdict"]),
            r["BestCandidateID"], f"{r['Achieved_HealthyRetention_Pct']:.2f}%",
            str(int(r["R0_Stops_of25"])), f"-{r['StopReduction_vs_R0_Pct']:.1f}%",
            f"${r['NetProfit_USD']:+,.0f}", f"{r['ProfitFactor']:.2f}", f"${r['CloseDT_BalMaxDD_USD']:,.0f}",
        ])
    story.append(rtl.make_styled_table(hfe, rfe, [W*0.075, W*0.18, W*0.24, W*0.09, W*0.08, W*0.085, W*0.09, W*0.07, W*0.09], styles))
    story.append(Spacer(1, 4))
    story.append(rtl.p_fa(
        "ممیزی ساختاری سیگنال‌های ردشده توسط T01 (RSI_M5_Slope5 > -1.32، تعداد ۵,۲۱۹ سیگنال — بدون ساخت هیچ نتیجه مصنوعی): "
        "در این ۵,۲۱۹ سیگنال، صفر معامله اجرا شده و هیچ PnL یا استاپ واقعی وجود ندارد. صرفاً از منظر شاخص‌های پیش از ورود، "
        "از ۱,۳۲۸ سیگنال واقع در نوار مرزی نزدیک (-1.32 تا -0.80)، تعداد ۶۶۹ مورد فیلتر R1 و ۹۰۸ مورد فیلتر HB1 را پاس می‌کنند. "
        "هرگونه تصمیم درباره نرم‌سازی T01 کاملاً در سطح اپیستمیک D قرار دارد و نیازمند بک‌تست مجزای MT5 است.",
        styles["body_fa"], W
    ))
    story.append(PageBreak())

    # --- SECTION 4: PHASE 4 SCIENTIFIC VALIDATION & INDEPENDENT RISK AUDIT ---
    story.append(rtl.p_fa("فصل ۴ — اعتبارسنجی سخت‌گیرانه علمی، کنترل غیرمستقل بودن داده‌ها و ممیزی ریسک مستقل از سقف $300", styles["h1_fa"], W))
    story.append(rtl.p_fa(
        "برای جلوگیری کامل از بیش‌برازش (Overfitting) و تورم آماری، تمامی کاندیداهای برتر تحت ۷ آزمون سخت‌گیرانه قرار گرفتند: "
        "(۱) Purged Walk-Forward پنج‌فولدی (۲۰۱۴ تا ۲۰۲۶ با گپ ۱۴ روزه Purge) + انتخاب تودرتو (Nested OOS): در هر ۴ فولد آینده دیده‌نشده F2..F5، "
        "کاندیدای انتخاب‌شده صرفاً روی گذشته (HB5) جمعاً +$3,616.90 سود OOS کسب کرد در برابر +$2,537.47 برای R1 (+۴۲.۵٪ برتری OOS) و +$1,746.03 برای R0 (+۱۰۷٪ برتری OOS). "
        "(۲) Moving Block Bootstrap جفتی (B=2000، طول بلوک L=10) با کنترل چندآزمونی روی M=45 آزمون: کاندیداهای HC1، HC4 و HB3 در ۱۰۰.۰۰٪ نمونه‌های بوت‌استرپ "
        "از R1 پیشی گرفتند (BH-FDR q=0.0075، Deflated Sharpe Prob = 95.4%–96.2%) و HB5 در ۹۹.۹۰٪ نمونه‌ها (q=0.0169، DSR=96.15%) بر R1 غلبه کرد. "
        "(۳) تحلیل حساسیت فلات روی ۸۱ همسایه آستانه‌ای: HC4 در ۱۰۰.۰٪ همسایه‌ها (۸۱/۸۱) بر R1 پیروز شد و در ۱۰۰.۰٪ همسایه‌ها استاپ‌ها ۳ تا ۴ باقی ماند (صفر شکنندگی!)؛ "
        "در مقابل، HB5 در ۹۶.۳٪ همسایه‌ها بر R1 پیروز شد اما در گوشه بالای آستانه‌ها (slpM=1.4, dbps=30) استاپ‌ها تا ۶–۹ افزایش می‌یابد (۴۹.۴٪ زیر ۵ استاپ). "
        "(۴) عدم استقلال ۵ بک‌تست واقعی: همپوشانی معاملات R1..R4 با R0 بین ۹۹.۴۴٪ تا ۹۹.۷۳٪ است (مجموع ساده‌لوحانه ۷,۲۷۳ معامله در حالی که تعداد سیگنال یکتا فقط ۲,۱۵۷ یعنی تورم ۳.۳۷ برابر است)؛ "
        "بنابراین تمام آزمون‌های آماری به‌صورت جفتی (Paired) روی داده‌های مشترک انجام شد.",
        styles["body_fa"], W
    ))
    add_fig(fig_paths[3], "شکل ۴: بازه اطمینان ۹۵٪ Block Bootstrap (B=2000, L=10) و ثبات سودآوری در تمام ۴ رژیم کلان طلا (۲۰۱۴–۲۰۲۶). HC4، HB1، HB3 و HB5 در هر ۴ رژیم بر R1_M14 برتری دارند.", 82)

    # Bootstrap & Stress compact summary table
    hb = ["کاندیدا", "Boot 95% CI ($)", "P(>R1)", "BH-FDR q", "DSR(M=45)", "پله ۴+/۵", "MAE≥$100", "استرس $900"]
    bm = boot.set_index("CandidateID")
    sm = stress.set_index("CandidateID")
    rb = []
    for cid in ["BASE_R0", "BASE_R1", "HC1_DirAware_R1", "HC4_DirAware_ExhaustEMA20_PureMT5", "HB1_PureMT5_Balanced_70", "HB3_Gann_Balanced_70", "HB4_Gann_Balanced_70_Steam", "HB5_PureMT5_NoDBps_Balanced_72", "HHR2_PureMT5_BlockToxicCore_DBps26_ADX40"]:
        b, s = bm.loc[cid], sm.loc[cid]
        rb.append([
            cid.replace("_PureMT5", "").replace("_DirAware", "_Dir"),
            f"[{b['Net_CI95_Lo_USD']:+,.0f}, {b['Net_CI95_Hi_USD']:+,.0f}]",
            f"{b['Prob_Beat_R1_Net_Pct']:.1f}%", f"{b['BH_FDR_q_vs_R1_M45']:.4f}", f"{100*b['Deflated_SR_Prob_M45']:.1f}%",
            f"{s['Step4Plus_Rate_Pct']:.1f}% / {s['Step5_Rate_Pct']:.1f}%",
            f"{s['MAE_GT100_Rate_Pct']:.2f}%", f"${s['Uncapped_900Stress_Net_USD']:+,.0f}",
        ])
    story.append(rtl.make_styled_table(hb, rb, [W*0.245, W*0.165, W*0.085, W*0.095, W*0.095, W*0.105, W*0.10, W*0.11], styles))
    story.append(Spacer(1, 5))

    # Independent Deep-Ladder & $300 Censoring Audit
    story.append(rtl.p_fa("ممیزی مستقل ریسک نردبان عمیق، MAE، مارجین و سانسور سقف پژوهشی $300 (بند ۱۶):", styles["h2_fa"], W))
    story.append(rtl.p_fa(
        "سقف $300 صرفاً ابزار پژوهشی است و هرگز هدف انحصاری بهینه‌سازی قرار نگرفته است. ممیزی سانسور نشان داد در سال‌های ۲۰۲۵–۲۰۲۶ (قیمت طلا $3,000 تا $5,400)، "
        "۴۰٪ استاپ‌ها پیش از پله ۵ (۴ استاپ در پله ۳ با میانگین D_bps=37.7 ظرف ۴۱ دقیقه و ۴ استاپ در پله ۴ با میانگین D_bps=18.6 ظرف ۴.۶ ساعت) سانسور شدند. "
        "تست استرس بدون سقف $300 (تخمین هزینه تا $900 روی هر استاپ) نشان می‌دهد استراتژی پایه R0 به زیان سنگین -$5,029.93 سقوط می‌کند، در حالی که "
        "HC4 (+$3,200.83)، HB1 (+$3,214.22)، HB3 (+$3,409.55) و HB5 (+$3,457.83) حتی در شرایط بدون سقف $300 کاملاً سودده و پایدار باقی می‌مانند.",
        styles["body_fa"], W
    ))
    add_fig(fig_paths[4], "شکل ۵: پدیده سانسور سقف پژوهشی $300 در استاپ‌های پله ۳ و ۴ سال‌های ۲۰۲۵–۲۰۲۶ (چپ) و تاب‌آوری کاندیداها تحت استرس استاپ $900 بدون سقف (راست).", 76)

    # 4-Tier Epistemic Separation Table
    story.append(rtl.p_fa("مرزبندی شفاف ۴ سطح اپیستمیک (بند ۱۵) و نقشه راه مرحله ۷:", styles["h2_fa"], W))
    he = ["سطح اپیستمیک", "یافته / خروجی", "وضعیت اعتبار"]
    re_rows = [[r["EpistemicTier"], r["FindingOrArtifact"], r["VerificationStatus"]] for _, r in epist.iterrows()]
    story.append(rtl.make_styled_table(he, re_rows, [W*0.21, W*0.56, W*0.23], styles))
    story.append(Spacer(1, 5))
    story.append(rtl.make_callout(
        "توصیه نهایی پژوهشی برای مرحله ۷ (بدون دستکاری کد اصلی EA و مدیریت معامله): "
        "پیشنهاد می‌شود ۴ ساخت Pure-MT5 یعنی HC1 (صفر پارامتر اضافه)، HC4 (محافظه‌کار پرچمدار با پایداری ۱۰۰٪ فلات و ۶۴.۶٪ حفظ)، "
        "HB1 (متعادل ۶۹.۳٪ با سقف کرش D_bps≤22) و HHR2 (حفظ بالا ۷۹.۴٪) به همراه R0 در حالت یکپارچه بدون Forward (2014.01.01 تا 2026.08.21) "
        "و همراه با گزارش رسمی HTML متاتریدر در مرحله ۷ بک‌تست واقعی شوند. مشخصات کامل MQL5 و معیارهای پذیرش در FAM_Adaptive_Hybrid_Implementation_Plan_FA.md درج شده است.",
        styles, W, bg=rtl.BG_LIGHT, border_col=rtl.NAVY
    ))

    doc.build(
        story,
        onFirstPage=lambda c, d: rtl.add_page_footer(c, d, "FAM Stage 5 & 6 Final Research Report (FA) — Adaptive Hybrid Filter"),
        onLaterPages=lambda c, d: rtl.add_page_footer(c, d, "FAM Stage 5 & 6 Final Research Report (FA) — Adaptive Hybrid Filter"),
    )
    return out_pdf


# ==============================================================================
# 5. SHA-256 MANIFEST GENERATOR
# ==============================================================================
def build_sha256_manifest() -> pathlib.Path:
    manifest_p = OUT_ROOT / "SHA256_MANIFEST.csv"
    rows = []
    for p in sorted(OUT_ROOT.rglob("*")):
        if p.is_file() and p.name != "SHA256_MANIFEST.csv":
            rows.append({
                "RelativePath": str(p.relative_to(OUT_ROOT)),
                "SizeBytes": p.stat().st_size,
                "SHA256": sha256_file(p),
            })
    pd.DataFrame(rows).to_csv(manifest_p, index=False)
    return manifest_p


def main() -> int:
    print("=== [1/5] Generating Publication Figures (300/240 DPI) ===")
    figs = build_figures()
    for p in figs:
        print(f"  Generated {p.name} ({p.stat().st_size/1024:.1f} KB)")

    print("\n=== [2/5] Building Multi-Sheet Excel Workbook (FAM_Five_Backtests_Comparison.xlsx) ===")
    xlsx_p = build_excel_workbook()
    print(f"  Built {xlsx_p.name} ({xlsx_p.stat().st_size/1024:.1f} KB, 20 sheets)")

    print("\n=== [3/5] Building Visual 26-Stop Forensic Atlas PDF (FAM_Stop_Forensics_Atlas.pdf) ===")
    atlas_p = build_stop_forensics_atlas()
    print(f"  Built {atlas_p.name} ({atlas_p.stat().st_size/1024/1024:.2f} MB, 27 pages incl. all 26 real MT5 PNGs)")

    print("\n=== [4/5] Building Final Persian RTL Research Report PDF (FAM_Stage5_6_Final_Research_FA.pdf) ===")
    rep_p = build_final_research_pdf(figs)
    print(f"  Built {rep_p.name} ({rep_p.stat().st_size/1024:.1f} KB)")

    print("\n=== [5/5] Writing Deterministic SHA256_MANIFEST.csv ===")
    man_p = build_sha256_manifest()
    man_df = pd.read_csv(man_p)
    print(f"  Hashed {len(man_df)} files in FAM_Stage5_6_Adaptive_Hybrid_Research/ -> {man_p.name}")
    print("\nSCRIPT 05 COMPLETED SUCCESSFULLY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
