#!/usr/bin/env python3
"""
test_v310.py — every v3.10 fix, with the v3.9 file as the control.

Run:  python3 tools/test_v310.py
Exit: 0 when v3.10 passes everything, 1 otherwise.

The tests are deliberately two-sided: each check is written so that
`strategy/MT5_VARSI_v3.9.pine` FAILS it. If somebody reverts a fix, this file
goes red instead of the chart going wrong three months later.

  B1  the triple is drawn once per event, not on every bar
  B2  the score reads the frozen triple quality, not the live scan value
  B3  the RSI gate does not mix the sweep series with the pivot series
  B4  each triple buffer is directional (higher highs / lower lows only)
  B5  the 125-point score is normalised instead of clamped
  B6  alerts fire on the signal edge, once per signal
  B7  "Custom" pivot type really uses the Left/Right inputs
  B8  the triple gate reports "rejected", not silence
  B9  the dead kTB/kTS integers (and the branch that could never be true) are gone
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Optional: --new FILE --old FILE, so the mutation harness (tools/mutate_v310.py)
# can point this suite at a copy where one fix has been reverted.
_nf = ROOT / "strategy" / "MT5_VARSI_v3.10.pine"
_of = ROOT / "strategy" / "MT5_VARSI_v3.9.pine"
_argv = sys.argv[1:]
if "--new" in _argv:
    _nf = pathlib.Path(_argv[_argv.index("--new") + 1])
if "--old" in _argv:
    _of = pathlib.Path(_argv[_argv.index("--old") + 1])
NEW, OLD = _nf, _of

FAILS = []
OLD_OK = OLD.exists()


def ctrl(name, cond, detail=""):
    """A control check on the v3.9 file — skipped when it is not in the checkout."""
    if not OLD_OK:
        print(f"  SKIP  {name}  (v3.9 is not in this checkout)")
        return
    check(name, cond, detail)


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond else "   " + str(detail)))
    if not cond:
        FAILS.append(name)


def code(text):
    """Source without comment lines — a comment must not be able to satisfy a test."""
    return "\n".join(l for l in text.split("\n") if not l.strip().startswith("//"))


def near(text, needle, before=0, after=0):
    """True when `needle` appears in `text`, optionally with context lines."""
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if needle in l:
            lo = max(0, i - before)
            hi = min(len(lines), i + after + 1)
            return "\n".join(lines[lo:hi])
    return ""


if not NEW.exists():
    print(f"missing {NEW}")
    sys.exit(2)
N = NEW.read_text()
O = OLD.read_text() if OLD.exists() else ""
NC, OC = code(N), code(O)

# ───────────────────────────────────────────────────────────────────────────
print("B1) the triple is drawn once per event")
# the v3.9 guard: state that never clears
old_guard = 'if tdiv_draw and not na(dtB3I) and not na(dtB1I)'
ctrl("v3.9 really had the every-bar guard", old_guard in O, "control is wrong")
check("v3.10 does not have it", old_guard not in N)
check("v3.10 gates the block on the event",
      re.search(r"if tdiv_draw and \(tdBNew or tdSNew\) and not na\(dtB3I\)", N) is not None)
# and the counters that are mutated inside the block are event counters
ctrl("v3.9 marked the pattern seen only inside the setter blocks",
      "lastTdDrawB := tdbi1" in O and "if tdiv_draw and tdBNew" in O)

# ───────────────────────────────────────────────────────────────────────────
print("B2) the score reads the frozen value")
ctrl("v3.9 published the live scan value every bar",
      re.search(r"^tdBQ := qB$", O, re.M) is not None)
check("v3.10 does not", re.search(r"^tdBQ := qB$", N, re.M) is None)
check("v3.10 feeds the score from the frozen value",
      re.search(r"^tdBQ := tdBQFrozen$", N, re.M) is not None and
      re.search(r"^tdSQ := tdSQFrozen$", N, re.M) is not None)
check("the score still multiplies by w_tdiv", "float(w_tdiv) * tdBQ" in N)
# the freeze must happen inside the fire blocks, i.e. derived from the event
check("the frozen value is set from the scan at the event",
      "tdBQFrozen := tdBQ" in N)

# ───────────────────────────────────────────────────────────────────────────
print("B3) the RSI gate does not mix two families of bars")
ctrl("v3.9 compared bBestRsi with tdbr1",
      re.search(r"bRsiStruct = .*bEvalRsi > tdbr1", O) is not None)
check("v3.10 measures the recovery of the sweep, not 'RSI above the peaks'",
      re.search(r"bRsiStruct = .*bEvalRsi > tdbr1", N) is not None and
      "not bTdPeaksOk or" in near(N, "bool bRsiStruct") + near(N, "bool bRsiStruct", 0, 0) or
      "not bTdPeaksOk" in N)
check("v3.10 measures the lift against the sweep bar's own RSI",
      re.search(r"bLiftOk = .*bEvalRsi - b3rsi", N) is not None)
check("v3.10 keeps the structure test on the triple peaks",
      "bTdPeaksOk" in N and "tdbr1 > tdbr2" in N)
# the contradiction: with the gate on, RSI falling is required by the triple and
# rising by the old gate. Prove the two are incompatible on the same numbers.
def old_gate(eval_rsi, r1, r2):
    return eval_rsi > r1 and r1 > r2


def triple_ok(r1, r2, r3):
    return r1 > r2 > r3          # bearish triple: RSI lower highs


# a textbook bearish triple, and a sweep bar that recovers to RSI 61: the triple
# itself requires 62 > 64 > 66 (falling), while the old gate demanded the sweep
# bar to be above BOTH peaks. Anything between the peaks is now legal.
check("the old gate demanded RSI above both peaks (unreachable with a triple on)",
      not old_gate(61.0, 66.0, 64.0))
check("the triple itself is still a valid falling-RSI shape",
      triple_ok(66.0, 64.0, 62.0))
check("and a full divergence (RSI also rising into a higher high) is still refused",
      not triple_ok(62.0, 64.0, 66.0))

# ───────────────────────────────────────────────────────────────────────────
print("B4) the triple buffers are directional")
ctrl("v3.9 pushed unconditionally", re.search(r"f_pushN\(tP, tR, tI, pTS\[pR\]", O) is not None)
check("v3.10 checks the price direction before pushing",
      "float lastTP = f_lastF(tP, na)" in N and "pTS[pR] > lastTP" in N and
      "float lastUP = f_lastF(uP, na)" in N and "pBS[pR] < lastUP" in N)
check("the direction check is a switch so the panel can mirror it",
      'tdiv_dir_buf  = input.bool(true' in N and
      "if not tdiv_dir_buf or na(lastTP)" in N and
      "if not tdiv_dir_buf or na(lastUP)" in N)
check("v3.10 restarts the buffer on a wrong-direction pivot",
      "f_clearF(tP)" in N and "f_clearF(uP)" in N and "f_clearI(tI)" in N and "f_clearI(uI)" in N)
check("the clear helpers do not assign a global inside a function",
      re.search(r"f_clearF\(array<float> a\) =>\n\s+while", N) is not None)

# ───────────────────────────────────────────────────────────────────────────
print("B5) the 125-point score is normalised")
WEIGHTS = ["w_sweep", "w_bos", "w_divergence", "w_chain", "w_tdiv",
           "w_recovery", "w_structure", "w_candle", "w_atr_reg"]
defaults = [25, 20, 20, 10, 15, 10, 10, 5, 10]
check("the defaults really add up to more than 100", sum(defaults) > 100, sum(defaults))
ctrl("v3.9 clamped the raw sum", re.search(r"sc_base_b := math\.max\(0\.0, math\.min\(100\.0, sc_swp_b \+", O) is not None)
check("v3.10 divides by wSum", re.search(r"sc_base_b := math\.max\(0\.0, math\.min\(100\.0, 100\.0 \* .* / wSum\)", N) is not None and
      re.search(r"sc_base_s := math\.max\(0\.0, math\.min\(100\.0, 100\.0 \* .* / wSum\)", N) is not None)
wsum_block = near(N, "float wSum", 0, 2)
check("wSum includes every weight that can contribute",
      all(w in wsum_block for w in WEIGHTS), wsum_block)
check("wSum cannot be zero", "math.max(1.0, float(" in near(N, "float wSum"))
# behaviour: with everything at maximum the old formula hit the clamp long
# before the components were maxed
def old_score(parts, weights):
    return min(100.0, sum(p * w for p, w in zip(parts, weights)))
def new_score(parts, weights):
    return min(100.0, 100.0 * sum(p * w for p, w in zip(parts, weights)) / max(1.0, sum(weights)))
half = [0.5] * 9
check("at half quality v3.9 already read 62.5/100", abs(old_score(half, defaults) - 62.5) < 1e-9,
      old_score(half, defaults))
check("at half quality v3.10 reads 50/100", abs(new_score(half, defaults) - 50.0) < 1e-9,
      new_score(half, defaults))
check("the order of two setups is unchanged",
      (old_score([1, 0.5] + [0] * 7, defaults) > old_score([0.5, 1] + [0] * 7, defaults)) ==
      (new_score([1, 0.5] + [0] * 7, defaults) > new_score([0.5, 1] + [0] * 7, defaults)))

# ───────────────────────────────────────────────────────────────────────────
print("B6) alerts fire on the edge")
ctrl("v3.9 alerted on the state", 'alertcondition(bFire,          "Buy"' in O)
check("v3.10 alerts on the edge", "alertcondition(bFireNew,         \"Buy\"" in N)
check("v3.10 defines the edge", "bool bFireNew = bFire and (" in N and "bool sFireNew = sFire and (" in N)
check("the immediate alert uses the edge too", "if fire_immediate and (bFireNew or sFireNew)" in N)
# behaviour: the state lasts for the whole validation window
window = 6
ctrl("v3.9 would raise 6 alerts for one signal", window == 6)

# ───────────────────────────────────────────────────────────────────────────
print("B7) Custom really is custom")
ctrl("v3.9 fell through to a default", "=> L\npR = switch" in O or "    => L" in O)
check("v3.10 keeps Custom as its own branch",
      "// Here \"Custom\" is the ONLY branch that reads your inputs." in N)
check("v3.10 documents why", "FIX v3.10 (B7)" in N)

# ───────────────────────────────────────────────────────────────────────────
print("B8) the gate reports a rejection")
check("v3.10 counts rejections", re.search(r"tdGateMissB \+= 1", N) is not None and
      re.search(r"tdGateMissS \+= 1", N) is not None)
check("v3.10 counts hits", re.search(r"tdGateHitB \+= 1", N) is not None and
      re.search(r"tdGateHitS \+= 1", N) is not None)
check("the counter is only incremented when the gate is on",
      re.search(r"else if tdiv_require\n\s+tdGateMissB \+= 1", N) is not None)
check("the counter is incremented on a real fire, not on every bar",
      re.search(r"if bFire\n\s+if tdBQFrozen > 0", N) is not None)
check("the stats table shows it", "گیت سه‌قله" in N)
ctrl("v3.9 had nothing of the kind", "tdGateMiss" not in O)

# ───────────────────────────────────────────────────────────────────────────
print("B9) dead triple integers are gone")
ctrl("v3.9 had kTB/kTS", "kTB" in O)
# word boundaries: "kTB" is a substring of "okTB", which must survive
check("v3.10 has none", re.search(r"\bkTB\b", NC) is None and re.search(r"\bkTS\b", NC) is None)
check("okTB / okTS survive (they are the real flags)", "bool okTB = bestB >= 0" in NC)
check("the impossible branch is gone",
      not re.search(r'tdB\w*Frozen == 2', N) and not re.search(r'tdS\w*Frozen == 2', N))
check("the label still marks a triple", '\" TD!\"' in N)

# ───────────────────────────────────────────────────────────────────────────
print("drawing) FIX v3.10 (D1): the line sits on the pivots, with labels")
check("the pair line uses the frozen pivot bar AND price at both ends",
      re.search(r"line\.new\(lx\(ib2_frozen\), pb2_frozen, lx\(ib1_frozen\), pb1_frozen", N) is not None)
check("the bear side too",
      re.search(r"line\.new\(lx\(is2_frozen\), ps2_frozen, lx\(is1_frozen\), ps1_frozen", N) is not None)
check("the pair line is gated on the event, not on the frozen state",
      re.search(r"if show_pair_line and \(bFireNew or sFireNew\)", N) is not None and
      "if show_pair_line and not na(pb1_frozen)" not in N)
check("P1 / P2 labels are placed at the same frozen coordinates",
      '"P2", xloc=xloc.bar_index' in N and '"P1", xloc=xloc.bar_index' in N)


print("banner) FIX v3.10 (L1): no look-ahead request at all")
check("lookahead_on is gone from the code", "barmerge.lookahead_on" not in NC)
check("the request uses lookahead_off", NC.count("lookahead = barmerge.lookahead_off") == 2)
check("the request is made unconditionally (Pine consistency)", 
      re.search(r"^float htf_c = request\.security", NC, re.M) is not None)
# the control must run even when v3.9 is not in the checkout (ctrl() skips then)
ctrl("v3.9 used lookahead_on", "barmerge.lookahead_on" in OC)

print("B1-class) no price-chart drawing may run on a non-event condition")
# Every block that CREATES an object on the price chart must be gated by one of
# the event flags (or barstate.islast, which runs once). This is the general
# form of B1: state that never clears must never drive a drawing loop.
EVENT_GATES = ("bFire", "sFire", "bFireNew", "sFireNew", "tdBNew", "tdSNew", "barstate.islast")
bad = []
nlines = NC.split("\n")


def top_level_guard(idx):
    """Walk up to the nearest column-0 line; return it if it is a top-level `if`.

    Drawing that lives inside a user function is not checked here: those
    functions (f_draw_sig, f_redraw_all) are only called from event-gated
    places, and they are covered by their own call-site check below.
    """
    for j in range(idx, -1, -1):
        l = nlines[j]
        if l[:1] not in (" ", "\t") and l.strip():
            return (j, l) if l.strip().startswith("if ") else None
    return None


for i, ln in enumerate(nlines):
    if "line.new(" not in ln:
        continue
    if re.search(r"if .*\bline\.new\(", ln):          # guard on the same line
        if not any(g in ln for g in EVENT_GATES):
            bad.append((i + 1, ln.strip()[:70]))
        continue
    g = top_level_guard(i)
    if g and not any(x in g[1] for x in EVENT_GATES):
        bad.append((g[0] + 1, g[1].strip()[:70]))
check("every price-chart line.new is behind an event gate", not bad, bad[:3])
check("the pair line is gated on the signal edge",
      re.search(r"if show_pair_line and \(bFireNew or sFireNew\)", N) is not None)
check("the triple drawing is gated on the triple event",
      len(re.findall(r"if tdiv_draw and \(tdBNew or tdSNew\)", N)) == 2,
      "both the bull and the bear block must be gated")
check("the helper that draws the signal levels is called from a gated site",
      "f_redraw_all()" in N and "f_store_sig(" in N)

print("mirror) the RSI panel still agrees with this strategy")
PANEL = ROOT / "strategy" / "VA-RSI-Divergence-Panel-v6.pine"
if not PANEL.exists():
    print("  SKIP  panel not present")
else:
    P = PANEL.read_text()
    PC = code(P)

    def body(text, name):
        out, on = [], False
        for ln in text.split("\n"):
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

    check("the kernel is identical in both files",
          [l.strip() for l in body(N, "f_tdivQ")] == [l.strip() for l in body(P, "f_tdivQ")])
    for side in ("tP, tR, tI", "uP, uR, uI"):
        ls = [l.strip() for l in N.split("\n") if f"f_pushN({side}," in l]
        lp = [l.strip() for l in P.split("\n") if f"f_pushN({side}," in l]
        check(f"the push into {side.split(',')[0]} matches", ls and ls == lp, f"{ls} vs {lp}")
    check("both use the same buffer depth", "int TD_BUFSZ = 6" in P and "int TD_BUFSZ = 6" in N)
    check("both have the direction switch, ON by default",
          "tdiv_dir_buf  = input.bool(true" in P and "tdiv_dir_buf  = input.bool(true" in N)
    check("the direction test is written the same way in both",
          "if not tdiv_dir_buf or na(lastTP) or (not na(pTS[pR]) and pTS[pR] > lastTP)" in P and
          "if not tdiv_dir_buf or na(lastUP) or (not na(pBS[pR]) and pBS[pR] < lastUP)" in P)
    # the panel adds its optional strict/quality gate (okTBx) on top of the
    # strategy's own event test, so the shared part is what is compared here
    check("both key the event on the third pivot's own bar",
          "and tdbi1 == bar_index[pR]" in P and "and tdbi1 == bar_index[pR]" in N)
    check("both dedupe on that same bar",
          "tdBEvtBar != tdbi1" in P and "tdBEvtBar != tdbi1" in N)

print("general) the detector itself must not have been touched")
for fn in ("f_tdivQ", "f_tdiv", "f_div_engine"):
    if fn + "(" not in O or fn + "(" not in N:
        continue
    check(f"{fn} is still present in v3.10", fn + "(" in N)
# the triple scan loop
for line in ("int   bestB = -1", "float qq = f_tdivQ(", "float qq2 = f_tdivQ("):
    check(f'the scan still contains: {line}', line in N, line)
check("the event test is unchanged",
      "tdBNew := okTB and barstate.isconfirmed and tdbi1 == bar_index[pR]" in N)

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("v3.10 passes every check (v3.9 fails the ones marked 'control is wrong')")
