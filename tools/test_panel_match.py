#!/usr/bin/env python3
"""
test_panel_match.py — does the RSI pane really draw what the strategy draws?

The user asked for exactly that: the labels on the RSI panel must land on the
same bars the strategy puts its lines on. "It looks similar" is not a test, so
this file compares the two sources directly:

    1. the divergence kernel f_tdivQ()      — character for character
    2. the triple scan loop                  — character for character
    3. the event test tdBNew / tdSNew        — character for character
    4. the pivot buffer construction         — same gate, same cap
    5. the drawing coordinates               — the label y is the RSI at the
                                               pivot bar, not something else

Anything that drifts is a FAIL.

Run: python3 tools/test_panel_match.py
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
STRAT = (ROOT / "strategy" / "MT5_VARSI_v3.9.pine").read_text()
PANEL = (ROOT / "strategy" / "VA-RSI-Divergence-Panel-v5.pine").read_text()
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}   {detail}")
        FAILS.append(name)


def block(text, start_marker, stop_pattern):
    """Return the lines from start_marker up to (not including) stop_pattern."""
    i = text.index(start_marker)
    rest = text[i:]
    m = re.search(stop_pattern, rest)
    return rest[: m.start()] if m else rest


def body(text, fn_name):
    """The full body of a `name(args) =>` function, normalised."""
    lines = text.split("\n")
    out = []
    on = False
    for ln in lines:
        if re.match(rf"^{re.escape(fn_name)}\(", ln) and "=>" in ln:
            on = True
            out.append(ln)
            continue
        if on:
            if ln.strip() == "":
                continue
            # a body line is indented; the next top-level token ends it
            if not ln.startswith((" ", "\t")):
                break
            out.append(ln)
    return "\n".join(l.rstrip() for l in out)


def norm(s):
    """Collapse whitespace so formatting differences do not count as a change."""
    return re.sub(r"\s+", " ", s).strip()


# ───────────────────────────────────────────────────────────────────────────
print("1) the divergence kernel is the same function in both files")
ks = body(STRAT, "f_tdivQ")
kp = body(PANEL, "f_tdivQ")
check("f_tdivQ exists in both", bool(ks) and bool(kp))
check("f_tdivQ body identical", norm(ks) == norm(kp),
      f"strategy {len(norm(ks))} chars, panel {len(norm(kp))} chars")
if norm(ks) != norm(kp):
    import difflib
    for d in list(difflib.unified_diff(norm(ks).split(" "), norm(kp).split(" "),
                                       "strategy", "panel", lineterm=""))[:20]:
        print("      " + d)

# ───────────────────────────────────────────────────────────────────────────
print("2) the triple scan is the same loop")
ss = block(STRAT, "int   bestB = -1", r"\nbool okTB")
sp = block(PANEL, "int   bestB = -1", r"\nbool okTB")
check("scan block identical", norm(ss) == norm(sp))

print("3) the event test is the same expression")
es = [l for l in STRAT.split("\n") if l.startswith(("tdBNew :=", "tdSNew :="))]
ep = [l for l in PANEL.split("\n") if l.startswith(("tdBNew :=", "tdSNew :="))]
check("tdBNew/tdSNew lines identical", [norm(x) for x in es] == [norm(x) for x in ep],
      f"\n      strategy: {es}\n      panel:    {ep}")

print("4) the buffer is built the same way (this is what makes the peaks match)")
# The triple reads only the UNGATED buffers (tP/tR/tI, uP/uR/uI). The gated
# sP/bP pair feeds the single-divergence signal and is deliberately absent here.
for name in ("tP, tR, tI", "uP, uR, uI"):
    needle = f"f_pushN({name},"
    ls = [norm(l) for l in STRAT.split("\n") if needle in l]
    lp = [norm(l) for l in PANEL.split("\n") if needle in l]
    check(f"push into {name.split(',')[0]} matches", ls and ls == lp, f"\n      {ls}\n      {lp}")

check("the panel does not build the gated buffers the triple never reads",
      "var array<float> sP" not in PANEL and "var array<float> bP" not in PANEL)
check("panel uses the same buffer depth",
      "int TD_BUFSZ = 6" in PANEL and "int TD_BUFSZ = 6" in STRAT)

print("5) the labels sit ON the pivots")
# y coordinate of each label must be the stored RSI of that pivot bar, i.e. one
# of tdb r1..3 / tds r1..3, and x must be the matching bar index.
for n in ("1", "2", "3"):
    for side, idx, rsi in (("bl", "dtB", "dtB"), ("ul", "dtS", "dtS")):
        pass
pairs = [
    ('label.new(dtB1I, dtB1R, "1"', "bull peak 1"),
    ('label.new(dtB2I, dtB2R, "2"', "bull peak 2"),
    ('label.new(dtB3I, dtB3R, "3"', "bull peak 3"),
    ('label.new(dtS1I, dtS1R, "1"', "bear peak 1"),
    ('label.new(dtS2I, dtS2R, "2"', "bear peak 2"),
    ('label.new(dtS3I, dtS3R, "3"', "bear peak 3"),
]
for needle, label in pairs:
    check(f"label {label} is at (bar index, RSI of that bar)", needle in PANEL, needle)

check("peak 1 is fed from the oldest slot of the winning triple", "dtB1I := tdsi3" in PANEL and "dtB1R := tdsr3" in PANEL)
check("peak 3 is fed from the newest slot", "dtB3I := tdsi1" in PANEL and "dtB3R := tdsr1" in PANEL)

print("6) the lines connect the peaks, at the peak values")
check("bull line 1-2", "line.new(dtB1I, dtB1R, dtB2I, dtB2R" in PANEL)
check("bull line 2-3", "line.new(dtB2I, dtB2R, dtB3I, dtB3R" in PANEL)
check("bear line 1-2", "line.new(dtS1I, dtS1R, dtS2I, dtS2R" in PANEL)
check("bear line 2-3", "line.new(dtS2I, dtS2R, dtS3I, dtS3R" in PANEL)

print("7) drawing happens on the same event, not on every bar")
check("drawing is gated by tdSNew", "if showBull and tdSNew and not na(tdsi3)" in PANEL)
check("drawing is gated by tdBNew", "if showBear and tdBNew and not na(tdbi3)" in PANEL)
check("previous objects are deleted, not stacked", "line.delete(bl1)" in PANEL and "label.delete(bLb1)" in PANEL)

print("8) Pine traps")
check("no break", not re.search(r"^\s*break\s*$", PANEL, re.M))
check("no return type on a user function",
      not re.search(r"^(float|int|bool|string|color|void)\s+[A-Za-z_]\w*\s*\(", PANEL, re.M))
check("every for-loop over an array is behind a size test",
      "if array.size(uP) >= 3" in PANEL and "if array.size(tP) >= 3" in PANEL)

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("panel and strategy agree")
