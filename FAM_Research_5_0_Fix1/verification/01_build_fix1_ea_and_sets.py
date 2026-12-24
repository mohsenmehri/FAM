#!/usr/bin/env python3
"""
FAM Phase 5.0-V — Script 01:
Reproducibly builds:
  1. FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5 (surgical diff from untouched main Base EA FAM_Research_3_6B_fix2_PNG.mq5)
  2. FAM_Research_5_0_Fix1/FAM_Phase_5_0_Fix1_vs_Base_3_6B.patch (exact diff vs Base EA)
  3. FAM_Research_5_0_Fix1/FAM_Phase_5_0_Fix1_vs_5_0.patch (exact diff vs Phase 5.0 commit c122949)
  4. FAM_Research_5_0_Fix1/sets/T00_Baseline.set .. T09_Gann_Parity_70.set (10 final .set files, 220/220 baseline inputs verified vs 20261223.log)

Engineering fixes implemented in Fix1 (ONLY proven defects from Phase 5.0-V audit):
  - DEF-01: Strict M1_REBUILD close-time causality ((m1.time + 59) <= asof_time && m1.time < iTime(M1,0)) + forming M15 rebuild invariant
  - DEF-02: Strict ATR close-time causality ((m1_t1 + 59) <= asof_time && m1_t1 < iTime(M1,0)), RSI forming-bar guard, exact candle timestamp logging, 8-dec ATR CSV precision
  - DEF-03: SetupID bijection via FindSetupIndexById + id_consumed across all 4 states (OPENED / OPENED_AWAITING_FILL / ALLOCATED_UNFILLED / EXECUTION_FAILED)
  - DEF-04: All 10 independent signal accounting counters + exact two-level reconciliation equations verified in P5_Deinit()
  - DEF-05: Per-run unique RunID + non-colliding Phase5_SignalGate_<RunID>.csv + FileWrite error counter & row reconciliation
  - DEF-06: CSV/optional-handle failure NEVER aborts OFF mode or trading; g_p5_initialized guard in P5_Deinit()
  - Base strategy (lots, steps, spacing, TP, $300 stop, exit logic, divergence engine, warmup min=25, frozen cutoffs) 100% UNCHANGED!
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

ROOT = Path("/home/user/FAM")
BASE_EA = Path("/tmp/fam_p43_raw/main_artifacts/FAM_Research_3_6B_fix2_PNG.mq5")
PREV_50_EA = ROOT / "FAM_Research_5_0_SignalQuality" / "FAM_Research_5_0_SignalQuality.mq5"
BASE_SET_REF = ROOT / "FAM_Research_4_0_Fix1" / "sets" / "FAM_Research_4_0_Fix1_Mode00_Baseline.set"
RAW_LOG = Path("/tmp/fam_p43_raw/extracted/data/Files/20261223.log")

OUT_DIR = ROOT / "FAM_Research_5_0_Fix1"
OUT_EA = OUT_DIR / "FAM_Research_5_0_Fix1.mq5"
OUT_PATCH_BASE = OUT_DIR / "FAM_Phase_5_0_Fix1_vs_Base_3_6B.patch"
OUT_PATCH_50 = OUT_DIR / "FAM_Phase_5_0_Fix1_vs_5_0.patch"
OUT_SETS = OUT_DIR / "sets"


P5_INPUTS_BLOCK = r"""//========================================================
// PHASE 5.0 FIX1 SIGNAL QUALITY PRE-ENTRY GATE (RESEARCH ONLY)
// Audit ref: Phase 5.0-V (base Phase 5.0 commit c122949a)
// Research ref: 3fb587c569d1c0e42b01b6bec1055717b8ba54cc
// Strategy Tester research only. Base strategy, lots, steps,
// TP, $300 stop, exit logic, and divergence engine UNCHANGED.
//========================================================
enum ENUM_P5_FILTER_MODE
{
   P5_MODE_OFF               = 0, // OFF (100% Baseline Execution Parity)
   P5_MODE_RSI_M5            = 1, // B1: RSI_M5 (Allow if S <= Threshold)
   P5_MODE_RSI_GANN_M15      = 2, // B3: RSI_GANN_M15 (Allow if Z <= Threshold)
   P5_MODE_RSI_GANN_NORM_ATR = 3  // B4: RSI_GANN_NORM_ATR (Allow if Z <= Threshold)
};
enum ENUM_P5_GANN_CALC_MODE
{
   P5_GANN_M1_REBUILD = 0, // M1_REBUILD (Exact Training Parity - Primary)
   P5_GANN_M15_CLOSED = 1  // M15_CLOSED (Strictly Closed M15 Bar - Parity Test)
};
enum ENUM_P5_INVALID_POLICY
{
   P5_INVALID_REJECT = 0, // REJECT on invalid/insufficient required feature (Fail-Closed)
   P5_INVALID_ALLOW  = 1  // ALLOW on invalid/insufficient required feature (Fail-Open)
};
input group "=============== Phase 5.0 Signal Quality Gate ==============="
input ENUM_P5_FILTER_MODE    inp_p5_filter_mode    = P5_MODE_OFF;        // Filter Mode (Default: OFF)
input double                 inp_p5_threshold      = -0.2217;            // Frozen Model Threshold (S for B1, Z for B3/B4)
input ENUM_P5_GANN_CALC_MODE inp_p5_gann_mode      = P5_GANN_M1_REBUILD; // Gann M15 Calculation Mode
input ENUM_P5_INVALID_POLICY inp_p5_invalid_policy = P5_INVALID_REJECT;  // Invalid Feature Policy (No Silent Fallback)
input bool                   inp_p5_log_gate_csv   = true;               // Export unique Phase5_SignalGate_<RunID>.csv (Zero Trade Impact)
input bool                   inp_p5_log_all_feats  = false;              // Also compute unused features for CSV diagnostics
input string                 inp_p5_run_tag        = "RUN";              // Optional Run Label embedded in unique RunID/CSV filename
"""


P5_MODULE_BLOCK = r"""// ============================================================================
// PHASE 5.0 FIX1 PRE-ENTRY SIGNAL QUALITY GATE MODULE (RESEARCH ONLY)
// Strict close-time zero-lookahead, lazy signal-only evaluation, explicit
// invalid-history state, 10-counter reconciliation, and per-run CSV isolation.
// Does NOT touch divergence engine, active_end, lots, steps, TP, or $300 stop.
// ============================================================================
#define P5_RSI_PERIOD         14
#define P5_RSI_SHIFT_NOW      1
#define P5_RSI_SHIFT_PREV     6
#define P5_RSI_SLOPE_BARS     5.0
#define P5_ATR_PERIOD         4
#define P5_ATR_SHIFT          1
#define P5_GANN_LOOKBACK      1200
#define P5_GANN_MIN_BARS      25
#define P5_GANN_REQ_EXTRA     60
#define P5_B3_INTERCEPT      -3.691674
#define P5_B3_BETA_RSI        0.292184
#define P5_B3_BETA_GANN      -0.516725
#define P5_B4_INTERCEPT      -2.101939
#define P5_B4_BETA_RSI        0.242476
#define P5_B4_BETA_GANN      -0.500525
#define P5_B4_BETA_LOGATRPCT  0.472152

bool   g_p5_initialized        = false;
bool   g_p5_csv_open_failed    = false;
bool   g_p5_header_write_error = false;
string g_p5_run_id          = "";
string g_p5_csv_filename    = "";
int    g_p5_h_rsi_m5        = INVALID_HANDLE;
int    g_p5_h_atr_m1        = INVALID_HANDLE;
int    g_p5_gate_file       = INVALID_HANDLE;

// 10 independent signal accounting counters + CSV error & fail-open diagnostics
long   g_p5_signal_id       = 0;
long   g_p5_raw_signals     = 0;
long   g_p5_dir_blocked     = 0;
long   g_p5_sess_blocked    = 0;
long   g_p5_concur_blocked  = 0;
long   g_p5_r33_rejected    = 0;
long   g_p5_filter_rejected = 0;
long   g_p5_invalid_rejected= 0;
long   g_p5_invalid_allowed = 0;
long   g_p5_gate_allowed    = 0;
long   g_p5_exec_failed     = 0;
long   g_p5_opened_setups   = 0;
long   g_p5_alloc_unfilled  = 0;
long   g_p5_rows_written    = 0;
long   g_p5_write_errors    = 0;

struct SP5GateEval
{
   bool     rsi_evaluated;
   bool     rsi_valid;
   double   rsi_s1;
   double   rsi_s6;
   double   rsi_slope;
   datetime rsi_t1;
   datetime rsi_t6;
   string   rsi_reason;

   bool     gann_evaluated;
   bool     gann_valid;
   bool     gann_is_bull;
   int      gann_aligned;
   datetime gann_last_bar_time;
   int      gann_bars_used;
   string   gann_reason;

   bool     atr_evaluated;
   bool     atr_valid;
   double   atr_m1;
   double   ref_price;
   double   log_atr_pct;
   datetime atr_t1;
   string   atr_reason;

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
}

string P5_GannModeName(const ENUM_P5_GANN_CALC_MODE gmode)
{
   if(gmode == P5_GANN_M15_CLOSED) return "M15_CLOSED";
   return "M1_REBUILD";
}

string P5_GannModeShort(const ENUM_P5_GANN_CALC_MODE gmode)
{
   if(gmode == P5_GANN_M15_CLOSED) return "M15CL";
   return "M1RB";
}

string P5_SanitizeToken(string s)
{
   StringTrimLeft(s);
   StringTrimRight(s);
   if(s == "") return "RUN";
   string out = "";
   int n = StringLen(s);
   for(int i = 0; i < n && i < 40; i++)
   {
      ushort ch = StringGetCharacter(s, i);
      bool ok = ((ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z') ||
                 (ch >= 'a' && ch <= 'z') || ch == '_' || ch == '-');
      out += (ok ? ShortToString(ch) : "_");
   }
   return (out == "" ? "RUN" : out);
}

string P5_BuildRunId()
{
   string tag  = P5_SanitizeToken(inp_p5_run_tag);
   string sym  = P5_SanitizeToken(_Symbol);
   string mode = P5_ModeName(inp_p5_filter_mode);
   string gm   = P5_GannModeShort(inp_p5_gann_mode);
   return tag + "_" + sym + "_" + mode + "_" + gm + "_" +
          IntegerToString((long)TimeLocal()) + "_" +
          IntegerToString((long)GetMicrosecondCount());
}

string P5_OptNum(const bool ok, const double v, const int digits)
{
   if(!ok || !MathIsValidNumber(v) || v == EMPTY_VALUE) return "";
   return DoubleToString(v, digits);
}

string P5_OptTime(const datetime t)
{
   if(t <= 0) return "";
   return TimeToString(t, TIME_DATE|TIME_SECONDS);
}

bool P5_ReqRsi()  { return (inp_p5_filter_mode != P5_MODE_OFF); }
bool P5_ReqGann() { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }
bool P5_ReqAtr()  { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }

bool P5_NeedRsiHandle() { return (P5_ReqRsi()  || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedGannEval()  { return (P5_ReqGann() || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedAtrHandle() { return (P5_ReqAtr()  || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }

bool P5_Init()
{
   g_p5_initialized        = false;
   g_p5_csv_open_failed    = false;
   g_p5_header_write_error = false;
   g_p5_h_rsi_m5         = INVALID_HANDLE;
   g_p5_h_atr_m1         = INVALID_HANDLE;
   g_p5_gate_file        = INVALID_HANDLE;
   g_p5_signal_id        = 0;
   g_p5_raw_signals      = 0;
   g_p5_dir_blocked      = 0;
   g_p5_sess_blocked     = 0;
   g_p5_concur_blocked   = 0;
   g_p5_r33_rejected     = 0;
   g_p5_filter_rejected  = 0;
   g_p5_invalid_rejected = 0;
   g_p5_invalid_allowed  = 0;
   g_p5_gate_allowed     = 0;
   g_p5_exec_failed      = 0;
   g_p5_opened_setups    = 0;
   g_p5_alloc_unfilled   = 0;
   g_p5_rows_written     = 0;
   g_p5_write_errors     = 0;
   g_p5_run_id           = P5_BuildRunId();
   g_p5_csv_filename     = "Phase5_SignalGate_" + g_p5_run_id + ".csv";

   // Required indicator handles MUST succeed when active filter mode depends on them.
   // Optional diagnostic handles (for log_all_feats) NEVER abort OFF mode or active trading!
   if(P5_NeedRsiHandle())
   {
      g_p5_h_rsi_m5 = iRSI(_Symbol, PERIOD_M5, P5_RSI_PERIOD, PRICE_CLOSE);
      if(g_p5_h_rsi_m5 == INVALID_HANDLE)
      {
         if(P5_ReqRsi())
         {
            Print("PHASE5_INIT_ERROR|Required iRSI(M5,14) failed|Err=", GetLastError());
            return false;
         }
         Print("PHASE5_DIAG_HANDLE_WARN|Optional diagnostic iRSI(M5,14) failed|Err=", GetLastError());
      }
   }
   if(P5_NeedAtrHandle())
   {
      g_p5_h_atr_m1 = iATR(_Symbol, PERIOD_M1, P5_ATR_PERIOD);
      if(g_p5_h_atr_m1 == INVALID_HANDLE)
      {
         if(P5_ReqAtr())
         {
            Print("PHASE5_INIT_ERROR|Required iATR(M1,4) failed|Err=", GetLastError());
            return false;
         }
         Print("PHASE5_DIAG_HANDLE_WARN|Optional diagnostic iATR(M1,4) failed|Err=", GetLastError());
      }
   }

   // CSV logging is strictly observational: FileOpen failure NEVER aborts OnInit (especially OFF mode)!
   if(inp_p5_log_gate_csv)
   {
      g_p5_gate_file = FileOpen(g_p5_csv_filename, FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON, ',', CP_UTF8);
      if(g_p5_gate_file == INVALID_HANDLE)
      {
         g_p5_csv_open_failed = true;
         Print("PHASE5_CSV_OPEN_ERROR|File=", g_p5_csv_filename,
               "|Err=", GetLastError(), "|TradingUnaffected=YES");
      }
      else
      {
         uint hdr_written = FileWrite(g_p5_gate_file,
                "SignalID", "SignalTime", "Direction", "PivotKeys",
                "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
                "GannDirection", "GannAligned", "GannCalcMode",
                "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
                "GateDecision", "RejectReason", "FeatureValidity",
                "FeatureAsOfTime", "ConcurrencyStatus", "ExecutionStatus", "SetupID",
                "RunID", "DecisionTime", "RSI_M5_Shift1_Time", "RSI_M5_Shift6_Time",
                "ATR_M1_Shift1_Time", "Gann_M15_LastBarTime", "Gann_M15_BarsUsed");
         if(hdr_written == 0)
         {
            g_p5_header_write_error = true;
            Print("PHASE5_CSV_HEADER_WRITE_ERROR|File=", g_p5_csv_filename, "|Err=", GetLastError());
         }
         Print("PHASE5_GATE_INIT|RunID=", g_p5_run_id,
               "|Mode=", P5_ModeName(inp_p5_filter_mode),
               "|Threshold=", DoubleToString(inp_p5_threshold, 6),
               "|GannMode=", P5_GannModeName(inp_p5_gann_mode),
               "|InvalidPolicy=", (inp_p5_invalid_policy == P5_INVALID_REJECT ? "REJECT" : "ALLOW"),
               "|LogAllFeats=", (inp_p5_log_all_feats ? "true" : "false"),
               "|CSV=", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\Files\\", g_p5_csv_filename);
      }
   }
   else
   {
      Print("PHASE5_GATE_INIT|RunID=", g_p5_run_id,
            "|Mode=", P5_ModeName(inp_p5_filter_mode),
            "|Threshold=", DoubleToString(inp_p5_threshold, 6),
            "|GannMode=", P5_GannModeName(inp_p5_gann_mode),
            "|CSV=DISABLED");
   }
   g_p5_initialized = true;
   return true;
}

void P5_Deinit()
{
   if(g_p5_gate_file != INVALID_HANDLE)
   {
      FileClose(g_p5_gate_file);
      g_p5_gate_file = INVALID_HANDLE;
   }
   if(g_p5_initialized)
   {
      long lhs_stage1 = g_p5_dir_blocked + g_p5_sess_blocked + g_p5_concur_blocked +
                        g_p5_r33_rejected + g_p5_filter_rejected + g_p5_invalid_rejected +
                        g_p5_gate_allowed;
      long lhs_stage2 = g_p5_opened_setups + g_p5_exec_failed;
      bool chk1 = (g_p5_raw_signals == lhs_stage1);
      bool chk2 = (g_p5_gate_allowed == lhs_stage2);
      bool chk3 = (!inp_p5_log_gate_csv || g_p5_csv_open_failed ||
                   ((g_p5_rows_written + g_p5_write_errors) == g_p5_raw_signals));
      bool reconcile_ok = (chk1 && chk2 && chk3);
      Print("PHASE5_GATE_END|RunID=", g_p5_run_id,
            "|Mode=", P5_ModeName(inp_p5_filter_mode),
            "|RawSignals=", g_p5_raw_signals,
            "|DirectionBlocked=", g_p5_dir_blocked,
            "|SessionBlocked=", g_p5_sess_blocked,
            "|ConcurrencyBlocked=", g_p5_concur_blocked,
            "|R33Rejected=", g_p5_r33_rejected,
            "|FilterRejected=", g_p5_filter_rejected,
            "|InvalidRejected=", g_p5_invalid_rejected,
            "|InvalidAllowed=", g_p5_invalid_allowed,
            "|GateAllowed=", g_p5_gate_allowed,
            "|OpenedSetups=", g_p5_opened_setups,
            "|ExecutionFailed=", g_p5_exec_failed,
            "|AllocatedUnfilled=", g_p5_alloc_unfilled,
            "|RowsWritten=", g_p5_rows_written,
            "|WriteErrors=", g_p5_write_errors,
            "|HeaderWriteError=", (g_p5_header_write_error ? "true" : "false"),
            "|CsvOpenFailed=", (g_p5_csv_open_failed ? "true" : "false"),
            "|ReconcileOK=", (reconcile_ok ? "true" : "false"));
      g_p5_initialized = false;
   }
   if(g_p5_h_rsi_m5 != INVALID_HANDLE)
   {
      IndicatorRelease(g_p5_h_rsi_m5);
      g_p5_h_rsi_m5 = INVALID_HANDLE;
   }
   if(g_p5_h_atr_m1 != INVALID_HANDLE)
   {
      IndicatorRelease(g_p5_h_atr_m1);
      g_p5_h_atr_m1 = INVALID_HANDLE;
   }
}

string P5_BuildPivotKeys(const SReferencePattern &pattern)
{
   string k = "";
   for(int p = 0; p < 3; p++)
   {
      SReferencePair pt = pattern.points[p];
      datetime pt_time = g_ref_history[pt.pi % REF_HISTORY].time;
      if(p > 0) k += ";";
      k += "P" + IntegerToString(p + 1) + "=" +
           TimeToString(pt_time, TIME_DATE|TIME_MINUTES) + "|" +
           DoubleToString(pt.price, _Digits) + "|" +
           DoubleToString(pt.rsi, 4);
   }
   return k;
}

void P5_ComputeRsiM5(const bool bullish, const datetime asof_time, SP5GateEval &ev)
{
   ev.rsi_evaluated = true;
   ev.rsi_valid     = false;
   if(g_p5_h_rsi_m5 == INVALID_HANDLE) { ev.rsi_reason = "INVALID_RSI_HANDLE"; return; }
   if(Bars(_Symbol, PERIOD_M5) <= (P5_RSI_SHIFT_PREV + P5_RSI_PERIOD))
      { ev.rsi_reason = "INVALID_RSI_INSUFFICIENT_HISTORY"; return; }
   if(BarsCalculated(g_p5_h_rsi_m5) <= P5_RSI_SHIFT_PREV)
      { ev.rsi_reason = "INVALID_RSI_NOT_CALCULATED"; return; }

   // Strict zero-lookahead guard: M5 shift=1 must be strictly earlier than forming M5 bar
   // AND fully closed (open + PeriodSeconds(M5) - 1 <= asof_time); shift=6 must strictly precede shift=1.
   datetime m5_t0  = iTime(_Symbol, PERIOD_M5, 0);
   datetime m5_t1  = iTime(_Symbol, PERIOD_M5, P5_RSI_SHIFT_NOW);
   datetime m5_t6  = iTime(_Symbol, PERIOD_M5, P5_RSI_SHIFT_PREV);
   datetime m5_sec = (datetime)PeriodSeconds(PERIOD_M5);
   ev.rsi_t1 = m5_t1;
   ev.rsi_t6 = m5_t6;
   if(m5_t1 <= 0 || m5_t6 <= 0 || m5_sec <= 0 || m5_t6 >= m5_t1)
      { ev.rsi_reason = "INVALID_RSI_BAR_TIMES"; return; }
   if((m5_t0 > 0 && m5_t1 >= m5_t0) || (m5_t1 + m5_sec - 1) > asof_time)
      { ev.rsi_reason = "INVALID_RSI_LOOKAHEAD_GUARD"; return; }

   double buf[];
   ArraySetAsSeries(buf, true);
   const int need = P5_RSI_SHIFT_PREV - P5_RSI_SHIFT_NOW + 1; // 6 elements: [shift1..shift6]
   if(CopyBuffer(g_p5_h_rsi_m5, 0, P5_RSI_SHIFT_NOW, need, buf) != need)
      { ev.rsi_reason = "INVALID_RSI_COPY_FAILED"; return; }

   const double r1 = buf[0];
   const double r6 = buf[need - 1];
   if(!MathIsValidNumber(r1) || r1 == EMPTY_VALUE || !MathIsValidNumber(r6) || r6 == EMPTY_VALUE)
      { ev.rsi_reason = "INVALID_RSI_EMPTY_OR_NAN"; return; }
   if(r1 < 0.0 || r1 > 100.0 || r6 < 0.0 || r6 > 100.0)
      { ev.rsi_reason = "INVALID_RSI_OUT_OF_RANGE"; return; }

   const double dir_sign = (bullish ? 1.0 : -1.0);
   ev.rsi_s1     = r1;
   ev.rsi_s6     = r6;
   ev.rsi_slope  = dir_sign * (r1 - r6) / P5_RSI_SLOPE_BARS;
   ev.rsi_valid  = MathIsValidNumber(ev.rsi_slope);
   ev.rsi_reason = (ev.rsi_valid ? "VALID" : "INVALID_RSI_SLOPE_NAN");
}

void P5_ComputeGannM15(const bool bullish, const datetime asof_time, const ENUM_P5_GANN_CALC_MODE calc_mode, SP5GateEval &ev)
{
   ev.gann_evaluated     = true;
   ev.gann_valid         = false;
   ev.gann_aligned       = -1;
   ev.gann_last_bar_time = 0;
   ev.gann_bars_used     = 0;

   const int lb  = P5_GANN_LOOKBACK;
   const int req = (int)MathMin(4800, MathMax(60, lb) + P5_GANN_REQ_EXTRA); // exact 1260 bars (L54086)
   const datetime tf_sec = (datetime)PeriodSeconds(PERIOD_M15);
   const datetime m1_sec = (datetime)PeriodSeconds(PERIOD_M1);
   if(asof_time <= 0 || tf_sec <= 0 || m1_sec <= 0)
      { ev.gann_reason = "INVALID_GANN_TIME"; return; }

   int start_sh = iBarShift(_Symbol, PERIOD_M15, asof_time, false);
   if(start_sh < 0)
      { ev.gann_reason = "INVALID_GANN_NO_SIGNAL_SHIFT"; return; }

   if(calc_mode == P5_GANN_M15_CLOSED)
   {
      datetime m15_open = iTime(_Symbol, PERIOD_M15, start_sh);
      if(m15_open <= 0)
         { ev.gann_reason = "INVALID_GANN_NO_BAR_TIME"; return; }
      // If M15 bar containing asof_time has not fully closed by asof_time, step back to prior completed M15 bar
      if((m15_open + tf_sec - 1) > asof_time)
         start_sh += 1;
   }

   MqlRates rates[];
   ArraySetAsSeries(rates, false); // chronological: 0=oldest .. copied-1=newest
   int copied = CopyRates(_Symbol, PERIOD_M15, start_sh, req, rates);
   ev.gann_bars_used = (copied > 0 ? copied : 0);
   if(copied < P5_GANN_MIN_BARS)
      { ev.gann_reason = "INVALID_GANN_INSUFFICIENT_HISTORY"; return; } // NEVER silent Bullish=true fallback!

   const int li = copied - 1;
   const datetime bar_open = rates[li].time;
   const datetime m15_forming_open = iTime(_Symbol, PERIOD_M15, 0);
   const datetime m1_forming_open  = iTime(_Symbol, PERIOD_M1, 0);
   ev.gann_last_bar_time = bar_open;

   if(bar_open > asof_time)
      { ev.gann_reason = "INVALID_GANN_FUTURE_BAR"; return; }

   if(calc_mode == P5_GANN_M15_CLOSED)
   {
      // Strict zero-lookahead check: newest M15 bar must be strictly prior to forming M15 AND fully closed <= asof_time
      if((m15_forming_open > 0 && bar_open >= m15_forming_open) || (bar_open + tf_sec - 1) > asof_time)
         { ev.gann_reason = "INVALID_GANN_UNCLOSED_M15"; return; }
   }
   else
   {
      // Strict causal M1_REBUILD (exact training parity with GannResearchExportAtSignal + Fix1 close-time & forming guards):
      // Any M15 bar that is NOT fully closed by asof_time OR equals the currently forming M15 bar MUST be rebuilt
      // strictly from FULLY CLOSED M1 bars where (m1.time + 59) <= asof_time AND m1.time < m1_forming_open.
      bool is_forming_m15 = (m15_forming_open > 0 && bar_open >= m15_forming_open);
      bool needs_rebuild  = (is_forming_m15 || (asof_time >= bar_open && asof_time < (bar_open + tf_sec)));
      if(needs_rebuild)
      {
         int m1_end   = iBarShift(_Symbol, PERIOD_M1, asof_time, false);
         int m1_start = iBarShift(_Symbol, PERIOD_M1, bar_open, false);
         if(m1_end < 0 || m1_start < m1_end)
            { ev.gann_reason = "INVALID_GANN_M1_REBUILD_SHIFT"; return; }
         int m1_cnt = (int)MathMin(500, m1_start - m1_end + 1);
         MqlRates m1r[];
         ArraySetAsSeries(m1r, false);
         int got = CopyRates(_Symbol, PERIOD_M1, m1_end, m1_cnt, m1r);
         double f_open = 0.0, f_high = -1e100, f_low = 1e100, f_close = 0.0;
         bool any_m1 = false;
         for(int j = 0; j < got; j++)
         {
            // Fix1 DEF-01: enforce BOTH bar close time <= asof_time AND strict exclusion of forming M1 shift=0!
            datetime m1_t = m1r[j].time;
            if(m1_t < bar_open) continue;
            if((m1_t + m1_sec - 1) > asof_time) continue;
            if(m1_forming_open > 0 && m1_t >= m1_forming_open) continue;
            if(!any_m1) { f_open = m1r[j].open; any_m1 = true; }
            if(m1r[j].high > f_high) f_high = m1r[j].high;
            if(m1r[j].low  < f_low)  f_low  = m1r[j].low;
            f_close = m1r[j].close;
         }
         if(got < m1_cnt || !any_m1 || f_close <= 0.0)
            { ev.gann_reason = "INVALID_GANN_M1_REBUILD_FAILED"; return; }
         rates[li].open  = f_open;
         rates[li].high  = f_high;
         rates[li].low   = f_low;
         rates[li].close = f_close;
      }
      else if(is_forming_m15 || (bar_open + tf_sec - 1) > asof_time)
      {
         // Defensive invariant: raw unclosed/forming M15 OHLC can NEVER pass through unrebuilt!
         ev.gann_reason = "INVALID_GANN_FORMING_M15_UNREBUILT";
         return;
      }
   }

   // Exact frozen AUTO_TREND + UseWicks=true anchor logic from GannComputeFanForRates (L53730-L54030)
   const int startIdx = MathMax(0, copied - 1 - lb);
   const double close_now = rates[copied - 1].close;

   // 1) Bullish anchor (last absolute Low in [startIdx .. copied-1])
   int uB1 = startIdx;
   double uP1 = rates[startIdx].low;
   for(int i = startIdx; i < copied; i++)
      if(rates[i].low <= uP1) { uP1 = rates[i].low; uB1 = i; }
   int bPeak = uB1;
   double pPeak = uP1;
   if(uB1 < copied - 1)
   {
      pPeak = rates[uB1 + 1].high;
      bPeak = uB1 + 1;
      for(int i = uB1 + 1; i < copied; i++)
         if(rates[i].high >= pPeak) { pPeak = rates[i].high; bPeak = i; }
   }
   bool uValid = ((bPeak - uB1) >= 5 && pPeak > uP1);

   // 2) Bearish anchor (last absolute High in [startIdx .. copied-1])
   int dB1 = startIdx;
   double dP1 = rates[startIdx].high;
   for(int i = startIdx; i < copied; i++)
      if(rates[i].high >= dP1) { dP1 = rates[i].high; dB1 = i; }
   int bTrough = dB1;
   double pTrough = dP1;
   if(dB1 < copied - 1)
   {
      pTrough = rates[dB1 + 1].low;
      bTrough = dB1 + 1;
      for(int i = dB1 + 1; i < copied; i++)
         if(rates[i].low <= pTrough) { pTrough = rates[i].low; bTrough = i; }
   }
   bool dValid = ((bTrough - dB1) >= 5 && pTrough < dP1);

   // Strict validity: NEVER silently return Bullish=true when neither anchor is valid!
   if(!uValid && !dValid)
      { ev.gann_reason = "INVALID_GANN_NO_VALID_FAN"; return; }

   bool isAutoBull = false;
   if(uValid && dValid)
   {
      double midRange = (dP1 + uP1) * 0.5;
      if(uB1 > dB1)
      {
         double postLowHigh = uP1;
         for(int i = uB1; i < copied; i++)
            if(rates[i].high > postLowHigh) postLowHigh = rates[i].high;
         int bounceSpan = (copied - 1) - uB1;
         isAutoBull = (bounceSpan >= 15 && postLowHigh > uP1 + (dP1 - uP1) * 0.15);
      }
      else
      {
         isAutoBull = (close_now >= midRange);
      }
   }
   else if(uValid)
   {
      isAutoBull = true;
   }
   else
   {
      isAutoBull = false;
   }

   bool drawBull = (isAutoBull && uValid);
   bool drawBear = ((!isAutoBull) && dValid);
   if(!(drawBull || drawBear))
      { ev.gann_reason = "INVALID_GANN_NO_ACTIVE_FAN"; return; }

   ev.gann_is_bull = isAutoBull;
   ev.gann_aligned = ((bullish && isAutoBull) || (!bullish && !isAutoBull)) ? 1 : 0;
   ev.gann_valid   = true;
   ev.gann_reason  = "VALID";
}

void P5_ComputeAtrM1AndRefPrice(const bool bullish, const datetime asof_time, SP5GateEval &ev)
{
   ev.atr_evaluated = true;
   ev.atr_valid     = false;
   if(g_p5_h_atr_m1 == INVALID_HANDLE) { ev.atr_reason = "INVALID_ATR_HANDLE"; return; }
   if(Bars(_Symbol, PERIOD_M1) <= (P5_ATR_SHIFT + P5_ATR_PERIOD))
      { ev.atr_reason = "INVALID_ATR_INSUFFICIENT_HISTORY"; return; }
   if(BarsCalculated(g_p5_h_atr_m1) <= P5_ATR_SHIFT)
      { ev.atr_reason = "INVALID_ATR_NOT_CALCULATED"; return; }

   // Fix1 DEF-02: prove M1 shift=1 is strictly prior to forming M1 shift=0 AND fully closed <= asof_time!
   datetime m1_t0  = iTime(_Symbol, PERIOD_M1, 0);
   datetime m1_t1  = iTime(_Symbol, PERIOD_M1, P5_ATR_SHIFT);
   datetime m1_sec = (datetime)PeriodSeconds(PERIOD_M1);
   ev.atr_t1 = m1_t1;
   if(m1_t1 <= 0 || m1_sec <= 0 || (m1_t0 > 0 && m1_t1 >= m1_t0) || (m1_t1 + m1_sec - 1) > asof_time)
      { ev.atr_reason = "INVALID_ATR_LOOKAHEAD_GUARD"; return; }

   double abuf[];
   ArraySetAsSeries(abuf, true);
   if(CopyBuffer(g_p5_h_atr_m1, 0, P5_ATR_SHIFT, 1, abuf) != 1)
      { ev.atr_reason = "INVALID_ATR_COPY_FAILED"; return; }

   double atr = abuf[0];
   if(!MathIsValidNumber(atr) || atr == EMPTY_VALUE || atr <= 0.0)
      { ev.atr_reason = "INVALID_ATR_VALUE"; return; }

   // Proven exact causal pre-entry equivalent of training FillPrice (fam_features.py L44):
   // PlaceEntry executes market BUY at SYMBOL_ASK and SELL at SYMBOL_BID.
   MqlTick tk;
   if(!SymbolInfoTick(_Symbol, tk))
      { ev.atr_reason = "INVALID_REF_PRICE_TICK"; return; }
   double ref_px = (bullish ? tk.ask : tk.bid);
   if(!MathIsValidNumber(ref_px) || ref_px <= 0.0)
      { ev.atr_reason = "INVALID_REF_PRICE_VALUE"; return; }

   double atr_pct = 100.0 * atr / ref_px;
   if(!MathIsValidNumber(atr_pct) || atr_pct <= 0.0)
      { ev.atr_reason = "INVALID_ATR_PCT"; return; }

   ev.atr_m1      = atr;
   ev.ref_price   = ref_px;
   ev.log_atr_pct = MathLog(MathMax(1e-6, atr_pct));
   ev.atr_valid   = MathIsValidNumber(ev.log_atr_pct);
   ev.atr_reason  = (ev.atr_valid ? "VALID" : "INVALID_LOG_ATR_PCT");
}

void P5_EvaluateSignal(const bool bullish, const datetime asof_time, SP5GateEval &ev)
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
             gbars);
   if(written == 0)
   {
      g_p5_write_errors++;
      Print("PHASE5_CSV_WRITE_ERROR|SigID=", sig_id, "|Err=", GetLastError());
   }
   else
   {
      g_p5_rows_written++;
   }
}
"""


OLD_REF_HANDLE_TOP = r"""void ReferenceHandleSignal(const bool bullish,const SReferencePattern &pattern,const MqlRates &bar,const datetime next_open)
{
   R33Snapshot r33;
   R33Capture(bullish,pattern,r33);
   R34Observe("SIGNAL_OBS",0,0,0,bullish,bar.time);
   string source = "DIVERGENCE_TXT_" + ReferenceScaleName(pattern.scale);
   if(inp_gann_research_export && inp_gann_enable)
   {
      datetime asof_time=(next_open>0 ? next_open-1 : bar.time+PeriodSeconds(_Period)-1);
      GannResearchExportAtSignal(bullish,bar.time,asof_time,bar.close);
   }
   Print("DIVERGENCE_TXT_SIGNAL|Side=",(bullish ? "BUY" : "SELL"),"|Source=",source,
         "|Bar=",TimeToString(bar.time,TIME_DATE|TIME_MINUTES),"|Close=",DoubleToString(bar.close,_Digits),
         "|P1=",pattern.points[0].price,"|P2=",pattern.points[1].price,"|P3=",pattern.points[2].price,
         "|RSI1=",pattern.points[0].rsi,"|RSI2=",pattern.points[1].rsi,"|RSI3=",pattern.points[2].rsi);
   if(!(bullish ? inp_trade_long_positions : inp_trade_short_positions))
   {
      R33Log(r33,bar.time,"DIRECTION");
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=DIRECTION|Side=", bullish ? "BUY" : "SELL");
      return;
   }
   if(!IsSessionActive())
   {
      R33Log(r33,bar.time,"SESSION_FILTER");
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=SESSION_FILTER|Side=", bullish ? "BUY" : "SELL",
            "|Hint=inp_use_session_filter");
      return;
   }
   string gate_reason = "";
   if(!ReferenceCanOpenNewSetup(bullish, gate_reason))
   {
      R33Log(r33,bar.time,"GATE_"+gate_reason);
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=", gate_reason, "|Side=", bullish ? "BUY" : "SELL",
            gate_reason == "NETTING_ACCOUNT" ? "|Hint=HEDGING_ACCOUNT_REQUIRED" : "");
      return;
   }
   if(!R33Pass(r33,inp_r33_mode))
   {
      R33Log(r33,bar.time,"FILTER_REJECT");
      return;
   }"""

NEW_REF_HANDLE_TOP = r"""void ReferenceHandleSignal(const bool bullish,const SReferencePattern &pattern,const MqlRates &bar,const datetime next_open)
{
   R33Snapshot r33;
   R33Capture(bullish,pattern,r33);
   R34Observe("SIGNAL_OBS",0,0,0,bullish,bar.time);
   string source = "DIVERGENCE_TXT_" + ReferenceScaleName(pattern.scale);
   datetime asof_time=(next_open>0 ? next_open-1 : bar.time+(datetime)PeriodSeconds(_Period)-1);
   datetime p5_decision_time = TimeCurrent();
   if(inp_gann_research_export && inp_gann_enable)
   {
      GannResearchExportAtSignal(bullish,bar.time,asof_time,bar.close);
   }
   Print("DIVERGENCE_TXT_SIGNAL|Side=",(bullish ? "BUY" : "SELL"),"|Source=",source,
         "|Bar=",TimeToString(bar.time,TIME_DATE|TIME_MINUTES),"|Close=",DoubleToString(bar.close,_Digits),
         "|P1=",pattern.points[0].price,"|P2=",pattern.points[1].price,"|P3=",pattern.points[2].price,
         "|RSI1=",pattern.points[0].rsi,"|RSI2=",pattern.points[1].rsi,"|RSI3=",pattern.points[2].rsi);
   const bool p5_active = (inp_p5_filter_mode != P5_MODE_OFF || inp_p5_log_gate_csv);
   long p5_sig_id = 0;
   string p5_pkeys = "";
   SP5GateEval p5_ev;
   p5_ev.Reset();
   if(p5_active)
   {
      p5_sig_id = ++g_p5_signal_id;
      g_p5_raw_signals++;
      if(inp_p5_log_gate_csv) p5_pkeys = P5_BuildPivotKeys(pattern);
   }
   if(!(bullish ? inp_trade_long_positions : inp_trade_short_positions))
   {
      R33Log(r33,bar.time,"DIRECTION");
      if(p5_active)
      {
         g_p5_dir_blocked++;
         if(inp_p5_log_gate_csv)
            P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_decision_time, p5_ev,
                          "DIRECTION_DISABLED", "NOT_ATTEMPTED", 0, "DIRECTION");
      }
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=DIRECTION|Side=", bullish ? "BUY" : "SELL");
      return;
   }
   if(!IsSessionActive())
   {
      R33Log(r33,bar.time,"SESSION_FILTER");
      if(p5_active)
      {
         g_p5_sess_blocked++;
         if(inp_p5_log_gate_csv)
            P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_decision_time, p5_ev,
                          "SESSION_BLOCKED", "NOT_ATTEMPTED", 0, "SESSION_FILTER");
      }
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=SESSION_FILTER|Side=", bullish ? "BUY" : "SELL",
            "|Hint=inp_use_session_filter");
      return;
   }
   string gate_reason = "";
   if(!ReferenceCanOpenNewSetup(bullish, gate_reason))
   {
      R33Log(r33,bar.time,"GATE_"+gate_reason);
      if(p5_active)
      {
         g_p5_concur_blocked++;
         if(inp_p5_log_gate_csv)
            P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_decision_time, p5_ev,
                          gate_reason, "NOT_ATTEMPTED", 0, "CONCURRENCY_" + gate_reason);
      }
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=", gate_reason, "|Side=", bullish ? "BUY" : "SELL",
            gate_reason == "NETTING_ACCOUNT" ? "|Hint=HEDGING_ACCOUNT_REQUIRED" : "");
      return;
   }
   if(!R33Pass(r33,inp_r33_mode))
   {
      R33Log(r33,bar.time,"FILTER_REJECT");
      if(p5_active)
      {
         g_p5_r33_rejected++;
         if(inp_p5_log_gate_csv)
            P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_decision_time, p5_ev,
                          "AVAILABLE", "NOT_ATTEMPTED", 0, "R33_FILTER_REJECT");
      }
      return;
   }
   // --- Phase 5.0 Fix1 Pre-Entry Risk Gate (strictly before mutable setup/geometry state!) ---
   if(p5_active)
   {
      P5_EvaluateSignal(bullish, asof_time, p5_ev);
      if(!p5_ev.allow)
      {
         if(p5_ev.gate_decision == "REJECT_INVALID") g_p5_invalid_rejected++;
         else                                        g_p5_filter_rejected++;
         R33Log(r33, bar.time, (p5_ev.gate_decision == "REJECT_INVALID" ? "P5_INVALID_REJECT" : "P5_FILTER_REJECT"));
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_decision_time, p5_ev,
                       "AVAILABLE", "SKIPPED_BY_FILTER", 0);
         Print("PHASE5_GATE_REJECT|SigID=", p5_sig_id, "|Side=", (bullish ? "BUY" : "SELL"),
               "|Mode=", P5_ModeName(inp_p5_filter_mode), "|Decision=", p5_ev.gate_decision,
               "|Reason=", p5_ev.reject_reason,
               "|Score=", P5_OptNum(p5_ev.score_valid, p5_ev.risk_score, 6),
               "|Thr=", DoubleToString(inp_p5_threshold, 6));
         return;
      }
      if(p5_ev.gate_decision == "ALLOW_INVALID") g_p5_invalid_allowed++;
      g_p5_gate_allowed++;
   }"""


OLD_OPEN_CALL = r"""   bool opened = OpenReferenceTrade(bullish, bar, source);
   R33Log(r33,bar.time,opened ? "OPEN_RETURN_TRUE" : "OPEN_RETURN_FALSE");"""

NEW_OPEN_CALL = r"""   int p5_pre_setup_id = g_next_setup_id;
   bool opened = OpenReferenceTrade(bullish, bar, source);
   R33Log(r33,bar.time,opened ? "OPEN_RETURN_TRUE" : "OPEN_RETURN_FALSE");
   if(p5_active)
   {
      // Fix1 DEF-03: exact SetupID bijection across all 4 broker/tester outcomes!
      bool p5_id_consumed = (g_next_setup_id > p5_pre_setup_id);
      int  p5_idx         = (p5_id_consumed ? FindSetupIndexById(p5_pre_setup_id) : -1);
      int  p5_logged_sid  = (p5_id_consumed ? p5_pre_setup_id : 0);
      string p5_exec_st   = "EXECUTION_FAILED";
      string p5_fail_rsn  = "OPEN_REFERENCE_TRADE_FAILED";
      if(opened)
      {
         g_p5_opened_setups++;
         p5_fail_rsn = "";
         if(p5_id_consumed && p5_idx >= 0 && g_setups[p5_idx].setup_id == p5_pre_setup_id)
            p5_exec_st = (g_setups[p5_idx].current_step >= 1 ? "OPENED" : "OPENED_AWAITING_FILL");
         else
            p5_exec_st = "OPENED";
      }
      else
      {
         g_p5_exec_failed++;
         if(p5_id_consumed)
         {
            g_p5_alloc_unfilled++;
            p5_exec_st  = "ALLOCATED_UNFILLED";
            p5_fail_rsn = "STEP1_ALLOCATED_NOT_FILLED";
         }
      }
      if(inp_p5_log_gate_csv)
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_decision_time, p5_ev,
                       "AVAILABLE", p5_exec_st, p5_logged_sid, p5_fail_rsn);
   }"""


SET_CONFIGS = [
    ("T00_Baseline.set",         0, -0.221700, 0, "T00_Baseline"),
    ("T01_RSI_30.set",           1, -1.318500, 0, "T01_RSI_30"),
    ("T02_RSI_50.set",           1, -0.759700, 0, "T02_RSI_50"),
    ("T03_RSI_70.set",           1, -0.221700, 0, "T03_RSI_70"),
    ("T04_RSI_80.set",           1,  0.110600, 0, "T04_RSI_80"),
    ("T05_RSI_Gann_50.set",      2, -4.161084, 0, "T05_RSI_Gann_50"),
    ("T06_RSI_Gann_70.set",      2, -3.917483, 0, "T06_RSI_Gann_70"),
    ("T07_RSI_Gann_80.set",      2, -3.800858, 0, "T07_RSI_Gann_80"),
    ("T08_RSI_Gann_ATR_70.set",  3, -3.955958, 0, "T08_RSI_Gann_ATR_70"),
    ("T09_Gann_Parity_70.set",   2, -3.917483, 1, "T09_Gann_Parity_70"),
]


def exact_replace(src: str, old: str, new: str, label: str) -> str:
    cnt = src.count(old)
    assert cnt == 1, f"[{label}] Expected exactly 1 match, got {cnt}!"
    return src.replace(old, new, 1)


def main() -> None:
    base_bytes = BASE_EA.read_bytes()
    assert base_bytes.startswith(b"\xef\xbb\xbf"), "Expected UTF-8 BOM in Base EA!"
    assert b"\r\n" not in base_bytes, "Expected LF-only in Base EA!"
    base_txt = base_bytes.decode("utf-8-sig")

    txt = base_txt
    # 1. Header description
    txt = exact_replace(
        txt,
        '#property description "FAM Research 3.3 | Tester only | V5 9.243"\n'
        '#property description "MT5 native closed-bar triple-divergence strategy + independent shadow research instrumentation"',
        '#property description "FAM Research 5.0 Fix1 SignalQuality | Tester only | Base: FAM_Research_3_6B_fix2_PNG"\n'
        '#property description "Phase 5.0-V Audited Pre-Entry Risk Gate (OFF/RSI_M5/RSI_GANN_M15/RSI_GANN_NORM_ATR) - Ref: 3fb587c5"',
        "header_description",
    )
    # 2. Inputs block
    anchor_inp = 'input bool  inp_tester_screenshot_enable = false; // Opt in to STOP/WIN PNGs in Strategy Tester; live behavior unchanged.\n'
    txt = exact_replace(txt, anchor_inp, anchor_inp + P5_INPUTS_BLOCK, "p5_inputs")
    # 3. Module + ReferenceHandleSignal hook
    txt = exact_replace(txt, OLD_REF_HANDLE_TOP, P5_MODULE_BLOCK + "\n" + NEW_REF_HANDLE_TOP, "p5_module_and_gate")
    txt = exact_replace(txt, OLD_OPEN_CALL, NEW_OPEN_CALL, "p5_open_call")
    # 4. OnInit hook
    old_init = (
        '   if(!R33Start())\n'
        '   {\n'
        '      Print("R33 audit file creation failed ",GetLastError());\n'
        '      return INIT_FAILED;\n'
        '   }\n'
        '   return INIT_SUCCEEDED;'
    )
    new_init = (
        '   if(!R33Start())\n'
        '   {\n'
        '      Print("R33 audit file creation failed ",GetLastError());\n'
        '      return INIT_FAILED;\n'
        '   }\n'
        '   if(!P5_Init())\n'
        '   {\n'
        '      Print("Phase 5.0 Fix1 required gate init failed ", GetLastError());\n'
        '      P5_Deinit();\n'
        '      return INIT_FAILED;\n'
        '   }\n'
        '   return INIT_SUCCEEDED;'
    )
    txt = exact_replace(txt, old_init, new_init, "p5_oninit")
    # 5. OnDeinit hook
    old_deinit = 'void OnDeinit(const int reason)\n{\n   if(!MQLInfoInteger(MQL_TESTER)) return;'
    new_deinit = 'void OnDeinit(const int reason)\n{\n   P5_Deinit();\n   if(!MQLInfoInteger(MQL_TESTER)) return;'
    txt = exact_replace(txt, old_deinit, new_deinit, "p5_ondeinit")

    # Write UTF-8 BOM + LF
    OUT_EA.write_bytes(b"\xef\xbb\xbf" + txt.encode("utf-8"))

    # Generate BOTH exact unified diffs!
    diff_base = list(difflib.unified_diff(
        base_txt.splitlines(keepends=True),
        txt.splitlines(keepends=True),
        fromfile="a/FAM_Research_3_6B_fix2_PNG.mq5",
        tofile="b/FAM_Research_5_0_Fix1.mq5",
        n=3,
    ))
    OUT_PATCH_BASE.write_text("".join(diff_base), encoding="utf-8")

    prev50_txt = PREV_50_EA.read_text(encoding="utf-8-sig")
    diff_50 = list(difflib.unified_diff(
        prev50_txt.splitlines(keepends=True),
        txt.splitlines(keepends=True),
        fromfile="a/FAM_Research_5_0_SignalQuality.mq5",
        tofile="b/FAM_Research_5_0_Fix1.mq5",
        n=3,
    ))
    OUT_PATCH_50.write_text("".join(diff_50), encoding="utf-8")

    add_b = sum(1 for l in diff_base if l.startswith("+") and not l.startswith("+++"))
    del_b = sum(1 for l in diff_base if l.startswith("-") and not l.startswith("---"))
    add_5 = sum(1 for l in diff_50 if l.startswith("+") and not l.startswith("+++"))
    del_5 = sum(1 for l in diff_50 if l.startswith("-") and not l.startswith("---"))
    print(f"[01] Built {OUT_EA.name}: {len(txt.splitlines()):,} lines (vs Base: +{add_b}/-{del_b}; vs 5.0: +{add_5}/-{del_5})")

    # Build 10 final .set files and verify 220/220 baseline inputs against 20261223.log!
    ref_lines = BASE_SET_REF.read_text(encoding="utf-8-sig").splitlines()
    # Keep ONLY the 220 baseline lines (strip Phase 4.0 Fix1 extra inputs if any)
    ea_base_inputs = set(re.findall(r"^\s*input\s+(?!group\b)[A-Za-z0-9_]+\s+([A-Za-z0-9_]+)\s*=", base_txt, re.M))
    assert len(ea_base_inputs) == 220, f"Expected 220 base EA inputs, got {len(ea_base_inputs)}"

    clean_base_lines = []
    seen_keys = set()
    for ln in ref_lines:
        if ln.startswith(";") or "=" not in ln:
            continue
        k = ln.split("=", 1)[0].strip()
        if k in ea_base_inputs:
            clean_base_lines.append(ln)
            seen_keys.add(k)
    assert seen_keys == ea_base_inputs, f"Missing base keys: {ea_base_inputs - seen_keys}"

    # Verify 220/220 directly against 20261223.log!
    log_vals = {}
    in_inp = False
    with RAW_LOG.open("r", encoding="utf-16", errors="ignore") as f:
        for ln in f:
            if "started with inputs:" in ln:
                in_inp = True
                continue
            if in_inp:
                m = re.search(r"\s{2,}([A-Za-z0-9_]+)=(.*)$", ln.rstrip())
                if m and m.group(1) in ea_base_inputs:
                    log_vals[m.group(1)] = m.group(2).strip()
                elif "Core 1" in ln and "=" not in ln and "===============" not in ln and len(log_vals) > 100:
                    break
    assert len(log_vals) == 220, f"Expected 220 log inputs, got {len(log_vals)}"
    for ln in clean_base_lines:
        k, v = ln.split("=", 1)
        sv = v.split("||")[0].strip()
        lv = log_vals[k.strip()]
        same = (sv == lv)
        if not same:
            try:
                same = abs(float(sv) - float(lv)) < 1e-12
            except Exception:
                pass
        assert same, f"Baseline mismatch vs 20261223.log on {k}: set={sv} vs log={lv}"

    # Write all 10 .set files (UTF-16LE with BOM OR UTF-8 BOM — match Phase 4.0/5.0 UTF-8 BOM MT5 Strategy Tester format)
    non_filter_snapshots = []
    for fname, mode, thr, gmode, rtag in SET_CONFIGS:
        header = [
            f"; FAM Phase 5.0 Fix1 Strategy Tester Preset: {rtag}",
            "; EA: FAM_Research_5_0_Fix1.mq5 | Research Ref: 3fb587c569d1c0e42b01b6bec1055717b8ba54cc",
            "; 220/220 baseline parameters verified 100% identical to 20261223.log",
        ]
        p5_lines = [
            f"inp_p5_filter_mode={mode}",
            f"inp_p5_threshold={thr:.6f}",
            f"inp_p5_gann_mode={gmode}",
            "inp_p5_invalid_policy=0",
            "inp_p5_log_gate_csv=true",
            "inp_p5_log_all_feats=true",
            f"inp_p5_run_tag={rtag}",
        ]
        full = "\r\n".join(header + clean_base_lines + p5_lines) + "\r\n"
        (OUT_SETS / fname).write_bytes(b"\xef\xbb\xbf" + full.encode("utf-8"))
        # Snapshot non-filter params (220 base + 3 fixed P5 params = 223 identical params)
        non_filter_snapshots.append(tuple(clean_base_lines + p5_lines[3:6]))

    assert len(set(non_filter_snapshots)) == 1, "Non-filter parameters diverged across .set files!"
    print(f"[01] Generated 10 final .set files in {OUT_SETS} — VERIFIED 220/220 vs 20261223.log + 223/223 identical across T00..T09!")


if __name__ == "__main__":
    main()
