# FAM v9.243 — Phase 2.2 Delivery Report (`Research I/O Performance Optimization`)

**Branch:** `arena/a9d26105-fam` (no merge performed)  
**Approved Base Commit:** `c77cd5bf4917f77df5ed637d139447cd1b554a89` (Phase 2.1.2)  
**Original EA Base Commit:** `7adff724d5d3a3fca39da28beaf4cd96a6a43180` (v9.243)  
**Untouched Production Reference:** `Bot/v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched.mq5` (v9.242, `SHA256=614ca712cc3ff6cbad864a9a4013709e2c4f52e7784d086e1401eee3cddfdb38`)  
**Status:** Implemented, statically & mechanically verified, and validated across **58 / 58** automated Python tests (`48` preserved legacy tests + `10` new Phase 2.2 tests). **Awaiting user's Windows MT5 Strategy Tester compile & A/B run — ZERO real speedup claims are made prior to empirical MT5 execution.**

---

## 1. Deliverables & Cryptographic Provenance (SHA256)

| Artifact | Path | Size | Lines | SHA256 |
|---|---|---:|---:|---|
| **Single Complete MetaEditor-Ready `.mq5`** | `deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5` | 2,728,290 B | 62,642 | `5cdf370a5a90d91717c11c9d5adec5268b1f9a85dde6336aced6b592d1aed197` |
| **Standalone Patch vs `7adff72`** | `patches/phase_2_2_div_io_opt_7adff72.patch` | 187,689 B | 3,330 | `cf84b5c4d6f508d83312994d43a55d5380011212c100ee4b9b6188dc76387b0e` |
| **Incremental Patch vs Phase `2.1.2` (`c77cd5b`)** | `patches/phase_2_2_incremental_from_2_1_2.patch` | 27,772 B | 672 | `98cd2e80b1c5946049d14a496694feffb8214446783a120ce17f9059f763288c` |
| **Versioned Schema Authority (`V1` & `V2`)** | `scripts/dataset_contract_schema.py` | 47,498 B | — | `e100cb88c618430942d65d413d42049442aaacd800dd5889ee9c92a7c961abef` |
| **Hardened Contract Verifier + RFC-2083 PNG Decoder** | `scripts/verify_dataset_contract.py` | 93,083 B | — | `733a2fdf18aa7b48aba35241873f863a8ee67a48942e33f73276fa424f58378e` |
| **Independent A/B Backtest Comparator** | `scripts/compare_backtest_runs.py` | 35,715 B | — | `efe8638f160e93e834464214754e71cfe950d56eb6f73e97a90fefeaf048d8ce` |
| **Automated Verification Suite (`58 / 58` PASS)** | `tests/test_verify_dataset_contract.py` | 82,909 B | — | `98d4c95b2496181e615349ad7d50ec4d272f362046d7a9e2dd6d54cbbd60d6d5` |

Both patches were verified via clean `git apply --whitespace=error` roundtrips:
- Applying `patches/phase_2_2_div_io_opt_7adff72.patch` onto exact `7adff72` (`SHA256=8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99`) reproduces `deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5` **byte-for-byte**.
- Applying `patches/phase_2_2_incremental_from_2_1_2.patch` onto exact Phase `2.1.2` (`c77cd5b:deliverables/FAM_v9_243_phase_2_1_2_storage_manifest.mq5`) reproduces `deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5` **byte-for-byte**.
- `deliverables/` contains **only** the single deliverable `FAM_v9_243_phase_2_2_div_io_opt.mq5` (the superseded `2_1_2` deliverable was removed from `deliverables/` and remains archived in commit `c77cd5b`).

---

## 2. Scope & Architecture (`DivergenceCandidates` Strategy Tester ONLY)

Phase 2.2 optimizes **exclusively** the `DivergenceCandidates` (`DS-02`) write path when `g_testing == true` (MT5 Strategy Tester).

- **Live Path (`g_testing == false`):** 100% untouched — `ReferenceResearchLogCandidates` still branches immediately to the original `ReferenceResearchOpenCsv` / `ReferenceResearchWriteCandidate` / `FileClose` implementation with zero behavioral change.
- **`GannSignal` (`DS-03`), `MarketEdge` (`DS-04`), `RX_*` (`DS-05a..e`), `PositionOpenDataset` (`DS-06*`), `StepPlacement` (`DS-07`), `CF` (`DS-08`):** 100% untouched.
- **No `MarketEdge`, `CandidateID`, or `SignalID` implemented in Phase 2.2.**
- **Zero research data deleted:** All 55 `DivergenceCandidates` columns, exact header order, `;` delimiter, `\r\n` line endings, decimal precision (`_Digits`, `4`, `6`, `8`), timestamps, `Regular`/`Hidden`, `BUY`/`SELL`, all 4 scales, scores, and fields are preserved identically.

### `DivStream_*` Mechanisms Implemented

| Mechanism | MQL5 Implementation | Guarantee |
|---|---|---|
| **Persistent Handle & Lazy Open** | `DivStream_EnsureOpen()` | Opens `<RunFolder>\*_DivergenceCandidates.csv` once on the first generated candidate row (`FILE_READ \| FILE_WRITE \| FILE_BIN \| FILE_SHARE_READ \| FILE_SHARE_WRITE \| FILE_COMMON`). Zero files created if zero candidates occur. |
| **Buffered Writing (`128 KB` / `256` rows)** | `FAM_DIV_BUF_THRESHOLD_BYTES = 131072`, `FAM_DIV_BUF_MAX_ROWS = 256`, `uchar g_fam_div_buf[]` | Pre-allocated fixed-size `131,072`-byte buffer. Flushes via `DivStream_FlushBuffer(true)` whenever adding a row would exceed `131,072` bytes OR `g_fam_div_buf_rows >= 256`. |
| **Oversized-Row Safe Handling (`> 128 KB`)** | `DivStream_AppendCandidate()` | If any single formatted row exceeds `131,072` bytes: drains existing buffer first (`DivStream_FlushBuffer(true)`), then writes the entire oversized row directly via `DivStream_WriteBytesAll()` + `FileFlush()` with **zero truncation, zero buffer overflow, and exact row ordering**. |
| **Zero-NUL UTF-8 Conversion** | `DivStream_StringToUtf8NoNul()` | Calls `StringToCharArray(text, out_bytes, 0, -1, CP_UTF8)`, strips trailing NUL terminators, rejects any embedded `0x00` byte (aborting cleanly rather than corrupting CSV), and resizes `out_bytes` to exact payload length `n`. |
| **Partial-Write Continuation (Zero Duplicates)** | `DivStream_WriteBytesAll()` | Advances strictly from `offset += (int)w` across up to 4 attempts (`FileWriteArray(h, src, offset, remaining)`). Already-committed bytes are **never re-written**. |
| **Verified `FileClose` & Idempotent Final Drain** | `DivStream_FinalizeAndClose()` | Guarded by `g_fam_div_finalized` (prevents double drain and double `FileClose`). Runs in `OnDeinit` strictly **before** `FAMPerfReport(reason)` and `FAMRun_Finalize(reason)`. Verifies `disk_sz == g_fam_div_bytes_written`, `rows_failed == 0`, `rows_written == rows_generated`, and empty buffer before setting `g_fam_st_div.flushed_and_closed = true`. |
| **Strict Error Recovery** | `DivStream_AbortStream()` | Any open, seek, allocation, UTF-8, copy, or partial/failed write error immediately accounts all buffered + current rows into `rows_failed`, increments `g_fam_st_div.write_errors` and `g_fam_run_write_errors`, closes the handle once, and marks `flushed_and_closed = false` — guaranteeing **no write error can ever produce `storage_status = "COMPLETE"`**. |

### Honest Framing & Explicit Non-Claims

1. **Phase 2.1.2's `216.48 s` Baseline Interpretation:** In the prior Phase 2.1.2 78-day run, `ReferenceResearchLogCandidates` consumed `218.13 s` inclusive while `ReferenceResearchFindBest` consumed `1.65 s`; the remaining **`216.48 s` is strictly remaining function time** (encompassing string/number formatting, UTF-8/CSV serialization, `FileOpen`, `FileSeek`, `FileWrite`, `FileClose`, and OS/antivirus overhead) — **NOT** independently measured pure disk I/O cost. Phase 2.2's 9 granular leaf timers now separate each component empirically on the user's machine.
2. **In-Memory Application Buffer Bound (`<= 255` Rows / `< 128 KB`):** Flushing at `256` rows or `128 KB` bounds the maximum uncommitted data held inside the EA's **in-memory application buffer** to `<= 255` rows (`< 128 KB`). Because MQL5 `FileFlush()` flushes the C/MQL5 runtime stream to the OS page cache and does not expose Windows `FlushFileBuffers()` / `fsync()`, this is strictly an **in-memory application buffer bound** — **NOT** an absolute power-loss durability guarantee. (On any abnormal termination prior to `OnDeinit`, `FAM_RunManifest_*.json` remains `status = "IN_PROGRESS"` / `storage_status = "IN_PROGRESS"` and is rejected by the Validator.)
3. **Zero Speedup Claims Prior to MT5 Execution:** No actual speedup percentage or wall-clock runtime reduction is claimed in this report. Actual timings will be measured strictly after the user runs the Phase 2.1.2 vs Phase 2.2 A/B test in MT5 Strategy Tester on Windows.

---

## 3. Granular Profiler Timing, Counters & Overlap Semantics (`PERF_AUDIT_V2`)

All 17 original `FUNCTION` timers and all 6 original `OP` counters from Phase 2.1.2 are preserved verbatim. Phase 2.2 adds **9 independent `FUNCTION` timers** and **9 `COUNTER` rows** (`26 FUNCTION + 6 OP + 9 COUNTER = 41` total rows in `DS-09` `PERF_AUDIT_*.csv`), and records all 9 counters + buffer configuration inside `FAM_RunManifest_<RunID>.json` under `"div_stream_metrics"`.

### Inclusive vs Exclusive Overlap Hierarchy

| Timer Category | Names | Timing Semantics | Overlap / Nesting Rule |
|---|---|---|---|
| **Original Parent Timers (17)** | `OnTick` .. `GannFanUpdateChartOverlay` (incl. `ReferenceResearchLogCandidates`) | **INCLUSIVE** | Child timers are included inside their parent scopes. **Do NOT sum inclusive parent rows.** |
| **DivStream Leaf Timers (8)** | `DivStream_FormatCandidate`, `DivStream_StringToUTF8`, `DivStream_FileOpen`, `DivStream_FileSeek`, `DivStream_BufferAppend`, `DivStream_FileWriteArray`, `DivStream_FileFlush`, `DivStream_FileClose` | **EXCLUSIVE (mutually disjoint leaves)** | **Zero overlap among these 8 timers.** Summing these 8 leaves yields exact non-overlapping accounted time across formatting, UTF-8 conversion, buffering, and each file syscall. (During `OnTick`, they are children of `ReferenceResearchLogCandidates`; during `OnDeinit`, the final flush/close calls are children of `DivStream_FinalBufferDrain`.) |
| **DivStream OnDeinit Drain Timer (1)** | `DivStream_FinalBufferDrain` | **INCLUSIVE (OnDeinit parent)** | Wraps the final buffer flush and `FileClose` inside `DivStream_FinalizeAndClose()`. Includes the final `DivStream_FileWriteArray`, `DivStream_FileFlush`, and `DivStream_FileClose` calls that occur during `OnDeinit` (outside `OnTick`). |

### Exact 9 Counters (`PERF_AUDIT` `COUNTER` Rows & `manifest["div_stream_metrics"]`)

| `PERF_AUDIT` `COUNTER` Name | `manifest["div_stream_metrics"]` Key | Meaning |
|---|---|---|
| `DivStream_RowsGenerated` | `rows_generated` | Total candidate rows submitted to `DivStream_AppendCandidate` |
| `DivStream_RowsBuffered` | `rows_buffered` | Total candidate rows accepted into buffer (or oversized direct-write path) |
| `DivStream_RowsSuccessfullyWritten` | `rows_successfully_written` | Total candidate rows verified written to disk |
| `DivStream_RowsFailed` | `rows_failed` | Total candidate rows lost/failed due to any I/O or encoding error (must be `0` for `COMPLETE`) |
| `DivStream_BytesGenerated` | `bytes_generated` | Exact UTF-8 bytes generated (header + all candidate rows) |
| `DivStream_BytesWritten` | `bytes_written` | Exact bytes confirmed written via `FileWriteArray` (must equal `DS-02` disk byte size) |
| `DivStream_FlushCount` | `flush_count` | Number of `FileFlush()` calls completed |
| `DivStream_PeakBufferUsageBytes` | `peak_buffer_usage_bytes` | High-water mark of `g_fam_div_buf_used` (`<= 131072`) |
| `DivStream_MaxRowSizeBytes` | `max_row_size_bytes` | Maximum single encoded row byte length observed |

### Verified `OnDeinit` Execution Order

```mql5
ExportProfileStatisticsCSV();
RX_ExportAll();
CF_Close();
DivStream_FinalizeAndClose();   // 1. Final buffer drain + verified FileClose (strictly BEFORE FAMPerfReport!)
FAMRun_SnapshotPreCleanupStats();
GannFanDeleteChartObjects();
S2D_FinalCleanupOnly(reason);
FAMPerfReport(reason);          // 2. Emits all 26 FUNCTION + 6 OP + 9 COUNTER rows (including final drain & close!)
FAMRun_Finalize(reason);        // 3. Writes final FAM_RunManifest_<RunID>.json with div_stream_metrics & exact DS-02 size
```

---

## 4. Trading-Logic Non-Modification Report (Mechanical Proof)

Automated AST / function-body diffing verified the following invariants:

1. **vs Phase `2.1.2` (`c77cd5b`):**
   - **`1,193 / 1,199` functions are 100% BYTE-IDENTICAL.**
   - **ONLY 6 existing functions modified:**
     1. `FAMPerfStart` — resets `DivStream` state on run start (`DivStream_ResetState()`).
     2. `FAMPerfReport` — emits `PERF_AUDIT|BEGIN|version=2` + the 9 new `DivStream_*` `FUNCTION` timers + 9 `COUNTER` rows.
     3. `ReferenceResearchLogCandidates` — adds the 6-line `if(g_testing) { ... DivStream_AppendCandidate(...); return; }` branch; Live path below is untouched.
     4. `FAMRun_Init` — calls `DivStream_ResetState()`.
     5. `FAMRun_WriteManifestFile` — appends `"div_stream_metrics"` JSON block to manifest.
     6. `OnDeinit` — inserts `DivStream_FinalizeAndClose();` strictly before `FAMRun_SnapshotPreCleanupStats()`, `FAMPerfReport()`, and `FAMRun_Finalize()`.
   - **9 new helper functions added:** `DivStream_ResetState`, `DivStream_StringToUtf8NoNul`, `DivStream_WriteBytesAll`, `DivStream_AbortStream`, `DivStream_FlushBuffer`, `DivStream_EnsureOpen`, `DivStream_FormatCandidateLine`, `DivStream_AppendCandidate`, `DivStream_FinalizeAndClose`.
   - **`0` functions removed.**
2. **vs Original EA Base (`7adff72`):**
   - **`1,134 / 1,168` functions are 100% BYTE-IDENTICAL** (exact same 34 storage/export/lifecycle functions touched as Phase `2.1.2`; **zero** additional trading/signal/execution functions touched!).
3. **Byte-Identical Critical Subsystems Verified:**
   - All **260 `input` & `input group` declarations** and default values: **BYTE-IDENTICAL** to `7adff72`.
   - `ReferenceResearchFindBest`, `ReferenceResearchOpenCsv`, `ReferenceResearchWriteCandidate`, `GannResearchExportAtSignal`: **BYTE-IDENTICAL** to Phase `2.1.2`.
   - Regular & Hidden divergence detection, Gann fan computation, best-divergence selection, Partial Fill handling, 5-step volume & ladder placement, `TP`/`BE`/`STOP` execution, and Live trading path: **0 lines modified**.
   - **Bracket balance:** `(0, 0, 0)` (`{}`, `()`, `[]`); **MQL5 `__DATETIME__` compliance:** verified (`0` `__DATE__`/`__TIME__` tokens); **Zero new per-tick or per-row `Print()` calls** (only fatal open-failure diagnostics matching Phase 2.1.2).

---

## 5. Memory Usage Report

### MQL5 EA Runtime Memory Footprint (`O(1)` Bounded)

| Component | Allocation | Size | Lifetime |
|---|---|---:|---|
| Pre-allocated byte buffer `uchar g_fam_div_buf[]` | Allocated once on lazy open (`ArrayResize(..., 131072)`) | **131,072 B (128.00 KB)** | Freed via `ArrayResize(g_fam_div_buf, 0)` in `DivStream_FinalizeAndClose()` |
| Transient single-row UTF-8 buffer `uchar row_bytes[]` | Local stack/array inside `DivStream_AppendCandidate` | **~535 B typical** (scales only to `max_row_size_bytes` on oversized rows) | Reclaimed immediately when function returns |
| Transient formatted row `string line` | Local inside `DivStream_AppendCandidate` | **~1.1 KB UTF-16 typical** | Reclaimed immediately when function returns |
| Stream state & 9 `ulong` counters | Global scalars | **~160 B** | Constant |
| **Total Steady-State RAM Overhead** | **Strictly `O(1)`** | **~129.8 KB (~0.13 MB)** | Constant across 1-day, 78-day, and 12-year M1 backtests |

### Python Tooling Memory Footprint (`O(1)` Streaming)

- `scripts/verify_dataset_contract.py`: single-pass streaming CSV + on-disk temporary SQLite — verified in `test_29` on **168,075 rows (`51.50 MB`)** with **`1.47 MB` peak Python heap**.
- `scripts/compare_backtest_runs.py`: single-pass row-by-row paired CSV streaming (`itertools.zip_longest`) with incremental SHA256 hashing (`O(1)` RAM regardless of dataset length).

---

## 6. Hardened Validator, Real PNG Decoder & `compare_backtest_runs.py`

### Versioned Schema Compatibility (`scripts/dataset_contract_schema.py` & `scripts/verify_dataset_contract.py`)
- **Phase `2.1.1` / `2.1.2` (`PERF_AUDIT_V1`):** `17 FUNCTION + 6 OP = 23` rows (strictly rejects `COUNTER` rows or unknown `record_type` values).
- **Phase `2.2` (`PERF_AUDIT_V2`):** `26 FUNCTION + 6 OP + 9 COUNTER = 41` rows + mandatory `manifest["div_stream_metrics"]` (12 keys) + 1:1 cross-verification of all 9 `PERF_AUDIT` `COUNTER` rows vs `manifest["div_stream_metrics"]` vs `DS-02` physical CSV row count and disk byte size + streaming `NUL (0x00)` byte rejection on all CSVs.

### Full RFC-2083 Real PNG Decoder (`decode_and_validate_png`) — Closing Independent Audit Finding
Replaced the minimal header+IEND tail check with a zero-dependency pure-Python RFC-2083 decoder (`zlib` + `struct`) that verifies:
1. 8-byte PNG signature (`\x89PNG\r\n\x1a\n`).
2. Every chunk header, payload bounds, and **exact CRC-32 checksum** (`zlib.crc32(ctype + cdata) & 0xFFFFFFFF`).
3. Mandatory first `IHDR` chunk (13 bytes, valid non-zero dimensions `1..32768`, RFC-2083 color-type/bit-depth matrix, compression=0, filter=0, interlace `0..1`) and mandatory `PLTE` for indexed color (`color_type == 3`).
4. Mandatory non-empty contiguous `IDAT` stream — **immediately rejects corrupt PNGs with Magic Header + `IHDR` + `IEND` and missing/empty `IDAT`** (tested explicitly in `test_52`).
5. Exact 0-byte `IEND` at EOF with zero trailing bytes.
6. Full `zlib.decompress(IDAT)` + exact uncompressed scanline byte length (both non-interlaced and Adam7 interlaced) + every scanline filter byte in `0..4` + full PNG scanline unfiltering reconstruction (`None`, `Sub`, `Up`, `Average`, `Paeth`).

### Independent A/B Comparator (`scripts/compare_backtest_runs.py`)
- Records **both** `Raw SHA256` (unmodified file bytes on disk) and `Canonical SHA256` (normalizing **only** explicitly listed run-identity columns: `RunId` in `DS-02`/`DS-03` and `RunID` in `DS-05a`/`DS-05b`/`DS-05c`; **zero** normalization on `DS-06`/`DS-07`/other datasets; **zero** research or trading columns ever removed, rounded, or altered).
- Compares every CSV cell-by-cell in streaming `O(1)` RAM, plus line endings (`CRLF`/`LF`), BOM, `sep=` preamble, all 219 EA `inputs`, and domain trading summaries (Divergence Regular/Hidden/Side/Scale counts, GannSignal count, entry/exit times & prices, count & exact chronological order of Step1..Step5, partial-fill lifecycle events, TP/STOP/BE levels, per-setup PnL, and total realized PnL).
- On any mismatch, reports exact `dataset_id`, `row` (1-based data row), `column`, `baseline_value`, `candidate_value`, and exits with code `1`.

### Automated Test Suite Results (`58 / 58` PASSED)
- All **48 existing tests (`test_01..test_48`) preserved** without deletion (including `test_29` 168k-row streaming benchmark and `test_48` honest real-MT5-run audit).
- **10 new Phase 2.2 tests (`test_49..test_58`) added and passing:**
  - `test_49`: Phase 2.2 valid run (`PHASE_2_2_STRICT`) + backward-compatible Phase 2.1.2 run (`PHASE_2_1_2_STRICT`).
  - `test_50`: Phase 2.2 Profiler V2 / `div_stream_metrics` mismatches & V1/V2 version isolation.
  - `test_51`: Embedded/trailing `NUL (0x00)` byte rejection in `DivergenceCandidates.csv`.
  - `test_52`: Real RFC-2083 PNG decoder rejecting Magic+IHDR+IEND without IDAT, bad CRC-32, corrupt zlib, wrong scanline byte count, invalid filter byte, trailing bytes, missing `PLTE`; accepting RGB/RGBA/Grayscale/Indexed/Paeth/Adam7 PNGs.
  - `test_53`: `DivStream` state machine — lazy open, exact 256-row flush, 128 KB threshold, oversized row (`> 128 KB`), zero-NUL UTF-8 stripping/rejection, idempotent double `FinalizeAndClose()`.
  - `test_54`: Partial-write offset continuation (zero duplicate bytes) & unrecoverable write-error abort (`storage_status != COMPLETE`).
  - `test_55`: `compare_backtest_runs.py` full equivalence proof (Phase 2.1.2 vs Phase 2.2, CLI exit `0`).
  - `test_56`: Exact first-diff reporting (`row`, `column`, `baseline_value`, `candidate_value`) on 1-cell `DivergenceCandidates` mutation (CLI exit `1`).
  - `test_57`: Step-order, PnL, EA inputs, and `CRLF`/`LF` line-ending mismatch detection.
  - `test_58`: On-disk Phase 2.2 `.mq5` source invariants (constants, 26+6+9 Profiler names, `OnDeinit` order, Live path preservation, zero NUL bytes).

---

## 7. Windows MT5 Strategy Tester A/B Test Instructions

### Step 1 — Compile Both EAs in MetaEditor (Zero Errors, Zero Warnings)
1. **Baseline (Phase 2.1.2):** `FAM_v9_243_phase_2_1_2_storage_manifest.mq5` (from commit `c77cd5bf4917f77df5ed637d139447cd1b554a89`).
2. **Candidate (Phase 2.2):** `deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5` (from this commit).

### Step 2 — Run Identical A/B Backtests in MT5 Strategy Tester
Run both compiled `.ex5` files with **100% identical** Strategy Tester configuration:
- Same Symbol (e.g. `XAUUSD`), Timeframe (`M1`), Date Range (e.g. the same 78-day window used previously), Modeling Mode (`Every tick` / `Every tick based on real ticks`), Deposit, Leverage, Spread/Delay, Execution mode, and exact same `.set` file (all 219 EA inputs identical, including `inp_div_research_export = true`).
- Note the two newly created run directories under `%APPDATA%\MetaQuotes\Terminal\Common\Files\FAM_Runs\`:
  - `<BASELINE_DIR>` (Phase 2.1.2 run folder)
  - `<CANDIDATE_DIR>` (Phase 2.2 run folder)
- Also compare the MT5 Strategy Tester **Backtest tab** summary (Total Net Profit, Gross Profit, Gross Loss, Total Trades, Total Deals, Equity DD) between Run A and Run B.

### Step 3 — Run Independent Contract Verification & A/B Equivalence Comparator
```bash
# 1. Verify Phase 2.1.2 baseline run contract (V1: 17 FUNCTION + 6 OP)
python3 scripts/verify_dataset_contract.py "<BASELINE_DIR>"

# 2. Verify Phase 2.2 candidate run contract (V2: 26 FUNCTION + 6 OP + 9 COUNTER + div_stream_metrics)
python3 scripts/verify_dataset_contract.py "<CANDIDATE_DIR>"

# 3. Run full cell-by-cell & SHA256 A/B equivalence comparison + side-by-side Profiler report
python3 scripts/compare_backtest_runs.py "<BASELINE_DIR>" "<CANDIDATE_DIR>" --verify-contracts
```

### Mandatory Acceptance Criteria for User's MT5 A/B Sign-Off
1. Both `verify_dataset_contract.py` runs exit `0` (`PASS`).
2. `compare_backtest_runs.py --verify-contracts` exits `0` (`PASS (100% EQUIVALENT)`):
   - `Canonical SHA256` identical for `DS-02`, `DS-03`, `DS-05a`, `DS-05b`, `DS-05c` (normalizing ONLY `RunId`/`RunID`).
   - `Raw SHA256` **and** `Canonical SHA256` byte-identical for `DS-06`, `DS-07`, `DS-06b/c/d/f`, `DS-04`.
   - `differing_rows = 0`, `differing_cells = 0`, `domain_diffs = 0`, `inputs_match = True`.
3. `div_stream_metrics` confirms `rows_failed = 0`, `rows_successfully_written == rows_generated`, `bytes_written == bytes_generated == DS-02 disk bytes`, and `peak_buffer_usage_bytes <= 131072`.
4. Real wall-clock and granular `PERF_AUDIT_V2` timings from the Windows MT5 run confirm actual I/O performance behavior directly from empirical measurements.
