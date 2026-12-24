#!/usr/bin/env bash
set -euo pipefail
# FAM Phase 4.3-V — Full Reproducible Adversarial Verification Pipeline
PY="${PYTHON_BIN:-/tmp/fam_p43_venv/bin/python}"
BASE="reports/phase_4_3v_final_verification/scripts"
"$PY" "$BASE/01_exact_signal_identity_and_provenance.py"
"$PY" "$BASE/02_m5_rsi_and_gann_m15_forensics.py"
"$PY" "$BASE/03_atr_margin_confounding_and_stat_repro.py"
"$PY" "$BASE/04_preentry_risk_models_and_retention.py"
"$PY" "$BASE/05_build_phase_4_3v_deliverables.py"
echo "[FAM Phase 4.3-V] All 5 verification stages completed successfully."
