# FAM v9.243 — MarketEdge V3.3 Data Dictionary & Causality Specification (`DS-04` + `DS-10`)

**Schema Version:** `V924_MARKET_EDGE_SCHEMA_V3_3` (`FAM_CONTRACT_PHASE = "2.3.3"`)  
**Dataset IDs:** `DS-04` (`MarketEdge`, **451 columns**) & **`DS-10`** (`TradingDivergenceSignals`, **54 columns**)  
**Filename Pattern (`DS-04`):** `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_<SYMBOL>.csv`  
**CSV Dialect (`DS-04`):** UTF-8 with BOM (`EF BB BF`), Excel `sep=,` preamble on line 1, `,` delimiter, `CRLF` (`\r\n`) line endings, **451 columns** (`49` base + `254` V2 MTF context + `143` V3.1 extension + `1` V3.2 `ConfirmationAvailableTime` + `4` V3.3 exact-pattern linkage columns: `TradingPatternID`, `RecordSource`, `NearestCandidateID`, `MatchType`).  
**Filename Pattern (`DS-10`):** `FAM_<SYMBOL>_<TF>_<RunId>_TradingDivergenceSignals.csv` (`;` delimiter, UTF-8, `CRLF`, **54 columns**, 100% of trading-engine divergence signals — executed + rejected).  
*(Backward compatible: `scripts/verify_dataset_contract.py` supports `V3_3` [451 cols, Phase 2.3.3], `V3_2` [447 cols, Phase 2.3.2], `V3_1` [446 cols, Phase 2.3.1], `V3` [396 cols, Phase 2.3], Phase 2.2, and Phase 2.1.2 runs automatically — from either an unzipped run folder or a byte-preserving `.zip` archive.)*

---

## 1. Population Scope & Decoupling From `inp_div_research_export`

- **Every confirmed divergence candidate** detected on a closed M1 bar (Regular & Hidden, BUY & SELL, all 4 scales: `Major`, `Medium`, `Minor`, `SubMinor`) is registered into the MarketEdge V3.2 collector whenever `inp_enable_market_edge_collector = true` (default `true`).
- **Decoupled from `inp_div_research_export`:** Even if `inp_div_research_export = false` (or `inp_fast_backtest_mode = true`), `ReferenceResearchProcessClosedBar()` still invokes `ReferenceResearchRegisterMarketEdge()` so `DS-04` captures the complete unfiltered candidate population. When `inp_div_research_export = true`, `DS-04` achieves an **exact 1:1 `CandidateID` bijection** with `DS-02` (`DivergenceCandidates`).
- **Pivot Combo Coverage Disclosure (`ValidComboCountOnPivot`, `CandidateRankOnPivot`, `RunnerUpQualityScore`):** Because the legacy strategy engine selects the highest-scoring valid triple-divergence combination per `(pivot_scale, direction, bar)`, both `DS-02` (`59` cols) and `DS-04` (`447` cols) explicitly report how many valid combos existed on that pivot, the winner's rank (`1`), and the runner-up's quality score whenever `ValidComboCountOnPivot >= 2`.
- **Zero Strategy-Execution Side Effects:** MarketEdge runs strictly as an observational collector after closed-bar divergence confirmation; it never calls `OrderSend`, `PositionClose`, `PositionModify`, or modifies any indicator/setup decision.

---

## 2. Column Architecture (**451 Total Columns in `DS-04` V3.3**)

| Block | Column Range | Count | Source / Semantics |
|---|---|---:|---|
| **Block A — Base Core (`V1`)** | `1 .. 49` | 49 | Original `MarketSignalID`, `MarketSignalKey`, `Symbol`, `Timeframe`, `Direction`, `PriceSource`, T0 OHLC/ATR, legacy 12-bar horizon (`HorizonBars=12`, `CompletedFutureBars`, `HorizonComplete`, `FutureMFE/MAE[_ATR]`, `TargetHit`, `BarsToTarget`), gap diagnostics, `CensorReason`, `WasExecuted`, `ExecutedSetupID`, `ActualOutcomeJoinStatus`, `StrategyOutcomeComplete`, `StrategyStep4Plus`, `StrategyStopFlag`, `StrategyFinalPnL` |
| **Block B — MTF Causal Features (`V2`)** | `50 .. 303` | 254 | Shift-1 closed-bar MTF technical context (`M1, M5, M15, M30, H1, H4, D1, W1`: RSI, MACD, Stoch, EMA alignment, BB width, ATR ratios, candle geometry, session/volatility regime, `T0SpreadPoints/Price/ToATR`). Populated from a **bar-level T0+MTF cache** (`ME_EnsureBarCache`) computed **at most once per closed M1 bar**. |
| **Block C — V3.1 Cross-Dataset IDs** | `304 .. 308` | 5 | `CandidateID` *(strictly exact match or `""` on `TRADING_PATTERN_INDEPENDENT` rows!)*, `SignalID`, `SetupID`, `PositionID`, `RunID` |
| **Block D — V3.1 Candidate, Execution Reference & Causality** | `309 .. 332` | 24 | `PatternType`, `PivotScale`, `Pivot1..3Time`, `Pivot1..3Price`, `DivergenceScore`, `ReferencePriceType`, `RefEntryBid`, `RefEntryAsk`, `RefEntryPrice`, `SignalAccepted`, `RejectionReason`, **Timestamps 1,2,4,5,6** (`P3Time`, `ConfirmationTime`, `DetectorEvaluationTime`, `SignalTimestamp`, `ExecutionFillTime`), **Spread/Tick Honesty** (`SpreadApproximation`, `SpreadApproxBarCount`, `TickDataQuality`), **Pivot Coverage** (`ValidComboCountOnPivot`, `CandidateRankOnPivot`, `RunnerUpQualityScore`) |
| **Block E — V3.1 Causal M1 Gann As-Of Context** | `333 .. 340` | 8 | `GannM1Valid`, `GannM1PrimaryBull`, `GannM1Above1x1`, `GannM1SignedDist1x1ATR`, `GannM1Zone`, `GannM1SlopePricePerBar`, `GannM1AnchorAgeBars`, `GannM1Main1x1` |
| **Block F — V3.1 Multi-Horizon Excursion Grid (`8 × 13`)** | `341 .. 444` | 104 | **8 horizons** (`5m, 10m, 15m, 30m, 60m, 120m, 180m, 240m`) × **13 metrics** (`Complete_*`, `BarsObserved_*`, `ElapsedSec_*`, `MaxGapSec_*`, `GapContaminated_*`, `MFE_*`, `MAE_*`, `MFE_ATR_*`, `MAE_ATR_*`, `TimeToMFE_*`, `TimeToMAE_*`, `TouchOrder_1ATR_*`, `Return_*`) |
| **Block G — V3.1 Horizon Completion & Censoring** | `445 .. 446` | 2 | `MaxHorizonComplete`, `IsCensored` |
| **Block H — V3.2 Additive Causal Availability Tail** | `447` | **1** | **`ConfirmationAvailableTime`** (`ConfirmationTime + PeriodSeconds()`, exact bar-close availability timestamp completing the 6-timestamp causal chain without reordering any existing column!) |
| **Block I — V3.3 Exact Trading Pattern Linkage Tail** | `448 .. 451` | **4** | **`TradingPatternID`**, **`RecordSource`** (`RESEARCH_CANDIDATE`, `RESEARCH_AND_TRADING_EXACT`, `TRADING_PATTERN_INDEPENDENT`), **`NearestCandidateID`** *(diagnostic only — strictly `""` on `EXACT`!)*, **`MatchType`** (`EXACT`, `SAME_PIVOTS_DIFF_SCALE`, `SAME_P3_SAME_SCALE_DIFF_P1P2`, `SAME_P3_DIFF_SCALE_DIFF_P1P2`, `SAME_BAR_SAME_SCALE_DIFF_P3`, `SAME_BAR_OTHER`, `NO_RESEARCH_CANDIDATE_ON_BAR`). Eliminates non-exact fallback `CandidateID` fabrication permanently! |

---

## 3. Exact V3.2 Extension Column Definitions (**144 Extension Columns**)

### 3.1 Block C — Cross-Dataset Identity Keys (`5` Columns)

| Column | Type / Values | Rule |
|---|---|---|
| `CandidateID` | `CAND_<SYM>_<TF>_<ConfirmTS>_<BUY\|SELL>_<REG\|HID>_<MJ\|MM\|MN\|SM>_<P1>_<P2>_<P3>` | Non-empty, globally unique within a run; exact 1:1 match to `DS-02`. |
| `SignalID` | `SIG_<SYM>_<TF>_<SigTS>_<BUY\|SELL>_<P1>_<P2>_<P3>` or `""` | Populated ONLY when this candidate triggered a strategy signal (`DS-03`); strictly `""` otherwise. |
| `SetupID` | Integer string or `""` | Populated ONLY when `WasExecuted == 1`; **strictly `""` (never fabricated)** when `WasExecuted == 0`. |
| `PositionID` | Broker position ticket string or `""` | Step-1 broker position ticket when `WasExecuted == 1`; **strictly `""` (never fabricated)** when `WasExecuted == 0`. |
| `RunID` | Run folder ID string | Must equal `manifest.run_id`. |

### 3.2 Block D & Block H — Candidate Metadata, Directional Reference, **6-Timestamp Causality (P0)**, Bid/Ask Honesty & Pivot Coverage (`24 + 1` Columns)

| Column(s) | Semantics & Machine-Enforced Causality |
|---|---|
| `PatternType`, `PivotScale`, `Pivot1..3Time`, `Pivot1..3Price`, `DivergenceScore` | Exact closed-bar divergence facts known at `T0` (`shift=1`). `PatternType ∈ {REGULAR, HIDDEN}`; `PivotScale ∈ {MAJOR, MEDIUM, MINOR, SUBMINOR}`. |
| `ReferencePriceType`, `RefEntryBid`, `RefEntryAsk`, `RefEntryPrice` | **BUY:** `ASK_ENTRY_BID_EXIT`, `RefEntryPrice = RefEntryAsk`. **SELL:** `BID_ENTRY_ASK_EXIT`, `RefEntryPrice = RefEntryBid`. Always `RefEntryAsk >= RefEntryBid > 0`. |
| `SignalAccepted`, `RejectionReason` | `1` + `"ACCEPTED"` when executed. `0` + deterministic gate code (`GATE_DIRECTION_DISABLED`, `GATE_SESSION_FILTER`, `GATE_MAX_ACTIVE_SETUPS`, `GATE_ORDER_SEND_FAILED`, `HIDDEN_NOT_TRADED`, `NON_PRIMARY_CANDIDATE`, `SETUP_ACTIVE_BLOCKED`, `COOLDOWN_ACTIVE`, `LEGACY_ZONE_FAIL`, `GANN_FILTER_REJECT`, `SPREAD_LIMIT`, `NO_SIGNAL_TRIGGERED`, etc.) when non-executed. Never empty on non-executed rows. |
| **`P3Time`**, **`ConfirmationTime`**, **`ConfirmationAvailableTime`** *(col #447)*, **`DetectorEvaluationTime`**, **`SignalTimestamp`**, **`ExecutionFillTime`** | **6-Timestamp Causal Chain (`PHASE_2_3_2_STRICT`)** strictly verified per row with **zero `MathMax()` clamping**:<br>1. `P3Time <= ConfirmationTime` (bar open of `T0`)<br>2. `ConfirmationAvailableTime > ConfirmationTime` (`ConfirmationTime + PeriodSeconds()`, exact bar-close time of `T0`)<br>3. `DetectorEvaluationTime >= ConfirmationAvailableTime`<br>4. If `SignalID != ""`: **`SignalTimestamp >= DetectorEvaluationTime`** AND **`SignalTimestamp >= ConfirmationAvailableTime`** (populated via `signal_decision_time = TimeCurrent()` inside `ReferenceHandleSignal()` across ALL 5 signal paths — NEVER `bar.time`!); else strictly `""`<br>5. If `WasExecuted == 1`: `ExecutionFillTime >= SignalTimestamp`; else strictly `""` (never fabricated!). |
| **`PriceSource`** (Block A), **`SpreadApproximation`**, **`SpreadApproxBarCount`**, **`TickDataQuality`** | **Zero Silent Approximation Rule:** Bare `"BID_OHLC"` is **forbidden** in V3.1/V3.2. `PriceSource` MUST be one of:<br>• `ONTICK_BID_ASK_OHLC` (`SpreadApproximation=0`, `SpreadApproxBarCount=0` — every future M1 bar captured true intra-bar `Bid` AND `Ask` OHLC via `ME_TickOHLCUpdate()`)<br>• `MIXED_ONTICK_AND_APPROX` (`SpreadApproximation=1`, `SpreadApproxBarCount>0`)<br>• `BAR_BID_OHLC_PLUS_SPREAD_APPROX` (`SpreadApproximation=1`, `SpreadApproxBarCount>0` — bar fallback reconstructed Ask from `Bid + bar.spread * _Point`)<br>• `BID_OHLC_NO_FUTURE_BARS` (EOT candidate with 0 future bars).<br>`TickDataQuality ∈ {LIVE_TICKS, TESTER_TICKS_VARIABLE_SPREAD, TESTER_TICKS_CONST_OR_4PT_SPREAD, MIXED_TICKS_AND_APPROX, APPROX_BAR_SPREAD, UNKNOWN}`. |
| **`ValidComboCountOnPivot`**, **`CandidateRankOnPivot`**, **`RunnerUpQualityScore`** | `ValidComboCountOnPivot >= 1`, `CandidateRankOnPivot == 1`. If `ValidComboCountOnPivot >= 2`, `RunnerUpQualityScore` MUST be non-empty and `<= QualityScore`; if `== 1`, `RunnerUpQualityScore` MUST be `""`. |

### 3.3 Block E — Causal M1 Gann As-Of Context (`8` Columns)

Computed via `ME_CaptureGannM1AsOf()` inside the **bar-level cache** (`ME_EnsureBarCache()`) using strictly closed M1 bars `shift >= 1` (`CopyRates(..., 1, ...)` — **zero future bars**):
`GannM1Valid`, `GannM1PrimaryBull`, `GannM1Above1x1`, `GannM1SignedDist1x1ATR`, `GannM1Zone`, `GannM1SlopePricePerBar`, `GannM1AnchorAgeBars`, `GannM1Main1x1`.

### 3.4 Block F — Asymmetric 8-Horizon Forward Excursion Grid with Gap-Contamination Guard (`8 × 13 = 104` Columns)

**Horizons (`MARKET_EDGE_HORIZONS_MIN_V3_1`):** **`5m`, `10m`, `15m`, `30m`, `60m`, `120m`, `180m`, `240m`**.

**True OnTick Bid/Ask OHLC Valuation (`ME_TickOHLCUpdate()`):**
- On every tick (`OnTick`), `ME_TickOHLCUpdate()` tracks exact per-M1-bar `bid_high`, `bid_low`, `bid_close`, `ask_high`, `ask_low`, `ask_close`, and whether variable spread was observed.
- When a closed M1 bar finalizes (`ME_UpdateWithClosedBar`), if `ME_TickOHLCUpdate()` captured true tick Bid/Ask OHLC for that bar, those **exact Bid and Ask extremes** are used (`SpreadApproximation=0`). Only if a bar had no tick capture does the collector fall back to `Bid OHLC + bar.spread * _Point` and permanently mark `SpreadApproximation=1` and increment `SpreadApproxBarCount`.
- **BUY (`ASK_ENTRY_BID_EXIT`):** Entry = `RefEntryAsk`; exit valuation uses true bar **Bid** (`bid_high`, `bid_low`, `bid_close`).
- **SELL (`BID_ENTRY_ASK_EXIT`):** Entry = `RefEntryBid`; exit valuation uses true bar **Ask** (`ask_high`, `ask_low`, `ask_close`).

**Weekend / Market-Closure / Missing-Bar Gap Contamination Guard (`FAM_ME_MAX_CLEAN_GAP_SEC = 900` = 15 minutes):**
- If `MaxGapSec_<H> > 900` OR `ElapsedSec_<H> > H*60 + 900`, the horizon emits `GapContaminated_<H> = 1`, `Complete_<H> = 0`, strictly empty (`""`) excursion values, `IsCensored = 1`, and `CensorReason = "MARKET_GAP_CONTAMINATED"`.
- Clean complete horizons (`Complete_<H> == 1`) strictly satisfy `GapContaminated_<H> == 0`, `BarsObserved_<H> >= 1`, `ElapsedSec_<H> >= H * 60`, and `MaxGapSec_<H> <= 900`.

### 3.5 Block G — Horizon Completion & Zero-Leakage Censoring (`2` Columns)

| Column | Invariant Enforced by Verifier (`PHASE_2_3_2_STRICT`) |
|---|---|
| `MaxHorizonComplete` | `1` iff ALL 8 horizons (`5m .. 240m`) have `Complete_<H> == 1` and `GapContaminated_<H> == 0`; `0` otherwise. |
| `IsCensored` | `1` iff `MaxHorizonComplete == 0` (either `END_OF_TEST` or `MARKET_GAP_CONTAMINATED`); `0` iff `MaxHorizonComplete == 1`. Whenever `Complete_<H> == 0`, ALL 8 excursion metrics for `<H>` MUST be empty (`""`). |

---

## 4. Runtime Scalability, `O(1)` Memory & `PERF_AUDIT_V3_1` (`76` Rows)

- **Active Slot Pool (`O(1)` RAM):** Recycled active slots in `g_me_slots[]` bound peak RAM to ~1–3 MB across multi-year M1 backtests.
- **Zero-Allocation Streaming Buffer (`MEStream`):** 128 KB (`131,072` B) / 64-row UTF-8 byte buffer, persistent single file handle (`FileOpen=1`, `FileClose=1`), partial-write continuation, zero NUL bytes.
- **`PERF_AUDIT_V3_1` (`76` rows):** `45 FUNCTION` + `6 OP` + `25 COUNTER` (`9` DivStream + `16` ME/MEStream). All `45` enum IDs are strictly `< FAM_PF_FN_COUNT (45)`.
- **`manifest["me_stream_metrics"]`:** Reports `tick_ohlc_bars_captured`, `tick_ohlc_fallback_bars`, and `tick_variable_spread_observed`.
