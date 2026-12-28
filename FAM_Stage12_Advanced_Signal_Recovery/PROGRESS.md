# Stage 12 Progress Tracker (`FAM_Stage12_Advanced_Signal_Recovery`)

- **Branch:** `arena/53546dc1-fam`
- **Base commit (data pin):** `4886498ca31110bdab59976b5afdb5316663d692`
- **Stage 11 reference commit:** `edfb1e2dfe9ccc13b1231146110fd2990651b4da`
- **Last updated:** Stage 12.1 completed

## Completed Tasks (Stage 12.1)
- [x] Verify SHA-256, CRC32, and byte sizes for all 19 archive parts across the 8 Stage 11 runs (`S11_D6!` used for D6) -> `results/01_archive_integrity.csv`
- [x] Join split zip archives into `/tmp/fam_s12_work/` (kept outside Git) without redownloading
- [x] Verify `inp_p5_filter_mode`, `inp_p5_run_tag`, SignalGate row counts (7,637 each), and StopScreenshots counts -> `results/02_backtest_environment_and_set_audit.csv`
- [x] Reconstruct and independently reproduce exact metrics for all 8 Stage 11 backtests -> `results/03_eight_backtests_master_metrics.csv`
- [x] Build unified 7,637-signal matrix across all 8 runs -> `results/04_unified_7637_signal_matrix.csv`
- [x] Build unique observed trade ledger (2,825 unique SignalIDs) without double-counting -> `results/05_unique_observed_trade_ledger.csv`
- [x] Document cross-run outcome discrepancies (2 minor TP/S1 rounding differences: SignalID 1340, 2384) -> `results/06_cross_run_outcome_discrepancies.csv`
- [x] Build unique stop ledger (37 unique stops) joined to StopScreenshots & R36 -> `results/07_unique_stop_ledger.csv`
- [x] Build R36 risk ledger (84 rows across 8 runs) -> `results/08_r36_risk_ledger.csv`
- [x] Write Persian report `REPORT_STAGE12_1_DATA_RECONSTRUCTION_FA.md`
- [x] Generate `SHA256_MANIFEST.csv`

## Pending Tasks
- [ ] Stage 12.2 (awaiting user instruction)
