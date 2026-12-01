#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
گزارش سادهٔ NOC — فقط سه لیست
=============================

  ➖ حذف     : در NOC هست، در ملاک نیست  →  پاک شود
  ✏️ ویرایش  : در هر دو هست ولی نام/منطقه فرق دارد  →  با نام ملاک عوض شود
  ➕ افزودن  : در ملاک هست، در NOC نیست  →  اضافه شود

ملاک = فایل خودمان (Asiatech-melal-from-asiatech.xlsx) — ۱۰۰٪ درست.
هیچ شیت بازبینی/گره/نگاشت ندارد. فقط سه شیت + یک راهنمای کوتاه.

خروجی: reports/NOC-ساده.xlsx  و  reports/NOC-Simple.xlsx
"""
from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import noc_report as N

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / "reports"
OUT_FA = OUTDIR / "NOC-ساده.xlsx"
OUT_EN = OUTDIR / "NOC-Simple.xlsx"
OUT_CSV = OUTDIR / "csv-noc-simple"

# ═════════════════════════════════════════════════════════════════════════════
# استایل
# ═════════════════════════════════════════════════════════════════════════════
RTL = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2)
THIN = Side(style="thin", color="C9D1D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FONT = Font(name="Tahoma", size=11, bold=True, color="FFFFFF")
BODY = Font(name="Tahoma", size=10)
TITLE_FONT = Font(name="Tahoma", size=16, bold=True, color="1F3864")
BIG = Font(name="Tahoma", size=46, bold=True)

C_ADD = "2E7D32"      # سبز
C_DEL = "C62828"      # قرمز
C_EDT = "E65100"      # نارنجی


# ═════════════════════════════════════════════════════════════════════════════
def learn_area_from_areas(noc):
    """
    شیت «new» منطقه ندارد. ولی خیلی از همان نام‌ها در شیت‌های Area 1..4 هم
    هستند. از آن‌ها یاد می‌گیریم که این نام متعلق به کدام Area است.
    """
    learned: dict[str, str] = {}
    for n in noc:
        sh = n.sheet.strip()
        if sh not in N.AREA_PROVINCES:
            continue
        for key in (N.base_name(n.raw).lower(), N.noc_group_key(n)):
            if key:
                learned.setdefault(key, sh)
    return learned


def build_lists():
    masters, noc = N.load()
    accepted, review, weak, groups = N.match_all(masters, noc)
    LEARNED = learn_area_from_areas(noc)

    def area_of(n, prov: str = "") -> str:
        a = N.NOC_AREA(n, prov)
        if a != "نامشخص":
            return a
        for key in (N.base_name(n.raw).lower(), N.noc_group_key(n)):
            if key in LEARNED:
                return LEARNED[key]
        return "نامشخص"

    # همهٔ تطبیق‌های پذیرفته‌شده (قطعی + بازبینی) — ملاک درست است، پس همه پذیرفته
    matched = list(accepted) + list(review)
    matched_keys = {N.noc_group_key(n) for n, *_ in matched}
    matched_m = {mi for _, mi, _, _ in matched}

    rep_of_key = {k: v[0] for k, v in groups.items()}
    matched_by_key = {N.noc_group_key(n): n for n, *_ in matched}
    for k, v in groups.items():
        if k in matched_by_key:
            rep_of_key[k] = matched_by_key[k]

    # ── ➖ حذف ──────────────────────────────────────────────────────────────
    deletions = []
    for k, members in groups.items():
        if k in matched_keys:
            continue
        rep = rep_of_key[k]
        prov_guess = ""
        wk = next((w for w in weak if N.noc_group_key(w[0]) == k), None)
        if wk:
            prov_guess = masters[wk[1]].province
        area = area_of(rep, prov_guess)
        places = " + ".join(f"{m.sheet.strip()}:{m.row}" for m in members)
        deletions.append({
            "area": area, "name": rep.raw, "where": places, "n": len(members),
        })
    # منطقهٔ نامشخص را در پایان هر لیست می‌گذاریم و پرچم می‌زنیم
    for d in deletions:
        if d["area"] == "نامشخص":
            d["area"] = "بدون منطقه"
    deletions.sort(key=lambda d: (d["area"] == "بدون منطقه", d["area"], d["name"]))

    # ── ✏️ ویرایش ──────────────────────────────────────────────────────────
    edits = []
    for n, mi, sc, why in matched:
        m = masters[mi]
        area = m.area
        noc_area = area_of(n, m.province)
        if n.raw == m.name and (noc_area == area or n.sheet.strip() == area):
            continue
        edits.append({
            "area": area,
            "old": n.raw,
            "new": m.name,
            "province": m.province,
            "city": m.city,
            "ip": m.ip,
            "where": f"{n.sheet.strip()}:{n.row}",
        })
    edits.sort(key=lambda e: (e["area"], e["province"], e["new"]))

    # ── ➕ افزودن ──────────────────────────────────────────────────────────
    adds = []
    for i, m in enumerate(masters):
        if i in matched_m:
            continue
        adds.append({
            "area": m.area,
            "province": m.province,
            "city": m.city,
            "name": m.name,
            "ip": m.ip,
        })
    adds.sort(key=lambda a: (a["area"], a["province"], a["city"], a["name"]))

    return masters, noc, deletions, edits, adds


# ═════════════════════════════════════════════════════════════════════════════
def write_sheet(wb, name, headers, rows, widths, color, title, big_num, subtitle):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True

    # ردیف ۱: عنوان + عدد بزرگ
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    c = ws.cell(1, 1, title)
    c.font = TITLE_FONT
    c.alignment = Alignment(horizontal="right", vertical="center", readingOrder=2)
    ws.row_dimensions[1].height = 34

    # ردیف ۲: عدد بزرگ + توضیح
    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=len(headers))
    n = ws.cell(2, 1, big_num)
    n.font = Font(name="Tahoma", size=30, bold=True, color=color)
    n.alignment = CENTER
    s = ws.cell(2, 2, subtitle)
    s.font = Font(name="Tahoma", size=11, color="555555")
    s.alignment = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
    ws.row_dimensions[2].height = 46

    # ردیف ۳: خالی
    ws.row_dimensions[3].height = 8

    # ردیف ۴: سرستون
    hr = 4
    for j, h in enumerate(headers, 1):
        cc = ws.cell(hr, j, h)
        cc.fill = PatternFill("solid", fgColor=color)
        cc.font = HDR_FONT
        cc.alignment = CENTER
        cc.border = BORDER
    ws.row_dimensions[hr].height = 32

    # داده
    for i, row in enumerate(rows):
        rr = hr + 1 + i
        for j, v in enumerate(row, 1):
            cc = ws.cell(rr, j, v)
            cc.font = BODY
            cc.alignment = RTL
            cc.border = BORDER
            if i % 2 == 1:
                cc.fill = PatternFill("solid", fgColor="F7F9FB")
        ws.row_dimensions[rr].height = 20

    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w

    ws.freeze_panes = f"A{hr + 1}"
    ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(headers))}{hr + max(len(rows), 1)}"
    return ws


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)
    masters, noc, deletions, edits, adds = build_lists()

    # ── آمار ──
    add_area = Counter(a["area"] for a in adds)
    del_area = Counter(d["area"] for d in deletions)
    edt_area = Counter(e["area"] for e in edits)

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ── راهنمای یک‌صفحه‌ای ──
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 74

    ws.merge_cells("B2:C2")
    c = ws["B2"]
    c.value = "کارهای NOC"
    c.font = Font(name="Tahoma", size=20, bold=True, color="1F3864")
    c.alignment = Alignment(horizontal="right", readingOrder=2)
    ws.row_dimensions[2].height = 34

    cards = [
        ("➖  حذف", len(deletions), C_DEL, "اینها در NOC هستند ولی دیگر مشتری فعال نیستند. پاک شوند."),
        ("✏️  ویرایش", len(edits), C_EDT, "نام یا منطقه اشتباه است. با ستون «نام درست» عوض شود."),
        ("➕  افزودن", len(adds), C_ADD, "اینها مشتری فعال هستند ولی در NOC نیستند. اضافه شوند."),
    ]
    r = 4
    for label, num, color, desc in cards:
        ws.cell(r, 2, label).font = Font(name="Tahoma", size=13, bold=True, color=color)
        ws.cell(r, 2).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.cell(r, 2).border = BORDER
        ws.cell(r, 3, desc).font = Font(name="Tahoma", size=10)
        ws.cell(r, 3).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.cell(r, 3).border = BORDER
        ws.row_dimensions[r].height = 26
        # عدد بزرگ در ستون B ردیف پایین‌تر
        ws.cell(r + 1, 2, num).font = Font(name="Tahoma", size=26, bold=True, color=color)
        ws.cell(r + 1, 2).alignment = CENTER
        ws.cell(r + 1, 2).fill = PatternFill("solid", fgColor="F2F5F9")
        ws.cell(r + 1, 3,
                f"Area 1: {add_area.get('Area 1', 0) if label.startswith('➕') else del_area.get('Area 1', 0) if label.startswith('➖') else edt_area.get('Area 1', 0)}   |   "
                f"Area 2: {add_area.get('Area 2', 0) if label.startswith('➕') else del_area.get('Area 2', 0) if label.startswith('➖') else edt_area.get('Area 2', 0)}   |   "
                f"Area 3: {add_area.get('Area 3', 0) if label.startswith('➕') else del_area.get('Area 3', 0) if label.startswith('➖') else edt_area.get('Area 3', 0)}   |   "
                f"Area 4: {add_area.get('Area 4', 0) if label.startswith('➕') else del_area.get('Area 4', 0) if label.startswith('➖') else edt_area.get('Area 4', 0)}"
                ).font = Font(name="Tahoma", size=9, color="666666")
        ws.cell(r + 1, 3).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.row_dimensions[r + 1].height = 40
        r += 3

    notes = [
        ("ملاک", "فایل خودمان: Asiatech-melal-from-asiatech.xlsx — ۱۰۰٪ درست"),
        ("مناطق", "Area 1: خراسان رضوی/جنوبی/شمالی + گلستان + سیستان و بلوچستان"),
        ("", "Area 2: تهران"),
        ("", "Area 3: خوزستان، اردبیل، آذربایجان شرقی/غربی، کرمانشاه، ایلام، کردستان،"),
        ("", "        همدان، مرکزی، لرستان، قم، قزوین، زنجان، البرز"),
        ("", "Area 4: اصفهان، چهارمحال، یزد، کرمان، هرمزگان، فارس، بوشهر، کهگیلویه،"),
        ("", "        سمنان، مازندران، گیلان"),
        ("نکته", "شیت‌های جدیدِ NOC (شیت new) و شیت‌های Area قدیمی ممکن است یک نقطه را "
                 "دو بار داشته باشند. در ستون «کجاست» همهٔ محل‌ها نوشته شده."),
    ]
    r += 2
    for k, v in notes:
        if k:
            b = ws.cell(r, 2, k)
            b.font = Font(name="Tahoma", size=10, bold=True, color="1F3864")
            b.alignment = RTL
            b.border = BORDER
        cc = ws.cell(r, 3, v)
        cc.font = BODY
        cc.alignment = RTL
        cc.border = BORDER
        ws.row_dimensions[r].height = 20
        r += 1

    # ── ۱ حذف ──
    write_sheet(
        wb, "۱ حذف",
        ["منطقه", "نام در NOC", "کجاست (شیت:ردیف)", "تعداد"],
        [[d["area"], d["name"], d["where"], d["n"]] for d in deletions],
        widths=[12, 62, 40, 9], color=C_DEL,
        title="اینها را حذف کنید",
        big_num=len(deletions),
        subtitle="در NOC هستند ولی در فایل ملاک (آسیاتک) مشتری فعال نیستند.",
    )

    # ── ۲ ویرایش ──
    write_sheet(
        wb, "۲ ویرایش",
        ["منطقه", "نام فعلی در NOC", "نام درست (جایگزین شود)", "استان", "شهر", "IP", "کجاست"],
        [[e["area"], e["old"], e["new"], e["province"], e["city"], e["ip"], e["where"]]
         for e in edits],
        widths=[11, 46, 48, 16, 15, 16, 16], color=C_EDT,
        title="اینها را ویرایش کنید (نام درست را جای نام فعلی بگذارید)",
        big_num=len(edits),
        subtitle="همان نقطه است، ولی نام یا منطقه اشتباه ثبت شده.",
    )

    # ── ۳ افزودن ──
    write_sheet(
        wb, "۳ افزودن",
        ["منطقه", "استان", "شهر", "نام نقطه", "IP"],
        [[a["area"], a["province"], a["city"], a["name"], a["ip"]] for a in adds],
        widths=[11, 17, 16, 54, 18], color=C_ADD,
        title="اینها را اضافه کنید",
        big_num=len(adds),
        subtitle="مشتری فعال آسیاتک هستند ولی در NOC هیچ ردیفی ندارند.",
    )

    wb.save(OUT_FA)

    # نسخهٔ لاتین‌نام برای لینک
    import shutil
    shutil.copyfile(OUT_FA, OUT_EN)

    # ── CSV ──
    def dump(fn, headers, rows):
        with open(OUT_CSV / fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)

    dump("delete.csv", ["area", "name_in_noc", "where", "count"],
         [[d["area"], d["name"], d["where"], d["n"]] for d in deletions])
    dump("edit.csv", ["area", "current_name", "correct_name", "province", "city", "ip", "where"],
         [[e["area"], e["old"], e["new"], e["province"], e["city"], e["ip"], e["where"]]
          for e in edits])
    dump("add.csv", ["area", "province", "city", "name", "ip"],
         [[a["area"], a["province"], a["city"], a["name"], a["ip"]] for a in adds])

    print("═" * 62)
    print(f"  ➖ حذف     : {len(deletions):>3}   {dict(del_area)}")
    print(f"  ✏️  ویرایش : {len(edits):>3}   {dict(edt_area)}")
    print(f"  ➕ افزودن  : {len(adds):>3}   {dict(add_area)}")
    print(f"→ {OUT_FA}")
    print("═" * 62)


if __name__ == "__main__":
    main()
