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

from rapidfuzz import fuzz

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
    company_code: str = ""           # کد شعبه
    company_wan: str = ""            # WAN IP
    company_mac: str = ""            # Mac-Address
    company_addr: str = ""           # آدرس
    company_kind: str = ""           # نوع کاربری شرکت
    link_how: str = ""               # چطور به ردیف شرکت وصل شد
    key: str = ""
    flat: str = ""
    fak: str = ""
    cityk: str = ""
    sig: set[str] = field(default_factory=set)
    cod: set[str] = field(default_factory=set)
    ours_row_extra: list[str] = field(default_factory=list)   # ردیف‌های ما که ادغام شدند
    company_row_extra: list[int] = field(default_factory=list)  # ردیف‌های شرکت که ادغام شدند
    link_how: str = ""            # چطور به ردیف شرکت وصل شد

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
    def ours_rows_fa(self) -> str:
        """همهٔ ردیف‌های فایل ما که این نقطه را می‌سازند (با ادغام‌شده‌ها)."""
        rows = ([self.ours_row] if self.ours_row else []) + list(self.ours_row_extra)
        return " + ".join(rows) if rows else "—"

    @property
    def company_rows_fa(self) -> str:
        rows = ([str(self.company_row)] if self.company_row else []) + \
               [str(r) for r in self.company_row_extra]
        return " + ".join(rows) if rows else "—"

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
    c_by_lan: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(comp):
        if c.key:
            c_by_key[c.key].append(i)
        if c.flat:
            c_by_flat[c.flat].append(i)
        if c.fak:
            c_by_fak[c.fak].append(i)
        if c.lan_ip:
            c_by_lan[c.lan_ip].append(i)

    taken_c: set[int] = set()
    how: list[str] = [""]   # آخرین مسیر تطبیق

    # ── نگهبان «نام کوتاه‌شده» ──
    #   `strip_sub_id` عدد انتهایی ≥۴ رقم را به‌عنوان شمارهٔ اشتراک می‌بُرد،
    #   ولی «melal-doorkari301» عدد سه‌رقمیِ شناسهٔ واحد است؛ بعد از بُردن
    #   کلید هر دو طرف «doorkari»/«دورکاری» می‌شد و هر مودم دورکاری به
    #   هر مودم دیگر می‌چسبید. پس اگر کلید هر دو طرف کمتر از ۵ نویسهٔ
    #   معنادار باشد، این تطبیق پذیرفته نمی‌شود.
    def _too_thin(a: str, b: str) -> bool:
        ca = re.sub(r"[^a-zآ-ی]", "", a)
        cb = re.sub(r"[^a-zآ-ی]", "", b)
        return len(ca) < 5 or len(cb) < 5

    def find_company(o: M.MasterRow) -> int | None:
        """پیدا کردن ردیف متناظر شرکت — هر ردیف شرکت فقط یک بار مصرف می‌شود.

        قبلاً یک ردیف شرکت می‌توانست به چند ردیف ما بچسبد (مثلاً
        «melal-Doorkari-310» به هر سه ردیف دورکاری-309/310/311) و
        تاریخ و هزینه‌اش سه بار تکرار می‌شد.
        """
        def _first(seq):
            for idx in seq:
                if idx not in taken_c:
                    return idx
            return None

        for pool, mine in ((c_by_fak.get(o.fak, []) if o.fak else [], o.fak),
                           (c_by_key.get(o.key, []) if o.key else [], o.key),
                           (c_by_flat.get(o.flat, []) if o.flat else [], o.flat)):
            idx = _first(pool)
            if idx is None:
                continue
            other = comp[idx].fak if pool and mine is o.fak else (
                comp[idx].key if mine is o.key else comp[idx].flat)
            if _too_thin(mine, other):
                continue
            taken_c.add(idx)
            how[0] = ("نام فارسی" if pool is c_by_fak or mine is o.fak
                      else ("نام لاتین" if mine is o.key else "نام بدون فاصله"))
            return idx

        # ── لایهٔ IP: همان LAN IP ──
        #   فقط IP های عمومی/اختصاصیِ مشتری (6.3.x). استخر 172.16.x
        #   مودم‌های دورکاری مشترک است و شمارهٔ واحد با شمارهٔ اشتراک
        #   جابه‌جا می‌شود (doorkari301 ↛ «دورکاری 300»)، پس کنار گذاشته شد.
        if o.ip and o.ip.startswith("6.3."):
            for idx in c_by_lan.get(o.ip, []) if o.ip else []:
                if idx in taken_c:
                    continue
                c = comp[idx]
                if c.kind and o.service and c.kind.lower() != o.service.lower():
                    continue      # ATM ≠ Cashless ⇒ ریسک، وصل نکن
                taken_c.add(idx)
                how[0] = "IP یکسان"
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
        link = how[0] if ci is not None else ""
        how[0] = ""
        p = Point(
            name=o.name, fa=o.fa, province=M.prov_fa(o.province), city=o.city,
            link_how=link,
            ip=o.ip, service=o.service, bandwidth=o.bandwidth,
            section=o.section, status="ACTIVE", src="شبکه",
            ours_row=f"{o.sheet}:{o.row}", cost=o.cost,
            company_row=c.row if c else 0,
            company_sid=c.sid if c else "",
            company_branch=c.branch if c else "",
            company_status=c.status if c else "",
            company_code=c.sid_code if c else "",
            company_wan=c.wan_ip if c else "",
            company_mac=c.mac if c else "",
            company_addr=c.address if c else "",
            company_kind=c.kind if c else "",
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
        link = how[0] if ci is not None else ""
        how[0] = ""
        p = Point(
            name=o.name, fa=o.fa, ip=o.ip, service=o.service, link_how=link,
            bandwidth=o.bandwidth, section="جمع‌آوری", status="COLLECTED",
            src="جمع‌آوری", ours_row=f"{o.sheet}:{o.row}",
            collect_date=c.collect_date if c else "",
            install_date=c.first_install if c else "",
            company_row=c.row if c else 0,
            company_sid=c.sid if c else "",
            company_branch=c.branch if c else "",
            company_status=c.status if c else "",
            company_code=c.sid_code if c else "",
            company_wan=c.wan_ip if c else "",
            company_mac=c.mac if c else "",
            company_addr=c.address if c else "",
            company_kind=c.kind if c else "",
        )
        if c:
            p.province = M.prov_fa(c.province)
            p.city = c.city
        points.append(p)

    # ── ادغام به‌جای حذف ──
    #   قاعدهٔ کار: «هیچ ردیفی از فایل ما گم نمی‌شود». وقتی دو ردیف یک نقطه‌اند
    #   نباید دومی را دور انداخت؛ باید ردیف‌های هر دو در ستون «ردیف در فایل ما»
    #   بماند و فیلدهای خالی هم‌دیگر را پر کنند.
    def merge_into(dst: "Point", src: "Point") -> None:
        for f in ("province", "city", "ip", "service", "bandwidth", "install_date",
                  "collect_date", "cost", "company_sid", "company_branch"):
            if not getattr(dst, f) and getattr(src, f):
                setattr(dst, f, getattr(src, f))
        if not dst.company_row and src.company_row:
            dst.company_row = src.company_row
            dst.company_status = src.company_status
        # ردیف شرکتِ دومِ همان نقطه را هم نگه دار (نقطه یکی است، ردیف‌ها دو)
        if src.company_row and src.company_row != dst.company_row:
            if not hasattr(dst, "company_row_extra"):
                dst.company_row_extra = []
            if src.company_row not in dst.company_row_extra:
                dst.company_row_extra.append(src.company_row)
        for r in ([src.ours_row] if src.ours_row else []) + \
                 list(getattr(src, "ours_row_extra", []) or []):
            if r and r not in dst.ours_row_extra:
                dst.ours_row_extra.append(r)
        dst.__post_init__()

    # ── B2) درون «جمع‌آوری» هم نام تکراری هست (همان نقطه دو بار ثبت شده) ──
    keep: list[Point] = []
    seen: dict[str, "Point"] = {}
    merged_in = 0
    for p in points:
        if p.src == "جمع‌آوری" and p.flat:
            if p.flat in seen:
                merge_into(seen[p.flat], p)
                merged_in += 1
                continue
            seen[p.flat] = p
        keep.append(p)
    points = keep
    if merged_in:
        print(f"  · {merged_in} ردیف تکراری جمع‌آوری در ردیف اولش ادغام شد")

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
        # «شبکه» در «جمع‌آوری» ادغام می‌شود (نه حذف) — ردیف‌های هر دو می‌مانند
        col_of_key = {p.flat: p for p in points if p.src == "جمع‌آوری" and p.flat}
        col_of_fak = {p.fak: p for p in points if p.src == "جمع‌آوری" and p.fak}
        merged_net = 0
        for i in drop:
            p = points[i]
            tgt = (col_of_key.get(p.flat) if p.flat else None) or \
                  (col_of_fak.get(p.fak) if p.fak else None)
            if tgt is None:
                continue          # جایی برای ادغام نیست ⇒ حذفش نکن
            merge_into(tgt, p)
            merged_net += 1
        drop = [i for i, p in enumerate(points)
                if p.src == "شبکه" and (
                    (p.flat and p.flat in col_key) or (p.fak and p.fak in col_fak))]
        if merged_net:
            print(f"  · {merged_net} ردیف شبکه در ردیف جمع‌آوری‌اش ادغام شد")
        for i in reversed(drop):
            del points[i]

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
            # نام نقطه: ستون «نام نقطه» (کامل‌ترین شکل)، نه «نام شعبه» که کد است
            name=c.sid, fa="", province=M.prov_fa(c.province),
            city=c.city, bandwidth=c.bandwidth, section=section,
            status="ACTIVE" if c.status != "COLLECTED" else "COLLECTED",
            collect_date=c.collect_date, install_date=c.first_install,
            cost=f"{c.charge:,.0f}" if c.charge else "",
            src="شرکت", company_row=c.row, company_sid=c.sid,
            company_branch=c.branch, company_status=c.status,
        ))

    # ── تصحیح استان از روی شهر (یادگرفته از فایل شرکت) ──
    #   در فایل ما ۱۰۰+ نقطه ستون استانشان «تهران» است ولی شهرشان
    #   «Zahedan»/«Kazerun»/«Karaj» است. ستون شهر درست است، استان نه.
    city_prov = M.learn_city_province(comp)
    fixed_prov = 0
    for p in points:
        new, changed = M.fix_province(p.province, p.city, city_prov)
        if changed:
            p.province = new
            fixed_prov += 1
    if fixed_prov:
        print(f"  · استانِ {fixed_prov} نقطه از روی شهرشان تصحیح شد")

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
