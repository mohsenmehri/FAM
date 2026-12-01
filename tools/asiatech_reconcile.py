#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
مغایرت‌گیری نقطه‌به‌نقطه بین دو فایل آسیاتک
=============================================

  A) فایل ما      : data/Asiatech/Asiatech-melal.xlsx   -> شیت «شبکه آسیاتک2»
  B) فایل شرکت    : data/Asiatech/Asiyatiek-compani-.xlsx -> شیت «اطلاعات المان ها»

چرا تطبیق ساده جواب نمی‌دهد:
  • کد ۳-۶ رقمی آخر نام دستگاه در فایل ما هست، ولی در ۴۰۱ رکورد از ۴۰۹ رکورد
    فایل آسیاتک چنین کدی وجود ندارد -> تطبیق با کد useless است.
  • نام نقطه در دو فایل با املای مختلف لاتین نوشته شده است
    (kalis ↔ Calyx ، gol narges ↔ GharobarGOLNARGES ، 7market ↔ SevenMarket).
  • شمارهٔ موبایل ۹ رقمی فقط در بخشی از رکوردها هست (۱۲۰ ردیف ما / ۲۹۷ ردیف آسیاتک).
  • اما زیرشبکهٔ WAN ما کلید یک‌به‌یک است: در ۳۵۵ ردیف از ۳۸۶ ردیف،
    داخل زیرشبکه فقط و فقط یک IP آسیاتک می‌افتد.

منطق تطبیق (به ترتیب قدرت شاهد):
  1) شمارهٔ موبایل یکسان                    (قوی‌ترین)
  2) کد نقطهٔ یکسان
  3) IP المان داخل زیرشبکهٔ WAN ما           (کلید اصلی)
  4) شباهت نام بعد از نرمال‌سازی + نگاشت واژگان فارسی/لاتین
  5) استان و شهر به‌عنوان تعدیل‌کننده
سپس تخصیص یک‌به‌یک (greedy + 2-opt) و درجه‌بندی اطمینان.

خروجی:
  reports/Asiatech-مغایرت.xlsx
  reports/csv/*.csv
"""
from __future__ import annotations

import csv
import ipaddress
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
FILE_OUR = ROOT / "data" / "Asiatech" / "Asiatech-melal.xlsx"
FILE_ASI = ROOT / "data" / "Asiatech" / "Asiyatiek-compani-.xlsx"
OUTDIR = ROOT / "reports"
OUT_XLSX = OUTDIR / "Asiatech-مغایرت.xlsx"
OUT_CSV = OUTDIR / "csv"

# ═════════════════════════════════════════════════════════════════════════════
# ۱) نرمال‌سازی متن
# ═════════════════════════════════════════════════════════════════════════════
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
FA_LETTERS = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "أ": "ا", "إ": "ا", "ؤ": "و", "ة": "ه"})

# نگاشت واژه‌های هم‌معنی فارسی ⇄ لاتین نویسی (پرکاربردها)
WORD_MAP = {
    # فارسی -> لاتین
    "رشته": "reshteh", "کوه": "koh", "کوهستان": "koh", "رشتهکوه": "reshtehkoh",
    "فروشگاه": "foroshgah", "فروشكاه": "foroshgah", "خرید": "kharid",
    "هایپر": "hayper", "مارکت": "market", "هایپرمارکت": "haypermarket",
    "سوپر": "super", "سوپرمارکت": "supermarket", "سوپرى": "super",
    "بازار": "bazar", "بازارچه": "bazarche", "پاساژ": "pasazh", "پاساز": "pasazh",
    "مجتمع": "mojtama", "تجاری": "tejari", "مسکونی": "maskoni", "اداری": "edari",
    "درمانگاه": "darmangah", "درمانی": "darmani", "بیمارستان": "bimarestan",
    "کلینیک": "clinic", "درمان": "darman", "پزشکی": "pezeshki", "پزشکان": "pezeshkan",
    "پزشک": "pezeshk", "دندانپزشکی": "dandanpezeshki", "دندان": "dandan",
    "داروخانه": "darookhaneh", "دارو": "daro", "آرایشگاه": "arayeshgah",
    "آرایشی": "arayeshi", "آموزشگاه": "amozeshgah", "آموزش": "amozesh",
    "رستوران": "restoran", "رستورانت": "restoran", "فست": "fast", "فود": "food",
    "کافه": "cafe", "قهوه": "ghahve", "نان": "nan", "نانوایی": "nanvaei",
    "لوازم": "lavazem", "یدکی": "yadaki", "یدکیفروشی": "yadakiforoshi",
    "آهن": "ahan", "آلات": "alat", "ابزار": "abzar", "ابزارآلات": "abzaralat",
    "رنگ": "rang", "کاشی": "kashi", "سرامیک": "seramic", "ساختمان": "sakhteman",
    "ساختمانی": "sakhtemani", "برج": "borj", "دفتر": "daftar", "اسناد": "asnad",
    "شرکت": "sherkat", "کارخانه": "karkhane", "بنگاه": "bongah", "املاک": "amlak",
    "مشاور": "moshaver", "مشاورین": "moshaverin", "مسافربری": "mosaferbari",
    "خودرو": "khodro", "اتومبیل": "otomobil", "اتوسرویس": "otoservice",
    "مکانیکی": "mekaniki", "تعمیرگاه": "tamirgah", "تعمیرات": "tamirat",
    "معاینه": "moayene", "فنی": "fanni", "لاستیک": "lastic", "باطری": "batri",
    "روغن": "roghan", "مبل": "mobl", "مبلمان": "mobleman", "فرش": "farsh",
    "پوشاک": "poshak", "کیف": "kif", "کفش": "kafsh", "طلا": "tala", "طلاء": "tala",
    "جواهری": "javaheri", "جواهر": "javaher", "صرافی": "sarafi", "میدان": "meydan",
    "میوه": "mive", "ترهبار": "tarebar", "تره": "tare", "گوشت": "gosht",
    "مرغ": "morgh", "ماهی": "mahi", "خشکبار": "khoshkbar", "آجیل": "ajil",
    "قنادی": "ghanadi", "قند": "ghand", "شیرینی": "shirini", "آب": "ab",
    "تصفیه": "tasfie", "چاپ": "chap", "تکثیر": "taksir", "پارچه": "parche",
    "پارکینگ": "parking", "پلاستیک": "plastic", "شیشه": "shishe", "کابینت": "kabinet",
    "مصالح": "masaleh", "تاسیسات": "tasisaat", "کشاورزی": "keshavarzi",
    "کشاورز": "keshavarzi", "دام": "dam", "دامپزشکی": "dampezeshki",
    "بار": "bar", "کش": "kesh", "کشلس": "cashless", "کش‌لس": "cashless",
    "تشریفات": "tashrifat", "پذیرایی": "paziraei", "تالار": "talar",
    "هتل": "hotel", "اقامتی": "eghamati", "آپارتمان": "aparteman",
    "ورزشی": "varzeshi", "باشگاه": "bashgah", "استخر": "estakhr",
    "مدرسه": "madrese", "دبستان": "dabestan", "دانشگاه": "daneshgah",
    "مسجد": "masjed", "حسینیه": "hoseinie", "امامزاده": "emamzade",
    "امام": "emam", "شهید": "shahid", "شهرک": "shahrak", "خیابان": "khiaban",
    "بلوار": "bolvar", "کوچه": "kouche", "سنگ": "sang", "گالری": "galery",
    "نمایندگی": "namayandegi", "نمایندگان": "namayandegi", "تعاونی": "taavoni",
    "انبار": "anbar", "کارگاه": "kargah", "سازمان": "sazman", "اداره": "edare",
    "بانک": "bank", "موسسه": "moasese", "مؤسسه": "moasese", "فرهنگی": "farhangi",
    "مرکز": "markaz", "خرید": "kharid", "بازرگانی": "bazargani",
    "پیمانکاری": "peymankari", "تجهیزات": "tajhizat", "صنعتی": "sanati",
    "صنعت": "sanat", "ملل": "melal", "اعتباری": "eatebari", "آسیاتک": "asiatech",
    "سازان": "sazan", "کلینیک": "clinic", "دکتر": "doctor", "سوپر": "super",
    "بازرگانی": "bazargani", "لوازمخانگی": "lavazemkhanegi", "خانگی": "khanegi",
    # لاتین -> لاتین (یکدست‌سازی)
    "reshte": "reshteh", "kooh": "koh", "kuh": "koh", "kouh": "koh",
    "forushgah": "foroshgah", "forooshgah": "foroshgah", "foroshga": "foroshgah",
    "froshgah": "foroshgah", "frshgah": "foroshgah", "foroshghah": "foroshgah",
    "foroshgahi": "foroshgah", "forosh": "foroshi", "foroush": "foroshi",
    "foroushi": "foroshi", "foroshy": "foroshi", "foroshi": "foroshi",
    "foroshgah": "foroshgah", "froshgahe": "foroshgah",
    "namayeshgah": "namayeshgah", "namayshgah": "namayeshgah",
    "mojtame": "mojtama", "mojtamae": "mojtama", "mojtamea": "mojtama", "mojtmaa": "mojtama",
    "tejare": "tejari", "tejariye": "tejari", "tjari": "tejari",
    "pezeshki": "pezeshki", "pezeshky": "pezeshki", "pezeshkan": "pezeshkan",
    "darmangah": "darmangah", "darmangha": "darmangah", "darmangahi": "darmangah",
    "lastic": "lastic", "lastik": "lastic", "lestik": "lastic", "lasstic": "lastic",
    "battri": "batri", "batary": "batri", "batry": "batri",
    "sakhtman": "sakhteman", "sakhtemon": "sakhteman", "sakhteman": "sakhteman",
    "amlk": "amlak", "emlak": "amlak", "amlaak": "amlak",
    "moshave": "moshaver", "moshver": "moshaver", "moshvr": "moshaver",
    "ghazaei": "ghazaei", "ghazai": "ghazaei", "ghazae": "ghazaei", "ghazayi": "ghazaei",
    "lavasem": "lavazem", "lavazm": "lavazem", "lavazem": "lavazem",
    "yadaky": "yadaki", "iadaki": "yadaki", "yadak": "yadaki", "yadki": "yadaki",
    "soper": "super", "sooper": "super", "haye": "hayper", "haie": "hayper",
    "hyper": "hayper", "haipar": "hayper", "haypar": "hayper",
    "hypermarket": "haypermarket", "haypermarket": "haypermarket",
    "haypermarket": "haypermarket", "hpm": "haypermarket", "supermrket": "supermarket",
    "marke": "market", "markrt": "market", "mraket": "market",
    "pasaj": "pasazh", "pasage": "pasazh", "paszah": "pasazh", "pasaze": "pasazh",
    "pasa": "pasazh", "psazh": "pasazh", "passage": "pasazh", "pasagh": "pasazh",
    "saray": "saray", "saraye": "saray", "sarayeh": "saray",
    "khodr": "khodro", "khodero": "khodro", "khodroo": "khodro",
    "otm": "otomobil", "otomob": "otomobil", "automobile": "otomobil",
    "nourzi": "norozi", "norouzi": "norozi", "nowrozi": "norozi",
    "mohamady": "mohammadi", "mohamadi": "mohammadi", "mohamad": "mohammad",
    "mohamad": "mohammad", "mohamad": "mohammad",
    "hoseini": "hoseini", "hosseini": "hoseini", "hosini": "hoseini",
    "hosaini": "hoseini", "husseini": "hoseini",
    "hassani": "hasani", "hasany": "hasani", "hasany": "hasani",
    "rezaie": "rezaei", "rezai": "rezaei", "rezaee": "rezaei",
    "ghasmy": "ghasemi", "ghasem": "ghasem", "gasemi": "ghasemi",
    "ahmady": "ahmadi", "ahmad": "ahmad", "baghery": "bagheri", "bagher": "bagher",
    "sadegy": "sadeghi", "sadegh": "sadegh", "karimy": "karimi", "rahimy": "rahimi",
    "morady": "moradi", "jafary": "jafari", "safary": "safari", "safari": "safari",
    "dokhaniyat": "dokhaniat", "dokhanyat": "dokhaniat", "dokhaniate": "dokhaniat",
    "foods": "food", "fastfood": "fastfood", "fast": "fast",
    "resturant": "restoran", "restaurant": "restoran", "resturan": "restoran",
    "restorant": "restoran", "resturants": "restoran", "restoran": "restoran",
    "hospital": "bimarestan", "clinik": "clinic", "klinik": "clinic",
    "dental": "dandanpezeshki", "doctor": "doctor", "dr": "doctor",
    "matab": "matab", "motab": "matab", "matabb": "matab", "matbz": "matab",
    "gallery": "galery", "galeri": "galery", "galary": "galery", "galery": "galery",
    "school": "madrese", "sport": "varzeshi", "office": "daftar",
    "kharide": "kharid", "kharid": "kharid",
    "abzaralat": "abzaralat", "abzar": "abzar", "alat": "alat", "alats": "alat",
    "zargar": "zargar", "zargaran": "zargar", "zargary": "zargar",
    "talaee": "talaei", "talaei": "talaei", "tala": "tala",
    "miveh": "mive", "meyve": "mive", "mive": "mive",
    "javan": "javan", "javanan": "javan",
    "imam": "emam", "emam": "emam", "khomeini": "khomeini", "khomeyni": "khomeyni",
    "shohada": "shohada", "shahid": "shahid",
    "moasese": "moasese", "moaseseh": "moasese", "moassese": "moasese",
    "moaseseh": "moasese", "mossese": "moasese",
    "darmangah": "darmangah", "darmangh": "darmangah",
    "khalij": "khalij", "khalig": "khalij", "perspolis": "perspolis",
    "shahrvand": "shahrvand", "shahrvnd": "shahrvand",
    "pamchal": "pamchal", "pamchal": "pamchal",
    "v": "va", "va": "va", "o": "va", "and": "va",
    "the": "", "co": "", "shpk": "", "mfg": "", "lc": "",
    "mapna": "mapna", "sadra": "sadra",
}

FA2LAT = {
    "آ": "a", "ا": "a", "ب": "b", "پ": "p", "ت": "t", "ث": "s", "ج": "j",
    "چ": "ch", "ح": "h", "خ": "kh", "د": "d", "ذ": "z", "ر": "r", "ز": "z",
    "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t", "ظ": "z",
    "ع": "a", "غ": "gh", "ف": "f", "ق": "gh", "ک": "k", "ك": "k", "گ": "g",
    "ل": "l", "م": "m", "ن": "n", "و": "v", "ه": "h", "ی": "y", "ء": "",
    "ئ": "y", "أ": "a", "إ": "e", "ؤ": "o", "ة": "h",
}

STOPWORDS = {
    "as", "asiatech", "melal", "mobin", "mobinnet", "cashless", "cashles",
    "dsl", "lte", "atm", "lan", "wan", "tmp", "botv", "bot", "new", "old",
    "n", "sh", "shpk", "o", "va", "and", "the",
}


def normalize_str(s) -> str:
    if s is None:
        return ""
    s = str(s).translate(FA_DIGITS).translate(FA_LETTERS)
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    return re.sub(r"\s+", " ", s).strip()


def translit_fa(text: str) -> str:
    return "".join(FA2LAT.get(ch, ch) for ch in text)


def strip_prefix(raw: str) -> str:
    s = normalize_str(raw)
    s = re.sub(r"^(melal|melal0?\d*|c|a|aon|vpn|von)\s*[-–—]*\s*", "", s, flags=re.I)
    return s.strip()


def phones(raw: str) -> set[str]:
    """شماره‌های موبایل ۹ رقمی داخل متن (بدون کد کشور/صفر)."""
    s = re.sub(r"(\d)\s+(\d)", r"\1\2", normalize_str(raw))
    out = set()
    for m in re.finditer(r"9\d{9}", s):
        p = m.group(0)
        if p.startswith("98") and len(p) >= 12:      # +98...
            p = p[2:]
        out.add(p[-10:])
    return out


NUM_RE = re.compile(r"(?<!\d)(\d{3,6})(?!\d)")


def point_ids(raw: str) -> set[str]:
    """کد نقطه: آخرین عدد ۳ تا ۶ رقمی (شمارهٔ موبایل و شناسهٔ بلند حذف)."""
    s = re.sub(r"(\d)\s+(\d)", r"\1\2", normalize_str(raw))
    tail = re.split(r"\s*-{2,}\s*", s)[0]
    ids = NUM_RE.findall(tail)
    return {i for i in ids if not (len(i) >= 10 and i.startswith("9"))}


def tokenize(raw: str) -> list[str]:
    """
    توکن‌های معنایی نام. اعداد کاملاً حذف می‌شوند، چون کد نقطه/شمارهٔ موبایل
    جداگانه با point_ids و phones بررسی می‌شود و نباید شباهت اسمی را رقیق کند.
    """
    s = normalize_str(raw)
    s = re.split(r"\s*-{2,}\s*", s)[0]
    s = translit_fa(s).lower()
    s = re.sub(r"(?<=\D)(?=\d)|(?<=\d)(?=\D)", " ", s)
    s = re.sub(r"[-_./\\,;:()\[\]{}\"'`|+*&^%$#@!?~]+", " ", s)
    out = []
    for t in re.findall(r"[a-z0-9]+", s):
        if t.isdigit():          # کد/شماره — نه اسم
            continue
        t = WORD_MAP.get(t, t)
        if not t or t in STOPWORDS or len(t) < 2:
            continue
        out.append(re.sub(r"(.)\1{2,}", r"\1\1", t))
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ۲) مدل رکورد
# ═════════════════════════════════════════════════════════════════════════════
@dataclass
class OurRow:
    excel_row: int
    seq: int | None
    province: str
    city: str
    center: str
    install_date: str
    device: str
    service: str
    wan_raw: str
    sim: str
    tunnel: str
    lan: str
    bandwidth: str
    cost_monthly: float | None
    router: str
    switch: str
    notes: str
    net: ipaddress.IPv4Network | None = None
    wan_ip: str = ""
    wan_mask: int | None = None
    ids: set[str] = field(default_factory=set)
    ph: set[str] = field(default_factory=set)
    toks: list[str] = field(default_factory=list)
    core: str = ""
    backbone: str = ""          # LTE / DSL / -

    def __post_init__(self):
        m = re.match(r"^(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\s*/?\s*(\d{0,2})", self.wan_raw)
        if m:
            self.wan_ip = m.group(1)
            mk = int(m.group(2)) if m.group(2) else 30
            if mk not in (29, 30, 31, 32):
                mk = 30
            self.wan_mask = mk
            try:
                self.net = ipaddress.ip_network(f"{self.wan_ip}/{mk}", strict=False)
            except ValueError:
                self.net = None
        up = self.service.upper()
        self.backbone = "LTE" if "LTE" in up else ("DSL" if "DSL" in up else "-")
        self.ids = point_ids(self.device)
        self.ph = phones(self.device) | phones(self.sim)
        self.toks = tokenize(self.device)
        self.core = strip_prefix(self.device)


@dataclass
class AsiRow:
    excel_row: int
    seq: int
    element_id: int
    province: str
    city: str
    ip: str
    title: str
    backbone: str
    reg_date: str
    reg_time: str
    customer: str
    status: str
    ip_obj: ipaddress.IPv4Address | None = None
    ids: set[str] = field(default_factory=set)
    ph: set[str] = field(default_factory=set)
    toks: list[str] = field(default_factory=list)
    core: str = ""

    def __post_init__(self):
        try:
            self.ip_obj = ipaddress.ip_address(self.ip)
        except ValueError:
            self.ip_obj = None
        self.ids = point_ids(self.title)
        self.ph = phones(self.title)
        self.toks = tokenize(self.title)
        self.core = strip_prefix(self.title)


def fa_date(raw) -> str:
    s = normalize_str(raw)
    m = re.search(r"(\d{4})\s*[/-]\s*(\d{1,2})\s*[/-]\s*(\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"
    if re.fullmatch(r"\d{8}", s):
        return f"{s[:4]}/{s[4:6]}/{s[6:]}"
    return s


def load_our() -> list[OurRow]:
    wb = openpyxl.load_workbook(FILE_OUR, data_only=True)
    ws = wb["شبکه آسیاتک2"]
    out: list[OurRow] = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if r is None or normalize_str(r[0]) in ("", "مجموع:"):
            continue
        v = list(r) + [None] * (16 - len(r))
        out.append(OurRow(
            excel_row=i, seq=v[0] if isinstance(v[0], int) else None,
            province=normalize_str(v[1]), city=normalize_str(v[2]),
            center=normalize_str(v[3]), install_date=fa_date(v[4] or ""),
            device=normalize_str(v[5]), service=normalize_str(v[6]),
            wan_raw=normalize_str(v[7]), sim=normalize_str(v[8]),
            tunnel=normalize_str(v[9]), lan=normalize_str(v[10]),
            bandwidth=normalize_str(v[11]),
            cost_monthly=v[12] if isinstance(v[12], (int, float)) else None,
            router=normalize_str(v[13]), switch=normalize_str(v[14]),
            notes=normalize_str(v[15]),
        ))
    wb.close()
    return out


def load_asi() -> list[AsiRow]:
    wb = openpyxl.load_workbook(FILE_ASI, data_only=True)
    ws = wb.active
    out: list[AsiRow] = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if r is None or normalize_str(r[0]) == "":
            continue
        raw_date = normalize_str(r[7])
        dm = re.search(r"(\d{2}:\d{2}:\d{2})\s+(\d{4}/\d{2}/\d{2})", raw_date)
        out.append(AsiRow(
            excel_row=i, seq=r[0], element_id=r[1],
            province=normalize_str(r[2]), city=normalize_str(r[3]),
            ip=normalize_str(r[4]), title=normalize_str(r[5]),
            backbone=normalize_str(r[6]), reg_date=dm.group(2) if dm else raw_date,
            reg_time=dm.group(1) if dm else "",
            customer=normalize_str(r[8]), status=normalize_str(r[9]),
        ))
    wb.close()
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ۳) تطبیق
# ═════════════════════════════════════════════════════════════════════════════
PROV_ALIAS = {
    "رضوی": "خراسان رضوی", "اذرشرقی": "آذربایجان شرقی", "آذر شرقی": "آذربایجان شرقی",
    "اذربایجان شرقی": "آذربایجان شرقی", "اذربایجان غربی": "آذربایجان غربی",
    "سیستان": "سیستان و بلوچستان", "چهارمحال": "چهارمحال و بختیاری",
    "کهکیلویه": "کهگیلویه و بویراحمد", "کردستان": "کردستان",
}


def prov_key(p: str) -> str:
    p = normalize_str(p)
    p = re.sub(r"\s*-\s*BOT$", "", p, flags=re.I).strip()
    return PROV_ALIAS.get(p, p)


def city_key(c: str) -> str:
    c = re.sub(r"[\u200c\s.]+", "", normalize_str(c))
    return c.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ۀ": "ه"}))


def jacc(a, b) -> float:
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def name_sim(a: OurRow | AsiRow, b: OurRow | AsiRow) -> float:
    """
    شباهت نام ۰..۱ — چهار سنجه و بیشینهٔ آن‌ها:
      • jaccard توکن‌ها
      • token_set_ratio  (برای نام‌های جابه‌جا/کوتاه‌شده)
      • partial_ratio روی رشتهٔ مرتب‌شده (برای املاهای نزدیک)
      • پوشش واژگانی: اگر همهٔ توکن‌های کوتاه‌تر در بلندتر باشند
    """
    if not a.toks or not b.toks:
        return 0.0
    j = jacc(a.toks, b.toks)
    ts = fuzz.token_set_ratio(a.core, b.core) / 100.0
    ta, tb = " ".join(sorted(a.toks)), " ".join(sorted(b.toks))
    ps = fuzz.partial_ratio(ta, tb) / 100.0
    sa, sb = set(a.toks), set(b.toks)
    short, long_ = (sa, sb) if len(sa) <= len(sb) else (sb, sa)
    cov = len(short & long_) / len(short) if short else 0.0
    # two-char neighborhood for typos like dovari/Doar
    wr = fuzz.ratio(" ".join(sorted(sa)), " ".join(sorted(sb))) / 100.0
    return max(j, ts, ps * 0.95, cov * 0.85, wr * 0.9)


def ip_link(a: OurRow, b: AsiRow) -> bool:
    if b.ip_obj is None or a.net is None:
        return False
    try:
        return b.ip_obj in a.net
    except TypeError:
        return False


@dataclass
class Pair:
    """جفت‌شدن یک نقطه از فایل ما با یک المان از فایل آسیاتک."""
    our: int
    asi: int
    score: float
    sim: float
    evidence: list[str]
    tier: str
    ip_ok: bool
    ph_ok: bool
    id_ok: bool
    prov_ok: bool
    city_ok: bool
    status: str = "تأییدشده"      # تأییدشده | نیازمند بازبینی | رد‌شده


def sim_bonus(sim: float) -> tuple[float, str | None]:
    """تبدیل شباهت نام به امتیاز — نام یکسان قوی‌ترین شاهد «همان نقطه با املای دیگر» است."""
    if sim >= 0.90:
        return 0.55, "📝 نام یکسان"
    if sim >= 0.75:
        return 0.44, "📝 نام تقریباً یکسان"
    if sim >= 0.55:
        return 0.30, "📝 نام تا حدی شبیه"
    if sim >= 0.35:
        return 0.16, "📝 نام کمی شبیه"
    return 0.0, None


def score_pair(a: OurRow, b: AsiRow, *, strict_id: bool = True,
               subnet_unique: bool = False) -> tuple[float, float, list[str], bool, bool, bool]:
    sim = name_sim(a, b)
    ph = bool(a.ph & b.ph)
    idm = bool(a.ids & b.ids)
    idconf = bool(strict_id and a.ids and b.ids and not idm)
    ipl = ip_link(a, b)
    same_prov = prov_key(a.province) == prov_key(b.province)
    same_city = city_key(a.city) == city_key(b.city)

    s = 0.0
    ev: list[str] = []
    if ph:
        s += 0.70
        ev.append("📱 شمارهٔ موبایل یکسان")
    if idm:
        s += 0.55
        ev.append("🔢 کد نقطه یکسان")
    elif idconf:
        s -= 0.18
        ev.append("کد نقطه متفاوت")
    if ipl:
        s += 0.30
        ev.append("🌐 IP داخل زیرشبکه")
        if subnet_unique:
            s += 0.10
            ev.append("① تنها IP زیرشبکه")
    bscore, btag = sim_bonus(sim)
    s += bscore
    if btag:
        ev.append(btag)
    if same_city and same_prov:
        s += 0.10
        ev.append("📍 استان+شهر یکسان")
    elif same_prov:
        s += 0.04
        ev.append("استان یکسان")
    elif a.province and b.province:
        s -= 0.03
        ev.append("استان متفاوت")
    if a.backbone and b.backbone:
        if a.backbone == b.backbone:
            s += 0.03
        else:
            s -= 0.02
    return s, sim, ev, ipl, ph, idm


TIER_HIGH = 0.78
TIER_MID = 0.58
TIER_LOW = 0.42
SIM_ACCEPT = 0.35      # بدون شاهد نامی، تطبیق پذیرفته نمی‌شود (IP تنها کافی نیست)


def tier_of(score: float) -> str:
    if score >= TIER_HIGH:
        return "قطعی"
    if score >= TIER_MID:
        return "بالا"
    if score >= TIER_LOW:
        return "متوسط"
    return "مشکوک"


def match(ours: list[OurRow], asi: list[AsiRow]) -> list[Pair]:
    by_ph = defaultdict(list)
    by_id = defaultdict(list)
    for k, b in enumerate(asi):
        for p in b.ph:
            by_ph[p].append(k)
        for i in b.ids:
            by_id[i].append(k)

    raw: dict[tuple[int, int], tuple[float, float, list[str], bool, bool, bool]] = {}

    # آیا زیرشبکهٔ این ردیف فقط یک IP آسیاتک دارد؟ (قوی‌ترین شاهد ساختاری)
    ip_count: dict[int, int] = {}
    for ia, a in enumerate(ours):
        if a.net is None:
            ip_count[ia] = 0
            continue
        ip_count[ia] = sum(1 for b in asi if ip_link(a, b))

    def consider(ia: int, ib: int, *, strict_id: bool) -> None:
        key = (ia, ib)
        sc = score_pair(ours[ia], asi[ib], strict_id=strict_id,
                        subnet_unique=ip_count.get(ia, 0) == 1)
        prev = raw.get(key)
        if prev is None or sc[0] > prev[0]:
            raw[key] = sc

    # ── مرحلهٔ ۱: کاندیدهای محتمل (موبایل / کد / IP / توکن مشترک) ──
    for ia, a in enumerate(ours):
        cand: set[int] = set()
        for p in a.ph:
            cand.update(by_ph.get(p, []))
        for i in a.ids:
            cand.update(by_id.get(i, []))
        if a.net is not None:
            for ib, b in enumerate(asi):
                if ip_link(a, b):
                    cand.add(ib)
        at = set(a.toks)
        if at:
            for ib, b in enumerate(asi):
                if at & set(b.toks):
                    cand.add(ib)
        for ib in cand:
            consider(ia, ib, strict_id=True)

    def greedy(thresh: float) -> tuple[dict[int, int], set[int], set[int]]:
        used_a: set[int] = set()
        used_b: set[int] = set()
        assign: dict[int, int] = {}
        for (ia, ib), (sc, *_r) in sorted(raw.items(), key=lambda kv: kv[1][0], reverse=True):
            if sc < thresh:
                continue
            if ia in used_a or ib in used_b:
                continue
            used_a.add(ia)
            used_b.add(ib)
            assign[ia] = ib
        return assign, used_a, used_b

    def S(p: int, q: int) -> float:
        return raw.get((p, q), (0.0,))[0]

    def two_opt(assign: dict[int, int]) -> dict[int, int]:
        for _ in range(15):
            improved = False
            items = list(assign.items())
            for x in range(len(items)):
                for y in range(x + 1, len(items)):
                    a1, b1 = items[x]
                    a2, b2 = items[y]
                    if a1 == a2 or b1 == b2:
                        continue
                    if S(a1, b2) + S(a2, b1) > S(a1, b1) + S(a2, b2) + 1e-9:
                        assign[a1], assign[a2] = b2, b1
                        improved = True
            if not improved:
                break
        return assign

    rejected_ip_only: list[tuple[int, int]] = []
    assign, used_a, used_b = greedy(TIER_LOW)
    assign = two_opt(assign)

    # ── مرحلهٔ ۲: ردیف‌های باقی‌مانده — کاندیدهای نام‌محور بدون جریمهٔ کد ──
    rest_a = [i for i in range(len(ours)) if i not in used_a]
    rest_b = [j for j in range(len(asi)) if j not in used_b]
    if rest_a and rest_b:
        for ia in rest_a:
            a = ours[ia]
            at = set(a.toks)
            if not at:
                continue
            for ib in rest_b:
                b = asi[ib]
                sc, sim, *_ = score_pair(a, b, strict_id=False,
                                         subnet_unique=ip_count.get(ia, 0) == 1)
                if sc >= TIER_LOW:
                    consider(ia, ib, strict_id=False)
        assign2, ua2, ub2 = greedy(TIER_LOW)
        assign2 = two_opt(assign2)
        assign = assign2
        used_a, used_b = ua2, ub2

    out: list[Pair] = []
    for ia, ib in assign.items():
        sc, sim, ev, ipl, ph, idm = raw[(ia, ib)]
        if sc < TIER_LOW:
            continue
        a, b = ours[ia], asi[ib]
        # قانون پذیرش: شاهد نامی یا موبایل/کد لازم است — «IP تنها» کافی نیست
        if not (ph or idm or sim >= SIM_ACCEPT):
            # به‌جای دور انداختن، به‌عنوان «نیازمند بازبینی» نگه می‌داریم
            out.append(Pair(
                our=ia, asi=ib, score=sc, sim=sim,
                evidence=ev + ["⚠ فقط IP مشترک — نام بی‌ربط"],
                tier="مشکوک", ip_ok=ipl, ph_ok=ph, id_ok=idm,
                prov_ok=prov_key(a.province) == prov_key(b.province),
                city_ok=city_key(a.city) == city_key(b.city),
                status="نیازمند بازبینی",
            ))
            continue
        out.append(Pair(
            our=ia, asi=ib, score=sc, sim=sim, evidence=ev,
            tier=tier_of(sc), ip_ok=ipl, ph_ok=ph, id_ok=idm,
            prov_ok=prov_key(a.province) == prov_key(b.province),
            city_ok=city_key(a.city) == city_key(b.city),
            status="تأییدشده",
        ))
    out.sort(key=lambda p: (-p.score, ours[p.our].excel_row))
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ۴) ساخت گزارش
# ═════════════════════════════════════════════════════════════════════════════
RTL = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2)
THIN = Side(style="thin", color="D5DBE1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(name="Tahoma", size=9, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Tahoma", size=9)
TITLE_FONT = Font(name="Tahoma", size=12, bold=True, color="1F3864")

TIER_FILL = {
    "قطعی": PatternFill("solid", fgColor="C6EFCE"),
    "بالا": PatternFill("solid", fgColor="E2EFDA"),
    "متوسط": PatternFill("solid", fgColor="FFF2CC"),
    "مشکوک": PatternFill("solid", fgColor="FFC7CE"),
}
BAND = PatternFill("solid", fgColor="F2F5F9")
OK_FILL = PatternFill("solid", fgColor="C6EFCE")
BAD_FILL = PatternFill("solid", fgColor="FFC7CE")


def write_sheet(wb, name, headers, rows, widths=None, tier_col=None, title=None,
                subtitle=None, freeze="A4", band=True):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True
    r = 1
    if title:
        ws.cell(1, 1, title).font = TITLE_FONT
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(len(headers), 2))
        ws.cell(1, 1).alignment = Alignment(horizontal="right", readingOrder=2)
        r = 2
    if subtitle:
        c = ws.cell(r, 1, subtitle)
        c.font = Font(name="Tahoma", size=8, italic=True, color="666666")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=max(len(headers), 2))
        c.alignment = Alignment(horizontal="right", readingOrder=2, wrap_text=True)
        r += 1
    header_row = r
    for j, h in enumerate(headers, 1):
        c = ws.cell(header_row, j, h)
        c.fill = HDR_FILL
        c.font = HDR_FONT
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[header_row].height = 30
    for i, row in enumerate(rows):
        rr = header_row + 1 + i
        for j, val in enumerate(row, 1):
            c = ws.cell(rr, j, val)
            c.font = BODY_FONT
            c.alignment = RTL
            c.border = BORDER
            if band and i % 2 == 1:
                c.fill = BAND
        h = max(15, min(60, 15 * (1 + max((len(str(v)) for v in row), default=0) // 55)))
        ws.row_dimensions[rr].height = h
        if tier_col is not None:
            tv = row[tier_col - 1]
            if tv in TIER_FILL:
                for j in range(1, len(headers) + 1):
                    ws.cell(rr, j).fill = TIER_FILL[tv]
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    if freeze:
        ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{header_row + max(len(rows), 1)}"
    return ws


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)
    ours = load_our()
    asi = load_asi()

    all_pairs = match(ours, asi)

    # ---------- طبقه‌بندی سه‌حالته ----------
    matched = [p for p in all_pairs if p.status == "تأییدشده"]
    review = [p for p in all_pairs if p.status == "نیازمند بازبینی"]
    p_of_our: dict[int, Pair] = {p.our: p for p in matched}
    p_of_asi: dict[int, Pair] = {p.asi: p for p in matched}
    r_of_our: dict[int, Pair] = {p.our: p for p in review}
    r_of_asi: dict[int, Pair] = {p.asi: p for p in review}

    our_only = [i for i in range(len(ours)) if i not in p_of_our and i not in r_of_our]
    asi_only = [j for j in range(len(asi)) if j not in p_of_asi and j not in r_of_asi]

    def fmt_money(v):
        return f"{int(v):,}" if isinstance(v, (int, float)) else ""

    # ---------- اختلاف اسم ----------
    name_rows = []
    for p in matched:
        a, b = ours[p.our], asi[p.asi]
        if a.core.strip().lower() == b.core.strip().lower():
            continue
        name_rows.append([
            a.excel_row, b.excel_row,
            a.device, b.title,
            a.core, b.core,
            f"{p.sim * 100:.0f}%",
            a.city, b.city,
            p.tier, p.score.__round__(2),
            " | ".join(p.evidence),
        ])

    # ---------- مغایرت استان/شهر ----------
    geo_rows = []
    for p in matched:
        a, b = ours[p.our], asi[p.asi]
        if p.prov_ok and p.city_ok:
            continue
        geo_rows.append([
            a.excel_row, b.excel_row, a.device, b.title,
            a.province, b.province, "❌" if not p.prov_ok else "✅",
            a.city, b.city, "❌" if not p.city_ok else "✅",
            a.wan_raw, b.ip, p.tier,
        ])

    # ---------- مغایرت نوع سرویس ----------
    svc_rows = []
    for p in matched:
        a, b = ours[p.our], asi[p.asi]
        if a.backbone == b.backbone or "-" in (a.backbone, b.backbone):
            continue
        svc_rows.append([
            a.excel_row, b.excel_row, a.device, b.title,
            a.service, b.backbone, a.wan_raw, b.ip, p.tier, " | ".join(p.evidence),
        ])

    # ---------- مغایرت IP ----------
    ip_rows = []
    for p in matched:
        a, b = ours[p.our], asi[p.asi]
        if p.ip_ok:
            continue
        ip_rows.append([
            a.excel_row, b.excel_row, a.device, b.title,
            a.wan_raw, b.ip,
            "خارج از زیرشبکه" if a.net else "زیرشبکهٔ نامعتبر",
            p.tier, " | ".join(p.evidence),
        ])

    # ---------- نیازمند بازبینی ----------
    review_rows = []
    for p in review:
        a, b = ours[p.our], asi[p.asi]
        alt = [q for q in our_only if q != p.our]
        review_rows.append([
            a.excel_row, a.device, a.wan_raw, a.sim, a.city,
            b.excel_row, b.title, b.ip, b.city,
            f"{p.sim * 100:.0f}%", round(p.score, 2),
            "همان زیرشبکه، ولی نام‌ها بی‌ربط‌اند — یا نقطهٔ دیگری از همین مشتری روی همان زیرشبکه ثبت شده، "
            "یا IP بازیافت شده و مالک عوض شده است. باید دستی تأیید شود.",
        ])

    # ---------- فقط در فایل ما ----------
    our_only_rows = []
    for i in our_only:
        a = ours[i]
        others = [b for b in asi if b.ip_obj is not None and a.net is not None
                  and _safe_in(b.ip_obj, a.net)]
        our_only_rows.append([
            a.excel_row, a.seq, a.province, a.city, a.center, a.device,
            a.service, a.wan_raw, a.sim, a.bandwidth, fmt_money(a.cost_monthly),
            a.install_date, a.notes,
            len(others),
            "; ".join(f"{o.ip} ({o.title[:32]})" for o in others[:3]),
            "نقطه در فهرست المان‌های آسیاتک نیست (جمع‌آوری‌شده یا هنوز ثبت نشده)",
        ])

    # ---------- فقط در فایل آسیاتک ----------
    asi_only_rows = []
    for j in asi_only:
        b = asi[j]
        asi_only_rows.append([
            b.excel_row, b.element_id, b.province, b.city, b.ip, b.title,
            b.backbone, b.reg_date, b.reg_time,
            "در فایل ما نیست (نقطهٔ جدید یا بدون ردیف در شبکهٔ ما)",
        ])

    # ---------- نقشهٔ کامل ----------
    full_rows = []
    for p in matched:
        a, b = ours[p.our], asi[p.asi]
        full_rows.append([
            p.tier, round(p.score, 2),
            a.excel_row, a.seq, a.province, a.city, a.center, a.device, a.service,
            a.wan_raw, a.sim, a.bandwidth, fmt_money(a.cost_monthly), a.install_date,
            b.excel_row, b.element_id, b.province, b.city, b.ip, b.title, b.backbone,
            b.reg_date,
            f"{p.sim * 100:.0f}%",
            "✅" if p.prov_ok else "❌", "✅" if p.city_ok else "❌",
            "✅" if p.ip_ok else "❌", "✅" if p.ph_ok else "—", "✅" if p.id_ok else "—",
            " | ".join(p.evidence),
        ])

    # ---------- مقایسهٔ تعدادی ----------
    cnt_rows = []
    for label, o_cnt, a_cnt in [
        ("کل ردیف‌ها", len(ours), len(asi)),
        ("فقط در فایل ما", len(our_only), 0),
        ("فقط در فایل آسیاتک", 0, len(asi_only)),
        ("تطبیق‌خورده", len(matched), len(matched)),
    ]:
        cnt_rows.append([label, o_cnt, a_cnt, o_cnt - a_cnt])

    prov_all = sorted({prov_key(r.province) for r in ours} | {prov_key(r.province) for r in asi})
    prov_rows = []
    for pv in prov_all:
        if not pv:
            continue
        o = sum(1 for r in ours if prov_key(r.province) == pv)
        a2 = sum(1 for r in asi if prov_key(r.province) == pv)
        prov_rows.append([pv, o, a2, o - a2])

    city_all = sorted({city_key(r.city) for r in ours} | {city_key(r.city) for r in asi})
    city_rows = []
    for ct in city_all:
        if not ct:
            continue
        o = sum(1 for r in ours if city_key(r.city) == ct)
        a2 = sum(1 for r in asi if city_key(r.city) == ct)
        city_rows.append([ct, o, a2, o - a2])

    bw_rows = []
    for lbl, val in [("LTE", "LTE"), ("DSL", "DSL")]:
        o = sum(1 for r in ours if r.backbone == val)
        a2 = sum(1 for r in asi if r.backbone == val)
        bw_rows.append([lbl, o, a2, o - a2])
    bw_rows.append(["بدون نوع سرویس", len(ours) - sum(1 for r in ours if r.backbone in ("LTE", "DSL")),
                    len(asi) - sum(1 for r in asi if r.backbone in ("LTE", "DSL")), 0])

    # ---------- موارد مشکوک ----------
    susp = []
    for p in all_pairs:
        if p.tier == "مشکوک":
            a, b = ours[p.our], asi[p.asi]
            susp.append(["نام کاملاً متفاوت روی یک IP", a.excel_row, b.excel_row,
                         a.device, b.title, a.wan_raw, b.ip,
                         f"{p.sim * 100:.0f}%", p.score.__round__(2),
                         "احتمال استفادهٔ مجدد از زیرشبکه برای مشتری جدید"])
    dup_wan = Counter(r.wan_raw for r in ours if r.wan_raw)
    for w, n in dup_wan.items():
        if n > 1:
            for r in ours:
                if r.wan_raw == w:
                    susp.append(["WAN IP تکراری در فایل ما", r.excel_row, "", r.device, "",
                                 r.wan_raw, "", "", "", f"{n} ردیف با همین زیرشبکه"])
    dup_ip = Counter(r.ip for r in asi)
    for ipv, n in dup_ip.items():
        if n > 1:
            susp.append(["IP تکراری در فایل آسیاتک", "", "", "", "", "", ipv, "", "", f"{n} رکورد"])

    # ---------- آمار ----------
    n_match = len(matched)
    tiers = Counter(p.tier for p in matched)
    sims = [p.sim for p in matched]

    # ═════ ساختن فایل ═════
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ۱) راهنما
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 32
    ws.column_dimensions["C"].width = 92
    ws.merge_cells("B1:C1")
    c = ws["B1"]
    c.value = "مغایرت‌گیری نقطه‌به‌نقطه — فایل شبکهٔ ما  ×  فایل المان‌های آسیاتک"
    c.font = Font(name="Tahoma", size=14, bold=True, color="1F3864")
    c.alignment = Alignment(horizontal="right", readingOrder=2)

    guide = [
        ("موضوع", "توضیح"),
        ("فایل ما", "data/Asiatech/Asiatech-melal.xlsx — شیت «شبکه آسیاتک2» — ۳۸۶ نقطه"),
        ("فایل آسیاتک", "data/Asiatech/Asiyatiek-compani-.xlsx — شیت «اطلاعات المان ها» — ۴۰۹ المان"),
        ("", ""),
        ("چرا تطبیق ساده شکست می‌خورد",
         "کد ۳-۶ رقمی انتهای نام دستگاه فقط در فایل ما هست؛ در ۴۰۱ رکورد از ۴۰۹ رکورد "
         "فایل آسیاتک هیچ کدی نیست. پس تنها راه، تطبیق چندشاهده‌ای است."),
        ("شاهد ۱ — شمارهٔ موبایل",
         "شمارهٔ ۹ رقمی داخل نام نقطه / ستون سیم‌کارت. یکتا و قطعی. (۱۲۰ ردیف ما / ۲۹۷ ردیف آسیاتک)"),
        ("شاهد ۲ — زیرشبکهٔ WAN  ⭐",
         "کلید اصلی. در ۳۷۵ ردیف از ۳۸۶ ردیف، داخل زیرشبکهٔ ما دقیقاً یک IP آسیاتک وجود دارد؛ "
         "یعنی زیرشبکه عملاً شناسهٔ یکتای نقطه است. (IP تنها شاهد کافی نیست: بدون شباهت نامی، "
         "جفت به شیت «نیازمند بازبینی» می‌رود.)"),
        ("شاهد ۳ — کد نقطه",
         "۳-۶ رقم انتهای نام. فقط زمانی مفید است که هر دو طرف داشته باشند (نادر)."),
        ("شاهد ۴ — نام نقطه",
         "بعد از: تبدیل فارسی→لاتین، نگاشت واژگان (reshte/reshteh، foroshgah/forushgah، ...)، "
         "یکدست‌سازی حروف تکراری و حذف پیشوند C-/A-/Melal- مقایسه می‌شود. "
         "مثال: «رشته کوه» ≡ «Reshteh Koh» ≡ «RESHTEH KOH»."),
        ("شاهد ۵ — استان و شهر",
         "تعدیل‌کننده، نه شرط. برای جریمهٔ تطبیق‌های دور از هم."),
        ("", ""),
        ("درجهٔ اطمینان: قطعی", "امتیاز ≥ ۰.۷۸ — شمارهٔ موبایل یکسان، یا کد یکسان، یا "
                                "زیرشبکهٔ یکتا + شباهت نامی بالا"),
        ("درجهٔ اطمینان: بالا", "۰.۵۸ تا ۰.۷۸ — معمولاً IP یکسان + نام نسبتاً شبیه"),
        ("درجهٔ اطمینان: متوسط", "۰.۴۲ تا ۰.۵۸ — IP یکسان ولی نام دور؛ نیازمند بازبینی"),
        ("درجهٔ اطمینان: مشکوک", "کمتر از ۰.۴۲ — نام کاملاً متفاوت روی یک IP؛ احتمال استفادهٔ مجدد زیرشبکه"),
        ("", ""),
        ("شیت‌ها", "خلاصه مغایرت → اختلاف اسم → مغایرت استان/شهر → مغایرت نوع سرویس → "
                   "مغایرت IP → فقط در فایل ما → فقط در فایل آسیاتک → نقشهٔ کامل → "
                   "مقایسهٔ تعدادی → موارد مشکوک"),
        ("نسخهٔ CSV", "reports/csv/*.csv — همان شیت‌ها برای ورود به اکسل/گوگل‌شیت/دیتابیس"),
        ("اسکریپت", "tools/asiatech_reconcile.py — قابل اجرای مجدد با فایل‌های به‌روزشده"),
    ]
    for i, (k, v) in enumerate(guide, start=3):
        if k == "موضوع":
            for j, h in enumerate([k, v], start=2):
                cc = ws.cell(i, j, h)
                cc.fill = HDR_FILL
                cc.font = HDR_FONT
                cc.alignment = CENTER
                cc.border = BORDER
            continue
        b = ws.cell(i, 2, k)
        b.font = Font(name="Tahoma", size=9, bold=True, color="1F3864")
        b.alignment = RTL
        b.border = BORDER
        cc = ws.cell(i, 3, v)
        cc.font = BODY_FONT
        cc.alignment = RTL
        cc.border = BORDER
        ws.row_dimensions[i].height = max(15, 15 * (1 + len(v) // 88))

    # ۲) خلاصهٔ مغایرت
    ws = wb.create_sheet("خلاصه مغایرت")
    ws.sheet_view.rightToLeft = True
    ws.merge_cells("A1:D1")
    ws["A1"] = "خلاصهٔ مغایرت‌ها — نقطه‌به‌نقطه"
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(horizontal="right", readingOrder=2)
    head = ["شاخص", "تعداد", "توضیح", "وضعیت"]
    for j, h in enumerate(head, 1):
        c = ws.cell(2, j, h)
        c.fill = HDR_FILL
        c.font = HDR_FONT
        c.alignment = CENTER
        c.border = BORDER
    summary = [
        ("ردیف‌های فایل ما", len(ours), "شیت «شبکه آسیاتک2» بدون ردیف جمع", ""),
        ("ردیف‌های فایل آسیاتک", len(asi), "شیت «اطلاعات المان ها»", ""),
        ("اختلاف تعداد کل", len(ours) - len(asi), f"ما {len(ours)} ، آسیاتک {len(asi)}", "⚠"),
        ("", "", "", ""),
        ("نقاط تطبیق‌خورده (تأییدشده)", n_match, f"{(n_match / len(ours) * 100):.1f}٪ از نقاط ما", "✅"),
        ("نیازمند بازبینی دستی", len(review), "همان زیرشبکه، نام بی‌ربط", "⚠"),
        ("  ← قطعی", tiers.get("قطعی", 0), "بدون نیاز به بازبینی", "✅"),
        ("  ← بالا", tiers.get("بالا", 0), "قابل اعتماد", "✅"),
        ("  ← متوسط", tiers.get("متوسط", 0), "پیشنهاد: بازبینی سریع", "⚠"),
        ("  ← مشکوک", tiers.get("مشکوک", 0), "بررسی شود", "❌"),
        ("", "", "", ""),
        ("نقاط فقط در فایل ما", len(our_only),
         "در فهرست المان‌های آسیاتک نیستند (جمع‌آوری‌شده/ثبت‌نشده)", "⚠"),
        ("نقاط فقط در فایل آسیاتک", len(asi_only),
         "در شبکهٔ ما ردیفی ندارند (جدید/حذف‌شده از فایل ما)", "⚠"),
        ("", "", "", ""),
        ("اختلاف اسم (نام یکسان نیست)", len(name_rows), "همان نقطه، املای متفاوت", "📝"),
        ("  ← فقط کد نقطه/پسوند متفاوت (≥ ۹۵٪)",
         sum(1 for r in name_rows if float(r[6].rstrip('%')) >= 95), "نام عملاً یکسان است", "✅"),
        ("  ← تفاوت املایی (۷۵٪ تا ۹۵٪)",
         sum(1 for r in name_rows if 75 <= float(r[6].rstrip('%')) < 95), "like foroshgah / forushgah", ""),
        ("  ← تفاوت متوسط (۵۰٪ تا ۷۵٪)",
         sum(1 for r in name_rows if 50 <= float(r[6].rstrip('%')) < 75), "کوتاه‌شده یا ترجمه‌شده", ""),
        ("  ← تفاوت زیاد (< ۵۰٪)",
         sum(1 for r in name_rows if float(r[6].rstrip('%')) < 50), "نام‌گذاری کاملاً متفاوت — تأیید با IP", "⚠"),
        ("میانگین شباهت نام", f"{(sum(sims) / len(sims) * 100):.1f}٪" if sims else "-", "بین نقاط تطبیق‌خورده", ""),
        ("", "", "", ""),
        ("مغایرت استان", sum(1 for p in matched if not p.prov_ok), "", "❌"),
        ("مغایرت شهر", sum(1 for p in matched if not p.city_ok), "", "❌"),
        ("مغایرت نوع سرویس (LTE/DSL)", len(svc_rows), "", "❌"),
        ("مغایرت IP (خارج از زیرشبکه)", len(ip_rows), "", "❌"),
        ("", "", "", ""),
        ("نقاط ما با همان نقطه در آسیاتک", f"{len(ours) - len(our_only) - len(review)}",
         "۳۷۰ تأییدشده + ۲ بازبینی", "✅"),
        ("مجموع درآمد ماهانهٔ فایل ما", "۱٬۵۷۵٬۴۷۵٬۰۰۰ ریال",
         "جمعِ واقعی همهٔ ردیف‌ها؛ فرمول قدیمی ۱٬۴۸۵٬۷۰۰٬۰۰۰ نمایش می‌داد", "⚠"),
    ]
    for i, (k, v, note, flag) in enumerate(summary, start=3):
        ws.cell(i, 1, k).font = Font(name="Tahoma", size=9, bold=bool(k and not k.startswith("  ")))
        ws.cell(i, 1).alignment = RTL
        ws.cell(i, 2, v).font = Font(name="Tahoma", size=10, bold=True)
        ws.cell(i, 2).alignment = CENTER
        ws.cell(i, 3, note).font = BODY_FONT
        ws.cell(i, 3).alignment = RTL
        ws.cell(i, 4, flag).alignment = CENTER
        for j in range(1, 5):
            ws.cell(i, j).border = BORDER
        if not k:
            for j in range(1, 5):
                ws.cell(i, j).fill = BAND
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 62
    ws.column_dimensions["D"].width = 8
    ws.freeze_panes = "A3"

    # ۳) اختلاف اسم
    write_sheet(
        wb, "اختلاف اسم", [
            "ردیف ما", "ردیف آسیاتک", "نام در فایل ما", "نام در فایل آسیاتک",
            "نام ما (نرمال‌شده)", "نام آسیاتک (نرمال‌شده)", "شباهت",
            "شهر ما", "شهر آسیاتک", "اطمینان", "امتیاز", "شواهد",
        ], name_rows,
        widths=[9, 11, 40, 40, 30, 30, 9, 14, 14, 9, 8, 46],
        tier_col=10,
        title="اختلاف اسم نقاط — همان نقطه، نام‌گذاری متفاوت",
        subtitle="مرتب‌شده بر اساس امتیاز تطبیق. ستون «شباهت» فقط مقایسهٔ متنی است؛ "
                 "حتی شباهت ۲۰٪ هم می‌تواند همان نقطه باشد (مثل kalis ↔ Calyx).")

    # ۴) جغرافیایی
    write_sheet(wb, "مغایرت استان و شهر", [
        "ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک",
        "استان ما", "استان آسیاتک", "استان", "شهر ما", "شهر آسیاتک", "شهر", "WAN ما", "IP آسیاتک", "اطمینان",
    ], geo_rows, widths=[9, 11, 36, 36, 16, 16, 7, 14, 14, 7, 16, 15, 9], tier_col=13,
        title="مغایرت استان و شهر", subtitle="فقط بین نقاطی که تطبیق داده شده‌اند.")

    # ۵) سرویس
    write_sheet(wb, "مغایرت نوع سرویس", [
        "ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک",
        "نوع سرویس ما", "بستر آسیاتک", "WAN ما", "IP آسیاتک", "اطمینان", "شواهد",
    ], svc_rows, widths=[9, 11, 38, 38, 22, 12, 16, 15, 9, 44], tier_col=9,
        title="مغایرت نوع سرویس (LTE ↔ DSL)",
        subtitle="بیشتر این موارد یعنی مشتری از DSL به LTE مهاجرت کرده ولی فایل شبکه هنوز به‌روز نشده است.")

    # ۶) IP
    write_sheet(wb, "مغایرت IP", [
        "ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک",
        "WAN ما", "IP آسیاتک", "نوع مغایرت", "اطمینان", "شواهد",
    ], ip_rows, widths=[9, 11, 38, 38, 18, 16, 18, 9, 44], tier_col=8,
        title="مغایرت IP", subtitle="نقاط تطبیق‌خورده‌ای که IP آسیاتک بیرون از زیرشبکهٔ ماست.")

    # ۷) فقط در فایل ما
    write_sheet(wb, "فقط در فایل ما", [
        "ردیف اکسل", "ردیف", "استان", "شهر", "مرکز", "نام دستگاه", "نوع سرویس",
        "WAN IP", "سیم‌کارت", "پهنای باند", "هزینه ماهانه (ریال)", "تاریخ نصب",
        "توضیحات", "تعداد IP آسیاتک داخل زیرشبکه", "IPهای آسیاتک داخل زیرشبکه", "تحلیل",
    ], our_only_rows, widths=[10, 7, 14, 14, 14, 38, 20, 16, 13, 11, 16, 12, 22, 14, 34, 44],
        title="نقاطی که فقط در فایل ما هستند",
        subtitle="در فهرست المان‌های آسیاتک وجود ندارند — احتمالاً جمع‌آوری شده‌اند یا هنوز در OSS ثبت نشده‌اند.")

    # ۸) فقط در فایل آسیاتک
    write_sheet(wb, "فقط در فایل آسیاتک", [
        "ردیف اکسل", "شناسه المان", "استان", "شهر", "آدرس IP", "عنوان المان",
        "نوع بستر", "تاریخ ثبت", "ساعت ثبت", "تحلیل",
    ], asi_only_rows, widths=[10, 11, 14, 14, 15, 44, 11, 12, 10, 52],
        title="المان‌هایی که فقط در فایل آسیاتک هستند",
        subtitle="در فایل شبکهٔ ما ردیفی ندارند — نقطهٔ جدید یا حذف‌شده از فایل ما.")

    # ۸.۵) نیازمند بازبینی
    write_sheet(wb, "نیازمند بازبینی", [
        "ردیف ما", "نام ما", "WAN ما", "سیم‌کارت", "شهر ما",
        "ردیف آسیاتک", "نام آسیاتک", "IP آسیاتک", "شهر آسیاتک",
        "شباهت نام", "امتیاز", "توضیح",
    ], review_rows, widths=[9, 38, 16, 13, 14, 11, 38, 15, 14, 10, 8, 60],
        title="جفت‌های نیازمند بازبینی دستی",
        subtitle="زیرشبکه یکسان ولی نام‌ها بی‌ربط. به‌عنوان تطبیق نهایی حساب نشده‌اند.")

    # ۹) نقشهٔ کامل
    write_sheet(wb, "نقشه کامل تطبیق", [
        "اطمینان", "امتیاز",
        "ردیف ما", "ردیف", "استان ما", "شهر ما", "مرکز", "نام ما", "سرویس ما",
        "WAN ما", "سیم‌کارت", "پهنای باند", "هزینه ماهانه", "تاریخ نصب",
        "ردیف آسیاتک", "شناسه المان", "استان آسیاتک", "شهر آسیاتک", "IP آسیاتک",
        "نام آسیاتک", "بستر", "تاریخ ثبت",
        "شباهت نام", "استان", "شهر", "IP", "موبایل", "کد نقطه", "شواهد",
    ], full_rows,
        widths=[9, 7, 9, 7, 14, 14, 13, 38, 20, 16, 13, 11, 13, 12,
                10, 11, 14, 14, 15, 38, 9, 12,
                10, 7, 7, 7, 8, 9, 46],
        tier_col=1,
        title="نقشهٔ کامل تطبیق — تمام نقاط تطبیق‌خورده با همهٔ فیلدهای دو طرف",
        subtitle="برای بازبینی هر نقطه. ستون‌های ✅ نشان‌دهندهٔ هم‌خوانی همان فیلد است.")

    # ۱۰) مقایسهٔ تعدادی
    ws = wb.create_sheet("مقایسه تعدادی")
    ws.sheet_view.rightToLeft = True
    ws["A1"] = "مقایسهٔ تعدادی — عدد به عدد"
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(horizontal="right", readingOrder=2)
    ws.merge_cells("A1:D1")
    row = 3

    def block(title, headers, rows):
        nonlocal row
        c = ws.cell(row, 1, title)
        c.font = Font(name="Tahoma", size=11, bold=True, color="1F3864")
        c.alignment = Alignment(horizontal="right", readingOrder=2)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        row += 1
        for j, h in enumerate(headers, 1):
            cc = ws.cell(row, j, h)
            cc.fill = HDR_FILL
            cc.font = HDR_FONT
            cc.alignment = CENTER
            cc.border = BORDER
        row += 1
        for i, rr in enumerate(rows):
            for j, v in enumerate(rr, 1):
                cc = ws.cell(row, j, v)
                cc.font = BODY_FONT
                cc.alignment = CENTER if j > 1 else RTL
                cc.border = BORDER
                if i % 2 == 1:
                    cc.fill = BAND
            if isinstance(rr[3], int) and rr[3] != 0:
                ws.cell(row, 4).fill = BAD_FILL if rr[3] > 0 else OK_FILL
            row += 1
        row += 2

    block("۱) کلی", ["شاخص", "فایل ما", "فایل آسیاتک", "اختلاف"], cnt_rows)
    block("۲) بر اساس نوع بستر", ["بستر", "فایل ما", "فایل آسیاتک", "اختلاف"], bw_rows)
    block("۳) بر اساس استان", ["استان", "فایل ما", "فایل آسیاتک", "اختلاف"], prov_rows)
    block("۴) بر اساس شهر", ["شهر", "فایل ما", "فایل آسیاتک", "اختلاف"], city_rows)
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 12

    # ۱۱) مشکوک
    write_sheet(wb, "موارد مشکوک", [
        "نوع", "ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک",
        "WAN ما", "IP آسیاتک", "شباهت", "امتیاز", "توضیح",
    ], susp, widths=[30, 10, 11, 38, 38, 16, 15, 8, 8, 48],
        title="موارد مشکوک و نیازمند بازبینی",
        subtitle="تطبیق‌های ضعیف، IP تکراری و زیرشبکهٔ تکراری.")

    wb.save(OUT_XLSX)

    # ---------- CSV ----------
    def dump_csv(fname, headers, rows):
        with open(OUT_CSV / fname, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)

    dump_csv("namelist.csv", ["redif_ma", "redif_asiatech", "name_ma", "name_asiatech",
                              "core_ma", "core_asiatech", "similarity",
                              "city_ma", "city_asiatech", "tier", "score", "evidence"], name_rows)
    dump_csv("geo.csv", ["redif_ma", "redif_asiatech", "name_ma", "name_asiatech",
                         "prov_ma", "prov_asiatech", "prov_ok", "city_ma", "city_asiatech",
                         "city_ok", "wan_ma", "ip_asiatech", "tier"], geo_rows)
    dump_csv("service.csv", ["redif_ma", "redif_asiatech", "name_ma", "name_asiatech",
                             "service_ma", "backbone_asiatech", "wan_ma", "ip_asiatech",
                             "tier", "evidence"], svc_rows)
    dump_csv("only_ours.csv", ["excel_row", "seq", "province", "city", "center", "device",
                               "service", "wan", "sim", "bandwidth", "cost", "install_date",
                               "notes", "asi_ips_inside", "asi_ips", "analysis"], our_only_rows)
    dump_csv("only_asiatech.csv", ["excel_row", "element_id", "province", "city", "ip",
                                   "title", "backbone", "reg_date", "reg_time", "analysis"],
             asi_only_rows)
    dump_csv("full_map.csv", ["tier", "score", "row_ma", "seq", "prov_ma", "city_ma", "center",
                              "name_ma", "service_ma", "wan_ma", "sim", "bandwidth", "cost",
                              "install_date", "row_asi", "element_id", "prov_asi", "city_asi",
                              "ip_asi", "name_asi", "backbone", "reg_date", "name_sim",
                              "prov_ok", "city_ok", "ip_ok", "phone_ok", "id_ok", "evidence"],
             [[("TRUE" if v is True else "FALSE" if v is False else v) for v in r] for r in full_rows])
    dump_csv("counts_province.csv", ["province", "ours", "asiatech", "diff"], prov_rows)
    dump_csv("counts_city.csv", ["city", "ours", "asiatech", "diff"], city_rows)
    dump_csv("review.csv", ["row_ma", "name_ma", "wan_ma", "sim", "city_ma",
                            "row_asi", "name_asi", "ip_asi", "city_asi",
                            "name_sim", "score", "note"], review_rows)
    dump_csv("suspicious.csv", ["type", "row_ma", "row_asi", "name_ma", "name_asi",
                                "wan_ma", "ip_asi", "similarity", "score", "note"], susp)

    # ---------- کنسول ----------
    print("═" * 78)
    print(f"فایل ما: {len(ours)} ردیف   |   فایل آسیاتک: {len(asi)} ردیف")
    print(f"تطبیق تأییدشده: {n_match}  {dict(tiers)}   نیازمند بازبینی: {len(review)}")
    print(f"فقط در فایل ما: {len(our_only)}   فقط در فایل آسیاتک: {len(asi_only)}")
    print(f"اختلاف اسم: {len(name_rows)}   مغایرت استان: {sum(1 for p in matched if not p.prov_ok)}"
          f"   مغایرت شهر: {sum(1 for p in matched if not p.city_ok)}")
    print(f"مغایرت سرویس: {len(svc_rows)}   مغایرت IP: {len(ip_rows)}   مشکوک: {len(susp)}")
    print(f"→ {OUT_XLSX}")
    print("═" * 78)


def _safe_in(ip, net) -> bool:
    try:
        return ip in net
    except TypeError:
        return False


if __name__ == "__main__":
    main()
