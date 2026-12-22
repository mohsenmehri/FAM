#!/usr/bin/env bash
# Reproduce every Phase-2 number from the raw File2 archive.
# Requirements: python3.12, pandas 3.x, numpy, scipy, scikit-learn, statsmodels; unzip/zip.
# 1) join the split archive and extract:   zip -s 0 File2/Files.zip --out full.zip && unzip full.zip
# 2) set RUN to the run folder and JOURNAL to Files/20261221.log; ATLAS to the extracted FAM_Stop_Atlas folder.
set -euo pipefail
RUN=${RUN:?path to Files/FAM_Runs/20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1}
JOURNAL=${JOURNAL:?path to Files/20261221.log}
ATLAS=${ATLAS:?path to FAM_Stop_Atlas}
OUT=${OUT:-out}
python3 s01_build.py "$RUN" "$JOURNAL" "$OUT"
python3 s02_rules.py "$OUT" "$ATLAS"
python3 s03_risk.py "$OUT" "$JOURNAL"
python3 s04_features.py "$OUT"
python3 s05_walkforward.py "$OUT"
python3 s06_freed_bestfirst.py "$RUN" "$OUT" "$ATLAS"
python3 s07_regimes_hashes.py "$OUT" "$RUN"/*_Labels.csv "$RUN"/*_Features.csv "$RUN"/*_TradingDivergenceSignals.csv "$RUN"/*_GannSignal.csv "$RUN"/*_DivergenceCandidates.csv "$JOURNAL"
