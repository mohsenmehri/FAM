"""
r06_build_pdf_and_impl_plan.py
Generates:
  1) deliverables/FAM_Final_Research_FA.pdf  (Flawless RTL Persian quantitative research monograph
     with line-wrapped bidi shaping, all 12 tasks, 3-tier evidence separation, 10 high-DPI charts,
     executive tables, rejected hypotheses log, and engineering roadmap)
  2) deliverables/FAM_Implementation_Plan_FA.md (Actionable MQL5 architecture & MT5 testing plan,
     without modifying existing EA code or main branch)
  3) deliverables/README_FA.md (Package inventory & reproducibility instructions)
"""
from __future__ import annotations

import pathlib
import re
import numpy as np
import pandas as pd

import arabic_reshaper
from bidi.algorithm import get_display

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Register DejaVu Sans (full Persian/Arabic + Latin + math glyph coverage)
FONT_DIR = pathlib.Path("/usr/share/fonts/truetype/dejavu")
pdfmetrics.registerFont(TTFont("FaSans", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("FaSansBold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("FaMono", str(FONT_DIR / "DejaVuSansMono.ttf")))

NAVY = colors.HexColor("#0F2544")
BLUE = colors.HexColor("#1D4ED8")
TEAL = colors.HexColor("#0D9488")
RED = colors.HexColor("#B91C1C")
AMBER = colors.HexColor("#B45309")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BG_LIGHT = colors.HexColor("#F8FAFC")
BG_CALLOUT = colors.HexColor("#EFF6FF")
BG_WARN = colors.HexColor("#FEF3C7")
BG_DANGER = colors.HexColor("#FEE2E2")
BG_GOOD = colors.HexColor("#DCFCE7")
BORDER_COL = colors.HexColor("#CBD5E1")

RESHAPER = arabic_reshaper.ArabicReshaper({
    "delete_harakat": False,
    "support_ligatures": True,
    "shift_harakat_position": False,
})


def _shape_line(line: str) -> str:
    """Shape a single already-wrapped line cleanly for ReportLab RTL rendering.
    CRITICAL: Run bidi BEFORE XML-escaping &, <, > so entities are NEVER reversed!
    """
    if not line.strip():
        return ""
    s = line
    if re.search(r"[\u0600-\u06FF]", s):
        s = get_display(RESHAPER.reshape(s), base_dir="R")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fa_wrap(text: str, font_name: str, font_size: float, max_width_pt: float) -> str:
    """
    Logical word-wrap in Persian/mixed text BEFORE bidi reordering so multi-line
    RTL paragraphs NEVER reverse their line order or get re-wrapped by ReportLab!
    """
    safe_w = max(24.0, max_width_pt * 0.93)
    out_lines = []
    for raw_para in text.split("\n"):
        words = raw_para.strip().split()
        if not words:
            out_lines.append("")
            continue
        cur = []
        for w in words:
            trial = " ".join(cur + [w])
            # Measure actual unescaped shaped width
            vis = get_display(RESHAPER.reshape(trial), base_dir="R") if re.search(r"[\u0600-\u06FF]", trial) else trial
            w_pt = stringWidth(vis, font_name, font_size)
            if cur and w_pt > safe_w:
                out_lines.append(_shape_line(" ".join(cur)))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            out_lines.append(_shape_line(" ".join(cur)))
    return "<br/>".join(out_lines)


def make_styles():
    return {
        "cover_title": ParagraphStyle("cover_title", fontName="FaSansBold", fontSize=18, leading=26, alignment=TA_RIGHT, textColor=colors.white),
        "cover_sub": ParagraphStyle("cover_sub", fontName="FaSans", fontSize=10.5, leading=16.5, alignment=TA_RIGHT, textColor=colors.HexColor("#E2E8F0")),
        "h1": ParagraphStyle("h1", fontName="FaSansBold", fontSize=13, leading=20, alignment=TA_RIGHT, textColor=NAVY, spaceBefore=12, spaceAfter=5),
        "h2": ParagraphStyle("h2", fontName="FaSansBold", fontSize=10.5, leading=16, alignment=TA_RIGHT, textColor=BLUE, spaceBefore=8, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="FaSans", fontSize=9.2, leading=15.5, alignment=TA_RIGHT, textColor=SLATE, spaceAfter=4),
        "bullet": ParagraphStyle("bullet", fontName="FaSans", fontSize=9.0, leading=14.8, alignment=TA_RIGHT, textColor=SLATE, rightIndent=10, spaceAfter=2.5),
        "callout": ParagraphStyle("callout", fontName="FaSans", fontSize=8.9, leading=14.5, alignment=TA_RIGHT, textColor=NAVY),
        "caption": ParagraphStyle("caption", fontName="FaSans", fontSize=8.2, leading=12.5, alignment=TA_CENTER, textColor=MUTED, spaceBefore=2, spaceAfter=8),
        "th": ParagraphStyle("th", fontName="FaSansBold", fontSize=7.6, leading=10.5, alignment=TA_CENTER, textColor=colors.white),
        "td": ParagraphStyle("td", fontName="FaSans", fontSize=7.4, leading=10.2, alignment=TA_CENTER, textColor=SLATE),
        "td_r": ParagraphStyle("td_r", fontName="FaSans", fontSize=7.4, leading=10.2, alignment=TA_RIGHT, textColor=SLATE),
        "td_b": ParagraphStyle("td_b", fontName="FaSansBold", fontSize=7.4, leading=10.2, alignment=TA_CENTER, textColor=NAVY),
    }


def _P(text: str, style: ParagraphStyle, width_pt: float) -> Paragraph:
    return Paragraph(fa_wrap(text, style.fontName, style.fontSize, width_pt - style.leftIndent - style.rightIndent - 4), style)


def _callout_box(title: str, body: str, styles: dict, width_pt: float, bg=BG_CALLOUT, border=BLUE) -> Table:
    content = f"{title}\n{body}"
    p = _P(content, styles["callout"], width_pt - 20)
    t = Table([[p]], colWidths=[width_pt])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.7, border),
        ("LINEAFTER", (0, 0), (0, -1), 3.5, border),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return t


def _styled_table(headers: list[str], rows: list[list[str]], col_widths: list[float], styles: dict, rtl_cols: set[int] | None = None, rtl_order: bool = True) -> Table:
    """When rtl_order=True, reverses columns so column 0 sits on the RIGHT (native Persian table layout!)."""
    rtl_cols = rtl_cols or set()
    if rtl_order:
        n_c = len(headers)
        headers = list(reversed(headers))
        col_widths = list(reversed(col_widths))
        rows = [list(reversed(r)) for r in rows]
        rtl_cols = {n_c - 1 - idx for idx in rtl_cols}
    data = [[Paragraph(fa_wrap(str(h), "FaSansBold", 7.5, w - 6), styles["th"]) for h, w in zip(headers, col_widths)]]
    for r in rows:
        row_cells = []
        for idx, (val, w) in enumerate(zip(r, col_widths)):
            st = styles["td_r"] if idx in rtl_cols else styles["td"]
            row_cells.append(Paragraph(fa_wrap(str(val), st.fontName, st.fontSize, w - 6), st))
        data.append(row_cells)
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER_COL),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            ts.append(("BACKGROUND", (0, i), (-1, i), BG_LIGHT))
    tbl.setStyle(TableStyle(ts))
    return tbl


def _add_fig(img_path: pathlib.Path, caption_fa: str, width_pt: float, styles: dict, max_h_pt: float = 290.0):
    from PIL import Image as PILImage
    with PILImage.open(img_path) as im:
        iw, ih = im.size
    h = width_pt * ih / iw
    w = width_pt
    if h > max_h_pt:
        h = max_h_pt
        w = h * iw / ih
    return KeepTogether([
        RLImage(str(img_path), width=w, height=h),
        _P(caption_fa, styles["caption"], width_pt),
    ])


def _page_decor(canvas, doc):
    canvas.saveState()
    w, h = A4
    if doc.page > 1:
        canvas.setStrokeColor(BORDER_COL)
        canvas.setLineWidth(0.6)
        canvas.line(1.6 * cm, h - 1.3 * cm, w - 1.6 * cm, h - 1.3 * cm)
        canvas.line(1.6 * cm, 1.35 * cm, w - 1.6 * cm, 1.35 * cm)
        canvas.setFont("FaSans", 7.8)
        canvas.setFillColor(MUTED)
        hdr = _shape_line("گزارش جامع پژوهش کمی FAM | ۶,۳۴۱ ستاپ | ۱۰۵ استاپ تحقیقاتی | تفکیک سه‌سطحی شواهد")
        canvas.drawRightString(w - 1.6 * cm, h - 1.08 * cm, hdr)
        ftr_r = _shape_line("شاخه پژوهش: arena/a9d26105-fam (بدون تغییر در کد ربات و شاخه main)")
        canvas.drawRightString(w - 1.6 * cm, 0.85 * cm, ftr_r)
        canvas.drawString(1.6 * cm, 0.85 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(res_dir: pathlib.Path, chart_dir: pathlib.Path, out_pdf: pathlib.Path) -> pathlib.Path:
    styles = make_styles()
    W = A4[0] - 3.2 * cm  # usable width in pt (~504 pt)

    base = pd.read_csv(res_dir / "01_baseline_6341_reconciliation.csv")
    surv = pd.read_csv(res_dir / "03b_post_stop_virtual_loss_and_margin_survival.csv")
    nd = pd.read_csv(res_dir / "04_normalized_d_research.csv")
    t3 = pd.read_csv(res_dir / "05_mtf_6tf_indicators_is_oos_fdr.csv")
    t4 = pd.read_csv(res_dir / "06_divergence_geometry_is_oos_fdr.csv")
    audit = pd.read_csv(res_dir / "08b_stop_105_archetypes_visual_audit.csv")
    val = pd.read_csv(res_dir / "09_filter_validation_master.csv")
    wrc = pd.read_csv(res_dir / "11_multiple_testing_wrc_spa.csv")
    wf = pd.read_csv(res_dir / "12_rolling_walk_forward_2019_2026.csv")
    t3sim = pd.read_csv(res_dir / "14_tier3_hypothetical_adaptive_simulations.csv")

    story = []

    # ==========================================================================
    # PAGE 1: EXECUTIVE COVER PAGE
    # ==========================================================================
    cover_tbl = Table([
        [_P("گزارش جامع و مستقل پژوهش کمی سیستم معاملاتی FAM", styles["cover_title"], W - 24)],
        [_P("تحلیل کامل ۶,۳۴۱ ستاپ معاملاتی، بررسی بصری ۱۰۵ استاپ تحقیقاتی در برابر ۵۲۵ معامله موفق همتا، ممیزی ۶ تایم‌فریم، هندسه واگرایی، ریسک مارجین‌کال، طراحی فیلتر در سه باند حفظ سیگنال (۷۰٪، ۵۰٪، ۳۰٪) و نقشه مهندسی بدون دستکاری کد اصلی", styles["cover_sub"], W - 24)],
        [_P("دوره داده: ۳ ژانویه ۲۰۱۴ تا ۲ فوریه ۲۰۲۶ (۱۲.۱ سال | XAUUSD M1)  |  مجموعه داده: main/New (۱۲۷ فایل تطبیق‌داده‌شده ۱۰۰٪)  |  تاریخ گزارش: دسامبر ۲۰۲۶", styles["cover_sub"], W - 24)],
    ], colWidths=[W])
    cover_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    story.append(cover_tbl)
    story.append(Spacer(1, 7))

    story.append(_callout_box(
        "هشدار روش‌شناختی و تفکیک قطعی سه‌سطحی شواهد (الزام بند ۱۱ و شفافیت کامل علمی):",
        "۱) استاپ ۳۰۰ دلاری در این دیتاست صرفاً یک استاپ تحقیقاتی (Research Stop) برای ثبت اسکرین‌شات و محدود کردن توقف تست است و بخشی از استراتژی اصلی نیست؛ بنابراین ریسک واقعی مارجین‌کال بدون استاپ ۳۰۰ دلاری از فایل تیک‌به‌تیک FAM_R36B_FIX2 استخراج شده است.\n"
        "۲) تمام نتایج این گزارش به صورت مطلق به سه لایه جداگانه تفکیک شده‌اند: [لایه ۱: بک‌تست واقعی MT5]، [لایه ۲: تحلیل زیرمجموعه تاریخی فیلترهای ورود] و [لایه ۳: شبیه‌سازی فرضی مدیریت معامله و لات‌سایزینگ تطبیقی].\n"
        "۳) هر فرضیه ردشده (از جمله Gann، ADX بدون جهت، QualityScore واگرایی، و ادعای مثبت‌شدن سود خالص تنها با فیلتر ورود) با آمار دقیق و بدون سانسور ثبت شده است.",
        styles, W, bg=BG_WARN, border=AMBER,
    ))
    story.append(Spacer(1, 6))

    # Executive KPI Grid on Cover
    story.append(_P("خلاصه مدیریتی و یافته‌های کلیدی (Executive Summary)", styles["h1"], W))
    exec_rows = [
        ["لایه ۱ (واقعی)", "6,341 ستاپ (12,882 پوزیشن)", "105 استاپ تحقیقاتی (1.66%) + 1 استاپ‌اوت بروکر (#6341)؛ سود خالص واقعی -$10,001.37"],
        ["لایه ۱ (R36B)", "زیان مجازی بدون استاپ 300$", "میانه -$744.86 | میانگین -$5,377.74 | صدک 10ام -$9,748.62 | بدترین -$65,264.01 (9/105 بدون بازگشت!)"],
        ["لایه ۱ (2025-26)", "انفجار رژیم قیمت طلا", "با جهش طلا از $1,173 به $5,398 و D از $0.64 به $6.60، نرخ استاپ در ژانویه 2026 به 15.09% رسید!"],
        ["لایه ۱ (تایم‌فریم)", "ممیزی 150 شاخص در 6 TF", "34 شاخص در IS و OOS (با BH-FDR) روی Step4+ تایید شدند (کانون: M15/M30/H1 RSI, CCI, BB, EMA, DI)."],
        ["لایه ۱ (ردشده‌ها)", "ابطال 4 افسانه رایج", "Gann (0/15)، ADX خام (0/6)، 35/36 هندسه واگرایی رد شدند؛ QualityScore بالا حتی Step4+ را بدتر کرد!"],
        ["لایه ۲ (فیلترها)", "باندهای 70%، 50% و 30%", "کاهش واقعی Step4+ با WRC=0.000 و SPA=0.000 و 8/8 فولد WF تایید شد؛ اما سود هر معامله هنوز منفی است!"],
        ["لایه ۳ (تطبیقی)", "لات‌سایز هم‌نوسان + پله 1-2-3-4-6", "تخمین فرضی: کاهش عبور از $300 از 105 به 14-39 و کاهش نقض مارجین $8k از 11 به 1-4 (نیازمند تست MT5)."],
    ]
    story.append(_styled_table(["لایه شواهد", "حوزه یافته", "نتیجه عددی قطعی و تفسیر علمی"], exec_rows, [76, 124, W - 200], styles, rtl_cols={0, 1, 2}))
    story.append(Spacer(1, 6))

    story.append(_callout_box(
        "نتیجه‌گیری راهبردی برای تصمیم‌گیری مهندسی (پاسخ به هدف اصلی پژوهش):",
        "فیلتر ورود (مبتنی بر مقیاس نرمال‌شده D_bps و گارد هم‌جهتی M15/M30/H1) به صورت قطعی و معنادار آماری رسیدن به پله ۴ و ۵ را تا ۲۶٪-۳۷٪ کاهش می‌دهد، اما به تنهایی نمی‌تواند ریسک مارجین‌کال مارتینگل ثابت (1-2-4-8-16 با لات ثابت 0.01 در طلای ۵,۰۰۰ دلاری) را حذف کند. نجات پایدار سیستم FAM مستلزم ترکیب هم‌زمان سه ستون است: (۱) فیلتر ورود کم‌پیچیدگی در یکی از سه باند حفظ سیگنال، (۲) نرمال‌سازی لات بر مبنای D یا قیمت طلا، و (۳) کاهش شیب مارتینگل به 1-2-3-4-6 همراه با کلید قطع اضطراری مقیاس‌پذیر — با بازآزمایی کامل در MT5 Strategy Tester.",
        styles, W, bg=BG_GOOD, border=TEAL,
    ))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 1: TASK 1 — COMPLETE BASELINE 6,341 SETUPS & 105 STOPS RECONCILIATION
    # ==========================================================================
    story.append(_P("فصل ۱ (وظیفه ۱): تحلیل کامل و تطبیق ۱۰۰٪ تمامی ۶,۳۴۱ ستاپ و ۱۰۵ استاپ تحقیقاتی [لایه ۱: بک‌تست واقعی]", styles["h1"], W))
    story.append(_P(
        "تطبیق داده‌ها بین تمامی ۱۸ فایل CSV استخراج‌شده، گزارش ژورنال متاتریدر (20261223.log) و ۱۰۵ تصویر اسکرین‌شات استاپ با دقت ۱۰۰٪ انجام شد. مجموع ستاپ‌های بازشده ۶,۳۴۱ عدد (۱۲,۸۸۲ پوزیشن در پله‌های ۱ تا ۵) است: ۶,۲۳۵ ستاپ با TP بسته شده‌اند (۹۸.۳۳٪)، ۱۰۵ ستاپ به استاپ تحقیقاتی ۳۰۰ دلار رسیده‌اند (۱.۶۶٪؛ ۴۷ خرید و ۵۸ فروش)، و ۱ ستاپ سانسورشده انتهای تست (SetupID=6341 در ۲ فوریه ۲۰۲۶، پله ۲ فروش در قیمت ۴,۶۴۱.۵۸ دلار) با مارجین‌لول -۴.۹۰٪ دچار استاپ‌اوت واقعی بروکر شده و بالانس نهایی حساب ۱۰,۰۰۰ دلاری را دقیقاً به -$1.37 USD رسانده است (جمع Labels برابر -$9,876.80 به علاوه -$124.57 زیان استاپ‌اوت #6341 = -$10,001.37).",
        styles["body"], W,
    ))
    story.append(_P(
        "نکته حیاتی ساختاری: تا سال ۲۰۲۴ (قیمت طلا ۱,۱۷۳ تا ۲,۳۸۱ دلار و میانه D بین ۰.۶۴ تا ۱.۵۸ دلار)، نرخ استاپ بین ۰.۳۵٪ تا ۲.۵۲٪ بود و ۸۱٪ استاپ‌ها در پله ۵ رخ می‌داد. اما با ورود طلا به رژیم پارابولیک ۲۰۲۵ ($3,345، میانه D=$2.85) و ژانویه ۲۰۲۶ ($4,642 تا $5,398، میانه D=$6.60)، نرخ استاپ به ۳.۰۵٪ در ۲۰۲۵ و ۱۵.۰۹٪ فاجعه‌بار در ۲۰۲۶ جهش کرد — در حالی که نرخ رسیدن به پله ۵ اصلاً افزایش نیافته بود (۳.۷۷٪)! دلیل فیزیکی آن کاملاً آشکار است: با لات ثابت 0.01→0.16 و D شش تا دوازده دلاری، حساب در همان پله ۳ (۴ استاپ) یا پله ۴ (۱۶ استاپ) پیش از کارکردن نردبان پله ۵ به سقف ۳۰۰ دلار برخورد می‌کند.",
        styles["body"], W,
    ))

    yr = base[base["GroupType"] == "By_Year"].copy()
    yr["Y"] = yr["Group"].astype(int)
    yr = yr.sort_values("Y")
    yr_rows = []
    for _, r in yr.iterrows():
        yr_rows.append([
            str(r["Group"]), f"{int(r['N']):,}", f"${r['Med_FillPrice']:,.0f}", f"${r['Med_D_USD']:.2f}",
            f"{r['Med_D_bps']:.1f}", f"{r['Step4Plus_Pct']:.2f}%", f"{r['Step5_Pct']:.2f}%",
            f"{int(r['Stops'])} ({r['StopRate_Pct']:.2f}%)", f"${r['NetPnL_USD']:,.1f}", f"{r['PF']:.2f}",
        ])
    story.append(_styled_table(
        ["سال", "تعداد", "میانه طلا", "میانه D", "D_bps", "Step4+", "Step5", "استاپ (٪)", "سود خالص", "PF"],
        yr_rows, [34, 40, 52, 46, 40, 48, 44, 68, 66, 36], styles,
    ))
    story.append(Spacer(1, 6))
    story.append(_add_fig(chart_dir / "fig01_yearly_regime_and_gold_explosion.png", "شکل ۱: روند ۱۲ ساله قیمت طلا و واحد پله D در برابر نرخ Step4+ و انفجار نرخ استاپ تحقیقاتی در رژیم پارابولیک ۲۰۲۵-۲۰۲۶ [لایه ۱].", W, styles, max_h_pt=255))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 2: TASK 6 — MAE, MFE, UNDERWATER, MARGIN & POST-$300 VIRTUAL LOSS
    # ==========================================================================
    story.append(_P("فصل ۲ (وظیفه ۶): تحلیل MAE، MFE، زمان زیرآب، فشار مارجین و زیان مجازی پس از استاپ ۳۰۰ دلاری", styles["h1"], W))
    story.append(_P(
        "از آنجا که استاپ ۳۰۰ دلاری صرفاً تحقیقاتی است و در استراتژی اصلی وجود ندارد، حیاتی‌ترین سوال مدیریت ریسک این است: «اگر استاپ ۳۰۰ دلاری برداشته شود، بر سر ۱۰۵ معامله متوقف‌شده چه می‌آید؟» فایل تیک‌به‌تیک متاتریدر FAM_R36B_FIX2 هر ۱۰۵ استاپ را پس از لحظه ۳۰۰ دلار به صورت مجازی ردیابی کرده است. نتایج هولناک و غیرقابل انکارند: هرچند ۹۶ مورد از ۱۰۵ ستاپ (۹۱.۴٪) در نهایت به هدف بازگشت (MODEL_TARGET_HIT) رسیدند، اما ۹ مورد (۸.۶٪) هرگز بازنگشتند (EOT_CENSORED) و عمق دراودان مجازی در میانه -$744.86، در میانگین -$5,377.74، در صدک ۱۰ام (بدترین ۱۰٪) -$9,748.62 و در بدترین ستاپ تک‌معامله -$65,264.01 ثبت شد!",
        styles["body"], W,
    ))
    story.append(_P(
        "در تحلیل MAE و زمان زیرآب (FAM_R35D): معاملات تمیز پله ۱ تا ۳ میانه MAE تنها ۵ تا ۳۰ دلار و میانه زمان زیرآب زیر ۴۵ دقیقه دارند، اما معاملات پله ۴-۵ و استاپ‌ها ساعت‌ها تا روزها زیرآب می‌مانند (حداکثر زمان زیرآب ثبت‌شده چند صد ساعت) و فشار مارجین در مارتینگل 0.31 لات (در طلای ۵,۰۰۰ دلار معادل ارزش اسمی ۱۵۵,۰۰۰ دلار!) حساب ۱۰,۰۰۰ دلاری را در ۱۱ ستاپ تک‌معامله با افت بیش از ۸۰٪ سرمایه به مارجین‌کال قطعی می‌کشاند.",
        styles["body"], W,
    ))

    surv_rows = []
    for _, r in surv.iterrows():
        surv_rows.append([
            f"${int(r['AccountSize_USD']):,}",
            str(int(r["SingleSetup_DD_ge_50pct_Count"])),
            str(int(r["SingleSetup_MarginCall_80pct_Count"])),
            str(int(r["SingleSetup_TotalBlowup_100pct_Count"])),
            str(r["Survived_All_105_Without300Stop"]),
            f"{r['P90_VirtualDD_PctOfAcct']:.1f}%",
            f"{r['WorstSingleVirtualDD_PctOfAcct']:.1f}%",
        ])
    story.append(_styled_table(
        ["سرمایه حساب", "افت >=50%", "مارجین‌کال >=80%", "کال کامل >=100%", "بقا در کل 105؟", "صدک 90 افت (٪)", "بدترین افت (٪)"],
        surv_rows, [72, 62, 74, 76, 68, 74, 74], styles,
    ))
    story.append(Spacer(1, 6))
    story.append(_add_fig(chart_dir / "fig02_post_stop_virtual_loss_and_survival.png", "شکل ۲: توزیع لگاریتمی زیان مجازی پس از ۳۰۰ دلار (FAM_R36B_FIX2) و منحنی بقای حساب بدون استاپ تحقیقاتی [لایه ۱ و ۳].", W, styles, max_h_pt=210))

    # ==========================================================================
    # SECTION 3: TASK 7 — NORMALIZED D PHYSICS (D_bps, D/ATR, Spread/D)
    # ==========================================================================
    story.append(_P("فصل ۳ (وظیفه ۷): پژوهش جامع نرمال‌سازی D نسبت به قیمت طلا، ATR و اسپرد [تله فیزیکی دوطرفه]", styles["h1"], W))
    story.append(_P(
        "مهم‌ترین کشف ساختاری این پژوهش، کشف «قانون تله فیزیکی دوطرفه» در مقیاس نرمال‌شده D_bps = 10,000 × D / Price است. استفاده از D خام دلاری (مثلاً D >= $1.00) از نظر علمی باطل است، زیرا در طلای ۱,۲۰۰ دلاری فقط ۱۴٪ معاملات را حفظ می‌کند و در طلای ۵,۰۰۰ دلاری ۹۹٪ معاملات را عبور می‌دهد! در مقابل، شاخص بی‌بعد D_bps در هر ۱۲ سال یک قانون یکنواخت شگفت‌انگیز را آشکار می‌کند:\n"
        "• سمت چپ تله (D_bps < 6.5 و Spread/D >= 0.30): نردبان بیش‌ازحد فشرده است و اسپرد ۳۰٪ تا ۶۰٪ فاصله پله را می‌بلعد؛ در نتیجه احتمال سقوط به پله ۴-۵ به اوج خود (Step4+ = 12.9%–14.1% و Step5 = 5.9%–6.5%) و PF به ۰.۳۵–۰.۵۰ سقوط می‌کند (-$7,834 از کل زیان ۱۰,۰۰۰ دلاری!).\n"
        "• سمت راست تله (D_bps >= 22 یا D دلاری >= $3.00): نرخ Step5 عملاً صفر (0.00%) می‌شود، اما به دلیل لات ثابت 0.01→0.16، نرخ برخورد به استاپ به ۶.۶۷٪ در کل دوره و ۱۵.۷۹٪ در ۲۰۲۵-۲۰۲۶ منفجر می‌شود! محدوده سالم فیزیکی ورود D_bps بین ۴.۵ تا ۲۰ (و بهینه ۵.۵ تا ۱۸) است که باید با لات‌سایزینگ هم‌نوسان تکمیل شود.",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig03_normalized_d_bps_and_spread_physics.png", "شکل ۳: تله دوطرفه D_bps (فشردگی اسپردی در سمت چپ و برخورد سقفی پارابولیک در سمت راست) و فرسایش PF با افزایش Spread/D [لایه ۲].", W, styles, max_h_pt=210))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 4: TASK 2 — VISUAL REVIEW OF ALL 105 STOPS vs 525 SIMILAR WINNERS
    # ==========================================================================
    story.append(_P("فصل ۴ (وظیفه ۲): بررسی بصری کامل ۱۰۵ استاپ تحقیقاتی در مقایسه با ۵۲۵ معامله موفق همتا (اطلس بصری)", styles["h1"], W))
    story.append(_P(
        "تمامی ۱۰۵ فایل اسکرین‌شات ۷-پنلی متاتریدر (با ابعاد ۱۶۰۰×۳۶۹۰ پیکسل شامل نمودار واگرایی سه‌گانه M1، شش تایم‌فریم EMA/BB، شش تایم‌فریم RSI، رژیم ATR، شاخص ADX/DI و بادبزن گن ۶ تایم‌فریمی) پردازش و به صورت اختصاصی در بسته تحویلی FAM_Stop_Atlas.zip (شامل ۱۰۵ کارت تصویری مقایسه‌ای + اطلس تعاملی فارسی HTML + جداول ۵۲۵ جفت همتا) گردآوری شده‌اند. هر استاپ دقیقاً با ۵ معامله موفق هم‌جهت (BUY/SELL)، هم‌سشن، هم‌عصر قیمتی، هم‌مقیاس (D_bps) و دارای هندسه واگرایی مشابه (با فاصله زمانی حداقل ۲ ساعت برای حذف هم‌پوشانی) همتاسازی شده است.",
        styles["body"], W,
    ))

    ac_sum = audit.groupby(["Archetype", "Archetype_FA"]).agg(
        Cnt=("SetupID", "count"), MedP=("FillPrice", "median"), MedD=("D_bps", "median"),
        MedTA=("Stop_TrendAgainstCount", "median"), MedV=("R36B_MinGross_USD", "median"), WorstV=("R36B_MinGross_USD", "min")
    ).reset_index().sort_values("Cnt", ascending=False)
    ar_rows = []
    for _, r in ac_sum.iterrows():
        ar_rows.append([
            r["Archetype"], r["Archetype_FA"], f"{int(r['Cnt'])} ({100*r['Cnt']/105:.1f}%)",
            f"${r['MedP']:,.0f}", f"{r['MedD']:.1f}", f"{r['MedTA']:.1f}", f"${r['MedV']:,.0f}", f"${r['WorstV']:,.0f}",
        ])
    story.append(_styled_table(
        ["کد الگو", "شرح الگوی بصری-ساختاری شکست", "تعداد (٪)", "میانه طلا", "D_bps", "TrendAg", "میانه R36B", "بدترین R36B"],
        ar_rows, [86, 134, 52, 46, 36, 38, 52, 56], styles, rtl_cols={1},
    ))
    story.append(Spacer(1, 6))
    story.append(_P(
        "یافته انتقادی آزمون زوجی ویلکاکسون (۱۰۵ استاپ در برابر میانگین ۵۲۵ برنده همتا): هرچند ۱۰۱ مورد از ۱۰۵ استاپ (۹۶.۲٪) در چهار الگوی ساختاری قابل‌تشخیص (رژیم پارابولیک ۳۴ مورد، تله D فشرده ۲۹ مورد، برخورد مستقیم روند چندتایم‌فریمی ۲۶ مورد، شوک شتاب ۱۲ مورد) قرار می‌گیرند، اما در مقایسه دقیق زوجی با برنده‌های هم‌مقیاس، هیچ تک‌شاخصی پس از کنترل BH-FDR (کمترین q=0.191) به تنهایی ۱۰۵ استاپ را با دقت بالا جدا نمی‌کند! جالب‌تر آنکه QualityScore واگرایی در استاپ‌ها حتی بالاتر از برنده‌های همتا بود (65.84 در برابر 62.99، p=0.021). این نتیجه ثابت می‌کند که فیلتر ورود باید با اصلاح مدیریت حجم و نردبان همراه شود.",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig07_stop_archetypes_and_matched5.png", "شکل ۴: طبقه‌بندی بصری-ساختاری ۱۰۵ استاپ و اندازه اثر زوجی dz در مقایسه با ۵۲۵ معامله موفق همتا (۰/۲۷ معنادار پس از BH-FDR) [لایه ۲].", W, styles, max_h_pt=205))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 5: TASK 3 — 6-TF INDICATORS, GANN & MARKET STRUCTURE (IS vs OOS + FDR)
    # ==========================================================================
    story.append(_P("فصل ۵ (وظیفه ۳): ممیزی دقیق اندیکاتورها، گن و ساختار بازار در ۶ تایم‌فریم (M1 تا H4) با کنترل IS/OOS و BH-FDR", styles["h1"], W))
    story.append(_P(
        "برای پیشگیری مطلق از داده‌کاوی (Data Snooping)، تمامی ۱۵۰ شاخص در ۶ تایم‌فریم (شامل RSI، ADX، DI+/−، EMA20/50/100/200، بولینگر، CCI، MACD، استوکاستیک، WPR، ROC، گن ۶ تایم‌فریمی با تطبیق ۱۰۰٪ و ساختار بازار BOS/CHoCH/OB/Room) پس از کنترل آماری برای log(D_bps) و log(Price) به صورت کاملاً جداگانه در دوره آموزش (IS: 2014–2019)، دوره آزمون خارج‌ازنمونه (OOS: 2020–2026) و هولدآوت پارابولیک (2025–2026) با کنترل نرخ کشف کاذب Benjamini-Hochberg (BH-FDR) و محاسبه ΔLogLoss منجمد ارزیابی شدند.",
        styles["body"], W,
    ))

    top_t3 = t3[(t3["Target"] == "IsStep4Plus") & (t3["ReplicationVerdict"] == "CONFIRMED_IS_AND_OOS_UNCOND")].sort_values("OOS_20_26_p").head(12)
    t3_rows = []
    for _, r in top_t3.iterrows():
        t3_rows.append([
            r["Family"], r["TF"], r["Feature"],
            f"{r['IS_14_19_Beta']:+.3f} ({r['IS_14_19_p']:.3f})",
            f"{r['OOS_20_26_Beta']:+.3f} ({r['OOS_20_26_qBH']:.1e})",
            f"{r['Holdout_25_26_p']:.3f}" if pd.notna(r["Holdout_25_26_p"]) else "-",
            f"+{r['FrozenIS_OOS_DeltaAUC']:.4f}",
        ])
    story.append(_styled_table(
        ["خانواده", "TF", "نام شاخص (جهت‌دار)", "IS 14-19 β (p)", "OOS 20-26 β (qBH)", "Holdout p", "ΔAUC منجمد"],
        t3_rows, [56, 32, 112, 78, 92, 54, 76], styles,
    ))
    story.append(Spacer(1, 5))
    story.append(_P(
        "یافته‌های تاییدشده در برابر فرضیه‌های ردشده در فصل ۵:\n"
        "• تایید قطعی (۳۴/۱۵۰ روی Step4+): کانون قدرت در تایم‌فریم‌های میانی M15، M30 و H1 قرار دارد! قرار گرفتن معامله در جهت مخالف مومنتوم/روند میانی (M30_CCI_Signed منفی، M15_RSI_Signed منفی، M15/M30_BBPos چسبیده به باند مخالف، DI_AgainstCount بالا، فاصله منفی از EMA200 و نداشتن فضای حرکتی RoomWithATR_H4 یا BreakOfStructureFlag هم‌جهت) به صورت پایدار در هر دو دوره IS و OOS (حتی در پارابولیک 2025-26: M15_BBPos p=0.0048 و M30_CCI p=0.0080) احتمال سقوط به پله ۴-۵ را افزایش می‌دهد.\n"
        "• رد قطعی (ثبت شفاف): ۱) روی هدف مستقیم IsStop (۱۰۵ رویداد نادر)، ۰ از ۱۵۰ تک‌شاخص شرط IS+OOS+FDR را پاس نکرد. ۲) گن ۶ تایم‌فریمی (۰/۱۵ تایید IS+OOS؛ Gann_FanAligned صرفاً OOS-only با IS p=0.245 است). ۳) ADX بدون جهت (۰/۶ تایید؛ زیرا ADX بالا هم‌جهت مفید و خلاف‌جهت مرگبار است — نسخه جهت‌دار DI_Aligned تایید شد!). ۴) استوکاستیک و WPR (۰/۱۲ تایید).",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig04_mtf_6tf_indicator_heatmap_is_oos.png", "شکل ۵: نقشه حرارتی تایید IS+OOS+BH-FDR در ۶ تایم‌فریم (تمرکز قطعی اثر در M15/M30/H1 و رد کامل Gann، ADX خام و Stochastic) [لایه ۱].", W, styles, max_h_pt=215))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 6: TASK 4 — DIVERGENCE GEOMETRY & PIVOT QUALITY (MYTH-BUSTER!)
    # ==========================================================================
    story.append(_P("فصل ۶ (وظیفه ۴): تحلیل هندسه واگرایی، فاصله پیوت‌ها، قدرت، زاویه، تأخیر تایید و کیفیت پیوت‌ها", styles["h1"], W))
    story.append(_P(
        "با اتصال ۱۰۰٪ فایل ۵۲۸ مگابایتی DivergenceCandidates (۱.۱۱ میلیون کاندیدا) به هر ۶,۳۴۱ ستاپ اجراشده و ممیزی ۳۶ ویژگی هندسی و کیفی پیوت‌ها (DivGap12/23، DivSpan، DivGapRatio، GapSymmetry، RSIDivStrength، PriceDivStrength، DivergenceAngle، ConfirmationAfterP3، RSILag1/2/3، PromP1/2/3ATR14، LineClearPass، QualityScore و Liquidity Sweep)، یکی از شگفت‌انگیزترین یافته‌های «باطل‌کننده شهود» به دست آمد:\n"
        "• از میان ۳۶ شاخص هندسه واگرایی، فقط ۱ شاخص (PriceSpreadATR4) در هر دو دوره IS و OOS تکرار شد (IS β=+0.131 p=0.019 | OOS β=+0.132 qBH=0.039) — اما با علامت مثبت (مضر)!! یعنی هرچه ریزش/جهش قیمتی بین P1 تا P3 تندتر و «زیباتر» باشد (که اتفاقاً QualityScore و PriceScore را هم بالا می‌برد!)، معامله در واقع تلاش برای گرفتن یک «چاقوی در حال سقوط» در دل موج شتابدار است و احتمال سقوط به پله ۴-۵ را افزایش می‌دهد!\n"
        "• تمامی ۳۵ ویژگی دیگر هندسی شامل فاصله پیوت‌ها، زاویه واگرایی، تقارن، برجستگی پیوت (Prominence)، پاک‌بودن خط (LineClearPass) و تأخیر تایید (ConfirmationAfterP3 / RSILag1..3) هیچ اثر پایدار محافظتی در IS+OOS نداشتند و رد شدند. در نتیجه، مهندسی مجدد موتور واگرایی نباید روی سخت‌گیرتر کردن QualityScore/زاویه متمرکز شود، بلکه باید واگرایی‌های «موج شتابدار افراطی (PriceSpreadATR4 بسیار بزرگ)» را محدود و فیلتر زمینه‌ای M15/M30/H1 را جایگزین کند!",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig05_divergence_geometry_verdict.png", "شکل ۶: مقایسه ضرایب لاجیت IS و OOS برای شاخص‌های هندسه واگرایی (افشای تله چاقوی در حال سقوط در PriceSpreadATR4 و QualityScore) [لایه ۱].", W, styles, max_h_pt=215))

    # ==========================================================================
    # SECTION 7: TASK 5 — STEP 1 TO STEP 5 MID-FLIGHT INDICATOR EVOLUTION
    # ==========================================================================
    story.append(_P("فصل ۷ (وظیفه ۵): مسیر تغییرات تمام اندیکاتورها از پله ۱ تا پله ۵ (۱۲,۸۸۲ پوزیشن بازشده)", styles["h1"], W))
    story.append(_P(
        "بررسی فایل‌های PositionOpenDataset (۱۲,۸۸۲ پوزیشن) و StepPlacementResearch نشان می‌دهد هنگام حرکت ستاپ از پله ۱ به پله ۵، یک آبشار یکنواخت از وخامت ساختاری در تمام تایم‌فریم‌ها رخ می‌دهد: در ۱۰۵ استاپ، میانگین TrendAgainstCount از ۲.۹۰ در پله ۱ به ۳.۰۵ (پله ۲)، ۳.۴۴ (پله ۳)، ۳.۶۳ (پله ۴) و ۴.۰۵ در پله ۵ می‌رسد؛ H1_DI_Signed از -۴.۲۵ به -۱۹.۷۸ سقوط می‌کند؛ M15_ADX از ۳۰.۴ به ۴۴.۳ اوج می‌گیرد؛ M15_BBPos_Signed به -۰.۵۰۴ (خروج قیمت به بیرون باند بولینگر M15!) می‌رسد؛ و لغزش نامطلوب لحظه پرشدن پله (AdverseFillVsPlannedATR) در پله ۴ برای استاپ‌ها ۰.۹۵ ATR در برابر ۰.۵۶ ATR برای نجات‌یافتگان (و فاصله زمانی ۳۱۱ دقیقه در برابر ۱۳۶ دقیقه) ثبت می‌شود.",
        styles["body"], W,
    ))
    story.append(_P(
        "یافته کلیدی و صادقانه برای مدیریت میان‌راه: با وجود تفاوت ظاهری، وقتی معامله‌ای قبلاً به پله ۳ یا ۴ رسیده است، قدرت تفکیک تک‌اندیکاتورها بین «استاپ نهایی» و «نجات‌یافته پله ۴-۵» ضعیف است (بیشینه AUC = 0.595 و تمامی qBH >= 0.105). بنابراین بستن کورکورانه معاملات پله ۳-۴ فقط بر پایه یک اندیکاتور میان‌راه باعث بریدن صدها بازگشت موفق می‌شود؛ کنترل ریسک پله ۴-۵ باید ساختاری (اصلاح ضرایب حجم و فاصله پله‌ها + جلوگیری در لحظه ورود) باشد.",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig06_step1_to_step5_deterioration.png", "شکل ۷: مسیر وخامت شاخص‌های کلیدی از پله ۱ تا پله ۵ به تفکیک برندگان تمیز، نجات‌یافتگان پله ۴-۵ و ۱۰۵ استاپ [لایه ۱].", W, styles, max_h_pt=225))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 8: TASKS 8, 9, 10, 11 — ENTRY FILTERS IN 3 RETENTION BANDS + WF + WRC/SPA
    # ==========================================================================
    story.append(_P("فصل ۸ (وظایف ۸، ۹، ۱۰ و ۱۱): طراحی، اعتبارسنجی آماری و مقایسه فیلترهای ورود در سه باند حفظ سیگنال (۷۰٪، ۵۰٪، ۳۰٪)", styles["h1"], W))
    story.append(_P(
        "در این فصل ۲۴ پیکربندی شامل خط پایه واقعی [لایه ۱]، ۱۹ فیلتر ورود در سه باند دقیق حفظ سیگنال (>=70%، 50–70% و 30–50%) و ۴ فیلتر مرجع ردشده [لایه ۲] بدون هیچ نشت زمانی (ضرایب مدل لاجیت منحصراً روی IS 2014–2019 آموزش داده شده و روی 2020–2026 منجمد تست شده‌اند) ارزیابی شدند. علاوه بر آزمون‌های مرسوم، از تمام استانداردهای سخت‌گیرانه Phase 2.1 استفاده شده است: دراودان دقیق CloseTime و Overlap هم‌زمان، بوت‌استرپ بلوکی ایستا (Stationary Bootstrap و MBB برای L=1,3,6,9,12 ماه با B=3,000)، کنترل آزمون‌های چندگانه White's Reality Check (WRC) و Hansen's SPA، و Walk-Forward غلتان ۵ ساله به ۱ ساله (۸ فولد کاملاً خارج‌ازنمونه 2019–2026).",
        styles["body"], W,
    ))

    # Pick key representative filters across all bands + rejected benchmarks for clean PDF table
    pick_ids = [
        "F00_BASELINE",
        "F02_DBPS_BAND_4_20", "F06_IS_LOGIT_TOP75", "F04_ANTI_COLLISION_79",
        "F08_HYBRID_58_SCALE_MTF", "F12_IS_LOGIT_TOP55", "F10_SPREAD_D_032",
        "F17_IS_LOGIT_TOP35", "F18_HYBRID_35_STRICT", "F16_DBPS_BAND_70_20",
        "F20_REJ_RAW_D_USD_1", "F21_REJ_GANN_ONLY", "F22_REJ_ADX_ONLY", "F23_REJ_QSCORE_HIGH",
    ]
    vsub = val[val["FilterID"].isin(pick_ids)].copy()
    v_rows = []
    for _, r in vsub.iterrows():
        q_str = "-" if pd.isna(r["BH_q_Step4_L6"]) else f"{r['BH_q_Step4_L6']:.4f}"
        v_rows.append([
            r["FilterID"].replace("_SCALE_MTF", "").replace("_STRICT", ""),
            r["RetentionBand"].replace("Band_", "").replace("Rejected_Benchmark", "ردشده"),
            f"{r['Full_Retention_Pct']:.1f}%",
            f"{r['Full_Step4Plus_Pct']:.2f}%",
            f"{r['AllOOS_20_26_Step4Plus_Pct']:.2f}%",
            f"{r['Full_Step5_Pct']:.2f}%",
            f"{r['Full_StopRate_Pct']:.2f}%",
            f"${r['Full_ExpPerTrade_USD']:+.2f}",
            q_str,
            f"{int(r['Full_R36B_Breach8k_Count'])}",
        ])
    story.append(_styled_table(
        ["شناسه فیلتر", "باند", "حفظ", "S4+ کل", "S4+ OOS", "Step5", "استاپ", "$/ترید", "qBH(S4)", "نقض 8k$"],
        v_rows, [94, 46, 38, 44, 46, 40, 40, 46, 48, 38], styles,
    ))
    story.append(Spacer(1, 6))
    story.append(_add_fig(chart_dir / "fig08_retention_pareto_frontier_3bands.png", "شکل ۸: مرز پارتوی حفظ سیگنال در سه باند ۷۰٪، ۵۰٪ و ۳۰٪ — کاهش واقعی Step4+ در برابر واقعیت منفی‌ماندن سود هر معامله بدون اصلاح حجم [لایه ۲].", W, styles, max_h_pt=205))

    story.append(PageBreak())

    story.append(_P("نتایج کنترل آزمون‌های چندگانه (WRC & Hansen SPA)، آزمون Walk-Forward و ریسک هم‌زمانی (FAM_R33)", styles["h2"], W))
    wrc_rows = []
    for _, r in wrc.iterrows():
        wrc_rows.append([
            r["Objective"].replace("Monthly_", "").replace("_USD_InclVolumeShrink", " (incl. vol)"),
            f"L={int(r['BlockLen_Months'])}m", r["BestFilterID"], f"{r['BestMonthlyMean_Obs']:+.3f}",
            f"{r['WRC_p']:.4f}", f"{r['Hansen_SPA_Consistent_p']:.4f}", r["Passes_005_SPA"],
        ])
    story.append(_styled_table(
        ["هدف آزمون هم‌زمان روی ۲۳ فیلتر", "بلوک", "بهترین فیلتر", "بهبود ماهانه", "WRC p", "Hansen SPA p", "تایید 0.05؟"],
        wrc_rows, [146, 36, 98, 56, 48, 62, 54], styles,
    ))
    story.append(Spacer(1, 5))
    story.append(_P(
        "تفسیر صادقانه و دقیق آماری:\n"
        "۱) کاهش نرخ Step4+: به شکل قاطع و غیرقابل انکار تایید شد! هم در WRC (p=0.0000 و 0.0003) و هم در Hansen's SPA (p=0.0000 در هر دو طول بلوک ۶ و ۱۲ ماه) عبور کرد، و در Walk-Forward غلتان ۵ ساله به ۱ ساله (۲۰۱۹ تا ۲۰۲۶) هر دو باند WF_Keep55% (میانگین ۶۱٪ حفظ) و WF_Keep35% (میانگین ۴۳٪ حفظ) در ۸ از ۸ سال خارج‌ازنمونه (۱۰۰٪ فولدها!) نرخ Step4+ را کاهش دادند (و WF_Keep75% در ۷ از ۸ سال).\n"
        "۲) سود هر معامله ($/Trade) و نرخ استاپ مستقیم: در آزمون سخت‌گیرانه SPA با p=0.062 تا p=0.084 به آستانه ۰.۰۵ نرسیدند و هیچ‌یک از ۲۳ فیلتر ورود به تنهایی سود هر معامله را مثبت نکرد (همگی بین -$0.57 تا -$1.95 باقی ماندند). بهبود کل سود خالص عمدتاً ناشی از حذف معاملات پرخطر و کاهش حجم کل (Volume Shrinkage) است.\n"
        "۳) محدودیت کلیدی لایه ۲ (ممیزی هم‌زمانی FAM_R33): از ۷,۲۳۷ سیگنال تولیدی در بک‌تست واقعی، ۸۹۴ سیگنال (۱۲.۳۵٪) توسط گیت هم‌جهتی (GATE_SAME_DIRECTION_SETUP_ACTIVE) مسدود شده‌اند. هر فیلتر ورودی که معامله‌ای را رد کند، ممکن است مسیر سیگنال بعدی مسدودشده را باز کند؛ بنابراین اعداد لایه ۲ تقریب زیرمجموعه تاریخی هستند و باید حتماً در MT5 بازآزمایی شوند.",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig09_rolling_walk_forward_and_bootstrap.png", "شکل ۹: آزمون Walk-Forward غلتان ۲۰۱۹-۲۰۲۶ (موفقیت ۸/۸ فولد در کاهش Step4+) و حساسیت بازه اطمینان بوت‌استرپ بلوکی L=1..12 [لایه ۲].", W, styles, max_h_pt=205))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 9: TIER 3 — HYPOTHETICAL ADAPTIVE TRADE MANAGEMENT SIMULATIONS
    # ==========================================================================
    story.append(_P("فصل ۹ (وظایف ۸ و ۱۱): شبیه‌سازی فرضی مدیریت معامله و نردبان تطبیقی [لایه ۳ — کاملاً جدا از بک‌تست واقعی]", styles["h1"], W))
    story.append(_callout_box(
        "تفکیک صریح لایه ۳ (Hypothetical Simulation Disclaimer):",
        "تمامی اعداد جدول زیر حاصل بازپخش خطی/تقریبی بر پایه پله‌های واقعی PositionOpenDataset و مسیر تیک‌به‌تیک FAM_R36B_FIX2 هستند و صرفاً «شبیه‌سازی فرضی» محسوب می‌شوند. تغییر ضرایب مارتینگل (از 1-2-4-8-16 به 1-2-3-4-6) نقطه سر‌به‌سر وزنی (BE) را اندکی جابجا می‌کند؛ بنابراین تایید نهایی منحصراً با اجرای کد جدید در MT5 Strategy Tester (حالت Every Tick based on real ticks) مجاز است.",
        styles, W, bg=BG_DANGER, border=RED,
    ))
    story.append(Spacer(1, 6))

    t3_rows_sim = []
    for _, r in t3sim.iterrows():
        t3_rows_sim.append([
            r["SimID"].replace("T3_", ""),
            f"{r['Retention_Pct']:.1f}%",
            f"{int(r['Est_Cross300_Stops_All'])}",
            f"{r['Est_Cross300_Rate_2025_2026_Pct']:.2f}%",
            f"${r['Scaled_ExpPerTrade_USD']:+.2f}",
            f"${r['Scaled_CloseTime_MaxDD_USD']:,.0f}",
            f"${r['Scaled_R36B_MedVirtualDD_USD']:,.0f}",
            f"${r['Scaled_R36B_WorstVirtualDD_USD']:,.0f}",
            f"{int(r['Scaled_R36B_Breach_8k_On_10kAcct'])}",
        ])
    story.append(_styled_table(
        ["سناریوی لایه ۳", "حفظ", "عبور 300$", "25-26 ٪", "$/ترید", "MaxDD", "میانه R36B", "بدترین R36B", "نقض 8k$"],
        t3_rows_sim, [118, 38, 44, 44, 44, 52, 54, 62, 44], styles,
    ))
    story.append(Spacer(1, 6))
    story.append(_P(
        "یافته تعیین‌کننده لایه ۳: اعمال سقف حجم هم‌نوسان (LotScale = min(1.0, $1.25/D) که در طلای ۵,۰۰۰ دلاری و D بزرگ حجم پایه را متناسباً کاهش می‌دهد و هرگز اهرم را بالای 1.0x نمی‌برد) به همراه تعدیل شیب نردبان به 1-2-3-4-6 (کاهش ۴۸.۴٪ حجم اوج پله ۵ از 0.31 به 0.16 لات) حتی با حفظ ۱۰۰٪ سیگنال‌ها (T3_04)، عبور از سقف ۳۰۰ دلار را از ۱۰۵ به ۵۰ (-۵۲٪)، نرخ استاپ ۲۰۲۵-۲۰۲۶ را از ۳.۹۱٪ به ۱.۲۱٪ (-۶۹٪)، و میانه زیان مجازی بدون استاپ را از -$745 به -$282 (-۶۲٪) کاهش می‌دهد! وقتی همین معماری با فیلتر ورود ترکیب شود:\n"
        "• باند >=70% (F02/F06، حفظ ۷۸٪-۷۹٪): عبور از ۳۰۰ دلار ۳۶ تا ۳۹ مورد (-۶۶٪)، نقض مارجین ۸k روی حساب ۱۰k از ۱۱ به ۴-۵ مورد.\n"
        "• باند 50–70% (F08، حفظ ۵۸.۵٪): عبور از ۳۰۰ دلار ۲۶ مورد (-۷۵٪)، نقض مارجین ۸k به ۳ مورد، MaxDD از ۱۰,۲۰۷$ به ۳,۳۷۵$.\n"
        "• باند 30–50% (F18، حفظ ۳۳.۸٪): عبور از ۳۰۰ دلار ۱۴ مورد (-۸۷٪)، نقض مارجین ۸k از ۱۱ به ۱ مورد (-۹۱٪)، بدترین زیان مجازی از -$65,264 به -$21,016 (-۶۸٪) و MaxDD به ۱,۴۴۵$!\n"
        "هشدار نهایی صداقت علمی: حتی با کاهش ۹۱٪، وجود همان ۱ تا ۴ رویداد دُم‌کلفت (-$21k تا -$33k) ثابت می‌کند هیچ مارتینگل بدون سقف زیان (Uncapped) در طلا ایمن نیست و باید حتماً یک قطع‌کن اضطراری نرمال‌شده (به جای استاپ دلاری ثابت) در پله ۴-۵ طراحی شود.",
        styles["body"], W,
    ))
    story.append(_add_fig(chart_dir / "fig10_tier3_adaptive_risk_reduction.png", "شکل ۱۰: مقایسه فرضی لایه ۳ در کاهش رویدادهای عبور از ۳۰۰ دلار و نقض مارجین‌کال ۸,۰۰۰ دلاری بدون استاپ تحقیقاتی [لایه ۳].", W, styles, max_h_pt=200))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 10: REJECTED HYPOTHESES LOG & TASK 12 ACTIONABLE PROPOSAL
    # ==========================================================================
    story.append(_P("فصل ۱۰: ثبت رسمی تمامی فرضیه‌های ردشده و پیشنهاد دقیق و عملیاتی ارتقاء سیستم (وظیفه ۱۲ — بدون تغییر کد فعلی)", styles["h1"], W))
    rej_tbl_rows = [
        ["H-REJ-01", "تک‌شاخص ورود پیش‌بینی‌کننده IsStop", "0/150 تایید IS+OOS BH-FDR", "ردشده — نرخ پایه 1.66% و اثر مقیاس D"],
        ["H-REJ-02", "فیلتر بادبزن گن ۶ تایم‌فریمی (Gann)", "0/15 تایید IS+OOS؛ F21 p=0.55", "ردشده — صرفاً OOS-only بدون پایداری IS"],
        ["H-REJ-03", "فیلتر ADX خام بدون جهت (M1..H4)", "0/6 تایید IS+OOS؛ F22 p=0.29", "ردشده — جایگزین تاییدشده: DI جهت‌دار"],
        ["H-REJ-04", "استوکاستیک (Stoch) و ویلیامز (WPR)", "0/12 تایید IS+OOS BH-FDR", "ردشده — هم‌خط با M15/M30 RSI و BBPos"],
        ["H-REJ-05", "سخت‌گیری QualityScore و زاویه واگرایی", "QualityScore>=65 نرخ S4+ را 12.33% کرد!", "ردشده (مضر!) — تله چاقوی در حال سقوط"],
        ["H-REJ-06", "فیلتر D دلاری خام (D >= $1.00)", "14% حفظ در 2014-19 در برابر 99% در 25-26", "ردشده — جایگزین: D_bps و Spread/D"],
        ["H-REJ-07", "تفکیک استاپ از 5 برنده همتا با 1 شاخص", "0/27 در آزمون زوجی ویلکاکسون (q>=0.19)", "ردشده — فیلتر ورود به تنهایی کافی نیست"],
        ["H-REJ-08", "بستن معامله در پله 3-4 صرفاً با اندیکاتور", "بیشینه AUC=0.595 و qBH>=0.105", "ردشده — کنترل پله 4-5 باید ساختاری باشد"],
        ["H-REJ-09", "مثبت‌شدن سود خالص فقط با فیلتر ورود", "0/23 فیلتر $/Trade>0؛ SPA p=0.084", "ردشده — نیازمند اصلاح لات‌سایز و نردبان"],
        ["H-REJ-10", "بقای مارتینگل بدون سقف روی حساب 10k-50k", "R36B: 11 نقض 8k$ و بدترین -$65,264", "ردشده (فاجعه‌بار!) — قطع‌کن الزامی است"],
    ]
    story.append(_styled_table(
        ["کد", "فرضیه آزمون‌شده", "شواهد تجربی و آمار دقیق", "حکم نهایی و درس مهندسی"],
        rej_tbl_rows, [54, 140, 142, W - 336], styles, rtl_cols={1, 2, 3},
    ))
    story.append(Spacer(1, 10))

    story.append(_P("نقشه مهندسی دقیق ارتقاء موتور واگرایی و مدیریت معامله (خلاصه سند FAM_Implementation_Plan_FA.md):", styles["h2"], W))
    proposal_bullets = [
        "۱. ماژول ۱ — گیت فیزیکی مقیاس‌ناپذیر (Scale-Invariant Gate): جایگزینی کامل D دلاری با D_bps = 10000 × D / Price و نسبت Spread/D. مسدودسازی ورودی‌های D_bps < 4.0 (یا 4.5–5.5 در حالت متعادل) و D_bps > 20.0 (جلوگیری از تله اسپرد و انفجار پارابولیک).",
        "۲. ماژول ۲ — گارد ضدبرخورد چندتایم‌فریمی M15/M30/H1 (Anti-Collision Score 0..5): محاسبه ۵ پرچم جهت‌دار تاییدشده در IS+OOS (M15_RSI_Signed < -15، M30_CCI_Signed < -120، M15_BBPos_Signed < -0.38، DI_AgainstCount >= 5، TrendAgainstCount >= 4). سه پروفیل آماده بدون بیش‌برازش: [حفظ >=70%: BadFlags<=3 + D_bps∈[4.0,20.0]]، [حفظ 50–70%: BadFlags<=2/3 + D_bps∈[4.2,20.0]]، [حفظ 30–50%: BadFlags<=1 + D_bps∈[4.5,20.0]].",
        "۳. ماژول ۳ — اصلاح موتور واگرایی (Anti-Falling-Knife Cap): افزودن سقف حداکثری برای PriceSpreadATR4 <= 2.5 (حذف ریزش‌های عمودی چاقومانند که به غلط QualityScore بالایی می‌گیرند) و حذف کامل فیلترهای فاقد شواهد (Gann، ADX خام، زاویه و تقارن پیوت).",
        "۴. ماژول ۴ — لات‌سایزینگ هم‌نوسان و نردبان تعدیل‌شده (Vol-Parity Sizing + 1-2-3-4-6 Ladder): اعمال BaseLot = RawBaseLot × min(1.0, D_Ref / D) با D_Ref = $1.25 (یا Price_Ref / Price با مرجع $1,800) تا ریسک دلاری هر پله در طلای ۱,۲۰۰ تا ۶,۰۰۰ دلار ثابت بماند؛ کاهش ضرایب پله‌ها از 1-2-4-8-16 به 1-2-3-4-6 (-48.4% حجم اوج) و تعریض پله ۴-۵ به 1.25× فاصله در صورت AdverseFill > 0.7 ATR.",
        "۵. ماژول ۵ — کلید قطع اضطراری مقیاس‌پذیر (Equity/ATR Circuit Breaker): چون استاپ ۳۰۰ دلاری تحقیقاتی بود و بدون آن زیان به -$65,264 می‌رسد، یک سقف زیان درصدی پویا (مثلاً ۴٪ تا ۵٪ اکوئیتی در سطح سبد یا ۲۲×D×BaseLot_eff) برای حفاظت قطعی در برابر ۹ ستاپ بدون بازگشت (EOT_CENSORED) الزامی است.",
        "۶. پروتکل تایید MT5 (الزامی پیش از هر تغییر در main): اجرای ماتریس A/B/C/D با حالت Every Tick based on real ticks روی ۲۰۱۴–۲۰۲۶ (بررسی اثر بازشدن گیت هم‌زمانی FAM_R33 و مقایسه دقیق با معیارهای Go/No-Go در فایل FAM_Implementation_Plan_FA.md).",
    ]
    for b in proposal_bullets:
        story.append(_P(b, styles["bullet"], W))

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=A4,
        rightMargin=1.6 * cm,
        leftMargin=1.6 * cm,
        topMargin=1.65 * cm,
        bottomMargin=1.65 * cm,
        title="FAM Final Quantitative Research Report (Persian)",
        author="FAM Quantitative Research Pipeline",
    )
    doc.build(story, onFirstPage=_page_decor, onLaterPages=_page_decor)
    return out_pdf


def build_implementation_plan_md(out_md: pathlib.Path) -> pathlib.Path:
    text = """# نقشه راه عملیاتی و مهندسی ارتقاء موتور واگرایی و مدیریت معامله FAM
## (پیشنهاد دقیق و قابل اجرا — بدون هیچ تغییر در کد فعلی ربات و شاخه `main`)

> **وضعیت شواهد و هشدار الزامی:** این سند بر مبنای تحلیل کامل **۶,۳۴۱ ستاپ واقعی**، **۱۰۵ استاپ تحقیقاتی** (و ردیابی تیک‌به‌تیک پس از ۳۰۰ دلار در `FAM_R36B_FIX2`) و تفکیک کامل میان **لایه ۱ (بک‌تست واقعی)**، **لایه ۲ (زیرمجموعه تاریخی)** و **لایه ۳ (شبیه‌سازی فرضی)** تدوین شده است. تمامی تغییرات پیشنهادی باید ابتدا در یک شاخه آزمایشی جداگانه در MT5 Strategy Tester با حالت **`Every tick based on real ticks`** اعتبارسنجی شوند و کد اصلی و شاخه `main` تا پایان پروتکل Go/No-Go دست‌نخورده باقی بمانند.

---

## ۱. تشخیص ریشه‌ای مسائل سیستم فعلی (چرا استراتژی فعلی در ۲۰۲۵–۲۰۲۶ دچار استاپ‌اوت شد؟)

1. **شکست مقیاس (Scale Breakdown):** ربات فعلی با لات ثابت (`0.01 → 0.02 → 0.04 → 0.08 → 0.16`) و واحد پله دلاری `D` کار می‌کند. با جهش قیمت طلا از `$1,173` (۲۰۱۵) به `$5,398` (۲۰۲۶)، میانه `D` از `$0.64` به `$6.60` (۱۰ برابر!) افزایش یافت و نرخ استاپ تحقیقاتی از `~1.3%` به **`3.05%` در ۲۰۲۵** و **`15.09%` در ژانویه ۲۰۲۶** منفجر شد و ستاپ `#6341` حساب `$10,000` را در پله ۲ دچار استاپ‌اوت واقعی بروکر (`-4.90%` مارجین‌لول، بالانس `-$1.37`) کرد.
2. **تله دوطرفه `D_bps`:**
   - در **`D_bps < 6.5`** (و `Spread/D >= 0.30`): نردبان بیش‌ازحد فشرده است، اسپرد سود پله‌های اول را می‌بلعد و `Step4+` به `12.9%–14.1%` و `Step5` به `6.0%–6.5%` اوج می‌گیرد (`-$7,834` از کل زیان).
   - در **`D_bps >= 22`** (یا `D >= $3.00`): بدون نرمال‌سازی حجم، حساب در پله ۳ یا ۴ پیش از کارکردن نردبان به سقف ریسک برخورد می‌کند.
3. **برخورد مستقیم با روند تایم‌فریم‌های میانی (`M15 / M30 / H1`):** ۳۴ شاخص در آزمون سخت‌گیرانه `IS (2014–2019)` + `OOS (2020–2026)` با کنترل `BH-FDR` تایید کردند که ورود خلاف مومنتوم/روند `M15/M30/H1` (`RSI`, `CCI`, `BBPos`, `DI_Aligned`, `EMA200`) اصلی‌ترین محرک آماری رسیدن به پله ۴ و ۵ است.
4. **افسانه باطل‌شده `QualityScore` واگرایی:** در فایل `DivergenceCandidates`، تنها ویژگی تکرارشونده `PriceSpreadATR4` با **علامت مثبت (مضر)** است! ریزش‌های شدید و عمودی بین `P1→P3` امتیاز کیفی واگرایی را بالا می‌برند اما در واقع «گرفتن چاقوی در حال سقوط» هستند (`QualityScore >= 65` نرخ `Step4+` را از `11.43%` به `12.33%` بدتر کرد!).
5. **ریسک قطعی مارجین‌کال بدون استاپ ۳۰۰ دلاری (`FAM_R36B_FIX2`):** استاپ ۳۰۰ دلاری صرفاً تحقیقاتی است؛ بدون آن، میانه زیان مجازی ۱۰۵ ستاپ `-$744.86`، میانگین `-$5,377.74`، صدک ۱۰ام `-$9,748.62` و بدترین مورد **`-$65,264.01`** (با ۹ ستاپ بدون بازگشت!) است — یعنی **۱۱ رویداد مارجین‌کال تک‌معامله روی حساب `$10,000`**.

---

## ۲. معماری پیشنهادی ۵-ماژوله (دقیق، کم‌پیچیدگی و بدون بیش‌برازش)

### ماژول ۱: گیت فیزیکی مقیاس‌پذیر (Scale-Invariant Ladder Gate) — *تاییدشده در لایه ۲*
به جای هرگونه آستانه دلاری ثابت (`D >= $1.00` — **ردشده!**)، دو نسبت بی‌بعد زیر در لحظه تایید سیگنال `M1` محاسبه شوند:

```mql5
// Pseudo-code (DO NOT modify production EA until MT5 A/B validation passes)
double D_bps      = 10000.0 * D_price / entry_price;
double Spread_to_D = (SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID)) / MathMax(D_price, _Point);

bool pass_scale_gate = (D_bps >= InpMin_D_bps) && (D_bps <= InpMax_D_bps) && (Spread_to_D <= InpMax_SpreadToD);
```

### ماژول ۲: گارد ضدبرخورد چندتایم‌فریمی `M15/M30/H1` (`AntiCollisionScore` از ۰ تا ۵) — *تاییدشده با WRC=0.000، SPA=0.000 و 8/8 فولد WF*
برای هر سیگنال (`dir = +1` برای `BUY` و `dir = -1` برای `SELL`) تنها ۵ پرچم با جهت‌دار کردن ساده (صفر پارامتر پیچیده، بدون استفاده از شاخص‌های ردشده `Gann`، `ADX` خام و `Stochastic`) محاسبه می‌شود:

```mql5
int bad_flags = 0;
if (dir * (RSI_M15  - 50.0) < -15.0)  bad_flags++;  // M15_RSI_Signed < -15
if (dir * CCI_M30           < -120.0) bad_flags++;  // M30_CCI_Signed < -120
if (dir * (BBPos_M15 - 0.5) < -0.38)  bad_flags++;  // Price pinned against M15 BB outer band
if (DI_AgainstCount         >= 5)     bad_flags++;  // >=5 of 6 TFs have DI against trade
if (TrendAgainstCount       >= 4)     bad_flags++;  // >=4 of 6 TFs have EMA stack against trade

bool pass_mtf_guard = (bad_flags <= InpMaxBadFlags);
```

### ماژول ۳: اصلاح موتور واگرایی M1 (Anti-Falling-Knife Guard) — *بر مبنای یافته فصل ۶*
- **حذف/غیرفعال‌سازی قطعی:** استفاده نکردن از فیلتر `QualityScore >= 65`، زاویه واگرایی، تقارن فاصله پیوت یا بادبزن گن (همگی فاقد تکرارپذیری `IS+OOS` یا مضر).
- **افزودن سقف ضدچاقو (اختیاری در پروفیل محافظه‌کار):** مسدودسازی واگرایی‌هایی که فاصله قیمتی `|P3 - P1| / ATR4(M1) > 2.5` دارند (موج‌های سقوط/جهش عمودی افراطی).

### ماژول ۴: لات‌سایزینگ هم‌نوسان (Volatility-Parity D-Cap) + نردبان تعدیل‌شده (`1-2-3-4-6`) — *پیشنهاد لایه ۳ نیازمند تست MT5*
بزرگ‌ترین اهرم کاهش ریسک مارجین‌کال و حل انفجار ۲۰۲۵–۲۰۲۶ بدون حذف معاملات سالم:

```mql5
// Cap-Only Volatility-Parity Scaling: NEVER increases leverage above 1.0x!
// Equalizes dollar exposure per ladder unit D across $1,200 -> $6,000+ gold
double vol_scale = MathMin(1.0, MathMax(0.10, InpRef_D_USD / MathMax(D_price, 0.01)));
// Default InpRef_D_USD = 1.25 (e.g., at D=$1.00 -> 1.00x; at D=$2.50 -> 0.50x; at D=$6.60 -> 0.19x!)

// De-escalated ladder multipliers: {1.0, 2.0, 3.0, 4.0, 6.0} instead of {1, 2, 4, 8, 16}
// Reduces peak Step-5 cumulative exposure by -48.4% (0.31 -> 0.16 lot at base 0.01)
double step_mult[5] = {1.0, 2.0, 3.0, 4.0, 6.0};
double lot_k = NormalizeLot(InpBaseLot * vol_scale * step_mult[step_idx]);
```

- **اصلاح فاصله پله‌های ۴ و ۵ (Adaptive Spacing):** در لحظه آماده شدن پله ۴، اگر `AdverseFillVsPlannedATR` در پله ۳ بیش از `0.70 ATR` یا `TrendAgainstCount >= 4` باشد، فاصله پله ۴ و ۵ به `1.25 × D_step` افزایش یابد تا در کندل‌های شوک خبری پرشدن پیاپی پله ۴ و ۵ به تاخیر بیفتد.

### ماژول ۵: کلید قطع اضطراری مقیاس‌پذیر (Scale-Invariant Circuit Breaker) — *الزامی برای حذف ریسک نابودی حساب*
- به جای «نبود هیچ استاپ» (که در `R36B` به `-$65,264` رسید) و به جای «استاپ ثابت دلاری ۳۰۰$» (که در طلای ۵,۰۰۰ دلاری زودهنگام فعال می‌شود):
  - **سقف ریسک درصدی هر سبد (Setup Equity Stop):** `MaxSetupLoss = 3.5% تا 5.0%` از Equity لحظه‌ای حساب (با حجم هم‌نوسان ماژول ۴، این سقف تنها در ۹ ستاپ بی‌بازگشت واقعی فعال می‌شود و به پله‌های عادی فرصت بازگشت می‌دهد).
  - **سقف ریسک هم‌زمان کل حساب (Portfolio Margin Guard):** عدم اجازه باز کردن ستاپ جدید وقتی `MarginLevel < 600%` یا `FloatingDD > 8% Equity`.

---

## ۳. سه پروفیل آماده عملیاتی بر اساس باندهای حفظ سیگنال (وظیفه ۱۰)

| پروفیل پیشنهادی | باند حفظ سیگنال | تنظیمات دقیق ورودی | نتایج لایه ۲ (تاریخی، بدون تغییر لات) | تخمین لایه ۳ (با `VolParity + 1-2-3-4-6`) | مناسب برای |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Preset A — حداکثر حفظ (`>=70%`)** | **78%–79%** | `D_bps ∈ [4.0, 20.0]` (`F02`) یا `Logit75` (`F06`) + `Spread/D <= 0.45` | `Step4+`: `11.43% → 10.30%–10.89%` (`qBH<=0.032`)؛ `Step5`: `3.69%–3.90%` | عبور 300$: `105 → 36–39` (`-64%`)؛ نقض `8k$`: `11 → 4–5` | حفظ بیشترین تعداد سیگنال سالم + رفع انفجار ۲۰۲۵-۲۰۲۶ |
| **Preset B — متعادل (`50–70%`)** *(توصیه اصلی)* | **58%–59%** | `D_bps ∈ [4.2, 20.0]` + `BadFlags <= 3` (`F08`) یا `Logit55` (`F12`) | `Step4+`: `11.43% → 9.55%–10.04%` (`qBH<0.0001`؛ **8/8 WF**)؛ `Step5`: `3.33%–3.75%` | عبور 300$: `105 → 26` (`-75%`)؛ MaxDD: `-$10.2k → -$3.4k`؛ نقض `8k$`: `11 → 3` | بهترین توازن ریسک/تعداد معامله برای فاز تست MT5 |
| **Preset C — دقت بالا (`30–50%`)** | **34%–40%** | `D_bps ∈ [4.5, 20.0]` + `BadFlags <= 1` (`F18`) یا `Logit35` (`F17`) | `Step4+`: `11.43% → 8.49%–8.95%` (`-26%`؛ **8/8 WF**)؛ `StopRate`: `1.66% → 1.26%` | عبور 300$: `105 → 14` (`-87%`)؛ MaxDD: `-$10.2k → -$1.4k`؛ نقض `8k$`: `11 → 1` (`-91%`) | کمترین ریسک مارجین‌کال و پایین‌ترین دراودان |

---

## ۴. پروتکل اجباری اعتبارسنجی در MT5 Strategy Tester (پیش از هر ادغام در `main`)

به دلیل اثر بازشدن گیت هم‌زمانی (`FAM_R33`: `894` سیگنال مسدودشده = `12.35%`) و جابجایی جزئی نقطه سر‌به‌سر وزنی در نردبان `1-2-3-4-6`، اجرای ماتریس زیر روی داده کامل تیک‌به‌تیک `2014.01.01–2026.02.02` (و تست مجزای `2025–2026`) **الزامی** است:

1. **Run A (Baseline Parity Check):** بازتولید دقیق `6,341` ستاپ و `105` استاپ تحقیقاتی (اطمینان از صفر بودن باگ کدنویسی).
2. **Run B (Entry Only — Preset A / B / C با لات ثابت):** سنجش اثر واقعی فیلتر ورود پس از تغییر توالی هم‌زمانی `FAM_R33`.
3. **Run C (Sizing & Ladder Only — `100%` سیگنال + `VolParity D-Cap` + `1-2-3-4-6` بدون استاپ ۳۰۰$):** سنجش دقیق اثر تعدیل نردبان روی نقطه سر‌به‌سر و نرخ بازیابی در پله‌های ۴-۵.
4. **Run D (Full Architecture — Preset B/C + `VolParity` + `1-2-3-4-6` + قطع‌کن درصدی ۴٪ Equity بدون استاپ ۳۰۰$):** سنجش عملکرد نهایی قابل استقرار.

### معیارهای عددی قبولی (Go / No-Go Gates) در Run D:
- **شرط ۱ (حذف ریسک مارجین‌کال):** `Max Floating Equity DD < 25%` در کل ۱۲ سال و `< 15%` در دوره پارابولیک `2025–2026` (صفر استاپ‌اوت بروکر).
- **شرط ۲ (کاهش پله ۴-۵):** `Step4+ Rate <= 9.5%` (در Preset B) یا `<= 8.5%` (در Preset C) هم در `2014–2019` و هم در `2020–2026`.
- **شرط ۳ (سودآوری واقعی پس از هزینه):** `Profit Factor >= 1.25` و `Expectancy > +$0.00/trade` در هر دو بازه `2014–2019` و `2020–2026` پس از کمیسیون و اسلیپیج واقعی.
- **شرط ۴ (تایید آماری):** `Stationary Block Bootstrap (L=6m) p < 0.05` روی سود خالص واقعی MT5 در مقایسه با Baseline.

> **اگر هر یک از چهار شرط فوق در Run D در MT5 احراز نشود، سیستم نباید روی حساب واقعی (Live) اجرا شود و باید فاز بعدی پژوهش روی تغییر الگوریتم خروج (به جای مارتینگل بدون استاپ) متمرکز گردد.**
"""
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(text.strip() + "\n", encoding="utf-8")
    return out_md


def build_readme_fa(out_md: pathlib.Path) -> pathlib.Path:
    text = """# بسته کامل پژوهش کمی FAM (`main/New` — ۶,۳۴۱ ستاپ | ۱۰۵ استاپ تحقیقاتی)

این پوشه شامل تمامی فایل‌های تحویلی و اسکریپت‌های کاملاً تکرارپذیر پژوهش ۱۲-بخشی سیستم FAM روی دیتاست کامل `2014.01.03–2026.02.02` است. هیچ تغییری در کد اصلی ربات (`.mq5`)، شاخه `main` یا فایل‌های خام منبع ایجاد نشده است.

## فهرست فایل‌های تحویلی اصلی
- `FAM_Final_Research_FA.pdf` — گزارش جامع فارسی (شامل تمام ۱۲ وظیفه، تفکیک سه‌سطحی شواهد، ۱۰ نمودار باکیفیت و ثبت کامل فرضیه‌های ردشده).
- `FAM_Final_Analysis.xlsx` — کاربرگ ۱۵-صفحه‌ای اکسل با داشبورد مدیریتی فرمول‌دار (تاییدشده بدون خطای فرمول).
- `FAM_Stop_Atlas.zip` — اطلس بصری کامل تمامی ۱۰۵ استاپ تحقیقاتی (شامل ۱۰۵ کارت تصویری از اسکرین‌شات واقعی MT5 در مقایسه با ۵۲۵ معامله موفق همتا + صفحه تعاملی فارسی `index.html` + فایل‌های CSV همتاسازی).
- `FAM_Filter_Validation.csv` — جدول جامع اعتبارسنجی تمامی ۲۴ فیلتر در سه باند حفظ سیگنال (`>=70%`، `50–70%`، `30–50%` و مرجع‌های ردشده) به همراه آزمون‌های `IS/OOS/Holdout`، بوت‌استرپ بلوکی و `BH-FDR`.
- `FAM_Implementation_Plan_FA.md` — نقشه راه دقیق و مهندسی ارتقاء موتور واگرایی و مدیریت معامله به همراه شبه-کد MQL5 و پروتکل Go/No-Go تست MT5.
- `code/` — تمامی اسکریپت‌های پایتون تکرارپذیر (`r00` تا `r06`).
- `results/` — تمامی ۱۷ جدول عددی میانی و پشتیبان (از جمله `WRC/SPA`، `Rolling Walk-Forward`، `Bootstrap L=1..12`، `Step1..5 Evolution` و `Tier 3 Adaptive Sims`).
- `charts/` — تمامی ۱۰ نمودار تحلیلی با وضوح ۲۲۰ DPI.
- `SHA256SUMS.txt` — چک‌سام استاندارد GNU (`sha256sum -c SHA256SUMS.txt`).
"""
    out_md.write_text(text.strip() + "\n", encoding="utf-8")
    return out_md


if __name__ == "__main__":
    res_dir = pathlib.Path("/tmp/fam_final_research_build/results")
    chart_dir = pathlib.Path("/tmp/fam_final_research_build/charts")
    deliv_dir = pathlib.Path("/tmp/fam_final_research_build/deliverables")

    pdf_p = build_pdf(res_dir, chart_dir, deliv_dir / "FAM_Final_Research_FA.pdf")
    impl_p = build_implementation_plan_md(deliv_dir / "FAM_Implementation_Plan_FA.md")
    readme_p = build_readme_fa(deliv_dir / "README_FA.md")

    # Render ALL pages of FAM_Final_Research_FA.pdf to PNGs via pypdfium2 for visual QA!
    import pypdfium2 as pdfium
    qa_dir = pathlib.Path("/tmp/fam_final_research_build/pdf_qa_pages")
    qa_dir.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(pdf_p))
    n_pages = len(pdf)
    for i in range(n_pages):
        page = pdf[i]
        bmp = page.render(scale=1.6)
        bmp.to_pil().save(qa_dir / f"page_{i+1:02d}.png")
    print(f"Built PDF: {pdf_p} ({pdf_p.stat().st_size // 1024} KB, {n_pages} pages)")
    print(f"Built Plan: {impl_p} ({impl_p.stat().st_size // 1024} KB)")
    print(f"Rendered {n_pages} QA page PNGs into {qa_dir}")
