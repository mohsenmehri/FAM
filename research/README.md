# FAM Stage 27–31 Research Deliverables

## Stage 32 — statistical reconciliation + execution forensics

- With no package bytes available at the time, the ten Stage-24 reference metrics were tested as
  statistical hypotheses against the independent local reference run. The one flag raised
  (**profitable share 97.635% vs 99.415%, p=5e-6**) was later **withdrawn in Stage 33 as a definition
  error** — see below. See `research/tables/STATISTICAL_RECONCILIATION_STAGE24.csv`.
- 378 approved-but-not-executed signals quantified: 192 have recovered observed outcomes, all TP,
  0 STOP, **+$607.66 forgone (13.4% of realised net)**. This is an execution gap, not a signal-quality gap.
  See `research/tables/STAGE32_EXECUTION_FORENSICS*.csv`.
- The gross profit / gross loss figures quoted here (`$7,542.86 / $1,764.41`) were **wrong** and are
  superseded by Stage 33: the correct values are **$7,740.35 / $1,810.49**.

## Stage 33 — the four packages received, verified and reproduced

- **Transport.** Google Drive is public but unreachable from this sandbox (every `*.google.com` /
  `*.dropbox.com` host is reset at TLS ClientHello while `github.com` and `pypi.org` return `200`).
  The same four archives are committed on `main` at `Div/stage26`, which *is* reachable: all four were
  downloaded through `api.github.com` raw media and match the API byte counts exactly (13,403,887 B).
- **Integrity.** SHA256 + CRC32 recorded for all four archives; **92/92 members** pass CRC32 against
  the central directory; `zipfile.testzip()` clean on all four; the internal `SHA256_MANIFEST.csv` of
  the three packages that ship one verifies 79/79 files. Tables: `PACKAGE_HASH_VERIFICATION.csv`,
  `PACKAGE_MEMBER_INVENTORY.csv`, `PACKAGE_MANIFEST_VERIFICATION.csv`.
- **Stage 24 reproduced, not estimated.** Eight of ten reference metrics recomputed from the package's
  own `annual.csv` and ledger: opened 2073, completed 2072, wins 2023, stops 5, Step4+ 190, Step5 56,
  completed profit $5,929.86, PF 4.2753 — all **EXACT**. `Net $5,778.45` and `Equity DD $661.24` come
  only from the broker report block and stay `REPORTED_ONLY`. Set identity verified: 2,103 − 33 + 3 =
  2,073 with +$434.51 / +$6.69.
- **GP/GL corrected to $7,740.35 / $1,810.49** by three independent paths (PF identity on realised,
  sum of 13 annual reconstructions, ledger decomposition). `GL = 1,810.49` is exactly the 5 stops
  ($1,504.35) plus the 44 losing "TP" exits ($306.14).
- **New finding: 44 of 2,091 TP exits (2.104%) lost money**, total −$306.14, mean −$6.96, min −$40.73,
  29 of 44 at Step 4–5 — the ladder's average entry ends up worse than the fixed TP. Logged as a
  research question only; no change to TP, lots, steps or exits.
- **Stage 25 5/5 and Stage 26 5/5 targets reproduced exactly** from the package CSVs (14,034 / 3,388 /
  57,102 / 95 / 468 and 3,361 / 6,592 / 26 / 510,048 / 0). The 468 variants decompose as
  48 + 174 + 150 + 96.
- **Stage 32's only INCONSISTENT flag is withdrawn:** `wins` means `Profit > 0`, not `FinalEvent == TP`;
  like-for-like 1,834/1,881 = 97.5013% vs 2,023/2,072 = 97.6351%, `z = 0.2729`, `p = 0.7849`.
- **Raw archives still BLOCKED**, now against exact targets: the packages publish SHA256 for their
  input `Files.z01…z03 + Files.zip` (two distinct sets). All 45 first parts (`*.z01`) of the repo's
  split groups were hashed and none match, and no group has the published size pattern, so the raw
  archive is genuinely absent. See `RAW_ARCHIVE_HASH_CHAIN.csv`.
- Full report: `research/reports/STAGE33_PACKAGE_REPRODUCTION_FA.md`; verdicts `STAGE33_VERDICTS.csv`.

## Stage 34 — integrated divergence & ladder-risk forensics

- **Profit decomposition reproduced a fourth time:** GP **$7,740.35** and GL **$1,810.49** come
  straight out of the completed-setup ledger (2,072 setups). Reconciliation:
  7,719.07 (2,019 profitable TP) + 21.28 (4 EMA) = GP; 1,504.35 (5 stops) + 306.14 (44 negative TP)
  = GL; 5,929.86 realised + (−151.41) floating of the one open setup = 5,778.45 balance.
  Commission / swap / fee / true TP price / equity curve stay **BLOCKED** (no Deals table).
- **Identity repaired:** joining on time + direction + profit + event matches **2,070 / 2,073 =
  99.855%** of Stage-24 setups. The "542 mismatches / 28.8% untraceable" figure from Stage 32 was a
  join-key artefact, not a data defect.
- **The 44 negative-net TP exits are explained and the leading hypothesis is refuted.** The weighted
  average entry does **not** worsen: 44/44 are equal-or-better. None of the 44 exits at the reference
  TP (0/44 reach 0.95 D). They are ladder-rescued deep adverse excursions — median MAE_D 8.91 vs 1.55
  for winners, MFE_D 0.043 vs 0.700 — and 29/44 close within 0.50 USD/oz of basket breakeven, so entry
  cost alone can flip them negative. Swap is not the cause (−104.67 against −306.14). Loss scales
  monotonically with depth: S1 −3.31 → S5 −172.46.
- **Deep-step audit covers all 190 setups** (134 step-4 + 56 step-5; 34 losses worth −1,362.41), split
  into four overlapping risk categories: initial geometry 54.21%, post-entry structure flip 37.89%,
  adverse continuation 40.53%, stop pressure 2.63%; 20% single-factor, 45% two-or-three factors.
  Only the first is pre-entry; the rest are labelled post-entry diagnostics.
- **Divergence engine:** 99.99% regular vs 0.00% hidden, confirmation delay median 2 min,
  zero look-ahead violations in 7,637 candidates. Executed vs rejected differ in gap23 (13 vs 16),
  RSI prominence (6.98 vs 8.76) and trend-line distance (0.10 vs 0.26 ATR). Mid/Major cannot be
  evaluated — the shipped engine enables MINOR=3 only.
- **Indicators:** 4 of 42 pre-entry tests survive BH — H4 ATR bps (q=0.0004), M30 ADX (q=0.0020),
  M1 ATR bps and M1 EMA200 agreement (q=0.0171). Bollinger, MACD, CCI and Stochastic are recorded in
  no package → **BLOCKED**. Post-entry RSI change is the strongest separator (q≈2e−127) and is
  explicitly *not* offered as a filter.
- **Validation:** walk-forward gains from M30 ADX are modest and unstable; thresholds are stable
  (0.106–0.120); loss clustering by month is not significant (p=0.26); the 5-stop rate carries a
  95% Jeffreys interval of 0.0921%–0.5279%.
- **Targets:** 2 of 4 met — 2,023 profitable and 5 stops pass, Step4+ 9.1699% (<8%) and Step5
  2.7027% (<2%) fail.
- Report: `reports/STAGE34_FINAL_REPORT_FA.md`; workbook `excel/STAGE34_COMPLETE_FORENSICS.xlsx`
  (17 sheets); verdicts `STAGE34_VERDICTS.csv` (22 rows); blocked-data shopping list
  `REQUIRED_RAW_ARCHIVES_SHA256.csv`.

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
15. `15_package_reproduction.py`
16. `16_stage34_forensics.py`
17. `17_stage34_divergence_indicators.py`
18. `18_stage34_verdicts_and_workbook.py`

Required Python packages: `pandas`, `numpy`, `scipy`, `scikit-learn`, `matplotlib`, `openpyxl`.

## Important access limitations

- Google Drive Stage 24 required sign-in and was not inspected.
- ChatGPT Library packages were unavailable and were not inspected.
- MetaEditor/MT5 was unavailable; no compilation or OFF-parity claim is made.
- Stage 21/22/24/25/26 packages were unavailable; those steps are BLOCKED, not failed.
- The user-stated Stage 21 baseline (7,637 main + 6,397 recovery) could not be reproduced beyond the 7,637 main candidates.
- The user-stated Stage 24 baseline (2,023 trades, 5 stops, $5,778.45) was not independently reproduced from accessible local archives.
