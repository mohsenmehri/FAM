#!/usr/bin/env python3
"""
FAM Phase 5.2 — Script 06:
Generate:
  1) FAM_Phase_5_2_Research_Report_FA.pdf (Institutional Persian RTL PDF, Vazirmatn TTF, per-line bidi)
  2) FAM_Phase_5_2_Research_Report_FA.md  (Full Persian Markdown companion)
  3) FAM_Phase_5_2_SHA256_Manifest.csv    (Cryptographic SHA-256 audit manifest of all Phase 5.2 deliverables)

Strictly Read-Only: zero modifications outside FAM_Phase_5_2_Research/.
Every offline filter evaluation is explicitly labeled [شبیه‌سازی ایستا — غیر MT5] and carries ZERO Live approval.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
from typing import Any, List, Tuple

import arabic_reshaper
from bidi.algorithm import get_display
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    PageBreak,
    KeepTogether,
    HRFlowable,
)

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_DIR = REPO_ROOT / "FAM_Phase_5_2_Research"
RES_DIR = OUT_DIR / "results"
CHART_DIR = OUT_DIR / "charts"
FONT_DIR = pathlib.Path("/tmp/fam_p51_fonts")

pdfmetrics.registerFont(TTFont("Vazir", str(FONT_DIR / "Vazirmatn-Regular.ttf")))
pdfmetrics.registerFont(TTFont("Vazir-Med", str(FONT_DIR / "Vazirmatn-Medium.ttf")))
pdfmetrics.registerFont(TTFont("Vazir-Semi", str(FONT_DIR / "Vazirmatn-SemiBold.ttf")))
pdfmetrics.registerFont(TTFont("Vazir-Bold", str(FONT_DIR / "Vazirmatn-Bold.ttf")))

RESHAPER = arabic_reshaper.ArabicReshaper({
    "delete_harakat": False,
    "support_ligatures": True,
})

# Institutional Color Palette
NAVY = colors.HexColor("#16324F")
SLATE_DARK = colors.HexColor("#0F172A")
SLATE_MID = colors.HexColor("#475569")
SLATE_LIGHT = colors.HexColor("#F1F5F9")
ZEBRA = colors.HexColor("#F8FAFC")
BORDER_COL = colors.HexColor("#CBD5E1")
AMBER_BG = colors.HexColor("#FFFBEB")
AMBER_BDR = colors.HexColor("#D97706")
GREEN_DARK = colors.HexColor("#065F46")
GREEN_BG = colors.HexColor("#ECFDF5")
RED_DARK = colors.HexColor("#991B1B")
RED_BG = colors.HexColor("#FEF2F2")
BLUE_DARK = colors.HexColor("#1D4ED8")
BLUE_BG = colors.HexColor("#EFF6FF")

PAGE_W, PAGE_H = A4
MARGIN_L = 13 * mm
MARGIN_R = 13 * mm
MARGIN_T = 15 * mm
MARGIN_B = 14 * mm
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R


def sanitize_glyphs(s: str) -> str:
    """Replace the 4 glyphs absent from Vazirmatn TTF (→ ↔ Δ ∩) so zero tofu boxes ever appear."""
    return (s.replace("→", " به ")
             .replace("↔", " و ")
             .replace("Δ", "اختلاف ")
             .replace("∩", " و "))


def has_rtl(s: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]", s))


def shape_line(line: str) -> str:
    line = sanitize_glyphs(line)
    if not line:
        return ""
    if not has_rtl(line):
        return line
    reshaped = RESHAPER.reshape(line)
    return get_display(reshaped, base_dir="R")


def escape_xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wrap_rtl_text(text: str, font_name: str, font_size: float, max_width_pt: float) -> str:
    out_lines: List[str] = []
    for raw_para in sanitize_glyphs(text).split("\n"):
        raw_para = raw_para.strip()
        if not raw_para:
            out_lines.append("")
            continue
        words = raw_para.split(" ")
        cur_words: List[str] = []
        for w in words:
            trial = (" ".join(cur_words + [w])) if cur_words else w
            vis_trial = shape_line(trial)
            if pdfmetrics.stringWidth(vis_trial, font_name, font_size) <= max_width_pt or not cur_words:
                cur_words.append(w)
            else:
                out_lines.append(escape_xml(shape_line(" ".join(cur_words))))
                cur_words = [w]
        if cur_words:
            out_lines.append(escape_xml(shape_line(" ".join(cur_words))))
    return "<br/>".join(out_lines)


def fmt_usd(v: float, dec: int = 2, show_plus: bool = True) -> str:
    if pd.isna(v):
        return "N/A"
    if v > 0 and show_plus:
        return f"+${v:,.{dec}f}"
    if v < 0:
        return f"-${abs(v):,.{dec}f}"
    return f"${abs(v):,.{dec}f}"


def fa_p(text: str, style: ParagraphStyle, width_pt: float = CONTENT_W) -> Paragraph:
    eff_w = max(25.0, (width_pt - style.leftIndent - style.rightIndent) * 0.90)
    return Paragraph(wrap_rtl_text(text, style.fontName, style.fontSize, eff_w), style)


def fa_cell(text: Any, style: ParagraphStyle, col_width_pt: float) -> Paragraph:
    s = "" if (text is None or (isinstance(text, float) and np.isnan(text))) else str(text)
    eff_w = max(14.0, (col_width_pt - 6.0) * 0.91)
    return Paragraph(wrap_rtl_text(s, style.fontName, style.fontSize, eff_w), style)


# Styles
ST_H1 = ParagraphStyle("H1", fontName="Vazir-Bold", fontSize=13.0, leading=19.0, textColor=NAVY, alignment=TA_RIGHT, spaceBefore=5, spaceAfter=3)
ST_H2 = ParagraphStyle("H2", fontName="Vazir-Semi", fontSize=10.2, leading=15.0, textColor=NAVY, alignment=TA_RIGHT, spaceBefore=5, spaceAfter=2.5)
ST_BODY = ParagraphStyle("BODY", fontName="Vazir", fontSize=8.4, leading=13.5, textColor=SLATE_DARK, alignment=TA_RIGHT, spaceAfter=3.2)
ST_BUL = ParagraphStyle("BUL", fontName="Vazir", fontSize=8.2, leading=13.0, textColor=SLATE_DARK, alignment=TA_RIGHT, rightIndent=5, spaceAfter=2.4)
ST_NOTE = ParagraphStyle("NOTE", fontName="Vazir-Med", fontSize=7.7, leading=12.0, textColor=SLATE_MID, alignment=TA_RIGHT, spaceAfter=2.5)
ST_CAP = ParagraphStyle("CAP", fontName="Vazir-Med", fontSize=7.5, leading=11.0, textColor=SLATE_MID, alignment=TA_CENTER, spaceBefore=2, spaceAfter=4)
ST_TH = ParagraphStyle("TH", fontName="Vazir-Bold", fontSize=7.1, leading=9.8, textColor=colors.white, alignment=TA_CENTER)
ST_TD = ParagraphStyle("TD", fontName="Vazir", fontSize=6.9, leading=9.5, textColor=SLATE_DARK, alignment=TA_CENTER)
ST_TD_R = ParagraphStyle("TD_R", fontName="Vazir", fontSize=6.9, leading=9.5, textColor=SLATE_DARK, alignment=TA_RIGHT)
ST_TD_B = ParagraphStyle("TD_B", fontName="Vazir-Bold", fontSize=6.9, leading=9.5, textColor=SLATE_DARK, alignment=TA_CENTER)
ST_BANNER_T = ParagraphStyle("BT", fontName="Vazir-Bold", fontSize=15.0, leading=22.0, textColor=colors.white, alignment=TA_RIGHT)
ST_BANNER_S = ParagraphStyle("BS", fontName="Vazir-Med", fontSize=8.6, leading=13.5, textColor=colors.HexColor("#DBEAFE"), alignment=TA_RIGHT)


def make_callout(title: str, body: str, bg=AMBER_BG, bdr=AMBER_BDR, title_col=NAVY) -> Table:
    st_t = ParagraphStyle("CT", fontName="Vazir-Bold", fontSize=8.6, leading=13.0, textColor=title_col, alignment=TA_RIGHT, spaceAfter=2)
    st_b = ParagraphStyle("CB", fontName="Vazir", fontSize=8.0, leading=12.6, textColor=SLATE_DARK, alignment=TA_RIGHT)
    w = CONTENT_W - 14
    tbl = Table([[fa_p(title, st_t, w)], [fa_p(body, st_b, w)]], colWidths=[CONTENT_W])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.7, bdr),
        ("LINEAFTER", (0, 0), (0, -1), 3.0, bdr),
        ("TOPPADDING", (0, 0), (-1, 0), 5),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 5),
        ("TOPPADDING", (0, 1), (-1, 1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return tbl


def make_rtl_table(headers_rtl: List[str], rows_rtl: List[List[Any]], widths_mm: List[float],
                   right_align_cols: List[int] = None, highlight_rows: List[Tuple[int, Any]] = None) -> Table:
    """
    Build an RTL visual table: columns are ordered LEFT-TO-RIGHT in ReportLab,
    so we reverse headers, widths, and each row so logical Column 0 sits on the RIGHT edge!
    """
    right_align_cols = right_align_cols or []
    ncols = len(headers_rtl)
    col_w_pt = [w * mm for w in widths_mm][::-1]
    scale = CONTENT_W / sum(col_w_pt)
    col_w_pt = [w * scale for w in col_w_pt]

    rev_hdr = headers_rtl[::-1]
    data = [[fa_cell(h, ST_TH, w) for h, w in zip(rev_hdr, col_w_pt)]]
    for r in rows_rtl:
        rev_r = r[::-1]
        row_cells = []
        for idx_vis, (val, w) in enumerate(zip(rev_r, col_w_pt)):
            orig_idx = ncols - 1 - idx_vis
            st = ST_TD_R if orig_idx in right_align_cols else ST_TD
            row_cells.append(fa_cell(val, st, w))
        data.append(row_cells)

    tbl = Table(data, colWidths=col_w_pt, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.35, BORDER_COL),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.0),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for r_i in range(1, len(data)):
        if r_i % 2 == 0:
            cmds.append(("BACKGROUND", (0, r_i), (-1, r_i), ZEBRA))
    if highlight_rows:
        for r_idx_1based, bg_c in highlight_rows:
            if 1 <= r_idx_1based < len(data):
                cmds.append(("BACKGROUND", (0, r_idx_1based), (-1, r_idx_1based), bg_c))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def make_chart(filename: str, caption: str, max_h_mm: float = 82.0) -> KeepTogether:
    p = CHART_DIR / filename
    from PIL import Image as PILImage
    with PILImage.open(p) as im:
        iw, ih = im.size
    aspect = ih / iw
    w_pt = CONTENT_W
    h_pt = w_pt * aspect
    if h_pt > max_h_mm * mm:
        h_pt = max_h_mm * mm
        w_pt = h_pt / aspect
    img = Image(str(p), width=w_pt, height=h_pt)
    img.hAlign = "CENTER"
    return KeepTogether([img, fa_p(caption, ST_CAP, CONTENT_W)])


def draw_header_footer(canvas, doc):
    canvas.saveState()
    page_num = canvas.getPageNumber()
    # Top rule & subtle header on pages >= 2
    if page_num > 1:
        canvas.setStrokeColor(BORDER_COL)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN_L, PAGE_H - 11.5 * mm, PAGE_W - MARGIN_R, PAGE_H - 11.5 * mm)
        canvas.setFont("Vazir-Med", 7.3)
        canvas.setFillColor(SLATE_MID)
        hdr_r = shape_line("پژوهش مستقل فاز 5.2 FAM — بهسازی ساختاری T01 و واکاوی شکست T05 (فقط خواندنی — بدون مجوز Live)")
        canvas.drawRightString(PAGE_W - MARGIN_R, PAGE_H - 9.8 * mm, hdr_r)
        canvas.drawString(MARGIN_L, PAGE_H - 9.8 * mm, "FAM Phase 5.2 Read-Only Research | XAUUSD M1")
    # Footer
    canvas.setStrokeColor(BORDER_COL)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN_L, 10.5 * mm, PAGE_W - MARGIN_R, 10.5 * mm)
    canvas.setFont("Vazir", 7.2)
    canvas.setFillColor(SLATE_MID)
    ftr_r = shape_line("مبنا: خروجی واقعی MT5 فاز 5.1 (T00/T02/T01/T05) | آزمون‌های فیلتر = شبیه‌سازی ایستا (غیر MT5)")
    canvas.drawRightString(PAGE_W - MARGIN_R, 7.2 * mm, ftr_r)
    canvas.drawString(MARGIN_L, 7.2 * mm, f"Page {page_num}")
    canvas.restoreState()


def load_all_data():
    d = {}
    d["stat"] = pd.read_csv(OUT_DIR / "FAM_Phase_5_2_Statistical_Correction.csv")
    d["erratum"] = pd.read_csv(RES_DIR / "01_phase51_erratum_table.csv")
    d["tax"] = pd.read_csv(RES_DIR / "01_signalid_paired_taxonomy.csv")
    d["acf"] = pd.read_csv(RES_DIR / "01_autocorrelation_and_dependence.csv")
    d["single_ci"] = pd.read_csv(RES_DIR / "01_single_run_mbb_cis.csv")
    d["t01_bins"] = pd.read_csv(RES_DIR / "02_t01_rsi_slope_bins.csv")
    d["t01_6tf"] = pd.read_csv(RES_DIR / "02_t01_rsi_6tf_audit.csv")
    d["t01_piv"] = pd.read_csv(RES_DIR / "02_t01_pivot_geometry_strata.csv")
    d["t01_atr"] = pd.read_csv(RES_DIR / "02_t01_atr_strata.csv")
    d["t01_s45"] = pd.read_csv(RES_DIR / "02_t01_step4_step5_anatomy.csv")
    d["t01_rej"] = pd.read_csv(RES_DIR / "02_t01_rejected_healthy_cohorts.csv")
    d["t01_adm"] = pd.read_csv(RES_DIR / "02_t01_admitted_losing_cohorts.csv")
    d["g_ind"] = pd.read_csv(RES_DIR / "03_gann_independent_4runs.csv")
    d["g_nl"] = pd.read_csv(RES_DIR / "03_rsi_gann_nonlinear_interaction.csv")
    d["g_dir"] = pd.read_csv(RES_DIR / "03_gann_buy_vs_sell_skew.csv")
    d["g_6tf"] = pd.read_csv(RES_DIR / "03_gann_6tf_complete_audit.csv")
    d["g_role"] = pd.read_csv(RES_DIR / "03_gann_role_entry_vs_confirmation.csv")
    d["g_bias"] = pd.read_csv(RES_DIR / "03_gann_secular_bull_bias_by_era.csv")
    d["exp"] = pd.read_csv(OUT_DIR / "FAM_Phase_5_2_Filter_Experiments.csv")
    d["wf"] = pd.read_csv(OUT_DIR / "FAM_Phase_5_2_WalkForward.csv")
    d["sens"] = pd.read_csv(RES_DIR / "04_threshold_sensitivity.csv")
    d["sp"] = pd.read_csv(RES_DIR / "04_subperiod_matrix.csv")
    d["rej_reg"] = pd.read_csv(RES_DIR / "04_rejected_hypotheses_register.csv")
    d["ann"] = pd.read_csv(RES_DIR / "04_annual_performance_all_hypotheses.csv")
    with open(RES_DIR / "03_rsi_gann_logit_interaction.json") as f:
        d["g_sum"] = json.load(f)
    with open(RES_DIR / "04_overfitting_control_summary.json") as f:
        d["exp_sum"] = json.load(f)
    return d


def build_pdf(d):
    pdf_path = OUT_DIR / "FAM_Phase_5_2_Research_Report_FA.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=MARGIN_L,
        rightMargin=MARGIN_R,
        topMargin=MARGIN_T,
        bottomMargin=MARGIN_B,
        title="FAM Phase 5.2 Research Report (FA)",
        author="FAM Phase 5.2 Independent Read-Only Research",
    )
    story: List[Any] = []

    # =====================================================================
    # PAGE 1: COVER BANNER, GOVERNANCE & EXECUTIVE VERDICT
    # =====================================================================
    banner_tbl = Table(
        [
            [fa_p("گزارش جامع پژوهش مستقل فاز 5.2 سیستم FAM", ST_BANNER_T, CONTENT_W - 16)],
            [fa_p("اصلاح استنباط آماری فاز 5.1، تشریح ساختاری عمیق T01 (اولویت اول)، واکاوی ریشه‌ای شکست گن در T05 و کنترل سخت‌گیرانه بیش‌برازش", ST_BANNER_S, CONTENT_W - 16)],
            [fa_p("دامنه: XAUUSD M1 | دوره واقعی MT5: 2014.01.01 تا 2026.08.20 (152 ماه) | حالت: کاملاً خواندنی (Read-Only) | بدون مجوز معاملات زنده (Live)", ST_BANNER_S, CONTENT_W - 16)],
        ],
        colWidths=[CONTENT_W],
    )
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(banner_tbl)
    story.append(Spacer(1, 5))

    story.append(make_callout(
        "حکم حاکمیتی و مرزهای سخت‌گیرانه فاز 5.2 (الزامات غیرقابل عدول)",
        "1) هیچ نسخه‌ای (نه T01 و نه هیچ کاندیدای فیلتری فاز 5.2) برای معاملات زنده (Live) تأیید نمی‌شود؛ بازه اطمینان 95 درصد Profit Factor واقعی T01 در بوت‌استرپ بلوکی 6 ماهه برابر [0.831, 1.745] است و عدد 1.0 را در بر می‌گیرد.\n"
        "2) تمامی آزمایش‌های فیلتر در بخش‌های 4 و 5 «شبیه‌سازی ایستا بر زیرمجموعه معاملات T01» هستند و به هیچ عنوان نتیجه واقعی MT5 محسوب نمی‌شوند؛ در اجرای واقعی MT5 تله هم‌زمانی (Concurrency-Freed Trap) می‌تواند بخشی یا تمام سود ایستا را مستهلک کند.\n"
        "3) هیچ آستانه‌ای برای بهتر شدن نتیجه تاریخی انتخاب نشده است؛ 24 فرضیه از پیش تعریف‌شده با منطق دامنه‌ای و Walk-Forward تودرتو (Nested WF) بدون هیچ نشت داده از سال 2026 آزمون شدند و 20 فرضیه به‌صورت شفاف رد (REJECTED) گردیدند.\n"
        "4) این پژوهش کاملاً Read-Only است: صفر تغییر در شاخه main، فایل‌های EA/MQ5، فایل‌های .set و کل پوشه فاز 5.1 اعمال شده است.",
        bg=RED_BG, bdr=RED_DARK, title_col=RED_DARK,
    ))
    story.append(Spacer(1, 5))

    story.append(fa_p("خلاصه مدیریتی پنج بخش پژوهش فاز 5.2", ST_H1))
    exec_bullets = [
        "بخش 1 (اصلاح آماری): آزمون‌های Fisher/Holm در فاز 5.1 به دلیل هم‌پوشانی 93.9 تا 98.4 درصدی SignalIDها و خودهمبستگی ماهانه استاپ‌ها (T00 Q12 p<1e-6؛ ATR Lag-1=0.878) نامعتبر بودند. با Paired Moving Block Bootstrap (L=3, 6, 12 ماه، B=10,000) ثابت شد هر سه فیلتر (T01, T02, T05) نرخ استاپ، امیدریاضی و PF را نسبت به T00 به‌طور معنادار بهبود می‌دهند (Holm p=0.0012 تا 0.0496)، اما تفاوت بین خود فیلترها (T01 در برابر T02 یا T05) به هیچ وجه معنادار نیست (p=0.47 تا 0.85؛ Holm=1.00).",
        "بخش 2 (تشریح T01 — اولویت اول): رابطه RSI_M5_Slope5 در T01 یکنواخت نیست بلکه Uشکل است: ناحیه افراطی (<= -3.50) بازنده (-$342)، ناحیه طلایی (-2.50 تا -2.00) ستون سودآوری (Dev PF=3.65؛ سود +$1,174) و ناحیه مرزی (-1.60 تا -1.3185) خون‌ریزی‌کننده (Dev -$385) است. دو حفره اصلی ورود استاپ به T01 شناسایی شد: (الف) 6 تایم‌فریم همزمان علیه جهت DI (DI_AgainstCount==6 شامل 13 از 25 استاپ کل T01 و زیان -$800) و (ب) ناحیه مرزی RSI بدون تایید Gann M15 (7 از 8 استاپ ناحیه مرزی و زیان -$785).",
        "بخش 3 (واکاوی شکست T05 و کشف ریشه کدی در MQL5): علاوه بر «یارانه معیوب B3» که در ناحیه (-0.76 تا +0.16) زیان -$2,975 وارد کرد، بررسی صرفاً خواندنی کد FAM_Research_5_0_Fix1.mq5 (خطوط 54884 تا 54897) یک باگ نامتقارن الگوریتمی در GannComputeFanForRates کشف کرد: روند نزولی تنها با 15 درصد برگشت صعودی به BULL تغییر می‌کند، اما روند صعودی نیازمند 50 درصد اصلاح برای BEAR است! نتیجه: سوگیری صعودی دائمی 80.5 تا 86.4 درصدی در هر 6 تایم‌فریم، تبدیل شدن T05 به 67.3% BUY و سقوط تک‌سلولی BUY & Gann=1 با زیان -$1,265 (در حالی که 3 سلول دیگر T05 همگی سودده بودند!).",
        "بخش‌های 4 و 5 (طراحی فرضیه و کنترل بیش‌برازش): از 24 فرضیه از پیش تعریف‌شده در 5 خانواده (H1 ساختار بازار، H2 ATR نرمال‌شده، H3 فضای حرکت مخالف، H4 گن شرطی و H5 ترکیب DI+EMA200)، دقیقاً 20 فرضیه در 6 گیت سخت‌گیرانه رد شدند (از جمله H1، H2، H3 و گن اجباری). تنها دو کاندیدای ساختاری اصلی — H5a (DI_AgainstCount <= 5) با تعادل کامل 49.3% BUY و H4a (تایید شرطی Gann M15 فقط در ناحیه مرزی RSI > -1.60) با حفظ 86.6% معاملات — در Nested Walk-Forward (2019–2025) و 2026 قرنطینه‌شده پیروز شدند؛ اما p-value بوت‌استرپ زوجی آن‌ها مقابل T01 هنوز >0.05 است (0.212 و 0.164) و صرفاً واجد شرایط «آزمون واقعی بعدی در MT5» هستند، نه Live.",
    ]
    for b in exec_bullets:
        story.append(fa_p("• " + b, ST_BUL))

    story.append(Spacer(1, 3))
    story.append(fa_p("جدول 1 — کارنامه مرجع واقعی MT5 (فاز 5.1) در کنار دو کاندیدای برتر شبیه‌سازی ایستا (فاز 5.2)", ST_H2))
    t1_hdr = ["نسخه / فرضیه", "نوع داده", "تعداد (14-25)", "نرخ استاپ", "سود 14-25", "PF 14-25", "سود Ex-Top10", "قرنطینه 2026", "حکم"]
    t1_rows = [
        ["T00 (Baseline)", "واقعی MT5", "6,249", "1.872%", "-$11,648", "0.684", "—", "+$979", "مرجع بدون فیلتر"],
        ["T02 (RSI<=-0.76)", "واقعی MT5", "3,315", "1.207%", "-$292", "0.978", "—", "+$1,130", "فیلتر میانی"],
        ["T05 (RSI+Gann B3)", "واقعی MT5", "3,234", "1.175%", "-$684", "0.949", "—", "+$459", "رد (سوگیری BUY)"],
        ["T01 (Control H0)", "واقعی MT5", "2,014", "1.043%", "+$364", "1.054", "-$109", "+$1,082", "معیار پژوهش (غیر Live)"],
        ["H5a (DI<=5)", "شبیه‌سازی ایستا*", "1,426 (70.8%)", "0.701%", "+$1,193", "1.371", "+$849", "+$1,053", "کاندید #1 تست MT5"],
        ["H4a (CondGann -1.6)", "شبیه‌سازی ایستا*", "1,745 (86.6%)", "0.860%", "+$1,163", "1.237", "+$733", "+$1,069", "کاندید #2 تست MT5"],
    ]
    story.append(make_rtl_table(
        t1_hdr, t1_rows, [31, 21, 20, 15, 17, 14, 17, 17, 30],
        right_align_cols=[0, 8],
        highlight_rows=[(4, BLUE_BG), (5, GREEN_BG), (6, GREEN_BG)],
    ))
    story.append(fa_p("* هشدار حیاتی: ردیف‌های H5a و H4a صرفاً زیرمجموعه ایستا روی دیتاست T01 هستند (نه اجرای MT5). در H5a تعداد 97 سیگنال و در H4a تعداد 39 سیگنال مهارشده هم‌زمانی (Concurrency-Bypassed) آزاد می‌شوند که فقط با اجرای واقعی MT5 قابل ارزیابی‌اند.", ST_NOTE))

    # =====================================================================
    # PAGES 2-3: PART 1 — STATISTICAL CORRECTION AUDIT
    # =====================================================================
    story.append(PageBreak())
    story.append(fa_p("بخش 1 — ممیزی و اصلاح استنباط آماری فاز 5.1 (بدون تغییر فایل‌های قبلی)", ST_H1))
    story.append(fa_p(
        "در فاز 5.1 برای مقایسه نرخ استاپ بین 4 اجرای واقعی MT5 از آزمون دقیق فیشر (Fisher Exact Test) دوطرفه غیرجفتی با اصلاح 6تایی هولم (Holm) استفاده شده بود که منجر به رد معناداری تمام 6 زوج (Holm p = 0.132 تا 1.000) شد. ممیزی مستقل فاز 5.2 نشان می‌دهد این آزمون دچار سه نقض ساختاری بنیادین بود: (1) هم‌پوشانی 93.86% تا 98.42% معاملات مشترک (با 0 اختلاف نتیجه بین اجراها در 100% سیگنال‌های مشترک!) و همبستگی تابع نفوذ 0.360 تا 0.716؛ (2) وجود 107 تا 190 معامله آزادشده از صف هم‌زمانی (Concurrency-Freed) با نرخ استاپ 3.24 تا 5.08 برابر معاملات مشترک؛ و (3) خودهمبستگی زمانی شدید ماهانه در 152 ماه تقویمی (Ljung-Box Q12 برای استاپ‌های T00 با p<1e-6 و برای ATR ماهانه با Lag-1 = 0.8783 و Q12=527.0).",
        ST_BODY,
    ))

    story.append(fa_p("جدول 2 — اصلاحیه غیرمخرب ادعاهای آماری فاز 5.1 (Erratum Addendum)", ST_H2))
    err_hdr = ["بخش در فاز 5.1", "ادعا / روش قبلی", "نقص آماری کشف‌شده در فاز 5.2", "استنباط اصلاح‌شده (Paired MBB L=6m)"]
    err_rows = [
        ["نرخ استاپ vs T00", "Fisher غیرجفتی + Holm6 (p=0.13-0.14، رد شد)", "فرض استقلال نقض شد (94-97% مشترک، r=0.36-0.72)", "هر 3 فیلتر معنادارند (Holm: T01=0.0018، T02=0.0012، T05=0.0098)"],
        ["تفاوت بین فیلترها", "رتبه‌بندی T01 > T02 > T05 بدون آزمون بلوکی", "تست‌های پسینی (Exploratory) و هم‌پوشانی 98.4% T01/T02", "هیچ تفاوت معناداری میان T01، T02 و T05 نیست (p=0.47-0.85، Holm=1.0)"],
        ["بوت‌استرپ ماهانه", "بلوک 1 ماهه مستقل (IID Monthly)", "خودهمبستگی استاپ‌ها (Q12 p=0.001-0.013) و ATR (Lag1=0.88)", "MBB با L=3,6,12m: بازه 95% PF برای T01=[0.83,1.75] (شامل 1.0!)"],
        ["مقایسه T05 vs T02", "آزمون فیشر p=0.916 بدون تفکیک سیگنال", "نادیده‌گرفتن 1,004 معامله اختصاصی T05 و 1,082 اختصاصی T02", "در سیگنال‌های غیرمشترک، نرخ استاپ یکسان اما امیدریاضی T05 بدتر است (NS)"],
    ]
    story.append(make_rtl_table(err_hdr, err_rows, [28, 42, 54, 58], right_align_cols=[0, 1, 2, 3]))
    story.append(Spacer(1, 4))

    story.append(fa_p("جدول 3 — نتایج آزمون جفتی Paired Moving Block Bootstrap (B=10,000؛ L=3, 6, 12 ماه) با تفکیک تاییدی و اکتشافی", ST_H2))
    st_df = d["stat"]
    mbb_hdr = ["مقایسه", "طبقه فرضیه", "شاخص", "اختلاف A-B", "بازه 95% (L=3m)", "بازه 95% (L=6m)", "بازه 95% (L=12m)", "p (L=6)", "Holm12"]
    mbb_rows = []
    hi_mbb = []
    for idx_r, (_, r) in enumerate(st_df[st_df["Metric"].isin(["Stop_Rate_Pct", "Profit_Factor"])].iterrows(), start=1):
        tier_fa = "تاییدی" if r["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY" else "اکتشافی"
        m_fa = "نرخ استاپ%" if r["Metric"] == "Stop_Rate_Pct" else "PF"
        d_str = f"{r['Diff_A_minus_B']:+.3f}"
        ci3 = f"[{r['MBB_L3_CI95_Lo']:+.2f}, {r['MBB_L3_CI95_Hi']:+.2f}]"
        ci6 = f"[{r['MBB_L6_CI95_Lo']:+.2f}, {r['MBB_L6_CI95_Hi']:+.2f}]"
        ci12 = f"[{r['MBB_L12_CI95_Lo']:+.2f}, {r['MBB_L12_CI95_Hi']:+.2f}]"
        p6 = f"{r['MBB_L6_p_TwoSided']:.4f}"
        adj_v = r["MBB_L6_p_Holm_AllConfirmatory_m12"] if r["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY" else r["MBB_L6_p_BH_FDR_Exploratory"]
        h12 = f"{adj_v:.4f}" if pd.notna(adj_v) else "—"
        mbb_rows.append([r["Comparison"].replace("_vs_", " vs "), tier_fa, m_fa, d_str, ci3, ci6, ci12, p6, h12])
        if pd.notna(adj_v) and adj_v < 0.05:
            hi_mbb.append((idx_r, GREEN_BG))
    story.append(make_rtl_table(mbb_hdr, mbb_rows, [23, 15, 18, 15, 25, 25, 25, 16, 16], highlight_rows=hi_mbb))
    story.append(Spacer(1, 3))

    story.append(make_chart(
        "fig01_stat_correction_mbb_and_signal_taxonomy.png",
        "شکل 1 — (الف) مقایسه بازه‌های 95% بوت‌استرپ بلوکی جفتی L=1,3,6,12 ماه مقابل Fisher/Holm نامعتبر فاز 5.1؛ (ب) نرخ استاپ 3.2 تا 5.1 برابری معاملات آزادشده هم‌زمانی؛ (ج) خودهمبستگی ماهانه استاپ و ATR.",
        max_h_mm=65.0,
    ))

    story.append(PageBreak())
    story.append(fa_p("جدول 4 — طبقه‌بندی دقیق 7,637 سیگنال (SignalID) و اثر هم‌زمانی + بازه‌های اطمینان تک‌اجرایی MBB (L=6 ماه)", ST_H2))
    tax = d["tax"]
    tx_hdr = ["زوج مقایسه", "مشترک (0 اختلاف)", "هم‌پوشانی%", "فقط A (آزادشده هم‌زمانی)", "نرخ استاپ آزادشده", "نسبت ریسک آزاد/مشترک", "Paired Delta p", "Disjoint Fisher p"]
    tx_rows = []
    for _, r in tax.iterrows():
        only_a_tot = int(r["OnlyA_FilterRejInB_N"] + r["OnlyA_ConcFreedInB_N"])
        disj_p = r["Disjoint_Shared_vs_BFilterRej_Fisher_p"] if pd.notna(r["Disjoint_Shared_vs_BFilterRej_Fisher_p"]) else r["Disjoint_OnlyA_vs_OnlyB_Fisher_p"]
        tx_rows.append([
            r["Comparison"].replace("_vs_", " vs "),
            f"{int(r['Shared_Completed_N']):,} ({r['Shared_StopRate_Pct']:.2f}%)",
            f"{r['Overlap_Pct_of_A']:.1f}%",
            f"{only_a_tot:,} ({int(r['OnlyA_ConcFreedInB_N'])} آزاد)",
            f"{r['OnlyA_ConcFreedInB_SR_Pct']:.2f}%",
            f"{r['ConcFreed_RiskRatio_vs_Shared']:.2f}x",
            f"{r['Paired_SignalID_Delta_p']:.5f}",
            f"{disj_p:.6f}",
        ])
    story.append(make_rtl_table(tx_hdr, tx_rows, [22, 26, 16, 29, 19, 21, 22, 23]))
    story.append(Spacer(1, 4))

    sci = d["single_ci"]
    comp_map = {"T00": 6694, "T02": 3535, "T01": 2151, "T05": 3457}
    sc_hdr = ["اجرای واقعی MT5", "تعداد کامل", "نرخ استاپ [CI 95% L=6m]", "امیدریاضی [CI 95% L=6m]", "PF واقعی [CI 95% L=6m]", "احتمال PF>1 (L=6m)", "احتمال PF>1 (L=12m)"]
    sc_rows = []
    for run_c in ["T00", "T02", "T01", "T05"]:
        r_sr = sci[(sci["Run"] == run_c) & (sci["Metric"] == "Stop_Rate_Pct")].iloc[0]
        r_ex = sci[(sci["Run"] == run_c) & (sci["Metric"] == "Expectancy_USD")].iloc[0]
        r_pf = sci[(sci["Run"] == run_c) & (sci["Metric"] == "Profit_Factor")].iloc[0]
        sc_rows.append([
            run_c, f"{comp_map[run_c]:,}",
            f"{r_sr['Observed']:.2f}% [{r_sr['MBB_L6_CI95_Lo']:.2f}, {r_sr['MBB_L6_CI95_Hi']:.2f}]",
            f"{fmt_usd(r_ex['Observed'])} [{r_ex['MBB_L6_CI95_Lo']:+.2f}, {r_ex['MBB_L6_CI95_Hi']:+.2f}]",
            f"{r_pf['Observed']:.3f} [{r_pf['MBB_L6_CI95_Lo']:.3f}, {r_pf['MBB_L6_CI95_Hi']:.3f}]",
            f"{r_pf['MBB_L6_Prob_GT_1']*100:.1f}%",
            f"{r_pf['MBB_L12_Prob_GT_1']*100:.1f}%",
        ])
    story.append(make_rtl_table(sc_hdr, sc_rows, [21, 16, 33, 36, 36, 20, 20], highlight_rows=[(3, BLUE_BG)]))
    story.append(Spacer(1, 5))

    story.append(fa_p("جدول 4-ب — آزمون خودهمبستگی ماهانه (152 ماه تقویمی، Ljung-Box Q12) دلیل الزام به بلوک‌های 3، 6 و 12 ماهه", ST_H2))
    acf = d["acf"]
    acf_pick = acf[acf["Monthly_Series"].isin(["Stops", "MeanATR", "NetPnL"]) & acf["Run"].isin(["T00", "T01", "T02", "T05"])]
    acf_pick = acf_pick[~((acf_pick["Run"].isin(["T02", "T05"])) & (acf_pick["Monthly_Series"] == "MeanATR"))]
    ac_hdr = ["اجرا", "سری ماهانه", "ACF Lag-1", "ACF Lag-3", "ACF Lag-6", "ACF Lag-12", "آماره Q12", "p-value (Q12)"]
    ac_rows = []
    ac_hi = []
    for i_r, (_, r) in enumerate(acf_pick.iterrows(), start=1):
        ac_rows.append([
            r["Run"], r["Monthly_Series"],
            f"{r['ACF_Lag1']:+.3f}", f"{r['ACF_Lag3']:+.3f}", f"{r['ACF_Lag6']:+.3f}", f"{r['ACF_Lag12']:+.3f}",
            f"{r['LjungBox_Q12']:.2f}", f"{r['LjungBox_p12']:.5f}",
        ])
        if r["LjungBox_p12"] < 0.05:
            ac_hi.append((i_r, AMBER_BG))
    story.append(make_rtl_table(ac_hdr, ac_rows, [18, 28, 22, 22, 22, 22, 22, 26], highlight_rows=ac_hi))
    story.append(Spacer(1, 5))
    story.append(make_callout(
        "نتیجه کلیدی بخش 1 برای مدیریت ریسک",
        "اگرچه T01، T02 و T05 با اطمینان آماری بالا (Holm p < 0.01) جلوی خون‌ریزی ساختاری T00 را می‌گیرند، اما هیچ‌یک از سه فیلتر هنوز سودآوری مطلق معنادار بالای سربه‌سر (PF > 1.0) را در آزمون بلوکی 6 و 12 ماهه اثبات نکرده‌اند: احتمال PF > 1 برای T01 برابر 83.6% (بازه [0.831, 1.745])، برای T02 برابر 68.6% و برای T05 تنها 46.3% است. به علاوه معاملات آزادشده هم‌زمانی 3.24 تا 5.08 برابر پرریسک‌تر از معاملات مشترک‌اند که هشدار اکید علیه تکیه بر شبیه‌سازی ایستا محسوب می‌شود.",
        bg=BLUE_BG, bdr=BLUE_DARK, title_col=NAVY,
    ))

    # =====================================================================
    # PAGES 4-6: PART 2 — T01 DEEP DISSECTION (PRIORITY #1)
    # =====================================================================
    story.append(PageBreak())
    story.append(fa_p("بخش 2 — تشریح عمیق ساختاری T01 (اولویت اول پژوهش)", ST_H1))
    story.append(fa_p(
        "در اجرای واقعی MT5، نسخه T01 (آستانه جهت‌دار RSI_M5_Slope5 <= -1.3185) دارای 2,151 معامله کامل (25 استاپ، نرخ 1.162%، سود +$1,446.87، PF=1.183) است؛ اما تفکیک زمانی نشان می‌دهد 74.8% سود کل در 8 ماه سال 2026 (+$1,082.41 از 137 معامله) رخ داده و در 12 سال توسعه (2014–2025) سود خالص تنها +$364.46 (2,014 معامله، 21 استاپ، PF=1.054) بوده است. بنابراین تمام کالبدشکافی T01 به‌طور همزمان روی «12 سال توسعه (2014–2025)» و «کل 13 سال» انجام شده تا هیچ کشفی اسیر جهش ATR سال 2026 نشود.",
        ST_BODY,
    ))

    story.append(fa_p("2.1 و 2.2 — توزیع Uشکل RSI_M5_Slope5 در TP در برابر STOP و رفتار RSI در هر 6 تایم‌فریم", ST_H2))
    sb = d["t01_bins"]
    t1b = sb[sb["Group"] == "Real_MT5_T01"]
    b_hdr = ["ناحیه RSI_M5_Slope5 در T01", "تعداد کل", "استاپ (کل)", "نرخ استاپ", "سود 14-25", "PF 14-25", "سود کل", "PF کل", "نقش ساختاری"]
    b_roles = ["تله سقوط افراطی (زیان‌ده)", "مومنتوم عمیق (نوسانی)", "نقطه طلایی T01 (ستون سود!)", "میانه پایدار", "ناحیه مرزی (خون‌ریزی Dev)"]
    b_rows = []
    for (_, r), role in zip(t1b.iterrows(), b_roles):
        b_rows.append([
            r["Cohort"], f"{int(r['Full_N']):,}", str(int(r["Full_Stops"])),
            f"{r['Full_StopRate_Pct']:.2f}%", fmt_usd(r["Dev14_25_Net_USD"], 0), f"{r['Dev14_25_PF']:.2f}",
            fmt_usd(r["Full_Net_USD"], 0), f"{r['Full_PF']:.2f}", role,
        ])
    story.append(make_rtl_table(b_hdr, b_rows, [31, 14, 14, 16, 17, 15, 17, 14, 38], right_align_cols=[0, 8], highlight_rows=[(3, GREEN_BG), (1, RED_BG), (5, RED_BG)]))
    story.append(Spacer(1, 3))

    story.append(fa_p(
        "یافته 6 تایم‌فریم RSI (M1 تا H4): پس از هم‌جهت‌سازی علامتی (Dir_RSISlope5 و Dir_RSI_Extremity)، در داخل T01 دیگر شیب M5 تفکیک‌کننده استاپ نیست (AUC=0.513، p=0.82)، بلکه (1) شدت اشباع RSI در تایم‌فریم‌های بالاتر M15 (AUC=0.634، p=0.021)، M30 (AUC=0.630، p=0.025) و H1 (AUC=0.613، p=0.051) به‌طور معنادار ریسک استاپ را بالا می‌برد (ورود علیه یک روند اشباع‌شده HTF!)، و (2) شیب هم‌جهت M30_RSISlope5 به‌طور معنادار محافظ است (AUC=0.369، p=0.024؛ وقتی M30 شروع به چرخش به نفع ما کرده، ریسک استاپ سقوط می‌کند).",
        ST_BODY,
    ))
    story.append(make_chart(
        "fig02_t01_rsi_6tf_and_slope_distribution.png",
        "شکل 2 — (الف) الگوی Uشکل غیرخطی RSI_M5_Slope5 درون T01 (نقطه طلایی -2.5 تا -2.0 در برابر سقوط <=-3.5 و حفره مرزی >-1.6)؛ (ب) نقشه حرارتی ROC-AUC استاپ در 6 تایم‌فریم RSI.",
        max_h_mm=66.0,
    ))

    story.append(PageBreak())
    story.append(fa_p("2.3، 2.4 و 2.5 — کیفیت پیوت، هندسه واگرایی، ATR نرمال‌شده و فیزیک ورود به پله‌های 4 و 5", ST_H2))
    piv_bullets = [
        "کیفیت پیوت و هندسه واگرایی (2.3): در کل 2,151 معامله T01، قوی‌ترین تفکیک‌کننده واگرایی RX، شیب قیمت واگرایی DivPriceSlope است (میانه STOP برابر 1.71 در برابر TP برابر 0.90؛ AUC=0.665، p=0.0045). در تطبیق با جدول DivergenceCandidates (نرخ تطبیق 71.9% در T01)، پیوت‌های مقیاس MAJOR (990 معامله) با تنها 6 استاپ (0.61%) سود +$2,284.87 (PF=2.212؛ Dev +$1,611) ساختند، در حالی که سیگنال‌های Unmatched (605 معامله، 1.82% استاپ) زیان -$483.04 (Dev -$1,073) و MID_MAJOR زیان -$247.19 تولید کردند. نکته احتیاطی: عدم تطبیق 28.1% ممکن است بازتاب ساختار لاگ‌گیری باشد و قبل از هر کدنویسی باید در MQL5 بررسی شود.",
        "ATR نرمال‌شده و فواصل پیوت (2.4): ATR مطلق (M1_ATR, M5_ATR) به‌شدت تحت تاثیر رشد 4.5 برابری قیمت طلا (1,100 به 5,200 دلار) است و فیلتر کردن روی ATR خام از نظر فیزیکی نامعتبر است. در شاخص‌های بی‌مقیاس (Scale-Invariant)، فشردگی نوسان M1_ATRRegime < 0.80 در 12 سال توسعه زیان -$625.88 (PF=0.517؛ کل -$299) و بازه عادی [0.80, 1.20) سود +$1,087.12 (Dev PF=1.42) داشت؛ همچنین کاهش فضای حرکت مخالف (RoomAgainstATR_H4 < 2 و H1 < 2) به زیان در 12 سال توسعه منجر شد (-$423 و -$436).",
        "شرایط ورود به پله 4 و پله 5 (2.5): از 2,151 معامله T01، تعداد 1,923 معامله در پله‌های 1 تا 3 با 100% برد بسته شدند؛ 127 معامله به پله 4 رسیدند (126 برد، 1 استاپ؛ میانگین برد $16.47) و 101 معامله به پله 5 وارد شدند (77 برد با میانگین $31.69 و 24 استاپ با میانگین -$314.84!). کشف ساختاری کلیدی: «رسیدن به پله 4+» تقریباً تصادفی است (بیشترین AUC کمتر از 0.56)، اما پس از رسیدن به پله 4 و 5، عوامل انفجار به استاپ عبارت‌اند از: M5_ATR (AUC=0.674، q=0.042)، کمبود فضای مخالف RoomAgainstATR_H4 (AUC=0.349، p=0.009)، مخالفت همگانی DI_AgainstCount (AUC=0.645، p=0.010)، تداوم روند مخالف در M30 (Dir_M30_RSISlope5 AUC=0.352) و نبود هم‌جهتی ساختار BOS (StructureEventDirectionMatch p=0.017).",
    ]
    for b in piv_bullets:
        story.append(fa_p("• " + b, ST_BUL))

    story.append(Spacer(1, 2))
    story.append(make_chart(
        "fig03_t01_pivot_atr_and_step45_anatomy.png",
        "شکل 3 — (الف) مقایسه محرک‌های رسیدن به پله 4+ در برابر محرک‌های انفجار به استاپ درون پله‌های 4 و 5؛ (ب) کیفیت مقیاس پیوت MAJOR مقابل Unmatched؛ (ج) رفتار شاخص بی‌مقیاس M1_ATRRegime در T01.",
        max_h_mm=65.0,
    ))

    story.append(PageBreak())
    story.append(fa_p("2.6 و 2.7 — گروه‌های سالم حذف‌شده توسط T01 در برابر گروه‌های زیان‌ده همچنان ورودی به T01", ST_H2))
    story.append(fa_p(
        "بخش 2.6 نشان می‌دهد با آنکه کل معاملات حذف‌شده توسط T01 در T00 (4,543 معامله) زیان سنگین -$13,059.35 دارند، در نوار همسایه T02 (-1.3185 تا -0.7618) چند گروه کاملاً سالم حذف شده‌اند: معاملاتی که همزمان فضای مخالف H1/H4 >= 3 ATR دارند (+$839 تا +$1,307؛ PF>2.0)، یا تایید Gann_M15 دارند (+$1,040؛ Dev PF=1.40)، یا هیچ تایم‌فریمی علیه EMA200 نیست (137 معامله با 0 استاپ!). در مقابل، بخش 2.7 ثابت می‌کند 9 جیب زیان‌ده ساختاری همچنان در هر دو بازه 2014–2025 و کل 13 سال وارد T01 واقعی می‌شوند.",
        ST_BODY,
    ))

    adm = d["t01_adm"]
    adm_lose = adm[adm["Losing_Both_Dev_And_Full"]].sort_values("Dev14_25_Net_USD")
    al_hdr = ["جیب زیان‌ده درون T01 واقعی", "تعداد کل", "استاپ (کل)", "نرخ استاپ", "سود 14-25", "PF 14-25", "سود کل", "PF کل"]
    al_rows = []
    for _, r in adm_lose.head(8).iterrows():
        al_rows.append([
            r["Cohort"].replace("T01_", ""), f"{int(r['Full_N']):,}", str(int(r["Full_Stops"])),
            f"{r['Full_StopRate_Pct']:.2f}%", fmt_usd(r["Dev14_25_Net_USD"], 0), f"{r['Dev14_25_PF']:.2f}",
            fmt_usd(r["Full_Net_USD"], 0), f"{r['Full_PF']:.2f}",
        ])
    story.append(make_rtl_table(al_hdr, al_rows, [60, 16, 16, 18, 18, 16, 18, 16], right_align_cols=[0], highlight_rows=[(1, RED_BG), (2, RED_BG)]))
    story.append(Spacer(1, 4))

    story.append(make_chart(
        "fig04_t01_rejected_healthy_vs_admitted_losing.png",
        "شکل 4 — نشت انتخاب T01: (الف) گروه‌های سالم و سودآور حذف‌شده در نوار همسایه T02؛ (ب) 9 جیب زیان‌ده ساختاری که همچنان وارد معاملات واقعی T01 می‌شوند (در صدر آن‌ها DI_AgainstCount==6 و Borderline & Gann=0).",
        max_h_mm=67.0,
    ))

    # =====================================================================
    # PAGES 7-8: PART 3 — T05 GANN FAILURE INVESTIGATION
    # =====================================================================
    story.append(PageBreak())
    story.append(fa_p("بخش 3 — کالبدشکافی کامل شکست T05 و تحلیل 6 تایم‌فریم گن (Gann)", ST_H1))

    story.append(make_callout(
        "کشف ریشه‌ای شماره 0 (بررسی صرفاً خواندنی سورس MQL5): باگ نامتقارن صعودی در الگوریتم Gann",
        "ممیزی خواندنی تابع GannComputeFanForRates در فایل FAM_Research_5_0_Fix1.mq5 (خطوط 54884 تا 54897) ریشه مهندسی یک ناهنجاری حیرت‌انگیز را آشکار کرد: در حالت AUTO TREND، وقتی روند پایه نزولی است (uB1 > dB1)، تنها یک برگشت 15 درصدی قیمت پس از 15 کندل (postLowHigh > uP1 + 0.15 * range) کافی است تا روند گن به BULL تغییر کند؛ در حالی که وقتی روند پایه صعودی است (dB1 > uB1)، برای تغییر به BEAR نیاز به شکست 50 درصدی کل دامنه (close_now < midRange) وجود دارد!\n"
        "پیامد مستقیم: شاخص گن در هر 6 تایم‌فریم در 80.5% تا 86.4% کل 13 سال — حتی در دوران رنج و نزولی 2014 تا 2018 (M15=78.65% صعودی!) — به‌طور ساختاری صعودی (BULL) قفل شده است. به همین دلیل هر قانونی که GannAligned=1 را شرط ورود کند، سیستم را به 81% تا 93% معاملات BUY منحرف می‌سازد!",
        bg=AMBER_BG, bdr=AMBER_BDR, title_col=RED_DARK,
    ))
    story.append(Spacer(1, 4))

    g_bullets = [
        "ممیزی مستقل GannAligned=1 در برابر 0 (3.1): روی کل T00، هم‌جهتی Gann_M15 نرخ استاپ را از 2.55% به 1.24% نصف می‌کند، اما همزمان میانگین سود هر TP را 31% فشرده می‌سازد ($3.51 در برابر $5.13) زیرا گن در انتهای موج‌های کشیده‌شده هم‌جهت، عمق پله‌ها و بازده بازگشت به میانگین را کم می‌کند! در T01 واقعی، Gann=1 تنها +$771 سود دارد (نرخ استاپ 0.96%، میانگین TP=$3.76) در حالی که Gann=0 سود مشابه +$676 (میانگین TP=$5.09) می‌سازد.",
        "برهم‌کنش غیرخطی RSI و Gann (3.2): رگرسیون لجستیک استاپ و OLS با خطای HC1 روی T01 تایید می‌کند برهم‌کنش RSI_M5_Slope5 × Gann_M15 از نظر آماری معنادار است (Logit STOP p=0.0359؛ OLS PnL p=0.0418). در RSI افراطی (<= -2.50)، Gann=1 زیان‌ده (-$412) و Gann=0 سودده (+$476) است؛ اما در ناحیه مرزی T01 (-1.60 تا -1.3185)، Gann=1 با نرخ استاپ 0.382% سود +$675 می‌سازد در حالی که Gann=0 با 2.353% استاپ زیان -$703 می‌دهد! فاجعه اصلی T05 در «ناحیه یارانه B3» (-0.7618 تا +0.1619) است که 954 معامله با Gann=1 و 19 استاپ، زیان ویرانگر -$2,975.32 (PF=0.520) به بار آوردند.",
        "نقش گن در رژیم‌های ATR (3.3) و جداسازی BUY از SELL (3.4): در ربع‌های پرنوسان Q3 و Q4 از ATR در T01، بخش مهمی از سود در Gann=0 ساخته می‌شود (Q4 Gann=0 برابر +$1,053 در برابر Gann=1 برابر +$428). تفکیک BUY و SELL شکست T05 را در یک سلول واحد متمرکز می‌کند: کل T05 به 67.31% BUY (2,327 در برابر 1,130) منحرف شد و کل زیان آن از یک سلول آمد: BUY & Gann_M15=1 (2,163 معامله = 62.6% کل T05، 29 استاپ، میانگین TP تنها $3.54، زیان -$1,264.58، PF=0.867)، در حالی که هر سه سلول دیگر T05 یعنی BUY&G0 (+$451)، SELL&G1 (+$259) و SELL&G0 (+$330) سودده بودند!",
    ]
    for b in g_bullets:
        story.append(fa_p("• " + b, ST_BUL))

    story.append(Spacer(1, 2))
    story.append(fa_p("جدول 5 — ممیزی کامل 6 تایم‌فریم گن (M1 تا H4) روی T01 و T00 واقعی MT5 + مقایسه نقش‌های معماری گن", ST_H2))
    t6 = d["g_6tf"]
    t6_1 = t6[t6["Run"] == "T01"]
    t6_0 = t6[t6["Run"] == "T00"].set_index("Timeframe")
    g6_hdr = ["تایم‌فریم گن", "شیوع صعودی 13ساله", "انحراف BUY در G=1", "نرخ استاپ T01 (G=1)", "نرخ استاپ T01 (G=0)", "سود T01 (G=1)", "سود T01 (G=0)", "کاهش استاپ T00"]
    g6_rows = []
    for _, r in t6_1.iterrows():
        tf = r["Timeframe"]
        r0 = t6_0.loc[tf]
        g6_rows.append([
            tf, f"{r['Bullish_Prevalence_Pct']:.1f}%", f"{r['Aligned_BUY_Pct']:.1f}%",
            f"{r['Aligned_SR_Pct']:.2f}%", f"{r['Counter_SR_Pct']:.2f}%",
            fmt_usd(r["Aligned_Net_USD"], 0), fmt_usd(r["Counter_Net_USD"], 0),
            f"{r0['Counter_SR_Pct'] - r0['Aligned_SR_Pct']:+.2f} pp",
        ])
    story.append(make_rtl_table(g6_hdr, g6_rows, [19, 25, 24, 24, 24, 21, 21, 22], highlight_rows=[(2, GREEN_BG), (3, GREEN_BG), (6, RED_BG)]))
    story.append(fa_p("یافته 6 تایم‌فریم (3.5 و 3.6): بهترین تفکیک استاپ در M5 (0.89% در برابر 1.40%)، M30 (0.94% در برابر 1.39%) و M15 (0.96% در برابر 1.35%) رخ می‌دهد؛ در H4 جهت اثر درون T01 معکوس است (G=1 استاپ 1.32% بدتر از G=0 با 1.01%!). حکم معماری: گن به عنوان فیلتر ورود مستقل (-$2,318)، افزودنی B3 (-$225) یا شرط اجباری روی T01 (+$771 با 81.7% BUY) کاملاً رد می‌شود و فقط به عنوان «متغیر تایید شرطی» در ناحیه مرزی RSI قابل آزمون است.", ST_NOTE))

    story.append(PageBreak())
    story.append(make_chart(
        "fig05_t05_gann_forensics_4panel.png",
        "شکل 5 — کالبدشکافی چهارگانه گن در فاز 5.2: (A) سطح غیرخطی RSI x Gann و حفره -$2,975 یارانه T05؛ (B) تمرکز 100% زیان T05 در سلول BUY & Gann=1؛ (C) سوگیری صعودی 80 تا 86 درصدی 6 تایم‌فریم ناشی از خطوط 54884–54897 کد؛ (D) شکست نقش ورود/اجباری در برابر تایید شرطی.",
        max_h_mm=138.0,
    ))
    story.append(Spacer(1, 4))
    story.append(fa_p("جدول 6 — مقایسه نقش‌های معماری گن: فیلتر ورود مستقل / افزودنی / اجباری در برابر تایید شرطی", ST_H2))
    rl = d["g_role"]
    rl_hdr = ["نقش معماری گن", "نوع اجرا", "تعداد (کل)", "درصد BUY", "نرخ استاپ", "سود 14-25", "PF 14-25", "سود کل", "قرنطینه 2026"]
    rl_rows = []
    role_names = {
        "R0_Control_T01_NoGann": "R0: معیار T01 (بدون گن)",
        "R1_Additive_B3_T05": "R1: افزودنی T05 (B3)",
        "R2_Standalone_Gann_M15_Entry": "R2: ورود مستقل Gann M15",
        "R3_Mandatory_AND_T01_GannM15": "R3: شرط اجباری T01 و Gann",
        "R4a_Conditional_Confirm_Borderline16": "R4a: تایید شرطی مرزی (>-1.6)",
        "R4b_Conditional_Confirm_Borderline20": "R4b: تایید شرطی مرزی (>-2.0)",
        "R5_Conditional_HTF_Veto_H1H4": "R5: وتوی تایم‌فریم بالا H1/H4",
    }
    for _, r in rl[rl["Role_Code"].isin(role_names)].iterrows():
        t_fa = "واقعی MT5" if r["Evidence_Type"] == "REAL_MT5" else "شبیه‌سازی*"
        rl_rows.append([
            role_names[r["Role_Code"]], t_fa, f"{int(r['Full_N']):,}", f"{r['Full_BUY_Pct']:.1f}%",
            f"{r['Full_SR_Pct']:.2f}%", fmt_usd(r["Dev14_25_Net_USD"], 0), f"{r['Dev14_25_PF']:.2f}",
            fmt_usd(r["Full_Net_USD"], 0), fmt_usd(r["Y2026_Net_USD"], 0),
        ])
    story.append(make_rtl_table(rl_hdr, rl_rows, [45, 18, 16, 16, 16, 17, 15, 17, 18], right_align_cols=[0], highlight_rows=[(1, BLUE_BG), (5, GREEN_BG), (2, RED_BG), (3, RED_BG), (7, RED_BG)]))

    # =====================================================================
    # PAGES 9-11: PARTS 4 & 5 — HYPOTHESIS EXPERIMENTS & OVERFITTING CONTROL
    # =====================================================================
    story.append(PageBreak())
    story.append(fa_p("بخش‌های 4 و 5 — طراحی فرضیه‌های جدید و کنترل سخت‌گیرانه بیش‌برازش", ST_H1))
    story.append(make_callout(
        "تذکر اکید شبیه‌سازی ایستا (STATIC SIMULATION ON T01 — NOT REAL MT5)",
        "کلیه 24 فرضیه در 5 خانواده (H1 ساختار بازار، H2 ATR نرمال‌شده، H3 فضای حرکت مخالف RoomAgainstATR، H4 گن شرطی و H5 ترکیب DI و EMA200) صرفاً با آستانه‌های دامنه‌ای/فیزیکی از پیش تعریف‌شده (بدون بهینه‌سازی روی تاریخچه) و تحت 6 گیت ضدبیش‌برازش روی بازه 2014–2025 آزمون شدند: (G1) بهبود همزمان نرخ استاپ، امیدریاضی و PF در Dev؛ (G2) حفظ >=60% معاملات و تعادل جهتی 38% تا 62% BUY؛ (G3) بقای سودآوری پس از حذف 10 معامله برتر (Ex-Top 10 > 0)؛ (G4) شکست دادن H0 در حداقل 2 از 3 دوره زمانی؛ (G5) پیروزی در Nested Walk-Forward تودرتو (2019–2025) بدون ریزش لبه‌ای (Cliff-Edge)؛ و (G6) عدم افت شدید در 2026 قرنطینه‌شده.",
        bg=AMBER_BG, bdr=AMBER_BDR, title_col=NAVY,
    ))
    story.append(Spacer(1, 3))

    story.append(fa_p("جدول 7 — کارنامه کلیدی فرضیه‌های از پیش تعریف‌شده [شبیه‌سازی ایستا روی T01 — غیر MT5]", ST_H2))
    exp = d["exp"].set_index("Hyp_ID")
    show_ids = [
        "H0_Control",
        "H5a_DI_NotAll6Against",
        "H4a_CondGann_Borderline16_M15",
        "H4b_CondGann_Borderline20_M15",
        "H4c_CondGann_M5Confirm_Border16",
        "H1c_Struct_TrendAgainst_LE4",
        "H1a_Struct_BOSMatch",
        "H2a_NormATR_M1Regime_GE080",
        "H3a_Room_H1_GE2",
        "H3d_Room_H4_GE3",
        "H4_Ref_Mandatory_GannM15",
        "H5b_DI_LE5_AND_H1EMA_GE_m3",
    ]
    e_hdr = ["فرضیه (Family)", "حفظ%", "BUY%", "استاپ 14-25", "سود 14-25", "PF", "Ex-Top10", "2026 قرنطینه", "p (L=6m)", "هم‌زمانی*", "نتیجه 6 گیت"]
    e_rows = []
    e_hi = []
    gate_short = {
        "G1_NoDevImprovement": "رد (عدم بهبود)",
        "G2_RetentionOrDirSkew": "رد (حجم/سوگیری)",
        "G3_FailsExTopWins": "رد (Ex-Top10)",
        "G4_SubPeriodInstability": "رد (ناپایداری)",
        "G5_NestedWFOrPerturbFail": "رد (WF/حساسیت)",
        "G6_Quarantined2026Degradation": "رد (افت 2026)",
    }
    for i_r, hid in enumerate(show_ids, start=1):
        r = exp.loc[hid]
        p_s = "—" if pd.isna(r["MBB_L6_dExp_p"]) else f"{r['MBB_L6_dExp_p']:.3f}"
        first_g = str(r["Failed_Gates"]).split(";")[0]
        dec_fa = "معیار" if hid == "H0_Control" else ("قبول 6/6 (تست MT5)" if str(r["Decision"]).startswith("PASS") else gate_short.get(first_g, "رد"))
        e_rows.append([
            hid, f"{r['Dev14_25_Retention_Pct']:.1f}%", f"{r['Dev14_25_BUY_Pct']:.1f}%",
            f"{r['Dev14_25_SR_Pct']:.2f}%", fmt_usd(r["Dev14_25_Net_USD"], 0), f"{r['Dev14_25_PF']:.2f}",
            fmt_usd(r["Dev14_25_ExTop10_Net"], 0), fmt_usd(r["Holdout_2026_Net_USD"], 0),
            p_s, str(int(r["Concurrency_Bypassed_Signals_Exposed"])), dec_fa,
        ])
        if hid == "H0_Control":
            e_hi.append((i_r, BLUE_BG))
        elif str(r["Decision"]).startswith("PASS"):
            e_hi.append((i_r, GREEN_BG))
    story.append(make_rtl_table(e_hdr, e_rows, [41, 11, 11, 14, 14, 10, 14, 15, 12, 12, 24], right_align_cols=[0, 10], highlight_rows=e_hi))
    story.append(fa_p("* ستون «هم‌زمانی» تعداد سیگنال‌های مسدودشده توسط هم‌زمانی در T01 را نشان می‌دهد که در اثر حذف معاملات این فیلتر، در MT5 واقعی آزاد خواهند شد (H4a=39 کمترین ریسک هم‌زمانی؛ H5a=97 ریسک متوسط). همچنین هیچ فرضیه‌ای به دلیل کمیاب بودن استاپ‌ها (21 استاپ در 12 سال T01) به p<0.05 نرسیده است!", ST_NOTE))
    story.append(Spacer(1, 2))

    story.append(make_chart(
        "fig06_hypothesis_experiments_and_sensitivity.png",
        "شکل 6 — [شبیه‌سازی ایستا روی T01 — غیر MT5] (الف) مقایسه 13 فرضیه کلیدی در Dev 2014–2025، Ex-Top 10 و 2026 قرنطینه‌شده؛ (ب) آزمون حساسیت آستانه: فلات هموار در H4a و H5b در برابر ریزش لبه‌ای (Cliff-Edge) در H2a (M1_ATRRegime).",
        max_h_mm=68.0,
    ))

    story.append(PageBreak())
    story.append(fa_p("Walk-Forward تودرتو (True Nested WF 2019–2025)، آزمون دوره‌های زمانی و کارنامه سالانه", ST_H2))
    story.append(fa_p(
        "در True Nested Walk-Forward با صفر نشت داده از سال 2026، برای هر سال آزمون بیرونی (2019 تا 2025)، کاندیداهای هر خانواده ابتدا روی سال‌های پیشین غربال (Inner Train) و سپس روی 2 سال پیش از سال آزمون (Inner Validation) ارزیابی شدند؛ اگر هیچ قانونی در Inner Val بهتر از H0 نبود، سیستم به‌طور خودکار به H0_Control بازگشت (Fallback) کرد. نتایج تکان‌دهنده و بسیار آموزنده بود: خانواده‌های H1 (ساختار بازار) و H2 (ATR نرمال‌شده) در 7 از 7 سال به H0 بازگشتند، خانواده H3 (فضای حرکت مخالف) با سود OOS تنها +$771 مقابل +$1,317 معیار شکست خورد، و تنها دو خانواده H5 (DI+EMA200 با سود OOS +$1,722 و نصف‌کردن استاپ‌ها از 14 به 7!) و H4 (گن شرطی با سود OOS +$1,640 و 10 استاپ) از آزمون Nested WF سربلند بیرون آمدند.",
        ST_BODY,
    ))

    wf_p = d["wf"][d["wf"]["WF_Type"] == "NESTED_POOLED_2019_2025"]
    wf_hdr = ["خانواده فرضیه (Nested WF)", "تعداد پیروزی / Fallback", "تعداد OOS", "حفظ OOS%", "استاپ OOS", "نرخ استاپ OOS", "سود OOS 19-25", "اختلاف امیدریاضی vs H0"]
    wf_rows = []
    wf_hi = []
    for i_r, (_, r) in enumerate(wf_p.iterrows(), start=1):
        wf_rows.append([
            r["Family"], r["Selected_Rule_On_InnerVal"], f"{int(r['OOS_Test_N']):,}",
            f"{r['OOS_Retention_Pct']:.1f}%", str(int(r["OOS_Test_Stops"])), f"{r['OOS_Test_SR_Pct']:.2f}%",
            fmt_usd(r["OOS_Test_Net_USD"], 0), fmt_usd(r["OOS_Delta_Exp_vs_H0"], 3),
        ])
        if r["Family"] in ("H4_ConditionalGann", "H5_DI_EMA200"):
            wf_hi.append((i_r, GREEN_BG))
        elif r["Family"] == "H3_RoomAgainstATR":
            wf_hi.append((i_r, RED_BG))
        elif r["Family"] == "H0_Control":
            wf_hi.append((i_r, BLUE_BG))
    story.append(make_rtl_table(wf_hdr, wf_rows, [34, 38, 16, 15, 15, 18, 21, 24], right_align_cols=[0, 1], highlight_rows=wf_hi))
    story.append(Spacer(1, 3))

    story.append(make_chart(
        "fig07_nested_walkforward_and_subperiods.png",
        "شکل 7 — [شبیه‌سازی ایستا روی T01 — غیر MT5] (الف) منحنی تجمعی Nested Walk-Forward بیرونی (2019–2025 بدون نشت 2026)؛ (ب) ماتریس 4 دوره زمانی (2014–2018، 2019–2022، 2023–2025 و 2026 قرنطینه‌شده).",
        max_h_mm=65.0,
    ))
    story.append(Spacer(1, 3))

    story.append(fa_p("جدول 8 — کارنامه سالانه کامل (2014 تا 2026) معیار T01 و دو کاندیدای برتر [شبیه‌سازی ایستا — غیر MT5]", ST_H2))
    ann = d["ann"]
    a_keys = ["H0_Control", "H5a_DI_NotAll6Against", "H4a_CondGann_Borderline16_M15", "H4b_CondGann_Borderline20_M15", "H4_Ref_Mandatory_GannM15"]
    piv_a = ann[ann["Hyp_ID"].isin(a_keys)].pivot(index=["Year", "Period_Role"], columns="Hyp_ID", values="Net_USD")[a_keys].reset_index()
    a_hdr = ["سال", "نقش بازه", "H0 (T01 واقعی)", "H5a (DI<=5)*", "H4a (CondGann -1.6)*", "H4b (CondGann -2.0)*", "گن اجباری (رد شده)*"]
    a_rows = []
    a_hi = []
    for i_r, (_, r) in enumerate(piv_a.iterrows(), start=1):
        role_fa = "توسعه (Dev)" if r["Period_Role"] == "DEV_2014_2025" else "قرنطینه 2026"
        a_rows.append([
            str(int(r["Year"])), role_fa,
            fmt_usd(r["H0_Control"], 0), fmt_usd(r["H5a_DI_NotAll6Against"], 0),
            fmt_usd(r["H4a_CondGann_Borderline16_M15"], 0), fmt_usd(r["H4b_CondGann_Borderline20_M15"], 0),
            fmt_usd(r["H4_Ref_Mandatory_GannM15"], 0),
        ])
        if r["Period_Role"] != "DEV_2014_2025":
            a_hi.append((i_r, AMBER_BG))
    story.append(make_rtl_table(a_hdr, a_rows, [14, 24, 28, 28, 30, 30, 28], highlight_rows=a_hi))

    # =====================================================================
    # PAGE 12: REJECTED REGISTER, FORWARD VALIDATION & PHASE 5.3 ROADMAP
    # =====================================================================
    story.append(PageBreak())
    story.append(fa_p("فهرست کامل 20 فرضیه ردشده (Rejected Hypotheses Register)", ST_H1))
    story.append(fa_p(
        "برای جلوگیری مطلق از «سوگیری بقا» (Survivorship Bias) و «داده‌کاوی پنهان»، تمامی 20 فرضیه ردشده با علت دقیق شکست در گیت‌های 6گانه در جدول زیر ثبت شده‌اند (جدول کامل با جزئیات در فایل Excel و CSV موجود است):",
        ST_BODY,
    ))
    rj = d["rej_reg"]
    rj_hdr = ["کد فرضیه ردشده", "خانواده", "حفظ%", "سود 14-25", "2026", "گیت‌های شکست‌خورده (علت رد)"]
    rj_rows = []
    for _, r in rj.iterrows():
        fg = str(r["Failed_Gates"]).replace("G1_NoDevImprovement", "G1:عدم بهبود Dev").replace("G2_RetentionOrDirSkew", "G2:افت حجم/سوگیری").replace("G3_FailsExTopWins", "G3:وابسته به Top10").replace("G4_SubPeriodInstability", "G4:ناپایداری دوره‌ای").replace("G5_NestedWFOrPerturbFail", "G5:شکست WF/حساسیت").replace("G6_Quarantined2026Degradation", "G6:افت 2026")
        rj_rows.append([
            r["Hyp_ID"], r["Family"].split("_")[0], f"{r['Dev14_25_Retention_Pct']:.0f}%",
            fmt_usd(r["Dev14_25_Net_USD"], 0), fmt_usd(r["Holdout_2026_Net_USD"], 0), fg,
        ])
    story.append(make_rtl_table(rj_hdr, rj_rows, [45, 13, 13, 17, 16, 78], right_align_cols=[0, 5]))
    story.append(Spacer(1, 5))

    story.append(fa_p("پروتکل بازه اعتبارسنجی پیش‌رو (Untouched Forward Validation) و نقشه راه فاز 5.3", ST_H1))
    story.append(make_callout(
        "تعیین دقیق بازه Forward Validation دست‌نخورده و شفافیت کامل درباره سال 2026",
        "1) شفافیت درباره 2026.01.01 تا 2026.08.20 (137 معامله T01): در فاز 5.2 این بازه به‌طور کامل از انتخاب مدل، Nested Walk-Forward و تنظیم هرگونه پارامتر قرنطینه شد؛ اما به دلیل نمایش نتایج تجمیعی آن در گزارش فاز 5.1، این بازه فقط «قرنطینه یک‌باره (Quarantined Holdout)» است و نمی‌تواند جایگزین آزمون پیش‌رو کاملاً دست‌نخورده شود.\n"
        "2) بازه رسمی Untouched Forward Validation: از تاریخ 2026.08.21 به بعد (حداقل 12 ماه تقویمی آینده و حداقل 250 ستاپ واقعی MT5 روی XAUUSD M1) با پارامترهای کاملاً منجمد (Frozen) و ثبت پیشینی (Pre-Registration) قبل از مشاهده هرگونه دیتای جدید.\n"
        "3) نقشه راه فاز 5.3 (تنها در شاخه پژوهشی ایزوله — بدون تغییر در main و بدون Live):\n"
        "   • گام اول: اجرای واقعی MT5 برای دو کاندیدای برتر روی T01 — یعنی T01_H5a (شرط DI_AgainstCount <= 5) و T01_H4a (تایید شرطی Gann M15 فقط در RSI > -1.60) — به همراه کنترل T01 بدون تغییر، جهت اندازه‌گیری دقیق «استهلاک هم‌زمانی» (آزاد شدن 97 و 39 سیگنال مسدودشده).\n"
        "   • گام دوم (آزمون عیب‌یابی مستقل): بررسی شاخه پژوهشی جداگانه با اصلاح تقارن باگ خطوط 54884–54897 در GannComputeFanForRates (آستانه متقارن برای BULL و BEAR) برای پاسخ به این پرسش علمی که آیا حذف باگ صعودی، قدرت فیلتر گن را احیا می‌کند یا خیر.\n"
        "   • حکم نهایی فاز 5.2: هیچ نسخه‌ای (T01، T02، T05، H5a یا H4a) برای حساب Live تأیید نمی‌شود. شرط حداقلی بازنگری آینده: عبور واقعی در MT5 روی دوره 2014–2025 و Forward Validation دست‌نخورده (2026.08.21+) با PF > 1.25، نرخ استاپ < 0.90% و بازه اطمینان 95% بوت‌استرپ بلوکی بالای 1.0.",
        bg=GREEN_BG, bdr=GREEN_DARK, title_col=GREEN_DARK,
    ))

    doc.build(story, onFirstPage=draw_header_footer, onLaterPages=draw_header_footer)
    print(f"[PDF] Generated {pdf_path.name} ({pdf_path.stat().st_size:,} B)")


def build_markdown(d):
    md_path = OUT_DIR / "FAM_Phase_5_2_Research_Report_FA.md"
    exp = d["exp"]
    wf = d["wf"][d["wf"]["WF_Type"] == "NESTED_POOLED_2019_2025"]
    stat_sr = d["stat"][d["stat"]["Metric"] == "Stop_Rate_Pct"]

    lines = [
        "# گزارش جامع پژوهش مستقل فاز 5.2 سیستم FAM",
        "",
        "> **وضعیت حاکمیتی:** پژوهش کاملاً خواندنی (**Read-Only**) بر پایه خروجی‌های واقعی MT5 فاز 5.1 (`T00`, `T02`, `T01`, `T05`).  ",
        "> **حکم قطعی Live:** **هیچ نسخه‌ای برای معاملات زنده (Live) تأیید نمی‌شود.**  ",
        "> **مرز شبیه‌سازی و MT5:** کلیه آزمایش‌های فیلتر در بخش‌های 4 و 5 «شبیه‌سازی ایستا روی زیرمجموعه `T01`» هستند و نتیجه واقعی MT5 نیستند.  ",
        "> **عدم دستکاری:** صفر تغییر در `main`، فایل‌های EA/MQ5، `.set` و پوشه `FAM_Phase_5_1_Four_Way_Audit/`.",
        "",
        "---",
        "",
        "## بخش 1 — ممیزی و اصلاح استنباط آماری فاز 5.1 (غیرمخرب)",
        "",
        "- **نقص‌های کشف‌شده در آزمون Fisher/Holm فاز 5.1:**",
        "  1. هم‌پوشانی `93.86%` تا `98.42%` سیگنال‌های مشترک (`SignalID`) بین اجراها با **صفر اختلاف نتیجه** (همبستگی تابع نفوذ `0.360` تا `0.716`).",
        "  2. معاملات آزادشده هم‌زمانی (`Concurrency-Freed`) دارای نرخ استاپ **`3.24×` تا `5.08×`** بیشتر از معاملات مشترک‌اند (`T01: 3.79%`, `T02: 3.68%`, `T05: 5.61%`).",
        "  3. خودهمبستگی زمانی شدید در `152` ماه (`T00` Stops Lag-1 `0.3084`, `Q12=91.14, p<1e-6`؛ MeanATR Lag-1 `0.8783`, `Q12=527.02`).",
        "- **نتیجه Paired Circular MBB (`B=10,000`, `L=3, 6, 12` ماه، اصلاح `12`تایی Global Holm):**",
        "  - هر سه فیلتر (`T01`, `T02`, `T05`) در فرضیه **تاییدی (Pre-Specified Confirmatory)** نسبت به `T00` معنادارند (`SR Holm: 0.0018 / 0.0012 / 0.0098`؛ `Exp Holm: 0.0064 / 0.0012 / 0.0380`؛ `PF Holm: 0.0098 / 0.0012 / 0.0496`).",
        "  - تفاوت میان خود فیلترها (`T05 vs T02` تاییدی؛ `T01 vs T02` و `T05 vs T01` اکتشافی) **به هیچ وجه معنادار نیست** (`p=0.47–0.85`, `Holm=1.00`).",
        "  - بازه اطمینان 95% تک‌اجرایی PF در `L=6` ماه برای هر سه فیلتر عدد `1.0` را در بر می‌گیرد: `T01 [0.831, 1.745]` (`P(PF>1)=83.6%`), `T02 [0.820, 1.327]` (`68.6%`), `T05 [0.745, 1.336]` (`46.3%`).",
        "",
        "| مقایسه | طبقه | اختلاف نرخ استاپ (pp) | بازه 95% (L=6m) | p (L=6m) | Global Holm12 | Fisher/Holm قبلی فاز 5.1 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for _, r in stat_sr.iterrows():
        adj = r["MBB_L6_p_Holm_AllConfirmatory_m12"] if r["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY" else r["MBB_L6_p_BH_FDR_Exploratory"]
        lines.append(
            f"| {r['Comparison']} | {r['Hypothesis_Tier']} | {r['Diff_A_minus_B']:+.3f} | "
            f"[{r['MBB_L6_CI95_Lo']:+.3f}, {r['MBB_L6_CI95_Hi']:+.3f}] | {r['MBB_L6_p_TwoSided']:.4f} | "
            f"{adj:.4f} | {r['Phase51_Fisher_Holm6_FAILED_05']:.4f} |"
        )

    lines += [
        "",
        "## بخش 2 — تشریح عمیق `T01` (اولویت اول)",
        "",
        "1. **توزیع Uشکل `RSI_M5_Slope5`:** ناحیه افراطی `<= -3.50` بازنده (`2.08%` استاپ، `-$342`)، نقطه طلایی `(-2.50, -2.00]` ستون سود (`0.432%` استاپ، `+$1,174`, `Dev PF=3.652`)، ناحیه مرزی `(-1.60, -1.3185]` زیان‌ده در 12 سال توسعه (`-$385`).",
        "2. **تحلیل 6 تایم‌فریم RSI (`M1..H4`):** در `T01`، شدت اشباع تایم‌فریم‌های بالاتر `M15/M30/H1 Dir_RSI_Extremity` (`AUC 0.613–0.634, p=0.021–0.051`) ریسک استاپ را بالا می‌برد، در حالی که `Dir_M30_RSISlope5` محافظ است (`AUC=0.369, p=0.024`).",
        "3. **پیوت و هندسه واگرایی:** `DivPriceSlope` قوی‌ترین شاخص RX (`AUC=0.665, p=0.0045`)؛ در `DivergenceCandidates` (تطبیق `71.9%`) مقیاس `MAJOR` سود `+$2,285 (PF=2.212)` در برابر `Unmatched -$483` داشت.",
        "4. **ATR نرمال‌شده:** فشردگی `M1_ATRRegime < 0.80` در 12 سال توسعه `-$626` زیان داشت؛ ATR خام به دلیل رشد قیمت طلا از `$1,100` به `$5,200` مخدوش است.",
        "5. **پله‌های 4 و 5:** رسیدن به پله 4+ تقریباً تصادفی است، اما درون پله 4 و 5 عوامل انفجار به استاپ `M5_ATR (AUC=0.674, q=0.042)`، کمبود `RoomAgainstATR_H4 (AUC=0.349, p=0.009)`، `DI_AgainstCount (AUC=0.645, p=0.010)` و نبود تطابق BOS (`p=0.017`) هستند.",
        "6. **گروه‌های سالم حذف‌شده (`T00\\T01`, نوار همسایه `T02`):** `RoomAgainst_H4>=3` (`+$1,307, PF=2.02`), `RoomAgainst_H1>=3` (`+$839, Dev +$1,014`), `Gann_M15=1` (`+$1,040`), `CounterEMA200==0` (`0` استاپ).",
        "7. **گروه‌های زیان‌ده ورودی به `T01`:** `DI_AgainstCount==6` (`627` معامله، `13/25` استاپ، `-$800`)، `Borderline & Gann_M15=0` (`287` معامله، `7/8` استاپ، `-$785`)، `TrendAgainst>=5` (`-$772`)، `NoBOS` (`-$924`)، `RoomH1/H4<2`.",
        "",
        "## بخش 3 — واکاوی ریشه‌ای شکست `T05` و 6 تایم‌فریم گن",
        "",
        "- **ریشه کدی شماره 0 (بررسی صرفاً خواندنی `FAM_Research_5_0_Fix1.mq5` خطوط `54884–54897`):** در `GannComputeFanForRates` (`AUTO TREND`)، روند نزولی فقط با `15%` برگشت صعودی به `BULL` می‌چرخد (`postLowHigh > uP1 + 0.15*(dP1-uP1)`)، اما روند صعودی نیازمند `50%` اصلاح (`close_now < midRange`) برای تبدیل به `BEAR` است. نتیجه: **شیوع صعودی دائمی `80.5%–86.4%` در هر 6 تایم‌فریم** حتی در دوران رنج/نزولی `2014–2018` (`M15=78.65%`)!",
        "- **تمرکز 100% زیان `T05` در یک سلول:** `T05` به `67.31%` BUY منحرف شد؛ کل زیان آن از `BUY & Gann_M15=1` (`N=2,163`, `29` استاپ، `Avg_TP=$3.54`, **`-$1,264.58`, `PF=0.867`**) آمد، در حالی که `BUY&G0 (+$451)`، `SELL&G1 (+$259)` و `SELL&G0 (+$330)` هر سه سودده بودند.",
        "- **یارانه معیوب B3 و برهم‌کنش غیرخطی:** در نوار `(-0.7618, +0.1619]`، شرط گن `954` معامله با `19` استاپ و زیان **`-$2,975.32`** وارد کرد. درون `T01` برهم‌کنش `RSI × Gann` از نظر آماری معنادار است (`Logit STOP p=0.0359`, `HC1 OLS PnL p=0.0418`): در RSI افراطی گن مخرب است، اما در ناحیه مرزی `(-1.60, -1.3185]` به‌شدت محافظ است (`0.382%` استاپ، `+$675` مقابل `-$703`).",
        "- **حکم معماری 6 تایم‌فریم:** گن برای ورود مستقل (`-$2,318`)، افزودنی B3 (`-$225`)، شرط اجباری روی `T01` (`81.7%` BUY) و وتوی تایم‌فریم بالا (`H4` در `T01` معکوس است!) **رد می‌شود** و صرفاً به عنوان **متغیر تایید شرطی** در ناحیه مرزی (`M5/M15/M30`) موضوعیت دارد.",
        "",
        "## بخش‌های 4 و 5 — فرضیه‌ها، Nested Walk-Forward و کنترل بیش‌برازش `[شبیه‌سازی ایستا — غیر MT5]`",
        "",
        "- از `24` فرضیه از پیش تعریف‌شده، **`20` فرضیه رد (`REJECTED`)** شدند (تمامی `H1`, `H2`, `H3`، گن اجباری و ترکیبات سخت‌گیرانه `H5b–H5e`).",
        "- **نتایج True Nested Walk-Forward (`2019–2025`، صفر نشت از 2026):**",
        "",
        "| خانواده | انتخاب / Fallback | تعداد OOS | استاپ OOS | سود OOS 19-25 | اختلاف امیدریاضی vs H0 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for _, r in wf.iterrows():
        lines.append(
            f"| {r['Family']} | {r['Selected_Rule_On_InnerVal']} | {int(r['OOS_Test_N']):,} | "
            f"{int(r['OOS_Test_Stops'])} ({r['OOS_Test_SR_Pct']:.2f}%) | {fmt_usd(r['OOS_Test_Net_USD'], 2)} | {fmt_usd(r['OOS_Delta_Exp_vs_H0'], 3)} |"
        )

    lines += [
        "",
        "- **دو کاندیدای اصلی برای آزمون واقعی بعدی MT5 (نه Live):**",
        "  1. **`H5a_DI_NotAll6Against` (`DI_AgainstCount <= 5`):** تعادل جهتی کامل `49.3% BUY`، حفظ `70.8%` معاملات، کاهش استاپ توسعه از `21` به `10` (`0.701%`)، سود Dev **`+$1,193.40` (`PF=1.371`)**, `Ex-Top10=+$848.53`، قرنطینه 2026 `+$1,053.12` (اما `MBB L=6 p=0.212 > 0.05` و `97` سیگنال آزادشده هم‌زمانی در کمین!).",
        "  2. **`H4a_CondGann_Borderline16_M15` (`RSI <= -1.60 OR Gann_M15 == 1`):** حفظ `86.6%` معاملات، تعادل `53.7% BUY`، فلات حساسیت بسیار هموار (`-1.45..-2.00`)، سود Dev **`+$1,162.78` (`PF=1.237`)**, `Ex-Top10=+$733.48`، قرنطینه 2026 `+$1,068.84` و کمترین ریسک هم‌زمانی (`39` سیگنال؛ `MBB L=6 p=0.164 > 0.05`).",
        "- **بازه Untouched Forward Validation:** از **`2026.08.21` به بعد** (`>= 12` ماه و `>= 250` ستاپ واقعی MT5، با پارامترهای منجمد).",
        "- **حکم نهایی:** **صفر مجوز Live.** تمامی فایل‌های کامل تحلیلی در `FAM_Phase_5_2_Feature_Analysis.xlsx` و فایل‌های CSV این پوشه ثبت و با SHA-256 امضا شده‌اند.",
    ]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[MD]  Generated {md_path.name} ({md_path.stat().st_size:,} B)")


def build_sha256_manifest():
    manifest_path = OUT_DIR / "FAM_Phase_5_2_SHA256_Manifest.csv"
    rows = []
    for p in sorted(OUT_DIR.rglob("*")):
        if not p.is_file():
            continue
        if p.name == manifest_path.name:
            continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        rel = p.relative_to(OUT_DIR).as_posix()
        rows.append({
            "Relative_Path": rel,
            "Size_Bytes": p.stat().st_size,
            "SHA256": h.hexdigest(),
        })
    df_m = pd.DataFrame(rows)
    df_m.to_csv(manifest_path, index=False)
    print(f"[SHA] Generated {manifest_path.name} ({len(df_m)} files hashed)")


if __name__ == "__main__":
    data = load_all_data()
    build_pdf(data)
    build_markdown(data)
    build_sha256_manifest()
    print("[DONE] Script 06 finished cleanly.")
