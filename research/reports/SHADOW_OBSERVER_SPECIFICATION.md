# SHADOW_OBSERVER_SPECIFICATION — Stage 35.10

**Purpose.** Compare the Control engine and candidate architectures on *identical*
candidate populations, at *zero* trading risk, in **one** diagnostic backtest instead of
one per engine. No architecture may send an order.

## 1. Hard rules

1. `OrderSend` is never called by any observer engine. The Observer records intent + the
   full decision vector and returns immediately.
2. Every engine sees the **same** bar, the same tick, the same spread, the same ATR/RSI
   values. Values are computed once per bar and passed by reference so that no engine can
   drift into a different indicator state.
3. Every engine is **evaluated on every bar**, not only when it emits. Otherwise a silent
   engine and a fast engine are indistinguishable.
4. The population is joined on the exact pivot-identity contract
   (`P5_BuildPivotKeys` semantics: scale + direction + `YYYY.MM.DD` of P1/P2/P3), never on
   timestamps or setup ids. Past attempts to join on `SetupID` and `FillTimeSec` produced
   **0 matches** — do not repeat that.
5. A candidate emitted by a research engine has **no trade result** unless it is proved to
   be the same market event as a real Control fill. Everything else stays **UNKNOWN**.

## 2. Output contract (one row per bar × engine)

| column | type | meaning |
|---|---|---|
| `bar_epoch`, `engine_id` | int / str | key |
| `n_pivots_seen`, `n_pairs_in_buffer` | int | internal state size |
| `candidate_emitted` | bool | geometry accepted this bar |
| `pivot_keys` | str | identity string, empty if none |
| `p1_time, p2_time, p3_time` | date | from the pivot indices, not from the signal time |
| `h_pr_atr, h_rs_share, nslope_p, nslope_r, curv` | float | NGE features (`GEOMETRY_FEATURE_CONTRACT.csv`) |
| `clearance_margin_atr`, `seg_margin_atr` | float | positive = margin kept |
| `rank_in_scan`, `n_rivals` | int | ranking visibility (the Control hides rivals) |
| `gate_verdict`, `gate_reason` | str | Control gate applied identically to all engines |
| `confirm_delay_bars` | int | bars between P3 and emission |
| `decision_hash` | hex | SHA-1 of the full decision vector — detects silent divergence |

`decision_hash` is what makes a multi-engine backtest auditable: two engines with the same
input state and the same hash are provably identical up to that bar.

## 3. Explicit "no order" guard

```
ShadowOnTick():
    for eng in observers:
        row = eng.evaluate(bar_state)      # pure, no side effects
        append(row)
    if (ExecutionEnabled) return            # always false in Stage 35
    return                                  # never reaches OrderSend
```
A compile-time `#define SHADOW_ONLY` must wrap the execution block so that "no orders" is
enforced by the compiler, not by a runtime flag that can be flipped by a `.set` file.

## 4. Cost control

- All engines share one indicator pass → the ATR/RSI cost is paid once.
- One backtest, `N` engines: cost ≈ Control + `Σ O(1)` per bar.
- Data volume grows linearly with `N`; the writer must stream to disk and rotate per month.
- A dry-run mode writes only the first 50,000 rows to validate the schema cheaply.

## 5. Acceptance criteria for the Observer itself

- The Control engine inside the Observer reproduces `stage18_cand.tsv` row-for-row on the
  overlapping period (`pivot_keys`, `gap12`, `gap23`, `span`, `rank`). If it does not, the
  Observer is measuring a different engine and every comparison is void.
- Every research column is recomputable from the exported pivot prices alone.
- LONG/SHORT symmetry: mirroring price and inverting direction reproduces the mirrored
  decisions within floating tolerance.
- Appending future bars changes no past `decision_hash`.

## 6. What the Observer cannot do

- It cannot price a research candidate. Without matched real fills, profit factor and
  expectancy for A1–A4 stay **UNKNOWN**.
- It cannot test the pre-entry usability of post-entry indicators — those stay excluded.
- It cannot provide an untouched holdout. The whole 12-year history has been observed; any
  split is descriptive, not out-of-sample.
