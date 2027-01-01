# SHADOW COMPARISON DESIGN — three independent paths, one diagnostic run

Stage 35.1 · extends `SHADOW_OBSERVER_SPECIFICATION.md`
**No path in this document may send an order. That is enforced at compile time, not by a flag.**

---

## 0. Architectures preserved for offline comparison

A0 (Control), A1a (post-selection prominence filter), A1b (in-loop continuation),
A1c (score ranking) and A1d (prominence ranking) are kept as **offline research
architectures only**. None of them is promoted to a trading engine in this stage, and none
may send an order. Their measured effect sizes are in `A1_SUBSTITUTION_CHANNELS.csv`;
A2 (alternative-candidate selection) additionally requires the Stage-19 package.

## 0.1 Why three paths and not one

The question "is the divergence engine good?" is not one question. Three separable
questions exist, and they must be measured on the **same** candidate population:

| path | question | what it can change |
|---|---|---|
| **A0** Control | what happened, reproduced exactly | nothing — identity reference |
| **A1** Normalised geometry | does an ATR-normalised prominence decision add information? | the **signal set** (and, in A1c/A1d form, the executed identity) |
| **A2** Alternative-candidate selection | should the engine trade a rival triple instead of the first-valid one? | the executed **identity**, chosen from the 419-rival pool |

A2 is **PENDING**, not rejected. Stage 19 has already been performed and its package is held
separately by the user; it is not in this repository (`Div/` contains stage18 and stage20
only) nor in the delivery channel, so its evidence cannot be read here. Consequences:

* the 402-state / 419-alternate / 103-rank-change findings must **not** be described as new
  until that package is compared with `ALTERNATIVE_419_CANDIDATES.csv`;
* A2's preconditions are **pending**, not unmet;
* A2 may not be executed in an observer run until the package has been read and the
  comparison recorded.

## 1. Compile-time no-order guard

```mql5
#define SHADOW_ONLY 1
...
#ifdef SHADOW_ONLY
   return;                       // observer returns before any execution block
#endif
```
The guard wraps every call site that could reach `OrderSend`, so a `.set` file cannot
re-enable trading. A runtime `if(input_bool)` would be a defect.

## 2. Shared state, one indicator pass

Per bar, computed once and passed by const reference to all three paths:

```
bar_state {
    index, time, o,h,l,c, tick_volume, spread
    atr14, rsi14                     // one Wilder pass each, never recomputed per engine
    candle_complete                  // false => every path must abstain
    series_right_edge                // alignment guard
}
```

## 3. Per-bar decision vector (identical schema for all paths)

| column | A0 | A1 | A2 |
|---|---|---|---|
| `path_id` | A0 | A1 | A2 |
| `evaluated` (1/0) | 1 | 1 | 1 |
| `n_pivots`, `n_pairs` | ✓ | ✓ | ✓ |
| `candidate_emitted` | ✓ | ✓ | ✓ |
| `pivot_keys` | ✓ | ✓ | ✓ |
| `h_p1,h_p2,h_p3` (ATR) | ✓ (reported, not used) | ✓ (used) | ✓ |
| `r_span` (RSI pts) | ✓ | ✓ | ✓ |
| `prominence_decision` | — | accept/reject | — |
| `rank_in_scan`, `n_rivals` | ✓ | ✓ | ✓ |
| `selected_triple_id` | first-valid | first-valid (A1a) / best (A1c/d) | best-rival |
| `identity_changed_vs_A0` | false | bool | bool |
| `gate_verdict`, `gate_reason` | ✓ | ✓ | ✓ |
| `confirm_delay_bars` | ✓ | ✓ | ✓ |
| `decision_hash` | ✓ | ✓ | ✓ |

`decision_hash` = SHA-1 over the full decision vector. Two paths that agree on input state
and hash are provably identical up to that bar; this is what makes a three-path run
auditable instead of anecdotal.

## 4. Identity contract

Join only on `P5_BuildPivotKeys` semantics — scale + direction + the three pivot dates.
Never join on `SetupID` or `FillTimeSec`: both produced **0 matches** in earlier stages and
must not be retried.

## 5. What each path may and may not claim

| claim | allowed? |
|---|---|
| "A1 would have removed N signals that A0 traded" | yes — a set difference, not a performance statement |
| "A1 would have removed X of the 44 negative-TP exits" | yes, **only** if the removed signals are matched to real fills by identity |
| "A2's rival was more profitable" | **no** — a rival has no fill; its outcome is UNKNOWN |
| "A1 improves profit factor" | **no** — that needs a new execution run, which this stage forbids |
| "the 419 rivals are better geometry" | **no** — measured: 234 have larger prominence, 104 have a larger score; neither is a trading result |

## 6. Acceptance criteria for the run itself

Before any number from the comparison is used:

1. **A0 self-reproduction**: the Control path inside the observer must reproduce
   `stage18_cand.tsv` row-for-row on the overlapping period (`pivot_keys`, `gap12`, `gap23`,
   `span`, `rank`). If it does not, the observer measures a different engine.
2. Every A1/A2 column must be recomputable from the exported pivot prices alone.
3. LONG/SHORT symmetry: mirroring price and inverting direction reproduces mirrored
   decisions within 1e-9.
4. Appending future bars changes no past `decision_hash`.
5. `n_rivals` for A0 must equal the S18 `Count − 1` per event; the 402 rival-states and 419
   rivals of Stage 35.1 are the expected magnitude.

## 7. Cost model

One backtest, three paths, one indicator pass. Additional cost per bar is O(1) per path plus
the enumeration that already runs. Storage dominates: ~3 rows per bar per path. For 12 years
of M1 (~6.0 M bars) budget ~18 M rows; rotate files monthly and validate the schema on a
50,000-row dry run first.

## 8. Explicit non-goals

* No new engine sends orders.
* No parameter is tuned inside the observer run; parameters are pre-registered (see
  `A1_FORMAL_SPECIFICATION.md` §6).
* No claim of out-of-sample validity: the whole 12-year history has been observed, so every
  split is descriptive.

## 9. Preconditions before the run is allowed

| # | precondition | status today |
|---|---|---|
| 1 | M1 bars for independent verification (M1/M9) | **MISSING** — blocks §6.2 and any pivot-price check |
| 2 | deal-level fills for matched outcomes (M2/M3) | **MISSING** — blocks every A1/A2 profit statement |
| 3 | A0 self-reproduction against `stage18_cand.tsv` | not attempted (needs a run) |
| 4 | A1 parameters pre-registered | specified, not yet frozen in a config file |
| 5 | A2 Stage-19 evidence | **PENDING** — Stage 19 exists and is held by the user; A2 stays a reserved slot until it is read |
