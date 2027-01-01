# ENGINE_CALL_GRAPH — divergence path, `FAM_Stage24_CoreRisk_Research.mq5`

Source of record: `research/packages/FAM_Stage24_CoreRisk_Research/FAM_Stage24_CoreRisk_Research/src/FAM_Stage24_CoreRisk_Research.mq5`
(64,974 lines). Line numbers are that file's. Input values are the shipped
`sets/S24_CORE_ADX_VETO.set`. This is the *real* trade path, not the research path.

Every stage below is annotated with what the engine *actually* does
(**REAL**) versus what an offline reconstruction can see from the exported logs
(**OBSERVABLE**), and where a claim about that stage cannot be verified
(**BLOCKED**, with the data that would be required).

---

## 0. Chain at a glance

```
OnTick / bar update
  └─ reference scan (per bar, per direction)
       ReferenceLeft            L16730   scale -> left bars
       ReferenceIsPivot         L16754   pivot confirmation (right = 1 bar)
       ReferenceAddPair         L16772   price pivot + RSI pivot pairing
  └─ pattern construction
       ReferenceFindPattern     L17068   P1/P2/P3, gaps, span, monotonicity, clearance
       ReferenceLineClear       L16793   one straight line between two pivots
       ReferenceSegmentClear    L16807   line clear for (P1,P2) and (P2,P3)
  └─ signal
       ReferenceNewSignal       L17148   cooldown / min_signal_bars, publish candidate
       P5_BuildPivotKeys        L18808   identity string used by every downstream log
       P5_* gate                L18480   filters, one-position-per-direction, spread, etc.
       OrderSend                        execution, ladder sizing
  └─ money management
       ReferenceNetBreakEven    L17203   cost-aware break-even price
       ReferenceActiveTarget    L17221   step-dependent target
```

## 1. Pivot detection

| item | value |
|---|---|
| function | `ReferenceLeft` L16730, `ReferenceIsPivot` L16754 |
| scale → left bars | MAJOR 8, MID_MAJOR 5, MINOR 3, SUPER_MINOR 2 |
| scale enabled in the shipped set | **MINOR only** (`use_major=false`, `use_mid_major=false`, `use_minor=true`) |
| right bars | `inp_reference_pivot_right = 1` |
| confirmation rule | `center + pivot_right == g_ref_index` → a pivot is only *known* one bar later. No look-ahead. |
| tie rule | `ta.pivotlow/high` rightmost-extreme semantics: older equal values are allowed, a **newer equal value disqualifies the centre** (`cmp==0 && i>center` → reject) |
| sample | price via wick or close (`inp_reference_price_wick`), RSI the same rule |
| tolerance | none at this stage (`price_tolerance_atr`, `rsi_tolerance` apply later) |

**OBSERVABLE** — `stage18_cand.tsv` exports `LeftBars=3` and `Scale=2` for all 8,056
constructions, consistent with MINOR-only. Its "EqualityTie" flag is silently true if
the EA engaged its tie break rule (`cmp==0 && i>center` → reject).
**BLOCKED** — the actual pivot *prices* cannot be re-derived from raw bars because no
M1 OHLC series exists in this repository.

## 2. Pairing price and RSI pivots

| item | value |
|---|---|
| function | `ReferenceAddPair` L16772 |
| RSI pivot requirement | `ri <= center` and `center - ri <= inp_reference_match_bars (3)` |
| monotonic state | `pi` and `ri` must strictly increase; a pair is appended, never inserted |
| buffer | `inp_reference_search_depth = 40` pairs, **oldest evicted** — a silent loss mechanism |
| RSI period | `inp_reference_rsi_period = 14` |

The RSI pivot is *allowed* to be up to 3 bars **older** than the price pivot but never
newer. This is a real asymmetry and a real dependency: it biases the pairing toward
price pivots that post-date their own RSI extreme. It is not documented in the EA's
comments.

## 3. Pattern construction

| item | value | unit | reject condition |
|---|---|---|---|
| zone | `CheckZoneConfig` | – | all zone inputs `DONT_CARE` → **non-binding** |
| active end | `c.pi > state.active_end` | bar | stale triple |
| span | `c.pi - a.pi <= max_span (90)` | bars | too long |
| ordering | `c.price < a.price && c.rsi > a.rsi` (bullish; mirrored for bearish) | USD / RSI | not a regular divergence |
| gap12 | `b.pi - a.pi ∈ [min_gap 8, max_gap 150]` | bars | too close / too far |
| gap23 | `c.pi - b.pi ∈ [8, 150]` | bars | idem |
| price monotonicity | `pt = ATR14 × price_tolerance_atr (0.0)` | USD | `a.price - b.price <= pt` etc. |
| RSI monotonicity | `rt = rsi_tolerance (0.0)` | RSI points | idem |
| line clearance | `ReferenceLineClear` L16793 on price (tol `pt`) and RSI (tol `rt`) | USD / points | any intermediate bar crosses the line |
| segment clearance | `ReferenceSegmentClear` L16807 = `LineClear(P1,P2) ∧ LineClear(P2,P3)` | – | idem |

**Ranking rule (measured, not documented):** the scan walks P1 in ascending index and
returns the **first** valid triple, i.e. the longest feasible span wins. Every other
valid triple is discarded and never logged. That is why the candidate file has
`Rank 1 = 7,637` and only 419 rows at rank 2–5, all of which die silently.

**Dead code (measured):** `max_gap = 150` can never bind, because `max_span = 90 < 150`.

## 4. Signal and gate

| item | value |
|---|---|
| `ReferenceNewSignal` L17148 | `min_signal_bars = 0` → no spacing requirement; the cooldown is consumed even when the downstream gate rejects |
| identity | `P5_BuildPivotKeys` L18808 → `YYYY.MM.DD` dates of P1/P2/P3 + scale + direction; this is the only join key shared by the candidate log and the gate log |
| gate | `P5_*` at L18480–18760: spread, ATR, step availability, session, single position per direction |
| gate outcomes (R33) | `P5_FILTER_REJECT` 5,309 / `OPEN_RETURN_TRUE` 1,882 / `GATE_SAME_DIRECTION_SETUP_ACTIVE` 209 / `OPEN_RETURN_FALSE` 169 / `P5_INVALID_REJECT` 68 |

## 5. Money management

| item | value |
|---|---|
| step distance | `D = ATR14 × inp_atr_multiplier (2.5)` |
| ladder | step multipliers 1,2,3,4,5 × base lot 0.01 → cumulative 0.01 / 0.03 / 0.06 / 0.10 / 0.15 |
| net break-even L17203 | `((avg ± avg×0.0008)/(1 ∓ 0.0008)) ± 1 tick`, ceil for BUY, floor for SELL |
| active target L17221 | step ≥ 4 → **net break-even**; step 1–3 → `max(planned p1 ± D, net BE)` for BUY (`min` for SELL) |

Consequence for the 44 negative-net TP exits: at step ≥ 4 the target *is* break-even, so
any adverse spread or slippage on the closing leg makes the realised TP negative.
Measured on the 25 clean step-4/5 cases, the realised exit sits 0.05–3.48 USD/oz
**below** the reconstructed net break-even, and every single one is negative
(`NEGATIVE_TP_SOURCE_TEST.csv`). This is arithmetic from the source, **not** a proven
final cause: fees, swap and the deal-level fill are not in any exported artefact.

## 6. Research path vs real trade path

| stage | real trade path | research path (offline) | gap |
|---|---|---|---|
| pivot prices | computed from live bars | not re-derivable — no OHLC archive | **BLOCKED** |
| pivot identity | `PivotKeys` string | exact string join | reproduced: 7,637/7,637 gate rows matched |
| rank > 1 candidates | discarded before the gate | visible in `stage18_cand.tsv` | *research only*: 419 constructions with no trade outcome → UNKNOWN |
| gate reject reason | `RejectReason` column | present for 100% of gate rows | reproduced |
| ranking among rivals | first-valid-wins, rivals lost | rivals partly visible | one-way only: the winner is known, the loser set is incomplete |
| fills | `OrderSend` → broker | ledger `FillPrice` | 14 setups carry a field that contradicts the design ladder; 4 of the 44 losers |
| costs | commission/swap at the deal level | absent from every export | **BLOCKED** for any exact net P&L statement |

## 7. Data integrity findings that change earlier arithmetic

`OpenVolume` in the S24 fill ledger is the live position volume, **not** a running sum of
legs. It repeats or jumps on 14 of 2,073 setups. Stage 34 derived each setup's weighted
average entry by differencing that column, which is invalid on those 14 setups
(4 of the 44 negative-TP setups). This research therefore reconstructs the weighted
average from the **design** leg volumes (1,2,3,4,5 × 0.01) and the recorded fill prices,
and quarantines any setup whose recorded volume disagrees with the design ladder.
