# FAM Stage 4 — Historical Expected Results Table (`New6` Static Reference) & 12-Metric MT5 Evaluation Specification

> **Critical Methodological Distinction:** The figures below are **static historical reference expectations** computed by applying the frozen Stage 4 filter definitions (ZERO re-optimization) to the frozen `New6` Phase 5.4 `T01` dataset (`2014.01.03–2026.07.31`, `7,637` raw signals, `2,152` opened setups, `2,151` completed setups). Real MT5 Strategy Tester runs for `R1..R4` **will differ dynamically** due to:
> 1. **Concurrency-freed trades** (signals previously `BYPASSED` when a rejected parent setup held the same-direction slot become eligible to open dynamically in MT5).
> 2. **Early Jan 2014 warmup resolution** (`B1_S0001..S0003` where direct `CopyBuffer` uses `>20` M30 bars instead of `RX_Features`'s `MIN_BUFFER_DEPTH=100`).
> 3. **Exact tick-level Equity DD & Margin Level** measured continuously on M1 real/OHLC ticks rather than setup-level snapshots.

Machine-readable source CSVs:
- `results/historical_expected_results_summary.csv`
- `results/historical_expected_results_yearly.csv`
- `results/historical_expected_step_transitions.csv`
- `results/parity_validation_report.csv`

---

## 1. Master Expected Results Comparison (`R0` – `R4`) Across Metrics 1–9, 11, 12

| Metric | `R0_CONTROL` (`T01`) | `R1_M14` (`T01+M15+M30+Dbps`) | `R2_M14_NO_DBPS` (`T01+M15+M30`) | `R3_S01` (`T01+M15+Dbps`) | `R4_M15_ADX_ONLY` (`T01+M15`) |
|---|---:|---:|---:|---:|---:|
| **Filter Mode ID (`.set`)** | `1` | `6` | `7` | `8` | `9` |
| **1. Raw Signals (Total in `New6`)** | `7,637` | `7,637` | `7,637` | `7,637` | `7,637` |
| **1b. Completed Setups (Static Ref)** | `2,151` | `1,069` (`49.7%`) | `1,105` (`51.4%`) | `1,439` (`66.9%`) | `1,487` (`69.1%`) |
| **2. Preserved Winning Trades (`% of R0`)** | `2,126` (`100.0%`) | `1,066` (`50.1%`) | `1,100` (`51.7%`) | `1,432` (`67.4%`) | `1,478` (`69.5%`) |
| **3. Stop Count & Stop Rate** | **`25` (`1.16%`)** | **`3` (`0.28%`)** | **`5` (`0.45%`)** | **`7` (`0.49%`)** | **`9` (`0.61%`)** |
| **3b. Stop Rate Wilson 95% CI** | `[0.79%, 1.71%]` | `[0.10%, 0.82%]` | `[0.19%, 1.05%]` | `[0.24%, 1.00%]` | `[0.32%, 1.15%]` |
| **3c. BUY / SELL Stops** | `10` / `15` | `0` / `3` | `1` / `4` | `3` / `4` | `4` / `5` |
| **4. Step3+ Count (`Rate`)** | `573` (`26.64%`) | `278` (`26.01%`) | `285` (`25.79%`) | `369` (`25.64%`) | `377` (`25.35%`) |
| **4b. Step4+ Count (`Rate`)** | `210` (`9.76%`) | `101` (`9.45%`) | `103` (`9.32%`) | `137` (`9.52%`) | `139` (`9.35%`) |
| **4c. Step5 Count (`Rate`)** | `69` (`3.21%`) | `24` (`2.25%`) | `24` (`2.17%`) | `42` (`2.92%`) | `42` (`2.82%`) |
| **6. Median / P95 `MAE / D`** | `1.67 D` / `8.54 D` | `1.64 D` / `7.94 D` | `1.63 D` / `7.83 D` | `1.62 D` / `8.40 D` | `1.61 D` / `8.34 D` |
| **6b. Median / Mean `MFE / D`** | `0.76 D` / `1.04 D` | `0.69 D` / `0.94 D` | `0.70 D` / `0.94 D` | `0.66 D` / `0.95 D` | `0.67 D` / `0.95 D` |
| **7. Min Margin Level (`RX_Labels`)** | `90,725%` | `98,112%` | `98,112%` | `98,112%` | `98,112%` |
| **8. Max Balance DD (`$`)** | `$1,082.72` | `$345.26` | `$469.67` | `$458.17` | `$675.44` |
| **8b. Single-Seq Est. Max Equity DD (`$`)** | `$1,131.77` | `$465.72` | `$671.52` | `$535.21` | `$789.05` |
| **9. Net Profit (`$`)** | **`+$1,446.87`** | **`+$2,907.44`** | **`+$2,910.38`** | **`+$2,597.49`** | **`+$2,878.73`** |
| **9b. Profit Factor** | **`1.18`** | **`3.77`** | **`2.76`** | **`2.11`** | **`1.98`** |
| **11. `BYPASSED` Passing Rule (Static Upper Bound†)** | `52` (of `265` Bypassed) | `<= 17` *(pre-M30)* | `<= 20` *(pre-M30)* | `17` | `20` |
| **12. Stops Censored Before Step5 (`S3+S4 / Total`)** | `8 / 25` (`32.0%`) | `1 / 3` (`33.3%`) | `3 / 5` (`60.0%`) | `1 / 7` (`14.3%`) | `3 / 9` (`33.3%`) |

> †Note on Metric 11 (Concurrency-Freed Trades): In `New6` (`R0_CONTROL`), `265` signals were `BYPASSED` (`SAME_DIRECTION_SETUP_ACTIVE`), of which `52` passed `T01` (`WouldAllowIfSlotFree=1`), `20` passed `R4`, and `17` passed `R3`. Because frozen Phase 5.4 did not log `M30_ADXSlope5` on `BYPASSED` rows, `17` and `20` are exact pre-M30 upper bounds for `R1` and `R2`. Our Stage 4 71-column CSV logs `S4_M30_ADXSlope5` and `S4_WouldPass_R0..R4` for **100% of raw signals**, and `--evaluate-mt5-run --control-gate-csv` will measure exact realized concurrency-freed trades in MT5.

---

## 2. Metric 5 — Step Transition Probabilities (`P(S2|S1)` through `P(Stop|S5)`)

| Build | `S1` | `P(S2\|S1)` | `P(S3\|S2)` | `P(S4\|S3)` | `P(S5\|S4)` | `P(Stop\|S4+)` | `P(Stop\|S5)` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `R0_CONTROL` | `2,151` | `57.79%` | `46.10%` | `36.65%` | `32.86%` | `10.00%` | `24.64%` |
| `R1_M14` | `1,069` | `57.44%` | `45.28%` | `36.33%` | **`23.76%`** | **`2.97%`** | **`8.33%`** |
| `R2_M14_NO_DBPS` | `1,105` | `57.29%` | `45.02%` | `36.14%` | **`23.30%`** | **`3.88%`** | **`8.33%`** |
| `R3_S01` | `1,439` | `56.57%` | `45.33%` | `37.13%` | `30.66%` | `5.11%` | `14.29%` |
| `R4_M15_ADX_ONLY` | `1,487` | `56.36%` | `44.99%` | `36.87%` | `30.22%` | `5.76%` | `14.29%` |

**Structural Mechanism Insight:** Notice that `P(S2|S1)`, `P(S3|S2)`, and `P(S4|S3)` remain nearly invariant (`~57%`, `~45%`, `~36%`) across all 5 builds, while `R1_M14` and `R2_M14_NO_DBPS` slash the tail-escalation probabilities **`P(S5|S4)` (`32.9% → 23.3–23.8%`)** and **`P(Stop|S5)` (`24.6% → 8.3%`)** by nearly **3×**! That confirms the filters selectively eliminate runaway counter-trend escalation rather than merely trimming shallow pullbacks.

---

## 3. Metric 10 — Year-by-Year Historical Reference (`2014–2026`, `Stops / Net Profit $`)

| Year | `R0_CONTROL` (Tr / St / Net$) | `R1_M14` (Tr / St / Net$) | `R2_M14_NO_DBPS` (Tr / St / Net$) | `R3_S01` (Tr / St / Net$) | `R4_M15_ADX_ONLY` (Tr / St / Net$) |
|---:|---|---|---|---|---|
| **2014** | `142` / `3` / `-$637.23` | `70` / `0` / `+$134.98` | `70` / `0` / `+$134.98` | `100` / `1` / `-$104.25` | `100` / `1` / `-$104.25` |
| **2015** | `134` / `0` / `+$261.28` | `69` / `0` / `+$81.77` | `71` / `0` / `+$106.38` | `92` / `0` / `+$111.45` | `96` / `0` / `+$146.66` |
| **2016** | `129` / `1` / `-$6.55` | `58` / `0` / `+$102.75` | `59` / `0` / `+$105.97` | `87` / `0` / `+$150.89` | `88` / `0` / `+$154.11` |
| **2017** | `141` / `1` / `-$99.81` | `83` / `0` / `+$97.23` | `83` / `0` / `+$97.23` | `106` / `0` / `+$110.60` | `106` / `0` / `+$110.60` |
| **2018** | `136` / `2` / `-$469.75` | `82` / `1` / `-$159.35` | `82` / `1` / `-$159.35` | `104` / `1` / `-$162.26` | `104` / `1` / `-$162.26` |
| **2019** | `164` / `0` / `+$326.99` | `78` / `0` / `+$152.85` | `78` / `0` / `+$152.85` | `107` / `0` / `+$200.16` | `107` / `0` / `+$200.16` |
| **2020** | `178` / `1` / `+$465.95` | `86` / `0` / `+$269.66` | `93` / `0` / `+$320.90` | `108` / `1` / `+$24.82` | `116` / `1` / `+$126.48` |
| **2021** | `175` / `1` / `+$377.93` | `91` / `0` / `+$307.79` | `91` / `0` / `+$307.79` | `120` / `0` / `+$396.48` | `120` / `0` / `+$396.48` |
| **2022** | `196` / `0` / `+$647.47` | `98` / `0` / `+$305.21` | `100` / `0` / `+$338.49` | `131` / `0` / `+$382.17` | `135` / `0` / `+$423.54` |
| **2023** | `195` / `3` / `-$311.56` | `89` / `0` / `+$273.15` | `92` / `0` / `+$307.29` | `122` / `1` / `+$49.94` | `125` / `1` / `+$84.08` |
| **2024** | `230` / `2` / `+$359.99` | `114` / `0` / `+$486.62` | `119` / `0` / `+$541.67` | `163` / `0` / `+$607.22` | `170` / `0` / `+$667.45` |
| **2025** | `194` / `7` / `-$550.25` | `91` / `2` / `+$14.79` | `96` / `3` / `-$197.08` | `116` / `3` / `-$177.50` | `123` / `4` / `-$361.89` |
| **2026** | `137` / `4` / `+$1,082.41` | `60` / `0` / `+$839.99` | `71` / `1` / `+$853.26` | `83` / `0` / `+$1,007.77` | `97` / `1` / `+$1,197.57` |

---

## 4. Metric 12 — `$300` Research Stop Censoring Effect (Critical Interpretation Warning)

In the frozen Phase 5.4 research build, the fixed `$300` dollar stop cap is **unchanged** (`$300` cap on fixed lot sizing regardless of XAUUSD nominal price). When Gold rises from `~$1,250` (2014) to `~$3,500–$4,500` (2025–2026), nominal step distance `D` expands from `~$1` to `~$10–$25`:
- **`8` of `25` stops (`32.0%`) in `R0_CONTROL` were directly CENSORED by the `$300` cap before reaching Step 5:**
  - `4` stops terminated at **Step 3** (`D = $13.08–$24.53`, `D_bps = 26.5–47.5 bps`, `MAE_in_D = 3.87–5.66 D`) — censored BEFORE Step 4 (`6 D`) could ever fill!
  - `4` stops terminated at **Step 4** (`D = $4.14–$9.16`, `D_bps = 13.0–29.6 bps`, `MAE_in_D = 6.78–10.74 D`) — censored BEFORE Step 5 (`11 D`) could ever fill!
- Because all 4 Step-3 censored stops had `D_bps > 22`, **`R1_M14` and `R3_S01` eliminate 100% (`4/4`) of Step-3 `$300`-censored stops**, whereas **`R2_M14_NO_DBPS`** isolates the pure Gold-price-invariant trend-acceleration edge (`M15_ADX_Ag <= 30 + M30_ADXSlope5 <= 0.50`) without relying on the fixed `$300`-cap interaction!
- Therefore, when evaluating real MT5 Strategy Tester runs, **`R1_M14` vs. `R2_M14_NO_DBPS`** MUST be compared side-by-side on both unadjusted metrics AND `$300`-censoring diagnostics (`Stops_At_Step3_CensoredPreS4`, `Stops_At_Step4_CensoredPreS5`, `MAE_in_D` quantiles).
