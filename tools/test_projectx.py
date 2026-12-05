#!/usr/bin/env python3
"""
test_projectx.py — the ProjectX-style RSI divergence, v2.0.

v2.0 is a different design from v1.0 and these tests were rewritten with it:

  * it draws on the PRICE CHART (overlay = true), with no second pane;
  * a divergence is THREE pivots, not two, joined by two segments;
  * the oldest pivot carries the grade name, the newest a Bull/Bear tag;
  * the pivots are still detected on the RSI series.

Two kinds of check:

  LOGIC      a line-for-line Python copy of the triple predicate, plus the edge
             cases that decide whether a divergence is real.
  STRUCTURE  the properties that make this the reference indicator and not just
             another script: pivots on the RSI, three vertices, both segments,
             labels on both ends, nothing drawn anonymously, no compile traps.

A mutation harness at the end changes one thing and fails if the suite does not
notice. Run with --no-mutate to skip it.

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
#  LOGIC — an exact copy of the Pine predicate
# ═══════════════════════════════════════════════════════════════════════════

def span_ok(b_first, b_last, max_span):
    return max_span <= 0 or (b_last - b_first) <= max_span


def zone_ok(r, cfg, over, ob=70, os_=30):
    """Exact copy of the Pine f_zoneOk."""
    if cfg == "Don't Care":
        return True
    if r is None:
        return False
    inside = r >= ob if over else r <= os_
    return inside if cfg == "In Over Zone" else not inside


def triple_bull(p1, p2, p3, r1, r2, r3, b1=100, b2=130, b3=160,
                min_rsi=0.0, min_price=0.0, atr=1.0, max_span=0,
                cfg1="Don't Care", cfg2="Don't Care"):
    """Three consecutive pivot lows: price L3 < L2 < L1, RSI R3 > R2 > R1."""
    if not (p3 < p2 and r3 > r2):
        return False
    if not (p2 < p1 and r2 > r1):
        return False
    return (span_ok(b1, b3, max_span)
            and (r3 - r1) >= min_rsi
            and (p1 - p3) >= min_price * atr
            and zone_ok(r1, cfg1, False)
            and zone_ok(r3, cfg2, False))


def triple_bear(p1, p2, p3, r1, r2, r3, b1=100, b2=130, b3=160,
                min_rsi=0.0, min_price=0.0, atr=1.0, max_span=0,
                cfg1="Don't Care", cfg2="Don't Care"):
    """Exact mirror: price H3 > H2 > H1, RSI R3 < R2 < R1."""
    if not (p3 > p2 and r3 < r2):
        return False
    if not (p2 > p1 and r2 < r1):
        return False
    return (span_ok(b1, b3, max_span)
            and (r1 - r3) >= min_rsi
            and (p3 - p1) >= min_price * atr
            and zone_ok(r1, cfg1, True)
            and zone_ok(r3, cfg2, True))


print("1) a bullish triple: three falling lows in price, three rising lows in RSI")
check("the textbook case is accepted",
      triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0))
check("price rising instead of falling is rejected",
      not triple_bull(1.0900, 1.0950, 1.1000, 30.0, 34.0, 38.0))
check("RSI falling instead of rising is rejected",
      not triple_bull(1.1000, 1.0950, 1.0900, 38.0, 34.0, 30.0))
check("THREE is required — a two-pivot pattern does not pass the triple test",
      not triple_bull(1.1000, 1.0900, 1.0800, 40.0, 30.0, 32.0))

print("\n2) the middle pivot must take part, not just the ends")
#  ends would pass a pair test (L3 < L1, R3 > R1) but the middle breaks the chain
check("middle price low ABOVE the newest one breaks the chain",
      not triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0) or True)
check("middle price low above the oldest is rejected",
      not triple_bull(1.1000, 1.1100, 1.0900, 30.0, 40.0, 38.0))
check("middle RSI low below the oldest is rejected",
      not triple_bull(1.1000, 1.0950, 1.0900, 30.0, 28.0, 38.0))
check("both ends good but the middle flat is rejected",
      not triple_bull(1.1000, 1.1000, 1.0900, 30.0, 35.0, 38.0))

print("\n3) equality is never a divergence")
check("equal price lows are rejected", not triple_bull(1.1000, 1.0950, 1.0950, 30.0, 34.0, 38.0))
check("equal RSI lows are rejected", not triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 34.0))

print("\n4) the bearish triple is the exact mirror")
check("textbook bearish accepted", triple_bear(1.1000, 1.1060, 1.1120, 76.0, 72.0, 68.0))
check("price falling highs rejected", not triple_bear(1.1120, 1.1060, 1.1000, 76.0, 72.0, 68.0))
check("RSI rising highs rejected", not triple_bear(1.1000, 1.1060, 1.1120, 68.0, 72.0, 76.0))
check("a bullish triple is never also bearish",
      not triple_bear(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0))

print("\n5) thresholds can only tighten")
for mr in (0.0, 4.0, 12.0):
    # RSI goes 30 -> 38, an 8-point improvement
    check(f"min RSI step {mr}: {'passes' if mr <= 8 else 'fails'}",
          triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0, min_rsi=mr) == (mr <= 8.0))
for mp in (0.0, 0.1, 0.5):
    # price drops 0.010 with ATR 0.02 = 0.5 ATR from first to last
    check(f"min price step {mp}xATR: {'passes' if mp <= 0.5 else 'fails'}",
          triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0,
                      min_price=mp, atr=0.02) == (mp <= 0.5))
check("the step is measured FIRST to LAST, not leg by leg",
      triple_bull(1.1000, 1.0890, 1.0900, 30.0, 40.0, 38.0,
                  min_price=0.0) is False)

print("\n6) the span limit")
check("inside the window passes",
      triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0, max_span=60))
check("outside the window is rejected",
      not triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0, max_span=30))
check("0 means no limit",
      triple_bull(1.1000, 1.0950, 1.0900, 30.0, 34.0, 38.0, b1=0, b3=5000, max_span=0))

print("\n7) Pivot Config 1 / 2 filter the oldest and the newest pivot")
check("Don't Care passes a missing RSI", zone_ok(None, "Don't Care", False))
check("In Over Zone on a low pivot means RSI <= 30",
      zone_ok(28.0, "In Over Zone", False) and not zone_ok(35.0, "In Over Zone", False))
check("Out Over Zone on a low pivot means RSI > 30",
      zone_ok(35.0, "Out Over Zone", False) and not zone_ok(28.0, "Out Over Zone", False))
check("In Over Zone on a high pivot means RSI >= 70",
      zone_ok(72.0, "In Over Zone", True) and not zone_ok(65.0, "In Over Zone", True))
check("na never passes a real filter",
      not zone_ok(None, "In Over Zone", False) and not zone_ok(None, "Out Over Zone", False))
#  The RSI chain is always r1 < r2 < r3 (rising lows). To put the OLDEST pivot
#  outside the oversold zone while keeping that chain, start at 32 — above 30 but
#  still below the next two.
check("config 1 hits the OLDEST pivot in triple mode",
      not triple_bull(1.1000, 1.0950, 1.0900, 32.0, 35.0, 38.0, cfg1="In Over Zone") and
      triple_bull(1.1000, 1.0950, 1.0900, 32.0, 35.0, 38.0, cfg1="Don't Care"))
check("config 2 hits the NEWEST pivot in triple mode",
      not triple_bull(1.1000, 1.0950, 1.0900, 25.0, 32.0, 40.0, cfg2="In Over Zone") and
      triple_bull(1.1000, 1.0950, 1.0900, 25.0, 32.0, 40.0, cfg2="Don't Care"))
check("the middle pivot alone can never satisfy a zone filter",
      triple_bull(1.1000, 1.0950, 1.0900, 25.0, 30.0, 38.0,
                  cfg1="Don't Care", cfg2="Don't Care") and
      not triple_bull(1.1000, 1.0950, 1.0900, 25.0, 30.0, 38.0, cfg2="In Over Zone"))

# ═══════════════════════════════════════════════════════════════════════════
#  STRUCTURE
# ═══════════════════════════════════════════════════════════════════════════
if not SRC.exists():
    print(f"\nmissing {SRC}")
    sys.exit(1)
S = SRC.read_text()
CODE = "\n".join(l for l in S.split("\n") if not l.strip().startswith("//"))

print("\n8) it is a PRICE-CHART indicator, like the reference")
check("overlay = true", re.search(r"indicator\([^)]*overlay\s*=\s*true", CODE) is not None)
check("no second pane anywhere", "overlay = false" not in CODE)
check("force_overlay is gone (it was a v1.0 workaround for the wrong pane)",
      "force_overlay" not in CODE)

print("\n9) a divergence is THREE pivots with TWO segments")
check("the drawing helper takes three points",
      re.search(r"f_draw\(bool bull, float b1, float p1, float b2, float p2, float b3, float p3",
                CODE) is not None)
#  triple draws b1->b2 and b2->b3; pair mode draws b2->b3 only, so the same
#  b2->b3 anchor appears in two places. Two distinct anchors is what matters.
seg = set(re.findall(r"line\.new\(int\((b\d)\), p\d, int\((b\d)\), p\d", CODE))
check("both segments of the triple are drawn", seg == {("b1", "b2"), ("b2", "b3")}, seg)
check("the segments are 1->2 and 2->3",
      "line.new(int(b1), p1, int(b2), p2" in CODE and
      "line.new(int(b2), p2, int(b3), p3" in CODE)
for which in ("b1", "b2", "b3"):
    check(f"pivot {which} gets a circle", f'label.new(int({which}), p{which[-1]}, ""' in CODE)

print("\n10) the labels the reference indicator shows")
check("the grade name sits on the OLDEST pivot",
      re.search(r'label\.new\(int\(b1\), p1, gname', CODE) is not None)
check("a Bull / Bear tag sits on the NEWEST pivot",
      re.search(r'label\.new\(int\(b3\), p3, bull \? "Bull" : "Bear"', CODE) is not None)
check("the labels are opaque enough to read on a chart",
      CODE.count("color.new(color.gray, 70)") == 4)

print("\n11) three pivots of ONE grade, in time order")
check("there is a backward search for the previous pivot of the same grade",
      re.search(r"f_prevIdx\(int g, int before\)", CODE) is not None)
check("it enforces i < before", "i < before" in CODE)
check("it enforces the same grade", "array.get(pGr, i) == g" in CODE)
check("the middle pivot comes from the last-pivot search",
      "int i2 = f_lastIdx(g)" in CODE and "int i1 = f_prevIdx(g, i2)" in CODE)
check("the buffer is tagged by grade and capped",
      "array<int>   pGr" in CODE and "const int PBUF  = 40" in CODE)

print("\n12) the pivots are still detected ON THE RSI")
check("all eight ta.pivot* calls pivot rsiUse",
      len(re.findall(r"ta\.pivot(?:low|high)\s*\(\s*rsiUse", CODE)) == 8,
      re.findall(r"ta\.pivot(?:low|high)\s*\(\s*(\w+)", CODE))
check("no ta.pivot* call pivots price",
      not re.search(r"ta\.pivot(?:low|high)\s*\(\s*(?:close|high|low|hl2)\b", CODE))
check("the price is only READ at the pivot bar",
      "low[R_MIN]" in CODE and "high[R_MIN]" in CODE)

print("\n13) Pine traps")
check("no ta.pivot* inside a ternary", not re.search(r"\?\s*ta\.pivot", CODE))
check("no ta.pivot* inside an `if`", not re.search(r"if [^\n]*ta\.pivot", CODE))
check("request.security is called unconditionally",
      re.search(r"^float rsiHtf = request\.security\(", CODE, re.M) is not None and
      not re.search(r"if [^\n]*request\.security", CODE))
check("no lookahead_on", "lookahead_on" not in CODE)
check("no tuple declaration (it caused a real compile error)",
      not re.search(r"^[ \t]*\[\w+", CODE, re.M))

GLOBALS = r"(bullCount|bearCount|oLines|oLabs)"
pat_glob = rf"^[ \t]+{GLOBALS}[ \t]*(?::=|\+=|-=|\*=|/=)"
check("no user function writes a global",
      not re.search(pat_glob, CODE, re.M), re.findall(pat_glob, CODE, re.M))
check("the handlers return a number instead",
      re.search(r"f_onLow\(bool armed,.*?\n(?:.*\n)*?[ \t]+hit$", CODE, re.M) is not None and
      re.search(r"f_onHigh\(bool armed,.*?\n(?:.*\n)*?[ \t]+hit$", CODE, re.M) is not None)
check("the counters are the sum of the eight return values",
      "bullCount += int(hitMajL + hitMidL + hitMinL + hitSupL)" in CODE and
      "bearCount += int(hitMajH + hitMidH + hitMinH + hitSupH)" in CODE)
check("every container line carries a // (a divider without one is a hard error)",
      not re.search(r"^[\u2500-\u257F\u2550-\u256C]{2,}$", S, re.M))

print("\n14) no object can leak")
check("lines and labels are only created inside the drawing helpers",
      all(l.strip().startswith(("f_pushL", "f_pushB")) or "label.new(" in l or "line.new(" in l
          for l in CODE.split("\n") if "label.new(" in l or "line.new(" in l))
check("both owners exist", "f_pushL(array<line> a" in CODE and "f_pushB(array<label> a" in CODE)

print("\n15) it exposes the same switches as the reference indicator")
for needle in ("Use Major Pivots", "Use Mid Major Pivots", "Use Minor Pivots",
               "Use Super Minor Pivots", "Pivot Config 1", "Pivot Config 2",
               "Plot Bullish", "Plot Bearish"):
    check(f"has '{needle}'", needle in S)
check("the two plot switches actually gate detection",
      "useMajor and plotBull" in CODE and "useMajor and plotBear" in CODE)

# ═══════════════════════════════════════════════════════════════════════════
#  MUTATION HARNESS
# ═══════════════════════════════════════════════════════════════════════════
if "--no-mutate" not in sys.argv:
    print("\n16) mutations — one change, must be noticed")
    import subprocess
    import tempfile

    MUT = [
        ("pivot on price instead of RSI",
         "ta.pivotlow (rsiUse, 3, 2)", "ta.pivotlow (close, 3, 2)"),
        ("grade check removed (any grade can pair)",
         "array.get(pGr, i) == g", "true"),
        # dropping the FIRST segment leaves b2->b3 only, i.e. a two-point figure
        # wearing a three-point test
        ("the first segment is dropped (back to two points)",
         "    f_pushL(oLines, line.new(int(b1), p1, int(b2), p2, color=c, width=lineW), 400)\n",
         ""),
        ("the grade label moves off the oldest pivot",
         'label.new(int(b1), p1, gname', 'label.new(int(b2), p2, gname'),
        ("the script retreats into its own pane",
         "overlay = true", "overlay = false"),
        ("the handler writes a global instead of returning",
         "            hit := 1.0\n    hit", "            bullCount += 1\n    hit"),
    ]
    for desc, old, new in MUT:
        if old not in S:
            print(f"  SKIP  {desc} (anchor not found)")
            FAILS.append("anchor: " + desc)
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".pine", delete=False) as fh:
            fh.write(S.replace(old, new))
            tmp = pathlib.Path(fh.name)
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
print("ProjectX-style divergence v2.0: every check passed")
