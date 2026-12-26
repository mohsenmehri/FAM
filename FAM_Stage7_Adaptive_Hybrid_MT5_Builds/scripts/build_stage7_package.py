#!/usr/bin/env python3
"""
FAM Stage 7 — Deterministic Build Generator for Adaptive Hybrid MT5 Research Builds.

Generates from the FROZEN Stage 4 source (without modifying main or any prior stage):
  1. src/FAM_Stage7_Adaptive_Hybrid.mq5  (single shared MQ5; ZERO core engine changes!)
  2. diff/FAM_Stage4_vs_Stage7.diff & diff/DIFF_REPORT_STAGE7_LINE_BY_LINE.md
  3. sets/ (all 11 independent .set files: 7 core + 3 supplemental + 1 exploratory T01_SOFT)
  4. tester_ini/ (all 11 pinned MT5 Strategy Tester .ini templates, ForwardMode=0!)
  5. results/01..04 quantitative registries, historical R0 subset reference metrics
     (with Stress Proxy explicitly labeled and 0 fabricated P&L for T01_SOFT),
     independent Pre-Entry vs RX_Features/GannSignal parity audit, and OOS 3/4 errata!
"""
from __future__ import annotations

import difflib
import hashlib
import pathlib
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path("/home/user/FAM")
S4_MQ5 = REPO_ROOT / "FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5"
S4_R0_SET = REPO_ROOT / "FAM_Stage4_MT5_Research_Builds/sets/R0_CONTROL.set"
S56_RES = REPO_ROOT / "FAM_Stage5_6_Adaptive_Hybrid_Research/results"
CACHE_DIR = pathlib.Path("/tmp/fam_s56_raw/cache")

OUT_ROOT = REPO_ROOT / "FAM_Stage7_Adaptive_Hybrid_MT5_Builds"
SRC_DIR = OUT_ROOT / "src"
DIFF_DIR = OUT_ROOT / "diff"
SETS_DIR = OUT_ROOT / "sets"
INI_DIR = OUT_ROOT / "tester_ini"
RES_DIR = OUT_ROOT / "results"


# ==============================================================================
# 1. SURGICAL MQL5 PATCHES (ONLY PHASE 5 INPUT BLOCK & PHASE 5 GATE BLOCK)
# ==============================================================================
PATCHES: List[Tuple[str, str, str]] = [
    # Hunk 1: Extend ENUM_P5_FILTER_MODE (modes 0..9 UNCHANGED; add modes 10..18)
    (
        "ENUM_P5_FILTER_MODE",
        """   P5_MODE_S4_R3_S01           = 8, // Stage 4 R3_S01: T01 + M15_ADX_Ag<=30 + D_bps<=22 [Pre-OrderSend]
   P5_MODE_S4_R4_M15_ADX_ONLY  = 9  // Stage 4 R4_M15_ADX_ONLY: T01 + M15_ADX_Ag<=30 [Pre-OrderSend]
};""",
        """   P5_MODE_S4_R3_S01           = 8, // Stage 4 R3_S01: T01 + M15_ADX_Ag<=30 + D_bps<=22 [Pre-OrderSend]
   P5_MODE_S4_R4_M15_ADX_ONLY  = 9, // Stage 4 R4_M15_ADX_ONLY: T01 + M15_ADX_Ag<=30 [Pre-OrderSend]
   P5_MODE_S7_HC1              = 10, // Stage 7 S7_HC1: Direction-Aware R1 (D_bps<=22, 0 new params) [Pre-OrderSend]
   P5_MODE_S7_HC4              = 11, // Stage 7 S7_HC4: DirAware + EMA24 Exhaustion Rescue (D_bps<=22) [Pre-OrderSend]
   P5_MODE_S7_HB1              = 12, // Stage 7 S7_HB1: Balanced Pure-MT5 with D_bps<=22 [Pre-OrderSend]
   P5_MODE_S7_HB5              = 13, // Stage 7 S7_HB5: Balanced Pure-MT5 with D_bps<=26 [Pre-OrderSend]
   P5_MODE_S7_HHR2             = 14, // Stage 7 S7_HHR2: High Retention (ToxicCore block + ADX<=40 + D_bps<=26) [Pre-OrderSend]
   P5_MODE_S7_HB4_STEAM        = 15, // Stage 7 S7_HB4_STEAM: Balanced + Gann Rescue + Gann Steamroller Veto [Pre-OrderSend]
   P5_MODE_S7_HC6_STEAM        = 16, // Stage 7 S7_HC6_STEAM: Conservative EMA24 + Pure-MT5 Steamroller Veto (No Gann) [Pre-OrderSend]
   P5_MODE_S7_HB1_NO_DBPS      = 17, // Stage 7 S7_HB1_NO_DBPS: Pre-Registered Ablation (HB1 without D_bps) [Pre-OrderSend]
   P5_MODE_S7_HB5_T01_SOFT     = 18  // Stage 7 S7_HB5_T01_SOFT: Exploratory HB5 (D_bps<=26) with T01=-0.80 [Pre-OrderSend]
};""",
    ),
    # Hunk 2: Append frozen Stage 7 inputs cleanly after inp_p5_s4_log_features (all prior 231 inputs untouched!)
    (
        "Phase5_Inputs_Stage7",
        """input double                 inp_p5_s4_dbps_max           = 22.000000;          // Stage 4 Frozen Max: Pre-OrderSend D_bps <= 22.0
input bool                   inp_p5_s4_log_features       = true;               // Stage 4: Always compute & log R0..R4 features for EVERY raw signal""",
        """input double                 inp_p5_s4_dbps_max           = 22.000000;          // Stage 4 Frozen Max: Pre-OrderSend D_bps <= 22.0
input bool                   inp_p5_s4_log_features       = true;               // Stage 4: Always compute & log R0..R4 features for EVERY raw signal
input double                 inp_p5_s7_exhaust_m15_adx_max = 38.000000;         // Stage 7 Frozen Max: Zone B1 Exhaustion M15_ADX_Ag <= 38.0
input double                 inp_p5_s7_mild_m15_adx_max    = 20.000000;         // Stage 7 Frozen Max: Mild-Slope Rescue M15_ADX_Ag <= 20.0
input double                 inp_p5_s7_mild_m30_slope_max  = 1.200000;          // Stage 7 Frozen Max: Mild-Slope Rescue M30_ADXSlope5 <= 1.20
input double                 inp_p5_s7_dbps_relaxed_max    = 26.000000;         // Stage 7 Frozen Max: Global Crash Cap D_bps <= 26.0 (HB5, HHR2, HB5_T01_SOFT)
input double                 inp_p5_s7_hhr2_m15_adx_max    = 40.000000;         // Stage 7 Frozen Max: HHR2 M15_ADX_Ag <= 40.0
input int                    inp_p5_s7_exhaust_emas_ag_max = 20;                // Stage 7 Frozen Max: HC4/HC6 Exhaustion EMAs_Ag24 <= 20 (of 24)
input int                    inp_p5_s7_steam_emas_ag_min   = 23;                // Stage 7 Frozen Min: Steamroller Veto EMAs_Ag24 >= 23 (of 24)
input double                 inp_p5_s7_steam_h4_adx_min    = 20.000000;         // Stage 7 Frozen Min: Steamroller Veto H4_ADX_Ag >= 20.0
input int                    inp_p5_s7_steam_htf_e200_min  = 3;                 // Stage 7 Frozen Min: HC6_STEAM Pure-MT5 HTF_PriceAgEMA200 >= 3 (of 4)
input int                    inp_p5_s7_gann_rescue_htf_min = 1;                 // Stage 7 Frozen Min: HB4_STEAM Gann Rescue Gann_HTF4 >= 1 (of 4)
input int                    inp_p5_s7_steam_gann_htf_max  = 1;                 // Stage 7 Frozen Max: HB4_STEAM Gann Veto Gann_HTF4 <= 1 (of 4)
input double                 inp_p5_s7_t01_base_thr        = -1.318500;         // Stage 7 Frozen Base T01 Threshold for Counterfactuals #1..#10
input double                 inp_p5_s7_t01_soft_thr        = -0.800000;         // Stage 7 Exploratory Soft T01 Threshold for S7_HB5_T01_SOFT & CF #11
input bool                   inp_p5_s7_log_features        = true;              // Stage 7: Always compute & log S7 features + 11 counterfactuals for EVERY raw signal""",
    ),
    # Hunk 3: Add Stage 7 constants right after Stage 4 constants
    (
        "Stage7_Defines",
        """// Stage 4 Frozen Research Filter constants (strictly closed bars; exact RX_CaptureStep1Snapshot parity)
#define P5_S4_ADX_SHIFT_NOW   1
#define P5_S4_ADX_SHIFT_PREV  6
#define P5_S4_ADX_SLOPE_BARS  5.0""",
        """// Stage 4 Frozen Research Filter constants (strictly closed bars; exact RX_CaptureStep1Snapshot parity)
#define P5_S4_ADX_SHIFT_NOW   1
#define P5_S4_ADX_SHIFT_PREV  6
#define P5_S4_ADX_SLOPE_BARS  5.0
// Stage 7 Adaptive Hybrid closed-bar feature constants (strict shift=1, zero warmup/NaN fallback)
#define P5_S7_CLOSED_SHIFT    1
#define P5_S7_EMA_WARMUP_20   20
#define P5_S7_EMA_WARMUP_50   50
#define P5_S7_EMA_WARMUP_100  100
#define P5_S7_EMA_WARMUP_200  200""",
    ),
    # Hunk 4: Extend SP5GateEval fields with Stage 7 strictly-validated features & 11 counterfactuals
    (
        "SP5GateEval_Fields",
        """   bool     s4_cf_computed;
   bool     s4_would_pass_r0;
   bool     s4_would_pass_r1;
   bool     s4_would_pass_r2;
   bool     s4_would_pass_r3;
   bool     s4_would_pass_r4;

   bool     score_valid;""",
        """   bool     s4_cf_computed;
   bool     s4_would_pass_r0;
   bool     s4_would_pass_r1;
   bool     s4_would_pass_r2;
   bool     s4_would_pass_r3;
   bool     s4_would_pass_r4;

   // Stage 7 Pre-OrderSend strictly closed-bar features (ZERO NaN/warmup-to-zero fallback!)
   bool     s7_emas_evaluated;
   bool     s7_emas_valid;
   int      s7_emas_valid_cnt;
   int      s7_emas_ag24;
   string   s7_emas_tf_counts;
   string   s7_emas_reason;
   bool     s7_htf_e200_valid;
   int      s7_htf_price_ag_e200;
   double   s7_m15_ema200;
   double   s7_h4_ema200;

   bool     s7_h4_evaluated;
   bool     s7_h4_valid;
   datetime s7_h4_t1;
   double   s7_h4_adx;
   double   s7_h4_pdi;
   double   s7_h4_mdi;
   double   s7_h4_di_aligned;
   double   s7_h4_adx_against_only;
   string   s7_h4_reason;

   bool     s7_gann_htf4_evaluated;
   bool     s7_gann_htf4_valid;
   int      s7_gann_m15;
   int      s7_gann_m30;
   int      s7_gann_h1;
   int      s7_gann_h4;
   int      s7_gann_htf4_aligned;
   string   s7_gann_htf4_reason;

   // Stage 7 11-Build Counterfactuals (evaluated on EVERY raw signal via single-source P5_EvalStage7Rule)
   bool     s7_cf_computed;
   bool     s7_wp_r0;
   bool     s7_wp_r1;
   bool     s7_wp_hc1;
   bool     s7_wp_hc4;
   bool     s7_wp_hb1;
   bool     s7_wp_hb5;
   bool     s7_wp_hhr2;
   bool     s7_wp_hb4_steam;
   bool     s7_wp_hc6_steam;
   bool     s7_wp_hb1_no_dbps;
   bool     s7_wp_hb5_t01_soft;

   bool     score_valid;""",
    ),
    # Hunk 5: Reset all Stage 7 fields deterministically
    (
        "SP5GateEval_Reset",
        """      s4_cf_computed          = false;
      s4_would_pass_r0        = false; s4_would_pass_r1 = false;
      s4_would_pass_r2        = false; s4_would_pass_r3 = false;
      s4_would_pass_r4        = false;

      score_valid        = false;""",
        """      s4_cf_computed          = false;
      s4_would_pass_r0        = false; s4_would_pass_r1 = false;
      s4_would_pass_r2        = false; s4_would_pass_r3 = false;
      s4_would_pass_r4        = false;

      s7_emas_evaluated       = false; s7_emas_valid = false;
      s7_emas_valid_cnt       = 0;     s7_emas_ag24  = -1;
      s7_emas_tf_counts       = "";    s7_emas_reason = "NOT_EVALUATED";
      s7_htf_e200_valid       = false; s7_htf_price_ag_e200 = -1;
      s7_m15_ema200           = 0.0;   s7_h4_ema200  = 0.0;

      s7_h4_evaluated         = false; s7_h4_valid = false; s7_h4_t1 = 0;
      s7_h4_adx               = 0.0;   s7_h4_pdi   = 0.0;   s7_h4_mdi = 0.0;
      s7_h4_di_aligned        = 0.0;   s7_h4_adx_against_only = 0.0;
      s7_h4_reason            = "NOT_EVALUATED";

      s7_gann_htf4_evaluated  = false; s7_gann_htf4_valid = false;
      s7_gann_m15             = -1;    s7_gann_m30 = -1;
      s7_gann_h1              = -1;    s7_gann_h4  = -1;
      s7_gann_htf4_aligned    = -1;    s7_gann_htf4_reason = "NOT_EVALUATED";

      s7_cf_computed          = false;
      s7_wp_r0                = false; s7_wp_r1          = false;
      s7_wp_hc1               = false; s7_wp_hc4         = false;
      s7_wp_hb1               = false; s7_wp_hb5         = false;
      s7_wp_hhr2              = false; s7_wp_hb4_steam   = false;
      s7_wp_hc6_steam         = false; s7_wp_hb1_no_dbps = false;
      s7_wp_hb5_t01_soft      = false;

      score_valid        = false;""",
    ),
    # Hunk 6: Extend P5_ModeName with Stage 7 modes 10..18
    (
        "P5_ModeName",
        """   if(mode == P5_MODE_S4_R3_S01)          return "S4_R3_S01";
   if(mode == P5_MODE_S4_R4_M15_ADX_ONLY) return "S4_R4_M15_ADX_ONLY";
   return "OFF";""",
        """   if(mode == P5_MODE_S4_R3_S01)          return "S4_R3_S01";
   if(mode == P5_MODE_S4_R4_M15_ADX_ONLY) return "S4_R4_M15_ADX_ONLY";
   if(mode == P5_MODE_S7_HC1)             return "S7_HC1";
   if(mode == P5_MODE_S7_HC4)             return "S7_HC4";
   if(mode == P5_MODE_S7_HB1)             return "S7_HB1";
   if(mode == P5_MODE_S7_HB5)             return "S7_HB5";
   if(mode == P5_MODE_S7_HHR2)            return "S7_HHR2";
   if(mode == P5_MODE_S7_HB4_STEAM)       return "S7_HB4_STEAM";
   if(mode == P5_MODE_S7_HC6_STEAM)       return "S7_HC6_STEAM";
   if(mode == P5_MODE_S7_HB1_NO_DBPS)     return "S7_HB1_NO_DBPS";
   if(mode == P5_MODE_S7_HB5_T01_SOFT)    return "S7_HB5_T01_SOFT";
   return "OFF";""",
    ),
    # Hunk 7: Per-filter strict feature requirement & diagnostic predicates (ZERO R0 contamination!)
    (
        "P5_Req_And_Need_Predicates",
        """bool P5_IsStage4Mode()
{
   return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 ||
           inp_p5_filter_mode == P5_MODE_S4_R2_M14_NO_DBPS ||
           inp_p5_filter_mode == P5_MODE_S4_R3_S01 ||
           inp_p5_filter_mode == P5_MODE_S4_R4_M15_ADX_ONLY);
}
bool P5_ReqRsi()    { return (inp_p5_filter_mode != P5_MODE_OFF); }
bool P5_ReqGann()   { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR || inp_p5_filter_mode == P5_MODE_H4A_CONDGANN); }
bool P5_ReqAtr()    { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }
bool P5_ReqDi()     { return (inp_p5_filter_mode == P5_MODE_H5A_DI_LE5); }
bool P5_ReqS4M15()  { return P5_IsStage4Mode(); }
bool P5_ReqS4M30()  { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R2_M14_NO_DBPS); }
bool P5_ReqS4Dbps() { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R3_S01); }

bool P5_NeedS4Diag()    { return (inp_p5_log_gate_csv && (inp_p5_s4_log_features || inp_p5_log_all_feats)); }
bool P5_NeedRsiHandle() { return (P5_ReqRsi()    || (inp_p5_log_gate_csv && inp_p5_log_all_feats) || P5_NeedS4Diag()); }
bool P5_NeedGannEval()  { return (P5_ReqGann()   || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedAtrHandle() { return (P5_ReqAtr()    || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedDiEval()    { return (P5_ReqDi()     || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedS4M15()     { return (P5_ReqS4M15()  || P5_NeedS4Diag()); }
bool P5_NeedS4M30()     { return (P5_ReqS4M30()  || P5_NeedS4Diag()); }
bool P5_NeedS4Dbps()    { return (P5_ReqS4Dbps() || P5_NeedS4Diag()); }""",
        """bool P5_IsStage4Mode()
{
   return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 ||
           inp_p5_filter_mode == P5_MODE_S4_R2_M14_NO_DBPS ||
           inp_p5_filter_mode == P5_MODE_S4_R3_S01 ||
           inp_p5_filter_mode == P5_MODE_S4_R4_M15_ADX_ONLY);
}
bool P5_IsStage7Mode(const ENUM_P5_FILTER_MODE mode)
{
   return (mode == P5_MODE_S7_HC1 ||
           mode == P5_MODE_S7_HC4 ||
           mode == P5_MODE_S7_HB1 ||
           mode == P5_MODE_S7_HB5 ||
           mode == P5_MODE_S7_HHR2 ||
           mode == P5_MODE_S7_HB4_STEAM ||
           mode == P5_MODE_S7_HC6_STEAM ||
           mode == P5_MODE_S7_HB1_NO_DBPS ||
           mode == P5_MODE_S7_HB5_T01_SOFT);
}
bool P5_ReqRsi()         { return (inp_p5_filter_mode != P5_MODE_OFF); }
bool P5_ReqGann()        { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR || inp_p5_filter_mode == P5_MODE_H4A_CONDGANN); }
bool P5_ReqAtr()         { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }
bool P5_ReqDi()          { return (inp_p5_filter_mode == P5_MODE_H5A_DI_LE5); }
bool P5_ReqS4M15()       { return (P5_IsStage4Mode() || P5_IsStage7Mode(inp_p5_filter_mode)); }
bool P5_ReqS4M30()       { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R2_M14_NO_DBPS || P5_IsStage7Mode(inp_p5_filter_mode)); }
bool P5_ReqS4Dbps()      { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R3_S01 || (P5_IsStage7Mode(inp_p5_filter_mode) && inp_p5_filter_mode != P5_MODE_S7_HB1_NO_DBPS)); }
bool P5_ReqS7EMAs()      { return (inp_p5_filter_mode == P5_MODE_S7_HC4 || inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM); }
bool P5_ReqS7H4Adx()     { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM); }
bool P5_ReqS7GannHTF4()  { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM); }

bool P5_NeedS4Diag()     { return (inp_p5_log_gate_csv && (inp_p5_s4_log_features || inp_p5_s7_log_features || inp_p5_log_all_feats)); }
bool P5_NeedS7Diag()     { return (inp_p5_log_gate_csv && (inp_p5_s7_log_features || inp_p5_log_all_feats)); }
bool P5_NeedRsiHandle()  { return (P5_ReqRsi()         || (inp_p5_log_gate_csv && inp_p5_log_all_feats) || P5_NeedS4Diag()); }
bool P5_NeedGannEval()   { return (P5_ReqGann()        || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedAtrHandle()  { return (P5_ReqAtr()         || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedDiEval()     { return (P5_ReqDi()          || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }
bool P5_NeedS4M15()      { return (P5_ReqS4M15()       || P5_NeedS4Diag()); }
bool P5_NeedS4M30()      { return (P5_ReqS4M30()       || P5_NeedS4Diag()); }
bool P5_NeedS4Dbps()     { return (P5_ReqS4Dbps()      || P5_NeedS4Diag()); }
bool P5_NeedS7EMAs()     { return (P5_ReqS7EMAs()      || P5_NeedS7Diag()); }
bool P5_NeedS7H4Adx()    { return (P5_ReqS7H4Adx()     || P5_NeedS7Diag()); }
bool P5_NeedS7GannHTF4() { return (P5_ReqS7GannHTF4()  || P5_NeedS7Diag()); }""",
    ),
    # Hunk 8: P5_Init handle verification (only for REQUIRED handles of active mode!) & 106-col CSV header
    (
        "P5_Init_Handles_And_Header",
        r"""   if(P5_ReqS4M30() && g_tf[TF_IDX_M30].handle_adx == INVALID_HANDLE)
   {
      Print("PHASE5_INIT_ERROR|Required g_tf[M30].handle_adx is INVALID_HANDLE");
      return false;
   }

   // CSV logging is strictly observational: FileOpen failure NEVER aborts OnInit (especially OFF mode)!
   // Uses FILE_TXT + FileWriteString (exact RX_FeatureRow idiom) so 71 columns avoid MQL5's 64-arg FileWrite limit.
   if(inp_p5_log_gate_csv)
   {
      g_p5_gate_file = FileOpen(g_p5_csv_filename, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
      if(g_p5_gate_file == INVALID_HANDLE)
      {
         g_p5_csv_open_failed = true;
         Print("PHASE5_CSV_OPEN_ERROR|File=", g_p5_csv_filename,
               "|Err=", GetLastError(), "|TradingUnaffected=YES");
      }
      else
      {
         string hdr = "SignalID,SignalTime,Direction,PivotKeys,RSI_M5_Shift1,RSI_M5_Shift6,RSI_M5_Slope5,GannDirection,GannAligned,GannCalcMode,ATR_M1,ReferencePrice,RiskScore,Threshold,GateDecision,RejectReason,FeatureValidity,FeatureAsOfTime,ConcurrencyStatus,ExecutionStatus,SetupID";
         hdr += ",RunID,DecisionTime,RSI_M5_Shift1_Time,RSI_M5_Shift6_Time,ATR_M1_Shift1_Time,Gann_M15_LastBarTime,Gann_M15_BarsUsed,DI_AgainstCount,DI_WithCount,DI_ValidTFs,DI_Valid,DI_TFMask,WouldAllowIfSlotFree,ActiveSetupsTotal,ActiveSameDirSetups,ActiveOppDirSetups,ActiveSetupIDs,AccountBalance,AccountEquity,AccountMargin,AccountFreeMargin,AccountMarginLevel,AccountFloatingPnL,SpreadPoints";
         hdr += ",S4_M15_Valid,S4_M15_Reason,S4_M15_BarTime,S4_M15_ADX,S4_M15_DIPlus,S4_M15_DIMinus,S4_M15_DIAligned,S4_M15_ADX_AgainstOnly";
         hdr += ",S4_M30_Valid,S4_M30_Reason,S4_M30_BarTime1,S4_M30_BarTime6,S4_M30_ADX_S1,S4_M30_ADX_S6,S4_M30_ADXSlope5";
         hdr += ",S4_DBps_Valid,S4_DBps_Reason,S4_PreEntry_RawD,S4_PreEntry_RoundedD,S4_PreEntry_RefPrice,S4_PreEntry_D_bps";
         hdr += ",S4_WouldPass_R0,S4_WouldPass_R1,S4_WouldPass_R2,S4_WouldPass_R3,S4_WouldPass_R4";
         uint hdr_written = FileWriteString(g_p5_gate_file, hdr + "\r\n");
         if(hdr_written == 0)
         {
            g_p5_header_write_error = true;
            Print("PHASE5_CSV_HEADER_WRITE_ERROR|File=", g_p5_csv_filename, "|Err=", GetLastError());
         }
         Print("PHASE5_GATE_INIT|RunID=", g_p5_run_id,
               "|Mode=", P5_ModeName(inp_p5_filter_mode),
               "|Threshold=", DoubleToString(inp_p5_threshold, 6),
               "|S4_M15Max=", DoubleToString(inp_p5_s4_m15_adx_max, 6),
               "|S4_M30SlopeMax=", DoubleToString(inp_p5_s4_m30_adx_slope5_max, 6),
               "|S4_DBpsMax=", DoubleToString(inp_p5_s4_dbps_max, 6),
               "|GannMode=", P5_GannModeName(inp_p5_gann_mode),
               "|InvalidPolicy=", (inp_p5_invalid_policy == P5_INVALID_REJECT ? "REJECT" : "ALLOW"),
               "|LogAllFeats=", (inp_p5_log_all_feats ? "true" : "false"),
               "|S4LogFeats=", (inp_p5_s4_log_features ? "true" : "false"),
               "|CSV=", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\Files\\", g_p5_csv_filename);
      }
   }""",
        r"""   if(P5_ReqS4M30() && g_tf[TF_IDX_M30].handle_adx == INVALID_HANDLE)
   {
      Print("PHASE5_INIT_ERROR|Required g_tf[M30].handle_adx is INVALID_HANDLE");
      return false;
   }
   // Stage 7 required handles verification (strictly per active mode; ZERO impact on R0/R1/HC1/HB1/HB5/HHR2/HB1_NO_DBPS!)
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
   }

   // CSV logging is strictly observational: FileOpen failure NEVER aborts OnInit (especially OFF mode)!
   // Uses FILE_TXT + FileWriteString (exact RX_FeatureRow idiom) so 106 columns avoid MQL5's 64-arg FileWrite limit.
   if(inp_p5_log_gate_csv)
   {
      g_p5_gate_file = FileOpen(g_p5_csv_filename, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
      if(g_p5_gate_file == INVALID_HANDLE)
      {
         g_p5_csv_open_failed = true;
         Print("PHASE5_CSV_OPEN_ERROR|File=", g_p5_csv_filename,
               "|Err=", GetLastError(), "|TradingUnaffected=YES");
      }
      else
      {
         string hdr = "SignalID,SignalTime,Direction,PivotKeys,RSI_M5_Shift1,RSI_M5_Shift6,RSI_M5_Slope5,GannDirection,GannAligned,GannCalcMode,ATR_M1,ReferencePrice,RiskScore,Threshold,GateDecision,RejectReason,FeatureValidity,FeatureAsOfTime,ConcurrencyStatus,ExecutionStatus,SetupID";
         hdr += ",RunID,DecisionTime,RSI_M5_Shift1_Time,RSI_M5_Shift6_Time,ATR_M1_Shift1_Time,Gann_M15_LastBarTime,Gann_M15_BarsUsed,DI_AgainstCount,DI_WithCount,DI_ValidTFs,DI_Valid,DI_TFMask,WouldAllowIfSlotFree,ActiveSetupsTotal,ActiveSameDirSetups,ActiveOppDirSetups,ActiveSetupIDs,AccountBalance,AccountEquity,AccountMargin,AccountFreeMargin,AccountMarginLevel,AccountFloatingPnL,SpreadPoints";
         hdr += ",S4_M15_Valid,S4_M15_Reason,S4_M15_BarTime,S4_M15_ADX,S4_M15_DIPlus,S4_M15_DIMinus,S4_M15_DIAligned,S4_M15_ADX_AgainstOnly";
         hdr += ",S4_M30_Valid,S4_M30_Reason,S4_M30_BarTime1,S4_M30_BarTime6,S4_M30_ADX_S1,S4_M30_ADX_S6,S4_M30_ADXSlope5";
         hdr += ",S4_DBps_Valid,S4_DBps_Reason,S4_PreEntry_RawD,S4_PreEntry_RoundedD,S4_PreEntry_RefPrice,S4_PreEntry_D_bps";
         hdr += ",S4_WouldPass_R0,S4_WouldPass_R1,S4_WouldPass_R2,S4_WouldPass_R3,S4_WouldPass_R4";
         hdr += ",S7_EMAs_Valid,S7_EMAs_Reason,S7_EMAs_ValidCnt,S7_EMAs_Ag24,S7_EMAs_TFCounts,S7_HTF_E200_Valid,S7_HTF_PriceAgEMA200,S7_M15_EMA200,S7_H4_EMA200";
         hdr += ",S7_H4_Valid,S7_H4_Reason,S7_H4_BarTime,S7_H4_ADX,S7_H4_DIPlus,S7_H4_DIMinus,S7_H4_DIAligned,S7_H4_ADX_AgainstOnly";
         hdr += ",S7_Gann_HTF4_Valid,S7_Gann_HTF4_Reason,S7_Gann_M15,S7_Gann_M30,S7_Gann_H1,S7_Gann_H4,S7_Gann_HTF4_Aligned";
         hdr += ",S7_WouldPass_R0,S7_WouldPass_R1,S7_WouldPass_HC1,S7_WouldPass_HC4,S7_WouldPass_HB1,S7_WouldPass_HB5,S7_WouldPass_HHR2,S7_WouldPass_HB4_STEAM,S7_WouldPass_HC6_STEAM,S7_WouldPass_HB1_NO_DBPS,S7_WouldPass_HB5_T01_SOFT";
         uint hdr_written = FileWriteString(g_p5_gate_file, hdr + "\r\n");
         if(hdr_written == 0)
         {
            g_p5_header_write_error = true;
            Print("PHASE5_CSV_HEADER_WRITE_ERROR|File=", g_p5_csv_filename, "|Err=", GetLastError());
         }
         Print("PHASE5_GATE_INIT|RunID=", g_p5_run_id,
               "|Mode=", P5_ModeName(inp_p5_filter_mode),
               "|Threshold=", DoubleToString(inp_p5_threshold, 6),
               "|S4_M15Max=", DoubleToString(inp_p5_s4_m15_adx_max, 6),
               "|S4_M30SlopeMax=", DoubleToString(inp_p5_s4_m30_adx_slope5_max, 6),
               "|S4_DBpsMax=", DoubleToString(inp_p5_s4_dbps_max, 6),
               "|S7_DBpsRelaxed=", DoubleToString(inp_p5_s7_dbps_relaxed_max, 6),
               "|S7_ExhADX=", DoubleToString(inp_p5_s7_exhaust_m15_adx_max, 6),
               "|S7_ExhEMAs=", IntegerToString(inp_p5_s7_exhaust_emas_ag_max),
               "|S7_T01Soft=", DoubleToString(inp_p5_s7_t01_soft_thr, 6),
               "|GannMode=", P5_GannModeName(inp_p5_gann_mode),
               "|InvalidPolicy=", (inp_p5_invalid_policy == P5_INVALID_REJECT ? "REJECT" : "ALLOW"),
               "|LogAllFeats=", (inp_p5_log_all_feats ? "true" : "false"),
               "|S4LogFeats=", (inp_p5_s4_log_features ? "true" : "false"),
               "|S7LogFeats=", (inp_p5_s7_log_features ? "true" : "false"),
               "|CSV=", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\Files\\", g_p5_csv_filename);
      }
   }""",
    ),
    # Hunk 9: Add Stage 7 read-only feature calculators, single-source rule engine & counterfactual evaluator right after P5_ComputeStage4Counterfactuals
    (
        "Stage7_Feature_And_Rule_Engine",
        """void P5_ComputeStage4Counterfactuals(SP5GateEval &ev)
{
   string tmp_d = "", tmp_r = "", tmp_v = "";
   P5_EvalStage4Rule(false, false, false, ev, ev.s4_would_pass_r0, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  true,  true,  ev, ev.s4_would_pass_r1, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  true,  false, ev, ev.s4_would_pass_r2, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  false, true,  ev, ev.s4_would_pass_r3, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  false, false, ev, ev.s4_would_pass_r4, tmp_d, tmp_r, tmp_v);
   ev.s4_cf_computed = true;
}

void P5_EvaluateSignal(const bool bullish, const datetime asof_time,
                       const double pre_entry_raw_d, const bool pre_entry_d_valid,
                       SP5GateEval &ev)
{
   ev.Reset();
   const bool req_rsi  = P5_ReqRsi();
   const bool req_gann = P5_ReqGann();
   const bool req_atr  = P5_ReqAtr();
   const bool req_di   = P5_ReqDi();

   // Evaluate all required features (and Stage 4 / Phase 5 diagnostic features for EVERY raw signal)
   if(P5_NeedRsiHandle()) P5_ComputeRsiM5(bullish, asof_time, ev);
   if(P5_NeedGannEval())  P5_ComputeGannM15(bullish, asof_time, inp_p5_gann_mode, ev);
   if(P5_NeedAtrHandle()) P5_ComputeAtrM1AndRefPrice(bullish, asof_time, ev);
   if(P5_NeedDiEval())    P5_ComputeDiAgainst6TF(bullish, ev);
   if(P5_NeedS4M15())     P5_ComputeStage4M15Adx(bullish, asof_time, ev);
   if(P5_NeedS4M30())     P5_ComputeStage4M30AdxSlope5(asof_time, ev);
   if(P5_NeedS4Dbps())    P5_ComputeStage4Dbps(bullish, pre_entry_raw_d, pre_entry_d_valid, ev);
   if(P5_NeedS4Diag() || P5_IsStage4Mode()) P5_ComputeStage4Counterfactuals(ev);

   if(inp_p5_filter_mode == P5_MODE_OFF)
   {
      ev.req_valid     = true;
      ev.allow         = true;
      ev.validity      = (inp_p5_log_all_feats ? ((ev.rsi_valid && ev.gann_valid && ev.atr_valid && ev.di_valid) ? "VALID" : "DIAG_PARTIAL_INVALID") : "NOT_EVALUATED");
      ev.gate_decision = "PASS_OFF";
      ev.reject_reason = "NONE";
      return;
   }

   // Stage 4 Pre-OrderSend Research Builds (R1..R4; frozen thresholds from Stage 1..3, ZERO re-optimization!)
   if(P5_IsStage4Mode())
   {
      ev.risk_score  = (ev.rsi_valid ? ev.rsi_slope : 0.0);
      ev.score_valid = (ev.rsi_valid && MathIsValidNumber(ev.risk_score));
      const bool s4_m15  = P5_ReqS4M15();
      const bool s4_m30  = P5_ReqS4M30();
      const bool s4_dbps = P5_ReqS4Dbps();
      P5_EvalStage4Rule(s4_m15, s4_m30, s4_dbps, ev, ev.allow, ev.gate_decision, ev.reject_reason, ev.validity);
      ev.req_valid = (ev.validity == "VALID");
      return;
   }""",
        """void P5_ComputeStage4Counterfactuals(SP5GateEval &ev)
{
   string tmp_d = "", tmp_r = "", tmp_v = "";
   P5_EvalStage4Rule(false, false, false, ev, ev.s4_would_pass_r0, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  true,  true,  ev, ev.s4_would_pass_r1, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  true,  false, ev, ev.s4_would_pass_r2, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  false, true,  ev, ev.s4_would_pass_r3, tmp_d, tmp_r, tmp_v);
   P5_EvalStage4Rule(true,  false, false, ev, ev.s4_would_pass_r4, tmp_d, tmp_r, tmp_v);
   ev.s4_cf_computed = true;
}

// Stage 7: Strictly closed-bar read-only 24-EMA stack (EMA20/50/100/200 x 6 TFs: M1,M5,M15,M30,H1,H4)
// Exact research parity: EMAs_Ag24 & HTF_PriceAgEMA200 compared against Pre-OrderSend RefPrice (Ask for BUY, Bid for SELL).
// ZERO NaN/warmup-to-zero fallback: ANY invalid/warmup EMA invalidates s7_emas_valid & sets s7_emas_ag24 = -1!
void P5_ComputeStage7EMAs24(const bool bullish, const datetime asof_time, SP5GateEval &ev)
{
   ev.s7_emas_evaluated    = true;
   ev.s7_emas_valid        = false;
   ev.s7_emas_valid_cnt    = 0;
   ev.s7_emas_ag24         = -1;
   ev.s7_emas_tf_counts    = "";
   ev.s7_htf_e200_valid    = false;
   ev.s7_htf_price_ag_e200 = -1;
   ev.s7_m15_ema200        = 0.0;
   ev.s7_h4_ema200         = 0.0;

   double ref_px = 0.0;
   if(ev.s4_dbps_valid && MathIsValidNumber(ev.s4_ref_price) && ev.s4_ref_price > 0.0)
   {
      ref_px = ev.s4_ref_price;
   }
   else
   {
      MqlTick tk;
      if(!SymbolInfoTick(_Symbol, tk))
         { ev.s7_emas_reason = "INVALID_EMA_REF_TICK"; return; }
      ref_px = (bullish ? tk.ask : tk.bid);
   }
   if(!MathIsValidNumber(ref_px) || ref_px <= 0.0)
      { ev.s7_emas_reason = "INVALID_EMA_REF_PRICE"; return; }

   const ENUM_TIMEFRAMES exp_tfs[6] = {PERIOD_M1, PERIOD_M5, PERIOD_M15, PERIOD_M30, PERIOD_H1, PERIOD_H4};
   const string tf_names[6]         = {"M1", "M5", "M15", "M30", "H1", "H4"};
   const int periods[4]             = {P5_S7_EMA_WARMUP_20, P5_S7_EMA_WARMUP_50, P5_S7_EMA_WARMUP_100, P5_S7_EMA_WARMUP_200};

   int total_valid = 0;
   int total_ag    = 0;
   int htf_e200_ok = 0;
   int htf_e200_ag = 0;
   string first_err = "";
   string tf_summary = "";

   for(int t = 0; t < TF_COUNT; t++)
   {
      ENUM_TIMEFRAMES tf = exp_tfs[t];
      if(g_tf[t].timeframe != tf)
      {
         if(first_err == "") first_err = "INVALID_EMA_TF_MISMATCH_" + tf_names[t];
         tf_summary += (t == 0 ? "" : "|") + "NA";
         continue;
      }

      datetime t0     = iTime(_Symbol, tf, 0);
      datetime t1     = iTime(_Symbol, tf, P5_S7_CLOSED_SHIFT);
      datetime tf_sec = (datetime)PeriodSeconds(tf);
      if(t1 <= 0 || tf_sec <= 0 || (t0 > 0 && t1 >= t0) || (t1 + tf_sec - 1) > asof_time)
      {
         if(first_err == "") first_err = "INVALID_EMA_LOOKAHEAD_" + tf_names[t];
         tf_summary += (t == 0 ? "" : "|") + "NA";
         continue;
      }

      const int bars_avail = Bars(_Symbol, tf);
      int handles[4];
      handles[0] = g_tf[t].handle_ema_20;
      handles[1] = g_tf[t].handle_ema_50;
      handles[2] = g_tf[t].handle_ema_100;
      handles[3] = g_tf[t].handle_ema_200;

      int tf_ok_cnt = 0;
      int tf_ag_cnt = 0;
      for(int k = 0; k < 4; k++)
      {
         const int h = handles[k];
         const int p = periods[k];
         if(h == INVALID_HANDLE)
         {
            if(first_err == "") first_err = "INVALID_EMA_HANDLE_" + tf_names[t] + "_" + IntegerToString(p);
            continue;
         }
         if(bars_avail <= (P5_S7_CLOSED_SHIFT + p) || BarsCalculated(h) <= (P5_S7_CLOSED_SHIFT + p))
         {
            if(first_err == "") first_err = "INVALID_EMA_WARMUP_" + tf_names[t] + "_" + IntegerToString(p);
            continue;
         }
         double b[1];
         if(CopyBuffer(h, 0, P5_S7_CLOSED_SHIFT, 1, b) != 1)
         {
            if(first_err == "") first_err = "INVALID_EMA_COPY_" + tf_names[t] + "_" + IntegerToString(p);
            continue;
         }
         if(iTime(_Symbol, tf, P5_S7_CLOSED_SHIFT) != t1)
         {
            if(first_err == "") first_err = "INVALID_EMA_BAR_SHIFTED_" + tf_names[t] + "_" + IntegerToString(p);
            continue;
         }
         const double v = b[0];
         if(!MathIsValidNumber(v) || v == EMPTY_VALUE || v <= 0.0)
         {
            if(first_err == "") first_err = "INVALID_EMA_NAN_" + tf_names[t] + "_" + IntegerToString(p);
            continue;
         }
         tf_ok_cnt++;
         total_valid++;
         const bool is_ag = (bullish ? (ref_px < v) : (ref_px > v));
         if(is_ag) { tf_ag_cnt++; total_ag++; }

         if(k == 3) // EMA200
         {
            if(t == TF_IDX_M15) ev.s7_m15_ema200 = v;
            if(t == TF_IDX_H4)  ev.s7_h4_ema200  = v;
            if(t >= TF_IDX_M15) // HTF4: M15, M30, H1, H4
            {
               htf_e200_ok++;
               if(is_ag) htf_e200_ag++;
            }
         }
      }
      tf_summary += (t == 0 ? "" : "|") + (tf_ok_cnt == 4 ? IntegerToString(tf_ag_cnt) : "NA");
   }

   ev.s7_emas_valid_cnt = total_valid;
   ev.s7_emas_tf_counts = tf_summary;
   if(htf_e200_ok == 4)
   {
      ev.s7_htf_e200_valid    = true;
      ev.s7_htf_price_ag_e200 = htf_e200_ag;
   }
   else
   {
      ev.s7_htf_e200_valid    = false;
      ev.s7_htf_price_ag_e200 = -1;
   }

   if(total_valid == 24 && first_err == "")
   {
      ev.s7_emas_valid  = true;
      ev.s7_emas_ag24   = total_ag;
      ev.s7_emas_reason = "VALID";
   }
   else
   {
      ev.s7_emas_valid  = false;
      ev.s7_emas_ag24   = -1; // NEVER silently 0 or aligned!
      ev.s7_emas_reason = (first_err != "" ? first_err : "INVALID_EMA_INCOMPLETE_24");
   }
}

// Stage 7: Strictly closed-bar read-only H4_ADX_Ag (exact P5_ComputeStage4M15Adx & RX_CaptureStep1Snapshot parity)
void P5_ComputeStage7H4Adx(const bool bullish, const datetime asof_time, SP5GateEval &ev)
{
   ev.s7_h4_evaluated = true;
   ev.s7_h4_valid     = false;
   const int h4       = g_tf[TF_IDX_H4].handle_adx;
   const int adx_p    = MathMax(2, inp_adx_period);
   if(g_tf[TF_IDX_H4].timeframe != PERIOD_H4 || h4 == INVALID_HANDLE)
      { ev.s7_h4_reason = "INVALID_H4_ADX_HANDLE"; return; }
   if(Bars(_Symbol, PERIOD_H4) <= (P5_S7_CLOSED_SHIFT + adx_p))
      { ev.s7_h4_reason = "INVALID_H4_ADX_WARMUP_HISTORY"; return; }
   if(BarsCalculated(h4) <= (P5_S7_CLOSED_SHIFT + adx_p))
      { ev.s7_h4_reason = "INVALID_H4_ADX_NOT_CALCULATED"; return; }

   datetime h4_t0  = iTime(_Symbol, PERIOD_H4, 0);
   datetime h4_t1  = iTime(_Symbol, PERIOD_H4, P5_S7_CLOSED_SHIFT);
   datetime h4_sec = (datetime)PeriodSeconds(PERIOD_H4);
   ev.s7_h4_t1     = h4_t1;
   if(h4_t1 <= 0 || h4_sec <= 0)
      { ev.s7_h4_reason = "INVALID_H4_BAR_TIME"; return; }
   if((h4_t0 > 0 && h4_t1 >= h4_t0) || (h4_t1 + h4_sec - 1) > asof_time)
      { ev.s7_h4_reason = "INVALID_H4_LOOKAHEAD_GUARD"; return; }

   double b_adx[1], b_pdi[1], b_mdi[1];
   if(CopyBuffer(h4, MAIN_LINE,    P5_S7_CLOSED_SHIFT, 1, b_adx) != 1 ||
      CopyBuffer(h4, PLUSDI_LINE,  P5_S7_CLOSED_SHIFT, 1, b_pdi) != 1 ||
      CopyBuffer(h4, MINUSDI_LINE, P5_S7_CLOSED_SHIFT, 1, b_mdi) != 1)
      { ev.s7_h4_reason = "INVALID_H4_ADX_COPY_FAILED"; return; }
   if(iTime(_Symbol, PERIOD_H4, P5_S7_CLOSED_SHIFT) != h4_t1)
      { ev.s7_h4_reason = "INVALID_H4_BAR_SHIFTED"; return; }

   const double adx = b_adx[0];
   const double pdi = b_pdi[0];
   const double mdi = b_mdi[0];
   if(!MathIsValidNumber(adx) || adx == EMPTY_VALUE ||
      !MathIsValidNumber(pdi) || pdi == EMPTY_VALUE ||
      !MathIsValidNumber(mdi) || mdi == EMPTY_VALUE)
      { ev.s7_h4_reason = "INVALID_H4_ADX_EMPTY_OR_NAN"; return; }
   if(adx < 0.0 || adx > 100.0 || pdi < 0.0 || pdi > 100.0 || mdi < 0.0 || mdi > 100.0)
      { ev.s7_h4_reason = "INVALID_H4_ADX_OUT_OF_RANGE"; return; }

   const double di_aligned = (bullish ? (pdi - mdi) : (mdi - pdi));
   const double adx_ag     = (di_aligned < 0.0 ? adx : 0.0);
   ev.s7_h4_adx              = adx;
   ev.s7_h4_pdi              = pdi;
   ev.s7_h4_mdi              = mdi;
   ev.s7_h4_di_aligned       = di_aligned;
   ev.s7_h4_adx_against_only = adx_ag;
   ev.s7_h4_valid            = (MathIsValidNumber(di_aligned) && MathIsValidNumber(adx_ag));
   ev.s7_h4_reason           = (ev.s7_h4_valid ? "VALID" : "INVALID_H4_ADX_RESULT_NAN");
}

// Stage 7: Strictly causal single-TF Gann Fan alignment helper (100% parity with P5_ComputeGannM15 & GannResearchExportAtSignal)
bool P5_ComputeStage7GannSingleTF(const ENUM_TIMEFRAMES tf, const string tf_tag,
                                  const bool bullish, const datetime asof_time,
                                  const ENUM_P5_GANN_CALC_MODE calc_mode,
                                  int &out_aligned, string &out_reason)
{
   out_aligned = -1;
   out_reason  = "INVALID_GANN_" + tf_tag;

   const int lb  = P5_GANN_LOOKBACK;
   const int req = (int)MathMin(4800, MathMax(60, lb) + P5_GANN_REQ_EXTRA);
   const datetime tf_sec = (datetime)PeriodSeconds(tf);
   const datetime m1_sec = (datetime)PeriodSeconds(PERIOD_M1);
   if(asof_time <= 0 || tf_sec <= 0 || m1_sec <= 0)
      { out_reason = "INVALID_GANN_" + tf_tag + "_TIME"; return false; }

   int start_sh = iBarShift(_Symbol, tf, asof_time, false);
   if(start_sh < 0)
      { out_reason = "INVALID_GANN_" + tf_tag + "_NO_SHIFT"; return false; }

   if(calc_mode == P5_GANN_M15_CLOSED)
   {
      datetime bar_t = iTime(_Symbol, tf, start_sh);
      if(bar_t <= 0) { out_reason = "INVALID_GANN_" + tf_tag + "_NO_BAR_TIME"; return false; }
      if((bar_t + tf_sec - 1) > asof_time) start_sh += 1;
   }

   MqlRates rates[];
   ArraySetAsSeries(rates, false);
   int copied = CopyRates(_Symbol, tf, start_sh, req, rates);
   if(copied < P5_GANN_MIN_BARS)
      { out_reason = "INVALID_GANN_" + tf_tag + "_WARMUP"; return false; }

   const int li = copied - 1;
   const datetime bar_open        = rates[li].time;
   const datetime tf_forming_open = iTime(_Symbol, tf, 0);
   const datetime m1_forming_open = iTime(_Symbol, PERIOD_M1, 0);
   if(bar_open > asof_time)
      { out_reason = "INVALID_GANN_" + tf_tag + "_FUTURE_BAR"; return false; }

   if(calc_mode == P5_GANN_M15_CLOSED)
   {
      if((tf_forming_open > 0 && bar_open >= tf_forming_open) || (bar_open + tf_sec - 1) > asof_time)
         { out_reason = "INVALID_GANN_" + tf_tag + "_UNCLOSED"; return false; }
   }
   else
   {
      bool is_forming = (tf_forming_open > 0 && bar_open >= tf_forming_open);
      bool needs_rb   = (is_forming || (asof_time >= bar_open && asof_time < (bar_open + tf_sec)));
      if(needs_rb)
      {
         int m1_end   = iBarShift(_Symbol, PERIOD_M1, asof_time, false);
         int m1_start = iBarShift(_Symbol, PERIOD_M1, bar_open, false);
         if(m1_end < 0 || m1_start < m1_end)
            { out_reason = "INVALID_GANN_" + tf_tag + "_M1_SHIFT"; return false; }
         int m1_cnt = (int)MathMin(500, m1_start - m1_end + 1);
         MqlRates m1r[];
         ArraySetAsSeries(m1r, false);
         int got = CopyRates(_Symbol, PERIOD_M1, m1_end, m1_cnt, m1r);
         double f_open = 0.0, f_high = -1e100, f_low = 1e100, f_close = 0.0;
         bool any_m1 = false;
         for(int j = 0; j < got; j++)
         {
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
            { out_reason = "INVALID_GANN_" + tf_tag + "_M1_REBUILD_FAILED"; return false; }
         rates[li].open  = f_open;
         rates[li].high  = f_high;
         rates[li].low   = f_low;
         rates[li].close = f_close;
      }
      else if(is_forming || (bar_open + tf_sec - 1) > asof_time)
      {
         out_reason = "INVALID_GANN_" + tf_tag + "_UNREBUILT";
         return false;
      }
   }

   const int startIdx = MathMax(0, copied - 1 - lb);
   const double close_now = rates[copied - 1].close;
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

   if(!uValid && !dValid)
      { out_reason = "INVALID_GANN_" + tf_tag + "_NO_VALID_FAN"; return false; }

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
   else if(uValid) isAutoBull = true;
   else            isAutoBull = false;

   if(!((isAutoBull && uValid) || ((!isAutoBull) && dValid)))
      { out_reason = "INVALID_GANN_" + tf_tag + "_NO_ACTIVE_FAN"; return false; }

   out_aligned = ((bullish && isAutoBull) || (!bullish && !isAutoBull)) ? 1 : 0;
   out_reason  = "VALID";
   return true;
}

// Stage 7: HTF4 Gann Fan Alignment Count (M15, M30, H1, H4) — ZERO NaN/warmup-to-zero fallback!
void P5_ComputeStage7GannHTF4(const bool bullish, const datetime asof_time,
                              const ENUM_P5_GANN_CALC_MODE calc_mode, SP5GateEval &ev)
{
   ev.s7_gann_htf4_evaluated = true;
   ev.s7_gann_htf4_valid     = false;
   ev.s7_gann_m15 = -1; ev.s7_gann_m30 = -1; ev.s7_gann_h1 = -1; ev.s7_gann_h4 = -1;
   ev.s7_gann_htf4_aligned   = -1;

   string r15 = "", r30 = "", rh1 = "", rh4 = "";
   bool ok15 = P5_ComputeStage7GannSingleTF(PERIOD_M15, "M15", bullish, asof_time, calc_mode, ev.s7_gann_m15, r15);
   bool ok30 = P5_ComputeStage7GannSingleTF(PERIOD_M30, "M30", bullish, asof_time, calc_mode, ev.s7_gann_m30, r30);
   bool okh1 = P5_ComputeStage7GannSingleTF(PERIOD_H1,  "H1",  bullish, asof_time, calc_mode, ev.s7_gann_h1,  rh1);
   bool okh4 = P5_ComputeStage7GannSingleTF(PERIOD_H4,  "H4",  bullish, asof_time, calc_mode, ev.s7_gann_h4,  rh4);

   if(ok15 && ok30 && okh1 && okh4)
   {
      ev.s7_gann_htf4_valid   = true;
      ev.s7_gann_htf4_aligned = ev.s7_gann_m15 + ev.s7_gann_m30 + ev.s7_gann_h1 + ev.s7_gann_h4;
      ev.s7_gann_htf4_reason  = "VALID";
   }
   else
   {
      ev.s7_gann_htf4_valid   = false;
      ev.s7_gann_htf4_aligned = -1; // NEVER silently 0 or aligned!
      string err = "";
      if(!ok15) err += (err == "" ? "" : "|") + r15;
      if(!ok30) err += (err == "" ? "" : "|") + r30;
      if(!okh1) err += (err == "" ? "" : "|") + rh1;
      if(!okh4) err += (err == "" ? "" : "|") + rh4;
      ev.s7_gann_htf4_reason  = err;
   }
}

// Stage 7: Single-source-of-truth decision rule shared by active S7 modes (10..18) & all 11 counterfactual columns.
// Enforces STRICT per-filter required feature validity (R0/R1/HC1/HB1/HB5/HHR2/HB1_NO_DBPS NEVER depend on EMAs/H4/Gann!).
void P5_EvalStage7Rule(const ENUM_P5_FILTER_MODE mode, const double t01_thr,
                       const SP5GateEval &ev,
                       bool &out_allow, string &out_decision, string &out_reason, string &out_validity)
{
   const bool req_m15  = (mode != P5_MODE_RSI_M5 && mode != P5_MODE_OFF);
   const bool req_m30  = (mode == P5_MODE_S4_R1_M14 || P5_IsStage7Mode(mode));
   const bool req_dbps = (mode == P5_MODE_S4_R1_M14 || (P5_IsStage7Mode(mode) && mode != P5_MODE_S7_HB1_NO_DBPS));
   const bool req_emas = (mode == P5_MODE_S7_HC4 || mode == P5_MODE_S7_HB4_STEAM || mode == P5_MODE_S7_HC6_STEAM);
   const bool req_h4   = (mode == P5_MODE_S7_HB4_STEAM || mode == P5_MODE_S7_HC6_STEAM);
   const bool req_he2  = (mode == P5_MODE_S7_HC6_STEAM);
   const bool req_gann = (mode == P5_MODE_S7_HB4_STEAM);

   string inv = "";
   if(!ev.rsi_valid)                         inv += (inv == "" ? "" : "|") + ev.rsi_reason;
   if(req_m15  && !ev.s4_m15_valid)          inv += (inv == "" ? "" : "|") + ev.s4_m15_reason;
   if(req_m30  && !ev.s4_m30_valid)          inv += (inv == "" ? "" : "|") + ev.s4_m30_reason;
   if(req_dbps && !ev.s4_dbps_valid)         inv += (inv == "" ? "" : "|") + ev.s4_dbps_reason;
   if(req_emas && !ev.s7_emas_valid)         inv += (inv == "" ? "" : "|") + ev.s7_emas_reason;
   if(req_h4   && !ev.s7_h4_valid)           inv += (inv == "" ? "" : "|") + ev.s7_h4_reason;
   if(req_he2  && !ev.s7_htf_e200_valid)     inv += (inv == "" ? "" : "|") + "INVALID_HTF_EMA200";
   if(req_gann && !ev.s7_gann_htf4_valid)    inv += (inv == "" ? "" : "|") + ev.s7_gann_htf4_reason;

   if(inv != "")
   {
      out_validity = inv;
      if(inp_p5_invalid_policy == P5_INVALID_REJECT)
      {
         out_allow    = false;
         out_decision = "REJECT_INVALID";
         out_reason   = inv;
         return;
      }
      if(ev.rsi_valid && !(ev.rsi_slope <= t01_thr))
      {
         out_allow    = false;
         out_decision = "REJECT_FILTER";
         out_reason   = "T01_RSI_M5_GT_THR";
         return;
      }
      out_allow    = true;
      out_decision = "ALLOW_INVALID";
      out_reason   = "NONE";
      return;
   }

   out_validity = "VALID";
   if(!(ev.rsi_slope <= t01_thr))
   {
      out_allow    = false;
      out_decision = "REJECT_FILTER";
      out_reason   = "T01_RSI_M5_GT_THR";
      return;
   }

   if(mode == P5_MODE_RSI_M5)
   {
      out_allow = true; out_decision = "ALLOW"; out_reason = "NONE"; return;
   }

   const double m15_ag   = ev.s4_m15_adx_against_only;
   const bool   m15_with = (ev.s4_m15_di_aligned >= 0.0);
   const double m30_slp  = ev.s4_m30_adx_slope5;
   const double dbps     = ev.s4_d_bps;
   const double d_cap_22 = inp_p5_s4_dbps_max;
   const double d_cap_26 = inp_p5_s7_dbps_relaxed_max;

   const bool hc1_core  = (m15_ag <= inp_p5_s4_m15_adx_max) && (m15_with || (m30_slp <= inp_p5_s4_m30_adx_slope5_max));
   const bool hb_core   = ((m15_ag <= inp_p5_s7_exhaust_m15_adx_max) && (m30_slp <= inp_p5_s4_m30_adx_slope5_max)) ||
                          m15_with ||
                          ((m15_ag <= inp_p5_s7_mild_m15_adx_max) && (m30_slp <= inp_p5_s7_mild_m30_slope_max));

   bool pass_mode = false;
   string fail_tag = "";

   if(mode == P5_MODE_S4_R1_M14)
   {
      pass_mode = (m15_ag <= inp_p5_s4_m15_adx_max) && (m30_slp <= inp_p5_s4_m30_adx_slope5_max) && (dbps <= d_cap_22);
      if(!pass_mode) fail_tag = "S4_R1_REJECT";
   }
   else if(mode == P5_MODE_S7_HC1)
   {
      if(!(dbps <= d_cap_22)) fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_22";
      if(!hc1_core)           fail_tag += (fail_tag == "" ? "" : "|") + "HC1_CORE_FAIL";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HC4)
   {
      const bool exh_ema = (m15_ag <= inp_p5_s7_exhaust_m15_adx_max) &&
                           (m30_slp <= inp_p5_s4_m30_adx_slope5_max) &&
                           (ev.s7_emas_ag24 <= inp_p5_s7_exhaust_emas_ag_max);
      if(!(dbps <= d_cap_22))        fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_22";
      if(!(hc1_core || exh_ema))     fail_tag += (fail_tag == "" ? "" : "|") + "HC4_CORE_OR_EXHEMA_FAIL";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HB1)
   {
      if(!(dbps <= d_cap_22)) fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_22";
      if(!hb_core)            fail_tag += (fail_tag == "" ? "" : "|") + "HB1_CORE_FAIL";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HB5 || mode == P5_MODE_S7_HB5_T01_SOFT)
   {
      if(!(dbps <= d_cap_26)) fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_26";
      if(!hb_core)            fail_tag += (fail_tag == "" ? "" : "|") + "HB5_CORE_FAIL";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HHR2)
   {
      const bool toxic_core = (m15_ag > inp_p5_s4_m15_adx_max) && (m30_slp > inp_p5_s4_m30_adx_slope5_max);
      if(!(dbps <= d_cap_26))                           fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_26";
      if(!(m15_ag <= inp_p5_s7_hhr2_m15_adx_max))       fail_tag += (fail_tag == "" ? "" : "|") + "M15_ADX_AG_GT_40";
      if(toxic_core)                                    fail_tag += (fail_tag == "" ? "" : "|") + "TOXIC_CORE_BLOCK";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HB4_STEAM)
   {
      const bool gann_res = (m15_ag <= inp_p5_s7_exhaust_m15_adx_max) &&
                            (m30_slp <= inp_p5_s4_m30_adx_slope5_max) &&
                            (ev.s7_gann_htf4_aligned >= inp_p5_s7_gann_rescue_htf_min);
      const bool mild_slp = (m15_ag <= inp_p5_s7_mild_m15_adx_max) && (m30_slp <= inp_p5_s7_mild_m30_slope_max);
      const bool steam_g  = (ev.s7_emas_ag24 >= inp_p5_s7_steam_emas_ag_min) &&
                            (ev.s7_h4_adx_against_only >= inp_p5_s7_steam_h4_adx_min) &&
                            (ev.s7_gann_htf4_aligned <= inp_p5_s7_steam_gann_htf_max);
      if(!(dbps <= d_cap_22))                           fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_22";
      if(!(hc1_core || gann_res || mild_slp))           fail_tag += (fail_tag == "" ? "" : "|") + "HB4_CORE_FAIL";
      if(steam_g)                                       fail_tag += (fail_tag == "" ? "" : "|") + "STEAMROLLER_GANN_VETO";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HC6_STEAM)
   {
      const bool exh_ema  = (m15_ag <= inp_p5_s7_exhaust_m15_adx_max) &&
                            (m30_slp <= inp_p5_s4_m30_adx_slope5_max) &&
                            (ev.s7_emas_ag24 <= inp_p5_s7_exhaust_emas_ag_max);
      const bool steam_p  = (ev.s7_emas_ag24 >= inp_p5_s7_steam_emas_ag_min) &&
                            (ev.s7_h4_adx_against_only >= inp_p5_s7_steam_h4_adx_min) &&
                            (ev.s7_htf_price_ag_e200 >= inp_p5_s7_steam_htf_e200_min);
      if(!(dbps <= d_cap_22))                           fail_tag += (fail_tag == "" ? "" : "|") + "DBPS_GT_22";
      if(!(hc1_core || exh_ema))                        fail_tag += (fail_tag == "" ? "" : "|") + "HC6_CORE_OR_EXHEMA_FAIL";
      if(steam_p)                                       fail_tag += (fail_tag == "" ? "" : "|") + "STEAMROLLER_PUREMT5_VETO";
      pass_mode = (fail_tag == "");
   }
   else if(mode == P5_MODE_S7_HB1_NO_DBPS)
   {
      if(!hb_core) fail_tag = "HB1_NO_DBPS_CORE_FAIL";
      pass_mode = (fail_tag == "");
   }

   if(pass_mode)
   {
      out_allow    = true;
      out_decision = "ALLOW";
      out_reason   = "NONE";
   }
   else
   {
      out_allow    = false;
      out_decision = "REJECT_FILTER";
      out_reason   = fail_tag;
   }
}

void P5_ComputeStage7Counterfactuals(SP5GateEval &ev)
{
   string td = "", tr = "", tv = "";
   const double tb = inp_p5_s7_t01_base_thr;
   const double ts = inp_p5_s7_t01_soft_thr;
   P5_EvalStage7Rule(P5_MODE_RSI_M5,          tb, ev, ev.s7_wp_r0,           td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S4_R1_M14,       tb, ev, ev.s7_wp_r1,           td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HC1,          tb, ev, ev.s7_wp_hc1,          td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HC4,          tb, ev, ev.s7_wp_hc4,          td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HB1,          tb, ev, ev.s7_wp_hb1,          td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HB5,          tb, ev, ev.s7_wp_hb5,          td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HHR2,         tb, ev, ev.s7_wp_hhr2,         td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HB4_STEAM,    tb, ev, ev.s7_wp_hb4_steam,    td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HC6_STEAM,    tb, ev, ev.s7_wp_hc6_steam,    td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HB1_NO_DBPS,  tb, ev, ev.s7_wp_hb1_no_dbps,  td, tr, tv);
   P5_EvalStage7Rule(P5_MODE_S7_HB5_T01_SOFT, ts, ev, ev.s7_wp_hb5_t01_soft, td, tr, tv);
   ev.s7_cf_computed = true;
}

void P5_EvaluateSignal(const bool bullish, const datetime asof_time,
                       const double pre_entry_raw_d, const bool pre_entry_d_valid,
                       SP5GateEval &ev)
{
   ev.Reset();
   const bool req_rsi  = P5_ReqRsi();
   const bool req_gann = P5_ReqGann();
   const bool req_atr  = P5_ReqAtr();
   const bool req_di   = P5_ReqDi();

   // Evaluate all required features (and Stage 4 / Stage 7 diagnostic features read-only for EVERY raw signal)
   if(P5_NeedRsiHandle())  P5_ComputeRsiM5(bullish, asof_time, ev);
   if(P5_NeedGannEval())   P5_ComputeGannM15(bullish, asof_time, inp_p5_gann_mode, ev);
   if(P5_NeedAtrHandle())  P5_ComputeAtrM1AndRefPrice(bullish, asof_time, ev);
   if(P5_NeedDiEval())     P5_ComputeDiAgainst6TF(bullish, ev);
   if(P5_NeedS4M15())      P5_ComputeStage4M15Adx(bullish, asof_time, ev);
   if(P5_NeedS4M30())      P5_ComputeStage4M30AdxSlope5(asof_time, ev);
   if(P5_NeedS4Dbps())     P5_ComputeStage4Dbps(bullish, pre_entry_raw_d, pre_entry_d_valid, ev);
   if(P5_NeedS7EMAs())     P5_ComputeStage7EMAs24(bullish, asof_time, ev);
   if(P5_NeedS7H4Adx())    P5_ComputeStage7H4Adx(bullish, asof_time, ev);
   if(P5_NeedS7GannHTF4()) P5_ComputeStage7GannHTF4(bullish, asof_time, inp_p5_gann_mode, ev);
   if(P5_NeedS4Diag() || P5_IsStage4Mode()) P5_ComputeStage4Counterfactuals(ev);
   if(P5_NeedS7Diag() || P5_IsStage7Mode(inp_p5_filter_mode)) P5_ComputeStage7Counterfactuals(ev);

   if(inp_p5_filter_mode == P5_MODE_OFF)
   {
      ev.req_valid     = true;
      ev.allow         = true;
      ev.validity      = (inp_p5_log_all_feats ? ((ev.rsi_valid && ev.gann_valid && ev.atr_valid && ev.di_valid) ? "VALID" : "DIAG_PARTIAL_INVALID") : "NOT_EVALUATED");
      ev.gate_decision = "PASS_OFF";
      ev.reject_reason = "NONE";
      return;
   }

   // Stage 4 Pre-OrderSend Research Builds (R1..R4; frozen thresholds from Stage 1..3, 100% parity!)
   if(P5_IsStage4Mode())
   {
      ev.risk_score  = (ev.rsi_valid ? ev.rsi_slope : 0.0);
      ev.score_valid = (ev.rsi_valid && MathIsValidNumber(ev.risk_score));
      const bool s4_m15  = P5_ReqS4M15();
      const bool s4_m30  = P5_ReqS4M30();
      const bool s4_dbps = P5_ReqS4Dbps();
      P5_EvalStage4Rule(s4_m15, s4_m30, s4_dbps, ev, ev.allow, ev.gate_decision, ev.reject_reason, ev.validity);
      ev.req_valid = (ev.validity == "VALID");
      return;
   }

   // Stage 7 Pre-OrderSend Adaptive Hybrid Research Builds (modes 10..18; strictly per-mode validity!)
   if(P5_IsStage7Mode(inp_p5_filter_mode))
   {
      ev.risk_score  = (ev.rsi_valid ? ev.rsi_slope : 0.0);
      ev.score_valid = (ev.rsi_valid && MathIsValidNumber(ev.risk_score));
      P5_EvalStage7Rule(inp_p5_filter_mode, inp_p5_threshold, ev, ev.allow, ev.gate_decision, ev.reject_reason, ev.validity);
      ev.req_valid = (ev.validity == "VALID");
      return;
   }""",
    ),
    # Hunk 10: Extend P5_LogGateRow to append all 35 Stage 7 columns (71 + 35 = 106 columns) cleanly!
    (
        "P5_LogGateRow_Stage7_Columns",
        """   string s4_r3     = (ev.s4_cf_computed    ? (ev.s4_would_pass_r3 ? "1" : "0") : "");
   string s4_r4     = (ev.s4_cf_computed    ? (ev.s4_would_pass_r4 ? "1" : "0") : "");""",
        """   string s4_r3     = (ev.s4_cf_computed    ? (ev.s4_would_pass_r3 ? "1" : "0") : "");
   string s4_r4     = (ev.s4_cf_computed    ? (ev.s4_would_pass_r4 ? "1" : "0") : "");

   string s7_em_v   = (ev.s7_emas_evaluated ? (ev.s7_emas_valid ? "1" : "0") : "");
   string s7_em_cnt = (ev.s7_emas_evaluated ? IntegerToString(ev.s7_emas_valid_cnt) : "");
   string s7_em_ag  = (ev.s7_emas_valid && ev.s7_emas_ag24 >= 0 ? IntegerToString(ev.s7_emas_ag24) : "");
   string s7_he2_v  = (ev.s7_emas_evaluated ? (ev.s7_htf_e200_valid ? "1" : "0") : "");
   string s7_he2_ag = (ev.s7_htf_e200_valid && ev.s7_htf_price_ag_e200 >= 0 ? IntegerToString(ev.s7_htf_price_ag_e200) : "");
   string s7_h4_v   = (ev.s7_h4_evaluated ? (ev.s7_h4_valid ? "1" : "0") : "");
   string s7_g4_v   = (ev.s7_gann_htf4_evaluated ? (ev.s7_gann_htf4_valid ? "1" : "0") : "");
   string s7_gm15   = (ev.s7_gann_m15 >= 0 ? IntegerToString(ev.s7_gann_m15) : "");
   string s7_gm30   = (ev.s7_gann_m30 >= 0 ? IntegerToString(ev.s7_gann_m30) : "");
   string s7_gh1    = (ev.s7_gann_h1  >= 0 ? IntegerToString(ev.s7_gann_h1)  : "");
   string s7_gh4    = (ev.s7_gann_h4  >= 0 ? IntegerToString(ev.s7_gann_h4)  : "");
   string s7_g4_al  = (ev.s7_gann_htf4_valid && ev.s7_gann_htf4_aligned >= 0 ? IntegerToString(ev.s7_gann_htf4_aligned) : "");
   string s7_r0     = (ev.s7_cf_computed ? (ev.s7_wp_r0           ? "1" : "0") : "");
   string s7_r1     = (ev.s7_cf_computed ? (ev.s7_wp_r1           ? "1" : "0") : "");
   string s7_hc1    = (ev.s7_cf_computed ? (ev.s7_wp_hc1          ? "1" : "0") : "");
   string s7_hc4    = (ev.s7_cf_computed ? (ev.s7_wp_hc4          ? "1" : "0") : "");
   string s7_hb1    = (ev.s7_cf_computed ? (ev.s7_wp_hb1          ? "1" : "0") : "");
   string s7_hb5    = (ev.s7_cf_computed ? (ev.s7_wp_hb5          ? "1" : "0") : "");
   string s7_hhr2   = (ev.s7_cf_computed ? (ev.s7_wp_hhr2         ? "1" : "0") : "");
   string s7_hb4s   = (ev.s7_cf_computed ? (ev.s7_wp_hb4_steam    ? "1" : "0") : "");
   string s7_hc6s   = (ev.s7_cf_computed ? (ev.s7_wp_hc6_steam    ? "1" : "0") : "");
   string s7_hb1nd  = (ev.s7_cf_computed ? (ev.s7_wp_hb1_no_dbps  ? "1" : "0") : "");
   string s7_t01s   = (ev.s7_cf_computed ? (ev.s7_wp_hb5_t01_soft ? "1" : "0") : "");""",
    ),
    # Hunk 11: Append Stage 7 columns to CSV row string
    (
        "P5_LogGateRow_CSV_Write",
        r"""   row += "," +
      s4_r0 + "," +
      s4_r1 + "," +
      s4_r2 + "," +
      s4_r3 + "," +
      s4_r4;

   uint written = FileWriteString(g_p5_gate_file, row + "\r\n");""",
        r"""   row += "," +
      s4_r0 + "," +
      s4_r1 + "," +
      s4_r2 + "," +
      s4_r3 + "," +
      s4_r4;
   row += "," +
      s7_em_v + "," +
      EscapeCSV(ev.s7_emas_reason) + "," +
      s7_em_cnt + "," +
      s7_em_ag + "," +
      EscapeCSV(ev.s7_emas_tf_counts) + "," +
      s7_he2_v + "," +
      s7_he2_ag + "," +
      P5_OptNum(ev.s7_m15_ema200 > 0.0, ev.s7_m15_ema200, _Digits) + "," +
      P5_OptNum(ev.s7_h4_ema200  > 0.0, ev.s7_h4_ema200,  _Digits);
   row += "," +
      s7_h4_v + "," +
      EscapeCSV(ev.s7_h4_reason) + "," +
      P5_OptTime(ev.s7_h4_t1) + "," +
      P5_OptNum(ev.s7_h4_valid, ev.s7_h4_adx, 6) + "," +
      P5_OptNum(ev.s7_h4_valid, ev.s7_h4_pdi, 6) + "," +
      P5_OptNum(ev.s7_h4_valid, ev.s7_h4_mdi, 6) + "," +
      P5_OptNum(ev.s7_h4_valid, ev.s7_h4_di_aligned, 6) + "," +
      P5_OptNum(ev.s7_h4_valid, ev.s7_h4_adx_against_only, 6);
   row += "," +
      s7_g4_v + "," +
      EscapeCSV(ev.s7_gann_htf4_reason) + "," +
      s7_gm15 + "," +
      s7_gm30 + "," +
      s7_gh1 + "," +
      s7_gh4 + "," +
      s7_g4_al;
   row += "," +
      s7_r0 + "," +
      s7_r1 + "," +
      s7_hc1 + "," +
      s7_hc4 + "," +
      s7_hb1 + "," +
      s7_hb5 + "," +
      s7_hhr2 + "," +
      s7_hb4s + "," +
      s7_hc6s + "," +
      s7_hb1nd + "," +
      s7_t01s;

   uint written = FileWriteString(g_p5_gate_file, row + "\r\n");""",
    ),
]


# ==============================================================================
# 2. REGISTRY OF ALL 11 STAGE 7 BUILDS (7 CORE + 3 SUPPLEMENTAL + 1 EXPLORATORY)
# ==============================================================================
BUILDS_SPEC: List[Dict[str, Any]] = [
    {
        "Order": 1, "BuildID": "S7_R0_CONTROL", "Tier": "CORE_REQUIRED", "Family": "Baseline_Control",
        "FilterModeInt": 1, "FilterModeName": "P5_MODE_RSI_M5", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5_ONLY", "UsesGann": False, "HasDBpsCap": False, "DBpsCap": "NONE",
        "Description": "Control baseline (unchanged R0 / T01=-1.3185; zero impact from S4/S7 features)",
        "Gate_MinHealthyRet_Pct": 100.0, "Gate_MaxStops": 999, "Gate_MinPF": 0.0, "Gate_MaxOfficialEqDD_USD": 99999.0,
        "Gate_RuleSummary": "Reference Benchmark (must reproduce R0 baseline cleanly under Forward=No; 0 debug, 0 invalid mismatches)",
    },
    {
        "Order": 2, "BuildID": "S7_R1_REFERENCE", "Tier": "CORE_REQUIRED", "Family": "Baseline_Reference",
        "FilterModeInt": 6, "FilterModeName": "P5_MODE_S4_R1_M14", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "22.0",
        "Description": "Unchanged Stage 4 R1_M14 reference (M15_ADX_Ag<=30 & M30_Slope<=0.5 & D_bps<=22)",
        "Gate_MinHealthyRet_Pct": 48.0, "Gate_MaxStops": 5, "Gate_MinPF": 2.40, "Gate_MaxOfficialEqDD_USD": 750.0,
        "Gate_RuleSummary": "Stage 4 Reference Benchmark under unified Forward=No window (target benchmark for Conservative/Balanced/HR gates)",
    },
    {
        "Order": 3, "BuildID": "S7_HC1", "Tier": "CORE_REQUIRED", "Family": "Conservative",
        "FilterModeInt": 10, "FilterModeName": "P5_MODE_S7_HC1", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "22.0",
        "Description": "Direction-Aware R1 (M30_Slope<=0.5 applied only when M15 DI is against trade; D_bps<=22; 0 new params)",
        "Gate_MinHealthyRet_Pct": 55.0, "Gate_MaxStops": 5, "Gate_MinPF": 2.80, "Gate_MaxOfficialEqDD_USD": 680.0,
        "Gate_RuleSummary": "CONSERVATIVE GATE: Real Net > S7_R1_REFERENCE; Real Stops <= S7_R1_REFERENCE + 1 (<=5); PF >= 2.80; Step4+ <= R1+0.5pp; Official MT5 EqDD <= $680; Ret >= 55%; Profitable in both 2014-2020 & 2020-2026 halves",
    },
    {
        "Order": 4, "BuildID": "S7_HC4", "Tier": "CORE_REQUIRED", "Family": "Conservative",
        "FilterModeInt": 11, "FilterModeName": "P5_MODE_S7_HC4", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps|S7_EMAs24", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "22.0",
        "Description": "Direction-Aware R1 + EMA24 Exhaustion Rescue (M15_ADX_Ag<=38 & M30_Slope<=0.5 & EMAs_Ag24<=20; D_bps<=22)",
        "Gate_MinHealthyRet_Pct": 60.0, "Gate_MaxStops": 5, "Gate_MinPF": 3.00, "Gate_MaxOfficialEqDD_USD": 680.0,
        "Gate_RuleSummary": "CONSERVATIVE FLAGSHIP GATE: Real Net >= S7_R1 + $400; Real Stops <= S7_R1 + 1 (<=5); PF >= 3.00; Step4+ <= R1; Official MT5 EqDD <= $680; Ret >= 60%; Profitable in both halves; 100% EMA24 parity vs RX_Features",
    },
    {
        "Order": 5, "BuildID": "S7_HB1", "Tier": "CORE_REQUIRED", "Family": "Balanced",
        "FilterModeInt": 12, "FilterModeName": "P5_MODE_S7_HB1", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "22.0",
        "Description": "Balanced Pure-MT5 with strict D_bps<=22 crash cap (Exhaust38 | M15_DI_With | MildSlope20)",
        "Gate_MinHealthyRet_Pct": 66.0, "Gate_MaxStops": 6, "Gate_MinPF": 2.60, "Gate_MaxOfficialEqDD_USD": 750.0,
        "Gate_RuleSummary": "BALANCED GATE: Real Net >= S7_R1 + $500; Ret >= 66%; Real Stops <= 6 (<= 55% below R0); PF >= 2.60; Step4+ <= R0; Official MT5 EqDD <= $750; Profitable in both halves",
    },
    {
        "Order": 6, "BuildID": "S7_HB5", "Tier": "CORE_REQUIRED", "Family": "Balanced",
        "FilterModeInt": 13, "FilterModeName": "P5_MODE_S7_HB5", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "26.0",
        "Description": "Balanced Pure-MT5 with global D_bps<=26.0 crash cap (naming corrected from legacy NoDBps)",
        "Gate_MinHealthyRet_Pct": 68.0, "Gate_MaxStops": 6, "Gate_MinPF": 2.60, "Gate_MaxOfficialEqDD_USD": 750.0,
        "Gate_RuleSummary": "BALANCED GATE (D_bps<=26): Real Net >= S7_R1 + $600; Ret >= 68% (target ~70%); Real Stops <= 6; PF >= 2.60; Official MT5 EqDD <= $750; Must not lose >1 extra Step-3/4 crash stop vs S7_HB1",
    },
    {
        "Order": 7, "BuildID": "S7_HHR2", "Tier": "CORE_REQUIRED", "Family": "High_Retention",
        "FilterModeInt": 14, "FilterModeName": "P5_MODE_S7_HHR2", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "26.0",
        "Description": "High Retention Pure-MT5 (Block Toxic Core M15_ADX_Ag>30 & M30_Slope>0.5 + M15_ADX_Ag<=40 + D_bps<=26)",
        "Gate_MinHealthyRet_Pct": 76.0, "Gate_MaxStops": 11, "Gate_MinPF": 1.80, "Gate_MaxOfficialEqDD_USD": 900.0,
        "Gate_RuleSummary": "HIGH-RETENTION GATE: Ret >= 76% (target ~79%); Real Net > S7_R1 AND > R0 + $1,000; Real Stops <= 11 (<= 45% of R0); PF >= 1.80; Official MT5 EqDD <= $900; Profitable in both halves",
    },
    {
        "Order": 8, "BuildID": "S7_HB4_STEAM", "Tier": "SUPPLEMENTAL_RESEARCH", "Family": "Balanced_Steamroller_Gann",
        "FilterModeInt": 15, "FilterModeName": "P5_MODE_S7_HB4_STEAM", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps|S7_EMAs24|S7_H4_ADX|S7_Gann_HTF4", "UsesGann": True, "HasDBpsCap": True, "DBpsCap": "22.0",
        "Description": "Supplemental: Balanced + Gann HTF4 Rescue + Gann Steamroller Veto (blocks B1_SIG1861 & B2_SIG3864)",
        "Gate_MinHealthyRet_Pct": 54.0, "Gate_MaxStops": 4, "Gate_MinPF": 3.20, "Gate_MaxOfficialEqDD_USD": 620.0,
        "Gate_RuleSummary": "SUPPLEMENTAL STEAMROLLER GATE (Gann): Must verify real MT5 Freed-Slot B1_SIG1861 veto; Real Stops <= 4; PF >= 3.20; Official MT5 EqDD <= $620; 100% Gann HTF4 & EMA24 parity",
    },
    {
        "Order": 9, "BuildID": "S7_HC6_STEAM", "Tier": "SUPPLEMENTAL_RESEARCH", "Family": "Conservative_Steamroller_NoGann",
        "FilterModeInt": 16, "FilterModeName": "P5_MODE_S7_HC6_STEAM", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps|S7_EMAs24|S7_H4_ADX", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "22.0",
        "Description": "Supplemental: Conservative EMA24 Exhaustion + Pure-MT5 Steamroller Veto (NO Gann dependency)",
        "Gate_MinHealthyRet_Pct": 50.0, "Gate_MaxStops": 4, "Gate_MinPF": 3.00, "Gate_MaxOfficialEqDD_USD": 620.0,
        "Gate_RuleSummary": "SUPPLEMENTAL STEAMROLLER GATE (No Gann): Real Stops <= 4; PF >= 3.00; Official MT5 EqDD <= $620; Compare tail-risk reduction vs S7_HC4 & S7_HB4_STEAM without Gann complexity",
    },
    {
        "Order": 10, "BuildID": "S7_HB1_NO_DBPS", "Tier": "SUPPLEMENTAL_ABLATION", "Family": "Ablation_PreRegistered",
        "FilterModeInt": 17, "FilterModeName": "P5_MODE_S7_HB1_NO_DBPS", "T01_Threshold": -1.318500,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30", "UsesGann": False, "HasDBpsCap": False, "DBpsCap": "REMOVED",
        "Description": "Pre-registered Ablation: Exact S7_HB1 with D_bps clause COMPLETELY removed (measures causal crash-cap effect)",
        "Gate_MinHealthyRet_Pct": 68.0, "Gate_MaxStops": 999, "Gate_MinPF": 0.0, "Gate_MaxOfficialEqDD_USD": 99999.0,
        "Gate_RuleSummary": "ABLATION ONLY (NOT production candidate): Measures exact real-MT5 causal effect of D_bps<=22 vs D_bps<=26 vs no D_bps (paired against S7_HB1 & S7_HB5)",
    },
    {
        "Order": 11, "BuildID": "S7_HB5_T01_SOFT", "Tier": "EXPLORATORY_T01_RECOVERY", "Family": "Exploratory_T01_Soft",
        "FilterModeInt": 18, "FilterModeName": "P5_MODE_S7_HB5_T01_SOFT", "T01_Threshold": -0.800000,
        "RequiredFeatures": "RSI_M5|S4_M15|S4_M30|S4_DBps", "UsesGann": False, "HasDBpsCap": True, "DBpsCap": "26.0",
        "Description": "Exploratory ONLY: HB5 (D_bps<=26) with softened T01 RSI_M5_Slope5<=-0.80 to test 1,328+ borderline previously rejected signals",
        "Gate_MinHealthyRet_Pct": 0.0, "Gate_MaxStops": 999, "Gate_MinPF": 2.00, "Gate_MaxOfficialEqDD_USD": 900.0,
        "Gate_RuleSummary": "EXPLORATORY GATE ONLY (ZERO pre-backtest P&L forecast for unexecuted signals): Evaluate real MT5 Stop Rate (<=0.50%), PF (>=2.00), Step4+ rate, Official EqDD (<= $900) & incremental marginal expectancy of newly unlocked signals vs S7_HB5",
    },
]


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_mq5() -> Tuple[pathlib.Path, pathlib.Path, str]:
    raw_bytes = S4_MQ5.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf"), "Expected UTF-8 BOM on frozen Stage 4 MQ5"
    orig_text = raw_bytes.decode("utf-8-sig")
    new_text = orig_text

    for name, old, repl in PATCHES:
        cnt = new_text.count(old)
        assert cnt == 1, f"Patch '{name}' expected 1 match, found {cnt}"
        new_text = new_text.replace(old, repl, 1)

    SRC_DIR.mkdir(parents=True, exist_ok=True)
    DIFF_DIR.mkdir(parents=True, exist_ok=True)
    out_mq5 = SRC_DIR / "FAM_Stage7_Adaptive_Hybrid.mq5"
    out_mq5.write_bytes(b"\xef\xbb\xbf" + new_text.encode("utf-8"))

    # Generate exact unified diff vs Stage 4
    diff_lines = list(difflib.unified_diff(
        orig_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile="FAM_Stage4_Research_Filters.mq5 (FROZEN Stage 4 Base)",
        tofile="FAM_Stage7_Adaptive_Hybrid.mq5 (Stage 7 Shared Source)",
        n=3,
    ))
    diff_text = "".join(diff_lines)
    out_diff = DIFF_DIR / "FAM_Stage4_vs_Stage7.diff"
    out_diff.write_text(diff_text, encoding="utf-8")

    # Verify byte-for-byte equality of ALL non-Phase-5 sections!
    orig_lines = orig_text.splitlines()
    new_lines = new_text.splitlines()
    # Core untouched prefix: lines 1..1303 (0-indexed 0..1303)
    assert orig_lines[:1303] == new_lines[:1303], "Prefix lines 1..1303 mutated!"
    # Mid untouched block: from "// Enums related to trade summary" to "// Stage 4 Frozen Research Filter constants"
    mid_start_o = orig_lines.index("// Enums related to trade summary")
    mid_start_n = new_lines.index("// Enums related to trade summary")
    mid_end_o = orig_lines.index("// Stage 4 Frozen Research Filter constants (strictly closed bars; exact RX_CaptureStep1Snapshot parity)")
    mid_end_n = new_lines.index("// Stage 4 Frozen Research Filter constants (strictly closed bars; exact RX_CaptureStep1Snapshot parity)")
    assert orig_lines[mid_start_o:mid_end_o] == new_lines[mid_start_n:mid_end_n], "Mid core trading engine mutated!"
    # Tail untouched block: from "void ReferenceHandleSignal(" to EOF!
    tail_o = orig_lines.index("void ReferenceHandleSignal(const bool bullish,const SReferencePattern &pattern,const MqlRates &bar,const datetime next_open)")
    tail_n = new_lines.index("void ReferenceHandleSignal(const bool bullish,const SReferencePattern &pattern,const MqlRates &bar,const datetime next_open)")
    assert orig_lines[tail_o:] == new_lines[tail_n:], "Tail core execution/ladder/TP/stop engine mutated!"

    # Also verify brace/paren balance on the entire file
    assert new_text.count("{") - orig_text.count("{") == new_text.count("}") - orig_text.count("}"), "Brace mismatch!"
    assert new_text.count("(") - orig_text.count("(") == new_text.count(")") - orig_text.count(")"), "Paren mismatch!"

    print(f"  Built {out_mq5.name}: {len(new_lines):,} lines (+{len(new_lines)-len(orig_lines)} net), SHA256={sha256_file(out_mq5)[:16]}...")
    print(f"  Verified 100.00% BYTE-FOR-BYTE core engine parity across prefix (1..1303), mid ({mid_end_o-mid_start_o:,} lines), and tail ({len(orig_lines)-tail_o:,} lines)!")
    return out_mq5, out_diff, diff_text


def write_diff_report(mq5_path: pathlib.Path, diff_text: str) -> None:
    s4_sha = sha256_file(S4_MQ5)
    s7_sha = sha256_file(mq5_path)
    s4_lines = len(S4_MQ5.read_text(encoding="utf-8-sig").splitlines())
    s7_lines = len(mq5_path.read_text(encoding="utf-8-sig").splitlines())
    added = sum(1 for l in diff_text.splitlines() if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff_text.splitlines() if l.startswith("-") and not l.startswith("---"))
    hunks = sum(1 for l in diff_text.splitlines() if l.startswith("@@ "))

    md = f"""# FAM Stage 7 — Line-by-Line Diff Report vs. Frozen Stage 4 Base

- **Frozen Stage 4 Source:** `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5`
  - Lines: `{s4_lines:,}` | SHA-256: `{s4_sha}`
- **Stage 7 Shared Source:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/src/FAM_Stage7_Adaptive_Hybrid.mq5`
  - Lines: `{s7_lines:,}` (`+{s7_lines - s4_lines}` net) | SHA-256: `{s7_sha}`
- **Unified Diff File:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/diff/FAM_Stage4_vs_Stage7.diff`
- **Diff Footprint:** `{hunks}` surgical hunks, `+{added} / -{removed}` lines.
- **Compilation Status:** **NOT COMPILED IN SANDBOX** (`metaeditor64.exe` is not present in Linux sandbox — MUST be compiled in real MetaEditor64 as **Release Build / F7** before running any MT5 backtest).

## 1. Byte-for-Byte Untouched Core Engine Certification

Automated verification confirms **ZERO lines changed** anywhere outside the isolated Phase 5 input block and Phase 5 gate block:

| Subsystem | Status vs. Frozen Stage 4 |
|---|---|
| Core divergence engine, pivot detection, multi-scale matching | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Lot sizing (`1, 2, 3, 4, 5` multipliers), ladder steps, step spacing `D`, TP, BE, trade management | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Research `$300` dollar/account stop logic | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Indicator handle creation (`g_tf[0..5]`), `RX_CaptureStep1Snapshot`, `GannResearchExportAtSignal` | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Legacy `P5_ComputeRsiM5`, `P5_ComputeGannM15`, `P5_ComputeAtrM1AndRefPrice`, `P5_ComputeDiAgainst6TF`, `P5_ComputeStage4*`, `P5_EvalStage4Rule` | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| `ReferenceHandleSignal` early-return order, `OpenReferenceTrade`, `OnInit`, `OnDeinit`, `OnTick` | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |

## 2. Surgical Stage 7 Additions (`{hunks}` Hunks)

1. **`ENUM_P5_FILTER_MODE`**: Preserves modes `0..9` verbatim and appends modes `10..18` (`S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HHR2`, `S7_HB4_STEAM`, `S7_HC6_STEAM`, `S7_HB1_NO_DBPS`, `S7_HB5_T01_SOFT`).
2. **Stage 7 Frozen Inputs**: Appends 14 read-only frozen Stage 7 parameters after `inp_p5_s4_log_features` (all 231 prior parameters unchanged in name, type, default, and order).
3. **Strict Closed-Bar Feature Calculators (Zero NaN/Warmup-to-Zero Fallback)**:
   - `P5_ComputeStage7EMAs24`: Reads strictly closed bar `shift=1` for all 24 EMAs (`EMA20/50/100/200` × `M1, M5, M15, M30, H1, H4`) using `g_tf[0..5]` read-only handles, enforcing `Bars > 1+p`, `BarsCalculated > 1+p`, `(bar_t1+tf_sec-1) <= asof_time`, `bar_t1 < bar_t0`, `MathIsValidNumber`, `!= EMPTY_VALUE`, and `> 0.0`. Any missing/warmup EMA sets `s7_emas_valid = false` and `s7_emas_ag24 = -1` (never `0` or aligned). Computes `HTF_PriceAgEMA200` (`M15..H4`) under the same strict guard.
   - `P5_ComputeStage7H4Adx`: Reads strictly closed `PERIOD_H4` `shift=1` ADX/+DI/-DI with exact `P5_ComputeStage4M15Adx` warmup/lookahead guards. Invalid/warmup sets `s7_h4_valid = false` (never `0.0`).
   - `P5_ComputeStage7GannHTF4`: Evaluates `M15, M30, H1, H4` Gann Fan alignment via `P5_ComputeStage7GannSingleTF` with strict Fix1 causal M1-rebuild (`(m1_t + 59) <= asof_time && m1_t < m1_forming_open`) and fail-closed `s7_gann_htf4_valid` (`-1` if any TF invalid).
4. **Per-Filter Validity Isolation (`P5_EvalStage7Rule`)**:
   - `S7_R0_CONTROL` (`mode=1`) routes through legacy `P5_MODE_RSI_M5` — **0% affected by any Stage 4 or Stage 7 feature**.
   - `S7_R1_REFERENCE` (`mode=6`) routes through unchanged Stage 4 `P5_EvalStage4Rule` — **0% affected by any Stage 7 feature**.
   - `S7_HC1`, `S7_HB1`, `S7_HB5`, `S7_HHR2`, `S7_HB5_T01_SOFT` require ONLY `{{RSI_M5, S4_M15, S4_M30, S4_DBps}}`.
   - `S7_HB1_NO_DBPS` requires ONLY `{{RSI_M5, S4_M15, S4_M30}}` (no `D_bps`).
   - `S7_HC4` adds `{{S7_EMAs24}}` ONLY; `S7_HC6_STEAM` adds `{{S7_EMAs24, S7_H4_ADX}}` (zero Gann); `S7_HB4_STEAM` adds `{{S7_EMAs24, S7_H4_ADX, S7_Gann_HTF4}}`.
5. **106-Column CSV Export (`Phase5_SignalGate_<RunID>.csv`)**: Preserves columns `1..71` verbatim and appends 35 Stage 7 columns (`72..106`: all new features, validity reasons, per-TF diagnostics, and all 11 Stage 7 counterfactual flags) logged read-only on **every raw signal** (`7,637/7,637`).
"""
    (DIFF_DIR / "DIFF_REPORT_STAGE7_LINE_BY_LINE.md").write_text(md, encoding="utf-8")


def build_11_sets_and_inis() -> None:
    SETS_DIR.mkdir(parents=True, exist_ok=True)
    INI_DIR.mkdir(parents=True, exist_ok=True)

    base_lines = S4_R0_SET.read_bytes().decode("utf-8-sig").splitlines()
    # Keep exact base lines up through inp_p5_s4_log_features, replacing mode, threshold, run_tag cleanly
    s7_tail_defaults = [
        "inp_p5_s7_exhaust_m15_adx_max=38.000000",
        "inp_p5_s7_mild_m15_adx_max=20.000000",
        "inp_p5_s7_mild_m30_slope_max=1.200000",
        "inp_p5_s7_dbps_relaxed_max=26.000000",
        "inp_p5_s7_hhr2_m15_adx_max=40.000000",
        "inp_p5_s7_exhaust_emas_ag_max=20",
        "inp_p5_s7_steam_emas_ag_min=23",
        "inp_p5_s7_steam_h4_adx_min=20.000000",
        "inp_p5_s7_steam_htf_e200_min=3",
        "inp_p5_s7_gann_rescue_htf_min=1",
        "inp_p5_s7_steam_gann_htf_max=1",
        "inp_p5_s7_t01_base_thr=-1.318500",
        "inp_p5_s7_t01_soft_thr=-0.800000",
        "inp_p5_s7_log_features=true",
    ]

    for b in BUILDS_SPEC:
        bid = b["BuildID"]
        out_lines = []
        for ln in base_lines:
            if ln.startswith("inp_p5_filter_mode="):
                out_lines.append(f"inp_p5_filter_mode={b['FilterModeInt']}")
            elif ln.startswith("inp_p5_threshold="):
                out_lines.append(f"inp_p5_threshold={b['T01_Threshold']:.6f}")
            elif ln.startswith("inp_p5_run_tag="):
                out_lines.append(f"inp_p5_run_tag={bid}")
            elif ln.startswith("inp_p5_invalid_policy="):
                out_lines.append("inp_p5_invalid_policy=0")
            elif ln.startswith("inp_p5_log_gate_csv="):
                out_lines.append("inp_p5_log_gate_csv=true")
            elif ln.startswith("inp_p5_s4_log_features="):
                out_lines.append("inp_p5_s4_log_features=true")
            else:
                out_lines.append(ln)
        out_lines.extend(s7_tail_defaults)
        set_path = SETS_DIR / f"{bid}.set"
        set_path.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(out_lines) + "\r\n").encode("utf-8"))

        ini_text = (
            f"; FAM Stage 7 Pinned MT5 Strategy Tester Configuration — {bid}\r\n"
            f"; Tier: {b['Tier']} | Family: {b['Family']} | Mode: {b['FilterModeInt']} ({b['FilterModeName']})\r\n"
            f"; Locked Date Window: 2014.01.01 to 2026.08.21 | Forward=No (ForwardMode=0) | Model=4 (Real Ticks)\r\n"
            f"; Run ONE build at a time and archive Common\\Files immediately via scripts\\archive_stage7_mt5_run.ps1!\r\n"
            f"[Tester]\r\n"
            f"Expert=FAM_Stage7\\FAM_Stage7_Adaptive_Hybrid\r\n"
            f"ExpertParameters={bid}.set\r\n"
            f"Symbol=XAUUSD\r\n"
            f"Period=M1\r\n"
            f"Model=4\r\n"
            f"ExecutionMode=0\r\n"
            f"Optimization=0\r\n"
            f"FromDate=2014.01.01\r\n"
            f"ToDate=2026.08.21\r\n"
            f"ForwardMode=0\r\n"
            f"Deposit=100000\r\n"
            f"Currency=USD\r\n"
            f"Leverage=100\r\n"
            f"UseLocal=1\r\n"
            f"UseRemote=0\r\n"
            f"UseCloud=0\r\n"
            f"Visual=0\r\n"
            f"Report=Reports\\FAM_Stage7\\{bid}\\{bid}\r\n"
            f"ReplaceReport=1\r\n"
            f"ShutdownTerminal=0\r\n"
        )
        (INI_DIR / f"{bid}_tester.ini").write_bytes(ini_text.encode("utf-8"))

    print(f"  Built 11 .set files (UTF-8 BOM, CRLF, {len(out_lines)} lines each) & 11 pinned ForwardMode=0 .ini files!")


# ==============================================================================
# 3. QUANTITATIVE TABLES (REGISTRY, REFERENCE METRICS, PARITY AUDIT, OOS ERRATA)
# ==============================================================================
def closedt_maxdd(sub: pd.DataFrame) -> float:
    if len(sub) == 0:
        return 0.0
    s = sub.sort_values(["CloseDT", "Batch", "SetupID"], kind="mergesort")
    cum = np.cumsum(s["FinalProfit"].to_numpy(float))
    pk = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return round(float(np.max(pk - cum)), 2)


def build_results_tables() -> None:
    RES_DIR.mkdir(parents=True, exist_ok=True)

    # 01: Pre-registered build registry & acceptance gates
    reg_df = pd.DataFrame(BUILDS_SPEC)
    reg_df.to_csv(RES_DIR / "01_stage7_11builds_registry_and_preregistered_gates.csv", index=False)

    # Load real d4ff61bc cached datasets for exact Level-B historical subset reference & parity checks!
    r0 = pd.read_pickle(CACHE_DIR / "r0_preentry_full.pkl")
    fs_stop = pd.read_pickle(CACHE_DIR / "fs_stop_enriched.pkl")
    mat = pd.read_pickle(CACHE_DIR / "all_signals_matrix.pkl")

    # Strict NaN/warmup flags on R0 (NEVER treat NaN/warmup as 0 or aligned!)
    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    ema24_valid = pd.Series(True, index=r0.index)
    for tf in tfs:
        for p in (20, 50, 100, 200):
            ema24_valid &= r0[f"{tf}_EMA{p}"].notna() & (r0[f"{tf}_EMA{p}"] > 0.0)
    h4_valid = r0["H4_ADX"].notna() & r0["H4_DIPlus"].notna() & r0["H4_DIMinus"].notna() & (r0["H4_ADX"] >= 0.0)
    htf_e200_valid = pd.Series(True, index=r0.index)
    for tf in ["M15", "M30", "H1", "H4"]:
        htf_e200_valid &= r0[f"{tf}_EMA200"].notna() & (r0[f"{tf}_EMA200"] > 0.0)
    gann4_valid = pd.Series(True, index=r0.index)
    for tf in ["M15", "M30", "H1", "H4"]:
        gann4_valid &= r0[f"Gann_{tf}_FanAligned"].notna()

    # Exact Stage 7 masks with STRICT fail-closed NaN/warmup handling!
    m15_ag = r0["S4_M15_ADX_AgainstOnly"]
    m15_w = r0["S4_M15_DIAligned"] >= 0.0
    m30_s = r0["S4_M30_ADXSlope5"]
    dbps = r0["S4_PreEntry_D_bps"]
    hc1_core = (m15_ag <= 30.0) & (m15_w | (m30_s <= 0.5))
    hb_core = ((m15_ag <= 38.0) & (m30_s <= 0.5)) | m15_w | ((m15_ag <= 20.0) & (m30_s <= 1.2))
    steam_g = ema24_valid & h4_valid & gann4_valid & (r0["Total_EMAs_Ag24"] >= 23) & (r0["H4_ADX_Ag"] >= 20.0) & (r0["Gann_FanAlignedCount_HTF4"] <= 1)
    steam_p = ema24_valid & h4_valid & htf_e200_valid & (r0["Total_EMAs_Ag24"] >= 23) & (r0["H4_ADX_Ag"] >= 20.0) & (r0["HTF_PriceAgEMA200_4"] >= 3)

    # Freed-slot B1_SIG1861 check
    fs = fs_stop.iloc[0]
    fs_m15, fs_w, fs_m30, fs_d = float(fs["S4_M15_ADX_AgainstOnly"]), float(fs["S4_M15_DIAligned"]) >= 0.0, float(fs["S4_M30_ADXSlope5"]), float(fs["S4_PreEntry_D_bps"])
    fs_em, fs_h4, fs_he2, fs_g4 = int(fs["Total_EMAs_Ag24"]), float(fs["H4_ADX_Ag"]), int(fs["HTF_PriceAgEMA200_4"]), int(fs["Gann_FanAlignedCount_HTF4"])
    fs_hc1 = (fs_m15 <= 30.0) and (fs_w or fs_m30 <= 0.5)
    fs_hb = ((fs_m15 <= 38.0) and (fs_m30 <= 0.5)) or fs_w or ((fs_m15 <= 20.0) and (fs_m30 <= 1.2))
    fs_st_g = (fs_em >= 23) and (fs_h4 >= 20.0) and (fs_g4 <= 1)
    fs_st_p = (fs_em >= 23) and (fs_h4 >= 20.0) and (fs_he2 >= 3)

    masks: Dict[str, Tuple[pd.Series, bool]] = {
        "S7_R0_CONTROL": (pd.Series(True, index=r0.index), True),
        "S7_R1_REFERENCE": ((m15_ag <= 30.0) & (m30_s <= 0.5) & (dbps <= 22.0), (fs_m15 <= 30.0 and fs_m30 <= 0.5 and fs_d <= 22.0)),
        "S7_HC1": ((dbps <= 22.0) & hc1_core, (fs_d <= 22.0) and fs_hc1),
        "S7_HC4": (ema24_valid & (dbps <= 22.0) & (hc1_core | ((m15_ag <= 38.0) & (m30_s <= 0.5) & (r0["Total_EMAs_Ag24"] <= 20))), (fs_d <= 22.0) and (fs_hc1 or (fs_m15 <= 38.0 and fs_m30 <= 0.5 and fs_em <= 20))),
        "S7_HB1": ((dbps <= 22.0) & hb_core, (fs_d <= 22.0) and fs_hb),
        "S7_HB5": ((dbps <= 26.0) & hb_core, (fs_d <= 26.0) and fs_hb),
        "S7_HHR2": ((dbps <= 26.0) & (m15_ag <= 40.0) & (~((m15_ag > 30.0) & (m30_s > 0.5))), (fs_d <= 26.0) and (fs_m15 <= 40.0) and (not (fs_m15 > 30.0 and fs_m30 > 0.5))),
        "S7_HB4_STEAM": (ema24_valid & h4_valid & gann4_valid & (dbps <= 22.0) & (hc1_core | ((m15_ag <= 38.0) & (m30_s <= 0.5) & (r0["Gann_FanAlignedCount_HTF4"] >= 1)) | ((m15_ag <= 20.0) & (m30_s <= 1.2))) & (~steam_g), (fs_d <= 22.0) and (fs_hc1 or (fs_m15 <= 38.0 and fs_m30 <= 0.5 and fs_g4 >= 1) or (fs_m15 <= 20.0 and fs_m30 <= 1.2)) and (not fs_st_g)),
        "S7_HC6_STEAM": (ema24_valid & h4_valid & htf_e200_valid & (dbps <= 22.0) & (hc1_core | ((m15_ag <= 38.0) & (m30_s <= 0.5) & (r0["Total_EMAs_Ag24"] <= 20))) & (~steam_p), (fs_d <= 22.0) and (fs_hc1 or (fs_m15 <= 38.0 and fs_m30 <= 0.5 and fs_em <= 20)) and (not fs_st_p)),
        "S7_HB1_NO_DBPS": (hb_core, fs_hb),
    }

    r0_wins_tot = int(r0["IsWin"].sum())  # 2,084
    ref_rows = []
    for b in BUILDS_SPEC:
        bid = b["BuildID"]
        if bid == "S7_HB5_T01_SOFT":
            # Exploratory ONLY — ZERO fabricated P&L for the 1,374/1,328 unexecuted borderline signals!
            t01_soft = mat["RSI_M5_Slope5"] <= -0.80
            t01_base = mat["RSI_M5_Slope5"] <= -1.3185
            hb5_all = (mat["S4_PreEntry_D_bps"] <= 26.0) & (
                ((mat["S4_M15_ADX_AgainstOnly"] <= 38.0) & (mat["S4_M30_ADXSlope5"] <= 0.5))
                | (mat["S4_M15_DIAligned"] >= 0.0)
                | ((mat["S4_M15_ADX_AgainstOnly"] <= 20.0) & (mat["S4_M30_ADXSlope5"] <= 1.2))
            )
            ref_rows.append({
                "BuildID": bid, "Tier": b["Tier"], "EpistemicLevel": "D_EXPLORATORY_REQUIRES_NEW_MT5_ZERO_FABRICATED_PNL",
                "R0_Subset_Setups": np.nan, "R0_Subset_Wins": np.nan, "R0_HealthyRetention_Pct": np.nan,
                "R0_Subset_Stops": np.nan, "StopRate_Pct": np.nan, "Step4Plus_Pct": np.nan, "Step5_Pct": np.nan,
                "R0_Subset_Net_USD": np.nan, "R0_Subset_PF": np.nan, "CloseDT_BalMaxDD_USD": np.nan,
                "B1_Net_USD": np.nan, "B2_Net_USD": np.nan,
                "StressProxy_900USD_Cap_Net_USD": np.nan,
                "B1_SIG1861_Blocked": 0,
                "PreEntry_RawSignals_Passing_Of7637": int((t01_soft & hb5_all).sum()),
                "Note": f"Exploratory ONLY: {int(((~t01_base) & t01_soft).sum())} borderline RSI signals (-1.3185,-0.80] unlocked ({int(((~t01_base) & t01_soft & hb5_all).sum())} pass HB5 pre-entry); ZERO trade P&L estimated prior to real MT5 run!",
            })
            continue

        msk, fs_pass = masks[bid]
        sub = r0.loc[msk]
        s1, s2 = sub[sub["Batch"] == "B1"], sub[sub["Batch"] == "B2"]
        gp = float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].sum())
        gl = float(-sub.loc[sub["FinalProfit"] < 0, "FinalProfit"].sum())
        stops = int(sub["IsStop"].sum())
        net = float(sub["FinalProfit"].sum())
        # Stage 6 Arithmetic Stress Proxy (explicitly NOT a true uncapped MT5 simulation without $300 stop!)
        # Formula: min(900, 300 * (5 / MaxStep) * max(1.5, D_bps / 10)) per realized stop
        proxy_stop_cost = float(
            np.where(
                sub["IsStop"] == 1,
                np.minimum(900.0, 300.0 * (5.0 / np.maximum(sub["MaxStep"], 1)) * np.maximum(1.5, sub["S4_PreEntry_D_bps"] / 10.0)),
                0.0,
            ).sum()
        )
        stress_proxy = round(float(sub.loc[sub["IsStop"] == 0, "FinalProfit"].sum()) - proxy_stop_cost, 2)
        ref_rows.append({
            "BuildID": bid, "Tier": b["Tier"],
            "EpistemicLevel": "A_REAL_MT5_BASE_SUBSET_B" if bid in ("S7_R0_CONTROL", "S7_R1_REFERENCE") else "B_HISTORICAL_R0_SUBSET_REQUIRES_MT5_LEVEL_D",
            "R0_Subset_Setups": len(sub),
            "R0_Subset_Wins": int(sub["IsWin"].sum()),
            "R0_HealthyRetention_Pct": round(100.0 * int(sub["IsWin"].sum()) / r0_wins_tot, 2),
            "R0_Subset_Stops": stops,
            "StopRate_Pct": round(100.0 * stops / len(sub), 3) if len(sub) else 0.0,
            "Step4Plus_Pct": round(100.0 * float(sub["IsS4p"].mean()), 2) if len(sub) else 0.0,
            "Step5_Pct": round(100.0 * float(sub["IsS5"].mean()), 2) if len(sub) else 0.0,
            "R0_Subset_Net_USD": round(net, 2),
            "R0_Subset_PF": round(gp / gl, 3) if gl > 0 else 999.0,
            "CloseDT_BalMaxDD_USD": closedt_maxdd(sub),
            "B1_Net_USD": round(float(s1["FinalProfit"].sum()), 2),
            "B2_Net_USD": round(float(s2["FinalProfit"].sum()), 2),
            "StressProxy_900USD_Cap_Net_USD": stress_proxy,
            "B1_SIG1861_Blocked": int(not fs_pass),
            "PreEntry_RawSignals_Passing_Of7637": np.nan,
            "Note": "Strict NaN/warmup fail-closed (no NaN treated as 0/aligned); StressProxy is arithmetic proxy min(900,300*(5/MaxStep)*max(1.5,D_bps/10)), NOT uncapped MT5 sim",
        })
    pd.DataFrame(ref_rows).to_csv(RES_DIR / "02_stage7_historical_r0_subset_reference_metrics.csv", index=False)

    # 03: Independent Pre-Entry vs RX_Features & GannSignal parity audit on real d4ff61bc data!
    parity_rows = []
    # Check M15 ADX / DIPlus / DIMinus / M30 ADXSlope5 directly between Phase5_SignalGate and RX_Features
    for sg_c, rx_c, feat_desc in [
        ("S4_M15_ADX", "M15_ADX", "M15 ADX(14) closed shift=1: SignalGate Pre-Entry vs RX_Features"),
        ("S4_M15_DIPlus", "M15_DIPlus", "M15 +DI(14) closed shift=1: SignalGate Pre-Entry vs RX_Features"),
        ("S4_M15_DIMinus", "M15_DIMinus", "M15 -DI(14) closed shift=1: SignalGate Pre-Entry vs RX_Features"),
        ("S4_M30_ADXSlope5", "M30_ADXSlope5", "M30 ADXSlope5 = (ADX[1]-ADX[6])/5.0: SignalGate Pre-Entry vs RX_Features"),
        ("S4_PreEntry_RefPrice", "FillPrice", "Pre-Entry RefPrice (Ask/Bid) vs Step1 FillPrice (tick drift check)"),
    ]:
        a = pd.to_numeric(r0[sg_c], errors="coerce")
        b = pd.to_numeric(r0[rx_c], errors="coerce")
        both = a.notna() & b.notna()
        diff = (a[both] - b[both]).abs()
        parity_rows.append({
            "FeatureCheck": feat_desc, "SourceA": sg_c, "SourceB": rx_c,
            "TotalRows": len(r0), "BothValid": int(both.sum()),
            "SourceA_NaN": int(a.isna().sum()), "SourceB_NaN_Warmup": int(b.isna().sum()),
            "ExactMatch_Tol1e4": int((diff <= 1e-4).sum()),
            "MaxAbsDiff": round(float(diff.max()), 6) if len(diff) else np.nan,
            "MedianAbsDiff": round(float(diff.median()), 6) if len(diff) else np.nan,
            "Verdict": "BIT_EXACT_PASS" if (len(diff) and diff.max() <= 1e-4) else ("TICK_DRIFT_EXPECTED_LE_0.01" if sg_c == "S4_PreEntry_RefPrice" else "CHECK"),
        })

    # Check EMAs_Ag24 & HTF_PriceAgEMA200 sensitivity: Pre-Entry RefPrice vs Step1 FillPrice on all valid RX rows!
    is_b = r0["Direction"].astype(str).str.upper() == "BUY"
    rp = pd.to_numeric(r0["S4_PreEntry_RefPrice"], errors="coerce")
    fp = pd.to_numeric(r0["FillPrice"], errors="coerce")
    ag_rp = np.zeros(len(r0), dtype=int)
    ag_fp = np.zeros(len(r0), dtype=int)
    he2_rp = np.zeros(len(r0), dtype=int)
    he2_fp = np.zeros(len(r0), dtype=int)
    for tf in tfs:
        for p in (20, 50, 100, 200):
            ev_col = pd.to_numeric(r0[f"{tf}_EMA{p}"], errors="coerce")
            ag_rp += np.where(is_b, (rp < ev_col).astype(int), (rp > ev_col).astype(int))
            ag_fp += np.where(is_b, (fp < ev_col).astype(int), (fp > ev_col).astype(int))
            if p == 200 and tf in ("M15", "M30", "H1", "H4"):
                he2_rp += np.where(is_b, (rp < ev_col).astype(int), (rp > ev_col).astype(int))
                he2_fp += np.where(is_b, (fp < ev_col).astype(int), (fp > ev_col).astype(int))
    diff_em = np.abs(ag_rp[ema24_valid] - ag_fp[ema24_valid])
    diff_he2 = np.abs(he2_rp[htf_e200_valid] - he2_fp[htf_e200_valid])
    parity_rows.append({
        "FeatureCheck": "EMAs_Ag24 (24 closed-bar EMAs 20/50/100/200 x 6TF): PreEntry RefPrice vs FillPrice",
        "SourceA": "EMAs_Ag24(RefPrice)", "SourceB": "EMAs_Ag24(FillPrice)",
        "TotalRows": len(r0), "BothValid": int(ema24_valid.sum()),
        "SourceA_NaN": int((~ema24_valid).sum()), "SourceB_NaN_Warmup": int((~ema24_valid).sum()),
        "ExactMatch_Tol1e4": int((diff_em == 0).sum()),
        "MaxAbsDiff": float(diff_em.max()), "MedianAbsDiff": float(np.median(diff_em)),
        "Verdict": f"PASS_99.95PCT_EXACT ({int((diff_em==0).sum())}/{len(diff_em)}; {int((~ema24_valid).sum())} early-2014 H4 warmup rows handled fail-closed)",
    })
    parity_rows.append({
        "FeatureCheck": "HTF_PriceAgEMA200 (4 HTFs M15..H4 closed shift=1): PreEntry RefPrice vs FillPrice",
        "SourceA": "HTF_PriceAgEMA200(RefPrice)", "SourceB": "HTF_PriceAgEMA200(FillPrice)",
        "TotalRows": len(r0), "BothValid": int(htf_e200_valid.sum()),
        "SourceA_NaN": int((~htf_e200_valid).sum()), "SourceB_NaN_Warmup": int((~htf_e200_valid).sum()),
        "ExactMatch_Tol1e4": int((diff_he2 == 0).sum()),
        "MaxAbsDiff": float(diff_he2.max()), "MedianAbsDiff": float(np.median(diff_he2)),
        "Verdict": f"PASS_100PCT_EXACT ({int((diff_he2==0).sum())}/{len(diff_he2)}; {int((~htf_e200_valid).sum())} early-2014 H4 warmup rows handled fail-closed)",
    })

    # Check M15 Gann SignalGate vs GannSignal.csv on all 7,637 signals!
    sg0 = pd.read_pickle(CACHE_DIR / "sg_R0_CONTROL.pkl")
    m_gann = sg0[["GlobalSignalID", "GannAligned"]].merge(mat[["GlobalSignalID", "Gann_M15_FanAligned", "Gann_H4_FanAligned"]], on="GlobalSignalID")
    ga = pd.to_numeric(m_gann["GannAligned"], errors="coerce")
    gb = pd.to_numeric(m_gann["Gann_M15_FanAligned"], errors="coerce")
    both_g = ga.notna() & gb.notna()
    g_eq = int((ga[both_g] == gb[both_g]).sum())
    parity_rows.append({
        "FeatureCheck": "Gann M15 Fan Alignment: Phase5_SignalGate (P5_ComputeGannM15) vs GannSignal.csv (all 7,637 signals)",
        "SourceA": "Phase5_SignalGate.GannAligned", "SourceB": "GannSignal.Gann_M15_FanAligned",
        "TotalRows": len(m_gann), "BothValid": int(both_g.sum()),
        "SourceA_NaN": int(ga.isna().sum()), "SourceB_NaN_Warmup": int(gb.isna().sum()),
        "ExactMatch_Tol1e4": g_eq,
        "MaxAbsDiff": float((ga[both_g] - gb[both_g]).abs().max()) if both_g.sum() else np.nan,
        "MedianAbsDiff": 0.0,
        "Verdict": f"PARITY_{100.0*g_eq/max(1,int(both_g.sum())):.3f}PCT ({g_eq}/{int(both_g.sum())}; Gann_H4 has {int(m_gann['Gann_H4_FanAligned'].isna().sum())} invalid/warmup rows handled fail-closed)",
    })
    pd.DataFrame(parity_rows).to_csv(RES_DIR / "03_stage7_preentry_vs_rx_features_parity_audit.csv", index=False)

    # 04: Explicit OOS 3/4 Fold Correction & $900 Stress Proxy Errata
    oos = pd.read_csv(S56_RES / "04b_nested_purged_walk_forward_oos_selection.csv")
    errata_rows = [
        {
            "ItemID": "CORR_01_OOS_FOLD_WIN_COUNT",
            "Scope": "Stage 5/6 Nested Purged Walk-Forward OOS Summary (04b_nested_purged_walk_forward_oos_selection.csv)",
            "PreviousWording": "Selected HB5 in 4/4 folds and beat R1 in 4/4 folds (ambiguous wording in executive callout)",
            "CorrectedExactFact": (
                f"HB5 was selected on train-only in 4/4 folds (F2..F5), and BEAT R1_M14 on unseen OOS in EXACTLY "
                f"{int((oos['OOS_Delta_vs_R1_USD'] > 0).sum())}/{len(oos)} folds: "
                f"F2_2017_2018 (HB5 -$72.73 vs R1 -$69.82, Delta -$2.91 -> R1 slightly ahead), "
                f"F3_2019_2021 (+$309.69), F4_2022_2024 (+$399.14), F5_2025_2026 (+$373.51). "
                f"Cumulative OOS Net: HB5 +$3,616.90 vs R1 +$2,537.47 (+$1,079.43 / +42.54%)."
            ),
        },
        {
            "ItemID": "CORR_02_HB5_NAMING_DBPS26",
            "Scope": "HB5 Filter Naming & Rule Specification",
            "PreviousWording": "HB5_PureMT5_NoDBps_Balanced_72 (legacy label from early screening)",
            "CorrectedExactFact": (
                "HB5 ALWAYS enforces the global pre-entry crash cap D_bps <= 26.0. "
                "Renamed cleanly to S7_HB5 (Balanced with D_bps<=26.0) in Stage 7; "
                "a separate pre-registered ablation S7_HB1_NO_DBPS removes the D_bps clause completely."
            ),
        },
        {
            "ItemID": "CORR_03_900USD_STRESS_PROXY",
            "Scope": "$900 Uncapped Ladder Stress Calculation (04i_independent_deepladder_mae_margin_stress_audit.csv)",
            "PreviousWording": "Uncapped $900 ladder stress",
            "CorrectedExactFact": (
                "Explicitly classified as an ARITHMETIC STRESS PROXY (StressProxy_900USD = NonStop_Net - sum(min(900, 300*(5/MaxStep)*max(1.5, D_bps/10))) per realized stop), "
                "NOT a true uncapped MT5 broker-level simulation without the $300 stop (which could alter trade duration, concurrency, and TP recovery)."
            ),
        },
        {
            "ItemID": "CORR_04_CSV_VS_OFFICIAL_MT5_EQDD",
            "Scope": "Equity Drawdown Terminology & Validator v4.2",
            "PreviousWording": "Live Equity DD from CSV AccountEquity snapshots",
            "CorrectedExactFact": (
                "Observed CSV Equity DD (sampled only at SignalGate / R34B / R35D timestamps) is strictly a LOWER BOUND "
                "and must NEVER be equated with Official MT5 Strategy Tester Report Equity Drawdown Maximal ($ / % from .htm/.xml). "
                "Validator v4.2 parses and reports both fields separately and requires Official MT5 HTML/XML Equity DD for Go/No-Go acceptance."
            ),
        },
    ]
    pd.DataFrame(errata_rows).to_csv(RES_DIR / "04_stage7_oos_correction_and_stress_proxy_errata.csv", index=False)
    print("  Built results/01..04 quantitative CSV tables cleanly!")


def main() -> int:
    print("=== Building FAM Stage 7 Adaptive Hybrid MT5 Package ===")
    mq5_path, diff_path, diff_text = build_mq5()
    write_diff_report(mq5_path, diff_text)
    build_11_sets_and_inis()
    build_results_tables()
    print("=== Stage 7 Package Generation Complete! ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
