# FAM Implementation Plan — Research Only (No EA Changes)

## Priority 0 — Data contract
- Fix and verify the all-false `QCValid` / `QCNoFutureLeak` export flags.
- Validate timestamp causality per timeframe and D1/W1 causal OHL; missing MTF fields must remain missing, never imputed as zero.
- Reconcile R35D step timestamp gaps for SetupIDs 1446, 6146, 6107.
- Define STOP as account-level kill event in this dataset, not automatically a technical divergence failure.

## Priority 1 — Entry research
Candidate features to freeze for the next protocol:
1. Direction-aligned M1 EMA200 distance.
2. Direction-aligned M15 DI gap.
3. Direction-aligned M30 CCI.
4. D normalized by M1/M15 ATR and spread normalized by ATR.
5. H4 Gann 1x1 signed distance as a hypothesis only.

Do not deploy the exploratory percentile thresholds in this report. Re-estimate only inside each training fold, then test on the next untouched time block.

## Priority 2 — Adaptive ladder
Capture state strictly before the next pending/market order:
- pre-Step2, pre-Step3, pre-Step4 timestamp and quote;
- M1/M5/M15/M30/H1/H4 RSI, ADX, DI, EMA200 distance, BB width/position, CCI, MACD, Stochastic;
- ATR-normalized D, spread/ATR, current basket BE, recovery distance, next-step distance;
- BOS/CHOCH, swing/sweep, Gann H4 state;
- floating PnL, equity, margin level, exposure and time-underwater.

Research alternatives separately: allow, defer, skip next step, or reduce incremental volume. Compare all variants with identical execution assumptions and the unmodified baseline.

## Priority 3 — Validation protocol
- Train 2014–2019, validate 2020–2022, blind test 2023–2025, and reserve 2026 as a tiny stress slice (not a reliable holdout).
- Repeat rolling-origin folds.
- Use setup- and year-clustered bootstrap; correct for multiple comparisons (e.g. Benjamini-Hochberg).
- Report retention 70/50/30%, step4+, step5, stop rate, net PnL, PF, max equity DD, minimum margin, tail loss and confidence intervals.
- Require stable performance by BUY/SELL and by volatility/spread regime.
- A candidate only advances to controlled A/B MT5 test if it improves deep-step risk without unacceptable loss of healthy signals and survives all blind folds.

## Prohibitions
- No change to main, live defaults, core divergence logic, lot multipliers, SL/TP or BE.
- No use of post-fill features to make entry decisions.
- No inference that counterfactual target recovery makes deep drawdown acceptable.
- No claiming visual audit complete until each STOP image and five comparable TP images are inspected.
