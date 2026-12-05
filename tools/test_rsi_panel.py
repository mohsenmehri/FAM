#!/usr/bin/env python3
"""
test_rsi_panel.py — the v4.0 panel is measured, not assumed.

What went wrong before: the tests re-implemented the rule in Python and agreed
with themselves, while TradingView drew nothing. So each check below either
(a) reads a real line out of the .pine file, or (b) asserts a behaviour on the
exact rule text that ships.

Run: python3 tools/test_rsi_panel.py
"""

import pathlib
import re
import sys

SRC = pathlib.Path("strategy/VA-RSI-Divergence-Panel-v4.pine")
TEXT = SRC.read_text()
LINES = TEXT.split("\n")
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}   {detail}")
        FAILS.append(name)


def line_of(needle):
    for i, l in enumerate(LINES, 1):
        if needle in l:
            return i
    return -1


# ───────────────────────────────────────────────────────────────────────────
print("1) the pivot search runs on the RSI, not on price")
# This is THE bug of v3.9: ta.pivothigh(price) then read the RSI of those bars.
check("srcHi is fed the RSI",
      line_of('float srcHi = pivotOn == "RSI peaks" ? rsi1 : priceHiSrc') > 0)
check("pivothigh consumes srcHi",
      line_of("float pHi = ta.pivothigh(srcHi, pLenL, pLenR)") > 0)
check("pivotlow consumes srcLo",
      line_of("float pLo = ta.pivotlow (srcLo, pLenL, pLenR)") > 0)
check("no pivothigh on pTS/pts price series left",
      not re.search(r"ta\.pivothigh\(\s*pTS", TEXT))

# ───────────────────────────────────────────────────────────────────────────
print("2) Pine language traps that have bitten before")
check("no `break` (Pine v5 has none)", not re.search(r"^\s*break\s*$", TEXT, re.M))
check("no return type on a user function",
      not re.search(r"^(float|int|bool|string|color|void)\s+[A-Za-z_]\w*\s*\(", TEXT, re.M))
check("no tuple declaration inside a local block",
      not re.search(r"^\s{1,}\[\w+\s*,\s*\w+\]\s*=", TEXT, re.M))
check("every array loop is guarded",
      all("array.size" in LINES[n - 2] or "array.size" in LINES[n - 3]
          for n in [i for i, l in enumerate(LINES, 1) if re.match(r"\s*for .*array\.size", l)]))
check("no runtime-variable history offset",
      not re.search(r"\[\s*bar_index\s*-", TEXT))
check("while-loops repeat their guard inside the body (Pine runs the body once)",
      "if array.size(R) > cap" in TEXT)

# ───────────────────────────────────────────────────────────────────────────
print("3) the kernel is the real rule, read from the file")
# Pull the bearish branch out of f_tdiv and assert it contains the two
# independent conditions: price higher, RSI lower.
m = re.search(r"f_tdiv\(.*?\n    q\n", TEXT, re.S)
check("f_tdiv found", m is not None)
body = m.group(0) if m else ""
check("bearish: price must be higher each time", "pxa < pxb and pxb < pxc" in body)
check("bearish: RSI must be lower each time", "rs1 <= rs2 and rs2 <= rs3" in body)
check("bullish: mirrored", "pxa > pxb and pxb > pxc" in body and "rs1 >= rs2 and rs2 >= rs3" in body)
check("quality score is returned, not a tuple", body.rstrip().endswith("q"))
check("live bar can never be a vertex (age check)", "bar_index - i3 <= pivMaxAge" in body)

# ───────────────────────────────────────────────────────────────────────────
print("4) the scan covers the whole buffer, newest window first")
check("loop starts at size-3", "for k = array.size(hiR) - 3 to 0" in TEXT)
check("loop counts DOWN to 0 (newest first)", "to 0" in TEXT)
check("both sides scanned", "for k = array.size(loR) - 3 to 0" in TEXT)

# ───────────────────────────────────────────────────────────────────────────
print("5) drawing: one line per leg, three numbered labels — the 2.txt style")
check("line between peak1 and peak2", "bl1 := line.new(bI1, bR1, bI2, bR2" in TEXT)
check("line between peak2 and peak3", "bl2 := line.new(bI2, bR2, bI3, bR3" in TEXT)
check("numbers 1, 2, 3 drawn", all(f'"{n}" + (showVals' in TEXT for n in (1, 2, 3)))
check("lines are deleted before a new pattern is drawn (no clutter)",
      "f_delLine(bl1)" in TEXT and "f_delLabel(bLb1)" in TEXT)
check("no triangles/arrows piled on the RSI",
      TEXT.count("plotshape") == 2)   # exactly one bear mark + one bull mark

# ───────────────────────────────────────────────────────────────────────────
print("6) the pane is the RSI pane, and the alerts are edge-triggered")
check("overlay = false", "overlay = false" in TEXT)
check("VA-RSI plotted", 'plot(rsi1, "VA-RSI"' in TEXT)
check("alerts fire on a NEW pattern, not on a state",
      "bool bearNew = bQ > 0.0 and bQ != nz(bQ[1], 0.0)" in TEXT)

# ───────────────────────────────────────────────────────────────────────────
print("7) version stamp — so a stale paste can never be mistaken for this file")
check("indicator title carries the version", 'indicator("VA-RSI Divergence Panel v4.0"' in TEXT)
check("status table carries the version", '"v4.0  |  RSI-peaks' in TEXT)

print()
if FAILS:
    print(f"{len(FAILS)} check(s) failed: {', '.join(FAILS)}")
    sys.exit(1)
print("all v4.0 panel checks passed")
