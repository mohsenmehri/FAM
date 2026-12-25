# Phase 5.4 MT5 execution handoff — required external run

This phase cannot be executed by GitHub repository access alone. It requires the MT5 Strategy Tester, exact tick corpus, tester settings and a terminal capable of compiling/running the three isolated builds. Do not claim execution until raw terminal reports, journals, logs and hashes are returned.

## Immediate external action

Use Dot/MT5 environment to:
1. Locate and hash the exact Phase 5.1 T01 source, SET, tick corpus and tester configuration.
2. Produce three isolated research copies (T01, H5a, H4a). Keep all originals untouched.
3. Implement H5a/H4a as pre-OrderSend entry gates only; add complete raw-signal and rejection logging as specified in `PHASE_5_4_EXECUTION_PROTOCOL_FA.md`.
4. Compile and run the three full historical tests using identical settings and data.
5. Return the three source copies, SETs, EX5/compiler logs, tester HTML/XML reports, journals, per-signal CSV, per-trade CSV, monthly equity series, margin/step telemetry, and SHA-256 manifest.
6. Do not run or tune on the untouched forward window. Preserve it for the pre-registered evaluation after the minimum duration/sample is reached.

## Required run IDs

- `P54_T01_CONTROL_<datahash8>_<confighash8>`
- `P54_H5A_DI_LE5_<datahash8>_<confighash8>`
- `P54_H4A_CONDGANN_<datahash8>_<confighash8>`

## Stop conditions

Stop and report BLOCKED if source/SET provenance is ambiguous, tick coverage differs, tester settings differ, raw signals are not fully logged, candidate gate is evaluated after order submission, or any unrelated trade-management code changed.
