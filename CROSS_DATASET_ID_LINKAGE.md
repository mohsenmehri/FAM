# FAM v9.243 — Cross-Dataset Deterministic ID Linkage & Strict Comparison Specification (`Phase 2.3.1`)

**Contract Phase:** `2.3.1` (`FAM_CONTRACT_PHASE = "2.3.1"`)  
**Verifier Mode:** `PHASE_2_3_1_STRICT` (backward-compatible with `PHASE_2_3_STRICT`, `PHASE_2_2_STRICT`, and `PHASE_2_1_2_STRICT`)

---

## 1. Deterministic Identity Key Formulas & Non-Fabrication Rules

| Key | Format | Deterministic Components | Strict Non-Fabrication Rule |
|---|---|---|---|
| **`CandidateID`** | `CAND_<SYM>_<TF>_<ConfirmTS>_<SIDE>_<TYPE>_<SCALE>_<P1TS>_<P2TS>_<P3TS>` | Symbol, M1 TF, closed-bar confirmation TS, BUY/SELL, REG/HID, MJ/MM/MN/SM, P1/P2/P3 TS | **NEVER empty** on `DS-02` (`DivergenceCandidates`) or `DS-04` (`MarketEdge`). Proven **19,269 / 19,269 (100.000%) unique** on real MT5 XAUUSD M1 backtest data. |
| **`SignalID`** | `SIG_<SYM>_<TF>_<SigTS>_<SIDE>_<P1TS>_<P2TS>_<P3TS>` | Symbol, TF, signal TS, BUY/SELL, P1/P2/P3 TS | Populated **ONLY** when a divergence candidate passes strategy selection to become a formal trade signal (`DS-03` `GannSignal` and its downstream setup/positions). **Strictly `""`** on non-signal candidates in `DS-04`. |
| **`SetupID`** | Positive integer string assigned by `CSetupTracker` | Monotonic setup identifier starting at `1` | Populated **ONLY** when a setup is actually opened (`WasExecuted == 1`). **NEVER fabricated** for non-executed candidates (`""` when `WasExecuted == 0`). |
| **`PositionID`** | Broker position ticket (`POSITION_IDENTIFIER`) | Exact MT5 broker ticket of Step-1 (or leg) position | Populated **ONLY** from real broker order fills. **NEVER fabricated** (`""` when `WasExecuted == 0`). Multi-step setups record each leg's exact `PositionID` on `DS-06`, `DS-07`, and `DS-05c`. |

---

## 2. Additive-Only Schema Evolution Across All 8 Datasets (`V2 -> V3 -> V3.1`)

**Zero existing columns were deleted, renamed, reordered, or altered in meaning.** Every Phase 2.3 and Phase 2.3.1 column is strictly appended at the tail:

| Dataset ID | Dataset | V2 (`2.2`) | V3 (`2.3`) | V3.1 (`2.3.1`) | Phase 2.3.1 Additions (Tail Order Over V3) |
|---|---|---:|---:|---:|---|
| `DS-02` | `DivergenceCandidates` | 55 | 56 | **59** | `+3`: `ValidComboCountOnPivot`, `CandidateRankOnPivot`, `RunnerUpQualityScore` |
| `DS-03` | `GannSignal` | 31 | 34 | **34** | *(unchanged from V3: `CandidateID`, `SignalID`, `SetupID`)* |
| `DS-04` | `MarketEdge` | 303 | 396 | **446** | `+50`: 5-timestamp causality (`P3Time`, `ConfirmationTime`, `DetectorEvaluationTime`, `SignalTimestamp`, `ExecutionFillTime`), Bid/Ask & spread honesty (`SpreadApproximation`, `SpreadApproxBarCount`, `TickDataQuality`), pivot coverage (`ValidComboCountOnPivot`, `CandidateRankOnPivot`, `RunnerUpQualityScore`), missing `10m` horizon (9→13 cols), + 4 per-horizon gap diagnostics (`BarsObserved_*`, `ElapsedSec_*`, `MaxGapSec_*`, `GapContaminated_*`) across all 8 horizons |
| `DS-05a` | `RX_Features` | 463 | 465 | **467** | `+2`: `TP4`, `TP5` (full 5-step target price transparency) |
| `DS-05b` | `RX_Labels` | 33 | 35 | **48** | `+13`: `HitTP4`, `HitTP5`, `TP4Time`, `TP5Time`, `TP1TouchPrice`, `TP2TouchPrice`, `TP3TouchPrice`, `TP4TouchPrice`, `TP5TouchPrice`, `EMA200TouchPrice`, `ClosePrice`, `CloseReasonStatus`, `TouchPriceSource` *(independent directional OnTick first-touch; zero `max_step -> TP` inference; zero `TimeCurrent()` close-time fabrication!)* |
| `DS-05c` | `RX_SetupLifecycleEvents` | 8 | 11 | **11** | *(same 11 cols as V3; adds independent `TP1..5_TOUCH`, `EMA200_TOUCH`, `STEP2..5_PARTIAL_FILL`, `UNKNOWN_CLOSE`, and allows empty `EventTime` on unknown-time closes instead of fabricating `TimeCurrent()`)* |
| `DS-06` | `PositionOpenDataset` | 483 | 485 | **485** | *(unchanged from V3: `CandidateID`, `SignalID`)* |
| `DS-07` | `StepPlacementResearch` | 76 | 79 | **79** | *(unchanged from V3: `CandidateID`, `SignalID`, `PositionID`)* |
| `DS-09` | `PERF_AUDIT` | 41 rows | 68 rows | **76 rows** | `+8` real `FUNCTION` timers (`45` FN + `6` OP + `25` COUNTER = `76` rows; all `< FAM_PF_FN_COUNT`) |

*(Datasets `DS-06b`, `DS-06c`, `DS-06d`, `DS-06e`, `DS-06f`, `DS-08` remain 100% unchanged.)*

---

## 3. Entity-Relationship Join Graph

```text
DS-02 DivergenceCandidates (59 cols; 100% CandidateID uniqueness)
  │  PK: CandidateID  (1 : 1 exact bijection when inp_div_research_export=true)
  ▼
DS-04 MarketEdge V3.1 (446 cols: executed + rejected + gap-contaminated + EOT-censored)
  │  PK: CandidateID
  │  FK (nullable): SignalID ──► DS-03 GannSignal (34 cols; CandidateID + SignalID + SetupID)
  │  FK (nullable): SetupID  ──► (only when WasExecuted == 1; strictly "" otherwise)
  │                              │
  │                              ├──► DS-05a RX_Features (467 cols; 1:1 SetupID, TP1..TP5, CandidateID, SignalID, PositionID)
  │                              ├──► DS-05b RX_Labels   (48 cols;  1:1 SetupID, Independent First-Touch TP1..5 & EMA200, CloseReasonStatus)
  │                              ├──► DS-05c RX_SetupLifecycleEvents (11 cols; M:1 SetupID, strict trading events + research touch/partial-fill events)
  │                              ├──► DS-06  PositionOpenDataset     (485 cols; M:1 SetupID, per-leg PositionID)
  │                              └──► DS-07  StepPlacementResearch   (79 cols;  M:1 SetupID, per-leg PositionID)
```

---

## 4. Machine-Enforced Cross-Dataset & Research Integrity Checks (`PHASE_2_3_1_STRICT`)

In addition to all 7 Phase 2.3 SQLite referential integrity joins (`DS-02 ↔ DS-04` bijection, `DS-03 → DS-04`, `DS-04 [WasExecuted=1] ↔ DS-05a/05b`, `DS-05a ↔ DS-05b ↔ DS-05c`, `DS-06/07 ↔ DS-05a`), `PHASE_2_3_1_STRICT` enforces:
1. **Independent First-Touch & Anti-Fabrication (`DS-05a/b/c`):**
   - `HitTP1..5` and `HitEMA200` are tracked independently on every tick using directional exit price (`Bid` for BUY, `Ask` for SELL) via `RX_TrackTargetTouchesOnTick()` and O(1) `g_rx_setup_slot_map`.
   - `Hit<T> == 1` **REQUIRES** non-empty valid `<T>Time >= Step1FillTime`, positive `<T>TouchPrice`, and `<T>_TOUCH` in chronological `EventPath` (which MUST start with `STEP1_OPEN`).
   - `Hit<T> == 0` **FORBIDS** non-empty `<T>Time`, `<T>TouchPrice`, or `<T>_TOUCH` in `EventPath`.
   - Censored setups MUST have empty `CloseTime` and `ClosePrice`; non-censored setups with missing `CloseTime` MUST report `CloseReasonStatus == "UNKNOWN"` (zero `TimeCurrent()` fabrication!).
2. **8-Horizon Gap Contamination (`DS-04`):** `GapContaminated_<H> == 1` MUST NEVER mark `Complete_<H> == 1` and MUST emit empty excursion values; `Complete_<H> == 1` requires `ElapsedSec_<H> >= H * 60` and `MaxGapSec_<H> <= 900`.
3. **5-Timestamp Causality (`DS-04`):** Strictly verifies `P3Time <= ConfirmationTime <= DetectorEvaluationTime`, `SignalTimestamp >= ConfirmationTime` (iff `SignalID != ""`), and `ExecutionFillTime >= SignalTimestamp` (iff `WasExecuted == 1`).
4. **Bid/Ask & Spread Honesty (`DS-04`):** Forbids bare `PriceSource="BID_OHLC"`; enforces consistency among `PriceSource`, `SpreadApproximation`, `SpreadApproxBarCount`, and `TickDataQuality`.
5. **Pivot Coverage (`DS-02` & `DS-04`):** Enforces `ValidComboCountOnPivot >= 1`, `CandidateRankOnPivot == 1`, non-empty `RunnerUpQualityScore <= QualityScore` iff `ValidComboCountOnPivot >= 2`.

---

## 5. Hardened Cross-Phase A/B Comparator (`scripts/compare_backtest_runs.py`)

**Phase 2.3.1 eliminates the Phase 2.3 blind spot where `DS-05c` was skipped across phases:**
- Supports **`2.2 -> 2.3`**, **`2.2 -> 2.3.1`**, and **`2.3 -> 2.3.1`** cross-phase comparisons (`cross_phase_2_3_mode = True`).
- **NEVER skips `DS-05c`:** `_compare_ds05c_shared_trading_events()` strictly compares **every shared trading event** (`STEP1..5_OPEN`, `CLOSE_*`, `STOP_CLOSE`, `BROKER_TP_CLOSE`, `EXTERNAL_CLOSE`, `UNKNOWN_CLOSE`, `EOT_OPEN`, etc.) on exact chronological order, `SetupID`, `Step`, `EventTime`, `EventPrice` (and `PositionID` when both sides carry it), allowing ONLY explicitly documented research-label events (`TP1..5_TOUCH`, `EMA200_TOUCH`, `STEP2..5_PARTIAL_FILL`). Changing even **one single trading event price, timestamp, step, or dropping/reordering one event** immediately fails with `DS-05c status = DIFF`!
- **Per-Setup Trade Digest (`per_setup_trade_sha256`):** Strictly hashes `(SetupID, MaxStep, ReachedStep2..5, Step2..5Time, FinalEvent, FinalProfit, IsFinalized, IsCensored)` across every setup in ALL modes (same-phase and cross-phase) — catching even a `$0.01` PnL shift or 1-second step fill time drift!
- **Exact Additive Column Projection:** Verifies exact tail extensions on `DS-02`, `DS-03`, `DS-05a`, `DS-05b`, `DS-06`, `DS-07` and checks every shared base cell **1:1**.
