#!/usr/bin/env bash
set -euo pipefail
# FAM Phase 4.3 — Full Independent Reproducible Pipeline
# Requires Python 3.11+ with packages listed in requirements.txt
PY="${PYTHON_BIN:-/tmp/fam_p43_venv/bin/python}"
BASE="reports/phase_4_3_scientific_validation/scripts"
"$PY" "$BASE/01_pivot_identity_and_reproduction.py"
"$PY" "$BASE/02_matching_sensitivity_3methods_4windows.py"
"$PY" "$BASE/03_statistical_validation_233_features.py"
"$PY" "$BASE/04_heavy_step_risk_and_broker_stopout.py"
"$PY" "$BASE/05_temporal_leakage_and_walkforward.py"
"$PY" "$BASE/06_real_candle_visual_atlas.py"
"$PY" "$BASE/07_build_reports_xlsx_pdfs_manifest.py"
echo "[FAM Phase 4.3] All 7 pipeline stages completed successfully."
