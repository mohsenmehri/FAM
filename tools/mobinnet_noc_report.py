#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
فاز B — گزارش NOC برای مبین‌نت (دقیقاً مثل آسیاتک)
===================================================

  ملاک   = data/Mobinne/mobinnet-melal-from-company.xlsx   (خروجی فاز A — ۱۱۳۱ نقطه)
  NOC    = data/Mobinne/mobinnet-noc.xlsx                  (۱۱۶۵ ردیف، ۴ شیت = ۴ Area)

سه فهرست، همان سه فهرست آسیاتک:
  ➕ افزودن : در ملاک هست، در NOC نیست   → به مانیتورینگ اضافه شود
  ➖ حذف    : در NOC هست، در ملاک نیست   → از مانیتورینگ پاک شود
  ✏️ ویرایش : در هر دو هست ولی نام/منطقه فرق دارد → اصلاح شود

تفاوت مبین‌نت با آسیاتک:
  • نام‌های NOC بلند و ساختاری‌اند: A-<کد>-<کد نقطه>-<نام>--<شهر>-<نوع>
  • دفترچهٔ «نام گره» وجود ندارد؛ همهٔ ردیف‌ها مشتری‌اند.
  • NOC خودش ردیف تکراری دارد ⇒ با group_noc گروه می‌شود.

خروجی (کنار فایل‌های مبین‌نت، نه در reports/):
  data/Mobinne/NOC-Mobinnet-Report-<date>.xlsx
  data/Mobinne/NOC-Mobinnet-Simple.xlsx
  data/Mobinne/csv-noc-mobinnet/*.csv
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobinnet_core as M
import mobinnet_nocmatch as NM
import mobinnet_match as MM

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "data" / "Mobinne" / "mobinnet-melal-from-company.xlsx"
NOC = ROOT / "data" / "Mobinne" / "mobinnet-noc.xlsx"
OUTDIR = ROOT / "data" / "Mobinne"
OUT_CSV = OUTDIR / "csv-noc-mobinnet"
STAMP = "1405-09-10"
OUT_XLSX = OUTDIR / f"NOC-Mobinnet-Report-{STAMP}.xlsx"
OUT_EN = OUTDIR / "NOC-Mobinnet-Simple.xlsx"

TH_ACCEPT = 0.90
TH_REVIEW = 0.78

# ─────────────────────────────────────────────────────────────────────────────
# استایل (عیناً از گزارش آسیاتک)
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


def sheet(wb, name, headers, rows, widths, title=None, subtitle=None,
          fill=None, area_col=None, freeze="A4"):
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
        ws.row_dimensions[r].height = 28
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
        ws.row_dimensions[rr].height = 18
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = freeze
    ws.auto_filter.ref = (f"A{hr}:{get_column_letter(len(headers))}"
                          f"{hr + max(len(rows), 1)}")
    return ws


# ─────────────────────────────────────────────────────────────────────────────
def load_master() -> list[MM.Point]:
    """خروجی فاز A → نقاط ملاک (همان مدل Point که موتور تطبیق می‌خواهد)."""
    wb = openpyxl.load_workbook(str(MASTER), data_only=True)
    ws = wb[M.SHEET_NET]
    out: list[MM.Point] = []
    for r in range(2, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if not isinstance(a, int):
            continue
        v = [ws.cell(r, j).value for j in range(1, 18)]
        out.append(MM.Point(
            name=M.norm(v[4]), fa=M.norm(v[12]), province=M.norm(v[1]),
            city=M.norm(v[2]), ip=M.norm(v[8]), service=M.norm(v[11]),
            bandwidth=M.norm(v[6]), section="شبکه", status="ACTIVE",
            install_date=M.norm(v[3]), src="شرکت", ours_row=str(a),
        ))
    wb.close()
    return out


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)

    points = load_master()
    noc, per_sheet = M.load_noc()
    groups = NM.group_noc(noc)
    pairs = NM.match(points, groups)

    gid2g = {g.gid: g for g in groups}
    matched_p: set[int] = {p.point_index for p in pairs}
    matched_g: set[str] = {p.gid for p in pairs}

    city_area = NM.learn_city_area(noc, points)
    region_area = NM.learn_region_area(noc, city_area)

    accepted = [p for p in pairs if p.score >= TH_ACCEPT]
    review = [p for p in pairs if TH_REVIEW <= p.score < TH_ACCEPT]

    # ── ➕ افزودن: نقطه‌های ملاک بدون ردیف در NOC ──────────────────────────
    to_add = [p for i, p in enumerate(points) if i not in matched_p]
    to_add.sort(key=lambda p: (NM.point_area(p), p.province, p.city, p.name))

    # ── ➖ حذف: گروه‌های NOC بدون نقطهٔ ملاک ─────────────────────────────
    to_del = []
    for g in groups:
        if g.gid in matched_g:
            continue
        area, ev = NM.group_area(g, city_area, region_area)
        to_del.append({
            "area": area, "name": g.primary.raw, "where": g.where,
            "count": len(g.rows), "city": g.city, "kind": g.kind,
            "area_ev": ev,
        })
    to_del.sort(key=lambda d: (d["area"], d["name"]))

    # ── ✏️ ویرایش ─────────────────────────────────────────────────────────
    to_edit = []
    for p in accepted:
        g = gid2g[p.gid]
        m = points[p.point_index]
        name_diff = g.body.lower().replace(" ", "") != M.flat_key(m.name)
        area_diff = g.primary.sheet != "" and NM.area_of_noc(
            g.primary, city_area, region_area)[0] != NM.point_area(m)
        code_missing = bool(m.cod) and not (g.cod & m.cod)
        if name_diff or area_diff or code_missing:
            to_edit.append((g, m, p.score, p.how, name_diff, area_diff, code_missing))
    to_edit.sort(key=lambda x: (NM.point_area(x[1]), x[0].primary.sheet, x[0].primary.row))

    add_by_area = Counter(NM.point_area(p) for p in to_add)
    del_by_area = Counter(d["area"] for d in to_del)

    stat = dict(master=len(points), noc_rows=len(noc), noc_groups=len(groups),
                matched=len(pairs), add=len(to_add), del_=len(to_del),
                del_rows=sum(d["count"] for d in to_del), edit=len(to_edit),
                review=len(review))

    # ═════ ساخت فایل ═════
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ── ۰) راهنما ──
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 95
    ws.merge_cells("B1:C1")
    c = ws["B1"]
    c.value = "گزارش عملیاتی NOC مبین‌نت — افزودن / حذف / ویرایش"
    c.font = Font(name="Tahoma", size=15, bold=True, color="1F3864")
    c.alignment = Alignment(horizontal="right", readingOrder=2)
    ws.row_dimensions[1].height = 30

    guide = [
        ("موضوع", "توضیح"),
        ("ملاک (منبع حقیقت)",
         f"mobinnet-melal-from-company.xlsx — {stat['master']} نقطه (خروجی فاز A)"),
        ("وضعیت فعلی",
         f"mobinnet-noc.xlsx — {stat['noc_rows']} ردیف در {len(per_sheet)} شیت "
         f"({stat['noc_groups']} نقطهٔ یکتا)"),
        ("", ""),
        ("خلاصهٔ اقدامات",
         f"افزودن {stat['add']} نقطه  •  حذف {stat['del_']} ردیف  •  "
         f"ویرایش {stat['edit']} ردیف"),
        ("", ""),
        ("شیت‌های اقدام", "۱) افزودن   ۲) حذف   ۳) ویرایش   ۴) نیازمند بازبینی"),
        ("", ""),
        ("ساختار نام در NOC",
         "A-<کد منطقه>-<کد نقطه>-<نام>--<شهر>-<نوع>  —  نام‌ها فشرده و "
         "بعضاً بدون کد نقطه‌اند، پس تطبیق با واژه‌های کلیدی و کد نقطه انجام شد."),
        ("شیت‌ها = Areaها", "Sheet1→Area 1  •  Sheet2→Area 2  •  "
                            "Sheet3→Area 3  •  Sheet4→Area 4"),
        ("تکرار در NOC",
         f"{stat['noc_rows']} ردیف → {stat['noc_groups']} نقطهٔ یکتا. "
         "همان نقطه در چند شیت تکرار شده؛ در «حذف» فقط یک ردیف گزارش شده "
         "تا یک نقطهٔ واقعی دو بار پاک نشود."),
        ("", ""),
        ("روش تطبیق",
         "۱) کد نقطهٔ مشترک  ۲) واژه‌های کلیدی مشترک (بدون واژه‌های عمومی)  "
         "۳) املای نزدیک  ۴) شهر/منطقه به‌عنوان تعدیل‌کننده"),
        ("آستانه‌ها",
         f"≥ {TH_ACCEPT}: تطبیق قطعی  |  {TH_REVIEW}–{TH_ACCEPT}: نیازمند بازبینی  "
         f"|  < {TH_REVIEW}: بدون تطبیق"),
        ("", ""),
        ("ستون «دستور»", "هر شیت یک ستون دستور دارد: «اضافه شود» / «حذف شود» / "
                        "«اصلاح شود» — همان را به NOC بدهید."),
        ("بازسازی", "python3 tools/mobinnet_noc_report.py"),
    ]
    for i, (k, v) in enumerate(guide, start=3):
        if k == "موضوع":
            for j, h in enumerate((k, v), start=2):
                cc = ws.cell(i, j, h)
                cc.fill, cc.font, cc.alignment, cc.border = HDR_FILL, HDR_FONT, CENTER, BORDER
            continue
        b = ws.cell(i, 2, k)
        b.font = Font(name="Tahoma", size=9, bold=True, color="1F3864")
        b.alignment, b.border = RTL, BORDER
        cc = ws.cell(i, 3, v)
        cc.font, cc.alignment, cc.border = BODY, RTL, BORDER
        ws.row_dimensions[i].height = max(16, 15 * (1 + len(v) // 92))

    # ── ۱) خلاصه ──
    ws = wb.create_sheet("خلاصه")
    ws.sheet_view.rightToLeft = True
    ws.merge_cells("A1:F1")
    ws["A1"] = "خلاصهٔ اقدامات برای NOC مبین‌نت"
    ws["A1"].font = TITLE
    ws["A1"].alignment = Alignment(horizontal="right", readingOrder=2)
    head = ["اقدام", "تعداد", "Area 1", "Area 2", "Area 3", "Area 4", "توضیح"]
    for j, h in enumerate(head, 1):
        c = ws.cell(2, j, h)
        c.fill, c.font, c.alignment, c.border = HDR_FILL, HDR_FONT, CENTER, BORDER

    def erow(area):
        return sum(1 for e in to_edit if NM.point_area(e[1]) == area)

    rows = [
        ("افزودن نقطهٔ جدید", stat["add"],
         add_by_area.get("Area 1", 0), add_by_area.get("Area 2", 0),
         add_by_area.get("Area 3", 0), add_by_area.get("Area 4", 0),
         "نقاط فعال مبین‌نت که در NOC مانیتور نمی‌شوند"),
        ("حذف ردیف", stat["del_"],
         del_by_area.get("Area 1", 0), del_by_area.get("Area 2", 0),
         del_by_area.get("Area 3", 0), del_by_area.get("Area 4", 0),
         "در فایل شرکت مبین‌نت وجود ندارند (جمع‌آوری/حذف شده)"),
        ("ویرایش ردیف", stat["edit"],
         erow("Area 1"), erow("Area 2"), erow("Area 3"), erow("Area 4"),
         "نام ناقص/فشرده است یا کد نقطه جا افتاده"),
        ("", "", "", "", "", "", ""),
        ("تطبیق قطعی (بدون اقدام)", stat["matched"], "", "", "", "",
         "نام و منطقه درست است"),
        ("نیازمند بازبینی", stat["review"], "", "", "", "",
         "تطبیق مشکوک — خودتان نگاه کنید"),
        ("", "", "", "", "", "", ""),
        ("کل ردیف‌های NOC", stat["noc_rows"], "", "", "", "", f"{len(per_sheet)} شیت"),
        ("کل نقاط یکتای NOC", stat["noc_groups"], "", "", "", "", "بعد از گروه‌بندی تکرارها"),
        ("کل نقاط ملاک", stat["master"], "", "", "", "", "خروجی فاز A"),
    ]
    for i, row in enumerate(rows, start=3):
        for j, v in enumerate(row, 1):
            c = ws.cell(i, j, v)
            c.font = Font(name="Tahoma", size=9, bold=(j == 1 and v != ""))
            c.alignment = CENTER if 2 <= j <= 6 else RTL
            c.border = BORDER
        key = {"افزودن نقطهٔ جدید": "ADD", "حذف ردیف": "DEL", "ویرایش ردیف": "EDT"}.get(row[0])
        if key:
            for j in range(1, 8):
                ws.cell(i, j).fill = FILL[key]
        ws.row_dimensions[i].height = 20
    for j, w in enumerate([30, 10, 9, 9, 9, 9, 56], 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = "A3"

    # ── ۲) افزودن ──
    add_rows = [[NM.point_area(p), p.province, p.city, p.name, p.ip,
                 p.service, p.install_date, "اضافه شود"] for p in to_add]
    sheet(wb, "۱-افزودن",
          ["منطقه", "استان", "شهر", "نام نقطه (برای مانیتورینگ)", "WAN IP",
           "نوع کاربری", "تاریخ نصب", "دستور"],
          add_rows, widths=[10, 16, 15, 52, 17, 16, 12, 12],
          title=f"افزودن {stat['add']} نقطهٔ جدید به مانیتورینگ",
          subtitle="این نقاط در فایل شرکت مبین‌نت فعال‌اند ولی در NOC هیچ ردیفی ندارند.",
          fill=FILL["ADD"], area_col=0)

    # ── ۳) حذف ──
    del_rows = [[d["area"], d["name"], d["where"], d["count"], d["city"] or "—",
                 d["kind"] or "—", d["area_ev"], "حذف شود"] for d in to_del]
    sheet(wb, "۲-حذف",
          ["منطقه", "نام فعلی در NOC", "کجاست (شیت:ردیف)", "تعداد تکرار",
           "شهر", "نوع", "شاهد منطقه", "دستور"],
          del_rows, widths=[10, 52, 34, 10, 14, 12, 14, 12],
          title=f"حذف {stat['del_']} ردیف از مانیتورینگ",
          subtitle="این نام‌ها در فایل شرکت مبین‌نت وجود ندارند — نقطه جمع‌آوری "
                   "شده یا نام کاملاً عوض شده. قبل از حذف یک‌بار نگاه کنید.",
          fill=FILL["DEL"], area_col=0)

    # ── ۴) ویرایش ──
    edit_rows = []
    for g, m, s, how, name_diff, area_diff, code_missing in to_edit:
        probs = []
        if name_diff:
            probs.append("نام ناقص/فشرده")
        if area_diff:
            probs.append("منطقه اشتباه")
        if code_missing:
            probs.append("کد نقطه جا افتاده")
        edit_rows.append([NM.point_area(m), g.primary.sheet, g.primary.row,
                          g.primary.raw, m.name, m.ip, m.province, m.city,
                          f"{s:.2f}", "; ".join(probs), "اصلاح شود"])
    sheet(wb, "۳-ویرایش",
          ["منطقه", "شیت NOC", "ردیف", "نام فعلی در NOC", "نام درست (ملاک)",
           "WAN IP", "استان", "شهر", "امتیاز", "مشکل", "دستور"],
          edit_rows, widths=[10, 10, 7, 46, 44, 17, 15, 14, 8, 30, 12],
          title=f"ویرایش {stat['edit']} ردیف",
          subtitle="نام را با ستون «نام درست» جایگزین کنید و اگر منطقه اشتباه "
                   "است، ردیف را به شیت درست منتقل کنید.",
          fill=FILL["EDT"], area_col=0)

    # ── ۵) بازبینی ──
    rev_rows = [[NM.point_area(points[p.point_index]), gid2g[p.gid].primary.sheet,
                 gid2g[p.gid].primary.row, gid2g[p.gid].primary.raw,
                 points[p.point_index].name, f"{p.score:.2f}", p.how, "بررسی کنید"]
                for p in sorted(review, key=lambda x: -x.score)]
    sheet(wb, "۴-نیازمند بازبینی",
          ["منطقه", "شیت NOC", "ردیف", "نام در NOC", "نزدیک‌ترین نام در ملاک",
           "امتیاز", "دلیل", "دستور"],
          rev_rows, widths=[10, 10, 7, 46, 46, 8, 30, 14],
          title=f"{len(review)} ردیف نیازمند بازبینی دستی",
          subtitle="تطبیق قطعی نیست؛ ممکن است همان نقطه باشد یا نباشد.",
          area_col=0)

    # ── ۶) نگاشت کامل ──
    full = []
    for p in sorted(accepted, key=lambda x: (NM.point_area(points[x.point_index]),
                                             points[x.point_index].province)):
        m = points[p.point_index]
        g = gid2g[p.gid]
        full.append([NM.point_area(m), g.primary.sheet, g.primary.row, g.primary.raw,
                     m.province, m.city, m.name, m.ip, f"{p.score:.2f}", p.how])
    sheet(wb, "۵-نگاشت کامل",
          ["منطقه", "شیت NOC", "ردیف", "نام در NOC", "استان", "شهر",
           "نام در ملاک", "WAN IP", "امتیاز", "دلیل"],
          full, widths=[10, 10, 7, 44, 16, 15, 46, 17, 8, 28],
          title=f"نگاشت کامل — {len(accepted)} تطبیق قطعی",
          subtitle="هر ردیف NOC به کدام نقطهٔ مبین‌نت وصل شد.",
          area_col=0)

    wb.save(OUT_XLSX)

    # ── CSV ──
    def dump(fn, headers, data):
        with open(OUT_CSV / fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(data)

    dump("add.csv", ["area", "province", "city", "name", "wan_ip", "kind", "date", "action"], add_rows)
    dump("delete.csv", ["area", "current_name", "where", "occurrences", "city", "kind",
                        "area_evidence", "action"], del_rows)
    dump("edit.csv", ["area", "noc_sheet", "row", "current_name", "correct_name",
                      "wan_ip", "score", "problems", "action"], edit_rows)
    dump("review.csv", ["area", "noc_sheet", "row", "noc_name", "candidate", "score",
                        "why", "action"], rev_rows)
    dump("full_map.csv", ["area", "noc_sheet", "row", "noc_name", "province", "city",
                          "master_name", "wan_ip", "score", "why"], full)

    # ── نسخهٔ ساده (سه شیت) ──
    wb2 = openpyxl.Workbook()
    wb2.remove(wb2.active)
    sheet(wb2, "۱-افزودن", ["منطقه", "استان", "شهر", "نام نقطه", "WAN IP", "دستور"],
          [[r[0], r[1], r[2], r[3], r[4], r[7]] for r in add_rows],
          widths=[10, 16, 15, 52, 17, 12],
          title=f"افزودن {stat['add']} نقطه", fill=FILL["ADD"], area_col=0)
    sheet(wb2, "۲-حذف", ["منطقه", "نام فعلی در NOC", "شیت NOC", "ردیف", "دستور"],
          [[d["area"], d["name"], gid2g and d["where"].split(":")[0],
            d["where"].split(":")[-1], "حذف شود"] for d in to_del],
          widths=[10, 52, 12, 8, 12],
          title=f"حذف {stat['del_']} ردیف", fill=FILL["DEL"], area_col=0)
    sheet(wb2, "۳-ویرایش", ["منطقه", "نام فعلی در NOC", "نام درست", "WAN IP", "دستور"],
          [[r[0], r[3], r[4], r[5], r[10]] for r in edit_rows],
          widths=[10, 46, 44, 17, 12],
          title=f"ویرایش {stat['edit']} ردیف", fill=FILL["EDT"], area_col=0)
    wb2.save(OUT_EN)

    print("═" * 74)
    print(f"ملاک: {stat['master']} نقطه  |  NOC: {stat['noc_rows']} ردیف "
          f"→ {stat['noc_groups']} نقطهٔ یکتا ({len(per_sheet)} شیت)")
    print(f"  ✅ تطبیق قطعی      : {stat['matched']}")
    print(f"  ➕ افزودن          : {stat['add']}   {dict(add_by_area)}")
    print(f"  ➖ حذف             : {stat['del_']} نام یکتا "
          f"({stat['del_rows']} ردیف)   {dict(del_by_area)}")
    print(f"  ✏️  ویرایش          : {stat['edit']}")
    print(f"  ❓ نیازمند بازبینی  : {stat['review']}")
    print(f"→ {OUT_XLSX}")
    print(f"→ {OUT_EN}")
    print("═" * 74)


if __name__ == "__main__":
    main()
