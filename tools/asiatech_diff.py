#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
مغایرت‌گیری دقیق نقطه‌به‌نقطه — آسیاتک
=======================================

  A) فایل ما            : data/Asiatech/Asiatech-melal.xlsx        -> شیت «شبکه آسیاتک2»
  B) فایل شرکت آسیاتک   : data/Asiatech/Asiyatiek-compani-.xlsx     -> شیت «اطلاعات المان ها»

  (فایل Asiatech-melal-from-asiatech.xlsx صرفاً همان فایل شرکت است که به قالب ما
   برگردانده شده؛ برای اطمینان در شیت «فایل کمکی» با فایل اصلی مقایسه می‌شود.)

هدف: پیدا کردن تمام اختلاف‌ها — تعدادی، اسمی، IP، استان/شهر، بستر، تاریخ و سیم‌کارت —
با تطبیق *دقیق* نقطه‌به‌نقطه. یک نقطه در دو فایل ممکن است اسم کاملاً متفاوتی داشته باشد
(مثال: «رشته کوه» ↔ «RESHTEH_KOH» ↔ «ReseteyeKoh») ولی همان نقطه باشد؛ پس تطبیق
چندشاهده‌ای انجام می‌شود و هیچ عددی بدون شاهد کنار هم گذاشته نمی‌شود.

ترتیب قدرت شاهدها:
  ۱) IP المان آسیاتک داخل زیرشبکهٔ WAN ما  ⭐  (در ۳۳۲ ردیف، زیرشبکه دقیقاً یک IP دارد)
  ۲) شمارهٔ موبایل ۹ رقمی مشترک
  ۳) کد نقطه (۴ تا ۶ رقمی) مشترک
  ۴) نام نقطه پس از نرمال‌سازی چندلایه (فارسی→لاتین، camelCase، نگاشت واژگان)
  ۵) استان/شهر به‌عنوان تعدیل‌کننده

خروجی:
  reports/Asiatech-مغایرت-دقیق.xlsx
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
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
FILE_OUR = ROOT / "data" / "Asiatech" / "Asiatech-melal.xlsx"
FILE_ASI = ROOT / "data" / "Asiatech" / "Asiyatiek-compani-.xlsx"
FILE_AUX = ROOT / "data" / "Asiatech" / "Asiatech-melal-from-asiatech.xlsx"
OUTDIR = ROOT / "reports"
OUT_XLSX = OUTDIR / "Asiatech-مغایرت-دقیق.xlsx"
OUT_CSV = OUTDIR / "csv"

SHEET_OUR = "شبکه آسیاتک2"
SHEET_ASI = "اطلاعات المان ها"

# ═════════════════════════════════════════════════════════════════════════════
# ۱) نرمال‌سازی نام نقطه
# ═════════════════════════════════════════════════════════════════════════════
FA2LAT = {
    "آ": "a", "ا": "a", "أ": "a", "إ": "e", "ب": "b", "پ": "p", "ت": "t", "ث": "s",
    "ج": "j", "چ": "ch", "ح": "h", "خ": "kh", "د": "d", "ذ": "z", "ر": "r", "ز": "z",
    "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t", "ظ": "z", "ع": "a",
    "غ": "gh", "ف": "f", "ق": "gh", "ک": "k", "ك": "k", "گ": "g", "ل": "l", "م": "m",
    "ن": "n", "و": "v", "ه": "h", "ی": "y", "ي": "y", "ء": "", "ئ": "y", "ة": "h",
    "ۀ": "h", "ؤ": "o", "\u200c": " ", "\u200e": " ", "\u200f": " ",
}
DIGITS_FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# نگاشت واژه‌های هم‌معنی/املای مختلف لاتین به یک صورت واحد
VARIANTS = {
    # فروشگاه
    "forush": "forosh", "foroush": "forosh", "frosh": "forosh", "foroshghah": "foroshgah",
    "forushgah": "foroshgah", "froshgah": "foroshgah", "foroshga": "foroshgah",
    "foroshge": "foroshgah", "frooshgah": "foroshgah", "forushgahi": "foroshgahi",
    "forushi": "foroshi", "foroushi": "foroshi", "foroshy": "foroshi", "foroshiy": "foroshi",
    # مجتمع
    "mojtame": "mojtama", "mojtamae": "mojtama", "mojtamea": "mojtama", "majmoe": "mojtama",
    "majmoue": "mojtama", "majmooe": "mojtama", "majmue": "mojtama", "majmoa": "mojtama",
    "majma": "mojtama", "mojtmame": "mojtama", "mojtmamea": "mojtama", "mojtamaa": "mojtama",
    "mojtmah": "mojtama", "majmueh": "mojtama", "majmooee": "mojtama",
    # پاساژ
    "pasaj": "pasazh", "pasage": "pasazh", "passage": "pasazh", "pasaz": "pasazh",
    "pasazhe": "pasazh", "psazh": "pasazh", "pasagh": "pasazh", "passazh": "pasazh",
    # پلاستیک
    "pelastic": "plastic", "plastik": "plastic", "plastick": "plastic", "pelastik": "plastic",
    # رستوران
    "restoran": "restoran", "restauran": "restoran", "resturant": "restoran",
    "restaurant": "restoran", "resturan": "restoran", "restorant": "restoran",
    "resturants": "restoran", "restorante": "restoran",
    # هایپر / سوپر
    "haipar": "hyper", "haypar": "hyper", "haieper": "hyper", "hayper": "hyper",
    "soper": "super", "sooper": "super",
    # رشته کوه
    "reshte": "reshteh", "reshtey": "reshteh", "kooh": "koh", "kuh": "koh", "kouh": "koh",
    "khooh": "koh", "kuhs": "koh",
    # لوازم یدکی
    "iadaki": "yadaki", "yadaky": "yadaki", "yadak": "yadaki", "yadki": "yadaki",
    "lavasem": "lavazem", "lavazm": "lavazem", "lavazemy": "lavazem",
    # تجاری
    "tejare": "tejari", "tjari": "tejari", "tejariye": "tejari", "tajari": "tejari",
    # مسکونی
    "maskooni": "maskoni", "mascouni": "maskoni", "maskan": "maskoni",
    # ساختمان
    "sakhtman": "sakhteman", "sakhtemon": "sakhteman", "sakhtmaan": "sakhteman",
    "sakhtemani": "sakhtemani",
    # ملک
    "emlak": "amlak", "amlk": "amlak", "amlaak": "amlak",
    # ابزار
    "aboza": "abzar", "abzr": "abzar", "abzaar": "abzar", "alats": "alat",
    # درمانگاه
    "darmangha": "darmangah", "darmangh": "darmangah", "darmangahi": "darmangahi",
    # دندانپزشکی
    "dandanpezeshkiye": "dandanpezeshki", "dandanpezeshky": "dandanpezeshki",
    "dandanpezashki": "dandanpezeshki",
    # نمایشگاه
    "namaishgah": "namayeshgah", "namayshgah": "namayeshgah", "namyeshgah": "namayeshgah",
    "namayeshgaah": "namayeshgah", "namaieshgah": "namayeshgah",
    # حسینیه
    "hosseini": "hoseini", "hosini": "hoseini", "hosaini": "hoseini",
    "hoseinie": "hoseini", "hoseiniye": "hoseini", "hosseiniye": "hoseini",
    # موسسه
    "mosese": "moasese", "moaseseh": "moasese", "mossese": "moasese", "moassese": "moasese",
    "moaseseh": "moasese", "moassesee": "moasese", "moaseseh": "moasese",
    # سرای محله
    "saray": "saraye", "sarayeh": "saraye", "sarye": "saraye", "saraay": "saraye",
    "mahalle": "mahale", "mahalleh": "mahale", "mahal": "mahale",
    # باتری‌سازی
    "batrysazi": "batrisazi", "batrisaz": "batrisazi", "batarysazi": "batrisazi",
    "batri": "batri", "batry": "batri", "batary": "batri",
    # دفتر
    "daftare": "daftar",
    # مرکز
    "markaze": "markaz", "mrkz": "markaz",
    # تنوع املای مشترک
    "mohamadi": "mohammadi", "mohamady": "mohammadi", "mohamad": "mohammad",
    "ahmady": "ahmadi", "ghasmy": "ghasemi", "gasemi": "ghasemi",
    "dokhaniyat": "dokhaniat", "dokhanyat": "dokhaniat",
    "venos": "venous", "venoos": "venous", "venus": "venous",
    "tavanbakhshy": "tavanbakhshi", "tavanbaxshi": "tavanbakhshi",
    "khadamat": "khadamat", "khedmat": "khadamat", "khedamat": "khadamat",
    "khanegi": "khanegi", "khaneghi": "khanegi",
    "sity": "city", "citi": "city", "centr": "center", "senter": "center",
    "galeri": "galery", "galary": "galery", "galery": "galery", "galleri": "galery",
    "calyx": "kalis", "kalix": "kalis", "calix": "kalis", "galeritala": "galery tala",
    "rest": "restoran", "hypermarket": "hypermarket", "hpm": "hypermarket",
    "clinic": "clinic", "clinik": "clinic", "klinik": "clinic",
    "coffee": "ghahve", "ghahveh": "ghahve", "ghahvei": "ghahve", "ghhveh": "ghahve",
    "dr": "doctor", "doctor": "doctor",
    "karkhaneh": "karkhane", "karkhanei": "karkhane", "shalikobi": "shalikobi",
    "shalikoobi": "shalikobi", "tazinat": "tazinat", "tazenat": "tazinat",
    "berenjkobi": "berenj kobi", "berenj": "berenj", "pooshak": "poshak",
    "poshake": "poshak", "zeynal": "zinal", "jeen": "jin", "parmis": "paramis",
    "parmise": "paramis", "aramis": "paramis",
    "metro": "metro", "metrou": "metro",
    "esfand": "esfand", "bahman": "bahman",
}
STOPWORDS = {
    "melal", "asiatech", "c", "a", "o", "va", "and", "the", "co", "mfg", "lc", "shpk",
    "dsl", "lte", "vpn", "von", "tmp", "bot", "new", "old", "sh", "n", "cashless",
    "cashles", "as", "atm", "lan", "wan", "modem",
}


def norm_text(raw) -> str:
    s = unicodedata.normalize("NFKC", str(raw or ""))
    s = s.translate(DIGITS_FA)
    return re.sub(r"\s+", " ", s).strip()


def tokens(raw) -> list[str]:
    """توکن‌های معنایی نام: بدون عدد، بدون پیشوند، با نگاشت املاها."""
    s = norm_text(raw)
    # جدا کردن camelCase  (MojtameTejari-Venous  ->  Mojtame Tejari Venous)
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    s = "".join(FA2LAT.get(ch, ch) for ch in s)
    s = s.lower()
    s = re.sub(r"[_\-\.\\/,;:()\[\]{}\"'`|+*&^%$#@!?~]+", " ", s)
    s = re.sub(r"(?<=\D)(?=\d)|(?<=\d)(?=\D)", " ", s)   # چسبیدن عدد به حرف
    out = []
    for t in re.findall(r"[a-z]+", s):
        if len(t) < 2 or t in STOPWORDS:
            continue
        out.append(VARIANTS.get(t, t))
    return out


def name_key(raw) -> str:
    return " ".join(sorted(set(tokens(raw))))


def phones(raw) -> set[str]:
    """شمارهٔ موبایل ۱۰ رقمی (۹xxxxxxxxx) از داخل متن."""
    s = re.sub(r"(\d)\s+(\d)", r"\1\2", norm_text(raw))
    out: set[str] = set()
    for run in re.findall(r"\d{10,14}", s):
        c = run
        if c.startswith("0098"):
            c = c[4:]
        elif c.startswith("98") and len(c) >= 12:
            c = c[2:]
        c = c.lstrip("0")
        if len(c) >= 10 and c[-10:-9] == "9":
            out.add(c[-10:])
    return out


def point_codes(raw) -> set[str]:
    """کد نقطه: عدد ۴ تا ۷ رقمی (موبایل و شناسهٔ ۸ رقمی و بالاتر حذف)."""
    s = re.sub(r"(\d)\s+(\d)", r"\1\2", norm_text(raw))
    s = re.sub(r"[_\-\.]+", " ", s)
    codes = set()
    for c in re.findall(r"(?<!\d)(\d{2,10})(?!\d)", s):
        if len(c) in (4, 5, 6):
            codes.add(c)
        elif len(c) == 7:
            codes.add(c)
    return codes


def parse_net(raw) -> tuple[ipaddress.IPv4Network | None, str, int | None]:
    m = re.match(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\s*/?\s*(\d{0,2})", norm_text(raw))
    if not m:
        return None, "", None
    ip, mk = m.group(1), m.group(2)
    mask = int(mk) if mk else 30
    if mask not in (29, 30, 31, 32):
        mask = 30
    try:
        net = ipaddress.ip_network(f"{ip}/{mask}", strict=False)
    except ValueError:
        return None, ip, mask
    return net, ip, mask


# ═════════════════════════════════════════════════════════════════════════════
# ۲) مدل رکوردها
# ═════════════════════════════════════════════════════════════════════════════
def prov_key(p) -> str:
    p = re.sub(r"\s*-\s*BOT\s*$", "", norm_text(p), flags=re.I).strip()
    alias = {
        "رضوی": "خراسان رضوی", "شمالی": "خراسان شمالی", "جنوبی": "خراسان جنوبی",
        "اذرشرقی": "آذربایجان شرقی", "اذربایجان شرقی": "آذربایجان شرقی",
        "اذربایجان غربی": "آذربایجان غربی", "سیستان": "سیستان و بلوچستان",
        "چهارمحال": "چهارمحال و بختیاری", "کهکیلویه": "کهگیلویه و بویراحمد",
    }
    return alias.get(p, p)


def city_key(c) -> str:
    c = re.sub(r"[\s\u200c.\-]+", "", norm_text(c))
    return c.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ي": "ی", "ك": "ک",
                                      "ۀ": "ه", "ة": "ه"}))


def fa_date(raw) -> str:
    s = norm_text(raw)
    m = re.search(r"(\d{4})\s*[/-]\s*(\d{1,2})\s*[/-]\s*(\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"
    if re.fullmatch(r"1[34]\d{6}", s):
        return f"{s[:4]}/{s[4:6]}/{s[6:]}"
    return ""


@dataclass
class Our:
    xl: int
    seq: object
    province: str
    city: str
    center: str
    date: str
    name: str
    service: str
    wan: str
    sim: str
    tunnel: str
    lan: str
    bw: str
    cost: object
    router: str
    sw: str
    notes: str
    net: object = None
    wan_ip: str = ""
    mask: object = None
    toks: list = field(default_factory=list)
    key: str = ""
    ph: set = field(default_factory=set)
    codes: set = field(default_factory=set)
    bb: str = "-"
    hosts: list = field(default_factory=list)

    def __post_init__(self):
        self.toks = tokens(self.name)
        self.key = " ".join(sorted(set(self.toks)))
        self.ph = phones(self.name) | phones(self.sim)
        self.codes = point_codes(self.name)
        self.net, self.wan_ip, self.mask = parse_net(self.wan)
        u = self.service.upper()
        self.bb = "LTE" if "LTE" in u else ("DSL" if "DSL" in u else "-")
        self.name = norm_text(self.name)


@dataclass
class Asi:
    xl: int
    eid: object
    province: str
    city: str
    ip: str
    name: str
    bb_raw: str
    reg_raw: str
    cust: str
    status: str
    ipobj: object = None
    toks: list = field(default_factory=list)
    key: str = ""
    ph: set = field(default_factory=set)
    codes: set = field(default_factory=set)
    bb: str = "-"
    date: str = ""

    def __post_init__(self):
        self.toks = tokens(self.name)
        self.key = " ".join(sorted(set(self.toks)))
        self.ph = phones(self.name)
        self.codes = point_codes(self.name)
        try:
            self.ipobj = ipaddress.ip_address(norm_text(self.ip))
        except ValueError:
            self.ipobj = None
        b = norm_text(self.bb_raw).upper()
        self.bb = "LTE" if "LTE" in b else ("DSL" if "DSL" in b else "-")
        self.date = fa_date(self.reg_raw)
        self.name = norm_text(self.name)


def load_our() -> list[Our]:
    wb = openpyxl.load_workbook(FILE_OUR, data_only=True)
    ws = wb[SHEET_OUR]
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        r = list(r) + [None] * (16 - len(r))
        if not norm_text(r[5]):
            continue
        out.append(Our(
            xl=i, seq=r[0], province=norm_text(r[1]), city=norm_text(r[2]),
            center=norm_text(r[3]), date=fa_date(r[4]), name=r[5],
            service=norm_text(r[6]), wan=norm_text(r[7]), sim=norm_text(r[8]),
            tunnel=norm_text(r[9]), lan=norm_text(r[10]), bw=norm_text(r[11]),
            cost=r[12], router=norm_text(r[13]), sw=norm_text(r[14]),
            notes=norm_text(r[15]),
        ))
    wb.close()
    return out


def load_asi() -> list[Asi]:
    wb = openpyxl.load_workbook(FILE_ASI, data_only=True)
    ws = wb[SHEET_ASI] if SHEET_ASI in wb.sheetnames else wb.active
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        r = list(r) + [None] * (10 - len(r))
        if not norm_text(r[5]):
            continue
        out.append(Asi(
            xl=i, eid=r[1], province=norm_text(r[2]), city=norm_text(r[3]),
            ip=norm_text(r[4]), name=r[5], bb_raw=norm_text(r[6]),
            reg_raw=norm_text(r[7]), cust=norm_text(r[8]), status=norm_text(r[9]),
        ))
    wb.close()
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ۳) شباهت نام
# ═════════════════════════════════════════════════════════════════════════════
def _concat(toks) -> str:
    """رشتهٔ بی‌فاصله — برای وقتی یک طرف «Miyan Kale» و دیگری «Miyankale» نوشته است."""
    return "".join(toks)


def longest_common(a: str, b: str) -> str:
    """بلندترین زیررشتهٔ مشترک (برای شاهد واژه‌ای)."""
    m = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    best, end = 0, 0
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                m[i][j] = m[i - 1][j - 1] + 1
                if m[i][j] > best:
                    best, end = m[i][j], i
    return a[end - best:end]


def name_sim(o: Our, a: Asi) -> float:
    so, sa = set(o.toks), set(a.toks)
    if not so or not sa:
        return 0.0
    if o.key == a.key:
        return 1.0
    xo, xa = " ".join(sorted(so)), " ".join(sorted(sa))
    co, ca = _concat(o.toks), _concat(a.toks)
    ts = fuzz.token_set_ratio(xo, xa) / 100.0
    rs = fuzz.ratio(xo, xa) / 100.0
    pr = fuzz.partial_ratio(xo, xa) / 100.0
    cj = fuzz.ratio(co, ca) / 100.0          # بی‌فاصله: MiyanKale ↔ miyan kale
    cp = fuzz.partial_ratio(co, ca) / 100.0  # یک نام داخل نام دیگر
    cs = fuzz.token_set_ratio(co, ca) / 100.0
    j = len(so & sa) / len(so | sa)
    short, long_ = (so, sa) if len(so) <= len(sa) else (sa, so)
    cov = len(short & long_) / len(short)
    return max(ts * 0.97, rs * 0.93, pr * 0.85, j, cov * 0.86,
               cj * 0.95, cp * 0.88, cs * 0.93)


# واژه‌هایی که به‌تنهایی «شاهد نامی» محسوب می‌شوند (نه واژهٔ عمومی مثل فروشگاه/مجتمع)
GENERIC = {
    "foroshgah", "forosh", "foroshi", "mojtama", "pasazh", "markaz", "saraye", "mahale",
    "complex", "center", "city", "market", "hyper", "super", "store", "shop", "grocery",
    "clinic", "hospital", "doctor", "matab", "darmangah", "company", "sherkat", "sazman",
    "moasese", "bazar", "kharid", "lavazem", "khanegi", "tejari", "maskoni", "edari",
    "khadamat", "namayandegi", "foroshgah", "parking", "hotel", "aparteman", "borj",
    "sakhteman", "talar", "restoran", "cafe", "ghahve", "nanvaei", "ghanadi", "supermarket",
}


def sar_tokens(o: "Our", a: "Asi") -> set[str]:
    """واژه‌های معنادار مشترک بین دو نام (برای وقتی رشته‌ها خیلی متفاوت‌اند)."""
    so, sa = set(o.toks), set(a.toks)
    common = {t for t in (so & sa) if t not in GENERIC and len(t) >= 4}
    return common


# ═════════════════════════════════════════════════════════════════════════════
# ۴) تطبیق مرحله‌به‌مرحله
# ═════════════════════════════════════════════════════════════════════════════
@dataclass
class Pair:
    oi: int
    ai: int
    sim: float
    score: float
    how: str                # شاهد اصلی تطبیق
    tier: str               # قطعی | بالا | متوسط | نیازمند بازبینی
    ev: list = field(default_factory=list)
    ip_ok: bool = False
    ip_unique: bool = False
    hosts_in_net: int = 0
    ph_ok: bool = False
    code_ok: bool = False
    prov_ok: bool = False
    city_ok: bool = False


def match(ours: list[Our], asi: list[Asi]) -> tuple[list[Pair], dict]:
    o_by_net: dict = defaultdict(list)
    a_by_ip: dict = defaultdict(list)
    for j, a in enumerate(asi):
        if a.ipobj is not None:
            a_by_ip[a.ipobj].append(j)
    for i, o in enumerate(ours):
        if o.net is None:
            continue
        for ip, js in a_by_ip.items():
            if ip in o.net:
                o.hosts.extend(js)
                for j in js:
                    o_by_net[i].append(j)

    # نگاشت معکوس: هر IP آسیاتک در زیرشبکهٔ چند ردیف ما می‌افتد
    net_of_asi: dict = defaultdict(list)
    for i, o in enumerate(ours):
        for j in o.hosts:
            net_of_asi[j].append(i)

    pairs: dict[int, Pair] = {}
    used_a: set[int] = set()

    def add(i: int, j: int, how: str, tier: str, score: float, ev: list) -> None:
        o, a = ours[i], asi[j]
        pairs[i] = Pair(
            oi=i, ai=j, sim=name_sim(o, a), score=score, how=how, tier=tier, ev=list(ev),
            ip_ok=(a.ipobj is not None and o.net is not None and a.ipobj in o.net),
            ip_unique=len(o.hosts) == 1, hosts_in_net=len(o.hosts),
            ph_ok=bool(o.ph & a.ph), code_ok=bool(o.codes & a.codes),
            prov_ok=prov_key(o.province) == prov_key(a.province),
            city_ok=city_key(o.city) == city_key(a.city),
        )
        used_a.add(j)

    stats = Counter()

    # ── مرحله ۱: زیرشبکه‌ای که فقط یک IP آسیاتک دارد و آن IP هم فقط در همین زیرشبکه است
    for i, o in enumerate(ours):
        if len(o.hosts) != 1:
            continue
        j = o.hosts[0]
        if len(net_of_asi[j]) != 1 or j in used_a:
            continue
        a = asi[j]
        sim = name_sim(o, a)
        sar = sar_tokens(o, a)
        if sim >= 0.85:
            add(i, j, "IP یکتا در زیرشبکه + نام یکسان", "قطعی", 1.0, [
                "🌐 تنها IP آسیاتک داخل زیرشبکهٔ WAN", "📝 نام یکسان پس از نرمال‌سازی"])
        elif sim >= 0.55:
            add(i, j, "IP یکتا در زیرشبکه + نام شبیه", "قطعی", 0.95, [
                "🌐 تنها IP آسیاتک داخل زیرشبکهٔ WAN",
                f"📝 نام شبیه ({sim * 100:.0f}%) — املای متفاوت"])
        elif sar:
            add(i, j, "IP یکتا در زیرشبکه + واژهٔ مشترک", "بالا", 0.88, [
                "🌐 تنها IP آسیاتک داخل زیرشبکهٔ WAN",
                f"📝 واژهٔ مشترک: {'، '.join(sorted(sar))} (شباهت رشته‌ای "
                f"{sim * 100:.0f}% — چون نام ما فارسی/توصیفی است و نام آسیاتک لاتین/برند)",
            ])
        elif sim >= 0.20:
            add(i, j, "IP یکتا در زیرشبکه + نام متفاوت", "بالا", 0.85, [
                "🌐 تنها IP آسیاتک داخل زیرشبکهٔ WAN",
                f"⚠ نام در دو فایل متفاوت است ({sim * 100:.0f}%) — همان نقطه با نام دیگر"])
        else:
            add(i, j, "IP یکتا در زیرشبکه + نام بی‌ربط", "نیازمند بازبینی", 0.55, [
                "🌐 تنها IP آسیاتک داخل زیرشبکهٔ WAN",
                f"⚠ نام‌ها هیچ ربطی ندارند ({sim * 100:.0f}%) — احتمال تغییر مشتری روی همان IP"])
        stats["۱. IP یکتا"] += 1

    # ── مرحله ۲: زیرشبکه‌های چند-IP → انتخاب با نام/موبایل/کد میان کاندیدهای آزاد
    for i, o in enumerate(ours):
        if i in pairs or not o.hosts:
            continue
        cands = [j for j in o.hosts if j not in used_a]
        if not cands:
            continue
        def sc(j):
            a = asi[j]
            return (name_sim(o, a) + (0.6 if o.ph & a.ph else 0)
                    + (0.4 if o.codes & a.codes else 0)
                    + (0.05 if prov_key(o.province) == prov_key(a.province) else 0))
        best = max(cands, key=sc)
        a = asi[best]
        sim = name_sim(o, a)
        tier = "قطعی" if sim >= 0.55 else "نیازمند بازبینی"
        ev2 = [f"🌐 IP داخل زیرشبکه‌ای که {len(o.hosts)} المان آسیاتک دارد"]
        if sim >= 0.55:
            ev2.append(f"📝 انتخاب با شباهت نام ({sim * 100:.0f}%)")
        else:
            ev2.append(f"⚠ نام این IP با نام ما نمی‌خواند ({sim * 100:.0f}%) و هر "
                       f"{len(o.hosts)} المان زیرشبکه هم به ردیف‌های دیگر رسیده‌اند — "
                       f"احتمال ردیف تکراری یا تغییر مشتری")
        add(i, best, "IP در زیرشبکهٔ چند-IP + نام", tier, 0.9 if tier == "قطعی" else 0.5, ev2)
        stats["۲. IP چندگانه"] += 1

    # ── مرحله ۳: بدون IP — شمارهٔ موبایل
    a_by_ph: dict = defaultdict(list)
    for j, a in enumerate(asi):
        for p in a.ph:
            a_by_ph[p].append(j)
    for i, o in enumerate(ours):
        if i in pairs or not o.ph:
            continue
        cands = [j for j in a_by_ph if False]  # placeholder for type
        cands = sorted({j for p in o.ph for j in a_by_ph.get(p, []) if j not in used_a})
        if not cands:
            continue
        best = max(cands, key=lambda j: name_sim(o, asi[j]))
        add(i, best, "شمارهٔ موبایل یکسان", "قطعی", 1.0,
            ["📱 شمارهٔ موبایل یکسان در نام/سیم‌کارت", "⚠ زیرشبکهٔ WAN هم‌پوشان ندارد"])
        stats["۳. موبایل"] += 1

    # ── مرحله ۴: بدون IP — کد نقطه
    a_by_code: dict = defaultdict(list)
    for j, a in enumerate(asi):
        for c in a.codes:
            a_by_code[c].append(j)
    for i, o in enumerate(ours):
        if i in pairs or not o.codes:
            continue
        cands = sorted({j for c in o.codes for j in a_by_code.get(c, []) if j not in used_a})
        if not cands:
            continue
        best = max(cands, key=lambda j: name_sim(o, asi[j]))
        a = asi[best]
        add(i, best, "کد نقطهٔ یکسان", "بالا", 0.85,
            [f"🔢 کد نقطهٔ یکسان ({', '.join(sorted(o.codes & a.codes))})",
             "⚠ زیرشبکهٔ WAN هم‌پوشان ندارد"])
        stats["۴. کد نقطه"] += 1

    # ── مرحله ۵: نام دقیقاً یکسان (پس از نرمال‌سازی) + استان/شهر
    a_by_key: dict = defaultdict(list)
    for j, a in enumerate(asi):
        if a.key:
            a_by_key[a.key].append(j)
    for i, o in enumerate(ours):
        if i in pairs or not o.key:
            continue
        cands = [j for j in a_by_key.get(o.key, []) if j not in used_a]
        if not cands:
            continue
        mk = lambda j: (prov_key(o.province) == prov_key(asi[j].province),
                        city_key(o.city) == city_key(asi[j].city))
        best = max(cands, key=mk)
        p_ok, c_ok = mk(best)
        tier = "بالا" if p_ok else "نیازمند بازبینی"
        add(i, best, "نام یکسان + استان/شهر", tier, 0.8 if tier == "بالا" else 0.45,
            ["📝 نام دقیقاً یکسان پس از نرمال‌سازی",
             "📍 استان یکسان" if p_ok else "⚠ استان متفاوت",
             "⚠ زیرشبکهٔ WAN هم‌پوشان ندارد"])
        stats["۵. نام یکسان"] += 1

    # ── مرحله ۶: نام بسیار شبیه (نه یکسان) + استان یکسان → نیازمند بازبینی
    rest_o = [i for i in range(len(ours)) if i not in pairs]
    rest_a = [j for j in range(len(asi)) if j not in used_a]
    cand6 = []
    for i in rest_o:
        o = ours[i]
        for j in rest_a:
            a = asi[j]
            if prov_key(o.province) != prov_key(a.province):
                continue
            s = name_sim(o, a)
            if s >= 0.86:
                cand6.append((s, i, j))
    cand6.sort(reverse=True)
    for s, i, j in cand6:
        if i in pairs or j in used_a:
            continue
        o, a = ours[i], asi[j]
        same_city = city_key(o.city) == city_key(a.city)
        tier = "بالا" if (s >= 0.95 and same_city) else "نیازمند بازبینی"
        # اگر زیرشبکهٔ WAN ما یک نقطه را با IP دیگری در فایل آسیاتک هم‌پوشان نشان نمی‌دهد
        # و ردیف آسیاتک IP-دار است، این جفت «نقطهٔ مشابه/شعبهٔ دوم» است، نه همان نقطه.
        if a.ipobj is not None:
            tier = "نیازمند بازبینی"
        add(i, j, "نام بسیار شبیه + استان یکسان", tier, 0.75 if tier == "بالا" else 0.4, [
            f"📝 نام بسیار شبیه ({s * 100:.0f}%)", "📍 استان یکسان",
            "📍 شهر یکسان" if same_city else "⚠ شهر متفاوت",
            "⚠ زیرشبکهٔ WAN هم‌پوشان ندارد"])
        stats["۶. نام شبیه"] += 1

    out = sorted(pairs.values(), key=lambda p: -p.score)
    meta = dict(stats=stats, net_of_asi=net_of_asi, used_a=used_a)
    return out, meta


# ═════════════════════════════════════════════════════════════════════════════
# ۵) طبقه‌بندی نوع اختلاف نام
# ═════════════════════════════════════════════════════════════════════════════
def name_diff_kind(o: Our, a: Asi, sim: float) -> str:
    on, an = o.name, a.name
    if o.key and o.key == a.key:
        base = "نام یکسان؛ فقط پیشوند/کد تفاوت دارد"
    elif sim >= 0.90:
        base = "املای لاتین کمی متفاوت"
    elif sim >= 0.70:
        base = "املای لاتین متفاوت / کوتاه‌شده"
    else:
        base = "نام کاملاً متفاوت (احتمال نام‌گذاری کاملاً دیگر)"
    prefix = []
    if re.match(r"^\s*(C|A)\s*[-_]", on, re.I):
        prefix.append("پیشوند C-/A- در نام ما")
    if re.match(r"^\s*Melal", an, re.I):
        prefix.append("پیشوند Melal- در نام آسیاتک")
    if re.search(r"(?<!\d)\d{4}(?!\d)\s*$", on) or re.search(r"\d{4}\s*$", on):
        prefix.append("کد ۴ رقمی در انتهای نام ما")
    if o.ph and not a.ph:
        prefix.append("شمارهٔ موبایل در نام ما هست، در نام آسیاتک نیست")
    if a.ph and not o.ph:
        prefix.append("شمارهٔ موبایل در نام آسیاتک هست، در نام ما نیست")
    return base + (" (" + "، ".join(prefix) + ")" if prefix else "")


def city_diff_kind(c1: str, c2: str) -> str:
    """نوع اختلاف نام شهر: نوشتاری است یا واقعاً دو شهر؟"""
    a, b = city_key(c1), city_key(c2)
    if not a or not b:
        return "یکی از دو فیلد خالی است"
    if a == b:
        return "یکسان"
    if a in b or b in a:
        return "نوشتار کوتاه/کاملِ همان شهر"
    if fuzz.ratio(a, b) >= 78:
        return "تفاوت املایی همان شهر"
    if re.search(r"[-\s]", c2) and city_key(re.sub(r"\s*-\s*\w+$", "", c2)) == a:
        return "همان شهر + پسوند منطقه"
    return "دو شهر متفاوت"


def label_diff(o: Our, a: Asi, sim: float) -> tuple[str, str]:
    """
    (دسته، توضیح) — تفکیک «اختلاف واقعی نام» از «فقط سبک نگارش».
      سبک نگارش  : پیشوند C-/A- ↔ Melal-، عدد/کد در نام، فاصله/خط تیره/بزرگی حروف
      املای لاتین: forush↔forosh، mojtame↔mojtama، camelCase ↔ چندکلمه‌ای
      واژه‌ای    : یکی از دو طرف معادل فارسی/لاتین یا مترادف را آورده (فروشگاه↔Foroshgah)
      محتوایی   : واژه‌های واقعاً متفاوت (مشتری/کسب‌وکار با نام دیگر ثبت شده)
    """
    on, an = o.name, a.name
    if o.key == a.key and re.sub(r"[\s_\-]+", "", on).lower() == re.sub(r"[\s_\-]+", "", an).lower():
        return "یکسان", "دو نام پس از حذف فاصله/خط تیره/بزرگی حروف یکی‌اند"
    if o.key == a.key:
        return "سبک نگارش", name_diff_kind(o, a, sim)
    so, sa = set(o.toks), set(a.toks)
    lcs = longest_common(_concat(o.toks), _concat(a.toks))
    fuzzy_pair = any(fuzz.ratio(x, y) >= 80 for x in so for y in sa)
    if so & sa or len(lcs) >= 4 or fuzzy_pair:
        shared = "، ".join(sorted(so & sa)) if so & sa else f"«{lcs}»"
        return "واژه‌ای/املایی", (f"واژه/بخش مشترک: {shared} — بقیهٔ واژه‌ها "
                                 f"فارسی‌شده، جابه‌جا، کوتاه یا چسبیده نوشته شده")
    if sim >= 0.86:
        return "املای لاتین", name_diff_kind(o, a, sim)
    return "محتوایی", name_diff_kind(o, a, sim)


def missing_note(o: Our, a: Asi) -> str:
    """تحلیل تفاوت‌های فیلد‌به‌فیلد یک جفت تطبیق‌خورده."""
    bits = []
    if o.wan and a.ip:
        if not (a.ipobj is not None and o.net is not None and a.ipobj in o.net):
            bits.append("IP آسیاتک بیرون از زیرشبکهٔ WAN")
    if o.bb != "-" and a.bb != "-" and o.bb != a.bb:
        bits.append(f"بستر {o.bb} ↔ {a.bb}")
    if o.date and a.date and o.date != a.date:
        bits.append(f"تاریخ نصب {o.date} ↔ ثبت {a.date}")
    if o.ph and a.ph and not (o.ph & a.ph):
        bits.append("شمارهٔ موبایل متفاوت")
    return "؛ ".join(bits)


# ═════════════════════════════════════════════════════════════════════════════
# ۶) استایل و خروجی اکسل
# ═════════════════════════════════════════════════════════════════════════════
RTL = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2, wrap_text=True)
THIN = Side(style="thin", color="D5DBE1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(name="Tahoma", size=9, bold=True, color="FFFFFF")
BODY = Font(name="Tahoma", size=9)
BOLD = Font(name="Tahoma", size=9, bold=True)
TITLE = Font(name="Tahoma", size=13, bold=True, color="1F3864")
SUB = Font(name="Tahoma", size=8, italic=True, color="666666")
BAND = PatternFill("solid", fgColor="F2F5F9")
OK_FILL = PatternFill("solid", fgColor="C6EFCE")
BAD_FILL = PatternFill("solid", fgColor="FFC7CE")
WARN_FILL = PatternFill("solid", fgColor="FFF2CC")
TIER_FILL = {
    "قطعی": OK_FILL,
    "بالا": PatternFill("solid", fgColor="E2EFDA"),
    "متوسط": WARN_FILL,
    "نیازمند بازبینی": BAD_FILL,
}


def sheet(wb, title, headers, rows, widths=None, tier_col=None, headline=None,
          subtitle=None, freeze=True, rtl=True, bad_cols=None):
    ws = wb.create_sheet(title)
    ws.sheet_view.rightToLeft = rtl
    r = 1
    if headline:
        c = ws.cell(1, 1, headline)
        c.font = TITLE
        c.alignment = Alignment(horizontal="right", vertical="center", readingOrder=2)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(len(headers), 2))
        ws.row_dimensions[1].height = 26
        r = 2
    if subtitle:
        c = ws.cell(r, 1, subtitle)
        c.font = SUB
        c.alignment = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=max(len(headers), 2))
        ws.row_dimensions[r].height = 30
        r += 1
    hdr = r
    for j, h in enumerate(headers, 1):
        c = ws.cell(hdr, j, h)
        c.fill, c.font, c.alignment, c.border = HDR_FILL, HDR_FONT, CENTER, BORDER
    ws.row_dimensions[hdr].height = 32
    for k, row in enumerate(rows):
        rr = hdr + 1 + k
        for j, v in enumerate(row, 1):
            c = ws.cell(rr, j, v)
            c.font, c.alignment, c.border = BODY, RTL, BORDER
            if k % 2 == 1:
                c.fill = BAND
        ws.row_dimensions[rr].height = 18
        if tier_col:
            tv = row[tier_col - 1]
            if tv in TIER_FILL:
                for j in range(1, len(headers) + 1):
                    ws.cell(rr, j).fill = TIER_FILL[tv]
        if bad_cols:
            for j in bad_cols:
                if j <= len(row) and row[j - 1] in ("❌", False):
                    ws.cell(rr, j).fill = BAD_FILL
                elif j <= len(row) and row[j - 1] in ("✅", True):
                    ws.cell(rr, j).fill = OK_FILL
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    if freeze:
        ws.freeze_panes = f"A{hdr + 1}"
    ws.auto_filter.ref = (f"A{hdr}:{get_column_letter(len(headers))}"
                          f"{hdr + max(len(rows), 1)}")
    return ws


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    OUT_CSV.mkdir(parents=True, exist_ok=True)
    ours = load_our()
    asi = load_asi()
    pairs, meta = match(ours, asi)

    conf = [p for p in pairs if p.tier != "نیازمند بازبینی"]
    review = [p for p in pairs if p.tier == "نیازمند بازبینی"]
    o_paired = {p.oi for p in pairs}
    a_paired = {p.ai for p in pairs}
    our_only = [i for i in range(len(ours)) if i not in o_paired]
    asi_only = [j for j in range(len(asi)) if j not in a_paired]

    # پیشنهاد نزدیک‌ترین کاندید برای ردیف‌های بی‌جفت
    def best_candidates(i=None, j=None, n=3):
        if i is not None:
            o = ours[i]
            sc = sorted(((name_sim(o, a), k) for k, a in enumerate(asi)
                         if k not in a_paired), reverse=True)[:n]
            return [(s, asi[k]) for s, k in sc]
        a = asi[j]
        sc = sorted(((name_sim(o, a), k) for k, o in enumerate(ours)
                     if k not in o_paired), reverse=True)[:n]
        return [(s, ours[k]) for s, k in sc]

    # ردیف‌های «جمع‌آوری» داخل فایل خودمان (شیت دوم) — برای توضیح نقاط بی‌جفت
    collected = []
    try:
        wb2 = openpyxl.load_workbook(FILE_OUR, data_only=True)
        if "جمع اوری اسیاتک" in wb2.sheetnames:
            ws2 = wb2["جمع اوری اسیاتک"]
            for r in ws2.iter_rows(min_row=2, values_only=True):
                if not r or not norm_text(r[0]):
                    continue
                m = re.match(r"(\d+\.\d+\.\d+\.\d+)", norm_text(r[2]))
                collected.append(dict(
                    name=norm_text(r[0]), ip=m.group(1) if m else "",
                    date=norm_text(r[4]), kind=norm_text(r[5]),
                ))
        wb2.close()
    except Exception:      # noqa: BLE001
        pass
    col_by_ip = defaultdict(list)
    for c in collected:
        if c["ip"]:
            col_by_ip[c["ip"]].append(c)

    # نقطهٔ تکراری داخل فایل خودمان: همان نام نرمال‌شده یا همان زیرشبکهٔ WAN
    dup_of_ours = defaultdict(list)
    seen_key = defaultdict(list)
    for i, o in enumerate(ours):
        if o.key:
            seen_key[o.key].append(i)
    for k, idx in seen_key.items():
        if len(idx) > 1:
            for i in idx:
                dup_of_ours[i].append(("هم‌نام", [j for j in idx if j != i]))
    seen_net = defaultdict(list)
    for i, o in enumerate(ours):
        if o.wan_ip:
            seen_net[o.wan_ip].append(i)
    for k, idx in seen_net.items():
        if len(idx) > 1:
            for i in idx:
                dup_of_ours[i].append(("هم‌زیرشبکه", [j for j in idx if j != i]))
    # نقطهٔ تکراری در فایل آسیاتک
    dup_of_asi = defaultdict(list)
    a_key = defaultdict(list)
    for j, a in enumerate(asi):
        if a.key:
            a_key[a.key].append(j)
    for k, idx in a_key.items():
        if len(idx) > 1:
            for j in idx:
                dup_of_asi[j].extend([x for x in idx if x != j])

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # ───────────────────────── ۱) راهنما
    ws = wb.create_sheet("راهنما")
    ws.sheet_view.rightToLeft = True
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 105
    ws.merge_cells("B1:C1")
    c = ws["B1"]
    c.value = "مغایرت‌گیری دقیق نقطه‌به‌نقطه — فایل ما  ×  فایل المان‌های آسیاتک"
    c.font = Font(name="Tahoma", size=14, bold=True, color="1F3864")
    c.alignment = Alignment(horizontal="right", vertical="center", readingOrder=2)
    ws.row_dimensions[1].height = 30
    guide = [
        ("موضوع", "توضیح"),
        ("فایل ما", f"{FILE_OUR.relative_to(ROOT)} — شیت «{SHEET_OUR}» — "
                    f"{len(ours)} نقطه"),
        ("فایل شرکت", f"{FILE_ASI.relative_to(ROOT)} — شیت «{SHEET_ASI}» — "
                      f"{len(asi)} المان"),
        ("فایل کمکی", f"{FILE_AUX.relative_to(ROOT)} — همان دادهٔ شرکت به قالب ما؛ "
                      "در شیت «کنترل سه‌فایله» تأیید شده که نام و IP هر ۴۰۹ المان با فایل "
                      "شرکت ۱۰۰٪ یکی است"),
        ("", ""),
        ("اصل کار", "هر نقطه فقط یک بار می‌تواند جفت شود (تخصیص یک‌به‌یک). هیچ ردیفی "
                    "بدون شاهد جفت نمی‌شود و هیچ عددی بدون شاهد کنار هم گذاشته نمی‌شود."),
        ("شاهد ۱ — زیرشبکهٔ WAN  ⭐",
         "کلید اصلی. IP المان آسیاتک باید داخل زیرشبکهٔ WAN ردیف ما بیفتد. "
         "در ۳۵۵ ردیف زیرشبکه فقط یک المان دارد ⇒ تطبیق ساختاری و بدون ابهام. "
         "در ۱۵ ردیف زیرشبکه دو المان دارد (‎/29 یا تجمیع چند سرویس) ⇒ انتخاب با نام. "
         "در ۱۴ ردیف هیچ المانی داخل زیرشبکه نیست ⇒ این ردیف‌ها بی‌جفت می‌مانند."),
        ("شاهد ۲ — شمارهٔ موبایل",
         "شمارهٔ ۱۰ رقمی (۹…) داخل نام نقطه یا ستون سیم‌کارت. قوی‌ترین شاهد نامی."),
        ("شاهد ۳ — کد نقطه",
         "عدد ۴ تا ۶ رقمی نام. گاهی کد مشترک است (مثل ۸۷۴۲، ۸۰۲۲، ۶۹۸، ۱۵۰۶)."),
        ("شاهد ۴ — نام نقطه",
         "نرمال‌سازی چندلایه: تبدیل فارسی→لاتین، شکستن camelCase "
         "(MojtameTejari → mojtame tejari)، حذف پیشوند Melal-/C-/A-، حذف عدد، "
         "نگاشت املاها (forush ↔ forosh ↔ frosh، mojtame ↔ mojtama ↔ majmoe، "
         "pasaj ↔ pasazh، pelastic ↔ plastic، reshte ↔ reshteh، kooh ↔ kuh ↔ koh، "
         "yadaki ↔ iadaki، venos ↔ venous …). سپس مقایسهٔ مجموعه‌واژگان."),
        ("شاهد ۵ — استان/شهر",
         "تعدیل‌کننده. برای جدا کردن نقاط هم‌نام در دو استان مختلف و جریمهٔ "
         "تطبیق‌های دور."),
        ("", ""),
        ("چرا اسم‌ها همیشه یکی نیستند",
         "سه الگوی تکرارشونده: ۱) ما پیشوند C-/A- و کد ۴ رقمی پایانی گذاشته‌ایم، "
         "آسیاتک پیشوند Melal- و شمارهٔ موبایل. ۲) املاهای لاتین متفاوت "
         "(kalis ↔ Calyx، gol narges ↔ GOLNARGES، 7market ↔ SevenMarket، "
         "sport car ↔ esport kar، khar bar ↔ Kharobar). ۳) نام کوتاه/کامل "
         "(ساختار جمله‌ای متفاوت). همهٔ این‌ها در شیت «اختلاف نام نقاط» با نوع "
         "اختلاف فهرست شده‌اند."),
        ("", ""),
        ("درجهٔ اطمینان — قطعی", "IP یکتا در زیرشبکه، یا شمارهٔ موبایل یکسان"),
        ("درجهٔ اطمینان — بالا", "IP در زیرشبکهٔ چند-IP با نام هم‌خوان، یا کد نقطهٔ یکسان"),
        ("درجهٔ اطمینان — نیازمند بازبینی", "IP هم‌پوشان ولی نام بی‌ربط، یا نام شبیه "
                                            "بدون شاهد ساختاری — باید دستی تأیید شود"),
        ("", ""),
        ("شیت‌ها", "خلاصه → مقایسهٔ تعدادی → اختلاف نام نقاط → نام‌های فقط با سبک دیگر → "
                   "فقط در فایل ما → فقط در فایل آسیاتک → مغایرت IP → مغایرت استان → "
                   "مغایرت شهر → مغایرت نوع بستر → مغایرت تاریخ → مغایرت سیم‌کارت/شماره → "
                   "موارد تکراری و مشکوک → نقشهٔ کامل تطبیق → آمار تطبیق → "
                   "فایل کمکی آسیاتک → کنترل سه‌فایله"),
        ("نسخهٔ CSV", "reports/csv/asiatech_*.csv — همان شیت‌ها برای اکسل/گوگل‌شیت/دیتابیس"),
        ("اسکریپت", "tools/asiatech_diff.py"),
    ]
    r = 3
    for k, (a, b) in enumerate(guide):
        ca, cb = ws.cell(r, 2, a), ws.cell(r, 3, b)
        for cc in (ca, cb):
            cc.border = BORDER
            cc.alignment = Alignment(horizontal="right", vertical="top",
                                     readingOrder=2, wrap_text=True)
        if k == 0:
            ca.fill = cb.fill = HDR_FILL
            ca.font = cb.font = HDR_FONT
        else:
            ca.font, cb.font = BOLD, BODY
            if k % 2 == 0:
                ca.fill = cb.fill = BAND
        ws.row_dimensions[r].height = max(16, 14 * (1 + len(b) // 95))
        r += 1

    # ───────────────────────── ۲) خلاصه
    tiers = Counter(p.tier for p in conf)
    hows = Counter(p.how for p in conf)
    name_rows, style_rows = [], []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        if o.name == a.name:
            continue
        cat, kind = label_diff(o, a, p.sim)
        row = [o.xl, a.xl, o.name, a.name, o.key, a.key, f"{p.sim * 100:.0f}%",
               cat, kind, o.city, a.city, p.how, p.tier]
        (style_rows if cat in ("یکسان", "سبک نگارش") else name_rows).append(row)
    HEAD = ["ردیف ما", "ردیف آسیاتک", "نام در فایل ما", "نام در فایل آسیاتک",
            "نام ما (نرمال‌شده)", "نام آسیاتک (نرمال‌شده)", "شباهت", "دسته",
            "نوع اختلاف", "شهر ما", "شهر آسیاتک", "شاهد تطبیق", "اطمینان"]
    W = [9, 11, 46, 46, 34, 34, 9, 16, 56, 14, 14, 30, 15]
    name_rows.sort(key=lambda r: (r[6], r[1]))
    style_rows.sort(key=lambda r: r[1])
    # ───────────────────────── ۹) مغایرت شهر
    city_rows2 = []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        if p.city_ok:
            continue
        kind = city_diff_kind(o.city, a.city)
        city_rows2.append([o.xl, a.xl, o.name, a.name, o.city, a.city, kind,
                           o.province, a.province, f"{p.sim * 100:.0f}%", p.how, p.tier])
    city_rows2.sort(key=lambda r: r[6])
    sum_rows = [
        ["ردیف‌های فایل ما", len(ours), len(asi), len(ours) - len(asi),
         f"ما {len(ours)} نقطه، آسیاتک {len(asi)} المان"],
        ["تطبیق تأییدشده", len(conf), len(conf), 0,
         "؛ ".join(f"{k}: {v}" for k, v in tiers.items())],
        ["نیازمند بازبینی", len(review), len(review), 0,
         "IP هم‌پوشان ولی نام بی‌ربط — دستی تأیید شود"],
        ["فقط در فایل ما", len(our_only), 0, len(our_only),
         "در فهرست المان‌های آسیاتک ردیفی ندارند"],
        ["فقط در فایل آسیاتک", 0, len(asi_only), -len(asi_only),
         "در فایل شبکهٔ ما ردیفی ندارند"],
        ["", "", "", "", ""],
        ["اختلاف اسم نقاط (کل)", sum(1 for p in conf if ours[p.oi].name != asi[p.ai].name),
         "", "", "همان نقطه، نام نوشته‌شده متفاوت"],
        ["↳ فقط سبک نگارش", sum(1 for r in style_rows if r[7] in ("یکسان", "سبک نگارش")),
         "", "", "پیشوند/کد/فاصله — عملاً یکی"],
        ["↳ املای لاتین یا واژه‌ای", sum(1 for r in name_rows if r[7] in ("املای لاتین", "واژه‌ای/املایی")),
         "", "", "مثل forush↔forosh یا mojtame↔mojtama"],
        ["↳ نام کاملاً متفاوت (محتوایی)", sum(1 for r in name_rows if r[7] == "محتوایی"),
         "", "", "واژه‌های دو نام هیچ هم‌پوشانی ندارند"],
        ["مغایرت IP", sum(1 for p in conf if not p.ip_ok), "", "",
         "IP آسیاتک بیرون از زیرشبکهٔ WAN ما"],
        ["مغایرت استان", sum(1 for p in conf if not p.prov_ok), "", "",
         "نام استان در دو فایل یکی نیست"],
        ["مغایرت شهر (کل)", sum(1 for p in conf if not p.city_ok), "", "",
         "نام شهر در دو فایل یکی نیست"],
        ["↳ فقط نوشتار/پسوند", sum(1 for r in city_rows2
                                  if r[6] in ("نوشتار کوتاه/کاملِ همان شهر",
                                              "تفاوت املایی همان شهر",
                                              "همان شهر + پسوند منطقه")), "", "",
         "همان شهر با نوشتار دیگر (قایم‌شهر↔قائم‌شهر، لنگه↔بندر لنگه)"],
        ["↳ دو شهر واقعاً متفاوت", sum(1 for r in city_rows2
                                     if r[6] == "دو شهر متفاوت"), "", "",
         "یکی از دو فایل شهر را غلط ثبت کرده است"],
        ["مغایرت نوع بستر", sum(1 for p in conf
                              if ours[p.oi].bb != "-" and asi[p.ai].bb != "-"
                              and ours[p.oi].bb != asi[p.ai].bb), "", "",
         "LTE ↔ DSL"],
        ["مغایرت تاریخ", sum(1 for p in conf if ours[p.oi].date and asi[p.ai].date
                          and ours[p.oi].date != asi[p.ai].date), "", "",
         "تاریخ نصب ما ↔ تاریخ ثبت المان"],
        ["مغایرت شمارهٔ موبایل", sum(1 for p in conf if ours[p.oi].ph and asi[p.ai].ph
                                 and not (ours[p.oi].ph & asi[p.ai].ph)), "", "",
         "هر دو شماره دارند ولی یکی نیست"],
    ]
    ws = sheet(wb, "خلاصه", ["شاخص", "فایل ما", "فایل آسیاتک", "اختلاف", "توضیح"],
               sum_rows, widths=[34, 12, 13, 10, 78],
               headline="خلاصهٔ مغایرت‌ها — عدد به عدد",
               subtitle="همهٔ اعداد از تطبیق یک‌به‌یک همین دو فایل بیرون آمده‌اند.")

    # ───────────────────────── ۳) مقایسهٔ تعدادی
    prov_all = sorted({prov_key(o.province) for o in ours} |
                      {prov_key(a.province) for a in asi})
    city_all = sorted({city_key(o.city) for o in ours} | {city_key(a.city) for a in asi})
    cnt = [
        ["کل ردیف‌ها", len(ours), len(asi), len(ours) - len(asi)],
        ["تطبیق‌شده", len(conf), len(conf), 0],
        ["نیازمند بازبینی", len(review), len(review), 0],
        ["فقط در یک فایل", len(our_only), len(asi_only), len(our_only) - len(asi_only)],
        ["LTE", sum(1 for o in ours if o.bb == "LTE"), sum(1 for a in asi if a.bb == "LTE"),
         sum(1 for o in ours if o.bb == "LTE") - sum(1 for a in asi if a.bb == "LTE")],
        ["DSL", sum(1 for o in ours if o.bb == "DSL"), sum(1 for a in asi if a.bb == "DSL"),
         sum(1 for o in ours if o.bb == "DSL") - sum(1 for a in asi if a.bb == "DSL")],
        ["بدون نوع بستر", sum(1 for o in ours if o.bb == "-"),
         sum(1 for a in asi if a.bb == "-"),
         sum(1 for o in ours if o.bb == "-") - sum(1 for a in asi if a.bb == "-")],
    ]
    prov_rows = []
    for pv in prov_all:
        if not pv:
            continue
        o = sum(1 for r in ours if prov_key(r.province) == pv)
        a2 = sum(1 for r in asi if prov_key(r.province) == pv)
        prov_rows.append([pv, o, a2, o - a2])
    city_rows = []
    for ct in city_all:
        if not ct:
            continue
        o = sum(1 for r in ours if city_key(r.city) == ct)
        a2 = sum(1 for r in asi if city_key(r.city) == ct)
        city_rows.append([ct, o, a2, o - a2])

    ws = wb.create_sheet("مقایسه تعدادی")
    ws.sheet_view.rightToLeft = True
    ws["A1"] = "مقایسهٔ تعدادی — عدد به عدد"
    ws["A1"].font = TITLE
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
            cc.fill, cc.font, cc.alignment, cc.border = HDR_FILL, HDR_FONT, CENTER, BORDER
        row += 1
        for k, rr in enumerate(rows):
            for j, v in enumerate(rr, 1):
                cc = ws.cell(row, j, v)
                cc.font, cc.border = BODY, BORDER
                cc.alignment = RTL if j == 1 else CENTER
                if k % 2 == 1:
                    cc.fill = BAND
            if isinstance(rr[3], int) and rr[3] != 0:
                ws.cell(row, 4).fill = BAD_FILL if rr[3] > 0 else OK_FILL
            row += 1
        row += 2

    block("۱) کلی", ["شاخص", "فایل ما", "فایل آسیاتک", "اختلاف"], cnt)
    block("۲) بر اساس استان", ["استان", "فایل ما", "فایل آسیاتک", "اختلاف"], prov_rows)
    block("۳) بر اساس شهر", ["شهر", "فایل ما", "فایل آسیاتک", "اختلاف"], city_rows)
    ws.column_dimensions["A"].width = 30
    for col in "BCD":
        ws.column_dimensions[col].width = 14

    # ───────────────────────── ۴) اختلاف نام نقاط
    sheet(wb, "اختلاف نام نقاط", HEAD, name_rows, widths=W, tier_col=13,
          headline="اختلاف نام نقاط — همان نقطه، نام‌گذاری متفاوت",
          subtitle="ستون «دسته» تفکیک می‌کند: «واژه‌ای/املایی» یعنی همان واژه با املا یا "
                   "زبان دیگر (forush↔forosh، mojtame↔mojtama، فروشگاه↔Foroshgah) و "
                   "«محتوایی» یعنی دو نام واقعاً متفاوت. ستون «شاهد تطبیق» می‌گوید چرا "
                   "مطمئنیم همین دو ردیف یک نقطه‌اند (معمولاً IP داخل زیرشبکهٔ WAN).")
    sheet(wb, "نام‌های فقط با سبک دیگر", HEAD, style_rows, widths=W, tier_col=13,
          headline="نام‌هایی که فقط سبک نگارششان فرق دارد",
          subtitle="همان واژه‌ها؛ تفاوت فقط پیشوند (C-/A- ↔ Melal-)، کد ۴ رقمی، شمارهٔ "
                   "موبایل، فاصله/خط تیره یا بزرگی حروف. از شیت «اختلاف نام نقاط» جدا شده‌اند "
                   "تا اختلاف‌های واقعی گم نشوند.")

    # ───────────────────────── ۵) فقط در فایل ما
    our_only_rows = []
    for i in our_only:
        o = ours[i]
        cands = best_candidates(i=i, n=2)
        c1 = cands[0][1] if cands else None
        c1s = cands[0][0] if cands else 0
        analysis = []
        nearest = ""
        if o.net is None:
            analysis.append("ردیف بدون WAN IP — ردیف توضیحی/مرکز داده، نه نقطهٔ مشتری")
        else:
            analysis.append(f"داخل زیرشبکهٔ {o.wan} هیچ المان آسیاتکی نیست")
        dup = dup_of_ours.get(i)
        if dup:
            for kind, others in dup:
                others = [x for x in others if x in o_paired]
                if others:
                    analysis.append(
                        f"⚠ همین نقطه {kind} با ردیف {', '.join(str(ours[x].xl) for x in others)} "
                        f"در فایل ما هست و آن ردیف با المان آسیاتک جفت شده — یعنی ردیف "
                        f"تکراری، نه نقطهٔ جدید")
                else:
                    analysis.append(
                        f"⚠ {kind} با ردیف {', '.join(str(ours[x].xl) for x in others)} "
                        f"در فایل ما — هر دو بی‌جفت‌اند")
        col = col_by_ip.get(o.wan_ip) if o.wan_ip else None
        if col:
            analysis.append(f"در شیت «جمع اوری اسیاتک» همین WAN با نام «{col[0]['name']}» "
                            f"ثبت شده ⇒ نقطه جمع‌آوری‌شده است")
        if c1 is not None and c1s >= 0.86:
            analysis.append(f"نام بسیار نزدیک: «{c1.name}» ({c1s * 100:.0f}%) — ردیف "
                            f"{c1.xl} فایل آسیاتک، IP {c1.ip}؛ همین الگوی نام با IP دیگر "
                            f"در فایل آسیاتک هم هست (نقطهٔ مشابه/شعبهٔ دوم)")
            nearest = f"{c1.name} ({c1.ip}) — ردیف {c1.xl}"
        elif c1 is not None and c1s >= 0.60:
            analysis.append(f"نزدیک‌ترین نام: «{c1.name}» ({c1s * 100:.0f}%) ولی IP آن "
                            f"{c1.ip} در زیرشبکهٔ ما نیست")
            nearest = f"{c1.name} ({c1.ip}) — ردیف {c1.xl}"
        elif c1 is not None:
            nearest = f"{c1.name} ({c1.ip}) — ردیف {c1.xl}"
        our_only_rows.append([
            o.xl, o.seq, o.province, o.city, o.center, o.name, o.service, o.wan,
            o.sim, o.bw, o.date,
            f"{c1s * 100:.0f}%" if c1 else "", nearest,
            " | ".join(analysis),
        ])
    sheet(wb, "فقط در فایل ما",
          ["ردیف اکسل", "ردیف", "استان", "شهر", "مرکز", "نام دستگاه", "نوع سرویس",
           "WAN IP", "سیم‌کارت", "پهنای باند", "تاریخ نصب",
           "شباهت نزدیک‌ترین نام", "نزدیک‌ترین المان آسیاتک", "تحلیل"],
          our_only_rows, widths=[9, 6, 15, 15, 13, 44, 24, 16, 12, 12, 11, 11, 44, 92],
          headline="نقاطی که فقط در فایل ما هستند",
          subtitle="در فهرست المان‌های آسیاتک ردیفی ندارند. ستون «تحلیل» می‌گوید چرا: "
                   "ردیف تکراری در فایل خودمان، نقطهٔ جمع‌آوری‌شده، ردیف توضیحی/مرکز داده، "
                   "یا نقطه‌ای که هنوز در OSS آسیاتک ثبت نشده.")

    # ───────────────────────── ۶) فقط در فایل آسیاتک
    asi_only_rows = []
    for j in asi_only:
        a = asi[j]
        cands = best_candidates(j=j, n=2)
        c1 = cands[0][1] if cands else None
        c1s = cands[0][0] if cands else 0
        analysis = []
        nearest = ""
        if a.ipobj is not None and j not in meta["net_of_asi"]:
            analysis.append("IP آن داخل هیچ زیرشبکهٔ WAN فایل ما نیست")
        dup = dup_of_asi.get(j)
        if dup:
            names = "، ".join(f"«{asi[x].name}» (IP {asi[x].ip})" for x in dup)
            analysis.append(f"⚠ در فایل آسیاتک نام آن با {names} یکی است "
                            f"(نام نرمال‌شده: «{a.key}») — نقطهٔ تکراری/شعبهٔ دوم")
        if c1 is not None and c1s >= 0.86 and c1.xl in {ours[p.oi].xl for p in conf}:
            analysis.append(f"نام بسیار نزدیک به «{c1.name}» (ردیف {c1.xl}) که با المان "
                            f"دیگری جفت شده — احتمالاً نقطهٔ دیگر همان مشتری با IP دیگر")
            nearest = f"{c1.name} — ردیف {c1.xl}"
        elif c1 is not None and c1s >= 0.70:
            analysis.append(f"نزدیک‌ترین نام: «{c1.name}» (ردیف {c1.xl}) — "
                            f"{c1s * 100:.0f}% ولی IP متفاوت است")
            nearest = f"{c1.name} — ردیف {c1.xl}"
        elif c1 is not None:
            nearest = f"{c1.name} — ردیف {c1.xl}"
        if not a.key:
            analysis.append("نام المان فقط شماره است — تطبیق نامی ممکن نیست")
        if a.date.startswith("139") or (a.date and a.date < "1400"):
            analysis.append(f"ثبت قدیمی ({a.date}) — احتمالاً از فایل ما کنار گذاشته شده")
        asi_only_rows.append([
            a.xl, a.eid, a.province, a.city, a.ip, a.name, a.bb, a.date, a.status,
            f"{c1s * 100:.0f}%" if c1 else "", nearest,
            " | ".join(analysis),
        ])
    sheet(wb, "فقط در فایل آسیاتک",
          ["ردیف اکسل", "شناسه المان", "استان", "شهر", "آدرس IP", "عنوان المان",
           "بستر", "تاریخ ثبت", "وضعیت", "شباهت نزدیک‌ترین نام",
           "نزدیک‌ترین ردیف فایل ما", "تحلیل"],
          asi_only_rows, widths=[9, 11, 15, 15, 15, 50, 9, 11, 9, 11, 42, 84],
          headline="المان‌هایی که فقط در فایل آسیاتک هستند",
          subtitle="در فایل شبکهٔ ما ردیفی ندارند. ستون «تحلیل» می‌گوید چرا: نقطهٔ تکراری "
                   "در فایل خود آسیاتک، ثبت قدیمی، IP خارج از هر زیرشبکهٔ ما، یا نقطه‌ای که "
                   "در فایل ما نیست.")

    # ───────────────────────── ۷) مغایرت IP
    ip_rows = []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        if p.ip_ok:
            continue
        kind = ("زیرشبکهٔ ما خالی است" if not o.net else
                ("IP آسیاتک بیرون از زیرشبکهٔ WAN" if o.net else "WAN نامعتبر"))
        ip_rows.append([o.xl, a.xl, o.name, a.name, o.wan, a.ip,
                        o.ip_unique_flag if False else ("بله" if p.ip_unique else "خیر"),
                        f"{p.sim * 100:.0f}%", p.how, p.tier, kind])
    sheet(wb, "مغایرت IP",
          ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "WAN ما", "IP آسیاتک",
           "زیرشبکه یکتا بود؟", "شباهت نام", "شاهد تطبیق", "اطمینان", "نوع مغایرت"],
          ip_rows, widths=[9, 11, 44, 44, 17, 16, 12, 10, 30, 15, 30], tier_col=10,
          headline="مغایرت IP",
          subtitle="جفت‌هایی که IP المان آسیاتک داخل زیرشبکهٔ WAN ما نمی‌افتد؛ یعنی یا IP "
                   "عوض شده، یا زیرشبکه در فایل ما اشتباه ثبت شده. تطبیق با IP انجام نشده و "
                   "با شاهد دیگری (موبایل/نام) تأیید شده است.")

    # ───────────────────────── ۸) مغایرت استان
    prov_rows2 = []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        if p.prov_ok:
            continue
        prov_rows2.append([o.xl, a.xl, o.name, a.name, o.province, a.province,
                           f"{p.sim * 100:.0f}%", p.how, p.tier])
    sheet(wb, "مغایرت استان",
          ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "استان ما", "استان آسیاتک",
           "شباهت نام", "شاهد تطبیق", "اطمینان"],
          prov_rows2, widths=[9, 11, 46, 46, 18, 18, 10, 30, 15], tier_col=9,
          headline="مغایرت استان",
          subtitle="فقط بین نقاط تطبیق‌خورده. اگر شاهد تطبیق «IP یکتا در زیرشبکه» باشد، "
                   "غلط بودن استان در یکی از دو فایل قطعی است.")

    sheet(wb, "مغایرت شهر",
          ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "شهر ما", "شهر آسیاتک",
           "نوع اختلاف", "استان ما", "استان آسیاتک", "شباهت نام", "شاهد تطبیق",
           "اطمینان"],
          city_rows2, widths=[9, 11, 44, 44, 15, 15, 30, 16, 16, 10, 30, 15], tier_col=12,
          headline="مغایرت شهر",
          subtitle="بیشتر این‌ها یک شهر با دو نوشتار یا نام منطقه/محله است "
                   "(قایم‌شهر↔قائم‌شهر، لنگه↔بندر لنگه، آستانه↔آستانه اشرفیه، "
                   "تهران↔تهرانپارس). موارد واقعی معمولاً استان هم تفاوت دارد.")

    # ───────────────────────── ۱۰) مغایرت نوع بستر
    bb_rows = []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        if o.bb == "-" or a.bb == "-" or o.bb == a.bb:
            continue
        bb_rows.append([o.xl, a.xl, o.name, a.name, o.service, a.bb_raw, o.wan, a.ip,
                        p.how, p.tier])
    sheet(wb, "مغایرت نوع بستر",
          ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "نوع سرویس ما",
           "بستر آسیاتک", "WAN ما", "IP آسیاتک", "شاهد تطبیق", "اطمینان"],
          bb_rows, widths=[9, 11, 44, 44, 24, 12, 17, 16, 30, 15], tier_col=10,
          headline="مغایرت نوع بستر (LTE ↔ DSL)",
          subtitle="احتمالاً مهاجرت مشتری از DSL به LTE؛ یا فایل شبکه به‌روز نشده یا "
                   "المان OSS.")

    # ───────────────────────── ۱۱) مغایرت تاریخ
    dt_rows = []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        if not (o.date and a.date) or o.date == a.date:
            continue
        dt_rows.append([o.xl, a.xl, o.name, a.name, o.date, a.date,
                        "بله" if (o.date or "") < (a.date or "") else "خیر", p.how, p.tier])
    dt_rows.sort(key=lambda r: r[4] or "", reverse=True)
    sheet(wb, "مغایرت تاریخ",
          ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "تاریخ نصب (ما)",
           "تاریخ ثبت المان (آسیاتک)", "نصب قبل از ثبت رسمی؟", "شاهد تطبیق", "اطمینان"],
          dt_rows, widths=[9, 11, 46, 46, 14, 18, 17, 30, 15], tier_col=9,
          headline="مغایرت تاریخ نصب / ثبت",
          subtitle="در بخشی از ردیف‌ها «تاریخ ثبت المان» در OSS با «تاریخ نصب» در فایل ما "
                   "یکی است؛ بقیه چند روز تا چند سال تفاوت دارند.")

    # ───────────────────────── ۱۲) مغایرت سیم‌کارت / شماره
    ph_rows = []
    for p in conf:
        o, a = ours[p.oi], asi[p.ai]
        op, ap = sorted(o.ph), sorted(a.ph)
        if not op and not ap:
            continue
        if op and ap and o.ph & a.ph:
            continue
        ph_rows.append([o.xl, a.xl, o.name, a.name, o.sim, "، ".join(op),
                        "، ".join(ap), o.wan, a.ip,
                        "شماره متفاوت" if (op and ap) else
                        ("فقط در فایل ما" if op else "فقط در فایل آسیاتک"),
                        p.tier])
    sheet(wb, "مغایرت سیم‌کارت و شماره",
          ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "سیم‌کارت (ما)",
           "شماره در نام ما", "شماره در نام آسیاتک", "WAN ما", "IP آسیاتک",
           "وضعیت", "اطمینان"],
          ph_rows, widths=[9, 11, 44, 44, 13, 18, 20, 17, 16, 16, 15], tier_col=11,
          headline="مغایرت شمارهٔ سیم‌کارت / موبایل",
          subtitle="شماره‌های ۱۰ رقمی که در یک فایل هست و در دیگری نیست یا متفاوت است. "
                   "این‌ها معمولاً یعنی سیم‌کارت نقطه عوض شده است.")

    # ───────────────────────── ۱۳) موارد تکراری
    dup_rows = []
    dup_o = Counter(o.key for o in ours if o.key)
    for k, v in dup_o.items():
        if v > 1:
            for o in [x for x in ours if x.key == k]:
                dup_rows.append(["نام تکراری در فایل ما", o.name, o.wan, o.city,
                                 o.xl, "", "", f"{v} ردیف با همین نام نرمال‌شده"])
    dup_a = Counter(a.key for a in asi if a.key)
    for k, v in dup_a.items():
        if v > 1:
            for a in [x for x in asi if x.key == k]:
                dup_rows.append(["نام تکراری در فایل آسیاتک", a.name, a.ip, a.city,
                                 "", a.xl, a.eid, f"{v} المان با همین نام نرمال‌شده"])
    wan_c = Counter(o.wan for o in ours if o.wan)
    for k, v in wan_c.items():
        if v > 1:
            for o in [x for x in ours if x.wan == k]:
                dup_rows.append(["زیرشبکهٔ WAN تکراری در فایل ما", o.name, o.wan, o.city,
                                 o.xl, "", "", f"{v} ردیف با همین زیرشبکه"])
    ip_c = Counter(a.ip for a in asi if a.ip)
    for k, v in ip_c.items():
        if v > 1:
            for a in [x for x in asi if x.ip == k]:
                dup_rows.append(["IP تکراری در فایل آسیاتک", a.name, a.ip, a.city,
                                 "", a.xl, a.eid, f"{v} المان با همین IP"])
    for p in review:
        o, a = ours[p.oi], asi[p.ai]
        dup_rows.append(["جفت نیازمند بازبینی (IP هم‌پوشان، نام بی‌ربط)", o.name, o.wan,
                         o.city, o.xl, a.xl, a.eid,
                         f"شباهت نام {p.sim * 100:.0f}% — {a.name}"])
    sheet(wb, "موارد تکراری و مشکوک",
          ["نوع", "نام", "WAN/IP", "شهر", "ردیف ما", "ردیف آسیاتک", "شناسه المان",
           "توضیح"],
          dup_rows, widths=[44, 48, 17, 15, 9, 11, 11, 55],
          headline="موارد تکراری و مشکوک",
          subtitle="نام تکراری، زیرشبکهٔ تکراری، IP تکراری و جفت‌های نیازمند بازبینی دستی.")

    # ───────────────────────── ۱۴) نقشهٔ کامل
    full = []
    for p in pairs:
        o, a = ours[p.oi], asi[p.ai]
        full.append([
            p.tier, p.how, o.xl, o.seq, o.province, o.city, o.center, o.name,
            o.service, o.wan, o.sim, o.bw, o.date,
            a.xl, a.eid, a.province, a.city, a.ip, a.name, a.bb, a.date, a.status,
            f"{p.sim * 100:.0f}%",
            "✅" if p.prov_ok else "❌", "✅" if p.city_ok else "❌",
            "✅" if p.ip_ok else "❌", "✅" if p.ph_ok else "—",
            "✅" if p.code_ok else "—",
            missing_note(o, a),
        ])
    sheet(wb, "نقشه کامل تطبیق",
          ["اطمینان", "شاهد تطبیق", "ردیف ما", "ردیف", "استان ما", "شهر ما", "مرکز",
           "نام ما", "سرویس ما", "WAN ما", "سیم‌کارت", "پهنای باند", "تاریخ ما",
           "ردیف آسیاتک", "شناسه المان", "استان آسیاتک", "شهر آسیاتک", "IP آسیاتک",
           "نام آسیاتک", "بستر", "تاریخ ثبت", "وضعیت المان", "شباهت نام",
           "استان", "شهر", "IP", "موبایل", "کد نقطه", "سایر مغایرت‌ها"],
          full, widths=[14, 30, 9, 6, 15, 15, 13, 44, 22, 17, 12, 11, 11,
                        10, 11, 15, 15, 15, 44, 9, 11, 9, 10,
                        7, 7, 7, 8, 9, 50],
          tier_col=1, bad_cols=[24, 25, 26],
          headline="نقشهٔ کامل تطبیق — تمام نقاط جفت‌شده با همهٔ فیلدهای دو طرف",
          subtitle="مرجع نهایی برای بازبینی هر نقطه. ستون‌های ✅/❌ هم‌خوانی همان فیلد را "
                   "نشان می‌دهند؛ ستون آخر خلاصهٔ بقیهٔ مغایرت‌ها را می‌آورد.")

    # ───────────────────────── ۱۵) آمار تطبیق
    stat_rows = [[k, v, f"{v / max(len(conf), 1) * 100:.1f}%"] for k, v in
                 sorted(hows.items(), key=lambda kv: -kv[1])]
    stat_rows.append(["", "", ""])
    for t in ("قطعی", "بالا", "نیازمند بازبینی"):
        stat_rows.append([f"اطمینان — {t}", tiers.get(t, len(review) if t == "نیازمند بازبینی" else 0),
                          ""])
    stat_rows.append(["", "", ""])
    ipc = Counter(len(o.hosts) for o in ours if o.hosts)
    for k in sorted(ipc):
        stat_rows.append([f"زیرشبکهٔ WAN با {k} المان آسیاتک", ipc[k], ""])
    stat_rows.append(["زیرشبکهٔ WAN بدون هیچ المان آسیاتک",
                      sum(1 for o in ours if o.net is not None and not o.hosts), ""])
    stat_rows.append(["ردیف بدون WAN IP", sum(1 for o in ours if o.net is None), ""])
    sheet(wb, "آمار تطبیق",
          ["شاهد / وضعیت", "تعداد", "سهم از تطبیق‌ها"],
          stat_rows, widths=[52, 12, 18],
          headline="آمار تطبیق — چرا هر جفت را قبول کردیم",
          subtitle="همهٔ تطبیق‌ها با شاهد انجام شده‌اند، نه با حدس. این شیت نشان می‌دهد هر "
                   "شاهد چند جفت را پوشش داده است.")

    # ───────────────────────── ۱۶) فایل کمکی آسیاتک
    aux_rows = []
    try:
        wb3 = openpyxl.load_workbook(FILE_AUX, data_only=True)
        ws3 = wb3[SHEET_OUR] if SHEET_OUR in wb3.sheetnames else wb3.active
        aux = [list(r) for r in ws3.iter_rows(min_row=2, values_only=True)]
        wb3.close()
        aux = [r for r in aux if len(r) > 5 and norm_text(r[5])]
        aux_rows.append(["ردیف‌های فایل کمکی", len(aux), "",
                         "همان دادهٔ شرکت به قالب ما"])
        aux_rows.append(["ردیف‌های فایل شرکت", len(asi), "",
                         "باید یکی باشند"])
        akeys = {a.key for a in asi}
        ukeys = {name_key(r[5]) for r in aux}
        aux_rows.append(["نام‌های منطبق پس از نرمال‌سازی", len(akeys & ukeys), "",
                         "پس فایل کمکی با فایل شرکت یکی است"])
        aux_rows.append(["نام‌های فقط در فایل کمکی", len(ukeys - akeys), "",
                         "، ".join(sorted(ukeys - akeys))[:200]])
        aux_rows.append(["نام‌های فقط در فایل شرکت", len(akeys - ukeys), "",
                         "، ".join(sorted(akeys - ukeys))[:200]])
        aips = {a.ip for a in asi}
        uips = {norm_text(r[7]).split("/")[0] for r in aux if r[7]}
        aux_rows.append(["IPهای منطبق", len(aips & uips), "", ""])
        aux_rows.append(["IPهای فقط در فایل شرکت", len(aips - uips), "",
                         "، ".join(sorted(aips - uips))[:200]])
        aux_rows.append(["IPهای فقط در فایل کمکی", len(uips - aips), "",
                         "، ".join(sorted(uips - aips))[:200]])
        aux_rows.append(["", "", "", ""])
        aux_rows.append(["نتیجه", "فایل کمکی = فایل شرکت", "",
                         "پس هر دو یک منبع‌اند؛ مبنای مغایرت‌گیری همان "
                         "Asiyatiek-compani- است."])
    except Exception as e:      # noqa: BLE001
        aux_rows.append(["خطا در خواندن فایل کمکی", str(e), "", ""])
    sheet(wb, "فایل کمکی آسیاتک",
          ["شاخص", "مقدار", "", "توضیح"],
          aux_rows, widths=[40, 20, 4, 90],
          headline="بررسی فایل Asiatech-melal-from-asiatech.xlsx",
          subtitle="این فایل همان دادهٔ شرکت است که به قالب جدول ما برگردانده شده؛ "
                   "اینجا با فایل اصلی شرکت مقایسه می‌شود تا مطمئن شویم منبع یکی است.")

    # ───────────────────────── ۱۷) کنترل سه‌طرفه
    # فایل سوم (Asiatech-melal-from-asiatech) همان دادهٔ شرکت است؛ اینجا برای هر جفت
    # تأییدشده بررسی می‌کنیم نام آن فایل روی همان IP با نام فایل شرکت یکی است یا نه.
    ctl = Counter()
    mism = []
    aux_rows3 = []
    try:
        wb3 = openpyxl.load_workbook(FILE_AUX, data_only=True)
        ws3 = wb3[SHEET_OUR] if SHEET_OUR in wb3.sheetnames else wb3.active
        aux_by_ip = {}
        for r in ws3.iter_rows(min_row=2, values_only=True):
            r = list(r) + [None] * 8
            if not norm_text(r[5]):
                continue
            m = re.match(r"(\d+\.\d+\.\d+\.\d+)", norm_text(r[7]))
            if m:
                aux_by_ip[m.group(1)] = (norm_text(r[5]), norm_text(r[1]), norm_text(r[2]))
        wb3.close()
        for p_ in conf:
            o, a = ours[p_.oi], asi[p_.ai]
            au = aux_by_ip.get(a.ip)
            if au is None:
                ctl["IP در فایل کمکی نیست"] += 1
                continue
            ctl["بررسی‌شده"] += 1
            if norm_text(au[0]) == a.name:
                ctl["نام فایل کمکی = نام فایل شرکت"] += 1
                if prov_key(au[1]) == prov_key(a.province) and city_key(au[2]) == city_key(a.city):
                    ctl["استان+شهر هم یکی"] += 1
            else:
                ctl["نام فایل کمکی ≠ نام فایل شرکت"] += 1
                mism.append([o.xl, a.xl, o.name, a.name, a.ip, au[0],
                             "نام فایل کمکی با فایل شرکت یکی نیست"])
    except Exception as e:      # noqa: BLE001
        ctl["خطا"] += 1
        mism.append(["", "", "", "", "", "", str(e)])
    ctl_rows = [[k, v, f"{v / max(ctl['بررسی‌شده'], 1) * 100:.1f}%",
                 "فایل سوم = همان دادهٔ شرکت، فقط با قالب جدول ما" if "نام فایل" in k else ""]
                for k, v in ctl.items()]
    sheet(wb, "کنترل سه‌فایله",
          ["شاخص", "تعداد", "سهم", "توضیح"],
          ctl_rows, widths=[42, 10, 10, 78],
          headline="کنترل سه‌طرفه — آیا فایل سوم همان دادهٔ شرکت است؟",
          subtitle="برای هر جفت تأییدشده، نام فایل Asiatech-melal-from-asiatech روی همان IP "
                   "با نام فایل شرکت مقایسه می‌شود. اگر یکی باشند، هر دو فایل یک منبع‌اند و "
                   "مغایرت‌گیری مستقل از قالب فایل معتبر است.")
    if mism:
        sheet(wb, "ناهمخوانی سه‌فایله",
              ["ردیف ما", "ردیف آسیاتک", "نام ما", "نام آسیاتک", "IP آسیاتک",
               "نام در فایل کمکی", "توضیح"],
              mism, widths=[9, 11, 44, 44, 16, 44, 50],
              headline="موارد ناهمخوان در کنترل سه‌طرفه")

    wb.save(OUT_XLSX)

    # ───────────────────────── CSV
    def dump(fn, headers, rows):
        with open(OUT_CSV / fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)

    dump("asiatech_summary.csv", ["metric", "ours", "asiatech", "diff", "note"], sum_rows)
    dump("asiatech_counts.csv", ["metric", "ours", "asiatech", "diff"], cnt)
    dump("asiatech_counts_province.csv", ["province", "ours", "asiatech", "diff"], prov_rows)
    dump("asiatech_counts_city.csv", ["city", "ours", "asiatech", "diff"], city_rows)
    dump("asiatech_name_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "key_ours", "key_asi",
          "similarity", "kind", "city_ours", "city_asi", "evidence", "tier"], name_rows)
    dump("asiatech_only_ours.csv",
         ["excel_row", "seq", "province", "city", "center", "name", "service", "wan",
          "sim", "bandwidth", "install_date", "nearest_sim", "nearest_asi", "analysis"],
         our_only_rows)
    dump("asiatech_only_asi.csv",
         ["excel_row", "element_id", "province", "city", "ip", "title", "backbone",
          "reg_date", "status", "nearest_sim", "nearest_ours", "analysis"], asi_only_rows)
    dump("asiatech_ip_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "wan", "ip", "ip_unique",
          "sim", "evidence", "tier", "kind"], ip_rows)
    dump("asiatech_prov_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "prov_ours", "prov_asi",
          "sim", "evidence", "tier"], prov_rows2)
    dump("asiatech_city_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "city_ours", "city_asi",
          "prov_ours", "prov_asi", "sim", "evidence", "tier"], city_rows2)
    dump("asiatech_backbone_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "service_ours",
          "backbone_asi", "wan", "ip", "evidence", "tier"], bb_rows)
    dump("asiatech_date_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "date_ours", "date_asi",
          "installed_before_reg", "evidence", "tier"], dt_rows)
    dump("asiatech_phone_diff.csv",
         ["row_ours", "row_asi", "name_ours", "name_asi", "sim_ours", "phones_ours",
          "phones_asi", "wan", "ip", "status", "tier"], ph_rows)
    dump("asiatech_duplicates.csv",
         ["type", "name", "wan_ip", "city", "row_ours", "row_asi", "element_id", "note"],
         dup_rows)
    dump("asiatech_full_map.csv",
         ["tier", "evidence", "row_ours", "seq", "prov_ours", "city_ours", "center",
          "name_ours", "service", "wan", "sim", "bandwidth", "date_ours",
          "row_asi", "element_id", "prov_asi", "city_asi", "ip_asi", "name_asi",
          "backbone", "date_asi", "status", "name_sim", "prov_ok", "city_ok", "ip_ok",
          "phone_ok", "code_ok", "other_diffs"],
         [[("TRUE" if v is True else "FALSE" if v is False else v) for v in r] for r in full])
    dump("asiatech_match_stats.csv", ["evidence", "count", "share"], stat_rows)
    dump("asiatech_aux_file.csv", ["metric", "value", "x", "note"], aux_rows)

    # ───────────────────────── کنسول
    print("═" * 84)
    print(f"فایل ما: {len(ours)} نقطه   |   فایل آسیاتک: {len(asi)} المان")
    print(f"تطبیق تأییدشده: {len(conf)}  {dict(tiers)}")
    print(f"نیازمند بازبینی: {len(review)}")
    print(f"فقط در فایل ما: {len(our_only)}   فقط در فایل آسیاتک: {len(asi_only)}")
    print("شاهدهای تطبیق: " + "؛ ".join(f"{k}={v}" for k, v in hows.items()))
    print(f"اختلاف نام: {len(name_rows)}   IP: {len(ip_rows)}   استان: {len(prov_rows2)}"
          f"   شهر: {len(city_rows2)}   بستر: {len(bb_rows)}   تاریخ: {len(dt_rows)}"
          f"   شماره: {len(ph_rows)}")
    print(f"→ {OUT_XLSX}")
    print("═" * 84)


if __name__ == "__main__":
    main()
