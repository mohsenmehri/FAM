#!/usr/bin/env python3
"""
FAM Stage 11 — Deterministic Builder for Shared MQ5, 8 Standalone SET Files,
8 Tester INI Templates, and Exact Unified Diff vs Stage 7.1
==========================================================================
Base source (read-only): FAM_Stage7_1_Runtime_Hotfix/src/FAM_Stage7_1_Adaptive_Hybrid.mq5
Base SET    (read-only): FAM_Stage7_1_Runtime_Hotfix/sets/S7_R0_CONTROL.set

Makes ZERO changes to:
  - divergence engine
  - lot sizing, step distances, TP, trade management, or $300 research stop
  - R33/R34/R35/R36/RX exporters
  - any existing Stage 4 or Stage 7 modes (0..18)
  - main branch or any prior stage directory
"""

import difflib
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_MQ5 = REPO_ROOT / "FAM_Stage7_1_Runtime_Hotfix" / "src" / "FAM_Stage7_1_Adaptive_Hybrid.mq5"
BASE_SET = REPO_ROOT / "FAM_Stage7_1_Runtime_Hotfix" / "sets" / "S7_R0_CONTROL.set"

S11_ROOT = REPO_ROOT / "FAM_Stage11_Adaptive_Recovery_MT5_Builds"
OUT_MQ5 = S11_ROOT / "src" / "FAM_Stage11_Adaptive_Recovery.mq5"
OUT_SETS = S11_ROOT / "sets"
OUT_INIS = S11_ROOT / "tester_ini"
OUT_DIFF = S11_ROOT / "diff" / "FAM_Stage7_1_vs_Stage11.diff"


def replace_once(src: str, old: str, new: str, label: str) -> str:
    cnt = src.count(old)
    assert cnt == 1, f"[{label}] Expected exactly 1 match, found {cnt}"
    return src.replace(old, new, 1)


def build_mq5() -> None:
    raw_bytes = BASE_MQ5.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    text = raw_bytes[3:].decode("utf-8") if has_bom else raw_bytes.decode("utf-8")
    orig_text = text

    # 1. Enum values (19..23)
    text = replace_once(
        text,
        '   P5_MODE_S7_HB5_T01_SOFT     = 18  // Stage 7 S7_HB5_T01_SOFT: Exploratory HB5 (D_bps<=26) with T01=-0.80 [Pre-OrderSend]\n};',
        '   P5_MODE_S7_HB5_T01_SOFT     = 18, // Stage 7 S7_HB5_T01_SOFT: Exploratory HB5 (D_bps<=26) with T01=-0.80 [Pre-OrderSend]\n'
        '   P5_MODE_S11_B2              = 19, // Stage 11 S11_B2: T80_B2_HC4PM30_Plus_SoftEMA20_Gann2 [Pre-OrderSend]\n'
        '   P5_MODE_S11_C2              = 20, // Stage 11 S11_C2: T90_C2_HC4PM30_Plus_SoftEMA21_Gann1 [Pre-OrderSend]\n'
        '   P5_MODE_S11_B9              = 21, // Stage 11 S11_B9: T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1 [Pre-OrderSend]\n'
        '   P5_MODE_S11_D6              = 22, // Stage 11 S11_D6: T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30 [Pre-OrderSend]\n'
        '   P5_MODE_S11_D8              = 23  // Stage 11 S11_D8: T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22 [Pre-OrderSend]\n'
        '};',
        "ENUM_P5_FILTER_MODE",
    )

    # 2. Frozen Stage 11 inputs (exact Stage 10 thresholds, ZERO re-optimization)
    text = replace_once(
        text,
        'input bool                   inp_p5_s7_log_features        = true;              // Stage 7: Always compute & log S7 features + 11 counterfactuals for EVERY raw signal\n',
        'input bool                   inp_p5_s7_log_features        = true;              // Stage 7: Always compute & log S7 features + 11 counterfactuals for EVERY raw signal\n'
        'input double                 inp_p5_s11_mild30_m15_adx_max = 30.000000;         // Stage 11 Frozen Max: MildSlp30_EMA20 M15_ADX_Ag <= 30.0\n'
        'input int                    inp_p5_s11_mild30_emas_ag_max = 20;                // Stage 11 Frozen Max: MildSlp30_EMA20 EMAs_Ag24 <= 20\n'
        'input int                    inp_p5_s11_fs_emas_ag_min     = 22;                // Stage 11 Frozen Min: FullStack EMAs_Ag24 >= 22\n'
        'input int                    inp_p5_s11_fs_htf_e200_eq     = 4;                 // Stage 11 Frozen Eq:  FullStack HTF_PriceAgEMA200 == 4\n'
        'input int                    inp_p5_s11_fs_gann_htf4_eq    = 0;                 // Stage 11 Frozen Eq:  FullStack Gann_HTF4_Aligned == 0\n'
        'input int                    inp_p5_s11_b2_soft_emas_max   = 20;                // Stage 11 Frozen Max: S11_B2 RelaxBand EMAs_Ag24 <= 20\n'
        'input int                    inp_p5_s11_b2_soft_gann_min   = 2;                 // Stage 11 Frozen Min: S11_B2 RelaxBand Gann_HTF4 >= 2\n'
        'input int                    inp_p5_s11_c2_soft_emas_max   = 21;                // Stage 11 Frozen Max: S11_C2 RelaxBand EMAs_Ag24 <= 21\n'
        'input int                    inp_p5_s11_c2_soft_gann_min   = 1;                 // Stage 11 Frozen Min: S11_C2 RelaxBand Gann_HTF4 >= 1\n'
        'input int                    inp_p5_s11_b9_soft_emas_max   = 20;                // Stage 11 Frozen Max: S11_B9 RelaxBand EMAs_Ag24 <= 20\n'
        'input int                    inp_p5_s11_b9_soft_gann_min   = 1;                 // Stage 11 Frozen Min: S11_B9 RelaxBand Gann_HTF4 >= 1\n'
        'input double                 inp_p5_s11_d8_soft_m5_e200_max = 5.000000;         // Stage 11 Frozen Max: S11_D8 RelaxBand M5_AgainstEMA200_ATR <= 5.0 when EMA24>=22\n'
        'input bool                   inp_p5_s11_log_features       = true;              // Stage 11: Always compute & log M5_AgEMA200_ATR + all 8 S11 counterfactuals\n',
        "Stage11_Inputs",
    )

    # 3. SP5GateEval struct fields + Reset()
    text = replace_once(
        text,
        '   bool     s7_wp_hb1_no_dbps;\n'
        '   bool     s7_wp_hb5_t01_soft;\n\n'
        '   bool     score_valid;',
        '   bool     s7_wp_hb1_no_dbps;\n'
        '   bool     s7_wp_hb5_t01_soft;\n\n'
        '   // Stage 11 Pre-OrderSend strictly closed-bar M5_AgainstEMA200_ATR (exact R34B parity; ZERO fallback to 0!)\n'
        '   bool     s11_m5_e200_evaluated;\n'
        '   bool     s11_m5_e200_valid;\n'
        '   datetime s11_m5_t1;\n'
        '   double   s11_m5_ema200;\n'
        '   double   s11_m5_atr;\n'
        '   double   s11_m5_ag_ema200_atr;\n'
        '   string   s11_m5_e200_reason;\n\n'
        '   // Stage 11 8-Build Counterfactuals (evaluated on EVERY raw signal via single-source rules)\n'
        '   bool     s11_cf_computed;\n'
        '   bool     s11_wp_r0;\n'
        '   bool     s11_wp_hb5;\n'
        '   bool     s11_wp_soft;\n'
        '   bool     s11_wp_b2;\n'
        '   bool     s11_wp_c2;\n'
        '   bool     s11_wp_b9;\n'
        '   bool     s11_wp_d6;\n'
        '   bool     s11_wp_d8;\n\n'
        '   bool     score_valid;',
        "SP5GateEval_Fields",
    )

    text = replace_once(
        text,
        '      s7_wp_hc6_steam         = false; s7_wp_hb1_no_dbps = false;\n'
        '      s7_wp_hb5_t01_soft      = false;\n\n'
        '      score_valid        = false;',
        '      s7_wp_hc6_steam         = false; s7_wp_hb1_no_dbps = false;\n'
        '      s7_wp_hb5_t01_soft      = false;\n\n'
        '      s11_m5_e200_evaluated   = false; s11_m5_e200_valid = false;\n'
        '      s11_m5_t1               = 0;     s11_m5_ema200     = 0.0;\n'
        '      s11_m5_atr              = 0.0;   s11_m5_ag_ema200_atr = 0.0;\n'
        '      s11_m5_e200_reason      = "NOT_EVALUATED";\n'
        '      s11_cf_computed         = false;\n'
        '      s11_wp_r0               = false; s11_wp_hb5        = false;\n'
        '      s11_wp_soft             = false; s11_wp_b2         = false;\n'
        '      s11_wp_c2               = false; s11_wp_b9         = false;\n'
        '      s11_wp_d6               = false; s11_wp_d8         = false;\n\n'
        '      score_valid        = false;',
        "SP5GateEval_Reset",
    )

    # 4. P5_ModeName
    text = replace_once(
        text,
        '   if(mode == P5_MODE_S7_HB5_T01_SOFT)    return "S7_HB5_T01_SOFT";\n'
        '   return "OFF";',
        '   if(mode == P5_MODE_S7_HB5_T01_SOFT)    return "S7_HB5_T01_SOFT";\n'
        '   if(mode == P5_MODE_S11_B2)             return "S11_B2";\n'
        '   if(mode == P5_MODE_S11_C2)             return "S11_C2";\n'
        '   if(mode == P5_MODE_S11_B9)             return "S11_B9";\n'
        '   if(mode == P5_MODE_S11_D6)             return "S11_D6";\n'
        '   if(mode == P5_MODE_S11_D8)             return "S11_D8";\n'
        '   return "OFF";',
        "P5_ModeName",
    )

    # 5. Stage 11 Mode & Requirement / Diagnostic Predicates
    text = replace_once(
        text,
        'bool P5_ReqRsi()         { return (inp_p5_filter_mode != P5_MODE_OFF); }\n'
        'bool P5_ReqGann()        { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR || inp_p5_filter_mode == P5_MODE_H4A_CONDGANN); }\n'
        'bool P5_ReqAtr()         { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }\n'
        'bool P5_ReqDi()          { return (inp_p5_filter_mode == P5_MODE_H5A_DI_LE5); }\n'
        'bool P5_ReqS4M15()       { return (P5_IsStage4Mode() || P5_IsStage7Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS4M30()       { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R2_M14_NO_DBPS || P5_IsStage7Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS4Dbps()      { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R3_S01 || (P5_IsStage7Mode(inp_p5_filter_mode) && inp_p5_filter_mode != P5_MODE_S7_HB1_NO_DBPS)); }\n'
        'bool P5_ReqS7EMAs()      { return (inp_p5_filter_mode == P5_MODE_S7_HC4 || inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM); }\n'
        'bool P5_ReqS7H4Adx()     { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM); }\n'
        'bool P5_ReqS7GannHTF4()  { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM); }\n\n'
        'bool P5_NeedS4Diag()     { return (inp_p5_log_gate_csv && (inp_p5_s4_log_features || inp_p5_s7_log_features || inp_p5_log_all_feats)); }\n'
        'bool P5_NeedS7Diag()     { return (inp_p5_log_gate_csv && (inp_p5_s7_log_features || inp_p5_log_all_feats)); }\n'
        'bool P5_NeedRsiHandle()  { return (P5_ReqRsi()         || (inp_p5_log_gate_csv && inp_p5_log_all_feats) || P5_NeedS4Diag()); }\n'
        'bool P5_NeedGannEval()   { return (P5_ReqGann()        || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }\n'
        'bool P5_NeedAtrHandle()  { return (P5_ReqAtr()         || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }\n'
        'bool P5_NeedDiEval()     { return (P5_ReqDi()          || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }\n'
        'bool P5_NeedS4M15()      { return (P5_ReqS4M15()       || P5_NeedS4Diag()); }\n'
        'bool P5_NeedS4M30()      { return (P5_ReqS4M30()       || P5_NeedS4Diag()); }\n'
        'bool P5_NeedS4Dbps()     { return (P5_ReqS4Dbps()      || P5_NeedS4Diag()); }\n'
        'bool P5_NeedS7EMAs()     { return (P5_ReqS7EMAs()      || P5_NeedS7Diag()); }\n'
        'bool P5_NeedS7H4Adx()    { return (P5_ReqS7H4Adx()     || P5_NeedS7Diag()); }\n'
        'bool P5_NeedS7GannHTF4() { return (P5_ReqS7GannHTF4()  || P5_NeedS7Diag()); }',
        'bool P5_IsStage11Mode(const ENUM_P5_FILTER_MODE mode)\n'
        '{\n'
        '   return (mode == P5_MODE_S11_B2 ||\n'
        '           mode == P5_MODE_S11_C2 ||\n'
        '           mode == P5_MODE_S11_B9 ||\n'
        '           mode == P5_MODE_S11_D6 ||\n'
        '           mode == P5_MODE_S11_D8);\n'
        '}\n'
        'bool P5_ReqRsi()         { return (inp_p5_filter_mode != P5_MODE_OFF); }\n'
        'bool P5_ReqGann()        { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_M15 || inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR || inp_p5_filter_mode == P5_MODE_H4A_CONDGANN); }\n'
        'bool P5_ReqAtr()         { return (inp_p5_filter_mode == P5_MODE_RSI_GANN_NORM_ATR); }\n'
        'bool P5_ReqDi()          { return (inp_p5_filter_mode == P5_MODE_H5A_DI_LE5); }\n'
        'bool P5_ReqS4M15()       { return (P5_IsStage4Mode() || P5_IsStage7Mode(inp_p5_filter_mode) || P5_IsStage11Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS4M30()       { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R2_M14_NO_DBPS || P5_IsStage7Mode(inp_p5_filter_mode) || P5_IsStage11Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS4Dbps()      { return (inp_p5_filter_mode == P5_MODE_S4_R1_M14 || inp_p5_filter_mode == P5_MODE_S4_R3_S01 || (P5_IsStage7Mode(inp_p5_filter_mode) && inp_p5_filter_mode != P5_MODE_S7_HB1_NO_DBPS) || P5_IsStage11Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS7EMAs()      { return (inp_p5_filter_mode == P5_MODE_S7_HC4 || inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM || P5_IsStage11Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS7H4Adx()     { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || inp_p5_filter_mode == P5_MODE_S7_HC6_STEAM || inp_p5_filter_mode == P5_MODE_S11_B9); }\n'
        'bool P5_ReqS7GannHTF4()  { return (inp_p5_filter_mode == P5_MODE_S7_HB4_STEAM || P5_IsStage11Mode(inp_p5_filter_mode)); }\n'
        'bool P5_ReqS11M5E200()   { return (inp_p5_filter_mode == P5_MODE_S11_D8); }\n\n'
        'bool P5_NeedS4Diag()     { return (inp_p5_log_gate_csv && (inp_p5_s4_log_features || inp_p5_s7_log_features || inp_p5_s11_log_features || inp_p5_log_all_feats)); }\n'
        'bool P5_NeedS7Diag()     { return (inp_p5_log_gate_csv && (inp_p5_s7_log_features || inp_p5_s11_log_features || inp_p5_log_all_feats)); }\n'
        'bool P5_NeedS11Diag()    { return (inp_p5_log_gate_csv && (inp_p5_s11_log_features || inp_p5_log_all_feats)); }\n'
        'bool P5_NeedRsiHandle()  { return (P5_ReqRsi()         || (inp_p5_log_gate_csv && inp_p5_log_all_feats) || P5_NeedS4Diag()); }\n'
        'bool P5_NeedGannEval()   { return (P5_ReqGann()        || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }\n'
        'bool P5_NeedAtrHandle()  { return (P5_ReqAtr()         || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }\n'
        'bool P5_NeedDiEval()     { return (P5_ReqDi()          || (inp_p5_log_gate_csv && inp_p5_log_all_feats)); }\n'
        'bool P5_NeedS4M15()      { return (P5_ReqS4M15()       || P5_NeedS4Diag()); }\n'
        'bool P5_NeedS4M30()      { return (P5_ReqS4M30()       || P5_NeedS4Diag()); }\n'
        'bool P5_NeedS4Dbps()     { return (P5_ReqS4Dbps()      || P5_NeedS4Diag()); }\n'
        'bool P5_NeedS7EMAs()     { return (P5_ReqS7EMAs()      || P5_NeedS7Diag()); }\n'
        'bool P5_NeedS7H4Adx()    { return (P5_ReqS7H4Adx()     || P5_NeedS7Diag()); }\n'
        'bool P5_NeedS7GannHTF4() { return (P5_ReqS7GannHTF4()  || P5_NeedS7Diag()); }\n'
        'bool P5_NeedS11M5E200()  { return (P5_ReqS11M5E200()   || P5_NeedS11Diag()); }',
        "Stage11_Predicates",
    )

    # 6. P5_Init: Fail-Closed handle verification for Stage 11 M5 EMA200 + M5 ATR (strictly when P5_ReqS11M5E200() == true)
    text = replace_once(
        text,
        '   if(P5_ReqS7H4Adx())\n'
        '   {\n'
        '      const ENUM_TIMEFRAMES eff_h4 = P5_ResolveEffectiveTF(g_tf[TF_IDX_H4].timeframe);\n'
        '      if(eff_h4 != PERIOD_H4 || g_tf[TF_IDX_H4].handle_adx == INVALID_HANDLE)\n'
        '      {\n'
        '         Print("PHASE5_INIT_ERROR|Required g_tf[H4].handle_adx is INVALID_HANDLE or effective timeframe mismatch|EffTF=",\n'
        '               EnumToString(eff_h4), "|ExpTF=PERIOD_H4");\n'
        '         return false;\n'
        '      }\n'
        '   }',
        '   if(P5_ReqS7H4Adx())\n'
        '   {\n'
        '      const ENUM_TIMEFRAMES eff_h4 = P5_ResolveEffectiveTF(g_tf[TF_IDX_H4].timeframe);\n'
        '      if(eff_h4 != PERIOD_H4 || g_tf[TF_IDX_H4].handle_adx == INVALID_HANDLE)\n'
        '      {\n'
        '         Print("PHASE5_INIT_ERROR|Required g_tf[H4].handle_adx is INVALID_HANDLE or effective timeframe mismatch|EffTF=",\n'
        '               EnumToString(eff_h4), "|ExpTF=PERIOD_H4");\n'
        '         return false;\n'
        '      }\n'
        '   }\n'
        '   // Stage 11 Fail-Closed handle verification for M5_AgainstEMA200_ATR (strictly required ONLY by S11_D8; diag-only for others)\n'
        '   {\n'
        '      const ENUM_TIMEFRAMES eff_m5 = P5_ResolveEffectiveTF(g_tf[TF_IDX_M5].timeframe);\n'
        '      const bool m5_ok = (eff_m5 == PERIOD_M5 &&\n'
        '                          g_tf[TF_IDX_M5].handle_ema_200 != INVALID_HANDLE &&\n'
        '                          g_tf[TF_IDX_M5].handle_atr     != INVALID_HANDLE);\n'
        '      if(!m5_ok)\n'
        '      {\n'
        '         if(P5_ReqS11M5E200())\n'
        '         {\n'
        '            Print("PHASE5_INIT_ERROR|Required Stage 11 M5 EMA200/ATR handle invalid|EffTF=", EnumToString(eff_m5),\n'
        '                  "|H_EMA200=", (g_tf[TF_IDX_M5].handle_ema_200 != INVALID_HANDLE ? "OK" : "INVALID"),\n'
        '                  "|H_ATR=", (g_tf[TF_IDX_M5].handle_atr != INVALID_HANDLE ? "OK" : "INVALID"));\n'
        '            return false;\n'
        '         }\n'
        '         else if(P5_NeedS11M5E200())\n'
        '         {\n'
        '            Print("PHASE5_DIAG_WARN|Stage11_M5_E200_ATR_Invalid_DiagOnly|EffTF=", EnumToString(eff_m5), "|TradingUnaffected=YES");\n'
        '         }\n'
        '      }\n'
        '   }',
        "P5_Init_Stage11_M5",
    )

    # 7. CSV Header (+14 Stage 11 columns: 6 M5_E200 cols + 8 S11 counterfactual cols = 120 cols total)
    text = replace_once(
        text,
        '         hdr += ",S7_WouldPass_R0,S7_WouldPass_R1,S7_WouldPass_HC1,S7_WouldPass_HC4,S7_WouldPass_HB1,S7_WouldPass_HB5,S7_WouldPass_HHR2,S7_WouldPass_HB4_STEAM,S7_WouldPass_HC6_STEAM,S7_WouldPass_HB1_NO_DBPS,S7_WouldPass_HB5_T01_SOFT";\n',
        '         hdr += ",S7_WouldPass_R0,S7_WouldPass_R1,S7_WouldPass_HC1,S7_WouldPass_HC4,S7_WouldPass_HB1,S7_WouldPass_HB5,S7_WouldPass_HHR2,S7_WouldPass_HB4_STEAM,S7_WouldPass_HC6_STEAM,S7_WouldPass_HB1_NO_DBPS,S7_WouldPass_HB5_T01_SOFT";\n'
        '         hdr += ",S11_M5_E200_Valid,S11_M5_E200_Reason,S11_M5_BarTime,S11_M5_EMA200,S11_M5_ATR,S11_M5_AgEMA200_ATR";\n'
        '         hdr += ",S11_WouldPass_R0,S11_WouldPass_HB5,S11_WouldPass_SOFT,S11_WouldPass_B2,S11_WouldPass_C2,S11_WouldPass_B9,S11_WouldPass_D6,S11_WouldPass_D8";\n',
        "CSV_Header_Stage11",
    )

    # 8. Init log line addition
    text = replace_once(
        text,
        '               "|S7LogFeats=", (inp_p5_s7_log_features ? "true" : "false"),\n',
        '               "|S7LogFeats=", (inp_p5_s7_log_features ? "true" : "false"),\n'
        '               "|S11LogFeats=", (inp_p5_s11_log_features ? "true" : "false"),\n'
        '               "|S11Ver=11.0|S11_M5AtrPeriod=", IntegerToString(inp_atr_period),\n',
        "Init_Log_Stage11",
    )

    # 9. Add P5_ComputeStage11M5Ema200Atr, P5_EvalStage11Rule, P5_ComputeStage11Counterfactuals right after P5_ComputeStage7Counterfactuals
    s11_functions = (
        '\n'
        '// Stage 11: Strictly closed-bar read-only M5_AgainstEMA200_ATR (exact R34B parity: shift=1, inp_atr_period=4)\n'
        '// Formula: ((M5_EMA200_Shift1 - RefPrice) * DirSign) / M5_ATR_Shift1\n'
        '// STRICT FAIL-CLOSED: ANY handle/warmup/lookahead/CopyBuffer/NaN/non-positive failure sets s11_m5_e200_valid=false!\n'
        'void P5_ComputeStage11M5Ema200Atr(const bool bullish, const datetime asof_time, SP5GateEval &ev)\n'
        '{\n'
        '   ev.s11_m5_e200_evaluated = true;\n'
        '   ev.s11_m5_e200_valid     = false;\n'
        '   ev.s11_m5_t1             = 0;\n'
        '   ev.s11_m5_ema200         = 0.0;\n'
        '   ev.s11_m5_atr            = 0.0;\n'
        '   ev.s11_m5_ag_ema200_atr  = 0.0;\n'
        '\n'
        '   const ENUM_TIMEFRAMES eff_m5 = P5_ResolveEffectiveTF(g_tf[TF_IDX_M5].timeframe);\n'
        '   const int h_e200             = g_tf[TF_IDX_M5].handle_ema_200;\n'
        '   const int h_atr              = g_tf[TF_IDX_M5].handle_atr;\n'
        '   const int atr_p              = MathMax(2, inp_atr_period);\n'
        '   if(eff_m5 != PERIOD_M5 || h_e200 == INVALID_HANDLE || h_atr == INVALID_HANDLE)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_E200_ATR_HANDLE"; return; }\n'
        '\n'
        '   const int bars_m5 = Bars(_Symbol, PERIOD_M5);\n'
        '   if(bars_m5 <= (P5_S7_CLOSED_SHIFT + P5_S7_EMA_WARMUP_200) ||\n'
        '      BarsCalculated(h_e200) <= (P5_S7_CLOSED_SHIFT + P5_S7_EMA_WARMUP_200))\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_EMA200_WARMUP"; return; }\n'
        '   if(bars_m5 <= (P5_S7_CLOSED_SHIFT + atr_p) ||\n'
        '      BarsCalculated(h_atr) <= (P5_S7_CLOSED_SHIFT + atr_p))\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_ATR_WARMUP"; return; }\n'
        '\n'
        '   datetime m5_t0  = iTime(_Symbol, PERIOD_M5, 0);\n'
        '   datetime m5_t1  = iTime(_Symbol, PERIOD_M5, P5_S7_CLOSED_SHIFT);\n'
        '   datetime m5_sec = (datetime)PeriodSeconds(PERIOD_M5);\n'
        '   ev.s11_m5_t1    = m5_t1;\n'
        '   if(m5_t1 <= 0 || m5_sec <= 0)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_BAR_TIME"; return; }\n'
        '   if((m5_t0 > 0 && m5_t1 >= m5_t0) || (m5_t1 + m5_sec - 1) > asof_time)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_LOOKAHEAD_GUARD"; return; }\n'
        '\n'
        '   double ref_px = 0.0;\n'
        '   if(ev.s4_dbps_valid && MathIsValidNumber(ev.s4_ref_price) && ev.s4_ref_price > 0.0)\n'
        '   {\n'
        '      ref_px = ev.s4_ref_price;\n'
        '   }\n'
        '   else\n'
        '   {\n'
        '      MqlTick tk;\n'
        '      if(!SymbolInfoTick(_Symbol, tk))\n'
        '         { ev.s11_m5_e200_reason = "INVALID_M5_REF_TICK"; return; }\n'
        '      ref_px = (bullish ? tk.ask : tk.bid);\n'
        '   }\n'
        '   if(!MathIsValidNumber(ref_px) || ref_px <= 0.0)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_REF_PRICE"; return; }\n'
        '\n'
        '   double b_e200[1], b_atr[1];\n'
        '   if(CopyBuffer(h_e200, 0, P5_S7_CLOSED_SHIFT, 1, b_e200) != 1 ||\n'
        '      CopyBuffer(h_atr,  0, P5_S7_CLOSED_SHIFT, 1, b_atr)  != 1)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_COPY_FAILED"; return; }\n'
        '   if(iTime(_Symbol, PERIOD_M5, P5_S7_CLOSED_SHIFT) != m5_t1)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_BAR_SHIFTED"; return; }\n'
        '\n'
        '   const double e200 = b_e200[0];\n'
        '   const double atr  = b_atr[0];\n'
        '   if(!MathIsValidNumber(e200) || e200 == EMPTY_VALUE || e200 <= 0.0)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_EMA200_VALUE"; return; }\n'
        '   if(!MathIsValidNumber(atr) || atr == EMPTY_VALUE || atr <= 0.0)\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_ATR_VALUE"; return; }\n'
        '\n'
        '   const double dir_sign = (bullish ? 1.0 : -1.0);\n'
        '   const double ag_atr   = ((e200 - ref_px) * dir_sign) / atr;\n'
        '   if(!MathIsValidNumber(ag_atr))\n'
        '      { ev.s11_m5_e200_reason = "INVALID_M5_RESULT_NAN"; return; }\n'
        '\n'
        '   ev.s11_m5_ema200        = e200;\n'
        '   ev.s11_m5_atr           = atr;\n'
        '   ev.s11_m5_ag_ema200_atr = ag_atr;\n'
        '   ev.s11_m5_e200_valid    = true;\n'
        '   ev.s11_m5_e200_reason   = "VALID";\n'
        '}\n'
        '\n'
        '// Stage 11: Single-source-of-truth decision rule shared by active S11 modes (19..23) & Stage 11 counterfactuals.\n'
        '// Implements all 5 Stage 10 candidate rules with ZERO threshold changes & STRICT per-mode Fail-Closed validity.\n'
        'void P5_EvalStage11Rule(const ENUM_P5_FILTER_MODE mode, const SP5GateEval &ev,\n'
        '                        bool &out_allow, string &out_decision, string &out_reason, string &out_validity)\n'
        '{\n'
        '   const bool req_he2     = (mode == P5_MODE_S11_B9 || mode == P5_MODE_S11_D6 || mode == P5_MODE_S11_D8);\n'
        '   const bool req_h4      = (mode == P5_MODE_S11_B9);\n'
        '   const bool req_m5_e200 = (mode == P5_MODE_S11_D8);\n'
        '\n'
        '   string inv = "";\n'
        '   if(!ev.rsi_valid)                         inv += (inv == "" ? "" : "|") + ev.rsi_reason;\n'
        '   if(!ev.s4_m15_valid)                      inv += (inv == "" ? "" : "|") + ev.s4_m15_reason;\n'
        '   if(!ev.s4_m30_valid)                      inv += (inv == "" ? "" : "|") + ev.s4_m30_reason;\n'
        '   if(!ev.s4_dbps_valid)                     inv += (inv == "" ? "" : "|") + ev.s4_dbps_reason;\n'
        '   if(!ev.s7_emas_valid)                     inv += (inv == "" ? "" : "|") + ev.s7_emas_reason;\n'
        '   if(req_he2     && !ev.s7_htf_e200_valid)  inv += (inv == "" ? "" : "|") + "INVALID_HTF_EMA200";\n'
        '   if(req_h4      && !ev.s7_h4_valid)        inv += (inv == "" ? "" : "|") + ev.s7_h4_reason;\n'
        '   if(!ev.s7_gann_htf4_valid)                inv += (inv == "" ? "" : "|") + ev.s7_gann_htf4_reason;\n'
        '   if(req_m5_e200 && !ev.s11_m5_e200_valid)  inv += (inv == "" ? "" : "|") + ev.s11_m5_e200_reason;\n'
        '\n'
        '   if(inv != "")\n'
        '   {\n'
        '      out_validity = inv;\n'
        '      if(inp_p5_invalid_policy == P5_INVALID_REJECT)\n'
        '      {\n'
        '         out_allow    = false;\n'
        '         out_decision = "REJECT_INVALID";\n'
        '         out_reason   = inv;\n'
        '         return;\n'
        '      }\n'
        '      if(ev.rsi_valid && !(ev.rsi_slope <= inp_p5_s7_t01_soft_thr))\n'
        '      {\n'
        '         out_allow    = false;\n'
        '         out_decision = "REJECT_FILTER";\n'
        '         out_reason   = "S11_RSI_M5_GT_SOFT_THR";\n'
        '         return;\n'
        '      }\n'
        '      out_allow    = true;\n'
        '      out_decision = "ALLOW_INVALID";\n'
        '      out_reason   = "NONE";\n'
        '      return;\n'
        '   }\n'
        '\n'
        '   out_validity = "VALID";\n'
        '   const double rsi      = ev.rsi_slope;\n'
        '   const double dbps     = ev.s4_d_bps;\n'
        '   const bool orig_band  = (rsi <= inp_p5_s7_t01_base_thr);\n'
        '   const bool relax_band = (rsi > inp_p5_s7_t01_base_thr && rsi <= inp_p5_s7_t01_soft_thr);\n'
        '\n'
        '   if(!orig_band && !relax_band)\n'
        '   {\n'
        '      out_allow    = false;\n'
        '      out_decision = "REJECT_FILTER";\n'
        '      out_reason   = "S11_RSI_M5_GT_SOFT_THR";\n'
        '      return;\n'
        '   }\n'
        '   if(!(dbps <= inp_p5_s7_dbps_relaxed_max))\n'
        '   {\n'
        '      out_allow    = false;\n'
        '      out_decision = "REJECT_FILTER";\n'
        '      out_reason   = "DBPS_GT_26";\n'
        '      return;\n'
        '   }\n'
        '\n'
        '   const double m15_ag   = ev.s4_m15_adx_against_only;\n'
        '   const bool   m15_with = (ev.s4_m15_di_aligned >= 0.0);\n'
        '   const double m30_slp  = ev.s4_m30_adx_slope5;\n'
        '   const int    ema24    = ev.s7_emas_ag24;\n'
        '   const int    gann4    = ev.s7_gann_htf4_aligned;\n'
        '\n'
        '   const bool hc1_core   = (m15_ag <= inp_p5_s4_m15_adx_max) && (m15_with || (m30_slp <= inp_p5_s4_m30_adx_slope5_max));\n'
        '   const bool exh_ema    = (m15_ag <= inp_p5_s7_exhaust_m15_adx_max) && (m30_slp <= inp_p5_s4_m30_adx_slope5_max) && (ema24 <= inp_p5_s7_exhaust_emas_ag_max);\n'
        '   const bool mild30_ema = (m15_ag <= inp_p5_s11_mild30_m15_adx_max) && (m30_slp <= inp_p5_s7_mild_m30_slope_max) && (ema24 <= inp_p5_s11_mild30_emas_ag_max);\n'
        '   const bool hb_core    = ((m15_ag <= inp_p5_s7_exhaust_m15_adx_max) && (m30_slp <= inp_p5_s4_m30_adx_slope5_max)) ||\n'
        '                           m15_with ||\n'
        '                           ((m15_ag <= inp_p5_s7_mild_m15_adx_max) && (m30_slp <= inp_p5_s7_mild_m30_slope_max));\n'
        '\n'
        '   bool pass_mode = false;\n'
        '   string fail_tag = "";\n'
        '\n'
        '   if(mode == P5_MODE_S11_B2)\n'
        '   {\n'
        '      if(orig_band)\n'
        '      {\n'
        '         pass_mode = (hc1_core || exh_ema || mild30_ema);\n'
        '         if(!pass_mode) fail_tag = "S11_B2_ORIG_CORE_FAIL";\n'
        '      }\n'
        '      else\n'
        '      {\n'
        '         if(!hb_core)                                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_B2_SOFT_HBCORE_FAIL";\n'
        '         if(!(ema24 <= inp_p5_s11_b2_soft_emas_max))     fail_tag += (fail_tag == "" ? "" : "|") + "S11_B2_SOFT_EMA24_GT_20";\n'
        '         if(!(gann4 >= inp_p5_s11_b2_soft_gann_min))     fail_tag += (fail_tag == "" ? "" : "|") + "S11_B2_SOFT_GANN_LT_2";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '   }\n'
        '   else if(mode == P5_MODE_S11_C2)\n'
        '   {\n'
        '      if(orig_band)\n'
        '      {\n'
        '         pass_mode = (hc1_core || exh_ema || mild30_ema);\n'
        '         if(!pass_mode) fail_tag = "S11_C2_ORIG_CORE_FAIL";\n'
        '      }\n'
        '      else\n'
        '      {\n'
        '         if(!hb_core)                                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_C2_SOFT_HBCORE_FAIL";\n'
        '         if(!(ema24 <= inp_p5_s11_c2_soft_emas_max))     fail_tag += (fail_tag == "" ? "" : "|") + "S11_C2_SOFT_EMA24_GT_21";\n'
        '         if(!(gann4 >= inp_p5_s11_c2_soft_gann_min))     fail_tag += (fail_tag == "" ? "" : "|") + "S11_C2_SOFT_GANN_LT_1";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '   }\n'
        '   else if(mode == P5_MODE_S11_B9)\n'
        '   {\n'
        '      if(orig_band)\n'
        '      {\n'
        '         const bool steam_p = (ema24 >= inp_p5_s7_steam_emas_ag_min) &&\n'
        '                              (ev.s7_h4_adx_against_only >= inp_p5_s7_steam_h4_adx_min) &&\n'
        '                              (ev.s7_htf_price_ag_e200 >= inp_p5_s7_steam_htf_e200_min);\n'
        '         if(!(hc1_core || exh_ema || mild30_ema))        fail_tag += (fail_tag == "" ? "" : "|") + "S11_B9_ORIG_CORE_FAIL";\n'
        '         if(steam_p)                                     fail_tag += (fail_tag == "" ? "" : "|") + "S11_B9_ORIG_STEAMP_VETO";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '      else\n'
        '      {\n'
        '         if(!hb_core)                                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_B9_SOFT_HBCORE_FAIL";\n'
        '         if(!(ema24 <= inp_p5_s11_b9_soft_emas_max))     fail_tag += (fail_tag == "" ? "" : "|") + "S11_B9_SOFT_EMA24_GT_20";\n'
        '         if(!(gann4 >= inp_p5_s11_b9_soft_gann_min))     fail_tag += (fail_tag == "" ? "" : "|") + "S11_B9_SOFT_GANN_LT_1";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '   }\n'
        '   else if(mode == P5_MODE_S11_D6)\n'
        '   {\n'
        '      const bool full_stack = (ema24 >= inp_p5_s11_fs_emas_ag_min) &&\n'
        '                              (ev.s7_htf_price_ag_e200 == inp_p5_s11_fs_htf_e200_eq) &&\n'
        '                              (gann4 == inp_p5_s11_fs_gann_htf4_eq);\n'
        '      if(orig_band)\n'
        '      {\n'
        '         if(!(hb_core || mild30_ema))                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_D6_ORIG_CORE_FAIL";\n'
        '         if(m15_ag > inp_p5_s4_m15_adx_max && full_stack) fail_tag += (fail_tag == "" ? "" : "|") + "S11_D6_ORIG_M15GT30_FULLSTACK_VETO";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '      else\n'
        '      {\n'
        '         if(!hb_core)                                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_D6_SOFT_HBCORE_FAIL";\n'
        '         if(full_stack)                                  fail_tag += (fail_tag == "" ? "" : "|") + "S11_D6_SOFT_FULLSTACK_VETO";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '   }\n'
        '   else if(mode == P5_MODE_S11_D8)\n'
        '   {\n'
        '      const bool full_stack = (ema24 >= inp_p5_s11_fs_emas_ag_min) &&\n'
        '                              (ev.s7_htf_price_ag_e200 == inp_p5_s11_fs_htf_e200_eq) &&\n'
        '                              (gann4 == inp_p5_s11_fs_gann_htf4_eq);\n'
        '      if(orig_band)\n'
        '      {\n'
        '         if(!(hb_core || mild30_ema))                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_D8_ORIG_CORE_FAIL";\n'
        '         if(m15_ag > inp_p5_s4_m15_adx_max && full_stack) fail_tag += (fail_tag == "" ? "" : "|") + "S11_D8_ORIG_M15GT30_FULLSTACK_VETO";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '      else\n'
        '      {\n'
        '         const bool d8_soft_veto = (ema24 >= inp_p5_s11_fs_emas_ag_min) &&\n'
        '                                   ((gann4 == inp_p5_s11_fs_gann_htf4_eq) || (ev.s11_m5_ag_ema200_atr > inp_p5_s11_d8_soft_m5_e200_max));\n'
        '         if(!hb_core)                                    fail_tag += (fail_tag == "" ? "" : "|") + "S11_D8_SOFT_HBCORE_FAIL";\n'
        '         if(d8_soft_veto)                                fail_tag += (fail_tag == "" ? "" : "|") + "S11_D8_SOFT_EMA22_GANN0_OR_M5E200_VETO";\n'
        '         pass_mode = (fail_tag == "");\n'
        '      }\n'
        '   }\n'
        '\n'
        '   if(pass_mode)\n'
        '   {\n'
        '      out_allow    = true;\n'
        '      out_decision = "ALLOW";\n'
        '      out_reason   = "NONE";\n'
        '   }\n'
        '   else\n'
        '   {\n'
        '      out_allow    = false;\n'
        '      out_decision = "REJECT_FILTER";\n'
        '      out_reason   = fail_tag;\n'
        '   }\n'
        '}\n'
        '\n'
        'void P5_ComputeStage11Counterfactuals(SP5GateEval &ev)\n'
        '{\n'
        '   string td = "", tr = "", tv = "";\n'
        '   P5_EvalStage7Rule(P5_MODE_RSI_M5,          inp_p5_s7_t01_base_thr, ev, ev.s11_wp_r0,   td, tr, tv);\n'
        '   P5_EvalStage7Rule(P5_MODE_S7_HB5,          inp_p5_s7_t01_base_thr, ev, ev.s11_wp_hb5,  td, tr, tv);\n'
        '   P5_EvalStage7Rule(P5_MODE_S7_HB5_T01_SOFT, inp_p5_s7_t01_soft_thr, ev, ev.s11_wp_soft, td, tr, tv);\n'
        '   P5_EvalStage11Rule(P5_MODE_S11_B2, ev, ev.s11_wp_b2, td, tr, tv);\n'
        '   P5_EvalStage11Rule(P5_MODE_S11_C2, ev, ev.s11_wp_c2, td, tr, tv);\n'
        '   P5_EvalStage11Rule(P5_MODE_S11_B9, ev, ev.s11_wp_b9, td, tr, tv);\n'
        '   P5_EvalStage11Rule(P5_MODE_S11_D6, ev, ev.s11_wp_d6, td, tr, tv);\n'
        '   P5_EvalStage11Rule(P5_MODE_S11_D8, ev, ev.s11_wp_d8, td, tr, tv);\n'
        '   ev.s11_cf_computed = true;\n'
        '}\n'
    )

    text = replace_once(
        text,
        '   P5_EvalStage7Rule(P5_MODE_S7_HB5_T01_SOFT, ts, ev, ev.s7_wp_hb5_t01_soft, td, tr, tv);\n'
        '   ev.s7_cf_computed = true;\n'
        '}\n',
        '   P5_EvalStage7Rule(P5_MODE_S7_HB5_T01_SOFT, ts, ev, ev.s7_wp_hb5_t01_soft, td, tr, tv);\n'
        '   ev.s7_cf_computed = true;\n'
        '}\n' + s11_functions,
        "Stage11_Functions",
    )

    # 10. Wire Stage 11 feature computation, counterfactuals, and active mode dispatch into P5_EvaluateSignal
    text = replace_once(
        text,
        '   if(P5_NeedS7GannHTF4()) P5_ComputeStage7GannHTF4(bullish, asof_time, inp_p5_gann_mode, ev);\n'
        '   if(P5_NeedS4Diag() || P5_IsStage4Mode()) P5_ComputeStage4Counterfactuals(ev);\n'
        '   if(P5_NeedS7Diag() || P5_IsStage7Mode(inp_p5_filter_mode)) P5_ComputeStage7Counterfactuals(ev);\n',
        '   if(P5_NeedS7GannHTF4()) P5_ComputeStage7GannHTF4(bullish, asof_time, inp_p5_gann_mode, ev);\n'
        '   if(P5_NeedS11M5E200())  P5_ComputeStage11M5Ema200Atr(bullish, asof_time, ev);\n'
        '   if(P5_NeedS4Diag() || P5_IsStage4Mode()) P5_ComputeStage4Counterfactuals(ev);\n'
        '   if(P5_NeedS7Diag() || P5_IsStage7Mode(inp_p5_filter_mode)) P5_ComputeStage7Counterfactuals(ev);\n'
        '   if(P5_NeedS11Diag() || P5_IsStage11Mode(inp_p5_filter_mode)) P5_ComputeStage11Counterfactuals(ev);\n',
        "P5_EvaluateSignal_Compute",
    )

    text = replace_once(
        text,
        '   // Stage 7 Pre-OrderSend Adaptive Hybrid Research Builds (modes 10..18; strictly per-mode validity!)\n'
        '   if(P5_IsStage7Mode(inp_p5_filter_mode))\n'
        '   {\n'
        '      ev.risk_score  = (ev.rsi_valid ? ev.rsi_slope : 0.0);\n'
        '      ev.score_valid = (ev.rsi_valid && MathIsValidNumber(ev.risk_score));\n'
        '      P5_EvalStage7Rule(inp_p5_filter_mode, inp_p5_threshold, ev, ev.allow, ev.gate_decision, ev.reject_reason, ev.validity);\n'
        '      ev.req_valid = (ev.validity == "VALID");\n'
        '      return;\n'
        '   }\n',
        '   // Stage 7 Pre-OrderSend Adaptive Hybrid Research Builds (modes 10..18; strictly per-mode validity!)\n'
        '   if(P5_IsStage7Mode(inp_p5_filter_mode))\n'
        '   {\n'
        '      ev.risk_score  = (ev.rsi_valid ? ev.rsi_slope : 0.0);\n'
        '      ev.score_valid = (ev.rsi_valid && MathIsValidNumber(ev.risk_score));\n'
        '      P5_EvalStage7Rule(inp_p5_filter_mode, inp_p5_threshold, ev, ev.allow, ev.gate_decision, ev.reject_reason, ev.validity);\n'
        '      ev.req_valid = (ev.validity == "VALID");\n'
        '      return;\n'
        '   }\n'
        '\n'
        '   // Stage 11 Pre-OrderSend Adaptive Recovery Research Builds (modes 19..23; exact Stage 10 frozen thresholds & strict Fail-Closed!)\n'
        '   if(P5_IsStage11Mode(inp_p5_filter_mode))\n'
        '   {\n'
        '      ev.risk_score  = (ev.rsi_valid ? ev.rsi_slope : 0.0);\n'
        '      ev.score_valid = (ev.rsi_valid && MathIsValidNumber(ev.risk_score));\n'
        '      P5_EvalStage11Rule(inp_p5_filter_mode, ev, ev.allow, ev.gate_decision, ev.reject_reason, ev.validity);\n'
        '      ev.req_valid = (ev.validity == "VALID");\n'
        '      return;\n'
        '   }\n',
        "P5_EvaluateSignal_Dispatch",
    )

    # 11. Log the 14 Stage 11 columns in P5_LogGateRow
    text = replace_once(
        text,
        '   string s7_t01s   = (ev.s7_cf_computed ? (ev.s7_wp_hb5_t01_soft ? "1" : "0") : "");\n',
        '   string s7_t01s   = (ev.s7_cf_computed ? (ev.s7_wp_hb5_t01_soft ? "1" : "0") : "");\n'
        '   string s11_m5_v  = (ev.s11_m5_e200_evaluated ? (ev.s11_m5_e200_valid ? "1" : "0") : "");\n'
        '   string s11_r0    = (ev.s11_cf_computed ? (ev.s11_wp_r0   ? "1" : "0") : "");\n'
        '   string s11_hb5   = (ev.s11_cf_computed ? (ev.s11_wp_hb5  ? "1" : "0") : "");\n'
        '   string s11_soft  = (ev.s11_cf_computed ? (ev.s11_wp_soft ? "1" : "0") : "");\n'
        '   string s11_b2    = (ev.s11_cf_computed ? (ev.s11_wp_b2   ? "1" : "0") : "");\n'
        '   string s11_c2    = (ev.s11_cf_computed ? (ev.s11_wp_c2   ? "1" : "0") : "");\n'
        '   string s11_b9    = (ev.s11_cf_computed ? (ev.s11_wp_b9   ? "1" : "0") : "");\n'
        '   string s11_d6    = (ev.s11_cf_computed ? (ev.s11_wp_d6   ? "1" : "0") : "");\n'
        '   string s11_d8    = (ev.s11_cf_computed ? (ev.s11_wp_d8   ? "1" : "0") : "");\n',
        "P5_LogGateRow_Vars",
    )

    text = replace_once(
        text,
        '      s7_hb1nd + "," +\n'
        '      s7_t01s;\n',
        '      s7_hb1nd + "," +\n'
        '      s7_t01s;\n'
        '   row += "," +\n'
        '      s11_m5_v + "," +\n'
        '      EscapeCSV(ev.s11_m5_e200_reason) + "," +\n'
        '      P5_OptTime(ev.s11_m5_t1) + "," +\n'
        '      P5_OptNum(ev.s11_m5_e200_valid, ev.s11_m5_ema200, _Digits) + "," +\n'
        '      P5_OptNum(ev.s11_m5_e200_valid, ev.s11_m5_atr, 8) + "," +\n'
        '      P5_OptNum(ev.s11_m5_e200_valid, ev.s11_m5_ag_ema200_atr, 6);\n'
        '   row += "," +\n'
        '      s11_r0 + "," +\n'
        '      s11_hb5 + "," +\n'
        '      s11_soft + "," +\n'
        '      s11_b2 + "," +\n'
        '      s11_c2 + "," +\n'
        '      s11_b9 + "," +\n'
        '      s11_d6 + "," +\n'
        '      s11_d8;\n',
        "P5_LogGateRow_Append",
    )

    # Write MQ5 preserving exact UTF-8 BOM + LF encoding of Stage 7.1
    OUT_MQ5.parent.mkdir(parents=True, exist_ok=True)
    out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8")
    OUT_MQ5.write_bytes(out_bytes)

    # Generate exact unified diff vs Stage 7.1
    OUT_DIFF.parent.mkdir(parents=True, exist_ok=True)
    diff_lines = list(difflib.unified_diff(
        orig_text.splitlines(keepends=True),
        text.splitlines(keepends=True),
        fromfile="FAM_Stage7_1_Runtime_Hotfix/src/FAM_Stage7_1_Adaptive_Hybrid.mq5",
        tofile="FAM_Stage11_Adaptive_Recovery_MT5_Builds/src/FAM_Stage11_Adaptive_Recovery.mq5",
        n=3,
    ))
    OUT_DIFF.write_text("".join(diff_lines), encoding="utf-8")
    added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))
    print(f"[S11-BUILD] Wrote {OUT_MQ5.name} ({len(text.splitlines())} lines; diff vs Stage 7.1: +{added} / -{removed} lines)")


def build_sets_and_inis() -> None:
    OUT_SETS.mkdir(parents=True, exist_ok=True)
    OUT_INIS.mkdir(parents=True, exist_ok=True)

    raw_set = BASE_SET.read_bytes()
    has_bom = raw_set.startswith(b"\xef\xbb\xbf")
    base_lines = (raw_set[3:] if has_bom else raw_set).decode("utf-8").splitlines()

    # Exact frozen Stage 11 inputs appended identically to ALL 8 .set files
    s11_frozen_lines = [
        "inp_p5_s11_mild30_m15_adx_max=30.000000",
        "inp_p5_s11_mild30_emas_ag_max=20",
        "inp_p5_s11_fs_emas_ag_min=22",
        "inp_p5_s11_fs_htf_e200_eq=4",
        "inp_p5_s11_fs_gann_htf4_eq=0",
        "inp_p5_s11_b2_soft_emas_max=20",
        "inp_p5_s11_b2_soft_gann_min=2",
        "inp_p5_s11_c2_soft_emas_max=21",
        "inp_p5_s11_c2_soft_gann_min=1",
        "inp_p5_s11_b9_soft_emas_max=20",
        "inp_p5_s11_b9_soft_gann_min=1",
        "inp_p5_s11_d8_soft_m5_e200_max=5.000000",
        "inp_p5_s11_log_features=true",
    ]

    builds: List[Tuple[str, int, str, str, str]] = [
        ("S11_R0_CONTROL",     1,  "-1.318500", "REF_BASELINE",      "P5_MODE_RSI_M5 (Exact Stage 7.1 R0 Control + 8 S11 counterfactuals)"),
        ("S11_HB5_REFERENCE",  13, "-1.318500", "REF_STAGE7_HB5",    "P5_MODE_S7_HB5 (Exact Stage 7.1 HB5 Reference + 8 S11 counterfactuals)"),
        ("S11_SOFT_REFERENCE", 18, "-0.800000", "REF_STAGE7_SOFT",   "P5_MODE_S7_HB5_T01_SOFT (Exact Stage 7.1 SOFT Reference + 8 S11 counterfactuals)"),
        ("S11_B2",             19, "-0.800000", "CAND_T80_B2",       "P5_MODE_S11_B2 (T80_B2_HC4PM30_Plus_SoftEMA20_Gann2, frozen Stage 10 thresholds)"),
        ("S11_C2",             20, "-0.800000", "CAND_T90_C2",       "P5_MODE_S11_C2 (T90_C2_HC4PM30_Plus_SoftEMA21_Gann1, frozen Stage 10 thresholds)"),
        ("S11_B9",             21, "-0.800000", "CAND_T80_B9",       "P5_MODE_S11_B9 (T80_B9_HC4PM30_NoSteamP_Plus_SoftEMA20_Gann1, frozen Stage 10 thresholds)"),
        ("S11_D6",             22, "-0.800000", "CAND_T100_D6",      "P5_MODE_S11_D6 (T100_D6_HB5_NoFS_Plus_Soft_NotFS_With_Mild30, frozen Stage 10 thresholds)"),
        ("S11_D8",             23, "-0.800000", "CAND_T100_D8",      "P5_MODE_S11_D8 (T100_D8_SoftAll_Minus_FullStack_And_M15gt30_E22, strict Fail-Closed M5_E200)"),
    ]

    for tag, mode_id, thr_str, tier, desc in builds:
        out_lines = [
            f"; FAM Stage 11 MT5 Research SET: {tag} ({desc})",
            f"; Shared EA: FAM_Stage11_Adaptive_Recovery.mq5 | Base Engine: FAM_Stage7_1_Adaptive_Hybrid.mq5",
            f"; ZERO changes to divergence engine, lot sizing, step distances, TP, trade management, or $300 research stop.",
        ]
        for l in base_lines:
            if l.startswith(";"):
                continue
            if l.startswith("inp_p5_filter_mode="):
                out_lines.append(f"inp_p5_filter_mode={mode_id}")
            elif l.startswith("inp_p5_threshold="):
                out_lines.append(f"inp_p5_threshold={thr_str}")
            elif l.startswith("inp_p5_run_tag="):
                out_lines.append(f"inp_p5_run_tag={tag}")
            else:
                out_lines.append(l)
        out_lines.extend(s11_frozen_lines)

        set_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + ("\r\n".join(out_lines) + "\r\n").encode("utf-8")
        (OUT_SETS / f"{tag}.set").write_bytes(set_bytes)

        ini_text = (
            f"; FAM Stage 11 Pinned MT5 Strategy Tester Configuration — {tag}\n"
            f"; Tier: {tier} | Mode: {mode_id} | {desc}\n"
            f"; Locked Date Window: 2014.01.01 to 2026.08.21 | Forward=No (ForwardMode=0) | Model=4 (Real Ticks)\n"
            f"; IMPORTANT: Archive Common\\Files AND MT5 official HTML/XML report immediately after each run!\n"
            f"[Tester]\n"
            f"Expert=FAM_Stage11\\FAM_Stage11_Adaptive_Recovery\n"
            f"ExpertParameters={tag}.set\n"
            f"Symbol=XAUUSD\n"
            f"Period=M1\n"
            f"Model=4\n"
            f"ExecutionMode=0\n"
            f"Optimization=0\n"
            f"FromDate=2014.01.01\n"
            f"ToDate=2026.08.21\n"
            f"ForwardMode=0\n"
            f"Deposit=100000\n"
            f"Currency=USD\n"
            f"Leverage=100\n"
            f"UseLocal=1\n"
            f"UseRemote=0\n"
            f"UseCloud=0\n"
            f"Visual=0\n"
            f"Report=Reports\\FAM_Stage11\\{tag}\\{tag}\n"
            f"ReplaceReport=1\n"
            f"ShutdownTerminal=0\n"
        )
        (OUT_INIS / f"{tag}_tester.ini").write_text(ini_text, encoding="utf-8")

    print(f"[S11-BUILD] Wrote 8 .set files to {OUT_SETS} and 8 .ini templates to {OUT_INIS}.")


if __name__ == "__main__":
    build_mq5()
    build_sets_and_inis()
