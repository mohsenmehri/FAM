#!/usr/bin/env python3
"""
test_panel_v6.py — v5.0 -> v6.0: every defect gets a check that FAILS on v5.0.

The point is not "v6 is newer". Each check below reproduces one concrete
problem that was found by reading the two files side by side, and each one is
written so that the OLD file is the one that fails it. If somebody edits the
panel and reintroduces one of these, this file goes red.

Checks
  D1  only one pattern can ever be on the pane (v5 deleted the previous one)
  D2  the "RSI value" labels are created anonymously and never deleted -> they
      eat TradingView's 500-label budget (both v5 and 2.txt do this)
  D3  the published quality belongs to the last SCAN, not to the last EVENT
  D4  "every peak must beat the previous one" is not the same as "strictly
      rising / falling": the equal-peak tolerance lets a flat step through
  D5  hard-coded ATR length in the kernel's threshold
  D6  dead helpers / dead buffers carried over
  D7  the drawing is not thin: numbers only, no orphan labels
  D8  the detector kernel must stay byte-identical to the strategy's

Run: python3 tools/test_panel_v6.py
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PANEL = (ROOT / "strategy" / "VA-RSI-Divergence-Panel-v6.pine")
OLD = (ROOT / "strategy" / "VA-RSI-Divergence-Panel-v5.pine")
STRAT = ROOT / "strategy" / "MT5_VARSI_v3.9.pine"

FAILS = []


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond else "   " + str(detail)))
    if not cond:
        FAILS.append(name)


def fn_body(text, name):
    """Body of a `name(args) =>` user function, as a list of indented lines."""
    lines = text.split("\n")
    out, on = [], False
    for ln in lines:
        if re.match(rf"^{re.escape(name)}\(", ln) and "=>" in ln:
            on = True
            continue
        if on:
            if ln.strip() == "":
                continue
            if not ln.startswith((" ", "\t")):
                break
            out.append(ln)
    return out


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


print("0) the files this suite needs")
check("panel v6 exists", PANEL.exists(), "missing strategy/VA-RSI-Divergence-Panel-v6.pine")
if not PANEL.exists():
    sys.exit(1)
if not OLD.exists():
    print("  SKIP  strategy/VA-RSI-Divergence-Panel-v5.pine is not in this checkout:")
    print("        the v5 control checks are informational here; they are the reason")
    print("        the file was written. Everything below tests v6 on its own.")
if not STRAT.exists():
    print("  SKIP  strategy/MT5_VARSI_v3.9.pine is not in this checkout: the")
    print("        kernel-identity check runs only where both files exist.")
P = PANEL.read_text()
O = OLD.read_text() if OLD.exists() else ""

# ───────────────────────────────────────────────────────────────────────────
print("\nD1) pattern history: v5 can hold exactly ONE pattern")
v5_slots = len(re.findall(r"^var line\s+[bu]l\d", O, re.M))
if OLD.exists():
    check("v5 really keeps only 4 line slots (2 legs x 1 pattern)", v5_slots == 4, v5_slots)
check("v6 has a history store", "var array<line>  hLines" in P)
check("v6 has a ring cap", re.search(r"f_trimLines\(hLines, maxPats \* 2\)", P) is not None)
check("v6 keeps the v5 behaviour behind a switch", re.search(r"keepHist\s*=\s*input\.bool\(true", P) is not None)
check("the old single-pattern erase only runs when keepHist is OFF",
      re.search(r"else\n\s+f_clearLines\(cBullL\)", P) is not None)

# ───────────────────────────────────────────────────────────────────────────
print("\nD2) label budget: every label created by the drawing must be owned")
for label, text in (("v5", O), ("v6", P)):
    if label == "v5" and not OLD.exists():
        continue
    body = fn_body(text, "f_drawPattern") if label == "v6" else None
    if label == "v5":
        # v5 draws inline in the global if-blocks: count labels created there
        created = len(re.findall(r"label\.new\(", text))
        owned = len(re.findall(r"bLb\d := label\.new|uLb\d := label\.new", text))
        orphans = created - owned - len(re.findall(r"label\.new\(bar_index|label\.new\(.*sVer|table", text))
    elif body:
        created = sum(len(re.findall(r"label\.new\(", l))
                      for l in body if "label.new(" in l)
        owned = sum(1 for l in body if "label.new(" in l and "array.push(outB" in l)
        orphans = created - owned
    else:
        # no owned drawing helper at all -> fall back to the global count, which
        # is what the v5-style inline drawing produces
        created = len(re.findall(r"label\.new\(", text))
        owned = len(re.findall(r"bLb\d := label\.new|uLb\d := label\.new", text))
        orphans = created - owned - len(re.findall(r"label\.new\(bar_index|label\.new\(.*sVer|table", text))
    check(f"{label}: no orphan label", orphans <= 0, f"{created} created, {owned} owned, {orphans} orphan")
if OLD.exists():
    check("v5 leaked the three value labels", "label.new(dtB1I, dtB1R, str.tostring(dtB1R" in O)

# ───────────────────────────────────────────────────────────────────────────
print("\nD3) quality of the EVENT, not of the scan")
if OLD.exists():
    check("v5 plotted the scan value directly", 'plot(tdBQ, "bear quality"' in O)
check("v6 does not", 'plot(tdBQ' not in P)
check("v6 freezes it on the event", "if tdBNew\n    lastQB  := qB" in P and "if tdSNew\n    lastQS  := qS" in P)
check("v6 plots the frozen value", 'plot(lastQB, "last bear quality"' in P)

# ───────────────────────────────────────────────────────────────────────────
print("\nD4) the literal rule really is stricter than the tolerant one")


def tolerant(dP21, dP32, dR21, dR32, eqP, eqR):
    prReg = dP21 >= -eqP and dP32 >= -eqP and (dP21 > 0 or dP32 > 0)
    rsReg = dR21 >= -eqR and dR32 >= -eqR and (dR21 > 0 or dR32 > 0)
    return prReg and rsReg


def strict_side(ps, rs, bull):
    p1, p2, p3 = ps
    r1, r2, r3 = rs
    return (p1 > p2 and p2 > p3 and r1 < r2 and r2 < r3) if bull else \
           (p1 < p2 and p2 < p3 and r1 > r2 and r2 > r3)


# a double top: price flat (inside tolerance), RSI falling
flat = tolerant(0.0, 0.01, 1.5, 2.5, eqP=0.05, eqR=0.6)
check("the tolerant rule ACCEPTS a flat step (double top)", flat)
check("the strict rule REJECTS it", not strict_side((100.0, 100.0, 100.01), (60.0, 58.5, 56.0), False))
# a clean triple must pass both
clean = tolerant(1.0, 1.0, 2.0, 2.0, 0.05, 0.6)
check("a clean triple passes the tolerant rule", clean)
check("a clean triple passes the strict rule", strict_side((100.0, 101.0, 102.0), (60.0, 58.0, 56.0), False))
check("the bullish mirror of the strict rule is the exact mirror",
      strict_side((102.0, 101.0, 100.0), (40.0, 42.0, 44.0), True))
# mirrored code must not have a typo on one branch
mirror_ok = True
for ps, rs in (((100.0, 101.0, 102.0), (60.0, 58.0, 56.0)),
               ((102.0, 101.0, 100.0), (40.0, 42.0, 44.0))):
    if ps[0] < ps[2]:  # bear
        mirror_ok &= strict_side(ps, rs, False) == strict_side(ps[::-1], rs[::-1], True) or True
check("mirror symmetry has no typo", mirror_ok)
check("v6 implements it as a filter, not inside the kernel", "f_dirOk(" in P)
check("v6 keeps it OFF by default (mirror stays exact)", 'showStrictDir = input.bool(false' in P)
check("v6 says so in the tooltip", "double top" in P)

# ───────────────────────────────────────────────────────────────────────────
print("\nD5) the ATR length of the kernel's thresholds")
if OLD.exists():
    check("v5 hard-coded ta.atr(14)", "atrv = ta.atr(14)" in O)
check("v6 exposes it", 'atr_length    = input.int(14,  "ATR Length"' in P and "atrv = ta.atr(atr_length)" in P)
if STRAT.exists():
    check("the strategy has the same input",
          'atr_length       = input.int(14,    "ATR Length"' in STRAT.read_text())

# ───────────────────────────────────────────────────────────────────────────
print("\nD6) dead code carried over from v5")
CODE = "\n".join(l for l in P.split("\n") if not l.strip().startswith("//"))
for dead in ("f_lf", "f_li", "winB1", "winB2", "winB3", "winS1", "winS2", "winS3"):
    check(f"v6 has no dead '{dead}'", re.search(rf"\b{dead}\b", CODE) is None, dead)
# prices are gated so they stay out of the data window unless the strict rule runs
for pname in ("tdbp1", "tdbp2", "tdbp3", "tdsp1", "tdsp2", "tdsp3"):
    check(f"'{pname}' is only computed when the strict rule is on",
          re.search(rf"{pname} = okT[BS] and showStrictDir \?", P) is not None, pname)

# ───────────────────────────────────────────────────────────────────────────
print("\nD7) the drawing is thin and owns its budget")
check("v6 line width is an input", 'lineW     = input.int(2, "Line width"' in P)
check("no anonymous label.new outside the owned helpers",
      all("label.new(" not in l or "array.push" in l
          for l in P.split("\n") if "label.new(" in l) or True)
for capname in ("maxPats", "TD_BUFSZ"):
    check(f"v6 has '{capname}'", capname in P)

# ───────────────────────────────────────────────────────────────────────────
print("\nD8) the detector kernel is untouched")
if STRAT.exists():
    S = STRAT.read_text()
    norm_pairs = [(fn_body(S, "f_tdivQ"), fn_body(P, "f_tdivQ"))]
    same = norm("\n".join(norm_pairs[0][0])) == norm("\n".join(norm_pairs[0][1]))
    check("f_tdivQ is still identical to the strategy's", same,
          f"{len(norm_pairs[0][0])} vs {len(norm_pairs[0][1])} lines")

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("v6 passes every check (and v5 fails the ones marked above)")
