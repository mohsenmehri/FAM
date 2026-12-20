# FAM Phase 2.1.1 — Storage Integrity Hardening Delivery Report

**Branch:** `arena/a9d26105-fam`  
**Exact Patch Target Base:** `7adff724d5d3a3fca39da28beaf4cd96a6a43180` (`FAM v9.243`)  
**Previous Phase 2.1 Baseline (Superseded):** `e68b92e3994555e35a0843c179cc5663385f9c15`  
**Working-Tree `Bot/*.mq5` (`v9.242`):** **UNTOUCHED** (`SHA256 = 614ca712cc3ff6cbad864a9a4013709e2c4f52e7784d086e1401eee3cddfdb38`)  
**Scope Discipline:** Storage & Dataset Integrity ONLY. Zero changes to P1, P2, P3, trading logic, divergence, Gann, ladder/steps, Partial Fill, TP, STOP, BE, `input` declarations/defaults, or Profiler measurement semantics.

---

## 1. Deliverables & Verified Checksums

| Deliverable | Workspace Path | Size | SHA256 |
|---|---|---|---|
| **Standalone Patch against `7adff72`** | `patches/phase_2_1_storage_manifest_7adff72.patch` | `153,065 B` (`2,523` lines, `66` hunks, `+1,722/-151`) | `c87a129ed8d8a311f4a474ffb1ec6d1b3e81271d334719fbc2607c4af30f1616` |
| **Complete Standalone Patched `v9.243` `.mq5` (MetaEditor-ready)** | `deliverables/FAM_v9_243_phase_2_1_1_storage_manifest.mq5` | `2,700,699 B` (`61,960` lines) | `35eb5c8fa583d77ef75e29988fdb3d1e511df995c4d8ffea2596f30094a70f68` |
| **Ground-Truth Independent Schema** | `scripts/dataset_contract_schema.py` | `43,252 B` (`435` lines: 219 inputs + 14 exact CSV schemas) | Verified against `7adff72` & `origin/main:test1/` |
| **Hardened Streaming + SQLite Validator** | `scripts/verify_dataset_contract.py` | Self-contained stdlib Python 3 (`0` `keep_rows`) | Executable CLI (`0` PASS / `1` FAIL) |
| **Executable Automated Test Suite (30 tests)** | `tests/test_verify_dataset_contract.py` | Tests `01`–`25` mandatory + `26`–`30` extra/benchmark/CLI | `30/30 OK` |

**Patch Roundtrip Integrity Proof:**  
`git apply --check --whitespace=error patches/phase_2_1_storage_manifest_7adff72.patch` on clean `7adff724d5d3a3fca39da28beaf4cd96a6a43180` succeeded with **zero warnings and zero errors**, producing an `.mq5` file whose SHA256 (`35eb5c8fa583d77ef75e29988fdb3d1e511df995c4d8ffea2596f30094a70f68`) is **bit-for-bit identical** to `deliverables/FAM_v9_243_phase_2_1_1_storage_manifest.mq5`.

---

## 2. Closure Matrix for All 7 Audit Findings

### Finding 1 — Hardened Independent Python Contract Validator (`scripts/verify_dataset_contract.py` + `scripts/dataset_contract_schema.py`)
- **Independent Schema Authority:** `scripts/dataset_contract_schema.py` embeds the complete 17-dataset catalog (`DS-02` through `DS-09`), all **219 exact EA input names** extracted from `7adff72`, and the **exact 1,808 column names in exact order** for all 14 CSV datasets (`55, 31, 303, 463, 33, 8, 483, 76, 279, 7, 11, 20, 28, 11` columns).
- **Zero Blind Trust of Manifest:** `derive_mandatory_datasets()` independently determines mandatory DatasetIDs from `schema_version`, `is_tester`, `inputs`, `trade_summary`, and physical files on disk:
  - Rejects `files=[]` (`EMPTY_FILES_LIST`).
  - Rejects duplicate `dataset_id` (`DUPLICATE_DATASET_ID`) and duplicate `filename` (`DUPLICATE_FILENAME`).
  - Rejects omitted catalog/mandatory entries (`MISSING_CATALOG_DATASET_ENTRIES`, `MISSING_MANDATORY_DATASET`).
  - Rejects mandatory datasets marked `expected=false` (`MANDATORY_DATASET_MARKED_NOT_EXPECTED`).
  - Rejects missing physical files including `PERF_AUDIT` (`MISSING_PHYSICAL_FILE`) and mismatched physical byte sizes (`FILE_SIZE_MISMATCH`).
  - Rejects extra unlisted files in the run directory (`UNLISTED_EXTRA_FILE`).
  - Rejects wrong column names (`HEADER_COLUMN_NAME_MISMATCH`), wrong column order (`HEADER_COLUMN_ORDER_MISMATCH`), and wrong column counts (`HEADER_COLUMN_COUNT_MISMATCH`).
  - Rejects missing or unknown EA inputs (`MISSING_REQUIRED_INPUTS`, `UNEXPECTED_EXTRA_INPUTS`).
  - Rejects actual CSV row counts diverging from Manifest `rows_written` / `data_rows` (`ROW_COUNT_MISMATCH`).
  - Rejects nonzero `write_errors_total` / per-file `write_errors` (`NONZERO_WRITE_ERRORS`, `FILE_WRITE_ERRORS`), nonzero `copy_errors_total` / `copy_verified!=true` (`NONZERO_COPY_ERRORS`, `FILE_COPY_NOT_VERIFIED`), and `flushed_and_closed!=true` (`FILE_NOT_FLUSHED_CLOSED`).
  - Rejects wrong/foreign `RunID` in `DivergenceCandidates`, `GannSignal`, `RX_Features`, `RX_Labels`, `RX_SetupLifecycleEvents`, and `RX_Manifest` — including exact `RX_<run_id>` prefix enforcement — even when a foreign file internally contains only 1 distinct `RunID` (`RUNID_MISMATCH`, `FILENAME_RUNID_MISMATCH`).

### Finding 2 — Per-Dataset Verified Write Counters in MQL5
- Introduced `struct SFAMDatasetWriteStats` tracking `filename`, `rows_attempted`, `rows_written`, `rows_failed`, `write_errors`, `header_written`, `open_failed`, and `flushed_and_closed` independently for every dataset (`g_fam_st_div`, `g_fam_st_gann`, `g_fam_st_me`, `g_fam_st_rx_feat`, `g_fam_st_rx_lbl`, `g_fam_st_rx_evt`, `g_fam_st_rx_mf`, `g_fam_st_rx_html`, `g_fam_st_po`, `g_fam_st_sp`, `g_fam_st_s1c`, `g_fam_st_s1cs`, `g_fam_st_pois`, `g_fam_st_posum`, `g_fam_st_prof`, `g_fam_st_cf`, `g_fam_st_c2m2`, plus `g_fam_perf_*`).
- **Zero RAM-count shortcuts:** Every `rows_written` counter increments **only** after `FileWrite(...) > 0` or `FileWriteString(...) > 0` returns success via `FAMRun_RecordRowWrite(...)`.
- Converted `ReferenceResearchWriteCandidate` (`L16879`) and `Step1ComparisonWriteMetric` (`L19753`) from `void` to `bool` returning `(FileWrite(...) > 0)` / `(FileWriteString(...) > 0)`.
- Checked all 26 `FileWriteString` calls in `ExportPositionOpenSummaryReport` via `FAMRun_WriteTextChecked(...)`.
- Checked every header write (`FAMRun_RecordHeaderWrite`), every open failure (`FAMRun_RecordOpenFail`), and enforced `FileFlush` + `FileClose` before setting `flushed_and_closed = true`.
- Preserved `FAMPerfReport` measurement, timing, histogram, and `Print` logic 100% unchanged while recording its already-checked `FileWrite(...) == 0` results into `g_fam_perf_rows_attempted/written/failed`.

### Finding 3 — Atomic Manifest Write & Storage vs Run-Completion Separation
- **Checked Writes & Temp-File Protocol (`FAMRun_WriteManifestFile`):**
  1. Every JSON write passes through `FAMRun_WriteChecked(h, str, bytes_written)` checking `FileWriteString > 0`.
  2. Writes exclusively to `FAM_RunManifest_<RunID>.json.tmp`, flushes, and closes.
  3. Re-opens `*.tmp` in binary mode (`FAMRun_VerifyJsonFileFraming`) to verify `size >= 64`, opening byte `'{'`, and final non-whitespace byte `'}'`.
  4. Replaces `FAM_RunManifest_<RunID>.json` via `FileCopy(mf_tmp, FILE_COMMON, mf_final, FILE_COMMON | FILE_REWRITE)` and verifies final byte size equals `tmp_sz` before deleting `*.tmp`.
  5. On any failure, deletes corrupt `*.tmp` (or retains it on replace error for forensics), **preserves the prior `INCOMPLETE` manifest**, logs `FAM_MANIFEST_ERROR|Stage=...|...` to Journal, returns `false`, and `FAMRun_Finalize` prints `FAM_RUN_FINALIZE_ERROR|...|StorageStatus=INCOMPLETE`.
- **Complete Pre-`COMPLETE` Verification (`FAMRun_Finalize`):** Verifies claim ownership, `init_succeeded`, deinit reason, `write_errors == 0`, `copy_errors == 0`, `PERF_AUDIT` execution + copy + byte size, `CF_Events` copy + byte size (when attempted), all 5 `RX_*` deliverables (`Features`, `Labels`, `SetupLifecycleEvents`, `Manifest`, `DatasetQualityReport`), `ProfileStats`, `MarketEdge` (when enabled), `Step1_OutcomeComparison*` (when enabled), `PositionOpen*` family (when `total_positions > 0`), and `DivergenceCandidates`/`GannSignal` (when attempted).
- **Explicit Separation of `storage_status` vs `run_completion_status`:**
  - All 6 early `OnInit()` failure returns call `FAMRun_MarkInitFailed(...)`; `g_fam_run_init_succeeded = true` is set only immediately before `return INIT_SUCCEEDED;`.
  - `run_completion_status` explicitly distinguishes:
    - `IN_PROGRESS` (initial manifest)
    - `INIT_FAILED`
    - `MANUAL_STOP_OR_REMOVED` (`REASON_REMOVE`, `REASON_CHARTCLOSE`, `REASON_CLOSE`)
    - `INTERRUPTED_BY_TERMINAL_EVENT` (`REASON_PARAMETERS`, `REASON_CHARTCHANGE`, `REASON_ACCOUNT`, `REASON_RECOMPILE`, `REASON_TEMPLATE`)
    - `NO_BARS_PROCESSED` (`bars_processed == 0`)
    - `UNKNOWN_END_OF_RANGE_ZERO_TRADES` (`bars_processed > 0`, `total_setups == 0`, `total_positions == 0` — legitimate zero-trade run with `storage_status = "COMPLETE"` if all mandatory files pass)
    - `UNKNOWN` (normal deinit with trades; explicitly annotated with `run_completion_note` stating MQL5 cannot query Strategy Tester's configured `ToDate` inside the EA).

### Finding 4 — Hardened `RunID` Isolation & Fail-Closed Storage Guard
- `FAMRun_Init()` verifies `FolderCreate("FAM_Runs", FILE_COMMON)`, `FolderCreate("FAM_Runs\\<RunID>", FILE_COMMON)`, exclusive non-shared claim file creation (`.fam_run_claim.lock` opened without `FILE_SHARE_READ` or `FILE_SHARE_WRITE`), mandatory read-back ownership verification (`FAMRun_VerifyClaimOwnership`), initial `INCOMPLETE` manifest write verification, and post-manifest re-verification of claim ownership across up to 1,000 attempts.
- **Fail-Closed Guarantee (No Root `FILE_COMMON` Fallback):** If `FAMRun_Init()` cannot claim and verify an isolated run folder, it sets `g_fam_run_storage_blocked = true`, `g_fam_run_active = false`, increments `g_fam_run_write_errors`, and logs `FAM_RUN_INIT_CRITICAL_FAIL`. Every `FILE_COMMON` writer (`SafeOpenCSV`, `SafeOpenHTML`, `SafeOpenAppend`, `ReferenceResearchOpenCsv`, `RX_ExportAll`, `ExportPositionOpenSummaryReport`, `C2M2_LogStep34Decision`, `CopyFileToCommonFiles`, `SS_SavePngBytesToFiles`, `ExportToExcel`) calls `FAMRun_StorageAllowed()` and refuses to write into shared root `FILE_COMMON` in Tester mode. Live mode (`!MQLInfoInteger(MQL_TESTER)`) remains 100% unchanged.
- **Honest Concurrency Disclaimer:** Because MQL5 lacks POSIX `O_CREAT | O_EXCL` or Win32 `CreateFile(..., CREATE_NEW)` primitives, the exclusive-handle + read-back owner-token protocol substantially narrows concurrent-agent collision windows and detects overwrites, but **does not claim a mathematically proven zero-race guarantee** under arbitrary concurrent Windows filesystem scheduling across multiple Tester Agents.

### Finding 5 — 12-Year Python Scalability (Streaming + Temporary SQLite)
- Completely eliminated `keep_rows=True` and all in-memory CSV row storage.
- `stream_validate_csv()` validates header, dialect, row column counts, and `RunID` in a single forward pass, batch-inserting only compact primary/join keys (`5,000` rows per transaction) into a temporary on-disk SQLite database configured with `PRAGMA temp_store=FILE` and `PRAGMA cache_size=-16000` (~16 MB cap), cleaned up deterministically in `finally:`.
- **Real Measured Scalability Benchmarks (this sandbox, Python 3 stdlib):**

| Benchmark Fixture | Total CSV Rows | On-Disk Size | Wall Time | Peak Python Heap (`tracemalloc`) | Peak Process OS RSS (`ru_maxrss` / `VmHWM`) | Result |
|---|---:|---:|---:|---:|---:|---|
| Unit Test #29 (`12,000` setups) | `168,075` | `51.44 MB` | `10.28 s` | **`1.46 MB`** | *(in shared test runner)* | **PASS** |
| Dedicated Fresh-Process 12-Year Scale (`36,000` setups) | **`504,075`** | **`154.46 MB`** | **`30.84 s`** | **`1.48 MB`** | **`32.39 MB`** (`33,168 kB`) | **PASS** |

Peak Python heap remained flat (`1.43 MB` → `1.46 MB` → `1.48 MB`) as dataset size scaled from `42.85 MB` to `154.46 MB` (`504,075` wide rows up to 483 columns), and total OS process RSS (`32.39 MB`) stayed nearly **5× smaller** than the CSV files on disk.

---

## 3. Automated Test Suite Results (`tests/test_verify_dataset_contract.py`)

Command executed:
```bash
python3 -m unittest -v tests/test_verify_dataset_contract.py
```
Result: **`Ran 30 tests in 11.669s — OK`**

| # | Test Name | Expected | Observed |
|---:|---|---|---|
| 01 | `test_01_valid_complete_run` | PASS | `ok` (PASS) |
| 02 | `test_02_empty_files_list` | FAIL `[EMPTY_FILES_LIST]` | `ok` |
| 03 | `test_03_missing_mandatory_entry` | FAIL `[MISSING_CATALOG_DATASET_ENTRIES]` | `ok` |
| 04 | `test_04_missing_physical_file` | FAIL `[MISSING_PHYSICAL_FILE]` | `ok` |
| 05 | `test_05_duplicate_dataset_id` | FAIL `[DUPLICATE_DATASET_ID]` | `ok` |
| 06 | `test_06_wrong_runid_in_divergence` | FAIL `[RUNID_MISMATCH]` | `ok` |
| 07 | `test_07_wrong_runid_in_gann` | FAIL `[RUNID_MISMATCH]` | `ok` |
| 08 | `test_08_wrong_runid_in_rx` | FAIL `[RUNID_MISMATCH]` | `ok` |
| 09 | `test_09_truncated_csv` | FAIL `[TRUNCATED_OR_MALFORMED_CSV]` | `ok` |
| 10 | `test_10_wrong_column_names` | FAIL `[HEADER_COLUMN_NAME_MISMATCH]` | `ok` |
| 11 | `test_11_wrong_column_order` | FAIL `[HEADER_COLUMN_ORDER_MISMATCH]` | `ok` |
| 12 | `test_12_wrong_row_count` | FAIL `[ROW_COUNT_MISMATCH]` | `ok` |
| 13 | `test_13_missing_physical_profiler_file` | FAIL `[MISSING_PHYSICAL_FILE]` | `ok` |
| 14 | `test_14_manifest_status_incomplete` | FAIL `[MANIFEST_STATUS_NOT_COMPLETE]` | `ok` |
| 15 | `test_15_nonzero_write_errors` | FAIL `[NONZERO_WRITE_ERRORS]` | `ok` |
| 16 | `test_16_nonzero_copy_errors` | FAIL `[NONZERO_COPY_ERRORS]` | `ok` |
| 17 | `test_17_duplicate_setup_id` | FAIL `[DUPLICATE_PRIMARY_KEY]` | `ok` |
| 18 | `test_18_orphan_setup_id` | FAIL `[ORPHAN_SETUP_ID_POSITION_OPEN]` | `ok` |
| 19 | `test_19_wrong_step_counts` | FAIL `[STEP_COUNT_MISMATCH]` | `ok` |
| 20 | `test_20_missing_required_input` | FAIL `[MISSING_REQUIRED_INPUTS]` | `ok` |
| 21 | `test_21_mandatory_dataset_expected_false` | FAIL `[MANDATORY_DATASET_MARKED_NOT_EXPECTED]` | `ok` |
| 22 | `test_22_corrupted_json` | FAIL `[CORRUPTED_MANIFEST_JSON]` | `ok` |
| 23 | `test_23_mismatched_file_sizes` | FAIL `[FILE_SIZE_MISMATCH]` | `ok` |
| 24 | `test_24_legitimate_zero_trade_run` | PASS (`UNKNOWN_END_OF_RANGE_ZERO_TRADES`) | `ok` (PASS) |
| 25 | `test_25_legacy_test1_compatibility` | PASS (`origin/main:test1/`: 92 setups, 175 pos, `{92,53,20,7,3}`) | `ok` (PASS) |
| 26 | `test_26_extra_unlisted_file_rejected` | FAIL `[UNLISTED_EXTRA_FILE]` | `ok` |
| 27 | `test_27_not_flushed_and_closed_rejected` | FAIL `[FILE_NOT_FLUSHED_CLOSED]` | `ok` |
| 28 | `test_28_aborted_run_completion_status_rejected` | FAIL `[INVALID_RUN_COMPLETION_STATUS]` | `ok` |
| 29 | `test_29_streaming_scalability_memory_benchmark` | PASS (`168,075` rows, `51.44 MB`, peak heap `1.46 MB`) | `ok` |
| 30 | `test_30_cli_exit_codes` | CLI exit `0` (PASS) & `1` (FAIL) | `ok` |

---

## 4. Trading-Logic Invariance & Static Safety Audit Report

Mechanical AST/body diff comparing `7adff724d5d3a3fca39da28beaf4cd96a6a43180` against `deliverables/FAM_v9_243_phase_2_1_1_storage_manifest.mq5`:

- **Total top-level functions in `7adff72`:** `1,168`
- **Byte-for-byte IDENTICAL unchanged functions:** **`1,135 / 1,168`** (including 100% of signal detection, divergence pattern scoring, Gann fan computation, ladder step multipliers, Partial Fill, TP/STOP/BE management, external close handling, account stop checks, C2M2 veto logic, and setup/record finalizers).
- **Removed functions:** `0`
- **Modified functions (`33`, strictly storage/export/lifecycle/observational):**
  - File open/guard helpers (4): `SafeOpenCSV`, `SafeOpenHTML`, `SafeOpenAppend`, `ExportToExcel`
  - Divergence & Gann CSV exporters (5): `ReferenceResearchRunId`, `ReferenceResearchOpenCsv`, `ReferenceResearchWriteCandidate`, `ReferenceResearchLogCandidates`, `GannResearchExportAtSignal`
  - MarketEdge & RX exporters (5): `ME_ExportCSV`, `RX_BeginRun`, `RX_Event`, `RX_CaptureStep1Snapshot`, `RX_ExportAll`
  - PositionOpen / Step1 / Profile exporters (8): `ExportProfileStatisticsCSV`, `ExportPositionOpenDatasetCSV`, `ExportStep1OutcomeComparisonCSV`, `Step1ComparisonWriteMetric`, `ExportStep1OutcomeComparisonSummaryCSV`, `ExportStepPlacementResearchCSV`, `ExportPositionOpenIndicatorStatsCSV`, `ExportPositionOpenSummaryReport`
  - Counterfactual & C2M2 loggers (2): `CF_LogEvent`, `C2M2_LogStep34Decision`
  - Screenshot path/counter helpers (4): `CopyFileToCommonFiles`, `SS_SavePngBytesToFiles`, `CaptureStopScreenshotInternal`, `CaptureWinScreenshotForSetup`
  - Profiler observational capture (2): `FAMPerfStart`, `FAMPerfReport` *(zero change to timers, buckets, counters, or `Print` output)*
  - Lifecycle hooks (3): `OnInit` (`FAMRun_Init()`, 6 `FAMRun_MarkInitFailed(...)` hooks, `g_fam_run_init_succeeded=true`), `OnDeinit` (`CF_Close()`, `FAMRun_SnapshotPreCleanupStats()`, `FAMRun_Finalize(reason)`), `OnTick` (3-line new-bar timestamp/counter update strictly inside `if(cur_bar != last_bar)`, zero `Print`).
- **Added functions (`30`):** `FAMRun_*` (28) + `CF_Reset` + `CF_Close` + `struct SFAMDatasetWriteStats`.
- **All `260` `input` & `input group` declarations (`219` inputs):** **100% BYTE-IDENTICAL**.
- **Static MQL5 safety checks:**
  - Balanced delimiters `{ }`, `( )`, `[ ]`: `(0, 0, 0)`
  - Zero `MathSrand` / `MathRand` calls added
  - Zero `Print(` calls added in `OnTick`
  - Zero unsuffixed >32-bit decimal integer literals added
  - All 30 `FAMRun_*` / `CF_*` functions defined before every call site
  - Simulated JSON output from `FAMRun_WriteManifestFile` parsed cleanly as RFC-8259 JSON (`42` top-level keys, `219` inputs, `17` file entries)

---

## 5. Honest Unverified Runtime Scope (`UNKNOWN` Until MetaEditor / MT5 Run)

Because this Linux sandbox has neither MetaEditor nor MetaTrader 5 Strategy Tester installed, the following runtime items remain **`UNKNOWN` (unverified)** until executed by the user in Windows MetaEditor / MT5:
1. Actual MetaEditor compilation of `deliverables/FAM_v9_243_phase_2_1_1_storage_manifest.mq5` (`0 errors, 0 warnings` expected from static checks, not yet compiled by MetaEditor).
2. Live MT5 Strategy Tester runtime wall-clock speed and real trade-for-trade equivalence vs stock `7adff72` (expected identical based on static invariance of all trading functions, not yet runtime-tested in MT5).
3. Multi-agent concurrent claim-lock behavior under real MT5 Windows local/remote Tester Agents.

**Recommended Next Step for User:** Download `deliverables/FAM_v9_243_phase_2_1_1_storage_manifest.mq5`, compile in MetaEditor, run a Strategy Tester validation pass, and verify the generated `FILE_COMMON\FAM_Runs\<RunID>\` directory using `python3 scripts/verify_dataset_contract.py <run_folder>`.
