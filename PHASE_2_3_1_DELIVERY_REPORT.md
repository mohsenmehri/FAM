# FAM v9.243 — Phase 2.3.1 Independent Research Data Integrity Audit & Hardening Delivery Report

**Branch:** `arena/a9d26105-fam`  
**Contract Phase:** `2.3.1` (`FAM_CONTRACT_PHASE = "2.3.1"`, `V924_MARKET_EDGE_SCHEMA_V3_1`)  
**Sole Final Complete MQ5 Deliverable:** `deliverables/FAM_v9_243_phase_2_3_1_research_integrity.mq5`  
**Automated Verification Suite:** **`74 / 74` PASSED (`0` failed, `0` errors, `0` skipped — including live verification against BOTH real `origin/main` MT5 backtest runs)**

---

## 1. Independent Forensic Audit Findings in Phase 2.3 (`ed34f99`) & Exact Fixes Delivered

A line-by-line forensic audit of Phase 2.3 (`ed34f99`), the verifier (`scripts/verify_dataset_contract.py`), the comparator (`scripts/compare_backtest_runs.py`), the test suite (`tests/test_verify_dataset_contract.py`), and the two real MT5 backtest runs on `origin/main` (`Files/` v2.2 and `Files2/Files/` v2.1.2) uncovered **9 concrete research-integrity & engineering defects** — every single one has been fixed, hardened, and locked down with positive & negative automated tests:

| # | Area | Defect Uncovered in Phase 2.3 (`ed34f99`) | Exact Phase 2.3.1 Fix | Automated Proof |
|---|---|---|---|---|
| **1** | **First-Touch & Target Labels (`DS-05a/b/c`)** | `RX_FinalizeSetup()` / `HandleExternalClose()` inferred `HitTP1..3` from `max_step_reached` on broker TP close (`st_tp==1 -> hit_tp1`), had NO `TP4`/`TP5` features or labels, missed live tick-level `EMA200` touches, recorded no touch prices, and fabricated `TimeCurrent()` when close time was unknown. | Added independent tick-by-tick `RX_TrackTargetTouchesOnTick()` using exact directional exit price (`Bid` for BUY, `Ask` for SELL) to track **TP1, TP2, TP3, TP4, TP5, and EMA200** independently of `MaxStep`; added `TP4, TP5` to `DS-05a` (`467` cols) and `13` columns to `DS-05b` (`48` cols: `HitTP4..5`, `TP4..5Time`, `TP1..5TouchPrice`, `EMA200TouchPrice`, `ClosePrice`, `CloseReasonStatus`, `TouchPriceSource`); removed all `max_step -> TP` inference; added `allow_unknown_time=true` to `RX_Event()` so unknown/censored close times remain `""` with `CloseReasonStatus="UNKNOWN"`; guaranteed chronological `EventPath` starting with `STEP1_OPEN`. | `test_68` (positive decoupled Step-3 TP without TP1 + UNKNOWN close time; 5 negative anti-fabrication tests) |
| **2** | **8-Horizon MarketEdge & Weekend/Gap Contamination (`DS-04`)** | Phase 2.3 had only 7 horizons (omitting `10m`) and counted raw bars across 48-hour weekend closures / data outages while marking horizons `Complete_*=1`. | Upgraded to all **8 horizons** `{5m, 10m, 15m, 30m, 60m, 120m, 180m, 240m}` (`FAM_ME_HORIZON_COUNT = 8`); added per-horizon `BarsObserved_*`, `ElapsedSec_*`, `MaxGapSec_*`, `GapContaminated_*` (`104` horizon cols). Any inter-bar gap `> 900s` marks `GapContaminated_<H>=1`, forces `Complete_<H>=0` with empty excursion values, sets `IsCensored=1` / `CensorReason="MARKET_GAP_CONTAMINATED"`, and releases slots cleanly via `mh_resolved[]` without leaking memory. | `test_69` (positive clean + gap-contaminated; 3 negative horizon/gap tests) |
| **3** | **Bid/Ask & Spread Honesty (`DS-04`)** | Always wrote `PriceSource="BID_OHLC"` while silently approximating Ask from `Bid + bar.spread * _Point`. | Implemented `ME_TickOHLCUpdate()` on `OnTick` to record exact intra-bar **Bid & Ask OHLC** per M1 bar (`PriceSource="ONTICK_BID_ASK_OHLC"`, `SpreadApproximation=0`). Any bar lacking tick capture falls back cleanly and permanently flags `SpreadApproximation=1`, `SpreadApproxBarCount>0`, `PriceSource="BAR_BID_OHLC_PLUS_SPREAD_APPROX"` / `"MIXED_ONTICK_AND_APPROX"`, and `TickDataQuality`. Bare `"BID_OHLC"` is strictly rejected in V3.1. | `test_70` (3 negative Bid/Ask & spread honesty tests) |
| **4** | **5-Timestamp Causality (`DS-04`)** | Did not separately expose or enforce all 5 causal timestamps. | Exposed and machine-enforced **`P3Time <= ConfirmationTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime`** with strict non-fabrication (`SignalTimestamp=""` when no signal; `ExecutionFillTime=""` when `WasExecuted=0`). | `test_71` (5 negative causality & lookahead tests) |
| **5** | **Divergence Coverage & Partial Fills (`DS-02`, `DS-04`, `DS-05c`)** | Winner-only logging obscured multi-combo pivots; partial step fills were not separately logged. | Added `ValidComboCountOnPivot`, `CandidateRankOnPivot`, `RunnerUpQualityScore` to `DS-02` (`59` cols) and `DS-04` (`446` cols); added `STEP2..5_PARTIAL_FILL` lifecycle events in `DS-05c`; strictly enforced non-empty `RejectionReason` on all non-executed rows. | `test_72` (4 negative coverage & rejection-reason tests) |
| **6** | **Profiler Silent No-Ops (`DS-09`)** | `FAM_PF_FN_COUNT` was stuck at `17` even though `37` enums existed — 20 timers silently returned without recording! | Expanded `FAM_PF_FN_COUNT = 45` covering ALL `45` timers (`37` V3 + `8` new timers: `ME_TickOHLCUpdate`, `RX_CaptureStep1Snapshot`, `RX_TrackTargetTouchesOnTick`, `RX_ExportAll`, `CaptureStopScreenshotForSetup`, `CaptureWinScreenshotForSetup`, `RecordPositionOpenBySetup`, `ExportPositionOpenDatasetCSV`) -> **`76` rows** (`45 FN + 6 OP + 25 COUNTER`) in `PERF_AUDIT_V3_1`. | `test_67`, `test_74` |
| **7** | **O(1) Tick-Hot RX Lookup** | `RX_FindSetupSlot()` did linear `O(N)` scans on tick-hot paths. | Added O(1) direct index map `g_rx_setup_slot_map[]` (with safe fallback) so `RX_TrackTargetTouchesOnTick()` stays O(1) even across 10,000+ setups. | `test_74` |
| **8** | **Cross-Phase Comparator `DS-05c` Blind Spot** | `compare_backtest_runs.py` skipped `DS-05c` entirely in cross-phase mode. | Removed `DS-05c` skip; added `_compare_ds05c_shared_trading_events()` strictly comparing exact order, `SetupID`, `Step`, `EventTime`, `EventPrice` (and `PositionID`) across ALL shared trading events (allowing ONLY `TP1..5_TOUCH`, `EMA200_TOUCH`, `STEP2..5_PARTIAL_FILL`); added strict `per_setup_trade_sha256` on `DS-05b`; supports `2.2->2.3`, `2.2->2.3.1`, and `2.3->2.3.1`. | `test_73` (positive `2.2->2.3.1` & `2.3->2.3.1`; 3 negative single-trade drift tests) |
| **9** | **`test_48` Skip & Deliverable Hygiene** | `test_48` skipped because real MT5 runs moved to `Files/` & `Files2/Files/` on `origin/main`; `deliverables/` had multiple old `.mq5` files. | Updated `test_48` to extract and strictly verify BOTH real `origin/main` runs (`v2.1.2` + `v2.2`) AND run live A/B comparison (**`0` skipped tests!**); cleaned `deliverables/` so ONLY ONE final complete `.mq5` file exists on disk (`FAM_v9_243_phase_2_3_1_research_integrity.mq5`). | `test_48`, `test_74` |

---

## 2. Exact Deliverable Inventory & SHA-256 Verification

| Artifact | Lines / Size | SHA-256 | Verification |
|---|---:|---|---|
| **Base `7adff72` (reconstructed)** | — | `8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99` | Exact baseline |
| **Phase 2.2 (`53c6b38` in git)** | — | `5cdf370a5a90d91717c11c9d5adec5268b1f9a85dde6336aced6b592d1aed197` | Verified via `test_58` |
| **Phase 2.3 (`ed34f99` in git)** | — | `46cef0f7e96c340630970719997081d5bbafbd231178a89ae4aad7d1921a1d60` | Verified via `test_66` |
| **`deliverables/FAM_v9_243_phase_2_3_1_research_integrity.mq5`** | **64,401 lines / 2,818,667 B** | **`7e6e8c9f674fba6d41440a29c6da356c063de39c63b003bd8bb7fbdf2fb57815`** | **Sole `.mq5` in `deliverables/`; 0 NUL bytes; exact `260` input lines (`219` params + `41` groups) 100% identical to `7adff72`/v2.2** |
| `patches/phase_2_3_1_incremental_from_2_3.patch` | 81,653 B | Roundtrip-verified bit-for-bit | `patch ed34f99` → exact `7e6e8c9f...` (`test_74`) |
| `patches/phase_2_3_1_incremental_from_2_2.patch` | 193,401 B | Roundtrip-verified bit-for-bit | `patch 53c6b38` → exact `7e6e8c9f...` (`test_74`) |
| `patches/phase_2_3_1_research_integrity_7adff72.patch` | 356,125 B | Roundtrip-verified bit-for-bit | `patch 7adff72` → exact `7e6e8c9f...` |

---

## 3. Real `origin/main` MT5 Backtest Verification (`test_48` — Zero Skips)

Both real MT5 Strategy Tester runs committed on `origin/main` were verified live with the updated Phase 2.3.1 tooling:
- **Baseline (`v2.1.2`):** `origin/main:Files2/Files/FAM_Runs/20140305_000000_T334220125_U510_A42298BB9_XAUUSD_PERIOD_M1` -> **`PASS [PHASE_2_1_2_STRICT]`**
- **Candidate (`v2.2`):** `origin/main:Files/FAM_Runs/20140305_000000_T333865031_U537_A42298BB9_XAUUSD_PERIOD_M1` -> **`PASS [PHASE_2_2_STRICT]`**
- **A/B Equivalence (`compare_backtest_runs.py --verify-contracts`):** **`PASS (100% EQUIVALENT)`** across all 13 CSV datasets (`19,269` DivergenceCandidates, `504` GannSignal, `70` setups, `128` positions, `200` RX events, steps `{70, 33, 15, 7, 3}`, `TP=68`, `STOP=2`, `PnL = -458.80 USD`, `0` diffs; `OnTick` speed `272.30s -> 9.56s`).
- *(Note: When checked out from git on Linux, Windows CRLF files are normalized to LF; `test_48` explicitly verifies that raw LF checkout honestly reports `FILE_SIZE_MISMATCH` without hiding it, and restores CRLF strictly where `len_lf + nl == manifest.file_size_bytes` to verify the exact MT5 disk output.)*

---

## 4. Exact Post-Backtest Verification Commands (For Your Next MT5 Run)

After compiling `deliverables/FAM_v9_243_phase_2_3_1_research_integrity.mq5` in MetaEditor and running the identical XAUUSD M1 backtest in MT5 Strategy Tester:

```bash
# 1. Strict Phase 2.3.1 contract + research integrity + leakage + 76-row profiler verification
python3 scripts/verify_dataset_contract.py /path/to/NEW_PHASE_2_3_1_RUN_DIR

# 2. Strict A/B trading equivalence against your real Phase 2.2 baseline run
#    (NEVER skips DS-05c; enforces exact shared trading events + per_setup_trade_sha256 + additive schema projection)
python3 scripts/compare_backtest_runs.py \
  /path/to/BASELINE_PHASE_2_2_RUN_DIR \
  /path/to/NEW_PHASE_2_3_1_RUN_DIR \
  --verify-contracts \
  --json-out /tmp/phase_2_3_1_ab_report.json

# 3. Full automated regression suite (74 tests, 0 skipped)
python3 -m unittest -v tests/test_verify_dataset_contract.py
```

---

## 5. Immutability Verification Checklist

- [x] `Bot/` completely untouched (`git diff HEAD -- Bot/` empty)
- [x] Strictly **ONE** complete `.mq5` file in `deliverables/` (`FAM_v9_243_phase_2_3_1_research_integrity.mq5`)
- [x] All `260` EA `input` lines (`219` parameters + `41` input groups) 100% identical to `7adff72` and Phase 2.2
- [x] Zero trading logic modifications (`ProcessSignal`, `OpenStepOrder`, `ExecuteMartingaleStep`, `ManagePositions`, `CloseAllPositions`, `CalculateLotSize` byte-identical)
- [x] All 3 unified patches roundtrip-verified bit-for-bit
- [x] **`74 / 74`** automated tests PASS (**`0` skipped, `0` failures, `0` errors**)
