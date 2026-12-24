#!/usr/bin/env python3
"""
Shared ReportLab Persian RTL + English Technical PDF Builder Utilities.
Uses DejaVuSans / DejaVuSans-Bold (full Persian + Latin + symbol coverage)
and shapes each wrapped physical line independently so multi-line Persian RTL
paragraphs maintain exact reading order (top-to-bottom, right-to-left).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

FONT_REG_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

NAVY = colors.HexColor("#0F2942")
TEAL = colors.HexColor("#0D6E6E")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BG_LIGHT = colors.HexColor("#F8FAFC")
BG_ALT = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")
RED = colors.HexColor("#B91C1C")
RED_BG = colors.HexColor("#FEF2F2")
GREEN = colors.HexColor("#15803D")
GREEN_BG = colors.HexColor("#F0FDF4")
AMBER = colors.HexColor("#B45309")
AMBER_BG = colors.HexColor("#FFFBEB")

_RESHAPER = arabic_reshaper.ArabicReshaper(
    configuration={
        "delete_harakat": False,
        "support_ligatures": True,
    }
)
_PERSIAN_RE = re.compile(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def register_fonts() -> None:
    if "FAM_Sans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("FAM_Sans", FONT_REG_PATH))
    if "FAM_Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("FAM_Bold", FONT_BOLD_PATH))
    if "FAM_Mono" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("FAM_Mono", FONT_MONO_PATH))


def has_persian(text: str) -> bool:
    return bool(_PERSIAN_RE.search(text or ""))


def _escape_xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def shape_line(line: str) -> str:
    """Shape a single physical line containing Persian/Arabic + LTR tokens with strict RTL base direction."""
    if not line:
        return ""
    if not has_persian(line):
        return _escape_xml(line)
    reshaped = _RESHAPER.reshape(line)
    visual = get_display(reshaped, base_dir="R")
    return _escape_xml(visual)


def wrap_rtl_text(text: str, font_name: str, font_size: float, max_width_pt: float) -> str:
    """Wrap logical Persian/mixed text into physical lines using conservative ReportLab font metrics
    (0.93 safety factor so ReportLab NEVER performs a secondary LTR wrap on a pre-shaped RTL line!),
    then shape EACH physical line independently with bidi(base_dir='R')."""
    if not text:
        return ""
    if not has_persian(text):
        return _escape_xml(text).replace("\n", "<br/>")

    safe_w = max(24.0, max_width_pt * 0.92)
    out_lines: list[str] = []
    for raw_para in str(text).split("\n"):
        raw_para = raw_para.strip()
        if not raw_para:
            out_lines.append("")
            continue
        words = raw_para.split(" ")
        cur: list[str] = []
        for w in words:
            cand = (" ".join(cur + [w])).strip()
            vis_cand = get_display(_RESHAPER.reshape(cand), base_dir="R")
            if cur and pdfmetrics.stringWidth(vis_cand, font_name, font_size) > safe_w:
                out_lines.append(shape_line(" ".join(cur)))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            out_lines.append(shape_line(" ".join(cur)))
    return "<br/>".join(out_lines)


def make_styles() -> dict[str, ParagraphStyle]:
    register_fonts()
    return {
        "title_fa": ParagraphStyle("title_fa", fontName="FAM_Bold", fontSize=16, leading=23, textColor=NAVY, alignment=TA_RIGHT, spaceAfter=4),
        "subtitle_fa": ParagraphStyle("subtitle_fa", fontName="FAM_Sans", fontSize=10, leading=15, textColor=SLATE, alignment=TA_RIGHT, spaceAfter=8),
        "h1_fa": ParagraphStyle("h1_fa", fontName="FAM_Bold", fontSize=12.5, leading=19, textColor=NAVY, alignment=TA_RIGHT, spaceBefore=10, spaceAfter=4),
        "h2_fa": ParagraphStyle("h2_fa", fontName="FAM_Bold", fontSize=10.5, leading=16, textColor=TEAL, alignment=TA_RIGHT, spaceBefore=7, spaceAfter=3),
        "body_fa": ParagraphStyle("body_fa", fontName="FAM_Sans", fontSize=9.0, leading=14.8, textColor=colors.HexColor("#1E293B"), alignment=TA_RIGHT, spaceAfter=4),
        "bullet_fa": ParagraphStyle("bullet_fa", fontName="FAM_Sans", fontSize=8.8, leading=14.2, textColor=colors.HexColor("#1E293B"), alignment=TA_RIGHT, rightIndent=8, spaceAfter=2.5),
        "callout_fa": ParagraphStyle("callout_fa", fontName="FAM_Sans", fontSize=8.8, leading=14.2, textColor=NAVY, alignment=TA_RIGHT),
        "cell_fa": ParagraphStyle("cell_fa", fontName="FAM_Sans", fontSize=7.4, leading=10.8, textColor=colors.HexColor("#1E293B"), alignment=TA_RIGHT),
        "cell_en": ParagraphStyle("cell_en", fontName="FAM_Sans", fontSize=7.4, leading=10.5, textColor=colors.HexColor("#1E293B"), alignment=TA_LEFT),
        "cell_hdr": ParagraphStyle("cell_hdr", fontName="FAM_Bold", fontSize=7.6, leading=10.8, textColor=colors.white, alignment=TA_CENTER),
        "mono": ParagraphStyle("mono", fontName="FAM_Mono", fontSize=6.8, leading=9.5, textColor=colors.HexColor("#0F172A"), alignment=TA_LEFT),
        "caption_fa": ParagraphStyle("caption_fa", fontName="FAM_Sans", fontSize=8.0, leading=12, textColor=MUTED, alignment=TA_CENTER, spaceAfter=6),
    }


def p_fa(text: str, style: ParagraphStyle, width_pt: float) -> Paragraph:
    wrapped = wrap_rtl_text(text, style.fontName, style.fontSize, width_pt - style.leftIndent - style.rightIndent - 4)
    return Paragraph(wrapped, style)


def make_callout(text: str, styles: dict, width_pt: float, bg=BG_LIGHT, border_col=NAVY) -> Table:
    para = p_fa(text, styles["callout_fa"], width_pt - 14)
    t = Table([[para]], colWidths=[width_pt])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("LINEAFTER", (0, 0), (0, -1), 3.0, border_col),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def make_styled_table(headers: list[str], rows: list[list[str]], col_widths: list[float], styles: dict,
                      rtl_cols: set[int] | None = None) -> Table:
    rtl_cols = rtl_cols or set()
    hdr_cells = [Paragraph(wrap_rtl_text(h, "FAM_Bold", 7.6, w - 6), styles["cell_hdr"]) for h, w in zip(headers, col_widths)]
    data = [hdr_cells]
    for r in rows:
        row_cells = []
        for j, (val, w) in enumerate(zip(r, col_widths)):
            sval = "" if val is None else str(val)
            st = styles["cell_fa"] if (j in rtl_cols or has_persian(sval)) else styles["cell_en"]
            row_cells.append(Paragraph(wrap_rtl_text(sval, st.fontName, st.fontSize, w - 6), st))
        data.append(row_cells)
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            ts.append(("BACKGROUND", (0, i), (-1, i), BG_ALT))
    tbl.setStyle(TableStyle(ts))
    return tbl


def add_page_footer(canvas, doc, title_en: str = "FAM Phase 4.3 — Independent Scientific Validation") -> None:
    canvas.saveState()
    canvas.setFont("FAM_Sans", 7.5)
    canvas.setFillColor(MUTED)
    w, _ = doc.pagesize
    canvas.drawString(16 * mm, 10 * mm, title_en)
    canvas.drawRightString(w - 16 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()
