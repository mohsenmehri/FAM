# FAM Phase 5.4 — Real MT5 Candidate Validation

**Status: PRE-EXECUTION / NOT RUN. No live approval.**  
**Base:** `39839edd94795e0b1363e0ec045ce645519e51f5` (Phase 5.3)  
**Isolation:** research branch only; do not merge to `main`, do not modify Phase 5.1/5.2/5.3 artifacts, and do not overwrite the operational EA or SET files.

## 1. Purpose and hypotheses

Run three genuinely independent MT5 executions on identical XAUUSD tick data and broker/tester settings:

- **T01_CONTROL:** unchanged Phase 5.1 T01 baseline.
- **H5a_DI_LE5:** apply `DI_AgainstCount <= 5` as an entry gate before any order submission.
- **H4a_CONDGANN:** apply `(RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1)` as an entry gate before any order submission.

H5a/H4a are hypotheses, not approved strategies. Do not combine gates in this phase.

## 2. Hard isolation and reproducibility

1. Clone the exact T01 source and SET into three separate research build directories. Preserve originals byte-for-byte.
2. Record SHA-256 for source, SET, tick files, symbol specification, tester build, terminal build, and every output before execution.
3. Use the same tick model, date range, deposit, leverage, account mode, spread/commission/swap, execution delay, symbol properties, and tester settings for all three runs.
4. Only the candidate entry gate may differ. No changes to lot sizing, ladder steps, step spacing, TP, position management, exit logic, SL, or risk controls.
5. Compile all three from clean copies. Save compiler logs and EX5 hashes. A build with warnings/errors or unexpected source diff is invalid.
6. Run T01 first as a reproducibility control. Re-run it if the result differs from the Phase 5.1 T01 reference beyond a pre-registered tolerance; do not tune the candidate to compensate.

## 3. Mandatory event logging (including rejected/unopened signals)

Emit one immutable row for every raw divergence signal, before any gate or concurrency decision:

- RunID, SetupID, SignalID, SignalDT (server time), direction, symbol, timeframe, source/pivot IDs.
- Every raw gate input and value: `DI_AgainstCount`, `RSI_M5_Slope5`, `Gann_M15_Aligned`; indicator validity/warm-up flags.
- Gate outcome and explicit reason: PASS/REJECT; reason codes for H5a/H4a, invalid data, spread, session, concurrency, margin, broker constraints, duplicate, OrderSend failure.
- Concurrency state at decision time: active positions, active setup IDs, capacity, conflicting direction/state, and whether a freed slot would have allowed entry.
- Order intent and execution: requested volume/price, OrderSend retcode, order/deal/position tickets, actual fill volume/price/time, partial fills, retries, rejection details.
- Every ladder transition: step, volume, price, margin, equity, free margin, used margin, floating PnL, SL/TP state.
- CloseDT, FinalEvent, realized gross/net PnL, commission, swap, fees, final balance/equity.

No signal may be silently omitted. If a signal cannot be logged, the run is invalid. The prior `NOT_LOGGED_FOR_UNOPENED` gap must be closed.

## 4. Test schedule

### Historical execution

- Common primary period: `2014-01-03 00:00:00` through `2026-08-20 23:59:59` (server time; exact endpoint must be confirmed from available tick coverage).
- Run T01_CONTROL, H5a_DI_LE5, and H4a_CONDGANN independently on the same tick corpus.
- Keep a manifest mapping each run to the identical data-file hashes and tester configuration.
- Do not infer the result of a real run by filtering T01 trades after the fact. Candidate EA must make the decision before OrderSend and run its own concurrency/position state.

### Forward / untouched window

- Hold out signals with `SignalDT >= 2026-08-21 00:00:00` from all development, tuning, and candidate selection.
- As of 2026-12-25, this window is only about four months old. It cannot satisfy a 12-month forward requirement yet.
- Preserve it untouched and perform a single pre-registered evaluation only after at least 12 calendar months **and** at least 250 eligible raw setups are available. If either condition is unmet, report INSUFFICIENT_FORWARD_SAMPLE.

## 5. Primary endpoints

Report each run and paired deltas versus T01:

1. Raw signals; opened setups; rejected-before-order counts by reason; retention of raw signals and of T01-opened setups.
2. Stop count/rate; Step 4+ and Step 5 rates; margin-call/stop-out count; worst floating loss and margin level.
3. Net PnL, profit factor from aggregate gross profit/loss, expectancy per opened setup, max equity drawdown and max balance drawdown.
4. MAE/MFE, time-under-water, duration, max simultaneous setups, concurrency denials and freed-slot counts.
5. Buy/sell balance, yearly/era stability, monthly paired results.
6. Execution quality: order rejects, requotes, partial fills, slippage, fill delay, broker stop/TP validity.

Never treat a lower stop rate alone as success if it is caused by suppressing a large share of healthy signals or by altered concurrency. Present both absolute risk and retained-signal risk.

## 6. Statistical protocol

- Pre-register the primary comparisons: H5a vs T01 and H4a vs T01. H5a vs H4a is secondary.
- Use paired monthly blocks with the Phase 5.3 corrected circular MBB implementation and block lengths 1/3/6/12 months; report raw and Holm-adjusted p-values and confidence intervals.
- Do not select thresholds on the forward set. No post-hoc threshold search on the historical test result.
- Report yearly fold outcomes, regime/era splits, sensitivity to embargo and trade-close boundary handling.
- Separate real MT5 execution evidence from post-hoc descriptive analysis. No static-subset simulation may be labelled an execution result.

## 7. Time-boundary and open-trade treatment

Use `SignalDT` to assign a trade to its signal cohort and `CloseDT` to determine when its outcome became observable. Publish two OOS views:

- **Signal-cohort view:** include every trade whose signal is inside the OOS cohort, even if it closes later; label cross-boundary trades and do not feed their outcome into model selection.
- **Matured-outcome view:** at a fixed data cutoff, include only trades with `CloseDT <= cutoff`; separately list open/censored trades and their unrealized PnL. Never silently drop them or assign a realized outcome.

For every yearly fold, report OOS trades crossing the next year boundary and the eventual close date. A claim of “zero 2026 leakage” means 2026 outcomes were excluded from training/selection; it does not mean 2025 signal-cohort outcomes cannot close in 2026.

## 8. Acceptance gates (all required)

- T01 replay matches the Phase 5.1 reference within documented tolerance.
- 100% raw-signal logging and reconciliation against divergence-signal source counts.
- Candidate decisions are proven pre-OrderSend; no post-hoc T01 filtering.
- No changes to lot/ladder/TP/management/exit behavior.
- No unaccounted missing, duplicate, orphaned, or partially filled trades.
- Candidate improvement is statistically supported after multiple-testing correction and stable across block-length sensitivity; otherwise mark INCONCLUSIVE.
- No increase in margin-call/stop-out risk; report uncertainty explicitly where event counts are sparse.
- Forward holdout meets both 12-month and 250-setup conditions before any operational recommendation.

**Governance:** even a successful Phase 5.4 result is research evidence only. It does not grant demo or live approval automatically.
