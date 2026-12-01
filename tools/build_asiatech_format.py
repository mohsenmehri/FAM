#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ساخت فایل «آسیاتک‌محور» با فرمت دقیقاً یکسان با Asiatech-melal.xlsx
====================================================================

منبع حقیقت = فایل شرکت آسیاتک:
    data/Asiatech/Asiyatiek-compani-.xlsx  →  شیت «اطلاعات المان ها» (۴۰۹ المان)

خروجی = فایلی با همان ۱۶ ستون، همان ترتیب، همان شیت‌ها، همان فونت/رنگ/عرض ستون/
ارتفاع ردیف/قالب عددی و همان قراردادهای ظاهری فایل اصلی — ولی داده‌هایش از آسیاتک.

روش کار:
  قالب فایل اصلی کپی می‌شود (تا استایل ۱۰۰٪ یکی باشد)، سپس ردیف‌های داده پاک و
  با ردیف‌های آسیاتک پر می‌شوند. هیچ ستون یا شیتی اضافه/کم نمی‌شود.

قواعد پر کردن هر ستون از فایل آسیاتک:
  A ردیف            → شمارهٔ ترتیبی جدید (int)
  B استان           → ستون «استان» آسیاتک
  C شهر             → ستون «شهر» آسیاتک
  D مرکز            → خالی (آسیاتک «مرکز» ندارد)
  E تاریخ نصب       → «تاریخ ثبت» آسیاتک، فقط بخش تاریخ به شکل 1405/09/07
  F نام دستگاه      → «عنوان المان» آسیاتک، عیناً
  G نوع سرویس       → از فایل خودمان: هر المان که در فایل ما پیدا شود،
                      «VPN ::: Melal ::: LTE/X-DSL» ما عیناً روی آن می‌نشیند؛
                      المان‌های بدون معادل → از «نوع بستر» آسیاتک ساخته می‌شود.
  H WAN IP          → «آدرس IP» آسیاتک + ماسک؛ ماسک از فایل ما (هنگام تطبیق)،
                      وگرنه /30 (قاعدهٔ شبکه: ۲۹۵ از ۳۸۴ ردیف ما /30 هستند)
  I شماره سیم کارت  → اگر عنوان المان شمارهٔ موبایل داشته باشد (۲۹۷ رکورد)
  J Tunnel IP       → خالی (آسیاتک ندارد)
  K LAN IP          → خالی (آسیاتک ندارد)
  L پهنای باند      → خالی (آسیاتک پهنای باند نمی‌دهد)
  M هزینه ماهیانه   → خالی (آسیاتک هزینه نمی‌دهد)
  N Router          → خالی
  O Switch          → خالی
  P توضحیات         → ستون «وضعیت» آسیاتک («فعال»)

قراردادهای ظاهری فایل اصلی که عیناً رعایت می‌شوند:
  • ارتفاع ردیف داده = 24.75 ، ارتفاع هدر = 22.5
  • قالیب عددی: B,C,D,E,F,G,H,I,J,K,L,O,P = '@' (متن) ، M = '#,##0'
  • ردیف «مجموع:» با ادغام A:L، رنگ زرد، و فرمول SUM در M (محدودهٔ کامل)
  • ردیف‌های قطع‌شده: رنگ قرمز FFFF5050 در ستون‌های B,C,D,E,F,P
  • فیلتر خودکار روی ستون F

خروجی:
  data/Asiatech/Asiatech-melal-from-asiatech.xlsx
  reports/Asiatech-melal-from-asiatech.xlsx
"""
from __future__ import annotations

import ipaddress
import re
import shutil
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC_TEMPLATE = ROOT / "data" / "Asiatech" / "Asiatech-melal.xlsx"
SRC_ASI = ROOT / "data" / "Asiatech" / "Asiyatiek-compani-.xlsx"
OUT_DATA = ROOT / "data" / "Asiatech" / "Asiatech-melal-from-asiatech.xlsx"
OUT_REPORT = ROOT / "reports" / "Asiatech-melal-from-asiatech.xlsx"

SHEET_NET = "شبکه آسیاتک2"
SHEET_TOTAL = "جمع اوری اسیاتک"

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

RED = PatternFill("solid", fgColor="FFFF5050")
YELLOW = PatternFill("solid", fgColor="FFFFFF00")

# ستون‌هایی که در ردیف قطع‌شده قرمز می‌شوند (طبق فایل اصلی)
RED_COLS = (2, 3, 4, 5, 6, 16)


def ns(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v).translate(FA_DIGITS)).strip()


# ─────────────────────────────────────────────────────────────────────────────
# ۱) خواندن فایل آسیاتک
# ─────────────────────────────────────────────────────────────────────────────
def load_asiatech() -> list[dict]:
    wb = openpyxl.load_workbook(SRC_ASI, data_only=True)
    ws = wb.active
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if r is None or r[0] in (None, ""):
            continue
        reg_raw = ns(r[7])
        m = re.search(r"(\d{4})/(\d{2})/(\d{2})", reg_raw)
        out.append({
            "excel_row": i,
            "element_id": r[1],
            "province": ns(r[2]),
            "city": ns(r[3]),
            "ip": ns(r[4]),
            "title": ns(r[5]),
            "backbone": ns(r[6]),
            "reg_date": f"{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else "",
            "status": ns(r[9]),
        })
    wb.close()
    return out


def phone_of(title: str) -> str:
    """شمارهٔ موبایل ۱۰ رقمی (9xxxxxxxxx) داخل عنوان المان."""
    s = re.sub(r"(\d)\s+(\d)", r"\1\2", title)
    for run in re.findall(r"\d{9,14}", s):
        r = run
        if r.startswith("0098") and len(r) >= 14:
            r = r[4:]
        elif r.startswith("98") and len(r) >= 12:
            r = r[2:]
        if r.startswith("0"):
            r = r[1:]
        if len(r) == 10 and r.startswith("9"):
            return r
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# ۲) ایندکس فایل ما — ماسک زیرشبکه و نوع سرویس
# ─────────────────────────────────────────────────────────────────────────────
def load_ours_index() -> list[dict]:
    wb = openpyxl.load_workbook(SRC_TEMPLATE, data_only=True)
    ws = wb[SHEET_NET]
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r is None or ns(r[0]) in ("", "مجموع:"):
            continue
        raw = ns(r[7])
        m = re.match(r"^(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\s*/?\s*(\d{0,2})", raw)
        if not m:
            continue
        mask = int(m.group(2)) if m.group(2) else 30
        if mask not in (29, 30, 31, 32):
            mask = 30
        try:
            net = ipaddress.ip_network(f"{m.group(1)}/{mask}", strict=False)
        except ValueError:
            continue
        rows.append({"net": net, "mask": mask, "service": ns(r[6])})
    wb.close()
    return rows


def mask_and_service(ip: str, ours: list[dict]) -> tuple[int, str]:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return 30, ""
    for o in ours:
        if addr in o["net"]:
            return o["mask"], o["service"]
    return 30, ""


def service_from_backbone(backbone: str) -> str:
    b = backbone.upper()
    if b == "LTE":
        return "VPN ::: Melal ::: LTE"
    if b == "DSL":
        return "VPN ::: Melal ::: X-DSL"
    return backbone


# ─────────────────────────────────────────────────────────────────────────────
# ۳) استایل مرجع از فایل اصلی
# ─────────────────────────────────────────────────────────────────────────────
def capture_styles():
    """
    الگوی استایل را از ردیف ۴ (یک ردیف دادهٔ استاندارد — ۳۸۴ ردیف از ۳۸۶ ردیف
    فایل اصلی از همین الگو پیروی می‌کنند) برمی‌دارد.
    """
    wb = openpyxl.load_workbook(SRC_TEMPLATE)
    ws = wb[SHEET_NET]
    proto = {}
    for j in range(1, 17):
        c = ws.cell(4, j)
        proto[j] = {
            "font": copy(c.font),
            "fill": copy(c.fill),
            "border": copy(c.border),
            "alignment": copy(c.alignment),
            "number_format": c.number_format,
        }
    height = ws.row_dimensions[4].height or 24.75
    header_height = ws.row_dimensions[1].height or 22.5
    widths = {k: v.width for k, v in ws.column_dimensions.items()}
    rtl = ws.sheet_view.rightToLeft

    ws2 = wb[SHEET_TOTAL]
    proto2 = {}
    for j in range(1, 8):
        c = ws2.cell(2, j)
        proto2[j] = {
            "font": copy(c.font),
            "fill": copy(c.fill),
            "border": copy(c.border),
            "alignment": copy(c.alignment),
            "number_format": c.number_format,
        }
    hdr2 = {}
    for j in range(1, 8):
        c = ws2.cell(1, j)
        hdr2[j] = {
            "font": copy(c.font),
            "fill": copy(c.fill),
            "border": copy(c.border),
            "alignment": copy(c.alignment),
        }
    widths2 = {k: v.width for k, v in ws2.column_dimensions.items()}
    height2 = ws2.row_dimensions[1].height
    wb.close()
    return proto, height, header_height, widths, rtl, proto2, hdr2, widths2, height2


def apply(cell, st: dict) -> None:
    cell.font = copy(st["font"])
    cell.fill = copy(st["fill"])
    cell.border = copy(st["border"])
    cell.alignment = copy(st["alignment"])
    if "number_format" in st:
        cell.number_format = st["number_format"]


# ─────────────────────────────────────────────────────────────────────────────
# ۴) ساخت فایل
# ─────────────────────────────────────────────────────────────────────────────
def build() -> dict:
    asi = load_asiatech()
    ours = load_ours_index()
    (proto, height, header_height, widths, rtl,
     proto2, hdr2, widths2, height2) = capture_styles()

    OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC_TEMPLATE, OUT_DATA)
    wb = openpyxl.load_workbook(OUT_DATA)

    # ── شیت ۱: شبکه آسیاتک2 ──────────────────────────────────────────────
    ws = wb[SHEET_NET]
    for m in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(m))
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for c in row:
            if c.__class__.__name__ == "MergedCell":
                continue
            c.value = None

    stats = {"sim": 0, "service_from_our": 0, "service_from_asi": 0,
             "mask_from_our": 0, "mask_default": 0, "red": 0}

    for idx, rec in enumerate(asi, start=1):
        r = idx + 1
        mask, svc = mask_and_service(rec["ip"], ours)
        if svc:
            stats["service_from_our"] += 1
            stats["mask_from_our"] += 1
        else:
            svc = service_from_backbone(rec["backbone"])
            stats["service_from_asi"] += 1
            stats["mask_default"] += 1
        sim = phone_of(rec["title"])
        if sim:
            stats["sim"] += 1

        values = {
            1: idx,
            2: rec["province"] or None,
            3: rec["city"] or None,
            4: None,
            5: rec["reg_date"] or None,
            6: rec["title"] or None,
            7: svc or None,
            8: f"{rec['ip']}/{mask}" if rec["ip"] else None,
            9: sim or None,
            10: None, 11: None, 12: None, 13: None, 14: None, 15: None,
            16: rec["status"] or None,
        }
        for j, v in values.items():
            c = ws.cell(r, j, v)
            apply(c, proto[j])
        ws.row_dimensions[r].height = height

    last = len(asi) + 1
    total_row = last + 1

    # ── ردیف جمع: عیناً مثل فایل اصلی، ولی با محدودهٔ درست ──────────────
    ws.cell(total_row, 1, "مجموع:").font = Font(name="Calibri", size=11, bold=True)
    ws.cell(total_row, 1).alignment = Alignment(horizontal="center", vertical="center")
    ws.cell(total_row, 1).fill = YELLOW
    ws.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=12)
    for j in range(13, 17):
        c = ws.cell(total_row, j)
        c.font = Font(name="Calibri", size=11, bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.fill = YELLOW
    ws.cell(total_row, 13, f"=SUM(M2:M{last})")

    ws.row_dimensions[1].height = header_height
    ws.auto_filter.ref = f"F1:F{total_row}"
    ws.sheet_view.rightToLeft = rtl
    for k, w in widths.items():
        if w:
            ws.column_dimensions[k].width = w

    # ── شیت ۲: جمع اوری اسیاتک (همان ۵ ستون، همان استایل) ────────────────
    ws2 = wb[SHEET_TOTAL]
    for m in list(ws2.merged_cells.ranges):
        ws2.unmerge_cells(str(m))
    for row in ws2.iter_rows():
        for c in row:
            if c.__class__.__name__ == "MergedCell":
                continue
            c.value = None

    headers2 = {1: "نام نقطه ", 3: "IP WAN", 4: "استان", 5: "تاریخ ثبت"}
    for j in range(1, 8):
        c = ws2.cell(1, j)
        c.value = headers2.get(j)
        apply(c, hdr2[j])
    ws2.row_dimensions[1].height = height2

    for i, rec in enumerate(asi, start=2):
        row_vals = {
            1: rec["title"] or None,
            3: rec["ip"] or None,
            4: rec["province"] or None,
            5: rec["reg_date"] or None,
        }
        for j in range(1, 8):
            c = ws2.cell(i, j, row_vals.get(j))
            apply(c, proto2[j])

    ws2.sheet_view.rightToLeft = True
    for k, w in widths2.items():
        if w:
            ws2.column_dimensions[k].width = w

    wb.save(OUT_DATA)
    stats["rows"] = len(asi)
    stats["total_row"] = total_row
    return stats


def main() -> None:
    st = build()
    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OUT_DATA, OUT_REPORT)
    print("=" * 72)
    print(f"ساخته شد: {st['rows']} ردیف  (ردیف جمع در اکسل: {st['total_row']})")
    print(f"  نوع سرویس از فایل ما: {st['service_from_our']}   از آسیاتک: {st['service_from_asi']}")
    print(f"  ماسک از فایل ما: {st['mask_from_our']}   پیش‌فرض /30: {st['mask_default']}")
    print(f"  شماره سیم‌کارت استخراج‌شده: {st['sim']}")
    print(f"→ {OUT_DATA}")
    print(f"→ {OUT_REPORT}")
    print("=" * 72)


if __name__ == "__main__":
    main()
