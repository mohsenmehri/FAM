#!/usr/bin/env python3
"""
Phase 5.1 — Script 06: Generate Persian RTL PDF Report (FAM_Phase_5_1_Four_Way_Comparison_FA.pdf),
Full Persian Markdown Companion (FAM_Phase_5_1_Four_Way_Comparison_FA.md),
and Cryptographic SHA-256 Manifest (FAM_Phase_5_1_SHA256_Manifest.csv).

Uses Vazirmatn TTF + arabic_reshaper + per-line visual bidi wrapping so multi-line RTL
paragraphs render in 100% exact Persian reading order with zero line-reversal artifacts.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from typing import List, Dict, Any, Tuple

import arabic_reshaper
from bidi.algorithm import get_display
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
OUT_DIR = REPO_ROOT / "FAM_Phase_5_1_Four_Way_Audit"
RES_DIR = OUT_DIR / "results"
CHART_DIR = OUT_DIR / "charts"
FONT_DIR = pathlib.Path("/tmp/fam_p51_fonts")

# Register Vazirmatn Persian fonts
pdfmetrics.registerFont(TTFont("Vazir", str(FONT_DIR / "Vazirmatn-Regular.ttf")))
pdfmetrics.registerFont(TTFont("Vazir-Med", str(FONT_DIR / "Vazirmatn-Medium.ttf")))
pdfmetrics.registerFont(TTFont("Vazir-Semi", str(FONT_DIR / "Vazirmatn-SemiBold.ttf")))
pdfmetrics.registerFont(TTFont("Vazir-Bold", str(FONT_DIR / "Vazirmatn-Bold.ttf")))

RESHAPER = arabic_reshaper.ArabicReshaper({
    "delete_harakat": False,
    "support_ligatures": True,
})

# Institutional Color Palette
NAVY = colors.HexColor("#1E3A5F")
SLATE_DARK = colors.HexColor("#0F172A")
SLATE_MID = colors.HexColor("#475569")
SLATE_LIGHT = colors.HexColor("#F1F5F9")
ZEBRA = colors.HexColor("#F8FAFC")
BORDER_COL = colors.HexColor("#CBD5E1")
GOLD = colors.HexColor("#D97706")
AMBER_BG = colors.HexColor("#FFFBEB")
AMBER_BDR = colors.HexColor("#F59E0B")
GREEN_DARK = colors.HexColor("#065F46")
GREEN_BG = colors.HexColor("#ECFDF5")
RED_DARK = colors.HexColor("#991B1B")
RED_BG = colors.HexColor("#FEF2F2")
BLUE_DARK = colors.HexColor("#1D4ED8")
BLUE_BG = colors.HexColor("#EFF6FF")

PAGE_W, PAGE_H = A4
MARGIN_L = 14 * mm
MARGIN_R = 14 * mm
MARGIN_T = 16 * mm
MARGIN_B = 15 * mm
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R


def has_rtl(s: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]", s))


def shape_line(line: str) -> str:
    """Shape a single visual line for ReportLab RTL rendering."""
    if not line:
        return ""
    if not has_rtl(line):
        return line
    reshaped = RESHAPER.reshape(line)
    # base_dir='R' ensures Persian base RTL direction even if line begins with an ASCII token/number!
    return get_display(reshaped, base_dir="R")


def escape_xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wrap_rtl_text(text: str, font_name: str, font_size: float, max_width_pt: float) -> str:
    """
    Wrap logical Persian/mixed text into exact visual lines fitting max_width_pt,
    applying arabic_reshaper + get_display(base_dir='R') PER LINE so ReportLab
    never reverses multi-line reading order!
    """
    out_lines: List[str] = []
    for raw_para in text.split("\n"):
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
    if v > 0 and show_plus:
        return f"+${v:,.{dec}f}"
    if v < 0:
        return f"-${abs(v):,.{dec}f}"
    return f"${abs(v):,.{dec}f}"


def fa_p(text: str, style: ParagraphStyle, width_pt: float = CONTENT_W) -> Paragraph:
    """Create a properly line-wrapped RTL Persian Paragraph with safety margin preventing ReportLab re-wrap."""
    eff_w = max(25.0, (width_pt - style.leftIndent - style.rightIndent) * 0.90)
    wrapped = wrap_rtl_text(text, style.fontName, style.fontSize, eff_w)
    return Paragraph(wrapped, style)


def fa_cell(text: Any, style: ParagraphStyle, col_width_pt: float) -> Paragraph:
    s = "" if text is None else str(text)
    eff_w = max(16.0, (col_width_pt - 7.0) * 0.91)
    wrapped = wrap_rtl_text(s, style.fontName, style.fontSize, eff_w)
    return Paragraph(wrapped, style)


def make_styles() -> Dict[str, ParagraphStyle]:
    return {
        "cover_title": ParagraphStyle("cover_title", fontName="Vazir-Bold", fontSize=15.5, leading=23, textColor=colors.white, alignment=TA_RIGHT),
        "cover_sub": ParagraphStyle("cover_sub", fontName="Vazir-Med", fontSize=9.3, leading=14.5, textColor=colors.HexColor("#E2E8F0"), alignment=TA_RIGHT),
        "h1": ParagraphStyle("h1", fontName="Vazir-Bold", fontSize=11.8, leading=17.5, textColor=NAVY, alignment=TA_RIGHT, spaceBefore=9, spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName="Vazir-Semi", fontSize=9.8, leading=14.5, textColor=SLATE_DARK, alignment=TA_RIGHT, spaceBefore=6, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="Vazir", fontSize=8.7, leading=14.2, textColor=SLATE_DARK, alignment=TA_RIGHT, spaceAfter=4),
        "bullet": ParagraphStyle("bullet", fontName="Vazir", fontSize=8.5, leading=13.8, textColor=SLATE_DARK, alignment=TA_RIGHT, rightIndent=6, spaceAfter=2.5),
        "box_title": ParagraphStyle("box_title", fontName="Vazir-Bold", fontSize=9.0, leading=13.5, textColor=SLATE_DARK, alignment=TA_RIGHT, spaceAfter=2),
        "box_body": ParagraphStyle("box_body", fontName="Vazir", fontSize=8.2, leading=13.2, textColor=SLATE_DARK, alignment=TA_RIGHT),
        "caption": ParagraphStyle("caption", fontName="Vazir-Med", fontSize=7.8, leading=11.5, textColor=SLATE_MID, alignment=TA_CENTER, spaceBefore=2, spaceAfter=7),
        "th": ParagraphStyle("th", fontName="Vazir-Bold", fontSize=7.5, leading=10.5, textColor=colors.white, alignment=TA_CENTER),
        "td_r": ParagraphStyle("td_r", fontName="Vazir", fontSize=7.3, leading=10.2, textColor=SLATE_DARK, alignment=TA_RIGHT),
        "td_c": ParagraphStyle("td_c", fontName="Vazir", fontSize=7.3, leading=10.2, textColor=SLATE_DARK, alignment=TA_CENTER),
        "td_cb": ParagraphStyle("td_cb", fontName="Vazir-Bold", fontSize=7.3, leading=10.2, textColor=SLATE_DARK, alignment=TA_CENTER),
        "kpi_lbl": ParagraphStyle("kpi_lbl", fontName="Vazir-Bold", fontSize=8.0, leading=11.5, textColor=colors.white, alignment=TA_CENTER),
        "kpi_val": ParagraphStyle("kpi_val", fontName="Vazir-Bold", fontSize=10.5, leading=14.5, textColor=SLATE_DARK, alignment=TA_CENTER),
        "kpi_sub": ParagraphStyle("kpi_sub", fontName="Vazir", fontSize=7.1, leading=10.2, textColor=SLATE_MID, alignment=TA_CENTER),
    }


def make_callout(title: str, body_lines: List[str], st: Dict[str, ParagraphStyle], bg=AMBER_BG, border=AMBER_BDR) -> Table:
    inner = [fa_p(title, st["box_title"], CONTENT_W - 14)]
    for ln in body_lines:
        inner.append(fa_p(ln, st["box_body"], CONTENT_W - 14))
    t = Table([[inner]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.7, border),
        ("LINEBEFORE", (0, 0), (0, -1), 0.7, border),
        ("LINEAFTER", (-1, 0), (-1, -1), 3.2, border),  # RTL right-hand accent stripe!
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def make_styled_table(
    headers: List[str],
    rows: List[List[Any]],
    col_widths: List[float],
    st: Dict[str, ParagraphStyle],
    rtl_cols: bool = True,
    highlight_rows: Dict[int, Any] | None = None,
) -> Table:
    """Build a crisp institutional table. If rtl_cols=True, reverses columns visually so logical col 0 sits on the RIGHT."""
    if rtl_cols:
        headers = list(reversed(headers))
        col_widths = list(reversed(col_widths))
        rows = [list(reversed(r)) for r in rows]

    data = [[fa_cell(h, st["th"], w) for h, w in zip(headers, col_widths)]]
    for r_i, r in enumerate(rows):
        row_cells = []
        for c_i, (val, w) in enumerate(zip(r, col_widths)):
            sval = str(val)
            # Right-align Persian label column (rightmost column when rtl_cols=True), center numeric columns
            is_label_col = (c_i == len(r) - 1) if rtl_cols else (c_i == 0)
            c_style = st["td_r"] if (is_label_col and has_rtl(sval)) else (st["td_cb"] if is_label_col else st["td_c"])
            row_cells.append(fa_cell(sval, c_style, w))
        data.append(row_cells)

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER_COL),
        ("TOPPADDING", (0, 0), (-1, -1), 3.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.2),
    ]
    for ri in range(1, len(data)):
        if highlight_rows and (ri - 1) in highlight_rows:
            cmds.append(("BACKGROUND", (0, ri), (-1, ri), highlight_rows[ri - 1]))
        elif ri % 2 == 0:
            cmds.append(("BACKGROUND", (0, ri), (-1, ri), ZEBRA))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def embed_chart(path: pathlib.Path, caption: str, st: Dict[str, ParagraphStyle], max_h_mm: float = 98.0) -> KeepTogether:
    from PIL import Image as PILImage
    with PILImage.open(path) as im:
        w_px, h_px = im.size
    ratio = h_px / w_px
    draw_w = CONTENT_W
    draw_h = draw_w * ratio
    max_h = max_h_mm * mm
    if draw_h > max_h:
        draw_h = max_h
        draw_w = draw_h / ratio
    img = Image(str(path), width=draw_w, height=draw_h)
    img.hAlign = "CENTER"
    return KeepTogether([img, fa_p(caption, st["caption"], CONTENT_W)])


def on_page(canvas, doc) -> None:
    canvas.saveState()
    # Running Header (skip page 1 banner overlap)
    if doc.page > 1:
        canvas.setStrokeColor(BORDER_COL)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN_L, PAGE_H - 11.5 * mm, PAGE_W - MARGIN_R, PAGE_H - 11.5 * mm)
        canvas.setFont("Vazir-Med", 7.4)
        canvas.setFillColor(SLATE_MID)
        hdr_r = shape_line("ممیزی تطبیقی چهارگانه مستقل — فاز ۵.۱ (T00 / T02 / T01 / T05) | FAM_Research_5_0_Fix1")
        canvas.drawRightString(PAGE_W - MARGIN_R, PAGE_H - 9.8 * mm, hdr_r)
        canvas.drawString(MARGIN_L, PAGE_H - 9.8 * mm, "XAUUSD M1 | 2014.01.01–2026.08.20 | $100,000 Research Capital")

    # Footer
    canvas.setStrokeColor(BORDER_COL)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN_L, 11.5 * mm, PAGE_W - MARGIN_R, 11.5 * mm)
    canvas.setFont("Vazir", 7.4)
    canvas.setFillColor(SLATE_MID)
    ftr_r = shape_line("پروژه FAM — گزارش ممیزی علمی مستقل (بازتولیدپذیر ۱۰۰٪ بدون بک‌تست جدید)")
    canvas.drawRightString(PAGE_W - MARGIN_R, 7.6 * mm, ftr_r)
    pg_txt = shape_line(f"صفحه {doc.page}")
    canvas.drawString(MARGIN_L, 7.6 * mm, pg_txt)
    canvas.restoreState()


def build_pdf_and_md() -> None:
    # Load all verified analytical tables from Scripts 01-04
    ident = json.loads((RES_DIR / "01_fourway_archive_crc32_and_identity.json").read_text(encoding="utf-8"))
    core = pd.read_csv(RES_DIR / "02_core_metrics_fourway.csv").set_index("Run")
    step = pd.read_csv(RES_DIR / "02_step_progression_fourway.csv")
    ann = pd.read_csv(OUT_DIR / "FAM_Phase_5_1_Annual_Comparison.csv")
    per = pd.read_csv(RES_DIR / "02_period_splits_fourway.csv")
    dd = pd.read_csv(RES_DIR / "02_drawdown_and_capital_audit.csv").set_index("Run")
    so_sum = json.loads((RES_DIR / "03_stop_overlap_summary.json").read_text(encoding="utf-8"))
    conc_mt5 = pd.read_csv(RES_DIR / "03_static_vs_actual_and_concurrency.csv").set_index("Run")
    bridges = pd.read_csv(RES_DIR / "03_pairwise_economic_bridges.csv")
    paradox = json.loads((RES_DIR / "03_t05_vs_t02_paradox_decomposition.json").read_text(encoding="utf-8"))
    feat_s = pd.read_csv(RES_DIR / "04_feature_audit_fourway_summary.csv").set_index("Feature")
    feat_d = pd.read_csv(RES_DIR / "04_feature_tp_vs_stop_discrimination.csv")
    pconc = pd.read_csv(RES_DIR / "04_profit_concentration_and_stability.csv").set_index("Run")
    loyo = pd.read_csv(RES_DIR / "04_loyo_sensitivity.csv")
    sval = pd.read_csv(OUT_DIR / "FAM_Phase_5_1_Statistical_Validation.csv")
    sdet = json.loads((RES_DIR / "04_statistical_validation_detail.json").read_text(encoding="utf-8"))
    sens = pd.read_csv(RES_DIR / "04_sensitivity_direction_atr_gann.csv")

    st = make_styles()
    story: List[Any] = []

    # =========================================================================
    # PAGE 1: COVER BANNER + EXECUTIVE KPI CARDS + MANDATORY DISCLOSURES + VERDICT
    # =========================================================================
    banner = Table(
        [[
            [
                fa_p("گزارش جامع ممیزی تطبیقی چهارگانه مستقل — فاز ۵.۱ (FAM Phase 5.1)", st["cover_title"], CONTENT_W - 18),
                Spacer(1, 3),
                fa_p(
                    "مقایسه عینی و بازتولیدپذیر اجراهای واقعی MT5:  T00 (New1)  |  T02 (New2)  |  T01 (New3)  |  T05 (New4)\n"
                    "کد مرجع: FAM_Research_5_0_Fix1 (v9.243)  |  نماد: XAUUSD M1 (2014.01.01–2026.08.20)  |  سرمایه پژوهشی: $100,000  |  تاریخ گزارش: 2026-12-15",
                    st["cover_sub"],
                    CONTENT_W - 18,
                ),
            ]
        ]],
        colWidths=[CONTENT_W],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LINEBELOW", (0, 0), (-1, -1), 3.0, GOLD),
        ("TOPPADDING", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(banner)
    story.append(Spacer(1, 6))

    # 4 Executive KPI Cards (RTL visual order: T00 rightmost -> T02 -> T01 -> T05 leftmost)
    kpi_specs = [
        ("T05 (New4 — RSI+Gann 50)", "#DC2626", f"Net MT5: -$376.44", f"تکمیل‌شده: -$225.03 | PF: 0.984", f"تکمیل‌شده: 3,457 | استاپ: 43 (1.24%)", f"MaxDD: $1,839.74 (1.84% / 18.4%)"),
        ("T01 (New3 — RSI Only 30)", "#059669", f"Net MT5: +$1,295.46", f"تکمیل‌شده: +$1,446.87 | PF: 1.183", f"تکمیل‌شده: 2,151 | استاپ: 25 (1.16%)", f"MaxDD: $1,080.89 (1.08% / 10.8%)"),
        ("T02 (New2 — RSI Only 50)", "#2563EB", f"Net MT5: +$686.55", f"تکمیل‌شده: +$837.96 | PF: 1.059", f"تکمیل‌شده: 3,535 | استاپ: 45 (1.27%)", f"MaxDD: $2,374.77 (2.37% / 23.7%)"),
        ("T00 (New1 — Baseline OFF)", "#64748B", f"Net MT5: -$10,820.63", f"تکمیل‌شده: -$10,669.22 | PF: 0.728", f"تکمیل‌شده: 6,694 | استاپ: 125 (1.87%)", f"MaxDD: $11,026.52 (11.0% / 110.3%)"),
    ]
    cw4 = CONTENT_W / 4.0
    card_row = []
    for title_c, hex_c, l1, l2, l3, l4 in kpi_specs:
        sub_t = Table(
            [
                [fa_cell(title_c, st["kpi_lbl"], cw4 - 4)],
                [fa_cell(l1, st["kpi_val"], cw4 - 4)],
                [fa_cell(l2, st["kpi_sub"], cw4 - 4)],
                [fa_cell(l3, st["kpi_sub"], cw4 - 4)],
                [fa_cell(l4, st["kpi_sub"], cw4 - 4)],
            ],
            colWidths=[cw4 - 3],
        )
        sub_t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(hex_c)),
            ("BACKGROUND", (0, 1), (0, -1), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(hex_c)),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ]))
        card_row.append(sub_t)
    kpi_grid = Table([card_row], colWidths=[cw4] * 4)
    kpi_grid.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 1.5), ("RIGHTPADDING", (0, 0), (-1, -1), 1.5), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(kpi_grid)
    story.append(Spacer(1, 6))

    story.append(fa_p("۱. خلاصه مدیریتی، حکم نهایی فاز ۵.۱ و افشای شفاف محدودیت‌های شواهد", st["h1"]))
    story.append(fa_p(
        "این گزارش یک ممیزی تطبیقی چهارگانه و کاملاً مستقل بر چهار اجرای واقعی Strategy Tester متاتریدر ۵ روی جفت‌فلز XAUUSD (تایم‌فریم M1، بازه 2014.01.01 تا 2026.08.20، ۵۵۶,۵۰۷,۵۹۸ تیک و ۴,۱۳۱,۵۵۹ کندل، سرمایه پژوهشی $100,000 و اهرم 1:100) ارائه می‌دهد. تمامی چهار آرشیو (New1 تا New4) با نرخ قبولی ۱۰۰٪ در بررسی CRC32 (به‌ترتیب 155/155، 68/68، 48/48 و 66/66 فایل)، انطباق 227/227 پارامتر ورودی با فایل‌های .set فریز شده (۰ اختلاف)، و آشتی حسابداری دقیق تا $0.00 بین جدول RX_Labels، معامله سانسورشده پایان تست (EOT_OPEN = -$151.41) و مانده نهایی MT5 راستی‌آزمایی شدند.",
        st["body"],
    ))

    story.append(make_callout(
        "حکم نهایی و یافته‌های کلیدی ممیزی چهارگانه (بدون هیچ‌گونه اغراق یا پیش‌داوری):",
        [
            "• برنده روشن اما نه اثبات‌شده به عنوان آلفای مستقل: T01 (فیلتر خالص RSI_M5 در آستانه -1.3185) بهترین عملکرد را در هر چهار محور دارد: بالاترین سود خالص MT5 (+$1,295.46)، بالاترین PF تکمیل‌شده (1.183)، کمترین نرخ استاپ (1.162%)، کمترین افت سرمایه محقق‌شده ($1,080.89)، و تنها اجرایی که هم در دوره ۱۲ساله 2014–2025 (+$364.46)، هم پس از حذف ۲۰ معامله برتر (+$237.14) و هم در 13/13 آزمون حذف تک‌ساله (LOYO) مثبت می‌ماند. با این حال، بازه اطمینان ۹۵٪ بوت‌استرپ بلوکی ماهانه برای PF اجرای T01 برابر [0.843, 1.801] است که همچنان عدد 1.0 را در بر می‌گیرد؛ بنابراین برتری هر سه فیلتر نسبت به T00 از نظر آماری کاملاً معنادار است، اما اثبات سودآوری مستقل بالای PF=1.0 با اطمینان ۹۵٪ هنوز حاصل نشده است.",
            "• چرا T05 (RSI+Gann با 43 استاپ) -$1,062.99 بدتر از T02 (با 45 استاپ) عمل کرد؟ (حل کامل پارادوکس با خطای $0.00): علی‌رغم ۲ استاپ کمتر (+$607.95 صرفه‌جویی)، ساختار جمعی-جبرانی امتیاز B3 در T05 به ستاپ‌های GannAligned=1 یارانه عظیم +1.77 واحدی شیب RSI می‌دهد (پذیرش شیب تا +0.1619!) و هم‌زمان در GannAligned=0 آستانه بسیار سختگیرانه -1.6072 اعمال می‌کند. نتیجه دوگانه: (۱) افت میانگین TP از $4.1595 به $3.7880 که به تنهایی -$1,268.52 درآمد TP را نابود کرد (بیش از کل شکاف -$1,062.99!)؛ (۲) بدترین جریمه هم‌زمانی (Concurrency-Freed Penalty = -$1,354.63 با نرخ استاپ 5.61% در 107 ستاپ آزادشده) که T05 را از سود استاتیک +$1,129.60 به زیان واقعی -$225.03 (و -$376.44 در MT5) برگرداند!",
            "• جداسازی صریح سرمایه $100,000 از عملکرد فیلتر و افشای فایل‌های ناموجود: افزایش سرمایه پژوهشی به $100,000 به‌صورت صرفاً ریاضی درصد افت سرمایه (%DD) را ۱۰ برابر کوچک‌تر از مرجع تاریخی $10,000 نشان می‌دهد (برای نمونه MaxDD=$11,026.52 در T00 روی سرمایه $100k معادل 11.03% اما روی $10k معادل 110.27% و به معنای کال‌مارجین کامل است). همچنین فایل‌های باینری .ex5، فایل .set آرشیوشده در زمان اجرا و گزارش HTML/XML متاتریدر در New1–New4 وجود ندارند؛ بنابراین Maximal Equity Drawdown تیک‌به‌تیک MT5 و SHA-256 باینری غیرقابل اثبات بوده و در این گزارش حدس زده نشده‌اند (در عوض Realized Balance DD دقیق و کران پایین R34B Equity DD گزارش شده‌اند). اختلاف -218 بایت فایل .ex5 بین (New1/New2) و (New3/New4) پیش‌تر با انطباق ۱۰۰٪ رفتاری در تمام مسیرهای اجراشده بررسی شد اما علت دقیق سطح باینری آن بدون فایل .ex5 قابل اثبات نیست.",
        ],
        st,
        bg=AMBER_BG,
        border=AMBER_BDR,
    ))
    story.append(Spacer(1, 5))

    # =========================================================================
    # SECTION 2: CORE METRICS, UNIFORM DENOMINATORS & $0.00 RECONCILIATION (Tasks 1, 2, 4, 11)
    # =========================================================================
    story.append(PageBreak())
    story.append(fa_p("۲. مقایسه عادلانه با مخرج‌های یکسان، قیف سیگنال و آشتی حسابداری $0.00 (وظایف ۱، ۲، ۴ و ۱۱)", st["h1"]))
    story.append(fa_p(
        "برای پرهیز از هرگونه خطای مخرج (Denominator Bias)، تمام شاخص‌ها با تفکیک صریح میان «معاملات بازشده (Opened)»، «معاملات تکمیل‌شده (Completed: IsCensored=0)»، «سانسورشده پایان تست (Censored EOT_OPEN)» و «خطای اجرا (Execution Failed)» محاسبه شده‌اند. در هر چهار اجرا، دقیقاً ۷,۶۳۷ سیگنال خام هم‌تراز، دقیقاً ۱ معامله EOT_OPEN مشترک در تاریخ 2026.08.20 13:47:00 (بسته‌شده اجباری در 23:59:57 با زیان دقیق -$151.41) و ۱ تا ۳ خطای اجرای ساعت 23:59:00 (دقیقه رول‌اوور بازار) ثبت شده است.",
        st["body"],
    ))

    t2_headers = ["شاخص کلیدی (مخرج یکسان)", "T00 (OFF)", "T02 (RSI-50)", "T01 (RSI-30)", "T05 (RSI+Gann-50)"]
    t2_w = [56 * mm, 31.5 * mm, 31.5 * mm, 31.5 * mm, 31.5 * mm]
    def g(r: str, c: str):
        return core.loc[r, c]
    t2_rows = [
        ["سیگنال خام / بایپس هم‌زمانی / رد فیلتر", "7,637 / 939 / 0", "7,637 / 458 / 3,642", "7,637 / 265 / 5,219", "7,637 / 409 / 3,769"],
        ["مجاز در گیت / خطای اجرا (23:59)", "6,698 / 3", "3,537 / 1", "2,153 / 1", "3,459 / 1"],
        ["بازشده (Opened) = تکمیل‌شده + سانسور EOT", "6,695 (6,694 + 1)", "3,536 (3,535 + 1)", "2,152 (2,151 + 1)", "3,458 (3,457 + 1)"],
        ["تعداد TP / تعداد STOP (از تکمیل‌شده)", "6,569 / 125", "3,490 / 45", "2,126 / 25", "3,414 / 43"],
        ["نرخ استاپ (تکمیل‌شده / بازشده)", "1.867% / 1.867%", "1.273% / 1.273%", "1.162% / 1.162%", "1.244% / 1.243%"],
        ["سود ناخالص / زیان ناخالص (تکمیل‌شده $)", "$28,559.58 / -$39,228.80", "$15,110.26 / -$14,272.30", "$9,354.32 / -$7,907.45", "$13,629.49 / -$13,854.52"],
        ["سود خالص تکمیل‌شده (RX_Labels) ($)", "-$10,669.22", "+$837.96", "+$1,446.87", "-$225.03"],
        ["ضریب سود (PF) تکمیل‌شده / کل MT5", "0.728 / 0.725", "1.059 / 1.048", "1.183 / 1.161", "0.984 / 0.973"],
        ["زیان اجباری EOT / سود خالص کل MT5 ($)", "-$151.41 / -$10,820.63", "-$151.41 / +$686.55", "-$151.41 / +$1,295.46", "-$151.41 / -$376.44"],
        ["مانده نهایی MT5 (باقی‌مانده آشتی $0.00)", "$89,179.37 ($0.00)", "$100,686.55 ($0.00)", "$101,295.46 ($0.00)", "$99,623.56 ($0.00)"],
        ["میانگین برد (Sign>0) / میانگین باخت (Sign<0)", "$4.427 / -$162.103", "$4.412 / -$129.748", "$4.489 / -$118.022", "$4.100 / -$104.169"],
        ["میانگین رویداد TP / میانگین رویداد STOP ($)", "$4.189 / -$305.487", "$4.160 / -$303.974", "$4.243 / -$302.973", "$3.788 / -$305.981"],
        ["تعداد TP با سود صفر یا منفی (اثر سواپ)", "117 (1.78%)", "65 (1.86%)", "42 (1.98%)", "90 (2.64%)"],
        ["امید ریاضی هر معامله تکمیل‌شده (Expectancy)", "-$1.594", "+$0.237", "+$0.673", "-$0.065"],
    ]
    story.append(make_styled_table(t2_headers, t2_rows, t2_w, st, highlight_rows={6: BLUE_BG, 8: GREEN_BG, 11: RED_BG}))
    story.append(Spacer(1, 5))

    story.append(fa_p(
        "نکته حسابداری ظریف (ردیف ۱۲ و ۱۳): علت پایین‌تر به نظر رسیدن «میانگین باخت بر حسب علامت» در T05 (-$104.17 در برابر -$129.75 در T02) کوچکتر شدن استاپ‌ها نیست! میانگین رویداد STOP در T05 حتی -$2.01 بدتر از T02 است (-$305.98 در برابر -$303.97). دلیل عدد -$104.17 آن است که T05 تعداد ۹۰ معامله TP با سود غیرمثبت (در اثر سواپ در گام‌های ۴ و ۵؛ ۲.۶۴٪ از TPها در برابر ۱.۸۶٪ در T02) تولید کرده که مخرج «معاملات منفی» را به ۱۳۳ بالا برده است.",
        st["body"],
    ))

    # Add Step Progression Table right below Section 2 on Page 2 so Page 2 is cleanly filled and Page 3 holds Chart 1 + DD Table with zero spillover!
    story.append(Spacer(1, 4))
    story.append(fa_p("مقایسه نرخ پیشرفت گام‌ها (Step 2 تا Step 5) و ساختار سود/زیان هر گام (وظیفه ۳):", st["h2"]))
    s_headers = ["گام نهایی / تجمعی (مخرج تکمیل‌شده)", "T00 (N=6,694)", "T02 (N=3,535)", "T01 (N=2,151)", "T05 (N=3,457)"]
    s_w = [62 * mm, 30 * mm, 30 * mm, 30 * mm, 30 * mm]
    s_rows = [
        ["نرخ رسیدن به گام ۲+ (Step 2+)", f"{g('T00','Step2Plus_Rate_Comp_Pct'):.2f}%", f"{g('T02','Step2Plus_Rate_Comp_Pct'):.2f}%", f"{g('T01','Step2Plus_Rate_Comp_Pct'):.2f}%", f"{g('T05','Step2Plus_Rate_Comp_Pct'):.2f}%"],
        ["نرخ رسیدن به گام ۳+ (Step 3+)", f"{g('T00','Step3Plus_Rate_Comp_Pct'):.2f}%", f"{g('T02','Step3Plus_Rate_Comp_Pct'):.2f}%", f"{g('T01','Step3Plus_Rate_Comp_Pct'):.2f}%", f"{g('T05','Step3Plus_Rate_Comp_Pct'):.2f}%"],
        ["نرخ رسیدن به گام ۴+ (Step 4+)", f"{g('T00','Step4Plus_Rate_Comp_Pct'):.2f}% (756)", f"{g('T02','Step4Plus_Rate_Comp_Pct'):.2f}% (359)", f"{g('T01','Step4Plus_Rate_Comp_Pct'):.2f}% (210)", f"{g('T05','Step4Plus_Rate_Comp_Pct'):.2f}% (346)"],
        ["نرخ رسیدن به گام ۵ (Step 5)", f"{g('T00','Step5_Rate_Comp_Pct'):.2f}% (278)", f"{g('T02','Step5_Rate_Comp_Pct'):.2f}% (124)", f"{g('T01','Step5_Rate_Comp_Pct'):.2f}% (69)", f"{g('T05','Step5_Rate_Comp_Pct'):.2f}% (119)"],
        ["سود خالص گام ۱ (میانگین هر TP گام ۱)", "+$6,258.65 ($2.28)", "+$3,487.68 ($2.37)", "+$2,376.98 ($2.62)", "+$3,326.96 ($2.24)"],
        ["سود خالص گام ۲ (میانگین هر TP گام ۲)", "+$14,098.40 ($6.78)", "+$7,233.06 ($6.59)", "+$4,401.54 ($6.57)", "+$6,496.78 ($5.99)"],
        ["سود خالص گام ۳ (تعداد استاپ در گام ۳)", "+$3,785.12 (10)", "+$2,279.61 (5)", "+$992.56 (4)", "+$1,905.80 (4)"],
        ["نتیجه خالص گام ۴ (استاپ / نرخ استاپ گام ۴)", "-$7,408.04 (26 | 5.44%)", "-$1,919.04 (7 | 2.98%)", "-$1,086.12 (4 | 2.84%)", "-$2,790.94 (10 | 4.41%)"],
        ["نتیجه خالص گام ۵ (استاپ / نرخ استاپ گام ۵)", "-$27,403.35 (89 | 32.0%)", "-$10,243.35 (33 | 26.6%)", "-$5,238.09 (17 | 24.6%)", "-$9,163.63 (29 | 24.4%)"],
    ]
    story.append(make_styled_table(s_headers, s_rows, s_w, st, highlight_rows={5: RED_BG, 7: AMBER_BG, 8: RED_BG}))
    story.append(Spacer(1, 3))
    story.append(fa_p(
        "یافته ساختاری گام‌ها: هر سه فیلتر نرخ رسیدن به گام ۴+ را از 11.29% در T00 به محدوده 9.76%–10.16% و نرخ گام ۵ را از 4.15% به 3.21%–3.51% کاهش می‌دهند (و T05 نرخ گام ۴+ و گام ۵ را حتی اندکی بهتر از T02 مهار می‌کند: 10.01% و 3.44%). اما افت درآمدی T05 در گام‌های ۱، ۲ و ۳ رخ می‌دهد: میانگین سود هر TP گام ۲ در T05 به $5.99 سقوط کرده (در برابر $6.59 در T02 و $6.57 در T01؛ افت ۹.۱٪)، و گام ۳ نیز -$641.43 درآمد TP کمتری نسبت به T02 تولید کرده است.",
        st["body"],
    ))

    # =========================================================================
    # SECTION 3: DRAWDOWN & CAPITAL SEPARATION (Task 4) — CLEAN FULL PAGE 3!
    # =========================================================================
    story.append(PageBreak())
    story.append(fa_p("۳. ممیزی افت سرمایه (Drawdown) و جداسازی اثر سرمایه $100,000 از فیلتر (وظیفه ۴)", st["h1"]))
    story.append(embed_chart(
        CHART_DIR / "fig01_equity_curves_and_drawdown.png",
        "شکل ۱: منحنی مانده محقق‌شده چهارگانه (سرمایه پژوهشی $100,000 شامل -$151.41 بسته اجباری EOT) و نمودار افت سرمایه زیرآب — همراه با یادآوری مقیاس ۱۰ برابری %DD در سرمایه $100k نسبت به مرجع $10k.",
        st,
        max_h_mm=106.0,
    ))

    t3_headers = ["شاخص افت سرمایه و بقا (فقط داده‌های مستند)", "T00", "T02", "T01", "T05"]
    t3_w = [66 * mm, 29 * mm, 29 * mm, 29 * mm, 29 * mm]
    t3_rows = [
        ["حداکثر افت مانده محقق‌شده (Realized Balance MaxDD $)", "$11,026.52", "$2,374.77", "$1,080.89", "$1,839.74"],
        ["درصد افت مانده نسبت به سرمایه پژوهشی $100,000", "11.03%", "2.37%", "1.08%", "1.84%"],
        ["درصد افت مانده نسبت به مرجع تاریخی $10,000 (مقیاس ۱۰×)", "110.27% (نابودی)", "23.75%", "10.81%", "18.40%"],
        ["کران پایین افت اکوئیتی مشاهده‌شده R34B ($)", "$10,967.56", "$2,441.23", "$1,129.07", "$1,966.27"],
        ["کران پایین R34B به % از $100k / به % از $10k", "10.97% / 109.68%", "2.44% / 24.41%", "1.13% / 11.29%", "1.97% / 19.66%"],
        [
            "بدترین زیان شناور پیش از تریگر استاپ در R35D ($)",
            fmt_usd(float(dd.loc["T00", "R35D_Worst_Single_Setup_Floating_USD"]), 2, False),
            fmt_usd(float(dd.loc["T02", "R35D_Worst_Single_Setup_Floating_USD"]), 2, False),
            fmt_usd(float(dd.loc["T01", "R35D_Worst_Single_Setup_Floating_USD"]), 2, False),
            fmt_usd(float(dd.loc["T05", "R35D_Worst_Single_Setup_Floating_USD"]), 2, False),
        ],
        ["بیشترین MaxDDMoney ثبت‌شده تک‌ستاپ در RX_Labels ($)", "$359.27", "$356.10", "$329.58", "$343.28"],
        ["حداقل مانده محقق‌شده فرضی در حساب $10,000 (لات ثابت)", "-$820.63 (کال‌مارجین)", "$7,736.97", "$9,040.15", "$8,347.10"],
        ["ضریب بازیابی MT5 (Net MT5 / Realized MaxDD)", "-0.981", "+0.289", "+1.199", "-0.205"],
        ["Maximal Equity DD تیک‌به‌تیک MT5 (گزارش HTML/XML)", "ناموجود / غیرقابل اثبات", "ناموجود / غیرقابل اثبات", "ناموجود / غیرقابل اثبات", "ناموجود / غیرقابل اثبات"],
    ]
    story.append(make_styled_table(t3_headers, t3_rows, t3_w, st, highlight_rows={2: RED_BG, 9: AMBER_BG}))
    story.append(Spacer(1, 5))
    story.append(fa_p(
        "تحلیل جداسازی سرمایه و افت سرمایه: در تمام چهار اجرا حجم پایه گرید ثابت (0.01 لات) بوده و افزایش سرمایه به $100,000 هیچ تاثیری بر منطق سیگنال یا اندازه دلاری سود/زیان ندارد، اما دو اثر مهم دارد: (۱) عدد درصدی افت سرمایه را دقیقا ۱۰ برابر کوچکتر نشان می‌دهد و هرگز نباید به اشتباه به عنوان کیفیت فیلتر تفسیر شود؛ (۲) مانع کال‌مارجین شدن اجرای T00 شد (در حساب $10,000 حداقل مانده T00 به -$820.63 می‌رسید). نکته جالب در میان فیلترها آن است که T05 افت سرمایه کمتری از T02 داشت ($1,839.74 در برابر $2,374.77) زیرا T02 در سال‌های 2014–2019 افت تجمعی عمیق‌تری تحمل کرد، در حالی که T05 تا پایان 2023 جلوتر بود و سپس در 2024–2026 افت کرد.",
        st["body"],
    ))

    # =========================================================================
    # SECTION 4: ANNUAL BREAKDOWN (2014-2026) & 2014-2025 vs 2026 (Task 5) — CLEAN FULL PAGE 4!
    # =========================================================================
    story.append(PageBreak())
    story.append(fa_p("۴. تفکیک سالانه عملکرد (2014–2026) و مقایسه رژیم 2014–2025 در برابر 2026 (وظیفه ۵)", st["h1"]))
    story.append(embed_chart(
        CHART_DIR / "fig02_annual_pnl_and_stops_2014_2026.png",
        "شکل ۲: سود خالص تکمیل‌شده سالانه و نرخ استاپ سالانه (2014–2026). T05 تا پایان 2023 جلوتر از T02 بود (+$987.48)، اما در رژیم نوسانی 2024–2026 با شکاف -$2,050.47 از T02 عقب افتاد.",
        st,
        max_h_mm=78.0,
    ))

    a_headers = ["سال / دوره", "T00 Net (Stop)", "T02 Net (Stop)", "T01 Net (Stop)", "T05 Net (Stop)", "T05 − T02 ($)"]
    a_w = [30 * mm, 30.5 * mm, 30.5 * mm, 30.5 * mm, 30.5 * mm, 30 * mm]
    a_rows = []
    for yr in range(2014, 2027):
        row_v = [str(yr)]
        nets = {}
        for r in ["T00", "T02", "T01", "T05"]:
            sub = ann[(ann["Year"] == yr) & (ann["Run"] == r)].iloc[0]
            nets[r] = float(sub["Net_PnL_Completed_USD"])
            row_v.append(f"{fmt_usd(nets[r])} ({int(sub['STOP'])})")
        row_v.append(fmt_usd(nets["T05"] - nets["T02"]))
        a_rows.append(row_v)
    for pname, plbl in [
        ("2014_2025", "جمع 2014–2025"),
        ("2026_YTD", "2026 YTD (تکمیل‌شده)"),
        ("PRE_2026_02_02", "پیش از 2026.02.02"),
        ("POST_2026_02_02", "پس از 2026.02.02"),
    ]:
        row_v = [plbl]
        nets = {}
        for r in ["T00", "T02", "T01", "T05"]:
            sub = per[(per["Period"] == pname) & (per["Run"] == r)].iloc[0]
            nets[r] = float(sub["Net_PnL_Completed_USD"])
            row_v.append(f"{fmt_usd(nets[r])} ({int(sub['STOP'])})")
        row_v.append(fmt_usd(nets["T05"] - nets["T02"]))
        a_rows.append(row_v)
    story.append(make_styled_table(a_headers, a_rows, a_w, st, highlight_rows={12: AMBER_BG, 13: BLUE_BG, 14: GREEN_BG}))
    story.append(Spacer(1, 3))
    story.append(fa_p(
        "واقعیت حیاتی تفکیک 2014–2025 در برابر 2026: در کل دوره ۱۲ساله 2014–2025، تنها T01 سودآور است (+$364.46، PF=1.054) و هم T02 (-$229.31، PF=0.981) و هم T05 (-$680.18، PF=0.938) منفی هستند! به عبارت دیگر، بیش از ۱۰۰٪ سود ۱۲.۶ساله T02 و ۷۴.۸٪ سود T01 از کمتر از ۸ ماه ابتدایی 2026 حاصل شده است (در 2026 میانگین ATR از $0.65 به $3.35 جهش کرد و میانگین هر TP حدود ۵.۵ برابر شد، اما نرخ استاپ نیز به 2.9%–6.9% رسید). در دهه اول (2014–2023)، T05 مجموعاً +$195.74 سود داشت و +$987.48 جلوتر از T02 (-$791.74) بود، اما در 2024–2026 معادل -$420.77 زیان دید در حالی که T02 سود +$1,629.70 ساخت (شکاف -$2,050.47).",
        st["body"],
    ))

    # =========================================================================
    # SECTION 5: STOP OVERLAP (Task 6) & CONCURRENCY + PARADOX BRIDGE (Task 8) — CLEAN 2 PAGES (5 & 6)!
    # =========================================================================
    story.append(PageBreak())
    story.append(fa_p("۵. هم‌پوشانی استاپ‌ها (وظیفه ۶)، اثر هم‌زمانی و پل اقتصادی پارادوکس T05 در برابر T02 (وظیفه ۸)", st["h1"]))
    story.append(embed_chart(
        CHART_DIR / "fig04_stop_overlap_and_step_progression.png",
        "شکل ۳: الگوهای هم‌پوشانی ۱۳۷ سیگنال استاپ یکتا در اجتماع هر چهار اجرا (چپ) و قیف پیشرفت گام‌ها با مخرج یکسان تکمیل‌شده (راست).",
        st,
        max_h_mm=70.0,
    ))

    story.append(fa_p(
        "تحلیل هم‌پوشانی استاپ‌ها (جزئیات کامل در FAM_Phase_5_1_Stop_Overlap.csv): اجتماع تمامی استاپ‌های چهار اجرا دقیقاً ۱۳۷ SignalID یکتا است (T00=125، T02=45، T01=25، T05=43). فقط ۱۴ استاپ «هسته سخت» در هر چهار اجرا هم‌زمان رخ داده‌اند. در مقایسه T05 با T00: اجرای T05 توانسته ۸۸ استاپ از ۱۲۵ استاپ T00 را با فیلتر حذف کند (حذف ۷۰.۴٪ استاپ‌های پایه) و ۳۷ استاپ مشترک دارد، اما ۶ استاپ کاملاً جدید (که در T00 به دلیل هم‌زمانی بایپس شده بودند) به سبد خود اضافه کرده که ۴ مورد از آن‌ها (SignalIDهای 1861، 6672، 6693، 7502) منحصراً فقط در T05 رخ داده‌اند! در مقایسه T05 با T02، هم‌پوشانی استاپ‌ها بسیار پایین است (فقط ۱۹ استاپ مشترک؛ Jaccard=0.275): ۲۴ استاپ T05 در T02 وجود ندارند (۲۱ رد فیلتر + ۳ بایپس هم‌زمانی) و ۲۶ استاپ T02 در T05 وجود ندارند (۲۳ رد فیلتر + ۳ بایپس هم‌زمانی).",
        st["body"],
    ))

    story.append(embed_chart(
        CHART_DIR / "fig03_static_vs_actual_and_paradox_bridge.png",
        "شکل ۴: مقایسه اجرای استاتیک آفلاین در برابر اجرای واقعی MT5 و جریمه ستاپ‌های آزادشده از هم‌زمانی (چپ)؛ پل آبشاری دقیق پارادوکس T05 − T02 = −$1,062.99 با خطای آشتی $0.00 (راست).",
        st,
        max_h_mm=72.0,
    ))

    # Table: Static Offline vs Actual MT5 & Common vs Concurrency-Freed
    c_headers = ["اجرا", "استاتیک آفلاین (N / Stop / Net / PF)", "واقعی MT5 تکمیل‌شده (N / Stop / Net)", "ستاپ مشترک با T00 (N / SR / Net)", "آزادشده از هم‌زمانی (N / SR / Net)", "اختلاف واقعی − استاتیک"]
    c_w = [14 * mm, 38 * mm, 36 * mm, 34 * mm, 34 * mm, 26 * mm]
    c_rows = []
    for r in ["T02", "T01", "T05"]:
        cr = conc_mt5.loc[r]
        c_rows.append([
            r,
            f"{int(cr['Static_Keep_N']):,} / {int(cr['Static_Keep_STOP'])} / {fmt_usd(cr['Static_Keep_Net_USD'])} / {cr['Static_Keep_PF']:.3f}",
            f"{int(cr['Actual_Completed_N']):,} / {int(cr['Actual_Completed_STOP'])} / {fmt_usd(cr['Actual_Completed_Net_USD'])}",
            f"{int(cr['Common_BothOpened_N']):,} / {cr['Common_StopRate_Pct']:.2f}% / {fmt_usd(cr['Common_Net_USD'])}",
            f"{int(cr['ConcFreed_N']):,} / {cr['ConcFreed_StopRate_Pct']:.2f}% / {fmt_usd(cr['ConcFreed_Net_USD'])}",
            fmt_usd(cr["Actual_Minus_Static_Net_USD"]),
        ])
    story.append(make_styled_table(c_headers, c_rows, c_w, st, highlight_rows={2: RED_BG}))
    story.append(Spacer(1, 5))

    # Exact T05 vs T02 Set Decomposition Table (KeepTogether so it never splits awkwardly!)
    b_t05_t02 = bridges[bridges["Pair"] == "T05_minus_T02"]
    pb_headers = ["بخش سبد معاملاتی (T05 در برابر T02)", "تعداد (N)", "استاپ (نرخ %)", "میانگین TP ($)", "میانگین ATR / D", "سود/زیان بخش ($)", "سهم در (T05−T02)"]
    pb_w = [48 * mm, 16 * mm, 24 * mm, 22 * mm, 24 * mm, 24 * mm, 24 * mm]
    pb_map = [
        ("SHARED_BOTH_OPENED (T05∩T02)", "اشتراک هر دو اجرا (T05 و T02)"),
        ("ONLY_T05_B_REJECTED_BY_FILTER", "فقط در T05 (ردشده در فیلتر T02 — 100% Gann=1)"),
        ("ONLY_T05_B_BYPASSED_CONC", "فقط در T05 (بایپس هم‌زمانی در T02)"),
        ("ONLY_T02_A_REJECTED_BY_FILTER", "فقط در T02 (ردشده در فیلتر T05 — 0% Gann=1)"),
        ("ONLY_T02_A_BYPASSED_CONC", "فقط در T02 (بایپس هم‌زمانی در T05)"),
    ]
    pb_rows = []
    for key, fa_lbl in pb_map:
        row = b_t05_t02[b_t05_t02["Bucket"] == key].iloc[0]
        pb_rows.append([
            fa_lbl,
            f"{int(row['N_Completed']):,}",
            f"{int(row['STOP_Count'])} ({row['Stop_Rate_Pct']:.2f}%)",
            f"${row['Avg_TP_USD']:.3f}",
            f"{row['Avg_ATR_M1']:.3f} / {row['Avg_BaseATRDist']:.3f}",
            fmt_usd(row["Bucket_Net_USD"]),
            fmt_usd(row["Contrib_To_A_Minus_B_USD"]),
        ])
    pb_rows.append(["جمع دقیق آشتی (T05 − T02 تکمیل‌شده)", "3,457 vs 3,535", "43 vs 45 (-2)", "$3.788 vs $4.160", "0.807 vs 0.823", "-$225 vs +$838", "-$1,062.99 ($0.00)"])

    story.append(PageBreak())
    story.append(fa_p("تجزیه دقیق سبدی پارادوکس T05 در برابر T02 و ممیزی ۷ خانواده ویژگی (وظایف ۷، ۸ و ۱۲)", st["h1"]))
    story.append(make_styled_table(pb_headers, pb_rows, pb_w, st, highlight_rows={0: GREEN_BG, 1: RED_BG, 5: BLUE_BG}))
    story.append(Spacer(1, 3))
    story.append(fa_p(
        "کشف محوری فاز ۵.۱ در جدول بالا: اشتراک دو فیلتر (T05 و T02 شامل 2,466 ستاپ) عملکردی استثنایی با تنها ۱۹ استاپ (نرخ استاپ 0.7705%) و سود خالص +$4,118.88 دارد! هر دو بخش انحصاری — چه ستاپ‌های فقط-T05 (991 ستاپ، نرخ استاپ 2.42%، زیان -$4,343.91) و چه ستاپ‌های فقط-T02 (1,069 ستاپ، نرخ استاپ 2.43%، زیان -$3,280.95) — به‌شدت زیان‌ده‌اند؛ اما ستاپ‌های انحصاری T05 به دلیل ATR و فاصله گرید کوچکتر (D=1.626 در برابر 1.787) میانگین TP بسیار پایین‌تری دارند ($3.140 در برابر $4.470؛ ۴۲.۴٪ کمتر) در حالی که حد ضرر حساب در حدود -$305 ثابت است! این عدم‌تقارن هندسی مارتینگل FAM دقیقاً -$1,268.52 از درآمد TP را می‌بلعد و کل صرفه‌جویی ۲ استاپ کمتر (+$607.95) را بی‌اثر می‌کند.",
        st["body"],
    ))

    # =========================================================================
    # SECTION 6: 7-FAMILY FEATURE AUDIT & MULTI-DIMENSIONAL SENSITIVITY (Tasks 7 & 12)
    # =========================================================================
    story.append(Spacer(1, 4))
    story.append(fa_p("۶. ممیزی ۷ خانواده ویژگی (وظیفه ۷) و تحلیل حساسیت چندبعدی (وظیفه ۱۲)", st["h1"]))
    story.append(embed_chart(
        CHART_DIR / "fig05_features_and_sensitivity.png",
        "شکل ۵: (A) قوی‌ترین ویژگی‌های پیش‌بینی‌کننده استاپ باقی‌مانده درون T05 از میان ۷ خانواده ویژگی؛ (B) حساسیت به چارک‌های ثابت ATR؛ (C) حساسیت به جهت (انحراف ۲ به ۱ خرید در T05)؛ (D) پارادوکس امتیاز جمعی GannAligned.",
        st,
        max_h_mm=100.0,
    ))

    story.append(PageBreak())
    story.append(fa_p("جدول توزیع و قدرت تفکیک ۷ خانواده ویژگی (RSI, Gann, ADX, DI, EMA200, ATR, RoomAgainstATR_H4):", st["h2"]))
    f_headers = ["خانواده", "ویژگی کلیدی", "میانگین T00", "میانگین T02", "میانگین T01", "میانگین T05", "AUC استاپ در T05 (MWU p)"]
    f_w = [24 * mm, 33 * mm, 19 * mm, 19 * mm, 19 * mm, 19 * mm, 49 * mm]
    key_feat_list = [
        ("RSI", "RSI_M5_Slope5"),
        ("RSI", "H1_RSI"),
        ("Gann", "GannAligned"),
        ("ADX", "M5_ADX"),
        ("DI", "DI_AgainstCount"),
        ("DI", "M5_DIGap"),
        ("EMA200", "CounterEMA200"),
        ("EMA200", "Dir_M15_EMA200DistATR"),
        ("ATR", "ATR_M1"),
        ("ATR", "BaseATRDistance"),
        ("RoomH4", "RoomAgainstATR_H4"),
        ("RoomH4", "RoomAgainstATR_H1"),
    ]
    t05_fd_idx = feat_d[feat_d["Run"] == "T05"].set_index("Feature")
    f_rows = []
    for fam, col in key_feat_list:
        sr = feat_s.loc[col]
        dr = t05_fd_idx.loc[col]
        f_rows.append([
            fam, col,
            f"{sr['T00_Mean']:.3f}", f"{sr['T02_Mean']:.3f}", f"{sr['T01_Mean']:.3f}", f"{sr['T05_Mean']:.3f}",
            f"AUC={dr['AUC_STOP']:.3f} (r={dr['RankBiserial_r_STOP']:+.3f} | p={dr['MWU_p_STOP']:.4f})",
        ])
    story.append(make_styled_table(f_headers, f_rows, f_w, st, highlight_rows={2: AMBER_BG, 8: RED_BG, 10: BLUE_BG}))
    story.append(Spacer(1, 5))

    story.append(fa_p("جمع‌بندی یافته‌های ۷ خانواده ویژگی و تحلیل حساسیت (سال، جهت، رژیم ATR و وضعیت Gann):", st["h2"]))
    sens_bullets = [
        "• جهت معامله (BUY در برابر SELL): فیلترهای T00، T02 و T01 توزیع متعادل ۵۰/۵۰ دارند، اما T05 به دلیل روند صعودی ۱۲ساله طلا دچار انحراف شدید ۶۷.۳٪ خرید (2,327 BUY در برابر 1,130 SELL) شده است. بخش BUY در T05 زیان -$813.77 (نرخ استاپ 1.33%، PF=0.920) تولید کرد و بخش SELL سود +$588.74 (نرخ استاپ 1.06%، PF=1.158) ساخت — دقیقاً به این دلیل که اکثر سیگنال‌های SELL با GannAligned=0 روبه‌رو شدند و تحت آستانه فوق‌سخت RSI <= -1.607 فیلتر گردیدند!",
        "• رژیم نوسان (چارک‌های ثابت ATR پایه T00): در چارک‌های کم‌نوسان Q1 (<=0.309) و Q2 (0.309–0.512) میانگین TP تنها $1.23 تا $2.01 است و هم T02 و هم T05 زیان‌ده‌اند (PF=0.70–0.78). تمامی سودآوری T02 (+$1,805.80، PF=1.268) و T01 (+$1,689.38، PF=1.458) از چارک پرنوسان Q4 (>0.907، میانگین TP~$9.90) می‌آید؛ اما T05 در Q4 با ۲۴ استاپ (نرخ 2.94%) عملاً سر به سر شد (+$46.18، PF=1.006؛ جا ماندن -$1,759.62 نسبت به T02 در Q4).",
        "• پارادوکس وضعیت Gann: در درون T05، معاملات هم‌راستای گن (GannAligned=1؛ N=2,645) زیان -$1,006.05 (PF=0.907) و معاملات خلاف گن (GannAligned=0؛ N=812) سود +$781.02 (PF=1.257) ثبت کردند! این در حالی است که در T02، ستاپ‌های GannAligned=1 با شرط هم‌زمان RSI<=-0.76 (N=1,698) نرخ استاپ 0.883% و سود +$1,656.72 (PF=1.334) داشتند. پس خود Gann M15 مضر نیست؛ ترکیب خطی-جبرانی (Additive) آن با RSI که اجازه ورود به شیب‌های ضعیف/مثبت تا +0.1619 می‌دهد عامل شکست T05 است.",
        "• ریسک باقی‌مانده در استاپ‌های T05: درون T05، خانواده ATR قوی‌ترین تفکیک‌کننده TP از STOP است (ATR_M1 با AUC=0.696، p=1.0e-5؛ میانگین STOP برابر $1.92 در برابر TP برابر $0.79)؛ پس از آن RoomAgainstATR_H1 (AUC=0.396، p=0.019)، RoomAgainstATR_H4 (AUC=0.417، p=0.062؛ استاپ‌ها فضای کمتری در برابر ورود دارند: 3.94 در برابر 5.08 واحد H4 ATR)، فاصله جهت‌دار از EMA200 روی M15 (AUC=0.401، p=0.025) و M5_DIGap (p=0.031) قرار دارند. خانواده ADX به تنهایی تفکیک ضعیفی در درون T05 نشان داد.",
    ]
    for b in sens_bullets:
        story.append(fa_p(b, st["bullet"]))

    # =========================================================================
    # SECTION 7: PROFIT CONCENTRATION (Task 9) & STATISTICAL VALIDATION (Task 10)
    # =========================================================================
    story.append(PageBreak())
    story.append(fa_p("۷. تمرکز سود (حذف ۱۰ و ۲۰ برد برتر)، پایداری سود و اعتبارسنجی آماری (وظایف ۹ و ۱۰)", st["h1"]))
    story.append(embed_chart(
        CHART_DIR / "fig06_concentration_and_statistical_forest.png",
        "شکل ۶: آزمون استرس تمرکز سود و وابستگی به سال 2026 (چپ) و نمودار جنگلی بازه اطمینان ۹۵٪ بوت‌استرپ بلوکی ماهانه (۱۰,۰۰۰ نمونه) و آزمون دقیق فیشر برای اختلاف نرخ استاپ (راست).",
        st,
        max_h_mm=70.0,
    ))

    pc_headers = ["شاخص تمرکز و پایداری سود (مخرج تکمیل‌شده)", "T00", "T02", "T01", "T05"]
    pc_w = [68 * mm, 28.5 * mm, 28.5 * mm, 28.5 * mm, 28.5 * mm]
    pc_rows = [
        ["سود خالص کامل / PF کامل", "-$10,669.22 / 0.728", "+$837.96 / 1.059", "+$1,446.87 / 1.183", "-$225.03 / 0.984"],
        ["مجموع ۱۰ برد برتر (سهم از سود ناخالص | تعداد در 2026)", "$994.14 (3.5% | 9)", "$786.66 (5.2% | 7)", "$741.37 (7.9% | 7)", "$727.64 (5.3% | 7)"],
        ["سود خالص و PF پس از حذف ۱۰ برد برتر (Ex-Top 10)", "-$11,663.36 / 0.703", "+$51.30 / 1.004", "+$705.50 / 1.089", "-$952.67 / 0.931"],
        ["مجموع ۲۰ برد برتر (سهم از سود ناخالص | تعداد در 2026)", "$1,657.49 (5.8% | 13)", "$1,342.02 (8.9% | 15)", "$1,209.73 (12.9% | 13)", "$1,232.53 (9.0% | 14)"],
        ["سود خالص و PF پس از حذف ۲۰ برد برتر (Ex-Top 20)", "-$12,326.71 / 0.686", "-$504.06 / 0.965", "+$237.14 / 1.030", "-$1,457.56 / 0.895"],
        ["ضریب جینی بردها (Gini) / سهم ۱۰ زیان بدتر از زیان ناخالص", "0.598 / 8.0%", "0.592 / 21.8%", "0.587 / 39.2%", "0.601 / 22.8%"],
        ["تعداد سال‌های مثبت (از ۱۳ سال) / پنجره‌های ۲۴ماهه مثبت", "2/13  |  2.3%", "7/13  |  50.4%", "7/13  |  59.7%", "7/13  |  47.3%"],
        ["آزمون حذف تک‌ساله مثبت (LOYO > 0 از ۱۳) / بدترین سال حذف‌شده", "0/13 (2021: -$11,981)", "12/13 (2026: -$229)", "13/13 (2026: +$364)", "5/13 (2022: -$1,007)"],
    ]
    story.append(make_styled_table(pc_headers, pc_rows, pc_w, st, highlight_rows={2: AMBER_BG, 4: RED_BG, 7: GREEN_BG}))
    story.append(Spacer(1, 5))

    story.append(fa_p("جدول جامع اعتبارسنجی آماری زوجی (Fisher Exact دوطرفه، تعدیل Holm، بوت‌استرپ ۱۰,۰۰۰تایی IID و بلوکی ماهانه — بذر 20260501):", st["h2"]))
    sv_headers = ["مقایسه زوجی", "اختلاف استاپ (pp)", "Fisher p (Holm)", "CI 95% بلوکی استاپ", "اختلاف گام ۴+ (Fisher p)", "اختلاف PF (CI 95% بلوکی)", "معناداری بلوکی ۹۵٪"]
    sv_w = [21 * mm, 21 * mm, 25 * mm, 27 * mm, 25 * mm, 39 * mm, 24 * mm]
    sv_rows = []
    for cmp_name in ["T02_vs_T00", "T01_vs_T00", "T05_vs_T00", "T05_vs_T02", "T05_vs_T01", "T01_vs_T02"]:
        r_sr = sval[(sval["Metric"] == "Stop_Rate_Completed") & (sval["Comparison"] == cmp_name)].iloc[0]
        r_s4 = sval[(sval["Metric"] == "Step4Plus_Rate_Completed") & (sval["Comparison"] == cmp_name)].iloc[0]
        r_pf = sval[(sval["Metric"] == "Profit_Factor_Completed") & (sval["Comparison"] == cmp_name)].iloc[0]
        sig_txt = "معنادار (استاپ و PF)" if (r_sr["Sig_BlockBoot_95"] and r_pf["Sig_BlockBoot_95"]) else "غیرمعنادار"
        sv_rows.append([
            cmp_name.replace("_vs_", " vs "),
            f"{r_sr['Diff_A_minus_B']:+.2f} pp",
            f"{r_sr['Fisher_p_TwoSided']:.4f} ({r_sr['Fisher_p_Holm6']:.3f})",
            f"[{r_sr['MonthlyBlock_Boot_CI95_Lo']:+.2f}, {r_sr['MonthlyBlock_Boot_CI95_Hi']:+.2f}]",
            f"{r_s4['Diff_A_minus_B']:+.2f} pp (p={r_s4['Fisher_p_TwoSided']:.3f})",
            f"{r_pf['Diff_A_minus_B']:+.3f} [{r_pf['MonthlyBlock_Boot_CI95_Lo']:+.3f}, {r_pf['MonthlyBlock_Boot_CI95_Hi']:+.3f}]",
            sig_txt,
        ])
    story.append(make_styled_table(sv_headers, sv_rows, sv_w, st, highlight_rows={0: GREEN_BG, 1: GREEN_BG, 2: GREEN_BG}))

    # Clean Final Page 9: Statistical Interpretation + Section 8 Conclusions & Deliverables!
    story.append(PageBreak())
    story.append(fa_p("تفسیر دقیق اعتبارسنجی آماری و بازه‌های اطمینان تک‌اجرایی:", st["h1"]))
    story.append(fa_p(
        "(۱) هر سه فیلتر T02، T01 و T05 در مقایسه با خط پایه T00 کاهش معنادار نرخ استاپ (Fisher p = 0.021–0.028؛ CI بلوکی ماهانه کاملاً منفی)، کاهش معنادار گام ۴+ در بوت‌استرپ بلوکی ماهانه، و جهش معنادار PF و امید ریاضی (Holm p = 0.007–0.039) ایجاد می‌کنند. آزمون زوجی مک‌نمار (McNemar) روی کل فضای ۷,۶۳۷ سیگنال نیز p < 1e-15 را در برابر T00 تایید می‌کند.",
        st["body"],
    ))
    story.append(fa_p(
        "(۲) اما در مقایسه بین خود سه فیلتر (T05 vs T02، T05 vs T01، T01 vs T02)، هیچ‌یک از اختلاف‌های نرخ استاپ (Fisher p = 0.80–0.92)، نرخ گام ۴+ (p = 0.65–0.84)، ضریب سود PF و امید ریاضی در سطح α=0.05 معنادار نیستند! (توجه: آزمون مک‌نمار در سطح تعداد مطلق استاپ‌های فضای ۷,۶۳۷تایی معناداری T01 در برابر T02 و T05 را نشان می‌دهد که بازتاب حجم معامله کمتر T01 است، نه اختلاف نرخ استاپ).",
        st["body"],
    ))
    story.append(fa_p(
        "(۳) بازه‌های اطمینان ۹۵٪ تک‌اجرایی PF در بوت‌استرپ بلوکی ماهانه (۱۰,۰۰۰ نمونه روی ۱۵۲ ماه تقویمی) — T00: [0.615, 0.879]، T02: [0.819, 1.415]، T01: [0.843, 1.801]، T05: [0.750, 1.341] — و بازه‌های اطمینان امید ریاضی تک‌معامله — T00: [-$2.64, -$0.58]، T02: [-$0.90, +$1.30]، T01: [-$0.78, +$1.99]، T05: [-$1.27, +$1.02] — ثابت می‌کنند که تنها T00 به‌طور قطعی زیر آستانه سر به سر (PF=1.0) قرار دارد و برای اثبات آماری PF > 1.0 در T01 یا گیت‌های ترکیبی فاز بعدی، داده‌های خارج از نمونه (Out-of-Sample) یا بهبود ساختاری نسبت TP/STOP ضروری است.",
        st["body"],
    ))

    story.append(Spacer(1, 5))
    story.append(fa_p("۸. جمع‌بندی علمی فاز ۵.۱، ردیابی فایل‌های خروجی و جهت‌گیری تشخیصی برای فاز ۵.۲", st["h1"]))
    story.append(make_callout(
        "نتیجه‌گیری‌های مستند و بدون جهت‌گیری (مبتنی بر ۱۲ وظیفه بازتولیدپذیر فاز ۵.۱):",
        [
            "۱. رتبه‌بندی مستند چهار اجرا روی داده‌های واقعی MT5: (رتبه ۱) T01_RSI_30 (بیشترین سود +$1,295.46، بهترین PF=1.183، کمترین MaxDD=$1,080.89، تنها اجرای مقاوم در برابر حذف ۲۰ برد برتر و 13/13 LOYO)؛ (رتبه ۲) T02_RSI_50 (سود +$686.55، PF=1.059، اما شکننده: منفی در 2014–2025 و منفی در Ex-Top 20)؛ (رتبه ۳) T05_RSI_Gann_50 (زیان -$376.44، PF=0.984، اگرچه MaxDD آن $1,839.74 کوچکتر از T02 است، اما افت میانگین TP به $3.79 و جریمه هم‌زمانی -$1,354.63 آن را زیان‌ده کرد)؛ (رتبه ۴) T00_Baseline_OFF (زیان‌ده ساختاری -$10,820.63، PF=0.728، MaxDD=$11,026.52).",
            "۲. درس مهندسی حیاتی از مقایسه استاتیک در برابر واقعی MT5: هیچ فیلتر سیگنالی در سیستم‌های گرید/مارتینگل دارای محدودیت هم‌زمانی (Same-Direction Concurrency) نباید تنها با حذف استاتیک روی جدول T00 ارزیابی شود؛ ستاپ‌های آزادشده از هم‌زمانی در هر سه فیلتر نرخ استاپ ۳.۲ تا ۵.۱ برابر بیشتر از ستاپ‌های مشترک داشتند و بین -$946 تا -$1,355 از سود واقعی را بلعیدند.",
            "۳. فرضیه تشخیصی برای فاز ۵.۲ (صرفاً مشاهده درون‌نمونه‌ای از داده‌های موجود، نه بک‌تست جدید): (الف) جایگزینی امتیاز جمعی-جبرانی B3 با گیت عطفی/شرطی (AND) که هرگز به شیب مثبت RSI اجازه ورود ندهد (درون داده‌های موجود، اشتراک T05 و T02 شامل 2,466 ستاپ دارای نرخ استاپ 0.77% و سود +$4,118.88 بود)؛ (ب) رسیدگی به عدم‌تقارن ATR و حد ضرر ثابت -$300 در چارک‌های Q1/Q2 (زیان‌ده به دلیل TP=$1.23–$2.01) و بررسی فیلترهای غیرهم‌بسته باقی‌مانده (RoomAgainstATR_H1/H4 و فاصله جهت‌دار از EMA200 روی M15) با حفظ کامل پروتکل Walk-Forward / OOS.",
            "۴. بازتولیدپذیری کامل و صحت کریپتوگرافیک: تمامی نتایج، ۶ نمودار ۳۰۰DPI، فایل اکسل ۱۲شیته FAM_Phase_5_1_Four_Way_Comparison.xlsx، سه فایل CSV استاندارد درخواستی (Stop_Overlap، Annual_Comparison، Statistical_Validation)، دیتاست مستقل ۳,۴۵۸تایی T05 و ۶ اسکریپت پایتون در پوشه جدید FAM_Phase_5_1_Four_Way_Audit/ همراه با مانیفست SHA-256 ثبت شده‌اند بدون آنکه هیچ فایل پیشینی تغییر یا بازنویسی شود.",
        ],
        st,
        bg=GREEN_BG,
        border=GREEN_DARK,
    ))
    story.append(Spacer(1, 6))
    # Compact Deliverables & Reproducibility Register Table on final page
    deliv_headers = ["فایل تحویلی در پوشه FAM_Phase_5_1_Four_Way_Audit/", "کاربرد و پوشش وظایف فاز ۵.۱"]
    deliv_w = [76 * mm, 106 * mm]
    deliv_rows = [
        ["FAM_Phase_5_1_Four_Way_Comparison_FA.pdf / .md", "گزارش جامع فارسی (PDF و Markdown) پوشش‌دهنده هر ۱۲ وظیفه + ۶ نمودار ۳۰۰DPI"],
        ["FAM_Phase_5_1_Four_Way_Comparison.xlsx", "فایل اکسل ۱۲ شیته با فرمول آشتی $0.00، جداول کامل سالانه، استاپ، ویژگی و آمار"],
        ["FAM_Phase_5_1_Stop_Overlap.csv", "ثبت کامل ۱۳۷ سیگنال استاپ یکتا در اجتماع هر چهار اجرا (وظیفه ۶)"],
        ["FAM_Phase_5_1_Annual_Comparison.csv", "تفکیک کامل عملکرد سالانه 2014–2026 هر چهار اجرا با مخرج یکسان (وظیفه ۵)"],
        ["FAM_Phase_5_1_Statistical_Validation.csv", "آزمون دقیق فیشر، Holm/FDR و بوت‌استرپ ۱۰,۰۰۰تایی IID و بلوکی ماهانه (وظیفه ۱۰)"],
        ["results/13_t05_auditable_setup_dataset_3458.csv", "دیتاست مستقل قابل ممیزی ۳,۴۵۸ ستاپ بازشده T05 با ۷۱ ستون (وظیفه ۱)"],
        ["scripts/01..06_*.py + FAM_Phase_5_1_SHA256_Manifest.csv", "۶ اسکریپت پایتون کاملاً بازتولیدپذیر + مانیفست کریپتوگرافیک SHA-256 کل پوشه"],
    ]
    story.append(make_styled_table(deliv_headers, deliv_rows, deliv_w, st))

    # Build PDF
    pdf_path = OUT_DIR / "FAM_Phase_5_1_Four_Way_Comparison_FA.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=MARGIN_L,
        rightMargin=MARGIN_R,
        topMargin=MARGIN_T,
        bottomMargin=MARGIN_B,
        title="FAM Phase 5.1 Four-Way Independent Comparative Audit (T00, T02, T01, T05)",
        author="FAM Independent Quantitative Audit — Phase 5.1",
    )
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"[06] Built Persian RTL PDF: {pdf_path.name} ({pdf_path.stat().st_size:,} B)")

    # =========================================================================
    # ALSO WRITE FULL PERSIAN MARKDOWN COMPANION REPORT
    # =========================================================================
    md_lines = [
        "# گزارش جامع ممیزی تطبیقی چهارگانه مستقل — فاز ۵.۱ (FAM Phase 5.1)",
        "",
        "> **مرجع کد:** `FAM_Research_5_0_Fix1` (`v9.243`) | **اجراهای واقعی MT5:** `T00` (`New1`)، `T02` (`New2`)، `T01` (`New3`)، `T05` (`New4`)  ",
        "> **نماد و بازه:** `XAUUSD, M1` (`2014.01.01–2026.08.20`، `556,507,598` تیک، `4,131,559` کندل) | **سرمایه پژوهشی:** `$100,000` (`1:100`)  ",
        "> **بازتولیدپذیری:** ۱۰۰٪ از اسکریپت‌های `scripts/01` تا `scripts/06` با خطای آشتی `$0.00` (بدون اجرای هیچ بک‌تست جدید و بدون تغییر کد یا `.set`)",
        "",
        "---",
        "",
        "## ۱. خلاصه مدیریتی و حکم نهایی فاز ۵.۱",
        "",
        "- **یکپارچگی و اصالت آرشیوها:** هر چهار آرشیو با موفقیت `100%` در بررسی CRC32 (`T00: 155/155`، `T02: 68/68`، `T01: 48/48`، `T05: 66/66`) و انطباق `227/227` پارامتر (`0` مغایرت با فایل‌های `.set` فریز شده) تایید شدند.",
        "- **آشتی حسابداری `$0.00`:** در هر چهار اجرا، دقیقاً `1` معامله سانسورشده پایان تست (`EOT_OPEN`، بازشده در `2026.08.20 13:47:00` و بسته‌شده اجباری در `23:59:57` با زیان دقیق `-$151.41`) وجود دارد و رابطه `Completed_Net + (-$151.41) == MT5_Final_Balance - $100,000.00` با باقیمانده دقیق `$0.00` برقرار است.",
        "- **افشای صریح اقلام ناموجود و غیرقابل اثبات:** فایل‌های باینری ویندوزی `.ex5`، فایل `.set` آرشیوشده در زمان اجرا و گزارش `HTML/XML` متاتریدر در `New1–New4` وجود ندارند. بنابراین `MT5 Maximal Equity Drawdown` تیک‌به‌تیک و `SHA-256` باینری (و علت دقیق اختلاف `-218 B` میان `3,553,174 B` در `New1/New2` و `3,552,956 B` در `New3/New4`) غیرقابل اثبات بوده و حدس زده نشده‌اند. در عوض `Realized Balance MaxDD` دقیق و کران پایین `R34B Observed Equity MaxDD` گزارش شده‌اند.",
        "- **جداسازی سرمایه `$100,000` از کارایی فیلتر:** افزایش سرمایه به `$100,000` به‌طور صرفاً حسابی درصد افت سرمایه (`%DD`) را `10×` کوچکتر از مرجع تاریخی `$10,000` نشان می‌دهد و روی `T00` از کال‌مارجین حساب جلوگیری کرده است (`MaxDD = $11,026.52` معادل `110.27%` از `$10,000`).",
        "",
        "## ۲. مقایسه چهارگانه با مخرج یکسان (وظایف ۱، ۲، ۴ و ۱۱)",
        "",
        "| شاخص | T00 (OFF) | T02 (RSI-50) | T01 (RSI-30) | T05 (RSI+Gann-50) |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in t2_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")

    md_lines += [
        "",
        "## ۳. پیشرفت گام‌ها (Step 1 تا Step 5) و افت سرمایه (وظایف ۳ و ۴)",
        "",
        "| گام / شاخص افت سرمایه | T00 | T02 | T01 | T05 |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in s_rows + t3_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")

    md_lines += [
        "",
        "## ۴. عملکرد سالانه (2014–2026) و تفکیک 2014–2025 در برابر 2026 (وظیفه ۵)",
        "",
        "| سال / دوره | T00 Net (Stop) | T02 Net (Stop) | T01 Net (Stop) | T05 Net (Stop) | T05 − T02 ($) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in a_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} |")

    md_lines += [
        "",
        "## ۵. هم‌پوشانی استاپ‌ها (وظیفه ۶)، اثر هم‌زمانی و پل پارادوکس T05 در برابر T02 (وظیفه ۸)",
        "",
        "- **اجتماع کل استاپ‌ها:** `137` سیگنال یکتا (`T00=125`, `T02=45`, `T01=25`, `T05=43`)، شامل `14` استاپ هسته در هر ۴ اجرا، `4` استاپ منحصربه‌فرد فقط در `T05` و `6` استاپ آزادشده از هم‌زمانی در `T05` که در `T00` باز نشده بودند (`FAM_Phase_5_1_Stop_Overlap.csv`).",
        "- **تفکیک استاتیک آفلاین در برابر اجرای واقعی MT5:**",
        "",
        "| اجرا | استاتیک آفلاین (N / Stop / Net / PF) | واقعی MT5 تکمیل‌شده (N / Stop / Net) | ستاپ مشترک با T00 (N / SR / Net) | آزادشده از هم‌زمانی (N / SR / Net) | اختلاف واقعی − استاتیک |",
        "|---|---|---|---|---|---:|",
    ]
    for r in c_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} |")

    md_lines += [
        "",
        "- **تجزیه دقیق `$0.00` پارادوکس `T05 − T02 = -$1,062.99`:**",
        "  1. فشرده‌شدن سود واحد هر TP (`$3.7880` در برابر `$4.1595` روی `3,414` TP): **`-$1,268.52`**",
        "  2. تعداد TP کمتر (`3,414` در برابر `3,490`؛ `-76` TP): **`-$316.13`**",
        "  3. صرفه‌جویی ۲ استاپ کمتر (`43` در برابر `45`): **`+$607.95`**",
        "  4. میانگین زیان استاپ اندکی بزرگتر (`-$305.98` در برابر `-$303.97`): **`-$86.29`**",
        "  - **جمع کل = `-$1,062.99` (خطای آشتی `$0.00`)**",
        "  - اشتراک دو اجرا (`T05 ∩ T02`، `2,466` معامله): **`+$4,118.88`** (`19` استاپ، نرخ استاپ **`0.7705%`**). هر دو بخش انحصاری زیان‌ده‌اند (`ONLY_T05 = -$4,343.91` با `Avg_TP = $3.164`؛ `ONLY_T02 = -$3,280.95` با `Avg_TP = $4.453`).",
        "",
        "## ۶. ممیزی ۷ خانواده ویژگی (وظیفه ۷) و تحلیل حساسیت (وظیفه ۱۲)",
        "",
        "| خانواده | ویژگی | T00 Mean | T02 Mean | T01 Mean | T05 Mean | تفکیک TP vs STOP در T05 |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for r in f_rows:
        md_lines.append(f"| {r[0]} | `{r[1]}` | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |")

    md_lines += [
        "",
        "### نکات حساسیت (Direction, ATR Quartile, Gann Status):",
        "- **انحراف جهت ۲ به ۱ در T05:** `BUY = 2,327` (`67.3%`، خالص `-$813.77`، `PF=0.920`) در برابر `SELL = 1,130` (`32.7%`، خالص `+$588.74`، `PF=1.158`).",
        "- **چارک‌های ثابت ATR (`T00`):** در `Q4_High (>0.907)` اجرای `T02` معادل `+$1,805.80` (`PF=1.268`) و `T01` معادل `+$1,689.38` (`PF=1.458`) ساختند، اما `T05` به تنها `+$46.18` (`PF=1.006`، `24` استاپ) بسنده کرد.",
        "- **پارادوکس Gann در T05:** `GannAligned=1` (پذیرش شیب RSI تا `+0.1619`، `N=2,645`): **`-$1,006.05`** (`PF=0.907`)؛ `GannAligned=0` (الزام شیب RSI تا `-1.6072`، `N=812`): **`+$781.02`** (`PF=1.257`).",
        "",
        "## ۷. تمرکز سود (وظیفه ۹) و اعتبارسنجی آماری (وظیفه ۱۰)",
        "",
        "| شاخص تمرکز / پایداری | T00 | T02 | T01 | T05 |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in pc_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")

    md_lines += [
        "",
        "| مقایسه زوجی | Δ نرخ استاپ | Fisher p (Holm) | CI 95% بلوکی ماهانه (استاپ) | Δ گام ۴+ (Fisher p) | Δ PF (CI 95% بلوکی ماهانه) | وضعیت معناداری |",
        "|---|---:|---:|---|---|---|---:|",
    ]
    for r in sv_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |")

    md_lines += [
        "",
        "- **بازه‌های اطمینان ۹۵٪ تک‌اجرایی PF (بوت‌استرپ بلوکی ماهانه ۱۰,۰۰۰ نمونه، ۱۵۲ ماه):** `T00: [0.615, 0.879]` | `T02: [0.819, 1.415]` | `T01: [0.843, 1.801]` | `T05: [0.750, 1.341]`.",
        "- **فایل‌های همراه در همین پوشه:** `FAM_Phase_5_1_Four_Way_Comparison_FA.pdf`، `FAM_Phase_5_1_Four_Way_Comparison.xlsx`، `FAM_Phase_5_1_Stop_Overlap.csv`، `FAM_Phase_5_1_Annual_Comparison.csv`، `FAM_Phase_5_1_Statistical_Validation.csv`، `results/13_t05_auditable_setup_dataset_3458.csv`، ۶ نمودار ۳۰۰DPI و `FAM_Phase_5_1_SHA256_Manifest.csv`.",
        "",
    ]
    md_path = OUT_DIR / "FAM_Phase_5_1_Four_Way_Comparison_FA.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"[06] Built Persian Markdown companion: {md_path.name} ({md_path.stat().st_size:,} B)")


def build_and_verify_manifest() -> None:
    manifest_path = OUT_DIR / "FAM_Phase_5_1_SHA256_Manifest.csv"
    rows = []
    for p in sorted(OUT_DIR.rglob("*")):
        if not p.is_file():
            continue
        if p.resolve() == manifest_path.resolve():
            continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while True:
                blk = f.read(1 << 20)
                if not blk:
                    break
                h.update(blk)
        rel = p.relative_to(OUT_DIR).as_posix()
        rows.append({
            "Relative_Path": rel,
            "Size_Bytes": p.stat().st_size,
            "SHA256": h.hexdigest(),
        })
    df_m = pd.DataFrame(rows)
    df_m.to_csv(manifest_path, index=False)

    # Immediate read-back self-verification
    df_chk = pd.read_csv(manifest_path)
    for row in df_chk.itertuples(index=False):
        fp = OUT_DIR / row.Relative_Path
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        assert actual == row.SHA256, f"SHA256 mismatch on {row.Relative_Path}!"
    print(f"[06] Generated & verified {manifest_path.name}: {len(df_chk)} files hashed, 0 mismatches.")


def main() -> None:
    build_pdf_and_md()
    build_and_verify_manifest()
    print("[06] DONE.")


if __name__ == "__main__":
    main()
