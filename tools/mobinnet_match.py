#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تطبیق مبین‌نت: ملاک ↔ NOC
==========================

ساختار نام NOC:
    A-<کد منطقه>-<کد نقطه>-<نام>--<شهر>-<ATM|Cashless>

سه واقعیت که تطبیق را تعیین می‌کند (از داده در آمده):
  ۱) NOC واژه‌ها را به هم می‌چسباند:  AMLAK-FAIAZI ↔ Amlakfayazi
  ۲) NOC نام را کوتاه می‌کند:        Super-Market-Mahdi ↔ ...Super-Market-Mahdi
  ۳) NOC خودش تکرار دارد:            ۱۱۶۵ ردیف ↔ ۱۱۱۰ نقطهٔ یکتا

شواهد به‌ترتیب قدرت:
  کد نقطهٔ مشترک → نام یکسان → تشابه کل رشته → زیررشته →
  ≥۲ واژهٔ کلیدی → ۱ واژهٔ بلند + شهر → املای نزدیک →
  و در آخر یک پاس فازی روی باقی‌مانده‌ها با نگهبان LCS.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

import mobinnet_core as M

# واژه‌هایی که شاهد نیستند (نوع مکان / عمومی)
GENERIC = {
    "foroshgah", "foroshi", "forosh", "froshgah", "froshghah", "froshgahe",
    "foroshgahe", "foroshgahi", "mojtama", "mojtamae", "majmoue", "majmooe",
    "tejari", "adari", "maskoni", "lavazem", "yadaki", "yadak", "saray",
    "market", "markat", "markete", "super", "soper", "hayper", "hyper",
    "darmangah", "darman", "darmani", "clinic", "clinik", "pezeshki",
    "pezeshk", "pezeshkane", "sakhteman", "sakhtemane", "borj", "borje",
    "pasazh", "pasaj", "pasage", "pasazhe", "daftar", "daftare", "sherkat",
    "amlak", "moshaver", "khodro", "bazar", "bazarche", "tejarat", "omran",
    "abzar", "alat", "mive", "miveh", "nan", "kafe", "cafe", "restoran",
    "resturan", "resturant", "hotel", "moasese", "moaseseh", "markaz",
    "markaze", "sanaat", "sanat", "kala", "kalaye", "khanegi", "shobeh",
    "shobe", "branche", "branch", "office", "hq", "atm", "cashless",
    "maskan", "maskooni", "maskoni", "sepehr", "omid", "shahid", "ostan",
    "shahr", "shahrestan", "kh", "blvd", "blvar", "blvar", "vanak",
    "melal", "mellal", "mobinnet", "mw", "vpn", "radio", "internet",
    "metro", "terminal", "forodgah", "foroodgah", "payane", "payan",
    "istgah", "midan", "meydan", "khiaban", "khiabn", "jadeh", "jade",
}

# نوع مکان — برای تشخیص تناقض
PLACE_TYPES = [
    ("metro", {"metro"}),
    ("asnad", {"asnad", "daftarhome", "asnadrasmi"}),
    ("masjed", {"masjed"}),
    ("darmangah", {"darmangah", "clinic"}),
    ("foroshgah", {"foroshgah", "foroshi", "foroshghah", "foroushgah",
                   "forushgah", "froshgah", "market"}),
    ("restoran", {"restoran", "resturan", "cafe"}),
    ("hotel", {"hotel"}),
    ("pasazh", {"pasazh", "pasaj"}),
    ("mojtama", {"mojtama", "mojtamae"}),
    ("markaz", {"markaz"}),
    ("borj", {"borj"}),
    ("terminal", {"terminal", "forodgah"}),
    ("arayeshgah", {"arayeshgah", "pirayesh"}),
    ("daftar", {"daftar", "pishkhan"}),
]
_TYPE_OF: dict[str, str] = {}
for _n, _ws in PLACE_TYPES:
    for _w in _ws:
        _TYPE_OF[_w] = _n


# ─────────────────────────────────────────────────────────────────────────────
def tokens(s: str) -> list[str]:
    return [w for w in M.name_key(s).split() if w]


def signature(s: str) -> set[str]:
    """واژه‌های شاهد — بدون واژه‌های عمومی، فقط ≥۴ حرف."""
    return {w for w in tokens(s) if len(w) >= 4 and w not in GENERIC}


def codes(s: str) -> set[str]:
    return M.digits(s)


def place_types(text: str) -> set[str]:
    t = " " + M.name_key(text) + " "
    return {v for k, v in _TYPE_OF.items() if f" {k} " in t or (len(k) > 4 and k in t)}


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


# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Point:
    """یک نقطهٔ ملاک (از فایل فاز A)."""
    name: str
    fa: str = ""
    prov: str = ""
    city: str = ""
    wan: str = ""
    lan: str = ""
    kind: str = ""
    section: str = ""
    date: str = ""
    row: int = 0
    key: str = field(default="", init=False)
    flat: str = field(default="", init=False)
    fak: str = field(default="", init=False)
    sig: set = field(default_factory=set, init=False)
    cod: set = field(default_factory=set, init=False)
    cityk: str = field(default="", init=False)

    def __post_init__(self):
        self.key = M.name_key(self.name)
        self.flat = M.flat_key(self.name)
        self.fak = M.fa_key(self.fa)
        self.sig = signature(self.name)
        self.cod = codes(self.name)
        self.cityk = M.city_key(self.city)


@dataclass
class NocRow:
    sheet: str
    row: int
    raw: str
    body: str = ""
    city: str = ""
    area_code: str = ""
    kind: str = ""
    key: str = field(default="", init=False)
    flat: str = field(default="", init=False)
    sig: set = field(default_factory=set, init=False)
    cod: set = field(default_factory=set, init=False)

    def __post_init__(self):
        self.key = M.name_key(self.body)
        self.flat = M.flat_key(self.body)
        self.sig = signature(self.body)
        self.cod = codes(self.body)

    @property
    def area(self) -> str:
        return M.SHEET_AREA.get(self.sheet, "")


KIND_TAIL = re.compile(r"--\s*([A-Za-z][A-Za-z .\-]*?)\s*-\s*(ATM|Cashless|Cash\s*less)\s*$", re.I)
REG = re.compile(r"^A-(\d{3,4})-(\d+)-", re.I)
REG2 = re.compile(r"^A-(\d{3,4})-", re.I)
KIND_ONLY = re.compile(r"\s*-\s*(ATM|Cashless|Cash\s*less)\s*$", re.I)


def split_noc(raw: str) -> tuple[str, str, str, str]:
    """NOC raw → (بدنه، شهر، کد منطقه، نوع)"""
    h = M.norm(raw)
    city = kind = ""
    m = KIND_TAIL.search(h)
    if m:
        city, kind = m.group(1).strip(), m.group(2)
        h = h[:m.start()]
    else:
        m = KIND_ONLY.search(h)
        if m:
            kind = m.group(1)
            h = h[:m.start()]
    reg = ""
    m = REG.match(h)
    if m:
        reg = m.group(1)
        h = h[m.end():]
    else:
        m = REG2.match(h)
        if m:
            reg = m.group(1)
            h = h[m.end():]
    return h.strip(" -"), city, reg, kind


@dataclass
class NocGroup:
    gid: str
    rows: list[NocRow] = field(default_factory=list)
    body: str = ""
    city: str = ""
    kind: str = ""
    key: str = ""
    flat: str = ""
    sig: set = field(default_factory=set)
    cod: set = field(default_factory=set)

    @property
    def primary(self) -> NocRow:
        for r in self.rows:
            if r.area_code:
                return r
        return self.rows[0]

    @property
    def where(self) -> str:
        return " + ".join(f"{r.sheet}:{r.row}" for r in self.rows)


def group_noc(noc: list[NocRow]) -> list[NocGroup]:
    by: dict[str, NocGroup] = {}
    for n in noc:
        k = n.flat or n.raw
        g = by.get(k)
        if g is None:
            g = NocGroup(gid=k, body=n.body, city=n.city, kind=n.kind,
                         key=n.key, flat=n.flat,
                         sig=set(n.sig), cod=set(n.cod))
            by[k] = g
        g.rows.append(n)
        if n.city and not g.city:
            g.city = n.city
        g.sig |= n.sig
        g.cod |= n.cod
    return list(by.values())


# ─────────────────────────────────────────────────────────────────────────────
TH_ACCEPT = 0.90
TH_REVIEW = 0.78


def score(p: Point, g: NocGroup, df: dict[str, int] | None = None,
          df_cut: int = 8) -> tuple[float, str]:
    # ۱) کد نقطهٔ یکسان
    nc, pc = g.cod, p.cod
    if nc and pc and nc == pc:
        return 1.00, "کد نقطه یکسان"
    if nc and pc and (nc & pc) and not (nc ^ pc):
        return 1.00, "کد نقطه یکسان"
    # شمارهٔ کوتاه متفاوت ⇒ نقطهٔ دیگری است
    gn = [x for x in re.findall(r"\d+", g.body) if len(x) <= 3]
    pn = [x for x in re.findall(r"\d+", p.name) if len(x) <= 3]
    if gn and pn and set(gn) != set(pn):
        if re.sub(r"\d{1,3}", "#", g.key) == re.sub(r"\d{1,3}", "#", p.key):
            return 0.20, "شمارهٔ متفاوت"

    # ۲) نام یکسان
    if g.key and p.key and g.key == p.key:
        return 0.99, "نام لاتین یکسان"
    if g.flat and p.flat and g.flat == p.flat:
        return 0.98, "نام یکسان"
    if g.key and p.fak and M.fa_key(g.key) == p.fak and len(p.fak) >= 6:
        return 0.96, "نام فارسی یکسان"

    # تناقض نوع مکان
    gt, pt = place_types(g.body), place_types(p.name + " " + p.fa)
    conflict = bool(gt and pt and not (gt & pt))

    stop = {w for w, c in (df or {}).items() if c >= df_cut}
    gsig, psig = g.sig - stop, p.sig - stop
    inter = gsig & psig

    same_city = False
    if g.city:
        ck = M.city_key(g.city)
        if ck and (ck == p.cityk or ck in p.flat or ck in p.fak):
            same_city = True
    if not same_city and p.cityk and p.cityk in g.flat:
        same_city = True

    # ۳) زیررشته (نام کوتاه‌شده)
    if g.flat and p.flat and len(g.flat) >= 5:
        if g.flat in p.flat or p.flat in g.flat:
            return (0.92 if same_city else 0.89), "نام کوتاه‌شده (زیررشته)"

    # ۴) واژه‌های کلیدی
    if len(inter) >= 2:
        if conflict:
            return 0.55, "تناقض نوع مکان"
        return 0.95, "چند واژهٔ کلیدی مشترک"
    if len(inter) == 1:
        if conflict:
            return 0.50, "تناقض نوع مکان"
        w = next(iter(inter))
        if len(gsig - psig) >= 2 or len(psig - gsig) >= 2:
            return 0.35, "واژه‌های متناقض"
        # یک واژهٔ مشترک فقط وقتی شاهد است که هیچ واژهٔ شاخص متفاوتی نباشد.
        # «Supermarket bagheri» ↔ «SuperMarket-Yahya» یک نقطه نیستند،
        # «Etehadiye ... Froshesh» ↔ «Etehadiye-gajkaran» هم نه.
        diff = (gsig - psig) | (psig - gsig)
        if diff:
            return 0.40, "یک واژهٔ مشترک + نام شاخص متفاوت"
        if len(w) >= 7:
            return (0.90 if same_city else 0.86), "یک واژهٔ بلند مشترک"
        if len(w) >= 5:
            return (0.86 if same_city else 0.52), "یک واژهٔ ۵+ حرفی"
        return 0.30, "واژهٔ کوتاه"

    # ۵) تشابه کل رشته بدون علائم (NOC می‌چسباند)
    gf = re.sub(r"[^a-z0-9]", "", g.flat.lower())
    pf = re.sub(r"[^a-z0-9]", "", p.key.lower())
    if len(gf) >= 6 and len(pf) >= 6:
        r = fuzz.ratio(gf, pf) / 100
        if r >= 0.86 and (not g.city or not p.cityk or M.city_key(g.city) == p.cityk):
            return (0.93 if r >= 0.94 else 0.89), f"املای چسبیده ({r:.2f})"

    ts = fuzz.token_set_ratio(g.key, p.key) / 100 if g.key and p.key else 0
    if ts >= 0.90:
        if max((len(w) for w in gsig), default=0) >= 5 and \
           max((len(w) for w in psig), default=0) >= 5:
            return (0.88 if same_city else 0.83), "املای نزدیک"
    return max(ts * 0.4, 0.0), "بدون شاهد"


@dataclass
class Pair:
    gid: str
    point_index: int
    score: float
    how: str


def match(points: list[Point], groups: list[NocGroup]) -> list[Pair]:
    idx_sig: dict[str, list[int]] = defaultdict(list)
    idx_key: dict[str, list[int]] = defaultdict(list)
    idx_flat: dict[str, list[int]] = defaultdict(list)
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
        gis: set[int] = set()
        if p.key in idx_key:
            gis.update(idx_key[p.key])
        if p.flat in idx_flat:
            gis.update(idx_flat[p.flat])
        for w in p.sig:
            gis.update(idx_sig.get(w, ()))
        for c in p.cod:
            if len(c) >= 4:
                gis.update(idx_code.get(c, ()))
        if not gis:
            continue
        best = (0.0, -1, "")
        for gi in gis:
            s, why = score(p, groups[gi], df)
            if s > best[0]:
                best = (s, gi, why)
        if best[1] >= 0 and best[0] >= TH_REVIEW:
            cand.append((best[0], pi, best[1], best[2]))

    cand.sort(key=lambda t: (-t[0], t[1]))
    used_g: set[int] = set()
    out: list[Pair] = []
    for s, pi, gi, why in cand:
        if gi in used_g:
            continue
        used_g.add(gi)
        out.append(Pair(groups[gi].gid, pi, s, why))

    # ── پاس دوم: باقی‌مانده‌ها با تشابه رشتهٔ کامل ──────────────────────
    used_p = {p.point_index for p in out}
    left_p = [i for i in range(len(points)) if i not in used_p]
    left_g = [gi for gi in range(len(groups)) if gi not in used_g]
    if left_p and left_g:
        gf = [re.sub(r"[^a-z0-9]", "", (groups[gi].flat or "").lower())
              for gi in left_g]
        for pi in left_p:
            p = points[pi]
            pf = re.sub(r"[^a-z0-9]", "", p.flat.lower())
            if len(pf) < 8:
                continue
            best_c = (0.0, -1)
            for _m, sc_raw, pos in (process.extract(
                    pf, gf, scorer=fuzz.ratio, limit=5,
                    score_cutoff=86.0) or []):
                gi = left_g[pos]
                g = groups[gi]
                if gi in used_g:
                    continue
                if g.city and p.cityk and M.city_key(g.city) != p.cityk:
                    continue
                L = _lcs(gf[pos], pf)
                if len(L) < 6 or len(L) / max(len(pf), len(gf[pos])) < 0.42:
                    continue
                sc = float(sc_raw) / 100.0
                if sc > best_c[0]:
                    best_c = (sc, gi)
            if best_c[1] >= 0:
                used_g.add(best_c[1])
                used_p.add(pi)
                out.append(Pair(groups[best_c[1]].gid, pi,
                                0.92 if best_c[0] >= 0.94 else 0.88,
                                f"تشابه کل رشته ({best_c[0]:.2f})"))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Area
# ─────────────────────────────────────────────────────────────────────────────
def point_area(p: Point) -> str:
    a = M.area_of_prov(p.prov)
    return a or "بدون منطقه"


def learn_city_area(noc: list[NocRow], points: list[Point],
                    min_share: float = 0.60) -> dict[str, str]:
    """شهر → Area، با رأی‌گیری از نقطه‌های ملاک، وگرنه از شیت NOC."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for p in points:
        ck = p.cityk
        a = M.area_of_prov(p.prov)
        if ck and a:
            votes[ck][a] += 1
    sheet_votes: dict[str, Counter] = defaultdict(Counter)
    for n in noc:
        ck = M.city_key(n.city)
        if ck and n.area:
            sheet_votes[ck][n.area] += 1
    out: dict[str, str] = {}
    for ck, cnt in votes.items():
        a, n = cnt.most_common(1)[0]
        if n / sum(cnt.values()) >= min_share:
            out[ck] = a
    for ck, cnt in sheet_votes.items():
        if ck not in out:
            out[ck] = cnt.most_common(1)[0][0]
    return out


def noc_area(g: NocGroup, city_area: dict[str, str]) -> tuple[str, str]:
    ck = M.city_key(g.city)
    if ck and ck in city_area:
        return city_area[ck], "شهر"
    if g.primary.area:
        return g.primary.area, "شیت NOC"
    return "بدون منطقه", "—"
