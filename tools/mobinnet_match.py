#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ساختن فایل ملاک مبین‌نت و تطبیق سه‌طرفه
=======================================

قاعدهٔ ملاک — همان قاعدهٔ آسیاتک:
    فایل ما (mobinnet-melal.xlsx) درست است و ۱۰۰٪ ملاک.
    فایل شرکت دو کار می‌کند:
      ۱) نقاطی را که در فایل ما نیستند اضافه می‌کند (اگر فعال باشند)
      ۲) تاریخ جمع‌آوری و تاریخ نصب را برای نقاط مشترک می‌دهد
    ولی هیچ‌وقت نقطه‌ای را که در فایل ما هست حذف نمی‌کند.

سه دستهٔ نقطه در ملاک:
    A) در «شبکه» فایل ما و فعال          → فعال   (شیت خودپرداز/دورکاری/لینک)
    B) در «جمع‌آوری» فایل ما               → جمع‌آوری‌شده
    C) فقط در فایل شرکت و فعال             → فعال   (نقطهٔ جدید که ما نداشتیم)

نکتهٔ مهم: ۳۴۵ ردیف شیت «جمع‌آوری» فایل ما همان نقاطی هستند که NOC هنوز
دارد؛ پس مبنای «حذف» در NOC همین‌ها + نقاطی هستند که کلاً در ملاک نیستند.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import mobinnet_core as M

ROOT = Path(__file__).resolve().parents[1]


# ═════════════════════════════════════════════════════════════════════════════
# ۱) رکورد یکپارچهٔ ملاک
# ═════════════════════════════════════════════════════════════════════════════
@dataclass
class Point:
    name: str
    fa: str
    province: str = ""
    city: str = ""
    ip: str = ""
    service: str = ""
    bandwidth: str = ""
    section: str = ""
    status: str = "ACTIVE"          # ACTIVE / COLLECTED
    collect_date: str = ""
    install_date: str = ""
    cost: str = ""
    src: str = ""                    # شبکه / جمع‌آوری / شرکت
    ours_row: str = ""
    company_row: int = 0
    company_sid: str = ""
    company_branch: str = ""
    company_status: str = ""         # ACTIVE / COLLECTED / UNKNOWN
    key: str = ""
    flat: str = ""
    fak: str = ""
    cityk: str = ""
    sig: set[str] = field(default_factory=set)
    cod: set[str] = field(default_factory=set)

    def __post_init__(self):
        self.key = M.name_key(self.name)
        self.flat = M.flat_key(self.name)
        self.fak = M.fa_key(self.fa)
        self.cityk = normalize_city(self.city)
        self.sig = signature(f"{self.name} | {self.fa}")
        self.cod = codes(self.name) | codes(self.company_sid)

    @property
    def status_fa(self) -> str:
        return "جمع‌آوری‌شده" if self.status == "COLLECTED" else "فعال"

    @property
    def src_fa(self) -> str:
        return {"شبکه": "فایل ما — شبکه", "جمع‌آوری": "فایل ما — جمع‌آوری",
                "شرکت": "فایل شرکت", "": "—"}.get(self.src, self.src)


CITY_ALIASES = {
    "mashhad": "mashhad", "mashahd": "mashhad", "mashad": "mashhad",
    "tehran": "tehran", "theran": "tehran", "teheran": "tehran",
    "neyshabor": "neyshabur", "neyshabour": "neyshabur", "nishapur": "neyshabur",
    "neyshabur": "neyshabur", "nayshabur": "neyshabur", "nishabur": "neyshabur",
    "faroj": "faruj", "faruj": "faruj", "torbate heydariye": "torbat-e-heydarieh",
    "torbat-e-heydarieh": "torbat-e-heydarieh", "torbat": "torbat-e-heydarieh",
    "bojnord": "bojnurd", "bojnurd": "bojnurd", "zahedan": "zahedan",
    "ferdos": "ferdows", "ferdows": "ferdows", "qochan": "quchan",
    "ghochan": "quchan", "quchan": "quchan", "shahrood": "shahrud",
    "shahrud": "shahrud", "eslamshahr": "islamshahr", "islamshahr": "islamshahr",
    "meshgin shahr": "meshginshahr", "meshginshahr": "meshginshahr",
    "songhor": "sonqor", "songor": "sonqor", "brojen": "borujen",
    "borujen": "borujen", "bandar abbas": "bandar-e-abbas",
    "bandar-e-abbas": "bandar-e-abbas", "anzali": "bandar-e-anzali",
    "bandar-e-anzali": "bandar-e-anzali", "bandare anzali": "bandar-e-anzali",
    "nur": "nur", "noor": "nur", "shemiranat": "shemiranat",
    "torbate heydarieh": "torbat-e-heydarieh", "torbatheydarieh": "torbat-e-heydarieh",
    "esfahan": "esfahan", "isfahan": "esfahan", "shahreza": "shahreza",
    "ardebil": "ardabil", "ardabil": "ardabil", "ghazvin": "qazvin",
    "qazvin": "qazvin", "hamadan": "hamedan", "hamedan": "hamedan",
    "kermanshah": "kermanshah", "bakhtaran": "kermanshah",
    "urmia": "orumiyeh", "orumiyeh": "orumiyeh", "oromieh": "orumiyeh",
    "kohkiluyeh": "kohgiluyeh", "gachsaran": "gachsaran",
    "karaj": "karaj", "shahr e kord": "shahrekord", "shahrekord": "shahrekord",
}


# واژگان از موتور تطبیق NOC گرفته می‌شوند تا دو جای مختلف تعریف نشوند
def _nm():
    import mobinnet_nocmatch
    return mobinnet_nocmatch


def signature(s: str) -> set[str]:
    return _nm().signature(s)


def codes(s: str) -> set[str]:
    return _nm().codes(s)


def normalize_city(c: str) -> str:
    t = M.norm(c).lower().strip()
    t = re.sub(r"[^a-z ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return CITY_ALIASES.get(t, t)


# ═════════════════════════════════════════════════════════════════════════════
# ۲) ساخت ملاک
# ═════════════════════════════════════════════════════════════════════════════
def build_master() -> tuple[list[Point], list[M.MasterRow], list[M.CompanyRow], dict]:
    ours = M.load_ours()
    comp = M.load_company()

    # ── ایندکس‌های فایل شرکت برای وصل کردن تاریخ‌ها ──
    c_by_key: dict[str, list[int]] = defaultdict(list)
    c_by_flat: dict[str, list[int]] = defaultdict(list)
    c_by_fak: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(comp):
        if c.key:
            c_by_key[c.key].append(i)
        if c.flat:
            c_by_flat[c.flat].append(i)
        if c.fak:
            c_by_fak[c.fak].append(i)

    def find_company(o: M.MasterRow) -> int | None:
        """پیدا کردن ردیف متناظر شرکت برای یک ردیف از فایل ما."""
        for idx in c_by_fak.get(o.fak, []) if o.fak else []:
            return idx
        for idx in c_by_key.get(o.key, []) if o.key else []:
            return idx
        for idx in c_by_flat.get(o.flat, []) if o.flat else []:
            return idx
        return None

    used_c: set[int] = set()
    points: list[Point] = []

    # ── A) شیت «شبکه» فایل ما ──
    for o in ours:
        if o.section == "جمع‌آوری":
            continue
        ci = find_company(o)
        c = comp[ci] if ci is not None else None
        if ci is not None:
            used_c.add(ci)
        p = Point(
            name=o.name, fa=o.fa, province=M.prov_fa(o.province), city=o.city,
            ip=o.ip, service=o.service, bandwidth=o.bandwidth,
            section=o.section, status="ACTIVE", src="شبکه",
            ours_row=f"{o.sheet}:{o.row}", cost=o.cost,
            company_row=c.row if c else 0,
            company_sid=c.sid if c else "",
            company_branch=c.branch if c else "",
            company_status=c.status if c else "",
            collect_date=c.collect_date if c else "",
            install_date=c.first_install if c else "",
        )
        # استان/شهر اگر در فایل ما خالی بود از شرکت
        if not p.province and c:
            p.province = M.prov_fa(c.province)
        if not p.city and c:
            p.city = c.city
        if not p.cost and c and c.charge:
            p.cost = f"{c.charge:,.0f}"
        p.__post_init__()
        points.append(p)

    # ── B) شیت «جمع‌آوری» فایل ما ──
    for o in ours:
        if o.section != "جمع‌آوری":
            continue
        ci = find_company(o)
        c = comp[ci] if ci is not None else None
        if ci is not None:
            used_c.add(ci)
        p = Point(
            name=o.name, fa=o.fa, ip=o.ip, service=o.service,
            bandwidth=o.bandwidth, section="جمع‌آوری", status="COLLECTED",
            src="جمع‌آوری", ours_row=f"{o.sheet}:{o.row}",
            collect_date=c.collect_date if c else "",
            install_date=c.first_install if c else "",
            company_row=c.row if c else 0,
            company_sid=c.sid if c else "",
            company_branch=c.branch if c else "",
            company_status=c.status if c else "",
        )
        if c:
            p.province = M.prov_fa(c.province)
            p.city = c.city
        points.append(p)

    # ── B2) درون «جمع‌آوری» هم نام تکراری هست (همان نقطه دو بار ثبت شده) ──
    seen_key: set[str] = set()
    keep: list[Point] = []
    for p in points:
        if p.src == "جمع‌آوری" and p.flat:
            if p.flat in seen_key:
                continue
            seen_key.add(p.flat)
        keep.append(p)
    points = keep

    # ── B2) یک نقطه که هم در «شبکه» و هم در «جمع‌آوری» آمده: جمع‌آوری برنده است ──
    #   (اگر همان IP یا همان کلید نام باشد، دو نقطه نیست؛ یک نقطه است که جمع شده)
    #   توجه: IP معیار نیست — مبین‌نت همان /30 را به مشتری دیگری داده
    #   (۱۶ مورد IP مشترک با نام کاملاً متفاوت پیدا شد). فقط نام/نام فارسی.
    col_ip: dict[str, str] = {}
    for p in points:
        if p.src == "جمع‌آوری" and p.ip:
            col_ip.setdefault(p.ip, p.fak or p.flat)
    col_key = {p.flat for p in points if p.src == "جمع‌آوری" and p.flat}
    col_fak = {p.fak for p in points if p.src == "جمع‌آوری" and p.fak}
    drop: list[int] = []
    for i, p in enumerate(points):
        if p.src != "شبکه":
            continue
        same = (p.flat and p.flat in col_key) or (p.fak and p.fak in col_fak)
        # یا نام یکی است، یا IP یکی است و اسم فارسی هم یکی است
        if not same and p.ip in col_ip:
            same = bool(p.fak) and col_ip[p.ip] == p.fak
        if same:
            drop.append(i)
    if drop:
        dropped = [points[i] for i in drop]
        for i in reversed(drop):
            del points[i]
        print(f"  · {len(dropped)} نقطه که هم «فعال» و هم «جمع‌آوری» بود → جمع‌آوری ثبت شد")

    # ── C) نقاط فقط-شرکتی که در فایل ما نیستند ──
    for idx, c in enumerate(comp):
        if idx in used_c:
            continue
        n = (c.sid + " " + c.branch).lower()
        if re.search(r"doorkari|dorkari|دورکاری", n):
            section = "دورکاری"
        elif re.search(r"^melal-\d+$|^moasese melal-\d+$", c.sid.lower()):
            section = "سایر"
        elif re.search(r"شعبه|shobe", n):
            section = "سایر"
        elif re.search(r"internet|اینترنت", n):
            section = "اینترنت"
        elif re.search(r"link|لینک", n):
            section = "لینک پرظرفیت"
        else:
            section = "خودپرداز"
        points.append(Point(
            name=c.sid, fa=c.branch, province=M.prov_fa(c.province),
            city=c.city, bandwidth=c.bandwidth, section=section,
            status="ACTIVE" if c.status != "COLLECTED" else "COLLECTED",
            collect_date=c.collect_date, install_date=c.first_install,
            cost=f"{c.charge:,.0f}" if c.charge else "",
            src="شرکت", company_row=c.row, company_sid=c.sid,
            company_branch=c.branch, company_status=c.status,
        ))

    # ── منبع پیش‌فرض برای بخش‌هایی که ستون استان ندارند ──
    #   لینک‌های پرظرفیت و «شبکه اینترنت» همگی مراکز داده/ساختمان‌های مرکزی
    #   مؤسسهٔ ملل در تهران هستند؛ «مودم دورکاری» هم کارمندان مرکزند.
    #   این پیش‌فرض صریح است و در گزارش هم نوشته می‌شود.
    DEFAULT_PROV = {"لینک پرظرفیت": "تهران", "اینترنت": "تهران",
                    "دورکاری": "تهران"}

    # ── تکمیل استان از روی شهر (برای نقاطی که ستون استانشان خالی/نامشخص بود) ──
    city2prov: dict[str, str] = {}
    for p in points:
        if p.province and p.cityk:
            city2prov.setdefault(p.cityk, p.province)
    for p in points:
        if not p.province and p.cityk:
            pr = city2prov.get(p.cityk, "")
            if pr:
                p.province = pr
        if not p.province:
            p.province = DEFAULT_PROV.get(p.section, "")

    stats = {
        "ours_net": sum(1 for o in ours if o.section != "جمع‌آوری"),
        "ours_col": sum(1 for o in ours if o.section == "جمع‌آوری"),
        "company": len(comp),
        "company_matched": len(used_c),
        "company_only": len(comp) - len(used_c),
        "total": len(points),
        "active": sum(1 for p in points if p.status == "ACTIVE"),
        "collected": sum(1 for p in points if p.status != "ACTIVE"),
        "company_says_collected": sum(1 for p in points
                                      if p.company_status == "COLLECTED"),
    }
    return points, ours, comp, stats


# ═════════════════════════════════════════════════════════════════════════════
# ۳) تطبیق ملاک ↔ NOC
# ═════════════════════════════════════════════════════════════════════════════
TH_EDIT = 0.72


@dataclass
class NocMatch:
    noc_index: int
    point_index: int
    score: float
    how: str


def match_master_noc(points: list[Point], noc: list[M.NocRow]):
    import mobinnet_nocmatch as NM
    groups = NM.group_noc(noc)
    pairs = NM.match(points, groups)
    return pairs, groups
