#!/usr/bin/env python3
"""
Stage 13.1 — Independent static & consistency verification script.
"""
import re
from pathlib import Path

ROOT = Path("FAM_Stage13_1_PreBacktest_Hotfix")
MQ5 = ROOT / "src/FAM_Stage13_Adaptive_Filter.mq5"
txt = MQ5.read_text(encoding="utf-8")

# 1. Forbidden broken symbols
assert "P5_EvaluateStage11Mode" not in txt, "FAIL: P5_EvaluateStage11Mode still present!"
assert "ev.rsi_slope5" not in txt, "FAIL: ev.rsi_slope5 still present!"
print("PASS: No broken symbols (P5_EvaluateStage11Mode / ev.rsi_slope5)")

# 2. Required valid calls & fields
assert txt.count("P5_EvalStage11Rule(") >= 13, f"FAIL: unexpected P5_EvalStage11Rule count: {txt.count('P5_EvalStage11Rule(')}"
assert "ev.rsi_slope > -1.3185 && ev.rsi_slope <= -0.80" in txt
for col in ("S13_WouldPass_CON_B9_EMAGANN", "S13_WouldPass_BAL_B2_BOTH", "S13_WouldPass_REC_D8_NO_BADSOFT"):
    assert col in txt, f"FAIL: missing CSV header {col}"
print("PASS: P5_EvalStage11Rule calls, ev.rsi_slope, and all 3 S13_WouldPass CSV headers present")

# 3. Single definitions of OnInit, OnDeinit, OnTick
for fn in ("OnInit", "OnDeinit", "OnTick"):
    hits = re.findall(rf"^(?:int|void)\s+{fn}\s*\(", txt, flags=re.M)
    assert len(hits) == 1, f"FAIL: {fn} defined {len(hits)} times!"
print("PASS: OnInit, OnDeinit, OnTick each defined exactly once")

# 4. Verify 7 SETs
expected = {
    "S13_R0_CONTROL": "1",
    "S13_B9_REFERENCE": "21",
    "S13_B2_REFERENCE": "19",
    "S13_D8_REFERENCE": "23",
    "S13_CON_B9_EMAGANN": "24",
    "S13_BAL_B2_BOTH": "25",
    "S13_REC_D8_NO_BADSOFT": "26",
}
for tag, mode in expected.items():
    st = (ROOT / f"sets/{tag}.set").read_text(encoding="utf-8")
    assert f"inp_p5_filter_mode={mode}" in st, f"FAIL: mode mismatch in {tag}.set"
    assert f"inp_p5_run_tag={tag}" in st, f"FAIL: tag mismatch in {tag}.set"
    ini = (ROOT / f"tester_ini/{tag}_tester.ini").read_text(encoding="utf-8")
    assert "FAM_Stage11_Adaptive_Recovery" not in ini, f"FAIL: stale S11 reference in {tag}_tester.ini"
    assert f"{tag}.set" in ini, f"FAIL: missing SET in {tag}_tester.ini"
print("PASS: All 7 SETs and 7 Tester INIs verified")
print("COMPILE STATUS: NOT COMPILED (MetaEditor not available in Linux sandbox)")
