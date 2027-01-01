# A1 — NORMALISED GEOMETRY ENGINE, FORMAL SPECIFICATION

Status: **research specification**. A1 has no execution evidence and produces no trading
claim. Presenting it is not an endorsement.

Baseline: `FAM_Stage24_CoreRisk_Research.mq5`, shipped set `S24_CORE_ADX_VETO.set`.
Every formula below is written in the engine's own terms so that A1 can be implemented
without redefining anything.

---

## 0. The question this document must answer first

> Does `price_tolerance_atr = 0.0` mean "the minimum pivot prominence is zero"?

**No. It does not. Never assume that equivalence.** The tolerance has exactly four call
sites, and prominence is not one of them:

| line | use | what `0` means there |
|---|---|---|
| L17075 → L17095 | `pt = g_ref_atr14 × inp_reference_price_tolerance_atr`, used in the **price monotonicity** test `b.price ≤ a.price + pt` | pivots must be *strictly* monotone in price; no slack is allowed |
| L17075 → L17103 | the same `pt` passed to `ReferenceSegmentClear` → `ReferenceLineClear` | the segment line may be touched but not crossed |
| L16899 | `pt` in the standalone research scoring (not the accept path) | same value, scoring only |
| L50424, L50976 | `pt` in the S18 enumeration / research snapshot | mirrors the finder |

And prominence appears in exactly **two** places, both outside the accept path:

| line | use |
|---|---|
| L16830 `ReferenceResearchProminenceATR` | definition |
| L16903 (research ranking) and L50355 `S18_Prom` (S18 scoring) | scoring only |

`ReferenceFindPattern` (L17068–17146) contains **no** prominence term at all. Consequently:

* the engine has **no minimum-prominence rule**, not even a zero one;
* `price_tolerance_atr = 0` makes the geometric constraints *stricter*, not looser;
* adding a prominence gate is therefore a **new rejection mechanism**, not a
  re-parameterisation of an existing one.

This is the single most important correction to the Stage-35 narrative, which had described
the problem as "no prominence guard because tolerance is zero". The right statement is:
*there is no prominence guard, and the tolerance is unrelated to it.*

---

## 1. The five layers, separated

### L1 — Pivot detection

```mql5
// ReferenceIsPivot, L16754
pivot(c) ⇔  c + inp_reference_pivot_right == g_ref_index            // confirmation, 1 bar
        ∧   ∀ i ∈ [c−left, c+right], i ≠ c:
                every other is strictly worse, and a *newer* equal value disqualifies c
```
| item | value |
|---|---|
| parameters | `left` = 3 (MINOR), `right` = 1, tie rule = rightmost extreme |
| unit | bars |
| tolerance | **none** |
| prominence | **none** |
| A1 touches it? | **No.** A1 keeps pivot identity bit-for-bit. |

### L2 — Pivot prominence (defined, but never used to accept/reject)

```mql5
// ReferenceResearchProminenceATR, L16830  (bullish; mirror for bearish)
left_extreme  = max( high[i] )  for i ∈ [c−left, c−1]
right_extreme = max( high[i] )  for i ∈ [c+1, c+right]
pivot         = low[c]
h(c)          = max(0, min(left_extreme, right_extreme) − pivot) / g_ref_atr14
```
| item | value |
|---|---|
| unit | **ATR multiples** (dimensionless) |
| window | `left` = 3 previous bars, `right` = 1 following bar |
| positivity | clamped at 0, so a pivot that is not the extreme yields `h = 0` |
| current use | research score only (`PromScore = 22 · clamp01(min(p1,p2,p3)/2)`) |
| measured distribution on executed candidates | p5 = 0.526, median = 1.028, p95 = 1.664 ATR |

**A1's first genuine addition** is to turn this already-existing quantity into a
*decision*, which the engine has never done.

### L3 — Line tolerance (price)

```mql5
// ReferenceLineClear, L16793, called with tolerance = pt
∀ i ∈ (x1, x2):  actual[i]  vs  line_value = y1 + (y2−y1)(i−x1)/(x2−x1)
bullish: reject if  actual[i] < line_value − pt
```
| item | value |
|---|---|
| parameter | `inp_reference_price_tolerance_atr` = 0.0 |
| unit | ATR → USD by `pt = ATR14 × value`; compared through `ReferenceCompare` (1e-9 grid) |
| with 0 | the intermediate price may not go **below** the line at all |
| A1 touches it? | **No.** A1 keeps L3 exactly as is. |

### L4 — Segment tolerance (RSI and price, both legs)

```mql5
// ReferenceSegmentClear, L16807
SegmentClear(a,b) = LineClear(a.pi, a.price, b.pi, b.price, tol = pt)
                  ∧ LineClear(a.ri, a.rsi,  b.ri, b.rsi,  tol = inp_reference_rsi_tolerance)
```
| item | value |
|---|---|
| RSI tolerance | `inp_reference_rsi_tolerance` = 0.0 RSI points |
| A1 touches it? | **No.** |

### L5 — Candidate ranking

```mql5
// ReferenceFindPattern: loops i (P1) ascending, j (P2) ascending, P3 fixed = newest
// first valid triple returns  → the longest span wins
// S18_RecordCandidate additionally computes a score, and records best_rank/best_score,
// but the executed pattern is the FIRST valid one, not the best-scoring one.
```
| item | value |
|---|---|
| real rule | first valid triple in ascending P1 order = longest span |
| score weights (research only) | 28 price / 22 RSI / 22 prominence / 17 gap symmetry / 11 zone |
| measured consequence | 419 valid rivals discarded; in **103 events (1.35 %)** the highest-scoring rival was **not** executed |
| A1 touches it? | **Only if A1c/A1d is chosen** (see §2). Default A1a does not. |

---

## 2. A1 is four different experiments — they must not be conflated

Choosing *where* the prominence condition goes changes the experiment completely:

| variant | where the condition lives | what changes | measured effect |
|---|---|---|---|
| **A1a** post-selection filter | after the finder returns | the signal is **removed**; no rival is promoted | at `h_min = 0.30 ATR`: removes **54 of 7,637** signals (0.71 %); at 0.50: 312 (4.09 %) |
| **A1b** in-loop continuation | inside `ReferenceFindPattern`, as an extra `continue` | the loop falls through to the **next valid triple** = a rival from the 419 pool; identity changes | at `h_min = 0.30 ATR`: only **2 events** substitute, **52** lose the signal outright |
| **A1c** score ranking | replaces "first valid" with "highest score" | identity changes in the 103 events whose `BestRank ≠ 1` | **103 events (1.35 %)** |
| **A1d** prominence ranking | replaces "first valid" with "highest ATR-normalised prominence" | identity changes wherever a rival is more prominent | **234 events (3.06 %)** |

Reading of these numbers, and it is the inverse of the naive expectation:

* The **filter** channel is almost inert: the executed candidates already have a median
  prominence of 1.03 ATR because L3/L4 with zero tolerance are already a hard geometric
  filter. A prominence floor at 0.30 ATR buys 0.71 % of signals.
* The **ranking** channel has 2–4× more leverage than the filter channel, and it is the
  only channel that touches the 419 rivals at all.
* The percentage of rivals rejected by a prominence floor is **higher** than the percentage
  of executed signals rejected (1.19 % vs 0.71 % at 0.30 ATR) — but only marginally, so
  prominence does not preferentially target the discarded geometry.

Sources: `A1_THRESHOLD_EFFECT.csv`, `A1_SUBSTITUTION_CHANNELS.csv`,
`ALTERNATIVE_419_CANDIDATES.csv`.

---

## 3. A1a — the specified default

### 3.1 Accept condition

A candidate triple is **accepted** iff it already passed the unfiltered engine (L1–L4
unchanged) **and**

```
h_min = min( h(P1), h(P2), h(P3) )  ≥  h_floor
r_span = | rsi(P3) − rsi(P1) |      ≥  r_floor
```

### 3.2 Parameters

| parameter | unit | valid range | proposed default | basis |
|---|---|---|---|---|
| `h_floor` | ATR multiples | 0.05 – 1.50 | **0.30** | p5 of the executed population is 0.526, so 0.30 is below the bulk and cannot be accused of curve-fitting to the tail |
| `r_floor` | RSI points | 0.0 – 8.0 | **2.0** | removes 4.58 % of signals, i.e. the sub-noise divergences the score already ignores |
| `left`, `right` | bars | unchanged | 3 / 1 | **frozen** — A1 must not touch L1 |
| `price_tolerance_atr`, `rsi_tolerance` | – | unchanged | 0.0 | **frozen** — otherwise two mechanisms are tested at once |

Freezing L1 and L3/L4 is what makes A1a interpretable: the only difference from A0 is the
added prominence decision.

### 3.3 Reject/accept table

| situation | engine today | A1a |
|---|---|---|
| valid divergence, `h_min = 0.20` | signal | **rejected** |
| valid divergence, `h_min = 1.10` | signal | accepted |
| valid divergence, `r_span = 1.2` RSI pts | signal | **rejected** |
| `atr14` missing / ≤ 0 | `h` undefined, no filter | **reject the candidate** (cannot normalise ⇒ no decision) |
| `h(P) = 0` (pivot not the extreme) | signal possible | **rejected** |

### 3.4 Causality and cost

* All inputs (`low[c]`, `high[...]`, `atr14`, `rsi[...]`) exist at bar `c + right`, which is
  the bar on which the engine already confirms the pivot. **No look-ahead is introduced.**
* Complexity: O(1) per triple, on values the engine already computed for its score.
* Numeric guards: `h` is undefined when `side = 1` and `atr14 ≤ 0`; that case must be an
  explicit reject, not a silent pass.

---

## 4. What A1 does and does not change — the explicit answer

| layer | changed? | evidence |
|---|---|---|
| pivot set (which bars are pivots) | **NO** | L1 untouched; the same 8,056 constructions are enumerated |
| candidate set (which triples are enumerated) | **A1a: no** (all still enumerated, then filtered) / **A1b: yes** | §2 |
| signal set (which triples become signals) | **YES** | A1a removes 54–312 signals at the proposed thresholds |
| executed pivot identity | **A1a: no** / **A1b, A1c, A1d: yes** | 2 / 103 / 234 events |
| scoring | A1a adds no new score term | the score already had `PromScore` |

**One-sentence answer:** A1 keeps the pivot set intact and, in its default A1a form,
changes only the signal set (fewer signals, identity unchanged); every variant that touches
ranking changes the executed pivot identity too.

---

## 5. Why A1 is nonetheless worth implementing before A2–A4

1. It is the only architecture whose *pivot* layer is provably unchanged, so any measured
   difference cannot be blamed on a different pivot definition.
2. It is fully implementable with values the engine already computes (no new indicator).
3. Its measured effect size is *known in advance* (0.7 % of signals) — which is a reason to
   be sceptical, not a reason to skip it: an architecture with a 0.7 % footprint should be
   implemented cheaply and rejected cheaply if the observer shows nothing.
4. It requires no new parameter that depends on regime, so it cannot drift between years.

## 6. Pre-registration (mandatory before any observer run)

The following must be written into the run configuration *before* the run, and not modified
after results are seen: `h_floor ∈ {0.20, 0.30, 0.50}`, `r_floor ∈ {2, 5}`, variant `A1a`,
`left = 3`, `right = 1`, `tolerance = 0`, identity contract `P5_BuildPivotKeys`, seed-free
deterministic replay. Any deviation must be reported as a new experiment, not a correction.

## 7. Limits of this specification

* No execution evidence exists for any variant.
* The thresholds are chosen from the *already observed* 12-year history, so they are
  descriptive. There is **no independent holdout** left in this dataset.
* The 419-rival pool is the only substitution set available; if A1c/A1d are tested, their
  effect is bounded by that pool and cannot be extrapolated to triples the engine never
  enumerated.
* A1 in every form leaves the ladder, lot sizing, TP rule and exit untouched — it can only
  change *which* valid geometry is traded, never *how*.
