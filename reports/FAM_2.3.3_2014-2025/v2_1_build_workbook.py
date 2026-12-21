"""Builds FAM_Audit_V2.xlsx with 33 Persian RTL sheets, live Excel formulas, native charts,
full 18-dataset coverage, and TwoCellAnchor sort/filter-safe embedded screenshots.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Sequence

import openpyxl as xl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.drawing.image import Image as XLImage
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from v2_common import GANN_TFS, calendar_nights, cents_to_float, safe_float, safe_int, sha256_file, to_cents

# Color Palette
NAVY = "153453"
NAVY_SUB = "234B72"
ZEBRA = "EBF4F6"
WHITE = "FFFFFF"
TOTAL_BG = "DCE9F2"
KPI_BG = "F3F7FA"
WARN_BG = "FDF2F2"
TEXT_DARK = "143950"
TEXT_RED = "B83236"
TEXT_GREEN = "15614B"
BORDER_LIGHT = "CBD5E1"

# Reusable styles
FILL_HEAD = PatternFill("solid", fgColor=NAVY)
FILL_SUBHEAD = PatternFill("solid", fgColor=NAVY_SUB)
FILL_ZEBRA = PatternFill("solid", fgColor=ZEBRA)
FILL_WHITE = PatternFill("solid", fgColor=WHITE)
FILL_TOTAL = PatternFill("solid", fgColor=TOTAL_BG)
FILL_KPI = PatternFill("solid", fgColor=KPI_BG)
FILL_WARN = PatternFill("solid", fgColor=WARN_BG)

FONT_HEAD = Font(name="Tahoma", size=10, bold=True, color=WHITE)
FONT_TITLE = Font(name="Tahoma", size=14, bold=True, color=WHITE)
FONT_SEC = Font(name="Tahoma", size=11, bold=True, color=WHITE)
FONT_BODY = Font(name="Tahoma", size=10, bold=False, color=TEXT_DARK)
FONT_BODY_RED = Font(name="Tahoma", size=10, bold=False, color=TEXT_RED)
FONT_BODY_GREEN = Font(name="Tahoma", size=10, bold=False, color=TEXT_GREEN)
FONT_TOTAL = Font(name="Tahoma", size=10, bold=True, color=TEXT_DARK)
FONT_TOTAL_RED = Font(name="Tahoma", size=10, bold=True, color=TEXT_RED)
FONT_KPI_LBL = Font(name="Tahoma", size=9, bold=True, color=NAVY_SUB)
FONT_KPI_VAL = Font(name="Tahoma", size=13, bold=True, color=NAVY)
FONT_KPI_VAL_RED = Font(name="Tahoma", size=13, bold=True, color=TEXT_RED)
FONT_KPI_VAL_GREEN = Font(name="Tahoma", size=13, bold=True, color=TEXT_GREEN)

THIN_SIDE = Side(style="thin", color=BORDER_LIGHT)
NAVY_SIDE = Side(style="thin", color=NAVY)
DOUBLE_SIDE = Side(style="double", color=NAVY)

BORDER_CELL = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
BORDER_TOTAL = Border(left=THIN_SIDE, right=THIN_SIDE, top=NAVY_SIDE, bottom=DOUBLE_SIDE)
BORDER_KPI = Border(left=THIN_SIDE, right=THIN_SIDE, top=NAVY_SIDE, bottom=THIN_SIDE)

ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=False)
ALIGN_CENTER_WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_RIGHT_WRAP = Alignment(horizontal="right", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=False)

# Number formats
FMT_INT = "#,##0"
FMT_USD = "#,##0.00;[Red]-#,##0.00;0.00"
FMT_PCT = "0.00%"
FMT_PF = "0.000"
FMT_DEC4 = "0.0000"
FMT_DEC2 = "#,##0.00"
FMT_PRICE = "#,##0.000"


def _init_ws(wb: xl.Workbook, title: str, freeze: str | None = "B2", gridlines: bool = True):
    ws = wb.create_sheet(title)
    ws.sheet_view.rightToLeft = True
    ws.sheet_view.showGridLines = gridlines
    if freeze:
        ws.freeze_panes = freeze
    return ws


def _apply_col_widths(ws, widths: dict[int, float] | None = None, cap: int = 85, min_w: int = 13):
    widths = widths or {}
    for col_idx in range(1, ws.max_column + 1):
        col_ltr = get_column_letter(col_idx)
        if col_idx in widths:
            ws.column_dimensions[col_ltr].width = widths[col_idx]
            continue
        max_len = 0
        for row_idx in range(1, min(ws.max_row, 2500) + 1):
            v = ws.cell(row_idx, col_idx).value
            if v is None:
                continue
            s = str(v)
            if s.startswith("="):
                s = "123,456.78"
            if len(s) > max_len:
                max_len = len(s)
        ws.column_dimensions[col_ltr].width = min(cap, max(min_w, max_len + 4))


def _style_table(
    ws,
    start_row: int,
    end_row: int,
    num_cols: int,
    col_formats: dict[int, str] | None = None,
    total_rows: set[int] | None = None,
    wrap_cols: set[int] | None = None,
    right_cols: set[int] | None = None,
    add_filter: bool = True,
    header_height: float = 32,
    row_height: float | None = 21,
):
    col_formats = col_formats or {}
    total_rows = total_rows or set()
    wrap_cols = wrap_cols or set()
    right_cols = right_cols or set()

    ws.row_dimensions[start_row].height = header_height
    for c in range(1, num_cols + 1):
        cell = ws.cell(start_row, c)
        cell.fill = FILL_HEAD
        cell.font = FONT_HEAD
        cell.alignment = ALIGN_CENTER_WRAP
        cell.border = BORDER_CELL

    for r in range(start_row + 1, end_row + 1):
        if row_height is not None:
            ws.row_dimensions[r].height = row_height
        is_tot = r in total_rows
        fill = FILL_TOTAL if is_tot else (FILL_ZEBRA if r % 2 == 0 else FILL_WHITE)
        border = BORDER_TOTAL if is_tot else BORDER_CELL
        for c in range(1, num_cols + 1):
            cell = ws.cell(r, c)
            cell.fill = fill
            cell.border = border
            val = cell.value
            is_neg = isinstance(val, (int, float)) and not isinstance(val, bool) and val < 0
            if is_tot:
                cell.font = FONT_TOTAL_RED if is_neg else FONT_TOTAL
            else:
                cell.font = FONT_BODY_RED if is_neg else FONT_BODY
            if c in right_cols:
                cell.alignment = ALIGN_RIGHT_WRAP
            elif c in wrap_cols:
                cell.alignment = ALIGN_CENTER_WRAP
            else:
                cell.alignment = ALIGN_CENTER
            if c in col_formats and val is not None and val != "":
                cell.number_format = col_formats[c]

    if add_filter and end_row >= start_row:
        ws.auto_filter.ref = f"A{start_row}:{get_column_letter(num_cols)}{end_row}"


def _write_section_banner(ws, row: int, col_start: int, col_end: int, text: str, fill=FILL_SUBHEAD):
    ws.merge_cells(start_row=row, start_column=col_start, end_row=row, end_column=col_end)
    ws.row_dimensions[row].height = 26
    for c in range(col_start, col_end + 1):
        cell = ws.cell(row, c)
        cell.fill = fill
        cell.border = BORDER_CELL
    top = ws.cell(row, col_start, text)
    top.font = FONT_SEC
    top.alignment = ALIGN_RIGHT_WRAP


def _build_formula_agg_sheet(
    wb: xl.Workbook,
    title: str,
    keys: Sequence[Any],
    src_sheet: str,
    key_col: str,
    pnl_col: str,
    evt_col: str,
    last_src_row: int,
    include_total_top: bool = False,
    extra_note: str | None = None,
):
    """Build a formula-driven aggregation sheet (سال, ماه, بیشترین پله, نوع تارگت, خروج, تطابق, جهت, تعداد فن همسو)."""
    ws = _init_ws(wb, title)
    hdr = ["گروه", "ستاپ", "بسته", "سودده", "زیان‌ده", "STOP", "TP زیان‌ده", "سود مثبت", "زیان منفی", "خالص USD", "ضریب سود", "امید ریاضی"]
    ws.append(hdr)

    s_ref = f"'{src_sheet}'"
    k_rng = f"{s_ref}!${key_col}$2:${key_col}${last_src_row}"
    p_rng = f"{s_ref}!${pnl_col}$2:${pnl_col}${last_src_row}"
    e_rng = f"{s_ref}!${evt_col}$2:${evt_col}${last_src_row}"

    total_rows: set[int] = set()

    if include_total_top:
        # Row 2 is کل; data rows will be 3..(2+len(keys))
        r_first = 3
        r_last = 2 + len(keys)
        ws.append([
            "کل",
            f"=SUM(B{r_first}:B{r_last})",
            f"=SUM(C{r_first}:C{r_last})",
            f"=SUM(D{r_first}:D{r_last})",
            f"=SUM(E{r_first}:E{r_last})",
            f"=SUM(F{r_first}:F{r_last})",
            f"=SUM(G{r_first}:G{r_last})",
            f"=ROUND(SUM(H{r_first}:H{r_last}),2)",
            f"=ROUND(SUM(I{r_first}:I{r_last}),2)",
            f"=ROUND(H2+I2,2)",
            "=IF(I2<0,ROUND(-H2/I2,3),\"\")",
            "=IF(C2>0,ROUND(J2/C2,4),\"\")",
        ])
        total_rows.add(2)

    for k in keys:
        r = ws.max_row + 1
        ws.append([
            k,
            f"=COUNTIF({k_rng},A{r})",
            f"=COUNTIFS({k_rng},A{r},{e_rng},\"<>EOT_OPEN\")",
            f"=COUNTIFS({k_rng},A{r},{p_rng},\">0\")",
            f"=COUNTIFS({k_rng},A{r},{p_rng},\"<0\")",
            f"=COUNTIFS({k_rng},A{r},{e_rng},\"STOP\")",
            f"=COUNTIFS({k_rng},A{r},{e_rng},\"TP\",{p_rng},\"<0\")",
            f"=ROUND(SUMIFS({p_rng},{k_rng},A{r},{p_rng},\">0\"),2)",
            f"=ROUND(SUMIFS({p_rng},{k_rng},A{r},{p_rng},\"<0\"),2)",
            f"=ROUND(H{r}+I{r},2)",
            f"=IF(I{r}<0,ROUND(-H{r}/I{r},3),\"\")",
            f"=IF(C{r}>0,ROUND(J{r}/C{r},4),\"\")",
        ])

    if not include_total_top:
        r_first = 2
        r_last = ws.max_row
        rt = r_last + 1
        ws.append([
            "کل",
            f"=SUM(B{r_first}:B{r_last})",
            f"=SUM(C{r_first}:C{r_last})",
            f"=SUM(D{r_first}:D{r_last})",
            f"=SUM(E{r_first}:E{r_last})",
            f"=SUM(F{r_first}:F{r_last})",
            f"=SUM(G{r_first}:G{r_last})",
            f"=ROUND(SUM(H{r_first}:H{r_last}),2)",
            f"=ROUND(SUM(I{r_first}:I{r_last}),2)",
            f"=ROUND(H{rt}+I{rt},2)",
            f"=IF(I{rt}<0,ROUND(-H{rt}/I{rt},3),\"\")",
            f"=IF(C{rt}>0,ROUND(J{rt}/C{rt},4),\"\")",
        ])
        total_rows.add(rt)

    fmts = {
        2: FMT_INT, 3: FMT_INT, 4: FMT_INT, 5: FMT_INT, 6: FMT_INT, 7: FMT_INT,
        8: FMT_USD, 9: FMT_USD, 10: FMT_USD, 11: FMT_PF, 12: FMT_DEC4,
    }
    _style_table(ws, 1, ws.max_row, len(hdr), col_formats=fmts, total_rows=total_rows)
    _apply_col_widths(ws, {1: 30, 8: 15, 9: 15, 10: 15, 11: 13, 12: 14})
    return ws


def build_workbook_v2_1(
    out_xlsx: Path,
    root: Path,
    run_dir: Path,
    manifest: dict[str, Any],
    labels: list[dict[str, str]],
    signals_all: list[dict[str, str]],
    sigs_exec: dict[str, dict[str, str]],
    features_by_sid: dict[str, dict[str, str]],
    gann_by_sid: dict[str, dict[str, dict[str, str]]],
    journal: dict[str, Any],
    photos: list[dict[str, Any]],
    stream_data: dict[str, Any],
    costs_data: dict[str, Any],
    risk_data: dict[str, Any],
    ind_data: dict[str, Any],
) -> None:
    wb = xl.Workbook()
    wb.remove(wb.active)

    n_setups = len(labels)
    last_setup_row = 1 + n_setups  # 5743

    # Pre-create Dashboard first so it is Tab #1 (populated at end once all sheet refs exist)
    ws_dash = _init_ws(wb, "داشبورد", freeze=None, gridlines=False)

    # =========================================================================
    # SHEET 2: راهنما (V2.1 — 34 sheets, P0/P1/P2 fixes & explicit honesty notes)
    # =========================================================================
    ws_help = _init_ws(wb, "راهنما", freeze="A2")
    help_rows = [
        ["موضوع", "توضیح"],
        ["نسخه گزارش", "FAM Audit Workbook V2.1 — اصلاحات مستقل P0/P1/P2 پس از ممیزی V2 کامیت 3eaf041 (۳۴ شیت RTL؛ بدون تغییر در MQ5، منطق معاملاتی، آرشیو خام یا نسخه‌های قبلی V1 و V2)"],
        ["منبع داده", f"mohsenmehri/FAM • main @ 316d0ac06399011216a893c2e2973144bb134bc5 • File2 • XAUUSD M1 • {manifest['contract_phase']}"],
        ["RunID", manifest["run_id"]],
        ["بازه واقعی اجرا", "از ۲۰۱۴/۰۱/۰۳ تا توقف اجباری بروکر (Stop-Out در ۱۷٫۱۹٪ مارجین) در ۲۰۲۵/۱۰/۲۷ ساعت ۱۱:۳۶:۰۰. هیچ داده‌ای برای ادامه ۲۰۲۵ یا ۲۰۲۶ وجود ندارد."],
        ["اصلاح P0 — لات‌شب مستقل هر پله", "در V2.1 شیت جدید «جزئیات پله‌های ۱۰۱ هزینه» شامل هر ۳۸۱ پله معاملاتی ۱۰۱ ستاپ زیان‌ده غیرِاستاپ اضافه شده است. LotNights هر پله مستقلاً از OpenTime همان پله (DS-06/DS-07) تا CloseTime محاسبه می‌شود: جمع کل ۱۱٫۹۹ لات‌شب (در برابر ۱۶٫۸۱ در V2؛ ۴۴ مورد مغایرت). ستاپ #4153 (Regression Test): پله ۱ = ۰٫۰۴ و پله‌های ۲ تا ۵ = ۰٫۰۰ → کل ۰٫۰۴ لات‌شب (به‌جای ۰٫۶۰ در V2)."],
        ["اصلاح P0 — حذف گردکردن زودهنگام GrossPricePnL", "سود/زیان قیمتی ناخالص مستقیماً با جمع Decimal تک‌تک ۳۸۱ پله محاسبه می‌شود و گردکردن زودهنگام میانگین وزنی ورود حذف شده است: مقدار دقیق = ۱۵۵٫۱۹+ دلار (در برابر ۱۵۵٫۳۱ فرمول V2 ناشی از گردکردن ۳ رقمی K در ۱۲ ستاپ پنج‌پله‌ای و ۱۵۵٫۲۱ اسکریپت float پایتون با ROUND_HALF_EVEN). هزینه ضمنی غیرقیمتی دقیق = ۱٬۰۹۵٫۵۳− دلار (میانگین وزنی ۹۱٫۳۷− دلار به ازای هر لات‌شب واقعی). Swap، Commission و سایر هزینه‌های اثبات‌نشده صراحتاً UNKNOWN باقی می‌مانند."],
        ["اصلاح P1 — پیوند پویای فرمول‌ها و وضعیت موتور اکسل", "ارتباط «تمام ستاپ‌ها» → «منحنی موجودی و افت سرمایه» → «تحلیل ریسک حساب» → «داشبورد» و همچنین «جزئیات پله‌های ۱۰۱ هزینه» → «هزینه‌های واقعی» → «داشبورد» تماماً با فرمول زنده اکسل (INDEX/MATCH, SUMIF, SUMIFS, COUNTIFS, SUMPRODUCT, DATE, ROUND) برقرار شده است. وضعیت بازمحاسبه توسط موتور واقعی Microsoft Excel / LibreOffice در محیط ساخت: UNVERIFIED (نصب نبودن Excel/LibreOffice در Sandbox). ۱۰۰٪ فرمول‌ها مستقلاً توسط ارزیاب OOXML دقیق Decimal در پایتون (v2_1_formula_eval.py) با دقت سنتی کامل راستی‌آزمایی شده‌اند (PASS)."],
        ["اصلاح P2 — فرمت واقعی تصاویر و آزمون Sort/Filter", "آرشیو خام MT5 شامل ۱۷۸ تصویر PNG (۹۵ Stop + ۸۳ Win) است؛ اما تصاویر جاسازی‌شده درون فایل اکسل (xl/media/image1.jpeg تا image178.jpeg) ۱۷۸ تصویر JPEG فشرده‌شده با لنگر TwoCellAnchor (editAs='twoCell') درون تک‌سلول ستون A (ردیف‌های ۲ تا ۱۷۹) هستند. آزمون رابط کاربری Sort/Filter در Microsoft Excel دسکتاپ به‌دلیل نبود Excel در Sandbox در وضعیت UNVERIFIED اعلام می‌شود (تأیید ساختاری OOXML = PASS)."],
        ["تطبیق مانده حساب", "سپرده اولیه ۱۰٬۰۰۰٫۰۰ دلار؛ جمع سود/زیان ۵٬۷۴۱ ستاپ نهایی‌شده در RX برابر ۹٬۷۴۳٫۵۱− دلار (مانده قبل از Stop-Out برابر ۲۵۶٫۴۹ دلار). ستاپ ۵۷۴۲ به‌صورت EOT_OPEN/IsCensored=1 ثبت شده و تسویه اجباری ۴ پله آن دقیقاً ۲۴۲٫۵۷− دلار است → موجودی نهایی MT5 دقیقاً ۱۳٫۹۲ دلار."],
        ["تفکیک هزینه‌های واقعی (۴ خانه TP)", "بازتولید مستقل: BUY TP روزانه = ۲٬۵۲۳ (۰ زیان)، BUY TP شبانه = ۱۸۷ (۱۰۰ زیان)، SELL TP روزانه = ۲٬۶۲۷ (۰ زیان)، SELL TP شبانه = ۲۹۶ (۰ زیان). به‌علت inp_reference_be_use_real_costs=false، هدف NET_BE_DYNAMIC هزینه نگهداری شبانه خرید را لحاظ نمی‌کند."],
        ["تفکیک Balance DD و Equity DD", "منحنی موجودی و افت سرمایه محقق‌شده بر اساس ترتیب زمانی واقعی بسته‌شدن (CloseTime) محاسبه شده است. تاریخچه کامل تیک‌به‌تیک Equity در آرشیو وجود ندارد؛ بنابراین Equity Drawdown واقعی UNKNOWN اعلام شده و جعل نشده است (تنها اسنپ‌شات‌های جزئی زمان ورود و خطاهای مارجین جداگانه گزارش شده‌اند)."],
        ["پوشش ۱۸ دیتاست", "هر ۱۸ دیتاست قرارداد 2.3.3 (DS-02 تا DS-10) پوشش داده شده‌اند. دیتاست‌های بزرگ DS-02 (۱٬۰۹۱٬۱۹۶ ردیف) و DS-04 (۱٬۰۹۴٬۲۵۰ ردیف، ۴٫۲۷ گیگابایت) به‌صورت تک‌گذر Streaming تحلیل و تجمیع شده‌اند."],
        ["اندیکاتورهای ورود (بدون نشت آینده)", "تحلیل شیت‌های «اندیکاتور ورود» صرفاً از داده‌های لحظه ورود اولیه (DS-05a با shift=1، DS-03 و DS-10) و دقیقاً ۱ مشاهده به ازای هر ستاپ استفاده می‌کند. یافته‌ها توصیفی درون‌نمونه‌ای هستند و هیچ ادعای سودآوری بدون آزمون خارج از نمونه (OOS) مطرح نمی‌شود."],
        ["باگ نمایشی تصاویر WIN و توالی Journal ستاپ ۵۷۱۵", "در هر ۸۳ تصویر WIN برچسب قرمز محور قیمت به‌اشتباه SL <exit> چاپ شده (صرفاً نمایشی). در ستاپ ۵۷۱۵ (عکس ۴۴ در ۲۰۲۵/۱۰/۰۹ ۱۷:۱۶:۳۱): (۱) Deal پله ۴ (#23179 خرید ۰٫۰۴ در ۳۹۴۵٫۹۸۵) قبل از ACCOUNT_STOP و عکس اجرا شد؛ (۲) در لحظه STOP_SCREENSHOT_SAVED متغیر Step هنوز ۳ بود؛ (۳) ثبت داخلی DIVERGENCE_TXT_LEG_FILLED|Step=4 پس از عکس رخ داد و MaxStep=4 در RX ذخیره شد."],
        ["تطبیق اعتبارسنج مخزن", "validation.txt مستقیماً از اعتبارسنج رسمی مخزن scripts/verify_dataset_contract.py (PHASE_2_3_3_STRICT: PASS با ۰ خطا و ۰ هشدار) به‌همراه گزارش راستی‌آزمایی V2.1 تولید شده است."],
    ]
    for row in help_rows:
        ws_help.append(row)
    _style_table(ws_help, 1, ws_help.max_row, 2, wrap_cols={1, 2}, right_cols={2}, add_filter=True, row_height=46)
    for rr_tall in (6, 7, 8, 9, 15):
        ws_help.row_dimensions[rr_tall].height = 66
    _apply_col_widths(ws_help, {1: 34, 2: 124})

    # =========================================================================
    # SHEETS 3..9: V1 Core Aggregation Sheets (ALL LIVE EXCEL FORMULAS!)
    # =========================================================================
    years = sorted({int(r["Step1FillTime"][:4]) for r in labels})
    months = sorted({r["Step1FillTime"][:7] for r in labels})
    max_steps = sorted({int(r["MaxStep"]) for r in labels})
    target_types = sorted({r["BrokerTPExecutionTargetType"] for r in labels})
    final_events = sorted({r["FinalEvent"] for r in labels})
    match_types = sorted({r["MatchType"] for r in labels})
    sides = ["BUY", "SELL"]

    _build_formula_agg_sheet(wb, "سال", years, "تمام ستاپ‌ها", "O", "G", "F", last_setup_row, include_total_top=True)
    ws_month = _build_formula_agg_sheet(wb, "ماه", months, "تمام ستاپ‌ها", "P", "G", "F", last_setup_row, include_total_top=False)
    # Add cumulative realized balance helper column M on `ماه` for fast crisp Dashboard balance chart!
    ws_month.cell(1, 13, "موجودی پایان ماه").fill = FILL_HEAD
    ws_month.cell(1, 13).font = FONT_HEAD
    ws_month.cell(1, 13).alignment = ALIGN_CENTER_WRAP
    ws_month.cell(1, 13).border = BORDER_CELL
    for r_idx in range(2, 2 + len(months)):
        c = ws_month.cell(r_idx, 13, f"=ROUND(10000+J{r_idx},2)" if r_idx == 2 else f"=ROUND(M{r_idx-1}+J{r_idx},2)")
        c.fill = FILL_ZEBRA if r_idx % 2 == 0 else FILL_WHITE
        c.font = FONT_BODY
        c.alignment = ALIGN_CENTER
        c.border = BORDER_CELL
        c.number_format = FMT_USD
    tot_m_row = 2 + len(months)
    cm_tot = ws_month.cell(tot_m_row, 13, f"=M{tot_m_row-1}")
    cm_tot.fill = FILL_TOTAL
    cm_tot.font = FONT_TOTAL
    cm_tot.alignment = ALIGN_CENTER
    cm_tot.border = BORDER_TOTAL
    cm_tot.number_format = FMT_USD
    ws_month.auto_filter.ref = f"A1:M{tot_m_row}"
    ws_month.column_dimensions["M"].width = 17

    _build_formula_agg_sheet(wb, "بیشترین پله", max_steps, "تمام ستاپ‌ها", "E", "G", "F", last_setup_row, include_total_top=False)
    _build_formula_agg_sheet(wb, "نوع تارگت", target_types, "تمام ستاپ‌ها", "H", "G", "F", last_setup_row, include_total_top=False)
    _build_formula_agg_sheet(wb, "خروج", final_events, "تمام ستاپ‌ها", "F", "G", "F", last_setup_row, include_total_top=False)
    _build_formula_agg_sheet(wb, "تطابق", match_types, "تمام ستاپ‌ها", "I", "G", "F", last_setup_row, include_total_top=False)
    _build_formula_agg_sheet(wb, "جهت", sides, "تمام ستاپ‌ها", "D", "G", "F", last_setup_row, include_total_top=False)

    # =========================================================================
    # SHEETS 10 & 11: زیان‌ها و توقف  &  تمام ستاپ‌ها
    # =========================================================================
    setup_hdr = [
        "ستاپ", "ورود", "خروج", "جهت", "پله", "نتیجه", "خالص USD", "نوع تارگت",
        "تطابق", "مقیاس", "P1", "P2", "P3", "مسیر", "سال ورود", "ماه ورود", "نگهداری",
    ]

    def _setup_row(r: dict[str, str]) -> list[Any]:
        sid = r["SetupID"]
        sg = sigs_exec[sid]
        is_c = r["IsCensored"] == "1"
        pnl = None if is_c else cents_to_float(to_cents(r["FinalProfit"]))
        hold = "سانسور" if is_c else ("روزانه" if calendar_nights(r["Step1FillTime"], r["CloseTime"]) == 0 else "شبانه")
        return [
            int(sid),
            r["Step1FillTime"],
            r["CloseTime"],
            sg["Side"],
            int(r["MaxStep"]),
            r["FinalEvent"],
            pnl,
            r["BrokerTPExecutionTargetType"],
            r["MatchType"],
            sg["PivotScale"],
            sg["P1Time"],
            sg["P2Time"],
            sg["P3Time"],
            r["EventPath"],
            int(r["Step1FillTime"][:4]),
            r["Step1FillTime"][:7],
            hold,
        ]

    ws_loss = _init_ws(wb, "زیان‌ها و توقف")
    ws_loss.append(setup_hdr)
    for r in labels:
        if r["IsCensored"] == "1" or to_cents(r["FinalProfit"]) < 0:
            ws_loss.append(_setup_row(r))
    _style_table(ws_loss, 1, ws_loss.max_row, len(setup_hdr), col_formats={1: FMT_INT, 5: FMT_INT, 7: FMT_USD, 15: "0"})
    _apply_col_widths(ws_loss, {1: 10, 2: 20, 3: 20, 4: 9, 5: 8, 6: 12, 7: 14, 8: 20, 9: 31, 10: 14, 11: 20, 12: 20, 13: 20, 14: 75, 15: 11, 16: 11, 17: 11}, cap=80)

    ws_all = _init_ws(wb, "تمام ستاپ‌ها")
    ws_all.append(setup_hdr)
    for r in labels:
        ws_all.append(_setup_row(r))
    _style_table(ws_all, 1, ws_all.max_row, len(setup_hdr), col_formats={1: FMT_INT, 5: FMT_INT, 7: FMT_USD, 15: "0"})
    _apply_col_widths(ws_all, {1: 10, 2: 20, 3: 20, 4: 9, 5: 8, 6: 12, 7: 14, 8: 20, 9: 31, 10: 14, 11: 20, 12: 20, 13: 20, 14: 75, 15: 11, 16: 11, 17: 11}, cap=80)

    # =========================================================================
    # SHEET 12: بازبینی تصاویر (178 TwoCellAnchor images, Sort/Filter SAFE + DS-03/05a/05b/10!)
    # =========================================================================
    ws_pic = _init_ws(wb, "بازبینی تصاویر", freeze="C2")
    pic_hdr = [
        "تصویر JPEG (از PNG خام)", "ردیف", "ستاپ", "نوع", "جهت", "ورود", "خروج", "پله", "نتیجه", "تارگت", "خالص USD",
        "مقیاس (DS-10)", "الگو (DS-10)", "تطابق (DS-10)", "سشن (DS-05a)", "اسپرد", "M1 RSI", "M1 ADX", "H1 RSI",
        "فن گن همسو (DS-03)", "فاصله گن M1", "فاصله گن H1", "فاصله گن H4",
        "عرض", "ارتفاع", "پراکندگی رنگ", "تطابق جهت و خروج", "زمان نام فایل=تایید", "یادداشت ممیزی", "فایل", "SHA256",
    ]
    ws_pic.append(pic_hdr)
    for p in photos:
        r_idx = ws_pic.max_row + 1
        ws_pic.append([
            "",  # Dedicated empty cell for TwoCellAnchor thumbnail!
            p["photo_no"],
            p["setup_id"],
            p["kind"],
            p["side"],
            p["entry_time"],
            p["close_time"],
            p["max_step"],
            p["final_event"],
            p["target_type"],
            p["rx_pnl_usd"],
            p["pivot_scale"],
            p["pattern_type"],
            p["match_type"],
            p["session"],
            p["spread_pts"],
            p["m1_rsi"],
            p["m1_adx"],
            p["h1_rsi"],
            p["gann_aligned"],
            p["gann_m1_dist"],
            p["gann_h1_dist"],
            p["gann_h4_dist"],
            p["width"],
            p["height"],
            p["color_std"],
            p["side_event_ok"],
            p["fname_time_ok"],
            p["audit_note"],
            p["filename"],
            p["sha256"],
        ])
        ws_pic.row_dimensions[r_idx].height = 186
        im = XLImage(p["thumb_path"])
        # Anchor strictly inside cell (col=0, row=r_idx-1) with TwoCellAnchor editAs="twoCell"
        # Cell A width = 18 chars (~132px = 1,257,300 EMU), row height = 186pt (~248px = 2,362,200 EMU)
        # Image fits comfortably inside: width ~100px (952,500 EMU), height ~233px (2,219,325 EMU)
        row0 = r_idx - 1
        anchor = TwoCellAnchor(
            editAs="twoCell",
            _from=AnchorMarker(col=0, colOff=95250, row=row0, rowOff=47625),
            to=AnchorMarker(col=0, colOff=1047750, row=row0, rowOff=2266950),
        )
        im.anchor = anchor
        ws_pic.add_image(im)

    _style_table(
        ws_pic, 1, ws_pic.max_row, len(pic_hdr),
        col_formats={
            2: FMT_INT, 3: FMT_INT, 8: FMT_INT, 11: FMT_USD, 16: FMT_DEC2,
            17: FMT_DEC2, 18: FMT_DEC2, 19: FMT_DEC2, 20: FMT_INT,
            21: FMT_DEC4, 22: FMT_DEC4, 23: FMT_DEC4, 24: FMT_INT, 25: FMT_INT, 26: FMT_DEC2,
        },
        wrap_cols={29}, right_cols={29}, row_height=None,
    )
    _apply_col_widths(ws_pic, {
        1: 18, 2: 8, 3: 10, 4: 9, 5: 8, 6: 20, 7: 20, 8: 7, 9: 11, 10: 19, 11: 13,
        12: 14, 13: 12, 14: 30, 15: 12, 16: 10, 17: 10, 18: 10, 19: 10, 20: 12,
        21: 13, 22: 13, 23: 13, 24: 9, 25: 9, 26: 13, 27: 15, 28: 15, 29: 52, 30: 78, 31: 68,
    }, cap=80)

    # =========================================================================
    # SHEET 13: ورودی‌ها (219 inputs)
    # =========================================================================
    ws_inp = _init_ws(wb, "ورودی‌ها", freeze="A2")
    ws_inp.append(["پارامتر", "مقدار"])
    for k, v in manifest["inputs"].items():
        ws_inp.append([k, v])
    _style_table(ws_inp, 1, ws_inp.max_row, 2)
    _apply_col_widths(ws_inp, {1: 58, 2: 46})

    # =========================================================================
    # SHEET 14: فهرست فایل‌ها (201 files + formula check + SUM total)
    # =========================================================================
    ws_files = _init_ws(wb, "فهرست فایل‌ها", freeze="B2")
    ws_files.append(["نام فایل", "حجم واقعی (بایت)", "کد دیتاست", "تعداد رکورد", "حجم اعلامی مانیفست", "اختلاف حجم (فرمول)", "SHA256"])
    mf_by_name = {x["filename"]: x for x in manifest["files"]}
    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        r = ws_files.max_row + 1
        meta = mf_by_name.get(fpath.name, {})
        ws_files.append([
            fpath.name,
            fpath.stat().st_size,
            meta.get("dataset_id", ""),
            meta.get("data_rows") if "data_rows" in meta else None,
            meta.get("file_size_bytes") if "file_size_bytes" in meta else None,
            f'=IF(E{r}="","",B{r}-E{r})',
            sha256_file(fpath),
        ])
    rt_f = ws_files.max_row + 1
    ws_files.append([
        f"جمع کل ({rt_f - 2} فایل)",
        f"=SUM(B2:B{rt_f-1})",
        "18 دیتاست",
        f"=SUM(D2:D{rt_f-1})",
        f"=SUM(E2:E{rt_f-1})",
        f"=SUM(F2:F{rt_f-1})",
        "",
    ])
    _style_table(ws_files, 1, rt_f, 7, col_formats={2: FMT_INT, 4: FMT_INT, 5: FMT_INT, 6: FMT_INT}, total_rows={rt_f})
    _apply_col_widths(ws_files, {1: 126, 2: 18, 3: 14, 4: 15, 5: 19, 6: 17, 7: 68}, cap=128)

    # =========================================================================
    # SHEET 15: عملیات ناموفق (74 margin rejections + 4 stop-out triggers, parsed!)
    # =========================================================================
    ws_fail = _init_ws(wb, "عملیات ناموفق", freeze="B2")
    fail_hdr = ["تاریخ", "نوع رویداد", "جهت", "حجم (لات)", "قیمت", "Balance", "Equity", "Margin", "FreeMargin", "پیام متاتریدر"]
    ws_fail.append(fail_hdr)
    for rec in journal["margin_rejections"]:
        ws_fail.append([
            rec["time"], rec["event_type"], rec["side"], rec.get("lot"), rec.get("price"),
            rec.get("balance"), rec.get("equity"), rec.get("margin"), rec.get("free_margin"), rec["message"],
        ])
    for rec in journal["stop_out_events"]:
        ws_fail.append([rec["time"], rec["event_type"], "BUY", None, None, None, None, None, None, rec["message"]])
    _style_table(
        ws_fail, 1, ws_fail.max_row, len(fail_hdr),
        col_formats={4: FMT_DEC2, 5: FMT_PRICE, 6: FMT_USD, 7: FMT_USD, 8: FMT_USD, 9: FMT_USD},
        right_cols={10}, wrap_cols={10},
    )
    _apply_col_widths(ws_fail, {1: 21, 2: 20, 3: 8, 4: 11, 5: 12, 6: 12, 7: 12, 8: 12, 9: 12, 10: 88}, cap=92)

    # =========================================================================
    # SHEET 16: تطبیق لاگ عکس (ALL numeric PnL + live diff formula + explicit log time check!)
    # =========================================================================
    ws_plog = _init_ws(wb, "تطبیق لاگ عکس", freeze="C2")
    plog_hdr = [
        "ردیف", "ستاپ", "نام در لاگ", "تطابق شماره", "تطابق جهت", "پله لاگ", "پله RX", "تطابق پله",
        "سود لاگ USD", "سود RX USD", "اختلاف سود (فرمول)", "زمان نام فایل=تایید", "زمان لاگ=تایید", "یادداشت", "فایل",
    ]
    ws_plog.append(plog_hdr)
    for p in photos:
        r = ws_plog.max_row + 1
        ws_plog.append([
            p["photo_no"], p["setup_id"], p["in_log"], p["log_setup_ok"], p["log_side_ok"],
            p["log_step"], p["max_step"], p["log_step_ok"],
            p["log_pnl_usd"], p["rx_pnl_usd"], f"=ROUND(I{r}-J{r},2)",
            p["fname_time_ok"], p["log_time_ok"], p["audit_note"], p["filename"],
        ])
    _style_table(
        ws_plog, 1, ws_plog.max_row, len(plog_hdr),
        col_formats={1: FMT_INT, 2: FMT_INT, 6: FMT_INT, 7: FMT_INT, 9: FMT_USD, 10: FMT_USD, 11: FMT_USD},
        wrap_cols={14}, right_cols={14},
    )
    _apply_col_widths(ws_plog, {1: 8, 2: 9, 3: 11, 4: 12, 5: 11, 6: 9, 7: 9, 8: 10, 9: 13, 10: 13, 11: 16, 12: 16, 13: 14, 14: 48, 15: 78}, cap=80)

    # =========================================================================
    # SHEET 17: سیگنال‌ها (DS-10 all 7,053 rows, ALL numeric cols properly typed!)
    # =========================================================================
    ws_sig = _init_ws(wb, "سیگنال‌ها", freeze="B2")
    sig_hdr = [
        "ستاپ", "جهت", "مقیاس", "نوع الگو", "زمان تصمیم", "اجرا", "دلیل", "تطابق",
        "Gap12", "Gap23", "Span", "PriceSpreadATR14", "RSISpread", "پیوت اول", "پیوت دوم", "پیوت سوم", "شناسه پترن",
    ]
    ws_sig.append(sig_hdr)
    for x in signals_all:
        ws_sig.append([
            safe_int(x["SetupID"]), x["Side"], x["PivotScale"], x["PatternType"], x["SignalTimestamp"],
            safe_int(x["WasExecuted"]), x["RejectionReason"], x["MatchType"],
            safe_int(x["Gap12"]), safe_int(x["Gap23"]), safe_int(x["Span"]),
            safe_float(x["PriceSpreadATR14"]), safe_float(x["RSISpread"]),
            x["P1Time"], x["P2Time"], x["P3Time"], x["TradingPatternID"],
        ])
    _style_table(
        ws_sig, 1, ws_sig.max_row, len(sig_hdr),
        col_formats={1: FMT_INT, 6: FMT_INT, 9: FMT_INT, 10: FMT_INT, 11: FMT_INT, 12: FMT_DEC4, 13: FMT_DEC2},
    )
    _apply_col_widths(ws_sig, {1: 9, 2: 8, 3: 14, 4: 11, 5: 20, 6: 8, 7: 34, 8: 31, 9: 8, 10: 8, 11: 8, 12: 16, 13: 12, 14: 20, 15: 20, 16: 20, 17: 90}, cap=92)

    # =========================================================================
    # SHEETS 18, 19, 20, 21: گن در هر ورود, تعداد فن همسو (FORMULAS!), عملکرد گن (FORMULAS!), گن تصاویر
    # =========================================================================
    def _fan_lbl(sid: str, tf: str) -> str:
        row_t = gann_by_sid.get(sid, {}).get(tf)
        if not row_t or row_t["Valid"] != "1":
            return "نامعتبر"
        return "همسو" if (row_t["Side"] == "BUY") == (row_t["PrimaryFanBullish"] == "1") else "خلاف"

    ws_ge = _init_ws(wb, "گن در هر ورود", freeze="B2")
    ge_hdr = ["ستاپ", "جهت", "ورود", "پله", "خالص USD", "خروج", "همسو"] + list(GANN_TFS) + [f"فاصله ATR {t}" for t in GANN_TFS]
    ws_ge.append(ge_hdr)
    for r in labels:
        sid = r["SetupID"]
        fans = [_fan_lbl(sid, t) for t in GANN_TFS]
        sc = -1 if "نامعتبر" in fans else sum(1 for f in fans if f == "همسو")
        pnl = None if r["IsCensored"] == "1" else cents_to_float(to_cents(r["FinalProfit"]))
        dists = [safe_float(gann_by_sid.get(sid, {}).get(t, {}).get("SignedDistance1x1ATR")) for t in GANN_TFS]
        ws_ge.append([int(sid), sigs_exec[sid]["Side"], r["Step1FillTime"], int(r["MaxStep"]), pnl, r["FinalEvent"], sc] + fans + dists)
    _style_table(
        ws_ge, 1, ws_ge.max_row, len(ge_hdr),
        col_formats={1: FMT_INT, 4: FMT_INT, 5: FMT_USD, 7: FMT_INT, 14: FMT_DEC4, 15: FMT_DEC4, 16: FMT_DEC4, 17: FMT_DEC4, 18: FMT_DEC4, 19: FMT_DEC4},
    )
    _apply_col_widths(ws_ge, {1: 9, 2: 8, 3: 20, 4: 8, 5: 13, 6: 11, 7: 9})

    # تعداد فن همسو — LIVE EXCEL FORMULAS referencing `گن در هر ورود`!
    _build_formula_agg_sheet(wb, "تعداد فن همسو", [-1, 0, 1, 2, 3, 4, 5, 6], "گن در هر ورود", "G", "E", "F", last_setup_row, include_total_top=False)

    # عملکرد گن — LIVE EXCEL FORMULAS referencing `گن در هر ورود` columns H..M!
    ws_gp = _init_ws(wb, "عملکرد گن", freeze="B2")
    gp_hdr = ["تایم‌فریم", "وضعیت فن", "ستاپ", "بسته", "سودده", "زیان‌ده", "STOP", "TP زیان‌ده", "سود مثبت", "زیان منفی", "خالص USD", "ضریب سود", "امید ریاضی"]
    ws_gp.append(gp_hdr)
    ge_ref = "'گن در هر ورود'"
    p_rng = f"{ge_ref}!$E$2:$E${last_setup_row}"
    e_rng = f"{ge_ref}!$F$2:$F${last_setup_row}"
    for tf_i, tf in enumerate(GANN_TFS):
        col_ltr = get_column_letter(8 + tf_i)  # H..M
        k_rng = f"{ge_ref}!${col_ltr}$2:${col_ltr}${last_setup_row}"
        for st_lbl in ("همسو", "خلاف", "نامعتبر"):
            # Only include نامعتبر row when TF actually has invalid rows (or include all 3 for full symmetry — let's include only if >0 so no empty rows, matching V1 cleanly)
            has_any = any(_fan_lbl(x["SetupID"], tf) == st_lbl for x in labels)
            if not has_any:
                continue
            r = ws_gp.max_row + 1
            ws_gp.append([
                tf, st_lbl,
                f"=COUNTIF({k_rng},B{r})",
                f'=COUNTIFS({k_rng},B{r},{e_rng},"<>EOT_OPEN")',
                f'=COUNTIFS({k_rng},B{r},{p_rng},">0")',
                f'=COUNTIFS({k_rng},B{r},{p_rng},"<0")',
                f'=COUNTIFS({k_rng},B{r},{e_rng},"STOP")',
                f'=COUNTIFS({k_rng},B{r},{e_rng},"TP",{p_rng},"<0")',
                f'=ROUND(SUMIFS({p_rng},{k_rng},B{r},{p_rng},">0"),2)',
                f'=ROUND(SUMIFS({p_rng},{k_rng},B{r},{p_rng},"<0"),2)',
                f"=ROUND(I{r}+J{r},2)",
                f'=IF(J{r}<0,ROUND(-I{r}/J{r},3),"")',
                f'=IF(D{r}>0,ROUND(K{r}/D{r},4),"")',
            ])
    _style_table(
        ws_gp, 1, ws_gp.max_row, len(gp_hdr),
        col_formats={3: FMT_INT, 4: FMT_INT, 5: FMT_INT, 6: FMT_INT, 7: FMT_INT, 8: FMT_INT, 9: FMT_USD, 10: FMT_USD, 11: FMT_USD, 12: FMT_PF, 13: FMT_DEC4},
    )
    _apply_col_widths(ws_gp, {1: 12, 2: 12, 9: 15, 10: 15, 11: 15, 12: 13, 13: 14})

    # گن تصاویر (1,068 rows, ALL numeric columns stored as real numbers!)
    ws_gpic = _init_ws(wb, "گن تصاویر", freeze="C2")
    gpic_hdr = [
        "ردیف", "ستاپ", "جهت", "نوع", "تایم‌فریم", "اعتبار", "فن صعودی", "قیمت بالای ۱×۱",
        "فاصله ATR", "ناحیه", "قیمت سیگنال", "خط ۱×۱", "زمان لنگر اول", "زمان لنگر دوم",
    ]
    ws_gpic.append(gpic_hdr)
    for p in photos:
        sid_s = str(p["setup_id"])
        for t in GANN_TFS:
            g = gann_by_sid[sid_s][t]
            ws_gpic.append([
                p["photo_no"], p["setup_id"], p["side"], p["kind"], t,
                safe_int(g["Valid"]), safe_int(g["PrimaryFanBullish"]), safe_int(g["Above1x1"]),
                safe_float(g["SignedDistance1x1ATR"]), g["Zone"],
                safe_float(g["SignalClose"]), safe_float(g["Main1x1"]),
                g["Anchor1Time"], g["Anchor2Time"],
            ])
    _style_table(
        ws_gpic, 1, ws_gpic.max_row, len(gpic_hdr),
        col_formats={1: FMT_INT, 2: FMT_INT, 6: FMT_INT, 7: FMT_INT, 8: FMT_INT, 9: FMT_DEC4, 11: FMT_PRICE, 12: FMT_PRICE},
    )
    _apply_col_widths(ws_gpic, {13: 20, 14: 20})

    # =========================================================================
    # SHEET 22: پایان اضطراری (Setup #5742 Journal + 4-Leg Exact Formula Reconciliation + #5715 Journal!)
    # =========================================================================
    ws_emg = _init_ws(wb, "پایان اضطراری", freeze="A2")
    _write_section_banner(ws_emg, 1, 1, 8, "۱) تفکیک دقیق ۴ پله ستاپ #5742 و اثبات ریاضی اختلاف ۲۴۲٫۵۷− دلار و مانده نهایی ۱۳٫۹۲ دلار")
    leg_hdr = ["پله", "سفارش (Order)", "معامله بسته شدن (Deal)", "حجم (لات)", "قیمت ورود", "قیمت تسویه اجباری", "سود/زیان USD (فرمول)", "توضیح"]
    for c, h in enumerate(leg_hdr, 1):
        ws_emg.cell(2, c, h)
    for idx_l, lg in enumerate(risk_data["setup_5742_legs"], 3):
        ws_emg.cell(idx_l, 1, lg["step"])
        ws_emg.cell(idx_l, 2, lg["order"])
        ws_emg.cell(idx_l, 3, lg["deal_close"])
        ws_emg.cell(idx_l, 4, lg["lot"])
        ws_emg.cell(idx_l, 5, lg["entry"])
        ws_emg.cell(idx_l, 6, lg["exit"])
        ws_emg.cell(idx_l, 7, f"=ROUND(D{idx_l}*100*(F{idx_l}-E{idx_l}),2)")
        ws_emg.cell(idx_l, 8, "تسویه اجباری Stop-Out در ۱۷٫۱۹٪ مارجین (تایم ۲۰۲۵.۱۰.۲۷ ۱۱:۳۶:۰۰)")
    # Total row 7
    ws_emg.cell(7, 1, "جمع کل ۴ پله")
    ws_emg.cell(7, 4, "=SUM(D3:D6)")
    ws_emg.cell(7, 7, "=ROUND(SUM(G3:G6),2)")
    ws_emg.cell(7, 8, "دقیقاً برابر اختلاف ۲۴۲٫۵۷− دلار (بدون نگهداری شبانه، Swap=0، Commission=0)")
    # Reconciliation rows 8..10
    ws_emg.cell(8, 1, "سپرده اولیه")
    ws_emg.cell(8, 7, 10000.00)
    ws_emg.cell(8, 8, "موجودی ابتدای تست ۲۰۱۴/۰۱/۰۳")
    ws_emg.cell(9, 1, "مانده پیش از Stop-Out")
    ws_emg.cell(9, 7, "=ROUND(G8+'سال'!J2,2)")
    ws_emg.cell(9, 8, "۱۰٬۰۰۰ + سود/زیان ۵٬۷۴۱ ستاپ نهایی‌شده RX (۹٬۷۴۳٫۵۱−) = ۲۵۶٫۴۹ دلار")
    ws_emg.cell(10, 1, "موجودی نهایی MT5")
    ws_emg.cell(10, 7, "=ROUND(G9+G7,2)")
    ws_emg.cell(10, 8, "۲۵۶٫۴۹ − ۲۴۲٫۵۷ = ۱۳٫۹۲ دلار (تطابق ۱۰۰٪ با خط final balance در لاگ تستر)")
    _style_table(ws_emg, 2, 10, 8, col_formats={1: FMT_INT, 4: FMT_DEC2, 5: FMT_PRICE, 6: FMT_PRICE, 7: FMT_USD}, total_rows={7, 10}, right_cols={8}, wrap_cols={8}, add_filter=False)

    # Section 2: Raw MT5 emergency journal lines
    r_j = 12
    _write_section_banner(ws_emg, r_j, 1, 8, "۲) خطوط خام Journal متاتریدر در لحظه Stop-Out (۲۰۲۵.۱۰.۲۷ ۱۱:۳۶:۰۰)")
    ws_emg.cell(r_j + 1, 1, "زمان")
    ws_emg.cell(r_j + 1, 2, "رخداد تستر (20261221.log)")
    ws_emg.merge_cells(start_row=r_j + 1, start_column=2, end_row=r_j + 1, end_column=8)
    r_cur = r_j + 2
    for el in journal["emergency_lines"]:
        ws_emg.cell(r_cur, 1, el["time"])
        ws_emg.cell(r_cur, 2, el["message"])
        ws_emg.merge_cells(start_row=r_cur, start_column=2, end_row=r_cur, end_column=8)
        r_cur += 1
    _style_table(ws_emg, r_j + 1, r_cur - 1, 8, right_cols={2}, wrap_cols={2}, add_filter=False)

    # Section 3: Setup #5715 exact Journal timeline (Requirement #6)
    r_5715 = r_cur + 1
    _write_section_banner(ws_emg, r_5715, 1, 8, "۳) توالی دقیق Journal برای ستاپ #5715 (عکس شماره ۴۴ — ۲۰۲۵.۱۰.۰۹ ۱۷:۱۶:۳۱): اجرای Deal پله ۴ پیش از عکس و ثبت داخلی پس از عکس")
    ws_emg.cell(r_5715 + 1, 1, "زمان")
    ws_emg.cell(r_5715 + 1, 2, "رویداد ثبت‌شده در 20261221.log (به ترتیب دقیق سطر)")
    ws_emg.merge_cells(start_row=r_5715 + 1, start_column=2, end_row=r_5715 + 1, end_column=8)
    r_cur2 = r_5715 + 2
    for el in journal["setup_5715_timeline"]:
        ws_emg.cell(r_cur2, 1, el["time"])
        ws_emg.cell(r_cur2, 2, el["message"])
        ws_emg.merge_cells(start_row=r_cur2, start_column=2, end_row=r_cur2, end_column=8)
        r_cur2 += 1
    _style_table(ws_emg, r_5715 + 1, r_cur2 - 1, 8, right_cols={2}, wrap_cols={2}, add_filter=False, row_height=24)
    _apply_col_widths(ws_emg, {1: 22, 2: 18, 3: 20, 4: 12, 5: 13, 6: 16, 7: 18, 8: 55})

    # =========================================================================
    # SHEET 23: پوشش ۱۸ دیتاست (Master Coverage Index for ALL 18 datasets!)
    # =========================================================================
    ws_cov = _init_ws(wb, "پوشش ۱۸ دیتاست", freeze="B2")
    cov_hdr = ["کد", "نام فایل", "نوع", "تعداد رکورد", "حجم (بایت)", "حجم (MB)", "شیت(های) تحلیلی در V2", "خلاصه محتوا و وضعیت ممیزی"]
    ws_cov.append(cov_hdr)
    ds_target_map = {
        "DS-02": ("واگرایی پژوهشی DS-02", "۱٬۰۹۱٬۱۹۶ واگرایی پژوهشی؛ تفکیک ۴ PivotScale، Regular/Hidden، BUY/SELL، سال و سشن (Streaming)"),
        "DS-03": ("گن در هر ورود • تعداد فن همسو • عملکرد گن • گن تصاویر", "۴۲٬۳۱۸ ردیف (۷٬۰۵۳ سیگنال × ۶ تایم‌فریم)؛ تحلیل همسویی فن و فاصله ATR خط ۱×۱"),
        "DS-04": ("مارکت‌اج DS-04 افق‌ها • مارکت‌اج DS-04 سال و سشن", "۱٬۰۹۴٬۲۵۰ ردیف (۴٫۲۷ GB)؛ ۸ افق زمانی، MFE/MAE خام و ATR، TouchOrder، سانسور مستقل و ۳٬۰۵۴ الگوی مستقل (Streaming)"),
        "DS-05a": ("اندیکاتور ورود (گروه‌ها) • اندیکاتور ورود (کوانتایل) • بازبینی تصاویر", "۵٬۷۴۲ ستاپ × ۴۷۰ ستون؛ ویژگی‌های لحظه ورود با shift=1 بدون نشت آینده"),
        "DS-05b": ("تمام ستاپ‌ها • سال • ماه • بیشترین پله • نوع تارگت • خروج • هزینه‌های واقعی • منحنی موجودی و افت سرمایه", "۵٬۷۴۲ برچسب نهایی؛ ۵٬۷۴۱ بسته + ۱ سانسور (#5742)؛ جمع سود/زیان ۹٬۷۴۳٫۵۱− دلار"),
        "DS-05c": ("چرخه و پله‌ها DS-05c-07", "۲۷٬۱۹۶ رویداد چرخه عمر ستاپ‌ها به تفکیک EventName، Source و Step"),
        "DS-05d": ("پوشش ۱۸ دیتاست • چرخه و پله‌ها DS-05c-07", "مانیفست JSON لایه RX (نسخه RX_STEP1_DATASET_V1، سیاست shift=1 و کلید اتصال RunID+SetupID)"),
        "DS-05e": ("پوشش ۱۸ دیتاست • چرخه و پله‌ها DS-05c-07", "گزارش HTML کیفیت دیتاست RX (۵٬۷۴۲ ردیف، ۲۷٬۱۹۶ رویداد، ۶۶۴ پله۴+، ۲۶۱ پله۵، ۱ سانسور)"),
        "DS-06": ("چرخه و پله‌ها DS-05c-07", "۱۱٬۶۴۴ پوزیشن بازشده × ۴۸۸ ستون به تفکیک پله ۱ تا ۵، جهت و سشن"),
        "DS-06b": ("چرخه و پله‌ها DS-05c-07", "۳٬۰۲۹ مقایسه پله ۱: تک‌پله (۲٬۳۶۶) در برابر عمیق پله ۴ و ۵ (۶۶۳)"),
        "DS-06c": ("چرخه و پله‌ها DS-05c-07", "۴۲ ردیف خلاصه آماری تفاوت میانگین ویژگی‌ها بین تک‌پله و پله ۴–۵"),
        "DS-06d": ("چرخه و پله‌ها DS-05c-07", "۱٬۰۸۰ ردیف آماره توزیعی اندیکاتورها به تفکیک گروه، جهت و تایم‌فریم"),
        "DS-06e": ("چرخه و پله‌ها DS-05c-07", "خلاصه متنی PositionOpenSummary (۱۱٬۶۴۴ پوزیشن، ۴۶۲ ردیف STOP، ۱٬۳۰۵ ردیف STEP5)"),
        "DS-06f": ("چرخه و پله‌ها DS-05c-07", "۴ پروفایل ساختار/فیلتر (پروفایل فعال D_FULL با ۵٬۷۴۱ تکمیل، ۹۵ استاپ و ۹٬۷۴۳٫۵۱− دلار)"),
        "DS-07": ("چرخه و پله‌ها DS-05c-07 • هزینه‌های واقعی", "۱۱٬۶۴۴ ردیف پژوهش جایگذاری پله‌ها، قیمت پرشدن واقعی هر پله، فاصله تا BE و تاخیر بین پله‌ها"),
        "DS-08": ("رویداد و کارایی DS-08-09", "۵٬۷۴۲ ردیف CF_events_m0 به تفکیک سشن، ساعت ورود، اسپرد و اندیکاتورها"),
        "DS-09": ("رویداد و کارایی DS-08-09", "۷۶ رکورد پروفایلینگ زمان اجرا (OnTick با ۴۷۹٬۷۴۶٬۸۵۲ فراخوانی و میانگین ۳٫۸۰۵ میکروثانیه)"),
        "DS-10": ("سیگنال‌ها • تطابق • بازبینی تصاویر • اندیکاتور ورود (گروه‌ها)", "۷٬۰۵۳ سیگنال معاملاتی (۵٬۷۴۲ اجراشده + ۱٬۳۱۱ ردشده؛ ۳٬۹۹۹ EXACT، ۲٬۸۰۹ SAME_P3_SAME_SCALE_DIFF_P1P2، ۲۴۵ SAME_PIVOTS_DIFF_SCALE)"),
    }
    for entry in sorted(manifest["files"], key=lambda x: x["dataset_id"]):
        did = entry["dataset_id"]
        r = ws_cov.max_row + 1
        target_sh, desc = ds_target_map.get(did, ("فهرست فایل‌ها", ""))
        ext = Path(entry["filename"]).suffix.lstrip(".").upper()
        ws_cov.append([
            did, entry["filename"], ext, entry["data_rows"], entry["file_size_bytes"],
            f"=ROUND(E{r}/1048576,3)", target_sh, desc,
        ])
    rt_c = ws_cov.max_row + 1
    ws_cov.append(["جمع ۱۸ دیتاست", "", "ALL", f"=SUM(D2:D{rt_c-1})", f"=SUM(E2:E{rt_c-1})", f"=ROUND(E{rt_c}/1048576,2)", "پوشش کامل ۱۸/۱۸", "صفر خطای نوشتن، صفر ردیف ناموفق، ۱۰۰٪ تطابق حجم با مانیفست"])
    _style_table(ws_cov, 1, rt_c, len(cov_hdr), col_formats={4: FMT_INT, 5: FMT_INT, 6: FMT_DEC2}, total_rows={rt_c}, wrap_cols={7, 8}, right_cols={7, 8}, row_height=34)
    _apply_col_widths(ws_cov, {1: 12, 2: 52, 3: 8, 4: 15, 5: 18, 6: 12, 7: 34, 8: 68})

    # =========================================================================
    # SHEET 24: واگرایی پژوهشی DS-02 (1,091,196 rows — Streaming!)
    # =========================================================================
    ds02 = stream_data["ds02"]
    ws_d2 = _init_ws(wb, "واگرایی پژوهشی DS-02", freeze="B2")
    _write_section_banner(ws_d2, 1, 1, 12, f"۱) تحلیل استریمینگ تمام {ds02['total_rows']:,} واگرایی پژوهشی (DS-02) — تفکیک ۴ PivotScale × Regular/Hidden × BUY/SELL")
    d2_hdr = ["مقیاس", "نوع الگو", "جهت", "تعداد", "سهم از کل", "نرخ LineClear", "نرخ LegacyPass", "نرخ ZonePass", "میانگین Quality", "میانگین PriceSpreadATR14", "میانگین RSISpread", "میانگین Span"]
    for c, h in enumerate(d2_hdr, 1):
        ws_d2.cell(2, c, h)
    r_d2 = 3
    for row in ds02["by_combo"]:
        ws_d2.append([
            row["scale"], row["pattern"], row["side"], row["n"], f"=D{r_d2}/$D$19",
            row["line_clear_rate"], row["legacy_pass_rate"], row["zone_pass_rate"],
            row["quality_mean"], row["price_spread_atr14_mean"], row["rsi_spread_mean"], row["span_mean"],
        ])
        r_d2 += 1
    ws_d2.append(["جمع کل ۱۶ ترکیب", "", "", f"=SUM(D3:D{r_d2-1})", "=SUM(E3:E18)", None, None, None, None, None, None, None])
    _style_table(
        ws_d2, 2, r_d2, len(d2_hdr),
        col_formats={4: FMT_INT, 5: FMT_PCT, 6: FMT_PCT, 7: FMT_PCT, 8: FMT_PCT, 9: FMT_DEC4, 10: FMT_DEC4, 11: FMT_DEC2, 12: FMT_DEC2},
        total_rows={r_d2}, add_filter=False,
    )

    # Section 2: Marginal tables (Scale, Pattern, Side)
    r_s2 = r_d2 + 2
    _write_section_banner(ws_d2, r_s2, 1, 12, "۲) خلاصه حاشیه‌ای به تفکیک PivotScale، نوع الگو (Regular/Hidden) و جهت (BUY/SELL)")
    m_hdr = ["بعد", "گروه", "تعداد", "سهم از کل", "LineClear%", "LegacyPass%", "ZonePass%", "Quality", "PriceSpreadATR14", "RSISpread", "MinPromATR14", "GapSymmetry"]
    for c, h in enumerate(m_hdr, 1):
        ws_d2.cell(r_s2 + 1, c, h)
    cur = r_s2 + 2
    for dim_lbl, dct in (("PivotScale", ds02["by_scale"]), ("PatternType", ds02["by_pattern"]), ("Side", ds02["by_side"])):
        for k, v in dct.items():
            ws_d2.cell(cur, 1, dim_lbl); ws_d2.cell(cur, 2, k); ws_d2.cell(cur, 3, v["n"])
            ws_d2.cell(cur, 4, v["share"]); ws_d2.cell(cur, 5, v["line_clear_rate"]); ws_d2.cell(cur, 6, v["legacy_pass_rate"])
            ws_d2.cell(cur, 7, v["zone_pass_rate"]); ws_d2.cell(cur, 8, v["quality_mean"]); ws_d2.cell(cur, 9, v["price_spread_atr14_mean"])
            ws_d2.cell(cur, 10, v["rsi_spread_mean"]); ws_d2.cell(cur, 11, v["min_prom_atr14_mean"]); ws_d2.cell(cur, 12, v["gap_symmetry_mean"])
            cur += 1
    _style_table(
        ws_d2, r_s2 + 1, cur - 1, len(m_hdr),
        col_formats={3: FMT_INT, 4: FMT_PCT, 5: FMT_PCT, 6: FMT_PCT, 7: FMT_PCT, 8: FMT_DEC4, 9: FMT_DEC4, 10: FMT_DEC2, 11: FMT_DEC4, 12: FMT_DEC4},
        add_filter=False,
    )

    # Section 3: Yearly & Session breakdown of DS-02 + Global Quantiles
    r_s3 = cur + 1
    _write_section_banner(ws_d2, r_s3, 1, 12, "۳) تفکیک سالانه و سشنی واگرایی‌های پژوهشی (DS-02) و توزیع صدکی ویژگی‌های هندسی")
    ys_hdr = ["بعد", "گروه", "تعداد", "سهم از کل", "LineClear%", "LegacyPass%", "ZonePass%", "Quality", "PriceSpreadATR14", "RSISpread", "MinPromATR14", "Span"]
    for c, h in enumerate(ys_hdr, 1):
        ws_d2.cell(r_s3 + 1, c, h)
    cur = r_s3 + 2
    for dim_lbl, dct in (("سال", ds02["by_year"]), ("سشن (UTC)", ds02["by_session"])):
        for k, v in dct.items():
            ws_d2.cell(cur, 1, dim_lbl); ws_d2.cell(cur, 2, int(k) if k.isdigit() else k); ws_d2.cell(cur, 3, v["n"])
            ws_d2.cell(cur, 4, v["share"]); ws_d2.cell(cur, 5, v["line_clear_rate"]); ws_d2.cell(cur, 6, v["legacy_pass_rate"])
            ws_d2.cell(cur, 7, v["zone_pass_rate"]); ws_d2.cell(cur, 8, v["quality_mean"]); ws_d2.cell(cur, 9, v["price_spread_atr14_mean"])
            ws_d2.cell(cur, 10, v["rsi_spread_mean"]); ws_d2.cell(cur, 11, v["min_prom_atr14_mean"]); ws_d2.cell(cur, 12, v["span_mean"])
            cur += 1
    _style_table(
        ws_d2, r_s3 + 1, cur - 1, len(ys_hdr),
        col_formats={3: FMT_INT, 4: FMT_PCT, 5: FMT_PCT, 6: FMT_PCT, 7: FMT_PCT, 8: FMT_DEC4, 9: FMT_DEC4, 10: FMT_DEC2, 11: FMT_DEC4, 12: FMT_DEC2},
        add_filter=False,
    )

    r_s4 = cur + 1
    _write_section_banner(ws_d2, r_s4, 1, 7, "۴) توزیع دقیق کل ۱٬۰۹۱٬۱۹۶ ردیف DS-02 (میانگین و صدک‌ها)")
    for c, h in enumerate(["شاخص", "تعداد", "میانگین", "Q25", "میانه (P50)", "Q75", "P90"], 1):
        ws_d2.cell(r_s4 + 1, c, h)
    cur = r_s4 + 2
    for feat_name, qd in ds02["global_distributions"].items():
        ws_d2.cell(cur, 1, feat_name); ws_d2.cell(cur, 2, qd["n"]); ws_d2.cell(cur, 3, qd["mean"])
        ws_d2.cell(cur, 4, qd["q25"]); ws_d2.cell(cur, 5, qd["median"]); ws_d2.cell(cur, 6, qd["q75"]); ws_d2.cell(cur, 7, qd["p90"])
        cur += 1
    _style_table(ws_d2, r_s4 + 1, cur - 1, 7, col_formats={2: FMT_INT, 3: FMT_DEC4, 4: FMT_DEC4, 5: FMT_DEC4, 6: FMT_DEC4, 7: FMT_DEC4}, add_filter=False)
    _apply_col_widths(ws_d2, {1: 18, 2: 14, 3: 13, 4: 13, 5: 13, 6: 13, 7: 13, 8: 13, 9: 18, 10: 16, 11: 14, 12: 13})

    # =========================================================================
    # SHEET 25: مارکت‌اج DS-04 افق‌ها (ALL 8 HORIZONS + TouchOrder + Censoring + Time-to-Target!)
    # =========================================================================
    ds04 = stream_data["ds04"]
    ws_m1 = _init_ws(wb, "مارکت‌اج DS-04 افق‌ها", freeze="B3")
    _write_section_banner(ws_m1, 1, 1, 22, f"۱) تحلیل هر ۸ افق زمانی MarketEdge (DS-04، کل {ds04['total_rows']:,} ردیف) — پوشش، سانسور مستقل، MFE/MAE خام و ATR، ترتیب برخورد (Target/Adverse/مبهم) و زمان رسیدن")
    h_hdr = [
        "افق", "کامل (Complete)", "پوشش (%)", "سانسور/ناقص", "نرخ سانسور (%)", "گپ بازار (Gap)",
        "MFE خام (میانگین)", "MFE خام (میانه)", "MAE خام (میانگین)", "MAE خام (میانه)",
        "MFE_ATR میانگین", "MFE_ATR میانه", "MFE_ATR P90", "MAE_ATR میانگین", "MAE_ATR میانه", "MAE_ATR P90",
        "Target First (FAV%)", "Adverse First (ADV%)", "مبهم (SAME_BAR%)", "بدون برخورد (NONE%)",
        "میانه زمان MFE (دقیقه)", "میانه زمان MAE (دقیقه)",
    ]
    for c, h in enumerate(h_hdr, 1):
        ws_m1.cell(2, c, h)
    r_m = 3
    for h in ds04["horizons"]:
        ws_m1.append([
            h["horizon"], h["complete"], h["coverage_rate"], h["incomplete"], h["censor_rate"], h["gap_contam"],
            h["mfe_mean"], h["mfe_median"], h["mae_mean"], h["mae_median"],
            h["mfe_atr_mean"], h["mfe_atr_median"], h["mfe_atr_p90"],
            h["mae_atr_mean"], h["mae_atr_median"], h["mae_atr_p90"],
            h["fav_first_rate"], h["adv_first_rate"], h["same_bar_both_rate"], h["none_rate"],
            h["tt_mfe_median"], h["tt_mae_median"],
        ])
        r_m += 1
    _style_table(
        ws_m1, 2, r_m - 1, len(h_hdr),
        col_formats={
            2: FMT_INT, 3: FMT_PCT, 4: FMT_INT, 5: FMT_PCT, 6: FMT_INT,
            7: FMT_DEC4, 8: FMT_DEC4, 9: FMT_DEC4, 10: FMT_DEC4,
            11: FMT_DEC4, 12: FMT_DEC4, 13: FMT_DEC4, 14: FMT_DEC4, 15: FMT_DEC4, 16: FMT_DEC4,
            17: FMT_PCT, 18: FMT_PCT, 19: FMT_PCT, 20: FMT_PCT, 21: FMT_DEC2, 22: FMT_DEC2,
        },
        add_filter=False,
    )

    # Section 2: Raw TouchOrder Counts per Horizon
    r_to = r_m + 1
    _write_section_banner(ws_m1, r_to, 1, 10, "۲) شمارش مطلق وضعیت برخورد ۱×ATR در هر افق + میانگین بازده و زمان رسیدن به MFE/MAE")
    to_hdr = ["افق", "FAV_FIRST (Target First)", "ADV_FIRST (Adverse First)", "SAME_BAR_BOTH (مبهم)", "NONE", "ناقص/سانسور", "بازده میانگین", "نرخ بازده مثبت", "میانگین زمان MFE", "میانگین زمان MAE"]
    for c, h in enumerate(to_hdr, 1):
        ws_m1.cell(r_to + 1, c, h)
    cur = r_to + 2
    for h in ds04["horizons"]:
        ws_m1.cell(cur, 1, h["horizon"]); ws_m1.cell(cur, 2, h["fav_first"]); ws_m1.cell(cur, 3, h["adv_first"])
        ws_m1.cell(cur, 4, h["same_bar_both"]); ws_m1.cell(cur, 5, h["none_touch"]); ws_m1.cell(cur, 6, h["incomplete"])
        ws_m1.cell(cur, 7, h["ret_mean"]); ws_m1.cell(cur, 8, h["ret_pos_rate"])
        ws_m1.cell(cur, 9, h["tt_mfe_mean"]); ws_m1.cell(cur, 10, h["tt_mae_mean"])
        cur += 1
    _style_table(
        ws_m1, r_to + 1, cur - 1, len(to_hdr),
        col_formats={2: FMT_INT, 3: FMT_INT, 4: FMT_INT, 5: FMT_INT, 6: FMT_INT, 7: FMT_DEC4, 8: FMT_PCT, 9: FMT_DEC2, 10: FMT_DEC2},
        add_filter=False,
    )

    # Section 3: BarsToTarget distribution (12-bar core target) & CensorReason breakdown
    r_btt = cur + 1
    _write_section_banner(ws_m1, r_btt, 1, 10, f"۳) توزیع زمان رسیدن به هدف (BarsToTarget در افق ۱۲ کندلی؛ TargetHit={ds04['target_hit_12bar']:,} از {ds04['horizon_complete_12bar']:,} معادل {ds04['target_hit_12bar_rate']*100:.2f}٪) و علل سانسور")
    for c, h in enumerate(["کندل رسیدن به هدف (BarsToTarget)", "تعداد", "سهم از TargetHit", "تجمعی (%)", "", "علت سانسور (CensorReason)", "تعداد ردیف", "سهم از کل DS-04", "", ""], 1):
        ws_m1.cell(r_btt + 1, c, h)
    btt_items = [(int(k), v) for k, v in sorted(ds04["bars_to_target_hist"].items(), key=lambda kv: int(kv[0]))]
    cens_items = sorted(ds04["censor_reasons"].items(), key=lambda kv: -kv[1])
    tot_th = ds04["target_hit_12bar"]
    max_len_s3 = max(len(btt_items), len(cens_items))
    cum_th = 0
    for i in range(max_len_s3):
        rr = r_btt + 2 + i
        if i < len(btt_items):
            bar_k, cnt_k = btt_items[i]
            cum_th += cnt_k
            ws_m1.cell(rr, 1, bar_k); ws_m1.cell(rr, 2, cnt_k)
            ws_m1.cell(rr, 3, round(cnt_k / tot_th, 6) if tot_th else 0)
            ws_m1.cell(rr, 4, round(cum_th / tot_th, 6) if tot_th else 0)
        if i < len(cens_items):
            ck, cv = cens_items[i]
            ws_m1.cell(rr, 6, ck); ws_m1.cell(rr, 7, cv); ws_m1.cell(rr, 8, round(cv / ds04["total_rows"], 6))
    _style_table(ws_m1, r_btt + 1, r_btt + 1 + max_len_s3, 8, col_formats={1: FMT_INT, 2: FMT_INT, 3: FMT_PCT, 4: FMT_PCT, 7: FMT_INT, 8: FMT_PCT}, add_filter=False)
    _apply_col_widths(ws_m1, {1: 16, 2: 18, 3: 18, 4: 18, 5: 14, 6: 26, 7: 16, 8: 16})

    # =========================================================================
    # SHEET 26: مارکت‌اج DS-04 سال و سشن (+ 3,054 Independent Trading Patterns!)
    # =========================================================================
    ws_m2 = _init_ws(wb, "مارکت‌اج DS-04 سال و سشن", freeze="C3")
    g_hdr = [
        "بعد", "گروه", "تعداد کل", "اجراشده", "نرخ اجرا", "سانسور", "نرخ سانسور", "TargetHit 12-bar%",
        "MFE_ATR 15m", "MAE_ATR 15m", "FAV 15m%", "MFE_ATR 60m", "MAE_ATR 60m", "FAV 60m%", "ADV 60m%", "مبهم 60m%",
        "MFE_ATR 240m", "MAE_ATR 240m", "FAV 240m%", "سود استراتژی USD",
    ]

    def _append_me_grp(ws, dim: str, grp: Any, d: dict[str, Any]):
        ws.append([
            dim, grp, d["n"], d["exec"], d["exec_rate"], d["censored"], d["censor_rate"], d["target_hit_rate"],
            d["mfe15_mean"], d["mae15_mean"], d["fav15_rate"],
            d["mfe60_mean"], d["mae60_mean"], d["fav60_rate"], d["adv60_rate"], d["amb60_rate"],
            d["mfe240_mean"], d["mae240_mean"], d["fav240_rate"], d["strat_pnl_usd"],
        ])

    _write_section_banner(ws_m2, 1, 1, len(g_hdr), "۱) تفکیک منبع رکورد (شامل ۳٬۰۵۴ الگوی معاملاتی مستقل TRADING_PATTERN_INDEPENDENT) + تفکیک سالانه + تفکیک سشن + مقیاس × جهت")
    for c, h in enumerate(g_hdr, 1):
        ws_m2.cell(2, c, h)
    for k, d in ds04["by_record_source"].items():
        _append_me_grp(ws_m2, "RecordSource", k, d)
    for row in ds04["independent_trading_by_scale_dir"]:
        _append_me_grp(ws_m2, "مستقل (3,054) × مقیاس/جهت", f"{row['scale']} | {row['direction']}", row)
    for yr, d in ds04["by_year"].items():
        _append_me_grp(ws_m2, "سال", int(yr), d)
    for sess, d in ds04["by_session"].items():
        _append_me_grp(ws_m2, "سشن", sess, d)
    for row in ds04["by_scale_dir"]:
        _append_me_grp(ws_m2, "کل × مقیاس/جهت", f"{row['scale']} | {row['direction']}", row)

    _style_table(
        ws_m2, 2, ws_m2.max_row, len(g_hdr),
        col_formats={
            3: FMT_INT, 4: FMT_INT, 5: FMT_PCT, 6: FMT_INT, 7: FMT_PCT, 8: FMT_PCT,
            9: FMT_DEC4, 10: FMT_DEC4, 11: FMT_PCT, 12: FMT_DEC4, 13: FMT_DEC4, 14: FMT_PCT, 15: FMT_PCT, 16: FMT_PCT,
            17: FMT_DEC4, 18: FMT_DEC4, 19: FMT_PCT, 20: FMT_USD,
        },
        add_filter=True,
    )
    _apply_col_widths(ws_m2, {1: 24, 2: 30, 3: 13, 4: 11, 20: 16})

    # =========================================================================
    # SHEET 27: چرخه و پله‌ها DS-05c-07 (DS-05c, DS-05d/e, DS-06, DS-06b/c/d/e/f, DS-07)
    # =========================================================================
    oth = stream_data["other"]
    ws_lp = _init_ws(wb, "چرخه و پله‌ها DS-05c-07", freeze="B2")
    _write_section_banner(ws_lp, 1, 1, 12, "۱) جایگذاری پله‌ها (DS-07: ۱۱٬۶۴۴ ردیف) و پوزیشن‌های بازشده (DS-06: ۱۱٬۶۴۴ ردیف)")
    lp_hdr = ["پله", "تعداد (DS-06/07)", "خرید", "فروش", "ردیف‌های STOP", "نرخ STOP", "سود پوزیشن‌ها USD", "میانگین لغزش ورود (ATR)", "میانه فاصله از پله قبل (ATR)", "میانه فاصله تا BE (ATR)", "میانه فاصله زمانی (دقیقه)", "RSI Gate Pass"]
    for c, h in enumerate(lp_hdr, 1):
        ws_lp.cell(2, c, h)
    d6_map = {x["step"]: x for x in oth["ds06"]["by_step"]}
    for d7 in oth["ds07"]:
        d6 = d6_map[d7["step"]]
        ws_lp.append([
            d7["step"], d7["n"], d6["buy"], d6["sell"], d6["stop_rows"], d6["stop_rate"], d6["pos_pnl_usd"],
            d7["adv_fill_atr_mean"], d7["gap_prev_atr_median"], d7["rec_be_atr_median"], d7["mins_prev_median"], d7["rsi_gate_pass"],
        ])
    rt_lp = ws_lp.max_row + 1
    ws_lp.append(["جمع کل", f"=SUM(B3:B{rt_lp-1})", f"=SUM(C3:C{rt_lp-1})", f"=SUM(D3:D{rt_lp-1})", f"=SUM(E3:E{rt_lp-1})", None, f"=ROUND(SUM(G3:G{rt_lp-1}),2)", None, None, None, None, f"=SUM(L3:L{rt_lp-1})"])
    _style_table(
        ws_lp, 2, rt_lp, len(lp_hdr),
        col_formats={1: FMT_INT, 2: FMT_INT, 3: FMT_INT, 4: FMT_INT, 5: FMT_INT, 6: FMT_PCT, 7: FMT_USD, 8: FMT_DEC4, 9: FMT_DEC4, 10: FMT_DEC4, 11: FMT_DEC2, 12: FMT_INT},
        total_rows={rt_lp}, add_filter=False,
    )

    # Section 2: DS-05c Lifecycle Events (27,196) + DS-06f ProfileStats (4 rows)
    r2 = rt_lp + 2
    _write_section_banner(ws_lp, r2, 1, 12, f"۲) رویدادهای چرخه عمر ستاپ‌ها (DS-05c: {oth['ds05c']['total_rows']:,} ردیف) و پروفایل‌های آزمایشی (DS-06f)")
    for c, h in enumerate(["رویداد (DS-05c)", "منبع (Source)", "تعداد", "", "پروفایل (DS-06f)", "انتخاب‌شده", "Step1", "Step4", "Step5", "تکمیل‌شده", "استاپ", "سود کل USD"], 1):
        ws_lp.cell(r2 + 1, c, h)
    ev_list = oth["ds05c"]["by_event_source"]
    pf_list = oth["ds06f"]
    n_rows2 = max(len(ev_list), len(pf_list))
    for i in range(n_rows2):
        rr = r2 + 2 + i
        if i < len(ev_list):
            ws_lp.cell(rr, 1, ev_list[i]["event"]); ws_lp.cell(rr, 2, ev_list[i]["source"]); ws_lp.cell(rr, 3, ev_list[i]["count"])
        if i < len(pf_list):
            p = pf_list[i]
            ws_lp.cell(rr, 5, p["Profile"]); ws_lp.cell(rr, 6, safe_int(p["Selected"]))
            ws_lp.cell(rr, 7, safe_int(p["Step1"])); ws_lp.cell(rr, 8, safe_int(p["Step4"]))
            ws_lp.cell(rr, 9, safe_int(p["Step5"])); ws_lp.cell(rr, 10, safe_int(p["Completed"]))
            ws_lp.cell(rr, 11, safe_int(p["Stops"])); ws_lp.cell(rr, 12, safe_float(p["TotalPnL"]))
    _style_table(ws_lp, r2 + 1, r2 + 1 + n_rows2, 12, col_formats={3: FMT_INT, 6: FMT_INT, 7: FMT_INT, 8: FMT_INT, 9: FMT_INT, 10: FMT_INT, 11: FMT_INT, 12: FMT_USD}, add_filter=False)

    # Section 3: DS-06b & DS-06c (All 42 Step1 Outcome Comparison Summary rows!) + DS-06d/06e summary
    r3 = r2 + 3 + n_rows2
    _write_section_banner(ws_lp, r3, 1, 12, f"۳) مقایسه تک‌پله در برابر عمیق پله ۴–۵ (DS-06b: ۳٬۰۲۹ ردیف و تمام ۴۲ ردیف DS-06c) + خلاصه DS-06d ({oth['ds06d']['total_rows']:,} ردیف) و DS-06e")
    for c, h in enumerate(["تایم‌فریم (DS-06c)", "ویژگی", "تعداد تک‌پله", "تعداد پله۴–۵", "میانگین تک‌پله", "میانگین پله۴–۵", "اختلاف (عمیق−تک‌پله)", "", "گروه (DS-06b/d/e)", "جهت/جزئیات", "تعداد/مقدار", "سود/توضیح"], 1):
        ws_lp.cell(r3 + 1, c, h)
    side_info: list[tuple[str, str, Any, Any]] = []
    for b in oth["ds06b"]:
        side_info.append((f"DS-06b: {b['group']}", b["side"], b["n"], b["pnl_usd"]))
    for d in oth["ds06d"]["by_group_side"]:
        side_info.append((f"DS-06d: {d['group']}", d["side"], d["rows"], "تعداد ردیف آمار اندیکاتور"))
    for k, v in oth["ds06e_kv"][:14]:
        side_info.append(("DS-06e Summary", k, v, ""))
    n_rows3 = max(len(oth["ds06c"]), len(side_info))
    for i in range(n_rows3):
        rr = r3 + 2 + i
        if i < len(oth["ds06c"]):
            c_row = oth["ds06c"][i]
            ws_lp.cell(rr, 1, c_row["TF"]); ws_lp.cell(rr, 2, c_row["Feature"])
            ws_lp.cell(rr, 3, safe_int(c_row["SingleStepN"])); ws_lp.cell(rr, 4, safe_int(c_row["Deep45N"]))
            ws_lp.cell(rr, 5, safe_float(c_row["SingleStepMean"])); ws_lp.cell(rr, 6, safe_float(c_row["Deep45Mean"]))
            ws_lp.cell(rr, 7, safe_float(c_row["DeepMinusSingle"]))
        if i < len(side_info):
            s0, s1, s2, s3 = side_info[i]
            ws_lp.cell(rr, 9, s0); ws_lp.cell(rr, 10, s1); ws_lp.cell(rr, 11, s2); ws_lp.cell(rr, 12, s3)
    _style_table(ws_lp, r3 + 1, r3 + 1 + n_rows3, 12, col_formats={3: FMT_INT, 4: FMT_INT, 5: FMT_DEC4, 6: FMT_DEC4, 7: FMT_DEC4}, add_filter=False)
    _apply_col_widths(ws_lp, {1: 22, 2: 24, 3: 13, 4: 13, 5: 20, 6: 14, 7: 16, 8: 14, 9: 24, 10: 24, 11: 18, 12: 20})

    # =========================================================================
    # SHEET 28: رویداد و کارایی DS-08-09 (DS-08 CF_events + ALL 76 DS-09 PERF_AUDIT rows!)
    # =========================================================================
    ws_p9 = _init_ws(wb, "رویداد و کارایی DS-08-09", freeze="B2")
    _write_section_banner(ws_p9, 1, 1, 9, "۱) خلاصه رویدادهای تصمیم ورود (DS-08: CF_events_m0.csv — ۵٬۷۴۲ ردیف) به تفکیک سشن")
    d8_hdr = ["سشن", "تعداد", "خرید", "فروش", "میانگین اسپرد", "میانگین ATR", "میانگین ADX", "میانگین RSI", "میانگین EMA200DistATR"]
    for c, h in enumerate(d8_hdr, 1):
        ws_p9.cell(2, c, h)
    for row in oth["ds08"]["by_session"]:
        ws_p9.append([row["session"], row["n"], row["buy"], row["sell"], row["spread_mean"], row["atr_mean"], row["adx_mean"], row["rsi_mean"], row["ema_dist_atr_mean"]])
    rt_d8 = ws_p9.max_row + 1
    ws_p9.append(["جمع کل", f"=SUM(B3:B{rt_d8-1})", f"=SUM(C3:C{rt_d8-1})", f"=SUM(D3:D{rt_d8-1})", None, None, None, None, None])
    _style_table(ws_p9, 2, rt_d8, len(d8_hdr), col_formats={2: FMT_INT, 3: FMT_INT, 4: FMT_INT, 5: FMT_DEC2, 6: FMT_DEC4, 7: FMT_DEC2, 8: FMT_DEC2, 9: FMT_DEC4}, total_rows={rt_d8}, add_filter=False)

    r_d9 = rt_d8 + 2
    _write_section_banner(ws_p9, r_d9, 1, 9, f"۲) پروفایل کامل کارایی و زمان اجرا (DS-09: PERF_AUDIT — تمام {len(oth['ds09'])} رکورد مرتب‌شده بر اساس زمان کل)")
    d9_hdr = ["نوع رکورد", "نام تابع / بخش", "تعداد فراخوانی", "کل زمان (میکروثانیه)", "کل زمان (ثانیه)", "میانگین (میکروثانیه)", "حداکثر (میکروثانیه)", "کد Deinit", "توضیح"]
    for c, h in enumerate(d9_hdr, 1):
        ws_p9.cell(r_d9 + 1, c, h)
    for row in oth["ds09"]:
        ws_p9.append([row["record_type"], row["name"], row["calls"], row["total_us"], row["total_sec"], row["avg_us"], row["max_us"], row["deinit_reason"], ""])
    _style_table(ws_p9, r_d9 + 1, ws_p9.max_row, len(d9_hdr), col_formats={3: FMT_INT, 4: FMT_INT, 5: FMT_DEC4, 6: FMT_DEC2, 7: FMT_INT, 8: FMT_INT}, add_filter=False)
    _apply_col_widths(ws_p9, {1: 16, 2: 36, 3: 16, 4: 18, 5: 15, 6: 16, 7: 16, 8: 12, 9: 20})

    # =========================================================================
    # SHEET 29: جزئیات پله‌های ۱۰۱ هزینه (V2.1 P0 — 381 Individual Position Legs, Zero Premature Rounding!)
    # =========================================================================
    ws_legs = _init_ws(wb, "جزئیات پله‌های ۱۰۱ هزینه", freeze="C2")
    leg_hdr = [
        "ستاپ", "شماره پوزیشن", "پله", "جهت", "خروج",
        "زمان ورود پله (DS-06/07)", "زمان خروج (RX)",
        "تعداد شب تقویمی پله (فرمول)", "حجم پله (لات)", "لات‌شب واقعی پله (فرمول)",
        "قیمت ورود پله (دقیق)", "قیمت خروج", "سود/زیان قیمتی مستقیم پله (فرمول)",
        "سود/زیان محقق‌شده پوزیشن", "هزینه ضمنی پله (فرمول)", "Swap", "Commission",
    ]
    ws_legs.append(leg_hdr)
    for lg in costs_data["legs_101"]:
        r = ws_legs.max_row + 1
        ws_legs.append([
            lg["setup_id"], lg["position_id"], lg["step_no"], lg["side"], lg["final_event"],
            lg["leg_open_time"], lg["close_time"],
            f"=DATE(VALUE(LEFT(G{r},4)),VALUE(MID(G{r},6,2)),VALUE(MID(G{r},9,2)))-DATE(VALUE(LEFT(F{r},4)),VALUE(MID(F{r},6,2)),VALUE(MID(F{r},9,2)))",
            lg["leg_lot"],
            f"=ROUND(I{r}*H{r},2)",
            lg["leg_fill_price"],
            lg["close_price"],
            f'=ROUND(I{r}*100*(L{r}-K{r})*IF(D{r}="BUY",1,-1),2)',
            lg["pos_realized_pnl"],
            f"=ROUND(N{r}-M{r},2)",
            "UNKNOWN",
            "UNKNOWN",
        ])
    last_leg_row = ws_legs.max_row  # 382
    rt_legs = last_leg_row + 1      # 383
    ws_legs.append([
        "جمع کل ۳۸۱ پله", "", "", "", "", "", "",
        f"=ROUND(AVERAGE(H2:H{last_leg_row}),2)",
        f"=ROUND(SUM(I2:I{last_leg_row}),2)",
        f"=ROUND(SUM(J2:J{last_leg_row}),2)",
        None, None,
        f"=ROUND(SUM(M2:M{last_leg_row}),2)",
        f"=ROUND(SUM(N2:N{last_leg_row}),2)",
        f"=ROUND(SUM(O2:O{last_leg_row}),2)",
        "UNKNOWN", "UNKNOWN",
    ])
    _style_table(
        ws_legs, 1, rt_legs, len(leg_hdr),
        col_formats={
            1: FMT_INT, 2: FMT_INT, 3: FMT_INT, 8: FMT_INT, 9: FMT_DEC2, 10: FMT_DEC2,
            11: FMT_PRICE, 12: FMT_PRICE, 13: FMT_USD, 14: FMT_USD, 15: FMT_USD,
        },
        total_rows={rt_legs},
    )
    _apply_col_widths(ws_legs, {1: 11, 2: 14, 3: 7, 4: 8, 5: 9, 6: 21, 7: 21, 8: 16, 9: 13, 10: 16, 11: 16, 12: 13, 13: 20, 14: 19, 15: 18, 16: 12, 17: 13})

    # =========================================================================
    # SHEET 30: هزینه‌های واقعی (V2.1 P0 — Dynamic 4-Cell + 101 Setups Driven by 381 Per-Leg Formulas!)
    # =========================================================================
    ws_cost = _init_ws(wb, "هزینه‌های واقعی", freeze="B3")
    _write_section_banner(ws_cost, 1, 1, 21, "۱) بازتولید مستقل جدول خروج‌های روزانه (Same-Day) در برابر شبانه (Overnight) با فرمول زنده اکسل روی تمام ۵٬۷۴۱ ستاپ نهایی‌شده")
    c1_hdr = ["نوع خروج", "جهت", "نگهداری", "تعداد ستاپ", "سودده", "زیان‌ده", "نرخ زیان (%)", "سود مثبت USD", "زیان منفی USD", "خالص USD", "تفسیر و وضعیت Swap/Commission"]
    for c, h in enumerate(c1_hdr, 1):
        ws_cost.cell(2, c, h)

    a_ref = "'تمام ستاپ‌ها'"
    a_id_rng = f"{a_ref}!$A$2:$A${last_setup_row}"
    b_rng = f"{a_ref}!$B$2:$B${last_setup_row}"
    c_rng = f"{a_ref}!$C$2:$C${last_setup_row}"
    d_rng = f"{a_ref}!$D$2:$D${last_setup_row}"
    e_rng = f"{a_ref}!$E$2:$E${last_setup_row}"
    f_rng = f"{a_ref}!$F$2:$F${last_setup_row}"
    g_rng = f"{a_ref}!$G$2:$G${last_setup_row}"
    h_rng = f"{a_ref}!$H$2:$H${last_setup_row}"
    q_rng = f"{a_ref}!$Q$2:$Q${last_setup_row}"

    leg_ref = "'جزئیات پله‌های ۱۰۱ هزینه'"
    lg_sid = f"{leg_ref}!$A$2:$A${last_leg_row}"
    lg_lot = f"{leg_ref}!$I$2:$I${last_leg_row}"
    lg_ln = f"{leg_ref}!$J$2:$J${last_leg_row}"
    lg_fp = f"{leg_ref}!$K$2:$K${last_leg_row}"
    lg_gp = f"{leg_ref}!$M$2:$M${last_leg_row}"

    cost_notes = {
        ("TP", "BUY", "روزانه"): "۲٬۵۲۳ معامله BUY TP روزانه با صفر زیان",
        ("TP", "BUY", "شبانه"): "۱۸۷ معامله BUY TP شبانه → ۱۰۰ زیان (۵۳٫۴۸٪!) ناشی از هزینه نگهداری شبانه خرید و inp_reference_be_use_real_costs=false",
        ("TP", "SELL", "روزانه"): "۲٬۶۲۷ معامله SELL TP روزانه با صفر زیان",
        ("TP", "SELL", "شبانه"): "۲۹۶ معامله SELL TP شبانه با صفر زیان (عدم جریمه شبانه منفی روی SELL)",
        ("EMA", "BUY", "شبانه"): "شامل معامله #1277 (زیان ۰٫۱۹− دلار با وجود +۰٫۶۱ دلار سود قیمتی)",
    }
    for ev in ("TP", "EMA", "STOP"):
        for sd in ("BUY", "SELL"):
            for hd_fa in ("روزانه", "شبانه"):
                r = ws_cost.max_row + 1
                ws_cost.append([
                    ev, sd, hd_fa,
                    f'=COUNTIFS({f_rng},A{r},{d_rng},B{r},{q_rng},C{r})',
                    f'=COUNTIFS({f_rng},A{r},{d_rng},B{r},{q_rng},C{r},{g_rng},">0")',
                    f'=COUNTIFS({f_rng},A{r},{d_rng},B{r},{q_rng},C{r},{g_rng},"<0")',
                    f'=IF(D{r}>0,F{r}/D{r},0)',
                    f'=ROUND(SUMIFS({g_rng},{f_rng},A{r},{d_rng},B{r},{q_rng},C{r},{g_rng},">0"),2)',
                    f'=ROUND(SUMIFS({g_rng},{f_rng},A{r},{d_rng},B{r},{q_rng},C{r},{g_rng},"<0"),2)',
                    f'=ROUND(H{r}+I{r},2)',
                    cost_notes.get((ev, sd, hd_fa), ""),
                ])
    rt_c1 = ws_cost.max_row + 1
    ws_cost.append(["جمع کل بسته‌شده", "", "", f"=SUM(D3:D{rt_c1-1})", f"=SUM(E3:E{rt_c1-1})", f"=SUM(F3:F{rt_c1-1})", f"=F{rt_c1}/D{rt_c1}", f"=ROUND(SUM(H3:H{rt_c1-1}),2)", f"=ROUND(SUM(I3:I{rt_c1-1}),2)", f"=ROUND(H{rt_c1}+I{rt_c1},2)", "Swap=UNKNOWN | Commission=UNKNOWN | سایر هزینه‌های اثبات‌نشده=UNKNOWN"])
    _style_table(
        ws_cost, 2, rt_c1, len(c1_hdr),
        col_formats={4: FMT_INT, 5: FMT_INT, 6: FMT_INT, 7: FMT_PCT, 8: FMT_USD, 9: FMT_USD, 10: FMT_USD},
        total_rows={rt_c1}, right_cols={11}, wrap_cols={11}, add_filter=False, row_height=24,
    )

    # Table 2: ALL 101 Losing Non-Stop Trades — 100% Per-Leg Formula Driven (Zero Premature Rounding!)
    r_c2 = rt_c1 + 2
    _write_section_banner(ws_cost, r_c2, 1, 21, "۲) دفتر کامل هر ۱۰۱ معامله غیرِاستاپ زیان‌ده (۱۰۰ BUY TP + معامله #1277 EMA) — محاسبه مستقل LotNights هر پله و GrossPricePnL مستقیم پله‌ها با فرمول زنده از شیت «جزئیات پله‌های ۱۰۱ هزینه»")
    c2_hdr = [
        "ستاپ", "جهت", "خروج", "نوع تارگت", "بیشترین پله", "زمان ورود پله ۱", "زمان خروج",
        "مدت نگهداری (ساعت)", "شب تقویمی ستاپ (فرمول)", "حجم تجمعی (لات)",
        "لات‌شب واقعی هر پله V2.1 (فرمول)", "لات‌شب قدیم V2 (مقایسه)",
        "میانگین وزنی ورود دقیق (نمایشی)", "قیمت خروج",
        "سود/زیان قیمتی مستقیم پله‌ها (فرمول)", "سود/زیان محقق‌شده RX (فرمول)",
        "هزینه ضمنی غیرقیمتی (فرمول)", "هزینه به ازای لات‌شب واقعی",
        "Swap", "Commission", "سایر هزینه‌های اثبات‌نشده",
    ]
    for c, h in enumerate(c2_hdr, 1):
        ws_cost.cell(r_c2 + 1, c, h)
    first_101 = r_c2 + 2
    for row in costs_data["losing_non_stop"]:
        r = ws_cost.max_row + 1
        ws_cost.append([
            row["setup_id"],
            f"=INDEX({d_rng},MATCH(A{r},{a_id_rng},0))",
            f"=INDEX({f_rng},MATCH(A{r},{a_id_rng},0))",
            f"=INDEX({h_rng},MATCH(A{r},{a_id_rng},0))",
            f"=INDEX({e_rng},MATCH(A{r},{a_id_rng},0))",
            f"=INDEX({b_rng},MATCH(A{r},{a_id_rng},0))",
            f"=INDEX({c_rng},MATCH(A{r},{a_id_rng},0))",
            row["duration_hours"],
            f"=DATE(VALUE(LEFT(G{r},4)),VALUE(MID(G{r},6,2)),VALUE(MID(G{r},9,2)))-DATE(VALUE(LEFT(F{r},4)),VALUE(MID(F{r},6,2)),VALUE(MID(F{r},9,2)))",
            f"=ROUND(SUMIF({lg_sid},A{r},{lg_lot}),2)",
            f"=ROUND(SUMIF({lg_sid},A{r},{lg_ln}),2)",
            f"=ROUND(J{r}*I{r},2)",
            f"=SUMPRODUCT(({lg_sid}=A{r})*{lg_lot}*{lg_fp})/J{r}",
            row["exit_price"],
            f"=ROUND(SUMIF({lg_sid},A{r},{lg_gp}),2)",
            f"=INDEX({g_rng},MATCH(A{r},{a_id_rng},0))",
            f"=ROUND(P{r}-O{r},2)",
            f'=IF(K{r}>0,ROUND(Q{r}/K{r},2),"")',
            "UNKNOWN",
            "UNKNOWN",
            "UNKNOWN",
        ])
    rt_101 = ws_cost.max_row + 1
    ws_cost.append([
        "جمع / میانگین ۱۰۱ مورد", "", "", "", f"=ROUND(AVERAGE(E{first_101}:E{rt_101-1}),2)", "", "",
        f"=ROUND(AVERAGE(H{first_101}:H{rt_101-1}),2)", f"=ROUND(AVERAGE(I{first_101}:I{rt_101-1}),2)",
        f"=ROUND(SUM(J{first_101}:J{rt_101-1}),2)",
        f"=ROUND(SUM(K{first_101}:K{rt_101-1}),2)",
        f"=ROUND(SUM(L{first_101}:L{rt_101-1}),2)",
        None, None,
        f"=ROUND(SUM(O{first_101}:O{rt_101-1}),2)",
        f"=ROUND(SUM(P{first_101}:P{rt_101-1}),2)",
        f"=ROUND(SUM(Q{first_101}:Q{rt_101-1}),2)",
        f"=ROUND(Q{rt_101}/K{rt_101},2)",
        "UNKNOWN", "UNKNOWN", "UNKNOWN",
    ])
    _style_table(
        ws_cost, r_c2 + 1, rt_101, len(c2_hdr),
        col_formats={
            1: FMT_INT, 5: FMT_INT, 8: FMT_DEC2, 9: FMT_INT, 10: FMT_DEC2,
            11: FMT_DEC2, 12: FMT_DEC2, 13: "0.000000", 14: FMT_PRICE,
            15: FMT_USD, 16: FMT_USD, 17: FMT_USD, 18: FMT_USD,
        },
        total_rows={rt_101}, add_filter=False,
    )

    # Table 3: Forensic V2 vs V2.1 Cost Reconciliation Summary (P0 Items 1..6)
    r_c3 = rt_101 + 2
    _write_section_banner(ws_cost, r_c3, 1, 11, "۳) جدول تطبیق و ریشه‌یابی اختلافات P0 (مقایسه V2 در برابر V2.1 — LotNights و GrossPricePnL و ستاپ مرجع #4153)")
    c3_hdr = ["شاخص ممیزی", "مقدار V2.1 (دقیق)", "مقدار V2 (قدیم)", "اختلاف (V2.1−V2)", "تعداد ستاپ مغایر", "ریشه‌یابی دقیق و وضعیت شواهد"]
    for c, h in enumerate(c3_hdr, 1):
        ws_cost.cell(r_c3 + 1, c, h)
    ws_cost.merge_cells(start_row=r_c3 + 1, start_column=6, end_row=r_c3 + 1, end_column=11)
    rec = costs_data["reconciliation"]
    c3_rows = [
        ("مجموع LotNights (۱۰۱ ستاپ / ۳۸۱ پله)", f"=K{rt_101}", f"=L{rt_101}", f"=ROUND(B{r_c3+2}-C{r_c3+2},2)", rec["lot_nights_discrepant_setups"], "در V2 حجم کل ستاپ در تعداد شب پله ۱ ضرب می‌شد (۱۶٫۸۱)؛ در V2.1 هر پله مستقلاً از OpenTime خود تا CloseTime محاسبه می‌شود (۱۱٫۹۹). ۴۴ از ۱۰۱ ستاپ اصلاح شدند."),
        ("Regression Test: ستاپ #4153 (LotNights)", f"=SUMIF({lg_sid},4153,{lg_ln})", 0.60, f"=ROUND(B{r_c3+3}-C{r_c3+3},2)", 1, "پله ۱ (0.01 لات) در 2023.04.06 باز شد (۴ شب = 0.04)؛ پله‌های ۲ تا ۵ (0.14 لات) در 2023.04.10 باز و همان روز بسته شدند (۰ شب = 0.00). مقدار صحیح تقویمی = 0.04."),
        ("جمع GrossPricePnL مستقیم پله‌ها (در برابر فرمول V2 Excel)", f"=O{rt_101}", 155.31, f"=ROUND(B{r_c3+4}-C{r_c3+4},2)", rec["gross_excel_diff_count"], "فرمول V2 (155.31) به‌علت گردکردن زودهنگام میانگین وزنی ورود K به ۳ رقم اعشار در ۱۲ ستاپ ۵‌پله‌ای (...333) و قاعده ROUND_HALF_UP اکسل +0.12$ خطا داشت."),
        ("جمع GrossPricePnL مستقیم پله‌ها (در برابر README V2 float)", f"=O{rt_101}", 155.21, f"=ROUND(B{r_c3+5}-C{r_c3+5},2)", rec["gross_pyfloat_diff_count"], "مقدار 155.21 در V2 حاصل اجرای همان K گردشده با float پایتون (ROUND_HALF_EVEN) بود که در ۱۰ ردیف نیم‌سنتی (xx5) ۰٫۰۱− نسبت به اکسل گرد شد (155.31−0.10=155.21)."),
        ("جمع ImpliedNonPriceCost (Realized − DirectGross)", f"=Q{rt_101}", -1095.65, f"=ROUND(B{r_c3+6}-C{r_c3+6},2)", rec["gross_excel_diff_count"], "برابر −940.34 − (+155.19) = −1,095.53 دلار؛ میانگین وزنی = −91.37$/لات‌شب واقعی (در لاگ MT5 قیمت‌ها ۳ رقمی xx5 و در CSV دو رقمی هستند؛ بنابراین بخشی جزئی می‌تواند از گردکردن تیک باشد)."),
        ("Swap / Commission / سایر هزینه‌های اثبات‌نشده", "UNKNOWN", "UNKNOWN", "UNKNOWN", 101, "ستون‌های مجزای Swap و Commission در ۱۸ دیتاست و خطوط Deal لاگ وجود ندارند (فقط Commission: 0.00 در ۷۴ خطای رد مارجین چاپ شده) → صراحتاً UNKNOWN."),
    ]
    for idx_3, r3_vals in enumerate(c3_rows):
        rr = r_c3 + 2 + idx_3
        for cc, val in enumerate(r3_vals, 1):
            ws_cost.cell(rr, cc, val)
        ws_cost.merge_cells(start_row=rr, start_column=6, end_row=rr, end_column=11)
    _style_table(ws_cost, r_c3 + 1, r_c3 + 1 + len(c3_rows), 11, col_formats={2: FMT_DEC2, 3: FMT_DEC2, 4: FMT_DEC2, 5: FMT_INT}, right_cols={1, 6}, wrap_cols={1, 6}, add_filter=False, row_height=34)
    _apply_col_widths(ws_cost, {1: 14, 2: 9, 3: 10, 4: 19, 5: 11, 6: 20, 7: 20, 8: 15, 9: 14, 10: 14, 11: 17, 12: 15, 13: 17, 14: 13, 15: 19, 16: 18, 17: 18, 18: 17, 19: 11, 20: 12, 21: 16})

    # =========================================================================
    # SHEET 31: منحنی موجودی و افت سرمایه (V2.1 P1 — 100% Dynamically Linked via INDEX/MATCH to تمام ستاپ‌ها & پایان اضطراری!)
    # =========================================================================
    ws_bal = _init_ws(wb, "منحنی موجودی و افت سرمایه", freeze="C2")
    bal_hdr = [
        "ردیف زمانی", "ستاپ", "زمان واقعی بسته شدن (فرمول)", "جهت (فرمول)", "بیشترین پله (فرمول)", "خروج (فرمول)",
        "سود/زیان USD (فرمول)", "موجودی محقق‌شده (فرمول)", "سقف تجمعی موجودی (فرمول)",
        "افت سرمایه دلاری (فرمول)", "افت سرمایه درصدی (فرمول)", "روز از سقف قبلی", "استاپ متوالی (فرمول)",
    ]
    ws_bal.append(bal_hdr)
    total_curve_rows = len(risk_data["curve"])
    for idx_b, row in enumerate(risk_data["curve"], 1):
        r = ws_bal.max_row + 1
        is_stop_out_5742 = (idx_b == total_curve_rows and row["setup_id"] == 5742)
        if not is_stop_out_5742:
            f_ct = f"=INDEX({c_rng},MATCH(B{r},{a_id_rng},0))"
            f_sd = f"=INDEX({d_rng},MATCH(B{r},{a_id_rng},0))"
            f_ms = f"=INDEX({e_rng},MATCH(B{r},{a_id_rng},0))"
            f_ev = f"=INDEX({f_rng},MATCH(B{r},{a_id_rng},0))"
            f_pnl = f"=INDEX({g_rng},MATCH(B{r},{a_id_rng},0))"
        else:
            f_ct = f"=INDEX({c_rng},MATCH(B{r},{a_id_rng},0))"
            f_sd = f"=INDEX({d_rng},MATCH(B{r},{a_id_rng},0))"
            f_ms = f"=INDEX({e_rng},MATCH(B{r},{a_id_rng},0))"
            f_ev = f'="BROKER_STOP_OUT ("&INDEX({f_rng},MATCH(B{r},{a_id_rng},0))&")"'
            f_pnl = "='پایان اضطراری'!G7"
        ws_bal.append([
            row["seq"],
            row["setup_id"],
            f_ct, f_sd, f_ms, f_ev, f_pnl,
            f"=ROUND(10000+G{r},2)" if r == 2 else f"=ROUND(H{r-1}+G{r},2)",
            f"=MAX(10000,H{r})" if r == 2 else f"=MAX(I{r-1},H{r})",
            f"=ROUND(H{r}-I{r},2)",
            f"=IF(I{r}>0,(H{r}-I{r})/I{r},0)",
            row["days_underwater"],
            f'=IF(F{r}="STOP",1,0)' if r == 2 else f'=IF(F{r}="STOP",M{r-1}+1,0)',
        ])
    _style_table(
        ws_bal, 1, ws_bal.max_row, len(bal_hdr),
        col_formats={1: FMT_INT, 2: FMT_INT, 5: FMT_INT, 7: FMT_USD, 8: FMT_USD, 9: FMT_USD, 10: FMT_USD, 11: FMT_PCT, 12: FMT_DEC2, 13: FMT_INT},
    )
    _apply_col_widths(ws_bal, {1: 12, 2: 9, 3: 22, 4: 10, 5: 13, 6: 26, 7: 16, 8: 18, 9: 18, 10: 17, 11: 16, 12: 14, 13: 15})

    # =========================================================================
    # SHEET 32: تحلیل ریسک حساب (V2.1 P1 — Fully Dynamic Funnel, Histogram & 95-Stops Ledger!)
    # =========================================================================
    ws_risk = _init_ws(wb, "تحلیل ریسک حساب", freeze="B2")
    rs = risk_data["summary"]
    b_last = ws_bal.max_row  # 5743 (includes #5742 at row 5743; pre-stop-out ends at 5742)
    bal_ref = "'منحنی موجودی و افت سرمایه'"
    bal_sid_rng = f"{bal_ref}!$B$2:$B${b_last}"
    bal_h_rng = f"{bal_ref}!$H$2:$H${b_last}"

    _write_section_banner(ws_risk, 1, 1, 8, "۱) شاخص‌های کلیدی ریسک حساب — تفکیک صریح Balance Drawdown محقق‌شده (پویا) از Equity Drawdown")
    for c, h in enumerate(["شاخص ریسک", "مقدار", "واحد / بازه", "توضیح و منبع دقیق"], 1):
        ws_risk.cell(2, c, h)
    ws_risk.merge_cells("D2:H2")
    risk_kpis = [
        ("سپرده اولیه", 10000.00, "USD", "موجودی شروع تست ۲۰۱۴/۰۱/۰۳"),
        ("سقف موجودی محقق‌شده (Peak Balance)", f"=MAX({bal_ref}!I2:I{b_last})", "USD", f"زمان ثبت سقف: {rs['peak_realized_balance_time']}"),
        ("موجودی محقق‌شده پیش از Stop-Out", f"={bal_ref}!H{b_last-1}", "USD", "پس از ۵٬۷۴۱ ستاپ نهایی‌شده در RX (پویا از تمام ستاپ‌ها)"),
        ("موجودی نهایی MT5 پس از Stop-Out (#5742)", f"={bal_ref}!H{b_last}", "USD", "پس از کسر تسویه اجباری ۲۴۲٫۵۷− دلار در ۲۰۲۵.۱۰.۲۷ ۱۱:۳۶:۰۰"),
        ("حداکثر Balance Drawdown پیش از Stop-Out ($)", f"=MIN({bal_ref}!J2:J{b_last-1})", "USD", f"کف پیش از Stop-Out در {rs['max_balance_dd_pre_trough_time']}"),
        ("حداکثر Balance Drawdown پیش از Stop-Out (%)", f"=MIN({bal_ref}!K2:K{b_last-1})", "%", "نسبت افت محقق‌شده به سقف موجودی محقق‌شده"),
        ("حداکثر Balance Drawdown نهایی با Stop-Out ($)", f"=MIN({bal_ref}!J2:J{b_last})", "USD", "شامل زیان تسویه اجباری ستاپ ۵۷۴۲"),
        ("حداکثر Balance Drawdown نهایی با Stop-Out (%)", f"=MIN({bal_ref}!K2:K{b_last})", "%", "افت ۹۹٫۸۶٪ از سقف موجودی محقق‌شده"),
        ("طولانی‌ترین دوره بازیابی کامل Balance DD", rs["longest_recovered_dd_days"], f"روز ({rs['longest_recovered_dd_trades']} ستاپ)", f"بازه: {rs['longest_recovered_dd_span']}" if rs["longest_recovered_dd_days"] > 0 else "بدون بازیابی کامل در کل ۱۲ سال — ۸۵ ستاپ نخست همگی سودده بودند؛ از نخستین استاپ (#86 در ۲۰۱۴.۰۳.۱۴) حساب هرگز به سقف ۱۰٬۱۹۶٫۴۴ دلار بازنگشت"),
        ("طولانی‌ترین دوره زیرآب بدون بازیابی تا پایان", rs["unrecovered_final_dd_days"], f"روز ({rs['unrecovered_final_dd_trades']} ستاپ)", f"شروع افت نهایی بدون بازگشت به سقف از {rs['unrecovered_final_dd_start']}"),
        ("Equity Drawdown واقعی (تیک‌به‌تیک کل حساب)", "UNKNOWN", "عدم وجود داده کامل", "تاریخچه کامل تیک‌به‌تیک Equity در آرشیو وجود ندارد؛ از جعل مقدار واقعی اکیداً خودداری شده است"),
        ("حداکثر افت شناور مشاهده‌شده در اسنپ‌شات ورود (DS-05a)", -rs["observed_max_entry_floating_dd"]["float_dd"], "USD (اسنپ‌شات جزئی)", f"فقط در زمان ورود ستاپ #{rs['observed_max_entry_floating_dd']['setup_id']} ({rs['observed_max_entry_floating_dd']['time']})؛ Balance={rs['observed_max_entry_floating_dd']['balance']} / Equity={rs['observed_max_entry_floating_dd']['equity']}"),
        ("حداکثر MAE ثبت‌شده یک ستاپ منفرد (DS-05b)", rs["observed_worst_setup_mae"]["mae"], "USD (تک‌ستاپ)", f"ستاپ #{rs['observed_worst_setup_mae']['setup_id']} (پله {rs['observed_worst_setup_mae']['max_step']}، خروج {rs['observed_worst_setup_mae']['event']}) — نمایانگر افت شناور هم‌زمان چند ستاپ نیست"),
        ("کمترین Equity مشاهده‌شده هنگام خطای مارجین (لاگ)", rs["observed_min_equity_at_margin_err"], "USD (۷۴ پیام لاگ)", "ثبت‌شده در پیام current account state طی ۲۰۲۵.۰۶.۱۶ تا ۲۰۲۵.۰۶.۱۸"),
        ("حداکثر تعداد استاپ متوالی (بر اساس زمان بسته شدن)", f"=MAX({bal_ref}!M2:M{b_last-1})", "استاپ متوالی", f"بیشترین ردیف پی‌درپی STOP (ثبت‌شده در {rs['max_consecutive_stops_time']})"),
        ("میانه / میانگین فاصله زمانی بین دو استاپ", rs["stop_gap_days_stats"]["median"], f"روز (میانگین {rs['stop_gap_days_stats']['mean']} روز)", f"توزیع بین ۹۵ استاپ اکسپرت: Q25={rs['stop_gap_days_stats']['q25']} | Q75={rs['stop_gap_days_stats']['q75']} روز"),
        ("میانه / میانگین سود انباشته بین دو استاپ", rs["between_stops_pnl_stats"]["median"], f"USD (میانگین {rs['between_stops_pnl_stats']['mean']}$)", "مقایسه با زیان هر استاپ (~۳۰۰− دلار) نشان می‌دهد سود بین استاپ‌ها کفاف جبران استاپ‌ها را نداده است"),
        ("تعداد کل خطاهای کمبود مارجین (not enough money)", '=COUNTIF(\'عملیات ناموفق\'!B2:B79,"NOT_ENOUGH_MONEY")', "رد سفارش", f"بازه {risk_data['margin_summary']['first_time']} تا {risk_data['margin_summary']['last_time']} (۴۹ خرید + ۲۵ فروش)"),
    ]
    r_k = 3
    for idx_k, (lbl, val, unit, desc) in enumerate(risk_kpis):
        rr = r_k + idx_k
        ws_risk.cell(rr, 1, lbl); ws_risk.cell(rr, 2, val); ws_risk.cell(rr, 3, unit); ws_risk.cell(rr, 4, desc)
        ws_risk.merge_cells(start_row=rr, start_column=4, end_row=rr, end_column=8)
    _style_table(ws_risk, 2, r_k + len(risk_kpis) - 1, 8, right_cols={1, 4}, wrap_cols={4}, add_filter=False, row_height=24)
    for idx_k, (_, val, unit, _) in enumerate(risk_kpis):
        cell = ws_risk.cell(r_k + idx_k, 2)
        if "%" in unit:
            cell.number_format = FMT_PCT
        elif "USD" in unit and val != "UNKNOWN":
            cell.number_format = FMT_USD
        elif isinstance(val, int) or "رد سفارش" in unit or "استاپ متوالی" in unit:
            cell.number_format = FMT_INT
        elif isinstance(val, float):
            cell.number_format = FMT_DEC2
        if val == "UNKNOWN":
            cell.fill = FILL_WARN
            cell.font = FONT_TOTAL_RED

    # Section 2: Step 1..5 Risk Funnel — 100% Live Formulas referencing `تمام ستاپ‌ها`!
    r_sf = r_k + len(risk_kpis) + 1
    _write_section_banner(ws_risk, r_sf, 1, 8, "۲) تحلیل ریسک پله‌های ۱ تا ۵ (پویا با فرمول زنده از «تمام ستاپ‌ها») و تفکیک ۷۴ خطای کمبود مارجین")
    sf_hdr = ["پله", "تعداد رسیدن (≥پله)", "توقف در این پله", "نرخ عبور از پله قبل", "سهم از کل ستاپ‌ها", "تعداد STOP", "نرخ STOP در پله", "سود/زیان خالص USD"]
    for c, h in enumerate(sf_hdr, 1):
        ws_risk.cell(r_sf + 1, c, h)
    sf_first = r_sf + 2
    for st in range(1, 6):
        rr = sf_first + st - 1
        ws_risk.append([
            st,
            f'=COUNTIF({e_rng},">="&A{rr})',
            f"=COUNTIF({e_rng},A{rr})",
            1.0 if st == 1 else f"=B{rr}/B{rr-1}",
            f"=B{rr}/$B${sf_first}",
            f'=COUNTIFS({e_rng},A{rr},{f_rng},"STOP")',
            f"=IF(C{rr}>0,F{rr}/C{rr},0)",
            f"=ROUND(SUMIF({e_rng},A{rr},{g_rng}),2)",
        ])
    _style_table(ws_risk, r_sf + 1, ws_risk.max_row, 8, col_formats={1: FMT_INT, 2: FMT_INT, 3: FMT_INT, 4: FMT_PCT, 5: FMT_PCT, 6: FMT_INT, 7: FMT_PCT, 8: FMT_USD}, add_filter=False)

    # Section 3 & 4: PnL Histogram (Live COUNTIFS/SUMIFS from `تمام ستاپ‌ها`) + Margin Rejections Breakdown
    r_hm = ws_risk.max_row + 2
    _write_section_banner(ws_risk, r_hm, 1, 4, "۳) توزیع سود و زیان ۵٬۷۴۱ ستاپ بسته‌شده (پویا از «تمام ستاپ‌ها»)")
    _write_section_banner(ws_risk, r_hm, 5, 8, "۴) تفکیک ۷۴ خطای کمبود مارجین (۲۰۲۵.۰۶.۱۶–۱۸)")
    for c, h in enumerate(["بازه سود/زیان", "تعداد ستاپ", "سهم (%)", "خالص USD", "جهت سفارش", "حجم (لات)", "تعداد خطا", "توضیح وضعیت حساب"], 1):
        ws_risk.cell(r_hm + 1, c, h)
    hist_formulas = [
        ("کمتر از -300$", f'=COUNTIFS({g_rng},"<-300")', f'=ROUND(SUMIFS({g_rng},{g_rng},"<-300"),2)'),
        ("-300$ تا -250$", f'=COUNTIFS({g_rng},">=-300",{g_rng},"<-250")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=-300",{g_rng},"<-250"),2)'),
        ("-250$ تا -50$", f'=COUNTIFS({g_rng},">=-250",{g_rng},"<-50")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=-250",{g_rng},"<-50"),2)'),
        ("-50$ تا -10$", f'=COUNTIFS({g_rng},">=-50",{g_rng},"<-10")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=-50",{g_rng},"<-10"),2)'),
        ("-10$ تا 0$", f'=COUNTIFS({g_rng},">=-10",{g_rng},"<0")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=-10",{g_rng},"<0"),2)'),
        ("0$ تا +2$", f'=COUNTIFS({f_rng},"<>EOT_OPEN",{g_rng},">=0",{g_rng},"<2")', f'=ROUND(SUMIFS({g_rng},{f_rng},"<>EOT_OPEN",{g_rng},">=0",{g_rng},"<2"),2)'),
        ("+2$ تا +5$", f'=COUNTIFS({g_rng},">=2",{g_rng},"<5")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=2",{g_rng},"<5"),2)'),
        ("+5$ تا +10$", f'=COUNTIFS({g_rng},">=5",{g_rng},"<10")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=5",{g_rng},"<10"),2)'),
        ("+10$ تا +25$", f'=COUNTIFS({g_rng},">=10",{g_rng},"<25")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=10",{g_rng},"<25"),2)'),
        ("+25$ تا +50$", f'=COUNTIFS({g_rng},">=25",{g_rng},"<50")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=25",{g_rng},"<50"),2)'),
        ("بیش از +50$", f'=COUNTIFS({g_rng},">=50")', f'=ROUND(SUMIFS({g_rng},{g_rng},">=50"),2)'),
    ]
    m_list = risk_data["margin_summary"]["by_side_lot"]
    msum = risk_data["margin_summary"]
    m_notes = [
        f"بازه Balance: {msum['min_balance']}$ تا {msum['max_balance']}$",
        f"بازه Equity: {msum['min_equity']}$ تا {msum['max_equity']}$",
        f"بازه FreeMargin: {msum['min_free_margin']}$ تا {msum['max_free_margin']}$",
        "همه ۷۴ مورد سفارش Limit پله‌های ۳ تا ۵ در افت شدید ژوئن ۲۰۲۵ بوده‌اند",
    ]
    n_hm = max(len(hist_formulas), len(m_list))
    hist_start_row = r_hm + 2
    hist_end_row = hist_start_row + len(hist_formulas) - 1
    for i in range(n_hm):
        rr = hist_start_row + i
        if i < len(hist_formulas):
            blbl, f_cnt, f_sum = hist_formulas[i]
            ws_risk.cell(rr, 1, blbl)
            ws_risk.cell(rr, 2, f_cnt)
            ws_risk.cell(rr, 3, f"=B{rr}/SUM($B${hist_start_row}:$B${hist_end_row})")
            ws_risk.cell(rr, 4, f_sum)
        if i < len(m_list):
            ws_risk.cell(rr, 5, m_list[i]["side"]); ws_risk.cell(rr, 6, m_list[i]["lot"])
            ws_risk.cell(rr, 7, f'=COUNTIFS(\'عملیات ناموفق\'!$B$2:$B$79,"NOT_ENOUGH_MONEY",\'عملیات ناموفق\'!$C$2:$C$79,E{rr},\'عملیات ناموفق\'!$D$2:$D$79,F{rr})')
            ws_risk.cell(rr, 8, m_notes[i] if i < len(m_notes) else "")
    _style_table(ws_risk, r_hm + 1, hist_start_row + n_hm - 1, 8, col_formats={2: FMT_INT, 3: FMT_PCT, 4: FMT_USD, 6: FMT_DEC2, 7: FMT_INT}, add_filter=False)

    ch_hist = BarChart()
    ch_hist.type = "col"
    ch_hist.title = "توزیع تعداد معاملات بر حسب بازه سود و زیان"
    ch_hist.y_axis.title = "تعداد ستاپ"
    ch_hist.legend = None
    ch_hist.width = 18
    ch_hist.height = 10
    ch_hist.add_data(Reference(ws_risk, min_col=2, min_row=r_hm + 1, max_row=hist_end_row), titles_from_data=True)
    ch_hist.set_categories(Reference(ws_risk, min_col=1, min_row=hist_start_row, max_row=hist_end_row))
    ws_risk.add_chart(ch_hist, f"J{r_hm}")

    # Section 5: Complete 95 Stop-to-Stop Spacing & Intermediate PnL Table — Dynamically linked to تمام ستاپ‌ها & منحنی موجودی!
    r_st = hist_start_row + n_hm + 2
    _write_section_banner(ws_risk, r_st, 1, 13, "۵) جدول کامل فاصله زمانی و سود انباشته بین ۹۵ استاپ متوالی اکسپرت (متصل با فرمول به «تمام ستاپ‌ها» و «منحنی موجودی و افت سرمایه»)")
    st_hdr = ["شماره استاپ", "ستاپ", "زمان بسته‌شدن (فرمول)", "جهت (فرمول)", "پله (فرمول)", "زیان استاپ USD (فرمول)", "استاپ قبلی", "فاصله زمانی (روز)", "فاصله (ساعت)", "ستاپ‌های بین دو استاپ", "سود انباشته بین دو استاپ", "خالص چرخه (فرمول)", "موجودی پس از استاپ (فرمول)"]
    for c, h in enumerate(st_hdr, 1):
        ws_risk.cell(r_st + 1, c, h)
    st_first = r_st + 2
    for row in risk_data["stop_intervals"]:
        rr = ws_risk.max_row + 1
        ws_risk.append([
            row["stop_no"],
            row["setup_id"],
            f"=INDEX({c_rng},MATCH(B{rr},{a_id_rng},0))",
            f"=INDEX({d_rng},MATCH(B{rr},{a_id_rng},0))",
            f"=INDEX({e_rng},MATCH(B{rr},{a_id_rng},0))",
            f"=INDEX({g_rng},MATCH(B{rr},{a_id_rng},0))",
            row["prev_stop_setup"],
            row["gap_days"],
            row["gap_hours"],
            row["setups_between"],
            row["cum_pnl_between_usd"],
            f"=ROUND(K{rr}+F{rr},2)",
            f"=INDEX({bal_h_rng},MATCH(B{rr},{bal_sid_rng},0))",
        ])
    rt_st = ws_risk.max_row + 1
    ws_risk.append([
        "میانگین / جمع", "", "", "", "", f"=ROUND(SUM(F{st_first}:F{rt_st-1}),2)", "",
        f"=ROUND(AVERAGE(H{st_first}:H{rt_st-1}),2)", f"=ROUND(AVERAGE(I{st_first}:I{rt_st-1}),2)",
        f"=ROUND(AVERAGE(J{st_first}:J{rt_st-1}),1)", f"=ROUND(SUM(K{st_first}:K{rt_st-1}),2)",
        f"=ROUND(SUM(L{st_first}:L{rt_st-1}),2)", None,
    ])
    _style_table(
        ws_risk, r_st + 1, rt_st, len(st_hdr),
        col_formats={1: FMT_INT, 2: FMT_INT, 5: FMT_INT, 6: FMT_USD, 7: FMT_INT, 8: FMT_DEC2, 9: FMT_DEC2, 10: FMT_INT, 11: FMT_USD, 12: FMT_USD, 13: FMT_USD},
        total_rows={rt_st}, add_filter=False,
    )
    _apply_col_widths(ws_risk, {1: 38, 2: 18, 3: 22, 4: 18, 5: 14, 6: 17, 7: 14, 8: 22, 9: 14, 10: 16, 11: 18, 12: 16, 13: 19})

    # =========================================================================
    # SHEETS 33 & 34: اندیکاتور ورود (گروه‌ها)  &  اندیکاتور ورود (کوانتایل)
    # =========================================================================
    ws_ig = _init_ws(wb, "اندیکاتور ورود (گروه‌ها)", freeze="D3")
    _write_section_banner(ws_ig, 1, 1, 12, "تحلیل توزیع اندیکاتورهای لحظه ورود (فقط ویژگی‌های زمان ورود shift=1 از DS-05a/DS-03/DS-10، بدون نشت آینده، ۱ مشاهده به ازای هر ستاپ؛ کل ۵٬۷۴۲ ستاپ) — تفکیک BUY، SELL و جهت‌نرمال‌شده در گروه‌های MaxStep=1..5، STOP و Stop-Out بروکر")
    ig_hdr = ["نمای جهت", "خانواده", "نام ویژگی", "شرح فارسی", "گروه نتیجه", "تعداد (N)", "میانگین", "P10", "Q25", "میانه (P50)", "Q75", "P90"]
    for c, h in enumerate(ig_hdr, 1):
        ws_ig.cell(2, c, h)
    for row in ind_data["group_rows"]:
        ws_ig.append([
            row["side_mode"], row["family"], row["indicator"], row["label"], row["group"],
            row["n"], row["mean"], row["p10"], row["q25"], row["median"], row["q75"], row["p90"],
        ])
    _style_table(
        ws_ig, 2, ws_ig.max_row, len(ig_hdr),
        col_formats={6: FMT_INT, 7: FMT_DEC4, 8: FMT_DEC4, 9: FMT_DEC4, 10: FMT_DEC4, 11: FMT_DEC4, 12: FMT_DEC4},
        right_cols={4}, wrap_cols={4},
    )
    _apply_col_widths(ws_ig, {1: 20, 2: 12, 3: 22, 4: 44, 5: 22, 6: 10, 7: 12, 8: 12, 9: 12, 10: 12, 11: 12, 12: 12})

    ws_iq = _init_ws(wb, "اندیکاتور ورود (کوانتایل)", freeze="D3")
    _write_section_banner(ws_iq, 1, 1, 12, "تحلیل نرخ رسیدن به پله ۴+، پله ۵، استاپ و سود خالص بر حسب چارک‌های اندیکاتورهای لحظه ورود (توصیفی درون‌نمونه‌ای بدون نشت آینده — هیچ ادعای سودآوری بدون آزمون خارج از نمونه OOS مطرح نمی‌شود)")
    iq_hdr = ["نمای جهت", "خانواده", "نام ویژگی", "بازه / چارک", "محدوده [Min, Max]", "تعداد (N)", "نرخ پله ۴+ (%)", "نرخ پله ۵ (%)", "نرخ STOP (%)", "خالص USD", "امید ریاضی ($/ستاپ)", "ضریب سود"]
    for c, h in enumerate(iq_hdr, 1):
        ws_iq.cell(2, c, h)
    for row in ind_data["quantile_rows"]:
        ws_iq.append([
            row["side_mode"], row["family"], row["indicator"], row["bucket"], row["range_str"],
            row["n"], row["step4plus_rate"], row["step5_rate"], row["stop_rate"],
            row["net_usd"], row["expectancy"], row["pf"],
        ])
    _style_table(
        ws_iq, 2, ws_iq.max_row, len(iq_hdr),
        col_formats={6: FMT_INT, 7: FMT_PCT, 8: FMT_PCT, 9: FMT_PCT, 10: FMT_USD, 11: FMT_DEC4, 12: FMT_PF},
    )
    _apply_col_widths(ws_iq, {1: 20, 2: 12, 3: 22, 4: 12, 5: 24, 6: 10, 7: 14, 8: 14, 9: 14, 10: 15, 11: 16, 12: 12})

    # =========================================================================
    # SHEET 1: داشبورد (V2.1 — 100% Live Formula Linked to تمام ستاپ‌ها, منحنی موجودی & هزینه‌های واقعی — ZERO hardcoded derived metrics!)
    # =========================================================================
    ws_dash.merge_cells("A1:N1")
    ws_dash.row_dimensions[1].height = 38
    for c in range(1, 15):
        ws_dash.cell(1, c).fill = FILL_HEAD
    tcell = ws_dash.cell(1, 1, "داشبورد مدیریتی ممیزی FAM 2.3.3 (نسخه V2.1) — اجرای ۱۲ ساله XAUUSD M1 (۲۰۱۴/۰۱/۰۳ تا Stop-Out ۲۰۲۵/۱۰/۲۷)")
    tcell.font = FONT_TITLE
    tcell.alignment = ALIGN_CENTER

    ws_dash.merge_cells("A2:N2")
    ws_dash.row_dimensions[2].height = 24
    for c in range(1, 15):
        ws_dash.cell(2, c).fill = FILL_SUBHEAD
    scell = ws_dash.cell(2, 1, "مبنای داده: origin/main @ 316d0ac (File2) • ۱۸/۱۸ دیتاست PASS • ۱۷۸ تصویر JPEG داخلی (از ۱۷۸ PNG خام) • هزینه مستقل هر پله (LotNights=11.99 / GrossPricePnL=+155.19$) • بازمحاسبه Excel/LibreOffice: UNVERIFIED در Sandbox")
    scell.font = Font(name="Tahoma", size=9, bold=False, color=WHITE)
    scell.alignment = ALIGN_CENTER

    kpi_row1 = [
        ("کل ستاپ‌های اجراشده", "='سال'!B2", FMT_INT, False),
        ("ستاپ‌های نهایی‌شده", "='سال'!C2", FMT_INT, False),
        ("سود/زیان محقق‌شده RX", "='سال'!J2", FMT_USD, True),
        ("زیان Stop-Out (#5742)", "='پایان اضطراری'!G7", FMT_USD, True),
        ("موجودی نهایی MT5 (از منحنی موجودی)", f"={bal_ref}!H{b_last}", FMT_USD, False),
        ("ضریب سود کل (PF)", "='سال'!K2", FMT_PF, True),
        ("امید ریاضی هر ستاپ", "='سال'!L2", FMT_DEC4, True),
    ]
    kpi_row2 = [
        ("استاپ اکسپرت (STOP)", "='سال'!F2", FMT_INT, True),
        ("خروج TP زیان‌ده (همگی BUY شبانه)", "='سال'!G2", FMT_INT, True),
        ("حداکثر Balance DD نهایی (%)", "='تحلیل ریسک حساب'!B10", FMT_PCT, True),
        ("Equity DD تیک‌به‌تیک", "UNKNOWN", None, True),
        ("واگرایی پژوهشی DS-02", "='واگرایی پژوهشی DS-02'!D19", FMT_INT, False),
        ("رکوردهای MarketEdge DS-04", "=SUM('مارکت‌اج DS-04 سال و سشن'!C3:C5)", FMT_INT, False),
        ("تصاویر JPEG داخلی (از ۱۷۸ PNG خام)", "=COUNTA('بازبینی تصاویر'!B2:B179)", FMT_INT, False),
    ]

    for row_base, cards in ((4, kpi_row1), (7, kpi_row2)):
        ws_dash.row_dimensions[row_base].height = 22
        ws_dash.row_dimensions[row_base + 1].height = 30
        for idx_c, (lbl, val, nfmt, is_warn) in enumerate(cards):
            c1 = idx_c * 2 + 1
            c2 = c1 + 1
            ws_dash.merge_cells(start_row=row_base, start_column=c1, end_row=row_base, end_column=c2)
            ws_dash.merge_cells(start_row=row_base + 1, start_column=c1, end_row=row_base + 1, end_column=c2)
            for rr in (row_base, row_base + 1):
                for cc in (c1, c2):
                    ws_dash.cell(rr, cc).fill = FILL_WARN if (val == "UNKNOWN") else FILL_KPI
                    ws_dash.cell(rr, cc).border = BORDER_KPI
            cl = ws_dash.cell(row_base, c1, lbl)
            cl.font = FONT_KPI_LBL
            cl.alignment = ALIGN_CENTER_WRAP
            cv = ws_dash.cell(row_base + 1, c1, val)
            cv.font = FONT_KPI_VAL_RED if is_warn else FONT_KPI_VAL
            cv.alignment = ALIGN_CENTER
            if nfmt:
                cv.number_format = nfmt

    _write_section_banner(ws_dash, 10, 1, 8, "خلاصه عملکرد سالانه (۲۰۱۴ تا ۲۰۲۵ — متصل با فرمول به شیت «سال»)")
    _write_section_banner(ws_dash, 10, 10, 14, "یافته‌های کلیدی هزینه‌های واقعی (V2.1) و ریسک")

    y_dash_hdr = ["سال", "ستاپ", "سودده", "زیان‌ده", "STOP", "TP زیان‌ده", "خالص USD", "ضریب سود"]
    for c, h in enumerate(y_dash_hdr, 1):
        ws_dash.cell(11, c, h)
    for i in range(len(years)):
        sr = 3 + i
        dr = 12 + i
        ws_dash.cell(dr, 1, f"='سال'!A{sr}")
        ws_dash.cell(dr, 2, f"='سال'!B{sr}")
        ws_dash.cell(dr, 3, f"='سال'!D{sr}")
        ws_dash.cell(dr, 4, f"='سال'!E{sr}")
        ws_dash.cell(dr, 5, f"='سال'!F{sr}")
        ws_dash.cell(dr, 6, f"='سال'!G{sr}")
        ws_dash.cell(dr, 7, f"='سال'!J{sr}")
        ws_dash.cell(dr, 8, f"='سال'!K{sr}")
    r_ytot = 12 + len(years)
    ws_dash.cell(r_ytot, 1, "کل ۱۲ سال")
    ws_dash.cell(r_ytot, 2, "='سال'!B2")
    ws_dash.cell(r_ytot, 3, "='سال'!D2")
    ws_dash.cell(r_ytot, 4, "='سال'!E2")
    ws_dash.cell(r_ytot, 5, "='سال'!F2")
    ws_dash.cell(r_ytot, 6, "='سال'!G2")
    ws_dash.cell(r_ytot, 7, "='سال'!J2")
    ws_dash.cell(r_ytot, 8, "='سال'!K2")
    _style_table(ws_dash, 11, r_ytot, 8, col_formats={2: FMT_INT, 3: FMT_INT, 4: FMT_INT, 5: FMT_INT, 6: FMT_INT, 7: FMT_USD, 8: FMT_PF}, total_rows={r_ytot}, add_filter=False, row_height=20)

    ws_dash.cell(11, 10, "موضوع").fill = FILL_HEAD; ws_dash.cell(11, 10).font = FONT_HEAD; ws_dash.cell(11, 10).alignment = ALIGN_CENTER
    ws_dash.merge_cells("J11:L11")
    ws_dash.cell(11, 13, "مقدار").fill = FILL_HEAD; ws_dash.cell(11, 13).font = FONT_HEAD; ws_dash.cell(11, 13).alignment = ALIGN_CENTER
    ws_dash.cell(11, 14, "واحد").fill = FILL_HEAD; ws_dash.cell(11, 14).font = FONT_HEAD; ws_dash.cell(11, 14).alignment = ALIGN_CENTER
    for c in range(10, 15):
        ws_dash.cell(11, c).fill = FILL_HEAD; ws_dash.cell(11, c).border = BORDER_CELL

    dash_facts = [
        ("BUY TP روزانه (صفر زیان)", "='هزینه‌های واقعی'!D3", "ستاپ", FMT_INT),
        ("BUY TP شبانه (۱۰۰ زیان = ۵۳٫۵٪)", "='هزینه‌های واقعی'!D4", "ستاپ", FMT_INT),
        ("SELL TP روزانه (صفر زیان)", "='هزینه‌های واقعی'!D5", "ستاپ", FMT_INT),
        ("SELL TP شبانه (صفر زیان)", "='هزینه‌های واقعی'!D6", "ستاپ", FMT_INT),
        ("مجموع LotNights واقعی هر پله (V2.1)", f"='هزینه‌های واقعی'!K{rt_101}", "لات‌شب", FMT_DEC2),
        ("سود قیمتی مستقیم ۱۰۱ معامله (V2.1)", f"='هزینه‌های واقعی'!O{rt_101}", "USD", FMT_USD),
        ("جمع هزینه ضمنی ۱۰۱ خروج زیان‌ده (V2.1)", f"='هزینه‌های واقعی'!Q{rt_101}", "USD", FMT_USD),
        ("سود خالص پله ۱ تا ۳ (۵٬۰۷۸ ستاپ)", "=SUM('بیشترین پله'!J2:J4)", "USD", FMT_USD),
        ("زیان خالص پله ۴ و ۵ (۶۶۴ ستاپ)", "=SUM('بیشترین پله'!J5:J6)", "USD", FMT_USD),
        ("سقف موجودی محقق‌شده (Peak Balance)", "='تحلیل ریسک حساب'!B4", "USD", FMT_USD),
        ("بهترین ماه (سود خالص)", f"=MAX('ماه'!J2:J{1+len(months)})", "USD", FMT_USD),
        ("بدترین ماه (زیان خالص)", f"=MIN('ماه'!J2:J{1+len(months)})", "USD", FMT_USD),
        ("تعداد ماه‌های سودده (از ۱۴۲ ماه)", f'=COUNTIF(\'ماه\'!J2:J{1+len(months)},">0")', "ماه", FMT_INT),
        ("تعداد خطای کمبود مارجین (ژوئن ۲۰۲۵)", "='تحلیل ریسک حساب'!B20", "خطا", FMT_INT),
        ("الگوهای معاملاتی مستقل در DS-04", "='مارکت‌اج DS-04 سال و سشن'!C5", "ردیف", FMT_INT),
    ]
    for idx_f, (flbl, fval, funit, fnfmt) in enumerate(dash_facts):
        rr = 12 + idx_f
        ws_dash.merge_cells(start_row=rr, start_column=10, end_row=rr, end_column=12)
        fill = FILL_ZEBRA if rr % 2 == 0 else FILL_WHITE
        for cc in range(10, 15):
            ws_dash.cell(rr, cc).fill = fill
            ws_dash.cell(rr, cc).border = BORDER_CELL
        c_l = ws_dash.cell(rr, 10, flbl); c_l.font = FONT_BODY; c_l.alignment = ALIGN_RIGHT_WRAP
        c_v = ws_dash.cell(rr, 13, fval); c_v.font = FONT_TOTAL; c_v.alignment = ALIGN_CENTER; c_v.number_format = fnfmt
        c_u = ws_dash.cell(rr, 14, funit); c_u.font = FONT_BODY; c_u.alignment = ALIGN_CENTER

    # 4 Native Standard Excel Charts on Dashboard (Rows 28..62, clean 2×2 grid!)
    ch1 = BarChart()
    ch1.type = "col"
    ch1.title = "سود و زیان خالص سالانه (USD)"
    ch1.y_axis.title = "USD"
    ch1.legend = None
    ch1.width = 18
    ch1.height = 10
    ch1.add_data(Reference(ws_dash, min_col=7, min_row=11, max_row=11 + len(years)), titles_from_data=True)
    ch1.set_categories(Reference(ws_dash, min_col=1, min_row=12, max_row=11 + len(years)))
    ws_dash.add_chart(ch1, "A28")

    ch2 = LineChart()
    ch2.title = "منحنی موجودی محقق‌شده ماهانه (USD — بدون احتساب تسویه نهایی #5742)"
    ch2.y_axis.title = "موجودی (USD)"
    ch2.legend = None
    ch2.width = 18
    ch2.height = 10
    ch2.add_data(Reference(ws_month, min_col=13, min_row=1, max_row=1 + len(months)), titles_from_data=True)
    ch2.set_categories(Reference(ws_month, min_col=1, min_row=2, max_row=1 + len(months)))
    ws_dash.add_chart(ch2, "H28")

    ws_ms = wb["بیشترین پله"]
    ch3 = BarChart()
    ch3.type = "col"
    ch3.title = "سود و زیان خالص بر اساس بیشترین پله (MaxStep 1–5)"
    ch3.y_axis.title = "USD"
    ch3.legend = None
    ch3.width = 18
    ch3.height = 10
    ch3.add_data(Reference(ws_ms, min_col=10, min_row=1, max_row=6), titles_from_data=True)
    ch3.set_categories(Reference(ws_ms, min_col=1, min_row=2, max_row=6))
    ws_dash.add_chart(ch3, "A47")

    ch4 = BarChart()
    ch4.type = "col"
    ch4.title = "سود و زیان خالص ماهانه (۲۰۱۴.۰۱ تا ۲۰۲۵.۱۰)"
    ch4.y_axis.title = "USD"
    ch4.legend = None
    ch4.width = 18
    ch4.height = 10
    ch4.add_data(Reference(ws_month, min_col=10, min_row=1, max_row=1 + len(months)), titles_from_data=True)
    ch4.set_categories(Reference(ws_month, min_col=1, min_row=2, max_row=1 + len(months)))
    ws_dash.add_chart(ch4, "H47")

    dash_widths = {1: 12, 2: 11, 3: 11, 4: 11, 5: 10, 6: 12, 7: 14, 8: 12, 9: 3, 10: 14, 11: 14, 12: 14, 13: 14, 14: 10}
    _apply_col_widths(ws_dash, dash_widths)

    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_xlsx)
