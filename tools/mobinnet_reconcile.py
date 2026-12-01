#!/usr/bin/env python3
"""
گزارش تفصیلی مغایرت‌گیری مبین‌نت — نسخهٔ کامل «قشنگ با جزئیات».

همان ساختار گزارش آسیاتک (`Asiatech-reconcile.xlsx`) ولی برای مبین‌نت و
با دو بخش مستقل:

  بخش A — فایل ما  ⟷  فایل شرکت مبین‌نت
  بخش B — فایل ملاک  ⟷  NOC

خروجی: reports/Mobinnet-reconcile.xlsx
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rapidfuzz import fuzz

import mobinnet_core as M
import mobinnet_match as MM
import mobinnet_nocmatch as NM

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / "reports"
OUT_XLSX = OUTDIR / "Mobinnet-reconcile.xlsx"
OUT_CSV = OUTDIR / "csv-mobinnet"

# ── استایل ───────────────────────────────────────────────────────────────────
TITLE_FONT = Font(name="Tahoma", size=13, bold=True, color="FFFFFF")
TITLE_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(name="Tahoma", size=9, bold=True, color="FFFFFF")
HDR_FILL = PatternFill("solid", fgColor="2E5395")
BODY_FONT = Font(name="Tahoma", size=8)
BODY_BOLD = Font(name="Tahoma", size=8, bold=True)
BAND = PatternFill("solid", fgColor="F2F5F9")
THIN = Side(style="thin", color="D0D7E2")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2)
RTL = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=False)

OK_FILL = PatternFill("solid", fgColor="D9EAD3")
WARN_FILL = PatternFill("solid", fgColor="FFF2CC")
BAD_FILL = PatternFill("solid", fgColor="FCE4E4")
INFO_FILL = PatternFill("solid", fgColor="E8EEF7")
GREY_FILL = PatternFill("solid", fgColor="EFEFEF")

TIER_FILL = {
    "قطعی": OK_FILL,
    "بالا": PatternFill("solid", fgColor="E6F0DA"),
    "متوسط": WARN_FILL,
    "ضعیف": PatternFill("solid", fgColor="FDEBD0"),
    "نامعلوم": BAD_FILL,
}
STATUS_FILL = {
    "✅": OK_FILL,
    "⚠": WARN_FILL,
    "❌": BAD_FILL,
}


# ── کمک‌تابع‌ها ──────────────────────────────────────────────────────────────
def pct(a: float) -> str:
    return f"{a * 100:.0f}%"


def write_sheet(wb, name, headers, rows, widths=None, tier_col=None,
                title=None, subtitle=None, freeze="A4", band=True,
                status_col=None, empty_msg="—"):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True
    r = 1
    if title:
        ws.cell(1, 1, title).font = TITLE_FONT
        ws.cell(1, 1).fill = TITLE_FILL
        ws.merge_cells(start_row=1, start_column=1, end_row=1,
                       end_column=max(len(headers), 2))
        ws.cell(1, 1).alignment = Alignment(horizontal="right", vertical="center",
                                            readingOrder=2)
        ws.row_dimensions[1].height = 26
        r = 2
    if subtitle:
        c = ws.cell(r, 1, subtitle)
        c.font = Font(name="Tahoma", size=8, italic=True, color="555555")
        ws.merge_cells(start_row=r, start_column=1, end_row=r,
                       end_column=max(len(headers), 2))
        c.alignment = Alignment(horizontal="right", vertical="center",
                                wrap_text=True, readingOrder=2)
        ws.row_dimensions[r].height = 24
        r += 1
    header_row = r
    for j, h in enumerate(headers, 1):
        c = ws.cell(header_row, j, h)
        c.fill = HDR_FILL
        c.font = HDR_FONT
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[header_row].height = 30

    if not rows:
        c = ws.cell(header_row + 1, 1, empty_msg)
        c.font = BODY_FONT
        c.fill = GREY_FILL
        ws.merge_cells(start_row=header_row + 1, start_column=1,
                       end_row=header_row + 1, end_column=len(headers))
        c.alignment = CENTER
    for i, row in enumerate(rows):
        rr = header_row + 1 + i
        for j, val in enumerate(row, 1):
            c = ws.cell(rr, j, val)
            c.font = BODY_FONT
            c.alignment = RTL
            c.border = BORDER
            if band and i % 2 == 1:
                c.fill = BAND
        h = max(15, min(60, 15 * (1 + max((len(str(v)) for v in row), default=0) // 60)))
        ws.row_dimensions[rr].height = h
        if tier_col is not None:
            tv = row[tier_col - 1]
            if tv in TIER_FILL:
                for j in range(1, len(headers) + 1):
                    ws.cell(rr, j).fill = TIER_FILL[tv]
        if status_col is not None:
            sv = row[status_col - 1]
            if sv in STATUS_FILL:
                for j in range(1, len(headers) + 1):
                    ws.cell(rr, j).fill = STATUS_FILL[sv]

    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    if freeze:
        ws.freeze_panes = freeze.replace("4", str(header_row + 1), 1)
    ws.auto_filter.ref = (f"A{header_row}:{get_column_letter(len(headers))}"
                          f"{header_row + max(len(rows), 1)}")
    return ws


def kv_sheet(wb, name, title, subtitle, rows, widths=(26, 18, 62, 10),
             header=("شاخص", "تعداد", "توضیح", "وضعیت")):
    """شیت «شاخص / تعداد / توضیح / وضعیت» با دکمهٔ رنگی."""
    return write_sheet(wb, name, list(header), rows, widths=list(widths),
                       title=title, subtitle=subtitle, status_col=4,
                       empty_msg="—")


def section_head(wb, name, title, subtitle, rows, widths=(26, 16, 60)):
    """ردیف عنوان بخش داخل یک شیت شاخص."""
    return write_sheet(wb, name, ["بخش", "تعداد", "توضیح"], rows,
                       widths=list(widths), title=title, subtitle=subtitle,
                       band=False, empty_msg="—")


# ── شمارش‌های بخش A ────────────────────────────────────────────────────────
def build_part_a(ours, comp, pts, stats):
    """مغایرت‌گیری فایل ما ⟷ فایل شرکت مبین‌نت."""
    ours_net = [o for o in ours if o.section != "جمع‌آوری"]
    ours_col = [o for o in ours if o.section == "جمع‌آوری"]

    # کدام ردیف شرکت به کدام نقطهٔ *زندهٔ* ملاک وصل شد
    # (نقطه‌های فقط-شرکتی ردیف شرکتِ خودشان را دارند، پس جدا می‌شوند)
    # ردیف‌های شرکت سه دسته‌اند:
    #   ۱) به نقطه‌ای از فایل ما چسبیده (اصلی یا ادغام‌شده)  → matched_c
    #   ۲) خودش نقطهٔ تازه ساخت                                → only_c
    #   ۳) هیچ‌کدام (نباید باشد)                               → assert
    fresh_c: set[int] = set()
    for p in pts:
        if p.src == "شرکت" and p.company_row:
            fresh_c.add(p.company_row)
        for r in getattr(p, "company_row_extra", []) or []:
            if p.src == "شرکت":
                fresh_c.add(r)
    used_c: set[int] = set()
    for p in pts:
        if p.company_row and p.company_row not in fresh_c:
            used_c.add(p.company_row)
        for r in getattr(p, "company_row_extra", []) or []:
            if r not in fresh_c:
                used_c.add(r)
    matched_c = [c for c in comp if c.row in used_c]
    only_c = [c for c in comp if c.row in fresh_c]
    stray = [c for c in comp if c.row not in used_c and c.row not in fresh_c]
    assert not stray, f"{len(stray)} ردیف شرکت بی‌حساب: {[c.row for c in stray[:5]]}"

    def core(x: str) -> str:
        t = M.name_key(x).replace("melal", "").replace("mellal", "")
        return re.sub(r"[^a-z0-9آ-ی]", "", t)

    # نقطه‌های فقط-شرکتی — همان تعریف only_c، فقط در قالب Point
    pts_only_comp = [p for p in pts if p.src == "شرکت"]
    assert len(pts_only_comp) == len(only_c), (
        f"ناسازگاری: {len(pts_only_comp)} نقطهٔ شرکت-فقط ولی {len(only_c)} ردیف شرکت")
    # نکته: تعداد «ردیف شرکتِ» فقط-شرکتی با تعداد «نقطهٔ» شرکت-فقط برابر است،
    # چون هر ردیف شرکت فقط یک نقطه می‌سازد. ردیف‌های شرکتِ ادغام‌شده در
    # company_row_extra حساب می‌شوند و اینجا نمی‌آیند.
    pts_net = [p for p in pts if p.src == "شبکه"]
    pts_col = [p for p in pts if p.src == "جمع‌آوری"]

    # اختلاف نام بین ما و شرکت
    by_row = {p.company_row: p for p in pts if p.company_row}
    diffs = []
    for c in matched_c:
        p = by_row.get(c.row)
        if not p:
            continue
        # نقطه در فایل ما می‌تواند با نام لاتین *یا* نام فارسی‌اش یکی شود:
        #   «دورکاری 300»  ≡ «melal-doorkari301»  (از راه fa = «دورکاری 301»)
        #   «دورکاری6»     ≡ «ملل-دورکاری6»        (از راه branch فارسی)
        if (core(p.name) == core(c.sid) or core(p.name) == core(c.branch)
                or (p.fa and core(p.fa) in (core(c.sid), core(c.branch)))):
            continue
        sim = max(fuzz.token_set_ratio(core(x), core(y))
                  for x in (p.name, p.fa) if x
                  for y in (c.sid, c.branch) if y) / 100
        diffs.append({
            "kind": "اختلاف نام", "ours_row": p.ours_row, "comp_row": c.row,
            "ours": p.name, "comp": c.sid, "fa": p.fa, "branch": c.branch,
            "sim": sim, "prov_ours": p.province, "prov_comp": M.prov_fa(c.province),
            "city_ours": p.city, "city_comp": c.city,
            "link": p.link_how or "—",
        })
    diffs.sort(key=lambda d: d["sim"])

    # اختلاف استان/شهر
    pc = []
    for c in matched_c:
        p = by_row.get(c.row)
        if not p:
            continue
        po = M.prov_fa(p.province)
        pc_ = M.prov_fa(c.province)
        co = (p.city or "").strip()
        cc = (c.city or "").strip()
        if po != pc_ or (co and cc and M.fa_key(co) != M.fa_key(cc)):
            pc.append({
                "ours_row": p.ours_row, "comp_row": c.row, "ours": p.name,
                "comp": c.sid, "prov_ours": po, "prov_comp": pc_,
                "prov_ok": "✅" if po == pc_ else "❌",
                "city_ours": co, "city_comp": cc,
                "link": p.link_how or "—",
            })

    # اختلاف نوع سرویس — فقط وقتی هر دو طرف ATM/Cashless دارند معنا دارد.
    # ستون «توضیحات» شرکت تاریخچهٔ رویداد است (RO-/IN-/CH-)، نه نوع کاربری؛
    # پس فقط واژهٔ Cashless/ATM داخلش جست‌وجو می‌شود.
    svc = []
    for c in matched_c:
        p = by_row.get(c.row)
        if not p:
            continue
        a = (p.service or "").strip().lower()
        if not a:
            continue
        note = (c.note or "").lower()
        b = ""
        if "cashless" in note or "کش لس" in note or "کش‌لس" in note:
            b = "cashless"
        elif re.search(r"\batm\b", note):
            b = "atm"
        if b and b != a and not (b in a or a in b):
            svc.append({"ours_row": p.ours_row, "comp_row": c.row,
                        "ours": p.name, "comp": c.sid,
                        "svc_ours": p.service, "svc_comp": c.note})

    # اختلاف IP (فایل شرکت IP ندارد ⇒ فقط نقاطی که IP نداریم)
    noip = [p for p in pts if p.status == "ACTIVE" and not p.ip]

    # اختلاف تاریخ: شرکت تاریخ دارد ولی ما نداریم / برعکس
    date_gap = [p for p in pts if p.src in ("شبکه", "جمع‌آوری")
                and p.company_row and not p.install_date and p.status == "ACTIVE"]

    # نقاط تکراری در فایل ما (یک نقطه، دو ردیف)
    # «تکراری» واقعی = همان نقطه چند «ردیف» در فایل ما دارد که هنوز ادغام نشده
    # (ادغام‌شده‌ها الان در ours_row_extra هستند و دیگر مشکل نیستند)
    dupflat = defaultdict(list)
    for p in pts:
        if p.flat:
            dupflat[p.flat].append(p)
    dups = {k: v for k, v in dupflat.items() if len(v) > 1}

    # نقاط فایل ما که هنوز هیچ ردیف شرکتی ندارند
    no_company = [p for p in pts
                  if p.src in ("شبکه", "جمع‌آوری") and not p.company_row
                  and not p.company_row_extra]

    return dict(
        ours_net=ours_net, ours_col=ours_col, matched_c=matched_c,
        only_c=only_c, pts_only_comp=pts_only_comp, pts_net=pts_net,
        pts_col=pts_col, diffs=diffs, pc=pc, svc=svc, noip=noip,
        date_gap=date_gap, dups=dups, by_row=by_row,
    )


# ── شمارش‌های بخش B ────────────────────────────────────────────────────────
def build_part_b(pts, noc, groups, pairs):
    gmap = {g.gid: g for g in groups}
    matched_g = {p.gid for p in pairs}
    pmap = {p.gid: pts[p.point_index] for p in pairs}

    del_g = [g for g in groups if g.gid not in matched_g]
    return dict(gmap=gmap, matched_g=matched_g, pmap=pmap, del_g=del_g)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)

    print("خواندن فایل‌ها …")
    ours = M.load_ours()
    comp = M.load_company()
    noc, _ = M.load_noc()
    pts, _o, _c, stats = MM.build_master()
    groups = NM.group_noc(noc)
    pairs = NM.match(pts, groups)
    for i, p in enumerate(pts):
        p.point_index = i

    print(f"  فایل ما {len(ours)} · شرکت {len(comp)} · NOC {len(noc)} "
          f"({len(groups)} یکتا) · ملاک {len(pts)} · جفت {len(pairs)}")

    A = build_part_a(ours, comp, pts, stats)
    gmap = {g.gid: g for g in groups}
    matched_g = {p.gid for p in pairs}
    matched_p = {p.point_index for p in pairs}
    pmap = {p.gid: pts[p.point_index] for p in pairs}
    del_g = [g for g in groups if g.gid not in matched_g]
    adds = [p for i, p in enumerate(pts) if p.status == "ACTIVE" and i not in matched_p]

    city_area = NM.learn_city_area(noc, pts)
    region_area = NM.learn_region_area(noc, city_area)

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ═══════════════════════════════════════════════════════════════════════
    # ۰) راهنما
    # ═══════════════════════════════════════════════════════════════════════
    guide = [
        ("این فایل", "گزارش تفصیلی مغایرت‌گیری مبین‌نت. دو بخش مستقل:", ""),
        ("", "بخش A — فایل ما ⟷ فایل شرکت مبین‌نت", "✅"),
        ("", "بخش B — فایل ملاک ⟷ NOC", "✅"),
        ("", "", ""),
        ("فایل ما", "data/Mobinne/mobinnet-melal.xlsx", ""),
        ("فایل شرکت", "data/Mobinne/excel-file (1).xlsx — ۱۹ ستون، ۱۱۳۱ ردیف", ""),
        ("فایل ملاک", "data/Mobinne/mobinnet-melal-from-company.xlsx", ""),
        ("فایل NOC", "data/Mobinne/mobinnet-noc.xlsx", ""),
        ("", "", ""),
        ("قاعدهٔ بخش A", "«فایل ما ۱۰۰٪ درست است» — شرکت فقط اضافه می‌کند.", ""),
        ("قاعدهٔ بخش B", "هر شیت NOC خودش یک منطقه است (Sheet1=Area 1 …).", ""),
        ("", "", ""),
        ("چطور بخوانم", "شیت‌های «خلاصه» را اول ببینید، بعد وارد جزئیات شوید.", ""),
        ("", "هر شیت فیلتر دارد؛ ستون اطمینان/وضعیت رنگی است.", ""),
        ("", "ستون «کجاست» می‌گوید ردیف در کدام شیت:ردیف است.", ""),
        ("", "", ""),
        ("بخش A", "۳ شیت تفصیلی: اختلاف نام، استان/شهر، نوع سرویس", ""),
        ("", "۲ شیت مجموعه‌ای: فقط در ما، فقط در شرکت", ""),
        ("بخش B", "۳ شیت تفصیلی: حذف، ویرایش، افزودن", ""),
        ("", "۱ شیت نقشهٔ کامل تطبیق با امتیاز هر جفت", ""),
        ("", "۲ شیت بازبینی: موارد مشکوک و نیازمند بازبینی", ""),
        ("", "", ""),
        ("توجه", "این گزارش فقط می‌خواند؛ چیزی را تغییر نمی‌دهد.", "ℹ"),
    ]
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.cell(1, 1, "گزارش تفصیلی مغایرت‌گیری — مبین‌نت").font = TITLE_FONT
    ws.cell(1, 1).fill = TITLE_FILL
    ws.merge_cells("A1:C1")
    ws.cell(1, 1).alignment = Alignment(horizontal="right", vertical="center",
                                        readingOrder=2)
    ws.row_dimensions[1].height = 28
    ws.cell(3, 1, "موضوع").font = HDR_FONT
    ws.cell(3, 1).fill = HDR_FILL
    ws.cell(3, 2, "توضیح").font = HDR_FONT
    ws.cell(3, 2).fill = HDR_FILL
    ws.merge_cells("B3:C3")
    for j in (1, 2, 3):
        ws.cell(3, j).border = BORDER
    for i, (k, v, st) in enumerate(guide, 4):
        c1 = ws.cell(i, 1, k)
        c1.font = BODY_BOLD
        c1.alignment = RTL
        c1.border = BORDER
        c1.fill = INFO_FILL
        c2 = ws.cell(i, 2, v)
        c2.font = BODY_FONT
        c2.alignment = RTL
        c2.border = BORDER
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=3)
        if st in STATUS_FILL:
            c1.fill = STATUS_FILL[st]
        ws.row_dimensions[i].height = 18
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 88
    ws.column_dimensions["C"].width = 4

    # ═══════════════════════════════════════════════════════════════════════
    # ۱) خلاصهٔ کل
    # ═══════════════════════════════════════════════════════════════════════
    na_net = len(A["ours_net"])
    na_col = len(A["ours_col"])
    summary = [
        ("بخش A — فایل ما ⟷ فایل شرکت", "", "", "ℹ"),
        ("ردیف‌های فایل ما", na_net + na_col,
         f"شبکه {na_net} + جمع‌آوری {na_col}", "ℹ"),
        ("ردیف‌های فایل شرکت", len(comp), "فایل excel-file (1).xlsx", "ℹ"),
        ("وصل‌شده (تاریخ/هزینه از شرکت)", len(A["matched_c"]),
         f"{pct(len(A['matched_c']) / max(len(comp), 1))} از فایل شرکت", "✅"),
        ("فقط در فایل شرکت (نقطهٔ تازه)", len(A["pts_only_comp"]),
         "به ملاک اضافه شدند", "✅"),
        ("اختلاف نام", len(A["diffs"]), "همان نقطه، دو املای متفاوت", "⚠"),
        ("اختلاف استان/شهر", len(A["pc"]), "استان یا شهر دو فایل یکی نیست", "⚠"),
        ("اختلاف نوع سرویس", len(A["svc"]), "ATM/Cashless در دو فایل متفاوت", "⚠"),
        ("نقطهٔ فعال بدون IP", len(A["noip"]), "در هیچ فایلی IP ندارد", "⚠"),
        ("ردیف تکراری در فایل ما (ادغام‌شده)", len(A["dups"]),
         f"{sum(len(v)-1 for v in A['dups'].values())} ردیف اضافه — بدون حذف، ادغام شد", "ℹ"),
        ("", "", "", ""),
        ("بخش B — فایل ملاک ⟷ NOC", "", "", "ℹ"),
        ("ردیف‌های NOC", len(noc), "۴ شیت، فقط ستون Host", "ℹ"),
        ("نقطهٔ یکتای NOC", len(groups),
         f"{len(noc) - len(groups)} ردیف تکراری (همان نام دو/سه بار)", "ℹ"),
        ("نقطهٔ ملاک (کل)", len(pts),
         f"فعال {stats['active']} / جمع‌آوری {stats['collected']}", "ℹ"),
        ("جفت‌های تطبیق‌خورده", len(pairs),
         f"{pct(len(pairs) / max(len(groups), 1))} از NOC", "✅"),
        ("➖ حذف", len(del_g), "در NOC هست، در ملاک فعال نیست", "❌"),
        ("➕ افزودن", len(adds), "در ملاک فعال است، در NOC نیست", "⚠"),
        ("✏️ ویرایش", sum(1 for p in pairs
                          if gmap[p.gid].primary.body.strip().lower()
                          != pts[p.point_index].name.strip().lower()),
         "همان نقطه، نام NOC غلط است", "⚠"),
    ]
    kv_sheet(wb, "خلاصه کل", "خلاصهٔ کل — از این‌جا شروع کنید",
             "هر عدد قابل کلیک نیست؛ برای جزئیات به شیت‌های بعدی بروید.",
             summary)

    # ═══════════════════════════════════════════════════════════════════════
    # ۲) خلاصهٔ بخش A
    # ═══════════════════════════════════════════════════════════════════════
    sa = [
        ("ردیف‌های فایل ما", na_net + na_col,
         f"شبکه {na_net} · جمع‌آوری {na_col}", "ℹ"),
        ("  از این‌ها، شیت شبکه", na_net, "خودپرداز/دورکاری/لینک/اینترنت", ""),
        ("  از این‌ها، شیت جمع‌آوری", na_col, "سه بلوک با چیدمان مختلف", ""),
        ("ردیف‌های فایل شرکت", len(comp), "۱۱۳۱ ردیف × ۱۹ ستون", "ℹ"),
        ("", "", "", ""),
        ("نقاط ملاک (نهایی)", len(pts),
         f"فعال {stats['active']} / جمع‌آوری {stats['collected']}", "✅"),
        ("  از فایل ما — شبکه", stats["ours_net"], "بدون تغییر", "✅"),
        ("  از فایل ما — جمع‌آوری", stats["ours_col"], "بدون تغییر", "✅"),
        ("  فقط از فایل شرکت", stats["company_only"],
         "نقطه‌ای که در فایل ما نبود", "✅"),
        ("", "", "", ""),
        ("وصل‌شده", len(A["matched_c"]), "شرکت تاریخ/هزینه داد", "✅"),
        ("نام یکی (بدون پیشوند melal)", len(A["matched_c"]) - len(A["diffs"]),
         "فقط پیشوند/فاصله فرق دارد", "✅"),
        ("اختلاف نام", len(A["diffs"]), "املای متفاوت، همان نقطه", "⚠"),
        ("اختلاف استان/شهر", len(A["pc"]), "یکی از دو فایل اشتباه است", "⚠"),
        ("اختلاف نوع سرویس", len(A["svc"]), "ATM/Cashless", "⚠"),
        ("", "", "", ""),
        ("نقطهٔ فعال بدون IP", len(A["noip"]), "قابل رفع با فایل شرکت نیست", "⚠"),
        ("فعال با تاریخ نصب نامشخص", len(A["date_gap"]),
         "شرکت ردیف دارد ولی تاریخ نصب ندارد", "⚠"),
        ("ردیف تکراری در فایل ما", len(A["dups"]),
         f"{sum(len(v) - 1 for v in A['dups'].values())} ردیف اضافه", "ℹ"),
    ]
    kv_sheet(wb, "A خلاصه", "بخش A — فایل ما ⟷ فایل شرکت مبین‌نت",
             "قاعده: فایل ما ۱۰۰٪ درست است؛ شرکت فقط اضافه می‌کند.",
             sa)

    # ═══════════════════════════════════════════════════════════════════════
    # ۳) A اختلاف نام
    # ═══════════════════════════════════════════════════════════════════════
    rows = [[d["ours_row"], d["comp_row"], d["ours"], d["comp"], d["fa"],
             d["branch"], d["link"], pct(d["sim"]), d["prov_ours"], d["prov_comp"]]
            for d in A["diffs"]]
    write_sheet(wb, "A اختلاف نام",
                ["ردیف ما", "ردیف شرکت", "نام در فایل ما", "نام در فایل شرکت",
                 "نام فارسی ما", "نام فارسی شرکت", "منبع تطبیق", "شباهت",
                 "استان ما", "استان شرکت"],
                rows, widths=[11, 11, 36, 36, 24, 24, 12, 9, 16, 16],
                title="اختلاف نام — همان نقطه، دو املا",
                subtitle=f"{len(A['diffs'])} مورد از {len(A['matched_c'])} نقطهٔ وصل‌شده. "
                         "مرتب‌شده از ضعیف‌ترین شباهت (مشکوک‌ترین) به بالا.",
                empty_msg="هیچ اختلاف نامی نیست ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۴) A اختلاف استان/شهر
    # ═══════════════════════════════════════════════════════════════════════
    rows = [[d["ours_row"], d["comp_row"], d["ours"], d["comp"],
             d["prov_ours"], d["prov_comp"], d["prov_ok"],
             d["city_ours"], d["city_comp"], d["link"]]
            for d in A["pc"]]
    write_sheet(wb, "A استان و شهر",
                ["ردیف ما", "ردیف شرکت", "نام در فایل ما", "نام در فایل شرکت",
                 "استان ما", "استان شرکت", "استان یکی؟", "شهر ما", "شهر شرکت",
                 "منبع تطبیق"],
                rows, widths=[11, 11, 32, 32, 18, 18, 11, 16, 16, 12],
                title="اختلاف استان و شهر",
                subtitle=f"{len(A['pc'])} مورد بین نقاط وصل‌شده. ستون «استان یکی؟» "
                         "مستقیم می‌گوید کدام طرف مشکل دارد.",
                empty_msg="همهٔ استان‌ها و شهرها یکی‌اند ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۵) A اختلاف نوع سرویس
    # ═══════════════════════════════════════════════════════════════════════
    rows = [[d["ours_row"], d["comp_row"], d["ours"], d["comp"],
             d["svc_ours"], d["svc_comp"]] for d in A["svc"]]
    write_sheet(wb, "A نوع سرویس",
                ["ردیف ما", "ردیف شرکت", "نام در فایل ما", "نام در فایل شرکت",
                 "نوع سرویس ما", "وضعیت شرکت"],
                rows, widths=[11, 11, 40, 40, 18, 22],
                title="اختلاف نوع سرویس",
                subtitle="ستون «نوع کاربری» فایل ما (ATM/Cashless) با ستون «توضیحات» "
                         "فایل شرکت نمی‌سازد.",
                empty_msg="هیچ اختلافی در نوع سرویس نیست ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۶) A فقط در فایل ما
    # ═══════════════════════════════════════════════════════════════════════
    only_ours = [p for p in pts if p.src in ("شبکه", "جمع‌آوری") and not p.company_row]
    rows = [[p.ours_row, p.src, p.section, p.name, p.fa, p.province, p.city,
             p.service, p.ip, p.status_fa] for p in only_ours]
    write_sheet(wb, "A فقط در فایل ما",
                ["ردیف ما", "شیت", "بخش", "نام دستگاه", "نام فارسی", "استان",
                 "شهر", "نوع سرویس", "IP", "وضعیت"],
                rows, widths=[11, 10, 13, 36, 26, 17, 15, 13, 16, 12],
                title="نقاطی که فقط در فایل ما هستند",
                subtitle=f"{len(only_ours)} نقطه در فایل شرکت ردیفی ندارد — "
                         "طبق قاعده دست نمی‌خورند و حذف نمی‌شوند.",
                empty_msg="همهٔ نقاط ما در فایل شرکت هم هستند ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۷) A فقط در فایل شرکت
    # ═══════════════════════════════════════════════════════════════════════
    rows = [[c.row, c.sid, c.branch, M.prov_fa(c.province), c.city, c.region,
             c.bandwidth, c.status_fa, c.delivery,
             f"{c.charge:,.0f}" if c.charge else "",
             f"{c.collect:,.0f}" if c.collect else ""]
            for c in A["only_c"]]
    write_sheet(wb, "A فقط در فایل شرکت",
                ["ردیف شرکت", "شناسه (Sub ID)", "نام شعبه", "استان", "شهر",
                 "منطقه", "پهنای باند", "وضعیت", "تاریخ تحویل",
                 "هزینه شارژ", "هزینه جمع‌آوری"],
                rows, widths=[11, 38, 30, 17, 15, 9, 14, 13, 13, 13, 15],
                title="نقاطی که فقط در فایل شرکت هستند",
                subtitle=f"{len(A['only_c'])} نقطه در فایل ما نبود و به ملاک اضافه شد. "
                         "هیچ‌کدام حذف نمی‌شود.",
                empty_msg="—")

    # ═══════════════════════════════════════════════════════════════════════
    # ۸) A تکراری‌ها
    # ═══════════════════════════════════════════════════════════════════════
    rows = []
    for k, v in A["dups"].items():
        for p in v:
            rows.append([k, p.name, p.fa, p.src, p.section, p.ours_row or "—",
                         p.company_row or "—", p.status_fa, p.ip])
    write_sheet(wb, "A تکراری‌ها",
                ["کلید یکسان", "نام", "نام فارسی", "منبع", "بخش", "ردیف ما",
                 "ردیف شرکت", "وضعیت", "IP"],
                rows, widths=[30, 32, 24, 12, 13, 11, 11, 14, 16],
                title="ردیف‌های تکراری — یک نقطه، دو ردیف",
                subtitle=f"{len(A['dups'])} کلید تکراری دارد "
                         f"({sum(len(v) - 1 for v in A['dups'].values())} ردیف اضافه). "
                         "همه با نام/نام فارسی یکی شده‌اند.",
                empty_msg="هیچ ردیف تکراری نیست ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۹) B خلاصه (میانگین شواهد)
    # ═══════════════════════════════════════════════════════════════════════
    how_counter = Counter(p.how for p in pairs)
    area_counter = Counter(NM.group_area(gmap[p.gid], city_area, region_area)[0]
                           for p in pairs)
    del_area = Counter(NM.group_area(g, city_area, region_area)[0] for g in del_g)
    add_area = Counter(NM.point_area(p) for p in adds)

    sb = [
        ("ردیف‌های NOC", len(noc), "۴ شیت", "ℹ"),
        ("نقطهٔ یکتای NOC", len(groups),
         f"{len(noc) - len(groups)} ردیف تکراری", "ℹ"),
        ("نقطهٔ ملاک", len(pts),
         f"فعال {stats['active']} / جمع‌آوری {stats['collected']}", "ℹ"),
        ("جفت‌های تطبیق", len(pairs),
         f"{pct(len(pairs) / max(len(groups), 1))} از NOC", "✅"),
        ("", "", "", ""),
        ("➖ حذف", len(del_g), "باید از NOC پاک شود", "❌"),
        ("➕ افزودن", len(adds), "باید به NOC اضافه شود", "⚠"),
        ("✏️ ویرایش", sum(how_counter.values()) - sum(
            1 for p in pairs
            if gmap[p.gid].primary.body.strip().lower()
            == pts[p.point_index].name.strip().lower()),
         "نام NOC غلط است", "⚠"),
        ("", "", "", ""),
        ("— توزیع منطقه‌ای —", "", "", "ℹ"),
    ] + [(f"  {k}", v, "", "ℹ") for k, v in sorted(del_area.items())] + \
        [("— دلایل تطبیق —", "", "", "ℹ")] + \
        [(f"  {k}", v, "", "") for k, v in how_counter.most_common()]
    kv_sheet(wb, "B خلاصه", "بخش B — فایل ملاک ⟷ NOC",
             "NOC خودش تکراری دارد؛ همیشه اول یکتا می‌شود، بعد مقایسه.",
             sb)

    # ═══════════════════════════════════════════════════════════════════════
    # ۱۰) B نقشهٔ کامل تطبیق
    # ═══════════════════════════════════════════════════════════════════════
    rows = []
    for p in sorted(pairs, key=lambda x: -x.score):
        q = pts[p.point_index]
        g = gmap[p.gid]
        area, ev = NM.group_area(g, city_area, region_area)
        rows.append([p.how, pct(p.score), area, ev, g.primary.body, g.primary.city,
                     q.name, q.fa, q.province, q.city, q.ip, q.status_fa, g.where])
    write_sheet(wb, "B نقشه کامل",
                ["دلیل تطبیق", "اطمینان", "منطقه", "شاهد منطقه", "نام در NOC",
                 "شهر NOC", "نام در ملاک", "نام فارسی", "استان", "شهر", "IP",
                 "وضعیت", "کجاست"],
                rows, widths=[26, 10, 11, 14, 38, 15, 36, 26, 16, 14, 16, 12, 18],
                title="نقشهٔ کامل تطبیق — همهٔ جفت‌ها",
                subtitle=f"{len(pairs)} جفت، مرتب‌شده از قوی‌ترین به ضعیف‌ترین. "
                         "ستون «دلیل تطبیق» می‌گوید چرا یکی تشخیص داده شد.",
                empty_msg="—")

    # ═══════════════════════════════════════════════════════════════════════
    # ۱۱) B حذف (تفصیلی)
    # ═══════════════════════════════════════════════════════════════════════
    rows = []
    for g in sorted(del_g, key=lambda x: (NM.group_area(x, city_area, region_area)[0],
                                          x.primary.body.lower())):
        area, ev = NM.group_area(g, city_area, region_area)
        kw = ", ".join(sorted(g.sig)[:5])
        rows.append([area, ev, g.primary.body, g.primary.city, g.primary.kind, kw,
                     g.where, len(g.rows), "—"])
    write_sheet(wb, "B حذف",
                ["منطقه", "شاهد منطقه", "نام در NOC", "شهر", "نوع", "کلمات کلیدی",
                 "کجاست", "تعداد ردیف", "یادداشت"],
                rows, widths=[11, 14, 40, 15, 10, 24, 18, 10, 20],
                title=f"➖ حذف — {len(del_g)} نقطه",
                subtitle="در NOC هستند ولی در فایل ملاک فعال نیستند "
                         "(جمع‌آوری شده‌اند). پاک شوند.",
                empty_msg="چیزی برای حذف نیست ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۱۲) B افزودن (تفصیلی)
    # ═══════════════════════════════════════════════════════════════════════
    rows = []
    for p in sorted(adds, key=lambda x: (NM.point_area(x), x.name.lower())):
        rows.append([NM.point_area(p), p.province, p.city, p.section, p.name,
                     p.fa, p.ip, p.src_fa, p.install_date, p.bandwidth, p.cost])
    write_sheet(wb, "B افزودن",
                ["منطقه", "استان", "شهر", "بخش", "نام نقطه (لاتین)",
                 "نام نقطه (فارسی)", "IP", "منبع", "تاریخ نصب", "پهنای باند", "هزینه"],
                rows, widths=[11, 17, 15, 13, 36, 28, 16, 14, 13, 14, 14],
                title=f"➕ افزودن — {len(adds)} نقطه",
                subtitle="مشتری فعال است ولی در NOC هیچ ردیفی ندارد. اضافه شود.",
                empty_msg="چیزی برای افزودن نیست ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۱۳) B ویرایش (تفصیلی)
    # ═══════════════════════════════════════════════════════════════════════
    rows = []
    for p in sorted(pairs, key=lambda x: (x.score,)):
        g = gmap[p.gid]
        q = pts[p.point_index]
        if g.primary.body.strip().lower() == q.name.strip().lower():
            continue
        area, ev = NM.group_area(g, city_area, region_area)
        kind = "ظاهری" if re.sub(r"[^a-z0-9آ-ی]", "", M.name_key(g.primary.body)
                                 .replace("melal", "")) == \
                          re.sub(r"[^a-z0-9آ-ی]", "", M.name_key(q.name)
                                 .replace("melal", "")) else "اصلاح نام"
        rows.append([area, ev, kind, g.primary.body, q.name, q.fa, p.how,
                     pct(p.score), g.where, q.ip])
    write_sheet(wb, "B ویرایش",
                ["منطقه", "شاهد منطقه", "نوع", "نام فعلی در NOC",
                 "نام درست (جایگزین)", "نام فارسی", "دلیل تطبیق", "اطمینان",
                 "کجاست", "IP"],
                rows, widths=[11, 13, 11, 40, 40, 26, 24, 10, 18, 16],
                title=f"✏️ ویرایش — {len(rows)} نقطه",
                subtitle="همان نقطه است، ولی نامش در NOC غلط یا ناقص ثبت شده. "
                         "«ظاهری» = فقط فاصله/نقطه/پیشوند؛ «اصلاح نام» = املای غلط.",
                empty_msg="همهٔ نام‌ها درست‌اند ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۱۴) B موارد مشکوک
    # ═══════════════════════════════════════════════════════════════════════
    rows = []
    weak = [p for p in pairs if p.score < 0.90]
    for p in sorted(weak, key=lambda x: x.score):
        g = gmap[p.gid]
        q = pts[p.point_index]
        rows.append(["تطبیق ضعیف", pct(p.score), g.primary.body, q.name, q.fa,
                     p.how, g.where])
    # IP تکراری در ملاک
    ip_count = Counter(p.ip for p in pts if p.ip)
    for ip, n in ip_count.items():
        if n > 1:
            for p in pts:
                if p.ip == ip:
                    rows.append(["IP تکراری در ملاک", "—", p.name, p.fa,
                                 f"{n} ردیف با همین IP", p.src_fa, p.status_fa])
    write_sheet(wb, "B موارد مشکوک",
                ["نوع", "اطمینان", "نام در NOC", "نام در ملاک", "نام فارسی",
                 "دلیل/توضیح", "کجاست"],
                rows, widths=[22, 10, 38, 36, 24, 26, 20],
                title="موارد مشکوک و نیازمند بازبینی",
                subtitle=f"{len(rows)} مورد: تطبیق‌هایی با اطمینان کمتر از ۹۰٪ "
                         "و IPهای تکراری در فایل ملاک.",
                empty_msg="هیچ مورد مشکوکی نیست ✅")

    # ═══════════════════════════════════════════════════════════════════════
    # ۱۵) B مقایسهٔ تعدادی
    # ═══════════════════════════════════════════════════════════════════════
    cmp_rows = [
        ("کل ردیف‌های NOC", len(noc), len(pts), len(noc) - len(pts)),
        ("پس از یکتاسازی", len(groups), len(pts), len(groups) - len(pts)),
    ]
    ws = write_sheet(wb, "B مقایسه تعدادی",
                     ["شاخص", "NOC", "ملاک", "اختلاف"],
                     cmp_rows, widths=[34, 16, 16, 14],
                     title="مقایسهٔ تعدادی",
                     subtitle="عدد به‌تنهایی چیزی ثابت نمی‌کند؛ شیت‌های تفصیلی را ببینید.",
                     empty_msg="—")
    r = 4 + len(cmp_rows) + 2
    ws.cell(r - 1, 1, "— تفکیک بر اساس بخش —").font = BODY_BOLD
    ws.cell(r, 1, "بخش ملاک").font = HDR_FONT
    ws.cell(r, 1).fill = HDR_FILL
    ws.cell(r, 2, "تعداد").font = HDR_FONT
    ws.cell(r, 2).fill = HDR_FILL
    ws.cell(r, 3, "از این‌ها افزودنی").font = HDR_FONT
    ws.cell(r, 3).fill = HDR_FILL
    sec_add = Counter(p.section for p in adds)
    sec_all = Counter(p.section for p in pts)
    for i, (k, v) in enumerate(sec_all.most_common(), 1):
        ws.cell(r + i, 1, k).font = BODY_FONT
        ws.cell(r + i, 2, v).font = BODY_FONT
        ws.cell(r + i, 3, sec_add.get(k, 0)).font = BODY_FONT
        for j in (1, 2, 3):
            ws.cell(r + i, j).border = BORDER
            ws.cell(r + i, j).alignment = RTL

    # ── CSV ──
    import csv
    def dump(name, headers, rws):
        with open(OUT_CSV / name, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rws)

    dump("A_اختلاف_نام.csv",
         ["ردیف ما", "ردیف شرکت", "نام ما", "نام شرکت", "نام فارسی ما",
          "نام فارسی شرکت", "شبابست", "استان ما", "استان شرکت"],
         [[d["ours_row"], d["comp_row"], d["ours"], d["comp"], d["fa"],
           d["branch"], pct(d["sim"]), d["prov_ours"], d["prov_comp"]]
          for d in A["diffs"]])
    dump("A_فقط_در_شرکت.csv",
         ["ردیف", "Sub ID", "نام شعبه", "استان", "شهر", "منطقه", "وضعیت"],
         [[c.row, c.sid, c.branch, M.prov_fa(c.province), c.city, c.region,
           c.status_fa] for c in A["only_c"]])
    dump("B_حذف.csv", ["منطقه", "نام NOC", "شهر", "کجاست"],
         [[NM.group_area(g, city_area, region_area)[0], g.primary.body,
           g.primary.city, g.where] for g in del_g])
    dump("B_افزودن.csv", ["منطقه", "استان", "شهر", "بخش", "نام", "نام فارسی", "IP"],
         [[NM.point_area(p), p.province, p.city, p.section, p.name, p.fa, p.ip]
          for p in adds])

    wb.save(OUT_XLSX)
    print(f"→ {OUT_XLSX}")
    print(f"  شیت‌ها: {len(wb.sheetnames)} — {', '.join(wb.sheetnames)}")


if __name__ == "__main__":
    main()
