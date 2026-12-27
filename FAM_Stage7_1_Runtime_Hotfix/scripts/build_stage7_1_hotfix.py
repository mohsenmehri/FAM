#!/usr/bin/env python3
"""
FAM Stage 7.1 — Runtime Initialization Hotfix Deterministic Builder

Fixes the MT5 real-runtime OnInit & Feature Computation bug observed on Stage 7 (commit 0e9c6eb):
  - Core OnInit (L49407) initializes g_tf[0] with PERIOD_CURRENT (enum 0).
  - STimeframeData::Initialize (L7849) stores timeframe = PERIOD_CURRENT (0) directly.
  - Stage 7 compared g_tf[0].timeframe (0) != PERIOD_M1 (1) in BOTH:
      (a) P5_Init (L18527) -> instant INIT_FAILED for S7_HC4 / S7_HB4_STEAM / S7_HC6_STEAM
      (b) P5_ComputeStage7EMAs24 (L19259) -> INVALID_EMA_TF_MISMATCH_M1 on 100% of signals
          (affecting diagnostic S7_EMAs_* & 3 EMA-dependent counterfactual columns on the other 8 builds).

Hotfix Scope (STRICTLY inside Stage 7 layer; ZERO core EA / filter / threshold changes!):
  1. Adds pure helper P5_ResolveEffectiveTF(tf) -> (tf == PERIOD_CURRENT ? (ENUM_TIMEFRAMES)_Period : tf).
  2. Fixes P5_Init() to validate ALL 24 EMA handles (4 EMAs x 6 TFs) using resolved effective TFs
     (Fail-Closed on wrong chart TF or any invalid EMA handle) + logs S7Hotfix=7.1|MainEffTF|EMA24Handles.
  3. Fixes P5_ComputeStage7EMAs24() to resolve effective TF before comparison (Fail-Closed + Zero-Lookahead preserved).
  4. Hardens P5_Init() H4 check & P5_ComputeStage7H4Adx() to use P5_ResolveEffectiveTF uniformly.
"""

from __future__ import annotations

import csv
import difflib
import hashlib
from pathlib import Path
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
HOTFIX_ROOT = SCRIPT_DIR.parent
REPO_ROOT = HOTFIX_ROOT.parent

STAGE4_MQ5 = REPO_ROOT / "FAM_Stage4_MT5_Research_Builds" / "src" / "FAM_Stage4_Research_Filters.mq5"
STAGE7_ROOT = REPO_ROOT / "FAM_Stage7_Adaptive_Hybrid_MT5_Builds"
STAGE7_MQ5 = STAGE7_ROOT / "src" / "FAM_Stage7_Adaptive_Hybrid.mq5"
STAGE7_SETS = STAGE7_ROOT / "sets"
STAGE7_INIS = STAGE7_ROOT / "tester_ini"

EXPECTED_STAGE4_SHA = "6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589"
EXPECTED_STAGE7_SHA = "af71f4ab240b2680139ffc486370df7262b965df5c6f9037580240e3e3cf9831"

OUT_SRC_DIR = HOTFIX_ROOT / "src"
OUT_DIFF_DIR = HOTFIX_ROOT / "diff"
OUT_SETS_DIR = HOTFIX_ROOT / "sets"
OUT_INI_DIR = HOTFIX_ROOT / "tester_ini"
OUT_RES_DIR = HOTFIX_ROOT / "results"

BUILDS = [
    ("S7_R0_CONTROL",   1,  -1.3185, False, "CORE_REQUIRED",            "Anchor_Control"),
    ("S7_R1_REFERENCE", 6,  -1.3185, False, "CORE_REQUIRED",            "Anchor_Ref"),
    ("S7_HC1",          10, -1.3185, False, "CORE_REQUIRED",            "Conservative"),
    ("S7_HC4",          11, -1.3185, True,  "CORE_REQUIRED",            "Conservative"),
    ("S7_HB1",          12, -1.3185, False, "CORE_REQUIRED",            "Balanced"),
    ("S7_HB5",          13, -1.3185, False, "CORE_REQUIRED",            "Balanced"),
    ("S7_HHR2",         14, -1.3185, False, "CORE_REQUIRED",            "HighRetention"),
    ("S7_HB4_STEAM",    15, -1.3185, True,  "SUPPLEMENTAL_RESEARCH",    "Balanced"),
    ("S7_HC6_STEAM",    16, -1.3185, True,  "SUPPLEMENTAL_RESEARCH",    "Conservative"),
    ("S7_HB1_NO_DBPS",  17, -1.3185, False, "SUPPLEMENTAL_ABLATION",    "Ablation"),
    ("S7_HB5_T01_SOFT", 18, -0.8000, False, "EXPLORATORY_T01_RECOVERY", "Exploratory"),
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


PATCHES: List[Tuple[str, str, str]] = [
    # Hunk 1: Add pure effective-timeframe resolver helper right before P5_Init()
    (
        "P5_ResolveEffectiveTF_Helper",
        r"""bool P5_NeedS7GannHTF4() { return (P5_ReqS7GannHTF4()  || P5_NeedS7Diag()); }

bool P5_Init()""",
        r"""bool P5_NeedS7GannHTF4() { return (P5_ReqS7GannHTF4()  || P5_NeedS7Diag()); }

// Stage 7.1 Runtime Hotfix: Resolve PERIOD_CURRENT (0) strictly to effective chart period (_Period).
// Preserves Fail-Closed enforcement: on M1 chart PERIOD_CURRENT -> PERIOD_M1 (PASS);
// on any non-M1 chart (M5/M15/M30/H1/H4) PERIOD_CURRENT -> non-M1 != PERIOD_M1 (FAIL-CLOSED).
ENUM_TIMEFRAMES P5_ResolveEffectiveTF(const ENUM_TIMEFRAMES tf)
{
   return (tf == PERIOD_CURRENT ? (ENUM_TIMEFRAMES)_Period : tf);
}

bool P5_Init()""",
    ),
    # Hunk 2: Fix P5_Init Stage 7 EMA24 + H4 ADX verification using P5_ResolveEffectiveTF & full 24-handle check
    (
        "P5_Init_EffectiveTF_And_24Handles",
        r"""   // Stage 7 required handles verification (strictly per active mode; ZERO impact on R0/R1/HC1/HB1/HB5/HHR2/HB1_NO_DBPS!)
   if(P5_ReqS7EMAs())
   {
      const ENUM_TIMEFRAMES exp_tfs[6] = {PERIOD_M1, PERIOD_M5, PERIOD_M15, PERIOD_M30, PERIOD_H1, PERIOD_H4};
      for(int t = 0; t < TF_COUNT; t++)
      {
         if(g_tf[t].timeframe != exp_tfs[t] ||
            g_tf[t].handle_ema_20 == INVALID_HANDLE || g_tf[t].handle_ema_50 == INVALID_HANDLE ||
            g_tf[t].handle_ema_100 == INVALID_HANDLE || g_tf[t].handle_ema_200 == INVALID_HANDLE)
         {
            Print("PHASE5_INIT_ERROR|Required Stage 7 EMA handles or timeframe slot invalid at tf_idx=", t);
            return false;
         }
      }
   }
   if(P5_ReqS7H4Adx() && (g_tf[TF_IDX_H4].timeframe != PERIOD_H4 || g_tf[TF_IDX_H4].handle_adx == INVALID_HANDLE))
   {
      Print("PHASE5_INIT_ERROR|Required g_tf[H4].handle_adx is INVALID_HANDLE or timeframe mismatch");
      return false;
   }""",
        r"""   // Stage 7.1 Runtime Hotfix: Resolve effective timeframes (PERIOD_CURRENT -> _Period) & verify ALL 24 EMA handles.
   // Strictly Fail-Closed for modes where P5_ReqS7EMAs()==true; ZERO init abort impact on R0/R1/HC1/HB1/HB5/HHR2/HB1_NO_DBPS/HB5_T01_SOFT!
   int s7_ema24_valid_handles = 0;
   {
      const ENUM_TIMEFRAMES exp_tfs[6] = {PERIOD_M1, PERIOD_M5, PERIOD_M15, PERIOD_M30, PERIOD_H1, PERIOD_H4};
      for(int t = 0; t < TF_COUNT; t++)
      {
         const ENUM_TIMEFRAMES raw_tf = g_tf[t].timeframe;
         const ENUM_TIMEFRAMES eff_tf = P5_ResolveEffectiveTF(raw_tf);
         const bool tf_ok   = (eff_tf == exp_tfs[t]);
         const bool h20_ok  = (g_tf[t].handle_ema_20  != INVALID_HANDLE);
         const bool h50_ok  = (g_tf[t].handle_ema_50  != INVALID_HANDLE);
         const bool h100_ok = (g_tf[t].handle_ema_100 != INVALID_HANDLE);
         const bool h200_ok = (g_tf[t].handle_ema_200 != INVALID_HANDLE);
         if(tf_ok)
         {
            if(h20_ok)  s7_ema24_valid_handles++;
            if(h50_ok)  s7_ema24_valid_handles++;
            if(h100_ok) s7_ema24_valid_handles++;
            if(h200_ok) s7_ema24_valid_handles++;
         }
         if(!tf_ok || !h20_ok || !h50_ok || !h100_ok || !h200_ok)
         {
            if(P5_ReqS7EMAs())
            {
               Print("PHASE5_INIT_ERROR|Required Stage 7 EMA handles or effective timeframe invalid|tf_idx=", t,
                     "|RawTF=", EnumToString(raw_tf), "|EffTF=", EnumToString(eff_tf),
                     "|ExpTF=", EnumToString(exp_tfs[t]), "|ChartPeriod=", EnumToString((ENUM_TIMEFRAMES)_Period),
                     "|H20=", (h20_ok ? "OK" : "INVALID"), "|H50=", (h50_ok ? "OK" : "INVALID"),
                     "|H100=", (h100_ok ? "OK" : "INVALID"), "|H200=", (h200_ok ? "OK" : "INVALID"));
               return false;
            }
            else if(P5_NeedS7EMAs())
            {
               Print("PHASE5_DIAG_WARN|Stage7_EMA_Slot_Invalid_DiagOnly|tf_idx=", t,
                     "|RawTF=", EnumToString(raw_tf), "|EffTF=", EnumToString(eff_tf),
                     "|ExpTF=", EnumToString(exp_tfs[t]), "|TradingUnaffected=YES");
            }
         }
      }
      if(P5_ReqS7EMAs() && s7_ema24_valid_handles != 24)
      {
         Print("PHASE5_INIT_ERROR|Required Stage 7 EMA handle count incomplete|Valid=", s7_ema24_valid_handles, "|Expected=24");
         return false;
      }
   }
   if(P5_ReqS7H4Adx())
   {
      const ENUM_TIMEFRAMES eff_h4 = P5_ResolveEffectiveTF(g_tf[TF_IDX_H4].timeframe);
      if(eff_h4 != PERIOD_H4 || g_tf[TF_IDX_H4].handle_adx == INVALID_HANDLE)
      {
         Print("PHASE5_INIT_ERROR|Required g_tf[H4].handle_adx is INVALID_HANDLE or effective timeframe mismatch|EffTF=",
               EnumToString(eff_h4), "|ExpTF=PERIOD_H4");
         return false;
      }
   }""",
    ),
    # Hunk 3: Add Stage 7.1 hotfix telemetry tag to PHASE5_GATE_INIT log line
    (
        "P5_Init_Telemetry_Tag",
        r"""               "|S7LogFeats=", (inp_p5_s7_log_features ? "true" : "false"),
               "|CSV=", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\Files\\", g_p5_csv_filename);""",
        r"""               "|S7LogFeats=", (inp_p5_s7_log_features ? "true" : "false"),
               "|S7Hotfix=7.1|MainEffTF=", TFToStr(P5_ResolveEffectiveTF(g_tf[0].timeframe)),
               "|EMA24Handles=", IntegerToString(s7_ema24_valid_handles), "/24",
               "|CSV=", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\Files\\", g_p5_csv_filename);""",
    ),
    # Hunk 4: Fix P5_ComputeStage7EMAs24 & harden P5_ComputeStage7H4Adx with P5_ResolveEffectiveTF
    (
        "P5_ComputeStage7EMAs24_EffectiveTF",
        r"""   for(int t = 0; t < TF_COUNT; t++)
   {
      ENUM_TIMEFRAMES tf = exp_tfs[t];
      if(g_tf[t].timeframe != tf)
      {
         if(first_err == "") first_err = "INVALID_EMA_TF_MISMATCH_" + tf_names[t];
         tf_summary += (t == 0 ? "" : "|") + "NA";
         continue;
      }""",
        r"""   for(int t = 0; t < TF_COUNT; t++)
   {
      const ENUM_TIMEFRAMES tf     = exp_tfs[t];
      const ENUM_TIMEFRAMES eff_tf = P5_ResolveEffectiveTF(g_tf[t].timeframe);
      if(eff_tf != tf)
      {
         if(first_err == "") first_err = "INVALID_EMA_TF_MISMATCH_" + tf_names[t];
         tf_summary += (t == 0 ? "" : "|") + "NA";
         continue;
      }""",
    ),
    (
        "P5_ComputeStage7H4Adx_EffectiveTF",
        r"""   const int h4       = g_tf[TF_IDX_H4].handle_adx;
   const int adx_p    = MathMax(2, inp_adx_period);
   if(g_tf[TF_IDX_H4].timeframe != PERIOD_H4 || h4 == INVALID_HANDLE)
      { ev.s7_h4_reason = "INVALID_H4_ADX_HANDLE"; return; }""",
        r"""   const int h4                 = g_tf[TF_IDX_H4].handle_adx;
   const int adx_p              = MathMax(2, inp_adx_period);
   const ENUM_TIMEFRAMES eff_h4 = P5_ResolveEffectiveTF(g_tf[TF_IDX_H4].timeframe);
   if(eff_h4 != PERIOD_H4 || h4 == INVALID_HANDLE)
      { ev.s7_h4_reason = "INVALID_H4_ADX_HANDLE"; return; }""",
    ),
]


def parse_kv(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        s = line.strip()
        if not s or s.startswith(";") or s.startswith("[") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.split("||")[0].strip()
    return out


def build_mq5() -> Tuple[Path, Path, Path, str]:
    assert STAGE4_MQ5.exists(), f"Missing frozen Stage 4 base: {STAGE4_MQ5}"
    assert STAGE7_MQ5.exists(), f"Missing Stage 7 base: {STAGE7_MQ5}"
    assert sha256_file(STAGE4_MQ5) == EXPECTED_STAGE4_SHA, "Stage 4 base SHA mismatch!"
    assert sha256_file(STAGE7_MQ5) == EXPECTED_STAGE7_SHA, "Stage 7 base SHA mismatch!"

    raw_bytes = STAGE7_MQ5.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf"), "Stage 7 MQ5 missing UTF-8 BOM"
    s7_text = raw_bytes.decode("utf-8-sig")

    patched = s7_text
    for name, old, new in PATCHES:
        cnt = patched.count(old)
        assert cnt == 1, f"Hotfix hunk '{name}' expected 1 match, found {cnt}"
        patched = patched.replace(old, new, 1)

    OUT_SRC_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIFF_DIR.mkdir(parents=True, exist_ok=True)

    out_mq5 = OUT_SRC_DIR / "FAM_Stage7_1_Adaptive_Hybrid.mq5"
    out_mq5.write_bytes(b"\xef\xbb\xbf" + patched.encode("utf-8"))

    # Byte-exact immutability checks against Stage 7 (0e9c6eb)
    s7_lines = s7_text.splitlines()
    s71_lines = patched.splitlines()
    assert s7_lines[:18450] == s71_lines[:18450], "Modified lines BEFORE Stage 7.1 hotfix window!"
    anchor_after = "// Stage 7: Strictly causal single-TF Gann Fan alignment helper"
    i7 = next(i for i, l in enumerate(s7_lines) if l.startswith(anchor_after))
    i71 = next(i for i, l in enumerate(s71_lines) if l.startswith(anchor_after))
    assert s7_lines[i7:] == s71_lines[i71:], "Modified lines AFTER P5_ComputeStage7H4Adx!"

    # Write surgical diff vs Stage 7 (0e9c6eb)
    diff_s7 = "".join(difflib.unified_diff(
        s7_text.splitlines(keepends=True),
        patched.splitlines(keepends=True),
        fromfile="FAM_Stage7_Adaptive_Hybrid.mq5 (commit 0e9c6eb)",
        tofile="FAM_Stage7_1_Adaptive_Hybrid.mq5 (Stage 7.1 Hotfix)",
        n=3,
    ))
    diff_s7_path = OUT_DIFF_DIR / "FAM_Stage7_vs_Stage7_1.diff"
    diff_s7_path.write_text(diff_s7, encoding="utf-8")

    # Write cumulative diff vs frozen Stage 4 (6cb35d8d)
    s4_text = STAGE4_MQ5.read_text(encoding="utf-8-sig")
    diff_s4 = "".join(difflib.unified_diff(
        s4_text.splitlines(keepends=True),
        patched.splitlines(keepends=True),
        fromfile="FAM_Stage4_Research_Filters.mq5 (FROZEN Stage 4 Base)",
        tofile="FAM_Stage7_1_Adaptive_Hybrid.mq5 (Stage 7.1 Hotfix)",
        n=3,
    ))
    diff_s4_path = OUT_DIFF_DIR / "FAM_Stage4_vs_Stage7_1.diff"
    diff_s4_path.write_text(diff_s4, encoding="utf-8")

    print(f"  Built {out_mq5.name}: {len(s71_lines):,} lines (+{len(s71_lines)-len(s7_lines)} net vs Stage 7), SHA256={sha256_file(out_mq5)}")
    print(f"  Verified 100.00% BYTE-EXACT parity vs Stage 7 across lines 1..18450 and {len(s7_lines)-i7:,} trailing lines (including ALL rules & core EA)!")
    return out_mq5, diff_s7_path, diff_s4_path, diff_s7


def build_sets_and_inis() -> List[dict]:
    OUT_SETS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_INI_DIR.mkdir(parents=True, exist_ok=True)
    audit_rows: List[dict] = []

    for bid, exp_mode, exp_thr, req_ema, tier, fam in BUILDS:
        src_set = STAGE7_SETS / f"{bid}.set"
        dst_set = OUT_SETS_DIR / f"{bid}.set"
        raw_set = src_set.read_bytes()
        dst_set.write_bytes(raw_set)  # 100% byte-identical copy of verified Stage 7 .set!

        skv = parse_kv(dst_set)
        act_mode = int(skv["inp_p5_filter_mode"])
        act_tag = skv["inp_p5_run_tag"]
        act_thr = float(skv["inp_p5_threshold"])
        assert act_mode == exp_mode, f"{bid}.set mode mismatch: {act_mode} != {exp_mode}"
        assert act_tag == bid, f"{bid}.set run_tag mismatch: {act_tag} != {bid}"
        assert abs(act_thr - exp_thr) < 1e-9, f"{bid}.set threshold mismatch: {act_thr} != {exp_thr}"

        # Update .ini to point cleanly to FAM_Stage7_1\FAM_Stage7_1_Adaptive_Hybrid (keeping ForwardMode=0!)
        src_ini = STAGE7_INIS / f"{bid}_tester.ini"
        ini_txt = src_ini.read_text(encoding="utf-8-sig")
        ini_txt_71 = (
            ini_txt
            .replace("FAM Stage 7 Pinned", "FAM Stage 7.1 Hotfix Pinned")
            .replace(r"Expert=FAM_Stage7\FAM_Stage7_Adaptive_Hybrid", r"Expert=FAM_Stage7_1\FAM_Stage7_1_Adaptive_Hybrid")
            .replace(r"Report=Reports\FAM_Stage7\\", r"Report=Reports\FAM_Stage7_1\\")
        )
        dst_ini = OUT_INI_DIR / f"{bid}_tester.ini"
        dst_ini.write_text(ini_txt_71, encoding="utf-8")
        ikv = parse_kv(dst_ini)
        assert ikv["ForwardMode"] == "0"
        assert ikv["Expert"] == r"FAM_Stage7_1\FAM_Stage7_1_Adaptive_Hybrid"
        assert ikv["ExpertParameters"] == f"{bid}.set"

        audit_rows.append({
            "BuildID": bid,
            "Tier": tier,
            "Family": fam,
            "Expected_Mode": exp_mode,
            "Actual_SET_Mode": act_mode,
            "Actual_SET_RunTag": act_tag,
            "Actual_SET_Threshold": f"{act_thr:.6f}",
            "SET_Matches_Stage7_ByteExact": (sha256_file(src_set) == sha256_file(dst_set)),
            "SET_SHA256": sha256_file(dst_set),
            "INI_Expert": ikv["Expert"],
            "INI_ExpertParameters": ikv["ExpertParameters"],
            "INI_ForwardMode": ikv["ForwardMode"],
            "Verdict": "PASS",
        })

    OUT_RES_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_RES_DIR / "02_stage7_1_set_and_ini_audit.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(audit_rows[0].keys()))
        w.writeheader()
        w.writerows(audit_rows)

    print(f"  Verified & exported 11 byte-exact .set files and 11 ForwardMode=0 Stage 7.1 .ini files!")
    return audit_rows


def build_impact_matrix() -> None:
    rows = []
    for bid, mode, thr, req_ema, tier, fam in BUILDS:
        if req_ema:
            oninit = "CRASHED_INIT_FAILED (OnInit=1, tf_idx=0 PERIOD_CURRENT!=PERIOD_M1)"
            trade_impact = "DID_NOT_RUN (blocked at OnInit before tick 1)"
            diag_impact = "NO_CSV_PRODUCED"
            rerun = "YES_MANDATORY"
            reason = "P5_ReqS7EMAs()==true caused immediate INIT_FAILED in Stage 7 (0e9c6eb); must run for the first time with Stage 7.1."
        elif bid == "S7_R0_CONTROL":
            oninit = "PASSED (P5_ReqS7EMAs()==false)"
            trade_impact = "ZERO_IMPACT (0.00% change to trades/Net/PF/Stops/EqDD; R0 requires ONLY RSI_M5)"
            diag_impact = "S7_EMAs_Valid=0 (M1=NA, ValidCnt=20/24); S7_WouldPass_HC4/HB4_STEAM/HC6_STEAM forced to 0; all other 8 CF cols & S7_H4 & S7_Gann & S7_HTF_E200 unaffected"
            rerun = "OPTIONAL_FOR_CLEAN_MASTER_CSV"
            reason = "Real trade P&L/anchor numbers are 100% valid as-is; re-run ONLY if a single master R0 SignalGate CSV with 24/24 EMAs & all 11 counterfactuals populated is desired."
        elif bid == "S7_HB5":
            oninit = "PASSED when S7_HB5.set (mode=13) loaded; CRASHED ONLY if S7_HC4.set (mode=11) was mistakenly loaded!"
            trade_impact = "ZERO_IMPACT when run with S7_HB5.set (mode=13)"
            diag_impact = "S7_EMAs_Valid=0 (M1=NA, ValidCnt=20/24); 3 EMA CF cols=0; active GateDecision==S7_WouldPass_HB5 100% exact"
            rerun = "NO_IF_MODE13_VERIFIED__YES_IF_HC4_SET_WAS_LOADED"
            reason = "S7_HB5 (mode=13) does not depend on EMAs. Submitted crash journal showed mode=11/S7_HC4 (wrong .set loaded); run S7_HB5.set (mode=13) if not yet run!"
        else:
            oninit = "PASSED (P5_ReqS7EMAs()==false)"
            trade_impact = "ZERO_IMPACT (0.00% change to trades/Net/PF/Stops/EqDD)"
            diag_impact = "S7_EMAs_Valid=0 (M1=NA, ValidCnt=20/24); S7_WouldPass_HC4/HB4_STEAM/HC6_STEAM forced to 0; active GateDecision==S7_WouldPass_<Build> 100% exact"
            rerun = "NO_REAL_TRADES_100PCT_VALID"
            reason = "Filter does not use EMAs24; real MT5 trades, Net, PF, Stops, Official EqDD, and RX_Features/Labels are mathematically identical under Stage 7 and Stage 7.1."

        rows.append({
            "BuildID": bid,
            "Mode": mode,
            "Threshold": f"{thr:.4f}",
            "Tier": tier,
            "Family": fam,
            "P5_ReqS7EMAs": str(req_ema),
            "Stage7_0e9c6eb_OnInit": oninit,
            "Real_Trade_Decision_Impact": trade_impact,
            "Diagnostic_CSV_Column_Impact": diag_impact,
            "Requires_ReRun_Stage7_1": rerun,
            "Engineering_Rationale": reason,
        })

    with (OUT_RES_DIR / "01_stage7_1_bug_impact_and_rerun_matrix.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("  Wrote results/01_stage7_1_bug_impact_and_rerun_matrix.csv!")


def write_diff_report(mq5_path: Path, diff_s7: str) -> None:
    n_add = sum(1 for l in diff_s7.splitlines() if l.startswith("+") and not l.startswith("+++"))
    n_del = sum(1 for l in diff_s7.splitlines() if l.startswith("-") and not l.startswith("---"))
    md = f"""# FAM Stage 7.1 Runtime Hotfix — Surgical Line-by-Line Diff Report

- **Base Stage 7 Source (commit `0e9c6eb`):** `FAM_Stage7_Adaptive_Hybrid.mq5` (`63,214` lines, `SHA-256: {EXPECTED_STAGE7_SHA}`)
- **Hotfixed Stage 7.1 Source:** `src/FAM_Stage7_1_Adaptive_Hybrid.mq5` (`{len(mq5_path.read_text(encoding='utf-8-sig').splitlines()):,}` lines, `SHA-256: {sha256_file(mq5_path)}`)
- **Delta vs Stage 7 (`0e9c6eb`):** `+{n_add}` added / `-{n_del}` removed lines (ONLY inside Stage 7 layer!)
- **Core EA / Filter / Threshold / Ladder / TP / $300 Stop Changes:** **ZERO (`0` lines modified)**

## Exact 5 Surgical Hunks (All Inside Stage 7 Layer)

1. **`P5_ResolveEffectiveTF(const ENUM_TIMEFRAMES tf)`** (inserted right before `P5_Init()`):
   - Pure one-line resolver: `return (tf == PERIOD_CURRENT ? (ENUM_TIMEFRAMES)_Period : tf);`
   - Resolves `g_tf[0].timeframe == PERIOD_CURRENT (0)` to `PERIOD_M1 (1)` on an M1 chart/tester, while STILL failing closed on any non-M1 chart (`M5/M15/M30/H1/H4 != PERIOD_M1`).
2. **`P5_Init()` Stage 7 EMA24 & H4 ADX Verification**:
   - Replaces raw `g_tf[t].timeframe != exp_tfs[t]` with `P5_ResolveEffectiveTF(g_tf[t].timeframe) != exp_tfs[t]`.
   - Explicitly counts and verifies ALL **24 EMA handles** (`EMA20/50/100/200` × 6 TFs `M1..H4`, `s7_ema24_valid_handles == 24`).
   - Preserves strict Fail-Closed (`return false`) when `P5_ReqS7EMAs()` is true (`S7_HC4`, `S7_HB4_STEAM`, `S7_HC6_STEAM`) and emits non-fatal diagnostic warning only (`TradingUnaffected=YES`) for non-EMA modes.
   - Replaces raw `g_tf[TF_IDX_H4].timeframe != PERIOD_H4` with `P5_ResolveEffectiveTF(g_tf[TF_IDX_H4].timeframe) != PERIOD_H4`.
3. **`P5_Init()` Telemetry Line (`PHASE5_GATE_INIT`)**:
   - Appends `|S7Hotfix=7.1|MainEffTF=<M1>|EMA24Handles=24/24` so MT5 UTF-16 journals unambiguously prove Stage 7.1 hotfix execution and full 24/24 handle health.
4. **`P5_ComputeStage7EMAs24()` Effective Timeframe Resolution**:
   - Replaces raw `if(g_tf[t].timeframe != tf)` with `const ENUM_TIMEFRAMES eff_tf = P5_ResolveEffectiveTF(g_tf[t].timeframe); if(eff_tf != tf)`.
   - Preserves strict `shift=1` (`P5_S7_CLOSED_SHIFT`), Zero-Lookahead `(t1 + tf_sec - 1) <= asof_time`, bar-shift guard, warmup guards, finite/non-`EMPTY_VALUE` guards, and Fail-Closed `-1` sentinel (`total_valid == 24`).
5. **`P5_ComputeStage7H4Adx()` Uniform Effective Timeframe Resolution**:
   - Replaces raw `if(g_tf[TF_IDX_H4].timeframe != PERIOD_H4 || h4 == INVALID_HANDLE)` with `P5_ResolveEffectiveTF(g_tf[TF_IDX_H4].timeframe) != PERIOD_H4 || h4 == INVALID_HANDLE`.

## Byte-Exact Immutability Proofs
- Lines `1..18450` vs Stage 7 (`0e9c6eb`): **100.00% BYTE-FOR-BYTE IDENTICAL**.
- All lines from `P5_ComputeStage7GannSingleTF` through EOF (`43,800+` lines, including `P5_EvalStage7Rule`, `ReferenceHandleSignal`, `OnInit`, divergence engine, pivots, lot sizing, ladder, TP, `$300` stop): **100.00% BYTE-FOR-BYTE IDENTICAL**.
"""
    (OUT_DIFF_DIR / "DIFF_REPORT_STAGE7_1_HOTFIX.md").write_text(md, encoding="utf-8")


def main() -> int:
    print("=== Building FAM Stage 7.1 Runtime Initialization Hotfix ===")
    mq5_path, diff_s7_path, diff_s4_path, diff_s7 = build_mq5()
    build_sets_and_inis()
    build_impact_matrix()
    write_diff_report(mq5_path, diff_s7)
    print("=== Stage 7.1 Build Complete! ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
