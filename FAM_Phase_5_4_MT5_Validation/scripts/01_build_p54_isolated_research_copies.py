#!/usr/bin/env python3
"""
FAM Phase 5.4 — Script 01: Isolated Research EA/SET/INI Builder & Static Integrity Auditor
------------------------------------------------------------------------------------------
Builds THREE 100%-isolated research copies from the untouched Phase 5.1 T01 reference:
  - Source (READ-ONLY): FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5
    Expected SHA-256  : 91c04d203dfe6c10bef03642a75ca09a2420cd761d4c7e142aecb39bf8f38f67
  - Control SET (RO)  : FAM_Research_5_0_Fix1/sets/T01_RSI_30.set
    Expected SHA-256  : 3a10fae56608ca5fefcb97ac9b377066b3c3fff9b92cf8fce8d62c7cfcfd7913

Isolated research outputs (ZERO mutation of original EA/SET or operational code):
  1) builds/P54_T01_CONTROL/   : FAM_P54_T01_CONTROL.mq5  + P54_T01_CONTROL.set  + P54_T01_CONTROL_tester.ini
  2) builds/P54_H5A_DI_LE5/    : FAM_P54_H5A_DI_LE5.mq5   + P54_H5A_DI_LE5.set   + P54_H5A_DI_LE5_tester.ini
  3) builds/P54_H4A_CONDGANN/  : FAM_P54_H4A_CONDGANN.mq5 + P54_H4A_CONDGANN.set + P54_H4A_CONDGANN_tester.ini

Non-negotiable invariants enforced and audited:
  - Originals remain byte-for-byte untouched.
  - ZERO lines changed in lot sizing, ladder steps, step spacing, TP, SL, exit logic, or divergence detection.
  - Pre-OrderSend candidate gates ONLY:
      * Mode 1 (T01_CONTROL): RSI_M5_Slope5 <= -1.318500  (100% Phase 5.1 T01 parity)
      * Mode 4 (H5A_DI_LE5) : (RSI_M5_Slope5 <= -1.318500) && (DI_AgainstCount <= 5)
      * Mode 5 (H4A_CONDGANN): (RSI_M5_Slope5 <= -1.318500) && ((RSI_M5_Slope5 <= -1.60) || (Gann_M15_Aligned == 1))
  - Closes the Phase 5.3 NOT_LOGGED_FOR_UNOPENED gap: evaluates & logs ALL 3 raw gate features
    (RSI_M5_Slope5, Gann_M15_Aligned, DI_AgainstCount + validity flags), concurrency state,
    active setup IDs, WouldAllowIfSlotFree, and Account Balance/Equity/Margin/FreeMargin/MarginLevel/Spread
    on EVERY raw signal BEFORE any early return (including DIRECTION, SESSION, CONCURRENCY, FILTER_REJECT)!
  - NOTE: This script prepares & statically audits the isolated sources. Real compilation (.ex5) and
    Strategy Tester execution MUST be performed in Windows MetaTrader 5 (Build 6410 / MetaEditor 5).
"""

from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import re
from datetime import datetime, timezone

REPO_ROOT = pathlib.Path("/home/user/FAM")
SRC_MQ5 = REPO_ROOT / "FAM_Research_5_0_Fix1" / "FAM_Research_5_0_Fix1.mq5"
SRC_SET = REPO_ROOT / "FAM_Research_5_0_Fix1" / "sets" / "T01_RSI_30.set"

EXPECTED_MQ5_SHA = "91c04d203dfe6c10bef03642a75ca09a2420cd761d4c7e142aecb39bf8f38f67"
EXPECTED_SET_SHA = "3a10fae56608ca5fefcb97ac9b377066b3c3fff9b92cf8fce8d62c7cfcfd7913"

P54_ROOT = REPO_ROOT / "FAM_Phase_5_4_MT5_Validation"
BUILDS_DIR = P54_ROOT / "builds"
PATCH_DIR = P54_ROOT / "patches"


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def replace_exact_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    assert cnt == 1, f"[{label}] Expected exactly 1 anchor match, found {cnt}!"
    return text.replace(old, new, 1)


def apply_p54_isolated_patch(src_text: str) -> str:
    """
    Apply surgical Phase 5.4 gate & complete raw-signal audit telemetry patch.
    Touches ONLY the Phase 5 Signal Quality Gate enum/struct/functions (lines ~1305..1335 & ~18100..18985).
    Zero edits to any lot, ladder, TP, SL, exit, or divergence logic.
    """
    # Detect line ending style of original file (CRLF vs LF) so diff stays 100% clean
    nl = "\r\n" if "\r\n" in src_text[:2000] else "\n"
    t = src_text.replace("\r\n", "\n")

    # PATCH 1: Add Phase 5.4 pre-OrderSend candidate modes (4 = H5A_DI_LE5, 5 = H4A_CONDGANN) to ENUM_P5_FILTER_MODE
    old_enum = """enum ENUM_P5_FILTER_MODE
{
   P5_MODE_OFF               = 0, // OFF (100% Baseline Execution Parity)
   P5_MODE_RSI_M5            = 1, // B1: RSI_M5 (Allow if S <= Threshold)
   P5_MODE_RSI_GANN_M15      = 2, // B3: RSI_GANN_M15 (Allow if Z <= Threshold)
   P5_MODE_RSI_GANN_NORM_ATR = 3  // B4: RSI_GANN_NORM_ATR (Allow if Z <= Threshold)
};"""
    new_enum = """enum ENUM_P5_FILTER_MODE
{
   P5_MODE_OFF               = 0, // OFF (100% Baseline Execution Parity)
   P5_MODE_RSI_M5            = 1, // B1: T01_CONTROL RSI_M5 (Allow if RSI_M5_Slope5 <= Threshold)
   P5_MODE_RSI_GANN_M15      = 2, // B3: RSI_GANN_M15 (Allow if Z <= Threshold)
   P5_MODE_RSI_GANN_NORM_ATR = 3, // B4: RSI_GANN_NORM_ATR (Allow if Z <= Threshold)
   P5_MODE_H5A_DI_LE5        = 4, // Phase 5.4 H5a: T01 AND (DI_AgainstCount <= 5) [Pre-OrderSend]
   P5_MODE_H4A_CONDGANN      = 5  // Phase 5.4 H4a: T01 AND ((RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1)) [Pre-OrderSend]
};"""
    t = replace_exact_once(t, old_enum, new_enum, "PATCH_1_ENUM")

    # PATCH 2: Extend SP5GateEval struct with 6-TF DI telemetry fields & P5_ModeName strings
    old_struct = """   bool     score_valid;
   double   risk_score;
   bool     req_valid;
   bool     allow;
   string   validity;
   string   gate_decision;
   string   reject_reason;

   void Reset()
   {
      rsi_evaluated      = false; rsi_valid  = false; rsi_s1 = 0.0; rsi_s6 = 0.0; rsi_slope = 0.0;
      rsi_t1             = 0;     rsi_t6     = 0;     rsi_reason = "NOT_EVALUATED";
      gann_evaluated     = false; gann_valid = false; gann_is_bull = false; gann_aligned = -1;
      gann_last_bar_time = 0;     gann_bars_used = 0; gann_reason = "NOT_EVALUATED";
      atr_evaluated      = false; atr_valid  = false; atr_m1 = 0.0; ref_price = 0.0; log_atr_pct = 0.0;
      atr_t1             = 0;     atr_reason = "NOT_EVALUATED";
      score_valid        = false; risk_score = 0.0;
      req_valid          = true;  allow      = true;
      validity           = "NOT_EVALUATED";
      gate_decision      = "BYPASSED";
      reject_reason      = "NONE";
   }
};

string P5_ModeName(const ENUM_P5_FILTER_MODE mode)
{
   if(mode == P5_MODE_RSI_M5)            return "RSI_M5";
   if(mode == P5_MODE_RSI_GANN_M15)      return "RSI_GANN_M15";
   if(mode == P5_MODE_RSI_GANN_NORM_ATR) return "RSI_GANN_NORM_ATR";
   return "OFF";
}"""
    new_struct = """   bool     di_evaluated;
   bool     di_valid;
   int      di_valid_tfs;
   int      di_against_count;
   int      di_with_count;
   string   di_tf_mask;
   string   di_reason;

   bool     score_valid;
   double   risk_score;
   bool     req_valid;
   bool     allow;
   string   validity;
   string   gate_decision;
   string   reject_reason;

   void Reset()
   {
      rsi_evaluated      = false; rsi_valid  = false; rsi_s1 = 0.0; rsi_s6 = 0.0; rsi_slope = 0.0;
      rsi_t1             = 0;     rsi_t6     = 0;     rsi_reason = "NOT_EVALUATED";
      gann_evaluated     = false; gann_valid = false; gann_is_bull = false; gann_aligned = -1;
      gann_last_bar_time = 0;     gann_bars_used = 0; gann_reason = "NOT_EVALUATED";
      atr_evaluated      = false; atr_valid  = false; atr_m1 = 0.0; ref_price = 0.0; log_atr_pct = 0.0;
      atr_t1             = 0;     atr_reason = "NOT_EVALUATED";
      di_evaluated       = false; di_valid   = false; di_valid_tfs = 0;
      di_against_count   = -1;    di_with_count = -1; di_tf_mask = ""; di_reason = "NOT_EVALUATED";
      score_valid        = false; risk_score = 0.0;
      req_valid          = true;  allow      = true;
      validity           = "NOT_EVALUATED";
      gate_decision      = "BYPASSED";
      reject_reason      = "NONE";
   }
};

string P5_ModeName(const ENUM_P5_FILTER_MODE mode)
{
   if(mode == P5_MODE_RSI_M5)            return "RSI_M5";
   if(mode == P5_MODE_RSI_GANN_M15)      return "RSI_GANN_M15";
   if(mode == P5_MODE_RSI_GANN_NORM_ATR) return "RSI_GANN_NORM_ATR";
   if(mode == P5_MODE_H5A_DI_LE5)        return "H5A_DI_LE5";
   if(mode == P5_MODE_H4A_CONDGANN)      return "H4A_CONDGANN";
   return "OFF";
}"""
    t = replace_exact_once(t, old_struct, new_struct, "PATCH_2_STRUCT_MODENAME")

    # PATCH 3: Update P5_Req*/P5_Need* helpers & expand CSV header cleanly (28 Phase 5.1 cols + 17 Phase 5.4 telemetry cols = 45 cols)
    old_req = """bool P5_ReqRsi()  { return (inp_p5_filter_mode != P5_MODE_OFF); }
bool P5_ReqGann() { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }
bool P5_ReqAtr()  { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }

bool P5_NeedRsiHandle() { return (P5_ReqRsi()  || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedGannEval()  { return (P5_ReqGann() || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedAtrHandle() { return (P5_ReqAtr()  || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }"""
    new_req = """bool P5_ReqRsi()  { return (inp_p5_filter_mode != P5_MODE_OFF); }
bool P5_ReqGann() { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR || inp_p5_filter_mode == P5_MODE_H4A_CONDGANN); }
bool P5_ReqAtr()  { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }
bool P5_ReqDi()   { return (inp_p5_filter_mode == P5_MODE_H5A_DI_LE5); }

bool P5_NeedRsiHandle() { return (P5_ReqRsi()  || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedGannEval()  { return (P5_ReqGann() || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedAtrHandle() { return (P5_ReqAtr()  || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedDiEval()    { return (P5_ReqDi()   || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }"""
    t = replace_exact_once(t, old_req, new_req, "PATCH_3_REQ_HELPERS")

    old_hdr = """         uint hdr_written = FileWrite(g_p5_gate_file,
                "SignalID", "SignalTime", "Direction", "PivotKeys",
                "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
                "GannDirection", "GannAligned", "GannCalcMode",
                "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
                "GateDecision", "RejectReason", "FeatureValidity",
                "FeatureAsOfTime", "ConcurrencyStatus", "ExecutionStatus", "SetupID",
                "RunID", "DecisionTime", "RSI_M5_Shift1_Time", "RSI_M5_Shift6_Time",
                "ATR_M1_Shift1_Time", "Gann_M15_LastBarTime", "Gann_M15_BarsUsed");"""
    new_hdr = """         uint hdr_written = FileWrite(g_p5_gate_file,
                "SignalID", "SignalTime", "Direction", "PivotKeys",
                "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
                "GannDirection", "GannAligned", "GannCalcMode",
                "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
                "GateDecision", "RejectReason", "FeatureValidity",
                "FeatureAsOfTime", "ConcurrencyStatus", "ExecutionStatus", "SetupID",
                "RunID", "DecisionTime", "RSI_M5_Shift1_Time", "RSI_M5_Shift6_Time",
                "ATR_M1_Shift1_Time", "Gann_M15_LastBarTime", "Gann_M15_BarsUsed",
                "DI_AgainstCount", "DI_WithCount", "DI_ValidTFs", "DI_Valid", "DI_TFMask",
                "WouldAllowIfSlotFree", "ActiveSetupsTotal", "ActiveSameDirSetups", "ActiveOppDirSetups", "ActiveSetupIDs",
                "AccountBalance", "AccountEquity", "AccountMargin", "AccountFreeMargin", "AccountMarginLevel",
                "AccountFloatingPnL", "SpreadPoints");"""
    t = replace_exact_once(t, old_hdr, new_hdr, "PATCH_4_CSV_HEADER")

    # PATCH 5: Add read-only P5_ComputeDiAgainst6TF() + Phase 5.4 gate evaluation + Phase 5.4 telemetry row logger
    old_eval = """void P5_EvaluateSignal(const bool bullish, const datetime asof_time, SP5GateEval &ev)
{
   ev.Reset();
   const bool req_rsi  = P5_ReqRsi();
   const bool req_gann = P5_ReqGann();
   const bool req_atr  = P5_ReqAtr();

   // Lazy evaluation: compute ONLY required features unless diagnostic log_all_feats is explicitly enabled
   if(P5_NeedRsiHandle()) P5_ComputeRsiM5(bullish, asof_time, ev);
   if(P5_NeedGannEval())  P5_ComputeGannM15(bullish, asof_time, inp_p5_gann_mode, ev);
   if(P5_NeedAtrHandle()) P5_ComputeAtrM1AndRefPrice(bullish, asof_time, ev);

   if(inp_p5_filter_mode == P5_MODE_OFF)
   {
      ev.req_valid     = true;
      ev.allow         = true;
      ev.validity      = (inp_p5_log_all_feats ? ((ev.rsi_valid && ev.gann_valid && ev.atr_valid) ? "VALID" : "DIAG_PARTIAL_INVALID") : "NOT_EVALUATED");
      ev.gate_decision = "PASS_OFF";
      ev.reject_reason = "NONE";
      return;
   }

   // Gate decision validity checks ONLY features required by the active filter mode!
   if(req_rsi && !ev.rsi_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.rsi_reason;
   }
   else if(req_gann && !ev.gann_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.gann_reason;
   }
   else if(req_atr && !ev.atr_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.atr_reason;
   }
   else
   {
      ev.req_valid = true;
      ev.validity  = "VALID";
   }

   if(!ev.req_valid)
   {
      if(inp_p5_invalid_policy == P5_INVALID_REJECT)
      {
         ev.allow         = false;
         ev.gate_decision = "REJECT_INVALID";
         ev.reject_reason = ev.validity;
      }
      else
      {
         ev.allow         = true;
         ev.gate_decision = "ALLOW_INVALID";
         ev.reject_reason = "NONE";
      }
      return;
   }

   if(inp_p5_filter_mode == P5_MODE_RSI_M5)
   {
      ev.risk_score = ev.rsi_slope;
   }
   else if(inp_p5_filter_mode == P5_MODE_RSI_GANN_M15)
   {
      ev.risk_score = P5_B3_INTERCEPT + P5_B3_BETA_RSI * ev.rsi_slope + P5_B3_BETA_GANN * (double)ev.gann_aligned;
   }
   else // P5_MODE_RSI_GANN_NORM_ATR
   {
      ev.risk_score = P5_B4_INTERCEPT + P5_B4_BETA_RSI * ev.rsi_slope + P5_B4_BETA_GANN * (double)ev.gann_aligned
                    + P5_B4_BETA_LOGATRPCT * ev.log_atr_pct;
   }

   ev.score_valid = MathIsValidNumber(ev.risk_score);
   if(!ev.score_valid)
   {
      ev.req_valid     = false;
      ev.validity      = "INVALID_SCORE_NAN";
      ev.allow         = (inp_p5_invalid_policy == P5_INVALID_ALLOW);
      ev.gate_decision = (ev.allow ? "ALLOW_INVALID" : "REJECT_INVALID");
      ev.reject_reason = (ev.allow ? "NONE" : ev.validity);
      return;
   }

   if(ev.risk_score <= inp_p5_threshold)
   {
      ev.allow         = true;
      ev.gate_decision = "ALLOW";
      ev.reject_reason = "NONE";
   }
   else
   {
      ev.allow         = false;
      ev.gate_decision = "REJECT_FILTER";
      ev.reject_reason = "SCORE_ABOVE_THRESHOLD";
   }
}

void P5_LogGateRow(const long sig_id, const datetime sig_time, const bool bullish,
                   const string pivot_keys, const datetime asof_time, const datetime decision_time,
                   const SP5GateEval &ev, const string concurrency_status, const string exec_status,
                   const int setup_id, const string override_reject_reason = "")
{
   if(!inp_p5_log_gate_csv || g_p5_gate_file == INVALID_HANDLE) return;

   string gann_dir = "";
   if(ev.gann_evaluated)
      gann_dir = (ev.gann_valid ? (ev.gann_is_bull ? "BULL" : "BEAR") : "INVALID");
   string gann_al = (ev.gann_evaluated && ev.gann_valid) ? IntegerToString(ev.gann_aligned) : "";
   string rej     = (override_reject_reason != "" ? override_reject_reason : ev.reject_reason);
   string thr_str = (inp_p5_filter_mode == P5_MODE_OFF ? "" : DoubleToString(inp_p5_threshold, 6));
   string gbars   = (ev.gann_evaluated ? IntegerToString(ev.gann_bars_used) : "");

   uint written = FileWrite(g_p5_gate_file,
             IntegerToString(sig_id),
             TimeToString(sig_time, TIME_DATE|TIME_SECONDS),
             (bullish ? "BUY" : "SELL"),
             pivot_keys,
             P5_OptNum(ev.rsi_valid, ev.rsi_s1, 6),
             P5_OptNum(ev.rsi_valid, ev.rsi_s6, 6),
             P5_OptNum(ev.rsi_valid, ev.rsi_slope, 6),
             gann_dir,
             gann_al,
             P5_GannModeName(inp_p5_gann_mode),
             P5_OptNum(ev.atr_valid, ev.atr_m1, 8),
             P5_OptNum(ev.atr_valid, ev.ref_price, _Digits),
             P5_OptNum(ev.score_valid, ev.risk_score, 6),
             thr_str,
             ev.gate_decision,
             rej,
             ev.validity,
             TimeToString(asof_time, TIME_DATE|TIME_SECONDS),
             concurrency_status,
             exec_status,
             IntegerToString(setup_id),
             g_p5_run_id,
             P5_OptTime(decision_time),
             P5_OptTime(ev.rsi_t1),
             P5_OptTime(ev.rsi_t6),
             P5_OptTime(ev.atr_t1),
             P5_OptTime(ev.gann_last_bar_time),
             gbars);"""

    new_eval = """// Phase 5.4: Read-only 6-TF closed-bar DI_AgainstCount computation (100% parity with RX_CaptureStep1Snapshot; ZERO buffer mutation!)
void P5_ComputeDiAgainst6TF(const bool bullish, SP5GateEval &ev)
{
   ev.di_evaluated     = true;
   ev.di_valid         = false;
   ev.di_valid_tfs     = 0;
   ev.di_against_count = -1;
   ev.di_with_count    = -1;
   ev.di_tf_mask       = "";
   ev.di_reason        = "NOT_EVALUATED";

   int against_cnt = 0;
   int with_cnt    = 0;
   int valid_cnt   = 0;
   string mask     = "";

   for(int t = 0; t < TF_COUNT; t++)
   {
      if(g_tf[t].handle_adx == INVALID_HANDLE) { mask += "?"; continue; }
      double pdi_buf[1];
      double mdi_buf[1];
      int cp = CopyBuffer(g_tf[t].handle_adx, PLUSDI_LINE,  RX_FEATURE_SHIFT, 1, pdi_buf);
      int cm = CopyBuffer(g_tf[t].handle_adx, MINUSDI_LINE, RX_FEATURE_SHIFT, 1, mdi_buf);
      if(cp < 1 || cm < 1) { mask += "?"; continue; }
      double pdi = pdi_buf[0];
      double mdi = mdi_buf[0];
      if(!MathIsValidNumber(pdi) || !MathIsValidNumber(mdi) || pdi == EMPTY_VALUE || mdi == EMPTY_VALUE)
         { mask += "?"; continue; }
      valid_cnt++;
      bool di_with    = (bullish ? (pdi > mdi) : (mdi > pdi));
      bool di_against = (bullish ? (pdi < mdi) : (mdi < pdi));
      if(di_with)         { with_cnt++;    mask += "W"; }
      else if(di_against) { against_cnt++; mask += "A"; }
      else                {                mask += "0"; }
   }

   ev.di_valid_tfs     = valid_cnt;
   ev.di_against_count = against_cnt;
   ev.di_with_count    = with_cnt;
   ev.di_tf_mask       = mask;

   if(valid_cnt < TF_COUNT)
   {
      ev.di_valid  = false;
      ev.di_reason = "INVALID_DI_INCOMPLETE_TF";
      return;
   }
   ev.di_valid  = true;
   ev.di_reason = "VALID";
}

void P5_CaptureConcurrencySnapshot(const bool bullish, int &tot_act, int &same_act, int &opp_act, string &ids_str)
{
   tot_act  = 0;
   same_act = 0;
   opp_act  = 0;
   ids_str  = "";
   for(int i = 0; i < g_setup_cnt; i++)
   {
      if(!g_setups[i].is_active) continue;
      tot_act++;
      if(g_setups[i].is_bullish == bullish) same_act++;
      else                                  opp_act++;
      if(ids_str != "") ids_str += ";";
      ids_str += IntegerToString(g_setups[i].setup_id) + ":" + (g_setups[i].is_bullish ? "B" : "S")
               + ":St" + IntegerToString(g_setups[i].current_step);
   }
}

void P5_EvaluateSignal(const bool bullish, const datetime asof_time, SP5GateEval &ev)
{
   ev.Reset();
   const bool req_rsi  = P5_ReqRsi();
   const bool req_gann = P5_ReqGann();
   const bool req_atr  = P5_ReqAtr();
   const bool req_di   = P5_ReqDi();

   // Evaluate all required features (and diagnostic features when inp_p5_log_all_feats == true)
   if(P5_NeedRsiHandle()) P5_ComputeRsiM5(bullish, asof_time, ev);
   if(P5_NeedGannEval())  P5_ComputeGannM15(bullish, asof_time, inp_p5_gann_mode, ev);
   if(P5_NeedAtrHandle()) P5_ComputeAtrM1AndRefPrice(bullish, asof_time, ev);
   if(P5_NeedDiEval())    P5_ComputeDiAgainst6TF(bullish, ev);

   if(inp_p5_filter_mode == P5_MODE_OFF)
   {
      ev.req_valid     = true;
      ev.allow         = true;
      ev.validity      = (inp_p5_log_all_feats ? ((ev.rsi_valid && ev.gann_valid && ev.atr_valid && ev.di_valid) ? "VALID" : "DIAG_PARTIAL_INVALID") : "NOT_EVALUATED");
      ev.gate_decision = "PASS_OFF";
      ev.reject_reason = "NONE";
      return;
   }

   // Gate decision validity checks ONLY features required by the active filter mode!
   if(req_rsi && !ev.rsi_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.rsi_reason;
   }
   else if(req_gann && !ev.gann_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.gann_reason;
   }
   else if(req_atr && !ev.atr_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.atr_reason;
   }
   else if(req_di && !ev.di_valid)
   {
      ev.req_valid = false;
      ev.validity  = ev.di_reason;
   }
   else
   {
      ev.req_valid = true;
      ev.validity  = "VALID";
   }

   if(!ev.req_valid)
   {
      if(inp_p5_invalid_policy == P5_INVALID_REJECT)
      {
         ev.allow         = false;
         ev.gate_decision = "REJECT_INVALID";
         ev.reject_reason = ev.validity;
      }
      else
      {
         ev.allow         = true;
         ev.gate_decision = "ALLOW_INVALID";
         ev.reject_reason = "NONE";
      }
      return;
   }

   // Phase 5.4 Candidate Pre-OrderSend Gates (frozen from Phase 5.2 / 5.3; ZERO post-hoc tuning!)
   if(inp_p5_filter_mode == P5_MODE_H5A_DI_LE5)
   {
      ev.risk_score  = ev.rsi_slope;
      ev.score_valid = MathIsValidNumber(ev.risk_score);
      bool pass_t01  = (ev.rsi_slope <= inp_p5_threshold);
      bool pass_h5a  = (ev.di_against_count <= 5);
      if(pass_t01 && pass_h5a)
      {
         ev.allow         = true;
         ev.gate_decision = "ALLOW";
         ev.reject_reason = "NONE";
      }
      else
      {
         ev.allow         = false;
         ev.gate_decision = "REJECT_FILTER";
         if(!pass_t01 && !pass_h5a) ev.reject_reason = "T01_RSI_AND_H5A_DI_GT5";
         else if(!pass_t01)         ev.reject_reason = "T01_RSI_ABOVE_THRESHOLD";
         else                       ev.reject_reason = "H5A_DI_AGAINST_GT_5";
      }
      return;
   }
   if(inp_p5_filter_mode == P5_MODE_H4A_CONDGANN)
   {
      ev.risk_score  = ev.rsi_slope;
      ev.score_valid = MathIsValidNumber(ev.risk_score);
      bool pass_t01  = (ev.rsi_slope <= inp_p5_threshold);
      bool pass_h4a  = ((ev.rsi_slope <= -1.60) || (ev.gann_aligned == 1));
      if(pass_t01 && pass_h4a)
      {
         ev.allow         = true;
         ev.gate_decision = "ALLOW";
         ev.reject_reason = "NONE";
      }
      else
      {
         ev.allow         = false;
         ev.gate_decision = "REJECT_FILTER";
         if(!pass_t01) ev.reject_reason = "T01_RSI_ABOVE_THRESHOLD";
         else          ev.reject_reason = "H4A_BORDERLINE_GANN_MISALIGNED";
      }
      return;
   }

   if(inp_p5_filter_mode == P5_MODE_RSI_M5)
   {
      ev.risk_score = ev.rsi_slope;
   }
   else if(inp_p5_filter_mode == P5_MODE_RSI_GANN_M15)
   {
      ev.risk_score = P5_B3_INTERCEPT + P5_B3_BETA_RSI * ev.rsi_slope + P5_B3_BETA_GANN * (double)ev.gann_aligned;
   }
   else // P5_MODE_RSI_GANN_NORM_ATR
   {
      ev.risk_score = P5_B4_INTERCEPT + P5_B4_BETA_RSI * ev.rsi_slope + P5_B4_BETA_GANN * (double)ev.gann_aligned
                    + P5_B4_BETA_LOGATRPCT * ev.log_atr_pct;
   }

   ev.score_valid = MathIsValidNumber(ev.risk_score);
   if(!ev.score_valid)
   {
      ev.req_valid     = false;
      ev.validity      = "INVALID_SCORE_NAN";
      ev.allow         = (inp_p5_invalid_policy == P5_INVALID_ALLOW);
      ev.gate_decision = (ev.allow ? "ALLOW_INVALID" : "REJECT_INVALID");
      ev.reject_reason = (ev.allow ? "NONE" : ev.validity);
      return;
   }

   if(ev.risk_score <= inp_p5_threshold)
   {
      ev.allow         = true;
      ev.gate_decision = "ALLOW";
      ev.reject_reason = "NONE";
   }
   else
   {
      ev.allow         = false;
      ev.gate_decision = "REJECT_FILTER";
      ev.reject_reason = "SCORE_ABOVE_THRESHOLD";
   }
}

void P5_LogGateRow(const long sig_id, const datetime sig_time, const bool bullish,
                   const string pivot_keys, const datetime asof_time, const datetime decision_time,
                   const SP5GateEval &ev, const string concurrency_status, const string exec_status,
                   const int setup_id, const string override_reject_reason = "")
{
   if(!inp_p5_log_gate_csv || g_p5_gate_file == INVALID_HANDLE) return;

   string gann_dir = "";
   if(ev.gann_evaluated)
      gann_dir = (ev.gann_valid ? (ev.gann_is_bull ? "BULL" : "BEAR") : "INVALID");
   string gann_al = (ev.gann_evaluated && ev.gann_valid) ? IntegerToString(ev.gann_aligned) : "";
   string rej     = (override_reject_reason != "" ? override_reject_reason : ev.reject_reason);
   string thr_str = (inp_p5_filter_mode == P5_MODE_OFF ? "" : DoubleToString(inp_p5_threshold, 6));
   string gbars   = (ev.gann_evaluated ? IntegerToString(ev.gann_bars_used) : "");
   string di_ag   = (ev.di_evaluated && ev.di_against_count >= 0) ? IntegerToString(ev.di_against_count) : "";
   string di_wi   = (ev.di_evaluated && ev.di_with_count >= 0)    ? IntegerToString(ev.di_with_count)    : "";
   string di_vtfs = (ev.di_evaluated) ? IntegerToString(ev.di_valid_tfs) : "";
   string di_v    = (ev.di_evaluated) ? (ev.di_valid ? "1" : "0") : "";
   string would_allow = (ev.rsi_evaluated || ev.di_evaluated || ev.gann_evaluated) ? (ev.allow ? "1" : "0") : "";

   int tot_act = 0, same_act = 0, opp_act = 0;
   string act_ids = "";
   P5_CaptureConcurrencySnapshot(bullish, tot_act, same_act, opp_act, act_ids);

   double acc_bal   = AccountInfoDouble(ACCOUNT_BALANCE);
   double acc_eq    = AccountInfoDouble(ACCOUNT_EQUITY);
   double acc_mgn   = AccountInfoDouble(ACCOUNT_MARGIN);
   double acc_fmgn  = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   double acc_mlvl  = AccountInfoDouble(ACCOUNT_MARGIN_LEVEL);
   double acc_fpnl  = AccountInfoDouble(ACCOUNT_PROFIT);
   long   sprd_pts  = SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);

   // Preserve BYPASSED GateDecision label when blocked before gate (concurrency/direction/session/r33) while preserving WouldAllowIfSlotFree!
   string logged_gate_dec = (override_reject_reason != "" && exec_status == "NOT_ATTEMPTED" ? "BYPASSED" : ev.gate_decision);

   uint written = FileWrite(g_p5_gate_file,
             IntegerToString(sig_id),
             TimeToString(sig_time, TIME_DATE|TIME_SECONDS),
             (bullish ? "BUY" : "SELL"),
             pivot_keys,
             P5_OptNum(ev.rsi_valid, ev.rsi_s1, 6),
             P5_OptNum(ev.rsi_valid, ev.rsi_s6, 6),
             P5_OptNum(ev.rsi_valid, ev.rsi_slope, 6),
             gann_dir,
             gann_al,
             P5_GannModeName(inp_p5_gann_mode),
             P5_OptNum(ev.atr_valid, ev.atr_m1, 8),
             P5_OptNum(ev.atr_valid, ev.ref_price, _Digits),
             P5_OptNum(ev.score_valid, ev.risk_score, 6),
             thr_str,
             logged_gate_dec,
             rej,
             ev.validity,
             TimeToString(asof_time, TIME_DATE|TIME_SECONDS),
             concurrency_status,
             exec_status,
             IntegerToString(setup_id),
             g_p5_run_id,
             P5_OptTime(decision_time),
             P5_OptTime(ev.rsi_t1),
             P5_OptTime(ev.rsi_t6),
             P5_OptTime(ev.atr_t1),
             P5_OptTime(ev.gann_last_bar_time),
             gbars,
             di_ag,
             di_wi,
             di_vtfs,
             di_v,
             ev.di_tf_mask,
             would_allow,
             IntegerToString(tot_act),
             IntegerToString(same_act),
             IntegerToString(opp_act),
             act_ids,
             DoubleToString(acc_bal, 2),
             DoubleToString(acc_eq, 2),
             DoubleToString(acc_mgn, 2),
             DoubleToString(acc_fmgn, 2),
             DoubleToString(acc_mlvl, 2),
             DoubleToString(acc_fpnl, 2),
             IntegerToString(sprd_pts));"""
    t = replace_exact_once(t, old_eval, new_eval, "PATCH_5_DI_EVAL_AND_LOG")

    # PATCH 6: Evaluate read-only raw gate features BEFORE early DIRECTION/SESSION/CONCURRENCY returns
    #          so 100% of raw signals (including unopened/bypassed ones) have complete feature & concurrency logging!
    old_call_site = """   if(p5_active)
   {
      p5_sig_id = ++g_p5_signal_id;
      g_p5_raw_signals++;
      if(inp_p5_log_gate_csv) p5_pkeys = P5_BuildPivotKeys(pattern);
   }"""
    new_call_site = """   if(p5_active)
   {
      p5_sig_id = ++g_p5_signal_id;
      g_p5_raw_signals++;
      if(inp_p5_log_gate_csv) p5_pkeys = P5_BuildPivotKeys(pattern);
      // Phase 5.4: Read-only pre-evaluation on EVERY raw signal BEFORE early returns -> closes NOT_LOGGED_FOR_UNOPENED!
      P5_EvaluateSignal(bullish, asof_time, p5_ev);
   }"""
    t = replace_exact_once(t, old_call_site, new_call_site, "PATCH_6_PRE_RETURN_EVAL")

    # Avoid double-evaluating P5_EvaluateSignal when control reaches the active gate check
    old_second_eval = """   // --- Phase 5.0 Fix1 Pre-Entry Risk Gate (strictly before mutable setup/geometry state!) ---
   if(p5_active)
   {
      P5_EvaluateSignal(bullish, asof_time, p5_ev);
      if(!p5_ev.allow)"""
    new_second_eval = """   // --- Phase 5.4 Pre-OrderSend Risk Gate (already evaluated read-only above; strictly before mutable setup/geometry state!) ---
   if(p5_active)
   {
      if(!p5_ev.allow)"""
    t = replace_exact_once(t, old_second_eval, new_second_eval, "PATCH_7_DEDUP_EVAL")

    return t.replace("\n", nl)


def build_set_file(base_set_text: str, run_tag: str, mode_int: int, comment_desc: str) -> str:
    nl = "\r\n" if "\r\n" in base_set_text else "\n"
    lines = base_set_text.replace("\r\n", "\n").splitlines()
    out = []
    seen_mode = seen_tag = seen_all_feats = False
    for ln in lines:
        if ln.startswith("inp_p5_filter_mode="):
            out.append(f"inp_p5_filter_mode={mode_int}")
            seen_mode = True
        elif ln.startswith("inp_p5_run_tag="):
            out.append(f"inp_p5_run_tag={run_tag}")
            seen_tag = True
        elif ln.startswith("inp_p5_log_all_feats="):
            out.append("inp_p5_log_all_feats=true")
            seen_all_feats = True
        else:
            out.append(ln)
    assert seen_mode and seen_tag and seen_all_feats, f"Missing Phase 5 params in {run_tag} set!"
    header_note = f"; FAM Phase 5.4 Isolated Research SET: {run_tag} ({comment_desc})"
    if out and out[0].startswith("\ufeff"):
        out[0] = out[0].lstrip("\ufeff")
        out.insert(0, "\ufeff" + header_note)
    else:
        out.insert(0, header_note)
    return nl.join(out) + nl


def build_tester_ini(ea_name: str, set_name: str, report_name: str) -> str:
    return "\r\n".join([
        "; FAM Phase 5.4 MT5 Strategy Tester Configuration Template",
        "; Identical settings across T01_CONTROL, H5a, and H4a — matches Phase 5.1 (20261225.log)!",
        "[Tester]",
        f"Expert=FAM_Phase_5_4\\{ea_name}",
        f"ExpertParameters={set_name}",
        "Symbol=XAUUSD",
        "Period=M1",
        "Model=4",
        "ExecutionMode=0",
        "Optimization=0",
        "FromDate=2014.01.03",
        "ToDate=2026.08.20",
        "ForwardMode=0",
        "Deposit=100000",
        "Currency=USD",
        "Leverage=100",
        "UseLocal=1",
        "UseRemote=0",
        "UseCloud=0",
        "Visual=0",
        f"Report=Reports\\{report_name}",
        "ReplaceReport=1",
        "ShutdownTerminal=0",
        "",
    ])


def static_verify_mq5(orig_text: str, patched_text: str) -> dict:
    """Strict structural, diff-scope, and CSV column-parity audit on the patched MQL5 source."""
    # 1. Exact header vs row FileWrite column parity
    hdr_m = re.search(r"uint hdr_written = FileWrite\(g_p5_gate_file,(.*?)\);", patched_text, re.S)
    row_m = re.search(r"uint written = FileWrite\(g_p5_gate_file,(.*?)\);", patched_text, re.S)
    assert hdr_m and row_m, "Could not locate P5 FileWrite calls!"
    hdr_cols = re.findall(r'"([^"]+)"', hdr_m.group(1))
    # Count top-level comma-separated arguments in row_m
    depth = 0
    in_str = False
    row_args = 1
    for ch in row_m.group(1):
        if ch == '"' and not in_str:
            in_str = True
        elif ch == '"' and in_str:
            in_str = False
        elif not in_str:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "," and depth == 0:
                row_args += 1
    assert len(hdr_cols) == row_args == 45, f"CSV column mismatch: header={len(hdr_cols)}, row={row_args}"

    # 2. Balanced brace delta (must match original file's brace balance exactly!)
    def count_delims(s: str) -> tuple[int, int]:
        return (s.count("{") - s.count("}"), s.count("(") - s.count(")"))
    assert count_delims(orig_text) == count_delims(patched_text), "Brace/paren balance mismatch!"

    # 3. Unified diff hunk line-range audit: ONLY lines inside [1300..1340] and [18130..19000] may change!
    orig_lines = orig_text.splitlines(keepends=True)
    pat_lines = patched_text.splitlines(keepends=True)
    diff_lines = list(difflib.unified_diff(orig_lines, pat_lines, fromfile="FAM_Research_5_0_Fix1.mq5", tofile="FAM_P54_Isolated.mq5", n=2))
    hunk_ranges = []
    for dl in diff_lines:
        m = re.match(r"^@@ -(\d+),(\d+) \+(\d+),(\d+) @@", dl)
        if m:
            s_orig, len_orig = int(m.group(1)), int(m.group(2))
            e_orig = s_orig + len_orig
            allowed = (1300 <= s_orig <= 1345) or (18120 <= s_orig <= 19010)
            assert allowed, f"FORBIDDEN DIFF OUTSIDE PHASE 5 GATE! Hunk at line {s_orig}..{e_orig}"
            hunk_ranges.append((s_orig, e_orig))

    # 4. Forbidden-keyword check inside added EXECUTABLE diff lines (strip // comments first!)
    added_exec = "\n".join(
        re.sub(r"//.*", "", dl[1:])
        for dl in diff_lines if dl.startswith("+") and not dl.startswith("+++")
    )
    for forbidden in ["OrderSend", "PositionModify", "PositionClose", "inp_step", "inp_reference_base_lot"]:
        assert forbidden not in added_exec, f"Forbidden trading modification detected in executable code: {forbidden}"

    return {
        "csv_header_columns": len(hdr_cols),
        "csv_row_arguments": row_args,
        "header_row_parity_ok": True,
        "brace_paren_balance_ok": True,
        "diff_hunk_ranges_original_lines": hunk_ranges,
        "zero_lot_ladder_tp_sl_exit_edits": True,
        "diff_lines_total": len(diff_lines),
        "diff_text": "".join(diff_lines),
    }


def main():
    print("=== FAM Phase 5.4 Script 01: Building & Auditing 3 Isolated Research Builds ===")
    assert SRC_MQ5.exists() and SRC_SET.exists(), "Original Phase 5.1 source/SET missing!"

    actual_mq5_sha = sha256_file(SRC_MQ5)
    actual_set_sha = sha256_file(SRC_SET)
    assert actual_mq5_sha == EXPECTED_MQ5_SHA, f"Original MQ5 SHA mismatch: {actual_mq5_sha}"
    assert actual_set_sha == EXPECTED_SET_SHA, f"Original SET SHA mismatch: {actual_set_sha}"
    print(f"[OK] Original MQ5 SHA-256 verified: {actual_mq5_sha}")
    print(f"[OK] Original SET SHA-256 verified: {actual_set_sha}")

    orig_mq5_text = SRC_MQ5.read_bytes().decode("utf-8")
    orig_set_text = SRC_SET.read_bytes().decode("utf-8")

    patched_mq5_text = apply_p54_isolated_patch(orig_mq5_text)
    audit = static_verify_mq5(orig_mq5_text, patched_mq5_text)

    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    patch_file = PATCH_DIR / "P54_vs_FAM_Research_5_0_Fix1.patch"
    patch_file.write_bytes(audit["diff_text"].encode("utf-8"))
    print(f"[OK] Static audit passed: {audit['csv_header_columns']} CSV cols, hunks={audit['diff_hunk_ranges_original_lines']}, ZERO trade-mgmt edits!")

    build_specs = [
        ("P54_T01_CONTROL",  "FAM_P54_T01_CONTROL",  1, "T01 Control: RSI_M5_Slope5 <= -1.318500 (Phase 5.1 exact parity + complete raw-signal logging)"),
        ("P54_H5A_DI_LE5",   "FAM_P54_H5A_DI_LE5",   4, "H5a Candidate: T01 AND (DI_AgainstCount <= 5) [Pre-OrderSend]"),
        ("P54_H4A_CONDGANN", "FAM_P54_H4A_CONDGANN", 5, "H4a Candidate: T01 AND ((RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1)) [Pre-OrderSend]"),
    ]

    build_records = []
    for folder, ea_stem, mode_int, desc in build_specs:
        bdir = BUILDS_DIR / folder
        bdir.mkdir(parents=True, exist_ok=True)

        mq5_out = bdir / f"{ea_stem}.mq5"
        set_out = bdir / f"{folder}.set"
        ini_out = bdir / f"{folder}_tester.ini"

        mq5_out.write_bytes(patched_mq5_text.encode("utf-8"))
        set_txt = build_set_file(orig_set_text, folder, mode_int, desc)
        set_out.write_bytes(set_txt.encode("utf-8"))
        ini_out.write_bytes(build_tester_ini(ea_stem, set_out.name, folder).encode("utf-8"))

        # Verify SET diff vs T01_RSI_30.set touches ONLY header comment, inp_p5_filter_mode, inp_p5_run_tag
        orig_kv = {l.split("=", 1)[0]: l.split("=", 1)[1] for l in orig_set_text.replace("\r\n", "\n").splitlines() if "=" in l and not l.lstrip("\ufeff").strip().startswith(";")}
        new_kv  = {l.split("=", 1)[0]: l.split("=", 1)[1] for l in set_txt.replace("\r\n", "\n").splitlines() if "=" in l and not l.lstrip("\ufeff").strip().startswith(";")}
        changed_keys = sorted(k for k in set(orig_kv) | set(new_kv) if orig_kv.get(k) != new_kv.get(k))
        assert set(changed_keys) <= {"inp_p5_filter_mode", "inp_p5_run_tag"}, f"Unexpected SET changes in {folder}: {changed_keys}"

        build_records.append({
            "Build_ID": folder,
            "Filter_Mode_Int": mode_int,
            "Description": desc,
            "MQ5_Path": str(mq5_out.relative_to(REPO_ROOT)),
            "MQ5_SHA256": sha256_file(mq5_out),
            "SET_Path": str(set_out.relative_to(REPO_ROOT)),
            "SET_SHA256": sha256_file(set_out),
            "SET_Changed_Keys_vs_T01": changed_keys,
            "INI_Path": str(ini_out.relative_to(REPO_ROOT)),
            "INI_SHA256": sha256_file(ini_out),
            "MT5_Compile_Status": "PENDING_WINDOWS_METAEDITOR_5",
            "MT5_Run_Status": "BLOCKED_NO_MT5_OR_TICK_CORPUS_IN_SANDBOX",
        })
        print(f"  [BUILD READY] {folder}: mode={mode_int}, SET changed keys={changed_keys}")

    # Verify original source & SET remain 100% untouched AFTER build
    assert sha256_file(SRC_MQ5) == EXPECTED_MQ5_SHA, "Original MQ5 mutated!"
    assert sha256_file(SRC_SET) == EXPECTED_SET_SHA, "Original SET mutated!"

    # Save provenance audit JSON
    prov = {
        "phase": "FAM_Phase_5_4_MT5_Validation",
        "execution_status": "BLOCKED_PRE_EXECUTION_ONLY_NOT_RUN_ON_MT5",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_commit_reference": "39839edd94795e0b1363e0ec045ce645519e51f5",
        "originals_untouched": {
            "source_mq5": str(SRC_MQ5.relative_to(REPO_ROOT)),
            "source_mq5_sha256": EXPECTED_MQ5_SHA,
            "control_set": str(SRC_SET.relative_to(REPO_ROOT)),
            "control_set_sha256": EXPECTED_SET_SHA,
            "verified_byte_identical": True,
        },
        "phase51_reference_mt5_environment": {
            "broker_server": "LiteFinance-MT5-Demo",
            "symbol": "XAUUSD",
            "timeframe": "M1",
            "modeling": "Every tick based on real ticks (Model=4)",
            "metatester_build": 6410,
            "ticks_generated_phase51": 556507598,
            "bars_generated_phase51": 4131559,
            "date_range_requested": "2014.01.03 .. 2026.08.20",
            "initial_deposit_usd": 100000.0,
            "leverage": "1:100",
            "account_mode": "Hedging",
        },
        "missing_prerequisites_blocking_execution": [
            "Windows MetaTrader 5 Terminal & Strategy Tester (terminal64.exe / metatester64.exe, Build 6410) — container is headless Linux x86_64 without Wine",
            "MQL5 Compiler (metaeditor64.exe / mql5) — cannot compile .mq5 -> .ex5 or produce compiler logs/EX5 hashes",
            "Raw XAUUSD Real-Tick Corpus (LiteFinance-MT5-Demo, 2014.01.01..2026.08.20, 556,507,598 ticks) & Broker Symbol Properties",
        ],
        "static_patch_audit": {k: v for k, v in audit.items() if k != "diff_text"},
        "isolated_builds": build_records,
    }
    prov_path = P54_ROOT / "FAM_Phase_5_4_PreExec_Provenance_Audit.json"
    prov_path.write_text(json.dumps(prov, indent=2), encoding="utf-8")
    print(f"[OK] Saved provenance audit: {prov_path.name}")


if __name__ == "__main__":
    main()
