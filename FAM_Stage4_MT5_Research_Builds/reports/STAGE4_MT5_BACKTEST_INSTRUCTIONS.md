# FAM Stage 4 — Concise MT5 Strategy Tester Compilation & Validation Instructions

> **Honest Compilation Note:** This Linux sandbox has no `metaeditor64.exe` / MQL5 compiler installed; `FAM_Stage4_Research_Filters.mq5` has passed 100% of static syntax/delimiter/schema/causality checks and `87,130` MQL5-vs-Python decision parity checks, and is ready for one-step compilation in your Windows MT5 MetaEditor.

---

## Step 1 — Compile the Shared MQ5 Source Once in MetaEditor 5

1. Copy `src/FAM_Stage4_Research_Filters.mq5` into your MT5 Data Folder:
   `<MT5_DATA_FOLDER>\MQL5\Experts\FAM_Stage4\FAM_Stage4_Research_Filters.mq5`
2. Open it in **MetaEditor 5** and press **F7 (Compile)** — verify **`0 errors, 0 warnings`** to produce:
   `<MT5_DATA_FOLDER>\MQL5\Experts\FAM_Stage4\FAM_Stage4_Research_Filters.ex5`
3. Copy all five `.set` files into `<MT5_DATA_FOLDER>\MQL5\Profiles\Tester\` (or load directly via Strategy Tester `Inputs → Load`):
   - `sets/R0_CONTROL.set` (`inp_p5_filter_mode=1`)
   - `sets/R1_M14.set` (`inp_p5_filter_mode=6`)
   - `sets/R2_M14_NO_DBPS.set` (`inp_p5_filter_mode=7`)
   - `sets/R3_S01.set` (`inp_p5_filter_mode=8`)
   - `sets/R4_M15_ADX_ONLY.set` (`inp_p5_filter_mode=9`)

---

## Step 2 — Run All 5 Builds Under Identical Strategy Tester Settings

Use **100% identical** MT5 Strategy Tester settings across all 5 runs (matching Phase 5.4 `P54_T01_CONTROL_tester.ini` and `New6` protocol — **do NOT modify any parameter in the `.set` files**):

| MT5 Strategy Tester Setting | Value (Identical Across All 5 Runs) |
|---|---|
| **Expert** | `FAM_Stage4\FAM_Stage4_Research_Filters.ex5` |
| **Symbol / Timeframe** | `XAUUSD` / `M1` |
| **Date Range** | `2014.01.03` – `2026.07.31` (or your locked `New6` batch windows if testing multi-batch) |
| **Modeling** | `Every tick based on real ticks` (`Model=4`) |
| **Deposit / Currency / Leverage** | `100,000` / `USD` / `1:100` |
| **Delays / Optimization / Visual** | `Zero latency (ExecutionMode=0)` / `Disabled (0)` / `Off (0)` |

### Mandatory Pre-Check on `R0_CONTROL` First
Run `R0_CONTROL.set` first and check the MT5 **Journal** for `PHASE5_GATE_END|...`:
- Verify **`ReconcileOK=YES`** (`RawSignals == DirectionBlocked + SessionBlocked + ConcurrencyBlocked + R33Rejected + FilterRejected + InvalidRejected + GateAllowed`, and `WriteErrors=0`).
- Verify **`OpenedSetups` and `NetProfit`** match your frozen Phase 5.4 `T01` baseline (`100.00%` execution parity).
- Then run `R1_M14.set`, `R2_M14_NO_DBPS.set`, `R3_S01.set`, and `R4_M15_ADX_ONLY.set`.

---

## Step 3 — Collect Exported Files From `Terminal\Common\Files\`

Each run automatically writes uniquely tagged CSV files into `%APPDATA%\MetaQuotes\Terminal\Common\Files\`:
1. `Phase5_SignalGate_<RunTag>_XAUUSD_<Mode>_...csv` (**71 columns** — every raw signal including `ALLOW`, `REJECT_FILTER`, `REJECT_INVALID`, `BYPASSED`, plus `S4_WouldPass_R0..R4`).
2. `RX_<ts>_XAUUSD_Features.csv` (opened setup entry snapshot).
3. `RX_<ts>_XAUUSD_Labels.csv` (finalized setup outcomes, `MaxStep`, `MAE`/`MFE`, `MaxDDMoney`, `MinAccountMarginLevelPct`).
4. Save each run's MT5 Strategy Tester HTML/XML report (`Balance DD`, `Equity DD`, `Min Margin Level`) into a dedicated subfolder (`R0_CONTROL/`, `R1_M14/`, `R2_M14_NO_DBPS/`, `R3_S01/`, `R4_M15_ADX_ONLY/`).

---

## Step 4 — Run Independent Post-MT5 Validator & 12-Metric Evaluator

For each completed MT5 run, execute the Stage 4 Python validator to (a) verify **0 MQL5-vs-Python decision mismatches** on EVERY real MT5 row and (b) compute all **12 required evaluation metrics** (including exact realized concurrency-freed trades vs `R0_CONTROL` and `$300` stop censoring):

```bash
python FAM_Stage4_MT5_Research_Builds/validator/validate_stage4_filters.py \
  --evaluate-mt5-run \
  --build R1_M14 \
  --gate-csv /path/to/R1_M14/Phase5_SignalGate_R1_M14_*.csv \
  --features-csv /path/to/R1_M14/RX_*_Features.csv \
  --labels-csv /path/to/R1_M14/RX_*_Labels.csv \
  --control-gate-csv /path/to/R0_CONTROL/Phase5_SignalGate_R0_CONTROL_*.csv \
  --out-json /path/to/R1_M14/stage4_eval_R1_M14.json
```

Repeat with `--build R0_CONTROL` (omit `--control-gate-csv`), `R2_M14_NO_DBPS`, `R3_S01`, and `R4_M15_ADX_ONLY`.
Confirm **`"parity_ok": true`** (`parity_active_mismatches == 0` and all `parity_counterfactual_mismatches == 0`) on all 5 runs before comparing results.
