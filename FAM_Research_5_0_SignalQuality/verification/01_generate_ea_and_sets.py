#!/usr/bin/env python3
"""
FAM Phase 5.0 — Verification Script 01:
Generates:
  1. FAM_Research_5_0_SignalQuality/FAM_Research_5_0_SignalQuality.mq5
     (surgically derived from verified main:FAM_Research_3_6B_fix2_PNG.mq5, SHA256=db718e29...)
  2. FAM_Research_5_0_SignalQuality/FAM_Phase_5_0_Code_Diff.patch (exact unified diff)
  3. 10 Independent MT5 Strategy Tester .set files (T00_Baseline.set .. T09_Gann_Parity_70.set)
     using the EXACT 220 baseline inputs from verified 20261223.log!
"""
from __future__ import annotations

import difflib
import hashlib
from pathlib import Path

ROOT = Path("/home/user/FAM")
BASE_EA_PATH = Path("/tmp/fam_p43_raw/main_artifacts/FAM_Research_3_6B_fix2_PNG.mq5")
EXPECTED_BASE_SHA256 = "db718e29807f1ad097050cdf6414dfe254c5e62b46a6aa253df5a9bffb73a2ff"
LOG_20261223_PATH = Path("/tmp/fam_p43_raw/extracted/data/Files/20261223.log")

OUT_DIR = ROOT / "FAM_Research_5_0_SignalQuality"
SETS_DIR = OUT_DIR / "sets"
NEW_EA_PATH = OUT_DIR / "FAM_Research_5_0_SignalQuality.mq5"
PATCH_PATH = OUT_DIR / "FAM_Phase_5_0_Code_Diff.patch"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(src: str, old: str, new: str, label: str) -> str:
    cnt = src.count(old)
    if cnt != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {cnt}")
    return src.replace(old, new, 1)


# ==============================================================================
# SURGICAL MQL5 PATCH BLOCKS (ZERO CHANGES TO CORE STRATEGY OR EXIT LOGIC)
# ==============================================================================

HEADER_OLD = """#property description "FAM Research 3.3 | Tester only | V5 9.243"
#property description "MT5 native closed-bar triple-divergence strategy + independent shadow research instrumentation"
"""

HEADER_NEW = """#property description "FAM Research 5.0 SignalQuality | Tester only | Base: FAM_Research_3_6B_fix2_PNG"
#property description "Phase 5.0 Pre-Entry Risk Gate (OFF / RSI_M5 / RSI_GANN_M15 / RSI_GANN_NORM_ATR) - Ref: 3fb587c5"
"""

INPUTS_ANCHOR = """input int inp_r33_mode = 0; // 0 Base, 1 D, 2 D+RSI15, 3 D+RSI30, 4 D+EMA5, 5 D+DI60, 6 B
input bool  inp_tester_screenshot_enable = false; // Opt in to STOP/WIN PNGs in Strategy Tester; live behavior unchanged.
"""

INPUTS_ADDITION = INPUTS_ANCHOR + """//========================================================
// PHASE 5.0 SIGNAL QUALITY PRE-ENTRY GATE (RESEARCH ONLY)
// Reference commit: 3fb587c569d1c0e42b01b6bec1055717b8ba54cc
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
input bool                   inp_p5_log_gate_csv   = true;               // Export Phase5_SignalGate.csv (Zero Trade Impact)
input bool                   inp_p5_log_all_feats  = false;              // Also compute unused features for CSV diagnostics
"""

HANDLE_SIGNAL_OLD = """void ReferenceHandleSignal(const bool bullish,const SReferencePattern &pattern,const MqlRates &bar,const datetime next_open)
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
   }
   // Publish only the selected geometry to passive exports and Stop-Signal PNG snapshots.
   // Detection itself never consults the legacy pivot buffers, profile, OB or LIVE_P3 stream.
   g_live_div_scale = pattern.scale;
   for(int p = 0; p < 3; p++)
   {
      SReferencePair point = pattern.points[p];
      g_live_div_price[p] = point.price;
      g_live_div_rsi[p] = point.rsi;
      g_live_div_time[p] = g_ref_history[point.pi % REF_HISTORY].time;
      g_live_div_rsi_time[p] = g_ref_history[point.ri % REF_HISTORY].time;
      int shift = 1 + g_ref_index - point.pi;
      int rsi_shift = 1 + g_ref_index - point.ri;
      double prominence_atr=ReferenceResearchProminenceATR(point.pi,bullish,ReferenceResearchScaleLeft(pattern.scale));
      if(!ReferenceValid(prominence_atr)) prominence_atr=-1.0;
      if(bullish) g_bull_pivots[p].Set(point.price,point.rsi,g_live_div_time[p],shift,1,bar.time,rsi_shift,prominence_atr);
      else        g_bear_pivots[p].Set(point.price,point.rsi,g_live_div_time[p],shift,0,bar.time,rsi_shift,prominence_atr);
   }
   if(bullish) { g_bull_piv_cnt = 3; g_last_bull_sig_time = bar.time; }
   else        { g_bear_piv_cnt = 3; g_last_bear_sig_time = bar.time; }
   g_last_was_bull = bullish;
   g_last_signal_time = bar.time;
   g_piv1_dist = g_ref_index - pattern.points[2].pi;
   g_piv2_dist = pattern.points[2].pi - pattern.points[0].pi;
   g_live_div_geometry_ready = true;
   // Immediate entry FIRST (zero delay before chart object creation); render
   // the BUY/SELL chart label only after the market order is submitted.
   bool opened = OpenReferenceTrade(bullish, bar, source);
   R33Log(r33,bar.time,opened ? "OPEN_RETURN_TRUE" : "OPEN_RETURN_FALSE");
   if(opened && (!g_testing || g_visual) && (bullish ? inp_reference_show_bull : inp_reference_show_bear))
   {
      string sigName = "DIVSIG_" + (bullish ? "BUY_" : "SELL_") + TimeToString(bar.time, TIME_DATE | TIME_MINUTES | TIME_SECONDS);
      ObjectDelete(0, sigName);
      double sigY = bullish ? bar.low : bar.high;
      if(ObjectCreate(0, sigName, OBJ_TEXT, 0, bar.time, sigY))
      {
         ObjectSetString(0, sigName, OBJPROP_TEXT, bullish ? "BUY" : "SELL");
         ObjectSetInteger(0, sigName, OBJPROP_COLOR, bullish ? inp_bullish_color : inp_bearish_color);
         ObjectSetInteger(0, sigName, OBJPROP_ANCHOR, bullish ? ANCHOR_UPPER : ANCHOR_LOWER);
         ObjectSetInteger(0, sigName, OBJPROP_FONTSIZE, 11);
         ObjectSetInteger(0, sigName, OBJPROP_BACK, false);
      }
   }
   g_live_div_geometry_ready = false;
}"""

P5_MODULE_AND_HANDLE_SIGNAL_NEW = """// ============================================================================
// PHASE 5.0 PRE-ENTRY SIGNAL QUALITY GATE MODULE (RESEARCH ONLY)
// Zero-lookahead, lazy signal-only evaluation, explicit invalid-history state.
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

int  g_p5_h_rsi_m5     = INVALID_HANDLE;
int  g_p5_h_atr_m1     = INVALID_HANDLE;
int  g_p5_gate_file    = INVALID_HANDLE;
long g_p5_signal_id    = 0;
long g_p5_rows_written = 0;
long g_p5_allow_cnt    = 0;
long g_p5_reject_cnt   = 0;
long g_p5_invalid_cnt  = 0;
long g_p5_concur_cnt   = 0;
long g_p5_execfail_cnt = 0;

struct SP5GateEval
{
   bool     rsi_evaluated;
   bool     rsi_valid;
   double   rsi_s1;
   double   rsi_s6;
   double   rsi_slope;
   string   rsi_reason;

   bool     gann_evaluated;
   bool     gann_valid;
   bool     gann_is_bull;
   int      gann_aligned;
   string   gann_reason;

   bool     atr_evaluated;
   bool     atr_valid;
   double   atr_m1;
   double   ref_price;
   double   log_atr_pct;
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
      rsi_evaluated  = false; rsi_valid  = false; rsi_s1 = 0.0; rsi_s6 = 0.0; rsi_slope = 0.0; rsi_reason = "NOT_EVALUATED";
      gann_evaluated = false; gann_valid = false; gann_is_bull = false; gann_aligned = -1; gann_reason = "NOT_EVALUATED";
      atr_evaluated  = false; atr_valid  = false; atr_m1 = 0.0; ref_price = 0.0; log_atr_pct = 0.0; atr_reason = "NOT_EVALUATED";
      score_valid    = false; risk_score = 0.0;
      req_valid      = true;  allow      = true;
      validity       = "NOT_EVALUATED";
      gate_decision  = "BYPASSED";
      reject_reason  = "NONE";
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

string P5_OptNum(const bool ok, const double v, const int digits)
{
   if(!ok || !MathIsValidNumber(v) || v == EMPTY_VALUE) return "";
   return DoubleToString(v, digits);
}

bool P5_NeedRsiHandle()
{
   if(inp_p5_filter_mode != P5_MODE_OFF) return true;
   if(inp_p5_log_gate_csv && inp_p5_log_all_feats) return true;
   return false;
}

bool P5_NeedGannEval()
{
   if(inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR) return true;
   if(inp_p5_log_gate_csv && inp_p5_log_all_feats) return true;
   return false;
}

bool P5_NeedAtrHandle()
{
   if(inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR) return true;
   if(inp_p5_log_gate_csv && inp_p5_log_all_feats) return true;
   return false;
}

bool P5_Init()
{
   g_p5_h_rsi_m5     = INVALID_HANDLE;
   g_p5_h_atr_m1     = INVALID_HANDLE;
   g_p5_gate_file    = INVALID_HANDLE;
   g_p5_signal_id    = 0;
   g_p5_rows_written = 0;
   g_p5_allow_cnt    = 0;
   g_p5_reject_cnt   = 0;
   g_p5_invalid_cnt  = 0;
   g_p5_concur_cnt   = 0;
   g_p5_execfail_cnt = 0;

   if(P5_NeedRsiHandle())
   {
      g_p5_h_rsi_m5 = iRSI(_Symbol, PERIOD_M5, P5_RSI_PERIOD, PRICE_CLOSE);
      if(g_p5_h_rsi_m5 == INVALID_HANDLE)
      {
         Print("PHASE5_INIT_ERROR|Failed to create iRSI(M5,14)|Err=", GetLastError());
         return false;
      }
   }
   if(P5_NeedAtrHandle())
   {
      g_p5_h_atr_m1 = iATR(_Symbol, PERIOD_M1, P5_ATR_PERIOD);
      if(g_p5_h_atr_m1 == INVALID_HANDLE)
      {
         Print("PHASE5_INIT_ERROR|Failed to create iATR(M1,4)|Err=", GetLastError());
         return false;
      }
   }
   if(inp_p5_log_gate_csv)
   {
      string fname = "Phase5_SignalGate.csv";
      g_p5_gate_file = FileOpen(fname, FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON, ',', CP_UTF8);
      if(g_p5_gate_file == INVALID_HANDLE)
      {
         Print("PHASE5_INIT_ERROR|Failed to open ", fname, "|Err=", GetLastError());
         return false;
      }
      FileWrite(g_p5_gate_file,
                "SignalID", "SignalTime", "Direction", "PivotKeys",
                "RSI_M5_Shift1", "RSI_M5_Shift6", "RSI_M5_Slope5",
                "GannDirection", "GannAligned", "GannCalcMode",
                "ATR_M1", "ReferencePrice", "RiskScore", "Threshold",
                "GateDecision", "RejectReason", "FeatureValidity",
                "FeatureAsOfTime", "ConcurrencyStatus", "ExecutionStatus", "SetupID");
      Print("PHASE5_GATE_INIT|Mode=", P5_ModeName(inp_p5_filter_mode),
            "|Threshold=", DoubleToString(inp_p5_threshold, 6),
            "|GannMode=", P5_GannModeName(inp_p5_gann_mode),
            "|InvalidPolicy=", (inp_p5_invalid_policy == P5_INVALID_REJECT ? "REJECT" : "ALLOW"),
            "|LogAllFeats=", (inp_p5_log_all_feats ? "true" : "false"),
            "|CSV=", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\\\Files\\\\", fname);
   }
   else
   {
      Print("PHASE5_GATE_INIT|Mode=", P5_ModeName(inp_p5_filter_mode),
            "|Threshold=", DoubleToString(inp_p5_threshold, 6),
            "|GannMode=", P5_GannModeName(inp_p5_gann_mode),
            "|CSV=DISABLED");
   }
   return true;
}

void P5_Deinit()
{
   if(g_p5_gate_file != INVALID_HANDLE)
   {
      FileClose(g_p5_gate_file);
      g_p5_gate_file = INVALID_HANDLE;
      Print("PHASE5_GATE_END|Mode=", P5_ModeName(inp_p5_filter_mode),
            "|Rows=", g_p5_rows_written,
            "|Allowed=", g_p5_allow_cnt,
            "|Rejected=", g_p5_reject_cnt,
            "|Invalid=", g_p5_invalid_cnt,
            "|ConcurrencyBlocked=", g_p5_concur_cnt,
            "|ExecFailed=", g_p5_execfail_cnt);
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
   // Strict zero-lookahead guard: M5 shift=1 must be fully completed <= asof_time
   datetime m5_t1 = iTime(_Symbol, PERIOD_M5, P5_RSI_SHIFT_NOW);
   datetime m5_sec = (datetime)PeriodSeconds(PERIOD_M5);
   if(m5_t1 <= 0 || m5_sec <= 0 || (m5_t1 + m5_sec - 1) > asof_time)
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
   ev.rsi_s1    = r1;
   ev.rsi_s6    = r6;
   ev.rsi_slope = dir_sign * (r1 - r6) / P5_RSI_SLOPE_BARS;
   ev.rsi_valid = MathIsValidNumber(ev.rsi_slope);
   ev.rsi_reason = (ev.rsi_valid ? "VALID" : "INVALID_RSI_SLOPE_NAN");
}

void P5_ComputeGannM15(const bool bullish, const datetime asof_time, const ENUM_P5_GANN_CALC_MODE calc_mode, SP5GateEval &ev)
{
   ev.gann_evaluated = true;
   ev.gann_valid     = false;
   ev.gann_aligned   = -1;

   const int lb  = P5_GANN_LOOKBACK;
   const int req = (int)MathMin(4800, MathMax(60, lb) + P5_GANN_REQ_EXTRA); // exact 1260 bars (L54086)
   const datetime tf_sec = (datetime)PeriodSeconds(PERIOD_M15);
   if(asof_time <= 0 || tf_sec <= 0)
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
   if(copied < P5_GANN_MIN_BARS)
      { ev.gann_reason = "INVALID_GANN_INSUFFICIENT_HISTORY"; return; } // NEVER silent Bullish=true fallback!
   if(rates[copied - 1].time > asof_time)
      { ev.gann_reason = "INVALID_GANN_FUTURE_BAR"; return; }

   if(calc_mode == P5_GANN_M15_CLOSED)
   {
      // Strict zero-lookahead check: newest M15 bar must be fully closed <= asof_time
      if((rates[copied - 1].time + tf_sec - 1) > asof_time)
         { ev.gann_reason = "INVALID_GANN_UNCLOSED_M15"; return; }
   }
   else
   {
      // Exact M1_REBUILD port from GannResearchExportAtSignal (L54098-L54120)
      int li = copied - 1;
      datetime bar_open = rates[li].time;
      if(asof_time >= bar_open && asof_time < (bar_open + tf_sec))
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
            // Strictly causal: only completed M1 bars in [bar_open .. asof_time]
            if(m1r[j].time < bar_open || m1r[j].time > asof_time) continue;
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

   datetime m1_t1 = iTime(_Symbol, PERIOD_M1, P5_ATR_SHIFT);
   if(m1_t1 <= 0 || m1_t1 > asof_time)
      { ev.atr_reason = "INVALID_ATR_LOOKAHEAD_GUARD"; return; }

   double abuf[];
   ArraySetAsSeries(abuf, true);
   if(CopyBuffer(g_p5_h_atr_m1, 0, P5_ATR_SHIFT, 1, abuf) != 1)
      { ev.atr_reason = "INVALID_ATR_COPY_FAILED"; return; }

   double atr = abuf[0];
   if(!MathIsValidNumber(atr) || atr == EMPTY_VALUE || atr <= 0.0)
      { ev.atr_reason = "INVALID_ATR_VALUE"; return; }

   // Proven exact causal pre-entry equivalent of training FillPrice (fam_features.py L44):
   // PlaceEntry executes market BUY at SYMBOL_ASK and SELL at SYMBOL_BID (0/6341 B4 decision flips).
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
   const bool req_rsi  = (inp_p5_filter_mode != P5_MODE_OFF);
   const bool req_gann = (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR);
   const bool req_atr  = (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR);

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
      g_p5_invalid_cnt++;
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
      g_p5_invalid_cnt++;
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
                   const string pivot_keys, const datetime asof_time, const SP5GateEval &ev,
                   const string concurrency_status, const string exec_status, const int setup_id,
                   const string override_reject_reason = "")
{
   if(!inp_p5_log_gate_csv || g_p5_gate_file == INVALID_HANDLE) return;

   string gann_dir = "";
   if(ev.gann_evaluated)
      gann_dir = (ev.gann_valid ? (ev.gann_is_bull ? "BULL" : "BEAR") : "INVALID");
   string gann_al = (ev.gann_evaluated && ev.gann_valid) ? IntegerToString(ev.gann_aligned) : "";
   string rej     = (override_reject_reason != "" ? override_reject_reason : ev.reject_reason);
   string thr_str = (inp_p5_filter_mode == P5_MODE_OFF ? "" : DoubleToString(inp_p5_threshold, 6));

   FileWrite(g_p5_gate_file,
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
             P5_OptNum(ev.atr_valid, ev.atr_m1, _Digits),
             P5_OptNum(ev.atr_valid, ev.ref_price, _Digits),
             P5_OptNum(ev.score_valid, ev.risk_score, 6),
             thr_str,
             ev.gate_decision,
             rej,
             ev.validity,
             TimeToString(asof_time, TIME_DATE|TIME_SECONDS),
             concurrency_status,
             exec_status,
             IntegerToString(setup_id));
   g_p5_rows_written++;
}

void ReferenceHandleSignal(const bool bullish,const SReferencePattern &pattern,const MqlRates &bar,const datetime next_open)
{
   R33Snapshot r33;
   R33Capture(bullish,pattern,r33);
   R34Observe("SIGNAL_OBS",0,0,0,bullish,bar.time);
   string source = "DIVERGENCE_TXT_" + ReferenceScaleName(pattern.scale);
   datetime asof_time=(next_open>0 ? next_open-1 : bar.time+(datetime)PeriodSeconds(_Period)-1);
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
      if(inp_p5_log_gate_csv) p5_pkeys = P5_BuildPivotKeys(pattern);
   }
   if(!(bullish ? inp_trade_long_positions : inp_trade_short_positions))
   {
      R33Log(r33,bar.time,"DIRECTION");
      if(inp_p5_log_gate_csv)
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_ev, "DIRECTION_DISABLED", "NOT_ATTEMPTED", 0, "DIRECTION");
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=DIRECTION|Side=", bullish ? "BUY" : "SELL");
      return;
   }
   if(!IsSessionActive())
   {
      R33Log(r33,bar.time,"SESSION_FILTER");
      if(inp_p5_log_gate_csv)
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_ev, "SESSION_BLOCKED", "NOT_ATTEMPTED", 0, "SESSION_FILTER");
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
         g_p5_concur_cnt++;
         if(inp_p5_log_gate_csv)
            P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_ev, gate_reason, "NOT_ATTEMPTED", 0, "CONCURRENCY_" + gate_reason);
      }
      Print("DIVERGENCE_TXT_SIGNAL_BLOCKED|Reason=", gate_reason, "|Side=", bullish ? "BUY" : "SELL",
            gate_reason == "NETTING_ACCOUNT" ? "|Hint=HEDGING_ACCOUNT_REQUIRED" : "");
      return;
   }
   if(!R33Pass(r33,inp_r33_mode))
   {
      R33Log(r33,bar.time,"FILTER_REJECT");
      if(inp_p5_log_gate_csv)
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_ev, "AVAILABLE", "NOT_ATTEMPTED", 0, "R33_FILTER_REJECT");
      return;
   }
   // --- Phase 5.0 Pre-Entry Risk Gate (before any mutable setup/geometry state!) ---
   if(p5_active)
   {
      P5_EvaluateSignal(bullish, asof_time, p5_ev);
      if(!p5_ev.allow)
      {
         g_p5_reject_cnt++;
         R33Log(r33, bar.time, "P5_FILTER_REJECT");
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_ev, "AVAILABLE", "SKIPPED_BY_FILTER", 0);
         Print("PHASE5_GATE_REJECT|SigID=", p5_sig_id, "|Side=", (bullish ? "BUY" : "SELL"),
               "|Mode=", P5_ModeName(inp_p5_filter_mode), "|Reason=", p5_ev.reject_reason,
               "|Score=", P5_OptNum(p5_ev.score_valid, p5_ev.risk_score, 6),
               "|Thr=", DoubleToString(inp_p5_threshold, 6));
         return;
      }
      g_p5_allow_cnt++;
   }
   // Publish only the selected geometry to passive exports and Stop-Signal PNG snapshots.
   // Detection itself never consults the legacy pivot buffers, profile, OB or LIVE_P3 stream.
   g_live_div_scale = pattern.scale;
   for(int p = 0; p < 3; p++)
   {
      SReferencePair point = pattern.points[p];
      g_live_div_price[p] = point.price;
      g_live_div_rsi[p] = point.rsi;
      g_live_div_time[p] = g_ref_history[point.pi % REF_HISTORY].time;
      g_live_div_rsi_time[p] = g_ref_history[point.ri % REF_HISTORY].time;
      int shift = 1 + g_ref_index - point.pi;
      int rsi_shift = 1 + g_ref_index - point.ri;
      double prominence_atr=ReferenceResearchProminenceATR(point.pi,bullish,ReferenceResearchScaleLeft(pattern.scale));
      if(!ReferenceValid(prominence_atr)) prominence_atr=-1.0;
      if(bullish) g_bull_pivots[p].Set(point.price,point.rsi,g_live_div_time[p],shift,1,bar.time,rsi_shift,prominence_atr);
      else        g_bear_pivots[p].Set(point.price,point.rsi,g_live_div_time[p],shift,0,bar.time,rsi_shift,prominence_atr);
   }
   if(bullish) { g_bull_piv_cnt = 3; g_last_bull_sig_time = bar.time; }
   else        { g_bear_piv_cnt = 3; g_last_bear_sig_time = bar.time; }
   g_last_was_bull = bullish;
   g_last_signal_time = bar.time;
   g_piv1_dist = g_ref_index - pattern.points[2].pi;
   g_piv2_dist = pattern.points[2].pi - pattern.points[0].pi;
   g_live_div_geometry_ready = true;
   // Immediate entry FIRST (zero delay before chart object creation); render
   // the BUY/SELL chart label only after the market order is submitted.
   int p5_pre_setup_id = g_next_setup_id;
   bool opened = OpenReferenceTrade(bullish, bar, source);
   R33Log(r33,bar.time,opened ? "OPEN_RETURN_TRUE" : "OPEN_RETURN_FALSE");
   if(p5_active)
   {
      int p5_created_sid = (opened && g_next_setup_id > p5_pre_setup_id) ? p5_pre_setup_id : 0;
      if(!opened) g_p5_execfail_cnt++;
      if(inp_p5_log_gate_csv)
         P5_LogGateRow(p5_sig_id, bar.time, bullish, p5_pkeys, asof_time, p5_ev, "AVAILABLE",
                       (opened ? "OPENED" : "EXECUTION_FAILED"), p5_created_sid,
                       (opened ? "" : "OPEN_REFERENCE_TRADE_FAILED"));
   }
   if(opened && (!g_testing || g_visual) && (bullish ? inp_reference_show_bull : inp_reference_show_bear))
   {
      string sigName = "DIVSIG_" + (bullish ? "BUY_" : "SELL_") + TimeToString(bar.time, TIME_DATE | TIME_MINUTES | TIME_SECONDS);
      ObjectDelete(0, sigName);
      double sigY = bullish ? bar.low : bar.high;
      if(ObjectCreate(0, sigName, OBJ_TEXT, 0, bar.time, sigY))
      {
         ObjectSetString(0, sigName, OBJPROP_TEXT, bullish ? "BUY" : "SELL");
         ObjectSetInteger(0, sigName, OBJPROP_COLOR, bullish ? inp_bullish_color : inp_bearish_color);
         ObjectSetInteger(0, sigName, OBJPROP_ANCHOR, bullish ? ANCHOR_UPPER : ANCHOR_LOWER);
         ObjectSetInteger(0, sigName, OBJPROP_FONTSIZE, 11);
         ObjectSetInteger(0, sigName, OBJPROP_BACK, false);
      }
   }
   g_live_div_geometry_ready = false;
}"""

ONINIT_OLD = """   if(!R33Start())
   {
      Print("R33 audit file creation failed ",GetLastError());
      return INIT_FAILED;
   }
   return INIT_SUCCEEDED;
}"""

ONINIT_NEW = """   if(!R33Start())
   {
      Print("R33 audit file creation failed ",GetLastError());
      return INIT_FAILED;
   }
   if(!P5_Init())
   {
      Print("Phase 5.0 SignalQuality gate init failed ", GetLastError());
      P5_Deinit();
      return INIT_FAILED;
   }
   return INIT_SUCCEEDED;
}"""

ONDEINIT_OLD = """void OnDeinit(const int reason)
{
   if(!MQLInfoInteger(MQL_TESTER)) return;"""

ONDEINIT_NEW = """void OnDeinit(const int reason)
{
   P5_Deinit();
   if(!MQLInfoInteger(MQL_TESTER)) return;"""


def parse_baseline_inputs_from_log() -> list[tuple[str, str]]:
    out = []
    in_inputs = False
    with open(LOG_20261223_PATH, encoding="utf-16", errors="replace") as f:
        for ln in f:
            s = ln.rstrip()
            if "started with inputs:" in s:
                in_inputs = True
                continue
            if in_inputs:
                if "Core 1\t  " in s:
                    kv = s.split("Core 1\t  ", 1)[1].strip()
                    if "=" in kv and not kv.startswith("==="):
                        k, v = kv.split("=", 1)
                        out.append((k.strip(), v.strip()))
                else:
                    break
    if len(out) != 220:
        raise RuntimeError(f"Expected 220 baseline inputs from 20261223.log, got {len(out)}")
    return out


def generate_set_files(base_inputs: list[tuple[str, str]]) -> None:
    SETS_DIR.mkdir(parents=True, exist_ok=True)

    # Exact frozen specifications (zero re-optimization!)
    # (filename, description, p5_filter_mode, p5_threshold, p5_gann_mode)
    set_specs = [
        ("T00_Baseline.set",         "Control Baseline: Filter OFF (100% parity with FAM_Research_3_6B_fix2_PNG)",     0, "-0.2217",   0),
        ("T01_RSI_30.set",           "B1 RSI_M5 @ Frozen Dev 30% Retention (S <= -1.3185; exact q30=-1.318489)",      1, "-1.3185",   0),
        ("T02_RSI_50.set",           "B1 RSI_M5 @ Frozen Dev 50% Retention (S <= -0.7597)",                           1, "-0.7597",   0),
        ("T03_RSI_70.set",           "B1 RSI_M5 @ Frozen Dev 70% Retention (S <= -0.2217)",                           1, "-0.2217",   0),
        ("T04_RSI_80.set",           "B1 RSI_M5 @ Frozen Dev 80% Retention (S <= +0.1106)",                           1, "0.1106",    0),
        ("T05_RSI_Gann_50.set",      "B3 RSI_GANN_M15 (M1_REBUILD) @ Frozen Dev 50% Retention (Z <= -4.161084)",      2, "-4.161084", 0),
        ("T06_RSI_Gann_70.set",      "B3 RSI_GANN_M15 (M1_REBUILD) @ Frozen Dev 70% Retention (Z <= -3.917483)",      2, "-3.917483", 0),
        ("T07_RSI_Gann_80.set",      "B3 RSI_GANN_M15 (M1_REBUILD) @ Frozen Dev 80% Retention (Z <= -3.800858)",      2, "-3.800858", 0),
        ("T08_RSI_Gann_ATR_70.set",  "B4 RSI_GANN_NORM_ATR (M1_REBUILD) @ Frozen Dev 70% Retention (Z <= -3.955958)", 3, "-3.955958", 0),
        ("T09_Gann_Parity_70.set",   "B3 RSI_GANN_M15 (M15_CLOSED Parity Test vs T06) @ 70% (Z <= -3.917483)",        2, "-3.917483", 1),
    ]

    non_filter_snapshots = []
    for fname, desc, fmode, thr, gmode in set_specs:
        lines = [
            f"; FAM_Research_5_0_SignalQuality Strategy Tester Parameter Set",
            f"; Config: {fname} — {desc}",
            f"; Base EA: FAM_Research_3_6B_fix2_PNG (220 exact baseline inputs + 6 Phase 5.0 inputs = 226 total)",
            f"; Verified Reference Commit: 3fb587c569d1c0e42b01b6bec1055717b8ba54cc",
            f"; Symbol: XAUUSD | Period: M1 | Deposit: $10,000 | Leverage: 1:100 | Research Stop: $300 | Lot: 0.01",
            "",
        ]
        non_filter = []
        for k, v in base_inputs:
            lines.append(f"{k}={v}")
            non_filter.append((k, v))

        # 6 Phase 5.0 inputs (ONLY inp_p5_filter_mode, inp_p5_threshold, inp_p5_gann_mode vary across T00..T09!)
        lines.append(f"inp_p5_filter_mode={fmode}")
        lines.append(f"inp_p5_threshold={thr}")
        lines.append(f"inp_p5_gann_mode={gmode}")
        lines.append("inp_p5_invalid_policy=0")
        lines.append("inp_p5_log_gate_csv=true")
        lines.append("inp_p5_log_all_feats=true")
        non_filter.extend([
            ("inp_p5_invalid_policy", "0"),
            ("inp_p5_log_gate_csv", "true"),
            ("inp_p5_log_all_feats", "true"),
        ])
        non_filter_snapshots.append((fname, non_filter))

        (SETS_DIR / fname).write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Automated invariant proof: ALL 223 non-filter inputs are 100.0% IDENTICAL across all 10 .set files!
    ref_name, ref_nf = non_filter_snapshots[0]
    for fname, nf in non_filter_snapshots[1:]:
        assert nf == ref_nf, f"Non-filter parameter mismatch between {ref_name} and {fname}!"
    print(f"[01] Generated 10 .set files in {SETS_DIR} — VERIFIED 223/223 non-filter params 100% identical across T00..T09!")


def main() -> None:
    raw_bytes = BASE_EA_PATH.read_bytes()
    actual_sha = sha256_bytes(raw_bytes)
    if actual_sha != EXPECTED_BASE_SHA256:
        raise RuntimeError(f"Base EA SHA-256 mismatch: {actual_sha} != {EXPECTED_BASE_SHA256}")
    assert raw_bytes.startswith(b"\xef\xbb\xbf"), "Expected UTF-8 BOM on base EA"

    base_text = raw_bytes.decode("utf-8-sig")
    new_text = base_text
    new_text = replace_once(new_text, HEADER_OLD, HEADER_NEW, "HEADER")
    new_text = replace_once(new_text, INPUTS_ANCHOR, INPUTS_ADDITION, "INPUTS")
    new_text = replace_once(new_text, HANDLE_SIGNAL_OLD, P5_MODULE_AND_HANDLE_SIGNAL_NEW, "P5_MODULE_AND_HANDLE_SIGNAL")
    new_text = replace_once(new_text, ONINIT_OLD, ONINIT_NEW, "ONINIT")
    new_text = replace_once(new_text, ONDEINIT_OLD, ONDEINIT_NEW, "ONDEINIT")

    # Preserve exact UTF-8 BOM + LF encoding of Base EA
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    NEW_EA_PATH.write_bytes(b"\xef\xbb\xbf" + new_text.encode("utf-8"))

    # Generate exact unified diff patch
    diff_lines = list(difflib.unified_diff(
        base_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile="a/FAM_Research_3_6B_fix2_PNG.mq5",
        tofile="b/FAM_Research_5_0_SignalQuality.mq5",
        n=3,
    ))
    PATCH_PATH.write_text("".join(diff_lines), encoding="utf-8")

    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    print(f"[01] Built {NEW_EA_PATH.name}: {len(new_text.splitlines()):,} lines (base={len(base_text.splitlines()):,}, +{added}/-{removed} diff lines)")
    print(f"[01] Saved {PATCH_PATH.name}: {PATCH_PATH.stat().st_size:,} bytes")

    base_inputs = parse_baseline_inputs_from_log()
    generate_set_files(base_inputs)


if __name__ == "__main__":
    main()
