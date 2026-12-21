# Phase 2.3.3 — Audit Workbook V2.1 Forensic Discrepancy & Verification Report

**Baseline Audited**: `reports/FAM_2.3.3_2014-2025/FAM_Audit_V2.xlsx` (commit `3eaf041`, preserved untouched)  
**Corrected Deliverable**: `reports/FAM_2.3.3_2014-2025/FAM_Audit_V2_1.xlsx` (`34` sheets, `64,201` live Excel formulas, `0` formula evaluation errors, `0` integer-cent violations)  
**Raw Archive & Expert Advisor**: Untouched (`origin/main @ 316d0ac06399011216a893c2e2973144bb134bc5`, `deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5`)  
**Run ID**: `20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1` (XAUUSD M1 Real Ticks, 2014–2025, `5,742` executed setups / `5,741` finalized / `#5742` Stop-Out)

---

## 1. Executive Summary — Disposition of All 11 Independent Audit Findings

| Priority | # | Finding / Requirement | Status in V2.1 | Forensic Result / Evidence |
|---|---|---|---|---|
| **P0** | **1** | Per-position `LotNights` using each leg's actual `OpenTime` (`DS-06`/`DS-07`) vs setup `CloseTime` | **FIXED & VERIFIED** | New Sheet 29 `جزئیات پله‌های ۱۰۱ هزینه` (`381` individual legs) computes per-leg calendar nights & `LotNights` via live Excel `DATE()`/`ROUND()` formulas; `0` mismatches between `DS-06` and `DS-07`. |
| **P0** | **2** | Add Setup `#4153` as a Regression Test (`0.04` true vs `0.60` V2) | **FIXED & VERIFIED** | Covered in Sheet 29 (`381` legs), Sheet 30 Section 3 (`B125 = 0.04` vs `0.60`), and automated `unittest` regression suite (`tests/test_audit_v2_1_regression.py`). |
| **P0** | **3** | Independently reproduce `44/101` setup discrepancies & total `11.99` vs `16.81` `LotNights` | **REPRODUCED 100%** | Independent audit reproduced **exact `44 / 101` discrepant setups**, true total **`11.99`** vs V2 **`16.81`**, delta **`-4.82`** lot-nights (`+40.20%` V2 overstatement). Full 44-setup table in Section 2. |
| **P0** | **4** | Remove premature rounding of Weighted Average Entry; compute `GrossPricePnL` directly by summing per-position price PnL with exact `Decimal` | **FIXED & VERIFIED** | Direct per-leg exact `Decimal` sum = **`+$155.19`** (`155.1900` unrounded = `155.19` rounded; every single leg is an exact integer cent because `lot_i × 100 ∈ {1,2,3,4,5}` and CSV prices have 2 decimals). Sheet 30 `O19:O119` now sums Sheet 29 per-leg `M2:M382` via live `SUMIF`. |
| **P0** | **5** | Root-cause discrepancy among `155.21` (V2 README), `155.31` (V2 Excel formula), and `155.19` (direct per-leg) | **ROOT-CAUSED 100%** | Complete bit-exact explanation across all **19** affected 5-step (`0.15`-lot) setups: `12` setups truncated down (`...333`) created `+0.005` bias (`+$0.12` in Excel `ROUND_HALF_UP` -> `155.31`); Python `round(float, 2)` (`ROUND_HALF_EVEN` + IEEE-754) shifted `10` half-cent rows down by `-$0.01` vs Excel (`155.31 - 0.10 = 155.21`). Full 19-setup proof in Section 4. |
| **P0** | **6** | Keep `Swap`, `Commission`, and other unproven costs explicitly `UNKNOWN` | **ENFORCED 100%** | Explicitly set to `"UNKNOWN"` on all `101` setups (`S19:U120`), all `381` legs (`P2:Q383`), and summary tables. Furthermore, MT5 journal inspection (`20261221.log`) shows 3-decimal execution prices (`xx5`) vs 2-decimal CSV prices, proving why residual non-price differences cannot be blindly attributed to `Swap` or `Commission`. |
| **P1** | **7** | Recalculate all formulas with real Excel or LibreOffice engine & compare against Python; otherwise explicitly declare `UNVERIFIED` | **PYTHON OOXML PASS; REAL ENGINE = `UNVERIFIED`** | Neither Microsoft Excel nor LibreOffice Calc (`soffice`/`libreoffice`) nor Gnumeric (`ssconvert`) is installed in this sandbox. **Real Excel/LibreOffice recalculation status is explicitly declared `UNVERIFIED`**. In addition, our independent OOXML exact-Decimal (`ROUND_HALF_UP`) evaluator (`v2_1_formula_eval.py`) evaluated **`64,201 / 64,201`** V2.1 formulas (`0` errors) and **`26,543 / 26,543`** V2 formulas (`0` errors), reproducing V2's exact `155.31` / `-1095.65` Excel XML results. |
| **P1** | **8** | Dynamic Excel formula linkage across `تمام ستاپ‌ها`, `منحنی موجودی و افت سرمایه`, `تحلیل ریسک حساب`, and `داشبورد` | **FIXED & VERIFIED** | All `5,742` rows of `منحنی موجودی و افت سرمایه` now pull `CloseTime`, `Direction`, `MaxStep`, `FinalEvent`, and `FinalProfit` dynamically via `INDEX/MATCH` from `تمام ستاپ‌ها` (and `#5742` from `پایان اضطراری!G7`), feeding `تحلیل ریسک حساب` and `داشبورد` (`I5 = 'منحنی موجودی و افت سرمایه'!H5743`). Proven via live `+$100.00` mutation test (`$13.92 -> $113.92`). |
| **P1** | **9** | Verify exact integer-cent precision across all formulas & all monetary values | **VERIFIED (`0` VIOLATIONS)** | Audited **`31,481`** monetary cells and evaluated monetary formulas across all `17` monetary sheets: **`0`** integer-cent violations (`val × 100` is an exact integer for every single monetary value). |
| **P2** | **10** | Correct documentation: the `178` embedded workbook images are **JPEG** files (not PNG) | **FIXED & VERIFIED** | Verified all `178` `xl/media/image1.jpeg..image178.jpeg` files carry valid JPEG SOI/EOI markers (`FF D8 FF ... FF D9`, `178` unique SHA256 hashes), converted from the `178` raw archive PNG screenshots (`Screenshots/*.png`). Updated `README.md`, `راهنما`, `بازبینی تصاویر`, and this report. |
| **P2** | **11** | Test image Sort & Filter behavior if real Excel is available | **REAL EXCEL UI = `UNVERIFIED`; OOXML PASS** | Microsoft Excel desktop is not installed in this sandbox; therefore live Excel UI Sort/Filter testing is explicitly declared **`UNVERIFIED`**. Raw OOXML inspection verified `178 / 178` `<xdr:twoCellAnchor editAs="twoCell">` bounds strictly within `(col=0, row=1..178)` (`0` `oneCellAnchor`). |

---

## 2. P0 Findings 1 & 3 — Per-Position `LotNights` Discrepancy Analysis (`44 / 101` Setups)

### 2.1 Root Cause in V2
In `FAM_Audit_V2.xlsx` (`هزینه‌های واقعی` col `J`), V2 computed:
$$\text{LotNights}_{\text{V2}} = \left(\sum_{i=1}^{k} \text{lot}_i\right) \times \text{CalendarNights}(\text{OpenTime}_{\text{Step } 1},\, \text{CloseTime})$$
This formula erroneously charged **every later Martingale step (`Steps 2..5`)** with the full number of calendar nights that **Step 1** remained open, even when later steps were opened on a subsequent calendar day — or even on the exact exit day (`0` nights)!

### 2.2 V2.1 Per-Leg Formula (Zero Assumption, DS-06 & DS-07 Verified)
In `FAM_Audit_V2_1.xlsx`, Sheet 29 (`جزئیات پله‌های ۱۰۱ هزینه`) lists all **`381` individual positions** across the `101` losing non-stop setups (`100` BUY TP overnight + `#1277` BUY EMA overnight). Cross-checking `DS-06` (`PositionOpenDataset_XAUUSD.csv`) against `DS-07` (`StepPlacementResearch_XAUUSD.csv`) across `(SetupID, StepNo, PositionID, OpenTime, FillPrice, PositionRealizedProfit)` confirmed **`0` mismatches across all `381` legs**, and exact penny parity:
$$\sum_{s=1}^{101} \text{Labels.FinalProfit}_s = \sum_{i=1}^{381} \text{PositionRealizedProfit}_i = -\$940.34$$

Each leg `i` computes its own calendar nights and `LotNights` via live Excel formulas:
$$\text{LegNights}_i = \text{DATE}(\text{CloseDate}) - \text{DATE}(\text{OpenDate}_i), \qquad \text{LotNights}_{\text{V2.1}} = \sum_{i=1}^{k} \text{lot}_i \times \text{LegNights}_i$$

- **V2 Total `LotNights`**: **`16.81`**
- **V2.1 True Per-Leg Total `LotNights`**: **`11.99`** (`0` setups have `0.00` true `LotNights`)
- **Total Discrepancy**: **`-4.82`** lot-nights (V2 overstated overnight volume-exposure by **`+40.20%`**)
- **Discrepant Setups**: **`44 / 101`** (`43.56%` of all losing non-stop setups)
- **Impact on Weighted Implied Non-Price Cost per Lot-Night**:
  - V2 denominator (`-$1,095.65 / 16.81` or `-$1,095.55 / 16.81`): `-$65.18` / `-$65.17` per lot-night
  - V2.1 true denominator (`-$1,095.53 / 11.99`): **`-$91.37` per true lot-night** (`+40.2%` higher true implied cost density per overnight lot!)

### 2.3 Complete Table of All `44 / 101` Discrepant Setups (Sorted by Magnitude)

| # | SetupID | MaxStep | Setup Nights | Total Lot | V2 `LotNights` | V2.1 True `LotNights` | Delta (`V2.1 − V2`) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | **#4153** | 5 | 4 | 0.15 | 0.60 | **0.04** | **-0.56** |
| 2 | #894 | 4 | 4 | 0.10 | 0.40 | 0.04 | -0.36 |
| 3 | #2081 | 4 | 3 | 0.10 | 0.30 | 0.03 | -0.27 |
| 4 | #4163 | 4 | 3 | 0.10 | 0.30 | 0.03 | -0.27 |
| 5 | #5668 | 5 | 3 | 0.15 | 0.45 | 0.18 | -0.27 |
| 6 | #4249 | 4 | 3 | 0.10 | 0.30 | 0.09 | -0.21 |
| 7 | #360 | 5 | 3 | 0.15 | 0.45 | 0.30 | -0.15 |
| 8 | #195 | 5 | 1 | 0.15 | 0.15 | 0.01 | -0.14 |
| 9 | #521 | 5 | 1 | 0.15 | 0.15 | 0.03 | -0.12 |
| 10 | #1034 | 4 | 3 | 0.10 | 0.30 | 0.18 | -0.12 |
| 11 | #1163 | 4 | 3 | 0.10 | 0.30 | 0.18 | -0.12 |
| 12 | #2450 | 5 | 1 | 0.15 | 0.15 | 0.03 | -0.12 |
| 13 | #2559 | 5 | 1 | 0.15 | 0.15 | 0.03 | -0.12 |
| 14 | #5490 | 4 | 3 | 0.10 | 0.30 | 0.18 | -0.12 |
| 15 | #1424 | 5 | 2 | 0.15 | 0.30 | 0.20 | -0.10 |
| 16 | #1043 | 5 | 1 | 0.15 | 0.15 | 0.06 | -0.09 |
| 17 | #1392 | 5 | 1 | 0.15 | 0.15 | 0.06 | -0.09 |
| 18 | #1477 | 5 | 3 | 0.15 | 0.45 | 0.36 | -0.09 |
| 19 | #1796 | 5 | 1 | 0.15 | 0.15 | 0.06 | -0.09 |
| 20 | #2186 | 4 | 1 | 0.10 | 0.10 | 0.01 | -0.09 |
| 21 | #3161 | 4 | 1 | 0.10 | 0.10 | 0.01 | -0.09 |
| 22 | #4141 | 4 | 1 | 0.10 | 0.10 | 0.01 | -0.09 |
| 23 | #5556 | 5 | 1 | 0.15 | 0.15 | 0.06 | -0.09 |
| 24 | #220 | 4 | 1 | 0.10 | 0.10 | 0.03 | -0.07 |
| 25 | #1048 | 4 | 1 | 0.10 | 0.10 | 0.03 | -0.07 |
| 26 | #1992 | 4 | 1 | 0.10 | 0.10 | 0.03 | -0.07 |
| 27 | #2962 | 4 | 1 | 0.10 | 0.10 | 0.03 | -0.07 |
| 28 | #3412 | 4 | 1 | 0.10 | 0.10 | 0.03 | -0.07 |
| 29 | #3496 | 4 | 1 | 0.10 | 0.10 | 0.03 | -0.07 |
| 30 | #2786 | 2 | 3 | 0.03 | 0.09 | 0.03 | -0.06 |
| 31 | #1213 | 5 | 1 | 0.15 | 0.15 | 0.10 | -0.05 |
| 32 | #1437 | 5 | 1 | 0.15 | 0.15 | 0.10 | -0.05 |
| 33 | #1888 | 3 | 1 | 0.06 | 0.06 | 0.01 | -0.05 |
| 34 | #2307 | 5 | 2 | 0.15 | 0.30 | 0.25 | -0.05 |
| 35 | #2406 | 5 | 1 | 0.15 | 0.15 | 0.10 | -0.05 |
| 36 | #475 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 37 | #1458 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 38 | #1493 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 39 | #1860 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 40 | #2241 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 41 | #3799 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 42 | #3870 | 4 | 1 | 0.10 | 0.10 | 0.06 | -0.04 |
| 43 | #571 | 2 | 1 | 0.03 | 0.03 | 0.01 | -0.02 |
| 44 | #4685 | 2 | 1 | 0.03 | 0.03 | 0.01 | -0.02 |
| **Total** | **44 Discrepant / 101** | — | — | — | **8.88** *(44 subset)* / **16.81** *(all 101)* | **4.06** *(44 subset)* / **11.99** *(all 101)* | **-4.82** |

---

## 3. P0 Finding 2 & 6 — Forensic Deep-Dive on Regression Case Setup `#4153`

Setup **`#4153`** (`BUY`, `MaxStep=5`, `FinalEvent=TP`, `CloseTime = 2023.04.10 01:07:48`, CSV `ClosePrice = 1998.61`, `FinalProfit = -$0.07`) is the single largest `LotNights` error in V2 (`0.60` vs true `0.04`, a **15× overstatement**):

| Step | PositionID | Lot | `OpenTime` (`DS-06`/`DS-07`) | `CloseTime` | Leg Calendar Nights | True `LotNights` | CSV `FillPrice` | CSV `ClosePrice` | Direct CSV `GrossPricePnL` | `PositionRealizedProfit` | CSV Implied Residual | Actual MT5 Journal (`20261221.log`) Execution Prices |
|---:|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `29152` | `0.01` | `2023.04.06 19:58:01` | `2023.04.10 01:07:48` | **4** | **0.04** | `2006.71` | `1998.61` | `-$8.10` | `-$9.17` | `-$1.07` | Buy `2006.715` → Sell `1998.605` (exact price PnL `-$8.11`, true non-price cost `-$1.06`) |
| 2 | `29153` | `0.02` | `2023.04.10 01:06:00` | `2023.04.10 01:07:48` | **0** | **0.00** | `1997.95` | `1998.61` | `+$1.32` | `+$1.30` | `-$0.02` | Buy `1997.955` → Sell `1998.605` (exact price PnL `+$1.30`, true non-price cost **`$0.00`**) |
| 3 | `29154` | `0.03` | `2023.04.10 01:06:00` | `2023.04.10 01:07:48` | **0** | **0.00** | `1997.95` | `1998.61` | `+$1.98` | `+$1.95` | `-$0.03` | Buy `1997.955` → Sell `1998.605` (exact price PnL `+$1.95`, true non-price cost **`$0.00`**) |
| 4 | `29155` | `0.04` | `2023.04.10 01:06:00` | `2023.04.10 01:07:48` | **0** | **0.00** | `1997.95` | `1998.61` | `+$2.64` | `+$2.60` | `-$0.04` | Buy `1997.955` → Sell `1998.605` (exact price PnL `+$2.60`, true non-price cost **`$0.00`**) |
| 5 | `29156` | `0.05` | `2023.04.10 01:06:00` | `2023.04.10 01:07:48` | **0** | **0.00** | `1997.95` | `1998.61` | `+$3.30` | `+$3.25` | `-$0.05` | Buy `1997.955` → Sell `1998.605` (exact price PnL `+$3.25`, true non-price cost **`$0.00`**) |
| **Sum** | **5 legs** | **0.15** | — | — | — | **0.04** | — | — | **+$1.14** | **-$0.07** | **-$1.21** | True MT5 price PnL = `+$0.99`, true non-price cost = `-$1.06` (exclusively on 4-night Step 1!) |

> **Forensic Finding Reinforcing P0 Item 6 (`Swap = Commission = Other = UNKNOWN`)**:  
> On `#4153` Steps 2–5 (held only **108 seconds** on the same calendar day), the CSV datasets store 2-decimal prices (`1997.95` and `1998.61`, diff `+$0.66/oz`), whereas MT5's raw execution journal (`20261221.log`) executed at 3-decimal prices (`1997.955` and `1998.605`, diff `+$0.65/oz`), producing an apparent `-$0.14` CSV residual across Steps 2–5 where actual MT5 non-price cost was `$0.00`. Because neither `Swap` nor `Commission` is logged as an explicit field in any of the 18 CSVs or deal-close lines — and CSV price quantization (`2` decimals vs MT5 `3` decimals) can also enter `Realized − DirectCSVGross` — V2.1 keeps **`Swap = UNKNOWN`**, **`Commission = UNKNOWN`**, and **`Other Unproven Costs = UNKNOWN`** across all `101` setups and all `381` legs.

---

## 4. P0 Findings 4 & 5 — Exact Root-Cause Reconciliation of `155.19` vs `155.31` vs `155.21`

### 4.1 The Three Numbers Reconciled to the Exact Penny

| Calculation Method | `GrossPricePnL` Sum | `ImpliedNonPriceCost` (`-$940.34 − Gross`) | Delta vs Exact (`155.19`) | Root Cause |
|---|---:|---:|---:|---|
| **V2.1 Direct Per-Leg Exact `Decimal` (TRUE EXACT)** | **`+$155.19`** (`155.1900` unrounded) | **`-$1,095.53`** | **`$0.00`** | Computes $\sum_{i=1}^{381} \text{lot}_i \times 100 \times (\text{ClosePrice} - \text{FillPrice}_i) \times \text{sign}$ directly with `Decimal`. Since $\text{lot}_i \times 100 \in \{1,2,3,4,5\}$ and CSV prices have 2 decimal places, every leg is an exact integer cent; unrounded sum == rounded sum == **`$155.19`**. |
| **V2 Excel Formula Reconstruction (`FAM_Audit_V2.xlsx!N120`)** | **`+$155.31`** | **`-$1,095.65`** | **`+$0.12`** | Column `K` prematurely rounded Weighted Average Entry to **3 decimals** (`ROUND(..., 3)`). On all **12** five-step (`0.15` lot = `15 oz`) setups whose exact weighted average ended in `...333` (`+1/3000`), truncating `K` down biased `Exit − K` upward by `+0.000333`, injecting an exact **`+$0.005`** (`+0.5¢`) half-cent error. Excel's `ROUND(..., 2)` (`ROUND_HALF_UP`) rounded all 12 up by **`+$0.01`** → `12 × (+$0.01) = +$0.12` (`155.19 + 0.12 = 155.31`). Directly verified by evaluating all `26,543` formulas in untouched `FAM_Audit_V2.xlsx`. |
| **V2 README / Python Float (`round(float, 2)`)** | **`+$155.21`** | **`-$1,095.55`** | **`+$0.02`** (`-$0.10` vs Excel) | Applied Python's `round(float, 2)` (`ROUND_HALF_EVEN` + IEEE-754 binary float representation) to the **same** 3-decimal prematurely rounded `K`: (a) of the `12` `...333` setups (`+$0.005` bias), Python rounded **9** upward (`+$0.09`) and **3** (`#360, #1641, #2450`) back down to exact (`$0.00`); (b) of the `7` `...667` setups (`-$0.005` bias, which Excel `ROUND_HALF_UP` rounded back up to exact = `$0.00`), IEEE-754 representation pushed all **7** marginally below `*.xx5`, so Python rounded all **7** downward (`-$0.07`). Net: `155.19 + 0.09 - 0.07 = 155.21` (`16` setups differ from exact; `10` setups differ from Excel: `155.31 - 0.10 = 155.21`). |

### 4.2 Complete Table of All `19` Affected Five-Step Setups (100% of Discrepancies)

| # | SetupID | Exact WAvg Entry (6 dec) | V2 Rounded `K` (3 dec) | Direct Exact (`V2.1`) | V2 Excel Formula (`ROUND_HALF_UP`) | Excel − Direct | V2 Python Float (`ROUND_HALF_EVEN`) | PyFloat − Direct | Mechanism |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | #262 | `1263.651333` | `1263.651` | `1.03` | `1.04` | `+0.01` | `1.04` | `+0.01` | `...333` → `+0.005` (`1.035` rounds up in both) |
| 2 | #360 | `1164.725333` | `1164.725` | `0.67` | `0.68` | `+0.01` | `0.67` | `0.00` | `...333` → `+0.005` (Excel up, IEEE-754 down) |
| 3 | #532 | `1199.721333` | `1199.721` | `1.03` | `1.04` | `+0.01` | `1.04` | `+0.01` | `...333` → `+0.005` (`1.035` rounds up in both) |
| 4 | #938 | `1273.776667` | `1273.777` | `2.60` | `2.60` | `0.00` | `2.59` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 5 | #1013 | `1327.723333` | `1327.723` | `1.15` | `1.16` | `+0.01` | `1.16` | `+0.01` | `...333` → `+0.005` (`1.155` rounds up in both) |
| 6 | #1040 | `1341.651333` | `1341.651` | `1.48` | `1.49` | `+0.01` | `1.49` | `+0.01` | `...333` → `+0.005` (`1.485` rounds up in both) |
| 7 | #1043 | `1344.838667` | `1344.839` | `1.37` | `1.37` | `0.00` | `1.36` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 8 | #1213 | `1206.282667` | `1206.283` | `0.56` | `0.56` | `0.00` | `0.55` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 9 | #1503 | `1279.730667` | `1279.731` | `0.59` | `0.59` | `0.00` | `0.58` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 10 | #1552 | `1332.170667` | `1332.171` | `3.59` | `3.59` | `0.00` | `3.58` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 11 | #1629 | `1321.769333` | `1321.769` | `0.91` | `0.92` | `+0.01` | `0.92` | `+0.01` | `...333` → `+0.005` (`0.915` rounds up in both) |
| 12 | #1641 | `1328.681333` | `1328.681` | `1.33` | `1.34` | `+0.01` | `1.33` | `0.00` | `...333` → `+0.005` (Excel up, IEEE-754 down) |
| 13 | #2307 | `1495.035333` | `1495.035` | `3.97` | `3.98` | `+0.01` | `3.98` | `+0.01` | `...333` → `+0.005` (`3.975` rounds up in both) |
| 14 | #2406 | `1545.615333` | `1545.615` | `0.97` | `0.98` | `+0.01` | `0.98` | `+0.01` | `...333` → `+0.005` (`0.975` rounds up in both) |
| 15 | #2450 | `1569.755333` | `1569.755` | `0.82` | `0.83` | `+0.01` | `0.82` | `0.00` | `...333` → `+0.005` (Excel up, IEEE-754 down) |
| 16 | #3408 | `1817.918667` | `1817.919` | `0.77` | `0.77` | `0.00` | `0.76` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 17 | #4576 | `2026.092667` | `2026.093` | `0.86` | `0.86` | `0.00` | `0.85` | `-0.01` | `...667` → `-0.005` (Excel up=exact, IEEE-754 down) |
| 18 | #5556 | `3342.173333` | `3342.173` | `1.15` | `1.16` | `+0.01` | `1.16` | `+0.01` | `...333` → `+0.005` (`1.155` rounds up in both) |
| 19 | #5668 | `3635.897333` | `3635.897` | `1.39` | `1.40` | `+0.01` | `1.40` | `+0.01` | `...333` → `+0.005` (`1.395` rounds up in both) |
| **Sum (101 setups)** | — | — | — | **`155.19`** | **`155.31`** | **`+0.12`** *(12 rows)* | **`155.21`** | **`+0.02`** *(16 rows; `-0.10` vs Excel)* | **100% reconciled** |

---

## 5. P1 Findings 7, 8 & 9 — Formula Engine, Dynamic Wiring & Integer-Cent Verification

### 5.1 Real Excel / LibreOffice Recalculation Engine Status (P1 Item 7)
- **Sandbox Inspection**: Confirmed via `which` and filesystem search (`/usr`, `/opt`, `/snap`) that neither **Microsoft Excel**, **LibreOffice Calc (`soffice`/`libreoffice`)**, nor **Gnumeric (`ssconvert`)** is installed in this environment.
- **Explicit Status Declaration**: **`EXCEL_LIBREOFFICE_RECALC: UNVERIFIED`**. No claim of Microsoft Excel or LibreOffice desktop recalculation is made.
- **Independent Python OOXML Exact-Decimal Formula Verification (`v2_1_formula_eval.py`)**:
  - Built a standalone OOXML formula parser/evaluator reading raw `xl/worksheets/sheet*.xml` directly with exact `Decimal` arithmetic (`ROUND_HALF_UP` matching Excel's `ROUND` rule).
  - **On untouched `FAM_Audit_V2.xlsx`**: Evaluated `26,543 / 26,543` formulas (`0` errors) and independently confirmed V2's live XML evaluated to `N120 = 155.31`, `O120 = -940.34`, `P120 = -1095.65`, `داشبورد!M16 = -1095.65` (proving V2's workbook disagreed with its own README `155.21` / `-1095.55`).
  - **On `FAM_Audit_V2_1.xlsx`**: Evaluated **`64,201 / 64,201`** formulas across all `21` formula-bearing sheets (`0` errors, `42 / 42` ground-truth parity assertions PASS). When `v2_1_verify_workbook.py` is later run on a host with LibreOffice installed, it automatically invokes `soffice --headless --convert-to xlsx` and compares all `64,201` cached `<v>` values against the exact-Decimal evaluator.

### 5.2 Full Dynamic Linkage (`تمام ستاپ‌ها` → `منحنی موجودی و افت سرمایه` → `تحلیل ریسک حساب` → `داشبورد`) (P1 Item 8)
- **`منحنی موجودی و افت سرمایه` (`57,420` live formulas)**: Rows `2..5742` pull `CloseTime`, `Direction`, `MaxStep`, `FinalEvent`, and `FinalProfit` dynamically from `تمام ستاپ‌ها` via `INDEX/MATCH`; Row `5743` (`#5742` Stop-Out) pulls `-$242.57` from `'پایان اضطراری'!G7`; cumulative Balance (`H`), Peak (`I`), Drawdown `$` (`J`), Drawdown `%` (`K`), and Consecutive-Stop streak (`M`) are 100% live formulas.
- **`تحلیل ریسک حساب` (`655` live formulas)**: KPIs (`B4..B10`, `B17`, `B20`), Step 1–5 Funnel (`B24:H28`), 11-bin PnL Histogram (`B32:D42`), Margin Breakdown (`G32:G34`), and all `95` Stop rows (`B47:I141`) are dynamically driven by `INDEX/MATCH`, `COUNTIFS`, `SUMIFS`, `MAX`, and `MIN`.
- **`داشبورد` (`131` live formulas)**: Final MT5 Balance (`I5`) dynamically reads `'منحنی موجودی و افت سرمایه'!H5743` (`13.92`); RX Net PnL (`E5`) reads `'سال'!J2` (`-9743.51`); Cost KPIs (`M16:M18`) read `'هزینه‌های واقعی'!K120,O120,Q120` (`11.99`, `155.19`, `-1095.53`); MarketEdge counts (`K8`, `M26`) read `'مارکت‌اج DS-04 سال و سشن'`.
- **Live Mutation Proof**: Mutating `تمام ستاپ‌ها!G2` (`Setup #1`) by `+$100.00` (`1.55 -> 101.55`) automatically propagates through all downstream sheets with zero stale static caches:
  - `سال!J2`: `-9743.51 -> -9643.51`
  - `داشبورد!E5`: `-9743.51 -> -9643.51`
  - `منحنی موجودی و افت سرمایه!H5742`: `256.49 -> 356.49`
  - `منحنی موجودی و افت سرمایه!H5743`: `13.92 -> 113.92`
  - `تحلیل ریسک حساب!B6`: `13.92 -> 113.92`
  - `داشبورد!I5`: `13.92 -> 113.92`

### 5.3 Integer-Cent Precision Audit (P1 Item 9)
- Audited **`31,481`** monetary cells and evaluated monetary formulas across all `17` monetary sheets (`تمام ستاپ‌ها`, `زیان‌ها و توقف`, `سال`, `ماه`, `بیشترین پله`, `نوع تارگت`, `خروج`, `تطابق`, `جهت`, `تعداد فن همسو`, `عملکرد گن`, `پایان اضطراری`, `جزئیات پله‌های ۱۰۱ هزینه`, `هزینه‌های واقعی`, `منحنی موجودی و افت سرمایه`, `تحلیل ریسک حساب`, `داشبورد`):
- **Violations**: **`0 / 31,481`** (`val × 100` is an exact integer across every monetary cell and monetary formula output).

---

## 6. P2 Findings 10 & 11 — Embedded Image Format & Sort/Filter Status

- **Media Format Correction (P2 Item 10)**:
  - Raw archive source files (`Files/FAM_Runs/.../Screenshots/*.png`): `178` **PNG** screenshots (`95` STOP + `83` WIN).
  - Embedded workbook media (`xl/media/image1.jpeg` .. `xl/media/image178.jpeg` inside `FAM_Audit_V2_1.xlsx`): **`178` valid JPEG thumbnails** (`FF D8 FF ... FF D9`, `178` unique SHA256 hashes), converted from the 178 raw PNGs by `v2_photos.py`.
  - Documentation in `README.md`, `راهنما`, `بازبینی تصاویر`, and this report has been corrected so embedded media are accurately identified as **JPEG** thumbnails derived from raw PNG screenshots.
- **Image Sort & Filter Behavior (P2 Item 11)**:
  - **OOXML Structural Check**: **PASS** (`178 / 178` `<xdr:twoCellAnchor editAs="twoCell">` strictly confined to `(col=0, row=1..178)`, `0` `oneCellAnchor`).
  - **Real Microsoft Excel Desktop UI Sort & Filter Test**: **`UNVERIFIED`** (Microsoft Excel desktop is not installed in this sandbox).

---

## 7. Artifact Integrity & Immutability Registry

| Artifact | Status | Size (bytes) | SHA256 |
|---|---|---:|---|
| **`reports/FAM_2.3.3_2014-2025/FAM_Audit_V2_1.xlsx`** | **NEW V2.1 Deliverable** | `8,011,250` | `0774c774aaf3664218830b2af76b0346bd8fa796a040ffce241b29acb199e027` |
| `reports/FAM_2.3.3_2014-2025/FAM_Audit_V2.xlsx` | Preserved Untouched (V2 `3eaf041`) | `7,882,010` | `0739a1370caa054ce6ef7cb93bf90eafd25216ca6b650c4d8fabafc4700195c3` |
| `reports/FAM_2.3.3_2014-2025/FAM_Audit.xlsx` | Preserved Untouched (V1 `1703bb9`) | `6,751,119` | `1ec85f793bc484bde2211f59c8bce6ff3b816269e40ad657ceb36dc9c54a632e` |
| `deliverables/FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5` | Preserved Untouched | `747,694` | `404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692` |
