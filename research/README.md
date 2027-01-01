# FAM Stage 27–31 Research Deliverables

## Verdict: NO-GO (confirmed after corrective audit 31.1)

The corrective audit (reports `DIVERGENCE_ENGINE_AUDIT_FA.md`, `OBSERVER_DATA_CONTRACT.md`,
`FINAL_CORRECTIVE_REPORT_FA.md`) confirms NO-GO, but on different and stronger grounds:
5,079 previously unknown rejected candidates now have recovered *observed* outcomes, and none of
five recovery rules turns the rejected pool profitable (best case -$5,097.41 over 2,488 trades).
Stage 24/25/26 packages were never provided and are recorded as **BLOCKED**, not failed.

### Corrective deliverables (31.1)

| File | Content |
|---|---|
| `research/reports/FINAL_CORRECTIVE_REPORT_FA.md` | Corrective report with 10 corrections to the prior report |
| `research/reports/DIVERGENCE_ENGINE_AUDIT_FA.md` | Line-by-line engine audit with code citations |
| `research/reports/OBSERVER_DATA_CONTRACT.md` | Observer data contract (design only, BLOCKED) |
| `research/tables/SOURCE_AVAILABILITY.csv` | Source availability and integrity table |
| `research/tables/STAGE24_RECONCILIATION.csv` | Arithmetic reconciliation of the 10 Stage24 metrics |
| `research/tables/STAGE25_REPRODUCTION.csv` | Stage25 reference checks (partly BLOCKED) |
| `research/tables/STAGE26_REPRODUCTION.csv` | Stage26 reference checks (mostly BLOCKED) |
| `research/tables/SNAP_COVERAGE_CORRECTED.csv` | Corrected coverage: 88.94%, observer omissions 18 min |
| `research/tables/RECOVERY_OUTCOME_LEDGER.csv` | 5,079 rejected candidates with recovered observed outcomes |
| `research/tables/CORRECTIVE_VERDICTS.csv` | C01–C10 corrections |
| `research/SHA256SUMS.txt` | `sha256sum`-compatible manifest of all research artefacts |

Large per-run intermediates are stored gzipped to keep the repository light:
`research/tables/cross_run_setup_outcomes.csv.gz` (83,385 run-setup rows) and
`research/tables/cross_run_gate_decisions.csv.gz` (309,550 gate rows).

## Verdict: NO-GO (original Stage 27–31 pass)

No new divergence-engine filter, MQ5 research EA, or SET file is approved by the available evidence. Stage 24 remains frozen as reference. No backtest was run and no trading logic was changed.

## Main deliverables

- Persian comprehensive report: `research/reports/00_comprehensive_fa.md`
- Data audit report: `research/reports/01_data_audit_fa.md`
- Source audit report: `research/reports/02_source_audit_fa.md`
- Step-risk report: `research/reports/03_step_risk_fa.md`
- Tail-risk report: `research/reports/04_tail_risk_fa.md`
- Limitations report: `research/reports/05_limitations_fa.md`
- Analytical Excel workbook: `research/excel/FAM_Stage27_31_Research.xlsx`
- Charts: `research/charts/`
- Reproducible CSV tables: `research/tables/`
- Full Python scripts: `research/scripts/`
- SHA256 manifest: `research/SHA256_MANIFEST.csv`

## Reproduction

From repository root:

```bash
bash research/scripts/run_all.sh
```

The script runs the offline, read-only analyses in order:

1. `01_data_audit.py`
2. `02_stage27_path_reconstruction.py`
3. `03_stage27_mtf_inventory.py`
4. `04_stage28_family_analysis.py`
5. `05_stage29_modeling.py`
6. `06_stage30_margin_tailrisk.py`
7. `07_stage31_deliverables.py`
8. `08_snap_coverage_corrected.py`
9. `09_recovery_outcome_ledger.py`
10. `10_rejected_pool_subset.py`
11. `11_source_availability_and_reconciliation.py`
12. `12_divergence_geometry_and_manifest.py`

Required Python packages: `pandas`, `numpy`, `scipy`, `scikit-learn`, `matplotlib`, `openpyxl`.

## Important access limitations

- Google Drive Stage 24 required sign-in and was not inspected.
- ChatGPT Library packages were unavailable and were not inspected.
- MetaEditor/MT5 was unavailable; no compilation or OFF-parity claim is made.
- Stage 21/22/24/25/26 packages were unavailable; those steps are BLOCKED, not failed.
- The user-stated Stage 21 baseline (7,637 main + 6,397 recovery) could not be reproduced beyond the 7,637 main candidates.
- The user-stated Stage 24 baseline (2,023 trades, 5 stops, $5,778.45) was not independently reproduced from accessible local archives.
