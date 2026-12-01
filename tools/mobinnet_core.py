#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
هستهٔ مشترک مبین‌نت — نام‌گذاری، نرمال‌سازی و تطبیق
====================================================

منبع حقیقت: Radio.xlsx + modem.xlsx (تفکیک‌شدهٔ فایل شرکت مبین‌نت)
قالب: mobinnet-melal.xlsx (فایل ما — ساختار و استایل)
NOC: mobinnet-noc.xlsx

قاعدهٔ حاکم (همان آسیاتک): فایل ما ۱۰۰٪ درست است — هیچ نقطه‌ای گم نمی‌شود.
"""
from __future__ import annotations

import re

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
AR_LETTERS = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "أ": "ا", "إ": "ا",
                            "ؤ": "و", "ة": "ه"})


# ─────────────────────────────────────────────────────────────────────────────
# نرمال‌سازی
# ─────────────────────────────────────────────────────────────────────────────
def ns(v) -> str:
    """هر مقدار → رشتهٔ تمیز (ارقام فارسی به لاتین، بازه‌های openpyxl)."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).translate(FA_DIGITS).strip()


def norm(s) -> str:
    return re.sub(r"\s+", " ", ns(s)).strip()


def name_key(s) -> str:
    """کلید نام: کوچک، بدون پیشوند شرکت، بدون علائم، فاصله‌ها یکی‌شده."""
    t = norm(s).lower().translate(AR_LETTERS)
    t = re.sub(r"^(mw|moasese?\s*melal|mellal|melal|mobinnet)\b[\s\-_.]*", "", t)
    t = re.sub(r"[^a-z0-9آ-ی]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def flat_key(s) -> str:
    """کلید تخت: بدون هیچ فاصله/علائمی — برای مقایسهٔ چسبیده."""
    return re.sub(r"[^a-z0-9آ-ی]", "", name_key(s))


def fa_key(s) -> str:
    return re.sub(r"[^آ-ی]", "", norm(s).translate(AR_LETTERS))


def has_fa(s) -> bool:
    return len(re.findall(r"[آ-ی]", ns(s))) >= 3


def fa_date(v) -> str:
    """«1397-02-04 00:00» → «1397/02/04»"""
    s = ns(v)
    if not s:
        return ""
    m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return f"{m.group(1)}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"
    return s.split()[0]


def ip_of(v) -> str:
    """اولین IPv4 داخل رشته (با یا بدون /mask)."""
    m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})(?:/\d{1,2})?", ns(v))
    return m.group(1) if m else ""


def digits(s) -> set[str]:
    """کدهای عددی معنادار (۳ تا ۶ رقم) — شمارهٔ اشتراک/کد نقطه."""
    return {d for d in re.findall(r"\d{3,6}", ns(s))}


def city_key(c) -> str:
    return re.sub(r"[^a-z]", "", norm(c).lower())


# ─────────────────────────────────────────────────────────────────────────────
# بخش‌بندی — پنج بخش فایل ما
# ─────────────────────────────────────────────────────────────────────────────
S_ATM = "atm"
S_DORKARI = "dorkari"
S_LINK = "link"
S_INTERNET = "internet"
S_BRANCH = "branch"
SECTIONS = [S_LINK, S_ATM, S_DORKARI, S_INTERNET, S_BRANCH]

# عنوان‌هایی که در قالب فعلی هست (چهار بخش) + یکی که خودمان اضافه می‌کنیم
SECTION_TITLES = {
    S_LINK: "لینک های پرظرفیت-مراکز داده",
    S_ATM: "خودپردازنقدی وغیر نقدی",
    S_DORKARI: "مودم های دورکاری",
    S_INTERNET: "شبکه اینترنت مبین نت",
    S_BRANCH: "شعبه و دفتر (رادیو و مودم)",
}

_KIND_BRANCH = {"branch", "office", "hq", "pseudo-wire", "pseudowire"}


def section_of(name: str, kind: str, is_radio: bool) -> str:
    """
    اولویت:
      ۱) رادیو                 → لینک پرظرفیت (ساختمان مرکزی / دیتاسنتر)
      ۲) نام دورکاری            → مودم های دورکاری
      ۳) نام Internet           → شبکه اینترنت
      ۴) Branch/Office/HQ/Pseudo-wire → شعبه و دفتر
      ۵) بقیه                  → خودپرداز
    """
    n = norm(name).lower()
    k = norm(kind).lower()
    if is_radio:
        return S_LINK
    if re.search(r"doorkari|dorkari|دورکاری", n):
        return S_DORKARI
    if re.search(r"internet|اینترنت", n):
        return S_INTERNET
    if k in _KIND_BRANCH:
        return S_BRANCH
    return S_ATM


# ─────────────────────────────────────────────────────────────────────────────
# Area — همان تعریف آسیاتک/NOC
# ─────────────────────────────────────────────────────────────────────────────
AREA_PROVINCES = {
    "Area 1": ["خراسان رضوی", "خراسان جنوبی", "خراسان شمالی", "گلستان",
               "سیستان و بلوچستان"],
    "Area 2": ["تهران", "البرز", "قم", "قزوین", "زنجان", "مرکزی", "سمنان"],
    "Area 3": ["خوزستان", "اردبیل", "آذربایجان شرقی", "آذربایجان غربی",
               "کرمانشاه", "ایلام", "کردستان", "همدان", "لرستان"],
    "Area 4": ["اصفهان", "چهارمحال و بختیاری", "یزد", "کرمان", "هرمزگان",
               "فارس", "بوشهر", "کهگیلویه و بویراحمد", "مازندران", "گیلان"],
}
PROV_TO_AREA: dict[str, str] = {}
for _a, _ps in AREA_PROVINCES.items():
    for _p in _ps:
        PROV_TO_AREA[_p] = _a

SHEET_AREA = {"Sheet1": "Area 1", "Sheet2": "Area 2",
              "Sheet3": "Area 3", "Sheet4": "Area 4"}


# استان لاتین (فایل شرکت) → فارسی
PROV_FA = {
    "tehran": "تهران", "khorasan razavi": "خراسان رضوی",
    "khorasan shomali": "خراسان شمالی", "khorasan jonubi": "خراسان جنوبی",
    "fars": "فارس", "mazandaran": "مازندران", "semnan": "سمنان",
    "sistan va baluchestan": "سیستان و بلوچستان", "sistan": "سیستان و بلوچستان",
    "azarbaijan sharghi": "آذربایجان شرقی", "azarbaijan gharbi": "آذربایجان غربی",
    "khuzestan": "خوزستان", "qazvin": "قزوین", "ghazvin": "قزوین",
    "lorestan": "لرستان", "esfahan": "اصفهان", "isfahan": "اصفهان",
    "kerman": "کرمان", "gilan": "گیلان", "ardabil": "اردبیل",
    "bushehr": "بوشهر", "alborz": "البرز", "markazi": "مرکزی",
    "golestan": "گلستان", "hormozgan": "هرمزگان", "zanjan": "زنجان",
    "hamedan": "همدان", "kermanshah": "کرمانشاه",
    "chaharmahal va bakhtiari": "چهارمحال و بختیاری",
    "chaharmahal": "چهارمحال و بختیاری", "yazd": "یزد", "qom": "قم",
    "kohgeluyeh va boyer-ahmad": "کهگیلویه و بویراحمد",
    "kohkiluyeh": "کهگیلویه و بویراحمد", "ilam": "ایلام",
    "kordestan": "کردستان", "kurdistan": "کردستان",
}


def prov_fa(p: str) -> str:
    """استان لاتین یا فارسی → فارسی یکتا."""
    t = norm(p).lower()
    if t in PROV_FA:
        return PROV_FA[t]
    t2 = norm(p)
    if t2 in PROV_TO_AREA:
        return t2
    return norm(p)


# ─── مختصات → شهر/استان (برای رادیوها که ستون موقعیت ندارند) ───────────────
# (شهر لاتین, استان لاتین, lat, lon) — مراکز اصلی + شهرهایی که در داده دیده شد
CITY_COORDS = [
    ("Tehran", "tehran", 35.6892, 51.3890),
    ("Mashhad", "khorasan razavi", 36.2605, 59.6168),
    ("Semnan", "semnan", 35.5769, 53.3920),
    ("Shiraz", "fars", 29.5918, 52.5837),
    ("Esfahan", "esfahan", 32.6546, 51.6680),
    ("Tabriz", "azarbaijan sharghi", 38.0962, 46.2738),
    ("Karaj", "alborz", 35.8400, 50.9391),
    ("Qom", "qom", 34.6416, 50.8746),
    ("Ahvaz", "khuzestan", 31.3183, 48.6706),
    ("Kermanshah", "kermanshah", 34.3142, 47.0650),
    ("Urmia", "azarbaijan gharbi", 37.5527, 45.0761),
    ("Rasht", "gilan", 37.2808, 49.5832),
    ("Zahedan", "sistan va baluchestan", 29.4963, 60.8629),
    ("Kerman", "kerman", 30.2839, 57.0834),
    ("Yazd", "yazd", 31.8974, 54.3569),
    ("Ardabil", "ardabil", 38.2498, 48.2933),
    ("Bandar Abbas", "hormozgan", 27.1865, 56.2808),
    ("Qazvin", "qazvin", 36.2797, 50.0049),
    ("Zanjan", "zanjan", 36.6769, 48.4963),
    ("Hamedan", "hamedan", 34.7983, 48.5147),
    ("Ilam", "ilam", 33.6374, 46.4227),
    ("Sanandaj", "kordestan", 35.3219, 47.0028),
    ("Khorramabad", "lorestan", 33.4878, 48.3558),
    ("Arak", "markazi", 34.0917, 49.6892),
    ("Gorgan", "golestan", 36.8415, 54.4342),
    ("Bojnurd", "khorasan shomali", 37.4747, 57.3290),
    ("Birjand", "khorasan jonubi", 32.8663, 59.2211),
    ("Bushehr", "bushehr", 28.9234, 50.8203),
    ("Shahrekord", "chaharmahal va bakhtiari", 32.3256, 50.8644),
    ("Yasuj", "kohgeluyeh va boyer-ahmad", 30.6682, 51.5880),
    ("Sari", "mazandaran", 36.5633, 53.0601),
]


# نشانه‌های شهری در آدرس — برای وقتی مختصات صفر است (رادیوهای بدون geo)
ADDR_CITY = [
    ("تهران", ["تهران", "جردن", "ونک", "شیراز جنوبی", "مطهری", "میرداماد",
               "ملاصدرا", "بهشتی", "قائم مقام", "فاطمی", "کردستان", "برزیل",
               "آفریقا", "شریعتی", "هفت حوض", "سرسبز", "ازادی", "شریف",
               "یاس غربی", "همت", "ناهید شرقی", "پارک لاله"]),
    ("خراسان رضوی", ["مشهد", "دستغیب"]),
    ("سمنان", ["سمنان", "مشاهیر"]),
]


def city_from_address(addr: str) -> tuple[str, str]:
    """آدرس فارسی → (استان فارسی، شهر لاتین) با نشانه‌های شهری."""
    a = norm(addr)
    if not a:
        return "", ""
    for prov, marks in ADDR_CITY:
        for m in marks:
            if m in a:
                city = {"تهران": "Tehran", "خراسان رضوی": "Mashhad",
                        "سمنان": "Semnan"}.get(prov, "")
                return prov, city
    return "", ""


def city_from_coords(lat, lon) -> tuple[str, str]:
    """نزدیک‌ترین شهر به مختصات → (استان فارسی، شهر لاتین)."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return "", ""
    if la == 0 and lo == 0:
        return "", ""
    # بعضی ردیف‌ها lat/lon جابه‌جا ثبت شده‌اند (عرض ایران ~۲۵..۴۰)
    if not (24 <= la <= 41):
        if 24 <= lo <= 41:
            la, lo = lo, la
        else:
            return "", ""
    best, bd = None, 9e9
    for city, prov, cla, clo in CITY_COORDS:
        d = (la - cla) ** 2 + (lo - clo) ** 2
        if d < bd:
            best, bd = (prov, city), d
    if best is None or bd > 0.25:          # ~۵۰ کیلومتر در بهترین حالت
        return "", ""
    return prov_fa(best[0]), best[1]


def area_of_prov(p: str) -> str:
    return PROV_TO_AREA.get(prov_fa(p), "")
