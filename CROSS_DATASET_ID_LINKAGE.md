# FAM v9.243 — Cross-Dataset Deterministic ID Linkage & Honest Comparison Specification (`Phase 2.3.2`)

**Contract Phase:** `2.3.2` (`FAM_CONTRACT_PHASE = "2.3.2"`)  
**Verifier Mode:** `PHASE_2_3_2_STRICT` (backward-compatible with `PHASE_2_3_1_STRICT`, `PHASE_2_3_STRICT`, `PHASE_2_2_STRICT`, and `PHASE_2_1_2_STRICT`)

---

## 1. Deterministic Identity Key Formulas & Non-Fabrication Rules

| Key | Format | Deterministic Components | Strict Non-Fabrication Rule |
|---|---|---|---|
| **`CandidateID`** | `CAND_<SYM>_<TF>_<ConfirmTS>_<SIDE>_<TYPE>_<SCALE>_<P1TS>_<P2TS>_<P3TS>` | Symbol, M1 TF, closed-bar confirmation TS, BUY/SELL, REG/HID, MJ/MM/MN/SM, P1/P2/P3 TS | **NEVER empty** on `DS-02` (`DivergenceCandidates`) or `DS-04` (`MarketEdge`). Proven **19,269 / 19,269 (100.000%) unique** on real MT5 XAUUSD M1 backtest data. |
| **`SignalID`** | `SIG_<SYM>_<TF>_<SigTS>_<BUY\|SELL>_<P1TS>_<P2TS>_<P3TS>` | Symbol, TF, signal TS, BUY/SELL, P1/P2/P3 TS | Populated **ONLY** when a divergence candidate passes strategy selection to become a formal trade signal (`DS-03` `GannSignal` and its downstream setup/positions). **Strictly `""`** on non-signal candidates in `DS-04`. |
| **`SetupID`** | Positive integer string assigned by `CSetupTracker` | Monotonic setup identifier starting at `1` | Populated **ONLY** when a setup is actually opened (`WasExecuted == 1`). **NEVER fabricated** for non-executed candidates (`""` when `WasExecuted == 0`). |
| **`PositionID`** | Broker position ticket (`POSITION_IDENTIFIER`) | Exact MT5 broker ticket of Step-1 (or leg) position | Populated **ONLY** from real broker order fills. **NEVER fabricated** (`""` when `WasExecuted == 0`). Multi-step setups record each leg's exact `PositionID` on `DS-06`, `DS-07`, and `DS-05c`. |

---

## 2. Additive-Only Schema Evolution Across All 8 Datasets (`V2 -> V3 -> V3.1 -> V3.2`)

**Zero existing columns were deleted, renamed, reordered, or altered in meaning.** Every Phase 2.3, 2.3.1, and 2.3.2 column is strictly appended at the tail:

| Dataset ID | Dataset | V2 (`2.2`) | V3 (`2.3`) | V3.1 (`2.3.1`) | V3.2 (`2.3.2`) | Phase 2.3.2 Additive Tail Over V3.1 |
|---|---|---:|---:|---:|---:|---|
| `DS-02` | `DivergenceCandidates` | 55 | 56 | 59 | **59** | *(unchanged from V3.1)* |
| `DS-03` | `GannSignal` | 31 | 34 | 34 | **34** | *(unchanged from V3.1)* |
| `DS-04` | `MarketEdge` | 303 | 396 | 446 | **447** | **`+1` (col #447):** `ConfirmationAvailableTime` (`ConfirmationTime + PeriodSeconds()`) completing the 6-timestamp causal chain (`P3Time <= ConfirmationTime < ConfirmationAvailableTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime`) |
| `DS-05a` | `RX_Features` | 463 | 465 | 467 | **467** | *(unchanged from V3.1: includes `EMA200AtEntry`, `CounterEMA200`, `TP1..TP5`)* |
| `DS-05b` | `RX_Labels` | 33 | 35 | 48 | **56** | **`+8` (cols #49..56):** `HitEMA200AtEntry`, `EMA200AtEntryTouchTime`, `EMA200AtEntryTouchPrice`, `EMA200AtEntryTouchSource`, `HitEMA200DynamicTarget`, `EMA200DynamicTouchTime`, `EMA200DynamicTouchPrice`, `EMA200DynamicTouchSource` *(legacy `HitEMA200`/`EMA200Time`/`EMA200TouchPrice` strictly mirrors `HitEMA200DynamicTarget` — zero conflation with `AtEntry`!)* |
| `DS-05c` | `RX_SetupLifecycleEvents` | 8 | 11 | 11 | **11** | *(same 11 cols; replaces ambiguous `EMA200_TOUCH` with distinct `EMA200_ENTRY_TOUCH` and `EMA200_DYNAMIC_TOUCH` lifecycle events)* |
| `DS-06` | `PositionOpenDataset` | 483 | 485 | 485 | **485** | *(unchanged from V3.1)* |
| `DS-07` | `StepPlacementResearch` | 76 | 79 | 79 | **79** | *(unchanged from V3.1)* |
| `DS-09` | `PERF_AUDIT` | 41 rows | 68 rows | 76 rows | **76 rows** | *(45 `FUNCTION` + 6 `OP` + 25 `COUNTER` = 76 rows)* |

*(Datasets `DS-06b`, `DS-06c`, `DS-06d`, `DS-06e`, `DS-06f`, `DS-08` remain 100% unchanged.)*

---

## 3. Entity-Relationship Join Graph

```text
DS-02 DivergenceCandidates (59 cols; 100% CandidateID uniqueness)
  │  PK: CandidateID  (1 : 1 exact bijection when inp_div_research_export=true)
  ▼
DS-04 MarketEdge V3.2 (447 cols: executed + 4 rejected signal paths + non-signal + gap/EOT-censored; 6-timestamp causality)
  │  PK: CandidateID
  │  FK (nullable): SignalID ──► DS-03 GannSignal (34 cols; CandidateID + SignalID + SetupID)
  │  FK (nullable): SetupID  ──► (only when WasExecuted == 1; strictly "" otherwise)
  │                              │
  │                              ├──► DS-05a RX_Features (467 cols; 1:1 SetupID, CounterEMA200, EMA200AtEntry, TP1..TP5, CandidateID, SignalID, PositionID)
  │                              ├──► DS-05b RX_Labels   (56 cols;  1:1 SetupID, TP1..5 + Split HitEMA200AtEntry vs HitEMA200DynamicTarget)
  │                              ├──► DS-05c RX_SetupLifecycleEvents (11 cols; M:1 SetupID, strict trading events + TP1..5_TOUCH + EMA200_ENTRY_TOUCH + EMA200_DYNAMIC_TOUCH)
  │                              ├──► DS-06  PositionOpenDataset     (485 cols; M:1 SetupID, per-leg PositionID)
  │                              └──► DS-07  StepPlacementResearch   (79 cols;  M:1 SetupID, per-leg PositionID)
```

---

## 4. Machine-Enforced Cross-Dataset & Research Integrity Checks (`PHASE_2_3_2_STRICT`)

In addition to all Phase 2.3 and Phase 2.3.1 referential integrity, first-touch, 8-horizon gap, Bid/Ask honesty, and pivot coverage checks, `PHASE_2_3_2_STRICT` strictly enforces:
1. **Direct 6-Timestamp Causality (`DS-04`):**
   - `P3Time <= ConfirmationTime < ConfirmationAvailableTime <= DetectorEvaluationTime`
   - When `SignalID != ""`: **`SignalTimestamp >= DetectorEvaluationTime`** AND **`SignalTimestamp >= ConfirmationAvailableTime`** (rejects even a 1-minute `bar.time` leak with `ME_SIGNAL_BEFORE_DETECTOR_EVAL` / `ME_SIGNAL_BEFORE_CONFIRM_AVAIL`!).
   - When `WasExecuted == 1`: `ExecutionFillTime >= SignalTimestamp` (strictly `""` when `WasExecuted == 0`).
2. **Independent Split EMA200 Tracks, Step-Armed `TP2..TP5`, & False-First-Touch SQLite Guard (`DS-05a ↔ DS-05b ↔ DS-05c`):**
   - `HitEMA200 == HitEMA200DynamicTarget`, `EMA200Time == EMA200DynamicTouchTime`, `EMA200TouchPrice == EMA200DynamicTouchPrice`.
   - `HitEMA200AtEntry == 1` requires `EMA200AtEntryTouchTime >= Step1FillTime`, positive `EMA200AtEntryTouchPrice`, valid source (`TICK_BID` / `TICK_ASK`), `EMA200_ENTRY_TOUCH` in `EventPath`, AND `DS-05a.CounterEMA200 == 1` (SQLite cross-join immediately rejects `CounterEMA200 == 0` with `EMA200_FALSE_FIRST_TOUCH_AT_ENTRY`!).
   - `HitEMA200DynamicTarget == 1` requires non-empty `EMA200DynamicTouchTime`, positive `EMA200DynamicTouchPrice`, valid dynamic source (`EMA200DynamicTarget_BID/ASK` or `EMA200DynamicTarget_BROKER_TP_BID/ASK`), and `EMA200_DYNAMIC_TOUCH` in `EventPath` — completely independent of `HitEMA200AtEntry`.
   - For `k ∈ {2..5}`, `HitTPk == 1` strictly requires `ReachedStepk == 1` AND `StepkTime != ""` AND `TPkTime >= StepkTime` (rejecting false instantaneous pre-step Martingale basket TP touches!).
   - Legacy ambiguous `"EMA200_TOUCH"` token is forbidden in `PHASE_2_3_2_STRICT`.

---

## 5. Honest Cross-Phase A/B Comparator (`scripts/compare_backtest_runs.py` — P2)

**Phase 2.3.2 enforces strict per-field comparability and transparent `NOT_COMPARABLE` reporting:**
- Supports **`2.2 -> 2.3`**, **`2.2 -> 2.3.1`**, **`2.2 -> 2.3.2`**, **`2.3 -> 2.3.1`**, **`2.3 -> 2.3.2`**, and **`2.3.1 -> 2.3.2`** cross-phase comparisons, as well as same-phase (`2.3.2 -> 2.3.2`).
- **Strict Valid Close-Event Verification (`DS-05c`):**
  - On every shared trading event (`STEP1..5_OPEN`, `EXIT_COMPLETED`, `BROKER_TP_CLOSE`, `STOP_CLOSE`, etc.): whenever BOTH runs have valid close timestamps and non-zero `EventPrice` (e.g. EA-driven `EXIT_COMPLETED`), **`EventTime` AND `EventPrice` are compared 1:1 strictly** — a `$0.01` price drift or `1s` timestamp shift immediately fails with `status = "DIFF"`!
  - **Explicit `NOT_COMPARABLE` (Never Silent Relaxation):** ONLY genuinely absent or conflated v2.2 fields — missing `PositionID` column in v2.2, or v2.2's conflated `EXTERNAL_CLOSE` with `0.00` price / detection-tick timestamp — are recorded as explicit `NOT_COMPARABLE` entries in `not_comparable_details` with dataset `status = "MATCH_WITH_NOT_COMPARABLE"`.
- **Honest Verdict & Top-Level `not_comparable_summary`:**
  - When `total_not_comparable_fields == 0` (e.g., same-phase `2.3.2 vs 2.3.2`): verdict is **`"PASS (100% EQUIVALENT)"`**.
  - When `total_not_comparable_fields > 0` (e.g., cross-phase `2.2 vs 2.3.2`): verdict is **`"PASS (COMPARABLE FIELDS MATCH; N NOT_COMPARABLE FIELDS EXCLUDED — partial cross-phase comparison)"`** — **NEVER** claiming `"100%"` when any field was excluded as `NOT_COMPARABLE`!
- **Per-Setup Trade Digest (`per_setup_trade_sha256`):** Strictly hashes `(SetupID, MaxStep, ReachedStep2..5, Step2..5Time, FinalEvent, FinalProfit, IsFinalized, IsCensored)` across every setup in ALL modes.
