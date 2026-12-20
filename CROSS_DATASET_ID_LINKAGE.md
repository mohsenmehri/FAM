# FAM v9.243 — Cross-Dataset Deterministic ID Linkage Specification (`Phase 2.3`)

**Contract Phase:** `2.3` (`FAM_CONTRACT_PHASE = "2.3"`)  
**Verifier Mode:** `PHASE_2_3_STRICT` (backward-compatible with `PHASE_2_1_2_STRICT` and `PHASE_2_2_STRICT`)

---

## 1. Deterministic Identity Key Formulas

Phase 2.3 introduces **two deterministic, globally unique, human-inspectable linkage keys** constructed strictly from causal closed-bar facts, alongside strict non-fabrication rules for execution IDs:

| Key | Format | Deterministic Components | Null / Empty Rule |
|---|---|---|---|
| **`CandidateID`** | `CAND_<SYM>_<TF>_<ConfirmTS>_<SIDE>_<TYPE>_<SCALE>_<P1TS>_<P2TS>_<P3TS>` | `SYM`: sanitized symbol (`XAUUSD`)<br>`TF`: short TF (`M1`)<br>`ConfirmTS`: `YYYYMMDDHHMMSS` of closed confirmation bar `T0`<br>`SIDE`: `BUY` or `SELL`<br>`TYPE`: `REG` or `HID`<br>`SCALE`: `MJ`, `MM`, `MN`, `SM`<br>`P1TS..P3TS`: `YYYYMMDDHHMMSS` of pivots 1, 2, 3 | **NEVER empty** on `DS-02` (`DivergenceCandidates`) or `DS-04` (`MarketEdge`). Proven **19,269 / 19,269 (100.000%) unique** on real MT5 XAUUSD M1 backtest data (`origin/main@0eea828`). |
| **`SignalID`** | `SIG_<SYM>_<TF>_<SigTS>_<SIDE>_<P1TS>_<P2TS>_<P3TS>` | `SYM`, `TF`, `SigTS` (`YYYYMMDDHHMMSS`), `SIDE`, `P1TS..P3TS` | Populated **ONLY** when a divergence candidate passes strategy selection to become a formal trade signal (`DS-03` `GannSignal` and its downstream setup/positions). **Strictly `""` (empty)** on non-signal candidates in `DS-04`. |
| **`SetupID`** | Positive integer string assigned by `CSetupTracker` | Monotonic setup identifier starting at `1` | Populated **ONLY** when a setup is actually opened (`WasExecuted == 1`). **NEVER fabricated** for non-executed candidates (`""` when `WasExecuted == 0`). |
| **`PositionID`** | Broker position ticket (`POSITION_IDENTIFIER`) | Exact MT5 broker ticket of Step-1 (or leg) position | Populated **ONLY** from real broker order fills. **NEVER fabricated** (`""` when `WasExecuted == 0`). |

---

## 2. Additive-Only Schema Extensions Across All 8 Modified Datasets

**Zero existing columns were deleted, renamed, reordered, or altered in meaning.** All Phase 2.3 ID columns are strictly **appended at the tail** of each dataset's Phase 2.2 header so existing downstream parsers and cross-phase comparators remain 100% compatible:

| Dataset ID | Dataset | V2 Cols | V3 Cols | Delta | Appended Columns (Exact Tail Order) |
|---|---|---:|---:|---:|---|
| `DS-02` | `DivergenceCandidates` | 55 | **56** | `+1` | `CandidateID` |
| `DS-03` | `GannSignal` | 31 | **34** | `+3` | `CandidateID`, `SignalID`, `SetupID` |
| `DS-04` | `MarketEdge` | 303 | **396** | `+93` | `CandidateID`, `SignalID`, `SetupID`, `PositionID`, `RunID`, + 88 V3 feature/Gann/7-horizon/censor columns |
| `DS-05a` | `RX_Features` | 463 | **465** | `+2` | `CandidateID`, `SignalID` |
| `DS-05b` | `RX_Labels` | 33 | **35** | `+2` | `CandidateID`, `SignalID` *(plus RX-isolated label quality fixes on `IsExternalClose`, `EventPath`, `HitTP1..3`, `HitEMA200`, `ClosePrice`, `CloseTime`)* |
| `DS-05c` | `RX_SetupLifecycleEvents` | 8 | **11** | `+3` | `CandidateID`, `SignalID`, `PositionID` *(plus `BROKER_TP_CLOSE` / `TP<k>_TOUCH` with real broker `DEAL_PRICE` & `DEAL_TIME`)* |
| `DS-06` | `PositionOpenDataset` | 483 | **485** | `+2` | `CandidateID`, `SignalID` *(already had `SetupID` & `PositionID`)* |
| `DS-07` | `StepPlacementResearch` | 76 | **79** | `+3` | `CandidateID`, `SignalID`, `PositionID` *(already had `SetupID`)* |

*(Datasets `DS-06b`, `DS-06c`, `DS-06d`, `DS-06e`, `DS-06f`, `DS-08` remain 100% unchanged in schema and content.)*

---

## 3. Entity-Relationship Join Graph

```text
DS-02 DivergenceCandidates (19,269 candidates)
  │  PK: CandidateID  (1 : 1 exact bijection when inp_div_research_export=true)
  ▼
DS-04 MarketEdge V3 (19,269 candidates: executed + rejected + EOT-censored)
  │  PK: CandidateID
  │  FK (nullable): SignalID ──► DS-03 GannSignal (84 signals × 6 TFs = 504 rows; CandidateID + SignalID + SetupID)
  │  FK (nullable): SetupID  ──► (only when WasExecuted == 1; strictly "" otherwise)
  │                              │
  │                              ├──► DS-05a RX_Features (70 setups; 1:1 on SetupID, CandidateID, SignalID, PositionID)
  │                              ├──► DS-05b RX_Labels   (70 setups; 1:1 on SetupID, CandidateID, SignalID, PositionID)
  │                              ├──► DS-05c RX_SetupLifecycleEvents (N events; M:1 on SetupID, CandidateID, SignalID, PositionID)
  │                              ├──► DS-06  PositionOpenDataset     (128 legs; M:1 on SetupID, CandidateID, SignalID)
  │                              └──► DS-07  StepPlacementResearch   (128 legs; M:1 on SetupID, CandidateID, SignalID)
```

---

## 4. Machine-Enforced Cross-Dataset SQLite Joins (`scripts/verify_dataset_contract.py` Section 7)

In `PHASE_2_3_STRICT` mode, the streaming SQLite verifier enforces **seven fail-closed referential integrity checks** across all runs:

1. **`MARKET_EDGE_ZERO_ROWS`:** Whenever `DS-02` has `> 0` rows and `inp_enable_market_edge_collector == true`, `DS-04` MUST have `> 0` rows.
2. **`CANDIDATE_ID_LINKAGE_MISMATCH` (`DS-02 ↔ DS-04` Bijection):** Every `CandidateID` in `DS-02` MUST exist in `DS-04` and vice versa (`0` missing in either direction, `0` duplicates).
3. **`GANN_CANDIDATE_ID_ORPHAN` (`DS-03 → DS-04`):** Every `DS-03` row MUST carry a non-empty `CandidateID` and `SignalID` whose `CandidateID` exists in `DS-04`.
4. **`MARKET_EDGE_EXECUTED_LINKAGE_ERROR` (`DS-04 [WasExecuted=1] ↔ DS-05a/05b`):** Every executed `DS-04` row (`WasExecuted == 1`) MUST have `SignalAccepted == 1`, `RejectionReason == "ACCEPTED"`, and a 1:1 `(SetupID, CandidateID, SignalID, PositionID)` match in `DS-05a` and `DS-05b`; every `DS-05a`/`DS-05b` setup MUST exist in `DS-04` with `WasExecuted == 1`.
5. **`MARKET_EDGE_V3_INTEGRITY_ERROR` (Non-Fabrication & Causality):** Every non-executed `DS-04` row (`WasExecuted == 0`) MUST have `SetupID == ""`, `PositionID == ""`, `SignalAccepted == 0`, non-empty `RejectionReason != "ACCEPTED"`, valid asymmetric `ReferencePriceType`, and zero leaked values on any incomplete horizon (`Complete_<H> == 0`).
6. **`RX_ID_PROPAGATION_MISMATCH` (`DS-05a ↔ DS-05b ↔ DS-05c`):** `CandidateID`, `SignalID`, and `PositionID` MUST propagate identically across `RX_Features`, `RX_Labels`, and every lifecycle event row in `RX_SetupLifecycleEvents` for each `SetupID`.
7. **`POS_OPEN_ID_PROPAGATION_MISMATCH` & `STEP_PLACEMENT_ID_PROPAGATION_MISMATCH` (`DS-06` & `DS-07 ↔ DS-05a`):** Every leg row in `PositionOpenDataset` (`DS-06`) and `StepPlacementResearch` (`DS-07`) MUST match its parent setup's `(SetupID, CandidateID, SignalID)` in `DS-05a`.

---

## 5. Cross-Phase A/B Comparison Guarantee (`Phase 2.2` vs `Phase 2.3`)

`scripts/compare_backtest_runs.py` automatically detects a Phase `2.2` baseline vs Phase `2.3` candidate run pair (`cross_phase_2_3_mode = True`) and enforces:
- **Exact Trading Invariance:** `DS-06b`, `DS-06c`, `DS-06d`, `DS-06e`, `DS-06f`, `DS-08`, and all 219 EA `inputs` + 13 test conditions + setup counts/outcomes/step sequences/total realized PnL must match **100% identically**.
- **Shared-Column 1:1 Projection:** On `DS-02`, `DS-03`, `DS-05a`, `DS-06`, and `DS-07`, the comparator verifies the **exact** expected additive V3 columns exist at the tail and checks **every single shared V2 cell 1:1** (`0` cell differences allowed!).
- **RX Label-Fix Projection (`DS-05b`):** Verifies exact `+2` tail ID columns and checks every non-label-fix column (including `SetupID`, `PositionID`, `FinalEvent`, `FinalProfit`, `MaxStep`, `ReachedStep2..5`, `IsFinalized`, `IsCensored`) **1:1** while allowing ONLY the 9 intentional RX-fix columns (`EventPath`, `HitTP1..3`, `HitEMA200`, `IsExternalClose`, `CloseTime`, `ClosePrice`, `BarsHeld`).
- **Intentional Upgrade Classification:** Marks `DS-04` (`0 → N` 396-column MarketEdge V3 rows) and `DS-05c` (enriched broker TP lifecycle events + 3 ID columns) as `INTENTIONAL_PHASE_2_3_UPGRADE` while enforcing full `PHASE_2_3_STRICT` verification on the candidate run.
