# FAM Stage 7.1 Runtime Hotfix — Surgical Line-by-Line Diff Report

- **Base Stage 7 Source (commit `0e9c6eb`):** `FAM_Stage7_Adaptive_Hybrid.mq5` (`63,214` lines, `SHA-256: af71f4ab240b2680139ffc486370df7262b965df5c6f9037580240e3e3cf9831`)
- **Hotfixed Stage 7.1 Source:** `src/FAM_Stage7_1_Adaptive_Hybrid.mq5` (`63,262` lines, `SHA-256: a356e2af59e96413ddfa02693740f38c988272c032a58db1d5e0b1f18249334b`)
- **Delta vs Stage 7 (`0e9c6eb`):** `+66` added / `-18` removed lines (ONLY inside Stage 7 layer!)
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
