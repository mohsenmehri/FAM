#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
گزارش عملیاتی برای NOC — افزودن / حذف / ویرایش نقاط
====================================================

ملاک = فایل «Asiatech-melal-from-asiatech.xlsx»  (۴۰۹ نقطهٔ فعال در آسیاتک)
وضعیت فعلی NOC = «Asiatech-noc.xlsx»             (۵۲۹ ردیف، ۵ شیت)

منطق تطبیق (چون NOC اسم‌ها را کوتاه کرده و کد نقطه را انداخته است):
  ۱) کد نقطهٔ مشترک (۳-۶ رقمی)                        → قطعی
  ۲) واژه‌های کلیدی مشترک بعد از حذف واژه‌های عمومی    → قوی
     (foroshgah، mojtama، pasazh، market، super ... عمومی‌اند و شاهد نیستند)
  ۳) املای نزدیک همان واژهٔ کلیدی                      → متوسط
  شهر و منطقه به‌عنوان تعدیل‌کننده.

تفکیک مهم:
  • «نام گره» = ردیفی که الگوی --<شهر>-DSL ASIATECH دارد و کد/موبایل ندارد.
    این‌ها نام مرکز/تجهیزات‌اند، نه مشتری. چون ستون «مرکز» در فایل ملاک خالی
    است، قابل تطبیق نیستند و هرگز در فهرست «حذف» نمی‌آیند (خطر حذف اشتباه).
  • «نام مشتری» = بقیهٔ ردیف‌ها. این‌ها مبنای افزودن/حذف/ویرایش‌اند.

خروجی:
  reports/NOC-Report-<date>.xlsx
  reports/csv-noc/*.csv
"""
from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from copy import copy
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "data" / "Asiatech" / "Asiatech-melal-from-asiatech.xlsx"
NOC = ROOT / "data" / "Asiatech" / "Asiatech-noc.xlsx"
OUTDIR = ROOT / "reports"
OUT_CSV = OUTDIR / "csv-noc"
STAMP = "1405-09-10"
OUT_XLSX = OUTDIR / f"NOC-Report-{STAMP}.xlsx"

# ─────────────────────────────────────────────────────────────────────────────
# تفکیک استان‌ها بر اساس تعریف Area در NOC
# ─────────────────────────────────────────────────────────────────────────────
AREA_PROVINCES = {
    "Area 1": ["خراسان رضوی", "خراسان جنوبی", "خراسان شمالی", "گلستان",
               "رضوی", "سیستان و بلوچستان"],          # ← سیستان در NOC هست ولی در فهرست شما نبود
    "Area 2": ["تهران"],
    "Area 3": ["خوزستان", "اردبیل", "آذربایجان شرقی", "آذربایجان غربی", "کرمانشاه",
               "ایلام", "کردستان", "همدان", "مرکزی", "لرستان", "قم", "قزوین", "زنجان",
               "البرز"],
    "Area 4": ["اصفهان", "چهارمحال و بختیاری", "یزد", "کرمان", "هرمزگان", "فارس",
               "بوشهر", "کهگیلویه و بویراحمد", "سمنان", "مازندران", "گیلان"],
}
PROV_TO_AREA = {}
for area, provs in AREA_PROVINCES.items():
    for p in provs:
        PROV_TO_AREA[p] = area

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
FA_LETTERS = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "أ": "ا", "إ": "ا", "ؤ": "و", "ة": "ه"})

# نرمال‌سازی نام شهر NOC (لاتین) → استان فارسی
CITY_TO_PROV = {
    # Area 1
    "mashhad": "خراسان رضوی", "neyshabor": "خراسان رضوی", "neyshabur": "خراسان رضوی",
    "qochan": "خراسان رضوی", "quchan": "خراسان رضوی", "sabzevar": "خراسان رضوی",
    "kashmar": "خراسان رضوی", "ghaen": "خراسان جنوبی", "qhaen": "خراسان جنوبی",
    "bojnurd": "خراسان شمالی", "esfarayen": "خراسان شمالی", "shirvan": "خراسان شمالی",
    "gorgan": "گلستان", "zabol": "سیستان و بلوچستان", "zahedan": "سیستان و بلوچستان",
    "dargaz": "خراسان رضوی", "quchan": "خراسان رضوی", "torbat": "خراسان رضوی",
    "gonabad": "خراسان رضوی", "shahrud": "سمنان", "damghan": "سمنان",
    # Area 2
    "tehran": "تهران", "tehran 1": "تهران", "varamin": "تهران", "gharchak": "تهران",
    "damavand": "تهران", "shahrerey": "تهران", "shahriar": "تهران", "eslamshahr": "تهران",
    "robatkarim": "تهران", "pishva": "تهران", "karaj": "البرز", "abyek": "قزوین",
    "fasham": "تهران", "shahre ghods": "تهران", "nasimshahr": "تهران",
    # Area 3
    "zanjan": "زنجان", "saveh": "مرکزی", "save": "مرکزی", "tabriz": "آذربایجان شرقی",
    "aligudarz": "لرستان", "dezful": "خوزستان", "borujerd": "لرستان",
    "khalkhal": "اردبیل", "maraghe": "آذربایجان شرقی", "abhar": "زنجان",
    "khoramdare": "زنجان", "shoshtar": "خوزستان", "arak": "مرکزی", "hamedan": "همدان",
    "kashan": "اصفهان", "qazvin": "قزوین", "ghazvin": "قزوین", "ahvaz": "خوزستان",
    # Area 4
    "shiraz": "فارس", "semnan": "سمنان", "kerman": "کرمان", "esfehan": "اصفهان",
    "isfahan": "اصفهان", "rafsanjan": "کرمان", "lar": "فارس", "babol": "مازندران",
    "lahijan": "گیلان", "babolsar": "مازندران", "nowshahr": "مازندران", "rasht": "گیلان",
    "bandar-e- anzali": "گیلان", "sari": "مازندران", "yazd": "یزد", "bandar abbas": "هرمزگان",
    "bandare lengeh": "هرمزگان", "bandar-e- lengeh": "هرمزگان", "lenghe": "هرمزگان",
    "bushehr": "بوشهر", "shahre kord": "چهارمحال و بختیاری", "shahrekord": "چهارمحال و بختیاری",
    "brojen": "چهارمحال و بختیاری", "yasuj": "کهگیلویه و بویراحمد",
    "marvdasht": "فارس", "kazeron": "فارس", "sepan shahr": "اصفهان", "sepahan shahr": "اصفهان",
    "firozabad": "فارس", "gonbad": "گلستان", "gorgan ": "گلستان", "neka": "مازندران",
    "chaharmahal": "چهارمحال و بختیاری", "charmahal": "چهارمحال و بختیاری",
    "garmsar": "سمنان", "malayer": "همدان", "esfarayen": "خراسان شمالی",
    "qochan": "خراسان رضوی", "sabzevar": "خراسان رضوی", "neyshabur": "خراسان رضوی",
    "neyshabor": "خراسان رضوی", "kashmar": "خراسان رضوی", "gonabad": "خراسان رضوی",
    "torbat": "خراسان رضوی", "dargaz": "خراسان رضوی", "quchan": "خراسان رضوی",
    "bojnurd": "خراسان شمالی", "shirvan": "خراسان شمالی", "gorgan": "گلستان",
    "gonbad": "گلستان", "zahedan": "سیستان و بلوچستان", "zabol": "سیستان و بلوچستان",
    "shahrud": "سمنان", "damghan": "سمنان", "semnan": "سمنان", "shahrood": "سمنان",
    "araz": "قزوین", "takestan": "قزوین", "abhar": "زنجان", "khoramdare": "زنجان",
    "arak": "مرکزی", "saveh": "مرکزی", "save": "مرکزی", "khomein": "مرکزی",
    "dezful": "خوزستان", "shoshtar": "خوزستان", "ahvaz": "خوزستان", "behbahan": "خوزستان",
    "borujerd": "لرستان", "aligudarz": "لرستان", "khorramabad": "لرستان", "dorud": "لرستان",
    "hamedan": "همدان", "malayer": "همدان", "nahavand": "همدان", "tuyserkan": "همدان",
    "maraghe": "آذربایجان شرقی", "tabriz": "آذربایجان شرقی", "marand": "آذربایجان شرقی",
    "urmia": "آذربایجان غربی", "khoy": "آذربایجان غربی", "maku": "آذربایجان غربی",
    "ardabil": "اردبیل", "khalkhal": "اردبیل", "meshkinshahr": "اردبیل", "parsabad": "اردبیل",
    "ilam": "ایلام", "kermanshah": "کرمانشاه", "sanandaj": "کردستان", "qorveh": "کردستان",
    "qom": "قم", "ghom": "قم", "zanjan": "زنجان", "qazvin": "قزوین", "ghazvin": "قزوین",
    "karaj": "البرز", "eshtehard": "البرز", "nazarabad": "البرز", "savojbolagh": "البرز",
}

STOP = {
    "foroshgah", "foroshi", "mojtama", "tejari", "maskoni", "lavazem", "yadaki",
    "saray", "shahrvand", "market", "super", "hayper", "darmangah", "clinic",
    "pezeshki", "sakhteman", "borj", "pasazh", "daftar", "sherkat", "amlak",
    "moshaver", "khodro", "lastic", "batri", "roghan", "bazar", "tejarat", "omran",
    "abzar", "alat", "mive", "tarebar", "nan", "kafe", "restoran", "hotel",
    "pezeshk", "moasese", "markaz", "shahid", "tejarat", "sanaat", "sanat", "kala",
    "khanegi", "modern", "markat", "lonjer", "shop", "store", "center", "world",
    "haypermarket", "supermarket", "hayper", "super", "market", "hyper", "markat",
    "haypermarkat", "soper", "bazar", "bazarche", "tejari", "mojtama", "arayeshi",
    "behdashti", "pardis", "shahrak", "khiaban", "bolvar", "markaz", "nomre",
}
# واژه‌هایی که حتی اگر تنها واژهٔ مشترک باشند، شاهد کافی نیستند
WEAK_ONLY = {
    "foroshgah", "foroshi", "mojtama", "tejari", "maskoni", "lavazem", "yadaki",
    "saray", "market", "super", "hayper", "darmangah", "clinic", "pezeshki",
    "sakhteman", "borj", "pasazh", "daftar", "sherkat", "amlak", "moshaver",
    "khodro", "lastic", "batri", "bazar", "omran", "abzar", "alat", "mive",
    "tarebar", "nan", "kafe", "restoran", "hotel", "pezeshk", "moasese", "markaz",
    "haypermarkat", "supermarket", "otomobil", "automobile", "otomob", "car",
    "dandanpezeshki", "dandan", "resturan", "resturant", "restaurant",
    "daftar", "asnad", "pishkhan", "dolat",
}
AS = {"as", "asiatech", "melal", "mobin", "cashless", "cashles", "dsl", "lte", "atm",
      "lan", "wan", "tmp", "new", "old", "n", "sh", "va", "o", "and", "the", "bot",
      "botv", "site", "pap"}

# واژه‌های نگاشت فارسی/لاتین داخل ماژول تطبیق قبلی استفاده می‌شود
import sys
sys.path.insert(0, str(ROOT / "tools"))
import asiatech_reconcile as RC  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
def norm(s) -> str:
    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s).translate(FA_DIGITS).translate(FA_LETTERS)).strip()


def base_name(s: str) -> str:
    return re.split(r"\s*-{2,}\s*", s)[0].strip()


def city_suffix(s: str) -> str:
    """شهر از پسوند: هم «--City-DSL ASIATECH» و هم «-City-DSL ASIATECH»"""
    m = re.search(r"-{1,}\s*([^-]+?)\s*-\s*(DSL|ATM)\s*ASIATECH\s*$", s, re.I)
    return m.group(1).strip() if m else ""


def tokens(s: str) -> list[str]:
    b = base_name(s)
    b = re.sub(r"^(melal|melal0?\d*|c|a|aon)\s*[-–—]*\s*", "", b, flags=re.I)
    t = RC.tokenize(b)
    return [x for x in t if x not in AS]


def codes(s: str) -> set[str]:
    return set(re.findall(r"(?<!\d)(\d{3,6})(?!\d)", base_name(s)))


def signature(toks: list[str]) -> set[str]:
    """
    واژه‌های کلیدی = توکن‌های غیرعمومی.
    عددهای کوتاه (مثل 110) واژهٔ کلیدی نیستند؛ کد نقطه به‌صورت جدا بررسی می‌شود.
    """
    out = set()
    for t in toks:
        if t in STOP:
            continue
        if t.isdigit():
            continue
        out.add(t)
    return out


# نام مراکز/VLANهایی که بدون «--شهر» هم نوشته شده‌اند (تک‌کلمه + DSL ASIATECH)
KNOWN_CENTERS = {
    "faroj", "khezri", "kordkuy", "khoramdare", "mohamadiye", "foman",
    "kahnoj", "sorkhe", "talesh", "abyek", "dargaz", "markaz 3",
}


def is_node(raw: str) -> bool:
    """
    آیا این ردیف «نام گره/مرکز» است (نه مشتری)؟
      • هر ردیفی که الگوی --<شهر>-DSL ASIATECH دارد ⇒ گره
      • ردیف‌های تک‌کلمه‌ای که فقط نام مرکز + DSL ASIATECH هستند ⇒ گره
      • هر ردیفی که کد مشتری (۳-۶ رقم) یا شمارهٔ موبایل دارد ⇒ مشتری (حتی اگر --شهر داشته باشد)
    """
    b = base_name(raw)
    has_code = bool(re.search(r"(?<!\d)\d{3,6}(?!\d)", b))
    has_phone = bool(re.search(r"9\d{9}", raw))
    if has_code or has_phone:
        return False
    if re.search(r"-{2,}\s*[^-]+-(DSL|ATM)\s*ASIATECH\s*$", raw, re.I):
        return True
    low = b.lower().strip().rstrip("-").strip()
    if low in KNOWN_CENTERS:
        return True
    # «<شهر>-DSL ASIATECH» بدون -- (مثل Abyek-DSL ASIATECH)
    m = re.match(r"^([A-Za-z][A-Za-z\s]*?)\s*-+\s*(DSL|ATM)\s*ASIATECH\s*$", b, re.I)
    if m and len(m.group(1).split()) <= 2:
        return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# مدل‌ها
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Master:
    row: int
    seq: int
    province: str
    city: str
    name: str
    ip: str
    service: str
    date: str
    sim: str
    toks: list[str] = field(default_factory=list)
    sig: set[str] = field(default_factory=set)
    code: set[str] = field(default_factory=set)

    def __post_init__(self):
        self.toks = tokens(self.name)
        self.sig = signature(self.toks)
        self.code = codes(self.name)

    @property
    def area(self) -> str:
        p = re.sub(r"\s*-\s*BOT\s*$", "", self.province, flags=re.I).strip()
        return PROV_TO_AREA.get(p, "؟")


@dataclass
class NocRow:
    sheet: str
    row: int
    raw: str
    is_node: bool = False
    toks: list[str] = field(default_factory=list)
    sig: set[str] = field(default_factory=set)
    code: set[str] = field(default_factory=set)
    city: str = ""
    area: str = ""

    def __post_init__(self):
        self.toks = tokens(self.raw)
        self.sig = signature(self.toks)
        self.code = codes(self.raw)
        self.is_node = is_node(self.raw)
        self.city = city_suffix(self.raw)
        self.area = self.sheet.strip().replace("new", "").strip() or ""


def node_area_by_city(city: str) -> str:
    p = CITY_TO_PROV.get(city.strip().lower(), "")
    return PROV_TO_AREA.get(p, "")


# ─────────────────────────────────────────────────────────────────────────────
# تطبیق
# ─────────────────────────────────────────────────────────────────────────────
def score(m: Master, n: NocRow) -> tuple[float, str]:
    if n.code and m.code and (n.code & m.code):
        return 1.00, "کد نقطه یکسان"
    ns, ms = n.sig, m.sig
    if not ns or not ms:
        # یکی از دو طرف فقط واژهٔ عمومی دارد ⇒ شاهد نامی معتبر نیست.
        # تنها استثنا: هر دو طرف دقیقاً یک مجموعهٔ واژهٔ یکسان داشته باشند.
        if n.toks and m.toks and sorted(set(n.toks)) == sorted(set(m.toks)):
            return 0.84, "واژه‌ها کاملاً یکسان"
        a = " ".join(sorted(n.toks))
        b = " ".join(sorted(m.toks))
        ts = fuzz.token_set_ratio(a, b) / 100 if a and b else 0
        return max(ts * 0.40, 0.0), "فقط واژهٔ عمومی مشترک"
    inter = ns & ms
    strong = {w for w in inter if w not in WEAK_ONLY}
    if len(inter) >= 1 and len(ns) <= 2 and len(ms) <= 3:
        if strong:
            return 0.95, "واژهٔ کلیدی مشترک"
        return 0.50, "فقط واژهٔ عمومی مشترک"
    if len(strong) >= 2:
        return 0.92, "چند واژهٔ کلیدی مشترک"
    if len(strong) >= 1 and len(max(strong, key=len)) >= 4:
        return 0.85, "یک واژهٔ کلیدی مشترک"
    if not inter:
        a = " ".join(sorted(ns))
        b = " ".join(sorted(ms))
        ts = fuzz.token_set_ratio(a, b) / 100
        if ts >= 0.85:
            # املای نزدیک فقط وقتی معتبر است که واژهٔ کلیدی هر دو طرف بلند باشد
            if max((len(w) for w in ns), default=0) >= 6 and max((len(w) for w in ms), default=0) >= 6:
                return 0.72, "املای نزدیک واژهٔ کلیدی"
            return max(ts * 0.45, 0.0), "املای نزدیک واژهٔ کوتاه"
        return max(ts * 0.45, 0.0), "بدون واژهٔ مشترک"
    a = " ".join(sorted(n.toks))
    b = " ".join(sorted(m.toks))
    ts = fuzz.token_set_ratio(a, b) / 100
    if ts >= 0.92:
        return 0.80, "رشته تقریباً یکسان"
    return max(ts * 0.5, 0.0), "عمومی/ضعیف"


TH_ACCEPT = 0.80
TH_REVIEW = 0.60
TH_WEAK = 0.45     # زیر این، قطعاً حذف


# شهرهای فارسی → استان (از فایل ملاک ساخته می‌شود)
_CITY_FA_INDEX: dict[str, str] | None = None


def city_fa_index() -> dict[str, str]:
    """نقشهٔ شهر فارسی → استان، از خود فایل ملاک."""
    global _CITY_FA_INDEX
    if _CITY_FA_INDEX is not None:
        return _CITY_FA_INDEX
    idx: dict[str, str] = {}
    try:
        import openpyxl
        wb = openpyxl.load_workbook(MASTER, data_only=True)
        ws = wb["شبکه آسیاتک2"]
        for r in range(2, ws.max_row + 1):
            prov = norm(ws.cell(r, 2).value)
            city = norm(ws.cell(r, 3).value)
            if prov and city and len(city) >= 3:
                idx.setdefault(city, re.sub(r"\s*-\s*BOT\s*$", "", prov, flags=re.I).strip())
        wb.close()
    except Exception:
        pass
    _CITY_FA_INDEX = idx
    return idx


def area_from_name(raw: str) -> str:
    """حدس منطقه از نام خام: شهر فارسی داخل نام یا شهر لاتین داخل پسوند."""
    low = raw.lower()
    # ۱) پسوند لاتین --City
    c = city_suffix(raw)
    if c:
        p = CITY_TO_PROV.get(c.strip().lower())
        if p:
            return PROV_TO_AREA.get(p, "")
    # ۲) شهر لاتین داخل نام (مثل -Garmsar-DSL، Malayer، Semnan)
    for city, prov in sorted(CITY_TO_PROV.items(), key=lambda kv: -len(kv[0])):
        if city and len(city) >= 4 and re.search(rf"(?<![a-z]){re.escape(city)}(?![a-z])", low):
            a = PROV_TO_AREA.get(prov, "")
            if a:
                return a
    # ۳) شهر فارسی داخل نام (مثل «قوچان»، «شیراز»)
    for city, prov in sorted(city_fa_index().items(), key=lambda kv: -len(kv[0])):
        if city in raw:
            a = PROV_TO_AREA.get(prov, "")
            if a:
                return a
    return ""


def NOC_AREA(n: "NocRow", fallback_prov: str = "") -> str:
    """
    منطقهٔ یک ردیف NOC:
      Area 1..4 → همان
      new       → از شهر پسوند، وگرنه از استان ملاک، وگرنه از استان حدسی عنوان
    """
    sh = n.sheet.strip()
    if sh in AREA_PROVINCES:
        # شیت Area معتبر است مگر اینکه نام، شهرِ منطقهٔ دیگری را نشان دهد
        a2 = area_from_name(n.raw)
        if a2 and a2 != sh:
            return a2
        return sh
    if n.city:
        p = CITY_TO_PROV.get(n.city.strip().lower())
        if p:
            return PROV_TO_AREA.get(p, "؟")
    if fallback_prov:
        p = re.sub(r"\s*-\s*BOT\s*$", "", fallback_prov, flags=re.I).strip()
        a = PROV_TO_AREA.get(p, "")
        if a:
            return a
    a = area_from_name(n.raw)
    return a or "نامشخص"


def load() -> tuple[list[Master], list[NocRow]]:
    wb = openpyxl.load_workbook(MASTER, data_only=True)
    ws = wb["شبکه آسیاتک2"]
    masters: list[Master] = []
    for r in range(2, ws.max_row + 1):
        v = [ws.cell(r, j).value for j in range(1, 17)]
        if v[0] in (None, "مجموع:"):
            continue
        masters.append(Master(
            row=r, seq=int(v[0]) if isinstance(v[0], int) else 0,
            province=norm(v[1]), city=norm(v[2]), name=norm(v[5]),
            ip=norm(v[7]), service=norm(v[6]), date=norm(v[4]),
            sim=norm(v[8]),
        ))
    wb.close()

    wb = openpyxl.load_workbook(NOC, data_only=True)
    noc: list[NocRow] = []
    for w in wb.worksheets:
        for i, row in enumerate(w.iter_rows(values_only=True), start=1):
            x = norm(row[0])
            if not x or x.lower() == "host":
                continue
            noc.append(NocRow(sheet=w.title, row=i, raw=x))
    wb.close()
    return masters, noc


def noc_group_key(n: "NocRow") -> str:
    """کلید یکتای یک ردیف NOC — برای حذف تکرارهای همان نقطه در شیت‌های مختلف."""
    if n.code:
        return "code:" + ",".join(sorted(n.code))
    return "tok:" + " ".join(sorted(n.sig)) or base_name(n.raw).lower()


def match_all(masters: list[Master], noc: list[NocRow]):
    """
    برمی‌گرداند:
      accepted : تطبیق قطعی
      review   : نیازمند بازبینی
      weak     : بهترین کاندید ضعیف (برای نمایش در شیت حذف)
      groups   : کلید یکتا → همهٔ ردیف‌های NOC با همان نقطه (تکرار در Area و new)
    """
    pairs = []          # (سطر NOC, اندیس ملاک, امتیاز, دلیل)
    for n in noc:
        if n.is_node:
            continue
        best = (0.0, -1, "")
        for i, m in enumerate(masters):
            s, why = score(m, n)
            if s > best[0]:
                best = (s, i, why)
        if best[1] >= 0:
            pairs.append((n, best[1], best[0], best[2]))

    # گروه‌بندی تکرارها (همان نقطه در Area و new)
    groups: dict[str, list[NocRow]] = defaultdict(list)
    for n in noc:
        if not n.is_node:
            groups[noc_group_key(n)].append(n)

    # تخصیص یک‌به‌یک بر اساس گروه: قوی‌ترین‌ها اول
    best_per_group: dict[str, tuple] = {}
    for n, mi, s, why in pairs:
        k = noc_group_key(n)
        if k not in best_per_group or s > best_per_group[k][2]:
            best_per_group[k] = (n, mi, s, why)

    ordered = sorted(best_per_group.items(), key=lambda kv: -kv[1][2])
    used_m: set[int] = set()
    accepted, review, weak = [], [], []
    for k, (n, mi, s, why) in ordered:
        if s >= TH_ACCEPT and mi not in used_m:
            used_m.add(mi)
            accepted.append((n, mi, s, why))
        elif TH_REVIEW <= s < TH_ACCEPT and mi not in used_m:
            used_m.add(mi)
            review.append((n, mi, s, why))
        elif s >= TH_WEAK:
            weak.append((n, mi, s, why))
    return accepted, review, weak, groups


# ─────────────────────────────────────────────────────────────────────────────
# استایل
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
    "NODE": PatternFill("solid", fgColor="EFF1F5"),
    "OK": PatternFill("solid", fgColor="E8F5E3"),
}
AREA_FILL = {
    "Area 1": PatternFill("solid", fgColor="DEEAF6"),
    "Area 2": PatternFill("solid", fgColor="E2EFDA"),
    "Area 3": PatternFill("solid", fgColor="FFF2CC"),
    "Area 4": PatternFill("solid", fgColor="FCE4D6"),
}


def sheet(wb, name, headers, rows, widths, title=None, subtitle=None,
          fill_key=None, area_col=None, freeze="A4"):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True
    r = 1
    if title:
        ws.cell(1, 1, title).font = TITLE
        ws.cell(1, 1).alignment = Alignment(horizontal="right", readingOrder=2)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(len(headers), 2))
        r = 2
    if subtitle:
        c = ws.cell(r, 1, subtitle)
        c.font = SUB
        c.alignment = Alignment(horizontal="right", readingOrder=2, wrap_text=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=max(len(headers), 2))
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
        if fill_key:
            f = FILL.get(row[fill_key[0]]) if isinstance(fill_key, tuple) else None
            if f:
                for j in range(1, len(headers) + 1):
                    ws.cell(rr, j).fill = f
        if area_col is not None:
            a = row[area_col]
            if a in AREA_FILL:
                ws.cell(rr, 1).fill = AREA_FILL[a]
        ws.row_dimensions[rr].height = 18
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(headers))}{hr + max(len(rows), 1)}"
    return ws


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)
    masters, noc = load()
    accepted, review, weak, groups = match_all(masters, noc)

    # کلید گروه‌هایی که تطبیق یافتند
    matched_keys: set[str] = {noc_group_key(n) for n, *_ in accepted} | \
                             {noc_group_key(n) for n, *_ in review}
    matched_m: set[int] = {mi for _, mi, s, _ in accepted} | {mi for _, mi, s, _ in review}

    nodes = [n for n in noc if n.is_node]
    cust = [n for n in noc if not n.is_node]

    # یک نماینده برای هر گروه (بهترین ردیف = آن‌که تطبیق یافت، وگرنه اولی)
    rep_of_key: dict[str, NocRow] = {}
    matched_by_key = {noc_group_key(n): n for n, *_ in accepted}
    for k, members in groups.items():
        rep_of_key[k] = matched_by_key.get(k, members[0])

    # ── افزودن: ملاک‌هایی که در NOC نیستند ──
    to_add = [m for i, m in enumerate(masters) if i not in matched_m]
    to_add.sort(key=lambda m: (m.area, m.province, m.city, m.name))

    # ── حذف: هر گروه بدون معادل در ملاک، فقط یک ردیف (نماینده) ──
    weak_by_key = {noc_group_key(n): (mi, s, why) for n, mi, s, why in weak}
    del_keys = [k for k in groups if k not in matched_keys]
    to_del = []
    for k in del_keys:
        rep = rep_of_key[k]
        occ = groups[k]
        places = "، ".join(f"{x.sheet.strip()} ردیف {x.row}" for x in occ)
        mi, wsc, why = weak_by_key.get(k, (-1, 0.0, ""))
        cand = f"{masters[mi].name}  (امتیاز {wsc:.2f} — {why})" if mi >= 0 else ""
        to_del.append({
            "area": NOC_AREA(rep, masters[mi].province if mi >= 0 else ""),
            "name": rep.raw, "cand": cand,
            "places": places, "count": len(occ),
        })
    to_del.sort(key=lambda d: (d["area"], d["name"]))

    # ── ویرایش: تطبیق‌ها با اختلاف ──
    to_edit = []
    for n, mi, s, why in sorted(accepted, key=lambda p: (noc.index(p[0]) if p[0] in noc else 0)):
        m = masters[mi]
        name_diff = n.raw != m.name
        area_diff = n.sheet.strip().replace("new", "").strip() != m.area and n.sheet != "new "
        code_missing = bool(m.code) and not (n.code & m.code)
        if name_diff or area_diff or code_missing:
            to_edit.append((n, m, s, why, name_diff, area_diff, code_missing))
    to_edit.sort(key=lambda x: (x[1].area, x[0].sheet, x[0].row))

    # ── آمار ──
    total_m = len(masters)
    stat = {
        "master": total_m,
        "noc_rows": len(noc),
        "noc_cust": len(cust),
        "noc_nodes": len(nodes),
        "matched": len(accepted),
        "review": len(review),
        "add": len(to_add),
        "del": len(to_del),
        "del_rows_total": sum(d["count"] for d in to_del),
        "edit": len(to_edit),
    }

    # توزیع منطقه‌ای افزودن
    add_by_area = Counter(m.area for m in to_add)
    del_by_area = Counter(d["area"] for d in to_del)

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
    c.value = "گزارش عملیاتی NOC — افزودن / حذف / ویرایش"
    c.font = Font(name="Tahoma", size=15, bold=True, color="1F3864")
    c.alignment = Alignment(horizontal="right", readingOrder=2)
    ws.row_dimensions[1].height = 30

    guide = [
        ("موضوع", "توضیح"),
        ("ملاک (منبع حقیقت)", "Asiatech-melal-from-asiatech.xlsx — ۴۰۹ نقطهٔ فعال طبق آسیاتک"),
        ("وضعیت فعلی", "Asiatech-noc.xlsx — ۵۲۹ ردیف در ۵ شیت (Area 1..4 + new)"),
        ("", ""),
        ("خلاصهٔ اقدامات", f"افزودن {stat['add']} نقطه  •  حذف {stat['del']} ردیف  •  ویرایش {stat['edit']} ردیف"),
        ("", ""),
        ("شیت‌های اقدام", "۱) افزودن  ۲) حذف  ۳) ویرایش  ۴) نام گره (دست نزنید)"),
        ("", ""),
        ("⚠۱ — «نام گره» چیست",
         f"{stat['noc_nodes']} ردیف از فایل NOC الگوی «<نام>--<شهر>-DSL ASIATECH» دارند و "
         "کد مشتری یا شمارهٔ موبایل ندارند. این‌ها نام مرکز/تجهیزات‌اند (نه مشتری). چون ستون "
         "«مرکز» در فایل ملاک خالی است، قابل تطبیق نیستند و عمداً در فهرست «حذف» نیامده‌اند. "
         "اگر آنها را حذف کنید، مانیتورینگ مراکز از کار می‌افتد."),
        ("⚠۲ — سیستان و بلوچستان",
         "در فایل NOC، زاهدان و زابل داخل Area 1 هستند، ولی «سیستان و بلوچستان» "
         "در فهرست استان‌های Area 1 که دادید نبود. من آن را زیر Area 1 گذاشتم. "
         "اگر باید Area دیگری باشد، بگویید تا اصلاح کنم."),
        ("⚠۳ — شیت new",
         "شیت «new» در فایل NOC یک نسخهٔ جدیدتر از Areaهاست و بخشی از ردیف‌های "
         "Areaها را تکرار می‌کند. در «حذف»، فقط ردیف‌های همان شیت گزارش شده‌اند."),
        ("", ""),
        ("روش تطبیق", "۱) کد نقطهٔ مشترک (۳-۶ رقمی)  ۲) واژه‌های کلیدی مشترک  ۳) املای نزدیک  ۴) شهر/منطقه"),
        ("واژه‌های عمومی", "foroshgah، mojtama، pasazh، market، super، lavazem، yadaki … "
                          "شاهد تطبیق نیستند و نادیده گرفته می‌شوند."),
        ("آستانه‌ها", f"≥ {TH_ACCEPT}: تطبیق قطعی  |  {TH_REVIEW}–{TH_ACCEPT}: نیازمند بازبینی  |  < {TH_REVIEW}: بدون تطبیق"),
        ("", ""),
        ("ستون «چه کار کند»", "هر شیت یک ستون دستور دارد: «اضافه شود» / «حذف شود» / «اصلاح شود» — "
                              "همان را به NOC بدهید."),
        ("بازسازی", "python3 tools/noc_report.py"),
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
    ws.merge_cells("A1:E1")
    ws["A1"] = "خلاصهٔ اقدامات برای NOC"
    ws["A1"].font = TITLE
    ws["A1"].alignment = Alignment(horizontal="right", readingOrder=2)
    head = ["اقدام", "تعداد", "Area 1", "Area 2", "Area 3", "Area 4", "توضیح"]
    for j, h in enumerate(head, 1):
        c = ws.cell(2, j, h)
        c.fill, c.font, c.alignment, c.border = HDR_FILL, HDR_FONT, CENTER, BORDER

    def arow(area):
        return add_by_area.get(area, 0)

    def drow(area):
        return del_by_area.get(area, 0)

    def erow(area):
        return sum(1 for e in to_edit if e[1].area == area)

    rows = [
        ("افزودن نقطهٔ جدید", stat["add"], arow("Area 1"), arow("Area 2"), arow("Area 3"), arow("Area 4"),
         "نقاط فعال آسیاتک که در NOC مانیتور نمی‌شوند"),
        ("حذف ردیف", stat["del"], drow("Area 1"), drow("Area 2"), drow("Area 3"), drow("Area 4"),
         "در آسیاتک دیگر فعال نیستند (جمع‌آوری/حذف شده)"),
        ("ویرایش ردیف", stat["edit"], erow("Area 1"), erow("Area 2"), erow("Area 3"), erow("Area 4"),
         "نام/منطقه نادرست است یا کد نقطه جا افتاده"),
        ("", "", "", "", "", "", ""),
        ("تطبیق قطعی (بدون اقدام)", stat["matched"], "", "", "", "", "نام و منطقه درست است"),
        ("نیازمند بازبینی", stat["review"], "", "", "", "", "تطبیق مشکوک — خودتان نگاه کنید"),
        ("نام گره (دست نزنید)", stat["noc_nodes"], "", "", "", "", "نام مرکز/تجهیزات، نه مشتری"),
        ("", "", "", "", "", "", ""),
        ("کل ردیف‌های NOC", stat["noc_rows"], "", "", "", "", "۵ شیت"),
        ("کل نقاط ملاک", stat["master"], "", "", "", "", "فایل آسیاتک"),
    ]
    for i, row in enumerate(rows, start=3):
        for j, v in enumerate(row, 1):
            c = ws.cell(i, j, v)
            c.font = Font(name="Tahoma", size=9, bold=(j == 1 and v != ""))
            c.alignment = CENTER if 2 <= j <= 6 else RTL
            c.border = BORDER
        if row[0] in ("افزودن نقطهٔ جدید", "حذف ردیف", "ویرایش ردیف"):
            f = {"افزودن نقطهٔ جدید": FILL["ADD"], "حذف ردیف": FILL["DEL"],
                 "ویرایش ردیف": FILL["EDT"]}[row[0]]
            for j in range(1, 8):
                ws.cell(i, j).fill = f
        ws.row_dimensions[i].height = 20
    for j, w in enumerate([30, 10, 9, 9, 9, 9, 56], 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = "A3"

    # ── ۲) افزودن ──
    add_rows = []
    for m in to_add:
        add_rows.append([
            m.area, m.province, m.city, m.name, m.ip, m.service, m.date,
            m.sim or "—", "اضافه شود",
        ])
    sheet(wb, "۱-افزودن", [
        "منطقه", "استان", "شهر", "نام نقطه (برای مانیتورینگ)", "IP", "نوع سرویس",
        "تاریخ ثبت", "موبایل", "دستور",
    ], add_rows, widths=[10, 16, 15, 52, 17, 22, 12, 13, 12],
        title=f"افزودن {stat['add']} نقطهٔ جدید به مانیتورینگ",
        subtitle="این نقاط در فایل آسیاتک فعال هستند ولی در NOC هیچ ردیفی ندارند.",
        area_col=0)

    # ── ۳) حذف ──
    del_rows = []
    for d in to_del:
        del_rows.append([d["area"], d["name"], d["places"], d["count"],
                         d["cand"] or "هیچ معادلی نیست", "حذف شود"])
    sheet(wb, "۲-حذف", [
        "منطقه", "نام فعلی در NOC", "کجاست (شیت/ردیف)", "تعداد تکرار",
        "نزدیک‌ترین معادل در ملاک", "دستور",
    ], del_rows, widths=[11, 52, 40, 11, 50, 12],
        title=f"حذف {stat['del']} ردیف از مانیتورینگ",
        subtitle="این نام‌ها در فایل آسیاتک وجود ندارند — نقطه جمع‌آوری شده یا نام کاملاً عوض شده. "
                 "قبل از حذف، یک‌بار با شیت «۴-نام گره» مقایسه نکنید؛ این‌ها گره نیستند و مشتری‌اند.",
        )

    # ── ۴) ویرایش ──
    edit_rows = []
    for n, m, s, why, name_diff, area_diff, code_missing in to_edit:
        problems = []
        if name_diff:
            problems.append("نام ناقص/نادرست")
        if area_diff:
            problems.append(f"منطقه ({n.sheet.strip()} ← {m.area})")
        if code_missing:
            problems.append("کد نقطه جا افتاده")
        edit_rows.append([
            n.sheet.strip(), n.row, n.raw,
            m.name, m.ip, m.area, "; ".join(problems), "اصلاح شود",
        ])
    sheet(wb, "۳-ویرایش", [
        "شیت NOC", "ردیف", "نام فعلی در NOC", "نام درست (ملاک آسیاتک)", "IP",
        "منطقهٔ درست", "مشکل", "دستور",
    ], edit_rows, widths=[11, 7, 44, 46, 16, 11, 30, 12],
        title=f"ویرایش {stat['edit']} ردیف",
        subtitle="نام را با ستون «نام درست» جایگزین کنید و اگر منطقه اشتباه است، ردیف را به شیت درست منتقل کنید.",
        area_col=5)

    # ── ۵) نام گره ──
    node_rows = []
    for n in nodes:
        node_rows.append([n.sheet.strip(), n.row, n.raw, "", "دست نزنید"])
    sheet(wb, "۴-نام گره", [
        "شیت NOC", "ردیف", "نام گره", "شهر", "دستور",
    ], node_rows, widths=[11, 7, 52, 18, 14],
        title=f"نام گره/مرکز — {len(nodes)} ردیف",
        subtitle="این‌ها مشتری نیستند؛ نام مرکز و تجهیزات مانیتورینگ‌اند. "
                 "در فایل ملاک معادلی ندارند و باید دست‌نخورده بمانند.",
        )

    # ── ۶) بازبینی ──
    rev_rows = []
    for n, mi, s, why in sorted(review, key=lambda p: -p[2]):
        m = masters[mi]
        rev_rows.append([n.sheet.strip(), n.row, n.raw, m.name, m.area,
                         f"{s:.2f}", why, "بررسی کنید"])
    sheet(wb, "۵-نیازمند بازبینی", [
        "شیت NOC", "ردیف", "نام در NOC", "نزدیک‌ترین نام در ملاک", "منطقه",
        "امتیاز", "دلیل", "دستور",
    ], rev_rows, widths=[11, 7, 46, 46, 11, 8, 30, 14],
        title=f"{len(review)} ردیف نیازمند بازبینی دستی",
        subtitle="تطبیق قطعی نیست؛ ممکن است همان نقطه باشد یا نباشد.",
        )

    # ── ۷) نگاشت کامل ──
    full = []
    for n, mi, s, why in sorted(accepted, key=lambda p: (masters[p[1]].area, masters[p[1]].province)):
        m = masters[mi]
        full.append([m.area, n.sheet.strip(), n.row, n.raw, m.province, m.city, m.name,
                     m.ip, f"{s:.2f}", why])
    sheet(wb, "۶-نگاشت کامل", [
        "منطقه", "شیت NOC", "ردیف", "نام در NOC", "استان", "شهر", "نام در ملاک",
        "IP", "امتیاز", "دلیل",
    ], full, widths=[10, 11, 7, 44, 16, 15, 46, 17, 8, 28],
        title=f"نگاشت کامل — {len(accepted)} تطبیق قطعی",
        subtitle="هر ردیف NOC به کدام نقطهٔ آسیاتک وصل شد.",
        area_col=0)

    wb.save(OUT_XLSX)

    # ── CSV ──
    def dump(fn, headers, rows):
        with open(OUT_CSV / fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)

    dump("add.csv", ["area", "province", "city", "name", "ip", "service", "date", "sim"], add_rows)
    dump("delete.csv", ["area", "current_name", "where", "occurrences",
                        "closest_master", "action"], del_rows)
    dump("edit.csv", ["noc_sheet", "row", "current_name", "correct_name", "ip", "area", "problems"],
         edit_rows)
    dump("nodes.csv", ["noc_sheet", "row", "node_name", "city"], node_rows)
    dump("review.csv", ["noc_sheet", "row", "noc_name", "candidate", "area", "score", "why"], rev_rows)
    dump("full_map.csv", ["area", "noc_sheet", "row", "noc_name", "province", "city",
                          "master_name", "ip", "score", "why"], full)

    print("═" * 74)
    print(f"ملاک: {stat['master']} نقطه  |  NOC: {stat['noc_rows']} ردیف "
          f"({stat['noc_cust']} مشتری + {stat['noc_nodes']} گره)")
    print(f"  ✅ تطبیق قطعی      : {stat['matched']}")
    print(f"  ➕ افزودن          : {stat['add']}   {dict(add_by_area)}")
    print(f"  ➖ حذف             : {stat['del']} نام یکتا ({stat['del_rows_total']} ردیف)   {dict(del_by_area)}")
    print(f"  ✏️  ویرایش          : {stat['edit']}")
    print(f"  ❓ نیازمند بازبینی  : {stat['review']}")
    print(f"→ {OUT_XLSX}")
    print("═" * 74)


if __name__ == "__main__":
    main()
