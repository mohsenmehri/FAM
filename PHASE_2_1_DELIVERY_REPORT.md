# FAM Phase 2.1 — Reliable Data Storage & RunManifest Infrastructure Delivery Report

**Date:** 2026-12-15  
**Scope:** Phase 2.1 ONLY (**P4**, **P5**, **P6**, and storage/verification infrastructure part of **P7**).  
**Explicitly Excluded (Deferred to Later Phases):** **P1** (CandidateID/SignalID/SetupID observational linkage), **P2** (`MarketEdge` 4-scale Regular+Hidden observational collector), **P3** (4-scale Gann observational research export & causal caching).

---

## 1. Branch, Ancestry & Source Base Divergence Report

| Item | Exact Value |
|---|---|
| Active Arena session branch | `arena/a9d26105-fam` (fixed by Arena platform; no other branch created/switched/pushed) |
| Target exact `.mq5` base | `7adff724d5d3a3fca39da28beaf4cd96a6a43180` (`origin/audit/fam-923-profiler`, **FAM 9.243** with Performance Instrumentation) |
| Reference non-profiler baseline (untouched) | `d742dc7` (`origin/review/fam-fast-backtest-no-png-2026-12-20`) |
| `origin/main` (untouched) | `5cca9eb` |
| `git merge-base --is-ancestor 7adff72 HEAD` | **`False`** (neither branch is an ancestor of the other) |
| Common merge-base (`HEAD` vs `7adff72`) | `ce3d3f462ef77266a950b7a9e274dd1cc5fc5016` (v9.242) |
| Working-tree `.mq5` on `arena/a9d26105-fam` | **v9.242**, `59,533` lines, `2,549,130` B, `SHA256=614ca712cc3ff6cbad864a9a4013709e2c4f52e7784d086e1401eee3cddfdb38` (**LEFT 100% UNTOUCHED**) |
| Target `7adff72` `.mq5` | **v9.243**, `60,389` lines, `2,603,556` B, `SHA256=8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99` |
| Raw `.mq5` divergence (`ce3d3f4` → `7adff72`) | 22 commits, `+1,628 / -772` lines |

**Delivery Mode:** Per explicit instruction, because an independent Git branch from `7adff72` cannot be created inside this fixed-branch Arena session and v9.242 must **never** be modified, Phase 2.1 is delivered as:
1. **`patches/phase_2_1_storage_manifest_7adff72.patch`** — standalone unified Git patch generated directly against `7adff724d5d3a3fca39da28beaf4cd96a6a43180`, verified with `git apply --check` and full roundtrip `git apply` on clean `7adff72`.
2. **`scripts/verify_dataset_contract.py`** — standalone zero-dependency Python 3 contract verifier supporting both Phase 2.1 `FAM_RunManifest_<RunID>.json` folders and `--legacy` pre-Phase-2.1 folders (`origin/main:test1/`).
3. **`PHASE_2_1_DELIVERY_REPORT.md`** — this audit & delivery record.

---

## 2. Patch Diff Summary (Against Exact `7adff72`)

- **Target file:** `Bot/v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched.mq5`
- **Unified diff stats:** `1 file changed, 1093 insertions(+), 76 deletions(-)` across `48` hunks (`96,637` bytes, `1,607` diff lines).
- **Working-tree `.mq5` on `arena/a9d26105-fam`:** `0` insertions, `0` deletions (verified unmodified).

---

## 3. Complete List of Modified & Newly Added Functions

### A. Modified Existing Functions (`30` functions + `3` global blocks)

| # | Function / Scope (`7adff72` line) | Phase 2.1 Observational Storage Change |
|---|---|---|
| G1 | Global profiler vars (`L35`) | Added `g_fam_perf_executed`, `g_fam_perf_last_csv`, `g_fam_perf_last_csv_errors`, `g_fam_perf_last_rows` |
| 1 | `FAMPerfStart` (`L55`) | Resets the 4 profiler status globals per run |
| 2 | `FAMPerfReport` (`L152`) | Adds explicit `FileFlush(h)` before `FileClose(h)` and records profiler CSV filename, row count, error count (zero change to profiler timings/counters) |
| G2 | Global after all 219 `input`s (`L1296`) | Phase 2.1 globals, JSON/path/hash/copy/CF helpers, and `FAMRun_WriteInputsJson` (all 219 inputs) |
| 3 | `ME_ExportCSV` (`L11320`) | Tracks `g_fam_run_me_errors` / `g_fam_run_me_rows` |
| 4 | `RX_BeginRun` (`L13538`) | Aligns `g_rx_run.run_id` with `g_fam_run_id` in Tester; adds `ArrayResize(..., 0, 2048)` & `ArrayResize(..., 0, 8192)` (`reserve_size`) |
| 5 | `RX_Event` (`L13551`) | Adds `reserve_size = 8192` to `ArrayResize(g_rx_events, g_rx_event_count+1, 8192)` |
| 6 | `RX_CaptureStep1Snapshot` (`L13559`) | Adds `reserve_size = 2048` to `ArrayResize(g_rx_rows, g_rx_row_count+1, 2048)` |
| 7 | `RX_ExportAll` (`L13983`) | Routes `*_Manifest.json` via `FAMRun_CommonPath(...)`, adds `FileFlush(...)` before every `FileClose(...)`, records row/event/write-error counts |
| 8 | `SafeOpenHTML` (`L14596`) | Routes `filename` through `FAMRun_CommonPath(filename)` (no-op in Live); increments `g_fam_run_write_errors` on failure |
| 9 | `SafeOpenCSV` (`L14608`) | Routes `filename` through `FAMRun_CommonPath(filename)` (no-op in Live); adds `FileFlush(h)` after BOM/`sep=,`; tracks open errors |
| 10 | `SafeOpenAppend` (`L14646`) | Routes `filename` through `FAMRun_CommonPath(filename)` (no-op in Live); tracks open errors |
| 11 | `ReferenceResearchRunId` (`L16778`) | Returns unified `g_fam_run_id` when Tester run is active (Live unchanged) |
| 12 | `ReferenceResearchOpenCsv` (`L16792`) | Routes `filename` through `FAMRun_CommonPath(filename)` (Live unchanged); tracks open errors |
| 13 | `ReferenceResearchLogCandidates` (`L16911`) | Adds `FileFlush(h)` before `FileClose`, records `g_fam_run_div_file`, `g_fam_run_div_rows`, `g_fam_run_div_errors` |
| 14 | `ExportProfileStatisticsCSV` (`L17886`) | Tracks `g_fam_run_prof_errors` and `g_fam_run_prof_rows = 4` |
| 15 | `ExportPositionOpenDatasetCSV` (`L19345`) | Tracks `g_fam_run_po_errors` and `g_fam_run_po_rows` |
| 16 | `ExportStep1OutcomeComparisonCSV` (`L19683`) | Tracks `g_fam_run_s1c_errors` and `g_fam_run_s1c_rows` |
| 17 | `ExportStep1OutcomeComparisonSummaryCSV` (`L19763`) | Tracks `g_fam_run_s1cs_errors` and `g_fam_run_s1cs_rows = TF_COUNT * 7` |
| 18 | `ExportStepPlacementResearchCSV` (`L19807`) | Tracks `g_fam_run_sp_errors` and `g_fam_run_sp_rows` |
| 19 | `ExportPositionOpenIndicatorStatsCSV` (`L19912`) | Tracks `g_fam_run_pois_errors` and exact `g_fam_run_pois_rows` |
| 20 | `ExportPositionOpenSummaryReport` (`L19993`) | Routes `PositionOpenSummary_<Symbol>.txt` through `FAMRun_CommonPath(fn)` + error tracking |
| 21 | `CF_LogEvent` (`L20191`) | Promotes local `static int fh` to global `g_cf_fh` + tracks `g_cf_local_path`, `g_cf_row_count`, `g_cf_write_errors` so `OnDeinit` flushes & closes cleanly |
| 22 | `C2M2_LogStep34Decision` (`L20313`) | Promotes local `static int fh` to global `g_c2m2_fh`, routes `output_file` through `FAMRun_CommonPath(...)`, tracks row/error counts, closed by `CF_Close()` |
| G3 | Global before `OnInit` (`L46583`) | Phase 2.1 lifecycle, pre-cleanup trade summary snapshot, Manifest writer, and `FAMRun_Finalize` |
| 23 | `OnInit` (`L46584`) | Calls `FAMRun_Init()` right after `FAMPerfStart(g_testing)` & `g_visual` assignment (no-op for paths in Live) |
| 24 | `OnDeinit` (`L47177`) | Exact safe tail sequence: `RX_ExportAll()` → `CF_Close()` → `FAMRun_SnapshotPreCleanupStats()` → `GannFanDeleteChartObjects()` → `S2D_FinalCleanupOnly(reason)` → `FAMPerfReport(reason)` → `FAMRun_Finalize(reason)` |
| 25 | `OnTick` (`L48653`) | Updates `g_fam_run_first_bar`, `g_fam_run_last_bar`, `g_fam_run_bars_processed` **strictly inside `if(cur_bar != last_bar)`** (0 per-tick overhead, 0 `Print` calls) |
| 26 | `CopyFileToCommonFiles` (`L49884`) | Routes `dst_rel_path` via `FAMRun_CommonPath(...)` + `FileFlush(dst)` |
| 27 | `SS_SavePngBytesToFiles` (`L50130`) | Routes `FILE_COMMON` PNG copy via `FAMRun_CommonPath(rel_path)` + `FileFlush` + `g_fam_run_png_errors` |
| 28 | `GannResearchExportAtSignal` (`L53499`) | Adds `FileFlush(h)` before `FileClose`, records `g_fam_run_gann_file`, `g_fam_run_gann_rows`, `g_fam_run_gann_errors` |
| 29 | `CaptureStopScreenshotInternal` (`L54718`) | Creates `FILE_COMMON` screenshot folders under `FAMRun_CommonPath(...)`, increments `g_fam_run_stop_png_saved` |
| 30 | `CaptureWinScreenshotForSetup` (`L54921`) | Creates `FILE_COMMON` screenshot folders under `FAMRun_CommonPath(...)`, increments `g_fam_run_win_png_saved` |
| 31 | `ExportToExcel` (`L55582`) | Checks `FileIsExist(FAMRun_CommonPath(fn), FILE_COMMON)` so legacy Excel export never appends to root `FILE_COMMON` files in Tester |

*(Total modified existing functions: 31 including `ExportToExcel`, plus 3 global declaration blocks.)*

### B. Newly Added Functions (`19` functions)

`FAMRun_EscapeJson`, `FAMRun_JsonDouble`, `FAMRun_SanitizeToken`, `FAMRun_HashString32`, `FAMRun_TimeISO`, `FAMRun_GetId`, `FAMRun_CommonPath`, `FAMRun_QueryFileSize`, `FAMRun_CopyLocalFileToRunFolder`, `CF_Reset`, `CF_Close`, `FAMRun_WriteInputsJson`, `FAMRun_WriteFileEntryJson`, `FAMRun_SnapshotPreCleanupStats`, `FAMRun_TesterModeStr`, `FAMRun_WriteManifestFile`, `FAMRun_Init`, `FAMRun_AppendReason`, `FAMRun_Finalize`.

---

## 4. Trading-Logic Invariance & Hot-Path Audit

Automated byte-for-byte AST/body comparison between clean `7adff72` and patched `7adff72` verified:
- **18/18 protected trading/signal/Gann/ladder/veto/finalizer functions are 100% BYTE-IDENTICAL:**
  `ReferenceStepMultiplier`, `ReferenceFindPattern`, `ReferenceHandleSignal`, `ReferenceProcessClosedBar`, `ReferenceProcessNewBar`, `OpenReferenceTrade`, `ManageReferenceSetup`, `ManageSetups`, `CloseSetupWithReason`, `HandleExternalClose`, `AccountStopCheck`, `PlaceEntry`, `CreateSetupWithPrediction`, `ReferenceResearchFindBest`, `GannComputeFanForRates`, `C2M2_Step34ShouldVeto`, `FinalizePositionOpenRecordsForSetup`, `RX_FinalizeSetup`.
- **260/260 `input` and `input group` declarations (`219` runtime inputs + `41` groups):** 100% BYTE-IDENTICAL (zero default changes, zero reordered/added/removed inputs).
- **Zero `MathSrand(` / `MathRand(` calls added** (RunID uses deterministic 32-bit FNV-1a over `TERMINAL_DATA_PATH|ACCOUNT_LOGIN|ChartID()` + `TimeLocal` + `GetTickCount64` + `GetMicrosecondCount` + `FileIsExist` claim loop).
- **Zero `Print(` calls added in `OnTick`**.
- **Hot-path overhead:** Only 3 integer assignments (`first_bar`, `last_bar`, `bars_processed++`) inside `if(cur_bar != last_bar)` (once per M1 bar, never per tick), and `reserve_size` (`2048`/`8192`) reduces `ArrayResize` heap reallocations in `RX_CaptureStep1Snapshot` & `RX_Event`.
- **Live invariance:** When `g_testing == false`, `g_fam_run_active` stays `false`, so `FAMRun_CommonPath(fn)` returns `fn` unchanged, `FAMRun_Finalize` returns immediately, and all Live paths, backups (`SaveSetupID`, `SaveStats`, `SaveSetupBackup`, `SaveStepBackup`), and charts remain 100% untouched.
- **Static syntax & JSON validity:** Bracket balance `(0, 0, 0)` identical to base; no unsuffixed >32-bit integer literals; simulated `FAMRun_WriteManifestFile` output parsed cleanly via Python `json.loads()` with all `36` top-level keys, `219` inputs, and `17` file entries.

---

## 5. Final Output Folder Structure (Strategy Tester)

```text
<TERMINAL_COMMONDATA_PATH>\Files\FAM_Runs\<RunID>\
├── FAM_RunManifest_<RunID>.json                                       # Written INCOMPLETE at OnInit, updated COMPLETE at OnDeinit
├── FAM_MT5Research_TESTER_<Magic>_<Symbol>_<RunID>_DivergenceCandidates.csv
├── FAM_MT5Research_TESTER_<Magic>_<Symbol>_<RunID>_GannSignal.csv
├── MarketEdge_<TargetVersion>_<Symbol>.csv
├── RX_<Symbol>_RX_<RunID>_Features.csv
├── RX_<Symbol>_RX_<RunID>_Labels.csv
├── RX_<Symbol>_RX_<RunID>_SetupLifecycleEvents.csv
├── RX_<Symbol>_RX_<RunID>_Manifest.json
├── RX_<Symbol>_RX_<RunID>_DatasetQualityReport.html
├── PositionOpenDataset_<Symbol>.csv
├── StepPlacementResearch_<Symbol>.csv
├── Step1_OutcomeComparison_<Symbol>.csv
├── Step1_OutcomeComparison_Summary_<Symbol>.csv
├── PositionOpenIndicatorStats_<Symbol>.csv
├── PositionOpenSummary_<Symbol>.txt
├── ProfileStats_<Symbol>_<ProfileName>.csv
├── PERF_AUDIT_<Tick64>_<Micro64>.csv                                  # Verified non-destructive copy from Agent Sandbox
├── CF_events_m<Mode>.csv                                              # Verified non-destructive copy from Agent Sandbox (if CF rows > 0)
└── [optional if inp_tester_screenshot_enable=true] FAM_StopScreenshots\<Symbol>\.../*.png
```

---

## 6. Known `UNKNOWN` Items & Remaining Limitations

1. **No MetaEditor / MT5 runtime in sandbox:** Compilation in MetaEditor, actual MT5 backtest execution time, exact Agent-to-Common `FileCopy` behavior under Windows UAC/antivirus, and runtime trade-for-trade equivalence vs unpatched `7adff72` are **`UNKNOWN` until compiled and tested in MT5**.
2. **Compile-time provenance fields:** `build_commit`, `source_sha256`, and `ex5_sha256` default strictly to `"UNKNOWN"` (zero guessed provenance). `build_commit` can be injected cleanly via `#define FAM_BUILD_COMMIT "<git_sha>"` before compiling in MetaEditor if desired.
3. **Optional heavy-chain (`inp_enable_export=true`) auxiliary files:** Core 10 datasets + `SafeOpenCSV`/`SafeOpenHTML`/`SafeOpenAppend`/`ExportToExcel` are routed into `FAM_Runs\<RunID>\`. Legacy Stage2B/RiskLab/Stage2D standalone text/CSV diagnostics (disabled by default in backtesting) that call raw `FileOpen(..., FILE_COMMON)` were intentionally left outside Phase 2.1 scope to minimize patch surface.
4. **Deferred observational phases (intentionally NOT implemented in Phase 2.1):**
   - `MarketEdge` remains at 0 rows until **P2** (`ME_RegisterSignal` 4-scale Regular+Hidden observational integration).
   - `DivergenceCandidates` / `GannSignal` → `SetupID` linkage (`CandidateID`/`SignalID`) awaits **P1** & **P3** design approval.
5. **Concurrent Windows file-claim race window:** `FAMRun_Init` combines `TimeLocal`, `GetTickCount64`, `GetMicrosecondCount`, 32-bit FNV-1a hash of per-Agent `TERMINAL_DATA_PATH|ACCOUNT_LOGIN|ChartID()`, and a `FileIsExist` claim loop; since MQL5 lacks OS-level `O_CREAT|O_EXCL`, uniqueness across concurrent MT5 Tester Agents relies on distinct `TERMINAL_DATA_PATH` (`Agent-127.0.0.1-3000` vs `3001`, etc.) plus high-resolution counters.
