# Stage 36.1 — Genuine MT5 v1.3 January pilot validation

Reference: 22326a89707cc77498973a1d858f2148b9ce8bdb; exact committed verify_historical_export_v1_3.py and check_stage18_pilot.py; candidate table research/tables/stage28_stage18_candidates_enriched.csv (8056 rows).
Input (user-uploaded, not republished): FAM_HIST_EXPORT_V13_PILOT.rar SHA256 ffdd8468a7d6967fc6bc48d9ffd3e14e8e7f41806ff8032ec618f123964dea39. libarchive RAR5 read/extract successful (6 regular files). Source CSV SHA256 4055b764253f9f23b3c6d6ade36cf3c21c3648b2cda582e1be8f7b5bf3c01c9c.
Exporter v1.3.0, XAUUSD custom, build 6410, display digits 2, precision 12, terminal maxbars 100000000. 30024 rows (2014-01-01 23:00 to 2014-01-31 21:59), 1439 preceding 2014-01-03, 28585 in reference interval. COMPLETE, probe PASS, one OK block, zero duplicates/nonmonotonic/invalid OHLC; 55 gaps classified heuristically (4 weekend, 51 unknown). No assumption that gaps are actual lost bars.
Verifier exit 0 PASS. Independently compared recursive calculations to CSV at tolerance 1e-6:
- RSI 30010 valid, 14 unavailable for seed, max diff 4.999946341399664e-7, 0 mismatch.
- ATR14 30011 valid, 13 unavailable, max diff 4.999910513392436e-7, 0 mismatch.
- ATR step 30011 valid, 13 unavailable, same max diff as ATR14, 0 mismatch.
- ATR4 30021 valid, 3 unavailable, max diff 4.999999876353911e-7, 0 mismatch.
- 120053 valid field comparisons total, 0 mismatch.
- 29596 of 30024 bars have at least one OHLC component not on 0.01 grid (tolerance 1e-8).
Stage18 pilot checker exit 0 PASS: 45 candidate rows (41 Rank1, 4 rivals), 135 price matches, 135 RSI matches, max price difference 0.0, max RSI difference 4.992009934312591e-7, no missing pivots.
Gate: GO for full v1.3 extraction only. Same script, InpSymbol=XAUUSD, InpFrom=2014.01.01 00:00, InpTo=2026.08.21 23:59, InpWarmupBars=0, InpBacktestEnd=2026.08.21 00:00, InpReferenceBars=4131559, new InpOutDir=FAM_HIST_EXPORT_V13_FULL. Expected 4132998 total and 4131559 reference rows. Retain pilot and RUN2. No EA backtest or source modifications. Full reconstruction of signal generation and alternative candidate selection remains pending. Matching recorded pivots is not full source series parity. The exporter metadata compile/runtime NOT_TESTED refers to research environment, not the received real output.
