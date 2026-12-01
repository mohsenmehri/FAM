#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
گزارش مبین‌نت — مثل آسیاتک، در دو گام
=====================================

گام ۱: ساختن «فایل درست» از روی دو فایل
   data/Mobinne/mobinnet-melal.xlsx      (فایل ما — جزئیات و نقاطی که شرکت ندارد)
   data/Mobinne/excel-file (1).xlsx      (فایل شرکت — ۱۹ ستون، تاریخ تحویل + LAN IP)
   →  reports/Mobinnet-melal-from-company.xlsx   (ملاک: هر نقطه با وضعیت واقعی)

گام ۲: مقایسهٔ ملاک با NOC
   data/Mobinne/mobinnet-noc.xlsx
   →  reports/NOC-Mobinnet.xlsx    (فقط سه لیست: حذف / ویرایش / افزودن)
   →  reports/NOC-مبین‌نت.xlsx
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobinnet_core as M
import mobinnet_match as MM
import mobinnet_nocmatch as NM

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / "reports"
OUT_MASTER = ROOT / "data" / "Mobinne" / "mobinnet-melal-from-company.xlsx"
OUT_MASTER_REP = OUTDIR / "Mobinnet-melal-from-company.xlsx"
OUT_FA = OUTDIR / "NOC-Mobinnet-Simple.xlsx"
OUT_EN = OUTDIR / "NOC-Mobinnet-Simple.xlsx"
OUT_CSV = OUTDIR / "csv-noc-mobinnet"

# ═════════════════════════════════════════════════════════════════════════════
# استایل (همان زبان بصری گزارش آسیاتک)
# ═════════════════════════════════════════════════════════════════════════════
RTL = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2)
THIN = Side(style="thin", color="C9D1D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FONT = Font(name="Tahoma", size=11, bold=True, color="FFFFFF")
BODY = Font(name="Tahoma", size=10)
TITLE_FONT = Font(name="Tahoma", size=16, bold=True, color="1F3864")

C_ADD = "2E7D32"
C_DEL = "C62828"
C_EDT = "E65100"
C_HDR = "1F3864"


def write_sheet(wb, name, headers, rows, widths, color, title, big_num, subtitle):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    c = ws.cell(1, 1, title)
    c.font = TITLE_FONT
    c.alignment = Alignment(horizontal="right", vertical="center", readingOrder=2)
    ws.row_dimensions[1].height = 34

    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=len(headers))
    n = ws.cell(2, 1, big_num)
    n.font = Font(name="Tahoma", size=30, bold=True, color=color)
    n.alignment = CENTER
    s = ws.cell(2, 2, subtitle)
    s.font = Font(name="Tahoma", size=11, color="555555")
    s.alignment = Alignment(horizontal="right", vertical="center",
                            readingOrder=2, wrap_text=True)
    ws.row_dimensions[2].height = 46

    ws.row_dimensions[3].height = 8
    hr = 4
    for j, h in enumerate(headers, 1):
        cc = ws.cell(hr, j, h)
        cc.fill = PatternFill("solid", fgColor=color)
        cc.font = HDR_FONT
        cc.alignment = CENTER
        cc.border = BORDER
    ws.row_dimensions[hr].height = 32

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
    ws.auto_filter.ref = (f"A{hr}:{get_column_letter(len(headers))}"
                          f"{hr + max(len(rows), 1)}")
    return ws


# ═════════════════════════════════════════════════════════════════════════════
# گام ۱ — فایل ملاک
# ═════════════════════════════════════════════════════════════════════════════
COLOR_HEAD = PatternFill("solid", fgColor="1F3864")
COLOR_TOTAL = PatternFill("solid", fgColor="FFFFFF00")
C_SECTION = PatternFill("solid", fgColor="DEEAF6")


def write_master(points) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "شبکه مبین نت"
    ws.sheet_view.rightToLeft = True

    headers = ["ردیف", "وضعیت", "بخش", "استان", "شهر", "نام دستگاه (لاتین)",
               "نام نقطه (فارسی)", "نوع کاربری", "IP", "پهنای باند",
               "تاریخ نصب", "تاریخ جمع‌آوری", "هزینه ماهیانه", "منبع",
               "ردیف در فایل ما", "ردیف در فایل شرکت", "نام در فایل شرکت",
               "نام شعبه", "کد شعبه", "WAN IP", "Mac-Address", "آدرس"]
    widths = [7, 13, 15, 16, 16, 44, 32, 12, 20, 13, 12, 13, 14, 15, 15, 11,
              38, 26, 16, 16, 15, 50]

    for j, h in enumerate(headers, 1):
        c = ws.cell(1, j, h)
        c.fill = COLOR_HEAD
        c.font = HDR_FONT
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[1].height = 30

    order = {"خودپرداز": 1, "دورکاری": 2, "لینک پرظرفیت": 3, "اینترنت": 4,
             "سایر": 5, "جمع‌آوری": 9}
    pts = sorted(points, key=lambda p: (
        0 if p.status == "ACTIVE" else 1,
        order.get(p.section, 5), p.province, p.city, p.name.lower()))

    r = 2
    for i, p in enumerate(pts, 1):
        vals = [
            i, p.status_fa, p.section, p.province, p.city, p.name, p.fa,
            p.service, p.ip, p.bandwidth, p.install_date, p.collect_date,
            p.cost, p.src_fa, p.ours_rows_fa, p.company_rows_fa, p.company_sid,
            p.company_branch, getattr(p, "company_code", ""),
            getattr(p, "company_wan", ""), getattr(p, "company_mac", ""),
            getattr(p, "company_addr", ""),
        ]
        for j, v in enumerate(vals, 1):
            c = ws.cell(r, j, v)
            c.font = BODY
            c.alignment = RTL if j in (3, 4, 5, 6, 7, 8, 9, 17, 18, 19, 20,
                                       21, 22) else CENTER
            c.border = BORDER
            c.number_format = "@"
            if p.status == "COLLECTED":
                c.fill = PatternFill("solid", fgColor="FBE4E4")
        ws.row_dimensions[r].height = 19
        r += 1

    total_row = r + 1
    ws.cell(total_row, 1, "مجموع:")
    ws.cell(total_row, 1).font = Font(name="Tahoma", size=11, bold=True)
    ws.cell(total_row, 1).alignment = CENTER
    ws.merge_cells(start_row=total_row, start_column=1,
                   end_row=total_row, end_column=3)
    ws.cell(total_row, 1).fill = COLOR_TOTAL
    ws.cell(total_row, 4, f"کل: {len(pts)}   |   "
                          f"فعال: {sum(1 for p in pts if p.status == 'ACTIVE')}   |   "
                          f"جمع‌آوری‌شده: {sum(1 for p in pts if p.status != 'ACTIVE')}")
    ws.cell(total_row, 4).font = Font(name="Tahoma", size=11, bold=True)
    ws.cell(total_row, 4).fill = COLOR_TOTAL
    ws.cell(total_row, 4).alignment = RTL

    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{r - 1}"

    # ── جمع‌آوری‌شده‌ها ──
    ws2 = wb.create_sheet("جمع‌آوری‌شده")
    ws2.sheet_view.rightToLeft = True
    h2 = ["ردیف", "استان", "شهر", "نام دستگاه", "نام نقطه", "تاریخ جمع‌آوری",
          "منبع", "ردیف در فایل ما", "ردیف در فایل شرکت"]
    for j, h in enumerate(h2, 1):
        c = ws2.cell(1, j, h)
        c.fill = COLOR_HEAD
        c.font = HDR_FONT
        c.alignment = CENTER
        c.border = BORDER
    coll = [p for p in pts if p.status == "COLLECTED"]
    for i, p in enumerate(coll, 1):
        vals = [i, p.province, p.city, p.name, p.fa, p.collect_date,
                p.src_fa, p.ours_rows_fa, p.company_rows_fa]
        for j, v in enumerate(vals, 1):
            c = ws2.cell(i + 1, j, v)
            c.font = BODY
            c.alignment = RTL
            c.border = BORDER
            c.number_format = "@"
    for j, w in enumerate([7, 16, 16, 44, 32, 14, 15, 16, 12], 1):
        ws2.column_dimensions[get_column_letter(j)].width = w
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:{get_column_letter(len(h2))}{max(len(coll), 1)}"

    OUT_MASTER.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_MASTER)
    OUT_MASTER_REP.parent.mkdir(parents=True, exist_ok=True)
    OUT_MASTER_REP.write_bytes(OUT_MASTER.read_bytes())


# ═════════════════════════════════════════════════════════════════════════════
# گام ۲ — لیست‌های NOC
# ═════════════════════════════════════════════════════════════════════════════


def _core(s: str) -> str:
    """نام بدون فاصله/نقطه/پیشوند — برای تشخیص «فقط ظاهری»."""
    t = M.name_key(s)
    t = t.replace("melal", "").replace("mellal", "")
    return re.sub(r"[^a-z0-9آ-ی]", "", t)


def build_lists():
    points, ours, comp, stats = MM.build_master()
    noc, per_sheet = M.load_noc()
    groups = NM.group_noc(noc)
    gmap = {g.gid: g for g in groups}
    pairs = NM.match(points, groups)

    city_area = NM.learn_city_area(noc, points)
    region_area = NM.learn_region_area(noc, city_area)

    matched_p = {p.point_index for p in pairs}
    matched_g = {p.gid for p in pairs}

    # ── ➖ حذف: در NOC هست، در ملاک فعال نیست ──
    deletions = []
    for g in groups:
        if g.gid in matched_g:
            continue
        rep = g.primary
        area, how = NM.area_of_noc(rep, city_area, region_area)
        deletions.append({
            "area": area, "how": how, "name": rep.raw, "where": g.where,
            "n": len(g.rows), "city": g.city or "", "kind": g.kind or "",
            "keys": ", ".join(sorted(g.sig)[:3]),
        })

    # ── ✏️ ویرایش ──
    edits = []
    for pa in pairs:
        p = points[pa.point_index]
        g = gmap[pa.gid]
        rep = g.primary
        if rep.body.strip().lower() == p.name.strip().lower():
            continue
        area, how = NM.area_of_noc(rep, city_area, region_area)
        kind = "ظاهری" if _core(rep.body) == _core(p.name) else "اصلاح نام"
        edits.append({
            "area": area, "how": how, "score": pa.score, "kind": kind,
            "old": rep.raw, "new": p.name, "fa": p.fa,
            "province": p.province, "city": p.city, "ip": p.ip,
            "where": g.where,
        })

    # ── ➕ افزودن ──
    adds = []
    for i, p in enumerate(points):
        if p.status != "ACTIVE" or i in matched_p:
            continue
        adds.append({
            "area": NM.point_area(p), "province": p.province, "city": p.city,
            "name": p.name, "fa": p.fa, "ip": p.ip, "section": p.section,
            "src": p.src_fa, "install": p.install_date,
        })

    d_sort = sorted(deletions, key=lambda d: (d["area"], d["name"].lower()))
    e_sort = sorted(edits, key=lambda e: (e["kind"] != "اصلاح نام", e["area"],
                                          e["province"], e["new"].lower()))
    a_sort = sorted(adds, key=lambda a: (a["area"], a["province"], a["city"],
                                         a["name"].lower()))
    return dict(points=points, groups=groups, pairs=pairs, noc=noc,
                per_sheet=per_sheet, deletions=d_sort, edits=e_sort, adds=a_sort,
                stats=stats, city_area=city_area, region_area=region_area)


def write_report(data) -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)
    deletions = data["deletions"]
    edits = data["edits"]
    adds = data["adds"]
    points = data["points"]

    del_area = Counter(d["area"] for d in deletions)
    edt_area = Counter(e["area"] for e in edits)
    add_area = Counter(a["area"] for a in adds)

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ── راهنما ──
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 78

    ws.merge_cells("B2:C2")
    c = ws["B2"]
    c.value = "کارهای NOC — مبین‌نت"
    c.font = Font(name="Tahoma", size=20, bold=True, color="1F3864")
    c.alignment = Alignment(horizontal="right", readingOrder=2)
    ws.row_dimensions[2].height = 34

    cards = [
        ("➖  حذف", len(deletions), C_DEL,
         "اینها در NOC هستند ولی در فایل ملاک فعال نیستند (جمع‌آوری شده‌اند). پاک شوند."),
        ("✏️  ویرایش", len(edits), C_EDT,
         "همان نقطه است ولی نامش در NOC غلط/ناقص است. ستون «نام درست» جایش بنشیند."),
        ("➕  افزودن", len(adds), C_ADD,
         "مشتری فعال است ولی در NOC هیچ ردیفی ندارد. اضافه شود."),
    ]
    r = 4
    for label, num, color, desc in cards:
        ws.cell(r, 2, label).font = Font(name="Tahoma", size=13, bold=True, color=color)
        ws.cell(r, 2).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.cell(r, 2).border = BORDER
        ws.cell(r, 3, desc).font = Font(name="Tahoma", size=10)
        ws.cell(r, 3).alignment = Alignment(horizontal="right", readingOrder=2,
                                            wrap_text=True)
        ws.cell(r, 3).border = BORDER
        ws.row_dimensions[r].height = 34

        key = "➖" if label.startswith("➖") else ("✏️" if label.startswith("✏️") else "➕")
        cnt = del_area if key == "➖" else (edt_area if key == "✏️" else add_area)
        ws.cell(r + 1, 2, num).font = Font(name="Tahoma", size=26, bold=True, color=color)
        ws.cell(r + 1, 2).alignment = CENTER
        ws.cell(r + 1, 2).fill = PatternFill("solid", fgColor="F2F5F9")
        ws.cell(r + 1, 3,
                f"Area 1: {cnt.get('Area 1', 0)}   |   Area 2: {cnt.get('Area 2', 0)}   |   "
                f"Area 3: {cnt.get('Area 3', 0)}   |   Area 4: {cnt.get('Area 4', 0)}   |   "
                f"بدون منطقه: {cnt.get('بدون منطقه', 0)}"
                ).font = Font(name="Tahoma", size=9, color="666666")
        ws.cell(r + 1, 3).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.row_dimensions[r + 1].height = 30
        r += 3

    stats = data["stats"]
    notes = [
        ("ملاک", "فایل Mobinnet-melal-from-company.xlsx — از فایل ما + excel-file (1).xlsx"),
        ("وضعیت", "فایل شرکت (excel-file (1).xlsx) هیچ ردیفی را جمع‌آوری‌شده علامت "
                  "نزده — هر ۱۱۳۱ ردیف «فعال» است. پس جمع‌آوری‌شده‌ها فقط از شیت "
                  "«جمع‌آوری» خودمان می‌آید و ۳۴۹ نقطه می‌ماند."),
        ("استان", "در فایل ما ۱۱۶ نقطه ستون استانشان غلط بود (مثلاً «تهران» با شهر "
                  "«Zahedan»). استانِ درست از روی شهر و با رأی فایل شرکت اصلاح شد."),
        ("تعداد", f"ملاک: {stats['total']} نقطه — فعال {stats['active']} / "
                  f"جمع‌آوری‌شده {stats['collected']}   "
                  f"(فایل ما: {stats['ours_net']} شبکه + {stats['ours_col']} جمع‌آوری، "
                  f"فایل شرکت: {stats['company']} ردیف که {stats['company_matched']} تای آن "
                  f"با فایل ما یکی شد و {stats['company_only']} نقطهٔ تازه اضافه کرد)"),
        ("NOC", f"{len(data['noc'])} ردیف در ۴ شیت. هر شیت خودش یک منطقه است: "
                "Sheet1=Area 1، Sheet2=Area 2، Sheet3=Area 3، Sheet4=Area 4 "
                "(با شاهد شهر تأیید شد)."),
        ("مناطق", "Area 1: خراسان رضوی/جنوبی/شمالی، گلستان، سیستان و بلوچستان — "
                  "Area 2: تهران"),
        ("", "Area 3: خوزستان، اردبیل، آذربایجان شرقی/غربی، کرمانشاه، ایلام، کردستان، "
             "همدان، مرکزی، لرستان، قم، قزوین، زنجان، البرز"),
        ("", "Area 4: اصفهان، چهارمحال، یزد، کرمان، هرمزگان، فارس، بوشهر، "
             "کهگیلویه، سمنان، مازندران، گیلان"),
        ("نکته", "NOC خودش ردیف تکراری دارد (۴۷ نام دو/سه‌بار آمده). در ستون "
                 "«کجاست» همهٔ ردیف‌های همان نقطه آمده و «تعداد» را ببینید."),
        ("نکته", "NOC در بالای هر شیت یک بلوک «کددار» (A-xxx-nn) دارد و در ادامه "
                 "لیست قدیمی بدون کد. هر دو با هم مقایسه شده‌اند."),
        ("تطبیق", f"{len(data['pairs'])} نقطه از {len(data['groups'])} نقطهٔ NOC با فایل ملاک "
                  f"یکی شد ({len(data['pairs']) / len(data['groups']) * 100:.0f}%). "
                  f"بقیه حذف می‌شوند یا نقطهٔ تازه‌اند که اضافه می‌شوند."),
        ("ایمنی", "هیچ نقطه‌ای فقط به‌خاطر یک واژهٔ عمومی (شهر/مترو/فروشگاه/مسجد) جفت نشد؛ "
                  "اگر نوع مکان دو نام با هم نسازد، جفت رد می‌شود."),
    ]
    r += 1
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
        ws.row_dimensions[r].height = 30
        r += 1

    write_sheet(
        wb, "۱ حذف",
        ["منطقه", "نام در NOC", "نوع", "شهر", "کلمات کلیدی نام", "کجاست (شیت:ردیف)", "تعداد"],
        [[d["area"], d["name"], d["kind"], d["city"], d["keys"], d["where"], d["n"]]
         for d in deletions],
        widths=[11, 50, 10, 14, 20, 30, 8], color=C_DEL,
        title="اینها را حذف کنید",
        big_num=len(deletions),
        subtitle="در NOC هستند ولی در فایل ملاک (مبین‌نت) فعال نیستند — جمع‌آوری شده‌اند.",
    )

    write_sheet(
        wb, "۲ ویرایش",
        ["منطقه", "نام فعلی در NOC", "نام درست (جایگزین شود)", "نوع", "نام فارسی",
         "استان", "شهر", "IP", "اطمینان", "کجاست"],
        [[e["area"], e["old"], e["new"], e["kind"], e["fa"], e["province"],
          e["city"], e["ip"], f"{e['score'] * 100:.0f}%", e["where"]]
         for e in edits],
        widths=[10, 40, 42, 11, 28, 14, 13, 16, 8, 15], color=C_EDT,
        title="اینها را ویرایش کنید (نام درست را جای نام فعلی بگذارید)",
        big_num=len(edits),
        subtitle="همان نقطه است، ولی نامش در NOC غلط/ناقص ثبت شده. "
                 "«اصلاح نام» = املای غلط، «ظاهری» = فقط فاصله/نقطه/پیشوند.",
    )

    write_sheet(
        wb, "۳ افزودن",
        ["منطقه", "استان", "شهر", "بخش", "نام نقطه (لاتین)", "نام نقطه (فارسی)",
         "IP", "منبع", "تاریخ نصب"],
        [[a["area"], a["province"], a["city"], a["section"], a["name"], a["fa"],
          a["ip"], a["src"], a["install"]] for a in adds],
        widths=[11, 16, 15, 13, 46, 32, 17, 16, 12], color=C_ADD,
        title="اینها را اضافه کنید",
        big_num=len(adds),
        subtitle="مشتری فعال مبین‌نت هستند ولی در NOC هیچ ردیفی ندارند.",
    )

    wb.save(OUT_FA)
    OUT_EN.write_bytes(OUT_FA.read_bytes())

    def dump(fn, headers, rows):
        with open(OUT_CSV / fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)

    dump("delete.csv", ["area", "name_in_noc", "city", "where", "count"],
         [[d["area"], d["name"], d["city"], d["where"], d["n"]] for d in deletions])
    dump("edit.csv", ["area", "current_name", "correct_name", "fa", "province",
                      "city", "ip", "confidence", "where"],
         [[e["area"], e["old"], e["new"], e["fa"], e["province"], e["city"],
           e["ip"], f"{e['score']:.2f}", e["where"]] for e in edits])
    dump("add.csv", ["area", "province", "city", "section", "name", "fa", "ip"],
         [[a["area"], a["province"], a["city"], a["section"], a["name"], a["fa"],
           a["ip"]] for a in adds])

    print("═" * 66)
    print(f"  ➖ حذف     : {len(deletions):>3}   {dict(del_area)}")
    print(f"  ✏️  ویرایش : {len(edits):>3}   {dict(edt_area)}")
    print(f"  ➕ افزودن  : {len(adds):>3}   {dict(add_area)}")
    print(f"→ {OUT_FA}")
    print(f"→ {OUT_MASTER}")
    print("═" * 66)


def main() -> None:
    data = build_lists()
    write_master(data["points"])
    write_report(data)


if __name__ == "__main__":
    main()
