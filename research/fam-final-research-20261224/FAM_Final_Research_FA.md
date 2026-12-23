# FAM Final Research — Interim Evidence Report (2026-12-24)

## Scope and reproducibility boundary

Read-only analysis of the XAUUSD M1 backtest export at source commit `ea0d114d59b22242039443232e2a006bc98a29a9`. No EA code, trading inputs, or main branch were changed. Research branch: `research/fam-final-research-20261224`.

Core files inspected:
- RX Features: 6,341 setup rows.
- RX Labels: 6,341 setup rows.
- R34B event log: three CSV parts inspected and STOP Step-fill events reconciled by SetupID; full row-count manifest is retained in the source archive.
- R35C step placement, R35D floating MAE/MFE/margin, R36B model-target follow-through, GannSignal, Step1_OutcomeComparison, StepPlacementResearch, archive integrity manifest.

Outcome labels: 6,235 TP, 105 STOP, 1 EOT_OPEN. Completed-sample comparisons use 6,340 rows unless otherwise stated. The CSV export includes 6,341 rows and 6,340 complete outcomes.

## Findings

### 1. Stops and deep ladder progression

- 105 STOP outcomes; 101 reached Step 4 and 85 reached Step 5.
- Direction split: BUY 3,043 setups / 47 stops / 10.22% Step4+ / 3.75% Step5; SELL 3,298 / 58 / 12.55% Step4+ / 4.85% Step5.
- Stop outcomes are not identical to a per-setup technical stop. EA source shows `inp_account_stop_dollars=300` and whole-account equity-minus-balance basis by default; stop event is account-level kill/close.
- Final STOP PnL median is about -$300.57; MAE money median about $299.20. 85 of 105 reached Step 5.
- No two STOP labels share the same CloseTime in RX Labels; this does not prove there was no other simultaneous open exposure outside this label dataset.

### 2. Entry-time predictors of deep progression

Step1_OutcomeComparison provides 3,309 comparable records: 2,584 SINGLE_STEP and 725 DEEP_4_5. Strongest single variables were direction-aligned M1 EMA200 distance, M15 DI alignment, M15 RSI alignment, and M30 CCI alignment. These are associations, not causal filters.

A separate time-split test trained thresholds on 2014–2022 and tested 2023–2025 across 1,996 complete RX setups (baseline Step4+ 231/1,996 = 11.57%; Step5 77/1,996 = 3.86%; STOP 41/1,996 = 2.05%).

Best illustrative holdout rows:
- M1 EMA200 aligned score, ~49.1% retained: Step4+ 9.58%, Step5 2.96%, 20 STOP (2.04% of retained).
- M1 EMA200 + M15 DI, ~48.2% retained: Step4+ 8.83%, Step5 2.70%, 17 STOP (1.77%).
- M1 EMA200 + M30 CCI, ~49.1% retained: Step4+ 9.69%, Step5 3.06%, 18 STOP (1.84%).
- At ~30% retention, EMA200 + M30 CCI produced Step4+ 7.61%, Step5 2.54%, 9 STOP (1.52%).

These exploratory scores were constructed from train-period empirical percentiles. They are not validated production thresholds. The 2026 slice has only 52 setups and 8 STOPs, so it is too small to certify generalization. Recent-period results are retained in the analysis log, not used as a claim of proof.

### 3. Multi-timeframe and D normalization

- Raw D median changes with gold price: 0.63–0.90 in 2014–2019, 2.85 in 2025, 6.54 in 2026.
- D/price in bps rises materially: median 5.79 (2014), 4.76 (2019), 8.39 (2025), 13.61 (2026).
- D/ATR M1 median is comparatively stable around 2.15–2.38 across 2014–2025; D/ATR M15 around 0.58–0.64; D/ATR H1 around 0.29–0.32.
- Therefore ATR-normalized D is a better research basis than a fixed dollar D or price-bps threshold. Spread/ATR is a conditioning variable, not a standalone rejection rule.

### 4. Gann

GannSignal contains 43,422 rows across six TFs and joins to 6,340 complete RX setup signals. H4 signed distance to Gann 1x1 showed AUC 0.580 in the raw STOP-vs-TP exploratory comparison, while M1 0.503, M5 0.541, M15 0.487, M30 0.481, H1 0.532. H4 deserves a pre-registered hypothesis test, but its AUC was computed on only 105 STOPs and must not be used as an operational veto.

### 5. Step progression / management

For STOP setups, median M1 ADX increases 27.36 (Step1) → 29.16 (Step2) → 33.71 (Step3) → 39.66 (Step4) → 39.19 (Step5). TP medians are 29.02, 29.10, 35.63, 35.86, 36.33. This suggests an adverse acceleration signature around Step3→Step4 but is measured at/after fills; it is not a valid pre-order predictor. A new pre-Step4 snapshot must be captured before placing Step4.

STOP median signal age at fills: 1, 14, 60, 127, 258 minutes for Steps1–5. SweepDepthATR grows 0, 0.92, 4.54, 9.37, 14.78. TP paths show similar growth, so these variables need conditional comparisons rather than fixed cutoffs.

### 6. MAE/MFE, underwater duration and margin

R35D STOP vs TP:
- STOP MAE-price median 28.51 vs TP 1.84.
- STOP MFE-price median 0.35 vs TP 0.763.
- STOP underwater duration median 10.09 hours vs TP 0.51 hours.
- STOP minimum account margin-level median 7,498% vs TP 48,245%; STOP minimum observed 175%.
- STOP max observed MAE-price 116.19; TP max 85.25.

R36B shows 96 of 105 STOP setups later touched the model target and 9 were censored. Median time from worst floating point to target was about 57.2 hours. Median worst floating gross was about -$662; worst observed was -$16,193.68. These are counterfactual continuation diagnostics, not realized PnL and not evidence that holding is safe.

### 7. Data QC / causality

RX Features QC flags QCValid and QCNoFutureLeak are false for all 6,341 rows. This is a material QC-contract failure. However, the stored per-TF feature metadata shows shift=1, Forming=0, and feature bar close times <= FeatureAsOfTime for all available TF snapshots (M1/M5/M15/M30/H1/H4). Missing MTF data: M15 1, M30 8, H1 15, H4 60. The all-false QCNoFutureLeak appears consistent with an unpopulated/false propagated QC flag rather than an observed timestamp lookahead, but the code-level QC computation and D1/W1 causal fields must be independently revalidated before certification. Do not silently override this flag.

Step4/5 counts reconcile in RX Labels and R34B FILL_OBS (101 and 85); R35D has 99 and 84 nonzero step timestamps. Investigate R35D missing Step4/5 timestamps for setups 1446, 6146, 6107.

### 8. Visual audit status

The archive manifest lists 105 STOP screenshots and the 105 setup IDs exactly reconcile to STOP labels. Five successful TP comparison images per stop (525) have not yet been individually inspected. The screenshot ZIP was not decoded in this analysis environment. Therefore the required image-by-image visual judgement is not complete and no claim of visual audit completion is made.

## Hypotheses rejected / not supported

- RSI spread alone as a robust entry filter: not supported by the current evidence.
- Raw dollar D as a stable threshold across the whole gold history: rejected due to price regime drift.
- Gann M1 or M15 as strong standalone predictor: not supported.
- Using post-fill ADX/RSI changes as entry filters: invalid due to temporal ordering.
- “Most stops eventually recovered, therefore hold”: rejected as a risk rule; drawdown and margin exposure are extreme.

## Implementation plan (no code changes)

1. Repair and independently verify QCNoFutureLeak propagation; retain strict shift=1 / closed-bar requirements.
2. Add pre-order Step2/3/4 snapshots with timestamp, tick bid/ask, M1–H4 RSI/ADX/DI/EMA/BB/CCI/MACD/Stoch, ATR-normalized D, spread, current equity/margin, MAE/MFE, and structural/Gann state.
3. Build a fixed, pre-registered score using ATR-normalized D + direction-aligned M1 EMA200 + M15 DI/M30 CCI + H4 Gann as candidate terms; no post-hoc threshold tuning.
4. Evaluate independent year blocks / rolling walk-forward; use clustered bootstrap by setup and year, multiple-testing correction, and report calibration, AUC, precision/recall, retained signal counts, Step4+, Step5, STOP, PnL and max equity DD.
5. Test 30%, 50%, 70% retention targets with signal-count constraints and confidence intervals.
6. Test adaptive ladder management separately from entry filtering: only pre-Step4 information may gate Step4; simulate skip/defer/size-reduce branches without changing the live EA.
7. Reconcile R35D timestamp gaps and STOP account-kill semantics.
8. Complete visual audit: for each of 105 stop PNGs compare at least five same-side, same-era, nearest-neighbour TP PNGs; record image ID, pattern, regime, pivot geometry, confirmation delay, market structure and adjudication.

## Final status

Exploratory quantitative work is meaningful and reproducible from the listed CSVs. The full requested deliverables are not yet complete: individual screenshot review, divergence-candidate geometry audit across all candidate parts, complete multiple-testing correction, PDF/XLSX/ZIP atlas packaging, and independent rerun of the walk-forward script remain outstanding. No production filter or strategy change is approved.
