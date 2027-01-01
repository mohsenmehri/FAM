# ALTERNATIVE_ENGINE_SPECIFICATIONS — five research architectures

**Status: research specifications only.** No architecture in this document is a trading
recommendation, none of them may send an order in Stage 35, and none of them has a backtest
result. Presenting a specification is not an endorsement (and no metric in this file is a
performance claim).

Baseline for every comparison: the shipped engine as reconstructed in
`ENGINE_CALL_GRAPH.md` (**Control**). Parameters below give the symbol, the valid range and
the shipped value where one exists.

Common notation, all values atomic at the moment the decision is taken:
`p` = price (USD/oz), `r` = RSI(14), `A` = ATR(14), indices in M1 bars, `k` = bar index.

---

## E0 — Control (current engine, reproduced)

- **Pivots**: fixed left 3 / right 1 (MINOR), rightmost-extreme tie rule.
- **Pairing**: RSI pivot within `match_bars = 3` *before* the price pivot.
- **Geometry**: `gap12, gap23 ∈ [8, 150]` bars, `span ≤ 90`, price/RSI monotonic in the
  divergence direction, clearance of both legs.
- **Ranking**: first valid triple by ascending P1 → longest span wins.
- **Targets**: step 1–3 planned `p1 ± 2.5·A`, step ≥ 4 net break-even.

Difference from itself: none. This is the reference against which A1–A4 must justify
every added parameter.

---

## A1 — Normalised Geometry Engine (NGE)

Replaces hard USD/RSI liberal thresholds with dimensionless, ATR- and RSI-range-normalised
quantities. It changes **no** pivot logic, so any difference is attributable to geometry.

```
for each valid pivot triple (P1,P2,P3):
    h_pr = |p3 - p1| / A_k                     # price prominence in ATR units
    h_rs = |r3 - r1| / rsi_range_k             # RSI prominence, rsi_range = max-min over 60 bars
    slope_p  = (p3 - p1) / (i3 - i1)           # USD per bar
    slope_r  = (r3 - r1) / (i3 - i1)           # RSI per bar
    nslope_p = slope_p / (A_k / 1)             # ATR per bar, dimensionless
    curv     = (slope_p23 - slope_p12) / max(|slope_p12|, eps)
    accept if h_pr >= a  and  h_rs >= b  and  curv <= c  and  clearance_margin >= d
```

| parameter | unit | valid range | proposed default | rationale |
|---|---|---|---|---|
| `a` (= min ATR prominence) | ATR | 0.05 – 3.0 | 0.30 | the Control has no minimum at all |
| `b` (min RSI prominence) | RSI range share | 0.02 – 0.5 | 0.08 | kills pivots that differ by < 1 RSI point |
| `c` (max convexity) | – | 0 – 3 | 1.50 | rejects accelerating blow-off geometry |
| `d` (min clearance margin) | ATR | 0 – 1 | 0.05 | the Control only asks "not crossed" |

- **Causality**: all terms use bars ≤ `k`; `A_k` and `rsi_range_k` are causal.
- **Complexity**: O(1) extra per triple (Control's clearance is already the dominant cost).
- **Overfit risk**: moderate — 4 new continuous parameters, each epoch-unstable because
  ATR normalisation changes with regime. Must be reported per year.
- **Difference from E0**: E0 accepts any non-zero prominence; A1 demands a scale-free
  minimum. This is the only architecture that can be tested with **zero** change to
  pivot selection, which makes it the cleanest first experiment.

---

## A2 — Adaptive Pivot Engine (APE)

Window and tolerance scale with local volatility instead of being fixed at 3/1.

```
w(k)   = clamp( round(w0 * (A_k / A_ref)^g), w_min, w_max )      # A_ref = rolling median ATR (5000 bars)
tol(k) = t0 * A_k
pivot at c requires:  c + w(k) == k  (confirmation)  and
                      prominence(c, w) >= tol(k)
```

| parameter | unit | valid range | proposed default |
|---|---|---|---|
| `w0` | bars | 2 – 8 | 3 (matches Control at median ATR) |
| `g` (volatility elasticity) | – | 0 – 1 | 0.5 |
| `w_min / w_max` | bars | 1 – 20 | 2 / 8 |
| `t0` | ATR | 0 – 1 | 0.20 |

- **Causality**: the confirmation window depends on `k` only; still no look-ahead.
- **Complexity**: O(n · w_max), unavoidable and small.
- **Overfit risk**: **high**. `g` and `A_ref` are fitted to the observed regime path; a
  different 12-year slice would move them. Any result must be shown with `g ∈ {0, .25, .5, .75}`
  as a sensitivity curve, not a single point.
- **Difference from E0**: pivot *identity* changes, so candidate counts, ranks and
  confirmation delay all change. The synthetic battery shows the cost: adaptive
  re-windowing raised pivot count by 25% and doubled the noise sensitivity
  (`PIVOT_ALGORITHM_COMPARISON.csv`, `C_adaptive`), which is a **cost**, not a benefit.
- **Known hazard**: a `g > 0` implementation that recomputes `w(k)` on a later bar
  **repaints**. Only the `w(k)` evaluated at confirmation time may be used.

---

## A3 — Multiscale Engine (MSE)

Requires the same divergence structure at MINOR and at least one of MID_MAJOR / MAJOR.

```
minor = first valid triple at left=3
for scale in (5, 8):
    mid = first valid triple at left=scale
    nested = (mid.i1 <= minor.i1 + slack) and (minor.i3 <= mid.i3 + slack)
            and same direction and same regular/hidden class
accept if nested
```

| parameter | unit | valid range | proposed default |
|---|---|---|---|
| `slack` | bars | 0 – 20 | 5 |
| required scales | set | {5}, {8}, {5,8} | {5} |

- **Causality**: each scale confirms one bar after its own pivot; the nested check therefore
  completes later than the MINOR-only signal. Confirmation delay must be reported, not hidden.
- **Complexity**: ×2–×3 of Control.
- **Overfit risk**: low parameter count, but high **information overlap**: on the synthetic
  battery, multi-scale agreement (scales 2/3/5, min 2) produced an *identical* pivot set to
  the fixed 3/1 rule for 189 pivots, i.e. it re-measured the same structure and added no
  filter (`SYNTHETIC_TEST_RESULTS.csv`, row *heavy noise: does D remove any pivot that A
  keeps* → FAIL). Multi-scale must therefore be justified as **confirmation evidence**, and
  be shown to change the accepted set materially, or be dropped.
- **Difference from E0**: adds a conjunction; can only shrink the accepted set.

---

## A4 — Hybrid (only with independent evidence)

NGE + a *single* multiscale veto. Admissible only if A1 and A3 each show an independent,
surviving effect in the Shadow Observer (a joint model is not evidence for either part).

```
accept = NGE.accept(triple) and MSE.nested(triple)
```

- **Overfit risk**: the product of two parameter sets; must be evaluated with a
  pre-registered parameter list and reported with an interval, never a point estimate.
- **Status in this stage**: **not admissible yet** — A1 has no execution evidence and A3's
  synthetic test failed to show any filtering effect larger than noise.

---

## Rejected alternatives (recorded so they are not re-proposed)

1. **Stacking RSI/ADX/ATR/EMA/Gann filters on the Control.** Explicitly out of scope; adds
   parameters without new information.
2. **Blanket loosening of `min_gap`, `max_span`, `tolerance`.** Forbidden. The measured
   binding constraint is the floor `gap = 8` (piled up), and `max_gap = 150` is dead code.
3. **Supertrend / ZigZag-style repainting pivots.** Not causal; excluded by rule.
4. **A "smoother" that uses future bars for symmetry.** Excluded by the future-data test,
   which every candidate architecture must pass (`SYNTHETIC_TEST_RESULTS.csv`).

## Mandatory gate before any implementation

Each architecture must pass, in order: (1) the full synthetic battery including LONG/SHORT
symmetry, price-rescale invariance, future-data invariance and missing-data behaviour;
(2) an identical-population comparison against Control over the same candidate set;
(3) a Shadow Observer run producing matched, real fills. Until (3) exists, every result for
A1–A4 is **UNKNOWN**, not "promising".
