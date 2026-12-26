# FAM Stage 4 — Line-by-Line Diff Report vs. Frozen Phase 5.4 Base

- **Frozen Baseline File:** `FAM_Phase_5_4_MT5_Validation/builds/P54_T01_CONTROL/FAM_P54_T01_CONTROL.mq5` (`origin/arena/a9d26105-fam`)
  - **Size:** `2,677,854` bytes (`62,048` lines, UTF-8 BOM, LF)
  - **SHA-256:** `64687290f1bf9f44e5808b33b8022feb3bd0653b39553d1d3e8b0134025ff0b0`
- **Unified Stage 4 Shared Source:** `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5`
  - **Size:** `2,696,474` bytes (`62,418` lines, UTF-8 BOM, LF)
  - **SHA-256:** `6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589`
- **Exact Unified Diff File:** `FAM_Stage4_MT5_Research_Builds/diff/FAM_P54_vs_Stage4.diff`
- **Total Diff Footprint:** **`17` hunks, `+464 / -94` lines** (net `+370` lines).
- **Compilation Status:** **NOT COMPILED IN SANDBOX** (`metaeditor64.exe` / MQL5 compiler is not installed in the Linux sandbox). All static structural, delimiter-balance, 71-column CSV schema, 64-argument `FileWrite` safety, causality-guard, and 87,130-evaluation parity checks passed (`validate_stage4_filters.py --verify-build`).

---

## 1. Untouched Core Trading Engine Verification (Byte-for-Byte Identical)

Automated segment verification in `validate_stage4_filters.py` confirms that **zero lines** were modified anywhere outside the isolated Phase 5 input block (`Base L1304–L1335`) and Phase 5 gate/callsite block (`Base L18081–L19026`):

| Engine Subsystem | Base Line Range | Status vs. Frozen Phase 5.4 |
|---|---|---|
| Core constants, macros, & general EA inputs (`inp_adx_period=14`, lots, steps, TP, `$300` stop) | `L1 – L1303` | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Indicator handle creation (`g_tf[]`), `CopyIndicatorBuffers`, `RX_*` research exporter, `R33Capture`, `ReferenceStepDistance`, `ReferenceBuildLadder` | `L1336 – L18080` | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Existing `P5_ComputeRsiM5` (`T01`), `P5_ComputeGannM15`, `P5_ComputeAtrM1AndRefPrice`, `P5_ComputeDiAgainst6TF` | `L18417 – L18749` (base) | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |
| Direction/Session/Concurrency/R33/P5 early-return order, divergence geometry publication, `OpenReferenceTrade`, ladder/step execution, TP/BE, trade management, `$300` stop logic, `OnInit`/`OnDeinit`/`OnTick` | `L19024 – L62048` (base) | **BYTE-FOR-BYTE IDENTICAL (0 lines changed)** |

---

## 2. Hunk-by-Hunk, Line-by-Line Change Manifest (`17` Hunks)

| Hunk # | Base Lines | Stage 4 Lines | Symbol / Region | Exact Surgical Purpose |
|---:|---|---|---|---|
| **1** | `L1304–L1315` | `L1304–L1319` | `enum ENUM_P5_FILTER_MODE` | Adds 4 Stage 4 research modes (`P5_MODE_S4_R1_M14 = 6`, `P5_MODE_S4_R2_M14_NO_DBPS = 7`, `P5_MODE_S4_R3_S01 = 8`, `P5_MODE_S4_R4_M15_ADX_ONLY = 9`). Keeps modes `0..5` (`OFF`, `RSI_M5`, `RSI_GANN_M15`, `RSI_GANN_NORM_ATR`, `H5A_DI_LE5`, `H4A_CONDGANN`) unchanged with identical integer IDs. |
| **2** | `L1322–L1334` | `L1326–L1342` | `Phase 5.0 Signal Quality Gate` inputs | Appends 4 frozen Stage 4 inputs after `inp_p5_run_tag`: `inp_p5_s4_m15_adx_max = 30.0`, `inp_p5_s4_m30_adx_slope5_max = 0.50`, `inp_p5_s4_dbps_max = 22.0`, `inp_p5_s4_log_features = true`. Keeps all 220 baseline + 7 Phase 5.4 inputs in exact original order. |
| **3** | `L18081–L18086` | `L18089–L18098` | Phase 5 `#define` constants | Defines `P5_S4_ADX_SHIFT_NOW = 1`, `P5_S4_ADX_SHIFT_PREV = 6`, `P5_S4_ADX_SLOPE_BARS = 5.0` (exact `RX_CaptureStep1Snapshot` closed-bar shift & slope-lookback parity). |
| **4** | `L18143–L18148` | `L18155–L18195` | `struct SP5GateEval` fields | Adds read-only diagnostic & feature fields for Stage 4 M15 ADX/DI (`s4_m15_*`), M30 ADXSlope5 (`s4_m30_*`), Pre-OrderSend `D_bps` (`s4_dbps_*`), and 5 counterfactual flags (`s4_would_pass_r0..r4`). |
| **5** | `L18161–L18166` | `L18208–L18233` | `SP5GateEval::Reset()` | Deterministically resets every `s4_*` field to safe initial defaults (`false` / `0.0` / `0` / `"NOT_EVALUATED"`) on every raw signal. |
| **6** | `L18171–L18181` | `L18238–L18252` | `P5_ModeName(...)` | Maps mode IDs `6..9` to `"S4_R1_M14"`, `"S4_R2_M14_NO_DBPS"`, `"S4_R3_S01"`, `"S4_R4_M15_ADX_ONLY"` for RunID, Journal logs, and CSV metadata. |
| **7** | `L18231–L18245` | `L18302–L18330` | `P5_Req*` & `P5_Need*` predicates | Adds `P5_IsStage4Mode()`, `P5_ReqS4M15()`, `P5_ReqS4M30()`, `P5_ReqS4Dbps()`, `P5_NeedS4Diag()`, `P5_NeedS4M15()`, `P5_NeedS4M30()`, `P5_NeedS4Dbps()`. Guarantees `R0_CONTROL` (`P5_MODE_RSI_M5`) requires ONLY `RSI_M5` while still computing Stage 4 diagnostics read-only when `inp_p5_s4_log_features == true`. |
| **8** | `L18296–L18305` | `L18381–L18403` | `P5_Init()` handle check & `FileOpen` | Verifies `g_tf[TF_IDX_M15].handle_adx` and `g_tf[TF_IDX_M30].handle_adx` are valid when required by active Stage 4 mode (fail-closed `INIT_FAILED` if invalid, zero silent fallback). Switches CSV file flag from `FILE_CSV` to `FILE_TXT` (`CP_UTF8`) to pair with `FileWriteString` so 71 columns avoid MQL5's 64-argument `FileWrite()` limit. |
| **9** | `L18308–L18326` | `L18406–L18429` | `P5_Init()` CSV header | Writes the exact 71-column CSV header (`45` original Phase 5.4 columns verbatim + `26` Stage 4 feature/validity/counterfactual columns `46..71`) via `FileWriteString`. |
| **10** | `L18329–L18337` | `L18432–L18444` | `P5_Init()` Journal init print (CSV enabled) | Appends `S4_M15Max`, `S4_M30SlopeMax`, `S4_DBpsMax`, and `S4LogFeats` to `PHASE5_GATE_INIT` print. |
| **11** | `L18340–L18345` | `L18447–L18455` | `P5_Init()` Journal init print (CSV disabled) | Appends `S4_M15Max`, `S4_M30SlopeMax`, `S4_DBpsMax` to `PHASE5_GATE_INIT` print when CSV is disabled. |
| **12** | `L18748–L18754` | `L18858–L19076` | Stage 4 pure read-only helpers + `P5_EvaluateSignal` signature | Adds 5 isolated read-only functions (`P5_ComputeStage4M15Adx`, `P5_ComputeStage4M30AdxSlope5`, `P5_ComputeStage4Dbps`, `P5_EvalStage4Rule`, `P5_ComputeStage4Counterfactuals`) and extends `P5_EvaluateSignal` signature with read-only `const double pre_entry_raw_d, const bool pre_entry_d_valid`. |
| **13** | `L18756–L18766` | `L19078–L19092` | `P5_EvaluateSignal()` feature computation calls | Calls `P5_ComputeStage4M15Adx`, `P5_ComputeStage4M30AdxSlope5`, `P5_ComputeStage4Dbps`, and `P5_ComputeStage4Counterfactuals` on every raw signal before early returns. |
| **14** | `L18772–L18778` | `L19098–L19117` | `P5_EvaluateSignal()` Stage 4 mode dispatch | Evaluates active Stage 4 modes (`6..9`) via single-source-of-truth `P5_EvalStage4Rule(...)` and returns cleanly. Legacy modes `0..5` (including `R0_CONTROL = P5_MODE_RSI_M5`) fall through completely unchanged. |
| **15** | `L18918–L18924` | `L19257–L19272` | `P5_LogGateRow()` Stage 4 string formatting | Formats boolean validity & counterfactual flags (`s4_m15_v`, `s4_m30_v`, `s4_dbps_v`, `s4_r0..s4_r4`) and updates `would_allow` check. |
| **16** | `L18932–L18986` | `L19280–L19362` | `P5_LogGateRow()` 71-column CSV writer | Replaces the 46-arg `FileWrite(...)` with chunked `string row` assembly + `EscapeCSV(...)` + `FileWriteString(g_p5_gate_file, row + "\r\n")` writing all 71 columns for EVERY raw signal (`ALLOW`, `REJECT_FILTER`, `REJECT_INVALID`, `BYPASSED`). |
| **17** | `L19018–L19025` | `L19394–L19401` | `ReferenceHandleSignal()` callsite | Passes already-captured read-only pre-OrderSend `r33.d, r33.validD` into `P5_EvaluateSignal(bullish, asof_time, r33.d, r33.validD, p5_ev);` strictly before all early returns and before `OpenReferenceTrade`. |

---

## 3. Five `.set` Files Diff vs. Frozen `P54_T01_CONTROL.set`

All 5 `.set` files (`sets/R0_CONTROL.set` .. `sets/R4_M15_ADX_ONLY.set`) inherit **100% of the `220` non-Phase-5 baseline parameters verbatim** from `P54_T01_CONTROL.set` (UTF-8 BOM, CRLF, `235` lines each) and differ ONLY in the 2 build-identity keys (`inp_p5_filter_mode` and `inp_p5_run_tag`), plus the 4 shared frozen Stage 4 inputs appended at the end:

| Parameter | `P54_T01_CONTROL.set` (Frozen) | `R0_CONTROL.set` | `R1_M14.set` | `R2_M14_NO_DBPS.set` | `R3_S01.set` | `R4_M15_ADX_ONLY.set` |
|---|---|---|---|---|---|---|
| All `220` baseline params (lots, steps, TP, `$300` stop, divergence, `inp_adx_period=14`, sessions) | Frozen | **IDENTICAL** | **IDENTICAL** | **IDENTICAL** | **IDENTICAL** | **IDENTICAL** |
| `inp_p5_filter_mode` | `1` | `1` | `6` | `7` | `8` | `9` |
| `inp_p5_threshold` | `-1.318500` | `-1.318500` | `-1.318500` | `-1.318500` | `-1.318500` | `-1.318500` |
| `inp_p5_invalid_policy` | `0` (`REJECT`) | `0` | `0` | `0` | `0` | `0` |
| `inp_p5_log_gate_csv` | `true` | `true` | `true` | `true` | `true` | `true` |
| `inp_p5_run_tag` | `P54_T01_CONTROL` | `R0_CONTROL` | `R1_M14` | `R2_M14_NO_DBPS` | `R3_S01` | `R4_M15_ADX_ONLY` |
| `inp_p5_s4_m15_adx_max` | *(new)* | `30.000000` | `30.000000` | `30.000000` | `30.000000` | `30.000000` |
| `inp_p5_s4_m30_adx_slope5_max` | *(new)* | `0.500000` | `0.500000` | `0.500000` | `0.500000` | `0.500000` |
| `inp_p5_s4_dbps_max` | *(new)* | `22.000000` | `22.000000` | `22.000000` | `22.000000` | `22.000000` |
| `inp_p5_s4_log_features` | *(new)* | `true` | `true` | `true` | `true` | `true` |
