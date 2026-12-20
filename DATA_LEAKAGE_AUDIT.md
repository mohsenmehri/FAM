# FAM v9.243 — Independent Data Leakage, Causality & Research Integrity Audit (`Phase 2.3.3`)

**Scope:** Complete source-code and artifact-level causality audit of `deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5` (`FAM_CONTRACT_PHASE = "2.3.3"`, `V924_MARKET_EDGE_SCHEMA_V3_3`), `scripts/verify_dataset_contract.py`, `scripts/compare_backtest_runs.py`, and real MT5 backtest runs (`origin/main@88654dd` Phase 2.3.2, `0eea828` Phase 2.2, and `Files2/Files/` Phase 2.1.2).

---

## 1. Executive Verdict

| Audit Dimension | Prior Status (`2.3.2` Real MT5 `88654dd`) | Phase 2.3.3 Hardened Status | Machine-Enforced? |
|---|---|---|---|
| **P0-1. `MEStream` Counter Invariant (`19268 / 19269`)** | **REAL-MT5 DEFECT FOUND (`88654dd`):** `MEStream_EnsureOpen()` reset `g_fam_st_me` after row #1 incremented `rows_attempted`, causing `rows_attempted=19268 != rows_written=19269`. | **FIXED AT ROOT CAUSE:** Removed `g_fam_st_me.Reset()` from `MEStream_EnsureOpen()`; `MEStream_AppendRecord()` strictly opens before incrementing `rows_attempted`. Verified for `0/1/2/64/65/19269`/FileOpen/PartialWrite. | **YES** (`test_81`, `test_84`, `test_85`) |
| **P0-2. Exact Trading Pattern Integrity (`DS-10` & `TRADING_PATTERN_INDEPENDENT`)** | **REAL-MT5 DEFECT FOUND (`88654dd`):** `ME_ResolvePrimaryCandidateOnBar()` fell back to rank 2–6 non-matching `DS-02` candidates on `29/84` trading signals (`24/70` executed setups; `18` with different pivots), fabricating cross-pattern `CandidateID` joins. | **FIXED AT ROOT CAUSE:** Removed `ME_ResolvePrimaryCandidateOnBar()`; `ME_ResolveCandidateMatchOnBar()` sets `CandidateID` **ONLY** on exact `(P1Time, P2Time, P3Time, ConfirmationTime, Side, PivotScale)` match (`MatchType="EXACT"`, else `CandidateID=""` + diagnostic `NearestCandidateID` & `MatchType`). Added mandatory **`DS-10 TradingDivergenceSignals`** (`54` cols) logging 100% of trading signals, plus **`TRADING_PATTERN_INDEPENDENT`** rows in `DS-04` (`451` cols). Verifier independently cross-checks geometry against `DS-02` and rejects both forged and missed exact matches (`MISSED_EXACT_MATCH_IN_DS02`). | **YES** (`test_80`, `test_82`, `test_85`) |
| **P0-3. 3-Definition First-Touch & `BrokerTPExecution*` (`SetupID=1` Fix)** | **REAL-MT5 DEFECT FOUND (`88654dd`):** Real `SetupID=1` (BUY, `TP1=1336.93`) closed via dynamic EMA200 broker TP at `1336.45` (`< TP1`), exposing conflation between entry-beyond-target, directional cross, step-activated touch, and broker TP execution. | **FIXED AT ROOT CAUSE:** Expanded `DS-05b` (`114` cols) cleanly separating `TP{k}_AlreadyBeyondTargetAtEntry`, `TP{k}_FirstDirectionalCrossAfterEntry`, `TP{k}_FirstTouchAfterStepActivation` (mirroring `HitTP{k}`), and `LastActiveTarget*` / `BrokerTPExecution*` (`LADDER_TP1..5`, `EMA200_DYNAMIC`, `NET_BE_DYNAMIC`). Verifier enforces directional touch-price inequalities (`BUY >= TPk`, `SELL <= TPk`). | **YES** (`test_80`, `test_83`, `test_85`) |
| **P1. CRLF Byte Preservation (`.gitattributes` + `.zip`)** | **REAL-MT5 DEFECT FOUND (`88654dd`):** Git text conversion rewrote CRLF -> LF on `15/17` run files, breaking `file_size_bytes`. | **FIXED:** `.gitattributes` protects `FAM_Runs/** -text`, `**/FAM_Runs/** -text`, `*.zip binary` (active on `arena/a9d26105-fam` until merged to `main`), AND both `verify_dataset_contract.py` & `compare_backtest_runs.py` natively verify `.zip` archives byte-for-byte with path-traversal protection. | **YES** (`test_80`, `test_84`) |
| **6-Timestamp Causality (`SignalTimestamp`), EMA200 `AtEntry` vs `Dynamic`, 8-Horizon Gap Guard, Bid/Ask Honesty, Honest Comparator, Zero Trading Changes** | Verified in Phase 2.3.1 & Phase 2.3.2 (`test_67`..`test_79`). | **100% PRESERVED & RE-VERIFIED** across all **`86/86`** automated tests (`0` skipped). | **YES** (`test_67`..`test_86`) |

---

## 2. Six-Timestamp Causality Proof (Zero Lookahead Audit — P0)

Every divergence candidate follows a strictly causal, forward-only timeline on M1 bars:

1. **`P3Time`** — Bar open timestamp of the third pivot candle (`P3`) forming the triple divergence pattern. Always `<= ConfirmationTime` because fractal/swing pivot confirmation requires right-hand confirmation bars after `P3`.
2. **`ConfirmationTime`** — Open timestamp of the closed M1 bar `T0` (`shift = 1`) upon whose close the pivot `P3` becomes causally confirmed (`CopyRates(..., 1, ...)`).
3. **`ConfirmationAvailableTime`** *(NEW in V3.2, `DS-04` col #447)* — Exact causal availability timestamp when bar `T0` finishes closing (`ConfirmationTime + PeriodSeconds()`, i.e. `T0 + 60s` on M1). Strictly `> ConfirmationTime`.
4. **`DetectorEvaluationTime`** — Server timestamp (`TimeCurrent()`) when `ReferenceResearchProcessClosedBar()` evaluates closed bar `T0` (`>= ConfirmationAvailableTime`). All 254 V2 MTF context features (`M1..W1`) and all 8 M1 Gann As-Of features are computed exclusively from **closed bars with `shift >= 1`** at or before `DetectorEvaluationTime`.
5. **`SignalTimestamp`** — Actual decision server timestamp (`signal_decision_time = TimeCurrent()`) inside `ReferenceHandleSignal()` when the strategy's signal pipeline evaluates and accepts/rejects the candidate (`>= DetectorEvaluationTime` and `>= ConfirmationAvailableTime`, NEVER `bar.time`!). Strictly `""` if the candidate did not enter the signal pipeline. Populated consistently across ALL 5 signal paths (executed + direction filter + session filter + setup/max-active gate + order send failure).
6. **`ExecutionFillTime`** — Exact broker execution fill timestamp of the Step-1 entry order (`>= SignalTimestamp`). Strictly `""` if `WasExecuted == 0` (zero fabrication).

**Hard Anti-Masking Guarantee:** Neither `ReferenceHandleSignal()` nor `ME_AnnotateBarSignal()` ever applies `MathMax()` clamping to hide a broken timestamp, nor falls back to `bar_time`. If a real bug ever emitted `SignalTimestamp = ConfirmationTime` (even 1 minute before `DetectorEvaluationTime`), `scripts/verify_dataset_contract.py` immediately fails with `ME_SIGNAL_BEFORE_DETECTOR_EVAL` and `ME_SIGNAL_BEFORE_CONFIRM_AVAIL` (`test_76`).

**Multi-Timeframe Lookahead Audit (`M1, M5, M15, M30, H1, H4, D1, W1`):**
- All indicator copies in `ME_EnsureBarCache()` and `ME_CaptureGannM1AsOf()` use `shift >= 1` (the most recently **closed** higher-timeframe bar prior to `DetectorEvaluationTime`). Current forming bar (`shift = 0`) values are never used for historical indicator snapshots.
- Forward excursion horizons (`5m .. 240m`) strictly evaluate ONLY bars with `closed_bar_open_time > T0_bar_open_time` (`bar_close_time > T0_close_time`).

---

## 3. EMA200 Target Label Separation Audit (P1)

Two fundamentally distinct economic quantities were previously conflated into `HitEMA200`:

| Concept | V3.2 Columns (`DS-05b` cols #49..56) | Lifecycle Event (`DS-05c`) | Exact Causal Definition |
|---|---|---|---|
| **Static Entry EMA200 First-Touch** | `HitEMA200AtEntry`, `EMA200AtEntryTouchTime`, `EMA200AtEntryTouchPrice`, `EMA200AtEntryTouchSource` | `EMA200_ENTRY_TOUCH` | Tracked on every tick via `RX_TrackTargetTouchesOnTick()` **ONLY** when `CounterEMA200 == 1` (`EMA200AtEntry > Step1Entry` for BUY; `EMA200AtEntry < Step1Entry` for SELL), testing live directional exit price (`Bid` for BUY / `Ask` for SELL) against the frozen `EMA200AtEntry` snapshot. When `CounterEMA200 == 0` (already on the favorable side of EMA200 at entry), `HitEMA200AtEntry` MUST stay `0` — verified via SQLite cross-join `DS-05a ↔ DS-05b` (`EMA200_FALSE_FIRST_TOUCH_AT_ENTRY`). |
| **Live Dynamic EMA200 Strategy Exit Target** | `HitEMA200DynamicTarget`, `EMA200DynamicTouchTime`, `EMA200DynamicTouchPrice`, `EMA200DynamicTouchSource` *(+ backward-compatible `HitEMA200`, `EMA200Time`, `EMA200TouchPrice` strictly mirroring `DynamicTarget`)* | `EMA200_DYNAMIC_TOUCH` | Recorded in `ManageReferenceSetup()` (EA-side dynamic EMA200 exit) AND `RX_CheckCloseDealTouches()` (broker-TP close when `RX_ObserveActiveTarget()` observed active dynamic EMA200 TP on `Step <= 2`), preserving the exact dynamic target exit timestamp, price, and directional source (`EMA200DynamicTarget_BID/ASK` or `EMA200DynamicTarget_BROKER_TP_BID/ASK`). Completely independent of `HitEMA200AtEntry`! |

---

## 4. Bid/Ask Asymmetry & Weekend/Gap Contamination Audit (Preserved from 2.3.1)

- **Directional Reference:** `BUY` (`ASK_ENTRY_BID_EXIT`) enters at `RefEntryAsk` and evaluates forward path against true tick **Bid** OHLC; `SELL` (`BID_ENTRY_ASK_EXIT`) enters at `RefEntryBid` and evaluates forward path against true tick **Ask** OHLC.
- **Explicit Approximation Flagging:** `ME_TickOHLCUpdate()` captures real intra-bar Bid & Ask OHLC (`PriceSource="ONTICK_BID_ASK_OHLC"`, `SpreadApproximation=0`). Any bar falling back to `Bid + bar.spread * _Point` permanently sets `SpreadApproximation=1`, `SpreadApproxBarCount>0`, and explicit `PriceSource` (`MIXED_ONTICK_AND_APPROX` or `BAR_BID_OHLC_PLUS_SPREAD_APPROX`). Bare `"BID_OHLC"` is strictly rejected.
- **8-Horizon Gap Contamination Guard (`FAM_ME_MAX_CLEAN_GAP_SEC = 900s`):** Across `{5m, 10m, 15m, 30m, 60m, 120m, 180m, 240m}`, any inter-bar gap `> 900s` forces `GapContaminated_<H>=1`, `Complete_<H>=0`, empty excursion labels, `IsCensored=1`, and `CensorReason="MARKET_GAP_CONTAMINATED"`.

---

## 5. Mechanically Verified Zero-Trading-Logic-Change Audit (P3)

*Correction to prior Phase 2.3.1 report:* Five function names listed in the previous Phase 2.3.1 report (`ProcessSignal`, `OpenStepOrder`, `ExecuteMartingaleStep`, `ManagePositions`, `CalculateLotSize`) do **not** exist as function definitions in `7adff72` or `2.3.2` (`ManagePositions` appears solely as a historical string-literal source tag inside `RX_RecordStepOpen` at `L16139`). Only `CloseAllPositions` exists (and is 100% byte-identical).

Mechanical AST/brace-level function comparison between reconstructed base **`7adff72`** (`SHA256=8cad559d...`, `1,187` functions) and **`deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5`** (`SHA256=404395df...`) proves:
- **All `260` EA `input` lines (`219` parameter inputs + `41` input groups):** **100% byte-identical** to `7adff72`, Phase 2.2 (`53c6b38`), Phase 2.3.1 (`e450545`), and Phase 2.3.2 (`a8a3b438`).
- **23 real core trading/order/risk/fill functions are 100% byte-identical to `7adff72`** (`test_85`):
  `ReferenceReadFilters`, `ReferenceFiltersOK`, `ReferenceFindPattern`, `ReferenceProcessPivot`, `ReferenceProcessNewBar`, `ReferenceNewSignal`, `ReferenceCanOpenNewSetup`, `ReferenceBuildLadder`, `ReferenceStepMultiplier`, `ReferenceStepLot`, `PlaceEntry`, `ReferencePlaceLimitEntry`, `ReferenceBasketAverage`, `ReferenceNetBreakEven`, `ReferenceRealCostBreakEven`, `ReferenceActiveTarget`, `ReferenceSetPositionTargets`, `ReferenceSetPendingTargets`, `CancelReferencePendingOrders`, `ApplyBrokerProtectionSLForSetup`, `CloseAllPositions`, `AccountStopCheck`, `OnTradeTransaction`.
- **12 trading/lifecycle functions contain strictly observational-only instrumentation diffs** (zero edits to any order/filter/lot/ladder/SL/TP/close condition): `ReferenceProcessClosedBar`, `ReferenceHandleSignal`, `OpenReferenceTrade`, `CreateSetupWithPrediction`, `ReferenceSyncFirstFill`, `ReferenceRecordLegFill`, `ManageReferenceSetup`, `CloseSetupWithReason`, `HandleExternalClose`, `OnInit`, `OnDeinit`, `OnTick` (complete per-function diff table in `PHASE_2_3_2_DELIVERY_REPORT.md`).
- **All remaining 52 modified functions** are purely observational/export/profiler/screenshot/file-I/O helpers (`ME_*`, `RX_*`, `ReferenceResearch*`, `Export*`, `FAMPerf*`, `SafeOpen*`, `Capture*Screenshot*`).
- **`Bot/` is 100% untouched** (`git diff HEAD -- Bot/` empty).
