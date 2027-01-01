#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 research/scripts/01_data_audit.py
python3 research/scripts/02_stage27_path_reconstruction.py
python3 research/scripts/03_stage27_mtf_inventory.py
python3 research/scripts/04_stage28_family_analysis.py
python3 research/scripts/05_stage29_modeling.py
python3 research/scripts/06_stage30_margin_tailrisk.py
python3 research/scripts/07_stage31_deliverables.py
