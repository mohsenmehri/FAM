# FAM v9.243 — Phase 2.3 Root Cause Analysis & Phase 2.2 Real MT5 A/B Audit

**Date:** 2026-12-20  
**Branch:** `arena/a9d26105-fam`  
**Audited Real MT5 Commit:** `origin/main@0eea828` (`Files` = Phase 2.2 vs `Files2/Files` = Phase 2.1.2)  
**Baseline EA Audited:** `deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5` (`62,642` lines, `SHA256=5cdf370a5a90d91717c11c9d5adec5268b1f9a85dde6336aced6b592d1aed197`)

---

## 1. Stage A — Real MT5 Strategy Tester A/B Audit (Phase 2.1.2 vs Phase 2.2)

Before designing Phase 2.3, both real Windows MT5 Strategy Tester runs committed to `origin/main@0eea828` were audited independently using `scripts/verify_dataset_contract.py` and `scripts/compare_backtest_runs.py` (extended with all 13 comparable test-condition checks).

### 1.1 Run Metadata & Test Condition Equivalence

| Condition | Phase 2.1.2 (`Files2/Files`) | Phase 2.2 (`Files`) | Match |
|---|---|---|---|
| **RunID** | `20140305_000000_T333865031_U537_A42298BB9_XAUUSD_PERIOD_M1` | `20140305_000000_T333865031_U537_A42298BB9_XAUUSD_PERIOD_M1` | Exact |
| **Symbol / Timeframe** | `XAUUSD` / `PERIOD_M1` (`digits=2`, `point=0.01`) | `XAUUSD` / `PERIOD_M1` (`digits=2`, `point=0.01`) | Exact |
| **Processed Window** | `2014.03.05 00:00:00` → `2014.05.21 23:59:00` (`70,489` bars) | `2014.03.05 00:00:00` → `2014.05.21 23:59:00` (`70,489` bars) | Exact |
| **Deposit / Currency / Mode** | `$10,000 USD` / `TESTER_NONVISUAL` | `$10,000 USD` / `TESTER_NONVISUAL` | Exact |
| **EA Inputs (`219` parameters)** | Identical | Identical | **219 / 219 Exact** |
| **Manifest Status** | `COMPLETE` (`storage_status=COMPLETE`, `write_errors=0`) | `COMPLETE` (`storage_status=COMPLETE`, `write_errors=0`) | Exact |

### 1.2 Full Dataset & Artifact Equivalence Verdict: **PASS — 100% EQUIVALENT**

All 13 CSV datasets, summary TXT, and all 8 rendered MTF chart PNG screenshots matched **100%** (only non-blocking warning: Git CRLF `\r` line-ending normalization during repo checkout):

| Dataset ID | Dataset | Rows (v2.1.2) | Rows (v2.2) | Cell Diffs | Status |
|---|---|---:|---:|---:|---|
| `DS-02` | `DivergenceCandidates` | 19,269 | 19,269 | 0 | **MATCH** |
| `DS-03` | `GannSignal` | 504 (84 signals × 6 TFs) | 504 | 0 | **MATCH** |
| `DS-04` | `MarketEdge` | **0** | **0** | 0 | **MATCH (DEFECTIVE — 0 rows!)** |
| `DS-05a` | `RX_Features` | 70 | 70 | 0 | **MATCH** |
| `DS-05b` | `RX_Labels` | 70 | 70 | 0 | **MATCH (DEFECTIVE — see §3!)** |
| `DS-05c` | `RX_SetupLifecycleEvents` | 200 | 200 | 0 | **MATCH** |
| `DS-06` | `PositionOpenDataset` | 128 | 128 | 0 | **MATCH** |
| `DS-07` | `StepPlacementResearch` | 128 | 128 | 0 | **MATCH** |
| `DS-06b` | `Step1_OutcomeComparison` | 44 | 44 | 0 | **MATCH** |
| `DS-06c` | `Step1_OutcomeComparison_Summary` | 42 | 42 | 0 | **MATCH** |
| `DS-06d` | `PositionOpenIndicatorStats` | 660 | 660 | 0 | **MATCH** |
| `DS-06f` | `ProfileStats` | 4 | 4 | 0 | **MATCH** |
| `DS-08` | `CF_Events` | 70 | 70 | 0 | **MATCH** |
| `DS-06e` | `PositionOpenSummary` (TXT) | — | — | 0 | **SHA256 IDENTICAL** |
| Screenshots | 8 × `1600×3690` PNGs | 8 | 8 | 0 | **RFC-2083 VALID & BIT-IDENTICAL** |

**Baseline Trading Invariants (Immutable Reference for Phase 2.3 A/B Verification):**
- Divergence candidates: **19,269** rows across **8,606** distinct M1 bars (`19,269 / 19,269` unique deterministic `CandidateID` keys verified empirically on this exact CSV!).
- Gann signals: **84** signals (`504` TF rows = `84 × 6`), with **100% (84/84)** bar+side+pivot alignment to `DivergenceCandidates`.
- Executed setups: **70** setups (`step1=70, step2=33, step3=15, step4=7, step5=3`, total **128** positions), **68 TP / 2 STOP**, realized PnL **`-458.80 USD`**, with **100% (70/70)** alignment to `GannSignal` and `DivergenceCandidates`.

### 1.3 Empirical Phase 2.2 Performance Baseline (`PERF_AUDIT_V1` vs `PERF_AUDIT_V2`)

| Metric | Phase 2.1.2 (Measured) | Phase 2.2 (Measured) | Observed Impact |
|---|---:|---:|---|
| `OnTick` total | `272.30 s` | `9.56 s` | **28.5× faster** |
| `ReferenceResearchLogCandidates` | `251.59 s` | `1.29 s` | **195× faster** |
| `FileOpen` op count | `19,335` | `109` | **−99.4% syscalls** |
| `DivStream` flushes / flush time | — | `79` flushes / `5.98 ms` total | Bounded `128 KB` / `256` rows |
| `GannComputeFanForRates` | `528` calls / `~98 ms` | `528` calls / `98.3 ms` (`186.2 µs` avg) | Confirms M1-only Gann per candidate bar (`8,606` bars) costs `~1.6 s` total |

---

## 2. Stage B.1 — Root Cause Analysis: Why `MarketEdge` (`DS-04`) Produced Zero Rows

### 2.1 Primary Root Cause: Orphaned Collector With Zero Production Callers

Static full-text call-graph analysis of `deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5` (and untouched original `Bot/*.mq5`) proved beyond doubt that **Fast Mode (`inp_fast_backtest_mode`) was completely innocent**:

| Function | Defined In Phase 2.2 EA? | Callers In Entire 62,642-Line Codebase |
|---|---|---|
| `ME_Initialize()` | Yes (called inside `OnInit`) | 1 (`OnInit`) |
| `ME_RegisterConfirmedDivergence(...)` | Yes | **0 callers (DEAD CODE)** |
| `ME_MarkExecuted(...)` | Yes | **0 callers (DEAD CODE)** |
| `ME_UpdateOnNewClosedBar()` | Yes | 1 (`OnTick` — always iterated an empty `g_me_count == 0` array) |
| `ME_CensorActiveOnDeinit()` | Yes | 1 (`OnDeinit` — always saw `g_me_count == 0`) |
| `ME_ExportCSV()` | Yes | 1 (`OnDeinit` — wrote header-only 303-column CSV with 0 data rows) |

Because neither `ReferenceResearchProcessPivot` / `ReferenceResearchProcessClosedBar` nor `CreateSetupWithPrediction` / `ReferenceHandleSignal` ever invoked `ME_RegisterConfirmedDivergence()` or `ME_MarkExecuted()`, `g_me_count` remained strictly `0` from `OnInit` through `OnDeinit` on **every** backtest and live run regardless of `inp_fast_backtest_mode`, `inp_div_research_export`, or `inp_enable_market_edge_collector`.

### 2.2 Five Secondary Architectural Defects Discovered in Legacy `ME_*`

Wiring up the old `ME_*` implementation as-is would have broken performance, RAM bounds, and research causality on 12-year M1 backtests (~1M+ candidates):

1. **Silent No-Op Profiler Enum (`FAM_PF_FN_COUNT`):** Legacy `ME_UpdateOnNewClosedBar` and `ME_ExportCSV` used `FAM_PF_FN_COUNT` as a dummy profiler slot, making MarketEdge completely invisible in `PERF_AUDIT`.
2. **Unbounded `O(N)` RAM Accumulation:** Legacy `g_me_records[]` retained every completed candidate in RAM until `OnDeinit`, which on a 12-year M1 run (~1M candidates × ~4.8 KB/struct) would consume **> 4.8 GB RAM** and risk MT5 Tester OOM crashes.
3. **`O(N²)` Linear Scans:** `ME_FindByKey()` scanned the entire growing `g_me_records[]` array linearly on every candidate registration and bar update.
4. **Hardcoded Single 12-Bar Bid-Only Horizon:** Legacy `SMarketEdgeRecord` tracked only `HorizonBars = 12` using Bid OHLC for both BUY and SELL without asymmetric entry/exit spread modeling (`ASK_ENTRY_BID_EXIT` vs `BID_ENTRY_ASK_EXIT`), without multi-horizon evaluation (`5m, 15m, 30m, 60m, 120m, 180m, 240m`), without rejection reason capture, and without M1 Gann context.
5. **Unbuffered Row-by-Row `OnDeinit` Export + Missing `CandidateID`/`SignalID`:** Legacy `ME_ExportCSV` emitted unbuffered rows at shutdown without `MEStream` byte/row telemetry, and could not join deterministically to `DivergenceCandidates`, `GannSignal`, `RX_*`, `PositionOpenDataset`, or `StepPlacementResearch`.

---

## 3. Stage B.2 — Root Cause Analysis: Four `RX_Labels` & `RX_SetupLifecycleEvents` Defects

Auditing the real Phase 2.2 `RX_Labels` (`70` setups) and `RX_SetupLifecycleEvents` (`200` events) revealed **four systemic data-integrity defects** affecting **68 of 70 setups (97.1%)**:

### 3.1 Observed Defect Counts in Real Phase 2.2 Run (`70` Setups)

| Column / Artifact | Observed in Real Phase 2.2 Run | Expected Ground Truth |
|---|---|---|
| `RX_Labels.FinalEvent` | `{'TP': 68, 'STOP': 2}` | `{'TP': 68, 'STOP': 2}` |
| `RX_Labels.IsExternalClose` | **`{'1': 68, '0': 2}` (97.1% WRONG!)** | `{'0': 70}` (all 68 were broker TP hits, not manual/external closes) |
| `RX_Labels.EventPath` | **`{'': 70}` (100% BLANK!)** | Non-empty causal path (e.g. `TP1`, `TP2`, `TP3`, `STOP`) |
| `RX_Labels.HitTP1 / HitTP2 / HitTP3 / HitEMA200` | **`{'0': 70}` on ALL four flags (100% ZERO!)** | `HitTP<k>=1` whenever a setup closed at broker TP on step `<k>` |
| `RX_SetupLifecycleEvents` close events | `EventName="EXT_CLOSE"`, `EventPrice=0.00` on broker TP hits | `BROKER_TP_CLOSE` / `TP<k>_TOUCH` with real broker deal `DEAL_PRICE` & `DEAL_TIME` |

### 3.2 Exact Code-Level Root Causes

1. **Defect #1 — Broker TP Closes Misclassified as `IsExternalClose = 1`:**  
   When MT5's server executes a position's broker Take Profit order (`DEAL_REASON_TP`), the position disappears from open positions before the next EA tick. `HandleExternalClose()` caught the disappeared position and unconditionally passed `is_external = true` into `RX_FinalizeSetup()` without inspecting the closing deal's `HistoryDealGetInteger(deal_ticket, DEAL_REASON)`.
2. **Defect #2 — `EventPath` 100% Blank (`""`):**  
   `CSetupTracker::UpdateEventPath()` had **zero callers** anywhere in the EA, so `g_setups[idx].event_path` remained `""` for every setup at finalization.
3. **Defect #3 — `HitTP1..HitTP3` / `HitEMA200` Always `0` & `RX_RecordFirstTouch` Dead Code:**  
   `RX_RecordFirstTouch()` had **zero callers** anywhere in the EA, so `g_rx_setups[slot].hit_tp1..hit_tp3` and `hit_ema200` were never latched when broker TP closes occurred.
4. **Defect #4 — `ClosePrice = 0.00` and Missing Broker Close Timestamp on External/Broker Closes:**  
   `HandleExternalClose()` recorded `RX_Event(..., "EXT_CLOSE", 0.0, ...)` without querying the closing deal's `DEAL_PRICE` and `DEAL_TIME` from `HistorySelectByPosition(pos_id)`.

### 3.3 Mandatory Isolation Rule (Zero Cross-Dataset Contamination)

In Phase 2.2, `PositionOpenDataset` (`DS-06`) and `StepPlacementResearch` (`DS-07`) read `g_setups[idx].event_path`, `hit_tp1..5`, and `CloseSetupWithReason`'s `evt_str` inside `FinalizeSnapshot()` and `FinalizePositionOpenRecordsForSetup()`.  
To guarantee **100% bit-for-bit invariance** of all existing columns on `DS-06`, `DS-07`, `DS-06b/c/d/e/f`, and `DS-08` during Phase 2.2 vs Phase 2.3 A/B comparison, Phase 2.3 enforces **strict RX-layer isolation**:
- `GetCloseDealInfo()` queries `DEAL_REASON`, `DEAL_PRICE`, and `DEAL_TIME` cleanly without modifying any trade decision or `g_setups[]` fields.
- All 4 fixes execute **exclusively** inside the `RX_*` layer (`RX_RecordFirstTouch` + explicit `rx_is_external`, `rx_close_event`, `rx_event_path`, `rx_close_price`, `rx_close_time` passed to `RX_FinalizeSetup()` strictly **after** `FinalizePositionOpenRecordsForSetup()`).
