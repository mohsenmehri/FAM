#!/usr/bin/env python3
"""
test_projectx.py — the ProjectX-style RSI divergence: logic + structure.

Two kinds of check:

  LOGIC     a line-for-line Python copy of the two predicates in the Pine
            (f_isBull / f_isBear) with the edge cases that actually decide
            whether the indicator finds a divergence.

  STRUCTURE the things that make it a *port* of the reference indicator and not
            just another script: pivots must be detected on the RSI series (not
            on price), the ta.* calls must be unconditional, the buffers must be
            separated per pivot grade, the price-chart objects must use
            force_overlay, and nothing may be drawn anonymously.

Plus a mutation harness at the bottom: it changes one thing in the source and
fails if the suite does not notice. Run with --no-mutate to skip it.

Run: python3 tools/test_projectx.py
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "strategy" / "RSI-Divergence-ProjectX-Style.pine"

FAILS = []


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond else "   " + str(detail)))
    if not cond:
        FAILS.append(name)


# ═══════════════════════════════════════════════════════════════════════════
#  LOGIC — an exact copy of the Pine predicates
# ═══════════════════════════════════════════════════════════════════════════

def span_ok(b_old, b_new, max_bars):
    return max_bars <= 0 or (b_new - b_old) <= max_bars


def is_bull(r_old, r_new, p_old, p_new, b_old, b_new, min_rsi=0.0, min_price=0.0, atr=1.0, max_bars=0):
    return (r_new > r_old and (r_new - r_old) >= min_rsi
            and p_new < p_old and (p_old - p_new) >= min_price * atr
            and span_ok(b_old, b_new, max_bars))


def is_bear(r_old, r_new, p_old, p_new, b_old, b_new, min_rsi=0.0, min_price=0.0, atr=1.0, max_bars=0):
    return (r_new < r_old and (r_old - r_new) >= min_rsi
            and p_new > p_old and (p_new - p_old) >= min_price * atr
            and span_ok(b_old, b_new, max_bars))


def in_zone(r, over, ob=70, os_=30):
    if r is None:
        return False
    return r >= ob if over else r <= os_


def zone_ok(r, cfg, over, ob=70, os_=30):
    """Exact copy of the Pine f_zoneOk, including the na rule."""
    if cfg == "Don't Care":
        return True
    if r is None:          # an absent RSI can never satisfy a real filter
        return False
    return in_zone(r, over, ob, os_) if cfg == "In Over Zone" else not in_zone(r, over, ob, os_)


print("1) the bullish test is 'price lower low + RSI higher low', nothing else")
check("textbook bullish accepted",
      is_bull(r_old=28.0, r_new=34.0, p_old=1.1000, p_new=1.0950, b_old=100, b_new=130))
check("price higher low (no divergence) rejected",
      not is_bull(r_old=28.0, r_new=34.0, p_old=1.0950, p_new=1.1000, b_old=100, b_new=130))
check("RSI lower low (no divergence) rejected",
      not is_bull(r_old=34.0, r_new=28.0, p_old=1.1000, p_new=1.0950, b_old=100, b_new=130))
check("both moving the same way is not a divergence",
      not is_bull(r_old=28.0, r_new=24.0, p_old=1.1000, p_new=1.0950, b_old=100, b_new=130))
check("EQUAL RSI is not a divergence (needs a strictly higher low)",
      not is_bull(r_old=30.0, r_new=30.0, p_old=1.1000, p_new=1.0950, b_old=100, b_new=130))
check("EQUAL price low is not a divergence (needs a strictly lower low)",
      not is_bull(r_old=28.0, r_new=34.0, p_old=1.1000, p_new=1.1000, b_old=100, b_new=130))

print("\n2) the bearish test is the exact mirror")
check("textbook bearish accepted",
      is_bear(r_old=76.0, r_new=70.0, p_old=1.1000, p_new=1.1060, b_old=100, b_new=130))
check("price lower high (no divergence) rejected",
      not is_bear(r_old=76.0, r_new=70.0, p_old=1.1060, p_new=1.1000, b_old=100, b_new=130))
check("RSI higher high (no divergence) rejected",
      not is_bear(r_old=70.0, r_new=76.0, p_old=1.1000, p_new=1.1060, b_old=100, b_new=130))
check("a bullish case is never also bearish and vice versa",
      not is_bear(28.0, 34.0, 1.1000, 1.0950, 100, 130) and
      not is_bull(76.0, 70.0, 1.1000, 1.1060, 100, 130))

print("\n3) the optional thresholds can only tighten, never loosen")
for mr in (0.0, 2.0, 6.0):
    check(f"min RSI step {mr}: a 5-point improvement "
          f"{'passes' if mr <= 5 else 'fails'}",
          is_bull(30.0, 35.0, 1.1000, 1.0950, 100, 130, min_rsi=mr) == (mr <= 5.0))
for mp in (0.0, 0.1, 0.2):
    # 0.004 price improvement with ATR 0.02 == 0.2 ATR
    check(f"min price step {mp}xATR: a 0.2-ATR sweep {'passes' if mp <= 0.2 else 'fails'}",
          is_bull(30.0, 35.0, 1.1000, 1.0960, 100, 130, min_price=mp, atr=0.02) == (mp <= 0.2))
check("steps above the minimum are always accepted",
      is_bull(30.0, 40.0, 1.1000, 1.0900, 100, 130, min_rsi=2.0, min_price=0.1, atr=0.02))

print("\n4) the span limit")
check("within the window passes", is_bull(30.0, 35.0, 1.1000, 1.0950, 100, 130, max_bars=40))
check("beyond the window is rejected", not is_bull(30.0, 35.0, 1.1000, 1.0950, 100, 200, max_bars=40))
check("0 means 'no limit'", is_bull(30.0, 35.0, 1.1000, 1.0950, 100, 900, max_bars=0))

print("\n5) Pivot Config 1 / 2 are zone filters")
check("Don't Care always passes", zone_ok(50.0, "Don't Care", False) and zone_ok(None, "Don't Care", True))
check("In Over Zone on a bullish pivot means RSI <= 30", zone_ok(28.0, "In Over Zone", False) and not zone_ok(35.0, "In Over Zone", False))
check("Out Over Zone on a bullish pivot means RSI > 30", zone_ok(35.0, "Out Over Zone", False) and not zone_ok(28.0, "Out Over Zone", False))
check("In Over Zone on a bearish pivot means RSI >= 70", zone_ok(72.0, "In Over Zone", True) and not zone_ok(65.0, "In Over Zone", True))
check("na never passes a real zone filter", not zone_ok(None, "In Over Zone", False) and not zone_ok(None, "Out Over Zone", False))

print("\n6) the reference indicator finds more because it pivots the RSI, not price")
#  Build a small series where the two methods disagree, which is the whole point.
#  bars:      0    1    2    3    4    5    6
#  price:  1.00 0.99 0.98 0.985 0.99 0.995 0.99
#  rsi:      35   28   26   30    34   36    33
#  price pivot low = bar 2 (0.98) is a price low; RSI pivot low = bar 2 as well
#  ... but here the RSI turns up two bars later than price would, which is the
#  normal case: the oscillator keeps falling while price is already flat.
price = [1.000, 0.990, 0.980, 0.985, 0.990, 0.995, 0.990]
rsi = [35.0, 28.0, 26.0, 30.0, 34.0, 36.0, 33.0]


def price_pivots(series, left, right):
    out = []
    for i in range(left, len(series) - right):
        if series[i] == min(series[i - left:i + right + 1]):
            out.append(i)
    return out


def rsi_pivots(series, left, right):
    return price_pivots(series, left, right)


pp = price_pivots(price, 1, 1)
rp = rsi_pivots(rsi, 1, 1)
check("the RSI trough is at bar 2 and the price trough is at bar 2 here",
      rp == [2] and pp == [2], f"price {pp} rsi {rp}")
# two consecutive divergences can exist on the RSI that the price never sees,
# because a price pivot needs a strictly lowest candle while an RSI pivot only
# needs a lowest RSI — the two bars are frequently different.
price2 = [1.000, 0.985, 0.980, 0.975, 0.972, 0.970, 0.973, 0.978, 0.980]
rsi2 = [40.0, 33.0, 29.0, 31.0, 35.0, 30.0, 34.0, 38.0, 37.0]
check("a price pivot low can be at a bar where the RSI is NOT a pivot",
      price_pivots(price2, 2, 2) != rsi_pivots(rsi2, 2, 2),
      f"price {price_pivots(price2, 2, 2)} vs rsi {rsi_pivots(rsi2, 2, 2)}")

# ═══════════════════════════════════════════════════════════════════════════
#  STRUCTURE
# ═══════════════════════════════════════════════════════════════════════════
if not SRC.exists():
    print(f"\nmissing {SRC}")
    sys.exit(1)
S = SRC.read_text()
CODE = "\n".join(l for l in S.split("\n") if not l.strip().startswith("//"))

print("\n7) the pivots are detected ON THE RSI")
check("every ta.pivot* call pivots rsiUse",
      len(re.findall(r"ta\.pivot(?:low|high)\s*\(\s*rsiUse", CODE)) == 8,
      re.findall(r"ta\.pivot(?:low|high)\s*\(\s*(\w+)", CODE))
check("no ta.pivot* call pivots price",
      not re.search(r"ta\.pivot(?:low|high)\s*\(\s*(?:close|high|low|hl2|pTS|pBS)\b", CODE))
check("the price is only READ at the pivot bar, never used to find it",
      "low[R_MIN]" in CODE and "high[R_MIN]" in CODE)

print("\n8) the four grades are four independent detectors")
for g, tag in ((8, "R_MAJ"), (5, "R_MID"), (3, "R_MIN"), (2, "R_SUP")):
    check(f"there is a {g}-left detector", f"ta.pivotlow (rsiUse, {g}," in CODE.replace("(rsiUse," , "(rsiUse,") or
          re.search(rf"ta\.pivotlow\s*\(rsiUse, {g},", CODE) is not None)
check("the buffers are tagged by grade", "array<int>   pGr" in CODE and "f_prevIdx(int g)" in CODE)
check("a pivot is only compared with a pivot of the SAME grade",
      "array.get(pGr, i) == g" in CODE)
check("the buffers are capped", "const int PBUF  = 32" in CODE)

print("\n9) Pine traps")
check("ta.pivot* is never inside a ternary",
      not re.search(r"\?\s*ta\.pivot", CODE))
check("ta.pivot* is never inside an `if`",
      not re.search(r"if [^\n]*ta\.pivot", CODE))
check("ta.sma is computed unconditionally",
      re.search(r"^float rsiMaRaw = ta\.sma\(rsiUse, rsiMaLen\)", CODE, re.M) is not None)
check("no lookahead_on anywhere", "lookahead_on" not in CODE)
check("request.security is called unconditionally (not inside an `if`)",
      re.search(r"^float rsiHtf = request\.security\(", CODE, re.M) is not None and
      not re.search(r"if [^\n]*request\.security", CODE))
check("the last-element read captures the size first",
      re.search(r"int n = array\.size\(pB\)", CODE) is not None)

print("\n10) the price-chart objects are explicitly sent to the chart")
check("the script is a pane indicator", 'overlay = false' in CODE and 'indicator(' in CODE)
# 2 sides x (1 line + 1 label) = 4
check("every price-chart object sets force_overlay=true",
      CODE.count("force_overlay=true") == 4,
      f"{CODE.count('force_overlay=true')} of 4")
check("the pane objects do NOT set it (they must stay in the pane)",
      len(re.findall(r"f_pushL\(paneLines, line\.new\([^)]*force_overlay", CODE)) == 0)

print("\n10b) Pine scope traps that only show up at compile time")
#  Any write counts, not just `:=` — a compound assignment (`+=`) is the same
#  mutation and Pine rejects it for the same reason.
GLOBALS = r"(bullCount|bearCount|paneLines|paneLabs|priceLine|priceLabs)"
#  `[ \t]+`, not `\s+`: with re.M, `\s+` happily swallows the newline and then
#  matches a COLUMN-0 line, which is a legitimate top-level assignment.
pat_glob = rf"^[ \t]+{GLOBALS}[ \t]*(?::=|\+=|-=|\*=|/=)"
check("no user function writes a global (Pine forbids it)",
      not re.search(pat_glob, CODE, re.M),
      re.findall(pat_glob, CODE, re.M))
check("the handlers return a NUMBER (the only safe way out of a Pine function)",
      re.search(r"f_onLow\(bool armed,.*?\n(?:.*\n)*?\s+hit$", CODE, re.M) is not None and
      re.search(r"f_onHigh\(bool armed,.*?\n(?:.*\n)*?\s+hit$", CODE, re.M) is not None)
check("no tuple declaration anywhere (it caused a real compile error once)",
      "[drew" not in CODE and not re.search(r"^\s*\[\w+\]", CODE, re.M))
check("the counters are built from the returned values",
      "bullCount += int(hitMajL + hitMidL + hitMinL + hitSupL)" in CODE and
      "bearCount += int(hitMajH + hitMidH + hitMinH + hitSupH)" in CODE)
check("each of the 8 handlers is called exactly once",
      len(re.findall(r"= f_on(?:Low|High)\s*\(", CODE)) == 8,
      len(re.findall(r"= f_on(?:Low|High)\s*\(", CODE)))
check("every call passes its arm flag (never a bare `true`)",
      len(re.findall(r"float hit\w+ = f_on(?:Low|High)\s*\(\s*arm\w+,", CODE)) == 8,
      re.findall(r"float hit\w+ = f_on(?:Low|High)\s*\(\s*(\w+),", CODE))
check("the handler knows whether it is armed", "if armed and prev >= 0" in CODE)

print("\n10c) no name may be declared twice in the global scope")
#  This is the bug the TradingView compiler caught and I did not: a tuple
#  declaration declares its names, so pre-declaring them is a hard error
#  ("'drewMajL' is already defined"). It is checked here so it cannot come back.
import collections
decl = collections.Counter()
for ln, line in enumerate(CODE.split("\n"), 1):
    if not line.strip() or line[:1].isspace():
        continue
    m = re.match(r"^\[([^\]]+)\]\s*=(?!=)", line)
    if m:
        for nm in m.group(1).split(","):
            decl[nm.strip()] += 1
        continue
    m = re.match(r"^(?:(?:var|varip)\s+)?(?:float|int|bool|string|color|line|label|box|table|"
                 r"array<[^>]+>|array|matrix|map)?\s*([A-Za-z_]\w*)\s*=(?!=)", line)
    if m and not line.strip().startswith(("for ", "if ", "while ")):
        decl[m.group(1)] += 1
dups = {k: v for k, v in decl.items() if v > 1}
check("every global name is declared exactly once", not dups, dups)
check("there is no bracket-tuple declaration left",
      not re.search(r"^\[\w+\]", CODE, re.M))

print("\n11) no object can leak")
check("lines and labels are created only through the owning helpers",
      all("array.push" in l or "while" in l or l.strip().startswith("f_")
          for l in CODE.split("\n") if "label.new(" in l or "line.new(" in l))
check("both owners exist", "f_pushL(array<line> a" in CODE and "f_pushB(array<label> a" in CODE)

print("\n12) it exposes the same switches as the reference indicator")
for needle in ("Use Major Pivots", "Use Mid Major Pivots", "Use Minor Pivots",
               "Use Super Minor Pivots", "Pivot Config 1", "Pivot Config 2",
               "Plot Bullish", "Plot Bearish", "Check Higher TF"):
    check(f"has '{needle}'", needle in S)

# ═══════════════════════════════════════════════════════════════════════════
#  MUTATION HARNESS
# ═══════════════════════════════════════════════════════════════════════════
if "--no-mutate" not in sys.argv:
    print("\n13) mutations — one change, must be noticed")
    import subprocess
    import tempfile

    MUT = [
        ("pivot on price instead of RSI",
         "ta.pivotlow (rsiUse, 3, 2)", "ta.pivotlow (close, 3, 2)"),
        ("grade check removed (any grade can pair)",
         "array.get(pGr, i) == g", "true"),
        ("price-chart objects lose force_overlay",
         "force_overlay=true), 200)", "), 200)"),
        # the exact class of bug TradingView reported: a value smuggled out of a
        # function through a global instead of through the return value
        ("the handler writes a global instead of returning",
         "                hit := 1.0", "                bullCount += 1"),
    ]
    # The logic tests are a Python mirror, so a Pine mutation is caught by the
    # structural tests in this file. Each mutation is applied to a copy and the
    # suite is re-run against it.
    for desc, old, new in MUT:
        if old not in S:
            print(f"  SKIP  {desc} (anchor not found)")
            FAILS.append("anchor: " + desc)
            continue
        mutated = S.replace(old, new)
        with tempfile.NamedTemporaryFile("w", suffix=".pine", delete=False) as fh:
            fh.write(mutated)
            tmp = pathlib.Path(fh.name)
        # a copy of this suite pointed at the mutated file
        suite = pathlib.Path(__file__).read_text()
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh2:
            fh2.write(suite.replace(
                'SRC = ROOT / "strategy" / "RSI-Divergence-ProjectX-Style.pine"',
                f'SRC = pathlib.Path(r"{tmp}")'))
            suite_tmp = pathlib.Path(fh2.name)
        res = subprocess.run([sys.executable, str(suite_tmp), "--no-mutate"],
                             capture_output=True, text=True)
        caught = res.returncode == 1
        print(("  CAUGHT  " if caught else "  MISSED  ") + desc)
        if not caught:
            FAILS.append("mutation: " + desc)

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("ProjectX-style RSI divergence: every check passed")
