# EXPORTER_DATA_CONTRACT — v1.1.0 (supersedes `HISTORICAL_DATA_CONTRACT.md`)

Producer: `research/mq5/FAM_Historical_Data_Exporter.mq5` v1.1.0 (MT5 **Script**, read-only).
Verifier: `research/scripts/verify_historical_export.py`.
Consumer: any later stage that needs bars, engine RSI/ATR, or symbol metadata.

The earlier `HISTORICAL_DATA_CONTRACT.md` remains valid for its caveats; this file replaces
its schema, because v1.1.0 exports the **engine's own** recurrence instead of `iRSI`/`iATR`.

---

## 1. Files

| file | content |
|---|---|
| `<SYM>_M1_<YYYY>.csv` | the bars for one calendar year (or `<SYM>_M1_ALL.csv`) |
| `<SYM>_M1_YEARS.csv` | per-year record count and first/last candle |
| `<SYM>_M1_GAPS.csv` | every missing range, classified, never filled |
| `<SYM>_M1_PROGRESS.csv` | one row per N blocks: read/written/elapsed/rate/ETA |
| `<SYM>_M1_STATUS.csv` | the single authoritative completeness statement |
| `<SYM>_SYMBOL.csv` | symbol spec, terminal identity, method descriptions, `TERMINAL_MAXBARS` |
| `<SYM>_VERIFY_REPORT.csv` | written by the verifier, not by the exporter |

## 2. Bar schema (26 columns, exact order)

| # | column | type | unit | guarantee |
|---|---|---|---|---|
| 1 | `time_server` | `YYYY.MM.DD hh:mm:ss` | broker server time | **not** UTC; the exporter never converts |
| 2 | `epoch` | integer | seconds | `time_server` as an integer; the join key for every other artefact |
| 3 | `open` | decimal | price | exactly `SYMBOL_DIGITS` decimals |
| 4 | `high` | decimal | price | idem |
| 5 | `low` | decimal | price | idem |
| 6 | `close` | decimal | price | idem |
| 7 | `tick_volume` | integer | ticks | as delivered; not comparable with tester ticks |
| 8 | `real_volume` | integer | lots | as delivered; `0` when unpublished |
| 9 | `real_volume_available` | `YES/NO` | – | `NO` ⇒ column 8 carries no information for that bar |
| 10 | `spread_points` | integer | points | `MqlRates.spread` |
| 11 | `spread_price` | decimal | price | `spread_points × POINT` |
| 12 | `rsi_engine` | decimal(6) | 0–100 | **the Stage-24 recurrence** (see §3); empty during warm-up |
| 13 | `rsi_metaquotes` | decimal(6) | 0–100 | `iRSI` cross-check; may be empty, never authoritative |
| 14 | `atr14_engine` | decimal(6) | price | `g_ref_atr14` = `ta.rma(TR, 14)` — the tolerance ATR |
| 15 | `atr_step_engine` | decimal(6) | price | `g_ref_step_atr` = `ta.rma(TR, inp_reference_atr_period)` |
| 16 | `atr4_research_engine` | decimal(6) | price | `g_ref_research_atr4` = `ta.rma(TR, inp_atr_period)` |
| 17 | `atr14_metaquotes` | decimal(6) | price | `iATR(14)` cross-check |
| 18 | `in_requested_range` | `TRUE` | – | only in-range bars are written, so this is always `TRUE`; kept as an explicit contract |
| 19 | `warmup` | `TRUE/FALSE` | – | `TRUE` = seeded bar before the requested range |
| 20 | `bar_complete` | `TRUE` | – | always `TRUE`; see §5 |
| 21 | `hour` | integer | server hour | precomputed to avoid re-deriving the timezone |
| 22 | `minute` | integer | – | idem |
| 23 | `dow` | integer | 0–6 | server day of week |
| 24 | `is_gap_after_prev` | `TRUE/FALSE` | – | first bar after a missing range |
| 25 | `gap_minutes_before` | integer | minutes | missing minutes immediately before this bar |
| 26 | `gap_kind` | enum | – | `WEEKEND` / `HOLIDAY_SUSPECTED` / `LONG_HOLE_UNCLASSIFIED` / `UNKNOWN_HOLE` |

## 3. Engine indicator definition (the part that must not be "improved")

Stage-24 source: `ReferenceRMAUpdate` L16678, `ReferenceRSIUpdate` L16696, true range at
L16713-16720.

```
rma(sample, n):                      # ta.rma
    if count < n:
        sum += sample ; count++
        if count < n: return EMPTY   # not enough samples yet
        value = sum / n              # <-- MEAN seed, not the first sample
    else:
        value = (1/n)·sample + (1 − 1/n)·value
    return value

true_range(bar):
    tr = high − low
    if a previous bar exists:
        tr = max(tr, |high − prev_close|, |low − prev_close|)   # same-bar max, as in the engine

rsi_step(close, prev_close):
    up   = rma(max(Δ, 0), 14)
    down = rma(max(−Δ, 0), 14)
    rsi  = 100                    if down == 0
         = 0                      if up == 0
         = 100 − 100/(1 + up/down)
```

Notes that are contractual:

1. `iRSI`/`iATR` are **not** the engine values. The engine's `iRSI` handle (EA L17465) only
   draws a chart pane.
2. The first bar of the chain has **no RSI** and its TR is `high − low` only.
3. Both recurrences are **path dependent**: the value at `InpFrom` depends on where the chain
   started. The exporter starts `InpWarmupBars` earlier and flags those rows.
4. Therefore: **consistency is provable; identity with the EA's internal chain is not.**
   A consumer must not claim more.

## 4. Alignment contract

`CopyRates(symbol, M1, start, count, rates)` and `CopyBuffer(handle, 0, start, count, buf)`
use the same `start`/`count`; both index from the newest bar backwards and both return arrays
ordered oldest → newest. Hence `rates[i]`, `rsi_mq[i]` and `atr_mq[i]` are the same bar, and
the recursive chain is advanced in that same `i` order.

Two runtime guards: a **right-edge re-read** when `SERIES_LASTBAR_DATE` changes mid-block, and a
**short-read** path that leaves the affected indicator field empty rather than zero.

An empty indicator field means *missing*. It never means zero.

## 5. No synthetic filling, no incomplete bars

* Missing minutes never become rows.
* `bar_complete` is always `TRUE` because a bar is only written when
  `t + 60 <= TimeCurrent()` **and** `t != SERIES_LASTBAR_DATE`.
* Duplicate timestamps are dropped and counted; backwards timestamps are counted and never
  silently reordered.
* A bar with contradictory OHLC is written **and** counted (`bad_ohlc_bars`): deleting it
  would hide a broker defect, and the verifier is designed to FAIL on it.

## 6. Completeness — definition and its limit

`<SYM>_M1_STATUS.csv` states:

> **COMPLETE** only if no failed block, no empty block, every requested year written with
> rows > 0, no duplicate time, monotonic time, and no `TERMINAL_MAXBARS` / server-history
> clipping.

The verifier re-derives this and refuses to trust the claim when they disagree. A run whose
status file is missing is treated as **unverified**, never as "probably fine".

**Reference count.** The Stage-24 backtest is reported to have used **4,131,559** M1 bars.
The exporter writes `rows_written`, `row_count_delta_vs_reference` and the explicit statement
`count_equality_is_not_proof`. Equal counts can coexist with different bars (different
server timezone handling, different session cut, one bar substituted for another). Only a
bar-by-bar comparison against the tester's own series can prove equality, and that series is
not in any delivered artefact.

## 7. Terminal history is not Strategy Tester history

| aspect | terminal (`CopyRates`) | tester (real ticks) |
|---|---|---|
| source | broker M1 archive on disk | tester tick model / downloaded ticks |
| OHLC | broker's official bar | aggregated from ticks; may differ in the last digits |
| spread | historical field, sometimes constant | from symbol settings or tick data |
| `tick_volume` | broker tick count | modelled tick count — not comparable |
| `real_volume` | often absent | usually present |
| start of series | `SERIES_FIRSTDATE`, capped by `TERMINAL_MAXBARS` | fixed by the test interval |

Consequences:

1. A pivot re-derived from this export and a pivot the EA logged in a backtest are
   **consistent at best**. Report a mismatch as a scope difference first.
2. Never mix bars, spread or tick volume from the two sources in one dataset.
3. Proving the 419-alternate / 542-identity questions needs the tester's own bars and deals
   (M1/M2/M3 of `REQUIRED_DATA_MANIFEST.csv`), not this export alone.

## 8. Mandatory verification (the verifier does all of it)

```
python3 research/scripts/verify_historical_export.py --dir <export dir> --symbol XAUUSD \
        --reference-bars 4131559
```

Checks: schema, per-year counts and index agreement, monotonic time, duplicates, price
decimals, OHLC validity, `bar_complete`, recomputation of `rsi_engine` and `atr14_engine`,
gap-ledger reconciliation (rows and minutes), warm-up presence, status consistency, reference
count delta, and the blocking-flags rule. Exit codes: `0` PASS, `1` PARTIAL, `2` FAIL,
`3` cannot run.

## 9. Versioning

`exporter_version` is written into `_SYMBOL.csv` and `_STATUS.csv`. Any change to a column
name, order, unit or meaning requires a version bump; every downstream join depends on this
schema.
