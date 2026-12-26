# FAM Stage 4 — Formal Causality, Zero-Lookahead & Warmup/Invalid-Data Proof

This document formally verifies that every filter feature, threshold decision, and diagnostic column in `FAM_Stage4_Research_Filters.mq5` uses **exclusively causal, closed-bar, pre-`OrderSend` data** with **exact mathematical parity** to Stage 1–3 research definitions and **transparent, deterministic warmup / invalid-data handling**.

---

## 1. Execution Timeline Proof (Strictly Pre-`OrderSend`)

Inside `ReferenceHandleSignal(bullish, pattern, bar, next_open)` (`FAM_Stage4_Research_Filters.mq5`, `L19367–L19530`):

1. **Signal Bar Confirmation (`bar`)**: The divergence engine fires ONLY after M1 bar `bar` has fully closed. The exact causal cutoff timestamp is `asof_time = (next_open > 0 ? next_open - 1 : bar.time + PeriodSeconds(_Period) - 1)` (`L19374`), which equals the final second of the already-closed M1 signal bar (`<= TimeCurrent()`).
2. **Pre-Entry Step Distance Capture (`L19371`)**: `R33Capture(bullish, pattern, r33)` reads `r33.d = ReferenceStepDistance()` (`g_ref_step_atr * inp_reference_atr_multiplier`, computed strictly from closed M1 bar Wilder RMA ATR) and `r33.validD`.
3. **Read-Only Stage 4 Pre-Evaluation (`L19395`)**: `P5_EvaluateSignal(bullish, asof_time, r33.d, r33.validD, p5_ev)` executes **BEFORE**:
   - All early returns (`DIRECTION`, `SESSION_FILTER`, `CONCURRENCY`, `R33`, `P5_FILTER_REJECT`), guaranteeing **100% raw-signal logging** including `REJECT_FILTER`, `REJECT_INVALID`, and `BYPASSED`.
   - Any mutation to divergence chart globals (`g_live_div_*`, `L19473`).
   - `OpenReferenceTrade(...)` (`L19498`) and `OrderSend(...)` (market order submission).
4. **Zero Fill-Time Leakage**: No fill price (`OrderGetDouble`), fill time, post-entry MAE/MFE, step count, or outcome variable exists or is referenced anywhere in `P5_ComputeStage4*` or `P5_EvaluateSignal`.

---

## 2. Feature-by-Feature Mathematical & Zero-Lookahead Proofs

### 2.1 Existing `T01` (`Signed_M5_RSISlope5 <= -1.318500`) — Unchanged
- `P5_ComputeRsiM5` (`L18417–L18459` base) is **byte-for-byte unchanged**.
- Uses dedicated `iRSI(_Symbol, PERIOD_M5, 14, PRICE_CLOSE)` at closed bars `shift=1` and `shift=6` with guard `(m5_t1 + PeriodSeconds(M5) - 1) <= asof_time` and `m5_t1 < m5_t0`.
- Formula: `Signed_M5_RSISlope5 = (bullish ? +1.0 : -1.0) * (RSI_M5[1] - RSI_M5[6]) / 5.0`.

### 2.2 `M15_ADX_AgainstOnly <= 30.000000` (`P5_ComputeStage4M15Adx`, `L18859–L18908`)
- **Indicator Handle:** Read-only access to `g_tf[TF_IDX_M15].handle_adx` (`iADX(_Symbol, PERIOD_M15, inp_adx_period)` with `inp_adx_period = 14`), initialized once in `OnInit` and verified non-`INVALID_HANDLE` in `P5_Init`.
- **Closed-Bar Shift:** `P5_S4_ADX_SHIFT_NOW = 1` ONLY (`CopyBuffer(h15, MAIN_LINE/PLUSDI_LINE/MINUSDI_LINE, 1, 1, local_arr)`). **Shift `0` (forming M15 bar) is NEVER read.**
- **Explicit Runtime Lookahead Guard:**
  ```mql5
  datetime m15_t0  = iTime(_Symbol, PERIOD_M15, 0);
  datetime m15_t1  = iTime(_Symbol, PERIOD_M15, 1);
  datetime m15_sec = (datetime)PeriodSeconds(PERIOD_M15);
  if((m15_t0 > 0 && m15_t1 >= m15_t0) || (m15_t1 + m15_sec - 1) > asof_time)
     { ev.s4_m15_reason = "INVALID_M15_LOOKAHEAD_GUARD"; return; }
  ```
  Plus post-copy bar-stability check: `if(iTime(_Symbol, PERIOD_M15, 1) != m15_t1)` rejects mid-tick bar rollover.
- **Zero Side Effects:** Copies into local stack arrays `double b_adx[1], b_pdi[1], b_mdi[1]`. Never touches `g_tf[TF_IDX_M15].buffer_*`.
- **Exact Research Formula Parity:**
  ```mql5
  double di_aligned = (bullish ? (pdi - mdi) : (mdi - pdi));
  double adx_ag     = (di_aligned < 0.0 ? adx : 0.0);
  ```
  - BUY with `DIPlus < DIMinus` (`di_aligned < 0`) → `adx_ag = M15_ADX`.
  - SELL with `DIMinus < DIPlus` (`di_aligned < 0`) → `adx_ag = M15_ADX`.
  - High ADX **WITH** signal direction (`di_aligned > 0`) or exact tie (`di_aligned == 0`) → `adx_ag = 0.0 <= 30.0` (never blocked).
  - **Exact parity with `RX_CaptureStep1Snapshot` (`L13702`) and Stage 1–3 Python definitions: `0` mismatches across `7,637` raw signals & `2,152` opened setups.**

### 2.3 `M30_ADXSlope5 <= 0.500000` (`P5_ComputeStage4M30AdxSlope5`, `L18911–L18956`)
- **Indicator Handle:** Read-only access to `g_tf[TF_IDX_M30].handle_adx` (`iADX(_Symbol, PERIOD_M30, 14)`).
- **Closed-Bar Shifts:** `P5_S4_ADX_SHIFT_NOW = 1` and `P5_S4_ADX_SHIFT_PREV = 6`, with `P5_S4_ADX_SLOPE_BARS = 5.0` — **100% identical** to `RX_CaptureStep1Snapshot` (`RX_FEATURE_SHIFT = 1`, `RX_SLOPE_LOOKBACK = 5`, `RX_SLOPE_SHIFT = 6`, `L13681` & `L13685`).
- **Explicit Runtime Lookahead Guard:**
  ```mql5
  if(m30_t1 <= 0 || m30_t6 <= 0 || m30_sec <= 0 || m30_t6 >= m30_t1)
     { ev.s4_m30_reason = "INVALID_M30_BAR_TIMES"; return; }
  if((m30_t0 > 0 && m30_t1 >= m30_t0) || (m30_t1 + m30_sec - 1) > asof_time)
     { ev.s4_m30_reason = "INVALID_M30_LOOKAHEAD_GUARD"; return; }
  ```
- **Read-Only Copy & Formula:**
  ```mql5
  double buf[]; ArraySetAsSeries(buf, true);
  // CopyBuffer(h30, MAIN_LINE, 1, 6, buf) -> buf[0] = shift 1, buf[5] = shift 6
  ev.s4_m30_adx_slope5 = (buf[0] - buf[5]) / 5.0;
  ```
  Unsigned 5-bar rate of change of M30 ADX (positive = accelerating M30 trend strength). **Never accesses shift `0`.**

### 2.4 Pre-`OrderSend` `D_bps <= 22.000000` (`P5_ComputeStage4Dbps`, `L18959–L18988`)
- **Pre-`OrderSend` Step Distance:** Uses `pre_entry_raw_d = r33.d` (`ReferenceStepDistance()`, strictly closed M1 bar `g_ref_step_atr * inp_reference_atr_multiplier`) quantized to symbol tick digits via `rounded_d = NormalizeDouble(pre_entry_raw_d, _Digits)` (matching `RX_Features.ATRDistance` and `FAM_R33.RoundedD` with **`max|RoundedD - ATRDistance| = 0.000000`** across all `2,152` setups in `New6`).
- **Pre-`OrderSend` Reference Price:** Reads current pre-order market tick via `SymbolInfoTick(_Symbol, tk)` strictly BEFORE `OpenReferenceTrade` / `OrderSend`:
  ```mql5
  const double ref_px = (bullish ? tk.ask : tk.bid);
  const double dbps   = 10000.0 * rounded_d / ref_px;
  ```
- **Empirical Verification (`New6`, `2,152` opened setups):** `D_bps` computed from pre-OrderSend `Ask`/`Bid` vs post-fill `FillPrice` produced **`0` threshold flips at `22.0 bps` across 12.6 years** (`max |Δ| = 0.000125 bps`).

---

## 3. Warmup & Invalid-Data Transparency Policy (Deterministic, Zero Silent Fallback)

All 5 Stage 4 `.set` files enforce **`inp_p5_invalid_policy = 0` (`P5_INVALID_REJECT`, Fail-Closed)**.

| Condition | Exact Logged Reason Code (`S4_*_Reason` & `RejectReason`) | Decision under `P5_INVALID_REJECT` | Logged in CSV? |
|---|---|---|---|
| `g_tf[M15].handle_adx == INVALID_HANDLE` | `INVALID_M15_ADX_HANDLE` (plus `OnInit` returns `INIT_FAILED` if M15 required) | `REJECT_INVALID` | Yes |
| `Bars(M15) <= 1 + 14` (`<= 15` bars) | `INVALID_M15_ADX_WARMUP_HISTORY` | `REJECT_INVALID` | Yes |
| `BarsCalculated(h15) <= 15` | `INVALID_M15_ADX_NOT_CALCULATED` | `REJECT_INVALID` | Yes |
| M15 forming bar / lookahead guard triggered | `INVALID_M15_LOOKAHEAD_GUARD` / `INVALID_M15_BAR_SHIFTED` | `REJECT_INVALID` | Yes |
| M15 `CopyBuffer` failure / `EMPTY_VALUE` / `NaN` / outside `[0,100]` | `INVALID_M15_ADX_COPY_FAILED` / `EMPTY_OR_NAN` / `OUT_OF_RANGE` | `REJECT_INVALID` | Yes |
| `Bars(M30) <= 6 + 14` (`<= 20` bars) | `INVALID_M30_ADX_WARMUP_HISTORY` | `REJECT_INVALID` | Yes |
| `BarsCalculated(h30) <= 20` | `INVALID_M30_ADX_NOT_CALCULATED` | `REJECT_INVALID` | Yes |
| M30 lookahead guard / bar shift / empty / out of `[0,100]` | `INVALID_M30_LOOKAHEAD_GUARD` / `BAR_SHIFTED` / `EMPTY_OR_NAN` / `OUT_OF_RANGE` | `REJECT_INVALID` | Yes |
| Invalid `r33.d` / `SymbolInfoTick` fail / non-positive `Ask`/`Bid` | `INVALID_D_STEP_DISTANCE` / `INVALID_DBPS_TICK` / `INVALID_DBPS_REF_PRICE` | `REJECT_INVALID` | Yes |

### Crucial Build-Isolation Guarantee & Warmup Nuance
1. **Strict Build Isolation:** `P5_EvalStage4Rule(req_m15, req_m30, req_dbps, ...)` ONLY checks validity of features required by the active build:
   - `R0_CONTROL` (`mode=1`) requires **ONLY `RSI_M5`** — an invalid Stage 4 feature NEVER alters `R0_CONTROL`'s trading decisions.
   - `R2_M14_NO_DBPS` (`mode=7`) does NOT reject if `D_bps` is invalid.
   - `R3_S01` (`mode=8`) does NOT reject if `M30_ADXSlope5` is invalid.
   - `R4_M15_ADX_ONLY` (`mode=9`) does NOT reject if `M30_ADXSlope5` or `D_bps` is invalid.
2. **Warmup Nuance vs. Historical `New6` `RX_Features` (`2014.01.03–2014.01.07`):**
   - In historical `New6`, `RX_CaptureStep1Snapshot` copied all indicators at once using `MIN_BUFFER_DEPTH = 100` bars, which caused `3` early Jan 2014 setups (`B1_S0001..S0003`) to show `M30_ADXSlope5 = NaN` (and `B1_S0001` to show `M15_ADX = NaN`) even though `iADX(14)` already had valid values (`R34B` confirmed `M15_ADX = 25.78` and `M30_ADX = 14.03` on `B1_S0001`!).
   - Because `P5_ComputeStage4M15Adx` and `P5_ComputeStage4M30AdxSlope5` read `iADX(14)` directly via `CopyBuffer` (matching `P5_ComputeRsiM5`'s exact warmup depth: `> 15` M15 bars and `> 20` M30 bars), in MT5 Strategy Tester those first 1–3 signals in Jan 2014 will either be evaluated with valid pre-loaded history (`2013` history pre-loaded by MT5) or deterministically logged as `INVALID_M30_ADX_WARMUP_HISTORY` if no pre-2014 history exists. Either way, `S4_M15_Valid`, `S4_M30_Valid`, and `S4_*_Reason` expose the exact runtime state in the CSV with zero ambiguity.

---

## 4. Complete Raw-Signal Logging Guarantee (71 Columns)

Every single raw divergence signal entering `ReferenceHandleSignal` writes exactly **1 row** to `Phase5_SignalGate_<RunID>.csv` (`FILE_COMMON`) across ALL outcomes (`ALLOW` → `OPENED` / `EXECUTION_FAILED`, `REJECT_FILTER`, `REJECT_INVALID`, `BYPASSED` for `DIRECTION` / `SESSION` / `CONCURRENCY` / `R33`), containing:
- All **45 original Phase 5.4 columns** (`SignalID` .. `SpreadPoints`).
- All **26 Stage 4 columns** (`S4_M15_Valid`, `S4_M15_Reason`, `S4_M15_BarTime`, `S4_M15_ADX`, `S4_M15_DIPlus`, `S4_M15_DIMinus`, `S4_M15_DIAligned`, `S4_M15_ADX_AgainstOnly`, `S4_M30_Valid`, `S4_M30_Reason`, `S4_M30_BarTime1`, `S4_M30_BarTime6`, `S4_M30_ADX_S1`, `S4_M30_ADX_S6`, `S4_M30_ADXSlope5`, `S4_DBps_Valid`, `S4_DBps_Reason`, `S4_PreEntry_RawD`, `S4_PreEntry_RoundedD`, `S4_PreEntry_RefPrice`, `S4_PreEntry_D_bps`, `S4_WouldPass_R0`, `S4_WouldPass_R1`, `S4_WouldPass_R2`, `S4_WouldPass_R3`, `S4_WouldPass_R4`).
- The 10-counter reconciliation in `P5_Deinit()` (`RawSignals == DirectionBlocked + SessionBlocked + ConcurrencyBlocked + R33Rejected + FilterRejected + InvalidRejected + GateAllowed`, and `RowsWritten + WriteErrors == RawSignals`) verifies zero dropped rows on every MT5 run.
