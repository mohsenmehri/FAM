#!/usr/bin/env python3
"""
FAM Phase 4.2 — Step 06: Discrepancy Audit vs Prior Working Report, 6 Publication Charts,
                         15-Sheet Styled Excel Workbook, Persian Markdown Reports & Persian PDF Report
Generates:
  - results/06_discrepancy_audit_vs_prior_42.csv
  - charts/fig01_divcand_112m_regular_vs_hidden.png
  - charts/fig02_pivot_quality_stop_vs_tp.png
  - charts/fig03_nine_families_mtf_heatmap.png
  - charts/fig04_matched_105_vs_525_contrast.png
  - charts/fig05_gann_step_and_equity_stopout.png
  - charts/fig06_oos_stability_train_vs_test.png
  - FAM_Phase_4_2_Complete_Forensics.xlsx (15 styled sheets)
  - FAM_Phase_4_2_Full_Forensic_Report_FA.md
  - FAM_Phase_4_2_Discrepancy_Report_FA.md
  - FAM_Phase_4_2_Full_Forensic_Report_FA.pdf (Persian RTL shaped + embedded charts)
  - results/06_deliverables_output_manifest.csv (SHA-256 & CRC-32 of every generated deliverable)
"""
from __future__ import annotations
import hashlib
import os
import pathlib
import zlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
BASE_DIR = REPO_ROOT / "reports" / "phase_4_2_signal_quality"
RES_DIR = BASE_DIR / "results"
CHART_DIR = BASE_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
PRIOR_DIR = pathlib.Path(os.environ.get(
    "FAM_P42_PRIOR_DIR",
    "/tmp/fam_p42_isolated/prior_42_repo/reports/phase_4_2_signal_quality",
))

# Register DejaVu Sans (full Persian/Arabic Unicode glyph coverage)
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
pdfmetrics.registerFont(TTFont("DV", FONT_REG))
pdfmetrics.registerFont(TTFont("DVB", FONT_BOLD))


def fa(text: str) -> str:
    """Reshape Persian/Arabic text and apply BiDi visual ordering for ReportLab."""
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def file_hashes(path: pathlib.Path) -> tuple[int, str, str]:
    h = hashlib.sha256()
    crc = 0
    sz = 0
    with path.open("rb") as fh:
        while True:
            b = fh.read(4 * 1024 * 1024)
            if not b:
                break
            sz += len(b)
            h.update(b)
            crc = zlib.crc32(b, crc)
    return sz, f"{crc & 0xFFFFFFFF:08x}", h.hexdigest()


def build_discrepancy_audit(pairs_new: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    prior_overlap = {"prior_rows": 0, "exact_pair_overlap": 0, "prior_max_yr_delta": None, "prior_median_yr_delta": None}
    prior_525_path = PRIOR_DIR / "StopAtlas_525_SimilarTrades.csv"
    if prior_525_path.exists():
        p525 = pd.read_csv(prior_525_path)
        prior_overlap["prior_rows"] = len(p525)
        prior_overlap["prior_max_yr_delta"] = int(p525["MatchedYearDelta"].max())
        prior_overlap["prior_median_yr_delta"] = float(p525["MatchedYearDelta"].median())
        old_set = set(zip(p525["StopSetupID"].astype(int), p525["MatchedSetupID"].astype(int)))
        new_set = set(zip(pairs_new["Stop_SetupID"].astype(int), pairs_new["Win_SetupID"].astype(int)))
        prior_overlap["exact_pair_overlap"] = len(old_set & new_set)

    disc_rows = [
        ("D01", "Archive Extraction (3 ZIPs)", "CRITICAL_GAP",
         "None of the 3 source ZIPs extracted; DivergenceCandidates ZIP, PNG ZIP, and Data ZIP left unopened.",
         "All 3 ZIPs extracted & verified with full CRC-32/SHA-256 manifest; exact byte-for-byte parity proven between extracted DivergenceCandidates.csv (553,991,326 B, 1,118,248 rows) and all 12 split CSV parts.",
         "01_checksum_and_inventory_manifest.csv; 01_divcand_12parts_parity.csv"),
        ("D02", "MT5 Log 20261223.log Location", "FACTUAL_ERROR_IN_PRIOR",
         "Claimed '20261223.log not found in commit tree' and referenced older 20261215.log instead.",
         "20261223.log (794,244,026 B, 3,430,903 lines, UTF-16LE) exists inside FAM_Backtest_Data_CSVs_Log_Settings_Reports.zip (Files/20261223.log) and was 100% streamed & reconciled.",
         "02_mt5_log_reconciliation.csv"),
        ("D03", "Unexplained -$124.57 PnL Gap", "RESOLVED_TO_CENT",
         "RX_Labels sum (-$9,876.80) vs Phase 4.1 M0 (-$10,001.37) left -$124.57 explicitly unresolved.",
         "100.00% resolved to $0.00 error: SetupID=6341 (EOT_OPEN, $0 in RX_Labels) was liquidated by MT5 broker stop-out on 2026.02.02 09:31:00: Deal #25762->#25765 (0.01 SELL 4641.575->4703.045 = -$61.47) + Deal #25763->#25764 (0.02 SELL 4671.495->4703.045 = -$63.10) = -$124.57 -> Final balance -$1.37 USD.",
         "02_mt5_log_reconciliation.csv (L3430659..L3430851)"),
        ("D04", "Margin Call / Broker Stop-Out Status", "FACTUAL_REVERSAL",
         "Stated low R35D margin levels were only 'risk warnings, not proof of Margin Call'.",
         "20261223.log L3430840/L3430844/L3430898 proves real MT5 broker stop-out DID trigger at -4.90% margin level ('stop out occurred on 95% of testing interval'), wiping initial $10,000 deposit to -$1.37 USD.",
         "02_mt5_log_reconciliation.csv"),
        ("D05", "105 Stop PNG Screenshots & 0 Win PNGs", "CRITICAL_GAP",
         "Screenshots ZIP never extracted; 0 stops matched to PNGs; 0 visual comparison images built.",
         "All 105 Stop PNGs (47 LONG, 58 SHORT, 1600x3690 RGB) extracted and matched 105/105 (100%) on SetupID, SignalTime, Direction, Folder, Scale=MINOR. Proved 0 Win PNGs exist due to inp_win_screenshot_enable=false (L190). Built all 105 comparison plates + 106-page PDF Visual Atlas.",
         "02_stops_105_png_exact_map.csv; FAM_Phase_4_2_Visual_Atlas_105_Stops.pdf"),
        ("D06", "1,118,248 DivergenceCandidates & Exact Pivot Keys", "CRITICAL_GAP",
         "DivergenceCandidates.csv (1.12M rows, 55 cols) never processed; no P1/P2/P3 join audit or LineClearPass analysis.",
         "Streamed all 1,118,248 rows; proved 7,237/7,237 R33 and 6,341/6,341 RX match (Side,ConfirmationTime,P3Time); proved code mechanism (ReferenceResearchFindBest L16840 vs ReferenceFindPattern L17015) separating Tier-A Exact 3-Pivot (3,879 setups, 54 stops, 100% LineClearPass=1) vs Tier-B Exact P3+Confirm Alt P1'/P2' (2,462 setups, 51 stops, 2.072% vs 1.478% stop rate).",
         "03_divcand_universe_summary.csv; 03_executed_setups_pivot_join_audit.csv"),
        ("D07", "Regular vs Hidden Divergence Analysis", "CRITICAL_GAP",
         "Regular vs Hidden differences never analyzed.",
         "Proved 6,341/6,341 (100%) of executed FAM trades are REGULAR (0 HIDDEN traded; SetupID=2248 is flat-top REGULAR). Quantified 571,705 REGULAR vs 546,543 HIDDEN candidates (LineClearPass 3.73% vs 6.60%, QualityScore 61.66 vs 59.63) & showed HIDDEN co-occurrence had 0/110 stops.",
         "03_regular_vs_hidden_comparison.csv; 03_multiscale_and_hidden_cooccurrence.csv"),
        ("D08", "525 Similar Successful Trades Matching", "METHODOLOGICAL_UPGRADE",
         f"Prior StopAtlas_525_SimilarTrades.csv used generic RX feature distance across +/-3 years (max DeltaYear={prior_overlap['prior_max_yr_delta']}y, median={prior_overlap['prior_median_yr_delta']}y) without real P1/P2/P3 pivot keys or confirm delay.",
         f"New 525-pair atlas enforces exact Direction + REGULAR MINOR + ConfirmDelay(60s) + TP(PnL>0) + 100% within +/-365d (median 145.1d) + real P1/P2/P3 geometry distance, explicitly labeling Tier-A/Tier-B and NOT_IDENTICAL_PIVOT. Exact pair overlap with prior 525 = {prior_overlap['exact_pair_overlap']}/525.",
         "05_matched_525_stop_win_pairs.csv; 05_matched_pair_contrasts_105_vs_525.csv"),
        ("D09", "FAM_R34B 157 CoreReadOK=false (669 total rows)", "RESOLVED_100PCT",
         "Reported 157 FILL_OBS CoreReadOK=false rows as an open anomaly requiring investigation.",
         "100% resolved to early-history EMA200 warm-up (2014-01-03 11:54 to 2014-02-13 23:57 UTC): EMA200_NaN = 669/669 (100% across H4:478, H1:119, M30:64, M15:8). Zero CoreReadOK=false rows over the remaining 12 years (310,275 clean rows).",
         "02_r34b_core_read_audit.csv"),
        ("D10", "RX_Features QCValid=0 & QCNoFutureLeak=0", "RESOLVED_100PCT",
         "Flagged QCValid=0 and QCNoFutureLeak=0 on all 6,341 rows as an unresolved warning.",
         "100% resolved empirically & in EA source: ALL 38,046 (6,341x6) TF snapshots satisfy BarTime+TF_sec <= FeatureAsOfTime & Shift==1 & Forming==0 (ZERO future leak!). False-negative caused by CaptureEntrySnapshot (L22712) passing bar.time (=SignalTime=t0-60s) so Fill_QC (L26573) check t0 > sn.entry_time always fails.",
         "02_rx_causality_qc_audit.csv"),
        ("D11", "Missing Indicator Families (CCI, MACD, Stoch, BB Squeeze)", "CRITICAL_GAP",
         "Prior report omitted CCI, MACD, and Stochastic entirely and missed H1 Bollinger Band Width.",
         "Full 233-feature MTF + paired 105-vs-525 audit proved 4 of the top 7 paired stop discriminators come from these exact families: H1_BB_Width_ATR (q=0.0080, H1 squeeze trap!), M5_Dir_CCISlope5 (q=0.0178), H4_Dir_Stoch_K (q=0.0372), M30_Dir_MACD_Signal_ATR (p=0.0075).",
         "04_all_9_families_mtf_feature_stats.csv; 05_matched_pair_contrasts_105_vs_525.csv"),
        ("D12", "Directional Sign Alignment & M5 Bounce Trap", "NEW_DISCOVERY",
         "Unsigned BUY+SELL averaging masked symmetric directional oscillator signals.",
         "Direction-signed analysis (sgn=+1 BUY/-1 SELL) uncovered M5_Dir_RSISlope5 as the #1 most temporally stable signal-quality discriminator (Train 2014-2019 AUC=0.6043, OOS 2020-2026 AUC=0.6083, paired Wilcoxon p=0.000098, FDR q=0.0049, 67.6% of stops above 5 matched winners).",
         "04_oos_stability_2014_2019_vs_2020_2026.csv; 05_matched_pair_contrasts_105_vs_525.csv"),
        ("D13", "Indicator Audit Discrepancy (EMA20 vs EMA30, ATR14 vs ATR4)", "NEW_AUDIT_FINDING",
         "Not documented in prior report.",
         "20261223.log L306 proves RX_Features exports EMA20 while Stop PNG draws EMA30; ladder D uses ATR(14)*2.50 while MTF diagnostic panels draw ATR(4). Critical when visually comparing PNGs against CSV columns.",
         "02_mt5_log_reconciliation.csv"),
        ("D14", "Overall Go/No-Go & Tier-1 vs Tier-2 Verdict Alignment", "CONFIRMED_ALIGNMENT",
         "Prior report marked all 14 Tier-2 screened filters NO_GO / RESEARCH_ONLY.",
         "CONFIRMED & STRENGTHENED: Even across all 233 MTF features, max univariate AUC=0.616 (M1_ATR) and 0 features in CCI/MACD/Stoch/EMA/BB/DI/ADX pass global univariate FDR q<0.05 alone. Aligns 100% with Phase 4.1 NO-GO verdict for single-indicator live filters; next-stage research must test multi-factor regime models (H1 BB Squeeze + M5 RSI/CCI Slope + H1/H4 Macro Trend + Volatility-aware risk research) strictly in Tier-1 MT5 tester without altering locked lot/step/TP rules.",
         "04_family_summary_ranking.csv; prior phase_4_2_filter_screen.csv"),
    ]
    disc_df = pd.DataFrame(disc_rows, columns=[
        "DiscID", "Topic", "Severity", "PriorWorkingReport_fed2f231e6",
        "IndependentFullAudit_ea0d114d59", "EvidenceFiles"
    ])
    disc_df.to_csv(RES_DIR / "06_discrepancy_audit_vs_prior_42.csv", index=False)
    return disc_df, prior_overlap


def generate_6_charts(
    univ_df: pd.DataFrame,
    rvh_df: pd.DataFrame,
    pq_df: pd.DataFrame,
    st_df: pd.DataFrame,
    contrasts_df: pd.DataFrame,
    gann_df: pd.DataFrame,
    step_df: pd.DataFrame,
    closed: pd.DataFrame,
) -> list[pathlib.Path]:
    plt.rcParams.update({
        "figure.facecolor": "#ffffff",
        "axes.facecolor": "#f8fafc",
        "axes.edgecolor": "#cbd5e1",
        "axes.labelcolor": "#0f172a",
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "text.color": "#0f172a",
        "grid.color": "#e2e8f0",
        "font.family": "DejaVu Sans",
    })
    paths = []

    # Fig 1: 1.12M DivergenceCandidates Universe — Regular vs Hidden across 4 scales
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=150)
    scales = ["SUPER_MINOR", "MINOR", "MID_MAJOR", "MAJOR"]
    piv_cnt = univ_df.groupby(["PivotScale", "PatternType"])["Count"].sum().unstack(fill_value=0).reindex(scales)
    x = np.arange(len(scales))
    w = 0.36
    axes[0].bar(x - w/2, piv_cnt["REGULAR"] / 1000.0, width=w, color="#2563eb", label="REGULAR (571,705)")
    axes[0].bar(x + w/2, piv_cnt["HIDDEN"] / 1000.0, width=w, color="#f97316", label="HIDDEN (546,543)")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(scales, fontsize=9)
    axes[0].set_ylabel("Candidates (Thousands)")
    axes[0].set_title("A. 1,118,248 Divergence Candidates by Scale & PatternType", fontweight="bold", fontsize=10.5)
    axes[0].legend(fontsize=8.5)
    axes[0].grid(True, axis="y", ls="--", alpha=0.6)
    for i, sc in enumerate(scales):
        axes[0].text(i - w/2, piv_cnt.loc[sc, "REGULAR"]/1000 + 5, f"{piv_cnt.loc[sc,'REGULAR']/1000:.0f}k", ha="center", fontsize=7.5, color="#1d4ed8")
        axes[0].text(i + w/2, piv_cnt.loc[sc, "HIDDEN"]/1000 + 5, f"{piv_cnt.loc[sc,'HIDDEN']/1000:.0f}k", ha="center", fontsize=7.5, color="#c2410c")

    sub_rvh = rvh_df[rvh_df["Feature"].isin([
        "QualityScore", "MinPromATR14", "RSISpread", "RSILag3", "LineClearPass", "RSILag1", "Span", "Gap12", "PriceSpreadATR14"
    ])].sort_values("Cohens_d_RegVsHid")
    cols_r = ["#2563eb" if v > 0 else "#f97316" for v in sub_rvh["Cohens_d_RegVsHid"]]
    axes[1].barh(sub_rvh["Feature"], sub_rvh["Cohens_d_RegVsHid"], color=cols_r, height=0.62)
    axes[1].axvline(0, color="#475569", lw=1.0)
    axes[1].set_xlim(-0.24, 0.24)
    axes[1].set_xlabel("Cohen's d  (Positive = Higher in REGULAR | Negative = Higher in HIDDEN)")
    axes[1].set_title("B. Structural Effect Size: REGULAR vs HIDDEN (All 1.12M Rows)", fontweight="bold", fontsize=10.5)
    axes[1].grid(True, axis="x", ls="--", alpha=0.6)
    for yi, (_, rr) in enumerate(sub_rvh.iterrows()):
        v = rr["Cohens_d_RegVsHid"]
        axes[1].text(v + (0.008 if v >= 0 else -0.008), yi, f"{v:+.3f}", va="center", ha="left" if v >= 0 else "right", fontsize=8)
    fig.tight_layout()
    p1 = CHART_DIR / "fig01_divcand_112m_regular_vs_hidden.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    paths.append(p1)

    # Fig 2: Pivot Quality Stop vs TP + Join Tier & Multi-Scale Stop Rate
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=150)
    top_pq = pq_df.head(12).iloc[::-1]
    c_pq = ["#dc2626" if d > 0 else "#16a34a" for d in top_pq["Cohens_d"]]
    axes[0].barh(top_pq["Feature"], top_pq["Cohens_d"], color=c_pq, height=0.65)
    axes[0].axvline(0, color="#475569", lw=1.0)
    axes[0].set_xlim(-0.68, 1.12)
    axes[0].set_xlabel("Cohen's d  (STOP minus TP)")
    axes[0].set_title("A. Top 12 P1/P2/P3 Pivot Quality Features (STOP vs TP)", fontweight="bold", fontsize=10.5)
    axes[0].grid(True, axis="x", ls="--", alpha=0.6)
    for yi, (_, rr) in enumerate(top_pq.iterrows()):
        d = rr["Cohens_d"]
        axes[0].text(d + (0.02 if d >= 0 else -0.02), yi, f"d={d:+.2f} (AUC={rr['ROC_AUC_Stop']:.2f})", va="center", ha="left" if d >= 0 else "right", fontsize=7.4)

    ms_df = pd.read_csv(RES_DIR / "03_multiscale_and_hidden_cooccurrence.csv")
    buckets = [
        ("No\nMID_MAJ\n(n=502)", float(ms_df[(ms_df.Dimension=="Has_MID_MAJOR_Reg") & (ms_df.Bucket=="0")]["StopRate_Pct"].iloc[0]), "#dc2626"),
        ("Tier B\nAlt P1/P2\n(n=2,461)", float(ms_df[(ms_df.Dimension=="PivotJoinTier") & (ms_df.Bucket=="TIER_B_EXACT_P3_CONFIRM_MINOR_ALT_P1P2")]["StopRate_Pct"].iloc[0]), "#ea580c"),
        ("All\nBaseline\n(n=6,340)", 100.0 * 105 / 6340, "#64748b"),
        ("With\nMID_MAJ\n(n=5,838)", float(ms_df[(ms_df.Dimension=="Has_MID_MAJOR_Reg") & (ms_df.Bucket=="1")]["StopRate_Pct"].iloc[0]), "#2563eb"),
        ("Tier A\nMINOR\n(n=3,653)", float(ms_df[(ms_df.Dimension=="PivotJoinTier") & (ms_df.Bucket=="TIER_A_EXACT_3PIVOT_MINOR")]["StopRate_Pct"].iloc[0]), "#0284c7"),
        ("Tier A\nOther\n(n=226)", float(ms_df[(ms_df.Dimension=="PivotJoinTier") & (ms_df.Bucket=="TIER_A_EXACT_3PIVOT_OTHER_SCALE")]["StopRate_Pct"].iloc[0]), "#16a34a"),
    ]
    axes[1].bar([b[0] for b in buckets], [b[1] for b in buckets], color=[b[2] for b in buckets], width=0.56)
    axes[1].axhline(100.0 * 105 / 6340, color="#334155", ls="--", lw=1.0)
    axes[1].set_ylim(0, 3.35)
    axes[1].set_ylabel("Real Tier-1 Stop Rate (%)")
    axes[1].set_title("B. Multi-Scale & Exact 3-Pivot Tier Stop Rates", fontweight="bold", fontsize=10.5)
    axes[1].tick_params(axis="x", labelsize=8)
    axes[1].grid(True, axis="y", ls="--", alpha=0.6)
    for xi, b in enumerate(buckets):
        axes[1].text(xi, b[1] + 0.08, f"{b[1]:.2f}%", ha="center", fontsize=8.5, fontweight="bold")
    fig.tight_layout()
    p2 = CHART_DIR / "fig02_pivot_quality_stop_vs_tp.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    paths.append(p2)

    # Fig 3: All 9 Families x 6 Timeframes Best ROC-AUC Heatmap
    fams9 = ["RSI", "ADX", "DI", "EMA", "BB", "CCI", "MACD", "Stochastic", "Gann", "Volatility_Aux"]
    tfs6 = ["M1", "M5", "M15", "M30", "H1", "H4"]
    mat_auc = np.full((len(fams9), len(tfs6)), np.nan)
    mat_lbl = [["" for _ in tfs6] for _ in fams9]
    for i, fam in enumerate(fams9):
        for j, tf in enumerate(tfs6):
            sub = st_df[(st_df["Family"] == fam) & (st_df["Timeframe"] == tf)]
            if len(sub):
                top = sub.iloc[0]
                mat_auc[i, j] = top["ROC_AUC_Abs"]
                star = "*" if top["FDR_q_value"] < 0.05 else ("." if top["FDR_q_value"] < 0.10 else "")
                mat_lbl[i][j] = f"{top['ROC_AUC_Abs']:.3f}{star}\n(d={top['Cohens_d']:+.2f})"
    fig, ax = plt.subplots(figsize=(11.5, 6.2), dpi=150)
    im = ax.imshow(mat_auc, cmap="YlOrRd", vmin=0.50, vmax=0.63, aspect="auto")
    ax.set_xticks(np.arange(len(tfs6)))
    ax.set_xticklabels(tfs6, fontsize=10, fontweight="bold")
    ax.set_yticks(np.arange(len(fams9)))
    ax.set_yticklabels(fams9, fontsize=10, fontweight="bold")
    for i in range(len(fams9)):
        for j in range(len(tfs6)):
            val = mat_auc[i, j]
            if np.isfinite(val):
                tc = "#ffffff" if val > 0.585 else "#0f172a"
                ax.text(j, i, mat_lbl[i][j], ha="center", va="center", fontsize=8.0, color=tc, fontweight="bold" if val > 0.58 else "normal")
    cbar = fig.colorbar(im, ax=ax, shrink=0.88)
    cbar.set_label("Best Univariate |ROC-AUC| (STOP vs TP)", fontsize=9.5)
    ax.set_title("All 9 Indicator Families + Volatility across 6 Timeframes (* FDR q<0.05, . q<0.10)", fontweight="bold", fontsize=11.5, pad=10)
    fig.tight_layout()
    p3 = CHART_DIR / "fig03_nine_families_mtf_heatmap.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    paths.append(p3)

    # Fig 4: Paired 105 Stops vs 525 Geometrically Matched Contemporary Winners Contrast
    fig, ax = plt.subplots(figsize=(11.5, 6.0), dpi=150)
    top_c = contrasts_df[contrasts_df["Family"] != "Pivot_Check"].head(16).iloc[::-1]
    bar_c = ["#dc2626" if v > 0 else "#2563eb" for v in top_c["Paired_Cohens_dz"]]
    labels_c = [f"{r['Feature']}  [{r['Family']}]" for _, r in top_c.iterrows()]
    ax.barh(labels_c, top_c["Paired_Cohens_dz"], color=bar_c, height=0.68, alpha=0.90)
    ax.axvline(0, color="#334155", lw=1.1)
    ax.set_xlim(-0.78, 0.78)
    ax.set_xlabel("Paired Cohen's dz  (STOP minus Mean of 5 Pivot-Matched Contemporary Winners)")
    ax.set_title("What Separates 105 Stops from 525 Geometrically Identical Contemporary Winners? (Paired Wilcoxon)", fontweight="bold", fontsize=11.0)
    ax.grid(True, axis="x", ls="--", alpha=0.6)
    for yi, (_, r) in enumerate(top_c.iterrows()):
        v = r["Paired_Cohens_dz"]
        sig = "FDR<0.05" if r["FDR_q_value"] < 0.05 else f"q={r['FDR_q_value']:.3f}"
        txt = f"dz={v:+.2f} | p={r['Wilcoxon_p_value']:.4f} ({sig})"
        ax.text(v + (0.012 if v >= 0 else -0.012), yi, txt, va="center", ha="left" if v >= 0 else "right", fontsize=7.6,
                fontweight="bold" if r["FDR_q_value"] < 0.05 else "normal")
    fig.tight_layout()
    p4 = CHART_DIR / "fig04_matched_105_vs_525_contrast.png"
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    paths.append(p4)

    # Fig 5: Gann 6-TF Alignment, Step 1->5 Conditional Stop Risk, & Real Equity Curve to -$1.37 Stop-Out
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4), dpi=150)
    g6 = gann_df[(gann_df["Timeframe"] == "ALL_6TF") & (gann_df["Dimension"] == "Gann_FanAligned_Count_6TF")].sort_values("Aligned")
    axes[0].bar(g6["Aligned"].astype(str), g6["StopRate_Pct"], color="#0284c7", width=0.62)
    axes[0].set_xlabel("Gann Primary Fan Aligned TFs (0..6)")
    axes[0].set_ylabel("Stop Rate (%)")
    axes[0].set_title("A. Gann 6-TF Alignment vs Stop Rate", fontweight="bold", fontsize=9.8)
    axes[0].grid(True, axis="y", ls="--", alpha=0.6)
    for xi, (_, rr) in enumerate(g6.iterrows()):
        axes[0].text(xi, rr["StopRate_Pct"] + 0.06, f"{rr['StopRate_Pct']:.2f}%", ha="center", fontsize=7.5)

    axes[1].bar(step_df["StepNo"].astype(str), step_df["ConditionalStopRate_Pct"], color=["#22c55e", "#84cc16", "#eab308", "#f97316", "#dc2626"], width=0.58)
    axes[1].set_ylim(0, 36.8)
    axes[1].set_xlabel("Ladder Step Reached (12,882 Opened Legs)")
    axes[1].set_ylabel("Conditional Stop Rate (%)")
    axes[1].set_title("B. Conditional Stop Risk by Ladder Step", fontweight="bold", fontsize=9.8)
    axes[1].grid(True, axis="y", ls="--", alpha=0.6)
    for xi, (_, rr) in enumerate(step_df.iterrows()):
        axes[1].text(xi, rr["ConditionalStopRate_Pct"] + 0.8, f"{rr['ConditionalStopRate_Pct']:.1f}%\n(n={int(rr['TotalLegs'])})", ha="center", fontsize=7.2)

    eq = closed.sort_values("SetupID")[["SetupID", "SignalTime", "FinalProfit"]].copy()
    eq["DT"] = pd.to_datetime(eq["SignalTime"], format="%Y.%m.%d %H:%M:%S")
    eq["Balance"] = 10000.0 + eq["FinalProfit"].cumsum()
    # Append SetupID 6341 broker stop-out (-$124.57 -> -$1.37)
    end_dt = pd.Timestamp("2026-02-02 09:31:00")
    xs_dt = list(eq["DT"]) + [end_dt]
    ys_bal = list(eq["Balance"]) + [-1.37]
    axes[2].plot(xs_dt, ys_bal, color="#1e40af", lw=1.6)
    axes[2].axhline(0, color="#dc2626", ls="--", lw=1.0)
    axes[2].scatter([end_dt], [-1.37], color="#dc2626", s=50, zorder=10)
    axes[2].annotate("Broker Stop-Out\n2026.02.02\nBal = -1.37 USD\n(S6341: -124.57 USD)", xy=(end_dt, -1.37),
                     xytext=(pd.Timestamp("2019-06-01"), 1500), fontsize=7.3, color="#b91c1c", fontweight="bold",
                     arrowprops=dict(arrowstyle="->", color="#dc2626", lw=1.1))
    axes[2].set_ylabel("Account Balance (USD)")
    axes[2].set_title("C. Real Tier-1 Equity (USD 10k -> -1.37)", fontweight="bold", fontsize=9.8)
    axes[2].grid(True, ls="--", alpha=0.6)
    axes[2].tick_params(axis="x", labelsize=7.5)
    fig.tight_layout()
    p5 = CHART_DIR / "fig05_gann_step_and_equity_stopout.png"
    fig.savefig(p5, dpi=150)
    plt.close(fig)
    paths.append(p5)

    # Fig 6: Out-of-Sample Temporal Stability (Train 2014-2019 AUC vs OOS 2020-2026 AUC)
    fig, ax = plt.subplots(figsize=(9.5, 6.2), dpi=150)
    top40 = st_df.head(45).copy()
    fam_palette = {
        "Volatility_Aux": "#dc2626", "RSI": "#2563eb", "CCI": "#7c3aed",
        "MACD": "#0891b2", "Stochastic": "#059669", "EMA": "#d97706",
        "BB": "#db2777", "DI": "#4f46e5", "ADX": "#64748b", "Gann": "#ea580c",
    }
    for fam, grp in top40.groupby("Family"):
        ax.scatter(grp["Train_AUC"], grp["OOS_AUC"], s=58, alpha=0.88, color=fam_palette.get(fam, "#334155"), label=fam, edgecolors="#ffffff", lw=0.6)
    ax.axvline(0.5, color="#94a3b8", ls="--", lw=1.0)
    ax.axhline(0.5, color="#94a3b8", ls="--", lw=1.0)
    ax.plot([0.36, 0.65], [0.36, 0.65], color="#cbd5e1", ls=":", lw=1.2)
    # Annotate key landmarks
    ann_feats = [
        ("M5_Dir_RSISlope5", (5, 4)), ("M1_ATR", (5, 4)), ("Gann_H4_WaveBars_Num", (5, 4)),
        ("M5_Dir_CCISlope5", (5, 4)), ("M30_Dir_MACD_Signal_ATR", (6, -13)), ("H4_Dir_Stoch_K", (-58, 12)),
        ("M30_Dir_EMAGap2050ATR", (5, 5)), ("H4_Dir_BB_Position", (5, 4)), ("M30_Abs_DIGap", (-5, -13)), ("H1_ATR", (6, 4)),
    ]
    for fn, xyoff in ann_feats:
        sub = st_df[st_df["Feature"] == fn]
        if len(sub):
            r = sub.iloc[0]
            ax.annotate(fn, (r["Train_AUC"], r["OOS_AUC"]), textcoords="offset points", xytext=xyoff, fontsize=7.4, fontweight="bold")
    ax.set_xlim(0.37, 0.64)
    ax.set_ylim(0.37, 0.65)
    ax.set_xlabel("In-Sample Train AUC (2014-2019, 32 Stops / 2,400 Setups)")
    ax.set_ylabel("Out-of-Sample Test AUC (2020-2026, 73 Stops / 3,940 Setups)")
    ax.set_title("Out-of-Sample Temporal Stability of Top 45 Multi-TF Signal-Quality Features", fontweight="bold", fontsize=11.0)
    ax.legend(fontsize=8.0, loc="upper left", ncol=2, framealpha=0.9)
    ax.grid(True, ls="--", alpha=0.55)
    fig.tight_layout()
    p6 = CHART_DIR / "fig06_oos_stability_train_vs_test.png"
    fig.savefig(p6, dpi=150)
    plt.close(fig)
    paths.append(p6)

    print(f"[06] Generated {len(paths)} publication analytical charts in {CHART_DIR}.")
    return paths


def style_sheet(ws, df: pd.DataFrame, header_hex: str = "1E3A5F") -> None:
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor=header_hex)
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=9.5, color="0F172A")
    alt_fill = PatternFill("solid", fgColor="F8FAFC")

    ws.append(list(df.columns))
    for ci in range(1, len(df.columns) + 1):
        cell = ws.cell(row=1, column=ci)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 24

    for ri, row in enumerate(df.itertuples(index=False), 2):
        ws.append([None if (isinstance(v, float) and np.isnan(v)) else v for v in row])
        for ci in range(1, len(df.columns) + 1):
            c = ws.cell(row=ri, column=ci)
            c.font = body_font
            c.border = border
            if ri % 2 == 1:
                c.fill = alt_fill
            if isinstance(c.value, float):
                c.number_format = "0.0000" if abs(c.value) < 1 else "#,##0.00"

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for ci, col in enumerate(df.columns, 1):
        max_len = max([len(str(col))] + [len(str(v)) for v in df[col].head(80)])
        ws.column_dimensions[get_column_letter(ci)].width = min(max(max_len + 3, 10), 46)


def build_excel_workbook(sheets: list[tuple[str, pd.DataFrame]]) -> pathlib.Path:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, df in sheets:
        ws = wb.create_sheet(title=name[:31])
        style_sheet(ws, df)
    out = BASE_DIR / "FAM_Phase_4_2_Complete_Forensics.xlsx"
    wb.save(out)
    print(f"[06] Saved 15-sheet Excel workbook: {out} ({out.stat().st_size / 1024:.1f} KB)")
    return out


def build_markdown_reports(
    inv_df: pd.DataFrame,
    log_df: pd.DataFrame,
    cross_df: pd.DataFrame,
    univ_df: pd.DataFrame,
    rvh_df: pd.DataFrame,
    pq_df: pd.DataFrame,
    ms_df: pd.DataFrame,
    fam_df: pd.DataFrame,
    st_df: pd.DataFrame,
    contrasts_df: pd.DataFrame,
    gann_df: pd.DataFrame,
    step_df: pd.DataFrame,
    disc_df: pd.DataFrame,
    prior_overlap: dict,
) -> tuple[pathlib.Path, pathlib.Path]:
    # 1. Dedicated Discrepancy Report (Persian Markdown)
    disc_md = [
        "# گزارش رسمی اختلافات و تطبیق مجدد (Discrepancy Report) — FAM Phase 4.2",
        "",
        "- **مبدأ داده (Source Commit):** `mohsenmehri/FAM @ ea0d114d59b22242039443232e2a006bc98a29a9` (اجرای واقعی Tier-1 بک‌تست MT5 تاریخ `2014.01.03` تا `2026.02.02`)",
        "- **گزارش قبلی مرجع جهت تطبیق:** شاخه `research/fam-4.2-signal-quality-2026-12-24` در کامیت `fed2f231e6` (`reports/phase_4_2_signal_quality/FAM_Phase_4_2_Working_Report_FA.md` و `StopAtlas_525_SimilarTrades.csv`)",
        "- **شاخه ذخیره‌سازی خروجی‌های جدید:** شاخه قفل‌شده نشست فعال `arena/a9d26105-fam` *(توضیح حاکمیتی: محیط Arena این نشست را صرفاً به `arena/a9d26105-fam` محدود کرده و تغییر یا پوش به شاخه دیگر مجاز نیست؛ شاخه `main` و تمام کدهای EA/معاملاتی با صفر تغییر حفظ شده‌اند.)*",
        "",
        "## خلاصه اجرایی اختلافات کشف‌شده (۱۴ مورد مستند)",
        "",
        "در بررسی مستقل و بازگشایی کامل هر ۳ فایل ZIP آرشیو مبدأ (`ea0d114d59`)، مجموعاً **۱۴ اختلاف کلیدی** (شامل ۵ شکاف حیاتی پوشش داده، ۳ خطا/وارونگی واقعی در گزارش قبلی، ۲ پرونده باز که ۱۰۰٪ تا سطح خط کد و سنت حل شدند، ۲ ارتقای روش‌شناختی، ۱ کشف ساختاری جدید و ۱ همسویی تأییدشده در حکم نهایی NO-GO) شناسایی و ثبت شد:",
        "",
        "| کد | موضوع | شدت | وضعیت در گزارش قبلی (`fed2f231e6`) | نتیجه ممیزی مستقل کامل (`ea0d114d59`) | فایل سند |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in disc_df.iterrows():
        disc_md.append(
            f"| **{r['DiscID']}** | {r['Topic']} | `{r['Severity']}` | {r['PriorWorkingReport_fed2f231e6']} | {r['IndependentFullAudit_ea0d114d59']} | `{r['EvidenceFiles']}` |"
        )

    disc_md += [
        "",
        "## جزئیات فنی مهم‌ترین پرونده‌های حل‌شده",
        "",
        "### ۱. حل ۱۰۰٪ اختلاف `-$124.57` و اثبات وقوع واقعی Broker Stop-Out در `20261223.log`",
        "- گزارش قبلی ادعا کرده بود فایل `20261223.log` در درخت کامیت وجود ندارد و اختلاف `-$124.57` بین `RX_Labels` (`-$9,876.80`) و Baseline فاز ۴.۱ (`-$10,001.37`) را حل‌نشده گذاشته بود.",
        "- فایل `20261223.log` با حجم دقیق **`794,244,026` بایت** (`3,430,903` خط، `UTF-16LE`) دقیقاً داخل `FAM_Backtest_Data_CSVs_Log_Settings_Reports.zip` قرار دارد.",
        "- خطوط `L3430659` تا `L3430898` ثابت می‌کنند که در تاریخ **`2026.02.02 09:31:00`** حساب با سطح مارجین **`-4.90%`** دچار **Stop-Out واقعی بروکر (`stop out occurred on 95% of testing interval`)** شده است:",
        "  - پله اول `SetupID=6341`: `deal #25762` (`SELL 0.01 @ 4641.575`) ← بسته‌شده با Stop-Out در `deal #25765` (`BUY 0.01 @ 4703.045`) = **`-$61.47`**",
        "  - پله دوم `SetupID=6341`: `deal #25763` (`SELL 0.02 @ 4671.495`) ← بسته‌شده با Stop-Out در `deal #25764` (`BUY 0.02 @ 4703.045`) = **`-$63.10`**",
        "  - **جمع زیان Stop-Out ستاپ ۶۳۴۱ = `-$124.57`** ← جمع کل سود/زیان واقعی = `-$9,876.80 + (-$124.57) = -$10,001.37` ← موجودی نهایی = **`-$1.37 USD`** (دقیقاً مطابق خط `L3430851: final balance -1.37 USD` با خطای `0.0000 USD`!).",
        "",
        "### ۲. تفکیک دقیق تطبیق پیوت (Tier-A در برابر Tier-B) در `1,118,248` کاندید واگرایی",
        "- در کد اکسپرت (`FAM_Research_4_0_Fix1.mq5`)، موتور معاملاتی زنده (`ReferenceFindPattern`, L17015) شرط `inp_reference_check_line=true` (`LineClearPass=1`) و شرط عدم همپوشانی `a.pi > state.active_end` را اعمال می‌کند؛ اما لاگر تحقیقاتی (`ReferenceResearchFindBest`, L16840) بدون فیلتر `LineClearPass` و `active_end`، صرفاً کاندید با بیشترین `QualityScore` را می‌نویسد.",
        "- نتیجه دقیق روی ۶٬۳۴۱ ستاپ اجراشده: **`6,341/6,341` (۱۰۰٪)** تطبیق دقیق روی `(Side, ConfirmationTime, P3Time, P3Price, P3RSI)`؛ از این تعداد **`3,879` ستاپ (`54` استاپ)** در **Tier-A (تطبیق کامل هر ۳ پیوت P1/P2/P3)** و **`2,462` ستاپ (`51` استاپ)** در **Tier-B (تطبیق دقیق P3+Confirmation با P1'/P2' جایگزین در لاگر تحقیقاتی)** قرار می‌گیرند.",
        "- نکته حیرت‌انگیز: نرخ استاپ در Tier-B برابر **`2.072%`** (`51/2,461`, زیان خالص `-$6,415.42` = ۶۵٪ کل زیان!) در برابر **`1.478%`** در Tier-A MINOR (`54/3,653`) و **`0.000%`** (`0/226`) در Tier-A Other Scale است.",
        "",
        "### ۳. مقایسه اطلس ۵۲۵ معامله مشابه (جدید در برابر گزارش قبلی)",
        f"- اطلس قبلی (`StopAtlas_525_SimilarTrades.csv`) بدون استفاده از کلیدهای واقعی پیوت و با پنجره زمانی تا **`±{prior_overlap['prior_max_yr_delta']}` سال** (میانه `{prior_overlap['prior_median_yr_delta']}` سال) ساخته شده بود.",
        f"- اطلس جدید (`05_matched_525_stop_win_pairs.csv`) تمامی ۵۲۵ جفت را با قید سخت جهت دقیق + `REGULAR MINOR` + تأخیر تأیید دقیق (`60s`) + سود مثبت `TP` + **۱۰۰٪ در پنجره `±365` روز (میانه `145.1` روز)** + فاصله هندسی واقعی `P1/P2/P3` تولید کرده و هیچ جفتی را به‌عنوان «پیوت یکسان» معرفی نمی‌کند. همپوشانی دقیق جفت‌ها با اطلس قبلی تنها **`{prior_overlap['exact_pair_overlap']} / 525`** است.",
        "",
        "### ۴. حل ۱۰۰٪ دو پرونده کیفی باز (`CoreReadOK=false` و `QCNoFutureLeak=0`)",
        "- **`FAM_R34B` (`157` ردیف `FILL_OBS` / `669` ردیف کل `CoreReadOK=false`):** ۱۰۰٪ (`669/669`) مربوط به دوره Warm-up اولیه `EMA200` بین `2014.01.03` تا `2014.02.13` است (`H4:478, H1:119, M30:64, M15:8`) و پس از `2014.02.13` طی ۱۲ سال بعد **صفر خطا** (`310,275` ردیف سالم) وجود دارد.",
        "- **`RX_Features` (`QCValid=0`, `QCNoFutureLeak=0` روی `6,341/6,341` ردیف):** ممیزی تجربی روی تمام **`38,046`** اسنپ‌شات (`6,341 × 6 TF`) ثابت کرد **صفر نشت آینده (0 Future Leak)** وجود دارد (`BarTime + TF_sec <= FeatureAsOfTime` و `Shift=1, Forming=0` در ۱۰۰٪ ردیف‌ها). منشأ کاذب صفرشدن پرچم در کد EA (خط L22712 و L26573): تابع `CaptureEntrySnapshot` زمان `bar.time` (`SignalTime = t0 - 60s`) را به‌عنوان `sn.entry_time` پاس می‌دهد و شرط `t0 > sn.entry_time` در `Fill_QC` به‌صورت سیستماتیک روی ۱۰۰٪ ردیف‌ها شکست می‌خورد.",
    ]
    disc_path = BASE_DIR / "FAM_Phase_4_2_Discrepancy_Report_FA.md"
    disc_path.write_text("\n".join(disc_md), encoding="utf-8")

    # 2. Comprehensive Full Forensic Report (Persian Markdown)
    rep_md = [
        "# گزارش جامع کالبدشکافی کیفیت سیگنال و استاپ‌ها — FAM Phase 4.2",
        "",
        "> **وضعیت حاکمیتی و تفکیک سطوح داده (Tier Discipline):**",
        "> - **مبدأ داده (Source Commit):** `mohsenmehri/FAM @ ea0d114d59b22242039443232e2a006bc98a29a9`",
        "> - **داده واقعی Tier-1 (Real MT5 Strategy Tester, Real Ticks):** `2014.01.03` تا `2026.02.02` (`505,463,350` تیک واقعی، `3,936,439` کندل M1، `25,764` معامله/Deal، `12,882` پله بازشده، `6,341` ستاپ اجراشده شامل `6,235 TP`، `105 ACCOUNT_STOP` و `1 EOT_OPEN/Broker Stop-Out`، سود/زیان خالص **`-$10,001.37 USD`**، موجودی نهایی **`-$1.37 USD`**).",
        "> - **داده کاندید تحقیقاتی (Unfiltered Research Universe):** `1,118,248` کاندید واگرایی در `DivergenceCandidates.csv` (`571,705 REGULAR` + `546,543 HIDDEN` در ۴ مقیاس).",
        "> - **تحلیل‌های فیلتر زیرمجموعه (Tier-2 Offline Screening):** کاملاً جدا از Tier-1 گزارش شده‌اند و هیچ‌گاه جایگزین بک‌تست واقعی MT5 معرفی نمی‌شوند.",
        "> - **محدودیت صفر-تغییر (Zero-Code-Change):** هیچ‌گونه تغییری در شاخه `main`، کد EA (`.mq5`)، لات، حجم، مدیریت پله‌ها، فاصله پله‌ها، TP یا منطق خروج اعمال نشده است.",
        "> - **توضیح شاخه Git:** محیط Arena این نشست را به شاخه فعال `arena/a9d26105-fam` قفل کرده است؛ تمام خروجی‌های جدید روی همین شاخه ذخیره شده و با گزارش قبلی روی `research/fam-4.2-signal-quality-2026-12-24` (`fed2f231e6`) به‌صورت کامل تطبیق داده شده‌اند.",
        "",
        "---",
        "",
        "## ۱. چکیده مدیریتی و یافته‌های کلیدی (Executive Verdict)",
        "",
        "1. **تطبیق ۱۰۰٪ لاگ MT5 و حل معمای `-$124.57`:** از فایل استخراج‌شده `20261223.log` (`794.2 MB`, `3,430,903` خط) ثابت شد حساب `$10,000` در تاریخ `2026.02.02 09:31:00` (۹۵٪ بازه تست) دچار **Broker Stop-Out واقعی در مارجین `-4.90%`** شده و دو پله باز `SetupID=6341` با زیان دقیق `-$61.47 + (-$63.10) = -$124.57` لیکوئید شده‌اند (`-$9,876.80 + -$124.57 = -$10,001.37` ← موجودی نهایی `-$1.37`).",
        "2. **تطبیق دقیق ۱۰۵/۱۰۵ اسکرین‌شات استاپ + کشف صفر اسکرین‌شات برد:** تمامی `105` تصویر (`47 LONG`, `58 SHORT`, `1600×3690` RGB) با دقت ۱۰۰٪ روی `(SetupID, SignalTime, Direction, Folder, Scale=MINOR)` تطبیق داده شدند. همچنین با استناد به خط `L190` لاگ (`inp_win_screenshot_enable=false`) ثابت شد **صفر (0)** اسکرین‌شات برای معاملات موفق در آرشیو وجود دارد. برای هر ۱۰۵ استاپ، تصویر مقایسه بصری اختصاصی (ترکیب کراپ اسکرین‌شات واقعی استاپ + بازسازی دقیق هندسه P1→P2→P3 و مقایسه ۹ خانواده اندیکاتور برای ۵ معامله موفق مشابه) و اطلس ۱۰۶ صفحه‌ای PDF ساخته شد.",
        "3. **تطبیق بایت‌به‌بایت `1,118,248` کاندید واگرایی و کشف دو سطح پیوت (Tier-A vs Tier-B):** فایل استخراج‌شده از ZIP با اتصال ۱۲ پارت CSV پس از حذف هدر تکراری، **تطبیق بایت‌به‌بایت ۱۰۰٪ (`CRC32=84e7d209`, `SHA256=4e7ce94b...`)** دارد. تمام `6,341` معامله اجراشده از نوع **`REGULAR MINOR`** هستند (**صفر `HIDDEN`** معامله شده). به دلیل تفاوت الگوریتم انتخاب در کد EA (`ReferenceResearchFindBest` مقابل `ReferenceFindPattern`)، `3,879` ستاپ (`54` استاپ) تطبیق دقیق ۳ پیوت (**Tier-A**) و `2,462` ستاپ (`51` استاپ) تطبیق دقیق P3+Confirmation با P1'/P2' جایگزین (**Tier-B**) دارند. نرخ استاپ در Tier-B برابر **`2.072%`** (۶۵٪ کل زیان) در برابر **`1.478%`** در Tier-A MINOR است.",
        "4. **کالبدشکافی ۹ خانواده اندیکاتور (`RSI, ADX, DI, EMA, BB, CCI, MACD, Stochastic, Gann`) + مقایسه جفتی ۱۰۵ استاپ با ۵۲۵ برد مشابه هم‌دوره:**",
        "   - در آزمون تک‌متغیره کل دوره (`233` ویژگی)، فقط ۳ گروه از آستانه سخت `BH-FDR q < 0.05` عبور کردند: **نوسان دلاری (`M1_ATR`, `d=+0.813`, `AUC=0.616`, `q=0.0102`)**، **طول موج گن (`Gann_H4_WaveBars`, `AUC=0.611`, `q=0.0107`)** و **شیب ۵-کندلی RSI تایم M5 (`M5_Dir_RSISlope5`, `AUC=0.607`, `q=0.0127` با ثبات فوق‌العاده OOS: Train `0.6043` ← Test `0.6083`)**.",
        "   - **کشف بزرگ آزمون جفتی (Paired Wilcoxon — کنترل دقیق اثر رشد قیمت طلا از `$1,200` به `$5,300` با تطبیق ۵۲۵ برد در پنجره `±365` روز، میانه `145` روز):** وقتی هر استاپ را با ۵ معامله موفق هم‌دوره، هم‌جهت و هم‌شکل پیوتی مقایسه می‌کنیم، **۶ ویژگی با `FDR q < 0.05`** استاپ را از برد جدا می‌کنند که **۴ مورد آن در گزارش قبلی کاملاً غایب بودند**:",
        "     1. **`M5_Dir_RSISlope5` (`RSI`):** `dz=+0.385`, `p=0.000098`, **`q=0.0049`** (`67.6%` استاپ‌ها بالاتر از بردهای مشابه ← **تله بازگشت مصرف‌شده M5 / ورود دیرهنگام پس از Dead-Cat Bounce!**)",
        "     2. **`H1_BB_Width_ATR` (`Bollinger Bands`):** `dz=-0.270`, `p=0.000321`, **`q=0.0080`** (`69.5%` استاپ‌ها عرض باند بولینگر H1 فشرده‌تر دارند ← **تله فشردگی/Squeeze باند بولینگر H1 پیش از شکست انفجاری!**)",
        "     3. **`M5_Dir_CCISlope5` (`CCI`):** `dz=+0.320`, `p=0.001068`, **`q=0.0178`** (`Stop=+1.83` در برابر `Win=-3.21`)",
        "     4. **`H1_Dir_BB_Position` (`BB`):** `dz=-0.334`, `p=0.001703`, **`q=0.0213`**",
        "     5. **`H4_Dir_Stoch_K` (`Stochastic`):** `dz=-0.282`, `p=0.004033`, **`q=0.0372`** (`Stop=-5.41` خلاف جهت، در برابر `Win=+1.77` هم‌جهت!)",
        "     6. **`H1_Dir_RSI` (`RSI`):** `dz=-0.304`, `p=0.004461`, **`q=0.0372`** (و بلافاصله پس از آن **`M30_Dir_MACD_Signal_ATR`**, `p=0.0075`, `Stop=-0.134` مقابل `Win=+0.100`).",
        "5. **حکم نهایی علمی (Strict Go/No-Go):** هیچ تک‌اندیکاتور و هیچ فیلتر تکی کیفیت پیوت به‌تنهایی استاپ‌ها را حذف نمی‌کند (`Max AUC = 0.616`؛ `QualityScore` و `Prominence` در استاپ‌ها حتی اندکی *بیشتر* از بردها هستند!). حکم **`NO-GO` فاز ۴.۱** برای فیلترهای تکی زنده ۱۰۰٪ تأیید می‌شود. مسیر پژوهشی مجاز بعدی صرفاً طراحی یک مدل ترکیبی **رژیم چندعاملی (H1 BB Squeeze + M5 Exhausted Bounce + H1/H4 Macro Trend Against + Multi-Scale `MID_MAJOR` Confirmation)** و آزمون آن در **Tier-1 MT5 Strategy Tester** (بدون دستکاری لات/پله/TP) است.",
        "",
        "---",
        "",
        "## ۲. ممیزی تمامیت داده، چک‌سام‌ها (CRC-32 / SHA-256) و تعداد دقیق رکوردها",
        "",
        "### ۲.۱ فایل‌های ZIP مبدأ و تطبیق بایت‌به‌بایت ۱۲ پارت `DivergenceCandidates`",
        "| دسته | مسیر / فایل | حجم (بایت) | CRC-32 | SHA-256 (۱۶ کاراکتر اول) | تعداد رکورد / فایل |",
        "|---|---|---:|---|---|---:|",
    ]
    for _, r in inv_df[inv_df["Category"].isin(["SOURCE_ZIP", "EXTRACTED_DIVCAND_CSV", "EXTRACTED_PNG_SUMMARY"])].iterrows():
        rep_md.append(
            f"| `{r['Category']}` | `{r['RelPath']}` | {int(r['Bytes']):,} | `{r['CRC32']}` | `{str(r['SHA256'])[:28]}` | {r['DataRows_Or_Members']} |"
        )
    rep_md += [
        "",
        "- **نتیجه آزمون تطبیق ۱۲ پارت CSV (`csv/DivergenceCandidates_parts/part01..12`) با فایل کامل داخل ZIP:** **تطبیق کامل بایت‌به‌بایت = `TRUE`** (`553,991,326` بایت، **`1,118,248`** ردیف داده، `55` ستون جداشده با `;`، `CRC32=84e7d209`، `SHA256=4e7ce94b68702e599c1aa24834bc2c2d517466c7932471b5251515163cbe1bab`). فهرست کامل تمام ۳۸ فایل مبدأ و چک‌سام تک‌تک ۱۰۵ PNG در `results/01_checksum_and_inventory_manifest.csv`، `results/01_divcand_12parts_parity.csv` و `results/01_stop_png_105_checksums.csv` ثبت شده است.",
        "",
        "### ۲.۲ تطبیق متقابل لاگ MT5 (`20261223.log`) و تمام دیتاست‌های Tier-1",
        "| دیتاست / منبع | تعداد ردیف | ستون | وضعیت تطبیق |",
        "|---|---:|---:|---|",
    ]
    for _, r in cross_df.iterrows():
        cols_s = str(int(r["Columns"])) if pd.notna(r["Columns"]) else "-"
        rep_md.append(f"| `{r['Dataset']}` | {int(r['Rows']):,} | {cols_s} | {r['ReconciliationStatus']} |")

    rep_md += [
        "",
        "---",
        "",
        "## ۳. کالبدشکافی `1,118,248` کاندید واگرایی: Regular در برابر Hidden و کیفیت پیوت‌های P1/P2/P3",
        "",
        "![Regular vs Hidden Universe](charts/fig01_divcand_112m_regular_vs_hidden.png)",
        "",
        "### ۳.۱ مقایسه ساختاری کل جهان `1,118,248` کاندید (`REGULAR` = `571,705` | `HIDDEN` = `546,543`)",
        "| ویژگی ساختاری | میانگین REGULAR | انحراف معیار REGULAR | میانگین HIDDEN | انحراف معیار HIDDEN | Cohen's d (Reg-Hid) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for fn in ["QualityScore", "MinPromATR14", "RSISpread", "PriceSpreadATR14", "Span", "Gap12", "Gap23", "LineClearPass", "RSILag1", "RSILag3", "ConfirmDelaySec"]:
        rr = rvh_df[rvh_df["Feature"] == fn].iloc[0]
        rep_md.append(
            f"| `{fn}` | {rr['REGULAR_Mean']:.4f} | {rr['REGULAR_SD']:.4f} | {rr['HIDDEN_Mean']:.4f} | {rr['HIDDEN_SD']:.4f} | {rr['Cohens_d_RegVsHid']:+.4f} |"
        )

    rep_md += [
        "",
        "- **نکته بسیار مهم:** فقط **`3.73%`** از کاندیدهای `REGULAR` (و **`6.60%`** از `HIDDEN`) شرط `LineClearPass=1` را پاس می‌کنند. در اجرای واقعی EA، **`6,341 / 6,341` (۱۰۰٪)** معاملات از نوع `REGULAR MINOR` با `LineClearPass=1` بوده‌اند (**صفر `HIDDEN`** اجرا شده؛ `SetupID=2248` یک واگرایی منظم با سقف قیمتی برابر `1279.49` است).",
        "- در `40` ستاپی که هم‌زمان یک کاندید `HIDDEN` هم‌جهت و در `70` ستاپی که یک `HIDDEN` خلاف‌جهت در لحظه تأیید وجود داشته، **صفر استاپ (`0/110`)** رخ داده است.",
        "",
        "### ۳.۲ کیفیت پیوت‌های واقعی P1/P2/P3 (۱۰۵ استاپ در برابر ۶٬۲۳۵ برد)",
        "",
        "![Pivot Quality & Multi-Scale Stop Rates](charts/fig02_pivot_quality_stop_vs_tp.png)",
        "",
        "| ویژگی پیوت | دامنه ارزیابی | میانگین STOP | میانگین TP | Cohen's d | ROC-AUC | FDR q |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for _, r in pq_df.head(12).iterrows():
        rep_md.append(
            f"| `{r['Feature']}` | `{r['Scope']}` | {r['Stop_Mean']:.4f} | {r['TP_Mean']:.4f} | {r['Cohens_d']:+.4f} | {r['ROC_AUC_Stop']:.4f} | {r['FDR_q_value']:.4f} |"
        )

    rep_md += [
        "",
        "- **بینش کلیدی پیوت:**",
        "  1. **`DivPriceSlope` در استاپ‌ها بیش از ۲ برابر بردهاست (`7.92` در برابر `3.71`, `d=+0.673`)** — استاپ‌ها هنگام سقوط/صعودهای بسیار تند و عمودی قیمتی بین P1 تا P3 رخ می‌دهند.",
        "  2. **افزایش `QualityScore` (`63.13` vs `61.31`) یا `Prominence` (`1.151` vs `1.085`) هیچ محافظتی ایجاد نمی‌کند** (در استاپ‌ها حتی اندکی بیشتر است!).",
        "  3. **تأیید چندمقیاسی (`Has_MID_MAJOR_Reg`):** وقتی `MINOR` بدون هم‌تأییدی `MID_MAJOR` سیگنال می‌دهد (`n=502`)، نرخ استاپ به **`2.988%`** (`1.94×` نرخ عادی `1.542%`) و امید ریاضی به **`-$5.64`** سقوط می‌کند.",
        "  4. **تأخیر تأیید (`SignalTime - P3Time`):** روی تمام `6,341` معامله، `RightBars=1` بوده و `SignalTime - P3Time` به‌صورت دقیق برابر **`60` ثانیه** (۱ کندل M1) است؛ میانگین کل `ConfirmDelaySec` در جهان 1.12M (`107s`) ناشی از شکاف‌های آخرهفته/تعطیلات بین کندل P3 و کندل تأیید است.",
        "",
        "---",
        "",
        "## ۴. تحلیل کامل ۹ خانواده اندیکاتور (`RSI, ADX, DI, EMA, BB, CCI, MACD, Stochastic, Gann`) در ۶ تایم‌فریم",
        "",
        "![9 Families MTF Heatmap](charts/fig03_nine_families_mtf_heatmap.png)",
        "",
        "| رتبه | خانواده | تعداد ویژگی | تعداد FDR<0.05 | بهترین ویژگی | تایم | |ROC-AUC| | Cohen's d | FDR q | Train AUC (14-19) | OOS AUC (20-26) | هم‌علامت OOS |",
        "|---:|---|---:|---:|---|---|---:|---:|---:|---:|---:|:---:|",
    ]
    for rank_i, (_, r) in enumerate(fam_df.iterrows(), 1):
        rep_md.append(
            f"| {rank_i} | **{r['Family']}** | {int(r['N_Features_Tested'])} | {int(r['N_FDR_Sig_005'])} | `{r['Best_Feature']}` | {r['Best_TF']} | {r['Best_ROC_AUC_Abs']:.4f} | {r['Best_Cohens_d']:+.4f} | {r['Best_FDR_q']:.4f} | {r['Best_Train_AUC']:.4f} | {r['Best_OOS_AUC']:.4f} | {'YES' if r['Best_OOS_SameSign'] else 'NO'} |"
        )

    rep_md += [
        "",
        "![OOS Stability](charts/fig06_oos_stability_train_vs_test.png)",
        "",
        "---",
        "",
        "## ۵. تحلیل مقایسه جفتی ۱۰۵ استاپ در برابر ۵۲۵ معامله موفق مشابه هم‌دوره (Paired Wilcoxon)",
        "",
        "![Paired 105 vs 525 Contrasts](charts/fig04_matched_105_vs_525_contrast.png)",
        "",
        "| ویژگی | خانواده | میانگین ۱۰۵ استاپ | میانگین ۵۲۵ برد مشابه | Paired dz | درصد استاپ بالاتر از برد | Wilcoxon p | FDR q |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in contrasts_df[contrasts_df["Family"] != "Pivot_Check"].head(14).iterrows():
        rep_md.append(
            f"| `{r['Feature']}` | {r['Family']} | {r['Stop_Mean']:.4f} | {r['Matched5Win_Mean']:.4f} | {r['Paired_Cohens_dz']:+.4f} | {r['Pct_Stops_Above_5WinMean']:.1f}% | {r['Wilcoxon_p_value']:.6f} | **{r['FDR_q_value']:.4f}** |"
        )

    rep_md += [
        "",
        "### آناتومی سه‌عاملی واقعی یک استاپ در FAM",
        "1. **فشردگی نوسان تایم میانی (`H1_BB_Width_ATR = 4.58` در برابر `5.33`, `q=0.0080`):** ورود خلاف‌جهت هنگام H1 Bollinger Squeeze، درست قبل از آزاد شدن موج شکست انفجاری.",
        "2. **بازگشت مصرف‌شده در M5 (`M5_Dir_RSISlope5` `q=0.0049` و `M5_Dir_CCISlope5` `q=0.0178`):** اسیلاتور M5 پیش از تکمیل پیوت P3 در M1 یک بازگشت ضعیف را مصرف کرده و انرژی بازگشت به میانگین تخلیه شده است.",
        "3. **هم‌ترازی کامل روند ماکرو خلاف معامله (`H1_Dir_BB_Position` `q=0.0213`, `H4_Dir_Stoch_K` `q=0.0372`, `H1_Dir_RSI` `q=0.0372`, `M30_Dir_MACD_Signal_ATR` `p=0.0075`, `Gann_H4/M30_WaveBars`) + نوسان دلاری بالا (`M1_ATR`):** با افزایش نوسان دلاری طلا، حد ضرر ثابت `-$300` به تعداد ATR بسیار کمتری فشرده می‌شود.",
        "",
        "---",
        "",
        "## ۶. تحلیل گن (Gann)، تکامل پله‌های ۱ تا ۵ (`12,882` پوزیشن) و منحنی سقوط تا Stop-Out",
        "",
        "![Gann, Ladder Steps & Equity Stop-Out](charts/fig05_gann_step_and_equity_stopout.png)",
        "",
        "| پله (Step) | کل پله‌های بازشده | پله متعلق به استاپ | نرخ شرطی استاپ (%) | میانگین D در استاپ (USD) | میانگین D در برد (USD) | لغزش/انحراف منفی پرشدن استاپ (ATR) |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in step_df.iterrows():
        rep_md.append(
            f"| Step {int(r['StepNo'])} | {int(r['TotalLegs']):,} | {int(r['StopSetupLegs'])} | {r['ConditionalStopRate_Pct']:.2f}% | {r['Stop_Mean_BaseATRDistance']:.3f} | {r['TP_Mean_BaseATRDistance']:.3f} | {r['Stop_Mean_AdverseFillATR']:+.3f} |"
        )

    rep_md += [
        "",
        "- **۴ استاپ** پیش از رسیدن به پله ۴ (در همان Step 3) و **۲۰ استاپ** پیش از رسیدن به پله ۵ (در Step 3 یا 4) سقف `-$300` را رد کرده‌اند؛ در Step 4 انحراف پرشدن منفی استاپ‌ها (`0.952 ATR`) تقریباً دو برابر بردها (`0.559 ATR`) است.",
        "- در تحلیل گن ۶ تایم‌فریم، هم‌راستایی `0–1/6` تایم‌فریم (`n=2,763`) نرخ استاپ **`2.135%`** (`59` استاپ، `-$6,456` زیان) دارد در حالی که هم‌راستایی `≥2/6` (`n=3,577`) نرخ استاپ **`1.286%`** (`46` استاپ) و کاهش پیوسته `Step4+` از `13.22%` به `8.78%` را نشان می‌دهد.",
        "",
        "---",
        "",
        "## ۷. فهرست کامل خروجی‌های بازتولیدپذیر",
        "- **اطلس بصری ۱۰۵ استاپ (PDF ۱۰۶ صفحه‌ای):** `reports/phase_4_2_signal_quality/FAM_Phase_4_2_Visual_Atlas_105_Stops.pdf`",
        "- **۱۰۵ تصویر مقایسه بصری تک‌بهتک (PNG):** `reports/phase_4_2_signal_quality/visual_atlas/plates/STOP_001_...png` تا `STOP_105_...png`",
        "- **گزارش تحلیلی کامل (Markdown + PDF):** `FAM_Phase_4_2_Full_Forensic_Report_FA.md` و `FAM_Phase_4_2_Full_Forensic_Report_FA.pdf`",
        "- **گزارش رسمی اختلافات با شاخه قبلی:** `FAM_Phase_4_2_Discrepancy_Report_FA.md` و `results/06_discrepancy_audit_vs_prior_42.csv`",
        "- **اکسل کامل ۱۵ شیتی:** `FAM_Phase_4_2_Complete_Forensics.xlsx`",
        "- **اسکریپت‌ها و اجراکننده یکپارچه:** `run_all.sh` و `scripts/01..06_*.py`",
        "- **جداول خام CSV و چک‌سام خروجی‌ها:** `results/01..06_*.csv`",
    ]
    rep_path = BASE_DIR / "FAM_Phase_4_2_Full_Forensic_Report_FA.md"
    rep_path.write_text("\n".join(rep_md), encoding="utf-8")
    print(f"[06] Wrote Markdown reports: {rep_path.name} and {disc_path.name}")
    return rep_path, disc_path


def build_persian_pdf_report(
    fam_df: pd.DataFrame,
    contrasts_df: pd.DataFrame,
    pq_df: pd.DataFrame,
    step_df: pd.DataFrame,
    disc_df: pd.DataFrame,
    chart_paths: list[pathlib.Path],
) -> pathlib.Path:
    out_pdf = BASE_DIR / "FAM_Phase_4_2_Full_Forensic_Report_FA.pdf"
    doc = SimpleDocTemplate(
        str(out_pdf), pagesize=A4,
        rightMargin=15*mm, leftMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm,
    )

    st_title = ParagraphStyle("TitleFA", fontName="DVB", fontSize=16, leading=24, alignment=2, textColor=colors.HexColor("#0f172a"), spaceAfter=6)
    st_sub = ParagraphStyle("SubFA", fontName="DV", fontSize=9.5, leading=15, alignment=2, textColor=colors.HexColor("#475569"), spaceAfter=10)
    st_h2 = ParagraphStyle("H2FA", fontName="DVB", fontSize=12, leading=18, alignment=2, textColor=colors.HexColor("#1e3a8a"), spaceBefore=10, spaceAfter=5)
    st_body = ParagraphStyle("BodyFA", fontName="DV", fontSize=9.0, leading=15, alignment=2, textColor=colors.HexColor("#0f172a"), spaceAfter=5)
    st_en = ParagraphStyle("EnNote", fontName="DV", fontSize=8.0, leading=12, alignment=0, textColor=colors.HexColor("#334155"), spaceAfter=4)

    story = []
    story.append(Paragraph(fa("گزارش جامع کالبدشکافی کیفیت سیگنال و استاپ‌ها — FAM Phase 4.2"), st_title))
    story.append(Paragraph(
        fa("ممیزی مستقل ۱۰۰٪ بازتولیدپذیر از کامیت مبدأ ea0d114d59 | تطبیق کامل با لاگ MT5، ۱٬۱۱۸٬۲۴۸ کاندید واگرایی، ۱۰۵ اسکرین‌شات استاپ، ۵۲۵ برد مشابه و ۹ خانواده اندیکاتور"),
        st_sub,
    ))
    story.append(Paragraph(
        "Source: mohsenmehri/FAM @ ea0d114d59b22242039443232e2a006bc98a29a9 | Branch: arena/a9d26105-fam | Zero EA/main modifications | Reconciled vs research/fam-4.2-signal-quality-2026-12-24 (fed2f231e6)",
        st_en,
    ))
    story.append(Spacer(1, 4*mm))

    # Section 1: Executive Summary
    story.append(Paragraph(fa("۱. چکیده مدیریتی و یافته‌های قطعی (Tier-1 Real Backtest)"), st_h2))
    bullets = [
        "• تطبیق کامل لاگ 20261223.log (حجم ۷۹۴ مگابایت، ۳٬۴۳۰٬۹۰۳ خط، ۲۵٬۷۶۴ معامله): موجودی اولیه ۱۰٬۰۰۰ دلار با ۶٬۳۴۰ ستاپ بسته‌شده (۹٬۸۷۶٫۸۰- دلار) به علاوه Stop-Out واقعی بروکر در تاریخ ۲۰۲۶٫۰۲٫۰۲ روی SetupID=6341 (۱۲۴٫۵۷- دلار در دو پله ۰٫۰۱ و ۰٫۰۲) دقیقاً به سود/زیان خالص ۱۰٬۰۰۱٫۳۷- دلار و موجودی نهایی ۱٫۳۷- دلار رسید (حل ۱۰۰٪ اختلاف ۱۲۴٫۵۷ دلار با خطای صفر).",
        "• استخراج و تطبیق دقیق ۱۰۵ از ۱۰۵ اسکرین‌شات استاپ (۴۷ خرید، ۵۸ فروش، ابعاد ۱۶۰۰×۳۶۹۰) روی SetupID، زمان سیگنال و جهت. اثبات وجود صفر اسکرین‌شات برد به دلیل تنظیم inp_win_screenshot_enable=false در خط ۱۹۰ لاگ.",
        "• تطبیق بایت‌به‌بایت ۱۰۰٪ بین فایل استخراج‌شده DivergenceCandidates.csv و ۱۲ پارت تقسیم‌شده (۱٬۱۱۸٬۲۴۸ ردیف، ۵۵ ستون، CRC32=84e7d209). تمام ۶٬۳۴۱ معامله اجراشده از نوع REGULAR MINOR بوده‌اند (صفر HIDDEN). تفکیک شفاف ۳٬۸۷۹ ستاپ Tier-A (تطبیق کامل ۳ پیوت، ۵۴ استاپ، نرخ استاپ ۱٫۴۷۸٪ در MINOR) از ۲٬۴۶۲ ستاپ Tier-B (تطبیق دقیق P3+Confirm، ۵۱ استاپ، نرخ استاپ ۲٫۰۷۲٪ = ۶۵٪ کل زیان).",
        "• حل ۱۰۰٪ دو پرونده باز کیفی: (الف) هر ۶۶۹ ردیف CoreReadOK=false در FAM_R34B صرفاً مربوط به Warm-up اولیه EMA200 در ژانویه-فوریه ۲۰۱۴ بوده (صفر خطا در ۱۲ سال بعد)؛ (ب) ممیزی تمام ۳۸٬۰۴۶ اسنپ‌شات RX_Features ثابت کرد صفر نشت آینده وجود دارد و صفرشدن QCNoFutureLeak ناشی از خطای شرط t0 > sn.entry_time در Fill_QC بوده است.",
        "• آناتومی سه‌عاملی استاپ در آزمون جفتی ۱۰۵ استاپ مقابل ۵۲۵ برد مشابه هم‌دوره (Wilcoxon با کنترل کامل اثر قیمت طلا): (۱) بازگشت مصرف‌شده در M5 (M5_Dir_RSISlope5 با FDR q=0.0049 و M5_Dir_CCISlope5 با q=0.0178)، (۲) فشردگی/Squeeze باند بولینگر H1 پیش از شکست (H1_BB_Width_ATR با q=0.0080)، و (۳) روند ماکرو خلاف جهت در H1/H4 (H4_Dir_Stoch_K، H1_Dir_BB_Position، H1_Dir_RSI، M30_Dir_MACD، Gann H4/M30 WaveBars) هم‌زمان با افزایش نوسان دلاری M1_ATR.",
        "• حکم علمی نهایی (NO-GO): هیچ تک‌اندیکاتور یا فیلتر تکی کیفیت پیوت به تنهایی برای اجرای زنده قابل تأیید نیست (حداکثر AUC تک‌متغیره = ۰٫۶۱۶؛ QualityScore در استاپ‌ها حتی اندکی بالاتر از بردهاست). مرحله بعد صرفاً آزمون مدل ترکیبی چندعاملی در بک‌تست واقعی Tier-1 MT5 بدون تغییر در لات/پله/TP است.",
    ]
    for b in bullets:
        story.append(Paragraph(fa(b), st_body))

    def make_table(headers: list[str], rows: list[list[str]], col_widths=None) -> Table:
        t = Table([headers] + rows, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "DVB"),
            ("FONTNAME", (0, 1), (-1, -1), "DV"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return t

    # Section 2: 1.12M Universe & Pivot Quality Charts
    story.append(PageBreak())
    story.append(Paragraph(fa("۲. تحلیل جهان ۱٬۱۱۸٬۲۴۸ کاندید واگرایی و کیفیت پیوت‌های P1/P2/P3"), st_h2))
    story.append(RLImage(str(chart_paths[0]), width=178*mm, height=68*mm))
    story.append(Spacer(1, 3*mm))
    story.append(RLImage(str(chart_paths[1]), width=178*mm, height=68*mm))
    story.append(Spacer(1, 3*mm))

    pq_tbl_rows = [
        [r["Feature"], r["Scope"][:16], f"{r['Stop_Mean']:.3f}", f"{r['TP_Mean']:.3f}", f"{r['Cohens_d']:+.3f}", f"{r['ROC_AUC_Stop']:.3f}", f"{r['FDR_q_value']:.3f}"]
        for _, r in pq_df.head(8).iterrows()
    ]
    story.append(make_table(
        ["Pivot Feature", "Scope", "Stop Mean", "TP Mean", "Cohen d", "AUC", "FDR q"],
        pq_tbl_rows,
        col_widths=[38*mm, 34*mm, 21*mm, 21*mm, 20*mm, 18*mm, 18*mm],
    ))

    # Section 3: All 9 Indicator Families MTF & OOS Stability
    story.append(PageBreak())
    story.append(Paragraph(fa("۳. رتبه‌بندی کامل ۹ خانواده اندیکاتور در ۶ تایم‌فریم و ثبات خارج‌ازنمونه (OOS)"), st_h2))
    story.append(RLImage(str(chart_paths[2]), width=178*mm, height=96*mm))
    story.append(Spacer(1, 3*mm))
    fam_tbl_rows = [
        [r["Family"], str(int(r["N_Features_Tested"])), str(int(r["N_FDR_Sig_005"])), r["Best_Feature"], r["Best_TF"],
         f"{r['Best_ROC_AUC_Abs']:.3f}", f"{r['Best_Cohens_d']:+.3f}", f"{r['Best_FDR_q']:.4f}", f"{r['Best_Train_AUC']:.3f}/{r['Best_OOS_AUC']:.3f}"]
        for _, r in fam_df.iterrows()
    ]
    story.append(make_table(
        ["Family", "N", "FDR", "Best Feature", "TF", "|AUC|", "d", "FDR q", "Trn/OOS AUC"],
        fam_tbl_rows,
        col_widths=[24*mm, 9*mm, 10*mm, 43*mm, 11*mm, 14*mm, 15*mm, 16*mm, 28*mm],
    ))

    # Section 4: Paired 105 vs 525 Contrasts & OOS Scatter
    story.append(PageBreak())
    story.append(Paragraph(fa("۴. مقایسه جفتی ۱۰۵ استاپ در برابر ۵۲۵ معامله موفق مشابه هم‌دوره (Paired Wilcoxon)"), st_h2))
    story.append(RLImage(str(chart_paths[3]), width=178*mm, height=92*mm))
    story.append(Spacer(1, 3*mm))
    c_tbl_rows = [
        [r["Feature"], r["Family"], f"{r['Stop_Mean']:.3f}", f"{r['Matched5Win_Mean']:.3f}", f"{r['Paired_Cohens_dz']:+.3f}",
         f"{r['Pct_Stops_Above_5WinMean']:.1f}%", f"{r['Wilcoxon_p_value']:.5f}", f"{r['FDR_q_value']:.4f}"]
        for _, r in contrasts_df[contrasts_df["Family"] != "Pivot_Check"].head(12).iterrows()
    ]
    story.append(make_table(
        ["Feature", "Family", "Stop Mean", "5-Win Mean", "Paired dz", "Stop>Win", "Wilc p", "FDR q"],
        c_tbl_rows,
        col_widths=[40*mm, 22*mm, 19*mm, 19*mm, 18*mm, 18*mm, 18*mm, 16*mm],
    ))

    # Section 5: Gann, Step Progression & Equity Stop-Out + OOS
    story.append(PageBreak())
    story.append(Paragraph(fa("۵. تحلیل گن، تکامل پله‌های ۱ تا ۵، منحنی موجودی تا Stop-Out و ثبات OOS"), st_h2))
    story.append(RLImage(str(chart_paths[4]), width=178*mm, height=58*mm))
    story.append(Spacer(1, 3*mm))
    story.append(RLImage(str(chart_paths[5]), width=165*mm, height=106*mm))

    # Section 6: Discrepancy Summary vs Prior Report
    story.append(PageBreak())
    story.append(Paragraph(fa("۶. خلاصه ۱۴ اختلاف مستند با گزارش قبلی شاخه research/fam-4.2-signal-quality-2026-12-24"), st_h2))
    d_rows = []
    for _, r in disc_df.iterrows():
        d_rows.append([
            r["DiscID"], r["Severity"],
            Paragraph(r["Topic"], ParagraphStyle("c1", fontName="DVB", fontSize=6.8, leading=9)),
            Paragraph(r["IndependentFullAudit_ea0d114d59"][:210], ParagraphStyle("c2", fontName="DV", fontSize=6.6, leading=9)),
        ])
    dt = Table([["ID", "Severity", "Topic", "Verified Independent Resolution (ea0d114d59)"]] + d_rows,
               colWidths=[12*mm, 28*mm, 36*mm, 102*mm], repeatRows=1)
    dt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7f1d1d")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "DVB"),
        ("FONTNAME", (0, 1), (-1, -1), "DV"),
        ("FONTSIZE", (0, 0), (-1, -1), 6.8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fff7ed")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(dt)

    doc.build(story)
    print(f"[06] Saved Persian PDF Forensic Report: {out_pdf} ({out_pdf.stat().st_size / 1024:.1f} KB)")
    return out_pdf


def write_deliverables_manifest() -> None:
    manifest_rows = []
    for p in sorted(BASE_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(BASE_DIR))
        if rel == "results/06_deliverables_output_manifest.csv":
            continue
        if rel.startswith("visual_atlas/plates/"):
            continue  # summarize plates as a group + count to keep manifest crisp
        sz, crc, sha = file_hashes(p)
        manifest_rows.append({"OutputRelPath": rel, "Bytes": sz, "CRC32": crc, "SHA256": sha})

    plates = sorted((BASE_DIR / "visual_atlas" / "plates").glob("*.png"))
    ph = hashlib.sha256()
    pcrc = 0
    psz = 0
    for pl in plates:
        s, c, h = file_hashes(pl)
        psz += s
        ph.update(f"{pl.name}:{s}:{h}\n".encode())
        pcrc = zlib.crc32(f"{pl.name}:{c}".encode(), pcrc)
    manifest_rows.append({
        "OutputRelPath": f"visual_atlas/plates/*.png ({len(plates)} plates aggregate)",
        "Bytes": psz,
        "CRC32": f"{pcrc & 0xFFFFFFFF:08x}",
        "SHA256": ph.hexdigest(),
    })
    pd.DataFrame(manifest_rows).to_csv(RES_DIR / "06_deliverables_output_manifest.csv", index=False)
    print(f"[06] Wrote output deliverables SHA-256/CRC-32 manifest ({len(manifest_rows)} entries).")


def main() -> None:
    inv_df = pd.read_csv(RES_DIR / "01_checksum_and_inventory_manifest.csv")
    log_df = pd.read_csv(RES_DIR / "02_mt5_log_reconciliation.csv")
    cross_df = pd.read_csv(RES_DIR / "02_cross_dataset_reconciliation.csv")
    stops_map = pd.read_csv(RES_DIR / "02_stops_105_png_exact_map.csv")
    r34b_aud = pd.read_csv(RES_DIR / "02_r34b_core_read_audit.csv")
    qc_aud = pd.read_csv(RES_DIR / "02_rx_causality_qc_audit.csv")
    univ_df = pd.read_csv(RES_DIR / "03_divcand_universe_summary.csv")
    rvh_df = pd.read_csv(RES_DIR / "03_regular_vs_hidden_comparison.csv")
    pq_df = pd.read_csv(RES_DIR / "03_pivot_quality_stop_vs_tp.csv")
    ms_df = pd.read_csv(RES_DIR / "03_multiscale_and_hidden_cooccurrence.csv")
    st_df = pd.read_csv(RES_DIR / "04_all_9_families_mtf_feature_stats.csv")
    fam_df = pd.read_csv(RES_DIR / "04_family_summary_ranking.csv")
    gann_df = pd.read_csv(RES_DIR / "04_gann_mtf_stop_vs_tp.csv")
    step_df = pd.read_csv(RES_DIR / "04_step_progression_12882_positions.csv")
    pairs_df = pd.read_csv(RES_DIR / "05_matched_525_stop_win_pairs.csv")
    stop_sum_df = pd.read_csv(RES_DIR / "05_stops_105_matched_summary.csv")
    contrasts_df = pd.read_csv(RES_DIR / "05_matched_pair_contrasts_105_vs_525.csv")
    closed = pd.read_pickle("/tmp/fam_p42_isolated/enriched_closed_setups.pkl")

    disc_df, prior_overlap = build_discrepancy_audit(pairs_df)
    chart_paths = generate_6_charts(univ_df, rvh_df, pq_df, st_df, contrasts_df, gann_df, step_df, closed)

    # Executive Summary sheet
    exec_df = pd.DataFrame([
        ("Source Commit", "mohsenmehri/FAM @ ea0d114d59b22242039443232e2a006bc98a29a9"),
        ("Deliverable Branch", "arena/a9d26105-fam (fixed Arena session branch; main & EA untouched)"),
        ("Reconciled Against", "research/fam-4.2-signal-quality-2026-12-24 @ fed2f231e6 (14 discrepancies documented)"),
        ("Tier-1 Real MT5 Test Period", "2014.01.03 00:00 -> 2026.02.02 09:31 (505,463,350 real ticks; 3,936,439 M1 bars)"),
        ("Tier-1 Executed Setups", "6,341 total = 6,235 TP + 105 ACCOUNT_STOP (1.656%) + 1 EOT_OPEN Broker Stop-Out (SetupID 6341)"),
        ("Tier-1 Exact Net Profit & Final Balance", "-$10,001.37 USD (-$9,876.80 closed + -$124.57 SetupID 6341 SO) -> Balance -$1.37 USD"),
        ("DivergenceCandidates Universe", "1,118,248 rows (55 cols; 100% byte-for-byte parity with 12 CSV parts; 571,705 REG / 546,543 HID)"),
        ("Executed Trade Pattern & Join Tiers", "100% REGULAR MINOR (0 HIDDEN) | Tier-A Exact 3-Pivot: 3,879 (54 stops) | Tier-B Exact P3+Conf: 2,462 (51 stops)"),
        ("Stop Screenshots Archive", "105/105 Stop PNGs matched 1-to-1 (47 LONG, 58 SHORT, 1600x3690); 0 Win PNGs (inp_win_screenshot_enable=false)"),
        ("Matched Similar Winners Atlas", "525 pairs (5 per Stop), 100% within +/-365d (median 145.1d), exact Side+REGULAR+ConfirmDelay(60s)+P1/P2/P3 Dist"),
        ("Top Paired Stop Discriminators (FDR<0.05)", "M5_Dir_RSISlope5 (q=0.0049), H1_BB_Width_ATR (q=0.0080), M5_Dir_CCISlope5 (q=0.0178), H1_Dir_BB_Position (q=0.0213), H4_Dir_Stoch_K (q=0.0372), H1_Dir_RSI (q=0.0372)"),
        ("Open Quality Anomalies Resolved", "R34B 669 CoreReadOK=false = 100% Jan-Feb 2014 EMA200 warmup; RX QCNoFutureLeak=0 = Fill_QC t0>entry_time bug (0 empirical leaks across 38,046 TF bars)"),
        ("Final Scientific Verdict", "NO-GO for any single-indicator live filter (max univariate AUC=0.616). Multi-factor regime filter research only, strictly requiring Tier-1 MT5 validation."),
    ], columns=["Key", "VerifiedValue"])

    # Tier-1 vs Tier-2 Governance Separation Sheet
    prior_screen_path = PRIOR_DIR / "phase_4_2_filter_screen.csv"
    tier_df = pd.read_csv(prior_screen_path) if prior_screen_path.exists() else pd.DataFrame()
    tier_df["GovernanceNote"] = "Tier-2 offline subset screen only (prior branch fed2f231e6) — NOT a Tier-1 MT5 backtest!"

    stops_master = stops_map.merge(
        stop_sum_df.drop(columns=["Stop_SignalTime", "Stop_Direction", "Stop_FinalProfit"]),
        left_on="SetupID", right_on="Stop_SetupID", how="left",
    )

    sheets = [
        ("00_Executive_Summary", exec_df),
        ("01_Checksums_Inventory", inv_df),
        ("02_MT5_Log_Reconciliation", log_df),
        ("03_Discrepancy_Report", disc_df),
        ("04_DivCand_112M_Universe", univ_df),
        ("05_Regular_vs_Hidden", rvh_df),
        ("06_Pivot_Quality_Forensics", pq_df),
        ("07_MultiScale_CoOccurrence", ms_df),
        ("08_All_9_Families_MTF", st_df),
        ("09_Family_Ranking_OOS", fam_df),
        ("10_Gann_MTF_Analysis", gann_df),
        ("11_Stops_105_Master_Map", stops_master),
        ("12_Matched_525_Pairs", pairs_df),
        ("13_Paired_Contrasts_105v525", contrasts_df),
        ("14_Step_Prog_And_Audits", pd.concat([
            step_df.assign(AuditSection="STEP_PROGRESSION_12882"),
            r34b_aud.assign(AuditSection="R34B_COREREAD_WARMUP"),
            qc_aud.assign(AuditSection="RX_CAUSALITY_AUDIT"),
        ], ignore_index=True)),
        ("15_Tier2_Prior_Screens_Ref", tier_df),
    ]
    build_excel_workbook(sheets)
    build_markdown_reports(
        inv_df, log_df, cross_df, univ_df, rvh_df, pq_df, ms_df,
        fam_df, st_df, contrasts_df, gann_df, step_df, disc_df, prior_overlap,
    )
    build_persian_pdf_report(fam_df, contrasts_df, pq_df, step_df, disc_df, chart_paths)
    write_deliverables_manifest()
    print("[06] ALL PHASE 4.2 DELIVERABLES COMPLETE!")


if __name__ == "__main__":
    main()
