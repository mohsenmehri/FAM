#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
فاز B — گزارش NOC مبین‌نت (دقیقاً مثل آسیاتک)
==============================================

  ملاک = data/Mobinne/mobinnet-melal-from-company.xlsx  (خروجی فاز A — ۱۱۳۱ نقطه)
  NOC  = data/Mobinne/mobinnet-noc.xlsx                (۱۱۶۵ ردیف، ۴ شیت = ۴ Area)

سه فهرست، همان سه فهرست آسیاتک:
  ➕ افزودن : در ملاک هست، در NOC نیست   → به مانیتورینگ اضافه شود
  ➖ حذف    : در NOC هست، در ملاک نیست   → از مانیتورینگ پاک شود
  ✏️ ویرایش : در هر دو هست ولی نام/منطقه فرق دارد → اصلاح شود

خروجی:
  data/Mobinne/NOC-Mobinnet-Report-1405-09-10.xlsx
  data/Mobinne/NOC-Mobinnet-Simple.xlsx
  data/Mobinne/csv-noc-mobinnet/*.csv
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobinnet_core as M
import mobinnet_match as MM

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "Mobinne"
MASTER = D / "mobinnet-melal-from-company.xlsx"
NOC = D / "mobinnet-noc.xlsx"
STAMP = "1405-09-10"
OUT_XLSX = D / f"NOC-Mobinnet-Report-{STAMP}.xlsx"
OUT_SIMPLE = D / "NOC-Mobinnet-Simple.xlsx"
OUT_CSV = D / "csv-noc-mobinnet"

# ─────────────────────────────────────────────────────────────────────────────
RTL = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2)
THIN = Side(style="thin", color="D6DCE4")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(name="Tahoma", size=9, bold=True, color="FFFFFF")
BODY = Font(name="Tahoma", size=9)
TITLE = Font(name="Tahoma", size=13, bold=True, color="1F3864")
SUB = Font(name="Tahoma", size=9, italic=True, color="555555")
BIG = Font(name="Tahoma", size=10, bold=True)

FILL = {
    "ADD": PatternFill("solid", fgColor="E8F5E3"),
    "DEL": PatternFill("solid", fgColor="FBE4E4"),
    "EDT": PatternFill("solid", fgColor="FFF6DA"),
}
AREA_FILL = {
    "Area 1": PatternFill("solid", fgColor="DEEAF6"),
    "Area 2": PatternFill("solid", fgColor="E2EFDA"),
    "Area 3": PatternFill("solid", fgColor="FFF2CC"),
    "Area 4": PatternFill("solid", fgColor="FCE4D6"),
}
AREAS = ["Area 1", "Area 2", "Area 3", "Area 4"]


def sheet(wb, name, headers, rows, widths, title=None, subtitle=None,
          fill=None, area_col=0, freeze="A4"):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True
    r = 1
    if title:
        ws.cell(1, 1, title).font = TITLE
        ws.cell(1, 1).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.merge_cells(start_row=1, start_column=1, end_row=1,
                       end_column=max(len(headers), 2))
        r = 2
    if subtitle:
        c = ws.cell(r, 1, subtitle)
        c.font = SUB
        c.alignment = Alignment(horizontal="right", readingOrder=2, wrap_text=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r,
                       end_column=max(len(headers), 2))
        ws.row_dimensions[r].height = 26
        r += 1
    hr = r
    for j, h in enumerate(headers, 1):
        c = ws.cell(hr, j, h)
        c.fill, c.font, c.alignment, c.border = HDR_FILL, HDR_FONT, CENTER, BORDER
    ws.row_dimensions[hr].height = 32
    for i, row in enumerate(rows):
        rr = hr + 1 + i
        for j, v in enumerate(row, 1):
            c = ws.cell(rr, j, v)
            c.font, c.alignment, c.border = BODY, RTL, BORDER
        if fill:
            for j in range(1, len(headers) + 1):
                ws.cell(rr, j).fill = fill
        if area_col is not None and row[area_col] in AREA_FILL:
            ws.cell(rr, 1).fill = AREA_FILL[row[area_col]]
        ws.row_dimensions[rr].height = 17
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = freeze
    ws.auto_filter.ref = (f"A{hr}:{get_column_letter(len(headers))}"
                          f"{hr + max(len(rows), 1)}")
    return ws


# ─────────────────────────────────────────────────────────────────────────────
def load_points() -> list[MM.Point]:
    wb = openpyxl.load_workbook(str(MASTER), data_only=True)
    ws = wb[M_SHEET]
    pts: list[MM.Point] = []
    for r in range(1, ws.max_row + 1):
        if not isinstance(ws.cell(r, 1).value, int):
            continue
        v = [ws.cell(r, c).value for c in range(1, 17)]
        pts.append(MM.Point(
            name=M.ns(v[4]), fa=M.ns(v[12]), prov=M.ns(v[1]), city=M.ns(v[2]),
            wan=M.ns(v[8]), lan=M.ns(v[10]), kind=M.ns(v[11]),
            date=M.ns(v[3]), row=r,
        ))
    wb.close()
    return pts


def load_noc() -> list[MM.NocRow]:
    wb = openpyxl.load_workbook(str(NOC), data_only=True)
    out: list[MM.NocRow] = []
    for w in wb.worksheets:
        for r in range(1, w.max_row + 1):
            v = M.ns(w.cell(r, 1).value)
            if not v or v.lower() == "host":
                continue
            body, city, reg, kind = MM.split_noc(v)
            if not body:
                continue
            out.append(MM.NocRow(sheet=w.title, row=r, raw=v, body=body,
                                 city=city, area_code=reg, kind=kind))
    wb.close()
    return out


M_SHEET = "شبکه مبین نت 2"


# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    D.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)

    pts = load_points()
    noc = load_noc()
    groups = MM.group_noc(noc)
    pairs = MM.match(pts, groups)

    gid2g = {g.gid: g for g in groups}
    matched_p = {p.point_index for p in pairs}
    matched_g = {p.gid for p in pairs}
    city_area = MM.learn_city_area(noc, pts)

    accepted = [p for p in pairs if p.score >= MM.TH_ACCEPT]
    review = [p for p in pairs if MM.TH_REVIEW <= p.score < MM.TH_ACCEPT]

    # ➕ افزودن
    to_add = [p for i, p in enumerate(pts) if i not in matched_p]
    to_add.sort(key=lambda p: (MM.point_area(p), p.prov, p.city, p.name))

    # ➖ حذف
    to_del = []
    for g in groups:
        if g.gid in matched_g:
            continue
        area, ev = MM.noc_area(g, city_area)
        to_del.append({"area": area, "name": g.primary.raw, "where": g.where,
                       "count": len(g.rows), "city": g.city, "kind": g.kind,
                       "ev": ev})
    to_del.sort(key=lambda d: (d["area"], d["name"]))

    # ✏️ ویرایش
    to_edit = []
    for p in accepted:
        g = gid2g[p.gid]
        m = pts[p.point_index]
        name_diff = M.flat_key(g.body) != m.flat and len(m.flat) > 3
        area_diff = MM.noc_area(g, city_area)[0] != MM.point_area(m)
        code_missing = bool(m.cod) and not (g.cod & m.cod)
        if name_diff or area_diff or code_missing:
            to_edit.append((g, m, p.score, p.how, name_diff, area_diff, code_missing))
    to_edit.sort(key=lambda x: (MM.point_area(x[1]), x[0].primary.sheet, x[0].primary.row))

    add_by = Counter(MM.point_area(p) for p in to_add)
    del_by = Counter(d["area"] for d in to_del)
    stat = dict(master=len(pts), noc=len(noc), groups=len(groups),
                matched=len(pairs), accepted=len(accepted), add=len(to_add),
                dele=len(to_del), del_rows=sum(d["count"] for d in to_del),
                edit=len(to_edit), review=len(review))

    # ═════ ساخت فایل ═════
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ۰) راهنما
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 95
    ws.merge_cells("B1:C1")
    ws["B1"] = "گزارش عملیاتی NOC مبین‌نت — افزودن / حذف / ویرایش"
    ws["B1"].font = Font(name="Tahoma", size=15, bold=True, color="1F3864")
    ws["B1"].alignment = Alignment(horizontal="right", readingOrder=2)
    ws.row_dimensions[1].height = 30

    guide = [
        ("موضوع", "توضیح"),
        ("ملاک (منبع حقیقت)",
         f"mobinnet-melal-from-company.xlsx — {stat['master']} نقطه (خروجی فاز A)"),
        ("وضعیت فعلی",
         f"mobinnet-noc.xlsx — {stat['noc']} ردیف در ۴ شیت "
         f"({stat['groups']} نقطهٔ یکتا)"),
        ("", ""),
        ("خلاصهٔ اقدامات",
         f"افزودن {stat['add']} نقطه  •  حذف {stat['dele']} ردیف  •  "
         f"ویرایش {stat['edit']} ردیف"),
        ("", ""),
        ("شیت‌های اقدام", "۱) افزودن   ۲) حذف   ۳) ویرایش   ۴) نیازمند بازبینی"),
        ("", ""),
        ("ساختار نام در NOC",
         "A-<کد منطقه>-<کد نقطه>-<نام>--<شهر>-<ATM|Cashless>. "
         "NOC واژه‌ها را به هم می‌چسباند (Amlakfayazi) و نام را کوتاه می‌کند."),
        ("شیت‌ها = Areaها", "Sheet1→Area 1  •  Sheet2→Area 2  •  "
                            "Sheet3→Area 3  •  Sheet4→Area 4"),
        ("تکرار در NOC",
         f"{stat['noc']} ردیف → {stat['groups']} نقطهٔ یکتا. در «حذف» فقط یک "
         "ردیف گزارش شده تا یک نقطهٔ واقعی دو بار پاک نشود."),
        ("", ""),
        ("روش تطبیق",
         "۱) کد نقطهٔ مشترک  ۲) نام یکسان  ۳) تشابه کل رشته  ۴) زیررشته  "
         "۵) واژه‌های کلیدی  ۶) املای نزدیک  ۷) پاس فازی با نگهبان LCS"),
        ("وتوها",
         "شمارهٔ کوتاه متفاوت  •  بلوک/فاز متفاوت  •  تناقض نوع مکان  •  شهر متفاوت"),
        ("آستانه‌ها",
         f"≥ {MM.TH_ACCEPT}: تطبیق قطعی  |  {MM.TH_REVIEW}–{MM.TH_ACCEPT}: "
         f"نیازمند بازبینی  |  < {MM.TH_REVIEW}: بدون تطبیق"),
        ("", ""),
        ("ستون «دستور»", "هر شیت یک ستون دستور دارد — همان را به NOC بدهید."),
        ("بازسازی", "python3 tools/build_mobinnet_format.py  &&  "
                    "python3 tools/mobinnet_noc_report.py"),
    ]
    for i, (k, v) in enumerate(guide, start=3):
        if k == "موضوع":
            for j, h in enumerate((k, v), start=2):
                c = ws.cell(i, j, h)
                c.fill, c.font, c.alignment, c.border = HDR_FILL, HDR_FONT, CENTER, BORDER
            continue
        b = ws.cell(i, 2, k)
        b.font = Font(name="Tahoma", size=9, bold=True, color="1F3864")
        b.alignment, b.border = RTL, BORDER
        c = ws.cell(i, 3, v)
        c.font, c.alignment, c.border = BODY, RTL, BORDER
        ws.row_dimensions[i].height = max(16, 15 * (1 + len(v) // 92))

    # ۱) خلاصه
    ws = wb.create_sheet("خلاصه")
    ws.sheet_view.rightToLeft = True
    ws.merge_cells("A1:G1")
    ws["A1"] = "خلاصهٔ اقدامات برای NOC مبین‌نت"
    ws["A1"].font = TITLE
    ws["A1"].alignment = Alignment(horizontal="right", readingOrder=2)
    head = ["اقدام", "تعداد", "Area 1", "Area 2", "Area 3", "Area 4", "توضیح"]
    for j, h in enumerate(head, 1):
        c = ws.cell(2, j, h)
        c.fill, c.font, c.alignment, c.border = HDR_FILL, HDR_FONT, CENTER, BORDER

    def erow(a):
        return sum(1 for e in to_edit if MM.point_area(e[1]) == a)

    rows = [
        ("افزودن نقطهٔ جدید", stat["add"], *[add_by.get(a, 0) for a in AREAS],
         "نقاط فعال مبین‌نت که در NOC مانیتور نمی‌شوند"),
        ("حذف ردیف", stat["dele"], *[del_by.get(a, 0) for a in AREAS],
         "در فایل شرکت مبین‌نت وجود ندارند (جمع‌آوری/حذف شده)"),
        ("ویرایش ردیف", stat["edit"], *[erow(a) for a in AREAS],
         "نام ناقص/فشرده است یا کد نقطه جا افتاده"),
        ("", "", "", "", "", "", ""),
        ("تطبیق قطعی (بدون اقدام)", stat["accepted"], "", "", "", "",
         "نام و منطقه درست است"),
        ("نیازمند بازبینی", stat["review"], "", "", "", "",
         "تطبیق مشکوک — خودتان نگاه کنید"),
        ("", "", "", "", "", "", ""),
        ("کل ردیف‌های NOC", stat["noc"], "", "", "", "", "۴ شیت"),
        ("کل نقاط یکتای NOC", stat["groups"], "", "", "", "", "بعد از گروه‌بندی"),
        ("کل نقاط ملاک", stat["master"], "", "", "", "", "خروجی فاز A"),
    ]
    for i, row in enumerate(rows, start=3):
        for j, v in enumerate(row, 1):
            c = ws.cell(i, j, v)
            c.font = Font(name="Tahoma", size=9, bold=(j == 1 and v != ""))
            c.alignment = CENTER if 2 <= j <= 6 else RTL
            c.border = BORDER
        key = {"افزودن نقطهٔ جدید": "ADD", "حذف ردیف": "DEL",
               "ویرایش ردیف": "EDT"}.get(row[0])
        if key:
            for j in range(1, 8):
                ws.cell(i, j).fill = FILL[key]
        ws.row_dimensions[i].height = 20
    for j, w in enumerate([30, 10, 9, 9, 9, 9, 56], 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = "A3"

    # ۲) افزودن
    add_rows = [[MM.point_area(p), p.prov, p.city, p.name, p.fa, p.wan,
                 p.kind, p.date, "اضافه شود"] for p in to_add]
    sheet(wb, "۱-افزودن",
          ["منطقه", "استان", "شهر", "نام نقطه", "نام فارسی", "WAN IP",
           "نوع کاربری", "تاریخ نصب", "دستور"],
          add_rows, widths=[10, 15, 14, 46, 26, 16, 13, 11, 11],
          title=f"افزودن {stat['add']} نقطهٔ جدید به مانیتورینگ",
          subtitle="این نقاط در فایل شرکت مبین‌نت فعال‌اند ولی در NOC ردیفی ندارند.",
          fill=FILL["ADD"])

    # ۳) حذف
    del_rows = [[d["area"], d["name"], d["where"], d["count"], d["city"] or "—",
                 d["kind"] or "—", d["ev"], "حذف شود"] for d in to_del]
    sheet(wb, "۲-حذف",
          ["منطقه", "نام فعلی در NOC", "کجاست (شیت:ردیف)", "تعداد تکرار",
           "شهر", "نوع", "شاهد منطقه", "دستور"],
          del_rows, widths=[10, 50, 30, 10, 14, 11, 13, 11],
          title=f"حذف {stat['dele']} ردیف از مانیتورینگ",
          subtitle="این نام‌ها در فایل شرکت مبین‌نت نیستند — نقطه جمع‌آوری شده "
                   "یا نام کاملاً عوض شده. قبل از حذف یک‌بار مرور کنید.",
          fill=FILL["DEL"])

    # ۴) ویرایش
    edit_rows = []
    for g, m, s, how, nd, ad, cm in to_edit:
        probs = []
        if nd:
            probs.append("نام ناقص/فشرده")
        if ad:
            probs.append("منطقه اشتباه")
        if cm:
            probs.append("کد نقطه جا افتاده")
        edit_rows.append([MM.point_area(m), g.primary.sheet, g.primary.row,
                          g.primary.raw, m.name, m.wan, m.prov, m.city,
                          f"{s:.2f}", "; ".join(probs), "اصلاح شود"])
    sheet(wb, "۳-ویرایش",
          ["منطقه", "شیت NOC", "ردیف", "نام فعلی در NOC", "نام درست (ملاک)",
           "WAN IP", "استان", "شهر", "امتیاز", "مشکل", "دستور"],
          edit_rows, widths=[10, 10, 7, 44, 42, 16, 14, 13, 8, 28, 11],
          title=f"ویرایش {stat['edit']} ردیف",
          subtitle="نام را با ستون «نام درست» جایگزین کنید و اگر منطقه اشتباه "
                   "است، ردیف را به شیت درست منتقل کنید.",
          fill=FILL["EDT"])

    # ۵) بازبینی
    rev_rows = [[MM.point_area(pts[p.point_index]), gid2g[p.gid].primary.sheet,
                 gid2g[p.gid].primary.row, gid2g[p.gid].primary.raw,
                 pts[p.point_index].name, f"{p.score:.2f}", p.how, "بررسی کنید"]
                for p in sorted(review, key=lambda x: -x.score)]
    sheet(wb, "۴-نیازمند بازبینی",
          ["منطقه", "شیت NOC", "ردیف", "نام در NOC", "نزدیک‌ترین نام در ملاک",
           "امتیاز", "دلیل", "دستور"],
          rev_rows, widths=[10, 10, 7, 44, 44, 8, 26, 13],
          title=f"{stat['review']} ردیف نیازمند بازبینی دستی",
          subtitle="تطبیق قطعی نیست؛ ممکن است همان نقطه باشد یا نباشد.")

    # ۶) نگاشت کامل
    full = []
    for p in sorted(accepted, key=lambda x: (MM.point_area(pts[x.point_index]),
                                             pts[x.point_index].prov)):
        m = pts[p.point_index]
        g = gid2g[p.gid]
        full.append([MM.point_area(m), g.primary.sheet, g.primary.row,
                     g.primary.raw, m.prov, m.city, m.name, m.wan,
                     f"{p.score:.2f}", p.how])
    sheet(wb, "۵-نگاشت کامل",
          ["منطقه", "شیت NOC", "ردیف", "نام در NOC", "استان", "شهر",
           "نام در ملاک", "WAN IP", "امتیاز", "دلیل"],
          full, widths=[10, 10, 7, 42, 15, 14, 42, 16, 8, 24],
          title=f"نگاشت کامل — {len(accepted)} تطبیق قطعی",
          subtitle="هر ردیف NOC به کدام نقطهٔ مبین‌نت وصل شد.")

    wb.save(OUT_XLSX)

    # CSV
    def dump(fn, hdr, data):
        with open(OUT_CSV / fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(hdr)
            w.writerows(data)

    dump("add.csv", ["area", "province", "city", "name", "fa", "wan", "kind",
                     "date", "action"], add_rows)
    dump("delete.csv", ["area", "current_name", "where", "occurrences", "city",
                        "kind", "area_evidence", "action"], del_rows)
    dump("edit.csv", ["area", "noc_sheet", "row", "current_name", "correct_name",
                      "wan", "province", "city", "score", "problems", "action"],
         edit_rows)
    dump("review.csv", ["area", "noc_sheet", "row", "noc_name", "candidate",
                        "score", "why", "action"], rev_rows)
    dump("full_map.csv", ["area", "noc_sheet", "row", "noc_name", "province",
                          "city", "master_name", "wan", "score", "why"], full)

    # نسخهٔ ساده — سه شیت
    wb2 = openpyxl.Workbook()
    wb2.remove(wb2.active)
    sheet(wb2, "۱-افزودن", ["منطقه", "استان", "شهر", "نام نقطه", "WAN IP", "دستور"],
          [[r[0], r[1], r[2], r[3], r[5], r[8]] for r in add_rows],
          widths=[10, 15, 14, 46, 16, 11],
          title=f"افزودن {stat['add']} نقطه", fill=FILL["ADD"])
    sheet(wb2, "۲-حذف", ["منطقه", "نام فعلی در NOC", "کجاست", "دستور"],
          [[r[0], r[1], r[2], r[7]] for r in del_rows],
          widths=[10, 50, 30, 11],
          title=f"حذف {stat['dele']} ردیف", fill=FILL["DEL"])
    sheet(wb2, "۳-ویرایش", ["منطقه", "نام فعلی در NOC", "نام درست", "WAN IP", "دستور"],
          [[r[0], r[3], r[4], r[5], r[10]] for r in edit_rows],
          widths=[10, 44, 42, 16, 11],
          title=f"ویرایش {stat['edit']} ردیف", fill=FILL["EDT"])
    wb2.save(OUT_SIMPLE)

    print("═" * 74)
    print(f"ملاک: {stat['master']} نقطه  |  NOC: {stat['noc']} ردیف "
          f"→ {stat['groups']} نقطهٔ یکتا (۴ شیت)")
    print(f"  ✅ تطبیق قطعی      : {stat['accepted']}")
    print(f"  ➕ افزودن          : {stat['add']}   {dict(add_by)}")
    print(f"  ➖ حذف             : {stat['dele']} نام یکتا "
          f"({stat['del_rows']} ردیف)   {dict(del_by)}")
    print(f"  ✏️  ویرایش          : {stat['edit']}")
    print(f"  ❓ نیازمند بازبینی  : {stat['review']}")
    print(f"→ {OUT_XLSX.name}")
    print(f"→ {OUT_SIMPLE.name}")
    print("═" * 74)


if __name__ == "__main__":
    main()
