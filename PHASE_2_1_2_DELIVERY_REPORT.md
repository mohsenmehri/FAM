# FAM Phase 2.1.2 Delivery Report & Phase 2.2 Optimization Design Proposal

- **Branch:** `arena/a9d26105-fam` (no merge performed)
- **Phase 2.1.2 Full-Source Base:** `135b6653ee9fa7d03c9bf353d0c417ec0e24d5ca` (incorporating user's MQL5 `__DATETIME__` fix on top of Phase 2.1.1 `6c7027f`)
- **Upstream EA Baseline:** `v9.243` commit `7adff724d5d3a3fca39da28beaf4cd96a6a43180` (`SHA256 = 8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99`)
- **Repository `Bot/*.mq5` (`v9.242`):** Untouched (`SHA256 = 614ca712cc3ff6cbad864a9a4013709e2c4f52e7784d086e1401eee3cddfdb38`)
- **Prior Run Outputs (`origin/main:FAM_Runs/**`, `origin/main:test1/**`):** Untouched; zero errors suppressed or masked.
- **Speed Optimizations Implemented in Phase 2.1.2:** **NONE** (Section 7 contains the quantitative Phase 2.2 design proposal only, awaiting approval).

---

## Deliverables Summary (Single Ready-to-Download MQ5 File)

| Artifact | Path | Details / Checksum |
|---|---|---|
| **Single Complete Downloadable EA (`.mq5`)** | `deliverables/FAM_v9_243_phase_2_1_2_storage_manifest.mq5` | `62,079` lines, `2,706,825` B, `SHA256 = 9ffc40e12b911bd6124b3b06c7e9f950a694d4de4ceb7a00fe0bab968dddb762` *(old `2_1_1` file removed so strictly ONE `.mq5` deliverable exists)* |
| **Synced Standalone Patch vs `7adff72`** | `patches/phase_2_1_storage_manifest_7adff72.patch` | `2,730` lines, `163,893` B, `SHA256 = 4bbe69686339cede43421a5c9bd411b4bb748ec17ff13a6fa5467a362882c3df` |
| **Git Binary-Safe Rule** | `.gitattributes` | `FAM_Runs/** -text` |
| **Independent Contract Schema** | `scripts/dataset_contract_schema.py` | Adds closed `run_completion_status` allowlists + exact 17 `PERF_AUDIT` functions, 6 ops, and 18 histogram bins |
| **Hardened Streaming + SQLite Validator** | `scripts/verify_dataset_contract.py` | Phase 2.1.2 strict verification across all 17 datasets, outcomes/PnL, Profiler rows, `open_failed`/`header_written`, and screenshots |
| **Automated Test Suite** | `tests/test_verify_dataset_contract.py` | **48 / 48 PASS** (`10.726 s`; peak Python heap `1.46 MB` on `168,075` rows / `51.50 MB`) |

---

## 1. Syncing `__DATETIME__` Fix into Standalone Patch & Byte-for-Byte Verification

- Confirmed `deliverables/FAM_v9_243_phase_2_1_2_storage_manifest.mq5` uses `TimeToString(__DATETIME__, TIME_DATE)` and `TimeToString(__DATETIME__, TIME_SECONDS)` with **zero** remaining `__DATE__` or `__TIME__` tokens.
- Regenerated `patches/phase_2_1_storage_manifest_7adff72.patch` directly from exact base `7adff72` (`SHA256 = 8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99`).
- Verified clean roundtrip with `git apply --check --whitespace=error` and `git apply --whitespace=error` on exact `7adff72`:
  - Patched `7adff72` SHA256: `9ffc40e12b911bd6124b3b06c7e9f950a694d4de4ceb7a00fe0bab968dddb762`
  - Deliverable `.mq5` SHA256: `9ffc40e12b911bd6124b3b06c7e9f950a694d4de4ceb7a00fe0bab968dddb762`
  - **Result:** **100% byte-for-byte identical, zero whitespace warnings.**
- Verified mechanical invariance vs `7adff72`:
  - Bracket balance `(0, 0, 0)`; declaration order of all `31` `FAMRun_*`/`CF_*` helpers verified.
  - All `260` `input` & `input group` declarations (`219` inputs + `41` groups) **100% byte-identical** (zero default values altered).
  - **`1,134 / 1,168`** top-level functions byte-identical (`34` modified strictly for I/O/manifest/screenshot scoping, `31` added, `0` removed; zero changes to trading logic, divergence, Gann, partial fills, 5-step ladder, volume management, TP, BE, or STOP).

---

## 2. Complete Decoupling of `storage_status` from `run_completion_status`

### Empirical Root Cause Confirmed on Real MT5 Run
In MetaTrader 5 Strategy Tester, `OnDeinit(const int reason)` receives `REASON_REMOVE` (`1`) **both** when the backtest reaches the configured `ToDate` naturally **and** when the user manually presses Stop. MQL5 exposes no API to inspect the Strategy Tester's configured `ToDate`.

### Phase 2.1.2 MQL5 Semantics (`FAMRun_ClassifyRunCompletion` & `FAMRun_Finalize`)
- **`storage_status`** is now computed **strictly and solely** from storage/export integrity:
  - Claim ownership lock verified (`CLAIM_OWNERSHIP_LOST`)
  - `write_errors == 0`, `copy_errors == 0`, `png_write_errors == 0`
  - Every mandatory dataset exists, non-empty, `open_failed == false`, `header_written == true` (for CSVs), `rows_failed == 0`, `rows_written == rows_attempted`, `flushed_and_closed == true`, `copy_verified == true`
  - `PERF_AUDIT` and `CF_Events` (when attempted) verified byte-for-byte (`src_bytes == dst_bytes > 0`)
- **`run_completion_status`** is computed independently of disk health:
  - `!is_final` → `"IN_PROGRESS"`
  - `!init_succeeded || deinit_reason == REASON_INITFAILED` → `"INIT_FAILED"`
  - `bars_processed <= 0` → `"NO_BARS_PROCESSED"`
  - `REASON_PARAMETERS / CHARTCHANGE / ACCOUNT / RECOMPILE / TEMPLATE` → `"INTERRUPTED_BY_TERMINAL_EVENT"`
  - `REASON_CHARTCLOSE / CLOSE` or `(!g_testing && REASON_REMOVE)` → `"MANUAL_STOP_OR_REMOVED"`
  - `g_testing && (deinit_reason == REASON_REMOVE || deinit_reason == REASON_PROGRAM)`:
    - If `total_setups == 0 && total_positions == 0` → `"UNKNOWN_END_OF_RANGE_ZERO_TRADES"`
    - Otherwise → `"UNKNOWN"` (explicitly refusing to falsely certify full date-range completion!)
- **Result in Strategy Tester when `REASON_REMOVE=1` and all files are healthy:**
  - `storage_status = "COMPLETE"`
  - `status = "COMPLETE"`
  - `run_completion_status = "UNKNOWN"` (or `"UNKNOWN_END_OF_RANGE_ZERO_TRADES"` on 0-trade runs)
  - `incomplete_reasons = []`
- **Honest Non-Completion Guarantee:** Never labels a manual stop or unverified backtest as definitively covering the entire configured date range (`"COMPLETE"` is explicitly forbidden as a `run_completion_status` value in both MQL5 and the Python validator).

---

## 3. `.gitattributes` Rule (`FAM_Runs/** -text`)

- Added `.gitattributes` at repository root with:
  ```gitattributes
  FAM_Runs/** -text
  ```
- Prevents Git `core.autocrlf=true` on Windows from stripping `\r` bytes from future committed `FAM_Runs/**` CSV/JSON artifacts, preserving exact `file_size_bytes` parity with `FAM_RunManifest_<RunID>.json`.
- Prior real MT5 run outputs in `origin/main:FAM_Runs/...` were NOT modified, and the validator continues to report real `FILE_SIZE_MISMATCH` errors without hiding or relaxing byte-size verification (proven in `test_48`).

---

## 4. Python Validator Hardening & 48 Automated Tests

All audit gaps identified in Phase 2.1.1 have been closed in `scripts/dataset_contract_schema.py` and `scripts/verify_dataset_contract.py` while preserving single-pass streaming + temporary SQLite bounded-RAM architecture:

| Audit Gap Closed | Enforcement Implemented | Automated Test(s) |
|---|---|---|
| `stop_count = 999` for 4 setups | Enforces `tp + stop + eot + other == total_setups == actual RX setups` AND exact `RX_Labels` count match (`OUTCOME_COUNT_SUM_MISMATCH`, `STOP_COUNT_MISMATCH`) | `test_31` |
| Missing `run_completion_status` or `storage_status` | Both keys added to mandatory top-level manifest keys (`MISSING_MANIFEST_KEY`) | `test_32`, `test_44` |
| `run_completion_status = "INVALID_VALUE"` / `"COMPLETE"` | Closed allowlist: passing values strictly `{"UNKNOWN", "UNKNOWN_END_OF_RANGE_ZERO_TRADES"}`; rejects any unknown/invented value (`UNKNOWN_RUN_COMPLETION_STATUS`) & non-zero trades with `ZERO_TRADES` (`ZERO_TRADES_STATUS_MISMATCH`) | `test_33`, `test_47` |
| Changing all `FUNCTION` `record_type` to `"XXXXXXXX"` | Validates every row's `record_type ∈ {"FUNCTION", "OP"}` (`PERF_AUDIT_INVALID_RECORD_TYPE`), exact 17 canonical Profiler function names + order (`PERF_AUDIT_FUNCTION_SET_MISMATCH`), exact 6 canonical OP names + order (`PERF_AUDIT_OP_SET_MISMATCH`), exact 23 rows, symbol/timeframe binding, non-negative metrics, and 18-bin `hist_counts` sum == `calls` | `test_34`, `test_35`, `test_36`, `test_37` |
| Exact `tp_count` / `stop_count` / `eot_count` / `other_closed_count` / `censored_count` & `total_realized_pnl` vs `RX_Labels` | Ported MQL5's exact `NormalizeEventToken` / `NormalizeEventString` / `OS_GetFinalToken` / `OS_IsStopToken` / `OS_IsTargetToken` into streaming `DS-05b` validation; excludes `IsCensored=1` / `EOT_OPEN` / `EA_STOPPED_OPEN` from realized PnL; enforces `abs(manifest_pnl - csv_pnl_sum) <= (0.005 * non_eot_rows + 1e-6)` (exact bound for 2-decimal `DoubleToString(final_profit, 2)` formatting) | `test_38`, `test_39`, `test_48` |
| `open_failed` & `header_written` per file entry | MQL5 Phase 2.1.2 now emits `"open_failed"` (bool) on all 17 entries and `"header_written"` (bool on 14 CSVs, `null` on 3 non-CSVs); validator rejects `open_failed == true`, `header_written != true` on CSVs, and missing fields on `2.1.2` manifests | `test_40`, `test_41`, `test_42` |
| Independent `storage_status = COMPLETE` with Tester `deinit_reason = 1` | Verified end-to-end PASS when `deinit_reason = 1`, `storage_status = COMPLETE`, `run_completion_status = UNKNOWN` | `test_43` |
| Leftover `.tmp` / `.prev.bak` manifest swap artifacts | Rejected as `UNLISTED_EXTRA_FILE` | `test_45` |
| Enabled Tester screenshots (`inp_tester_screenshot_enable = true`) | Validates only configured `StopScreenshots` / `WinScreenshots` subdirectories exist, verifies PNG signature (`\x89PNG\r\n\x1a\n` + `IEND`), and checks disk PNG count against manifest `stop_png_saved` / `win_png_saved` | `test_46` |
| Real MT5 run honest audit | Verified against untouched `origin/main:FAM_Runs/20140305_...`: still catches real `FILE_SIZE_MISMATCH` & Phase 2.1.1 `INVALID_RUN_COMPLETION_STATUS`, while yielding **0 false positives** on real `RX_Labels` (`tp=68, stop=2, eot=0, pnl=-458.8`, diff `1.14e-13`) and real `PERF_AUDIT` (`17 FUNCTION + 6 OP`, all 18-bin hist sums exact) | `test_48` |

### Python Test Execution Output
- Command: `python3 -m unittest -v tests/test_verify_dataset_contract.py`
- Result: **`Ran 48 tests in 10.726s — OK`** (`48 / 48 PASS`)
- Large streaming benchmark (`test_29`): `168,075` CSV rows (`51.50 MB` on disk), verified in `9.02 s`, peak Python heap **`1.46 MB`**.

---

## 5. Full Screenshot Path Audit & Hardening

Audited all **21** screenshot and `FolderCreate` call sites across the entire EA:
1. **Primary bug fixed in `CopyFileToCommonFiles` (`L51523`):**
   - Previously, the primary `FileCopy(src_rel_path, 0, dst_rel_path, FILE_COMMON | FILE_REWRITE)` and `FileIsExist(dst_rel_path, FILE_COMMON)` wrote directly to raw `dst_rel_path` in root `FILE_COMMON` without `FAMRun_StorageAllowed()` or `FAMRun_CommonPath(...)`.
   - Fixed: immediately guards with `if(!FAMRun_StorageAllowed()) { g_fam_run_png_errors++; g_fam_run_write_errors++; return false; }`, resolves `com_dst = FAMRun_CommonPath(dst_rel_path)`, creates all nested parent directories via new helper `FAMRun_EnsureCommonParentFolders(com_dst)`, copies via `FileCopy(src_rel_path, 0, com_dst, FILE_COMMON | FILE_REWRITE)`, and verifies destination byte size matches `png_size`.
   - Fallback binary copy path (`FileOpen` + `FileWriteArray`) also writes strictly to `com_dst` and increments `g_fam_run_png_errors` + `g_fam_run_write_errors` on any failure.
2. **Primary pure-MQL5 render path (`SS_SavePngBytesToFiles`, `L51789`):**
   - Checks `copy_common && FAMRun_StorageAllowed()`, resolves `com_rel = FAMRun_CommonPath(rel_path)`, ensures nested subfolders via `FAMRun_EnsureCommonParentFolders(com_rel)`, and records PNG/write errors on failure or blocked storage.
3. **All callers (`CaptureStopScreenshotInternal`, `ProcessPendingStopShots`, `CaptureWinScreenshotForSetup`):**
   - Verified every primary, fallback, async-retry, timeout-fallback, and WIN screenshot path routes through `FAMRun_CommonPath` + `FAMRun_StorageAllowed()`.
   - `g_fam_run_stop_png_saved` and `g_fam_run_win_png_saved` now increment strictly when `rcom`/`fcom`/`common_ok` is `true` so manifest counts match actual PNG files inside `FILE_COMMON\FAM_Runs\<RunID>\StopScreenshots\{LONG|SHORT}\` and `WinScreenshots\{LONG|SHORT}\`.
4. **Default input preserved:** `inp_tester_screenshot_enable` remains `false` by default (zero default input changes). Setting `inp_tester_screenshot_enable = true` in Tester guarantees all STOP and WIN PNGs land strictly inside the isolated `RunID` folder.

---

## 6. Safe Manifest Replacement (`.tmp` + `.prev.bak` + `FileMove` + Rollback) & Honest Limitations

### Implemented 4-Stage Replacement Protocol (`FAMRun_WriteManifestFile`)
1. **Stage 1 — Stage & Verify `.tmp`:** Write full JSON into `<manifest>.tmp`, `FileFlush`, `FileClose`, and verify `FAMRun_VerifyJsonFileFraming(mf_tmp, 0, tmp_sz)` (`tmp_sz >= 64`, starts with `{`, ends with `}`). If Stage 1 fails, delete `.tmp` — existing `mf_final` is never touched.
2. **Stage 2 — Preserve Verified Prior Healthy Backup (`.prev.bak`):** If `mf_final` already exists (`prev_sz >= 64`), copy `mf_final` → `<manifest>.prev.bak` and verify `FAMRun_VerifyJsonFileFraming(mf_bak, prev_sz, bak_sz)`. If backup creation or verification fails, abort immediately without touching `mf_final`.
3. **Stage 3 — Same-Directory `FileMove` + Automatic Rollback:** Move `mf_tmp` → `mf_final` via `FileMove(mf_tmp, FILE_COMMON, mf_final, FILE_COMMON | FILE_REWRITE)` (on Windows NTFS within the same `FAM_Runs\<RunID>\` directory, `FileMove` performs a same-volume metadata rename via `MoveFileExW(..., MOVEFILE_REPLACE_EXISTING)` rather than an in-place byte-by-byte truncation/copy) and verify `FAMRun_VerifyJsonFileFraming(mf_final, tmp_sz, final_sz)`. On any failure, automatically restore `mf_final` from verified `.prev.bak` and log `RolledBackPrev=YES/NO` + `BakRetained=YES/NO`.
4. **Stage 4 — Cleanup After Verified Commit:** Delete `.prev.bak` and any residual `.tmp` only after `mf_final` passes framing + exact byte-size verification.

### Honest Real MQL5 / OS Limitations
1. **No physical storage fsync / directory fsync in MQL5:** MQL5 exposes `FileFlush(h)` (which flushes C/MQL5 stream buffers to the OS page cache), but provides **no** Win32 `FlushFileBuffers` on parent directory handles, no `ReplaceFileW`, and no transactional NTFS (`TxF`). Sudden hardware power loss or BSOD can still lose un-flushed OS cache pages or leave directory metadata mid-update.
2. **Crash window between `FileMove` and cleanup:** If the MT5 Tester Agent process is hard-killed (`SIGKILL`/`TerminateProcess`) in the millisecond window after Stage 2 or Stage 3 before Stage 4 deletes `.prev.bak`, leftover `.tmp` or `.prev.bak` files may remain on disk. The prior healthy manifest remains recoverable manually from `.prev.bak`, and our Python validator explicitly rejects any run directory with leftover `.tmp` or `.prev.bak` files (`UNLISTED_EXTRA_FILE`) so an interrupted replacement can never silently pass validation.

---

## 7. Phase 2.2 Optimization Design Proposal (DESIGN ONLY — NOT IMPLEMENTED)

### 7.1 Empirical Baseline from Real MT5 `PERF_AUDIT` (`2014.03.05 – 2014.05.21`, 70,489 M1 bars, 4,023,679 ticks)

| Metric / Function | Calls | Total Time | Share of `OnTick` | Avg / Call | Max / Call |
|---|---:|---:|---:|---:|---:|
| **`OnTick` (Total)** | `4,023,679` | **`246.49 s`** | **100.00%** | `61.26 µs` | `127.13 ms` |
| **`ReferenceResearchLogCandidates`** | `57,585` | **`218.13 s`** | **88.50%** | `3,787.98 µs` | `77.45 ms` |
| └─ `ReferenceResearchFindBest` (compute inside above) | `115,170` | `1.65 s` | `0.67%` | `14.31 µs` | `0.55 ms` |
| └─ **Pure File I/O inside `ReferenceResearchLogCandidates`** | **`19,269` writes** | **`216.48 s`** | **87.83%** | **`~11,235 µs` / write** | `~77 ms` |
| `ManageReferenceSetup` | `689,146` | `17.15 s` | `6.96%` | `24.89 µs` | `14.52 ms` |
| `ProcessNewBar` | `70,489` | `6.85 s` | `2.78%` | `97.13 µs` | `0.78 ms` |
| `CalculateVARSI` | `93,209` | `4.53 s` | `1.84%` | `48.59 µs` | `0.72 ms` |
| `GetNetBasketCostData` | `689,078` | `3.54 s` | `1.43%` | `5.13 µs` | `0.89 ms` |
| `CopyIndicatorBuffers` | `94,467` | `2.11 s` | `0.86%` | `22.36 µs` | `1.54 ms` |
| `GannResearchExportAtSignal` (`GannComputeFanForRates`: `0.33 s`) | `84` | `0.45 s` | `0.18%` | `5,416.62 µs` | `13.15 ms` |
| **`OP: FileOpen` / `FileWrite` / `FileClose`** | `19,335` / `19,775` / `19,334` | — | **99.66% from DivCandidates** | — | — |

**Root Cause:** Every time `ReferenceResearchLogCandidates` finds ≥1 candidate (`19,269` times in 78 days; `~1.18M` times over 12 years), it executes `FileOpen(FILE_COMMON)` + `FileSeek(SEEK_END)` + `FileWrite` + `FileFlush` + `FileClose`. On Windows NTFS + Defender real-time inspection on `Terminal\Common\Files`, each open/flush/close cycle averages **`11.23 ms`** (bimodal histogram: `5,577` calls in `4–8 ms`, `8,540` in `8–16 ms`, `3,967` in `16–32 ms`), producing **`216.48 s`** of pure I/O wait to write just **`10.30 MB`** (`534.4 B/row`). Over a 12-year M1 run (`~61×`), this wastes **`~3.7 hours`** solely on `CreateFileW`/`FlushFileBuffers`/`CloseHandle` syscalls while actual strategy + indicator + research compute takes only **`~30 minutes`**.

### 7.2 Target Phase 2.2 Architecture (Zero Dropped Records, Zero Trading Logic Change)

1. **Persistent File Handle (Tester-Scoped & Live-Safe):**
   - Introduce a dedicated writer struct `SFAMDivStreamWriter`:
     - `int handle` (`INVALID_HANDLE` initially), `string target_rel_path`, `bool header_written`, `bool is_open`, `bool degraded_error`.
   - Open `DivergenceCandidates.csv` **once** lazily on the first candidate row (`FILE_WRITE | FILE_BIN | FILE_COMMON` — or `FILE_READ | FILE_WRITE | FILE_BIN | FILE_COMMON` with `FileSeek(0, SEEK_END)` in Live mode if appending across restarts; in Tester, the `RunID` folder is brand new so `FILE_WRITE | FILE_BIN | FILE_COMMON` is guaranteed clean and exclusive!).
   - Reduces `FileOpen` / `FileClose` for `DivergenceCandidates` from **`19,269` → `1`** (**99.995% reduction**; on 12 years: **`~1,180,000` → `1`**).
   - *(Optional secondary handle for `GannSignal.csv` using the exact same helper cuts 84 opens → 1, saving ~0.12 s on 78 days / ~7 s on 12 years, keeping both research streams symmetric.)*

2. **Buffered Writing:**
   - Pre-format each 55-column CSV row into a single `string` line using the **exact** same field formatters (`ReferenceResearchNum`, `TimeToString`, `EnumToString`, `';'` separator, `"\r\n"` terminator — identical to `FileWrite` with `';'` delimiter).
   - Append UTF-8 bytes into a pre-allocated ring/linear byte buffer `uchar buf[]` (capacity **`131,072` bytes = `128 KB`**, or `K = 256` rows whichever comes first; at `534.4 B/row`, `256 rows ≈ 136.8 KB`).
   - Also maintain `int buffered_rows` counter so `rows_attempted` vs `rows_written` / `rows_failed` remains **100% honest**: `rows_written` is incremented **only after `FileWriteArray` confirms all buffered bytes were written**, never merely on buffer append!

3. **Periodic Flush Policy:**
   - Flush buffer to the persistent handle whenever ANY of these thresholds trigger:
     1. `buf_used >= 131072` bytes (`128 KB`), OR
     2. `buffered_rows >= 256` rows, OR
     3. In **Live mode only**: `GetTickCount64() - last_flush_ms >= 5000` (max 5 s latency so live operators see recent candidates promptly).
   - Each flush executes **1** `FileWriteArray(h, buf, 0, buf_used)` + **1** `FileFlush(h)` (in Tester, optionally `FileFlush(h)` every `4` buffer writes = `~512 KB` / `1,024` rows, or every single `128 KB` flush = `~76` flushes on 78 days, costing `< 0.15 s` total while bounding crash loss tightly!).

4. **Final Flush and Close (`OnDeinit` — Strictly BEFORE `FAMRun_Finalize`):**
   - Add `ReferenceResearchCloseCsv()` invoked in `OnDeinit` **before** `FAMRun_Finalize(reason)` queries `FAMRun_QueryFileSize(...)` and writes the final Manifest:
     1. Flush remaining `buf_used > 0` bytes via `FileWriteArray` and verify `written == buf_used`.
     2. Increment `g_fam_st_div.rows_written += buffered_rows` only if verified; otherwise `g_fam_st_div.rows_failed += buffered_rows`, `g_fam_st_div.write_errors++`, `g_fam_run_write_errors++`.
     3. Call `FileFlush(h)` and `FileClose(h)`; set `h = INVALID_HANDLE`, `g_fam_st_div.flushed_and_closed = true` ONLY if final flush + close succeeded cleanly.
   - Because `FAMRun_Finalize` executes after `ReferenceResearchCloseCsv()`, `file_size_bytes`, `rows_written`, `rows_attempted`, `header_written`, and `flushed_and_closed` in the Manifest remain **100% exact**.

5. **Separate I/O Timing (Profiler Extension Plan):**
   - Split timing visibility cleanly without breaking the Phase 2.1.2 17-function contract (or versioning the Profiler schema cleanly to `19` functions in Phase 2.2 alongside schema update):
     - Keep `ReferenceResearchLogCandidates` total time AND add dedicated child scopes:
       - `ReferenceResearchFormatRow` (pure CPU string/UTF-8 formatting)
       - `ReferenceResearchFlushBuffer` (pure OS `FileWriteArray` + `FileFlush` disk I/O)
   - This makes compute vs formatting vs disk I/O directly measurable in `PERF_AUDIT` on every future run.

6. **Error Recovery:**
   - **Open failure:** If initial `FileOpen` fails, record `FAMRun_RecordOpenFail(g_fam_st_div)`, count every missed candidate in `rows_attempted` + `rows_failed`, increment `g_fam_run_write_errors`, and attempt at most 1 bounded reopen retry (with exponential backoff) rather than spamming 19,000 failed opens; `storage_status` is guaranteed `INCOMPLETE`.
   - **Partial write / flush failure (`written != buf_used`):**
     - Immediately count all `buffered_rows` in `g_fam_st_div.rows_failed`, increment `g_fam_st_div.write_errors++` and `g_fam_run_write_errors++`, clear `buffered_rows = 0; buf_used = 0;`, close & invalidate the broken handle, and mark `flushed_and_closed = false` so the run is **guaranteed** to report `storage_status = INCOMPLETE` (never silently drop records or falsely report `COMPLETE`).
   - **No silent truncation:** Every single row either reaches disk with byte-count confirmation or explicitly increments `rows_failed` & `write_errors`.

7. **Maximum Potential Data Loss (Worst-Case Process Crash / Power Loss):**
   - **Normal Tester exit OR Manual Stop (`OnDeinit` runs):** **`0` rows lost** (100% flushed & closed before `FAMRun_Finalize`).
   - **Hard OS crash / `TerminateProcess` / Power loss (`OnDeinit` never runs):**
     - At most **`255` rows** (`< 128 KB`, representing ~`13 hours` of M1 data out of a 12-year run) buffered in RAM since the last `FileFlush`.
     - Crucially, on a hard crash where `OnDeinit` does not run, the initial Manifest on disk **still says `status: "INCOMPLETE", run_completion_status: "IN_PROGRESS"`**, so neither the EA nor the Python validator can EVER mistake a crashed partial file for a valid `COMPLETE` run!

8. **Byte-Level Output Equivalence Guarantee:**
   - Exact same 55 header columns, exact same `;` delimiter, exact same UTF-8 encoding (no BOM), exact same Windows `\r\n` CRLF line terminator, exact same `DoubleToString` / `TimeToString` / `EnumToString` formatting calls as Phase 2.1.2 `ReferenceResearchWriteCandidate`.
   - Note on `FILE_BIN` + `StringToCharArray(..., CP_UTF8)` vs `FILE_CSV` + `FileWrite`:
     - Verify `StringToCharArray` strips the trailing NUL byte (`len - 1`) before copying into `buf[]`.
     - Confirm zero `';'`, `'"'`, or `'\n'` inside any of the 55 fields (all tokens are ASCII identifiers, timestamps, integers, or decimal floats).
   - **Mandatory Phase 2.2 Acceptance Proof:** Run the identical MT5 backtest window (`2014.03.05 – 2014.05.21` XAUUSD M1) on Phase 2.1.2 vs Phase 2.2 and verify **100% identical `DivergenceCandidates.csv` SHA256**, **100% identical `RX_Features` / `RX_Labels` / `PositionOpenDataset`**, and **48/48 validator PASS**!

9. **Memory Consumption Analysis:**
   - Fixed pre-allocated `uchar buf[147456]` (`144 KB` headroom above `128 KB` flush threshold) + single transient row string (`~1 KB`) + ~`64 B` struct state = **`~145 KB` total fixed RAM** (`< 0.015%` of a 1 GB Tester Agent process).
   - **O(1) constant memory:** completely independent of backtest length (identical `145 KB` RAM whether the run is 1 month or 12 years / 1.2M rows!).
   - **Projected Runtime Impact (78-day real benchmark → 12-year projection):**
     - `DivergenceCandidates` I/O: `216.48 s` → **`~0.8–1.5 s`** (`~150×–250×` I/O reduction).
     - Total `OnTick` (78-day run): `246.49 s` → **`~31–32 s`** (**`~7.7×–8.0×` end-to-end speedup**).
     - Projected 12-year XAUUSD M1 run: `~4.2 hours` → **`~31–33 minutes`** with **0 records dropped** and **byte-identical output**.

---

## Final Status

Phase 2.1.2 is complete, verified (48/48 automated tests PASS, byte-exact patch roundtrip PASS, trading-logic invariance PASS), and ready for user review and approval before any Phase 2.2 implementation begins.
