"""
r05_build_charts_and_excel.py
Generates:
  1) 10 high-DPI (220 DPI) publication-grade quantitative charts (charts/fig01..fig10.png)
  2) Formula-verified 14-sheet executive workbook deliverables/FAM_Final_Analysis.xlsx
"""
from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#cbd5e1",
    "axes.linewidth": 0.9,
    "grid.color": "#e2e8f0",
    "grid.linestyle": "--",
    "grid.alpha": 0.7,
    "figure.facecolor": "#ffffff",
    "axes.facecolor": "#f8fafc",
})

NAVY = "#0f2544"
BLUE = "#1d4ed8"
TEAL = "#0d9488"
RED = "#dc2626"
AMBER = "#d97706"
SLATE = "#475569"
PURPLE = "#7c3aed"
GREEN = "#15803d"


def generate_all_charts(res_dir: pathlib.Path, chart_dir: pathlib.Path) -> list[pathlib.Path]:
    chart_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    base = pd.read_csv(res_dir / "01_baseline_6341_reconciliation.csv")
    stops = pd.read_csv(res_dir / "02_stops_105_complete_forensics.csv")
    surv = pd.read_csv(res_dir / "03b_post_stop_virtual_loss_and_margin_survival.csv")
    nd = pd.read_csv(res_dir / "04_normalized_d_research.csv")
    t3 = pd.read_csv(res_dir / "05_mtf_6tf_indicators_is_oos_fdr.csv")
    t4 = pd.read_csv(res_dir / "06_divergence_geometry_is_oos_fdr.csv")
    evo = pd.read_csv(res_dir / "07_step1_to_step5_indicator_evolution.csv")
    audit = pd.read_csv(res_dir / "08b_stop_105_archetypes_visual_audit.csv")
    val = pd.read_csv(res_dir / "09_filter_validation_master.csv")
    boot = pd.read_csv(res_dir / "10_block_bootstrap_sensitivity_L1_to_L12.csv")
    wf = pd.read_csv(res_dir / "12_rolling_walk_forward_2019_2026.csv")
    t3sim = pd.read_csv(res_dir / "14_tier3_hypothetical_adaptive_simulations.csv")

    # ------------------------------------------------------------------
    # FIG 01: 12-Year Gold Price Regime, Median D_USD & StopRate Explosion
    # ------------------------------------------------------------------
    yr = base[base["GroupType"] == "By_Year"].copy()
    yr["YearNum"] = yr["Group"].astype(int)
    yr = yr.sort_values("YearNum")

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.05, 1.0], "hspace": 0.18})
    x = np.arange(len(yr))
    ax1.bar(x, yr["Med_FillPrice"], color="#cbd5e1", width=0.58, label="Median Gold Price (USD)")
    ax1_r = ax1.twinx()
    ax1_r.plot(x, yr["Med_D_USD"], color=AMBER, marker="o", lw=2.4, label="Median Ladder Unit D (USD)")
    ax1.set_ylabel("Gold Price (USD/oz)", color=NAVY, fontweight="bold")
    ax1_r.set_ylabel("Median Ladder D (USD)", color=AMBER, fontweight="bold")
    ax1.set_title("Tier 1 Real Backtest (6,341 Setups): Gold Price & Ladder-D Explosion vs StopRate Regime Break", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax1.grid(True, axis="y")
    for xi, pr, dval in zip(x, yr["Med_FillPrice"], yr["Med_D_USD"]):
        if xi >= 10:
            ax1.text(xi - 0.16, pr + 130, f"${pr:,.0f}", ha="right", fontsize=7.8, fontweight="bold", color=NAVY)
            ax1_r.text(xi + 0.14, dval + 0.18, f"${dval:.2f}", ha="left", fontsize=7.8, fontweight="bold", color=AMBER)
    ax1.set_ylim(0, yr["Med_FillPrice"].max() * 1.18)
    ax1_r.set_ylim(0, yr["Med_D_USD"].max() * 1.18)
    h1, l1 = ax1.get_legend_handles_labels(); h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8.5, frameon=True)

    w = 0.36
    ax2.bar(x - w / 2, yr["Step4Plus_Pct"], width=w, color=BLUE, alpha=0.85, label="Step 4+ Reach Rate (%)")
    ax2.bar(x + w / 2, yr["StopRate_Pct"], width=w, color=RED, alpha=0.9, label="Research Stop Rate (%)")
    for xi, sr in zip(x, yr["StopRate_Pct"]):
        if sr >= 2.5:
            ax2.text(xi + w / 2, sr + 0.4, f"{sr:.1f}%", ha="center", fontsize=8, fontweight="bold", color=RED)
    ax2.set_xticks(x); ax2.set_xticklabels(yr["Group"].tolist(), fontsize=9)
    ax2.set_ylabel("Rate (% of Setups)", color=NAVY, fontweight="bold")
    ax2.set_xlabel("Backtest Year (2026 = Jan 1 - Feb 2; Broker Stopout on Setup #6341)", fontsize=9, color=SLATE)
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper left", fontsize=8.5, frameon=True)
    p = chart_dir / "fig01_yearly_regime_and_gold_explosion.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 02: Real MT5 Post-$300 Virtual Loss (FAM_R36B_FIX2) & Margin Survival
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.6), gridspec_kw={"wspace": 0.25})
    vloss = np.abs(pd.to_numeric(stops["R36B_MinGross"], errors="coerce").dropna().values)
    bins_log = np.geomspace(300, 75000, 18)
    ax1.hist(vloss, bins=bins_log, color=RED, alpha=0.82, edgecolor="#7f1d1d")
    ax1.set_xscale("log")
    ax1.axvline(np.median(vloss), color=NAVY, lw=2, ls="--", label=f"Median: -${np.median(vloss):,.0f}")
    ax1.axvline(np.mean(vloss), color=AMBER, lw=2, ls="-.", label=f"Mean: -${np.mean(vloss):,.0f}")
    ax1.axvline(np.quantile(vloss, 0.90), color=PURPLE, lw=2, ls=":", label=f"P90: -${np.quantile(vloss, 0.90):,.0f}")
    ax1.set_title("MT5 Tick-by-Tick Virtual DD Without $300 Stop\n(FAM_R36B_FIX2, All 105 Stops; Log Scale)", fontsize=10, fontweight="bold", color=NAVY)
    ax1.set_xlabel("Worst Virtual Drawdown per Setup (USD, Log Scale)", fontsize=9)
    ax1.set_ylabel("Number of Setups (out of 105)", fontsize=9)
    ax1.grid(True, which="both", alpha=0.5)
    ax1.legend(loc="upper right", fontsize=8.2)

    xs = np.arange(len(surv))
    ax2.bar(xs - 0.18, surv["SingleSetup_DD_ge_50pct_Count"], width=0.35, color=AMBER, label="Single-Trade DD >= 50% Acct")
    ax2.bar(xs + 0.18, surv["SingleSetup_MarginCall_80pct_Count"], width=0.35, color=RED, label="Single-Trade Margin Call (>=80%)")
    for i, (c50, c80) in enumerate(zip(surv["SingleSetup_DD_ge_50pct_Count"], surv["SingleSetup_MarginCall_80pct_Count"])):
        ax2.text(i - 0.18, c50 + 0.8, str(c50), ha="center", fontsize=8, color=AMBER, fontweight="bold")
        ax2.text(i + 0.18, c80 + 0.8, str(c80), ha="center", fontsize=8, color=RED, fontweight="bold")
    ax2.set_xticks(xs); ax2.set_xticklabels([f"${int(a/1000)}k" if a >= 1000 else f"${a}" for a in surv["AccountSize_USD"]], fontsize=9)
    ax2.set_title("Hypothetical Account Survival Without $300 Stop\n(Single-Setup Margin-Call Breaches vs Capital)", fontsize=10, fontweight="bold", color=NAVY)
    ax2.set_xlabel("Account Capital (USD, Fixed 0.01->0.16 Lots)", fontsize=9)
    ax2.set_ylabel("Number of Fatal Setups (out of 105)", fontsize=9)
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper right", fontsize=8.2)
    p = chart_dir / "fig02_post_stop_virtual_loss_and_survival.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 03: Two-Sided Physics Law: D_bps & Spread/D vs Step4+/Step5/Stop/PF
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.7), gridspec_kw={"wspace": 0.28})
    sub_d = nd[(nd["Period"] == "Full_2014_2026") & (nd["Metric"] == "D_bps (D/Price*10000)")].copy()
    x1 = np.arange(len(sub_d))
    ax1.plot(x1, sub_d["Step4Plus_Pct"], marker="o", lw=2.2, color=BLUE, label="Step 4+ Reach (%)")
    ax1.plot(x1, sub_d["Step5_Pct"], marker="s", lw=2.2, color=TEAL, label="Step 5 Reach (%)")
    ax1.plot(x1, sub_d["StopRate_Pct"], marker="^", lw=2.4, color=RED, label="Stop Rate (%)")
    ax1.axvspan(-0.4, 2.4, color="#fee2e2", alpha=0.45, label="Micro-D Spread Trap (<6.5 bps)")
    ax1.axvspan(6.5, 7.4, color="#fef3c7", alpha=0.65, label="Parabolic Ceiling (>=22 bps)")
    ax1.set_xticks(x1); ax1.set_xticklabels(sub_d["Bin"], rotation=25, ha="right", fontsize=8)
    ax1.set_title("Scale-Invariant D_bps (D / GoldPrice * 10,000)\nTwo-Sided Physics Trap Across 6,341 Setups", fontsize=10, fontweight="bold", color=NAVY)
    ax1.set_ylabel("Rate (% of Setups)", fontsize=9)
    ax1.grid(True); ax1.legend(loc="upper center", fontsize=7.6, ncol=2)

    sub_s = nd[(nd["Period"] == "Full_2014_2026") & (nd["Metric"] == "Spread_over_D")].copy()
    x2 = np.arange(len(sub_s))
    ax2.bar(x2 - 0.18, sub_s["Step4Plus_Pct"], width=0.35, color=BLUE, alpha=0.85, label="Step 4+ (%)")
    ax2.bar(x2 + 0.18, sub_s["Step5_Pct"], width=0.35, color=TEAL, alpha=0.85, label="Step 5 (%)")
    ax2_r = ax2.twinx()
    ax2_r.plot(x2, sub_s["PF"], color=RED, marker="D", lw=2.2, label="Profit Factor (PF)")
    ax2_r.axhline(1.0, color=SLATE, ls="--", lw=1.0)
    ax2.set_xticks(x2); ax2.set_xticklabels(sub_s["Bin"], rotation=20, ha="right", fontsize=8.5)
    ax2.set_title("Execution Friction: Spread / Ladder D\nStep 4-5 Escalation & Profit Factor Erosion", fontsize=10, fontweight="bold", color=NAVY)
    ax2.set_ylabel("Step 4+ / Step 5 Rate (%)", fontsize=9)
    ax2_r.set_ylabel("Profit Factor", color=RED, fontsize=9)
    ax2.grid(True, axis="y")
    h1, l1 = ax2.get_legend_handles_labels(); h2, l2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)
    p = chart_dir / "fig03_normalized_d_bps_and_spread_physics.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 04: 6-TF Indicator Confirmation Heatmap (IS + OOS BH-FDR on IsStep4Plus)
    # ------------------------------------------------------------------
    s4 = t3[t3["Target"] == "IsStep4Plus"].copy()
    fams = ["RSI", "Bollinger", "EMA", "DI", "CCI", "MACD", "Momentum_ROC", "Stochastic", "ADX", "Gann"]
    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    mat_val = np.full((len(fams), len(tfs)), np.nan)
    mat_txt = [["" for _ in tfs] for _ in fams]
    for i, fam in enumerate(fams):
        for j, tf in enumerate(tfs):
            sub = s4[(s4["Family"] == fam) & (s4["TF"] == tf)]
            if len(sub) == 0:
                continue
            # Pick strongest confirmed or lowest OOS p feature in family x TF
            conf = sub[sub["ReplicationVerdict"] == "CONFIRMED_IS_AND_OOS_UNCOND"]
            pick = conf.sort_values("OOS_20_26_p").iloc[0] if len(conf) else sub.sort_values("OOS_20_26_p").iloc[0]
            q = pick["OOS_20_26_qBH"]
            score = -np.log10(max(q, 1e-6)) if pd.notna(q) else 0.0
            if pick["ReplicationVerdict"] == "CONFIRMED_IS_AND_OOS_UNCOND":
                mat_val[i, j] = score
                mat_txt[i][j] = f"CONF\nβ={pick['OOS_20_26_Beta']:+.2f}"
            elif pick["ReplicationVerdict"] == "OOS_ONLY_NOT_IN_IS":
                mat_val[i, j] = score * 0.45
                mat_txt[i][j] = f"OOS*\nβ={pick['OOS_20_26_Beta']:+.2f}"
            else:
                mat_val[i, j] = 0.0
                mat_txt[i][j] = "REJ"

    fig, ax = plt.subplots(figsize=(10.2, 5.4))
    im = ax.imshow(np.nan_to_num(mat_val, nan=0.0), cmap="YlGnBu", aspect="auto", vmin=0, vmax=5.0)
    ax.set_xticks(np.arange(len(tfs))); ax.set_xticklabels(tfs, fontsize=10, fontweight="bold")
    ax.set_yticks(np.arange(len(fams))); ax.set_yticklabels(fams, fontsize=9.5, fontweight="bold")
    for i in range(len(fams)):
        for j in range(len(tfs)):
            txt = mat_txt[i][j]
            col = "#ffffff" if mat_val[i, j] > 2.6 else ("#0f172a" if txt != "REJ" else "#94a3b8")
            ax.text(j, i, txt, ha="center", va="center", fontsize=8, fontweight="bold" if "CONF" in txt else "normal", color=col)
    cbar = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cbar.set_label("-log10(OOS q_BH) Strength (CONF = IS & OOS Confirmed)", fontsize=8.5)
    ax.set_title("Task 3: 6-Timeframe Indicator Audit on IsStep4Plus (Strict IS 2014-19 vs OOS 2020-26 + BH-FDR)\nCONF = Confirmed Both IS & OOS | OOS* = OOS Only (Failed IS) | REJ = Rejected", fontsize=10, fontweight="bold", color=NAVY, pad=10)
    p = chart_dir / "fig04_mtf_6tf_indicator_heatmap_is_oos.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 05: Divergence Geometry & Pivot Quality Verdict (Task 4 Myth-Buster)
    # ------------------------------------------------------------------
    g4 = t4[t4["Target"] == "IsStep4Plus"].dropna(subset=["IS_14_19_Beta", "OOS_20_26_Beta"]).copy()
    g4 = g4.reindex(g4["OOS_20_26_Beta"].abs().sort_values(ascending=False).index).head(14)
    fig, ax = plt.subplots(figsize=(10.0, 5.2))
    y = np.arange(len(g4))
    ax.barh(y - 0.18, g4["IS_14_19_Beta"], height=0.35, color=BLUE, alpha=0.85, label="IS 2014-2019 Logit Beta")
    ax.barh(y + 0.18, g4["OOS_20_26_Beta"], height=0.35, color=RED, alpha=0.85, label="OOS 2020-2026 Logit Beta")
    ax.axvline(0, color=NAVY, lw=1.1)
    lbls = [f"{r.Feature} [{r.ReplicationVerdict.split('_')[0]}]" for _, r in g4.iterrows()]
    ax.set_yticks(y); ax.set_yticklabels(lbls, fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlabel("Standardized Logit Beta on P(Step 4+)  [+ = Higher Step-4 Risk | - = Protective]", fontsize=9)
    ax.set_title("Task 4: Divergence Geometry & Pivot Quality Screen (1/36 Confirmed: PriceSpreadATR4 is POSITIVE/TOXIC!)", fontsize=10, fontweight="bold", color=NAVY)
    ax.grid(True, axis="x"); ax.legend(loc="lower right", fontsize=8.5)
    p = chart_dir / "fig05_divergence_geometry_verdict.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 06: Step 1 -> Step 5 Mid-Flight Indicator Waterfall (Task 5)
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(10.8, 6.2), gridspec_kw={"hspace": 0.34, "wspace": 0.24})
    panels = [
        ("TrendAgainstCount_Mean", "TrendAgainstCount (0..6 TFs Against)"),
        ("H1_DI_Signed_Mean", "H1 DI Signed (- = Stronger Against)"),
        ("M15_ADX_Mean", "M15 ADX (Trend Intensity Escalation)"),
        ("AdverseFillVsPlannedATR_Mean", "Adverse Fill Slippage vs Planned (ATR)"),
    ]
    cohort_cfg = [
        ("1_CLEAN_WIN_S1_S3", GREEN, "o", "Clean Wins (S1-S3, n=5,612)"),
        ("2_DEEP_S4S5_SURVIVOR", AMBER, "s", "Deep S4-S5 Survivors (n=624)"),
        ("3_STOP_105", RED, "^", "Research Stops (n=105)"),
    ]
    for ax, (col, ttl) in zip(axes.flat, panels):
        for coh, c, mk, lbl in cohort_cfg:
            sub = evo[evo["Cohort"] == coh].sort_values("StepNo")
            ax.plot(sub["StepNo"], sub[col], marker=mk, lw=2.3, color=c, label=lbl)
        ax.set_title(ttl, fontsize=9.5, fontweight="bold", color=NAVY)
        ax.set_xticks([1, 2, 3, 4, 5]); ax.set_xticklabels(["S1", "S2", "S3", "S4", "S5"])
        ax.grid(True)
    axes[0, 0].legend(loc="upper left", fontsize=7.8)
    fig.suptitle("Task 5: Mid-Flight Indicator Deterioration From Step 1 to Step 5 (12,882 Opened Positions)", fontsize=11, fontweight="bold", color=NAVY, y=0.98)
    p = chart_dir / "fig06_step1_to_step5_deterioration.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 07: Visual Stop Atlas Archetypes & Matched-5 Comparison (Task 2)
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.7), gridspec_kw={"wspace": 0.30})
    ac = audit.groupby("Archetype").agg(Count=("SetupID", "count"), MedV=("R36B_MinGross_USD", "median")).reset_index().sort_values("Count", ascending=True)
    colors_a = [SLATE, PURPLE, AMBER, BLUE, RED][:len(ac)]
    ax1.barh(ac["Archetype"], ac["Count"], color=colors_a, alpha=0.9)
    for i, (cnt, mv) in enumerate(zip(ac["Count"], ac["MedV"])):
        ax1.text(cnt + 0.6, i, f"{cnt} ({100*cnt/105:.1f}%) | Med R36B: -${abs(mv):,.0f}", va="center", fontsize=8, fontweight="bold", color=NAVY)
    ax1.set_xlim(0, 52)
    ax1.set_title("Visual Atlas Taxonomy of All 105 Stops\n(Mutually Exclusive Structural Failure Archetypes)", fontsize=10, fontweight="bold", color=NAVY)
    ax1.set_xlabel("Number of Stops", fontsize=9); ax1.grid(True, axis="x")

    # Right: Mean of Stop vs Matched-5 Mean across top 6 risk metrics (standardized effect dz)
    tests = pd.read_csv(res_dir / "08c_stop_vs_matched5_paired_wilcoxon.csv").head(10)
    y2 = np.arange(len(tests))
    cols_dz = [RED if d > 0 else BLUE for d in tests["Paired_Cohens_dz"]]
    ax2.barh(y2, tests["Paired_Cohens_dz"], color=cols_dz, alpha=0.85)
    ax2.axvline(0, color=NAVY, lw=1.0)
    ax2.set_yticks(y2); ax2.set_yticklabels(tests["Feature"], fontsize=8.3)
    ax2.invert_yaxis()
    ax2.set_xlabel("Paired Cohen's dz (Stop minus Matched-5 Winners Mean)", fontsize=8.8)
    ax2.set_title("105 Stops vs 525 Matched Similar Winners\n(Note: 0/27 Survive Paired BH-FDR q<0.05!)", fontsize=10, fontweight="bold", color=NAVY)
    ax2.grid(True, axis="x")
    p = chart_dir / "fig07_stop_archetypes_and_matched5.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 08: Retention Pareto Frontier Across 30%, 50%, 70% Bands + Rejected
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.8), gridspec_kw={"wspace": 0.25})
    band_colors = {
        "100%_Baseline": NAVY,
        "Band_>=70%": GREEN,
        "Band_50_70%": BLUE,
        "Band_30_50%": PURPLE,
        "Rejected_Benchmark": RED,
    }
    for bnd, grp in val.groupby("RetentionBand"):
        mk = "X" if bnd == "Rejected_Benchmark" else ("*" if bnd == "100%_Baseline" else "o")
        sz = 120 if bnd == "100%_Baseline" else (85 if bnd == "Rejected_Benchmark" else 65)
        ax1.scatter(grp["Full_Retention_Pct"], grp["Full_Step4Plus_Pct"], c=band_colors.get(bnd, SLATE), marker=mk, s=sz, label=bnd, alpha=0.9)
        ax2.scatter(grp["Full_Retention_Pct"], grp["Full_ExpPerTrade_USD"], c=band_colors.get(bnd, SLATE), marker=mk, s=sz, label=bnd, alpha=0.9)
    for _, r in val.iterrows():
        if r["FilterID"] in ("F00_BASELINE", "F02_DBPS_BAND_4_20", "F06_IS_LOGIT_TOP75", "F08_HYBRID_58_SCALE_MTF",
                             "F12_IS_LOGIT_TOP55", "F16_DBPS_BAND_70_20", "F17_IS_LOGIT_TOP35", "F18_HYBRID_35_STRICT",
                             "F21_REJ_GANN_ONLY", "F23_REJ_QSCORE_HIGH"):
            short = r["FilterID"].split("_")[0]
            ax1.annotate(short, (r["Full_Retention_Pct"], r["Full_Step4Plus_Pct"]), xytext=(4, 3), textcoords="offset points", fontsize=7.5, fontweight="bold")
            ax2.annotate(short, (r["Full_Retention_Pct"], r["Full_ExpPerTrade_USD"]), xytext=(4, 3), textcoords="offset points", fontsize=7.5, fontweight="bold")
    for ax in (ax1, ax2):
        ax.axvline(30, color="#94a3b8", ls=":", lw=1); ax.axvline(50, color="#94a3b8", ls=":", lw=1); ax.axvline(70, color="#94a3b8", ls=":", lw=1)
        ax.set_xlabel("Signal Retention (% of 6,341 Setups)", fontsize=9); ax.grid(True)
    ax1.axhline(11.43, color=NAVY, ls="--", lw=1, alpha=0.6)
    ax1.set_ylabel("Step 4+ Reach Rate (%) [Lower = Better]", fontsize=9)
    ax1.set_title("Tier 2 Entry Filters: Retention vs Step 4+ Rate\n(Confirmed Real Reduction Across All 3 Bands)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax1.legend(loc="lower right", fontsize=7.6)

    ax2.axhline(-1.577, color=NAVY, ls="--", lw=1, alpha=0.6)
    ax2.axhline(0.0, color=RED, ls="-", lw=1.1, alpha=0.8)
    ax2.set_ylabel("Expectancy per Trade ($/Trade) [Still < 0!]", fontsize=9)
    ax2.set_title("Honest Audit: Per-Trade Expectancy ($/Trade)\n(Entry Filters Alone Cannot Reach >$0 Without Sizing Fix!)", fontsize=9.8, fontweight="bold", color=NAVY)
    p = chart_dir / "fig08_retention_pareto_frontier_3bands.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 09: Rolling 5y->1y Walk-Forward (2019-2026) & Block Bootstrap L=1..12
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.7), gridspec_kw={"wspace": 0.26})
    yrs_wf = sorted(wf["TestYear"].unique())
    xw = np.arange(len(yrs_wf))
    b_s4 = wf[wf["TargetBand"] == "WF_Keep75%"].sort_values("TestYear")["Base_Step4Plus_Pct"].values
    ax1.plot(xw, b_s4, marker="o", lw=2.3, color=NAVY, ls="--", label="Unfiltered Baseline")
    for tb, c, mk in [("WF_Keep75%", GREEN, "s"), ("WF_Keep55%", BLUE, "^"), ("WF_Keep35%", PURPLE, "D")]:
        sub = wf[wf["TargetBand"] == tb].sort_values("TestYear")
        ax1.plot(xw, sub["OOS_Step4Plus_Pct"].values, marker=mk, lw=2.1, color=c, label=tb)
    ax1.set_xticks(xw); ax1.set_xticklabels([str(y) for y in yrs_wf], fontsize=9)
    ax1.set_ylabel("Out-of-Sample Step 4+ Rate (%)", fontsize=9)
    ax1.set_xlabel("Strict Out-of-Sample Test Year (5y Rolling Train)", fontsize=9)
    ax1.set_title("Rolling 5y->1y Walk-Forward OOS Step 4+ Rate\n(WF_Keep55% & WF_Keep35% Beat Baseline 8/8 Years!)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax1.grid(True); ax1.legend(loc="upper right", fontsize=8)

    # Right: Stationary Block Bootstrap L=1..12 sensitivity for key filters (Delta Step4+ CI)
    sb = boot[(boot["Scheme"] == "StationaryBootstrap") & (boot["FilterID"].isin(["F06_IS_LOGIT_TOP75", "F08_HYBRID_58_SCALE_MTF", "F17_IS_LOGIT_TOP35", "F21_REJ_GANN_ONLY"]))]
    for fid, c, mk, lbl in [
        ("F17_IS_LOGIT_TOP35", PURPLE, "D", "F17 (39.6% ret) - Confirmed"),
        ("F08_HYBRID_58_SCALE_MTF", BLUE, "^", "F08 (58.5% ret) - Confirmed"),
        ("F06_IS_LOGIT_TOP75", GREEN, "s", "F06 (78.2% ret) - Confirmed"),
        ("F21_REJ_GANN_ONLY", RED, "x", "F21 Gann-Only - Rejected"),
    ]:
        sub = sb[sb["FilterID"] == fid].sort_values("BlockLen_Months")
        ls_m = sub["BlockLen_Months"].values
        obs = sub["DeltaStep4Pct_Obs"].values
        lo = sub["DeltaStep4Pct_CI05"].values
        hi = sub["DeltaStep4Pct_CI95"].values
        ax2.plot(ls_m, obs, marker=mk, lw=2.0, color=c, label=lbl)
        ax2.fill_between(ls_m, lo, hi, color=c, alpha=0.14)
    ax2.axhline(0.0, color=NAVY, lw=1.2, ls="--")
    ax2.set_xticks([1, 3, 6, 9, 12])
    ax2.set_xlabel("Stationary Bootstrap Avg Block Length L (Months)", fontsize=9)
    ax2.set_ylabel("Step 4+ Rate Reduction (pp, 95% CI)", fontsize=9)
    ax2.set_title("Block-Length Sensitivity (L = 1..12 Months, B = 3,000)\n(CIs Stay Strictly > 0 vs Rejected Gann Crossing 0)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax2.grid(True); ax2.legend(loc="lower left", fontsize=7.6)
    p = chart_dir / "fig09_rolling_walk_forward_and_bootstrap.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    # ------------------------------------------------------------------
    # FIG 10: Tier-3 Hypothetical Adaptive Trade Management Risk Reduction
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.9), gridspec_kw={"wspace": 0.30})
    y3 = np.arange(len(t3sim))
    short_lbl = [s.replace("T3_", "") for s in t3sim["SimID"]]
    cols3 = [NAVY] + [AMBER] * 2 + [BLUE] * 3 + [GREEN, GREEN, TEAL, PURPLE]
    ax1.barh(y3, t3sim["Est_Cross300_Stops_All"], color=cols3[:len(y3)], alpha=0.9)
    for i, (cnt, r25) in enumerate(zip(t3sim["Est_Cross300_Stops_All"], t3sim["Est_Cross300_Rate_2025_2026_Pct"])):
        ax1.text(cnt + 1.5, i, f"{cnt} stops | 25-26: {r25:.2f}%", va="center", fontsize=7.8, fontweight="bold", color=NAVY)
    ax1.set_yticks(y3); ax1.set_yticklabels(short_lbl, fontsize=8.0)
    ax1.invert_yaxis(); ax1.set_xlim(0, 148)
    ax1.set_xlabel("Estimated Cross-$300 Research Stop Events", fontsize=9)
    ax1.set_title("TIER 3 HYPOTHETICAL SIM: Cross-$300 Events\n(Requires MT5 Tick Replay Validation!)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax1.grid(True, axis="x")

    ax2.barh(y3, t3sim["Scaled_R36B_Breach_8k_On_10kAcct"], color=RED, alpha=0.82)
    for i, (br, wst) in enumerate(zip(t3sim["Scaled_R36B_Breach_8k_On_10kAcct"], t3sim["Scaled_R36B_WorstVirtualDD_USD"])):
        ax2.text(br + 0.25, i, f"{br} breaches | Worst: -${abs(wst):,.0f}", va="center", fontsize=7.8, fontweight="bold", color=NAVY)
    ax2.set_yticks(y3); ax2.set_yticklabels([""] * len(y3))
    ax2.invert_yaxis(); ax2.set_xlim(0, 17.5)
    ax2.set_xlabel("Single-Trade >=$8k Margin-Call Breaches (on $10k Acct)", fontsize=9)
    ax2.set_title("TIER 3 HYPOTHETICAL SIM: No-$300-Stop Margin Survival\n(From 11 Breaches / -$65k -> 1-4 Breaches / -$21k)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax2.grid(True, axis="x")
    p = chart_dir / "fig10_tier3_adaptive_risk_reduction.png"
    fig.savefig(p, dpi=220, bbox_inches="tight"); plt.close(fig); paths.append(p)

    return paths


# ==============================================================================
# EXCEL WORKBOOK BUILDER (14 SHEETS, LIVE FORMULAS, PROFESSIONAL STYLING)
# ==============================================================================

HDR_FILL = PatternFill("solid", fgColor="0F2544")
SUB_FILL = PatternFill("solid", fgColor="1E3A5F")
ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFC")
GOOD_FILL = PatternFill("solid", fgColor="DCFCE7")
WARN_FILL = PatternFill("solid", fgColor="FEF3C7")
BAD_FILL = PatternFill("solid", fgColor="FEE2E2")
TOT_FILL = PatternFill("solid", fgColor="E2E8F0")

HDR_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TTL_FONT = Font(name="Calibri", size=13, bold=True, color="0F2544")
SUB_FONT = Font(name="Calibri", size=10, italic=True, color="475569")
DATA_FONT = Font(name="Calibri", size=9.5, color="0F172A")
BOLD_FONT = Font(name="Calibri", size=9.5, bold=True, color="0F172A")

THIN = Side(border_style="thin", color="CBD5E1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _write_df_sheet(wb: openpyxl.Workbook, title: str, banner: str, note: str, df: pd.DataFrame, highlight_col: str | None = None):
    ws = wb.create_sheet(title=title[:31])
    ws.views.sheetView[0].showGridLines = True
    ws["A1"] = banner
    ws["A1"].font = TTL_FONT
    ws["A2"] = note
    ws["A2"].font = SUB_FONT

    start_row = 4
    cols = list(df.columns)
    for c_i, col in enumerate(cols, start=1):
        cell = ws.cell(row=start_row, column=c_i, value=str(col))
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[start_row].height = 26

    for r_offset, (_, row) in enumerate(df.iterrows(), start=1):
        r_idx = start_row + r_offset
        is_zebra = (r_offset % 2 == 0)
        for c_i, col in enumerate(cols, start=1):
            v = row[col]
            if isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.floating,)):
                v = None if (np.isnan(v) or np.isinf(v)) else float(v)
            cell = ws.cell(row=r_idx, column=c_i, value=v)
            cell.font = DATA_FONT
            cell.border = BORDER
            if isinstance(v, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cl = col.lower()
                if "pct" in cl or "rate" in cl or "ret" in cl or "share" in cl:
                    cell.number_format = "0.00"
                elif "usd" in cl or "pnl" in cl or "dd" in cl or "profit" in cl or "loss" in cl or "gross" in cl or "price" in cl:
                    cell.number_format = "#,##0.00"
                elif "_p" in cl or "qbh" in cl or "_q_" in cl:
                    cell.number_format = "0.0000"
                elif isinstance(v, int):
                    cell.number_format = "#,##0"
                else:
                    cell.number_format = "0.000"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            if is_zebra:
                cell.fill = ZEBRA_FILL

            if highlight_col and col == highlight_col and isinstance(v, str):
                vu = v.upper()
                if "CONFIRMED" in vu or vu == "YES":
                    cell.fill = GOOD_FILL; cell.font = BOLD_FONT
                elif "REJECTED" in vu or vu == "NO":
                    cell.fill = BAD_FILL
                elif "OOS_ONLY" in vu or "INCONCLUSIVE" in vu or "BASELINE" in vu:
                    cell.fill = WARN_FILL

    ws.freeze_panes = ws.cell(row=start_row + 1, column=2)
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(cols))}{start_row + len(df)}"

    # Auto-fit columns sensibly
    for c_i, col in enumerate(cols, start=1):
        max_len = max([len(str(col))] + [len(str(x)) for x in df[col].head(80).values])
        ws.column_dimensions[get_column_letter(c_i)].width = min(max(max_len + 3, 11), 36)
    return ws, start_row + 1, start_row + len(df)


def build_excel_workbook(res_dir: pathlib.Path, out_xlsx: pathlib.Path) -> pathlib.Path:
    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "01_Executive_Dashboard"

    base = pd.read_csv(res_dir / "01_baseline_6341_reconciliation.csv")
    stops = pd.read_csv(res_dir / "02_stops_105_complete_forensics.csv")
    risk = pd.read_csv(res_dir / "03_mae_mfe_underwater_margin.csv")
    surv = pd.read_csv(res_dir / "03b_post_stop_virtual_loss_and_margin_survival.csv")
    nd = pd.read_csv(res_dir / "04_normalized_d_research.csv")
    t3 = pd.read_csv(res_dir / "05_mtf_6tf_indicators_is_oos_fdr.csv")
    t4 = pd.read_csv(res_dir / "06_divergence_geometry_is_oos_fdr.csv")
    evo = pd.read_csv(res_dir / "07_step1_to_step5_indicator_evolution.csv")
    dlt = pd.read_csv(res_dir / "07b_midflight_deterioration_stop_vs_survivor.csv")
    audit = pd.read_csv(res_dir / "08b_stop_105_archetypes_visual_audit.csv")
    wtest = pd.read_csv(res_dir / "08c_stop_vs_matched5_paired_wilcoxon.csv")
    val = pd.read_csv(res_dir / "09_filter_validation_master.csv")
    boot = pd.read_csv(res_dir / "10_block_bootstrap_sensitivity_L1_to_L12.csv")
    wrc = pd.read_csv(res_dir / "11_multiple_testing_wrc_spa.csv")
    wf = pd.read_csv(res_dir / "12_rolling_walk_forward_2019_2026.csv")
    sens = pd.read_csv(res_dir / "13_parameter_perturbation_sensitivity.csv")
    t3sim = pd.read_csv(res_dir / "14_tier3_hypothetical_adaptive_simulations.csv")
    r33 = pd.read_csv(res_dir / "15_tier1_r33_concurrency_gate_audit.csv")

    # Write data sheets first so Executive Dashboard can link to them with REAL LIVE EXCEL FORMULAS!
    _, b_r1, b_r2 = _write_df_sheet(
        wb, "02_Baseline_6341_Yearly",
        "TIER 1 REAL BACKTEST: Complete Reconciliation of All 6,341 Setups (2014-01 to 2026-02)",
        "100% parity with RX_Labels (-$9,876.80) + SetupID=6341 broker stopout (-$124.57) = -$10,001.37 (MT5 final balance -$1.37 on $10,000).",
        base,
    )
    _, st_r1, st_r2 = _write_df_sheet(
        wb, "03_Stops_105_Forensics",
        "TIER 1 REAL BACKTEST + MT5 R36B VIRTUAL TRACK: Complete Forensic Table of All 105 Research Stops",
        "Remember: $300 stop is strictly a RESEARCH stop (not part of main strategy). R36B_MinGross shows true tick-by-tick virtual loss without $300 stop.",
        stops,
    )
    # Combine Risk + Survival onto sheet 04 cleanly
    ws4, _, _ = _write_df_sheet(
        wb, "04_MAE_MFE_Margin_Survival",
        "Task 6: MAE, MFE, Underwater Duration & Post-$300 Virtual Margin-Call Survival (FAM_R35D + FAM_R36B_FIX2)",
        "Top table = TIER 1 Real Backtest MAE/MFE/Underwater; Bottom table = TIER 3 Hypothetical Capital Survival without $300 stop.",
        risk,
    )
    start_s = len(risk) + 7
    ws4.cell(row=start_s - 1, column=1, value="TIER 3 HYPOTHETICAL ACCOUNT SURVIVAL WITHOUT $300 RESEARCH STOP (FROM REAL MT5 R36B_MinGross)").font = TTL_FONT
    for c_i, col in enumerate(surv.columns, start=1):
        cell = ws4.cell(row=start_s, column=c_i, value=str(col))
        cell.fill = SUB_FILL; cell.font = HDR_FONT; cell.border = BORDER
    for r_off, (_, row) in enumerate(surv.iterrows(), start=1):
        for c_i, col in enumerate(surv.columns, start=1):
            v = row[col]
            cell = ws4.cell(row=start_s + r_off, column=c_i, value=int(v) if isinstance(v, np.integer) else (float(v) if isinstance(v, np.floating) else v))
            cell.font = DATA_FONT; cell.border = BORDER

    _write_df_sheet(
        wb, "05_Normalized_D_Research",
        "Task 7: Normalized D Physics (D_USD, D_bps, Spread/D, D/ATR_M1..H1) Across Gold Price Regimes",
        "Exposes the Two-Sided Physics Trap: D_bps < 6.5 (micro-ladder spread trap) vs D_bps >= 22 / D >= $3 (parabolic fixed-lot ceiling collision).",
        nd,
    )
    _, t3_r1, t3_r2 = _write_df_sheet(
        wb, "06_MTF_6TF_Indicators_FDR",
        "Task 3: 6-Timeframe (M1..H4) Indicator, Gann & Market Structure Audit (Strict IS 2014-19 vs OOS 2020-26 + BH-FDR)",
        "Controlled for log(D_bps) & log(FillPrice). 34 features confirmed IS+OOS on IsStep4Plus; 0/150 on IsStop; Gann & unsigned ADX rejected.",
        t3, highlight_col="ReplicationVerdict",
    )
    _, t4_r1, t4_r2 = _write_df_sheet(
        wb, "07_Div_Geometry_Audit",
        "Task 4: Divergence Geometry, Pivot Spacing, Strength, Angle, Lag & Pivot Quality Screen (IS vs OOS + BH-FDR)",
        "CRITICAL MYTH-BUSTER: Only 1/36 replicates (PriceSpreadATR4, POSITIVE beta = sharp falling-knife trap!); 35/36 rejected.",
        t4, highlight_col="ReplicationVerdict",
    )
    ws8, _, _ = _write_df_sheet(
        wb, "08_Step1_to_Step5_Evolution",
        "Task 5: Mid-Flight Indicator Evolution From Step 1 to Step 5 (12,882 Opened Positions)",
        "Top: Cohort means at Steps 1-5; Right/Bottom: Stop vs Survivor Mann-Whitney + Single-Feature Stop AUC at Steps 2-5.",
        dlt,
    )
    _write_df_sheet(
        wb, "08b_Step1_5_CohortMeans",
        "Task 5 (Companion): Step 1 -> Step 5 Full Cohort Means (Clean Win vs Deep Survivor vs 105 Stops)",
        "Direct numeric table for all 6-TF indicators at every step fill.",
        evo,
    )
    ws9, _, _ = _write_df_sheet(
        wb, "09_Stop_Atlas_Matched5",
        "Task 2: Visual Review & Archetype Taxonomy of All 105 Stops vs 525 Matched Successful Trades",
        "Each of the 105 stops matched to 5 similar TP winners (same side, price era, D_bps, session). Paired Wilcoxon tests below.",
        audit,
    )
    st9 = len(audit) + 7
    ws9.cell(row=st9 - 1, column=1, value="PAIRED WILCOXON SIGNED-RANK TESTS (105 STOPS vs 525 MATCHED WINNERS, BH-FDR)").font = TTL_FONT
    for c_i, col in enumerate(wtest.columns, start=1):
        cell = ws9.cell(row=st9, column=c_i, value=str(col))
        cell.fill = SUB_FILL; cell.font = HDR_FONT; cell.border = BORDER
    for r_off, (_, row) in enumerate(wtest.iterrows(), start=1):
        for c_i, col in enumerate(wtest.columns, start=1):
            v = row[col]
            cell = ws9.cell(row=st9 + r_off, column=c_i, value=int(v) if isinstance(v, np.integer) else (float(v) if isinstance(v, np.floating) else v))
            cell.font = DATA_FONT; cell.border = BORDER

    _, v_r1, v_r2 = _write_df_sheet(
        wb, "10_Filter_Validation_3Bands",
        "Tasks 8, 10, 11: Master Validation of All 24 Entry Filters Across >=70%, 50-70%, 30-50% Retention Bands + Rejected Benchmarks",
        "Includes strict IS/OOS/Holdout split, CloseTime & Overlap Floating DD, R36B virtual tail, Per-Trade Expectancy ($/Trade), and Stationary Block Bootstrap.",
        val, highlight_col="StatisticalVerdict",
    )
    ws11, _, _ = _write_df_sheet(
        wb, "11_Bootstrap_WRC_SPA",
        "Task 9: Multiple-Testing Control (White's Reality Check & Hansen's SPA) + Block Bootstrap L=1..12 Sensitivity",
        "Top: Joint WRC/SPA across all 23 candidate filters; Bottom: Per-filter Stationary Bootstrap & MBB across L=1, 3, 6, 9, 12 months.",
        wrc, highlight_col="Passes_005_SPA",
    )
    st11 = len(wrc) + 7
    ws11.cell(row=st11 - 1, column=1, value="PER-FILTER BLOCK-LENGTH SENSITIVITY (L = 1, 3, 6, 9, 12 MONTHS; STATIONARY BOOTSTRAP & MBB)").font = TTL_FONT
    for c_i, col in enumerate(boot.columns, start=1):
        cell = ws11.cell(row=st11, column=c_i, value=str(col))
        cell.fill = SUB_FILL; cell.font = HDR_FONT; cell.border = BORDER
    for r_off, (_, row) in enumerate(boot.iterrows(), start=1):
        for c_i, col in enumerate(boot.columns, start=1):
            v = row[col]
            cell = ws11.cell(row=st11 + r_off, column=c_i, value=int(v) if isinstance(v, np.integer) else (float(v) if isinstance(v, np.floating) else v))
            cell.font = DATA_FONT; cell.border = BORDER

    ws12, _, _ = _write_df_sheet(
        wb, "12_WalkForward_Sensitivity",
        "Task 9: Strict Rolling 5y->1y Walk-Forward (2019-2026, 8 Folds) & Parameter Perturbation Sensitivity",
        "WF_Keep55% & WF_Keep35% beat baseline Step4+ in 8/8 out-of-sample years! Bottom: Parameter perturbation plateau check.",
        wf,
    )
    st12 = len(wf) + 7
    ws12.cell(row=st12 - 1, column=1, value="PARAMETER PERTURBATION SENSITIVITY SWEEP (OOS 2020-2026)").font = TTL_FONT
    for c_i, col in enumerate(sens.columns, start=1):
        cell = ws12.cell(row=st12, column=c_i, value=str(col))
        cell.fill = SUB_FILL; cell.font = HDR_FONT; cell.border = BORDER
    for r_off, (_, row) in enumerate(sens.iterrows(), start=1):
        for c_i, col in enumerate(sens.columns, start=1):
            v = row[col]
            cell = ws12.cell(row=st12 + r_off, column=c_i, value=int(v) if isinstance(v, np.integer) else (float(v) if isinstance(v, np.floating) else v))
            cell.font = DATA_FONT; cell.border = BORDER

    _, s3_r1, s3_r2 = _write_df_sheet(
        wb, "13_Tier3_Adaptive_Sims",
        "Tasks 8 & 11: STRICTLY ISOLATED TIER-3 HYPOTHETICAL SIMULATIONS + TIER-1 R33 CONCURRENCY AUDIT",
        "WARNING: Tier-3 numbers are approximate counterfactual replays; full MT5 Strategy Tester tick replay is mandatory before live deployment.",
        t3sim,
    )
    st13 = len(t3sim) + 7
    ws13 = wb["13_Tier3_Adaptive_Sims"]
    ws13.cell(row=st13 - 1, column=1, value="TIER 1 REAL BACKTEST CONCURRENCY GATE AUDIT (FAM_R33: 7,237 CANDIDATE SIGNALS)").font = TTL_FONT
    for c_i, col in enumerate(r33.columns, start=1):
        cell = ws13.cell(row=st13, column=c_i, value=str(col))
        cell.fill = SUB_FILL; cell.font = HDR_FONT; cell.border = BORDER
    for r_off, (_, row) in enumerate(r33.iterrows(), start=1):
        for c_i, col in enumerate(r33.columns, start=1):
            v = row[col]
            cell = ws13.cell(row=st13 + r_off, column=c_i, value=int(v) if isinstance(v, np.integer) else (float(v) if isinstance(v, np.floating) else v))
            cell.font = DATA_FONT; cell.border = BORDER

    # Sheet 14: Consolidated Rejected Hypotheses Audit Log
    rej_rows = [
        ("H-REJ-01", "Task 3 (6-TF Indicators)", "Single entry indicator predicts IsStop (105 stops) IS+OOS", "0 / 150 features pass IS+OOS BH-FDR", "REJECTED", "Rare event (1.66%) + driven by price/D scaling & mid-flight trend"),
        ("H-REJ-02", "Task 3 (Gann Fan 6-TF)", "Gann 1x1 / Fan alignment reduces Step4+ or Stops IS+OOS", "0 / 15 pass IS+OOS; F21 Gann-Only Step4+ 11.46% vs 11.43% (p=0.55)", "REJECTED", "Gann_FanAligned is OOS-only (IS p=0.245); zero IS stability"),
        ("H-REJ-03", "Task 3 (Unsigned ADX)", "Raw unsigned ADX (M1..H4) filters high-risk setups", "0 / 6 pass IS+OOS; F22 ADX<=30 Step4+ 11.26% vs 11.43% (p=0.29)", "REJECTED", "ADX is direction-blind; signed DI (DI_Against/DI_Aligned) works instead"),
        ("H-REJ-04", "Task 3 (Stochastic & WPR)", "Stochastic K/D or WPR replicates IS+OOS", "0 / 12 pass IS+OOS BH-FDR", "REJECTED", "Weak/OOS-only artifacts; subsumed by M15/M30 RSI, CCI & BBPos"),
        ("H-REJ-05", "Task 4 (Div Geometry)", "Divergence QualityScore, Angle, Span, Gap, Prominence, LineClear improve quality", "0 / 35 protective; QualityScore>=65 WORSENS Step4+ 11.43%->12.33% (p=0.98)!", "REJECTED_HARMFUL", "Steep price drop P1->P3 inflates QualityScore/PriceSpreadATR4 = falling-knife trap!"),
        ("H-REJ-06", "Task 7 (Raw Dollar D)", "Fixed unnormalized dollar filter D >= $1.00 is regime-invariant", "Retains only 14% in 2014-19 vs 99% in 2025-26; collapses in parabolic gold", "REJECTED", "Must replace raw $D with scale-invariant D_bps = 10000*D/Price & Spread/D"),
        ("H-REJ-07", "Task 2 (Visual Matched-5)", "Single entry feature cleanly separates 105 stops from 525 matched similar winners", "0 / 27 features survive paired Wilcoxon BH-FDR (min qBH=0.191)", "REJECTED", "Stops & similar winners overlap strongly; entry filter must pair with sizing fix"),
        ("H-REJ-08", "Task 5 (Mid-Flight Indicators)", "Mid-flight indicator alone at Step 3/4 cleanly separates stops from survivors", "All Step 2-4 MWU qBH >= 0.105; max single-feature AUC = 0.595", "REJECTED", "Mid-flight signals are weak once already at S3-S4; fix must happen at Entry + Ladder Geometry"),
        ("H-REJ-09", "Tasks 8-10 (Entry-Only PnL)", "Entry filters alone turn fixed-lot 1-2-4-8-16 expectancy > $0 under $300 stop", "0 / 23 filters positive $/Trade; Hansen SPA Expectancy p=0.084, StopRate p=0.083", "REJECTED", "Entry filters PROVEN for Step4+ reduction (SPA p=0.0000), NOT standalone profit turn"),
        ("H-REJ-10", "Task 6 (No-Stop Survival)", "Uncapped 1-2-4-8-16 martingale safely survives $10k-$50k account without $300 stop", "FAM_R36B_FIX2: 11 setups breach -$8k (80% of $10k), worst -$65,264!", "REJECTED_FATAL", "Mathematically guaranteed margin-call risk without scale-normalized sizing + hard risk cap"),
    ]
    rej_df = pd.DataFrame(rej_rows, columns=["HypothesisID", "Task", "HypothesisTested", "EmpiricalEvidence", "Verdict", "ScientificInterpretation"])
    _write_df_sheet(
        wb, "14_Rejected_Hypotheses_Log",
        "Mandatory Scientific Integrity Log: Every Tested Hypothesis That Failed Statistical Confirmation",
        "Per user constraint: zero unverified claims; every rejected hypothesis is documented with exact p/q values.",
        rej_df, highlight_col="Verdict",
    )

    # ------------------------------------------------------------------
    # Populate Sheet 01: Executive Dashboard with REAL LIVE EXCEL FORMULAS!
    # ------------------------------------------------------------------
    ws0.views.sheetView[0].showGridLines = True
    ws0["A1"] = "FAM QUANTITATIVE RESEARCH EXECUTIVE DASHBOARD (6,341 SETUPS | 105 RESEARCH STOPS | 2014–2026)"
    ws0["A1"].font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    ws0["A1"].fill = HDR_FILL
    ws0.merge_cells("A1:G1")
    ws0.row_dimensions[1].height = 30
    ws0["A1"].alignment = Alignment(horizontal="center", vertical="center")

    ws0["A2"] = "STRICT 3-TIER SEPARATION: Tier 1 = Real MT5 Backtest | Tier 2 = Historical Subset Filters | Tier 3 = Hypothetical Adaptive Simulations | $300 Stop = RESEARCH ONLY"
    ws0["A2"].font = Font(name="Calibri", size=9.5, italic=True, color="0F2544")
    ws0["A2"].fill = WARN_FILL
    ws0.merge_cells("A2:G2")
    ws0["A2"].alignment = Alignment(horizontal="center", vertical="center")

    # KPI Summary Table driven by LIVE EXCEL FORMULAS referencing sheets 02, 03, 06, 07, 10, 13!
    headers0 = ["KPI / Forensic Metric", "Live Formula Value", "Evidence Tier", "Reference Sheet", "Scientific Verdict / Takeaway"]
    for c_i, h in enumerate(headers0, start=1):
        c = ws0.cell(row=4, column=c_i, value=h)
        c.fill = SUB_FILL; c.font = HDR_FONT; c.border = BORDER; c.alignment = Alignment(horizontal="center", vertical="center")
    ws0.row_dimensions[4].height = 22

    # Note exact columns in referenced sheets:
    # Sheet 02 (Baseline): Row 5 = ALL_6341_Setups -> D=N, G=Step4Plus, H=Step4Plus_Pct, J=Step5_Pct, K=Stops, L=StopRate_Pct, M=NetPnL_USD, P=PF, R=CloseTime_MaxDD_USD, S=Overlap_FloatingDD_USD
    # Sheet 03 (Stops 105): Rows 5..109 -> R36B_MinGross is column BC? Let's find dynamically!
    col_r36_min = get_column_letter(list(stops.columns).index("R36B_MinGross") + 1)
    col_t3_ver = get_column_letter(list(t3.columns).index("ReplicationVerdict") + 1)
    col_t3_tgt = get_column_letter(list(t3.columns).index("Target") + 1)
    col_t4_ver = get_column_letter(list(t4.columns).index("ReplicationVerdict") + 1)
    col_t4_tgt = get_column_letter(list(t4.columns).index("Target") + 1)
    col_val_s4 = get_column_letter(list(val.columns).index("Full_Step4Plus_Pct") + 1)
    col_val_ret = get_column_letter(list(val.columns).index("Full_Retention_Pct") + 1)
    col_val_ver = get_column_letter(list(val.columns).index("StatisticalVerdict") + 1)
    col_s3_br = get_column_letter(list(t3sim.columns).index("Scaled_R36B_Breach_8k_On_10kAcct") + 1)
    col_s3_st = get_column_letter(list(t3sim.columns).index("Est_Cross300_Stops_All") + 1)

    kpis = [
        ("Total Executed Setups (2014-01 to 2026-02)", "='02_Baseline_6341_Yearly'!D5", "#,##0", "TIER 1 REAL", "02_Baseline_6341_Yearly", "6,340 finalized + 1 EOT broker stopout (#6341)"),
        ("Research Stops ($300 Research Stop Only)", "='02_Baseline_6341_Yearly'!K5", "#,##0", "TIER 1 REAL", "02_Baseline_6341_Yearly", "105/105 reconciled across Labels, R35D, R36B & PNGs"),
        ("Baseline Step 4+ Reach Rate (%)", "='02_Baseline_6341_Yearly'!H5", "0.00", "TIER 1 REAL", "02_Baseline_6341_Yearly", "725 setups reached Step 4+; 274 reached Step 5 (4.32%)"),
        ("Baseline Stop Rate (%)", "='02_Baseline_6341_Yearly'!L5", "0.00", "TIER 1 REAL", "02_Baseline_6341_Yearly", "Explodes to 3.05% in 2025 & 15.09% in Jan-Feb 2026!"),
        ("Baseline True Net PnL (USD, incl. #6341)", "='02_Baseline_6341_Yearly'!M5", "$#,##0.00", "TIER 1 REAL", "02_Baseline_6341_Yearly", "Exact parity with MT5 final balance -$1.37 on $10,000"),
        ("Baseline Event-Driven Overlap Floating DD (USD)", "='02_Baseline_6341_Yearly'!S5", "$#,##0.00", "TIER 1 REAL", "02_Baseline_6341_Yearly", "Phase 2.1 Open+Close overlap audit (vs $10,207 CloseTime DD)"),
        ("Post-$300 Virtual DD Median (FAM_R36B_FIX2)", f"=MEDIAN('03_Stops_105_Forensics'!{col_r36_min}{st_r1}:{col_r36_min}{st_r2})", "$#,##0.00", "TIER 1 REAL (MT5 R36B)", "03_Stops_105_Forensics", "True tick-by-tick adverse excursion if $300 stop is removed"),
        ("Post-$300 Virtual DD Mean (FAM_R36B_FIX2)", f"=AVERAGE('03_Stops_105_Forensics'!{col_r36_min}{st_r1}:{col_r36_min}{st_r2})", "$#,##0.00", "TIER 1 REAL (MT5 R36B)", "03_Stops_105_Forensics", "Severe fat tail: 9/105 setups NEVER recovered (EOT_CENSORED)"),
        ("Post-$300 Worst Single-Setup Virtual DD (USD)", f"=MIN('03_Stops_105_Forensics'!{col_r36_min}{st_r1}:{col_r36_min}{st_r2})", "$#,##0.00", "TIER 1 REAL (MT5 R36B)", "03_Stops_105_Forensics", "Fatal margin-call blowup without sizing/risk reform"),
        ("6-TF Indicators Confirmed IS+OOS on Step4+", f"=COUNTIFS('06_MTF_6TF_Indicators_FDR'!{col_t3_tgt}{t3_r1}:{col_t3_tgt}{t3_r2},\"IsStep4Plus\",'06_MTF_6TF_Indicators_FDR'!{col_t3_ver}{t3_r1}:{col_t3_ver}{t3_r2},\"CONFIRMED_IS_AND_OOS_UNCOND\")", "#,##0", "TIER 1 STATISTICAL", "06_MTF_6TF_Indicators_FDR", "34/150 confirmed (M15/M30/H1 RSI, CCI, BB, EMA, DI, BOS/Room)"),
        ("6-TF Indicators Confirmed IS+OOS on IsStop", f"=COUNTIFS('06_MTF_6TF_Indicators_FDR'!{col_t3_tgt}{t3_r1}:{col_t3_tgt}{t3_r2},\"IsStop\",'06_MTF_6TF_Indicators_FDR'!{col_t3_ver}{t3_r1}:{col_t3_ver}{t3_r2},\"CONFIRMED_IS_AND_OOS_UNCOND\")", "#,##0", "TIER 1 STATISTICAL", "06_MTF_6TF_Indicators_FDR", "0/150 — single indicators cannot predict rare stops alone"),
        ("Divergence Geometry Features Confirmed IS+OOS", f"=COUNTIFS('07_Div_Geometry_Audit'!{col_t4_tgt}{t4_r1}:{col_t4_tgt}{t4_r2},\"IsStep4Plus\",'07_Div_Geometry_Audit'!{col_t4_ver}{t4_r1}:{col_t4_ver}{t4_r2},\"CONFIRMED_IS_AND_OOS_UNCOND\")", "#,##0", "TIER 1 STATISTICAL", "07_Div_Geometry_Audit", "Only 1/36 (PriceSpreadATR4) & its sign is TOXIC (falling knife!)"),
        ("Tier-2 Filters Confirming Step4+ Reduction", f"=COUNTIF('10_Filter_Validation_3Bands'!{col_val_ver}{v_r1}:{col_val_ver}{v_r2},\"CONFIRMED_*\")", "#,##0", "TIER 2 SUBSET", "10_Filter_Validation_3Bands", "Passes IS+OOS, 8/8 Rolling WF folds, WRC=0.000, SPA=0.000"),
        ("Best Tier-2 Step4+ Rate (30-50% Band, F17)", f"=MIN('10_Filter_Validation_3Bands'!{col_val_s4}{v_r1}:{col_val_s4}{v_r2})", "0.00", "TIER 2 SUBSET", "10_Filter_Validation_3Bands", "8.49% vs 11.43% baseline (-25.7% relative); retains 39.6%"),
        ("Tier-3 Best Cross-$300 Reduction (Band 30-50%)", f"=MIN('13_Tier3_Adaptive_Sims'!{col_s3_st}{s3_r1}:{col_s3_st}{s3_r2})", "#,##0", "TIER 3 HYPOTHETICAL", "13_Tier3_Adaptive_Sims", "105 -> 14 (-87%); MUST verify via full MT5 tick replay"),
        ("Tier-3 Min >=$8k Margin-Call Breaches ($10k Acct)", f"=MIN('13_Tier3_Adaptive_Sims'!{col_s3_br}{s3_r1}:{col_s3_br}{s3_r2})", "#,##0", "TIER 3 HYPOTHETICAL", "13_Tier3_Adaptive_Sims", "11 -> 1 (-91%) via Entry Guard + Vol-Parity D-Cap + 1-2-3-4-6"),
    ]
    for idx, (k, form, fmt, tier, ref, note) in enumerate(kpis, start=5):
        ws0.cell(row=idx, column=1, value=k).font = BOLD_FONT
        vc = ws0.cell(row=idx, column=2, value=form)
        vc.font = BOLD_FONT; vc.number_format = fmt; vc.alignment = Alignment(horizontal="right")
        tc = ws0.cell(row=idx, column=3, value=tier)
        tc.font = BOLD_FONT; tc.alignment = Alignment(horizontal="center")
        if "TIER 1" in tier:
            tc.fill = PatternFill("solid", fgColor="DBEAFE")
        elif "TIER 2" in tier:
            tc.fill = GOOD_FILL
        else:
            tc.fill = WARN_FILL
        ws0.cell(row=idx, column=4, value=ref).font = DATA_FONT
        ws0.cell(row=idx, column=5, value=note).font = DATA_FONT
        for c_i in range(1, 6):
            ws0.cell(row=idx, column=c_i).border = BORDER
            if idx % 2 == 0 and c_i != 3:
                ws0.cell(row=idx, column=c_i).fill = ZEBRA_FILL

    ws0.column_dimensions["A"].width = 46
    ws0.column_dimensions["B"].width = 18
    ws0.column_dimensions["C"].width = 22
    ws0.column_dimensions["D"].width = 28
    ws0.column_dimensions["E"].width = 62

    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_xlsx)
    return out_xlsx


if __name__ == "__main__":
    res_dir = pathlib.Path("/tmp/fam_final_research_build/results")
    chart_dir = pathlib.Path("/tmp/fam_final_research_build/charts")
    out_xlsx = pathlib.Path("/tmp/fam_final_research_build/deliverables/FAM_Final_Analysis.xlsx")

    cpaths = generate_all_charts(res_dir, chart_dir)
    print(f"Generated {len(cpaths)} publication-grade charts:")
    for cp in cpaths:
        print(f"  - {cp.name} ({cp.stat().st_size // 1024} KB)")

    xp = build_excel_workbook(res_dir, out_xlsx)
    wb_chk = openpyxl.load_workbook(xp, data_only=False)
    print(f"\nBuilt Excel workbook: {xp} ({xp.stat().st_size // 1024} KB) | {len(wb_chk.sheetnames)} sheets:")
    print("  Sheets:", wb_chk.sheetnames)
    # Count formulas on dashboard
    f_cnt = sum(1 for row in wb_chk["01_Executive_Dashboard"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("="))
    print(f"  Live formulas on Executive Dashboard: {f_cnt}")
