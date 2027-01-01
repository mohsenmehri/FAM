# HISTORICAL_DATA_CONTRACT — what the exporter promises, and what it does not

Producer: `research/mq5/FAM_Historical_Data_Exporter.mq5` (MT5 **Script**, read-only).
Consumer: every later stage that needs bars, RSI, ATR or symbol metadata.

This contract exists because the divergence engine's pivot prices have never been
independently verifiable. Until a file that obeys this contract exists, every statement
about pivot prices on real gold is **BLOCKED** (see `REQUIRED_DATA_MANIFEST.csv`, M1/M9).

---

## 1. Files produced

| file | rows | content |
|---|---|---|
| `<SYMBOL>_SYMBOL.csv` | ~30 | symbol specification, terminal/account identity, series extent |
| `<SYMBOL>_M1_<YYYY>.csv` | per year | the bars, one row per closed M1 bar |
| `<SYMBOL>_M1_YEARS.csv` | one per year | record count, first/last candle, per-year defect counters |
| `<SYMBOL>_M1_GAPS.csv` | variable | every missing range, explicitly, with no interpolation |
| `<SYMBOL>_M1_MANIFEST.csv` | ~14 | totals, method names, the terminal-vs-tester caveat |

## 2. Bar schema (`<SYMBOL>_M1_<YYYY>.csv`)

| column | type | unit | guarantee |
|---|---|---|---|
| `time_utc` | `YYYY.MM.DD hh:mm:ss` | broker server time, **not** UTC | see §5 — the suffix `utc` is the EA convention, not a conversion |
| `epoch` | int | seconds | `time_utc` as an integer; the join key for every other artefact |
| `open/high/low/close` | decimal | price | broker `Digits`, no rounding beyond `DoubleToString(digits)` |
| `tick_volume` | int | ticks | as delivered by `MqlRates.tick_volume` |
| `real_volume` | int | lots | as delivered; `0` when the server does not publish it |
| `real_volume_available` | `YES/NO` | – | `NO` for a single bar means that bar's `real_volume` carries no information |
| `spread` | int | **points** | `MqlRates.spread`; price spread = `spread × point` |
| `rsi_wilder` | decimal | 0–100 | `iRSI(symbol, M1, period, PRICE_CLOSE)`, Wilder smoothing, aligned to this exact bar |
| `atr_wilder` | decimal | price | `iATR(symbol, M1, period)`, Wilder smoothing, aligned to this exact bar |
| `bar_complete` | `TRUE` | – | always `TRUE`; incomplete bars are never written (§4) |
| `hour`, `dow` | int | – | server-time hour and day of week, precomputed to avoid timezone re-derivation |
| `is_gap_after_prev` | `TRUE/FALSE` | – | the row is the first bar after a missing range |
| `gap_minutes_before` | int | minutes | number of missing minutes immediately before this row; `0` when contiguous |

## 3. Indicator alignment (the part that silently breaks elsewhere)

`CopyRates(symbol, M1, start, count, rates)` and `CopyBuffer(handle, 0, start, count, buf)`
both index **from the newest bar backwards**, and both return arrays ordered
**oldest → newest**. The exporter therefore reuses the *same* `start`/`count` for both, so
`rates[i]` and `rsi[i]` describe the same bar by construction rather than by a shift that
someone has to guess.

Two guards protect this alignment:

1. **Series right-edge guard.** Before and after each block the exporter re-reads
   `SERIES_LASTBAR_DATE`. If the right edge moved (a new bar formed during the export),
   the block is re-read, because every position would otherwise shift by one.
2. **Short-read guard.** `CopyRates`/`CopyBuffer` are compared with the requested count;
   any short read is printed and the affected rows carry `EMPTY_VALUE` (written as an empty
   field, never as `0`).

A consumer MUST treat an empty `rsi_wilder`/`atr_wilder` field as missing, not as zero.

## 4. No synthetic filling — the rules in code

* Missing minutes are **never** converted into rows. They appear only in `GAPS.csv` and in
  the `gap_minutes_before` / `is_gap_after_prev` columns of the following bar.
* An unfinished bar is skipped (`t + 60 > TimeCurrent()`), counted in
  `skipped_incomplete`, and never written.
* A duplicate timestamp is dropped (the second copy), counted, and optionally fatal
  (`InpAbortOnDuplicate`).
* A backwards timestamp is counted in `non_monotonic` and never reordered silently.
* A bar whose `high`/`low` contradicts its own `open`/`close` is written **and** counted in
  `invalid_high_low`; deleting it would hide a broker-side defect.
* `open == high == low == close` is counted in `flat_bars`, not removed.

## 5. Time zone

`time_utc` is broker server time, which for most brokers is UTC+2/+3 with DST. The
exporter does **not** convert it, because converting would silently disagree with every
other artefact in this repository (`stage18_cand.tsv`, the fill ledger, the gate log all
use server time). Any consumer that needs true UTC must apply the known server offset
explicitly and record it. Claiming UTC by column name alone is forbidden.

## 6. Terminal history is not Strategy Tester history

This is the single most important caveat, and it is why the exporter writes
`note_terminal_vs_tester` into the manifest.

| aspect | terminal history (`CopyRates`) | Strategy Tester real ticks |
|---|---|---|
| source | the broker's M1 archive as stored locally | generated from the tester's own tick model / downloaded tick set |
| OHLC | broker's official M1 bar | aggregated from ticks by the tester, may differ in the last digits |
| `spread` | historical spread field, may be a constant | bar-by-bar spread from the symbol settings or tick data |
| `tick_volume` | broker's tick count | count of modelled ticks — **not comparable** |
| `real_volume` | broker-dependent, often absent | usually present in "every tick based on real ticks" |
| volume/liquidity | absent | modelled |

Consequences that must be respected downstream:

1. A pivot re-derived from this export and a pivot the EA logged during a backtest are
   **consistent at best**, never "identical by construction". Any mismatch must be reported
   as a scope difference first, and only then as an engine difference.
2. Bars, spread and tick volume from the two sources must never be mixed in one dataset.
3. Proving the 542/419-style identity questions needs the tester's own OHLC, i.e. the
   tester's bars and deals (M2/M3/M6), not this export alone.

## 7. Mandatory verification before use

A consumer must run these checks and fail loudly:

1. `rows > 0` for every year that has trading activity; a year with 0 rows is a **hole**,
   not an empty market.
2. `first_candle_utc` / `last_candle_utc` bracketing the requested range within one day.
3. Monotone `epoch` inside each yearly file, with zero duplicates.
4. `rsi_wilder` and `atr_wilder` non-empty for every written bar, and `atr_wilder > 0`
   wherever the engine would divide by it.
5. Recompute `atr_wilder` from the exported OHLC and require agreement to 1e-6; a
   disagreement means an alignment fault, not a rounding issue.
6. `GAPS.csv` missing-minute total must equal `Σ gap_minutes_before`.

## 8. What this file set does NOT contain

* deals, orders, positions, commission, swap, balance — none of these exist in a bar export
  (they need M2/M3, see `REQUIRED_DATA_MANIFEST.csv`).
* the tester's tick history or its OHLC (§6).
* any tick-level bid/ask (M7).
* any second data source for cross-validation. A bar series that agrees only with itself is
  **not** independently verified.

## 9. Version

`export_version` is written into every file. Any change to a column name, its unit or its
meaning requires a version bump, because every downstream join assumes this exact schema.
