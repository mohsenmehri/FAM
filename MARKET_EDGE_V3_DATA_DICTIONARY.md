# FAM v9.243 — MarketEdge V3 Data Dictionary & Causality Specification (`DS-04`)

**Schema Version:** `V924_MARKET_EDGE_SCHEMA_V3` (`FAM_CONTRACT_PHASE = "2.3"`)  
**Dataset ID:** `DS-04`  
**Filename Pattern:** `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_<SYMBOL>.csv`  
**CSV Dialect:** UTF-8 with BOM (`EF BB BF`), Excel `sep=,` preamble on line 1, `,` delimiter, `CRLF` (`\r\n`) line endings, **396 columns** (`49` base + `254` V2 MTF context + `93` V3 extension).

---

## 1. Population Scope & Decoupling From `inp_div_research_export`

- **Every confirmed divergence candidate** detected on a closed M1 bar (Regular & Hidden, BUY & SELL, all 4 scales: `Major`, `Medium`, `Minor`, `SubMinor`) is registered into the MarketEdge V3 collector whenever `inp_enable_market_edge_collector = true` (default `true`).
- **Decoupled from `inp_div_research_export`:** Even if `inp_div_research_export = false` (or `inp_fast_backtest_mode = true`), `ReferenceResearchProcessClosedBar()` still invokes `ReferenceResearchRegisterMarketEdge()` so `DS-04` captures the complete unfiltered candidate population. When `inp_div_research_export = true`, `DS-04` achieves an **exact 1:1 `CandidateID` bijection** with `DS-02` (`DivergenceCandidates`).
- **Zero Strategy-Execution Side Effects:** MarketEdge runs strictly as an observational collector after closed-bar divergence confirmation; it never calls `OrderSend`, `PositionClose`, `PositionModify`, or modifies any indicator/setup decision.

---

## 2. Column Architecture (**396 Total Columns**)

| Block | Column Range | Count | Source / Semantics |
|---|---|---:|---|
| **Block A — Base Core (`V1`)** | `1 .. 49` | 49 | Original `MarketSignalID`, `MarketSignalKey`, `Symbol`, `Timeframe`, `Direction`, `PriceSource`, T0 OHLC/ATR, legacy 12-bar horizon (`HorizonBars=12`, `CompletedFutureBars`, `HorizonComplete`, `FutureMFE/MAE[_ATR]`, `TargetHit`, `BarsToTarget`), gap diagnostics, `CensorReason`, `WasExecuted`, `ExecutedSetupID`, `ActualOutcomeJoinStatus`, `StrategyOutcomeComplete`, `StrategyStep4Plus`, `StrategyStopFlag`, `StrategyFinalPnL` |
| **Block B — MTF Causal Features (`V2`)** | `50 .. 303` | 254 | Shift-1 closed-bar MTF technical context (`M1, M5, M15, M30, H1, H4, D1, W1`: RSI, MACD, Stoch, EMA alignment, BB width, ATR ratios, candle geometry, session/volatility regime). Populated from a **bar-level T0+MTF cache** (`ME_EnsureBarCache`) computed **at most once per closed M1 bar** across all candidates on that bar. |
| **Block C — V3 Cross-Dataset IDs** | `304 .. 308` | 5 | `CandidateID`, `SignalID`, `SetupID`, `PositionID`, `RunID` |
| **Block D — V3 Candidate & Execution Reference** | `309 .. 323` | 15 | `PatternType`, `PivotScale`, `Pivot1Time`, `Pivot2Time`, `Pivot3Time`, `Pivot1Price`, `Pivot2Price`, `Pivot3Price`, `DivergenceScore`, `ReferencePriceType`, `RefEntryBid`, `RefEntryAsk`, `RefEntryPrice`, `SignalAccepted`, `RejectionReason` |
| **Block E — V3 Causal M1 Gann As-Of Context** | `324 .. 331` | 8 | `GannM1Valid`, `GannM1PrimaryBull`, `GannM1Above1x1`, `GannM1SignedDist1x1ATR`, `GannM1Zone`, `GannM1SlopePricePerBar`, `GannM1AnchorAgeBars`, `GannM1Main1x1` |
| **Block F — V3 Multi-Horizon Excursion Grid (`7 × 9`)** | `332 .. 394` | 63 | 7 horizons (`5m, 15m, 30m, 60m, 120m, 180m, 240m`) × 9 metrics (`Complete_*`, `MFE_*`, `MAE_*`, `MFE_ATR_*`, `MAE_ATR_*`, `TimeToMFE_*`, `TimeToMAE_*`, `TouchOrder_1ATR_*`, `Return_*`) |
| **Block G — V3 Horizon Completion & Censoring** | `395 .. 396` | 2 | `MaxHorizonComplete`, `IsCensored` |

---

## 3. Exact V3 Column Definitions (**93 New Columns**)

### 3.1 Block C — Cross-Dataset Identity Keys (`5` Columns)

| # | Column | Type / Values | Rule |
|---:|---|---|---|
| 304 | `CandidateID` | `CAND_<SYM>_<TF>_<ConfirmTS>_<BUY\|SELL>_<REG\|HID>_<MJ\|MM\|MN\|SM>_<P1>_<P2>_<P3>` | Non-empty, globally unique within a run; exact 1:1 match to `DS-02`. |
| 305 | `SignalID` | `SIG_<SYM>_<TF>_<SigTS>_<BUY\|SELL>_<P1>_<P2>_<P3>` or `""` | Populated ONLY when this candidate triggered a strategy signal (logged to `DS-03`); strictly `""` otherwise. |
| 306 | `SetupID` | Integer string or `""` | Populated ONLY when `WasExecuted == 1`; **strictly `""` (never fabricated)** when `WasExecuted == 0`. |
| 307 | `PositionID` | Broker position ticket string or `""` | Step-1 broker position ticket when `WasExecuted == 1`; **strictly `""` (never fabricated)** when `WasExecuted == 0`. |
| 308 | `RunID` | Run folder ID string | Must equal `manifest.run_id`. |

### 3.2 Block D — Candidate Metadata, Directional Reference Price & Rejection Reason (`15` Columns)

| # | Column | Semantics & Causality |
|---:|---|---|
| 309–317 | `PatternType`, `PivotScale`, `Pivot1..3Time`, `Pivot1..3Price`, `DivergenceScore` | Exact divergence metadata known strictly at closed bar `T0` (`shift=1`). `PatternType ∈ {REGULAR, HIDDEN}`; `PivotScale ∈ {MAJOR, MEDIUM, MINOR, SUBMINOR}`. |
| 318 | `ReferencePriceType` | **BUY:** strictly `ASK_ENTRY_BID_EXIT`. **SELL:** strictly `BID_ENTRY_ASK_EXIT`. |
| 319 | `RefEntryBid` | Exact market Bid quote observed causally at candidate registration time (`T0` close / bar open of `T0+1`). |
| 320 | `RefEntryAsk` | Exact market Ask quote observed causally at candidate registration time (`RefEntryAsk >= RefEntryBid`). |
| 321 | `RefEntryPrice` | Execution-side reference price: **`RefEntryAsk` for BUY**, **`RefEntryBid` for SELL**. |
| 322 | `SignalAccepted` | `1` if the strategy accepted the candidate and opened a setup (`WasExecuted == 1`), `0` otherwise. |
| 323 | `RejectionReason` | Strictly `"ACCEPTED"` when `SignalAccepted == 1`. Otherwise deterministic causal reason code from the strategy's own gate evaluation (e.g., `HIDDEN_NOT_TRADED`, `NON_PRIMARY_CANDIDATE`, `MAX_OPEN_SETUPS`, `COOLDOWN_ACTIVE`, `LEGACY_ZONE_FAIL`, `GANN_FILTER_REJECT`, `SPREAD_LIMIT`, `SESSION_FILTER`, `NO_SIGNAL_TRIGGERED`). |

### 3.3 Block E — Causal M1 Gann As-Of Context (`8` Columns)

Computed via `ME_CaptureGannM1AsOf()` inside the **bar-level cache** (`ME_EnsureBarCache()`) using strictly closed M1 bars `shift >= 1` (`CopyRates(..., 1, ...)` — **zero future bars**). Cached once per closed M1 bar so all candidates confirming on the same bar share the exact M1 Gann calculation (cost ~`186 µs` per candidate bar):

| # | Column | Meaning |
|---:|---|---|
| 324 | `GannM1Valid` | `1` if causal M1 Gann fan computed cleanly, `0` otherwise |
| 325 | `GannM1PrimaryBull` | `1` if primary M1 fan anchor direction is bullish, `0` if bearish |
| 326 | `GannM1Above1x1` | `1` if `T0Close >= GannM1Main1x1`, `0` otherwise |
| 327 | `GannM1SignedDist1x1ATR` | `(T0Close - GannM1Main1x1) / T0ATR` (8 decimal places; empty if invalid) |
| 328 | `GannM1Zone` | Categorical M1 fan zone relative to speed lines |
| 329 | `GannM1SlopePricePerBar` | Slope of the M1 1×1 ray in price units per M1 bar |
| 330 | `GannM1AnchorAgeBars` | Number of closed M1 bars elapsed since the M1 fan anchor pivot |
| 331 | `GannM1Main1x1` | Exact price level of the M1 1×1 ray evaluated at closed bar `T0` |

### 3.4 Block F — Asymmetric Multi-Horizon Forward Excursion Grid (`7 Horizons × 9 Metrics = 63` Columns)

Evaluated strictly causally as future closed M1 bars arrive (`bar_time > T0_time`), using **asymmetric execution prices** (MT5 historical M1 rates carry Bid OHLC plus per-bar `spread` in points):
- **BUY (`ASK_ENTRY_BID_EXIT`):**
  - Entry at `RefEntryPrice = RefEntryAsk`
  - Future exit valuation uses future closed bar **Bid** (`bar.high`, `bar.low`, `bar.close`):
    - Favorable excursion on bar `b`: `max(0, b.high - RefEntryAsk)`
    - Adverse excursion on bar `b`: `max(0, RefEntryAsk - b.low)`
    - Horizon close return: `b_end.close - RefEntryAsk`
- **SELL (`BID_ENTRY_ASK_EXIT`):**
  - Entry at `RefEntryPrice = RefEntryBid`
  - Future exit valuation uses future closed bar **Ask** (`bar.low + bar.spread * _Point`, `bar.high + bar.spread * _Point`, `bar.close + bar.spread * _Point`):
    - Favorable excursion on bar `b`: `max(0, RefEntryBid - (b.low + spread_px))`
    - Adverse excursion on bar `b`: `max(0, (b.high + spread_px) - RefEntryBid)`
    - Horizon close return: `RefEntryBid - (b_end.close + spread_px)`

**Horizons (`MARKET_EDGE_HORIZONS_MIN`):** `5m`, `15m`, `30m`, `60m`, `120m`, `180m`, `240m` (corresponding to elapsed closed M1 bar thresholds `[5, 15, 30, 60, 120, 180, 240]`).

For each horizon `H ∈ {5m, 15m, 30m, 60m, 120m, 180m, 240m}`:
1. `Complete_<H>`: `1` if all `H` future closed bars arrived prior to test end, `0` otherwise.
2. `MFE_<H>`, `MAE_<H>`: Non-negative maximum favorable / adverse excursion in price units over bars `1..H` (`""` if `Complete_<H> == 0`).
3. `MFE_ATR_<H>`, `MAE_ATR_<H>`: `MFE_<H> / T0ATR` and `MAE_<H> / T0ATR` (`""` if `Complete_<H> == 0` or `T0ATR <= 0`).
4. `TimeToMFE_<H>`, `TimeToMAE_<H>`: 1-based closed bar offset (`1..H`) where the horizon MFE/MAE high-water mark was first reached (`""` if `Complete_<H> == 0`).
5. `TouchOrder_1ATR_<H>`: First-touch ordering against `±1.0 × T0ATR` from `RefEntryPrice` ∈ `{FAV_FIRST, ADV_FIRST, BOTH_SAME_BAR, NONE}` (`""` if `Complete_<H> == 0`).
6. `Return_<H>`: Signed directional close-to-entry return at bar `H` (`""` if `Complete_<H> == 0`).

### 3.5 Block G — Horizon Completion & Zero-Leakage Censoring (`2` Columns)

| # | Column | Invariant Enforced by Verifier |
|---:|---|---|
| 395 | `MaxHorizonComplete` | `1` iff `Complete_240m == 1` (all 7 horizons complete); `0` otherwise. |
| 396 | `IsCensored` | `1` iff `MaxHorizonComplete == 0` (tail candidate active at `OnDeinit`); strictly `0` when `MaxHorizonComplete == 1`. Whenever `Complete_<H> == 0`, **ALL 8 numeric/categorical metrics for horizon `<H>` MUST be empty (`""`)** — zero partial-horizon leakage is permitted! When `IsCensored == 1`, `CensorReason` MUST be non-empty (e.g. `END_OF_TEST`). |

---

## 4. Runtime Scalability, `O(1)` Memory Architecture & `PERF_AUDIT_V3`

### 4.1 Bounded `O(1)` Slot Pool + Immediate Streaming Eviction (`MEStream`)
- Active candidates live in a recycled **free-list slot pool** (`g_me_slots[]`) only for at most **240 closed M1 bars** (~4 hours of market time).
- **Immediate emission & slot reclamation:** As soon as a candidate completes its 240th future bar (and, if executed, its setup outcome is finalized or attached), `MEStream_AppendRecord()` formats its 396-column CSV row into a pre-allocated **128 KB (`131,072` B) / 64-row** UTF-8 byte buffer (`FAM_ME_BUF_THRESHOLD_BYTES = 131072`, `FAM_ME_BUF_MAX_ROWS = 64`), and `ME_ReleaseSlot()` immediately recycles the slot!
- **Peak RAM Bound:** Because at most ~4 hours of M1 candidates are active simultaneously (typically `< 100` active slots even during peak volatility), active memory stays **strictly `O(1)` (~1–3 MB)** across 78-day, 1-year, and **12-year M1 backtests (~1M+ candidates)**, instead of growing linearly to > 4.8 GB.
- **Persistent Single Handle (`FileOpen=1` / `FileClose=1`):** `MEStream_EnsureOpen()` opens `DS-04` once lazily on first emitted row, writes BOM + `sep=,` + 396-column header, flushes via partial-write-safe `MEStream_WriteBytesAll()` with zero-NUL UTF-8 conversion, and drains remaining tail-censored rows in `OnDeinit()` strictly **before** `FAMPerfReport()` and `FAMRun_Finalize()`.

### 4.2 `PERF_AUDIT_V3` & `manifest["me_stream_metrics"]`

`PERF_AUDIT` V3 emits **68 rows**: `37 FUNCTION` (`26` V2 + `11` ME timers) + `6 OP` + `25 COUNTER` (`9` DivStream + `16` ME/MEStream counters):
- **11 new ME `FUNCTION` timers:** `ME_RegisterCandidate`, `ME_EnsureBarCache`, `ME_CaptureGannM1AsOf`, `ME_UpdateWithClosedBar`, `ME_AttachSetupFinalOutcome`, `ME_CensorActiveOnDeinit`, `MEStream_FormatRow`, `MEStream_StringToUTF8`, `MEStream_FileOpen`, `MEStream_FileWriteArray`, `MEStream_FileFlush`.
- **16 new ME/MEStream `COUNTER` rows** cross-verified 1:1 against `manifest["me_stream_metrics"]` and physical `DS-04` disk rows/bytes:
  `ME_CandidatesRegistered`, `ME_CandidatesCompleted`, `ME_CandidatesCensored`, `ME_CandidatesExecuted`, `ME_CandidatesRejected`, `ME_ActivePeak`, `ME_PeakMemoryBytes`, `MEStream_RowsGenerated`, `MEStream_RowsBuffered`, `MEStream_RowsSuccessfullyWritten`, `MEStream_RowsFailed`, `MEStream_BytesGenerated`, `MEStream_BytesWritten`, `MEStream_FlushCount`, `MEStream_PeakBufferUsageBytes`, `MEStream_MaxRowSizeBytes`.
