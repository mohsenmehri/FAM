# EXPORTER_STATIC_AUDIT — `FAM_Historical_Data_Exporter.mq5` v1.1.0

Stage 35.2 · static audit only.
**Compile status: NOT_TESTED. Runtime status: NOT_TESTED.** No MetaEditor and no MT5
terminal exist in the research environment, so nothing in this document is an execution
result. Every claim below is a property of the source text, checkable by reading it, plus
one executed test of the *verifier* (`25_exporter_selftest.py`, 6/6 cases as expected).

Baseline audited: v1.0.0 (commit `b821dbf`) → hardened into v1.1.0.

---

## 1. Findings that changed the design (the four that matter)

| # | finding | consequence |
|---|---|---|
| **F1** | The Stage-24 engine **does not use `iRSI`/`iATR`** for divergence maths. It runs its own `ta.rma` chain: `ReferenceRMAUpdate` L16678, `ReferenceRSIUpdate` L16696, ATR at L16719-16720 (`g_ref_atr14` with a hard-coded 14). The `iRSI` handle at L17465 exists only to **draw a chart pane**. | v1.0.0 exported `iRSI`/`iATR` and labelled them "Wilder". That is a different indicator. v1.1.0 implements the engine recurrence and exports **both**, in separate columns. |
| **F2** | The engine's RSI/ATR are **path dependent** from the first bar the chain ever saw. | Bit-exact reproduction is impossible without knowing the EA's start bar. v1.1.0 seeds the chain `InpWarmupBars` before `InpFrom`, flags every seeded row (`warmup=TRUE`), and the contract claims **consistency, never identity**. |
| **F3** | `TERMINAL_MAXBARS` silently truncates the series (default is often 100 000 bars; 12 years of M1 is ~6.2 M). | v1.1.0 reads `TERMINAL_MAXBARS`, compares it with `SERIES_BARS_COUNT`, marks `maxbars_limited=YES`, forces status `PARTIAL`, and the verifier turns that into a hard **FAIL**. |
| **F4** | A run that wrote nothing, or lost a block, could still look successful. | v1.1.0 writes `_M1_STATUS.csv` **once, at the very end**, with an explicit `COMPLETE/PARTIAL/FAILED` and a machine-readable definition of COMPLETE. The verifier refuses to run without that file. |

---

## 2. Item-by-item audit (the required checklist)

### 2.1 MQL5 API correctness

| API | use | verdict |
|---|---|---|
| `SymbolSelect`, `SymbolInfoInteger/Double/String` | spec block | OK |
| `SeriesInfoInteger(SERIES_FIRSTDATE / SERIES_LASTBAR_DATE / SERIES_BARS_COUNT / SERIES_SYNCHRONIZED)` | extent, edge guard, synchronization | OK |
| `TerminalInfoInteger(TERMINAL_MAXBARS / TERMINAL_BUILD)` | truncation guard, provenance | OK |
| `Bars(symbol, TF)`, `iBarShift` | index resolution | OK — `-1` is handled, not ignored |
| `CopyRates`, `CopyBuffer`, `BarsCalculated`, `IndicatorRelease` | data path | OK |
| `FileOpen/FileWrite/FileClose`, `FolderCreate` | output | OK |
| `iRSI`, `iATR` | **cross-check only** | OK — never labelled as the engine value |
| `TimeToStruct`, `TimeCurrent`, `TimeToString` | time handling | OK |
| `%I64d` in `PrintFormat` | — | **removed** in v1.1.0; long values are passed as strings to avoid format-specifier portability |
| `#property strict` | — | **removed** (MQL4 property, not meaningful in MQL5) |
| formatting check | — | braces 78/78; parentheses balanced 557/557 outside strings and comments |

### 2.2 `CopyRates` and `CopyBuffer`

* Both are called with the **same `start`/`count`**, so `rates[i]` and `buf[i]` describe the
  same bar by construction.
* Position semantics: `start` counts **backwards from the newest bar**; the returned arrays
  are ordered **oldest → newest**. Both facts are relied upon and stated in the contract.
* Blocks are walked from the **oldest** series position down to `right_pos`, so the emitted
  file order is chronological without a sort.

### 2.3 Physical vs logical array order

Logical order is chronological; physical order is by series position descending. The audit
records this explicitly because a reader who assumes "index 0 = oldest bar of the series"
would mis-align every column. `for(int i = 0; i < got; i++)` walks the block from oldest to
newest, which is the only order in which the recursive RSI/ATR chain can be advanced.

### 2.4 Timestamp / OHLC / RSI / ATR alignment

* Timestamp comes from `rates[i].time`, OHLC from `rates[i]`, RSI/ATR from the *same* `i`.
* The recursive chain is advanced **before** the range filter, so warm-up bars are consumed
  in order and `InpFrom` starts with a converged state.
* `rsi_engine_first_valid_bar_index` / `atr_engine_first_valid_bar_index` are written to the
  status file, so the warm-up length is a recorded fact, not an assumption.
* The verifier recomputes both columns from the exported OHLC and fails on any mismatch
  (self-test case `bad_rsi_value` → FAIL).

### 2.5 `BarsCalculated`

`WaitIndicatorReady()` (L467) polls `BarsCalculated(handle)` up to 200 × 100 ms (20 s) and
requires it to be ≥ the series length before any `CopyBuffer`. A shortfall marks the export
`PARTIAL`. This applies only to the cross-check indicators; the engine columns need no
handler at all, which is one more reason they are the primary output.

### 2.6 `SERIES_SYNCHRONIZED`

`WaitSeriesSynchronized()` (L484) requires `SERIES_SYNCHRONIZED == 1` **and**
`SERIES_BARS_COUNT >= needed`, polling for up to 20 s. On timeout the export is marked
`PARTIAL` with the exact sync value printed.

### 2.7 `TERMINAL_MAXBARS`

See F3. The check is `series_bars >= maxbars - 1`; equality means the series is *sitting on
the cap*, which is indistinguishable from a genuine history start. The audit therefore
treats it as a defect: raise "Max bars in chart" to unlimited before exporting. This is
stated in the guide as a mandatory pre-step.

### 2.8 Server history limit

`SERIES_FIRSTDATE` is compared with `InpFrom`; if the server's first bar is later, the export
is `history_clipped=YES` → hard FAIL in the verifier. The actual first available date is
written to `_SYMBOL.csv` and `_STATUS.csv` so the user can see *how much* is missing.

### 2.9 Indicator warm-up

`InpWarmupBars` (default 20 000) seeds the chain before `InpFrom`. The engine needs 14
samples for the RMA seed plus one bar for the first change, i.e. ~16 bars; 20 000 is chosen
so that a restart later in the file cannot stumble on a cold state. Every seeded row is
written with `warmup=TRUE, in_requested_range=FALSE` so downstream code cannot mistake it
for in-range data.

### 2.10 RSI Wilder matching the real Stage-24 engine

Implemented exactly as `ReferenceRMAUpdate`/`ReferenceRSIUpdate`:

```
rma(sample, n):  if count < n:  sum += sample; count++
                                if count < n: return EMPTY
                                value = sum / n
                 else:          value = (1/n)·sample + (1 − 1/n)·value
rsi:  up   = rma(max(Δclose, 0), 14)
      down = rma(max(−Δclose, 0), 14)
      rsi  = 100                     if down == 0
           = 0                       if up == 0
           = 100 − 100/(1 + up/down) otherwise
```
Two details that a textbook Wilder RSI would get wrong and that are reproduced here:
**the seed is the arithmetic mean of the first 14 samples** (not the first value), and the
first bar of the chain produces **no RSI at all** (`have_prev == false`).

### 2.11 Incomplete-bar prevention

A bar is written only if `t + 60 <= TimeCurrent()` and `t != SERIES_LASTBAR_DATE`. Both
conditions are needed: the first catches the forming bar, the second catches the boundary
case where the tester clock and the series edge disagree. Skipped bars are counted in
`skipped_incomplete_bars`.

### 2.12 Error handling and bounded retry

`CopyRatesRetry` / `CopyBufferRetry` retry `InpRetryCount` (default 3) times with linear
back-off, log every attempt with `GetLastError()`, and count into `copy_retries`. After the
last attempt the block is classified `failed` or `partial` and the export continues — a
single bad block never silently truncates the file, and never produces a `COMPLETE` status.

### 2.13 No "success" status with incomplete output

`WriteStatus()` (L504) runs exactly once and writes `status` plus the definition:

> COMPLETE only if: no failed block, no empty block, every requested year written with
> rows>0, no duplicate time, monotonic time, and no maxbars/history clipping.

The verifier re-derives COMPLETE from the artefacts and ignores the status claim when it
disagrees (`completeness` check). Note one honest gap: the exporter cannot verify
"every requested year has rows>0" by itself because it does not know the market calendar; it
reports the per-year counts and lets the verifier apply the rule.

### 2.14 Price decimal precision

Every price column is written with `DoubleToString(value, SYMBOL_DIGITS)`. `spread_price` is
`spread_points × POINT`, also printed at `digits`. The verifier re-checks that no price field
carries more than `digits` decimals. Indicator columns are printed at 6 decimals — enough for
RSI (0–100) and for ATR at gold's scale, and the verifier's tolerance is 1e-6 relative / 1e-4
absolute for RSI.

### 2.15 Duplicate bars

Detected by time comparison against the previous written bar; counted in `duplicate_times`;
the second copy is dropped (never averaged, never merged); `InpAbortOnDuplicate` makes it
fatal for users who prefer a hard stop.

### 2.16 Market closure vs unknown data gap

`ClassifyGap()` (L249) labels every gap:

| label | rule | meaning |
|---|---|---|
| `WEEKEND` | missing ≥ 1200 min and starts Friday ≥ 21:00 server / ends Sunday, or ≥ 2400 min | expected venue closure |
| `HOLIDAY_SUSPECTED` | missing ≥ 600 min landing on 1–2 Jan, 24–26 Dec, 3–5 Jul, or the Easter window | **heuristic** |
| `LONG_HOLE_UNCLASSIFIED` | missing ≥ 600 min, not matching the above | long hole, reason unknown |
| `UNKNOWN_HOLE` | everything else | **data we do not have** |

The classification is explicitly **not authoritative**: it is computed on broker server time
(not UTC), the holiday list is a hard-coded approximation, and a broker's "holiday" may be a
data outage. Only `UNKNOWN_HOLE` is treated as presumptively missing data; the others are
reported, never assumed.

### 2.17 No synthetic gap filling

No row is ever created for a missing minute. Gaps exist only as (a) the `gap_minutes_before`
/ `gap_kind` columns of the following bar, and (b) rows in `_M1_GAPS.csv`.

### 2.18 RAM control

* One block in memory at a time. Default 25 000 bars ≈ 25 000 × (60 B `MqlRates` + 8 B × 2
  buffers) ≈ 2 MB; hard cap 200 000 bars ≈ 15 MB.
* No global array of bars; the recursive indicators keep O(1) state.
* The gap log is streamed and capped by `InpMaxGapLogRows` (capped runs mark `PARTIAL`).
* Duplicate detection keeps one timestamp, not a set.

### 2.19 Progress logging

`Progress()` prints `block / position range / bars read / rows written / elapsed /
rows-per-second / ETA` every `InpProgressEveryN` blocks and appends the same numbers to
`_M1_PROGRESS.csv`, so a long run can be watched without reading the Experts tab.

---

## 3. What is still open

| item | status | reason |
|---|---|---|
| Compile | **NOT_TESTED** | no MetaEditor |
| Runtime | **NOT_TESTED** | no MT5 terminal, no broker history |
| `CopyRates` behaviour under a moving right edge | designed + logged, **not observed** | needs a live terminal |
| `TERMINAL_MAXBARS` value on the user's machine | **unknown** | must be read from `_SYMBOL.csv` after the run |
| Server history start for XAUUSD | **unknown** | idem |
| Whether exported bars equal tester bars | **unprovable from this file set** | see contract §7 |

## 4. Verifier test result (the only executed evidence in this document)

`python3 research/scripts/25_exporter_selftest.py` → **6/6**:

| fixture | expected | got |
|---|---|---|
| clean export | PASS (0) | PASS |
| duplicated timestamp | FAIL (2) | FAIL |
| corrupted RSI value | FAIL (2) | FAIL |
| exporter status PARTIAL | PARTIAL (1) | PARTIAL |
| `maxbars_limited=YES` | FAIL (2) | FAIL |
| reference-count mismatch | PARTIAL (1) | PARTIAL |

This tests the checker, not the market data and not the MQL5 script.
