# FAM Stage 27–31 Research Deliverables

## Stage 32 — statistical reconciliation + execution forensics

- The four 2026 packages (Stage 24 CoreRisk/Final, Stage 25, Stage 26) are now **listed** in the
  Drive folder (public sharing fixed on 2027-01-01; ids and sizes in
  `research/tables/PACKAGE_SOURCE_INVENTORY.csv`) but the bytes cannot be transferred: this sandbox's
  egress allowlist rejects every `*.google.com` and `*.dropbox.com` host at TLS ClientHello
  (`000 / SSL_ERROR_SYSCALL`, while `github.com` and `pypi.org` return `200`), and `fetch_page`
  returns HTTP 500 for a ZIP download URL. `research/scripts/14_verify_packages.py` is ready and
  reports all four as `NOT_RECEIVED`. See `research/reports/ACCESS_REQUEST_FA.md`.
- Without raw files, the ten Stage-24 reference metrics were tested as statistical hypotheses against
  the independent local reference run: 5 CONSISTENT, 1 CONSISTENT-if-open-setup, 1 **INCONSISTENT**
  (profitable share 2023/2072 vs 1870/1881, p=5e-6), 1 BLOCKED. See
  `research/tables/STATISTICAL_RECONCILIATION_STAGE24.csv`.
- 378 approved-but-not-executed signals quantified: 192 have recovered observed outcomes, all TP,
  0 STOP, **+$607.66 forgone (13.4% of realised net)**. This is an execution gap, not a signal-quality gap.
  See `research/tables/STAGE32_EXECUTION_FORENSICS*.csv`.
- Arithmetic correction carried in this round: the derived gross profit / gross loss of Stage 24 are
  **$7,542.86 / $1,764.41** (so the 44 small non-profitable completions absorb ~$113.00 total, ~$2.57
  each). The values `$7,540.86 / $1,762.41 / $111.00` in an earlier version of
  `FINAL_CORRECTIVE_REPORT_FA.md` were a transcription slip and `$7,550.31 / $1,771.86` quoted in chat
  was never reproducible; both are withdrawn. `7542.86/1764.41 = 4.2749` rounds to the stated PF 4.275.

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
13. `13_stage32_reconciliation_and_execution.py`
14. `14_verify_packages.py`

Required Python packages: `pandas`, `numpy`, `scipy`, `scikit-learn`, `matplotlib`, `openpyxl`.

## Important access limitations

- Google Drive Stage 24 required sign-in and was not inspected.
- ChatGPT Library packages were unavailable and were not inspected.
- MetaEditor/MT5 was unavailable; no compilation or OFF-parity claim is made.
- Stage 21/22/24/25/26 packages were unavailable; those steps are BLOCKED, not failed.
- The user-stated Stage 21 baseline (7,637 main + 6,397 recovery) could not be reproduced beyond the 7,637 main candidates.
- The user-stated Stage 24 baseline (2,023 trades, 5 stops, $5,778.45) was not independently reproduced from accessible local archives.
