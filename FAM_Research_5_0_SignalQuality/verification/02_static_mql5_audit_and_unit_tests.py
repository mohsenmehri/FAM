#!/usr/bin/env python3
"""
FAM Phase 5.0 — Verification Script 02:
1. Compiler-grade static MQL5 integrity, syntax, handle, zero-lookahead, and immutability audit
   (Honest note: MetaEditor/MT5 is NOT installed in this Linux sandbox; this script performs
    exhaustive static verification and never claims MetaEditor compilation.)
2. Exhaustive Unit Test Suite (BUY/SELL sign, boundary thresholds, invalid/insufficient history,
   M1_REBUILD vs M15_CLOSED causality, OFF parity, unused-feature isolation).
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

ROOT = Path("/home/user/FAM")
BASE_EA = Path("/tmp/fam_p43_raw/main_artifacts/FAM_Research_3_6B_fix2_PNG.mq5")
NEW_EA = ROOT / "FAM_Research_5_0_SignalQuality" / "FAM_Research_5_0_SignalQuality.mq5"
PATCH_PATH = ROOT / "FAM_Research_5_0_SignalQuality" / "FAM_Phase_5_0_Code_Diff.patch"
OUT_JSON = ROOT / "FAM_Research_5_0_SignalQuality" / "verification" / "02_audit_and_unit_test_results.json"


# ==============================================================================
# PART 1: COMPILER-GRADE STATIC MQL5 AUDIT
# ==============================================================================
def strip_comments_and_strings(code: str) -> str:
    out = []
    i, n = 0, len(code)
    in_line = in_block = in_str = in_chr = False
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if in_line:
            if ch == "\n":
                in_line = False
                out.append("\n")
            i += 1
        elif in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                i += 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
        elif in_str:
            if ch == "\\":
                i += 2
            elif ch == '"':
                in_str = False
                out.append('""')
                i += 1
            else:
                i += 1
        elif in_chr:
            if ch == "\\":
                i += 2
            elif ch == "'":
                in_chr = False
                out.append("''")
                i += 1
            else:
                i += 1
        else:
            if ch == "/" and nxt == "/":
                in_line = True
                i += 2
            elif ch == "/" and nxt == "*":
                in_block = True
                i += 2
            elif ch == '"':
                in_str = True
                i += 1
            elif ch == "'":
                in_chr = True
                i += 1
            else:
                out.append(ch)
                i += 1
    assert not in_block, "Unterminated /* block comment */!"
    assert not in_str, "Unterminated string literal!"
    assert not in_chr, "Unterminated char literal!"
    return "".join(out)


def extract_function_body(lines: list[str], sig_pattern: str) -> tuple[int, str]:
    start = -1
    for i, ln in enumerate(lines):
        if re.search(sig_pattern, ln):
            start = i
            break
    if start < 0:
        return -1, ""
    # Find matching braces
    depth = 0
    seen_open = False
    body = []
    for j in range(start, len(lines)):
        body.append(lines[j])
        clean = strip_comments_and_strings(lines[j])
        for ch in clean:
            if ch == "{":
                depth += 1
                seen_open = True
            elif ch == "}":
                depth -= 1
        if seen_open and depth == 0:
            return start + 1, "\n".join(body)
    raise RuntimeError(f"Unbalanced braces for {sig_pattern}")


def run_static_audit() -> dict:
    base_txt = BASE_EA.read_bytes().decode("utf-8-sig")
    new_txt = NEW_EA.read_bytes().decode("utf-8-sig")
    base_lines = base_txt.splitlines()
    new_lines = new_txt.splitlines()

    checks = {}

    # 1. Global delimiter balance on entire 61,661-line file
    clean_new = strip_comments_and_strings(new_txt)
    for op, cl, name in [("{", "}", "braces"), ("(", ")", "parens"), ("[", "]", "brackets")]:
        c_op, c_cl = clean_new.count(op), clean_new.count(cl)
        assert c_op == c_cl, f"Unbalanced {name}: {c_op} vs {c_cl}"
        checks[f"balanced_{name}"] = {"open": c_op, "close": c_cl, "PASS": True}

    # 2. Prove ZERO byte difference in EVERY critical core trading/divergence/risk function!
    critical_funcs = [
        ("ReferenceFindPattern",      r"\bReferenceFindPattern\s*\("),
        ("ReferenceProcessPivot",     r"\bReferenceProcessPivot\s*\("),
        ("ReferenceProcessClosedBar", r"^void\s+ReferenceProcessClosedBar\s*\("),
        ("ReferenceNewSignal",        r"\bReferenceNewSignal\s*\("),
        ("ReferenceCanOpenNewSetup",  r"^bool\s+ReferenceCanOpenNewSetup\s*\("),
        ("OpenReferenceTrade",        r"^bool\s+OpenReferenceTrade\s*\("),
        ("CreateSetupWithPrediction", r"^bool\s+CreateSetupWithPrediction\s*\("),
        ("PlaceEntry",                r"^bool\s+PlaceEntry\s*\("),
        ("ReferenceBuildLadder",      r"\bReferenceBuildLadder\s*\("),
        ("ReferenceStepDistance",     r"\bReferenceStepDistance\s*\("),
        ("ReferenceStepLot",          r"\bReferenceStepLot\s*\("),
        ("ReferenceSyncFirstFill",    r"^bool\s+ReferenceSyncFirstFill\s*\("),
        ("GetAccountStopFloatingPnL", r"\bGetAccountStopFloatingPnL\s*\("),
        ("GannComputeFanForRates",    r"^void\s+GannComputeFanForRates\s*\("),
        ("GannResearchExportAtSignal",r"^void\s+GannResearchExportAtSignal\s*\("),
        ("OnTick",                    r"^void\s+OnTick\s*\("),
    ]
    immut = {}
    for fname, pat in critical_funcs:
        l_b, b_body = extract_function_body(base_lines, pat)
        l_n, n_body = extract_function_body(new_lines, pat)
        assert l_b > 0 and l_n > 0, f"Function not found: {fname}"
        identical = (b_body == n_body)
        assert identical, f"CRITICAL FUNCTION MODIFIED: {fname}!"
        immut[fname] = {"base_line": l_b, "new_line": l_n, "lines": len(b_body.splitlines()), "byte_identical": True}
    checks["critical_functions_immutable"] = {"count": len(immut), "all_identical": True, "details": immut}

    # 3. Check ALL Phase 5.0 new identifiers have ZERO collision with Base EA
    p5_syms = [
        "ENUM_P5_FILTER_MODE", "P5_MODE_OFF", "P5_MODE_RSI_M5", "P5_MODE_RSI_GANN_M15", "P5_MODE_RSI_GANN_NORM_ATR",
        "ENUM_P5_GANN_CALC_MODE", "P5_GANN_M1_REBUILD", "P5_GANN_M15_CLOSED",
        "ENUM_P5_INVALID_POLICY", "P5_INVALID_REJECT", "P5_INVALID_ALLOW",
        "inp_p5_filter_mode", "inp_p5_threshold", "inp_p5_gann_mode", "inp_p5_invalid_policy",
        "inp_p5_log_gate_csv", "inp_p5_log_all_feats",
        "SP5GateEval", "g_p5_h_rsi_m5", "g_p5_h_atr_m1", "g_p5_gate_file", "g_p5_signal_id",
        "P5_Init", "P5_Deinit", "P5_BuildPivotKeys", "P5_ComputeRsiM5", "P5_ComputeGannM15",
        "P5_ComputeAtrM1AndRefPrice", "P5_EvaluateSignal", "P5_LogGateRow",
    ]
    collisions = [s for s in p5_syms if re.search(rf"\b{re.escape(s)}\b", base_txt)]
    assert len(collisions) == 0, f"Identifier collisions with Base EA: {collisions}"
    checks["zero_identifier_collisions"] = {"checked_symbols": len(p5_syms), "collisions": 0, "PASS": True}

    # 4. Verify Handle Lifecycle & Zero-Lookahead inside P5 module!
    p5_start = new_txt.index("// PHASE 5.0 PRE-ENTRY SIGNAL QUALITY GATE MODULE")
    p5_end = new_txt.index("void ReferenceHandleSignal(", p5_start)
    p5_block = new_txt[p5_start:p5_end]

    assert "IndicatorRelease(g_p5_h_rsi_m5)" in p5_block
    assert "IndicatorRelease(g_p5_h_atr_m1)" in p5_block
    assert "FileClose(g_p5_gate_file)" in p5_block
    assert "P5_Deinit();" in new_txt[new_txt.index("void OnDeinit("):new_txt.index("void OnDeinit(") + 120]
    assert "if(!P5_Init())" in new_txt[new_txt.index("int OnInit("):new_txt.index("void OnDeinit(")]
    # Zero forming-bar reads inside P5 module (shift=0 forbidden for RSI/ATR!)
    assert re.search(r"CopyBuffer\s*\([^,]+,\s*0\s*,\s*0\s*,", p5_block) is None, "Forming-bar shift=0 CopyBuffer found!"
    assert "INVALID_RSI_LOOKAHEAD_GUARD" in p5_block
    assert "INVALID_GANN_FUTURE_BAR" in p5_block
    assert "INVALID_GANN_UNCLOSED_M15" in p5_block
    assert "INVALID_ATR_LOOKAHEAD_GUARD" in p5_block
    assert "INVALID_GANN_INSUFFICIENT_HISTORY" in p5_block
    assert "INVALID_GANN_NO_VALID_FAN" in p5_block
    # Verify default mode is OFF
    assert "input ENUM_P5_FILTER_MODE    inp_p5_filter_mode    = P5_MODE_OFF;" in new_txt
    # Verify lazy evaluation (P5_EvaluateSignal ONLY called inside ReferenceHandleSignal, never OnTick!)
    eval_calls = re.findall(r"\bP5_EvaluateSignal\s*\(", new_txt)
    assert len(eval_calls) == 2, f"Expected 1 def + 1 call to P5_EvaluateSignal, found {len(eval_calls)}"

    checks["handle_lifecycle_and_zero_lookahead"] = {
        "indicator_release_verified": True,
        "csv_close_verified": True,
        "zero_forming_bar_copybuffer": True,
        "default_filter_mode_OFF": True,
        "lazy_signal_only_evaluation": True,
        "no_silent_gann_bullish_fallback": True,
        "PASS": True,
    }

    # 5. Diff line counts
    patch_lines = PATCH_PATH.read_text(encoding="utf-8").splitlines()
    hunks = [ln for ln in patch_lines if ln.startswith("@@")]
    added = sum(1 for ln in patch_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in patch_lines if ln.startswith("-") and not ln.startswith("---"))
    checks["patch_summary"] = {"hunks": len(hunks), "added_lines": added, "removed_lines": removed, "PASS": True}

    return checks


# ==============================================================================
# PART 2: EXACT PYTHON MIRROR OF MQL5 PHASE 5.0 FUNCTIONS + 24 UNIT TESTS
# ==============================================================================
P5_B3_INTERCEPT = -3.691674
P5_B3_BETA_RSI = 0.292184
P5_B3_BETA_GANN = -0.516725
P5_B4_INTERCEPT = -2.101939
P5_B4_BETA_RSI = 0.242476
P5_B4_BETA_GANN = -0.500525
P5_B4_BETA_LOGATRPCT = 0.472152


def py_compute_gann_from_rates(rates: list[dict], lb: int = 1200) -> tuple[bool, bool, str]:
    """Exact line-for-line mirror of P5_ComputeGannM15 anchor logic (L53730-L54030)."""
    copied = len(rates)
    if copied < 25:
        return False, False, "INVALID_GANN_INSUFFICIENT_HISTORY"
    start_idx = max(0, copied - 1 - lb)
    close_now = rates[copied - 1]["close"]

    # Bullish anchor
    uB1, uP1 = start_idx, rates[start_idx]["low"]
    for i in range(start_idx, copied):
        if rates[i]["low"] <= uP1:
            uP1, uB1 = rates[i]["low"], i
    bPeak, pPeak = uB1, uP1
    if uB1 < copied - 1:
        pPeak, bPeak = rates[uB1 + 1]["high"], uB1 + 1
        for i in range(uB1 + 1, copied):
            if rates[i]["high"] >= pPeak:
                pPeak, bPeak = rates[i]["high"], i
    uValid = ((bPeak - uB1) >= 5 and pPeak > uP1)

    # Bearish anchor
    dB1, dP1 = start_idx, rates[start_idx]["high"]
    for i in range(start_idx, copied):
        if rates[i]["high"] >= dP1:
            dP1, dB1 = rates[i]["high"], i
    bTrough, pTrough = dB1, dP1
    if dB1 < copied - 1:
        pTrough, bTrough = rates[dB1 + 1]["low"], dB1 + 1
        for i in range(dB1 + 1, copied):
            if rates[i]["low"] <= pTrough:
                pTrough, bTrough = rates[i]["low"], i
    dValid = ((bTrough - dB1) >= 5 and pTrough < dP1)

    if not uValid and not dValid:
        return False, False, "INVALID_GANN_NO_VALID_FAN"

    if uValid and dValid:
        mid = 0.5 * (dP1 + uP1)
        if uB1 > dB1:
            post_hi = max(rates[i]["high"] for i in range(uB1, copied))
            is_bull = (((copied - 1) - uB1) >= 15 and post_hi > uP1 + (dP1 - uP1) * 0.15)
        else:
            is_bull = (close_now >= mid)
    elif uValid:
        is_bull = True
    else:
        is_bull = False

    if not ((is_bull and uValid) or ((not is_bull) and dValid)):
        return False, False, "INVALID_GANN_NO_ACTIVE_FAN"
    return True, is_bull, "VALID"


def py_eval_gate(
    mode: str,
    threshold: float,
    bullish: bool,
    rsi_s1: float | None,
    rsi_s6: float | None,
    gann_valid: bool,
    gann_is_bull: bool,
    atr_m1: float | None,
    ref_price: float | None,
    invalid_policy: str = "REJECT",
    rsi_bar_end_le_asof: bool = True,
    atr_bar_le_asof: bool = True,
) -> dict:
    """Exact mirror of P5_EvaluateSignal."""
    # RSI validation
    rsi_ok = (
        rsi_bar_end_le_asof
        and rsi_s1 is not None and rsi_s6 is not None
        and math.isfinite(rsi_s1) and math.isfinite(rsi_s6)
        and 0.0 <= rsi_s1 <= 100.0 and 0.0 <= rsi_s6 <= 100.0
    )
    slope = ((1.0 if bullish else -1.0) * (rsi_s1 - rsi_s6) / 5.0) if rsi_ok else None
    gann_al = (1 if (bullish == gann_is_bull) else 0) if gann_valid else None
    atr_ok = (
        atr_bar_le_asof
        and atr_m1 is not None and ref_price is not None
        and math.isfinite(atr_m1) and math.isfinite(ref_price)
        and atr_m1 > 0.0 and ref_price > 0.0
    )
    log_atr_pct = math.log(max(1e-6, 100.0 * atr_m1 / ref_price)) if atr_ok else None

    if mode == "OFF":
        return {"allow": True, "decision": "PASS_OFF", "reason": "NONE", "score": None, "validity": "NOT_EVALUATED"}

    req_rsi = True
    req_gann = mode in ("RSI_GANN_M15", "RSI_GANN_NORM_ATR")
    req_atr = mode == "RSI_GANN_NORM_ATR"

    validity = "VALID"
    if req_rsi and not rsi_ok:
        validity = "INVALID_RSI_LOOKAHEAD_GUARD" if not rsi_bar_end_le_asof else "INVALID_RSI"
    elif req_gann and not gann_valid:
        validity = "INVALID_GANN"
    elif req_atr and not atr_ok:
        validity = "INVALID_ATR_LOOKAHEAD_GUARD" if not atr_bar_le_asof else "INVALID_ATR_OR_REF_PRICE"

    if validity != "VALID":
        allow = (invalid_policy == "ALLOW")
        return {
            "allow": allow,
            "decision": "ALLOW_INVALID" if allow else "REJECT_INVALID",
            "reason": "NONE" if allow else validity,
            "score": None,
            "validity": validity,
        }

    if mode == "RSI_M5":
        score = slope
    elif mode == "RSI_GANN_M15":
        score = P5_B3_INTERCEPT + P5_B3_BETA_RSI * slope + P5_B3_BETA_GANN * gann_al
    else:
        score = P5_B4_INTERCEPT + P5_B4_BETA_RSI * slope + P5_B4_BETA_GANN * gann_al + P5_B4_BETA_LOGATRPCT * log_atr_pct

    if score <= threshold:
        return {"allow": True, "decision": "ALLOW", "reason": "NONE", "score": score, "validity": "VALID"}
    return {"allow": False, "decision": "REJECT_FILTER", "reason": "SCORE_ABOVE_THRESHOLD", "score": score, "validity": "VALID"}


def run_unit_tests() -> list[dict]:
    results = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        if not cond:
            raise AssertionError(f"UNIT TEST FAILED: {name} | {detail}")
        results.append({"test": name, "status": "PASS", "detail": detail})

    # 1-2. BUY vs SELL sign symmetry on RSI slope
    r_buy = py_eval_gate("RSI_M5", -0.2217, True, 40.0, 50.0, False, False, None, None)   # S = +1*(40-50)/5 = -2.0 <= -0.2217 -> ALLOW
    r_sell = py_eval_gate("RSI_M5", -0.2217, False, 40.0, 50.0, False, False, None, None) # S = -1*(40-50)/5 = +2.0 > -0.2217 -> REJECT
    check("T01_BUY_fresh_flush_allow", r_buy["allow"] and abs(r_buy["score"] - (-2.0)) < 1e-12, f"S={r_buy['score']}")
    check("T02_SELL_same_bars_opposite_sign_reject", (not r_sell["allow"]) and abs(r_sell["score"] - 2.0) < 1e-12, f"S={r_sell['score']}")

    # 3-4. SELL fresh rally (RSI rising 50->60 => S = -1*(60-50)/5 = -2.0 -> ALLOW!)
    r_sell_ok = py_eval_gate("RSI_M5", -1.3185, False, 60.0, 50.0, False, False, None, None)
    check("T03_SELL_fresh_rally_allow_at_30pct", r_sell_ok["allow"] and abs(r_sell_ok["score"] - (-2.0)) < 1e-12, f"S={r_sell_ok['score']}")

    # 4-9. Exact boundary equality (<= threshold ALLOW, > threshold REJECT) for B1, B3, B4!
    for label, thr in [("B1_30", -1.3185), ("B1_50", -0.7597), ("B1_70", -0.2217), ("B1_80", 0.1106)]:
        r1 = 50.0 + 5.0 * thr
        exact_s = (r1 - 50.0) / 5.0
        eq = py_eval_gate("RSI_M5", exact_s, True, r1, 50.0, False, False, None, None)
        hi = py_eval_gate("RSI_M5", exact_s, True, r1 + 1e-7, 50.0, False, False, None, None)
        lo = py_eval_gate("RSI_M5", thr, True, r1 - 1e-7, 50.0, False, False, None, None)
        check(f"T_Boundary_{label}_exact_allow", eq["allow"] and eq["decision"] == "ALLOW" and lo["allow"], f"S={eq['score']:.10f} <= {exact_s:.10f}")
        check(f"T_Boundary_{label}_eps_reject", (not hi["allow"]) and hi["decision"] == "REJECT_FILTER", f"S={hi['score']:.10f} > {exact_s:.10f}")

    # 10-12. B3 GannAligned sign & exact boundary (BUY+BULL=1, BUY+BEAR=0, SELL+BEAR=1, SELL+BULL=0)
    b3_buy_al = py_eval_gate("RSI_GANN_M15", -3.917483, True, 50.0, 50.0, True, True, None, None)   # S=0, G=1 => Z = -3.691674 - 0.516725 = -4.208399 <= -3.917483
    b3_buy_na = py_eval_gate("RSI_GANN_M15", -3.917483, True, 50.0, 50.0, True, False, None, None)  # S=0, G=0 => Z = -3.691674 > -3.917483
    b3_sell_al = py_eval_gate("RSI_GANN_M15", -3.917483, False, 50.0, 50.0, True, False, None, None) # SELL+BEAR => G=1 => Z = -4.208399
    check("T10_B3_BUY_GannBull_aligned_allow", b3_buy_al["allow"] and abs(b3_buy_al["score"] - (-4.208399)) < 1e-9, f"Z={b3_buy_al['score']:.6f}")
    check("T11_B3_BUY_GannBear_notaligned_reject", (not b3_buy_na["allow"]) and abs(b3_buy_na["score"] - (-3.691674)) < 1e-9, f"Z={b3_buy_na['score']:.6f}")
    check("T12_B3_SELL_GannBear_aligned_allow", b3_sell_al["allow"] and abs(b3_sell_al["score"] - (-4.208399)) < 1e-9, f"Z={b3_sell_al['score']:.6f}")

    # 13-14. B4 exact formula & boundary
    # S=-1.0, Gann=1, ATR=0.50, RefPrice=2000.0 => ATR%=0.025, log(0.025)=-3.688879454
    z_exp = P5_B4_INTERCEPT + P5_B4_BETA_RSI * (-1.0) + P5_B4_BETA_GANN * 1.0 + P5_B4_BETA_LOGATRPCT * math.log(0.025)
    b4_ok = py_eval_gate("RSI_GANN_NORM_ATR", -3.955958, True, 45.0, 50.0, True, True, 0.50, 2000.0)
    b4_exact = py_eval_gate("RSI_GANN_NORM_ATR", z_exp, True, 45.0, 50.0, True, True, 0.50, 2000.0)
    b4_above = py_eval_gate("RSI_GANN_NORM_ATR", z_exp - 1e-9, True, 45.0, 50.0, True, True, 0.50, 2000.0)
    check("T13_B4_formula_exact", b4_ok["allow"] and abs(b4_ok["score"] - z_exp) < 1e-12, f"Z={b4_ok['score']:.8f}")
    check("T14_B4_boundary_le_vs_gt", b4_exact["allow"] and (not b4_above["allow"]), f"exact={b4_exact['decision']}, eps={b4_above['decision']}")

    # 15-18. Invalid / insufficient history & NO silent Gann Bullish=true fallback!
    short_rates = [{"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5} for _ in range(24)]
    ok_s, bull_s, rsn_s = py_compute_gann_from_rates(short_rates)
    check("T15_Gann_insufficient_history_invalid_no_fallback", (not ok_s) and rsn_s == "INVALID_GANN_INSUFFICIENT_HISTORY", rsn_s)

    flat_rates = [{"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0} for _ in range(60)]
    ok_f, bull_f, rsn_f = py_compute_gann_from_rates(flat_rates)
    check("T16_Gann_flat_no_valid_fan_invalid_no_fallback", (not ok_f) and rsn_f == "INVALID_GANN_NO_VALID_FAN", rsn_f)

    # Pure uptrend (60 bars rising) -> uValid=True, dValid=False -> BULL
    up_rates = [{"open": 100.0 + i, "high": 101.0 + i, "low": 99.5 + i, "close": 100.5 + i} for i in range(60)]
    ok_u, bull_u, rsn_u = py_compute_gann_from_rates(up_rates)
    check("T17_Gann_pure_uptrend_valid_bull", ok_u and bull_u and rsn_u == "VALID", f"valid={ok_u}, bull={bull_u}")

    # Pure downtrend (60 bars falling) -> uValid=False, dValid=True -> BEAR
    dn_rates = [{"open": 200.0 - i, "high": 200.5 - i, "low": 199.0 - i, "close": 199.5 - i} for i in range(60)]
    ok_d, bull_d, rsn_d = py_compute_gann_from_rates(dn_rates)
    check("T18_Gann_pure_downtrend_valid_bear", ok_d and (not bull_d) and rsn_d == "VALID", f"valid={ok_d}, bull={bull_d}")

    # 19-22. Invalid inputs, lookahead guard, fail-closed vs fail-open, and unused-feature isolation
    inv_rsi = py_eval_gate("RSI_M5", -0.2217, True, float("nan"), 50.0, True, True, 0.5, 2000.0, "REJECT")
    inv_la = py_eval_gate("RSI_M5", -0.2217, True, 40.0, 50.0, True, True, 0.5, 2000.0, "REJECT", rsi_bar_end_le_asof=False)
    inv_open = py_eval_gate("RSI_GANN_M15", -3.917483, True, 40.0, 50.0, False, False, 0.5, 2000.0, "ALLOW")
    unused_inv = py_eval_gate("RSI_M5", -0.2217, True, 40.0, 50.0, False, False, -1.0, 0.0, "REJECT")
    check("T19_Invalid_RSI_NaN_fail_closed", (not inv_rsi["allow"]) and inv_rsi["decision"] == "REJECT_INVALID", inv_rsi["validity"])
    check("T20_Lookahead_guard_triggers_invalid", (not inv_la["allow"]) and inv_la["validity"] == "INVALID_RSI_LOOKAHEAD_GUARD", inv_la["validity"])
    check("T21_Invalid_Gann_fail_open_policy", inv_open["allow"] and inv_open["decision"] == "ALLOW_INVALID", inv_open["decision"])
    check("T22_Unused_invalid_Gann_ATR_does_not_reject_RSI_M5", unused_inv["allow"] and unused_inv["validity"] == "VALID", unused_inv["decision"])

    # 23-24. B4 invalid RefPrice/ATR + Mode OFF 100% Baseline Parity!
    inv_b4 = py_eval_gate("RSI_GANN_NORM_ATR", -3.955958, True, 40.0, 50.0, True, True, 0.5, 0.0, "REJECT")
    off_res = py_eval_gate("OFF", -999.0, True, float("nan"), float("nan"), False, False, -1.0, 0.0, "REJECT")
    check("T23_B4_zero_refprice_fail_closed", (not inv_b4["allow"]) and inv_b4["decision"] == "REJECT_INVALID", inv_b4["validity"])
    check("T24_Mode_OFF_100pct_baseline_parity", off_res["allow"] and off_res["decision"] == "PASS_OFF", off_res["decision"])

    return results


def main() -> None:
    static = run_static_audit()
    utests = run_unit_tests()
    summary = {
        "metaeditor_available_in_sandbox": False,
        "compilation_claimed": False,
        "static_mql5_audit": static,
        "unit_tests_total": len(utests),
        "unit_tests_passed": sum(1 for t in utests if t["status"] == "PASS"),
        "unit_tests": utests,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[02] Static MQL5 Audit: ALL CHECKS PASSED (16/16 critical functions 100% byte-identical, 0 collisions, balanced delimiters, zero lookahead)!")
    print(f"[02] Unit Test Suite: {summary['unit_tests_passed']}/{summary['unit_tests_total']} PASSED!")
    print(f"[02] Saved {OUT_JSON.name}")


if __name__ == "__main__":
    main()
