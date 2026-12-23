# FAM Final Research — 2026-12-24

Research branch based on source export commit `ea0d114d59b22242039443232e2a006bc98a29a9`.

## Current research artifacts
- `FAM_Final_Research_FA.md` — interim evidence report and explicit limitations.
- `FAM_Filter_Validation.csv` — exploratory time-split filter results.
- `FAM_Implementation_Plan_FA.md` — proposed implementation/research sequence; no code modifications.
- `scripts/reproduce_walk_forward.py` — stdlib reproduction script for the exploratory percentile-score holdout table.

## Safety boundary
- No EA source files changed.
- No trading inputs/defaults changed.
- No merge or changes to main.
- Branch is research-only.

## Outstanding requested work — do not treat as complete
1. Inspect all 105 STOP PNGs individually and compare each with at least five same-side, same-era TP images. The archive manifest contains 105 STOP PNG entries, but no WinScreenshots/TP PNG entries. Thus the requested 525 visual comparators are absent from this export, and visual inspection has not been claimed.
2. Process all 12 DivergenceCandidates CSV parts to analyze pivot geometry, pattern type, scale, regular/hidden divergence, quality scores, pivot prominence, and exact match linkage. This is not yet complete.
3. Perform formal multiple-testing correction, clustered confidence intervals, complete rolling walk-forward, and sensitivity grids. Current walk-forward is exploratory.
4. Reconcile R35D missing step timestamps for SetupIDs 1446, 6146, 6107.
5. Produce requested PDF, XLSX, STOP atlas ZIP, and complete machine-readable validation package after the above analyses.

The interim report deliberately separates verified dataset facts, exploratory statistics, and unresolved items. No production filter is approved.
