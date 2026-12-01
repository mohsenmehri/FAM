#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تطبیق ملاک ↔ NOC برای مبین‌نت — نسخهٔ سریع و گروهی
====================================================

سه نکتهٔ مهم که از داده در آمد:
  1) NOC خودش ردیف تکراری دارد: ۴۷ کلید نام دو/سه‌بار تکرار شده (۱۰۲ ردیف).
     در ۳۳ گروه، یکی از دو ردیف کد A- دارد و دیگری ندارد. پس NOC را «گروه»
     می‌کنیم تا حذفِ الکیِ نیمهٔ تکراری پیش نیاید.
  2) نام‌های NOC کوتاه‌شده‌اند (Super-Market-Mahdi → Supermahdi) و شهر در
     انتهای نام است؛ پس واژه‌های عمومی باید حذف شوند و واژهٔ ≥۵ حرفی شاهد باشد.
  3) شهر در ۵۹۱ ردیف NOC نیست (فقط در ۵۷۲ ردیف هست) و «--ATM» در انتهاست.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from rapidfuzz import fuzz

import mobinnet_core as M

# ─────────────────────────────────────────────────────────────────────────────
# واژگان
# ─────────────────────────────────────────────────────────────────────────────
GENERIC = {
    # نوع مکان / کاربری
    "foroshgah", "foroshi", "forosh", "froshgah", "froshghah", "froshgahe",
    "foroshgahe", "mojtama", "mojtamae", "majmoue", "majmooe", "majmua",
    "tejari", "adari", "maskoni", "lavazem", "yadaki", "yadak", "saray",
    "market", "markat", "markete", "super", "soper", "hayper", "hyper",
    "darmangah", "darman", "darmani", "clinic", "clinik", "pezeshki", "pezeshk",
    "pezeshkane", "sakhteman", "sakhtemane", "borj", "borje", "pasazh", "pasaj",
    "pasage", "pasazhe", "daftar", "daftare", "sherkat", "amlak", "moshaver",
    "khodro", "lastic", "batri", "roghan", "bazar", "bazarche", "tejarat",
    "omran", "abzar", "alat", "mive", "miveh", "tarebar", "nan", "kafe", "cafe",
    "restoran", "resturan", "resturant", "hotel", "hotell", "moasese", "moaseseh",
    "markaz", "markaze", "shahid", "sanaat", "sanat", "kala", "kalaye", "khanegi",
    "modern", "shop", "store", "center", "world", "supermarket", "haypermarket",
    "arayeshgah", "arayeshgahe", "behdashti", "pardis", "shahrak", "maskan",
    "meskoni", "enterprise", "company", "office", "tower", "mall", "branch",
    "complex", "building", "bank", "atm", "cashless", "cash", "doorkari",
    "dorkari", "modem", "link", "internet", "server", "router", "switch", "vlan",
    "radio", "point", "sara", "sarae", "mahale", "shahrestan", "terminal",
    "forodgah", "foroodgah", "metro", "met", "istgah", "station", "masjed",
    "masjede", "khadamat", "dolat", "dowl", "pishkhan", "asnad", "rasmi",
    "omomi", "khane", "khaneh", "mobail", "mobile", "mobileh", "dandan",
    "dandanpezeshki", "daro", "darokhane", "darookhaneh", "daru", "salamat",
    "tamin", "ejtemaei", "farhang", "amozesh", "danesh", "daneshgah", "madrese",
    "school", "sport", "varzesh", "kolbe", "shomare", "shomareh", "shobe",
    "shobeh", "num", "depo", "anbar", "anbarhaye", "kantineri", "kargahi", "markazi", "rey",
    "sanati", "shahr", "shahre", "ajil", "khoshkbar", "ghayome", "sazi",
    "saz", "sakht", "pakhsh", "pakhshesh", "tavizi", "taviz", "namayandegi",
    "namayande", "nmayandegi", "vagozari", "mashin", "mashinhaye", "sangin",
    "rahsazi", "ghazaei", "gazaei", "ghazayi", "gazayi", "proteini", "protein",
    "labaniyat", "shirini", "shirinisara", "gol", "giah", "giah", "chobi",
    "choobi", "ahan", "felezi", "rang", "kashi", "seramic", "safal", "sements",
    "pelle", "plastik", "plastic", "kaghaz", "kaghaz", "chop", "chop", "noor",
    "nur", "bargh", "ab", "gaz", "telefon", "ertebat", "ertebatat", "fanavari",
    "fanavari", "technic", "technique", "service", "servic", "sarvice",
    "engineering", "trade", "industrial", "industry", "group", "gostar",
    "gostaresh", "tose", "tosee", "sazeh", "saz", "sazan", "karan", "gostar",
    "tadbir", "tadbir", "modiriat", "modir", "sarmaye", "sarmayegozari",
}

GENERIC_FA = {
    "فروشگاه", "فروش", "فروشی", "مجتمع", "مجموعه", "تجاری", "اداری", "مسکونی",
    "لوازم", "یدکی", "مارکت", "سوپر", "هایپر", "درمانگاه", "درمان", "کلینیک",
    "پزشکی", "پزشک", "ساختمان", "برج", "پاساژ", "دفتر", "شرکت", "املاک",
    "مشاور", "خودرو", "بازار", "بازارچه", "تجارت", "عمران", "ابزار", "آلات",
    "میوه", "تره", "نان", "کافه", "رستوران", "هتل", "مؤسسه", "موسسه", "مرکز",
    "شهید", "صنعت", "کالا", "خانگی", "مدرن", "آرایشگاه", "بهداشتی", "پردیس",
    "شهرک", "مسکن", "شعبه", "شماره", "دورکاری", "مودم", "لینک", "اینترنت",
    "دانشگاه", "دانش", "آموزش", "فرهنگ", "مدرسه", "ترمینال", "فرودگاه",
    "مترو", "ایستگاه", "مسجد", "خدمات", "دولت", "پیشخوان", "اسناد", "رسمی",
    "عمومی", "خانه", "موبایل", "دندان", "دندانپزشکی", "دارو", "داروخانه",
    "سلامت", "تامین", "اجتماعی", "ورزشی", "انبار", "کارگاهی", "نمایندگی",
    "شهر", "برق", "گاز", "نور", "کاغذ", "پلاستیک", "سنگین", "ماشین", "راه",
    "غذایی", "پروتئینی", "لبنیات", "شیرینی", "گل", "گیاه", "چوب", "آهن",
    "فلزی", "رنگ", "کاشی", "سرامیک", "سفال", "سیمان", "پله", "فناوری",
    "ارتباطات", "خدمات", "صنعتی", "گروه", "گستر", "توسعه", "سازه", "سازان",
    "تدبیر", "مدیریت", "سرمایه", "تعاونی", "اتحادیه", "بورس", "سکه", "صرافی",
    "گالری", "نانوایی", "پیشخواندولت", "شهربار", "عمومی", "سالن", "آشپزخانه",
    "دفترخانه", "سفره", "ایرانی", "کترینگ", "اغذیه", "خوراک", "دام", "طلا",
    "فرش", "موکت", "پوشاک", "کیف", "کفش", "لوازم", "یدکی", "قطعات",
}


# ── شهرها و استان‌ها: هرگز شاهد هویت نیستند ──
CITY_WORDS = {
    "tehran", "mashhad", "shiraz", "zahedan", "semnan", "rey", "larestan",
    "tabriz", "neyshabur", "nayshabur", "shahriar", "bojnurd", "bojnord",
    "esfahan", "isfahan", "marvdasht", "qazvin", "karaj", "garmsar",
    "islamshahr", "eslamshahr", "quchan", "qochan", "ghochan", "faruj",
    "faroj", "chenaran", "shahrud", "shahrood", "orumiyeh", "urmia", "kerman",
    "arak", "abadeh", "kalat", "tonekabon", "babol", "yazd", "dezful",
    "khalkhal", "miandoab", "zabol", "varamin", "borujerd", "qom", "kashmar",
    "abyek", "rasht", "shemiranat", "gorgan", "dargaz", "kazerun", "babolsar",
    "maragheh", "maraghe", "ganaveh", "esfarayen", "qaemshahr",
    "torbat", "chalus", "ahvaz", "sabzevar", "behbahan", "salmas", "nahavand",
    "nur", "pakdasht", "zanjan", "shahrekord", "ardabil", "meshginshahr",
    "khorramabad", "kish", "shushtar", "firuzabad", "borujen", "bushehr",
    "abhar", "lahijan", "noshahr", "birjand", "jiroft", "kermanshah",
    "hamedan", "hamadan", "qaen", "sari", "rafsanjan", "khoy", "borazjan",
    "behshahr", "shirvan", "kashan", "shadegan", "kuhdasht", "anar",
    "aligudarz", "damghan", "ferdows", "neka", "marand", "damavand", "tabas",
    "yasuj", "dorud", "roshtkhar", "zarghan", "sirjan", "mahmudabad",
    "kordkuy", "gonbad", "shush", "galikash", "minab", "omidiyeh",
    "savadkuh", "mohammadiyeh", "delijan", "sarab", "firuzkuh", "takestan",
    "anzali", "azna", "azarshahr", "harsin", "tafresh", "fardis", "sonqor",
    "ben", "talesh", "fouman", "astara", "lavasan", "sulqan", "izeh",
    "khomein", "bam", "dayyer", "najafabad", "masal", "karun", "malayer",
    "andimeshk", "jahrom", "lar", "evaz", "nehbandan", "qeshm", "ramhormoz",
    "zarandieh", "dashti", "mahshahr", "gachsaran", "andisheh", "pardis",
    "hashtgerd", "nazarabad", "savojbolagh", "fasham", "shandiz", "gonabad",
    "bardaskan", "khalilabad", "torbat", "heydarieh", "kang", "torbatjan",
    "farms", "isfahan", "kohgiluyeh",
}

# ── واژه‌های پرتکرار داد‌ه‌محور (شاهد هویت نیستند) ──
FREQ_STOP_EN = {
    "tehran", "mashhad", "shiraz", "market", "mojtama", "mojtamae", "foroshgah",
    "tejari", "metro", "super", "lavazem", "maskoni", "pasazh", "pasaj",
    "mavad", "doorkari", "bazar", "daftar", "pishkhan", "terminal", "amlak",
    "borj", "sakhteman", "markaz", "sherkat", "hyper", "emam", "salon", "bar",
    "foroshi", "abzar", "masjed", "iran", "gol", "reza", "ali", "haj",
    "doctor", "dr", "shahid", "khiaban", "meidan", "meydan", "khiyaban",
    "foroushgah", "forushgah", "foroshghah", "foroush", "frosh", "supermarket",
    "haypermarket", "hayper", "markete", "sara", "saray", "sarai", "omde",
    "froshan", "pakhsh", "namayandegi", "namayande", "mojtemae", "sazeh",
    "saz", "sazan", "gostar", "tadbir", "gostaresh", "tose", "tosee", "karan",
    "modiriat", "sarmaye", "sarmayegozari", "group", "guruh", "sanaat", "gallery", "galeri",
    "nanvaei", "nanvaei", "pishkhandolat", "shahrbar", "omumi", "salon", "ashpazkhane",
    "sanat", "servic", "service", "technical", "technology", "trading",
    "industrial", "engineering", "co", "ltd", "ir", "iran", "iranian",
}
FREQ_STOP_FA = {
    "مجتمع", "فروشگاه", "دورکاری", "پاساژ", "تجاری", "مارکت", "مشهد", "لوازم",
    "سوپر", "مسکونی", "تهران", "شعبه", "دفتر", "بازار", "یدکی", "مواد",
    "مترو", "غذایی", "ساختمان", "شرکت", "پیشخوان", "برج", "فروشی", "هایپر",
    "سالن", "بار", "ترمینال", "املاک", "دکتر", "آباد", "مرکز", "میدان",
    "کلینیک", "دولت", "نمایندگی", "هتل", "میوه", "سرای", "دندانپزشکی",
    "درمانگاه", "ابزار", "رستوران", "رضا", "ایران", "آلات", "مسجد", "شهر",
    "پزشکان", "فرودگاه", "تره", "خانگی", "زاده", "امام", "علی", "شهرک",
    "خودرو", "آهن", "اداری", "امیر", "تعمیرگاه", "محمد", "حسین", "مهدی",
    "حسن", "سعید", "احمد", "کریم", "سید", "شهید", "پارس", "پارسیان",
}
GENERIC = GENERIC | CITY_WORDS | FREQ_STOP_EN
GENERIC_FA = GENERIC_FA | FREQ_STOP_FA

STOP_EN = {"melal", "mellal", "mobinnet", "mobin", "net", "moasese", "moaseseh",
           "moasseh", "hq", "and", "the", "of", "va", "a", "an", "m", "d", "s",
           "sh", "b", "c", "x", "n", "new", "old", "tmp", "melall"}


def tokens(s: str) -> list[str]:
    t = M.name_key(s)
    return [x for x in re.split(r"[^a-z0-9آ-ی]+", t) if x]


def signature(s: str) -> set[str]:
    out: set[str] = set()
    for t in tokens(s):
        if t.isdigit() or t in STOP_EN or t in GENERIC or t in GENERIC_FA:
            continue
        if re.fullmatch(r"[a-z0-9]+", t) and len(t) < 4:
            continue
        out.add(t)
    return out


def city_tokens(s: str) -> set[str]:
    return {t for t in tokens(s) if t in CITY_WORDS}


def codes(s: str) -> set[str]:
    return set(re.findall(r"\d{3,6}", M.strip_sub_id(s)))


def strong_codes(s: str) -> set[str]:
    """کد نقطهٔ ۴-۶ رقمی — عدد ۳ رقمی معمولاً شمارهٔ شعبه/درب است، نه کد نقطه."""
    return {c for c in codes(s) if len(c) >= 4}


CITY_ALIASES = {
    "mashhad": "mashhad", "mashahd": "mashhad", "mashad": "mashhad",
    "tehran": "tehran", "theran": "tehran", "teheran": "tehran",
    "neyshabor": "neyshabur", "neyshabour": "neyshabur", "nishapur": "neyshabur",
    "neyshabur": "neyshabur", "nayshabur": "neyshabur",
    "faroj": "faruj", "faruj": "faruj", "torbate heydariye": "torbat-e-heydarieh",
    "torbat-e-heydarieh": "torbat-e-heydarieh", "shandiz": "shandiz",
    "bojnord": "bojnurd", "bojnurd": "bojnurd", "zahedan": "zahedan",
    "gorgan": "gorgan", "dargaz": "dargaz", "chenaran": "chenaran",
    "ferdos": "ferdows", "ferdows": "ferdows", "tabas": "tabas",
    "gonabad": "gonabad", "shirvan": "shirvan", "esfarayen": "esfarayen",
    "kalat": "kalat", "qochan": "quchan", "ghochan": "quchan", "quchan": "quchan",
    "sabzevar": "sabzevar", "kashmar": "kashmar", "bardaskan": "bardaskan",
    "shahrood": "shahrud", "shahrud": "shahrud", "semnan": "semnan",
    "garmsar": "garmsar", "damghan": "damghan", "shahriar": "shahriar",
    "eslamshahr": "islamshahr", "islamshahr": "islamshahr", "varamin": "varamin",
    "rey": "rey", "karaj": "karaj", "shemiranat": "shemiranat",
    "pakdasht": "pakdasht", "fasham": "fasham", "damavand": "damavand",
    "tabriz": "tabriz", "ardabil": "ardabil", "arak": "arak", "qazvin": "qazvin",
    "abyek": "abyek", "qom": "qom", "zanjan": "zanjan", "khalkhal": "khalkhal",
    "meshginshahr": "meshginshahr", "behbahan": "behbahan", "songhor": "sonqor",
    "songor": "sonqor", "marvdasht": "marvdasht", "larestan": "larestan",
    "zarghan": "zarghan", "kerman": "kerman", "zarand": "zarand",
    "brojen": "borujen", "borujen": "borujen", "shiraz": "shiraz",
    "lahijan": "lahijan", "chalus": "chalus", "nur": "nur", "sari": "sari",
    "rasht": "rasht", "qeshm": "qeshm", "kish": "kish", "ahvaz": "ahvaz",
    "esfahan": "esfahan", "isfahan": "esfahan", "kish": "kish",
    "bandar abbas": "bandar-e-abbas", "bandar-e-abbas": "bandar-e-abbas",
    "zahedan": "zahedan", "zahedaan": "zahedan", "kish": "kish",
}


def city_key(c: str) -> str:
    t = M.norm(c).lower().strip()
    t = re.sub(r"[^a-z ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return CITY_ALIASES.get(t, t)


# ─────────────────────────────────────────────────────────────────────────────
# گروه‌بندی NOC
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class NocGroup:
    gid: str
    rows: list[M.NocRow] = field(default_factory=list)
    key: str = ""
    flat: str = ""
    body: str = ""
    city: str = ""
    kind: str = ""
    sig: set[str] = field(default_factory=set)
    cod: set[str] = field(default_factory=set)

    @property
    def primary(self) -> M.NocRow:
        """ردیفی که کد A- دارد، مقدم است (نمایندهٔ گروه)."""
        for r in self.rows:
            if r.region_code:
                return r
        return self.rows[0]

    @property
    def where(self) -> str:
        return " + ".join(f"{r.sheet}:{r.row}" for r in self.rows)


def group_noc(noc: list[M.NocRow]) -> list[NocGroup]:
    by: dict[str, NocGroup] = {}
    for n in noc:
        k = n.flat or n.key or n.raw
        g = by.get(k)
        if g is None:
            g = NocGroup(gid=k, key=n.key, flat=n.flat, body=n.body,
                         city=n.city, kind=n.kind,
                         sig=signature(n.body), cod=codes(n.body))
            by[k] = g
        g.rows.append(n)
        if n.city and not g.city:
            g.city = n.city
        g.sig |= signature(n.body)
        g.cod |= codes(n.body)
    return list(by.values())


# ─────────────────────────────────────────────────────────────────────────────
# امتیازدهی ملاک ↔ گروه NOC
# ─────────────────────────────────────────────────────────────────────────────
TH_EDIT = 0.72       # پایین‌ترین شاهد برای «ویرایش» (نام یک نقطهٔ دیگر نیست؟)
TH_SURE = 0.90


PLACE_TYPES = [
    ("metro", {"metro"}),
    ("asnad", {"asnad", "daftarhome", "دفترخانه", "asnadrasmi"}),
    ("masjed", {"masjed", "مسجد"}),
    ("darmangah", {"darmangah", "clinic", "کلینیک", "درمانگاه"}),
    ("foroshgah", {"foroshgah", "foroshi", "foroshghah", "foroushgah",
                   "forushgah", "froshgah", "فروشگاه", "فروشی", "market",
                   "سوپر", "هایپر", "hayper"}),
    ("restoran", {"restoran", "resturan", "رستوران", "کافه", "cafe"}),
    ("hotel", {"hotel", "هتل"}),
    ("pasazh", {"pasazh", "pasaj", "پاساژ"}),
    ("mojtama", {"mojtama", "mojtamae", "مجتمع"}),
    ("markaz", {"markaz", "مرکز"}),
    ("borj", {"borj", "برج"}),
    ("terminal", {"terminal", "ترمینال", "forodgah", "فرودگاه"}),
    ("arayeshgah", {"arayeshgah", "آرایشگاه", "پیرایش"}),
    ("daftar", {"daftar", "دفتر", "pishkhan", "پیشخوان"}),
    ("moshaver", {"moshaver", "مشاور", "amlak", "املاک"}),
    ("parvandeh", {"asnad", "sabt", "ثبت"}),
]


_TYPE_OF = {}
for _n, _ws in PLACE_TYPES:
    for _w in _ws:
        _TYPE_OF[_w] = _n


def place_types(text: str) -> set[str]:
    """نوع مکانِ نام (مترو، مسجد، فروشگاه، …) — برای تشخیص تناقض."""
    t = " " + M.name_key(text) + " " + (M.fa_key(text) or "") + " "
    out = set()
    for w, name in _TYPE_OF.items():
        if (len(w) <= 4 and f" {w} " in t) or (len(w) > 4 and w in t):
            out.add(name)
    return out


def type_conflict(p, g: NocGroup) -> bool:
    """آیا نوع مکانِ دو نام با هم نمی‌سازد؟"""
    pt = place_types(p.name + " " + p.fa)
    gt = place_types(g.body)
    if not pt or not gt:
        return False
    return not (pt & gt)


def score(p, g: NocGroup, df: dict[str, int] | None = None,
          df_cut: int = 8) -> tuple[float, str]:
    """
    شواهد به‌ترتیب قدرت — دقیقاً همان منطق آسیاتک:
      کد نقطه          → قطعی
      نام یکسان        → قطعی
      ≥۲ واژهٔ کلیدی    → قوی
      ۱ واژهٔ بلند      → متوسط (فقط اگر نام‌ها واژهٔ متناقض نداشته باشند)
      املای نزدیک       → متوسط
      فقط واژهٔ عمومی   → ضعیف (کافی نیست)
    """
    # ۱) کد نقطه — فقط کدهای ۴-۶ رقمی، و فقط وقتی ست مجموعه‌ها یکی باشد
    nc = strong_codes(g.body)
    pc = strong_codes(p.name)
    if nc and pc and nc == pc:
        return 1.00, "کد نقطه یکسان"
    if nc and pc and (nc & pc) and not (nc ^ pc):
        return 1.00, "کد نقطه یکسان"
    if nc and pc and (nc & pc):
        # کد مشترک ولی بقیهٔ کدها هم فرق دارد → اطمینان کمتر
        return 0.85, "کد نقطهٔ مشترک با کد اضافه"
    # اسم یکسان با شمارهٔ متفاوت: «دورکاری 3» ↔ «دورکاری 4» نباید یکی شوند.
    # فقط شماره‌های کوتاه (≤۳ رقم) معنا دارند؛ ۴ رقم و بیشتر = کد نقطه/شمارهٔ اشتراک.
    gn = [x for x in re.findall(r"\d+", g.body) if len(x) <= 3]
    pn = [x for x in re.findall(r"\d+", p.name) if len(x) <= 3]
    if gn and pn and gn != pn:
        gs = re.sub(r"\b\d{1,3}\b", "#", M.name_key(g.body))
        ps = re.sub(r"\b\d{1,3}\b", "#", M.name_key(p.name))
        if gs == ps and gs.strip("# "):
            return 0.20, "شمارهٔ متفاوت"
        # بلوک/فاز متفاوت (Block A5 ↔ Block B3) هم همان نقطه نیست
        if re.search(r"block|faz|فاز|بلوک", g.key + " " + p.key) and set(gn) != set(pn):
            return 0.25, "بلوک متفاوت"

    if g.key and p.key and g.key == p.key:
        return 0.99, "نام لاتین یکسان"
    if g.flat and p.flat and g.flat == p.flat:
        return 0.98, "نام یکسان"
    if g.key and p.fak and M.fa_key(g.key) == p.fak:
        return 0.96, "نام فارسی یکسان"

    # تناقض نوع مکان: فروشگاه ≠ دفترخانه/مترو/مسجد …
    conf = type_conflict(p, g)

    stop = {w for w, c in (df or {}).items() if c >= df_cut}
    psig = p.sig - stop
    gsig = g.sig - stop
    inter = gsig & psig
    only_p = psig - gsig
    only_g = gsig - psig

    # شهر: یا ستون شهر یکی است، یا نام یکی شهر دیگری را در خود دارد
    same_city = False
    if g.city:
        ck = city_key(g.city)
        if p.cityk and p.cityk == ck:
            same_city = True
        elif ck and (ck in p.flat or ck in M.fa_key(p.fa)):
            same_city = True
        elif ck and p.city and city_key(p.city) == ck:
            same_city = True

    # نام کوتاه‌شده: کلید NOC داخل کلید ملاک باشد (As-Market ⊂ ...As-Market-Kalat)
    if g.flat and p.flat and len(g.flat) >= 5:
        if g.flat in p.flat or p.flat in g.flat:
            return (0.92 if same_city else 0.89), "نام کوتاه‌شده (زیررشته)"

    # ۲) واژه‌های کلیدی
    if len(inter) >= 2:
        if conf:
            return 0.55, "تناقض نوع مکان"
        return 0.95, "چند واژهٔ کلیدی مشترک"
    if len(inter) == 1:
        if conf:
            return 0.50, "تناقض نوع مکان"
        w = next(iter(inter))
        # واژهٔ متناقض: هر طرف واژهٔ کلیدی دیگری دارد که در آن یکی نیست
        if len(only_p) >= 2 or len(only_g) >= 2:
            return 0.35, "واژه‌های متناقض"
        if len(w) >= 7:
            return 0.90 if same_city else 0.86, "یک واژهٔ بلند مشترک"
        if len(w) >= 5:
            if same_city:
                return 0.86, "یک واژهٔ ۵+ حرفی + شهر"
            return 0.52, "یک واژهٔ ۵+ حرفی (بدون شهر)"
        return 0.30, "واژهٔ کوتاه"

    # ۲.۴) تشابه کل رشته در برابر flat هر دو طرف — «Mojtama Maskooni Morvarid»
    #      ↔ «Mojtama Maskoni Morvarid» (املا و فاصله فرق دارد)
    if g.flat and p.flat and len(g.flat) >= 8:
        fr = fuzz.ratio(g.flat, p.flat) / 100
        if fr >= 0.88:
            same = (not g.city) or (not p.cityk) or city_key(g.city) == p.cityk
            if same:
                return (0.92 if fr >= 0.94 else 0.89), f"تشابه کل رشته ({fr:.2f})"

    # ۲.۵) املای نزدیک بدون فاصله — NOC واژه‌ها را به هم می‌چسباند
    #      (AMLAK-FAIAZI ↔ Amlakfayazi) پس فاصله نباید مانع تطبیق شود.
    gf = re.sub(r"[^a-z0-9]", "", g.body.lower())
    pf = re.sub(r"[^a-z0-9]", "", p.key.lower())
    if len(gf) >= 6 and len(pf) >= 6:
        sp = fuzz.ratio(gf, pf) / 100
        if sp >= 0.86:
            if not g.city or not p.cityk or city_key(g.city) == p.cityk:
                return (0.93 if sp >= 0.94 else 0.89), f"املای چسبیده ({sp:.2f})"
            return 0.55, "املای چسبیده ولی شهر متفاوت"

    # ۳) املای نزدیک روی کلید
    ts = fuzz.token_set_ratio(g.key, p.key) / 100 if g.key and p.key else 0
    if ts >= 0.90:
        ln = max((len(w) for w in gsig), default=0)
        lp = max((len(w) for w in psig), default=0)
        if ln >= 5 and lp >= 5:
            return 0.88 if same_city else 0.83, "املای نزدیک"
    if p.fak and g.key:
        fk = fuzz.token_set_ratio(M.fa_key(g.key), p.fak) / 100
        if fk >= 0.90 and len(p.fak) >= 8:
            return 0.82, "املای نزدیک (فارسی)"
    return max(ts * 0.4, 0.0), "بدون شاهد"


def _lcs(a: str, b: str) -> str:
    """بلندترین زیررشتهٔ مشترک — برای رد کردن تطبیق‌های شبح‌وار."""
    if not a or not b:
        return ""
    best = ""
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > len(best):
                    best = a[i - cur[j]:i]
        prev = cur
    return best


@dataclass
class Pair:
    gid: str
    point_index: int
    score: float
    how: str


def match(points, groups: list[NocGroup]) -> list[Pair]:
    # نامزدها فقط از روی واژه‌های کلیدی مشترک ساخته می‌شوند (نه N×M کامل)
    idx_sig: dict[str, list[int]] = defaultdict(list)
    idx_key: dict[str, list[int]] = defaultdict(list)
    idx_flat: dict[str, list[int]] = defaultdict(list)
    idx_fak: dict[str, list[int]] = defaultdict(list)
    idx_code: dict[str, list[int]] = defaultdict(list)
    for gi, g in enumerate(groups):
        for w in g.sig:
            idx_sig[w].append(gi)
        if g.key:
            idx_key[g.key].append(gi)
        if g.flat:
            idx_flat[g.flat].append(gi)
        for c in g.cod:
            if len(c) >= 4:
                idx_code[c].append(gi)

    df: dict[str, int] = defaultdict(int)
    for p in points:
        for w in p.sig:
            df[w] += 1
    for g in groups:
        for w in g.sig:
            df[w] += 1

    cand: list[tuple[float, int, int, str]] = []
    for pi, p in enumerate(points):
        gi_set: set[int] = set()
        if p.key and p.key in idx_key:
            gi_set.update(idx_key[p.key])
        if p.flat and p.flat in idx_flat:
            gi_set.update(idx_flat[p.flat])
        for w in p.sig:
            gi_set.update(idx_sig.get(w, ()))
        for c in p.cod:
            if len(c) >= 4:
                gi_set.update(idx_code.get(c, ()))
        if not gi_set:
            continue
        best = (0.0, -1, "")
        for gi in gi_set:
            s, why = score(p, groups[gi], df)
            if s > best[0]:
                best = (s, gi, why)
        if best[1] >= 0 and best[0] >= TH_EDIT:
            cand.append((best[0], pi, best[1], best[2]))

    # NOC خودش یک نقطه را دو بار دارد (بلوک کددار + لیست قدیمی).
    # پس یک نقطه می‌تواند به چند گروه NOC وصل شود؛ ولی هر گروه فقط یک نقطه.
    cand.sort(key=lambda t: (-t[0], t[1]))
    used_g: set[int] = set()
    out: list[Pair] = []
    for s, pi, gi, why in cand:
        if gi in used_g:
            continue
        used_g.add(gi)
        out.append(Pair(groups[gi].gid, pi, s, why))

    # ── پاس دوم: باقی‌مانده‌ها با تشابه رشتهٔ کامل ──────────────────────
    #   ایندکس واژه‌ای وقتی هیچ واژهٔ مشترکی نیست کاندید نمی‌سازد، ولی
    #   «Mojtama Maskooni Morvarid» و «Mojtama Maskoni Morvarid» یک نقطه‌اند.
    used_p = {p.point_index for p in out}
    left_p = [i for i in range(len(points)) if i not in used_p]
    left_g = [gi for gi in range(len(groups)) if gi not in used_g]
    if left_p and left_g:
        from rapidfuzz import process as _proc
        gf = [re.sub(r"[^a-z0-9]", "", (groups[gi].flat or "").lower())
              for gi in left_g]
        for pi in left_p:
            p = points[pi]
            pf = re.sub(r"[^a-z0-9]", "", (p.flat or "").lower())
            if len(pf) < 8:
                continue
            cands: list[tuple[float, int]] = []
            for pos, _m in enumerate(
                    _proc.extract(pf, gf, scorer=fuzz.ratio, limit=5,
                                  score_cutoff=86.0) or []):
                pass
            for _m, score_raw, pos in (_proc.extract(
                    pf, gf, scorer=fuzz.ratio, limit=5, score_cutoff=86.0) or []):
                gi = left_g[pos]
                g = groups[gi]
                if g.gid in used_g:
                    continue
                if g.city and p.cityk and city_key(g.city) != p.cityk:
                    continue
                sc_ = float(score_raw) / 100.0
                # نواحی مشترک کافی: «Sahar» و «Ghaba» نباید هم‌ارز شوند
                L = _lcs(gf[pos], pf)
                if len(L) / max(len(pf), len(gf[pos])) < 0.42 or len(L) < 6:
                    continue
                cands.append((sc_, gi))
            if not cands:
                continue
            sc_, gi = max(cands)
            used_g.add(gi)
            used_p.add(pi)
            out.append(Pair(groups[gi].gid, pi, 0.92 if sc_ >= 0.94 else 0.88,
                            f"تشابه کل رشته ({sc_:.2f})"))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# منطقه — با سه شاهد، به‌ترتیب و با حق وتو
# ─────────────────────────────────────────────────────────────────────────────
SHEET_AREA = {"Sheet1": "Area 1", "Sheet2": "Area 2", "Sheet3": "Area 3",
              "Sheet4": "Area 4"}


def learn_city_area(noc: list[M.NocRow], points,
                    min_share: float = 0.6) -> dict[str, str]:
    """
    شهر → Area.

    شاهد ۱ (قوی): شیت NOC. هر چهار شیت خودشان منطقه‌اند:
        Sheet1: ۱۶۸ از ۲۰۴ ردیفِ شهر-دار → Area 1
        Sheet2: ۱۹۰ از ۲۰۲ → Area 2
        Sheet3: ۳۵ از ۶۷ → Area 3
        Sheet4: ۷۱ از ۱۰۱ → Area 4
      و هر ۹۱ شهر، یک شیت غالب (≥۶۰٪) دارد.

    شاهد ۲ (وتو): استان شهر از فایل ملاک. اگر با Area شیت نسازد،
      شهر به‌عنوان «مبهم» علامت می‌خورد و از شیت استفاده نمی‌شود.
      مثال: «نیشابور» در Sheet1 (Area 1) است ولی استانش خراسان رضوی است
      که Area 1 است — می‌سازد. «گرگان» در Sheet1 با استان گلستان → Area 1 ✔.
    """
    city2prov = {}
    for p in points:
        if p.cityk and p.province:
            city2prov.setdefault(p.cityk, p.province)

    votes: dict[str, Counter] = defaultdict(Counter)
    for n in noc:
        if n.city:
            votes[city_key(n.city)][SHEET_AREA.get(n.sheet, "")] += 1

    out: dict[str, str] = {}
    for c, v in votes.items():
        v.pop("", None)
        if not v:
            continue
        total = sum(v.values())
        area, n = v.most_common(1)[0]
        if n / total < min_share:
            continue
        prov = city2prov.get(c, "")
        if prov:
            prov_area = M.PROV_TO_AREA.get(prov, "")
            if prov_area and prov_area != area:
                continue        # وتو: داده‌ها با هم نمی‌سازند
        out[c] = area
    return out


def learn_region_area(noc: list[M.NocRow], city_area: dict[str, str],
                      min_share: float = 0.6) -> dict[str, str]:
    """کد A-xxx → Area، از ردیف‌هایی که هم کد دارند هم شهر."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for n in noc:
        if n.region_code and n.city:
            a = city_area.get(city_key(n.city))
            if a:
                votes[n.region_code][a] += 1
    out = {}
    for code, v in votes.items():
        total = sum(v.values())
        a, n = v.most_common(1)[0]
        if n / total >= min_share:
            out[code] = a
    return out


def point_area(p) -> str:
    """Area یک نقطهٔ ملاک — از استانش."""
    a = M.PROV_TO_AREA.get(p.province, "")
    if a:
        return a
    return "بدون منطقه"


def group_area(g: "NocGroup", city_area: dict[str, str],
               region_area: dict[str, str]) -> tuple[str, str]:
    """(Area, شاهد) برای یک گروه NOC — روی نمایندهٔ گروه."""
    a, ev = area_of_noc(g.primary, city_area, region_area)
    if a != "بدون منطقه":
        return a, ev
    # اگر نمایندهٔ گروه شهر نداشت، بقیهٔ ردیف‌های همان گروه را امتحان کن
    for r in g.rows:
        a, ev = area_of_noc(r, city_area, region_area)
        if a != "بدون منطقه":
            return a, ev
    return "بدون منطقه", "—"


def area_of_noc(n: M.NocRow, city_area: dict[str, str],
                region_area: dict[str, str]) -> tuple[str, str]:
    """(Area, شاهد) برای یک ردیف NOC."""
    if n.city:
        a = city_area.get(city_key(n.city), "")
        if a:
            return a, "شهر در نام"
    if n.region_code:
        a = region_area.get(n.region_code, "")
        if a:
            return a, "کد منطقه"
    a = SHEET_AREA.get(n.sheet, "")
    if a:
        return a, "شیت NOC"
    return "بدون منطقه", "—"
