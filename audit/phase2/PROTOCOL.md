# FAM Filter Research — Phase 2 common protocol (pre-registered)

Registered: 2026-12-22 (Asia/Tehran), before running any Phase-2 test computation.
Honest disclosure: Phase-1 of this audit (same auditor) and the Stop-Atlas study already looked at full-history (2014–2025) results.
This protocol therefore cannot be "blind" to the history; it only guarantees that in the walk-forward below no parameter is
chosen using the test year. Every fixed rule below was named before Phase 2 and its thresholds are not changed afterwards.

## Data (single dataset, one row per executed setup, n = 5,742)
- Outcomes from `RX_*_Labels.csv`: MaxStep, FinalEvent. STOP = FinalEvent in {STOP, EOT_OPEN}.
- Net USD per setup: `Labels.FinalProfit`, except SetupID 5742 (EOT_OPEN, broker stop-out) where Labels shows 0.00;
  its value −242.57 is taken from the journal `20261221.log` (4 positions closed by `position stop out`). This override is the only one.
- Entry features from `RX_*_Features.csv` (as-of = Step1 fill, indicators shift=1) and the executed row of
  `*_TradingDivergenceSignals.csv` (pivots, RSISpread, RSILag3, prominence, symmetry).
- Gann from `*_GannSignal.csv` (AsOfTime < fill). Line validity from `*_DivergenceCandidates.csv` (exact P1/P2/P3 match).
- Post-entry variables (time to steps, overnight, costs) are never used as filters or features.

## Common definitions
- D = Features.ATRDistance (= 2.5 × ATR14 on closed M1 bar), USD/oz.
- RSI strength = |P1RSI − P3RSI| (TradingDivergenceSignals.RSISpread, absolute).
- H1DI = sign × (H1_DIPlus − H1_DIMinus), sign = +1 BUY / −1 SELL; NaN when H1_Valid = 0 (NaN never confirms).
- Lag0 = RSILag3 == 0.
- Filter B = 1 ≤ D < 3 AND (RSI ≥ 10 OR H1DI > 0) AND Lag0.

## Fixed rule registry (full-sample descriptive + per period)
R00 Baseline | D_ge1 | D_lt3 | D_band (1≤D<3) |
H1_gt0, H1_gt5, H1_gt10, H1_gt20 (alone and inside D_band) |
RSI_ge5, RSI_ge10, RSI_ge15 (alone and inside D_band) | Lag0 (alone and inside D_band) |
A = D_band & (RSI_ge10 | H1_gt0) | B | B_h5, B_h10, B_h20 (B with H1 threshold 5/10/20).

## Walk-forward protocol (rule selection)
- Test years Y = 2019 … 2025. Train = 2014 … Y−2. Validation = Y−1. Test = Y (never used for selection).
- Candidate grid (192 rules): Dmin ∈ {0, 0.75, 1, 1.25}; Dmax ∈ {3, 4, ∞}; H1 ∈ {none, >0, >5, >10} (combined with RSI by OR);
  RSI ∈ {0, 10}; Lag ∈ {any, 0}. When RSI = 0 and H1 ≠ none, H1 is a required condition.
- Train step: keep rules with coverage ≥ 20 % of train setups; rank by train net USD per setup; keep top 5.
- Validation step: among the top 5, pick highest validation net USD (tie → fewer conditions).
- Report test results pooled for 2019–2024 and separately for 2025. 2014–2018 has no out-of-sample year under this
  protocol and is reported descriptively only.
- Significance of the walk-forward gain: null = random subset of the same size within each test year (10,000 draws, seed 20261222).

## Statistics
- Rule vs complement: two-sided Fisher exact for reach-Step4, reach-Step5, STOP. BH-FDR across every rule × outcome in the
  family being reported.
- Feature tests: (a) within D_band Fisher/Mann-Whitney; (b) logistic regression outcome ~ feature + log(D) + year dummies
  (Wald p); (c) out-of-sample AUC, sign fixed on 2014–2019, measured on 2020–2025; (d) expanding yearly AUC 2020–2025
  (same setup as the Stop-Atlas `wf_year.csv`). BH-FDR across all feature × outcome tests.
- Regime stability: side, price tercile, H1 trend regime, session.

## Not reproducible from these files (declared in advance)
- Real outcome of signals that would be freed by removing a setup (needs a new MT5 run).
- Exact account equity drawdown (needs tick-level equity; only balance + per-setup MaxDDMoney available).
