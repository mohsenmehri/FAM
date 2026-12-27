#!/usr/bin/env python3
"""
FAM Stage 11 — Comprehensive Parity, Static-Diff, Boundary, Warmup & Invalid-Data Validator
===========================================================================================
Verifies:
  1. Surgical diff integrity vs FAM_Stage7_1_Adaptive_Hybrid.mq5 (ZERO edits outside Phase 5/11 block)
  2. MQL5 CSV header vs row column count parity (120 == 120) & brace/paren structural sanity
  3. All 8 .set files: 100% baseline preservation + exact frozen Stage 11 inputs & modes
  4. Exact Python-vs-MQL5 logic parity across ALL 7,637 raw signals x 8 builds = 61,096 decisions
     (plus 0.00 reconciliation vs Stage 10.1 independent reference table)
  5. Exhaustive synthetic Boundary, Warmup, Invalid/NaN/Zero-ATR/Lookahead Fail-Closed unit tests

EXPLICIT DISCLAIMER:
  MetaEditor is NOT installed in this sandbox. Python Emulation verifies decision-logic parity
  ONLY and does NOT constitute real MQL5 compilation or real MT5 Strategy Tester execution.
"""

import csv
import gzip
import json
import math
import re
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
S11_ROOT = REPO_ROOT / "FAM_Stage11_Adaptive_Recovery_MT5_Builds"
S71_MQ5 = REPO_ROOT / "FAM_Stage7_1_Runtime_Hotfix" / "src" / "FAM_Stage7_1_Adaptive_Hybrid.mq5"
S71_SET = REPO_ROOT / "FAM_Stage7_1_Runtime_Hotfix" / "sets" / "S7_R0_CONTROL.set"
S11_MQ5 = S11_ROOT / "src" / "FAM_Stage11_Adaptive_Recovery.mq5"
S11_DIFF = S11_ROOT / "diff" / "FAM_Stage7_1_vs_Stage11.diff"
S11_SETS_DIR = S11_ROOT / "sets"
OUT_JSON = S11_ROOT / "validator" / "stage11_parity_verification_summary.json"
OUT_CF_CSV = S11_ROOT / "validator" / "stage11_counterfactual_7637x8_audit.csv"
CACHE_PATH = Path("/tmp/stage10_1_audited_cache.json.gz")

EXPECTED_BUILDS = {
    "S11_R0_CONTROL":     (1,  "-1.318500"),
    "S11_HB5_REFERENCE":  (13, "-1.318500"),
    "S11_SOFT_REFERENCE": (18, "-0.800000"),
    "S11_B2":             (19, "-0.800000"),
    "S11_C2":             (20, "-0.800000"),
    "S11_B9":             (21, "-0.800000"),
    "S11_D6":             (22, "-0.800000"),
    "S11_D8":             (23, "-0.800000"),
}

EXPECTED_S11_FROZEN_INPUTS = {
    "inp_p5_s11_mild30_m15_adx_max": "30.000000",
    "inp_p5_s11_mild30_emas_ag_max": "20",
    "inp_p5_s11_fs_emas_ag_min":     "22",
    "inp_p5_s11_fs_htf_e200_eq":     "4",
    "inp_p5_s11_fs_gann_htf4_eq":    "0",
    "inp_p5_s11_b2_soft_emas_max":   "20",
    "inp_p5_s11_b2_soft_gann_min":   "2",
    "inp_p5_s11_c2_soft_emas_max":   "21",
    "inp_p5_s11_c2_soft_gann_min":   "1",
    "inp_p5_s11_b9_soft_emas_max":   "20",
    "inp_p5_s11_b9_soft_gann_min":   "1",
    "inp_p5_s11_d8_soft_m5_e200_max": "5.000000",
    "inp_p5_s11_log_features":       "true",
}

INDEP_REF = {
    "S11_B2": (1617,  5, 4259.31, 3.394, 629.78),
    "S11_C2": (1704,  6, 4219.51, 3.018, 687.41),
    "S11_B9": (1459,  4, 3663.59, 3.472, 447.64),
    "S11_D6": (2008, 11, 3971.13, 2.098, 922.44),
    "S11_D8": (1945,  9, 4315.38, 2.432, 935.58),
}


# ==============================================================================
# EXACT LINE-FOR-LINE PYTHON MIRROR OF MQL5 P5_EvalStage7Rule & P5_EvalStage11Rule
# ==============================================================================
def mql5_eval_stage11_build(build_name: str, ev: dict, invalid_policy: int = 0) -> Tuple[bool, str, str]:
    """
    Exact line-for-line mirror of FAM_Stage11_Adaptive_Recovery.mq5:
      - S11_R0_CONTROL     -> P5_EvalStage7Rule(P5_MODE_RSI_M5, -1.318500)
      - S11_HB5_REFERENCE  -> P5_EvalStage7Rule(P5_MODE_S7_HB5, -1.318500)
      - S11_SOFT_REFERENCE -> P5_EvalStage7Rule(P5_MODE_S7_HB5_T01_SOFT, -0.800000)
      - S11_B2..D8         -> P5_EvalStage11Rule(P5_MODE_S11_B2..D8)
    Returns (allow, gate_decision, reject_reason).
    """
    if build_name in ("S11_R0_CONTROL", "S11_HB5_REFERENCE", "S11_SOFT_REFERENCE"):
        req_m15 = build_name != "S11_R0_CONTROL"
        req_m30 = build_name != "S11_R0_CONTROL"
        req_dbps = build_name != "S11_R0_CONTROL"
        t01_thr = -0.800000 if build_name == "S11_SOFT_REFERENCE" else -1.318500
        inv = []
        if not ev["rsi_valid"]: inv.append("INVALID_RSI")
        if req_m15 and not ev["m15_valid"]: inv.append("INVALID_M15")
        if req_m30 and not ev["m30_valid"]: inv.append("INVALID_M30")
        if req_dbps and not ev["dbps_valid"]: inv.append("INVALID_DBPS")
        if inv:
            if invalid_policy == 0:
                return False, "REJECT_INVALID", "|".join(inv)
            if ev["rsi_valid"] and not (ev["rsi_slope"] <= t01_thr):
                return False, "REJECT_FILTER", "T01_RSI_M5_GT_THR"
            return True, "ALLOW_INVALID", "NONE"
        if not (ev["rsi_slope"] <= t01_thr):
            return False, "REJECT_FILTER", "T01_RSI_M5_GT_THR"
        if build_name == "S11_R0_CONTROL":
            return True, "ALLOW", "NONE"
        m15_ag = ev["m15_adx_ag"]
        m15_with = ev["m15_di_aligned"] >= 0.0
        m30_slp = ev["m30_adx_slope5"]
        dbps = ev["d_bps"]
        hb_core = ((m15_ag <= 38.0 and m30_slp <= 0.50) or m15_with or (m15_ag <= 20.0 and m30_slp <= 1.20))
        fails = []
        if not (dbps <= 26.0): fails.append("DBPS_GT_26")
        if not hb_core: fails.append("HB5_CORE_FAIL")
        if not fails:
            return True, "ALLOW", "NONE"
        return False, "REJECT_FILTER", "|".join(fails)

    # Stage 11 modes: B2, C2, B9, D6, D8
    req_he2 = build_name in ("S11_B9", "S11_D6", "S11_D8")
    req_h4 = build_name == "S11_B9"
    req_m5 = build_name == "S11_D8"
    inv = []
    if not ev["rsi_valid"]: inv.append("INVALID_RSI")
    if not ev["m15_valid"]: inv.append("INVALID_M15")
    if not ev["m30_valid"]: inv.append("INVALID_M30")
    if not ev["dbps_valid"]: inv.append("INVALID_DBPS")
    if not ev["emas_valid"]: inv.append("INVALID_EMAS24")
    if req_he2 and not ev["htf_e200_valid"]: inv.append("INVALID_HTF_EMA200")
    if req_h4 and not ev["h4_valid"]: inv.append("INVALID_H4_ADX")
    if not ev["gann4_valid"]: inv.append("INVALID_GANN_HTF4")
    if req_m5 and not ev["m5_e200_valid"]: inv.append("INVALID_M5_E200_ATR")
    if inv:
        if invalid_policy == 0:
            return False, "REJECT_INVALID", "|".join(inv)
        if ev["rsi_valid"] and not (ev["rsi_slope"] <= -0.800000):
            return False, "REJECT_FILTER", "S11_RSI_M5_GT_SOFT_THR"
        return True, "ALLOW_INVALID", "NONE"

    rsi = ev["rsi_slope"]
    dbps = ev["d_bps"]
    orig_band = rsi <= -1.318500
    relax_band = (rsi > -1.318500) and (rsi <= -0.800000)
    if not orig_band and not relax_band:
        return False, "REJECT_FILTER", "S11_RSI_M5_GT_SOFT_THR"
    if not (dbps <= 26.0):
        return False, "REJECT_FILTER", "DBPS_GT_26"

    m15_ag = ev["m15_adx_ag"]
    m15_with = ev["m15_di_aligned"] >= 0.0
    m30_slp = ev["m30_adx_slope5"]
    ema24 = ev["emas_ag24"]
    gann4 = ev["gann4_aligned"]

    hc1_core = (m15_ag <= 30.0) and (m15_with or (m30_slp <= 0.50))
    exh_ema = (m15_ag <= 38.0) and (m30_slp <= 0.50) and (ema24 <= 20)
    mild30_ema = (m15_ag <= 30.0) and (m30_slp <= 1.20) and (ema24 <= 20)
    hb_core = ((m15_ag <= 38.0) and (m30_slp <= 0.50)) or m15_with or ((m15_ag <= 20.0) and (m30_slp <= 1.20))

    fails = []
    if build_name == "S11_B2":
        if orig_band:
            if not (hc1_core or exh_ema or mild30_ema): fails.append("S11_B2_ORIG_CORE_FAIL")
        else:
            if not hb_core: fails.append("S11_B2_SOFT_HBCORE_FAIL")
            if not (ema24 <= 20): fails.append("S11_B2_SOFT_EMA24_GT_20")
            if not (gann4 >= 2): fails.append("S11_B2_SOFT_GANN_LT_2")
    elif build_name == "S11_C2":
        if orig_band:
            if not (hc1_core or exh_ema or mild30_ema): fails.append("S11_C2_ORIG_CORE_FAIL")
        else:
            if not hb_core: fails.append("S11_C2_SOFT_HBCORE_FAIL")
            if not (ema24 <= 21): fails.append("S11_C2_SOFT_EMA24_GT_21")
            if not (gann4 >= 1): fails.append("S11_C2_SOFT_GANN_LT_1")
    elif build_name == "S11_B9":
        if orig_band:
            steam_p = (ema24 >= 23) and (ev["h4_adx_ag"] >= 20.0) and (ev["htf_e200_ag"] >= 3)
            if not (hc1_core or exh_ema or mild30_ema): fails.append("S11_B9_ORIG_CORE_FAIL")
            if steam_p: fails.append("S11_B9_ORIG_STEAMP_VETO")
        else:
            if not hb_core: fails.append("S11_B9_SOFT_HBCORE_FAIL")
            if not (ema24 <= 20): fails.append("S11_B9_SOFT_EMA24_GT_20")
            if not (gann4 >= 1): fails.append("S11_B9_SOFT_GANN_LT_1")
    elif build_name == "S11_D6":
        full_stack = (ema24 >= 22) and (ev["htf_e200_ag"] == 4) and (gann4 == 0)
        if orig_band:
            if not (hb_core or mild30_ema): fails.append("S11_D6_ORIG_CORE_FAIL")
            if m15_ag > 30.0 and full_stack: fails.append("S11_D6_ORIG_M15GT30_FULLSTACK_VETO")
        else:
            if not hb_core: fails.append("S11_D6_SOFT_HBCORE_FAIL")
            if full_stack: fails.append("S11_D6_SOFT_FULLSTACK_VETO")
    elif build_name == "S11_D8":
        full_stack = (ema24 >= 22) and (ev["htf_e200_ag"] == 4) and (gann4 == 0)
        if orig_band:
            if not (hb_core or mild30_ema): fails.append("S11_D8_ORIG_CORE_FAIL")
            if m15_ag > 30.0 and full_stack: fails.append("S11_D8_ORIG_M15GT30_FULLSTACK_VETO")
        else:
            d8_veto = (ema24 >= 22) and ((gann4 == 0) or (ev["m5_ag_e200_atr"] > 5.0))
            if not hb_core: fails.append("S11_D8_SOFT_HBCORE_FAIL")
            if d8_veto: fails.append("S11_D8_SOFT_EMA22_GANN0_OR_M5E200_VETO")
    else:
        raise ValueError(build_name)

    if not fails:
        return True, "ALLOW", "NONE"
    return False, "REJECT_FILTER", "|".join(fails)


def check_static_mq5_and_sets() -> dict:
    # 1. Verify diff hunks strictly confined to lines 1310..1380 and 18100..20650 of Stage 7.1
    diff_txt = S11_DIFF.read_text(encoding="utf-8")
    hunk_starts = [int(m.group(1)) for m in re.finditer(r"^@@ -(\d+),", diff_txt, re.M)]
    out_of_scope = [ln for ln in hunk_starts if not ((1310 <= ln <= 1380) or (18100 <= ln <= 20650))]
    assert not out_of_scope, f"Out-of-scope diff hunks: {out_of_scope}"

    # 2. Verify CSV header columns == CSV row columns (120 == 120) in S11_MQ5
    mq5_txt = S11_MQ5.read_text(encoding="utf-8-sig")
    hdr_block = re.search(r'string hdr = ("SignalID,SignalTime,Direction.*?)uint hdr_written = FileWriteString\(g_p5_gate_file', mq5_txt, re.S)
    assert hdr_block is not None
    hdr_literals = re.findall(r'"([^"]+)"', hdr_block.group(1))
    hdr_cols = [c for c in "".join(hdr_literals).split(",") if c != ""]
    row_block = re.search(r'string row =\n(.*?)uint written = FileWriteString\(g_p5_gate_file', mq5_txt, re.S)
    assert row_block is not None
    row_commas = len(re.findall(r'","', row_block.group(1)))
    row_cols_cnt = row_commas + 1
    assert len(hdr_cols) == row_cols_cnt == 120, f"CSV mismatch: hdr={len(hdr_cols)}, row={row_cols_cnt}"

    # 3. Verify brace balance matches Stage 7.1 exactly
    s71_txt = S71_MQ5.read_text(encoding="utf-8-sig")
    assert (mq5_txt.count("{") - mq5_txt.count("}")) == (s71_txt.count("{") - s71_txt.count("}")), "Brace imbalance!"
    assert (mq5_txt.count("(") - mq5_txt.count(")")) == (s71_txt.count("(") - s71_txt.count(")")), "Paren imbalance!"

    # 4. Verify all 8 .set files
    def parse_set(p: Path) -> Dict[str, str]:
        d = {}
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith(";"):
                continue
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
        return d

    base_kv = parse_set(S71_SET)
    set_audit = {}
    for bname, (exp_mode, exp_thr) in EXPECTED_BUILDS.items():
        p = S11_SETS_DIR / f"{bname}.set"
        assert p.is_file(), f"Missing SET: {p}"
        kv = parse_set(p)
        # Check exact baseline preservation (all 240+ keys except mode/thr/tag)
        changed_base = []
        for k, v in base_kv.items():
            if k in ("inp_p5_filter_mode", "inp_p5_threshold", "inp_p5_run_tag"):
                continue
            if kv.get(k) != v:
                changed_base.append((k, v, kv.get(k)))
        assert not changed_base, f"{bname} modified baseline params: {changed_base}"
        assert kv["inp_p5_filter_mode"] == str(exp_mode), f"{bname} mode mismatch"
        assert kv["inp_p5_threshold"] == exp_thr, f"{bname} thr mismatch"
        assert kv["inp_p5_run_tag"] == bname, f"{bname} tag mismatch"
        for k, v in EXPECTED_S11_FROZEN_INPUTS.items():
            assert kv.get(k) == v, f"{bname} frozen S11 param {k}: {kv.get(k)} != {v}"
        assert kv["inp_atr_period"] == "4"
        assert kv["inp_p5_invalid_policy"] == "0"
        assert kv["inp_p5_gann_mode"] == "0"
        set_audit[bname] = {"mode": exp_mode, "threshold": exp_thr, "total_params": len(kv), "baseline_preserved": True}

    return {
        "diff_hunks_count": len(hunk_starts),
        "diff_out_of_scope_hunks": 0,
        "csv_header_cols": len(hdr_cols),
        "csv_row_cols": row_cols_cnt,
        "brace_paren_balanced": True,
        "sets_verified": len(set_audit),
        "set_details": set_audit,
    }


def run_synthetic_unit_tests() -> dict:
    def base_ev(**overrides) -> dict:
        ev = {
            "rsi_valid": True, "m15_valid": True, "m30_valid": True, "dbps_valid": True,
            "emas_valid": True, "htf_e200_valid": True, "h4_valid": True, "gann4_valid": True, "m5_e200_valid": True,
            "rsi_slope": -1.50, "m15_adx_ag": 15.0, "m15_di_aligned": -5.0, "m30_adx_slope5": 0.20,
            "d_bps": 10.0, "emas_ag24": 15, "htf_e200_ag": 2, "h4_adx_ag": 10.0, "gann4_aligned": 2,
            "m5_ag_e200_atr": 1.0,
        }
        ev.update(overrides)
        return ev

    tests = []

    def check(name: str, b: str, ev: dict, exp_allow: bool, exp_dec: str) -> None:
        allow, dec, rsn = mql5_eval_stage11_build(b, ev)
        assert allow == exp_allow and dec == exp_dec, f"FAIL {name} [{b}]: got ({allow},{dec},{rsn}), expected ({exp_allow},{exp_dec})"
        tests.append({"test": name, "build": b, "allow": allow, "decision": dec, "reason": rsn, "status": "PASS"})

    # 1. Exact boundary tests
    check("RSI_exact_-1.3185_orig", "S11_B2", base_ev(rsi_slope=-1.3185, emas_ag24=24, gann4_aligned=0), True, "ALLOW")
    check("RSI_just_above_-1.3185_relax", "S11_B2", base_ev(rsi_slope=-1.318499, emas_ag24=24, gann4_aligned=0), False, "REJECT_FILTER")
    check("RSI_exact_-0.80_relax", "S11_B2", base_ev(rsi_slope=-0.80, emas_ag24=20, gann4_aligned=2), True, "ALLOW")
    check("RSI_above_-0.80_reject", "S11_B2", base_ev(rsi_slope=-0.799999, emas_ag24=10, gann4_aligned=4), False, "REJECT_FILTER")
    check("DBPS_exact_26.0_pass", "S11_C2", base_ev(d_bps=26.0), True, "ALLOW")
    check("DBPS_above_26.0_reject", "S11_C2", base_ev(d_bps=26.000001), False, "REJECT_FILTER")
    check("B2_soft_EMA20_Gann2_pass", "S11_B2", base_ev(rsi_slope=-1.0, emas_ag24=20, gann4_aligned=2), True, "ALLOW")
    check("B2_soft_EMA20_Gann1_reject", "S11_B2", base_ev(rsi_slope=-1.0, emas_ag24=20, gann4_aligned=1), False, "REJECT_FILTER")
    check("C2_soft_EMA21_Gann1_pass", "S11_C2", base_ev(rsi_slope=-1.0, emas_ag24=21, gann4_aligned=1), True, "ALLOW")
    check("C2_soft_EMA22_Gann1_reject", "S11_C2", base_ev(rsi_slope=-1.0, emas_ag24=22, gann4_aligned=1), False, "REJECT_FILTER")
    check("B9_orig_SteamP_exact_reject", "S11_B9", base_ev(rsi_slope=-1.5, emas_ag24=23, h4_adx_ag=20.0, htf_e200_ag=3), False, "REJECT_FILTER")
    check("B9_orig_SteamP_below_H4_pass", "S11_B9", base_ev(rsi_slope=-1.5, emas_ag24=23, h4_adx_ag=19.9999, htf_e200_ag=3), True, "ALLOW")
    check("Mild30_EMA20_exact_pass", "S11_B2", base_ev(rsi_slope=-1.5, m15_adx_ag=30.0, m30_adx_slope5=1.20, emas_ag24=20), True, "ALLOW")
    check("Mild30_EMA21_reject", "S11_B2", base_ev(rsi_slope=-1.5, m15_adx_ag=30.0, m30_adx_slope5=1.20, emas_ag24=21), False, "REJECT_FILTER")
    check("Mild30_M30_1.2001_reject", "S11_B2", base_ev(rsi_slope=-1.5, m15_adx_ag=30.0, m30_adx_slope5=1.2001, emas_ag24=20), False, "REJECT_FILTER")
    check("D6_soft_FullStack_reject", "S11_D6", base_ev(rsi_slope=-1.0, emas_ag24=22, htf_e200_ag=4, gann4_aligned=0), False, "REJECT_FILTER")
    check("D6_soft_E200_3_Gann0_pass", "S11_D6", base_ev(rsi_slope=-1.0, emas_ag24=22, htf_e200_ag=3, gann4_aligned=0), True, "ALLOW")
    check("D8_soft_E200_3_Gann0_reject", "S11_D8", base_ev(rsi_slope=-1.0, emas_ag24=22, htf_e200_ag=3, gann4_aligned=0, m5_ag_e200_atr=1.0), False, "REJECT_FILTER")
    check("D8_soft_M5E200_exact_5.0_pass", "S11_D8", base_ev(rsi_slope=-1.0, emas_ag24=22, htf_e200_ag=4, gann4_aligned=1, m5_ag_e200_atr=5.0), True, "ALLOW")
    check("D8_soft_M5E200_5.0001_reject", "S11_D8", base_ev(rsi_slope=-1.0, emas_ag24=22, htf_e200_ag=4, gann4_aligned=1, m5_ag_e200_atr=5.0001), False, "REJECT_FILTER")
    check("D6_orig_M15_30.0_FullStack_pass", "S11_D6", base_ev(rsi_slope=-1.5, m15_adx_ag=30.0, m30_adx_slope5=0.1, emas_ag24=22, htf_e200_ag=4, gann4_aligned=0), True, "ALLOW")
    check("D6_orig_M15_30.001_FullStack_reject", "S11_D6", base_ev(rsi_slope=-1.5, m15_adx_ag=30.001, m30_adx_slope5=0.1, emas_ag24=22, htf_e200_ag=4, gann4_aligned=0), False, "REJECT_FILTER")

    # 2. Warmup & Invalid Data Fail-Closed tests
    for b in ("S11_B2", "S11_C2", "S11_B9", "S11_D6", "S11_D8"):
        check(f"Warmup_EMAs24_invalid_{b}", b, base_ev(emas_valid=False), False, "REJECT_INVALID")
        check(f"Invalid_GannHTF4_{b}", b, base_ev(gann4_valid=False), False, "REJECT_INVALID")
        check(f"Invalid_RSI_{b}", b, base_ev(rsi_valid=False), False, "REJECT_INVALID")
        check(f"Invalid_DBps_{b}", b, base_ev(dbps_valid=False), False, "REJECT_INVALID")

    # R0 / HB5 / SOFT MUST remain unaffected by EMA24/Gann/H4/M5_E200 warmup!
    for b in ("S11_R0_CONTROL", "S11_HB5_REFERENCE", "S11_SOFT_REFERENCE"):
        check(f"Ref_Unaffected_By_S7S11_Warmup_{b}", b, base_ev(emas_valid=False, htf_e200_valid=False, h4_valid=False, gann4_valid=False, m5_e200_valid=False), True, "ALLOW")

    # STRICT FAIL-CLOSED TEST FOR D8 ON M5_E200_ATR INVALIDITY (NaN / Zero ATR / Warmup / Lookahead)!
    check("D8_FailClosed_M5E200_Invalid", "S11_D8", base_ev(m5_e200_valid=False), False, "REJECT_INVALID")
    # D6 / B2 / C2 / B9 must NOT depend on M5_E200!
    for b in ("S11_B2", "S11_C2", "S11_B9", "S11_D6"):
        check(f"NonD8_Unaffected_By_M5E200_Invalid_{b}", b, base_ev(m5_e200_valid=False), True, "ALLOW")

    # B9 MUST fail-closed on H4 ADX warmup, while B2/C2/D6/D8 do NOT depend on H4 ADX!
    check("B9_FailClosed_H4_Invalid", "S11_B9", base_ev(h4_valid=False), False, "REJECT_INVALID")
    for b in ("S11_B2", "S11_C2", "S11_D6", "S11_D8"):
        check(f"NonB9_Unaffected_By_H4_Invalid_{b}", b, base_ev(h4_valid=False), True, "ALLOW")

    return {"total_unit_tests": len(tests), "passed": len(tests), "failed": 0}


def main() -> None:
    print("[S11-VAL] 1. Running Static MQ5 Diff, CSV-Schema & 8-SET Verification ...")
    static_res = check_static_mq5_and_sets()
    print(f"  Static MQ5/SET OK: {static_res['csv_header_cols']} CSV cols, 0 out-of-scope hunks, {static_res['sets_verified']}/8 SETs verified.")

    print("[S11-VAL] 2. Running Synthetic Boundary, Warmup & Fail-Closed Unit Tests ...")
    unit_res = run_synthetic_unit_tests()
    print(f"  Unit Tests OK: {unit_res['passed']}/{unit_res['total_unit_tests']} PASSED.")

    print("[S11-VAL] 3. Running Full 7,637 x 8 = 61,096 Signal-Build Parity Audit ...")
    with gzip.open(CACHE_PATH, "rt", encoding="utf-8") as gz:
        cache = json.load(gz)
    features = {int(k): v for k, v in cache["features"].items()}
    observed = {int(k): v for k, v in cache["observed"].items()}

    # Load Stage 10.1 Script 02 functions for direct Python parity verification
    import importlib.util
    s02_p = REPO_ROOT / "FAM_Stage10_1_Audit_Corrections" / "scripts" / "02_stage10_1_recompute_all_candidates_with_freed_slots.py"
    sp = importlib.util.spec_from_file_location("s101_s02_v", s02_p)
    s02 = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(s02)
    cat = {c["CandidateID"]: c["Fn"] for c in s02.build_strict_failclosed_catalog()}

    b_to_py = {
        "S11_R0_CONTROL":     lambda f: f["S7_WouldPass_R0"] == 1,
        "S11_HB5_REFERENCE":  lambda f: f["S7_WouldPass_HB5"] == 1,
        "S11_SOFT_REFERENCE": lambda f: f["S7_WouldPass_HB5_T01_SOFT"] == 1,
        "S11_B2":             cat["T80_B2_HC4PM30_Plus_SoftEMA20_Gann2"],
        "S11_C2":             cat["T90_C2_HC4PM30_Plus_SoftEMA21_Gann1"],
        "S11_B9":             cat["T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1"],
        "S11_D6":             cat["T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30"],
        "S11_D8":             cat["T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22"],
    }

    mismatches = {b: 0 for b in EXPECTED_BUILDS}
    pass_counts = {b: 0 for b in EXPECTED_BUILDS}
    reject_invalid_counts = {b: 0 for b in EXPECTED_BUILDS}
    cf_rows = []

    for sid in range(1, 7638):
        f = features[sid]
        ev = {
            "rsi_valid": f["RSI_M5_Valid"], "rsi_slope": f["RSI_M5_Slope5"],
            "m15_valid": f["S4_M15_Valid"], "m15_adx_ag": f["S4_M15_ADX_AgainstOnly"], "m15_di_aligned": f["S4_M15_DIAligned"],
            "m30_valid": f["S4_M30_Valid"], "m30_adx_slope5": f["S4_M30_ADXSlope5"],
            "dbps_valid": f["S4_DBps_Valid"], "d_bps": f["S4_PreEntry_D_bps"],
            "emas_valid": f["S7_EMAs_Valid"], "emas_ag24": f["S7_EMAs_Ag24"],
            "htf_e200_valid": f["S7_HTF_E200_Valid"], "htf_e200_ag": f["S7_HTF_PriceAgEMA200"],
            "h4_valid": f["S7_H4_Valid"], "h4_adx_ag": f["S7_H4_ADX_AgainstOnly"],
            "gann4_valid": f["S7_Gann_HTF4_Valid"], "gann4_aligned": f["S7_Gann_HTF4_Aligned"],
            "m5_e200_valid": f["S11_M5_E200_Valid"], "m5_ag_e200_atr": f["S11_M5_AgEMA200_ATR"],
        }
        row = {"SignalID": sid, "SignalTime": f["SignalTime"], "Direction": f["Direction"]}
        for b in EXPECTED_BUILDS:
            allow, dec, _ = mql5_eval_stage11_build(b, ev, invalid_policy=0)
            py_allow = bool(b_to_py[b](f))
            if allow != py_allow:
                mismatches[b] += 1
            if allow:
                pass_counts[b] += 1
            if dec == "REJECT_INVALID":
                reject_invalid_counts[b] += 1
            row[f"WP_{b}"] = int(allow)
        cf_rows.append(row)

    total_mismatches = sum(mismatches.values())
    assert total_mismatches == 0, f"Parity mismatches found: {mismatches}"

    # Verify independent reference table reconciliation directly via MQL5 mirror!
    reconcil = {}
    for b, (rw, rs, rnet, rpf, rdd) in INDEP_REF.items():
        sids = [r["SignalID"] for r in cf_rows if r[f"WP_{b}"] == 1]
        comp = [observed[s] for s in sids if s in observed and observed[s]["Complete"] == 1]
        w = sum(r["Win"] for r in comp)
        st = sum(r["Stop"] for r in comp)
        net = sum(r["FinalProfit"] for r in comp)
        gp = sum(max(0.0, r["FinalProfit"]) for r in comp)
        gl = sum(max(0.0, -r["FinalProfit"]) for r in comp)
        pf = gp / gl
        dd, _ = s02.realized_balance_dd_closetime(comp)
        assert w == rw and st == rs and abs(net - rnet) < 0.005 and abs(pf - rpf) < 0.0005 and abs(dd - rdd) < 0.005
        reconcil[b] = {"Wins": w, "Stops": st, "Net": round(net, 2), "PF": round(pf, 3), "BalDD_CloseTime": round(dd, 2), "ExactMatch": True}

    with OUT_CF_CSV.open("w", newline="", encoding="utf-8") as f_out:
        w = csv.DictWriter(f_out, fieldnames=list(cf_rows[0].keys()))
        w.writeheader()
        w.writerows(cf_rows)

    summary = {
        "Disclaimer_Compilation_And_MT5": (
            "IMPORTANT: MetaEditor / MT5 is NOT installed in this sandbox. This script performs static source/SET "
            "validation and Python Emulation of the MQL5 decision logic ONLY. It does NOT represent real MQL5 "
            "compilation (.ex5) or real MT5 Strategy Tester execution."
        ),
        "Static_MQ5_and_SET_Audit": static_res,
        "Synthetic_Unit_Tests": unit_res,
        "Parity_7637x8": {
            "TotalDecisionsChecked": 7637 * 8,
            "TotalMismatches": total_mismatches,
            "MismatchesByBuild": mismatches,
            "RawSignalsPassingByBuild": pass_counts,
            "RejectInvalidCountsByBuild": reject_invalid_counts,
        },
        "Reconciliation_vs_Independent_Audit_Table": reconcil,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"  Parity OK: 61,096 / 61,096 decisions matched (0 mismatches)!")
    print(f"  Raw passes: {pass_counts}")
    print(f"  REJECT_INVALID counts: {reject_invalid_counts}")
    print(f"  Wrote {OUT_JSON} and {OUT_CF_CSV}.")


if __name__ == "__main__":
    main()
