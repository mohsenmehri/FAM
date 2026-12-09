# WOLF Triple Divergence MT5 v10 — audit and validation report

**Date:** 2026-12-09  
**Branch:** `arena/d0862ad8-fam`  
**Target source:** `2.txt`  
**Deliverable:** `indicator/WOLF_Triple_Divergence_MT5_v10.pine`  
**Independent reference:** `tools/wolf_triple_backtest.py`

## Executive summary

- `2.txt` was not modified. It remains 747 lines / 47,619 bytes with SHA-256 `9bbc9e0a0c94dfdc5d32243b4fc2a776633d2c9300dcaf4498d17b29258acc5b`.
- v10 is an independent Pine v6 implementation, not a recovery of the unavailable private original. It uses confirmed same-bar price/RSI pivots, a strictly alternating swing stream, and selectable **Exact** / **Advanced** quality modes.
- The Pine v6 validator returns `[]`. All 93 repository tests pass, including eight new triple-divergence regressions.
- On 2,083,950 XAUUSD M1 bars, the Python reference finds **18 Exact** and **12 Advanced** signals.
- Actual OpenPineScript runs of v10 on the 20k and 50k 2025 windows match Python signal-for-signal in both modes. Each emits one SELL at `2025-01-16 17:19 UTC`; Pine reports **+$3.29**, two closed legs, and the Python Pine emulator reproduces **+$3.28929792**.
- A separate 48,213-bar legacy Pine window validates the Python Pine emulator: **120/120 entry timestamps and prices match**, 118/120 exit timestamps match, 115/120 exit prices match exactly, and net P&L differs by only **$0.0325** (`+$104.1075` Python versus `+$104.14` Pine).
- The largest remaining risk is structural, not a coding error: the strategy has **no stop loss**. In the full legacy run one short remains open for years, blocks later setups, and is force-closed at the dataset end. Legacy headline performance is therefore not a valid comparison.
- Full-year actual Pine execution was not completed because OpenPineScript exhausted memory. Full-year figures below are from the validated Python Pine emulator, not from a full-year TradingView/OpenPineScript run.
- The positive Exact/Advanced results are **not robust evidence of an edge**: the sample is tiny, the temporal split is not nested walk-forward validation, and the Python Pine emulator's 100% setup win rate is partly mechanical because the exit targets are designed around estimated break-even.

## 1. Source integrity and scope

### 1.1 Target and deliverable

| Item | Result |
|---|---|
| Target | `2.txt`, Pine v6, 747 lines |
| Target SHA-256 | `9bbc9e0a0c94dfdc5d32243b4fc2a776633d2c9300dcaf4498d17b29258acc5b` |
| v10 deliverable | `indicator/WOLF_Triple_Divergence_MT5_v10.pine`, 849 lines |
| v10 validator | `[]` |
| Python reference | `tools/wolf_triple_backtest.py` |
| Tests | 93 passed |

The target itself states that it is an approximation based on public screenshots (`2.txt:8-13`). The supplied reference PDFs are design documents, not the private source. v10 should therefore be described as an independent implementation of the documented behaviour.

### 1.2 Reference-document findings

The supplied 16-page Triple Divergence reference supports:

- confirmed pivots and same-candle RSI sampling (`MT5-VA-RSI-v35-Triple-Divergence.pdf`, pp. 1–2);
- a `use_triple_div` gate and Regular / Hidden / Both modes (pp. 6–10);
- separate regular and hidden price/RSI geometries (pp. 8–10).

v10 implements the target's regular-divergence strategy and makes the triple-divergence engine the strategy itself, so a separate `use_triple_div` switch would be redundant. Hidden divergence is **not** implemented or backtested; adding it would be a new strategy variant, not parity work.

## 2. Findings and fixes

| Severity | Finding | Resolution / evidence |
|---|---|---|
| Critical | Python treated Pine `commission_value=0.0008` as a fractional rate of 0.08%. Pine percent commission is divided by 100, so the intended rate is **0.0008% = 0.000008**. | Fixed at `tools/wolf_triple_backtest.py:27`; Pine metadata is declared at `2.txt:3` and v10 `:3`. Regression test: `tests/test_wolf_triple_backtest.py`. |
| High | Legacy detection can pair a price pivot with an earlier RSI pivot and can skip intermediate same-direction price pivots (`2.txt:179-205`, `227-260`). | v10 requires an RSI pivot on the exact price-pivot candle (`indicator/WOLF_Triple_Divergence_MT5_v10.pine:93-108`) and evaluates the newest consecutive alternating triple (`:292-319`). |
| High | An intermediate v10 build omitted `minorSS`, discarding valid minor bearish signals. | Restored at v10 `:394-397`. Static regression test added. |
| High | Advanced correction legs initially used the wrong pivot indices and ATR values. | Corrected to `p1=k-4`, `p2=k-2`, `p3=k`, corrections `k-3`/`k-1`, first measured push from `k-5` (`:252-272`). |
| Medium | `atr` was initially declared after first use. | Moved above the history buffers at v10 `:109`. |
| High | Python and Pine differed on fill costs, mintick, order activation, and intrabar path. Signal parity alone was insufficient. | Added `ExecutionConfig` and a Pine emulator mode (`tools/wolf_triple_backtest.py:34-53`, `502-573`, `680-822`). Validated against actual Pine output below. |
| Critical, retained by design | No stop loss; a losing position can remain open indefinitely and block all later signals. | Explicitly documented in v10 and the original strategy. Not silently “fixed” because it changes the strategy. Full legacy run demonstrates the risk. |
| Limitation | Full-year OpenPineScript execution exhausts memory. | Full-year Pine parity is not claimed. Actual Pine parity is limited to completed 20k/50k and 48,213-bar windows. |

## 3. v10 design

### 3.1 Signal engine

- Four pivot sizes remain available; defaults use Minor only (`v10:38-48`).
- Price pivots use the selected wick/close source with a three-bar left and one-bar right window by default.
- RSI pivots use an independent two-bar left window and the same right window (`v10:44`, `93-108`).
- A price pivot is retained even if its same-bar RSI pivot is absent, preserving alternation without fabricating an oscillator value (`v10:158-173`, `338-390`).
- The newest triple is exactly `k-4`, `k-2`, `k`; `k-3` and `k-1` are the corrective pivots (`v10:292-319`).
- Price and RSI line-of-sight checks remain enabled by default.
- Signals are emitted only on confirmed bars and suppressed during fill-triggered recalculations (`v10:775-796`).

### 3.2 Exact and Advanced modes

`engineMode` defaults to Advanced (`v10:58`).

**Exact** requires only the structural pattern: consecutive alternating pivots, valid spacing, price/RSI shape, non-overlap, zones, and line visibility.

**Advanced** adds measured gates (`v10:252-290`):

| Gate | Default |
|---|---:|
| Minimum RSI improvement per step | 0.50 |
| Minimum total RSI improvement | 1.00 |
| Minimum push size | 0.15 ATR |
| Minimum third-push size | 0.15 ATR |
| Minimum correction size | 0.25 ATR |
| Minimum correction RSI rebound | 1.00 |
| Minimum correction duration | 3 bars |
| Maximum gap asymmetry | 3.0 |
| Gradual RSI slope decay | Off |
| Local BOS/CHoCH | Off |

Slope decay is measured but not mandatory because the M1 audit did not support it as a hard gate. Local break is optional and off by default to preserve the v9 premise.

### 3.3 Order management

The MT5 ladder is preserved:

1. Market entry at the signal close.
2. Limit entries at `entry ± D`, `entry ± 3D`, `entry ± 6D`, and `entry ± 11D`, where `D = 2.5 × ATR(14)` by default.
3. Quantities 1×, 2×, 3×, 4×, 5×; maximum 15 units.
4. Common target across all filled legs.
5. Stages 4–5 target estimated net break-even; earlier stages retain their planned target unless it is worse than estimated break-even.
6. No stop loss.

Relevant code: v10 `:562-647`, `653-747`, `780-796`.

The Pine emulator details matter:

- `process_orders_on_close=true` fills the first market order at the signal close.
- With `calc_on_order_fills=true`, that close fill does not rerun the script until the next bar.
- Stages 2–5 are placed on the following close and are first live on the bar after that.
- The first exit is eligible at the close of the bar on which it is submitted.
- OpenPineScript chooses the closer extreme first on ambiguous M1 bars, rather than always using an adverse-first path.

These behaviours are implemented in `simulate_pine()` and explain the apparent one-bar discrepancies in naïve Python simulations.

## 4. Data and method

### 4.1 Market data

- Source: public `Best6626840/xauusd-m1-data`, Exness `XAUUSDm` M1 CSV files.
- Rows: **2,083,950**
- Range: **2021-01-03 23:05 UTC through 2026-11-30 23:59 UTC**
- 2026 is a partial year.
- Duplicate timestamps after normalization: 0.
- Non-one-minute intervals: 1,833, consistent with session/weekend/holiday gaps.
- Spread: median **$0.20**, p95 **$0.30**, mean **$0.2089**, maximum **$4.00**.

The feed is not TradingView's XAUUSD feed. Symbol metadata, tick size, spread, and broker fills can differ.

### 4.2 Indicator calculations

- Wilder RSI(14), Wilder ATR(14).
- Pine asymmetric pivot tie rule: equality allowed on the left, strict extreme required on the right.
- RSI and ATR agree with Pine to floating-point precision on the tested signals; rare numerical ties can still affect exact pivot equality.
- Regime thresholds use only pre-2025 data:
  - low/medium boundary: **1.890438 ATR bps**
  - medium/high boundary: **2.917324 ATR bps**

### 4.3 Execution models

**Conservative stress model**

- Bid OHLC.
- Long buys ask / sells bid; short sells bid / buys ask.
- Half-spread plus $0.02 adverse slippage on entries and exits.
- Commission **0.000008 per side**.
- Tick size $0.001.
- Adverse-first intrabar path.
- Pending adverse entries processed before the common target.

**Pine emulator model**

- No synthetic spread or slippage.
- Tick size $0.01, half-up rounding.
- Commission 0.000008 per side, rounded to eight decimals per fill.
- Pine order-activation timing and M1 path selection described above.

The conservative model is the more realistic stress test. The Pine model exists for behavioural parity with the supplied strategy, not as a claim that TradingView fills are realistic broker executions.

### 4.4 Metric definitions

- **Setup:** the complete 1×–5× ladder, from first entry to common exit.
- **Leg:** one filled entry ID. Pine's Strategy Tester counts each leg as a closed trade.
- Python reports both. Setup and leg win rates can differ substantially because a setup can net positive while one or more legs lose money.
- Closed-setup drawdown is not the same as Pine's intrabar/open-equity drawdown.

## 5. Signal results

### 5.1 Full-sample counts

| Variant | Signals | vs legacy | vs Exact |
|---|---:|---|---|
| Legacy | 4,555 | — | 4,539 removed / 2 new |
| Exact | 18 | 16 common / 4,539 removed / 2 new | — |
| Advanced | 12 | 11 common / 4,544 removed / 1 new | 6 removed / 0 new |
| RSI-only filter | 14 | 13 common / 4,542 removed / 1 new | 4 removed |
| Correction filter | 16 | 14 common / 4,541 removed / 2 new | 2 removed |
| Slope decay | 2 | 2 common / 4,553 removed | 16 removed |
| Advanced + slope decay | 1 | 1 common / 4,554 removed | 17 removed |

`leg_atr`, `third_leg`, `spacing`, and `price_step` each retained all 18 Exact signals at the tested thresholds. They did not add independent evidence.

### 5.2 Exact and Advanced signal list

| # | Exact signal UTC | Direction | Advanced? |
|---:|---|:---:|:---:|
| 1 | 2021-01-05 11:56 | SELL | No |
| 2 | 2021-03-04 16:07 | SELL | No |
| 3 | 2022-05-16 04:59 | BUY | Yes |
| 4 | 2022-11-01 01:29 | SELL | Yes |
| 5 | 2023-01-20 21:30 | BUY | Yes |
| 6 | 2023-01-25 09:07 | BUY | Yes |
| 7 | 2023-02-07 00:28 | SELL | No |
| 8 | 2023-05-11 00:14 | SELL | No |
| 9 | 2024-04-18 08:53 | SELL | No |
| 10 | 2024-11-27 18:01 | BUY | Yes |
| 11 | 2025-01-16 17:19 | SELL | Yes |
| 12 | 2025-07-22 04:49 | BUY | Yes |
| 13 | 2025-09-30 07:27 | BUY | Yes |
| 14 | 2025-10-07 15:14 | SELL | No |
| 15 | 2025-10-17 14:23 | BUY | Yes |
| 16 | 2026-01-01 23:45 | SELL | Yes |
| 17 | 2026-07-31 08:25 | BUY | Yes |
| 18 | 2026-08-31 19:51 | SELL | Yes |

## 6. Performance results

### 6.1 Conservative stress model — setup level

| Variant | Setups | Wins | Win rate | PF | Net P&L | Max DD |
|---|---:|---:|---:|---:|---:|---:|
| Exact | 18 | 15 | 83.33% | 30.36 | **+$64.34** | $1.18 |
| Advanced | 12 | 10 | 83.33% | 54.83 | **+$54.39** | $0.99 |
| RSI-only | 14 | 12 | 85.71% | 57.82 | +$57.41 | $0.99 |
| Correction | 16 | 13 | 81.25% | 28.99 | +$61.32 | $1.18 |
| Slope decay | 2 | 2 | 100% | n/a | +$2.40 | $0.00 |
| Advanced + decay | 1 | 1 | 100% | n/a | +$1.29 | $0.00 |

### 6.2 Conservative stress model — leg level

| Variant | Legs | Wins | Win rate | PF | Net P&L |
|---|---:|---:|---:|---:|---:|
| Exact | 33 | 18 | 54.55% | 1.894 | +$64.34 |
| Advanced | 23 | 12 | 52.17% | 1.838 | +$54.39 |

The leg-level view is less flattering and closer to Pine's trade count.

### 6.3 Pine emulator — setup and leg level

| Variant | Setups | Setup wins | Setup net | Legs | Leg wins | Leg PF | Leg net |
|---|---:|---:|---:|---:|---:|---:|---:|
| Exact | 18 | 18 | **+$73.93** | 31 | 18 | 2.170 | +$73.93 |
| Advanced | 12 | 12 | **+$60.91** | 23 | 12 | 1.968 | +$60.91 |

Closed-setup drawdown is zero in this model because every aggregated setup closes positive. That is a consequence of the break-even-oriented exit logic, not proof that every entry leg or intrabar path was profitable.

### 6.4 Temporal split

| Model | Variant | Pre-2025 setups / net | 2025–2026 setups / net |
|---|---|---:|---:|
| Conservative | Exact | 10 / +$10.15 | 8 / +$54.18 |
| Conservative | Advanced | 5 / +$5.71 | 7 / +$48.68 |
| Pine emulator | Exact | 10 / +$15.92 | 8 / +$58.01 |
| Pine emulator | Advanced | 5 / +$8.49 | 7 / +$52.42 |

This is a temporal split, **not nested walk-forward validation**. The quality thresholds were not selected by a fully independent outer-loop process.

### 6.5 Concentration and direction

Conservative Exact:

- Long: 8 setups, **+$36.01**.
- Short: 10 setups, **+$28.32**.
- High-volatility regime: 10 setups, **+$59.71** of the +$64.34 total.
- 2025: +$33.53; 2026: +$20.65.
- Largest trade: LONG on `2025-10-17 14:23 UTC`, **+$24.94**.
- Excluding that trade: Exact **+$39.39**, Advanced **+$29.45**.

The 30-bar forward diagnostic has a positive mean but a negative median:

| Variant | Mean | Median | PF |
|---|---:|---:|---:|
| Exact | +$1.97 | -$0.49 | 2.60 |
| Advanced | +$1.54 | -$0.91 | 1.90 |

That skew is consistent with a few large winners rather than a broad, stable edge.

## 7. Pine parity validation

### 7.1 v10 on 2025 windows

| Window | Mode | Pine signals | Python signals | Pine net | Python Pine net |
|---|---|---|---|---:|---:|
| 20,000 bars | Exact | 1 × SELL `2025-01-16 17:19` | Exact match | +$3.29 | +$3.28929792 |
| 20,000 bars | Advanced | 1 × SELL `2025-01-16 17:19` | Exact match | +$3.29 | +$3.28929792 |
| 50,000 bars | Exact | 1 × SELL `2025-01-16 17:19` | Exact match | +$3.29 | +$3.28929792 |
| 50,000 bars | Advanced | 1 × SELL `2025-01-16 17:19` | Exact match | +$3.29 | +$3.28929792 |

Pine's two closed legs are:

| Entry UTC | Side | Qty | Entry | Exit | Pine leg P&L |
|---|:---:|---:|---:|---:|---:|
| 2025-01-16 17:19 | Short | 1 | 2722.01 | 2722.39 | -$0.42 |
| 2025-01-16 17:36 | Short | 2 | 2724.29 | 2722.39 | +$3.71 |

Python reproduces -$0.423555 and +$3.712853 before display rounding.

### 7.2 Original strategy, 2023 legacy window

Window: `2023-10-01 22:05` through `2023-11-19 23:59 UTC`, 48,213 bars.

| Metric | Pine | Python Pine emulator |
|---|---:|---:|
| Setups | 69 | 69 |
| Closed legs | 120 | 120 |
| Entry timestamps exact | — | 120 / 120 |
| Entry prices exact | — | 120 / 120 |
| Exit timestamps exact | — | 118 / 120 |
| Exit prices exact | — | 115 / 120 |
| Net P&L | +$104.14 | +$104.10752968 |
| Difference | — | -$0.03247032 |

The five exit-price differences are one tick ($0.01). Two exit timestamps differ by one bar with the same reported price. This is strong behavioural parity, but not a claim of bit-for-bit identity.

The earlier apparent Python/Pine divergence at `2023-11-16 04:21` was caused by the 100× commission error. With the corrected rate, Python keeps the earlier long setup active until `2023-11-16 14:42`, skips the intervening short signal, and matches Pine's setup gating.

## 8. Risk assessment and limitations

### 8.1 Critical: unbounded legacy position

In both full-year Python execution models, a legacy short entered on `2022-11-08 14:46 UTC` never reaches its target and is force-closed at the dataset end:

- Conservative: approximately **-$29,005.60** on that setup.
- Pine emulator: approximately **-$28,997.99** on that setup.
- It blocks all later legacy setups, so the full legacy holdout has zero trades.

Do **not** use the full legacy net P&L, win rate, or zero-holdout result as evidence against Pine. The valid comparison is the completed Pine window in §7.2.

### 8.2 Other limitations

1. **Full-year actual Pine parity is incomplete.** OpenPineScript OOMs on the full dataset; no state-preserving chunk runner was implemented.
2. **Small sample.** Eighteen Exact and twelve Advanced signals are insufficient for stable performance inference.
3. **No nested walk-forward.** The pre-2025 / 2025–2026 split is useful but not unbiased model selection.
4. **Setup win rate can mislead.** Pine emulator setups are all positive because the common exit is break-even-oriented; individual legs still lose.
5. **Data-feed mismatch.** Exness M1 data is not TradingView's feed.
6. **Execution model is independent.** The Python Pine emulator is validated on completed windows but is not TradingView's official broker emulator.
7. **No stop loss.** This remains the dominant tail-risk issue.
8. **Hidden divergence is out of scope.** The supplied reference mentions it, but the target and v10 implement regular divergence only.
9. **2026 is partial.** Do not compare 2026 totals with full years.
10. **Threshold fragility.** Several filters retain all Exact signals at the tested values, so those filters add no demonstrated independent selectivity.

## 9. Reproduction

```bash
# Conservative full-sample stress run
PYTHONPATH=.cache/pydeps python3 tools/wolf_triple_backtest.py \
  --out-dir .cache/wolf-triple-results

# Pine-emulator full-sample run
PYTHONPATH=.cache/pydeps python3 tools/wolf_triple_backtest.py \
  --execution-model pine \
  --out-dir .cache/wolf-triple-pine-results

# Tests
PYTHONPATH=.cache/pydeps python3 -m unittest discover -s tests -v

# Static Pine v6 validation
node - <<'JS'
const fs = require('fs');
const { validatePineScript } = require('./.cache/pinetools/node_modules/pinescript-v6-validator');
const source = fs.readFileSync('indicator/WOLF_Triple_Divergence_MT5_v10.pine', 'utf8');
console.log(JSON.stringify(validatePineScript(source)));
JS
```

Completed Pine runtime outputs are under `.cache/openpine-v10/`:

- `final_exact_20k/`, `final_advanced_20k/`
- `final_exact_50k/`, `final_advanced_50k/`
- `legacy_2023_window/`
- `atr_test/`

Generated data and package installs are intentionally ignored by Git.

## 10. Final assessment

v10 is a clean, testable improvement over the supplied approximation: it removes ambiguous oscillator matching, enforces alternating structure, corrects the Advanced diagnostics, preserves the MT5 ladder, and has measured Pine parity on every completed runtime window.

It is **not** ready to be represented as a proven profitable strategy. The decisive unresolved issues are the absence of a stop loss, the stuck legacy position, the very small signal sample, and the lack of full-year actual Pine execution. The correct next research step is not more threshold tuning; it is independent out-of-sample validation with an explicit risk cap and a Pine run capable of preserving state across the full history.
