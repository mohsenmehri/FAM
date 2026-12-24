#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${FAM_P42_PYTHON:-/tmp/fam_p42_venv/bin/python}"
if [ ! -x "$PY" ]; then
  PY="$(command -v python3)"
fi
echo "=== FAM Phase 4.2 Full Reproducible Pipeline ==="
echo "Repo root: $ROOT_DIR"
echo "Python   : $PY"
"$PY" "$ROOT_DIR/reports/phase_4_2_signal_quality/scripts/01_verify_and_extract_inventory.py"
"$PY" "$ROOT_DIR/reports/phase_4_2_signal_quality/scripts/02_reconcile_mt5_log_and_datasets.py"
"$PY" "$ROOT_DIR/reports/phase_4_2_signal_quality/scripts/03_divergence_candidates_and_pivot_forensics.py"
"$PY" "$ROOT_DIR/reports/phase_4_2_signal_quality/scripts/04_full_indicator_and_gann_analysis.py"
"$PY" "$ROOT_DIR/reports/phase_4_2_signal_quality/scripts/05_match_525_wins_and_build_visual_atlas.py"
"$PY" "$ROOT_DIR/reports/phase_4_2_signal_quality/scripts/06_build_reports_xlsx_and_pdfs.py"
echo "=== FAM Phase 4.2 Pipeline Finished Successfully (exit 0) ==="
