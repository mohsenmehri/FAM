#!/usr/bin/env python3
"""
mutate_v310.py — prove the v3.10 tests are not decorative.

For every bug B1..B9 it takes strategy/MT5_VARSI_v3.10.pine, puts the OLD v3.9
code back for that one item only, and runs tools/test_v310.py against it.
A mutation that does NOT make the suite fail means the test is too weak.

Run: python3 tools/mutate_v310.py      (exit 0 when every mutation is caught)
"""

import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEW = ROOT / "strategy" / "MT5_VARSI_v3.10.pine"
TEST = ROOT / "tools" / "test_v310.py"

BASE = NEW.read_text()

# (id, description, v3.10_code, v3.9_code) — put the v3.9 code back
MUTATIONS = [
    ("B1", "draw the triple on every bar again",
     'if tdiv_draw and (tdBNew or tdSNew) and not na(dtB3I) and not na(dtB1I)',
     'if tdiv_draw and not na(dtB3I) and not na(dtB1I)'),
    ("B2", "publish the live scan quality again",
     'tdBQ := tdBQFrozen\ntdSQ := tdSQFrozen',
     'tdBQ := qB\ntdSQ := qS'),
    ("B3", "compare the sweep RSI with the pivot peaks again",
     'bool bLiftOk = not use_rsi_lift or (not na(b3rsi) and (bEvalRsi - b3rsi >= min_rsi_lift_val))',
     'bool bLiftOk = not use_rsi_lift or (not na(tdbr1) and (bEvalRsi - tdbr1 >= min_rsi_lift_val))'),
    ("B4", "push pivots without a direction check",
     '    float lastTP = f_lastF(tP, na)\n    if not tdiv_dir_buf or na(lastTP) or (not na(pTS[pR]) and pTS[pR] > lastTP)',
     '    float lastTP = f_lastF(tP, na)\n    if true'),
    ("B5", "clamp the raw 125-point sum again",
     'sc_base_b := math.max(0.0, math.min(100.0, 100.0 * (sc_swp_b + sc_bos_b + sc_div_b + sc_chn_b + sc_td_b + sc_rec_b + sc_str_b + sc_cnd_b + sc_atr_b) / wSum))',
     'sc_base_b := math.max(0.0, math.min(100.0, sc_swp_b + sc_bos_b + sc_div_b + sc_chn_b + sc_td_b + sc_rec_b + sc_str_b + sc_cnd_b + sc_atr_b))'),
    ("B6", "alert on the state instead of the edge",
     'alertcondition(bFireNew,         "Buy"',
     'alertcondition(bFire,            "Buy"'),
    ("B8", "remove the gate counters",
     'tdGateMissB += 1', 'tdGateMissB += 0'),
    ("D1", "ungate the pair line (draw it on every bar again)",
     'if show_pair_line and (bFireNew or sFireNew) and not na(pb1_frozen)',
     'if show_pair_line and not na(pb1_frozen)'),
    ("B1b", "ungate the BEAR triple block",
     'if tdiv_draw and (tdBNew or tdSNew) and not na(dtS3I) and not na(dtS1I)',
     'if tdiv_draw and not na(dtS3I) and not na(dtS1I)'),
    ("L1", "put lookahead_on back",
     'lookahead = barmerge.lookahead_off)', 'lookahead = barmerge.lookahead_on)'),
    ("B9", "bring the dead integers back",
     'bool okTB = bestB >= 0\nbool okTS = bestS >= 0',
     'bool okTB = bestB >= 0\nbool okTS = bestS >= 0\nint  kTB  = okTB ? 1 : 0\nint  kTS  = okTS ? 1 : 0'),
]

FAILS = []
for bid, desc, cur, rev in MUTATIONS:
    if cur not in BASE:
        print(f"  SKIP  {bid}  (anchor not found: {desc})")
        FAILS.append(bid + " anchor")
        continue
    mutated = BASE.replace(cur, rev, 1)
    if mutated == BASE:
        print(f"  SKIP  {bid}  (replacement produced no change: {desc})")
        FAILS.append(bid + " nochange")
        continue
    with tempfile.NamedTemporaryFile("w", suffix=".pine", delete=False) as fh:
        fh.write(mutated)
        path = fh.name
    res = subprocess.run([sys.executable, str(TEST), "--new", path],
                         capture_output=True, text=True)
    caught = res.returncode == 1
    failing = [l.strip() for l in res.stdout.split("\n") if l.strip().startswith("FAIL")]
    print(("  CAUGHT  " if caught else "  MISSED  ") + f"{bid}  {desc}")
    if not caught:
        FAILS.append(bid)
    elif failing:
        print("            first: " + failing[0])

print()
if FAILS:
    print(f"{len(FAILS)} mutation(s) not caught: {FAILS}")
    sys.exit(1)
print("every mutation is caught by tools/test_v310.py")
