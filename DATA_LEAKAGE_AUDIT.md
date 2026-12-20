# FAM v9.243 — Independent Data Leakage, Causality & Research Integrity Audit (`Phase 2.3.1`)

**Scope:** Complete source-code and artifact-level causality audit of `deliverables/FAM_v9_243_phase_2_3_1_research_integrity.mq5` (`FAM_CONTRACT_PHASE = "2.3.1"`), `scripts/verify_dataset_contract.py`, `scripts/compare_backtest_runs.py`, and real MT5 backtest runs (`origin/main` `Files/` v2.2 and `Files2/Files/` v2.1.2).

---

## 1. Executive Verdict

| Audit Dimension | Phase 2.3 Status | Phase 2.3.1 Hardened Status | Machine-Enforced? |
|---|---|---|---|
| **1. First-Touch Label Purity (`HitTP1..5`, `HitEMA200`)** | **DEFECT FOUND:** `HandleExternalClose()` / `RX_FinalizeSetup()` inferred `HitTP1..3` from `max_step_reached` on broker TP close (`st_tp==1 -> hit_tp1`), missing `TP4`/`TP5`, missing `EMA200` real-time tick touches, missing touch prices, and overwriting unknown close times with `TimeCurrent()`. | **FIXED:** Independent tick-by-tick directional first-touch (`RX_TrackTargetTouchesOnTick` using `Bid` for BUY / `Ask` for SELL) tracks `TP1..TP5` and `EMA200` separately from `MaxStep`, stores exact `<T>Time` & `<T>TouchPrice`, preserves chronological `EventPath` starting with `STEP1_OPEN`, and never fabricates close times (`CloseReasonStatus="UNKNOWN"`, `allow_unknown_time=true`). | **YES** (`test_68`) |
| **2. Multi-Horizon Completeness & Gap Contamination** | **DEFECT FOUND:** Only 7 horizons (`10m` missing); bar-count indexing (`+240` bars) silently crossed 48-hour weekend closures & data gaps while marking `Complete_*=1`. | **FIXED:** All **8 horizons** `{5m, 10m, 15m, 30m, 60m, 120m, 180m, 240m}` + `BarsObserved_*`, `ElapsedSec_*`, `MaxGapSec_*`, `GapContaminated_*`. Any inter-bar gap `> 900s` (15m) marks `GapContaminated_<H>=1`, `Complete_<H>=0`, empty excursion labels, `IsCensored=1`, `CensorReason="MARKET_GAP_CONTAMINATED"`, and releases active slots via `mh_resolved[]`. | **YES** (`test_69`) |
| **3. Bid/Ask & Spread Honesty** | **DEFECT FOUND:** `DS-04` always declared `PriceSource="BID_OHLC"` while silently reconstructing Ask via `Bid + bar.spread * _Point` without flagging approximation or capturing real OnTick Bid/Ask OHLC. | **FIXED:** `ME_TickOHLCUpdate()` captures true per-M1-bar intra-bar `Bid` & `Ask` OHLC on every tick (`PriceSource="ONTICK_BID_ASK_OHLC"`, `SpreadApproximation=0`). Any bar falling back to `Bid + bar.spread * _Point` is explicitly flagged (`SpreadApproximation=1`, `SpreadApproxBarCount>0`, `PriceSource="BAR_BID_OHLC_PLUS_SPREAD_APPROX"` or `"MIXED_ONTICK_AND_APPROX"`). Bare `"BID_OHLC"` is rejected. | **YES** (`test_70`) |
| **4. Temporal Causality & Zero Lookahead (5 Timestamps)** | **PARTIAL:** Features used shift-1 closed bars, but `DS-04` did not separately expose or machine-verify all 5 causal timestamps. | **FIXED:** Explicitly records and enforces **`P3Time <= ConfirmationTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime`** with strict empty-string non-fabrication (`SignalTimestamp=""` if no signal; `ExecutionFillTime=""` if not executed). | **YES** (`test_71`) |
| **5. Divergence Coverage & Gate Reasons** | **PARTIAL:** Winner-only logging per `(scale, direction, bar)` hid whether alternative combos existed on the same pivot. | **FIXED:** `ValidComboCountOnPivot`, `CandidateRankOnPivot`, and `RunnerUpQualityScore` added to both `DS-02` (`59` cols) and `DS-04` (`446` cols); non-executed rows strictly require deterministic non-empty `RejectionReason`; partial step fills log `STEP2..5_PARTIAL_FILL`. | **YES** (`test_72`) |
| **6. Comparator & Validator Rigor** | **DEFECT FOUND:** Cross-phase comparator skipped `DS-05c` entirely; `test_48` skipped when `FAM_Runs/` moved to `Files/` on `origin/main`. | **FIXED:** Comparator NEVER skips `DS-05c` — `_compare_ds05c_shared_trading_events()` strictly checks every shared trading event's order/SetupID/Step/Time/Price/PositionID + `per_setup_trade_sha256` on `DS-05b`; `test_48` runs live on BOTH real `origin/main` runs (`0` skipped tests across all `74` tests!). | **YES** (`test_48`, `test_73`) |
| **7. Profiler & O(1) Scalability** | **DEFECT FOUND:** `FAM_PF_FN_COUNT` was hardcoded to `17` while `37` enums existed — 20 profiler timers were silent no-ops! Also linear `RX_FindSetupSlot()` scan on every tick. | **FIXED:** `FAM_PF_FN_COUNT = 45` matching all `45` enum IDs (`76` total `PERF_AUDIT_V3_1` rows: `45 FN + 6 OP + 25 COUNTER`); added O(1) `g_rx_setup_slot_map[]` lookup for tick-hot RX tracking. | **YES** (`test_74`) |

---

## 2. Five-Timestamp Causality Proof (Zero Lookahead Audit)

Every divergence candidate follows a strictly causal, forward-only timeline on M1 bars:

1. **`P3Time`** — Bar open timestamp of the third pivot candle (`P3`) forming the triple divergence pattern. Always `<= ConfirmationTime` because fractal/swing pivot confirmation requires right-hand confirmation bars after `P3`.
2. **`ConfirmationTime`** — Open timestamp of the closed M1 bar `T0` (`shift = 1`) upon whose close the pivot `P3` becomes causally confirmed without any future bars (`CopyRates(..., 1, ...)`).
3. **`DetectorEvaluationTime`** — Server timestamp when `ReferenceResearchProcessClosedBar()` evaluates closed bar `T0` (`>= ConfirmationTime`, typically opening tick of bar `T0 + 1`). All 254 V2 MTF context features (`M1..W1`) and all 8 M1 Gann As-Of features are computed exclusively from **closed bars with `shift >= 1`** at or before `DetectorEvaluationTime`.
4. **`SignalTimestamp`** — Timestamp when the strategy's signal pipeline accepts the candidate and emits a formal `DS-03` (`GannSignal`) signal (`>= ConfirmationTime`). Strictly `""` if the candidate did not trigger a signal.
5. **`ExecutionFillTime`** — Exact broker execution fill timestamp of the Step-1 entry order (`>= SignalTimestamp`). Strictly `""` if `WasExecuted == 0` (zero fabrication).

**Multi-Timeframe Lookahead Audit (`M1, M5, M15, M30, H1, H4, D1, W1`):**
- All indicator copies in `ME_EnsureBarCache()` and `ME_CaptureGannM1AsOf()` use `shift >= 1` (the most recently **closed** higher-timeframe bar prior to `DetectorEvaluationTime`). Current forming bar (`shift = 0`) values are never used for historical indicator snapshots.
- Forward excursion horizons (`5m .. 240m`) strictly evaluate ONLY bars with `closed_bar_open_time > T0_bar_open_time` (`bar_close_time > T0_close_time`). No information from bar `T0` or earlier leaks into forward MFE/MAE/Return labels, and no information from bars `> T0` leaks into any T0 feature column.

---

## 3. Bid/Ask Asymmetry & Spread Approximation Audit

- **Entry Reference:**
  - `BUY` (`ASK_ENTRY_BID_EXIT`): enters at `RefEntryAsk`, exits/evaluates forward path against future **Bid** OHLC.
  - `SELL` (`BID_ENTRY_ASK_EXIT`): enters at `RefEntryBid`, exits/evaluates forward path against future **Ask** OHLC.
- **OnTick Bid/Ask Capture (`ME_TickOHLCUpdate`):**
  - Captures real intra-bar `Bid` High/Low/Close and `Ask` High/Low/Close directly from `SymbolInfoTick()` on every tick in both Live and MT5 Strategy Tester ("Every tick" / "Every tick based on real ticks").
  - Records `tick_variable_spread_observed` in `manifest["me_stream_metrics"]` so researchers immediately know whether the MT5 Tester tick source carried realistic variable spreads (`TESTER_TICKS_VARIABLE_SPREAD`) or fixed/synthetic spreads (`TESTER_TICKS_CONST_OR_4PT_SPREAD`).
- **Explicit Approximation Flagging (Never Silent):**
  - If any future bar in a candidate's horizon lacks tick capture (e.g., OHLC-bar-only tester mode), Ask prices are reconstructed via `Bid + bar.spread * _Point`, `SpreadApproximation` flips to `1`, `SpreadApproxBarCount` increments, and `PriceSource` becomes `MIXED_ONTICK_AND_APPROX` or `BAR_BID_OHLC_PLUS_SPREAD_APPROX`.
  - Downstream ML pipelines can cleanly filter `SpreadApproximation == 0` for pure tick-exact research without ever being misled by an unflagged bar-spread approximation.

---

## 4. Weekend / Holiday / Missing-Bar Gap Contamination Audit

- Counting `240` M1 bars across a Friday 21:00 UTC → Sunday 22:00 UTC market close turns a nominal "4-hour" horizon into a **52-hour weekend gap horizon** with discontinuous opening jumps!
- Phase 2.3.1 tracks per-horizon `BarsObserved_<H>`, wall-clock `ElapsedSec_<H>`, and `MaxGapSec_<H>`.
- Whenever `MaxGapSec_<H> > 900` seconds (15 minutes) OR `ElapsedSec_<H> > H*60 + 900`, the horizon is flagged **`GapContaminated_<H> = 1`**, forced to **`Complete_<H> = 0`** with **empty (`""`) excursion labels**, and censored (`IsCensored = 1`, `CensorReason = "MARKET_GAP_CONTAMINATED"`).
- Shorter clean horizons prior to the gap (e.g. `5m`, `10m`, `15m` before Friday close) remain valid (`Complete_<H> = 1`, `GapContaminated_<H> = 0`), while every post-gap horizon is cleanly excluded from ML target training without stalling slot memory.

---

## 5. Trading Strategy Zero-Drift Guarantee

- All 260 EA `input` declarations (`219` parameter inputs + `41` input groups) are **100% byte-identical** to `7adff72` and Phase 2.2 (`53c6b38`).
- Core trading functions (`ProcessSignal`, `OpenStepOrder`, `ExecuteMartingaleStep`, `ManagePositions`, `CloseAllPositions`, `CalculateLotSize`) are **100% untouched**.
- `Bot/` is **100% untouched**.
- Real MT5 A/B equivalence between `origin/main` `v2.1.2` and `v2.2` passed **100% EQUIVALENT** across all 13 datasets (`19,269` DivergenceCandidates, `504` GannSignal, `70` setups, `128` positions, `200` RX events, `-458.80` USD PnL, `0` diffs), and `compare_backtest_runs.py` now strictly verifies every shared trading event in `DS-05c` + `per_setup_trade_sha256` in `DS-05b` for your upcoming Phase 2.3.1 MT5 backtest run.
