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


def area_of_prov(p: str) -> str:
    return PROV_TO_AREA.get(prov_fa(p), "")
