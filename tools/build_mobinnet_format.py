#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
فاز A — ساختن فایل درست مبین‌نت در قالب دقیقاً یکسان با mobinnet-melal.xlsx
=============================================================================

ورودی‌ها (منبع حقیقت — فایل شرکت، تفکیک‌شده):
  data/Mobinne/Radio.xlsx    ۲۲ ردیف — رادیوها (ساختمان مرکزی و دیتاسنتر)
  data/Mobinne/modem.xlsx  ۱۱۰۹ ردیف — بقیه (مودم)
  ─────────────────────────────────
  جمع                      ۱۱۳۱ ردیف  (= دقیقاً همان نقاط فایل شرکت قبلی)

قالب:
  data/Mobinne/mobinnet-melal.xlsx — ساختار، استایل، پنج بخش، ۱۶ ستون

روش (همان آسیاتک):
  قالب کپی می‌شود تا فونت/عرض/ارتفاع/راست‌به‌چپ ۱۰۰٪ یکی باشد؛ سپس ردیف‌های
  داده پاک و از صفر و پشت‌سرهم نوشته می‌شوند (بدون insert/delete که نواحی
  ادغام‌شده را به‌هم می‌ریزد).

بخش‌بندی (مرتب‌سازی خواسته‌شده):
  ۱ لینک های پرظرفیت-مراکز داده   ← ۲۲ رادیو
  ۲ خودپردازنقدی وغیر نقدی        ← ۹۴۳ (ATM / Cashless)
  ۳ مودم های دورکاری              ← ۳۵
  ۴ شبکه اینترنت مبین نت          ← ۰
  ۵ شعبه و دفتر (رادیو و مودم)     ← ۱۳۱ (Branch / Office / HQ / Pseudo-wire)

ستون‌ها (شبکه مبین نت 2):
  A ردیف · B استان · C شهر · D تاریخ نصب · E نام نقطه (لاتین)
  F کد شعبه · G پهنای باند جدید · H پهنای باند قدیم · I WAN IP
  J Tunnel IP · K LAN IP · L نوع کاربری · M نام نقطه (فارسی) · N هزینه
  O توضیحات · P آدرس

خروجی:
  data/Mobinne/mobinnet-melal-from-company.xlsx
"""
from __future__ import annotations

import re
import shutil
import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobinnet_core as M

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "Mobinne"
TEMPLATE = D / "mobinnet-melal.xlsx"
SRC_RADIO = D / "Radio.xlsx"
SRC_MODEM = D / "modem.xlsx"
SRC_FULL = D / "excel-file (1).xlsx"      # فقط برای غنی‌سازی استان/شهر رادیوها
OUT = D / "mobinnet-melal-from-company.xlsx"

SHEET_NET = "شبکه مبین نت 2"
SHEET_COL = "14050610جمع آوری مبین نت"

YELLOW = PatternFill("solid", fgColor="FFFFFF00")

# ترتیب بخش‌ها در شیت خروجی
ORDER = [M.S_LINK, M.S_ATM, M.S_DORKARI, M.S_INTERNET, M.S_BRANCH]


# ─────────────────────────────────────────────────────────────────────────────
def read_sheet(path: Path) -> list[dict]:
    wb = openpyxl.load_workbook(str(path), data_only=True)
    sh = wb["گزارش"] if "گزارش" in wb.sheetnames else wb.worksheets[0]
    hdr = [M.ns(sh.cell(1, c).value) for c in range(1, sh.max_column + 1)]
    out: list[dict] = []
    for r in range(2, sh.max_row + 1):
        if not M.ns(sh.cell(r, 1).value):
            continue
        d = {hdr[i]: sh.cell(r, i + 1).value for i in range(len(hdr))}
        d["_row"] = r
        out.append(d)
    wb.close()
    return out


def split_loc(loc: str) -> tuple[str, str]:
    """«Tehran - Tehran» → ('تهران','Tehran')"""
    loc = M.norm(loc)
    if not loc:
        return "", ""
    if " - " in loc:
        p, c = loc.split(" - ", 1)
    else:
        p, c = loc, ""
    return M.prov_fa(p), M.norm(c)


def enricher() -> dict[str, dict]:
    """نام → (موقعیت مکانی) از فایل کامل شرکت. Radio ستون موقعیت ندارد."""
    if not SRC_FULL.exists():
        return {}
    out: dict[str, dict] = {}
    for x in read_sheet(SRC_FULL):
        out.setdefault(M.flat_key(x.get("نام نقطه")), x)
    return out


def build_rows() -> list[dict]:
    radio = read_sheet(SRC_RADIO)
    modem = read_sheet(SRC_MODEM)
    full = enricher()
    rows: list[dict] = []

    radio_missing = 0
    for x in radio:
        prov, city = split_loc(x.get("موقعیت مکانی", ""))
        if not prov:                       # Radio ستون موقعیت ندارد
            src = full.get(M.flat_key(x.get("نام نقطه")))
            if src:
                prov, city = split_loc(src.get("موقعیت مکانی", ""))
            if not prov:
                radio_missing += 1
        rows.append(dict(
            src="Radio", src_row=x["_row"], name=M.norm(x.get("نام نقطه")),
            fa=M.norm(x.get("نام شعبه")), code="", prov=prov, city=city,
            band=M.norm(x.get("پهنای باند")), status=M.norm(x.get("وضعیت سرویس")),
            date=M.fa_date(x.get("تاریخ تحویل سرویس")),
            wan=M.ip_of(x.get("WAN IP")), lan=M.norm(x.get("LAN IP")),
            addr=M.norm(x.get("آدرس")), kind="Radio", is_radio=True,
        ))
    if radio_missing:
        print(f"  ⚠ {radio_missing} رادیو بدون استان/شهر (آدرس باقی می‌ماند)")

    for x in modem:
        prov, city = split_loc(x.get("موقعیت مکانی", ""))
        rows.append(dict(
            src="modem", src_row=x["_row"], name=M.norm(x.get("نام نقطه")),
            fa=M.norm(x.get("نام شعبه")), code=M.norm(x.get("کد شعبه")),
            prov=prov, city=city, band=M.norm(x.get("پهنای باند")),
            status=M.norm(x.get("وضعیت سرویس")),
            date=M.fa_date(x.get("تاریخ تحویل سرویس")),
            wan=M.ip_of(x.get("Wan IP")), lan=M.norm(x.get("LAN IP")),
            addr=M.norm(x.get("آدرس")), kind=M.norm(x.get("نوع کاربری")),
            is_radio=False,
        ))

    for d in rows:
        d["section"] = M.section_of(d["name"], d["kind"], d["is_radio"])

    # ── علامت‌گذاری ردیف‌های تکراری (نگه داشته می‌شوند) ──────────────────
    seen: dict[tuple, int] = {}
    for d in rows:
        sig = (M.flat_key(d["name"]), d["wan"], d["band"])
        d["dup"] = sig in seen
        if d["dup"]:
            d["dup_of"] = seen[sig]
        seen.setdefault(sig, d["src_row"])
    return rows


# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    rows = build_rows()
    dup = [d for d in rows if d["dup"]]
    print(f"ورودی: Radio={sum(1 for x in rows if x['src']=='Radio')} "
          f"modem={sum(1 for x in rows if x['src']=='modem')} "
          f"= {len(rows)}")
    if dup:
        print(f"  ⚠ {len(dup)} ردیف تکراری — نگه داشته می‌شود و علامت می‌خورد")
        for d in dup:
            print(f"     {d['name']} (منبع r{d['src_row']})")

    by_sec = {k: [d for d in rows if d["section"] == k] for k in ORDER}
    print("  بخش‌ها:", {k: len(v) for k, v in by_sec.items()})

    # ── قالب را کپی کن ────────────────────────────────────────────────────
    shutil.copyfile(TEMPLATE, OUT)
    wb = openpyxl.load_workbook(str(OUT))
    ws = wb[SHEET_NET]

    # استایل هر بخش را از قالب بردار (عنوان + سرصفحه + یک ردیف داده)
    pos: dict[str, int] = {}
    for r in range(1, ws.max_row + 1):
        a = M.norm(ws.cell(r, 1).value)
        for k, title in M.SECTION_TITLES.items():
            if a == title:
                pos[k] = r

    def grab(r):
        return {c: dict(value=ws.cell(r, c).value,
                        font=copy(ws.cell(r, c).font),
                        align=copy(ws.cell(r, c).alignment),
                        fmt=ws.cell(r, c).number_format,
                        border=copy(ws.cell(r, c).border),
                        fill=copy(ws.cell(r, c).fill))
                for c in range(1, 27)}

    tpl: dict[str, dict] = {}
    for k in M.SECTIONS:
        if k not in pos:
            continue
        t, h = pos[k], pos[k] + 1
        sample = None
        for r in range(h + 1, ws.max_row + 1):
            if any(M.norm(ws.cell(r, 1).value) == t2 for t2 in M.SECTION_TITLES.values()):
                break
            if M.ns(ws.cell(r, 1).value).isdigit():
                sample = grab(r)
                break
        tpl[k] = dict(title=grab(t), header=grab(h), row=sample,
                      height=ws.row_dimensions[h].height)

    if M.S_BRANCH not in tpl:                       # بخش پنجم را از ATM بساز
        bt = dict(tpl[M.S_ATM]["title"])
        bt[1] = dict(bt[1])
        bt[1]["value"] = M.SECTION_TITLES[M.S_BRANCH]
        tpl[M.S_BRANCH] = dict(title=bt, header=tpl[M.S_ATM]["header"],
                               row=tpl[M.S_ATM]["row"],
                               height=tpl[M.S_ATM]["height"])

    widths = {i: ws.column_dimensions[get_column_letter(i)].width
              for i in range(1, 27)
              if ws.column_dimensions[get_column_letter(i)].width}
    rtl = ws.sheet_view.rightToLeft
    heights = {k: v["height"] for k, v in tpl.items()}

    # ── شیت را کامل خالی کن ───────────────────────────────────────────────
    for rng in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(rng))
    ws.delete_rows(1, ws.max_row)

    def put(r, c, st, value=None):
        cell = ws.cell(r, c)
        cell.value = st["value"] if value is None else value
        cell.font = copy(st["font"])
        cell.alignment = copy(st["align"])
        cell.number_format = st["fmt"]
        cell.border = copy(st["border"])
        cell.fill = copy(st["fill"])

    # ── نوشتن: بخش، سرصفحه، داده‌ها — پشت‌سرهم ──────────────────────────
    cur, seq = 1, 0
    for k in ORDER:
        t = tpl[k]
        for c in range(1, 27):
            put(cur, c, t["title"][c])
        ws.row_dimensions[cur].height = t["height"]
        cur += 1
        for c in range(1, 27):
            put(cur, c, t["header"][c])
        ws.row_dimensions[cur].height = t["height"]
        cur += 1

        for d in by_sec[k]:
            seq += 1
            sty = t["row"] or tpl[M.S_ATM]["row"]
            for c in range(1, 27):
                if c in sty:
                    put(cur, c, sty[c], "")

            addr = d["addr"]
            if d["dup"]:
                addr = (addr + f"  ⚠ ردیف تکراری (همان منبع r{d['dup_of']})").strip()

            vals = {
                1: seq,
                2: d["prov"],
                3: d["city"],
                4: d["date"],
                5: d["name"],
                6: d["code"] or "---",
                7: d["band"],
                8: "",                       # پهنای باند قدیم — منبع ندارد
                9: d["wan"],
                10: "",                      # Tunnel IP — منبع ندارد
                11: d["lan"],
                12: d["kind"] or d["status"],
                13: d["fa"] if M.has_fa(d["fa"]) else "",
                14: "",                      # هزینه — منبع ندارد
                15: "",
                16: addr,
            }
            for c, v in vals.items():
                cell = ws.cell(cur, c)
                cell.value = v
                st = (sty or {}).get(c)
                if st:
                    cell.font = copy(st["font"])
                    cell.alignment = copy(st["align"])
                    cell.number_format = st["fmt"]
                    cell.border = copy(st["border"])
                    cell.fill = copy(st["fill"])
            if d["dup"]:
                for c in (2, 5, 16):
                    ws.cell(cur, c).fill = YELLOW
            ws.row_dimensions[cur].height = 24.75
            cur += 1

    # ── استایل شیت ────────────────────────────────────────────────────────
    for i, w in widths.items():
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.sheet_view.rightToLeft = rtl
    ws.auto_filter.ref = f"A1:R{cur - 1}"

    # ── شیت جمع‌آوری: منبع ردیف جمع‌آوری‌شده ندارد ────────────────────────
    ws2 = wb[SHEET_COL]
    ws2.delete_rows(4, max(0, ws2.max_row - 3))

    wb.save(OUT)

    print("\n" + "═" * 68)
    print(f"  خروجی: {OUT.name}")
    print(f"  {seq} ردیف در {len(ORDER)} بخش:")
    for k in ORDER:
        n = len(by_sec[k])
        print(f"     {M.SECTION_TITLES[k]:32} {n:5}")
    print(f"  شماره‌گذاری: ۱..{seq}    ردیف شیت: {cur - 1}")
    print("═" * 68)


if __name__ == "__main__":
    main()
