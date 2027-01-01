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
# Stage 27-31.1 corrective audit
python3 research/scripts/08_snap_coverage_corrected.py
python3 research/scripts/09_recovery_outcome_ledger.py
python3 research/scripts/10_rejected_pool_subset.py
python3 research/scripts/11_source_availability_and_reconciliation.py
python3 research/scripts/12_divergence_geometry_and_manifest.py
python3 research/scripts/13_stage32_reconciliation_and_execution.py
python3 research/scripts/14_verify_packages.py
python3 research/scripts/15_package_reproduction.py
python3 research/scripts/16_stage34_forensics.py
python3 research/scripts/17_stage34_divergence_indicators.py
python3 research/scripts/18_stage34_verdicts_and_workbook.py
# Stage 35 - divergence engine audit and pivot research
python3 research/scripts/19_stage35_engine_audit.py
python3 research/scripts/20_stage35_pivot_algorithms.py
python3 research/scripts/21_stage35_verdicts_and_workbook.py
# Stage 35.1 - data completion and architecture readiness
python3 research/scripts/22_stage35_1_alternates.py
python3 research/scripts/23_stage35_1_a1_feasibility.py
python3 research/scripts/24_stage35_1_verdicts.py
# Stage 35.2 - exporter self-test (verifier only; the MQL5 script needs MetaEditor)
python3 research/scripts/25_exporter_selftest.py
