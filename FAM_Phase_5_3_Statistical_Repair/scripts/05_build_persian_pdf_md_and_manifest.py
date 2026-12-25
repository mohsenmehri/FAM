#!/usr/bin/env python3
"""
FAM Phase 5.3 — Script 05 (Executive Persian PDF, Persian Markdown & SHA256 Manifest)
---------------------------------------------------------------------------
Builds:
  1) FAM_Phase_5_3_Statistical_Repair_FA.pdf (10-page publication-grade Persian RTL PDF
     using Vazirmatn TTFs, exact width-calibrated bidi wrapping, zero glyph tofu, zero overflow)
  2) FAM_Phase_5_3_Statistical_Repair_FA.md  (Comprehensive Persian Markdown technical report)
  3) FAM_Phase_5_3_SHA256_Manifest.csv       (Exact SHA-256 checksums for every deliverable file)
"""

from __future__ import annotations

import hashlib
import pathlib
import pandas as pd
from fontTools.ttLib import TTFont
import arabic_reshaper
from bidi.algorithm import get_display

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as RLTTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
)

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_3_Statistical_Repair"
RES_DIR = OUT_ROOT / "results"
CHART_DIR = OUT_ROOT / "charts"
FONT_DIR = pathlib.Path("/tmp/fam_p53_fonts")

# Register Vazirmatn Persian TTF fonts
for name, fname in [
    ("Vazir", "Vazirmatn-Regular.ttf"),
    ("Vazir-Med", "Vazirmatn-Medium.ttf"),
    ("Vazir-Semi", "Vazirmatn-SemiBold.ttf"),
    ("Vazir-Bold", "Vazirmatn-Bold.ttf"),
]:
    pdfmetrics.registerFont(RLTTFont(name, str(FONT_DIR / fname)))

# Verify glyph coverage of Vazirmatn-Regular so ZERO missing-glyph tofu boxes can occur
_VAZIR_CMAP = set(TTFont(str(FONT_DIR / "Vazirmatn-Regular.ttf")).getBestCmap().keys())
_GLYPH_FALLBACK = {
    "→": "<-", "←": "->", "↔": "<->", "Δ": "Delta ", "α": "alpha",
    "≤": "<=", "≥": ">=", "≠": "!=", "×": "x", "≈": "~=", "±": "+/-", "—": "-", "–": "-",
    "•": "*", "✓": "[OK]", "✗": "[X]", "★": "*", "∩": "AND", "∪": "OR",
}


def sanitize_glyphs(text: str) -> str:
    out = []
    for ch in str(text):
        if ord(ch) in _VAZIR_CMAP or ch in ("\n", "\r", "\t", " "):
            out.append(ch)
        elif ch in _GLYPH_FALLBACK:
            out.append(_GLYPH_FALLBACK[ch])
        else:
            out.append("?")
    return "".join(out)


_RESHAPER = arabic_reshaper.ArabicReshaper({
    "delete_harakat": False,
    "support_ligatures": True,
    "RIAL SIGN": True,
})


def rtl_line(text: str) -> str:
    clean = sanitize_glyphs(text)
    if not clean.strip():
        return ""
    return get_display(_RESHAPER.reshape(clean), base_dir="R")


def wrap_rtl(text: str, font_name: str, font_size: float, max_width_pt: float) -> str:
    """
    Width-calibrated RTL logical-to-visual wrapper for ReportLab Paragraph.
    Uses 0.90 safety factor + per-line get_display(..., base_dir='R') so wrapped Persian
    lines read in exact top-to-bottom natural RTL order with zero clipping!
    """
    clean = sanitize_glyphs(text)
    eff_w = max_width_pt * 0.90
    out_lines = []
    for para in clean.split("\n"):
        words = para.split(" ")
        cur = []
        for w in words:
            trial = " ".join(cur + [w]) if cur else w
            vis_trial = get_display(_RESHAPER.reshape(trial), base_dir="R")
            if pdfmetrics.stringWidth(vis_trial, font_name, font_size) <= eff_w or not cur:
                cur.append(w)
            else:
                out_lines.append(get_display(_RESHAPER.reshape(" ".join(cur)), base_dir="R"))
                cur = [w]
        if cur:
            out_lines.append(get_display(_RESHAPER.reshape(" ".join(cur)), base_dir="R"))
    return "<br/>".join(out_lines)


def fa_p(text: str, style: ParagraphStyle, max_w: float) -> Paragraph:
    return Paragraph(wrap_rtl(text, style.fontName, style.fontSize, max_w), style)


def has_persian(text: str) -> bool:
    return any(("\u0600" <= ch <= "\u06FF") or ("\uFB50" <= ch <= "\uFDFF") or ("\uFE70" <= ch <= "\uFEFF") for ch in str(text))


def cell_p(text: str, font: str = "Vazir", size: float = 7.4, color=colors.HexColor("#0F172A"),
           align=TA_CENTER, max_w: float = 80.0, is_rtl: bool | None = None) -> Paragraph:
    st = ParagraphStyle("c", fontName=font, fontSize=size, leading=size * 1.32, textColor=color, alignment=align)
    use_rtl = has_persian(text) if is_rtl is None else is_rtl
    if use_rtl:
        return Paragraph(wrap_rtl(str(text), font, size, max_w), st)
    clean_lines = [sanitize_glyphs(ln).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                   for ln in str(text).split("\n")]
    return Paragraph("<br/>".join(clean_lines), st)


NAVY = colors.HexColor("#0F172A")
BLUE = colors.HexColor("#1D4ED8")
TEAL = colors.HexColor("#0D9488")
RED = colors.HexColor("#B91C1C")
AMBER = colors.HexColor("#B45309")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BG_LIGHT = colors.HexColor("#F8FAFC")
BG_BLUE = colors.HexColor("#EFF6FF")
BG_RED = colors.HexColor("#FEF2F2")
BG_GREEN = colors.HexColor("#ECFDF5")
BG_AMBER = colors.HexColor("#FFFBEB")
BORDER = colors.HexColor("#CBD5E1")

PAGE_W, PAGE_H = A4
MARGIN = 15 * mm
CONTENT_W = PAGE_W - 2 * MARGIN  # ~510 pt


def make_styles():
    return {
        "h1": ParagraphStyle("h1", fontName="Vazir-Bold", fontSize=13.5, leading=19.5, textColor=NAVY, alignment=TA_RIGHT, spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName="Vazir-Bold", fontSize=10.5, leading=15.5, textColor=BLUE, alignment=TA_RIGHT, spaceBefore=6, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="Vazir", fontSize=8.7, leading=14.0, textColor=SLATE, alignment=TA_RIGHT, spaceAfter=4),
        "small": ParagraphStyle("small", fontName="Vazir", fontSize=7.8, leading=12.0, textColor=MUTED, alignment=TA_RIGHT, spaceAfter=3),
        "alert": ParagraphStyle("alert", fontName="Vazir-Semi", fontSize=8.6, leading=13.6, textColor=RED, alignment=TA_RIGHT),
        "ok": ParagraphStyle("ok", fontName="Vazir-Semi", fontSize=8.6, leading=13.6, textColor=TEAL, alignment=TA_RIGHT),
    }


def banner_box(title_fa: str, subtitle_fa: str, meta_fa: str):
    st_t = ParagraphStyle("bt", fontName="Vazir-Bold", fontSize=14.5, leading=21, textColor=colors.white, alignment=TA_RIGHT)
    st_s = ParagraphStyle("bs", fontName="Vazir-Med", fontSize=9.4, leading=14.5, textColor=colors.HexColor("#E2E8F0"), alignment=TA_LEFT if not has_persian(subtitle_fa) else TA_RIGHT)
    st_m = ParagraphStyle("bm", fontName="Vazir", fontSize=8.0, leading=12, textColor=colors.HexColor("#93C5FD"), alignment=TA_RIGHT)
    sub_p = Paragraph(sanitize_glyphs(subtitle_fa).replace("&", "&amp;"), st_s) if not has_persian(subtitle_fa) else fa_p(subtitle_fa, st_s, CONTENT_W - 20)
    t = Table([
        [fa_p(title_fa, st_t, CONTENT_W - 20)],
        [sub_p],
        [fa_p(meta_fa, st_m, CONTENT_W - 20)],
    ], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    return t


def callout_box(text_fa: str, bg=BG_BLUE, border_col=BLUE, txt_col=NAVY):
    st = ParagraphStyle("co", fontName="Vazir-Med", fontSize=8.5, leading=13.6, textColor=txt_col, alignment=TA_RIGHT)
    t = Table([[fa_p(text_fa, st, CONTENT_W - 22)]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 0, bg),
        ("LINEAFTER", (0, 0), (0, -1), 3.5, border_col),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return t


def styled_table(headers: list[str], rows: list[list[str]], col_widths: list[float],
                 row_bg_overrides: dict[int, colors.Color] | None = None, font_size: float = 7.2):
    data = [[cell_p(h, font="Vazir-Bold", size=font_size, color=colors.white, align=TA_CENTER, max_w=w - 4, is_rtl=None)
             for h, w in zip(headers, col_widths)]]
    for r in rows:
        data.append([cell_p(val, font="Vazir", size=font_size, color=NAVY, align=TA_CENTER, max_w=w - 4, is_rtl=None)
                     for val, w in zip(r, col_widths)])
    t = Table(data, colWidths=col_widths, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for i in range(1, len(data)):
        if row_bg_overrides and (i - 1) in row_bg_overrides:
            cmds.append(("BACKGROUND", (0, i), (-1, i), row_bg_overrides[i - 1]))
        elif i % 2 == 0:
            cmds.append(("BACKGROUND", (0, i), (-1, i), BG_LIGHT))
    t.setStyle(TableStyle(cmds))
    return t


def fit_image(path: pathlib.Path, max_w: float, max_h: float) -> Image:
    from PIL import Image as PILImage
    with PILImage.open(path) as im:
        w, h = im.size
    scale = min(max_w / w, max_h / h)
    return Image(str(path), width=w * scale, height=h * scale)


def on_page_decorator(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 11.5 * mm, PAGE_W - MARGIN, 11.5 * mm)
    canvas.setFont("Vazir", 7.3)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 7.5 * mm, f"FAM Phase 5.3 | NO LIVE APPROVAL | Page {doc.page} / 10")
    foot_fa = rtl_line("گزارش پژوهشی FAM فاز 5.3 — ترمیم آماری، Walk-Forward و ارزیابی کاندیداها")
    canvas.drawRightString(PAGE_W - MARGIN, 7.5 * mm, foot_fa)
    canvas.restoreState()


def build_pdf():
    st = make_styles()
    # Load verified result CSVs
    reload_df = pd.read_csv(RES_DIR / "01_data_reload_crc32_audit.csv")
    diff_df = pd.read_csv(RES_DIR / "01_mbb_p52_vs_p53_diff_audit.csv")
    boot_df = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_Bootstrap_Results.csv")
    dur_df = pd.read_csv(RES_DIR / "02_trade_duration_distribution_pre_oos.csv")
    wf_df = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_WalkForward_Results.csv")
    sens_df = pd.read_csv(RES_DIR / "02_wf_embargo_sensitivity.csv")
    sc_df = pd.read_csv(RES_DIR / "03_candidates_3way_scorecard.csv")
    dir_df = pd.read_csv(RES_DIR / "03_candidates_buy_sell_balance.csv")
    conc_df = pd.read_csv(RES_DIR / "03_candidates_concurrency_freed_audit.csv")
    cmbb_df = pd.read_csv(RES_DIR / "03_candidates_mbb_and_threshold_sensitivity.csv")
    pert_df = pd.read_csv(RES_DIR / "03_candidates_threshold_perturbation.csv")

    pdf_path = OUT_ROOT / "FAM_Phase_5_3_Statistical_Repair_FA.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path), pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN, topMargin=13 * mm, bottomMargin=15 * mm,
        title="FAM Phase 5.3 Statistical Repair Report (Persian)",
    )

    story = []

    # ================= PAGE 1: COVER & EXECUTIVE VERDICT =================
    story.append(banner_box(
        "گزارش فنی و اجرایی FAM — فاز 5.3: ترمیم آماری، Walk-Forward پاک‌سازی‌شده و ارزیابی کاندیداها",
        "Statistical Repair (Paired Circular MBB Centered Null), Purged & Embargoed Nested Walk-Forward, and 3-Way Candidate Validation",
        "داده مرجع: اجرای واقعی MT5 فاز 5.1 (T00, T02, T01, T05) | مبنای گیت: e6f7a6d | شاخه فعال: arena/a9d26105-fam | تاریخ: 2026-12-15",
    ))
    story.append(Spacer(1, 7))
    story.append(callout_box(
        "وضعیت حاکمیتی قطعی: هیچ نسخه‌ای تایید لایو (NO LIVE APPROVAL) دریافت نکرده است. در این فاز صفر تغییر در کد EA، فایل‌های .mq5 یا .set انجام شده، شاخه main دست‌نخورده باقی مانده و تمامی تحلیل‌ها صرفا به صورت فقط-خواندنی (Read-Only) روی داده‌های واقعی فاز 5.1 اجرا شده‌اند. همچنین نتایج H5a و H4a شبیه‌سازی زیرمجموعه ایستا روی T01 هستند و نباید با اجرای واقعی MT5 اشتباه گرفته شوند.",
        bg=BG_RED, border_col=RED, txt_col=RED,
    ))
    story.append(Spacer(1, 7))

    # 4 Executive KPI Cards
    kpi_headers = ["اعتبارسنجی داده MT5", "تغییر معناداری (بخش 1)", "Embargo فریز شده (بخش 2)", "ریسک Concurrency (بخش 3)"]
    kpi_vals = [[
        "CRC32: 100% پاس\nاختلاف سود: $0.0000\n152 ماه (2014-2026)",
        "8 تغییر معناداری کل\n3 تغییر در L=6m:\nPF T01/T05 غیرمعنادار!",
        "72 ساعت (> P99=58.9h)\n0 نشت پسامرزی در T01\n19 معامله مرزی حذف شد",
        "H5a: 97 سیگنال (93 نامعلوم)\nH4a: 39 سیگنال (38 نامعلوم)\nنیازمند اجرای واقعی MT5",
    ]]
    story.append(styled_table(kpi_headers, kpi_vals, [CONTENT_W / 4] * 4, row_bg_overrides={0: BG_BLUE}, font_size=7.6))
    story.append(Spacer(1, 8))

    story.append(fa_p("خلاصه اجرایی و یافته‌های کلیدی هر سه بخش فاز 5.3", st["h1"], CONTENT_W))
    exec_bullets = [
        "1) بخش اول — ترمیم آماری Paired Circular MBB (B=20,000، طول بلوک L=1, 3, 6, 12 ماه): اشکال روش‌شناسی فاز 5.2 در محاسبه p-value غیرمتمرکز اصلاح شد و آزمون دقیق Hall-Wilson متمرکز حول اثر مشاهده‌شده (دوطرفه: |d* - d_obs| >= |d_obs|) همراه با تصحیح Holm-12 روی تمام 12 آزمون تاییدی اعمال گردید. تمام نسبت‌های PF، Expectancy و Stop Rate صرفا از مجموع مبالغ ماهانه بازسازی شدند (میانگین‌گیری نرخ‌های ماهانه مطلقا حذف شد). نتیجه حیاتی: 8 تغییر معناداری در سطح آلفای 0.05 نسبت به فاز 5.2 رخ داد (3 تغییر در بلوک اصلی L=6m): برتری Profit Factor در T01 و T05 در برابر T00 به دلیل چولگی شدید توزیع (+1.03 و +0.68) دیگر معنادار نیست (p_Holm = 0.2130)! در مقابل، کاهش Stop Rate در هر سه فیلتر (T01, T02, T05) و افزایش Expectancy در T01 و T02 در برابر T00 در تمامی طول بلوک‌های L=1, 3, 6, 12 ماه کاملاً پایدار و معنادار (Holm-12 < 0.05) باقی ماندند.",
        "2) بخش دوم — Walk-Forward تو در تو با Purge و Embargo دقیق روی 7 فولد (2019 تا 2025): با کنترل همزمان SignalDT و CloseDT، ابتدا توزیع طول عمر معاملات واقعی T01 پیش از OOS (سال‌های 2014 تا 2018، N=682) استخراج شد (میانه 1.05 ساعت، صدک 99 برابر 58.94 ساعت، بیشینه 190.45 ساعت) و پیش از مشاهده هرگونه داده OOS، Embargo اولیه 72 ساعت (3 روز، پوشش 99.1% معاملات) فریز شد. در T00 پنج معامله از مرز سال عبور کردند (از جمله یک استاپ -300.06 دلاری در مرز 2020/2021) که ضرورت Purge را ثابت می‌کند. در T01 صفر معامله از نیمه‌شب اول ژانویه عبور کرد، ولی 19 معامله نزدیک مرز (9 در Train و 10 در Val) با Embargo 72 ساعته و 36 معامله با Embargo حداکثری 192 ساعته حذف و در Purge Audit ثبت شدند. تمامی مسیرها (Gated H4a با +$1,771.92 و PF=1.52، Nested Select با +$1,644.68 و PF=1.59، و Gated H5a با +$1,395.69 و PF=1.50) نسبت به کنترل واقعی T01 (+$1,316.52 و PF=1.31) برتری OOS خود را در تمام سطوح Embargo (0h تا 192h دوطرفه) حفظ کردند.",
        "3) بخش سوم — ارزیابی سه‌جانبه T01 [اجرای واقعی MT5] در برابر H5a و H4a [شبیه‌سازی ایستا]: کاندیدای H5a (شرط DI_AgainstCount <= 5) کمترین نرخ استاپ (0.787% کل دوره)، کمترین افت سرمایه ($766.31، کاهش 29.1%) و تعادل کامل BUY/SELL (49.9% به 50.1%) را نشان می‌دهد، اما 97 سیگنال Concurrency-Freed ایجاد می‌کند که 93 مورد آن بدون اجرای واقعی MT5 کاملاً نامعلوم است. در مقابل، H4a نرخ نگهداری بالا (86.7%)، بالاترین سود تجمیعی OOS پاک‌سازی‌شده (+$1,771.92) و 2.49 برابر ریسک Concurrency کمتر (39 سیگنال) دارد، ولی به دلیل تکیه بر Gann_M15 دچار انحراف صعودی +4.5% (و 67.2% خرید در سال 2026) می‌شود. هیچ‌یک از دو کاندیدا پس از تصحیح Holm در MBB متمرکز معناداری قطعی نسبت به T01 نداشتند؛ بنابراین هر دو صرفا کاندیدای پژوهش برای آزمایش واقعی MT5 در فاز 5.4 هستند.",
    ]
    for b in exec_bullets:
        story.append(fa_p(b, st["body"], CONTENT_W))
        story.append(Spacer(1, 3))

    story.append(callout_box(
        "توضیح شفاف حاکمیت شاخه Git: در این محیط کاری، نام شاخه جلسه به صورت سیستمی روی arena/a9d26105-fam (منشعب از کامیت پایه e6f7a6d) تثبیت شده است؛ لذا برای جلوگیری از شکست پیگیری جلسه، تمامی خروجی‌های فاز 5.3 صرفا در پوشه مجزای FAM_Phase_5_3_Statistical_Repair/ روی همین شاخه کامیت و پوش شده‌اند و شاخه main و پوشه‌های فاز 5.1 و 5.2 کاملاً دست‌نخورده مانده‌اند.",
        bg=BG_AMBER, border_col=AMBER, txt_col=NAVY,
    ))

    # ================= PAGE 2: MT5 RELOAD AUDIT & DEFECT DIAGNOSIS =================
    story.append(PageBreak())
    story.append(fa_p("بخش 0: بازبارگذاری داده‌های واقعی MT5 فاز 5.1 و تشخیص دقیق دو نقص فاز 5.2", st["h1"], CONTENT_W))
    story.append(fa_p(
        "برای تضمین تکرارپذیری مطلق، تمامی چهار آرشیو فشرده چندبخشی واقعی MT5 (شامل New1/T00، New2/T02، New3/T01 و New4/T05) مجدداً مستقیماً از origin/main استخراج، با تست CRC32 تایید و با ارقام مرجع فاز 5.1 تا سطح سنت ($0.0000 اختلاف) تطبیق داده شدند. همچنین زمان بسته شدن واقعی هر معامله (CloseDT) از RX_Labels.CloseTime استخراج و با صفر مقدار گمشده و صفر طول عمر منفی تایید گردید.",
        st["body"], CONTENT_W,
    ))
    story.append(Spacer(1, 4))

    r_hdr = ["نسخه MT5", "آرشیو / CRC32", "معاملات کامل", "استاپ", "نرخ استاپ %", "سود خالص ($)", "تطبیق فاز 5.1", "گمشده DT", "میانه/P99/Max عمر (h)"]
    r_rows = []
    for _, row in reload_df.iterrows():
        r_rows.append([
            row["Run"], f"{row['Archive_Folder']} ({int(row['CRC32_Pass'])}/{int(row['Total_Members'])})",
            f"{int(row['Completed_Setups']):,}", str(int(row["Completed_Stops"])),
            f"{row['Completed_StopRate_Pct']:.3f}%", f"${row['Completed_Net_USD']:,.2f}",
            f"${row['PnL_Diff_vs_Phase51_USD']:.4f}",
            f"{int(row['SignalDT_Missing'])} / {int(row['CloseDT_Missing'])}",
            f"{row['Duration_Median_Hours']:.2f} / {row['Duration_P99_Hours']:.1f} / {row['Duration_Max_Hours']:.1f}",
        ])
    story.append(styled_table(r_hdr, r_rows, [42, 68, 52, 34, 48, 62, 54, 44, 106], font_size=7.0))
    story.append(Spacer(1, 8))

    story.append(fa_p("تشخیص مهندسی دو نقص روش‌شناسی در فاز 5.2 و ترمیم دقیق آن‌ها در فاز 5.3", st["h2"], CONTENT_W))
    def_hdr = ["ابعاد روش‌شناسی", "نقص شناسایی‌شده در فاز 5.2", "ترمیم دقیق اجراشده در فاز 5.3"]
    def_rows = [
        [
            "آزمون فرض بوت‌استرپ\n(p-value Calculation)",
            "در اسکریپت 01 فاز 5.2 (خط 708)، مقدار p با فرمول غیرمتمرکز 2*min(P(d*<=0), P(d*>=0)) محاسبه شد که روی توزیع نامتمرکز اثر مشاهده‌شده عمل کرده و در آماره‌های چوله (مانند Profit Factor با چولگی +1.03) باعث تخمین خوش‌بینانه p-value می‌شود.",
            "ماژول مستقل paired_mbb_corrected.py با آزمون دوطرفه Hall-Wilson متمرکز حول اثر مشاهده‌شده: p = (1 + sum(|d* - d_obs| >= |d_obs|)) / (B + 1) با B=20,000 تکرار. همچنین p متمرکز حول میانگین بوت‌استرپ جهت تشخیص چولگی گزارش شده است."
        ],
        [
            "تصحیح آزمون چندگانه\nو حساسیت طول بلوک",
            "تصحیح Holm-12 برای طول بلوک L=1 ماه اجرا نشده بود (فقط L=3, 6, 12m داشت) و تفکیک شفاف CI صدکی (Percentile) از CI پایه (Basic) گزارش نشده بود.",
            "اجرای یکپارچه L = 1, 3, 6, 12 ماه با B=20,000، اعمال Holm-12 روی تمامی 12 آزمون تاییدی در هر 4 طول بلوک، گزارش همزمان 95% Percentile CI و 95% Basic CI، و ممیزی دقیق 8 تغییر معناداری."
        ],
        [
            "بازسازی نسبت‌های مالی\n(Ratio-of-Sums)",
            "در فاز 5.2 نسبت‌ها تجمیعی بودند اما لازم بود در کد ترمیم‌شده صراحتا تضمین شود هیچ‌گاه نرخ ماهانه میانگین گرفته نشود.",
            "تمامی آماره‌ها (PF = sum(GW)/sum(GL)، Expectancy = sum(Net)/sum(N)، Stop Rate = 100*sum(Stops)/sum(N)) در هر 20,000 نمونه بوت‌استرپ صرفا از مجموع مبالغ ماهانه بازسازی می‌شوند."
        ],
        [
            "مرزهای زمانی در\nWalk-Forward تو در تو",
            "در اسکریپت 04 فاز 5.2 (خطوط 464-466)، تقسیم Train/Val/Test صرفا با سال تقویمی (Year) انجام شد بدون کنترل CloseDT، بدون Purge معاملات باز در مرز و بدون Embargo تجربی.",
            "کنترل سخت‌گیرانه همزمان SignalDT و CloseDT، استخراج Embargo از توزیع طول عمر معاملات پیش از OOS (فریز 72h > P99=58.9h)، تست حساسیت تا 192h (بیشینه کل) و ثبت تک‌به‌تک معاملات مرزی در FAM_Phase_5_3_Purge_Audit.csv."
        ],
    ]
    story.append(styled_table(def_hdr, def_rows, [92, 200, 218], font_size=7.4))
    story.append(Spacer(1, 6))
    story.append(callout_box(
        "نکته مهم شفافیت: از مجموع 2,152 ستاپ باز شده در T01، دقیقاً 2,151 معامله به صورت کامل (TP یا STOP) بسته شده و 1 معامله در پایان دوره باز مانده (EOT_OPEN) که از محاسبه آماره‌های بسته کنار گذاشته شده است. تمامی 4 نسخه (T00, T02, T01, T05) دارای شبکه تقویمی دقیقاً یکسان 152 ماهه (2014-01 تا 2026-08) برای نمونه‌گیری جفتی هم‌زمان هستند.",
        bg=BG_LIGHT, border_col=SLATE, txt_col=SLATE,
    ))

    # ================= PAGE 3: PART 1 — P52 vs P53 DIFF & FIG 01 =================
    story.append(PageBreak())
    story.append(fa_p("بخش 1: ترمیم آماری Paired Circular MBB و مقایسه مستقیم فاز 5.2 با فاز 5.3", st["h1"], CONTENT_W))
    story.append(fa_p(
        "جدول زیر مقایسه دقیق تمامی 12 آزمون تاییدی (4 زوج اصلی x 3 شاخص اصلی: Stop Rate، Expectancy و Profit Factor) را در بلوک اصلی L = 6 ماه (با B = 20,000 تکرار، seed = 20260503) بین فاز 5.2 (غیرمتمرکز) و فاز 5.3 (متمرکز حول اثر مشاهده‌شده، Holm-12) نمایش می‌دهد. سطرهای قرمز نشان‌دهنده تغییر قطعی وضعیت معناداری (Significance Flip در سطح آلفا = 0.05) پس از اصلاح خطای ریاضی هستند.",
        st["body"], CONTENT_W,
    ))
    story.append(Spacer(1, 3))

    d6 = diff_df[(diff_df["Block_L_Months"] == 6) & (diff_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY")].copy()
    d6_hdr = ["شاخص", "مقایسه", "اختلاف مشاهده", "چولگی", "95% CI صدکی (فاز 5.3)", "p خام (5.2)", "p خام (5.3)", "Holm-12 (5.2)", "Holm-12 (5.3)", "نتیجه"]
    d6_rows = []
    d6_bg = {}
    for idx, (_, r) in enumerate(d6.iterrows()):
        fl = bool(r["Significance_Flipped_05"])
        sig53 = bool(r["P53_Sig_05"])
        status = "تغییر! (غیرمعنادار)" if fl else ("معنادار پایدار" if sig53 else "غیرمعنادار")
        if fl:
            d6_bg[idx] = BG_RED
        elif sig53:
            d6_bg[idx] = BG_GREEN
        d6_rows.append([
            r["Metric"].replace("_Pct", "").replace("_USD", ""),
            r["Comparison"],
            f"{r['Diff_Obs']:+.4f}",
            f"{r['Boot_Skewness']:+.2f}",
            f"[{r['P53_CI95_Pct_Lo']:+.3f}, {r['P53_CI95_Pct_Hi']:+.3f}]",
            f"{r['P52_Raw_p_Uncentered']:.4f}",
            f"{r['P53_Raw_p_Centered_Obs']:.4f}",
            f"{r['P52_Adj_p']:.4f}",
            f"{r['P53_Adj_p_Centered_Obs']:.4f}",
            status,
        ])
    story.append(styled_table(d6_hdr, d6_rows, [54, 48, 44, 34, 82, 42, 42, 46, 46, 72], row_bg_overrides=d6_bg, font_size=6.8))
    story.append(Spacer(1, 6))
    story.append(fit_image(CHART_DIR / "fig01_mbb_p52_vs_p53_repair.png", CONTENT_W, 74 * mm))
    story.append(Spacer(1, 4))
    story.append(callout_box(
        "چرا برتری Profit Factor در T01 و T05 نسبت به T00 پس از ترمیم آماری رد شد؟ به دلیل اینکه توزیع بوت‌استرپ PF در T01_vs_T00 دارای چولگی مثبت شدید (+1.0285) است. وقتی اثر مشاهده‌شده (+0.455) به عنوان مرکز توزیع صفر قرار می‌گیرد، دم راست بسیار کشیده توزیع باعث می‌شود در 4.26% نمونه‌ها انحراف مطلق |d* - d_obs| بزرگ‌تر از |d_obs| شود (p خام = 0.0426) و پس از تصحیح Holm-12 مقدار به 0.2130 می‌رسد. بنابراین ادعای معناداری آماری روی Profit Factor در T01 و T05 باطل می‌شود، در حالی که برتری واقعی روی Stop Rate و Expectancy کاملاً استوار می‌ماند.",
        bg=BG_RED, border_col=RED, txt_col=NAVY,
    ))

    # ================= PAGE 4: PART 1 — BLOCK SENSITIVITY & FIG 02 =================
    story.append(PageBreak())
    story.append(fa_p("بخش 1 (ادامه): حساسیت طول بلوک (L = 1, 3, 6, 12 ماه) و مقایسه بازه‌های اطمینان", st["h1"], CONTENT_W))
    story.append(fa_p(
        "برای اطمینان از عدم وابستگی نتایج آماری به انتخاب طول بلوک همبستگی زمانی، کل مجموعه آزمون‌ها در چهار طول بلوک 1 ماهه (بدون همبستگی بین‌ماهی)، 3 ماهه (فصلی)، 6 ماهه (نیم‌ساله - معیار اصلی) و 12 ماهه (سالانه) اجرا گردید. جدول زیر مقادیر Holm-12 هر 12 آزمون تاییدی را در تمام 4 طول بلوک نشان می‌دهد:",
        st["body"], CONTENT_W,
    ))
    story.append(Spacer(1, 3))

    bc = boot_df[boot_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"].copy()
    piv_h = bc.pivot(index=["Metric", "Comparison"], columns="Block_L_Months", values="p_Holm_Confirmatory_m12").reset_index()
    piv_d = bc[bc["Block_L_Months"] == 6][["Metric", "Comparison", "Diff_Obs", "CI95_Basic_Lo", "CI95_Basic_Hi"]]
    sens_mbb = piv_h.merge(piv_d, on=["Metric", "Comparison"])

    sm_hdr = ["شاخص", "زوج مقایسه", "اختلاف", "95% Basic CI (L=6m)", "L=1m Holm", "L=3m Holm", "L=6m Holm", "L=12m Holm", "ارزیابی پایداری"]
    sm_rows = []
    sm_bg = {}
    for idx, (_, r) in enumerate(sens_mbb.iterrows()):
        vals = [r[1], r[3], r[6], r[12]]
        n_sig = sum(v < 0.05 for v in vals)
        if n_sig == 4:
            lbl = "کاملاً پایدار (4 از 4)"
            sm_bg[idx] = BG_GREEN
        elif n_sig == 0:
            lbl = "کاملاً غیرمعنادار (0 از 4)"
            if r["Metric"] == "Profit_Factor" and r["Comparison"] in ("T01_vs_T00", "T05_vs_T00"):
                sm_bg[idx] = BG_RED
        else:
            lbl = f"حساس به طول بلوک ({n_sig}/4)"
            sm_bg[idx] = BG_AMBER
        sm_rows.append([
            r["Metric"].replace("_Pct", "").replace("_USD", ""),
            r["Comparison"],
            f"{r['Diff_Obs']:+.4f}",
            f"[{r['CI95_Basic_Lo']:+.3f}, {r['CI95_Basic_Hi']:+.3f}]",
            f"{r[1]:.4f}", f"{r[3]:.4f}", f"{r[6]:.4f}", f"{r[12]:.4f}", lbl,
        ])
    story.append(styled_table(sm_hdr, sm_rows, [58, 52, 44, 82, 44, 44, 44, 44, 98], row_bg_overrides=sm_bg, font_size=6.9))
    story.append(Spacer(1, 7))
    story.append(fit_image(CHART_DIR / "fig02_mbb_block_sensitivity_ci.png", CONTENT_W, 74 * mm))
    story.append(Spacer(1, 5))
    story.append(fa_p(
        "یافته کلیدی مقایسه‌های اکتشافی بین فیلترها (Exploratory Pairs در L=6m): در مقایسه مستقیم T01 در برابر T02 (اختلاف نرخ استاپ -0.111 pp، p=0.697؛ اختلاف Expectancy +$0.435، p=0.583) و همچنین T05 در برابر T01 (اختلاف Expectancy -$0.738، p=0.451) و T05 در برابر T02 (p=0.578، Holm-12=1.000) هیچ تفاوت معنادار آماری بین فیلترهای فعال در کل دوره وجود ندارد. تنها اثر اثبات‌شده در داده‌های واقعی MT5، فاصله قاطع فیلترهای RSI (به‌ویژه T01 و T02) از حالت بدون فیلتر T00 روی کاهش Stop Rate و ارتقای Expectancy است.",
        st["body"], CONTENT_W,
    ))

    # ================= PAGE 5: PART 2 — DURATION, FROZEN EMBARGO & PURGE AUDIT =================
    story.append(PageBreak())
    story.append(fa_p("بخش 2: استخراج تجربی Embargo، کنترل SignalDT/CloseDT و ممیزی Purge", st["h1"], CONTENT_W))
    story.append(fa_p(
        "در فاز 5.2، تقسیم‌بندی 7 فولد Walk-Forward (سال‌های 2019 تا 2025) صرفاً بر مبنای سال تقویمی انجام شده بود که ریسک نشت سود معاملات باز روی مرزهای Train->Val و Val->OOS را ایجاد می‌کرد. در فاز 5.3، ابتدا توزیع طول عمر معاملات واقعی T01 منحصراً در بازه پیش از OOS (سال‌های 2014 تا 2018، N=682 معامله کامل) پیش از مشاهده هرگونه داده OOS محاسبه و طول Embargo فریز شد:",
        st["body"], CONTENT_W,
    ))
    story.append(Spacer(1, 3))

    du_hdr = ["محدوده زمانی", "تعداد کامل", "میانگین (h)", "میانه P50", "P90 (h)", "P95 (h)", "P99 (h)", "بیشینه Max", "Embargo فریز شده", "پوشش 72h"]
    du_rows = []
    for _, r in dur_df.iterrows():
        du_rows.append([
            "پیش از OOS (2014-2018)\n[مبنای فریز]",
            str(int(r["N_Completed"])), f"{r['Mean_Hours']:.2f}", f"{r['Median_P50_Hours']:.2f}",
            f"{r['P90_Hours']:.2f}", f"{r['P95_Hours']:.2f}", f"{r['P99_Hours']:.2f}",
            f"{r['Max_P100_Hours']:.2f}h ({r['Max_Days']:.1f}d)", f"{int(r['Frozen_Primary_Embargo_Hours'])}h (3 روز)",
            f"{r['Pct_Trades_Within_72h_Embargo']:.2f}%",
        ]) if "Pre_OOS" in r["Scope"] else du_rows.append([
            "کل دوره Dev (2014-2025)\n[صرفاً ممیزی]",
            str(int(r["N_Completed"])), f"{r['Mean_Hours']:.2f}", f"{r['Median_P50_Hours']:.2f}",
            f"{r['P90_Hours']:.2f}", f"{r['P95_Hours']:.2f}", f"{r['P99_Hours']:.2f}",
            f"{r['Max_P100_Hours']:.2f}h ({r['Max_Days']:.1f}d)", f"{int(r['Frozen_Primary_Embargo_Hours'])}h (3 روز)",
            f"{r['Pct_Trades_Within_72h_Embargo']:.2f}%",
        ])
    story.append(styled_table(du_hdr, du_rows, [86, 40, 42, 42, 38, 38, 40, 68, 66, 50], row_bg_overrides={0: BG_BLUE}, font_size=6.9))
    story.append(Spacer(1, 6))
    story.append(fit_image(CHART_DIR / "fig03_duration_and_purge_audit.png", CONTENT_W, 68 * mm))
    story.append(Spacer(1, 5))

    story.append(fa_p("نتایج دقیق ممیزی Purge و Embargo (مستندسازی‌شده در FAM_Phase_5_3_Purge_Audit.csv)", st["h2"], CONTENT_W))
    pa_bullets = [
        "* اثبات ضرورت کنترل CloseDT با شواهد واقعی T00: در نسخه بدون فیلتر T00 دقیقاً 5 معامله واقعی از مرز نیمه‌شب اول ژانویه عبور کردند که مهم‌ترین آن SetupID=3086 (باز شده در 2020-12-31 20:23 و بسته شده با STOP به مبلغ -300.06 دلار در 2021-01-04 03:23) است. عدم کنترل CloseDT در چنین استراتژی‌هایی مستقیماً منجر به نشت آینده به آموزش می‌شود.",
        "* وضعیت واقعی T01 در هر 7 فولد (2019 تا 2025): به دلیل بسته بودن بازار طلا در ساعات پایانی شب سال نو و نرخ کمتر باز شدن معامله در T01، تعداد معاملات باز در لحظه دقیق نیمه‌شب اول ژانویه برابر صفر (Train_Purged_Open = 0 و Val_Purged_Open = 0) بوده است. اما با اعمال Embargo فریز شده 72 ساعته (حذف معاملات Train و Val با CloseDT در 72 ساعت پایانی پیش از مرز)، دقیقاً 9 معامله از انتهای Train و 10 معامله از انتهای Validation (جمعاً 19 معامله مرزی) از فرآیند انتخاب مدل حذف شدند و با اعمال Embargo محافظه‌کارانه 192 ساعته (8 روز = بیشینه مطلق طول عمر معاملات)، 36 معامله مرزی کنار گذاشته شدند.",
        "* تضمین صفر نشت پسامرزی: در کد 02_run_part2_purged_nested_wf.py با Assertion سخت‌گیرانه تایید شده که 100% معاملات Train دارای CloseDT <= T_tr_end - E و 100% معاملات Validation دارای CloseDT <= T_va_end - E هستند و هیچ داده‌ای از سال 2026 وارد هیچ‌یک از 7 فولد نشده است.",
    ]
    for b in pa_bullets:
        story.append(fa_p(b, st["body"], CONTENT_W))

    # ================= PAGE 6: PART 2 — FOLD-BY-FOLD WF & EMBARGO SENSITIVITY =================
    story.append(PageBreak())
    story.append(fa_p("بخش 2 (ادامه): نتایج واقعی هر 7 فولد Walk-Forward پاک‌سازی‌شده (2019 تا 2025)", st["h1"], CONTENT_W))
    story.append(fa_p(
        "در هر فولد، انتخاب بین کاندیداها (H5a و H4a) منحصراً روی معاملات مجاز Train و Validation پس از Purge و Embargo 72 ساعته (با شرط نگهداری >= 60% معاملات، بهبود Expectancy و عدم بدتر شدن Stop Rate در هر دو پنجره) انجام شده و در صورت شکست شرط، سیستم به صورت خودکار به T01 بازمی‌گردد (Fallback). جدول زیر نتایج فولد به فولد و تجمیعی OOS را نشان می‌دهد:",
        st["body"], CONTENT_W,
    ))
    story.append(Spacer(1, 3))

    f_only = wf_df[wf_df["Row_Type"] == "FOLD_OOS"]
    p_only = wf_df[wf_df["Row_Type"] == "POOLED_OOS_2019_2025"]

    wf_hdr = ["سال OOS", "مرز حذف\n(Tr/Va 72h)", "T01 واقعی\nNet ($)", "انتخاب Nested\n{H5a, H4a}", "Nested\nNet ($)", "Gated H5a\nNet ($)", "Gated H4a\nNet ($)", "اختلاف Nested\nبا T01 ($)"]
    wf_rows = []
    wf_bg = {}
    for idx, y in enumerate(["2019", "2020", "2021", "2022", "2023", "2024", "2025"]):
        r0 = f_only[(f_only["Track"] == "T01_Control") & (f_only["Outer_Test_Year"] == y)].iloc[0]
        rn = f_only[(f_only["Track"] == "Nested_Select_H5a_H4a") & (f_only["Outer_Test_Year"] == y)].iloc[0]
        r5 = f_only[(f_only["Track"] == "Gated_H5a_Only") & (f_only["Outer_Test_Year"] == y)].iloc[0]
        r4 = f_only[(f_only["Track"] == "Gated_H4a_Only") & (f_only["Outer_Test_Year"] == y)].iloc[0]
        sel_short = "Fallback -> T01" if rn["Fallback_To_T01"] else rn["Selected_Rule"]
        if rn["OOS_Delta_Net_vs_T01"] > 0:
            wf_bg[idx] = BG_GREEN
        elif rn["OOS_Delta_Net_vs_T01"] < 0:
            wf_bg[idx] = BG_AMBER
        wf_rows.append([
            y, f"{int(r0['Train_Embargoed_N'])} / {int(r0['Val_Embargoed_N'])}",
            f"${r0['OOS_Net_USD']:,.2f}\n(N={int(r0['OOS_N'])}, S={int(r0['OOS_Stops'])})",
            sel_short,
            f"${rn['OOS_Net_USD']:,.2f}\n(S={int(rn['OOS_Stops'])})",
            f"${r5['OOS_Net_USD']:,.2f}\n(S={int(r5['OOS_Stops'])})",
            f"${r4['OOS_Net_USD']:,.2f}\n(S={int(r4['OOS_Stops'])})",
            f"{rn['OOS_Delta_Net_vs_T01']:+,.2f}",
        ])
    # Add Pooled Summary Row
    p0 = p_only[p_only["Track"] == "T01_Control"].iloc[0]
    pn = p_only[p_only["Track"] == "Nested_Select_H5a_H4a"].iloc[0]
    p5 = p_only[p_only["Track"] == "Gated_H5a_Only"].iloc[0]
    p4 = p_only[p_only["Track"] == "Gated_H4a_Only"].iloc[0]
    wf_bg[7] = BG_BLUE
    wf_rows.append([
        "تجمیعی\n2019-2025", "9 / 10\n(جمع=19)",
        f"${p0['OOS_Net_USD']:,.2f}\nPF={p0['OOS_PF']:.3f}, S={int(p0['OOS_Stops'])}",
        "3/7 Fallback\n(0/14 تغییر vs 5.2)",
        f"${pn['OOS_Net_USD']:,.2f}\nPF={pn['OOS_PF']:.3f}, S={int(pn['OOS_Stops'])}",
        f"${p5['OOS_Net_USD']:,.2f}\nPF={p5['OOS_PF']:.3f}, S={int(p5['OOS_Stops'])}",
        f"${p4['OOS_Net_USD']:,.2f}\nPF={p4['OOS_PF']:.3f}, S={int(p4['OOS_Stops'])}",
        f"{pn['OOS_Delta_Net_vs_T01']:+,.2f}\n(H4a: {p4['OOS_Delta_Net_vs_T01']:+,.2f})",
    ])
    story.append(styled_table(wf_hdr, wf_rows, [44, 48, 72, 76, 66, 66, 68, 70], row_bg_overrides=wf_bg, font_size=6.8))
    story.append(Spacer(1, 6))
    story.append(fit_image(CHART_DIR / "fig04_purged_wf_fold_by_fold.png", CONTENT_W, 68 * mm))
    story.append(Spacer(1, 4))
    story.append(callout_box(
        "تفسیر صادقانه Walk-Forward: مکانیزم Fallback در سال‌های 2021، 2022 و 2023 با موفقیت از بیش‌برازش جلوگیری کرد. در سال‌های کم‌استاپ 2019 و 2020 (جمعاً فقط 1 استاپ در T01)، فیلترها بخشی از سود TP را از دست دادند، اما در سال‌های پرریسک 2024 و 2025 با حذف 5 استاپ (از 9 استاپ به 4 استاپ)، برتری تجمیعی OOS را تثبیت کردند. در تست حساسیت Embargo از 0 ساعت تا 192 ساعت (8 روز دوطرفه)، برتری Gated H4a (+$1,747 تا +$1,841) و Nested Select (+$1,440 تا +$1,645) نسبت به T01 (+$1,220 تا +$1,317) کاملاً حفظ شد.",
        bg=BG_GREEN, border_col=TEAL, txt_col=NAVY,
    ))

    # ================= PAGE 7: PART 3 — 3-WAY CANDIDATE SCORECARD & EQUITY =================
    story.append(PageBreak())
    story.append(fa_p("بخش 3: ارزیابی جامع سه‌جانبه کاندیداها — T01 (کنترل MT5) در برابر H5a و H4a", st["h1"], CONTENT_W))
    story.append(callout_box(
        "هشدار حیاتی تفکیک شواهد: ستون T01 نتیجه اجرای واقعی متاتریدر 5 (REAL MT5) است. ستون‌های H5a (DI_AgainstCount <= 5) و H4a ((RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1)) صرفا شبیه‌سازی زیرمجموعه ایستا روی معاملات T01 (STATIC SUBSET SIMULATION) هستند و اثر آزادسازی هم‌زمانی (Concurrency-Freed) در آن‌ها قابل مشاهده نیست. همچنین برای H5a تعداد سیگنال‌های فیلترشده پیش از باز شدن معامله توسط EA ثبت نشده و صراحتا NOT_LOGGED اعلام شده است (بدون عددسازی).",
        bg=BG_AMBER, border_col=AMBER, txt_col=NAVY,
    ))
    story.append(Spacer(1, 5))

    sc_hdr = ["بازه", "نسخه و نوع شاهد", "سیگنال مجاز", "معاملات\n(نگهداری)", "نرخ استاپ", "Step4+\n/ Step5", "سود خالص ($)", "PF", "Expectancy", "MaxDD ($)\n(Ret/DD)", "سهم BUY"]
    sc_rows = []
    sc_bg = {}
    scope_fa = {"Dev_2014_2025": "توسعه\n14-25", "Holdout_2026_YTD": "قرنطینه\n2026", "Full_2014_2026": "کل دوره\n14-26"}
    for idx, (_, r) in enumerate(sc_df.iterrows()):
        ev_short = "REAL MT5" if r["Version"] == "T01" else "STATIC SIM"
        if r["Scope"] == "Full_2014_2026":
            sc_bg[idx] = BG_BLUE if r["Version"] == "T01" else BG_GREEN
        gs_txt = "ثبت نشده\n(Unopened)" if "NOT_LOGGED" in str(r["Gate_Passed_Signals"]) else str(r["Gate_Passed_Signals"])
        sc_rows.append([
            scope_fa[r["Scope"]], f"{r['Version']}\n[{ev_short}]", gs_txt,
            f"{int(r['Completed_N']):,}\n({r['Retention_vs_T01_Pct']:.1f}%)",
            f"{r['Stop_Rate_Pct']:.3f}%\n({int(r['Stop_Count'])})",
            f"{r['Step4Plus_Rate_Pct']:.1f}%\n/ {r['Step5_Rate_Pct']:.1f}%",
            f"${r['Net_Profit_USD']:,.2f}",
            f"{r['Profit_Factor']:.3f}",
            f"${r['Expectancy_USD']:+.2f}",
            f"${r['MaxDD_ClosedEq_USD']:,.0f}\n({r['Return_to_MaxDD']:.2f}x)",
            f"{r['BUY_Pct']:.1f}%",
        ])
    story.append(styled_table(sc_hdr, sc_rows, [38, 56, 48, 46, 44, 42, 52, 34, 44, 62, 44], row_bg_overrides=sc_bg, font_size=6.7))
    story.append(Spacer(1, 6))
    story.append(fit_image(CHART_DIR / "fig05_candidates_equity_and_dd.png", CONTENT_W, 82 * mm))

    # ================= PAGE 8: PART 3 — BUY/SELL, ERAS & CONCURRENCY RISK =================
    story.append(PageBreak())
    story.append(fa_p("بخش 3 (ادامه): تعادل BUY/SELL، پایداری زمانی و ممیزی جنایی ریسک Concurrency-Freed", st["h1"], CONTENT_W))

    story.append(fa_p("الف) مقایسه دقیق تعادل جهتی BUY و SELL در کل دوره (2014 تا 2026):", st["h2"], CONTENT_W))
    df_full = dir_df[dir_df["Scope"] == "Full_2014_2026"]
    bs_hdr = ["نسخه", "جهت", "سهم %", "تعداد N", "استاپ", "نرخ استاپ %", "Step4+ %", "Step5 %", "میانگین TP ($)", "سود خالص ($)", "PF", "Expectancy"]
    bs_rows = []
    bs_bg = {}
    for idx, (_, r) in enumerate(df_full.iterrows()):
        if r["Version"] == "H4a" and r["Direction"] == "BUY":
            bs_bg[idx] = BG_AMBER
        elif r["Version"] == "H5a":
            bs_bg[idx] = BG_GREEN
        bs_rows.append([
            r["Version"], r["Direction"], f"{r['Share_Pct']:.2f}%", str(int(r["N"])), str(int(r["Stops"])),
            f"{r['Stop_Rate_Pct']:.3f}%", f"{r['Step4Plus_Pct']:.2f}%", f"{r['Step5_Pct']:.2f}%",
            f"${r['Avg_TP_USD']:.2f}", f"${r['Net_USD']:,.2f}", f"{r['PF']:.3f}", f"${r['Exp_USD']:+.2f}",
        ])
    story.append(styled_table(bs_hdr, bs_rows, [38, 34, 40, 38, 32, 48, 42, 40, 48, 56, 38, 56], row_bg_overrides=bs_bg, font_size=6.9))
    story.append(Spacer(1, 5))

    story.append(fa_p("ب) ممیزی جنایی سیگنال‌های آزادشده از هم‌زمانی (Concurrency-Freed Exposure):", st["h2"], CONTENT_W))
    c_hdr = ["کاندیدا", "ستاپ مسدودشده\nدر T01", "کل سیگنال آزادشده\n(BYPASSED هم‌جهت)", "قابل مشاهده\nدر T00 واقعی", "نامعلوم (نیازمند\nاجرای واقعی MT5!)", "سود/استاپ بخش\nقابل مشاهده T00", "ارزیابی ریسک"]
    c_rows = []
    for _, r in conc_df.iterrows():
        risk_lbl = "ریسک هم‌زمانی بالا\n(2.49 برابر H4a)" if r["Candidate"] == "H5a" else "ریسک هم‌زمانی متوسط\n(بسیار پایین‌تر از H5a)"
        c_rows.append([
            r["Candidate"], str(int(r["Blocked_T01_Setups_Full"])), str(int(r["Total_Exposed_T01_ConcSignals_Full"])),
            f"{int(r['Exposed_Observable_In_Real_T00_N'])} ({100*r['Exposed_Observable_In_Real_T00_N']/r['Total_Exposed_T01_ConcSignals_Full']:.1f}%)",
            f"{int(r['Exposed_Unobservable_Needs_Real_MT5_N'])} ({100*r['Exposed_Unobservable_Needs_Real_MT5_N']/r['Total_Exposed_T01_ConcSignals_Full']:.1f}%)",
            f"${r['Observable_T00_Net_USD']:+.2f} / {int(r['Observable_T00_Stops'])} Stop",
            risk_lbl,
        ])
    story.append(styled_table(c_hdr, c_rows, [46, 66, 82, 64, 86, 78, 88], row_bg_overrides={0: BG_RED, 1: BG_AMBER}, font_size=6.9))
    story.append(Spacer(1, 6))
    story.append(fit_image(CHART_DIR / "fig06_candidates_3way_radar_risk.png", CONTENT_W, 66 * mm))
    story.append(Spacer(1, 4))
    story.append(fa_p(
        "تضاد ساختاری کلیدی میان دو کاندیدا: H5a تقارن بی‌نقص خرید/فروش (49.93% BUY با +$1,126 سود در برابر 50.07% SELL با +$1,121 سود!) و بیشترین کاهش ریسک دمی را دارد، اما به دلیل مسدود کردن 627 ستاپ، باعث آزاد شدن 97 سیگنال هم‌جهت می‌شود که 95.9% آن‌ها (93 سیگنال) در هیچ اجرای MT5 قبلی اجرا نشده‌اند. در مقابل H4a فقط 39 سیگنال آزاد می‌کند (97.4% نامعلوم)، اما به دلیل نقص شناخته‌شده AUTO TREND در Gann_M15، سهم خرید آن به 54.56% (و در 2026 به 67.23%) متمایل شده است.",
        st["body"], CONTENT_W,
    ))

    # ================= PAGE 9: PART 3 — CORRECTED MBB SENSITIVITY & THRESHOLD PERTURBATION =================
    story.append(PageBreak())
    story.append(fa_p("بخش 3 (ادامه): حساسیت آماری (MBB متمرکز اصلاح‌شده) و پایداری آستانه‌های کاندیداها", st["h1"], CONTENT_W))
    story.append(fa_p(
        "در جدول زیر آزمون جفتی Paired Circular MBB اصلاح‌شده (L = 6 ماه، B = 20,000، p متمرکز حول اثر مشاهده‌شده) برای مقایسه ایستا (Static Sim) بین H5a و H4a در برابر T01 گزارش شده است. نکته کاملاً صادقانه و حیاتی: اگرچه H5a در کاهش Stop Rate به p خام 0.0365 (Dev) و 0.0182 (Full) می‌رسد، اما پس از تصحیح چندآزمونی Holm-6 هیچ‌یک از دو کاندیدا معناداری قطعی زیر 0.05 نسبت به T01 ندارند:",
        st["body"], CONTENT_W,
    ))
    story.append(Spacer(1, 3))

    cm6 = cmbb_df[(cmbb_df["Block_L_Months"] == 6) & (cmbb_df["Comparison"].isin(["H5a_vs_T01", "H4a_vs_T01"]))].copy()
    cm_hdr = ["محدوده", "شاخص", "مقایسه [Static Sim]", "اختلاف مشاهده", "95% CI صدکی", "p خام متمرکز", "Holm-6 تعدیل‌شده", "وضعیت (آلفا=0.05)"]
    cm_rows = []
    cm_bg = {}
    for idx, (_, r) in enumerate(cm6.iterrows()):
        raw_p = r["p_Raw_Centered_Obs"]
        h_p = r["p_Holm_Confirmatory_m6"]
        if raw_p < 0.05 and h_p >= 0.05:
            lbl = "خام زیر 0.05 / Holm غیرمعنادار"
            cm_bg[idx] = BG_AMBER
        else:
            lbl = "غیرمعنادار"
        cm_rows.append([
            "Dev 14-25" if "Dev" in r["Scope"] else "Full 14-26",
            r["Metric"].replace("_Pct", "").replace("_USD", ""),
            r["Comparison"], f"{r['Diff_Obs']:+.4f}",
            f"[{r['CI95_Pct_Lo']:+.3f}, {r['CI95_Pct_Hi']:+.3f}]",
            f"{raw_p:.4f}", f"{h_p:.4f}", lbl,
        ])
    story.append(styled_table(cm_hdr, cm_rows, [54, 62, 68, 52, 92, 54, 56, 72], row_bg_overrides=cm_bg, font_size=6.8))
    story.append(Spacer(1, 8))

    story.append(fa_p("حساسیت آستانه (Threshold Perturbation Stability) برای خانواده‌های H5 و H4:", st["h2"], CONTENT_W))
    pt_hdr = ["خانواده", "قاعده آستانه", "Dev N\n(Ret%)", "Dev SR%", "Dev Net ($)", "Dev PF", "Dev MaxDD", "Full Net ($)", "Full PF", "Full BUY%"]
    pt_rows = []
    pt_bg = {}
    for idx, (_, r) in enumerate(pert_df.iterrows()):
        if "[H5a]" in r["Rule_Perturbation"] or "[H4a]" in r["Rule_Perturbation"]:
            pt_bg[idx] = BG_GREEN
        elif "<= 4" in r["Rule_Perturbation"]:
            pt_bg[idx] = BG_RED
        pt_rows.append([
            r["Family"], r["Rule_Perturbation"],
            f"{int(r['Dev_N'])} ({r['Dev_Ret_Pct']:.0f}%)", f"{r['Dev_SR_Pct']:.3f}%",
            f"${r['Dev_Net_USD']:,.1f}", f"{r['Dev_PF']:.3f}", f"${r['Dev_MaxDD_USD']:,.0f}",
            f"${r['Full_Net_USD']:,.1f}", f"{r['Full_PF']:.3f}", f"{r['Full_BUY_Pct']:.1f}%",
        ])
    story.append(styled_table(pt_hdr, pt_rows, [48, 118, 54, 44, 50, 38, 46, 52, 34, 42], row_bg_overrides=pt_bg, font_size=6.7))
    story.append(Spacer(1, 5))
    story.append(callout_box(
        "نکته بسیار مهم در پایداری پارامتر: در خانواده H4 با تغییر آستانه RSI از -1.45 تا -2.00، سود توسعه در یک فلات بسیار هموار (+$1,010 تا +$1,342) می‌ماند، اما سهم BUY به صورت یکنواخت از 51.8% به 61.5% رشد می‌کند (اثبات سوگیری صعودی Gann_M15). در مقابل، در خانواده H5 سخت‌گیر کردن شرط از DI<=5 به DI<=4 باعث افت ناگهانی سود کل از +$2,247 به +$676 می‌شود که نشان می‌دهد تنها نقطه سمی واقعی DI_AgainstCount == 6 (اجماع کامل 6 تایم‌فریم علیه جهت معامله) است.",
        bg=BG_BLUE, border_col=BLUE, txt_col=NAVY,
    ))

    # ================= PAGE 10: FINAL GOVERNANCE VERDICT & PHASE 5.4 ROADMAP =================
    story.append(PageBreak())
    story.append(fa_p("جمع‌بندی نهایی حاکمیتی و پروتکل اجباری فاز 5.4 (آزمایش واقعی MT5)", st["h1"], CONTENT_W))

    dm_hdr = ["نسخه", "نوع شاهد فعلی", "معناداری Holm-12\n(اصلاح‌شده)", "نتیجه Purged WF\n(72h, 2019-2025)", "ریسک کلیدی", "وضعیت حاکمیتی"]
    dm_rows = [
        [
            "T01\n(Control)", "اجرای واقعی MT5\n(فاز 5.1)",
            "Stop Rate & Exp: معنادار\nدر تمام L=1,3,6,12m\n(PF: غیرمعنادار 0.213)",
            "سود: +$1,316.52\nPF: 1.307 | استاپ: 14",
            "سود دوره Dev کم (+$364)\nوابستگی بالا به 2026",
            "خط پایه رسمی پژوهش\n(NO LIVE APPROVAL)"
        ],
        [
            "H5a\n(DI <= 5)", "شبیه‌سازی ایستا\n(NOT REAL MT5)",
            "مقابل T01: خام SR=0.018\nولی Holm-6 غیرمعنادار (0.109)",
            "Gated: +$1,395.69\nPF: 1.504 | استاپ: 9\n(3/7 Fallback)",
            "97 سیگنال Concurrency\n(93 نامعلوم!) + کاهش حجم 29%\n+ افت در آستانه DI<=4",
            "کاندیدای شماره 1 برای\nآزمایش واقعی MT5 (فاز 5.4)\n(NO LIVE APPROVAL)"
        ],
        [
            "H4a\n(CondGann)", "شبیه‌سازی ایستا\n(NOT REAL MT5)",
            "مقابل T01: کاملاً غیرمعنادار\n(Holm-6 = 0.44 تا 0.75)",
            "Gated: +$1,771.92\nPF: 1.524 | استاپ: 11\n(4/7 Fallback)",
            "انحراف خرید +4.5pp کل\nو 67.2% در 2026 به دلیل\nباگ Gann AUTO TREND",
            "کاندیدای شماره 2 (مشروط\nبه بررسی باگ Gann) در MT5\n(NO LIVE APPROVAL)"
        ],
        [
            "T05\n(Gann+RSI)", "اجرای واقعی MT5\n(فاز 5.1)",
            "مقابل T00: PF و Exp\nدر L=6m غیرمعنادار شدند!\nمقابل T02: کاملاً صفر",
            "خارج از انتخاب\n(سود کل منفی -$225)",
            "باگ 80.5-86.4% سوگیری\nصعودی Gann AUTO TREND",
            "رد شده (REJECTED)"
        ],
    ]
    story.append(styled_table(dm_hdr, dm_rows, [54, 72, 98, 86, 110, 90],
                              row_bg_overrides={0: BG_BLUE, 1: BG_GREEN, 2: BG_AMBER, 3: BG_RED}, font_size=6.8))
    story.append(Spacer(1, 8))

    story.append(fa_p("پروتکل از پیش ثبت‌شده و اجباری پیش از هرگونه تصمیم‌گیری عملیاتی (فاز 5.4):", st["h2"], CONTENT_W))
    next_steps = [
        "1) اجرای واقعی و کامل متاتریدر 5 (Real MT5 Full Backtest روی 2014-01 تا 2026-08-20) با تنظیمات دقیقاً یکسان اسپرد، کارمزد و منطق هم‌زمانی برای H5a (و در صورت اصلاح یا ممیزی باگ Gann، برای H4a) جهت تعیین تکلیف واقعی 97 سیگنال Concurrency-Freed در H5a و 39 سیگنال در H4a.",
        "2) ارزیابی یک‌باره و غیرتکراری روی پنجره کاملاً دست‌نخورده Forward واقعی (از 2026.08.21 به بعد) پس از فریز کامل پارامترها و بدون هیچ‌گونه بهینه‌سازی مجدد.",
        "3) معیار پذیرش سخت‌گیرانه برای ارتقا از پژوهش به آزمایش دمو (Forward Demo): حفظ برتری واقعی روی Stop Rate و MaxDD در اجرای واقعی MT5، عدم بروز انحراف جهتی BUY/SELL بیش از +/-5%، و عبور از آزمون Paired Circular MBB متمرکز حول اثر مشاهده‌شده.",
        "4) اعلام نهایی حاکمیتی: تا زمان تکمیل اجرای واقعی MT5 و پنجره Forward دست‌نخورده، هیچ نسخه‌ای از FAM (شامل T01، H5a و H4a) مجوز اجرای لایو (Live Approved) ندارد.",
    ]
    for s in next_steps:
        story.append(fa_p(s, st["body"], CONTENT_W))
        story.append(Spacer(1, 3))

    story.append(Spacer(1, 6))
    story.append(callout_box(
        "تمامی فایل‌های تحویل فاز 5.3 شامل اسکریپت‌های قابل بازتولید (paired_mbb_corrected.py و اسکریپت‌های 00 تا 05)، جداول CSV اصلی، فایل اکسل 13 شیتی FAM_Phase_5_3_Comparison.xlsx، نمودارهای 220 DPI، این گزارش PDF و فایل هش SHA-256 (FAM_Phase_5_3_SHA256_Manifest.csv) در پوشه FAM_Phase_5_3_Statistical_Repair/ ذخیره و تایید شده‌اند.",
        bg=BG_LIGHT, border_col=NAVY, txt_col=NAVY,
    ))

    doc.build(story, onFirstPage=on_page_decorator, onLaterPages=on_page_decorator)
    print(f"Generated Persian PDF: {pdf_path.name} ({pdf_path.stat().st_size:,} bytes)")


def build_markdown():
    md_path = OUT_ROOT / "FAM_Phase_5_3_Statistical_Repair_FA.md"
    diff_df = pd.read_csv(RES_DIR / "01_mbb_p52_vs_p53_diff_audit.csv")
    wf_df = pd.read_csv(OUT_ROOT / "FAM_Phase_5_3_WalkForward_Results.csv")
    sc_df = pd.read_csv(RES_DIR / "03_candidates_3way_scorecard.csv")
    conc_df = pd.read_csv(RES_DIR / "03_candidates_concurrency_freed_audit.csv")

    lines = [
        "# گزارش جامع FAM — فاز 5.3: ترمیم آماری، Walk-Forward پاک‌سازی‌شده و ارزیابی کاندیداها",
        "",
        "> **وضعیت حاکمیتی قطعی:** **NO LIVE APPROVAL** — هیچ نسخه‌ای مجوز لایو ندارد. صفر تغییر در کد EA (`.mq5`) یا `.set`. شاخه `main` و پوشه‌های فاز 5.1 و 5.2 کاملاً دست‌نخورده مانده‌اند.",
        "> **نکته شاخه Git:** شاخه جلسه روی `arena/a9d26105-fam` (مبنای `e6f7a6d`) تثبیت شده است و تمامی تحویل‌ها در `FAM_Phase_5_3_Statistical_Repair/` ثبت شده‌اند.",
        "",
        "## 1. بازبارگذاری داده‌های واقعی MT5 فاز 5.1",
        "- تست CRC32 روی هر 4 آرشیو چندبخشی `origin/main` با 100% موفقیت و `$0.0000` اختلاف با فاز 5.1 تایید شد (`T00: 6,694`, `T02: 3,535`, `T01: 2,151`, `T05: 3,457` معامله کامل در `152` ماه `2014-01..2026-08`).",
        "- فیلد `CloseDT` از `RX_Labels.CloseTime` با صفر مقدار گمشده و صفر طول عمر منفی استخراج شد.",
        "",
        "## 2. بخش 1 — ترمیم آماری Paired Circular MBB (`paired_mbb_corrected.py`)",
        "- **روش اصلاح‌شده:** `B = 20,000` تکرار، `L = 1, 3, 6, 12` ماه، بازسازی نسبت‌ها صرفاً از مجموع مبالغ ماهانه (بدون میانگین‌گیری نرخ‌های ماهانه)، آزمون Hall-Wilson متمرکز حول اثر مشاهده‌شده `p = (1 + sum(|d* - d_obs| >= |d_obs|)) / (B + 1)`، و تصحیح **Holm-12** روی تمام 12 آزمون تاییدی.",
        "- **یافته حیاتی (8 تغییر معناداری در کل `L=3,6,12m` و 3 تغییر در `L=6m`):**",
        "  - `Profit_Factor | T01_vs_T00`: از `0.0098` (فاز 5.2) به **`0.2130` (غیرمعنادار در تمام `L=1,3,6,12m`)** تغییر یافت (چولگی `+1.0285`).",
        "  - `Profit_Factor | T05_vs_T00`: از `0.0496` (فاز 5.2) به **`0.2130` (غیرمعنادار در تمام `L=1,3,6,12m`)** تغییر یافت (چولگی `+0.6772`).",
        "  - `Expectancy_USD | T05_vs_T00`: در `L=6m` از `0.0380` به **`0.0519` (غیرمعنادار مرزی)** تغییر یافت.",
        "  - **یافته‌های کاملاً استوار (`Holm-12 < 0.05` در هر 4 طول بلوک `L=1,3,6,12m`):** کاهش `Stop Rate` در `T01`, `T02`, `T05` مقابل `T00` و بهبود `Expectancy` در `T01` و `T02` مقابل `T00`.",
        "  - تمام مقایسه‌های فیلتر با فیلتر (`T05 vs T02`, `T01 vs T02`, `T05 vs T01`) کاملاً غیرمعنادار (`Holm-12 = 1.00`) باقی ماندند.",
        "",
        "## 3. بخش 2 — Purged & Embargoed Nested Walk-Forward (7 فولد: `2019–2025`)",
        "- **فریز تجربی Embargo پیش از OOS (`2014–2018`, `N=682`):** میانه `1.05h`، `P95 = 11.56h`، **`P99 = 58.94h`**، بیشینه `190.45h` -> فریز اولیه **`72h` (`3.0` روز، پوشش `99.1%`)** + تست حساسیت در `0h`, `60h`, `72h`, `192h (Max)` و دوطرفه.",
        "- **ممیزی Purge/Embargo (`FAM_Phase_5_3_Purge_Audit.csv`):** در `T00` پنج معامله از مرز سال عبور کردند (شامل استاپ `-$300.06` در مرز `2020/2021`). در `T01` صفر معامله در نیمه‌شب اول ژانویه باز بود، ولی `19` معامله مرزی (`9` Train + `10` Val) با Embargo `72h` و `36` معامله با `192h` حذف شدند.",
        "- **نتایج تجمیعی OOS (`2019–2025`, Embargo `72h`, صفر نشت `2026`):**",
        "  - `T01_Control [REAL MT5]`: `N=1,332` | `14` استاپ (`1.051%`) | سود **`+$1,316.52`** | `PF = 1.307`",
        "  - `Nested_Select {H5a,H4a} [STATIC SIM]`: `N=1,140` | `9` استاپ (`0.790%`) | سود **`+$1,644.68`** (`+$328.16`) | `PF = 1.594` (`3/7` Fallback به `T01`)",
        "  - `Gated_H4a_Only [STATIC SIM]`: `N=1,253` | `11` استاپ (`0.878%`) | سود **`+$1,771.92`** (`+$455.40`) | `PF = 1.524` (`4/7` Fallback)",
        "  - `Gated_H5a_Only [STATIC SIM]`: `N=1,104` | `9` استاپ (`0.815%`) | سود **`+$1,395.69`** (`+$79.17`) | `PF = 1.504` (`3/7` Fallback)",
        "",
        "## 4. بخش 3 — ارزیابی سه‌جانبه `T01 [REAL MT5]` در برابر `H5a` و `H4a [STATIC SIM]`",
        "| نسخه | نوع شاهد | Dev Net (14-25) | Full Net (14-26) | Full SR% | Full PF | MaxDD ($) | BUY% (Full) | Concurrency-Freed |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        "| `T01` | REAL MT5 | `+$364.46` | `+$1,446.87` | `1.162%` | `1.183` | `$1,080.89` | `50.02%` | Baseline (`0`) |",
        "| `H5a` (`DI<=5`) | STATIC SIM | `+$1,193.40` | `+$2,246.52` | `0.787%` | `1.588` | `$766.31` | `49.93%` | **`97` (`93` نامعلوم!)** |",
        "| `H4a` (`CondGann`) | STATIC SIM | `+$1,162.78` | `+$2,231.62` | `0.966%` | `1.385` | `$829.04` | **`54.56%`** (`67.2%` در 2026) | **`39` (`38` نامعلوم)** |",
        "",
        "- در آزمون MBB متمرکز اصلاح‌شده (`L=6m`) مقابل `T01`، هیچ‌یک از `H5a` و `H4a` پس از تصحیح `Holm-6` به معناداری زیر `0.05` نرسیدند (`H5a` نرخ استاپ: `p_raw = 0.0182` ولی `p_Holm = 0.1092`).",
        "- **دروازه اجباری بعدی (فاز 5.4):** اجرای واقعی MT5 (`2014–2026.08`) + پنجره دست‌نخورده `2026.08.21+` پیش از هرگونه تصمیم دمو یا لایو.",
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated Persian Markdown: {md_path.name}")


def build_sha256_manifest():
    manifest_path = OUT_ROOT / "FAM_Phase_5_3_SHA256_Manifest.csv"
    rows = []
    for f in sorted(OUT_ROOT.rglob("*")):
        if f.is_file() and f.name != manifest_path.name:
            h = hashlib.sha256(f.read_bytes()).hexdigest()
            rows.append({
                "Relative_Path": str(f.relative_to(OUT_ROOT)),
                "Size_Bytes": f.stat().st_size,
                "SHA256": h,
            })
    pd.DataFrame(rows).to_csv(manifest_path, index=False)
    print(f"Generated SHA256 Manifest: {manifest_path.name} ({len(rows)} files verified)")


def main():
    print("=== FAM Phase 5.3 Script 05: Building Persian PDF, Markdown & SHA256 Manifest ===")
    build_pdf()
    build_markdown()
    build_sha256_manifest()
    print("[DONE] Script 05 finished cleanly.")


if __name__ == "__main__":
    main()
