# FAM Stage 27–31 Research Deliverables

## Verdict: NO-GO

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

Required Python packages: `pandas`, `numpy`, `scipy`, `scikit-learn`, `matplotlib`, `openpyxl`.

## Important access limitations

- Google Drive Stage 24 required sign-in and was not inspected.
- ChatGPT Library packages were unavailable and were not inspected.
- MetaEditor/MT5 was unavailable; no compilation or OFF-parity claim is made.
- Stage 21 14,034-row recovery table was unavailable.
- The user-stated Stage 24 baseline (2,023 trades, 5 stops, $5,778.45) was not independently reproduced from accessible local archives.
