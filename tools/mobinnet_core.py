#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
هستهٔ کار مبین‌نت
=================

سه فایل:
  • فایل ما        : data/Mobinne/mobinnet-melal.xlsx
        شیت «شبکه مبین نت 2»  → بخش‌های: لینک‌های پرظرفیت / خودپرداز و کش‌لس /
                                 مودم‌های دورکاری / شبکه اینترنت (۱۴+۸۹۹+۴۹+۳ ردیف)
        شیت «14050610جمع آوری مبین نت» → نقاط جمع‌آوری‌شده (۳۴۵ ردیف)
  • فایل شرکت      : data/Mobinne/Mobinnet-compani-.xls  (۱ شیت، ۱۱۴۷ ردیف)
        تاریخچهٔ رویداد هر نقطه در ستون «توضیحات»:
          IN-<تاریخ><شماره> : Installation   (نصب)
          CH-…              : ServiceChange  (تغییر سرویس)
          RE-…              : Relocation     (جابه‌جایی)
          BI-…              : InfoChange     (تغییر اطلاعات)
          RO-…              : Roundup        (جمع‌آوری)
        تاریخ داخل شمارهٔ رویداد است: 140507253748 → 1405/07/25
  • وضعیت NOC      : data/Mobinne/mobinnet-noc.xlsx (۴ شیت، ۱۱۶۳ ردیف)

قواعد استخراج که با شواهد تثبیت شدند (به `docs/mobinnet-method.md` رجوع شود):
  1) وضعیت هر نقطه = آخرین رویداد نوشته‌شده در ستون توضیحات.
     «Roundup» ⇒ جمع‌آوری‌شده، بقیه/خالی ⇒ فعال.
  2) ستون «هزینه جمع آوری» در ۲۶ ردیف پر است؛ هر ۲۶ ردیف Roundup هستند
     ⇒ تأیید مستقل قاعدهٔ بالا.
  3) در هیچ ردیفی رویداد غیر-Roundup بعد از Roundup نیامده ⇒ سازگار.
  4) فایل ما در بخش «شبکه» فقط نقاط ATM/کش‌لس دارد (۹۰۰ ردیف بخش خودپرداز)،
     پس ۱۰۹ ردیف ServiceChange شرکت که در فایل ما نیستند، همه «مودم دورکاری» و
     «شعبه» هستند (پورتال/شعبه، نه خودپرداز) — به‌درستی جزو لیست افزودن نیستند.
  5) فایل ما نقطه‌ای را ندارد که در فایل شرکت اصلاً وجود نداشته باشد، به‌جز
     ۱۴ لینک مراکز داده + ۳ لینک اینترنت + ۴۹ مودم دورکاری + چند نقطهٔ قدیمی.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
import xlrd
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
F_OURS = ROOT / "data" / "Mobinne" / "mobinnet-melal.xlsx"
F_COMP = ROOT / "data" / "Mobinne" / "excel-file (1).xlsx"
F_COMP_OLD = ROOT / "data" / "Mobinne" / "Mobinnet-compani-.xls"  # آرشیو، دیگر استفاده نمی‌شود
F_NOC = ROOT / "data" / "Mobinne" / "mobinnet-noc.xlsx"

SHEET_NET = "شبکه مبین نت 2"
SHEET_COL = "14050610جمع آوری مبین نت"

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
AR_LETTERS = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "أ": "ا", "إ": "ا",
                            "ؤ": "و", "ة": "ه", "\u200c": " "})

# ─────────────────────────────────────────────────────────────────────────────
# نرمال‌سازی
# ─────────────────────────────────────────────────────────────────────────────


def norm(s) -> str:
    if s is None:
        return ""
    s = str(s).translate(FA_DIGITS).translate(AR_LETTERS)
    s = s.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()


def strip_sub_id(s: str) -> str:
    """شمارهٔ اشتراک انتهایی را برمی‌دارد: melal-x-8743-413862 → melal-x-8743"""
    return re.sub(r"-\s*\d{4,7}\s*$", "", norm(s)).strip()


_PREFIX = re.compile(r"^(melal|mellal|mobinnet|moasese\s*melal|moaseseh)\b[\s\-_.]*", re.I)


def name_key(s: str) -> str:
    """کلید لاتین نام نقطه — یکسان‌سازی کامل."""
    t = strip_sub_id(s)
    t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t)          # camelCase
    t = re.sub(r"(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])", " ", t)
    t = t.lower()
    t = re.sub(r"\b(melal|mellal|mobinnet|moasese|moasseh|moaseseh|hq)\b", "", t)
    t = re.sub(r"[^a-z0-9آ-ی]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def flat_key(s: str) -> str:
    return re.sub(r"[^a-z0-9آ-ی]+", "", name_key(s))


def fa_key(s: str) -> str:
    t = norm(s)
    t = re.sub(r"[-_–—]", " ", t)
    t = re.sub(r"\b(ملل|مبین\s*نت|مبیننت)\b", " ", t)
    t = re.sub(r"[^آ-ی0-9a-zA-Z ]+", " ", t)
    t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t).lower()
    return re.sub(r"\s+", " ", t).strip()


def number(s) -> float:
    t = norm(s).replace(",", "")
    t = re.sub(r"[^\d.]", "", t)
    try:
        return float(t)
    except ValueError:
        return 0.0


def fa_date(s: str) -> str:
    """'1405 - 7 - 25' → '1405/07/25'"""
    m = re.search(r"(\d{4})\s*[-/]\s*(\d{1,2})\s*[-/]\s*(\d{1,2})", norm(s))
    return f"{m.group(1)}/{int(m.group(2)):02d}/{int(m.group(3)):02d}" if m else ""


def ip_of(s: str) -> str:
    m = re.search(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?:/(\d{1,2}))?", norm(s))
    return f"{m.group(1)}/{m.group(2)}" if m and m.group(2) else (m.group(1) if m else "")


# ─────────────────────────────────────────────────────────────────────────────
# مدل‌ها
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Event:
    code: str        # IN / CH / RO / RE / BI
    date: str        # 1405/07/25
    verb: str        # Installation / …

    @property
    def is_collect(self) -> bool:
        return self.verb.lower().startswith("round")


VERB_FA = {
    "Installation": "نصب",
    "ServiceChange": "تغییر سرویس",
    "Relocation": "جابه‌جایی",
    "InfoChange": "تغییر اطلاعات",
    "Roundup": "جمع‌آوری",
    "": "—",
}


@dataclass
class MasterRow:
    """یک ردیف از فایل خودمان."""
    sheet: str            # شبکه / جمع‌آوری
    section: str          # بخش (خودپرداز / مودم دورکاری / لینک پرظرفیت / اینترنت / جمع‌آوری)
    row: int
    name: str
    fa: str               # نام فارسی نقطه
    ip: str
    province: str
    city: str
    service: str          # ATM / Cashless / …
    bandwidth: str
    cost: str
    status_note: str      # ستون توضیحات/وضعیت
    key: str = ""
    flat: str = ""
    fak: str = ""

    def __post_init__(self):
        self.key = name_key(self.name)
        self.flat = flat_key(self.name)
        self.fak = fa_key(self.fa)

    @property
    def is_collected_sheet(self) -> bool:
        return self.sheet == "جمع‌آوری"


@dataclass
class CompanyRow:
    """یک ردیف از فایل شرکت مبین‌نت."""
    row: int
    sid: str
    branch: str
    province: str
    city: str
    region: str
    delivery: str
    bandwidth: str
    charge: float
    install: float
    equip: float
    collect: float
    note: str
    events: list[Event] = field(default_factory=list)
    key: str = ""
    flat: str = ""
    fak: str = ""
    # فیلدهای فایل اکسل جدید (خالی برای فایل قدیمی)
    lan_ip: str = ""
    wan_ip: str = ""
    kind: str = ""              # نوع کاربری: ATM / Cashless / Branch / Office / HQ
    status_service: str = ""    # وضعیت سرویس (همیشه «فعال» در این فایل)
    address: str = ""
    agent: str = ""
    phone: str = ""
    sid_code: str = ""          # کد شعبه
    mac: str = ""               # Mac-Address

    def __post_init__(self):
        self.key = name_key(self.sid)
        self.flat = flat_key(self.sid)
        # «نام شعبه» در فایل اکسل جدید کد کوتاه است (Backup HQ-M / MW HQ)،
        # نه نام فارسی نقطه. فقط اگر فارسی واقعی باشد معیار تطبیق می‌شود.
        b = self.branch or ""
        self.fak = fa_key(b) if len(re.findall(r"[آ-ی]", b)) >= 4 else ""

    @property
    def last(self) -> Event | None:
        return self.events[-1] if self.events else None

    @property
    def status(self) -> str:
        e = self.last
        if e is None:
            # فایل اکسل جدید ستون تاریخچه ندارد؛ «وضعیت سرویس» تنها شاهد است.
            if self.status_service:
                return ("COLLECTED" if "جمع" in self.status_service
                        else "ACTIVE")
            return "UNKNOWN"
        return "COLLECTED" if e.is_collect else "ACTIVE"

    @property
    def status_fa(self) -> str:
        return {"ACTIVE": "فعال", "COLLECTED": "جمع‌آوری‌شده",
                "UNKNOWN": "نامعلوم"}[self.status]

    @property
    def first_install(self) -> str:
        for e in self.events:
            if e.verb == "Installation":
                return e.date
        for e in self.events:
            if not e.is_collect:
                return e.date
        # فایل اکسل جدید: تاریخ تحویل سرویس (~/دقیقه) ≈ تاریخ نصب
        if self.delivery:
            return self.delivery.split()[0]
        return ""

    @property
    def collect_date(self) -> str:
        for e in reversed(self.events):
            if e.is_collect:
                return e.date
        return ""


@dataclass
class NocRow:
    sheet: str
    row: int
    raw: str
    body: str
    city: str
    region_code: str
    kind: str
    key: str = ""
    flat: str = ""

    def __post_init__(self):
        self.key = name_key(self.body)
        self.flat = flat_key(self.body)


# ─────────────────────────────────────────────────────────────────────────────
# خواندن فایل شرکت
# ─────────────────────────────────────────────────────────────────────────────
EV_RE = re.compile(r"(IN|CH|RO|RE|BI)-(\d{6,})\s*:\s*([A-Za-z]+)")


def event_date(digits: str) -> str:
    if len(digits) < 8:
        return ""
    y, mo, d = digits[0:2], digits[2:4], digits[4:6]
    try:
        if not (1 <= int(mo) <= 12 and 1 <= int(d) <= 31):
            return ""
    except ValueError:
        return ""
    return f"14{y}/{mo}/{d}"


def load_company() -> list[CompanyRow]:
    """فایل مبین‌نت — `excel-file (1).xlsx`، شیت «گزارش»، ۱۹ ستون.

    چیدمان (۱-based):
      ۱ نام نقطه · ۲ کد شعبه · ۳ نام نماینده · ۴ ایمیل · ۵ تلفن · ۶ آدرس
      ۷ موقعیت مکانی («Province - City») · ۸ پهنای باند · ۹ وضعیت سرویس
      ۱۰ تاریخ تحویل سرویس · ۱۱ Wan IP · ۱۲ LAN IP · ۱۳ Mac-Address
      ۱۴ عرض جغرافیایی · ۱۵ طول جغرافیایی · ۱۶ BTS-info · ۱۷ نوع سرویس
      ۱۸ نوع کاربری · ۱۹ نام شعبه

    تفاوت با فایل قدیمی (`Mobinnet-compani-.xls`):
      · ستون «توضیحات» (تاریخچهٔ رویداد) ندارد ⇒ وضعیت از «وضعیت سرویس»
        خوانده می‌شود (همه «فعال») و تاریخ تحویل از ستون ۱۰.
      · استان و شهر در یک ستون‌اند («Tehran - Tehran») و باید شکسته شوند.
      · LAN IP دارد که مستقیماً با IP فایل ما قابل تطبیق است.
    """
    wb = openpyxl.load_workbook(str(F_COMP), data_only=True)
    ws = wb["گزارش"] if "گزارش" in wb.sheetnames else wb.worksheets[0]
    out: list[CompanyRow] = []

    for r in range(2, ws.max_row + 1):
        v = [norm(ws.cell(r, c).value) for c in range(1, 20)]
        if not any(v):
            continue

        loc = v[6]
        if " - " in loc:
            prov_raw, city_raw = loc.split(" - ", 1)
        elif "-" in loc and loc.count("-") == 1:
            prov_raw, city_raw = loc.split("-", 1)
        else:
            # مثل «Kohgeluyeh va Boyer-Ahmad - Gachsaran» — اولین تقاطع را بگیر
            parts = loc.split("-")
            prov_raw, city_raw = (parts[0], "-".join(parts[1:])) if len(parts) > 1 else (loc, "")
        province = prov_fa(prov_raw.strip())
        delivery = v[9]

        out.append(CompanyRow(
            row=r,
            sid=v[0],                       # نام نقطه
            branch=v[18] or v[0],           # نام شعبه (اگر خالی بود، نام نقطه)
            province=province,
            city=city_raw.strip(),
            region=v[15],                   # BTS-info (نزدیک‌ترین معادل «منطقه»)
            delivery=delivery,
            bandwidth=v[7],
            charge=0.0,
            install=0.0,
            equip=0.0,
            collect=0.0,
            note=v[16],                     # نوع سرویس (VPN / Internet)
            events=[],
            # فیلدهای تازه — با getattr قابل استفاده‌اند
            lan_ip=ip_of(v[11]),
            wan_ip=ip_of(v[10]),
            kind=v[17],                     # نوع کاربری: ATM/Cashless/Branch/…
            status_service=v[8],            # وضعیت سرویس
            address=v[5],
            agent=v[2],
            phone=v[4],
            sid_code=v[1],                  # کد شعبه
            mac=v[12],                      # Mac-Address
        ))
    wb.close()
    return out


# ─────────────────────────────────────────────────────────────────────────────
# خواندن فایل ما
# ─────────────────────────────────────────────────────────────────────────────
SECTION_OF_HEADER = {
    "لینک های پرظرفیت-مراکز داده": "لینک پرظرفیت (مرکز داده)",
    "خودپردازنقدی وغیر نقدی": "خودپرداز / کش‌لس",
    "مودم های دورکاری": "مودم دورکاری",
    "شبکه اینترنت مبین نت": "لینک اینترنت",
}
SECTION_SHORT = {
    "خودپرداز / کش‌لس": "خودپرداز",
    "مودم دورکاری": "دورکاری",
    "لینک پرظرفیت (مرکز داده)": "لینک پرظرفیت",
    "لینک اینترنت": "اینترنت",
    "جمع‌آوری": "جمع‌آوری",
}


def load_ours() -> list[MasterRow]:
    wb = openpyxl.load_workbook(str(F_OURS), data_only=True)
    out: list[MasterRow] = []

    # ── شیت شبکه ──
    ws = wb[SHEET_NET]
    section = ""
    for r in range(1, ws.max_row + 1):
        c1 = norm(ws.cell(r, 1).value)
        if c1 in SECTION_OF_HEADER:
            section = SECTION_OF_HEADER[c1]
            continue
        if c1 in ("ردیف", "ردیف "):
            continue
        name = norm(ws.cell(r, 5).value)
        if not name:
            continue
        out.append(MasterRow(
            sheet="شبکه", section=SECTION_SHORT.get(section, section or "؟"), row=r,
            name=name, fa=norm(ws.cell(r, 13).value),
            ip=ip_of(ws.cell(r, 9).value), province=norm(ws.cell(r, 2).value),
            city=norm(ws.cell(r, 3).value), service=norm(ws.cell(r, 12).value),
            bandwidth=norm(ws.cell(r, 7).value),
            cost=norm(ws.cell(r, 14).value),
            status_note=norm(ws.cell(r, 16).value) or norm(ws.cell(r, 11).value),
        ))

    # ── شیت جمع‌آوری ── (سه بلوک با چیدمان متفاوت؛ ستون‌ها از روی محتوا تشخیص داده می‌شوند)
    ws = wb[SHEET_COL]
    IPRE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}/\d{1,2}$")
    BWRE = re.compile(r"^\d+\s*(Kbps|Kb|Mb|Mbps|Gbps|Gb)\b", re.I)
    SKIP_HDR = {"ردیف", "جمع آوری", "خودپردازنقدی وغیر نقدی"}

    def _isip(v: str) -> bool:
        return bool(IPRE.match(v))

    def _isbw(v: str) -> bool:
        return bool(BWRE.match(v)) or bool(re.match(r"^(LTE|بیسیم|wireless)", v, re.I))

    def _latin(v: str) -> int:
        return len(re.findall(r"[A-Za-z]", v))

    def _fa(v: str) -> int:
        return len(re.findall(r"[آ-ی]", v))

    for r in range(1, ws.max_row + 1):
        cells = {c: norm(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)}
        if cells.get(1, "") in SKIP_HDR:
            continue
        if not cells.get(1, "") and not any(cells.get(c) for c in range(2, 9)):
            continue

        # نام لاتین: هر ستون ۲..۶ که لاتین دارد و IP/پهنای‌باند/استان نیست
        name_col = prov_col = fa_col = 0
        for c in range(2, 7):
            v = cells.get(c, "")
            if not v or _isip(v) or _isbw(v) or _fa(v) > 2:
                continue
            if _latin(v) >= 4:
                name_col = c
                break
        if not name_col:
            # بلوک قدیمی: نام فارسی در ستون ۲
            v = cells.get(2, "")
            if v and _fa(v) >= 2 and not _isbw(v) and not _isip(v):
                fa_col = 2
        if not name_col and not fa_col:
            continue

        # استان: ستون ۲ وقتی نام در ستون ۳+ است و مقدارش دقیقاً یک استان است
        if name_col >= 3:
            v2 = cells.get(2, "")
            if v2 and prov_fa(v2):
                prov_col = 2

        # IP: اولین ستون ۵..۱۰ که شکل IP دارد (ترجیح LAN)
        ip = ""
        for c in range(5, 11):
            v = cells.get(c, "")
            if _isip(v):
                ip = v
                break
        if not ip:
            for c in range(2, ws.max_column + 1):
                v = cells.get(c, "")
                if _isip(v):
                    ip = v
                    break

        fa = ""
        fo = fa_col if fa_col else (name_col + 1)
        if _fa(cells.get(fo, "")) >= 2:
            fa = cells.get(fo, "")
        if not fa:
            for c in range(2, ws.max_column + 1):
                if c == name_col or c == prov_col:
                    continue
                v = cells.get(c, "")
                if (_fa(v) >= 2 and not _isbw(v) and "جمع" not in v
                        and not _isip(v.replace("قطع است", "").strip())
                        and not v.startswith(("قطع", "تایید", "طی "))):
                    fa = v
                    break

        bw = ""
        for c in range(2, ws.max_column + 1):
            v = cells.get(c, "")
            if _isbw(v) and not v.upper().startswith(("LTE", "بیسیم")):
                bw = v
                break

        svc = ""
        for c in range(2, ws.max_column + 1):
            v = cells.get(c, "")
            if v.lower() in ("atm", "cashless", "branch", "cash"):
                svc = v
                break

        name = cells.get(name_col, "") if name_col else fa
        if not name:
            continue

        out.append(MasterRow(
            sheet="جمع‌آوری", section="جمع‌آوری", row=r,
            name=name, fa=fa, ip=ip,
            province=prov_fa(cells.get(prov_col, "")) if prov_col else "",
            city="", service=svc, bandwidth=bw,
            cost=cells.get(9, ""), status_note=cells.get(11, ""),
        ))
    wb.close()
    return out


# ─────────────────────────────────────────────────────────────────────────────
# خواندن NOC
# ─────────────────────────────────────────────────────────────────────────────
KINDS = r"(ATM|Cashless|CASH|CashLess|Cash\s*less)"
CITY_TAIL = re.compile(r"--\s*([A-Za-z][A-Za-z .\-]*?)\s*-\s*" + KINDS + r"\s*$", re.I)
KIND_TAIL = re.compile(r"\s*-?\s*" + KINDS + r"\s*$", re.I)
REG_A = re.compile(r"^A-(\d{3,4})-(\d+)-")
REG_B = re.compile(r"^A-(\d{3,4})-")


def split_noc(raw: str) -> tuple[str, str, str, str]:
    """NOC raw → (بدنه، شهر، کد منطقه، نوع)"""
    h = norm(raw)
    city = kind = ""
    m = CITY_TAIL.search(h)
    if m:
        city, kind = m.group(1).strip(), m.group(2)
        h = h[:m.start()]
    else:
        m = KIND_TAIL.search(h)
        if m:
            kind = m.group(1)
            h = h[:m.start()]
    reg = ""
    m = REG_A.match(h)
    if m:
        reg = m.group(1)
        h = h[m.end():]
    else:
        m = REG_B.match(h)
        if m:
            reg = m.group(1)
            h = h[m.end():]
    return h.strip(" -"), city, reg, kind


def load_noc() -> tuple[list[NocRow], dict[str, int]]:
    wb = openpyxl.load_workbook(str(F_NOC), data_only=True)
    out: list[NocRow] = []
    per_sheet: dict[str, int] = {}
    for ws in wb.worksheets:
        n = 0
        for r in range(1, ws.max_row + 1):
            v = ws.cell(r, 1).value
            if not v:
                continue
            raw = norm(v)
            if raw.lower() == "host":
                continue
            body, city, reg, kind = split_noc(raw)
            if not body:
                continue
            out.append(NocRow(ws.title, r, raw, body, city, reg, kind))
            n += 1
        per_sheet[ws.title] = n
    wb.close()
    return out, per_sheet


# ─────────────────────────────────────────────────────────────────────────────
# تطبیق دو فایل (ما ↔ شرکت)
# ─────────────────────────────────────────────────────────────────────────────
TH_STRONG = 92     # تطبیق پذیرفته‌شده
TH_WEAK = 84       # کاندید ضعیف (فقط برای «ویرایش»)


@dataclass
class Pair:
    master_index: int
    company_index: int
    score: float
    how: str


def match_master_company(masters: list[MasterRow],
                         companies: list[CompanyRow]) -> list[Pair]:
    """
    تطبیق یک‌به‌یک با شواهد چندلایه:
      کلید نام دقیق / کلید تخت / نام فارسی دقیق  → امتیاز ۱۰۰
      شباهت واژه‌ای (token_set) فارسی یا لاتین      → امتیاز ۵۰..۹۹
      شهر یکسان                                     → +۳
      استان یکسان                                   → +۳
    """
    # ایندکس‌های دقیق
    by_key: dict[str, list[int]] = defaultdict(list)
    by_flat: dict[str, list[int]] = defaultdict(list)
    by_fak: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(companies):
        for d, k in ((by_key, c.key), (by_flat, c.flat), (by_fak, c.fak)):
            if k:
                d[k].append(i)

    pairs: list[Pair] = []
    used_c: set[int] = set()

    # ── مرحلهٔ ۱: تطبیق دقیق ──
    for mi, m in enumerate(masters):
        cands: list[tuple[int, int]] = []      # (index, priority)
        for idx in by_fak.get(m.fak, []) if m.fak else []:
            cands.append((idx, 3))
        for idx in by_key.get(m.key, []) if m.key else []:
            cands.append((idx, 2))
        for idx in by_flat.get(m.flat, []) if m.flat else []:
            cands.append((idx, 1))
        cands = [(i, p) for i, p in cands if i not in used_c]
        if not cands:
            continue
        cands.sort(key=lambda t: (-t[1], companies[t[0]].row))
        ci = cands[0][0]
        used_c.add(ci)
        how = {3: "نام فارسی یکسان", 2: "نام لاتین یکسان", 1: "نام بدون فاصله یکسان"}[cands[0][1]]
        pairs.append(Pair(mi, ci, 100.0, how))

    # ── مرحلهٔ ۲: شباهت واژه‌ای برای باقی‌مانده‌ها ──
    free_c = [i for i in range(len(companies)) if i not in used_c]
    matched_m = {p.master_index for p in pairs}
    if free_c:
        cand_text = [(i, f"{companies[i].key} | {companies[i].fak}") for i in free_c]
        for mi, m in enumerate(masters):
            if mi in matched_m:
                continue
            mine = f"{m.key} | {m.fak}"
            best = (0.0, -1)
            for i, txt in cand_text:
                if i in used_c:
                    continue
                s = max(fuzz.token_set_ratio(m.key, companies[i].key) if m.key and companies[i].key else 0,
                        fuzz.token_set_ratio(m.fak, companies[i].fak) if m.fak and companies[i].fak else 0)
                if s > best[0]:
                    best = (s, i)
            if best[1] < 0 or best[0] < TH_WEAK:
                continue
            bom = 0
            c = companies[best[1]]
            if m.city and c.city and m.city.lower() == c.city.lower():
                bom += 3
            if m.province and c.province and m.province.lower() == c.province.lower():
                bom += 3
            score = min(99.0, best[0] + bom)
            if score >= TH_STRONG:
                used_c.add(best[1])
                pairs.append(Pair(mi, best[1], score, "شباهت نام"))
    return pairs


# ─────────────────────────────────────────────────────────────────────────────
# منطقه
# ─────────────────────────────────────────────────────────────────────────────
PROV_TO_AREA = {
    # Area 1
    "خراسان رضوی": "Area 1", "خراسان جنوبی": "Area 1", "خراسان شمالی": "Area 1",
    "گلستان": "Area 1", "سیستان و بلوچستان": "Area 1",
    # Area 2
    "تهران": "Area 2",
    # Area 3
    "خوزستان": "Area 3", "اردبیل": "Area 3", "آذربایجان شرقی": "Area 3",
    "آذربایجان غربی": "Area 3", "کرمانشاه": "Area 3", "ایلام": "Area 3",
    "کردستان": "Area 3", "همدان": "Area 3", "مرکزی": "Area 3", "لرستان": "Area 3",
    "قم": "Area 3", "قزوین": "Area 3", "زنجان": "Area 3", "البرز": "Area 3",
    # Area 4
    "اصفهان": "Area 4", "چهارمحال و بختیاری": "Area 4", "یزد": "Area 4",
    "کرمان": "Area 4", "هرمزگان": "Area 4", "فارس": "Area 4", "بوشهر": "Area 4",
    "کهگیلویه و بویراحمد": "Area 4", "سمنان": "Area 4", "مازندران": "Area 4",
    "گیلان": "Area 4",
}

# نام استان‌های شرکت (لاتین) → فارسی
COMP_PROV_FA = {
    "tehran": "تهران", "khorasan razavi": "خراسان رضوی", "khorasan shomali": "خراسان شمالی",
    "khorasan jonubi": "خراسان جنوبی", "fars": "فارس", "mazandaran": "مازندران",
    "semnan": "سمنان", "sistan va baluchestan": "سیستان و بلوچستان", "khuzestan": "خوزستان",
    "azarbaijan sharghi": "آذربایجان شرقی", "azarbaijan gharbi": "آذربایجان غربی",
    "qazvin": "قزوین", "esfahan": "اصفهان", "kerman": "کرمان", "lorestan": "لرستان",
    "gilan": "گیلان", "bushehr": "بوشهر", "ardabil": "اردبیل", "alborz": "البرز",
    "markazi": "مرکزی", "golestan": "گلستان", "kermanshah": "کرمانشاه",
    "hormozgan": "هرمزگان", "yazd": "یزد", "hamedan": "همدان",
    "chaharmahal va bakhtiari": "چهارمحال و بختیاری", "zanjan": "زنجان", "qom": "قم",
    "kohgeluyeh va boyer-ahmad": "کهگیلویه و بویراحمد", "ilam": "ایلام",
}


PROV_CANON = {
    # استان‌های رسمی — کلید: شکل نرمال‌شده
    "تهران": "تهران", "آذربایجان شرقی": "آذربایجان شرقی",
    "آذربایجان غربی": "آذربایجان غربی", "اذربایجان شرقی": "آذربایجان شرقی",
    "اذربایجان غربی": "آذربایجان غربی", "آذر غربی": "آذربایجان غربی",
    "آذر شرقی": "آذربایجان شرقی", "اردبیل": "اردبیل", "اصفهان": "اصفهان",
    "البرز": "البرز", "ایلام": "ایلام", "بوشهر": "بوشهر",
    "تهران بزرگ": "تهران", "چهارمحال و بختیاری": "چهارمحال و بختیاری",
    "چهارمحال وبختیاری": "چهارمحال و بختیاری",
    "چهار محال و بختیاری": "چهارمحال و بختیاری",
    "خراسان جنوبی": "خراسان جنوبی", "خراسان رضوی": "خراسان رضوی",
    "خراسان شمالی": "خراسان شمالی", "خوزستان": "خوزستان", "زنجان": "زنجان",
    "سمنان": "سمنان", "سیستان و بلوچستان": "سیستان و بلوچستان",
    "سیستان وبلوچستان": "سیستان و بلوچستان",
    "سیستان و بلوچستان ": "سیستان و بلوچستان",
    "فارس": "فارس", "قزوین": "قزوین", "قم": "قم", "کردستان": "کردستان",
    "کرمان": "کرمان", "کرمانشاه": "کرمانشاه",
    "کهگیلویه و بویراحمد": "کهگیلویه و بویراحمد",
    "کهکلویه وبویراحمد": "کهگیلویه و بویراحمد",
    "کهگیلویه وبویراحمد": "کهگیلویه و بویراحمد",
    "گلستان": "گلستان", "گیلان": "گیلان", "لرستان": "لرستان",
    "مازندران": "مازندران", "مرکزی": "مرکزی", "هرمزگان": "هرمزگان",
    "همدان": "همدان", "یزد": "یزد",
}


def prov_fa(p: str) -> str:
    """
    استان را به شکل رسمی فارسی برمی‌گرداند.
    اگر مقدار، استان نبود (مثلاً در بخش «مودم دورکاری» ستون استان در واقع
    نام شخص است) → رشتهٔ خالی. این کار جلوی Area اشتباه را می‌گیرد.
    """
    raw = norm(p)
    if not raw:
        return ""
    t = raw.lower()
    if t in COMP_PROV_FA:
        return COMP_PROV_FA[t]
    for k, v in COMP_PROV_FA.items():
        if len(t) >= 4 and (t.startswith(k) or k.startswith(t)):
            return v
    t2 = re.sub(r"\s+", " ", raw)
    if t2 in PROV_CANON:
        return PROV_CANON[t2]
    t3 = t2.replace(" ", "")
    for k, v in PROV_CANON.items():
        if k.replace(" ", "") == t3:
            return v
    return ""


def area_of_prov(p: str) -> str:
    pr = prov_fa(p)
    return PROV_TO_AREA.get(pr, "بدون منطقه")


# ─────────────────────────────────────────────────────────────────────────────
# شهر ⟷ استان — یادگیری از فایل شرکت
# ─────────────────────────────────────────────────────────────────────────────
def learn_city_province(comp: "list[CompanyRow]") -> dict[str, str]:
    """شهر → استانی که فایل شرکت برایش می‌گوید (رأی اکثریت).

    در فایل ما ۱۰۰ نقطه ستون استانشان «تهران» است در حالی که شهرشان
    مثلاً «Zahedan» یا «Kazerun» است. ستون شهر درست است، ستون استان نه.
    """
    from collections import Counter, defaultdict
    votes: dict[str, Counter] = defaultdict(Counter)
    for c in comp:
        if not c.city or not c.province:
            continue
        k = c.city.strip().lower()
        votes[k][c.province] += 1
    return {k: v.most_common(1)[0][0] for k, v in votes.items()
            if v.most_common(1)[0][1] >= 2}


def fix_province(province: str, city: str,
                 city_prov: dict[str, str]) -> tuple[str, bool]:
    """(استان درست، آیا تصحیح شد؟)

    فقط وقتی تصحیح می‌کند که شهر در فایل شرکت با یک استان پایدار شناخته
    شده باشد **و** استانِ فعلی با آن نسازد.
    """
    if not city:
        return province, False
    k = city.strip().lower()
    right = city_prov.get(k, "")
    if not right:
        return province, False
    cur = prov_fa(province)
    if cur == right:
        return province, False
    # استانی که خودِ شهر در نامش دارد (مثل «مشهد» ⊂ «خراسان رضوی» نه) —
    # فقط وقتی عوض می‌کنیم که استان فعلی خالی یا «تهران» باشد یا شهر
    # در استانِ دیگر با رأی قاطع باشد.
    return right, True
