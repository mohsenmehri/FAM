# FAM v9.243 — Phase 2.3.2 Final Causality & Research Integrity Hotfix Delivery Report

**Branch:** `arena/a9d26105-fam`  
**Contract Phase:** `2.3.2` (`FAM_CONTRACT_PHASE = "2.3.2"`, `V924_MARKET_EDGE_SCHEMA_V3_2`)  
**Prior Base Commit (Phase 2.3.1):** `e45054589b7f7571eb61350a39c1c6dda593078a`  
**Sole Final Complete MQ5 Deliverable:** `deliverables/FAM_v9_243_phase_2_3_2_causality_hotfix.mq5`  
**Automated Verification Suite:** **`79 / 79` PASSED (`0` failed, `0` errors, `0` skipped — `20.54s`, peak Python heap `1.61 MB` on `168,075` rows)**

---

## 1. Executive Summary — All 4 Final Hotfix Priorities (`P0`, `P1`, `P2`, `P3`) Completed

Phase 2.3.2 closes the final 4 surgical causality, label-purity, comparator-honesty, and source-audit defects discovered during post-2.3.1 forensic review — **with zero trading logic modifications and zero EA `input` changes**:

| Priority | Defect Found in Phase 2.3.1 (`e450545`) | Exact Phase 2.3.2 Root-Cause Fix | Automated Proof |
|---|---|---|---|
| **P0 — `SignalTimestamp` Causality & 6-Timestamp Chain** | `ReferenceHandleSignal()` passed `bar.time` (bar *open*, 1 minute before bar close!) to `ME_AnnotateBarSignal()`, AND `ME_AnnotateBarSignal()` had a `bar_time` fallback, AND `verify_dataset_contract.py` only enforced `SignalTimestamp >= ConfirmationTime` — missing `SignalTimestamp < DetectorEvaluationTime`! | Captured actual `datetime signal_decision_time = TimeCurrent();` (falling back strictly to `bar.time + PeriodSeconds()` only if `TimeCurrent() <= 0`) at entry of `ReferenceHandleSignal()` and passed `signal_decision_time` across **ALL 5 signal paths** (executed + 4 rejected gates: `GATE_DIRECTION_DISABLED`, `GATE_SESSION_FILTER`, `GATE_MAX_ACTIVE_SETUPS`, `GATE_ORDER_SEND_FAILED`). Removed `bar_time` fallback in `ME_AnnotateBarSignal()`. Zero `MathMax()` timestamp clamping! Added additive tail column #447 `ConfirmationAvailableTime = bar.time + PeriodSeconds()` (`DS-04 = 447` cols). Verifier directly enforces **`P3Time <= ConfirmationTime < ConfirmationAvailableTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime`**. | `test_75` (valid run covering all 5 signal paths), `test_76` (rejects 1-minute `bar.time` leak + missing `ConfirmationAvailableTime` + `bar_time` inversion) |
| **P1 — Clean EMA200 Target Label Separation (`AtEntry` vs `DynamicTarget`)** | `RX_TrackTargetTouchesOnTick()` and `RX_FinalizeSetup()` conflated static `EMA200AtEntry` (frozen at Step-1 fill) with live dynamic `EMA200` exit targets (`ReferenceActiveTarget` / broker close), producing mixed definitions and risking false first-touch `HitEMA200=1` on non-counter-EMA200 setups. | Appended **8 additive tail columns** to `DS-05b` (`56` cols): **`HitEMA200AtEntry`** + `EMA200AtEntryTouchTime/TouchPrice/TouchSource` (tick-tracked ONLY when `CounterEMA200 == 1` against frozen `EMA200AtEntry`, emitting `EMA200_ENTRY_TOUCH`) and **`HitEMA200DynamicTarget`** + `EMA200DynamicTouchTime/TouchPrice/TouchSource` (recorded ONLY when live dynamic EMA200 exit fires in `RX_FinalizeSetup()` / `HandleExternalClose()`, emitting `EMA200_DYNAMIC_TOUCH`). Pinned legacy `HitEMA200`/`EMA200Time`/`EMA200TouchPrice` strictly to `AtEntry` (never overwritten by dynamic EMA200 exit!). Eliminated all legacy `"EMA200"` touch callers. Added SQLite cross-join guard (`EMA200_FALSE_FIRST_TOUCH_AT_ENTRY`) rejecting `HitEMA200AtEntry=1` when `DS-05a.CounterEMA200==0`. | `test_77` (positive split + 5 negative tests: false first-touch on `CounterEMA200=0`, legacy `"EMA200_TOUCH"` token, dynamic overwriting `HitEMA200`, missing touch price/source) |
| **P2 — Honest Cross-Phase Comparator (`NOT_COMPARABLE` & Strict Valid Exits)** | Cross-phase comparator overly relaxed `DS-05c` close events and could still claim `"100% EQUIVALENT"` even when fields were skipped or excluded across schema phases. | Upgraded `scripts/compare_backtest_runs.py` to per-field `DS-05c` close-event comparison: valid `EXIT_COMPLETED` rows with non-zero prices are **strictly checked 1:1 on `EventTime` AND `EventPrice`** (even `$0.01` or `1s` drift fails with `DIFF`), while ONLY genuinely absent/conflated v2.2 fields (missing `PositionID`, or v2.2 `EXTERNAL_CLOSE` with `0.00` price / detection-tick time) are explicitly recorded as **`NOT_COMPARABLE`** (`status = "MATCH_WITH_NOT_COMPARABLE"`). Added top-level `not_comparable_summary` (`has_not_comparable`, `total_not_comparable_fields`, `total_not_comparable_events`, `by_dataset`) and guaranteed the verdict & printed report **NEVER claim `"100%"`** when any `NOT_COMPARABLE` field exists. | `test_78` (exact `15` DS-05c + `44` DS-05b `NOT_COMPARABLE` counts, no `"100%"` in verdict/stdout, strict `$0.01` & `1s` valid `EXIT_COMPLETED` rejection, same-phase `2.3.2 vs 2.3.2` exact `"PASS (100% EQUIVALENT)"`) |
| **P3 — Real Source Function Audit & Correction to Prior 2.3.1 Report** | Prior `PHASE_2_3_1_DELIVERY_REPORT.md` (and `DATA_LEAKAGE_AUDIT.md`) inaccurately listed 5 non-existent function names (`ProcessSignal`, `OpenStepOrder`, `ExecuteMartingaleStep`, `ManagePositions`, `CalculateLotSize`) as "byte-identical trading functions". | Ran full mechanical function-by-function audit of reconstructed `7adff72` (`1,187` funcs) vs `2.3.2` (`1,261` funcs), explicitly documenting the correction below, verifying **23 real byte-identical core trading functions**, auditing all **12 observational-only modified trading/lifecycle functions**, and locking down the audit in `test_79`. | `test_79` (real AST/brace parser audit vs `7adff72`, P0/P1 source invariants, 3 bit-for-bit patch roundtrips, single `.mq5` check) |

---

## 2. Explicit Correction to Prior Phase 2.3.1 Report & Complete Mechanically Verified Function Audit (P3)

### 2.1 Correction to `PHASE_2_3_1_DELIVERY_REPORT.md`
Section 5 of `PHASE_2_3_1_DELIVERY_REPORT.md` stated:
> *Zero trading logic modifications (`ProcessSignal`, `OpenStepOrder`, `ExecuteMartingaleStep`, `ManagePositions`, `CloseAllPositions`, `CalculateLotSize` byte-identical)*

**Mechanically verified truth against `7adff72` (`8cad559d...`) and `2.3.2` (`000bb85b...`):**
- **`ProcessSignal`**: **Does NOT exist** in `7adff72` or `2.3.2`.
- **`OpenStepOrder`**: **Does NOT exist** in `7adff72` or `2.3.2`.
- **`ExecuteMartingaleStep`**: **Does NOT exist** in `7adff72` or `2.3.2`.
- **`ManagePositions`**: **Does NOT exist** as a function definition in `7adff72` or `2.3.2` (appears only as a legacy string-literal `Source` tag in `RX_RecordStepOpen` at `L16139`).
- **`CalculateLotSize`**: **Does NOT exist** in `7adff72` or `2.3.2`.
- **`CloseAllPositions`**: **EXISTS** (`7adff72:L45497-L45519` -> `2.3.2:L48609-L48631`) and IS **100% byte-identical**.

### 2.2 Complete Mechanically Audited Function Inventory (`7adff72` → `2.3.2`)
- **Total functions parsed:** `7adff72 = 1,187` | `2.3.2 = 1,261` | **Modified: `64`** | **Added: `77`** (all observational/streaming/profiler/MarketEdge/RX helpers) | **Removed: `3`** (legacy internal helpers `MEV2_Capture`, `ME_FindByKey`, `ME_ResolveStrategyOutcome`, replaced by bar-cached V3.2 slot pool).

#### A. Real Core Trading, Order, Ladder, Sizing, Target, SL & Risk Functions — **23 / 23 Byte-Identical to `7adff72`** (`test_79`)

| # | Real Function Name | `7adff72` Lines | `2.3.2` Lines | Diff Status |
|---:|---|---|---|---|
| 1 | `ReferenceReadFilters` | `L17262-L17272` | `L20250-L20260` | **BYTE-IDENTICAL** |
| 2 | `ReferenceFiltersOK` | `L17001-L17014` | `L19989-L20002` | **BYTE-IDENTICAL** |
| 3 | `ReferenceFindPattern` | `L16954-L16995` | `L19942-L19983` | **BYTE-IDENTICAL** |
| 4 | `ReferenceProcessPivot` | `L17015-L17029` | `L20003-L20017` | **BYTE-IDENTICAL** |
| 5 | `ReferenceProcessNewBar` | `L17622-L17645` | `L20660-L20683` | **BYTE-IDENTICAL** |
| 6 | `ReferenceNewSignal` | `L17030-L17037` | `L20018-L20025` | **BYTE-IDENTICAL** |
| 7 | `ReferenceCanOpenNewSetup` | `L17467-L17512` | `L20455-L20500` | **BYTE-IDENTICAL** |
| 8 | `ReferenceBuildLadder` | `L17062-L17084` | `L20050-L20072` | **BYTE-IDENTICAL** |
| 9 | `ReferenceStepMultiplier` | `L14668-L14680` | `L17128-L17140` | **BYTE-IDENTICAL** |
| 10 | `ReferenceStepLot` | `L20848-L20853` | `L23953-L23958` | **BYTE-IDENTICAL** |
| 11 | `PlaceEntry` | `L21086-L21151` | `L24191-L24256` | **BYTE-IDENTICAL** |
| 12 | `ReferencePlaceLimitEntry` | `L44765-L44852` | `L47871-L47958` | **BYTE-IDENTICAL** |
| 13 | `ReferenceBasketAverage` | `L44855-L44876` | `L47961-L47982` | **BYTE-IDENTICAL** |
| 14 | `ReferenceNetBreakEven` | `L17085-L17102` | `L20073-L20090` | **BYTE-IDENTICAL** |
| 15 | `ReferenceRealCostBreakEven` | `L44877-L44902` | `L47983-L48008` | **BYTE-IDENTICAL** |
| 16 | `ReferenceActiveTarget` | `L17103-L17129` | `L20091-L20117` | **BYTE-IDENTICAL** |
| 17 | `ReferenceSetPositionTargets` | `L44694-L44728` | `L47800-L47834` | **BYTE-IDENTICAL** |
| 18 | `ReferenceSetPendingTargets` | `L44729-L44764` | `L47835-L47870` | **BYTE-IDENTICAL** |
| 19 | `CancelReferencePendingOrders` | `L44652-L44658` | `L47758-L47764` | **BYTE-IDENTICAL** |
| 20 | `ApplyBrokerProtectionSLForSetup` | `L20909-L21061` | `L24014-L24166` | **BYTE-IDENTICAL** |
| 21 | `CloseAllPositions` | `L45497-L45519` | `L48609-L48631` | **BYTE-IDENTICAL** |
| 22 | `AccountStopCheck` | `L43784-L43873` | `L46889-L46978` | **BYTE-IDENTICAL** |
| 23 | `OnTradeTransaction` | `L48744-L48751` | `L52714-L52721` | **BYTE-IDENTICAL** |

#### B. Modified Trading/Lifecycle Entry-Point Functions — **12 / 12 Strictly Observational-Only Diffs**

| # | Function Name | `7adff72` Lines | `2.3.2` Lines | Diff Size | Exact Observational Purpose (Zero Strategy Logic Changes) |
|---:|---|---|---|---|---|
| 1 | `ReferenceProcessClosedBar` | `L17587-L17621` | `L20617-L20659` | `+10/-2` | Invokes `ME_UpdateOnNewClosedBar()` + profiler timer + decoupled `ReferenceResearchProcessClosedBar()` call; zero edits to pivot/pattern detection. |
| 2 | `ReferenceHandleSignal` | `L17514-L17586` | `L20502-L20616` | `+47/-5` | Captures `signal_decision_time`, constructs deterministic `CandidateID`/`SignalID`, annotates `ME_AnnotateBarSignal()` on all 5 signal paths (4 rejected gates + executed), passes IDs into `GannResearchExportAtSignal()` & `OpenReferenceTrade()`. All 4 gate conditions & order execution remain untouched. |
| 3 | `OpenReferenceTrade` | `L18481-L18497` | `L21528-L21546` | `+4/-2` | Forwards `CandidateID`/`SignalID` into `CreateSetupWithPrediction()`; zero edits to entry price/lot/order placement. |
| 4 | `CreateSetupWithPrediction` | `L20740-L20826` | `L23841-L23931` | `+6/-2` | Stores `candidate_id`/`signal_id` metadata on setup struct and forwards to `ME_MarkExecuted()`/`RX_CaptureStep1Snapshot()`; zero edits to setup state machine. |
| 5 | `ReferenceSyncFirstFill` | `L20546-L20739` | `L23645-L23840` | `+2/-0` | Updates MarketEdge `PositionID`/`ExecutionFillTime` and RX `PositionID` once Step-1 fills; zero edits to fill sync or target setting. |
| 6 | `ReferenceRecordLegFill` | `L44446-L44488` | `L47551-L47594` | `+2/-1` | Passes exact leg `pos_id` + partial-fill flag into `RX_RecordStepOpen()`; zero edits to step fill accounting. |
| 7 | `ManageReferenceSetup` | `L44903-L45080` | `L48009-L48187` | `+1/-0` | Calls `RX_TrackTargetTouchesOnTick(idx)` (purely read-only Bid/Ask comparison); zero edits to ladder/target/close logic. |
| 8 | `CloseSetupWithReason` | `L45112-L45225` | `L48220-L48337` | `+5/-1` | Passes actual close price, close time, and `is_ema_exit` boolean into `RX_FinalizeSetup()` + `ME_ResolveStrategyOutcomeSlot()`; zero edits to close execution. |
| 9 | `HandleExternalClose` | `L48855-L48921` | `L52825-L52903` | `+14/-2` | Records actual broker deal close price/time (without `TimeCurrent()` fabrication or `max_step -> TP` inference) and dynamic EMA200 exit flag into `RX_FinalizeSetup()`; zero edits to external close detection. |
| 10 | `OnInit` | `L46584-L46899` | `L50533-L50856` | `+8/-0` | Initializes run folder, `DivStream`/`MEStream`, profiler, and `FAM_RunManifest` start state. |
| 11 | `OnDeinit` | `L47177-L47242` | `L51134-L51203` | `+4/-0` | Flushes `DivStream`/`MEStream`, exports `PERF_AUDIT_V3_1`, writes atomic `FAM_RunManifest` (`storage_status="COMPLETE"`). |
| 12 | `OnTick` | `L48653-L48709` | `L52614-L52679` | `+11/-2` | Profiler timer wrap + read-only `ME_TickOHLCUpdate()` intra-bar Bid/Ask capture + `bars_processed` counter. |

*(All other `52` modified functions out of `64` total are purely observational/export/profiler/screenshot/file-I/O helpers: `ME_*`, `MEV2_*`, `RX_*`, `ReferenceResearch*`, `Export*`, `RecordPositionOpenBySetup`, `FinalizePositionOpenRecordsForSetup`, `GannResearchExportAtSignal`, `FAMPerf*`, `Capture*Screenshot*`, `FlushPendingStopShots`, `SS_SavePngBytesToFiles`, `CopyFileToCommonFiles`, `SafeOpen*`, `CF_LogEvent`, `C2M2_LogStep34Decision`, `Step1ComparisonWriteMetric`.)*

---

## 3. Exact Deliverable Inventory & SHA-256 Verification

| Artifact | Lines / Size | SHA-256 | Verification |
|---|---:|---|---|
| **Base `7adff72` (reconstructed)** | — | `8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99` | Exact baseline |
| **Phase 2.2 (`53c6b38` in git)** | — | `5cdf370a5a90d91717c11c9d5adec5268b1f9a85dde6336aced6b592d1aed197` | Verified (`test_58`) |
| **Phase 2.3.1 (`e450545` in git)** | `64,401` lines / `2,818,667` B | `7e6e8c9f674fba6d41440a29c6da356c063de39c63b003bd8bb7fbdf2fb57815` | Verified (`test_74`) |
| **`deliverables/FAM_v9_243_phase_2_3_2_causality_hotfix.mq5`** | **`64,459` lines / `2,823,568` B** | **`000bb85b964450e6f76859e89d6d2e3cdf5be7a912ade210962aa86a0e8d49f3`** | **Sole `.mq5` in `deliverables/`; 0 NUL bytes; balanced `{}`/`()`; exact `260` input lines (`219` params + `41` groups) 100% identical to `7adff72`/v2.2/v2.3.1** |
| `patches/phase_2_3_2_incremental_from_2_3_1.patch` | `34,523` B | Roundtrip-verified bit-for-bit | `patch e450545` → exact `000bb85b...` (`test_79`) |
| `patches/phase_2_3_2_incremental_from_2_2.patch` | `199,022` B | Roundtrip-verified bit-for-bit | `patch 53c6b38` → exact `000bb85b...` (`test_79`) |
| `patches/phase_2_3_2_causality_hotfix_7adff72.patch` | `361,729` B | Roundtrip-verified bit-for-bit | `patch 7adff72` → exact `000bb85b...` (`test_79`) |

---

## 4. Exact Post-Backtest Verification Commands (For Your Next MT5 Run)

After compiling `deliverables/FAM_v9_243_phase_2_3_2_causality_hotfix.mq5` in MetaEditor and running the identical XAUUSD M1 backtest in MT5 Strategy Tester:

```bash
# 1. Strict Phase 2.3.2 contract + 6-timestamp causality + split EMA200 + 8-horizon gap + 76-row profiler verification
python3 scripts/verify_dataset_contract.py /path/to/NEW_PHASE_2_3_2_RUN_DIR

# 2. Honest strict A/B trading equivalence against your real Phase 2.2 baseline run
#    (strictly verifies valid EXIT_COMPLETED EventPrice/EventTime; explicitly lists NOT_COMPARABLE fields; never falsely claims 100%)
python3 scripts/compare_backtest_runs.py \
  /path/to/BASELINE_PHASE_2_2_RUN_DIR \
  /path/to/NEW_PHASE_2_3_2_RUN_DIR \
  --verify-contracts \
  --json-out /tmp/phase_2_3_2_ab_report.json

# 3. Full automated regression suite (79 tests, 0 skipped)
python3 -m unittest -v tests/test_verify_dataset_contract.py
```

---

## 5. Immutability & Quality Gate Checklist

- [x] `Bot/` completely untouched (`git diff HEAD -- Bot/` empty)
- [x] Strictly **ONE** complete `.mq5` file in `deliverables/` (`FAM_v9_243_phase_2_3_2_causality_hotfix.mq5`)
- [x] All `260` EA `input` lines (`219` parameters + `41` input groups) 100% byte-identical to `7adff72`, Phase 2.2, and Phase 2.3.1
- [x] **23 / 23** real core trading functions mechanically proven byte-identical to `7adff72`; **12 / 12** modified trading/lifecycle entry points verified observational-only; prior 2.3.1 report's 5 non-existent names explicitly corrected
- [x] All 3 Phase 2.3.2 unified patches roundtrip-verified bit-for-bit (`SHA256=000bb85b...`)
- [x] Real `origin/main` MT5 runs (`v2.1.2` vs `v2.2`) verified live (`test_48`: `100% EQUIVALENT`, `19,269` candidates, `70` setups, `128` positions, `-458.80 USD` PnL, `0` diffs)
- [x] **`79 / 79`** automated tests PASS (**`0` skipped, `0` failures, `0` errors**)
