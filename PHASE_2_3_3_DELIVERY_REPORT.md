# FAM v9.243 — Phase 2.3.3 Delivery Report: Real MT5 Runtime Findings & Exact Trading Pattern Integrity

**Branch:** `arena/a9d26105-fam`  
**Contract Phase:** `2.3.3` (`FAM_CONTRACT_PHASE = "2.3.3"`)  
**MarketEdge Schema Version:** `V924_MARKET_EDGE_SCHEMA_V3_3`  
**Verifier Mode:** `PHASE_2_3_3_STRICT` (backward-compatible with `2.1.2`, `2.2`, `2.3`, `2.3.1`, and `2.3.2`)  
**Real MT5 Run Audited:** `origin/main@88654dd050511ecb4068ab0b3e44a34fb9cc82e4` (`File/FAM_Runs/20140305_000000_T343300171_U539_A42298BB9_XAUUSD_PERIOD_M1`) vs `0eea828` (`Files/` Phase 2.2)  
**Sole `.mq5` Deliverable:** `deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5` (`65,187` lines, `2,865,441` bytes, `SHA256 = 404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692`)  
**Automated Verification Suite:** **`86 / 86` PASS (`0` skipped, `0` warnings)** — `tests/test_verify_dataset_contract.py`  
**Trading Logic Changes:** **ZERO** (all `260` `input` lines / `219` parameters and all `23` core trading/order/risk/fill functions are 100% byte-identical to `7adff72`; `ManageReferenceSetup` adds strictly 1 observational `RX_ObserveActiveTarget` call; `Bot/` is 100% untouched).

---

## 1. Executive Summary: Real MT5 Audit Findings (`88654dd` vs `0eea828`)

Auditing the real MT5 Phase 2.3.2 backtest (`origin/main@88654dd050511ecb4068ab0b3e44a34fb9cc82e4`, XAUUSD M1 `2014.03.05–2014.05.21`, `70,489` bars) against the Phase 2.2 baseline (`0eea828`) proved **100% canonical trading equivalence**:
- **0 domain diffs**, **`-458.80 USD`** total realized PnL, **`70` setups**, **`128` positions**, exact step counts & order sequence.
- **0 `SignalTimestamp` causality leaks** (`P3Time <= ConfirmationTime < ConfirmationAvailableTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime` passed on all `19,269` MarketEdge rows).

However, deep forensic inspection of the real MT5 outputs exposed **3 P0 data-integrity defects** and **1 P1 artifact-preservation defect**, all of which are fixed at root cause in Phase 2.3.3 and machine-enforced by `scripts/verify_dataset_contract.py`:

| ID | Priority | Exact Real-MT5 Evidence (`88654dd`) | Phase 2.3.3 Root-Cause Fix | Machine-Enforced? |
|---|---|---|---|---|
| **P0-1** | **P0** | `MEStream_EnsureOpen()` previously reset `g_fam_st_me` AFTER `MEStream_AppendRecord()` incremented `rows_attempted` for row #1, causing manifest `DS-04` to report `rows_attempted=19268` vs `rows_written=19269` (`ROW_LOSS_MARKET_EDGE: 19268 != 19269`). | Removed `g_fam_st_me.Reset()` from `MEStream_EnsureOpen()` and ensured `MEStream_EnsureOpen()` runs BEFORE incrementing `g_fam_st_me.rows_attempted++` (already patched in `a8a3b438` and retained/verified in Phase 2.3.3). Verified across row counts `0`, `1`, `2`, `64`, `65`, `19269`, `FileOpen` failure, and `PartialWrite` recovery. | **YES** (`test_81`, `test_84`, `test_85`) |
| **P0-2** | **P0** | Of `84` real trading signals (`55` matched, `29` unmatched) and `70` executed setups (`46` matched, `24` unmatched with `18` differing pivots and `0/29` exact same-bar `DS-02` matches), legacy `ME_ResolvePrimaryCandidateOnBar()` silently fell back to rank 2–6 non-matching candidates — attaching a **false `CandidateID`** from a different divergence pattern (different `P1Time/P2Time/P3Time` or `PivotScale`)! | **1.** Eliminated `ME_ResolvePrimaryCandidateOnBar()` completely; replaced with `ME_ResolveCandidateMatchOnBar()` which attaches `CandidateID` **ONLY** on an exact `(P1Time, P2Time, P3Time, ConfirmationTime, Side, PivotScale)` match (`MatchType="EXACT"`), and otherwise leaves `CandidateID=""` while recording diagnostic `NearestCandidateID` and `MatchType ∈ {SAME_PIVOTS_DIFF_SCALE, SAME_P3_SAME_SCALE_DIFF_P1P2, SAME_P3_DIFF_SCALE_DIFF_P1P2, SAME_BAR_SAME_SCALE_DIFF_P3, SAME_BAR_OTHER, NO_RESEARCH_CANDIDATE_ON_BAR}`.<br>**2.** Added new mandatory dataset **`DS-10 TradingDivergenceSignals`** (`54` cols, `;`-delimited, `CRLF`, `FAM_RunManifest` now **18 entries**) logging **100% of trading-engine divergence signals** (executed + rejected) with deterministic `TradingPatternID`.<br>**3.** Added **`TRADING_PATTERN_INDEPENDENT`** rows (`RecordSource`, `TradingPatternID`, `NearestCandidateID`, `MatchType` -> `DS-04 = 451` cols) via `ME_RegisterTradingPatternCandidate()` so unmatched trading signals STILL receive full 8-horizon MarketEdge labels without ever fabricating a `CandidateID`!<br>**4.** Propagated `TradingPatternID`, `NearestCandidateID`, `MatchType` across `DS-03` (`37` cols), `DS-05a` (`470` cols), `DS-05b` (`114` cols), `DS-05c` (`12` cols), `DS-06` (`488` cols), and `DS-07` (`82` cols).<br>**5.** Verifier independently cross-checks `(P1Time, P2Time, P3Time, ConfirmationTime, Side, PivotScale)` in SQLite against `DS-02`, rejecting BOTH forged exact matches AND missed exact matches (`MISSED_EXACT_MATCH_IN_DS02`)! | **YES** (`test_80`, `test_82`, `test_85`, `test_87`) |
| **P0-3** | **P0** | Real `SetupID=1` (BUY, `TP1=1336.93`) closed via dynamic `EMA200` broker TP at `1336.45` (`0.48` below `TP1`), yet Phase 2.3.2's single-definition touch tracker conflated (a) already-beyond-target-at-entry, (b) first directional cross after entry, (c) first touch after step activation, and (d) actual broker TP execution (`EMA200_DYNAMIC` / `NET_BE_DYNAMIC` / `LADDER_TP1..5`). Across the `70` real setups (`TP1=30`, `TP2=67`, `TP3..5=70` non-zero targets), ~45+ closed via dynamic EMA200 or clamped `NET_BE_DYNAMIC` broker TP. | Expanded `DS-05b` (`RX_Labels`) additively to **`114` columns** (`+58` tail cols over V3.2) cleanly separating all **3 First-Touch definitions** for `TP1..TP5` + **Active Target & Broker TP Execution Attribution**:<br>• **Def 1:** `TP{k}_AlreadyBeyondTargetAtEntry` (`0/1`)<br>• **Def 2:** `TP{k}_FirstDirectionalCrossAfterEntry`, `TP{k}_FirstCrossTime/Price/Type` (strict `prev -> curr` directional cross after `Step1FillTime`)<br>• **Def 3:** `TP{k}_FirstTouchAfterStepActivation`, `TP{k}_PostActTouchTime/Price/Type` (strictly mirrors legacy `HitTP{k}`/`TP{k}Time`/`TP{k}TouchPrice`, armed only after Step `k` activates!)<br>• **Active Target & Broker TP Attribution:** `LastActiveTargetType`, `LastActiveTargetPrice`, `ActiveTargetChangedCount`, `BrokerTPExecutionFlag`, `BrokerTPExecutionTime`, `BrokerTPExecutionPrice`, `BrokerTPExecutionTargetType ∈ {LADDER_TP1..5, EMA200_DYNAMIC, NET_BE_DYNAMIC, UNKNOWN, NOT_APPLICABLE}`, plus `EMA200AtEntry_AlreadyBeyondAtEntry`, `EMA200AtEntry_CrossType`, `EMA200Dynamic_CrossType`.<br>• Verifier enforces strict directional touch-price inequalities (`BUY: touch >= TPk`, `SELL: touch <= TPk`), catching the exact `SetupID=1` (`1336.45 < 1336.93`) defect! | **YES** (`test_80`, `test_83`, `test_85`) |
| **P1** | **P1** | Git's text normalization rewrote CRLF -> LF on **`15 / 17`** CSV/text files committed in `88654dd:File/FAM_Runs/...`, breaking byte-exact `file_size_bytes` verification against `FAM_RunManifest`. | **1.** Added `FAM_Runs/** -text`, `**/FAM_Runs/** -text`, and `*.zip binary` to `.gitattributes` (verified via `git check-attr text binary`).<br>**2.** Added native byte-preserving `.zip` run archive support (`resolve_run_input()` with path-traversal rejection) to BOTH `scripts/verify_dataset_contract.py` AND `scripts/compare_backtest_runs.py`!<br>**Important Branch Note:** `.gitattributes` is active on branch `arena/a9d26105-fam` ONLY until merged into `main`. If uploading a new MT5 run onto `main` before merge, **upload it as a `.zip` archive** so Git cannot rewrite CRLF line endings! | **YES** (`test_80`, `test_84`) |

---

## 2. Additive Schema Summary (`V3.2 -> V3.3`, Zero Breaking Changes)

All existing columns remain in their exact positions and semantics. `FAM_RunManifest` now registers **18 datasets** (`DS-01` manifest + `DS-02..DS-09` + **`DS-10`**):

| Dataset ID | Dataset | V3.2 (`2.3.2`) | V3.3 (`2.3.3`) | Delta | Phase 2.3.3 Additive Tail |
|---|---|---:|---:|---:|---|
| `DS-02` | `DivergenceCandidates` | 59 | **59** | `0` | Unchanged (`CandidateID` + pivot coverage) |
| `DS-03` | `GannSignal` | 34 | **37** | `+3` | `TradingPatternID`, `NearestCandidateID`, `MatchType` |
| `DS-04` | `MarketEdge` | 447 | **451** | `+4` | `TradingPatternID`, `RecordSource`, `NearestCandidateID`, `MatchType` |
| `DS-05a` | `RX_Features` | 467 | **470** | `+3` | `TradingPatternID`, `NearestCandidateID`, `MatchType` |
| `DS-05b` | `RX_Labels` | 56 | **114** | `+58` | `TradingPatternID`, `NearestCandidateID`, `MatchType` (`+3`) + 3-Definition First-Touch for `TP1..TP5` (`+45`) + Active Target & `BrokerTPExecution*` (`+7`) + `EMA200*` Cross Metadata (`+3`) |
| `DS-05c` | `RX_SetupLifecycleEvents` | 11 | **12** | `+1` | `TradingPatternID` |
| `DS-06` | `PositionOpenDataset` | 485 | **488** | `+3` | `TradingPatternID`, `NearestCandidateID`, `MatchType` |
| `DS-07` | `StepPlacementResearch` | 79 | **82** | `+3` | `TradingPatternID`, `NearestCandidateID`, `MatchType` |
| **`DS-10`** | **`TradingDivergenceSignals`** *(NEW)* | — | **54** | **NEW** | `;`-delimited, UTF-8, `CRLF`, 100% of trading-engine divergence signals (executed + rejected), exact pivot/RSI/slope/match metadata |

*(Datasets `DS-05d`, `DS-05e`, `DS-06b..f`, `DS-08`, and `DS-09` [76 rows] are unchanged in dialect/column count.)*

---

## 3. Deliverable & Patch Integrity Verification

| Artifact | Size | SHA256 | Verification |
|---|---:|---|---|
| `deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5` | `2,865,441` B (`65,187` lines) | `404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692` | Sole `.mq5` in `deliverables/`; 0 NUL bytes; 0 `sizeof()`; 0 stale `ME_ResolvePrimaryCandidateOnBar`; balanced braces/parens/brackets; MQL5 declaration-before-use & prototype audit 100% PASS |
| `patches/phase_2_3_3_incremental_from_2_3_2.patch` | `100,507` B | `c3698a349f6df89e5e99b070f417e0309f199e5b34535c53fd00088592b5e78b` | Applies cleanly onto `a8a3b438` (`2.3.2` hotfix) -> **bit-for-bit exact** to `2.3.3` |
| `patches/phase_2_3_3_incremental_from_2_2.patch` | `244,825` B | `ccb5cf14adfb0097b6d1d67ca723bd05b52efb9daea7ad1f457d749670a4c41c` | Applies cleanly onto `53c6b38` (`2.2`) -> **bit-for-bit exact** to `2.3.3` |
| `patches/phase_2_3_3_exact_pattern_integrity_7adff72.patch` | `405,021` B | `fd0d5b0c0b0d22999edd6bf5b54cdae30f4e3b7f5fdc7f64bc263b2ec0099640` | Applies cleanly onto reconstructed `7adff72` -> **bit-for-bit exact** to `2.3.3` |

---

## 4. Automated Verification Results (`86 / 86` PASS)

Command: `python3 -m unittest discover -s tests -v`
- **Total:** `86` tests run in `32.6s` — **`86 OK`, `0` failed, `0` errors, `0` skipped, `0` warnings**.
- **Streaming Memory Benchmark (`test_29`):** `168,075` rows / `51.50 MB` verified in `19.4s` with **`2.69 MB`** peak Python heap.
- **New Phase 2.3.3 Tests (`test_80 .. test_86`):**
  - `test_80`: Valid 18-dataset Phase 2.3.3 run + nested ZIP + flat ZIP + CLI exit code `0` + malicious path-traversal ZIP rejection + same-phase dir-vs-zip `PASS (100% EQUIVALENT)`.
  - `test_81`: P0-1 `MEStream` state-machine verification (`0/1/2/64/65/19269`/FileOpen/PartialWrite) + off-by-1 `rows_attempted < rows_written` rejection.
  - `test_82`: P0-2 forged `TradingPatternExactMatch=1` pivot mismatch rejection, forged fallback `CandidateID` rejection, missed exact match (`MISSED_EXACT_MATCH_IN_DS02`) rejection, orphan `TradingPatternID` rejection, and missing `TRADING_PATTERN_INDEPENDENT` `DS-04` row rejection.
  - `test_83`: P0-3 real `SetupID=1` BUY-below-TP1 (`1336.45 < 1336.93`) rejection, SELL-above-TP1 rejection, pre-activation `TP2_FirstTouchAfterStepActivation=1` at `MaxStep=1` rejection, `FirstCrossPrice` directional violation rejection, and invalid `BrokerTPExecutionTargetType` rejection.
  - `test_84`: P1 `.gitattributes` `git check-attr` proof (`FAM_Runs/**` -> `text: unset`, `*.zip` -> `binary: set`) + deterministic audit against real `88654dd` run catching both `19268/19269` and CRLF size drift.
  - `test_85`: Full Phase 2.3.3 MQ5 source audit (sole deliverable, schema/manifest counts, 260 inputs & 23 core trading functions byte-identical to `7adff72`, all 3 patches bit-exact roundtrip).
  - `test_86`: Cross-phase `2.3.2 -> 2.3.3` comparator honest `NOT_COMPARABLE` / `DS-10 INTENTIONAL_PHASE_2_3_UPGRADE` / strict trading `FinalProfit` parity test.

---

## 5. Next Step: Real MT5 Validation Protocol (Awaiting User Backtest)

1. Compile `deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5` in MetaEditor (expect 0 errors).
2. Run the exact same XAUUSD `PERIOD_M1` backtest (`2014.03.05 – 2014.05.21`, Every tick based on real ticks, identical inputs).
3. **Compress the resulting `FAM_Runs/<RunID>` folder into a `.zip` archive** (strongly recommended until `.gitattributes` is merged into `main`, guaranteeing 100% byte-exact CRLF preservation!) and commit/upload it.
4. Run strict contract verification + A/B equivalence against the Phase 2.2 baseline:
   ```bash
   python3 scripts/verify_dataset_contract.py <path_to_run_dir_or_zip>
   python3 scripts/compare_backtest_runs.py <baseline_2_2_dir_or_zip> <candidate_2_3_3_dir_or_zip> --verify-contracts
   ```
5. Expected real-MT5 proof:
   - `verify_dataset_contract.py` -> **`PASS` (`PHASE_2_3_3_STRICT`)** with **0 errors**, **18/18 datasets**, `DS-04` `rows_attempted == rows_written`, **0 forged `CandidateID`s**, **0 missed exact matches**, **0 directional touch-price violations**, and exact `SetupID=1` attribution (`HitTP1=0`, `BrokerTPExecutionTargetType=EMA200_DYNAMIC`).
   - `compare_backtest_runs.py` -> **0 domain diffs** (`-458.80 USD`, `70` setups, `128` positions).
