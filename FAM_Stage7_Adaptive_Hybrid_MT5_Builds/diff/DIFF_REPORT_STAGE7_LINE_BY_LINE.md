# FAM Stage 7 — Line-by-Line Diff Report vs. Frozen Stage 4 Base

- **Frozen Stage 4 Source:** `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5`
  - Lines: `62,418` | SHA-256: `6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589`
- **Stage 7 Shared Source:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/src/FAM_Stage7_Adaptive_Hybrid.mq5`
  - Lines: `63,214` (`+796` net) | SHA-256: `af71f4ab240b2680139ffc486370df7262b965df5c6f9037580240e3e3cf9831`
- **Unified Diff File:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/diff/FAM_Stage4_vs_Stage7.diff`
- **Diff Footprint:** `16` surgical hunks, `+822 / -26` lines.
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

## 2. Surgical Stage 7 Additions (`16` Hunks)

1. **`ENUM_P5_FILTER_MODE`**: Preserves modes `0..9` verbatim and appends modes `10..18` (`S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HHR2`, `S7_HB4_STEAM`, `S7_HC6_STEAM`, `S7_HB1_NO_DBPS`, `S7_HB5_T01_SOFT`).
2. **Stage 7 Frozen Inputs**: Appends 14 read-only frozen Stage 7 parameters after `inp_p5_s4_log_features` (all 231 prior parameters unchanged in name, type, default, and order).
3. **Strict Closed-Bar Feature Calculators (Zero NaN/Warmup-to-Zero Fallback)**:
   - `P5_ComputeStage7EMAs24`: Reads strictly closed bar `shift=1` for all 24 EMAs (`EMA20/50/100/200` × `M1, M5, M15, M30, H1, H4`) using `g_tf[0..5]` read-only handles, enforcing `Bars > 1+p`, `BarsCalculated > 1+p`, `(bar_t1+tf_sec-1) <= asof_time`, `bar_t1 < bar_t0`, `MathIsValidNumber`, `!= EMPTY_VALUE`, and `> 0.0`. Any missing/warmup EMA sets `s7_emas_valid = false` and `s7_emas_ag24 = -1` (never `0` or aligned). Computes `HTF_PriceAgEMA200` (`M15..H4`) under the same strict guard.
   - `P5_ComputeStage7H4Adx`: Reads strictly closed `PERIOD_H4` `shift=1` ADX/+DI/-DI with exact `P5_ComputeStage4M15Adx` warmup/lookahead guards. Invalid/warmup sets `s7_h4_valid = false` (never `0.0`).
   - `P5_ComputeStage7GannHTF4`: Evaluates `M15, M30, H1, H4` Gann Fan alignment via `P5_ComputeStage7GannSingleTF` with strict Fix1 causal M1-rebuild (`(m1_t + 59) <= asof_time && m1_t < m1_forming_open`) and fail-closed `s7_gann_htf4_valid` (`-1` if any TF invalid).
4. **Per-Filter Validity Isolation (`P5_EvalStage7Rule`)**:
   - `S7_R0_CONTROL` (`mode=1`) routes through legacy `P5_MODE_RSI_M5` — **0% affected by any Stage 4 or Stage 7 feature**.
   - `S7_R1_REFERENCE` (`mode=6`) routes through unchanged Stage 4 `P5_EvalStage4Rule` — **0% affected by any Stage 7 feature**.
   - `S7_HC1`, `S7_HB1`, `S7_HB5`, `S7_HHR2`, `S7_HB5_T01_SOFT` require ONLY `{RSI_M5, S4_M15, S4_M30, S4_DBps}`.
   - `S7_HB1_NO_DBPS` requires ONLY `{RSI_M5, S4_M15, S4_M30}` (no `D_bps`).
   - `S7_HC4` adds `{S7_EMAs24}` ONLY; `S7_HC6_STEAM` adds `{S7_EMAs24, S7_H4_ADX}` (zero Gann); `S7_HB4_STEAM` adds `{S7_EMAs24, S7_H4_ADX, S7_Gann_HTF4}`.
5. **106-Column CSV Export (`Phase5_SignalGate_<RunID>.csv`)**: Preserves columns `1..71` verbatim and appends 35 Stage 7 columns (`72..106`: all new features, validity reasons, per-TF diagnostics, and all 11 Stage 7 counterfactual flags) logged read-only on **every raw signal** (`7,637/7,637`).
