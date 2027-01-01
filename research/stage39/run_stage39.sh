#!/usr/bin/env bash
set -euo pipefail
# Inputs: original CoreRisk bundle, Final Audit bundle, Stage38 full/signals.csv, output directory.
python3 "$(dirname "$0")/gate_context_audit.py" "$@"
