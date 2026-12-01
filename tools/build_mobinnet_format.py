#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
فاز A — ساخت فایل «مبین‌نت‌محور» با فرمت دقیقاً یکسان با mobinnet-melal.xlsx
============================================================================
دقیقاً همان کاری که برای آسیاتک شد (`tools/build_asiatech_format.py`):

  منبع حقیقت = فایل شرکت مبین‌نت
      data/Mobinne/excel-file (1).xlsx  →  شیت «گزارش» (۱۱۳۱ ردیف × ۱۹ ستون)

  خروجی = همان ساختار فایل ما، با همان شیت‌ها / بخش‌ها / ستون‌ها / فونت /
          عرض / ارتفاع ردیف / راست‌به‌چپ — ولی ردیف‌هایش از فایل شرکت.

روش (همان روش آسیاتک):
  قالب فایل ما کپی می‌شود تا استایل ۱۰۰٪ یکی باشد؛ ردیف‌های دادهٔ قالب پاک
  می‌شوند و ردیف‌های شرکت زیر همان چهار سرصفحهٔ بخش‌ها می‌نشینند.

بخش‌های فایل ما:
  ۱ لینک های پرظرفیت-مراکز داده
  ۲ خودپردازنقدی وغیر نقدی
  ۳ مودم های دورکاری
  ۴ شبکه اینترنت مبین نت

ستون‌ها (شبکه مبین نت 2):
  A ردیف              → شمارهٔ پیوسته ۱..N
  B استان             → نیمهٔ اول «موقعیت مکانی»
  C شهر               → نیمهٔ دوم «موقعیت مکانی»
  D تاریخ نصب         → «تاریخ تحویل سرویس» → 1405/09/07
  E نام نقطه (لاتین)   → «نام نقطه» شرکت، عیناً
  F کد شعبه           → «کد شعبه» شرکت (یا '---')
  G پهنای باند جدید    → «پهنای باند» شرکت
  H پهنای باند قدیم    → خالی (شرکت ندارد)
  I WAN IP            → «WAN IP» شرکت
  J Tunnel IP         → خالی (شرکت ندارد)
  K LAN IP            → «LAN IP» شرکت
  L نوع کاربری         → «نوع کاربری» شرکت (ATM/Cashless/Branch/Office/HQ)
  M نام نقطه (فارسی)   → «نام شعبه» شرکت، فقط اگر فارسی باشد
  N هزینه             → خالی (شرکت عدد هزینه نمی‌دهد)
  O توضیحات           → خالی
  P توضیحات/آدرس      → «آدرس» شرکت (+ هشدار اگر ردیف ناقص/تکراری باشد)

شیت دوم («جمع آوری»): فایل شرکت هیچ ردیف جمع‌آوری‌شده ندارد (همه «فعال»)،
پس این شیت فقط سرصفحه‌هایش را نگه می‌دارد.

خروجی:
  data/Mobinne/mobinnet-melal-from-company.xlsx        (نام فنی، برای NOC)
  data/Mobinne/Mobinnet-melal-from-company.xlsx        (نام تحویلی)
"""
from __future__ import annotations

import re
import shutil
import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobinnet_core as M

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "data" / "Mobinne" / "mobinnet-melal.xlsx"
SRC = ROOT / "data" / "Mobinne" / "excel-file (1).xlsx"
OUT_DATA = ROOT / "data" / "Mobinne" / "mobinnet-melal-from-company.xlsx"
OUT_REPORT = ROOT / "data" / "Mobinne" / "Mobinnet-melal-from-company.xlsx"

SHEET_NET = "شبکه مبین نت 2"
SHEET_COL = "14050610جمع آوری مبین نت"

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

SEC_TITLES = [
    "لینک های پرظرفیت-مراکز داده",
    "خودپردازنقدی وغیر نقدی",
    "مودم های دورکاری",
    "شبکه اینترنت مبین نت",
]
SEC_KEYS = {t: k for t, k in zip(SEC_TITLES, ("link", "atm", "dorkari", "internet"))}
SEC_ORDER = ["link", "atm", "dorkari", "internet"]

YELLOW = PatternFill("solid", fgColor="FFFFFF00")
ORANGE = PatternFill("solid", fgColor="FFF2CC")


# ─────────────────────────────────────────────────────────────────────────────
def ns(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).translate(FA_DIGITS).strip()


def fa_date(v) -> str:
    """«1397-02-04 00:00» → «1397/02/04»"""
    s = ns(v)
    if not s:
        return ""
    m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return f"{m.group(1)}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"
    return s.split()[0]


def split_loc(loc: str) -> tuple[str, str]:
    """«Tehran - Tehran» → ('تهران', 'Tehran')"""
    loc = ns(loc)
    if not loc:
        return "", ""
    if " - " in loc:
        p, c = loc.split(" - ", 1)
    elif loc.count("-") == 1:
        p, c = loc.split("-", 1)
    else:
        parts = loc.split("-")
        p, c = (parts[0], "-".join(parts[1:])) if len(parts) > 1 else (loc, "")
    return M.prov_fa(p.strip()), c.strip()


def has_fa(s: str) -> bool:
    return len(re.findall(r"[آ-ی]", s or "")) >= 4


def section_of(name: str, kind: str) -> str:
    n = (name or "").lower()
    k = (kind or "").strip().lower()
    if re.search(r"doorkari|dorkari|دورکاری", n):
        return "dorkari"
    if k in ("hq", "office", "pseudo-wire"):
        return "link"
    if re.search(r"internet|اینترنت", n):
        return "internet"
    if re.search(r"\blink\b|لینک", n):
        return "link"
    return "atm"


# ─────────────────────────────────────────────────────────────────────────────
def read_company() -> list[dict]:
    wb = openpyxl.load_workbook(str(SRC), data_only=True)
    sh = wb["گزارش"] if "گزارش" in wb.sheetnames else wb.worksheets[0]
    rows: list[dict] = []
    for r in range(2, sh.max_row + 1):
        v = [ns(sh.cell(r, c).value) for c in range(1, 20)]
        if not any(v):
            continue
        prov, city = split_loc(v[6])
        rows.append(dict(
            src_row=r, name=v[0], code=v[1], branch=v[18],
            prov=prov, city=city, band=v[7], status=v[8],
            date=fa_date(v[9]), wan=v[10], lan=v[11],
            kind=v[17], addr=v[5],
        ))
    wb.close()
    for d in rows:
        d["section"] = section_of(d["name"], d["kind"])
    return rows


def mark_anomalies(rows: list[dict]) -> None:
    """ردیف ناقص / تکراری را علامت بزن (حذف نمی‌شوند)."""
    seen: dict[tuple, int] = {}
    for d in rows:
        sig = (d["name"], d["wan"], d["band"])
        d["dup"] = sig in seen
        seen.setdefault(sig, d["src_row"])
    for d in rows:
        d["incomplete"] = not d["name"]


# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    rows = read_company()
    mark_anomalies(rows)
    print(f"فایل شرکت: {len(rows)} ردیف")
    nd = sum(1 for d in rows if d["dup"])
    ni = sum(1 for d in rows if d["incomplete"])
    if nd:
        print(f"  ⚠ {nd} ردیف تکراری (همهٔ فیلدها یکی) — نگه داشته می‌شود")
    if ni:
        print(f"  ⚠ {ni} ردیف بدون نام نقطه — نگه داشته می‌شود")

    by_sec: dict[str, list[dict]] = {k: [] for k in SEC_ORDER}
    for d in rows:
        by_sec.setdefault(d["section"], []).append(d)

    # ── قالب ─────────────────────────────────────────────────────────────
    #   درج/حذف ردیف در openpyxl نواحی ادغام‌شده را جابه‌جا نمی‌کند و ردیف‌های
    #   زائد می‌سازد؛ پس شیت را کامل پاک می‌کنیم و از صفر و پشت‌سرهم می‌نویسیم.
    shutil.copyfile(TEMPLATE, OUT_DATA)
    wb = openpyxl.load_workbook(str(OUT_DATA))
    ws = wb[SHEET_NET]

    pos = {}
    for r in range(1, ws.max_row + 1):
        a = ns(ws.cell(r, 1).value)
        if a in SEC_KEYS:
            pos[SEC_KEYS[a]] = r
    assert len(pos) == 4, f"بخش‌های قالب پیدا نشد: {pos}"

    def grab(r):
        return {c: dict(value=ws.cell(r, c).value,
                        font=copy(ws.cell(r, c).font),
                        align=copy(ws.cell(r, c).alignment),
                        fmt=ws.cell(r, c).number_format,
                        border=copy(ws.cell(r, c).border),
                        fill=copy(ws.cell(r, c).fill))
                for c in range(1, 27)}

    # عنوان بخش + سرصفحه + یک ردیف نمونهٔ داده، برای هر بخش
    tpl: dict[str, dict] = {}
    for k in SEC_ORDER:
        t = pos[k]
        h = t + 1
        sample = None
        for r in range(h + 1, ws.max_row + 1):
            if ns(ws.cell(r, 1).value) in SEC_KEYS:
                break
            if ns(ws.cell(r, 5).value):
                sample = grab(r)
                break
        tpl[k] = dict(title=grab(t), header=grab(h),
                      row=sample, height=ws.row_dimensions[h].height)

    widths = {i: ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width
              for i in range(1, 27)
              if ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width}
    rtl = ws.sheet_view.rightToLeft
    autofilter = ws.auto_filter.ref

    # ── شیت را کامل خالی کن (ابتدا ادغام‌ها، وگرنه حذف ردیف به‌هم می‌ریزد) ──
    for rng in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(rng))
    ws.delete_rows(1, ws.max_row)
    ws._current_row = 0

    def put(r, c, st, value=None):
        cell = ws.cell(r, c)
        cell.value = st["value"] if value is None else value
        cell.font = copy(st["font"])
        cell.alignment = copy(st["align"])
        cell.number_format = st["fmt"]
        cell.border = copy(st["border"])
        cell.fill = copy(st["fill"])
        return cell

    def blank_row(r, sty):
        for c in range(1, 27):
            if sty and c in sty:
                put(r, c, sty[c], "")
            else:
                ws.cell(r, c).value = None

    # ── نوشتن: بخش، سرصفحه، داده‌ها — پشت‌سرهم و بدون هیچ جابه‌جایی ───────
    cur = 1
    seq = 0
    for k in SEC_ORDER:
        t = tpl[k]
        for c in range(1, 27):
            put(cur, c, t["title"][c])
        ws.row_dimensions[cur].height = t["height"]
        cur += 1
        for c in range(1, 27):
            put(cur, c, t["header"][c])
        ws.row_dimensions[cur].height = t["height"]
        cur += 1

        for d in (by_sec.get(k) or []):
            seq += 1
            sty = t["row"] or tpl["atm"]["row"]
            blank_row(cur, sty)
            addr = d["addr"]
            if d["dup"]:
                addr = (addr + "  ⚠ ردیف تکراری در فایل شرکت").strip()
            if d["incomplete"]:
                addr = (addr + "  ⚠ ردیف ناقص در فایل شرکت").strip()
            vals = {
                1: seq,
                2: d["prov"] or ("—" if d["incomplete"] else ""),
                3: d["city"],
                4: d["date"],
                5: d["name"] or "⚠ بدون نام در فایل شرکت",
                6: d["code"] or "---",
                7: d["band"],
                9: d["wan"],
                11: d["lan"],
                12: d["kind"] or d["status"],
                13: d["branch"] if has_fa(d["branch"]) else "",
                16: addr,
            }
            for c, v in vals.items():
                st = (sty or {}).get(c)
                if st is None:
                    ws.cell(cur, c).value = v
                else:
                    put(cur, c, st, v)
            if d["dup"] or d["incomplete"]:
                for c in (2, 5, 16):
                    ws.cell(cur, c).fill = YELLOW
            ws.row_dimensions[cur].height = 24.75
            cur += 1

    # ── استایل شیت ───────────────────────────────────────────────────────
    for i, w in widths.items():
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws.sheet_view.rightToLeft = rtl
    if autofilter:
        ws.auto_filter.ref = f"L1:L{cur - 1}"

    written = list(range(1, cur))
    print(f"  شماره‌گذاری: ۱..{seq} (ردیف‌های شیت: {cur - 1})")

    # ── شیت جمع‌آوری: شرکت ردیف جمع‌آوری‌شده ندارد ────────────────────────
    ws2 = wb[SHEET_COL]
    for r in range(ws2.max_row, 3, -1):
        ws2.delete_rows(r, 1)

    wb.save(OUT_DATA)
    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    OUT_REPORT.write_bytes(OUT_DATA.read_bytes())

    print("\n" + "═" * 66)
    print(f"  خروجی: {OUT_DATA.name}")
    print(f"  {len(rows)} ردیف از فایل شرکت، در قالب خودمان")
    for k in SEC_ORDER:
        print(f"    {k:9} {len(by_sec.get(k) or []):5}")
    print(f"  شماره‌گذاری: ۱..{seq}")
    print("═" * 66)


if __name__ == "__main__":
    main()
