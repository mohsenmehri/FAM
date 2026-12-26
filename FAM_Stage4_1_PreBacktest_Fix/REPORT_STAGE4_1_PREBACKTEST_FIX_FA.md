# گزارش اصلاحات پیش از بک‌تست — بسته مستقل Stage 4.1 (`FAM_Stage4_1_PreBacktest_Fix`)

- **شاخه (Branch):** `arena/a9d26105-fam`
- **کامیت مبنای Stage 4 مورد ممیزی:** `353fd44afe180ea3e77f4670595470c30c35dc39`
- **وضعیت شاخه `main` و مراحل پیشین (Stage 1..4 / Phases 4.1..5.4):** ۱۰۰٪ دست‌نخورده (Zero Diff)
- **وضعیت سورس MQL5 و ۵ فایل `.set` (مورد ۱۲ ممیزی):** **بدون تغییر و عاری از باگ پیاده‌سازی تأیید شد** (`MQ5_SOURCE_MODIFIED = False`؛ تمامی ۵ فیلتر و آستانه‌ها ثابت)
- **وضعیت تست‌های رگرسیون و واحد Validator v4.1:** **`55 / 55 PASS` (Zero Warnings)**
- **وضعیت واقعی کامپایل و بک‌تست MT5 (مورد ۱۰ ممیزی):** **`PENDING_REAL_MT5_COMPILATION_AND_BACKTEST`** (در این مرحله هیچ بک‌تستی اجرا نشده است)

---

## ۱. جمع‌بندی اجرایی (بستن کامل هر ۱۲ بند ممیزی در یک بسته واحد)

این بسته (`FAM_Stage4_1_PreBacktest_Fix/`) به‌عنوان آخرین گام آماده‌سازی پیش از اجرای بک‌تست واقعی در MT5 ساخته شده است تا تمامی ۱۲ ایراد شناسایی‌شده در ممیزی مستقل Stage 4 را **با استفاده مستقیم از توابع آزموده‌شده Validator v4** (`FAM_Phase_5_4_MT5_Validation/validator_audit_v4/02_validate_p54_real_mt5_outputs_v4.py`) و بدون هرگونه تغییر در موتور معاملاتی، مدیریت پله‌ها، حجم، TP، قوانین ۵ فیلتر یا مراحل قبلی برطرف کند.

| # | بند ممیزی | ایراد مشاهده‌شده در Stage 4 (`353fd44a`) | اصلاح قطعی در Stage 4.1 (`FAM_Stage4_1_PreBacktest_Fix/`) | وضعیت |
|---|---|---|---|---|
| **1** | بازه دقیق بک‌تست `2014.01.01` تا `2026.08.21` با `Forward=No` | در دستورالعمل Stage 4 بازه `2014.01.03–2026.07.31` ثبت شده بود و قالب `.ini` وجود نداشت | ۵ فایل قفل‌شده `tester_ini/R0..R4_tester.ini` با `FromDate=2014.01.01`, `ToDate=2026.08.21`, `ForwardMode=0` + بازبینی Fail-Closed در `parse_mt5_tester_log_file()` و `partition_cohort_and_forward_tables()` (تست‌های `T01–T04`) | **بسته شد** |
| **2** | محاسبه Realized MaxDD صرفاً بر اساس ترتیب `CloseDT` + `SetupID` و بازتولید `$1,080.89` برای `R0` | محاسبه MaxDD بر اساس ترتیب باز شدن/DataFrame عدد `$1,082.72` می‌داد | استفاده مستقیم از `compute_realized_maxdd()` (Validator v4، مرتب‌سازی `["CloseDT", "SetupID_int"]` با `mergesort`)؛ بازتولید دقیق **`$1,080.89`** برای `R0_CONTROL` تا آخرین سنت (تست‌های `T05–T06`) | **بسته شد** |
| **3** | استفاده مجدد از سیاست سخت‌گیرانه `EOT_OPEN` و تفکیک معاملات سانسورشده از Validator v4 | در `evaluate_mt5_run` فقط شرط `IsFinalized == 1` اعمال شده بود، حال آنکه MT5 روی `SetupID=2152 (EOT_OPEN)` مقدار `IsFinalized=1, IsCensored=1` می‌نویسد! | استفاده مستقیم از `partition_realized_vs_censored()` با قرارداد ۷ ستون اجباری (`SetupID, FinalEvent, CloseTime, FinalProfit, IsCensored, IsFinalized, CensorReason`)؛ جداسازی قطعی `EOT_OPEN` و معاملات سانسورشده (تست‌های `T07–T09`) | **بسته شد** |
| **4** | تطبیق `SignalID` با یکتایی و بررسی هویت (`SignalTime`, `Direction`, `PivotKeys`) و محاسبه Freed Slot صرفاً روی هویت تأییدشده و `ExecutionStatus=='OPENED'` | Freed Slot فقط بر اساس `(SignalTime, Direction)` و `SetupID>0` بدون بررسی یکتایی `SignalID` یا `PivotKeys` یا `OPENED` محاسبه می‌شد | استفاده مستقیم از `validate_signal_id_integrity()` + `compute_freed_slot_and_preserved_wins()`؛ اتصال یک‌به‌یک یکتا روی `SignalID` با کنترل هویت کامل `SignalTime`/`Direction`/`PivotKeys` و شرط `Control.BYPASSED & Candidate.OPENED` (تست‌های `T10–T12`) | **بسته شد** |
| **5** | تفکیک Wins، `TP`، Losses، `STOP` و Censored و محاسبه `PreservedWins` واقعی با تطبیق معاملات موفق Control و Candidate | در Stage 4 عبارت `~STOP` برابر Win گرفته شده بود (اختلاط `42` معامله TP با سود خالص منفی!) و کل بردهای Candidate به عنوان `PreservedWins` گزارش می‌شد | تفکیک کامل `TP_Count`، `STOP_Count`، `ProfitWins_GT0`، `ProfitLosses_LT0`، `ProfitBreakeven_EQ0`، `TP_WithNegativeNetProfit_Count` و `Censored_Setups` + محاسبه `Preserved_ProfitWins_MatchedToControl` و `Preserved_TP_MatchedToControl` از طریق تطبیق `SignalID` تأییدشده Control↔Candidate جدا از بردهای جدید Freed Slot (تست‌های `T10, T13`) | **بسته شد** |
| **6** | اتصال یک‌به‌یک بدون Orphan بین `Features`، `Labels` و `SignalGate` و ممنوعیت کامل جایگزینی مقادیر گمشده سود با `0` | استفاده از `merge` ساده (ریزش خاموش Orphanها) و `.fillna(0.0)` روی `FinalProfit` | استفاده مستقیم از `validate_setup_id_bijection()` با تضمین تناظر یک‌به‌یک صفر-Orphan بین `SignalGate(OPENED, SetupID>0) ↔ Features ↔ Labels` و خطای Fail-Closed در برابر هرگونه `FinalProfit` خالی/NaN/غیرمتناهی (تست‌های `T14–T15, T54`) | **بسته شد** |
| **7** | حذف `digits=2` هاردکدشده، استفاده از digits واقعی نماد و `RoundedD` خروجی MQL5، و جلوگیری از `PASS` کاذب برای مقادیر خالی/نامعتبر `WouldPass` | در Stage 4 مقدار `digits=2` هاردکد شده بود و عبارت `if logged_would in ("0","1"):` مقادیر خالی/نامعتبر را بی‌صدا رد می‌کرد! | حذف کامل `digits=2` هاردکد؛ خواندن مستقیم `S4_PreEntry_RoundedD` خروجی MQL5 + استنتاج پویا از digits نماد + کنترل دقیق فرمول `D_bps`؛ پیاده‌سازی `parse_binary_flag_fail_closed()` که هر مقدار خالی/NaN/خراب در `WouldAllowIfSlotFree` یا `S4_WouldPass_R0..R4` را **Fail-Closed** رد می‌کند (تست‌های `T16–T20`) | **بسته شد** |
| **8** | تفکیک Official MT5 Report Equity DD از Estimated Equity DD | فقط برآورد تک‌سکانس (`EstMaxEqDD_SingleSeq_USD`) گزارش می‌شد و هیچ پارسر گزارش رسمی MT5 وجود نداشت | افزودن `parse_mt5_official_report()` برای گزارش رسمی HTML و XML در MT5؛ جداسازی کامل ستون‌های `Official_MT5_EquityDD_Maximal_USD` و `Official_MT5_BalanceDD_Maximal_USD` از `Estimated_SingleSeq_EqDD_Approx_USD` (تست‌های `T21–T22, T53, T55`) | **بسته شد** |
| **9** | توضیح دقیق اختلاف `R1` نسبت به Stage 1 و Stage 2 در سطح `SetupID` (`1,071` در برابر `1,069` و اختلاف `$4.08`) | بدون ارجاع به SetupIDهای دقیق `B1_S0001` و `B1_S0002` گزارش شده بود | تولید جدول بازبینی `results/02_r1_m14_stage1_stage2_setupid_reconciliation.csv` و اثبات دقیق تا سطح سنت: **`B1_S0001` (`+$1.55`) + `B1_S0002` (`+$2.53`) = `+$4.08`** (بخش ۴ همین گزارش) | **بسته شد** |
| **10** | تصریح رسمی اینکه تست‌های `87,130`تایی صرفاً **Python Emulation Parity** هستند نه Parity واقعی MQL5 | تیترهای Stage 4 می‌توانست شائبه تأیید Parity واقعی MQL5 ایجاد کند | برچسب‌گذاری صریح `PYTHON_EMULATION_PARITY_ONLY` در کد، CSV، JSON و گزارش‌ها و ثبت وضعیت `Real_MQL5_MT5_Parity_Status = PENDING_REAL_MT5_COMPILATION_AND_BACKTEST` تا پس از کامپایل در MetaEditor64 و اجرای ۵ بک‌تست واقعی در MT5 | **بسته شد** |
| **11** | آرشیو جداگانه خروجی هر یک از ۵ بک‌تست برای جلوگیری از بازنویسی/اختلاط فایل‌های مشترک `FILE_COMMON` | اجرای پشت‌سرهم ۵ نسخه باعث بازنویسی `RX_XAUUSD_Features.csv` و `RX_XAUUSD_Labels.csv` می‌شد | ارائه پروتکل اجباری «یک اجرا ← آرشیو ← اجرای بعدی» (`PROTOCOL_MT5_BACKTEST_AND_ARCHIVAL_FA.md`)، اسکریپت PowerShell آماده (`scripts/archive_stage4_mt5_run.ps1`) و تابع `validate_run_archive_isolation()` برای کشف خودکار هرگونه SHA-256 تکراری یا اختلاط `RunTag/RunID` بین نسخه‌ها (تست‌های `T23–T24`) | **بسته شد** |
| **12** | اصلاح سورس MQL5 صرفاً در صورت مشاهده ایراد واقعی در پیاده‌سازی فیلتر؛ ثابت ماندن قوانین و آستانه‌های ۵ فیلتر | بررسی کامل هر ۶۹۱ خط Diff در `FAM_P54_vs_Stage4.diff` و توابع `P5_ComputeStage4*`, `P5_EvalStage4Rule`, `P5_LogGateRow`, `P5_Init` | **نتیجه ممیزی خط‌به‌خط: صفر ایراد واقعی در پیاده‌سازی فیلترهای MQL5.** سورس `FAM_Stage4_Research_Filters.mq5` و هر ۵ فایل `.set` بدون هیچ تغییری (با تطابق کامل `SHA-256`) حفظ شدند (تست‌های `T25–T52`) | **بسته شد** |

---

## ۲. نتیجه ممیزی خط‌به‌خط سورس MQL5 و تأیید عدم نیاز به تغییر (مورد ۱۲)

در ممیزی مستقل خط‌به‌خط `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5` (۶۲٬۴۱۸ خط؛ `SHA-256: 6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589`) موارد زیر تأیید شد:
1. **`P5_ComputeStage4M15Adx`:** منحصراً از کندل بسته‌شده `shift=1` روی `PERIOD_M15` با کنترل `BarsCalculated > 15` و گارد صریح Lookahead (`(m15_t1 + m15_sec - 1) <= asof_time`) استفاده می‌کند؛ قطبیت جهتی `BUY: pdi - mdi` و `SELL: mdi - pdi` دقیق است و در صورت هرگونه داده نامعتبر Fail-Closed می‌شود.
2. **`P5_ComputeStage4M30AdxSlope5`:** با `ArraySetAsSeries(buf, true)` و `CopyBuffer(h30, MAIN_LINE, 1, 6, buf)` دقیقاً هم‌الگو با `P5_ComputeRsiM5` (تأییدشده در بک‌تست واقعی Phase 5.1 و 5.4) مقدار `(buf[0] - buf[5]) / 5.0` را از کندل‌های بسته‌شده `shift=1` و `shift=6` محاسبه می‌کند.
3. **`P5_ComputeStage4Dbps`:** پیش از `OrderSend` از `r33.d` و `NormalizeDouble(pre_entry_raw_d, _Digits)` (**با `_Digits` واقعی نماد، نه `2` هاردکد**) و `Ask/Bid` لحظه‌ای استفاده کرده و هر چهار ستون `S4_PreEntry_RawD`, `S4_PreEntry_RoundedD`, `S4_PreEntry_RefPrice`, `S4_PreEntry_D_bps` را در CSV ثبت می‌کند.
4. **`P5_EvalStage4Rule` و `P5_LogGateRow`:** منطق یکتا و مشترک برای تصمیم فعال `R1..R4` و فلگ‌های Counterfactual `S4_WouldPass_R0..R4` دارد؛ از `FileWriteString` برای خروجی ۷۱ ستونی (بدون محدودیت ۶۴ آرگومانی `FileWrite`) استفاده می‌کند؛ و در هر ۵ فایل `.set` مقدار `inp_p5_s4_log_features=true` و `inp_p5_invalid_policy=0 (P5_INVALID_REJECT)` فعال است.

**جمع‌بندی مورد ۱۲:** چون هیچ ایراد واقعی در پیاده‌سازی فیلترها وجود نداشت، هیچ تغییری در `FAM_Stage4_Research_Filters.mq5` و ۵ فایل `.set` اعمال نشد و تمامی `SHA-256`ها ثابت باقی ماندند.

---

## ۳. جدول مرجع تاریخی اصلاح‌شده (CloseDT MaxDD + تفکیک کامل نتایج + تفکیک Official EqDD)

این جدول مستقیماً از داده‌های داخل مخزن (`FAM_Phase_5_4_T01_Control_Audit/extracted_csv/`، با تناظر ۱۰۰٪ یک‌به‌یک `2,152 == 2,152 == 2,152` و سیاست سخت‌گیرانه Fail-Closed روی `RX_Features`) توسط `validate_stage4_1_prebacktest.py` تولید شده است (`results/01_historical_reference_closedt_metrics.csv`):

| Build | Opened | Realized | Censored (`EOT_OPEN`) | `TP` | `STOP` | `ProfitWins (>0)` | `ProfitLosses (<0)` | `TP با سود خالص منفی` | `Preserved ProfitWins` (تطبیق Control) | `Net ($)` | `PF` | **`Realized CloseDT MaxDD ($)`** | `Est SingleSeq EqDD ($)` *(تقریبی)* | `Official MT5 EqDD ($)` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`R0_CONTROL`** | 2,152 | 2,151 | **1** | 2,126 | 25 | **2,084** | **67** | 42 | 2,084 (100.00%) | +$1,446.87 | 1.1830 | **`$1,080.89`** | $1,131.77 | `PENDING_REAL_MT5` |
| **`R1_M14`** | 1,069 | 1,069 | **0** | 1,066 | 3 | **1,052** | **17** | 14 | 1,052 (50.48%) | +$2,907.44 | 3.7709 | **`$345.26`** | $465.72 | `PENDING_REAL_MT5` |
| **`R2_M14_NO_DBPS`** | 1,105 | 1,105 | **0** | 1,100 | 5 | **1,085** | **20** | 15 | 1,085 (52.06%) | +$2,910.38 | 2.7597 | **`$469.67`** | $671.52 | `PENDING_REAL_MT5` |
| **`R3_S01`** *(Strict RX)* | 1,439 | 1,438 | **1** | 1,431 | 7 | **1,409** | **29** | 22 | 1,409 (67.61%) | +$2,595.94 | 2.1116 | **`$458.17`** | $535.21 | `PENDING_REAL_MT5` |
| **`R4_M15_ADX_ONLY`** *(Strict RX)* | 1,487 | 1,486 | **1** | 1,477 | 9 | **1,454** | **32** | 23 | 1,454 (69.77%) | +$2,877.18 | 1.9786 | **`$675.44`** | $789.05 | `PENDING_REAL_MT5` |

> **نکات تحلیلی کلیدی از این جدول:**
> 1. **مورد ۲ (بازتولید دقیق `$1,080.89`):** در `R0_CONTROL`، مرتب‌سازی واقعی بر اساس `["CloseDT", "SetupID_int"]` دقیقاً **`$1,080.89`** (از قله `2014.05.19 08:22:47` تا دره `2018.12.25 23:09:45`) را بازتولید می‌کند و اختلاف `$1.83` قبلی (`$1,082.72`) ناشی از ترتیب باز شدن به‌طور کامل حذف شد.
> 2. **مورد ۵ (کشف مهم تفکیک `TP` از `ProfitWins`):** روی `R0_CONTROL` از `2,126` معامله با برچسب `FinalEvent == TP`، دقیقاً **`42` معامله به دلیل سوآپ شبانه/کمیسیون با سود خالص منفی (`FinalProfit < 0`) بسته شده‌اند**؛ بنابراین `ProfitWins (>0) = 2,084` و `ProfitLosses (<0) = 67` (`25 STOP + 42 TP منفی`) است. همچنین `SetupID=2152 (EOT_OPEN)` به‌طور کامل در ستون `Censored_Setups` جدا شده و در هیچ معیار سود/زیان یا MaxDD وارد نشده است.
> 3. **مورد ۴ و ۵ در اجرای واقعی MT5:** در جدول آفلاین بالا، `FreedSlot` قابل مشاهده نیست (`None`)؛ پس از اجرای واقعی ۵ بک‌تست در MT5، `Validator v4.1` به‌صورت خودکار `FreedSlot_Opened/Realized/Wins/Stops/Net` و همچنین `Preserved_ProfitWins_MatchedToControl` (تطبیق واقعی `SignalID`های موفق Control↔Candidate، جدا از بردهای جدید Freed Slot) را محاسبه و گزارش می‌کند.

---

## ۴. تطبیق دقیق سطح `SetupID` برای اختلاف `R1_M14` نسبت به Stage 1 و Stage 2 (مورد ۹)

جدول کامل این بازبینی در `results/02_r1_m14_stage1_stage2_setupid_reconciliation.csv` ثبت شده است:

| `Batch_SetupID` | `SetupID` | `SignalID` | `Step1FillTime` | `CloseTime` | جهت | `FinalEvent` | `FinalProfit` | `RX M15_ADX` | `RX M30_ADXSlope5` | `D_bps` | تصمیم Stage 1 (`f0ec3c83`, `fillna(0)`) | تصمیم Stage 2 (`66d1c491`) و Stage 4 (`P5_INVALID_REJECT`) | سهم در اختلاف `R1_M14` |
|---|---:|---:|---|---|---|---|---:|---:|---:|---:|---|---|---|
| **`B1_S0001`** | 1 | 1 | `2014.01.03 11:55:00` | `2014.01.03 12:50:30` | BUY | TP | **`+$1.55`** | `NaN` *(در RX با عمق ۱۰۰؛ در R34B معتبر)* | **`NaN`** | 5.034 | **PASS** (`fillna(0) -> 0.0 <= 0.50`) | **REJECT_INVALID** (Fail-Closed روی NaN) | **`-1` ستاپ / `-$1.55`** |
| **`B1_S0002`** | 2 | 6 | `2014.01.07 12:41:04` | `2014.01.07 12:50:25` | BUY | TP | **`+$2.53`** | 15.9647 | **`NaN`** | 6.381 | **PASS** (`fillna(0) -> 0.0 <= 0.50`) | **REJECT_INVALID** (Fail-Closed روی NaN) | **`-1` ستاپ / `-$2.53`** |
| `B1_S0003` | 3 | 8 | `2014.01.07 18:07:01` | `2014.01.07 18:32:10` | SELL | TP | `+$1.39` | 40.2377 *(>30)* | **`NaN`** | 11.293 | **REJECT_FILTER** (`M15_ADX_Ag=40.24 > 30`) | **REJECT_INVALID** | `0` ستاپ / `$0.00` |

- **تطابق ریاضی ۱۰۰٪ تا آخرین سنت برای `R1_M14`:**
  - Stage 1 (`f0ec3c83` با `fillna(0.0)`): **`1,071` ستاپ**، سود خالص **`+$2,911.52`**، `PF = 3.7748`
  - Stage 2 (`66d1c491` Fail-Closed) و Stage 4/4.1 (`P5_INVALID_REJECT`): **`1,069` ستاپ**، سود خالص **`+$2,907.44`**، `PF = 3.7709`، `MaxDD = $345.26`
  - **اختلاف دقیق:** `1,071 - 2 = 1,069` و **`$2,911.52 - ($1.55 + $2.53) = $2,911.52 - $4.08 = $2,907.44`** — **صفر اختلاف توضیح‌داده‌نشده!**
- **توضیح شفاف `+$1.55` در `R3_S01` و `R4_M15_ADX_ONLY`:** در `RX_XAUUSD_Features.csv` به دلیل شرط `MIN_BUFFER_DEPTH=100`، فقط `B1_S0001` (`+$1.55`) دارای `M15_ADX=NaN` بوده است (خروجی Strict RX: `R3=1,438 / $2,595.94` و `R4=1,486 / $2,877.18`)؛ در حالی که با داده `R34B` (و `CopyBuffer(shift=1, count=1)` در MQL5 که تنها به `>15` کندل نیاز دارد) `B1_S0001` عبور کرده و اعداد دقیق Stage 2 یعنی `R3=1,439 / $2,597.49` و `R4=1,487 / $2,878.73` به‌دست می‌آیند (در اجرای واقعی با شروع جدید **`2014.01.01`**، MT5 تاریخچه واقعی warmup را تعیین می‌کند).

---

## ۵. شفاف‌سازی صریح: Python Emulation Parity در برابر Real MQL5/MT5 Parity (مورد ۱۰)

- تمامی `87,130` ارزیابی Stage 4 و `10,760` ارزیابی Stage 4.1 (`results/03_python_emulation_parity_summary.csv`) منحصراً **`PYTHON_EMULATION_PARITY_ONLY`** هستند؛ یعنی هم‌ارزی منطق مدل پایتونی شبیه‌سازی‌شده از MQL5 در برابر قوانین برداری پایتون را می‌سنجند (با `0` عدم تطابق).
- به دلیل نبود `MetaEditor64.exe` و `terminal64.exe` در محیط لینوکس، فایل `FAM_Stage4_Research_Filters.mq5` هنوز در MetaEditor کامپایل و در MT5 اجرا نشده است.
- **تأیید قطعی Parity واقعی MQL5/MT5** تنها پس از کامپایل Release در MetaEditor64، اجرای هر ۵ بک‌تست واقعی در MT5 روی بازه `2014.01.01` تا `2026.08.21` (`Forward=No`) و اجرای `--evaluate-mt5-suite` در `validate_stage4_1_prebacktest.py` صادر خواهد شد.

---

## ۶. خلاصه آزمون‌های واحد و رگرسیون ضدخطا (`55 / 55 PASS`)

فایل `results/05_unit_and_adversarial_test_results.csv` اجرای ۵۵ آزمون قطعی را روی هر ۱۲ بند ممیزی ثبت کرده است:
- **`T01–T04` (بند ۱):** پذیرش `2014.01.01..2026.08.21` + `ForwardMode=0`؛ رد قطعی `2014.01.03..2026.07.31`، رد `ForwardMode=1` و رد Debug EX5 Build.
- **`T05–T06` (بند ۲):** اثبات مرتب‌سازی `CloseDT` + شکست تساوی با `SetupID` (`$200` در برابر `$100` ترتیب باز شدن) + بازتولید دقیق `$1,080.89` روی `R0`.
- **`T07–T09` (بند ۳):** حذف قطعی `EOT_OPEN` حتی وقتی `IsFinalized=1` است؛ خطا روی حذف ستون اجباری `CensorReason` و خطا روی `EOT_OPEN` با `IsCensored=0`.
- **`T10–T13` (بند ۴ و ۵):** جداسازی `TP` با سود منفی، تفکیک `PreservedWins=1` (تطبیق `SignalID` با Control) از `CandidateOwnWins=2` و `FreedSlotWin=1`؛ خطا روی `PivotKeys` دست‌کاری‌شده و `SignalID` تکراری.
- **`T14–T15, T54` (بند ۶):** خطا روی Orphan بین `SignalGate`/`Features`/`Labels`، خطا روی `OPENED` با `SetupID=0`، خطا روی `FinalProfit=NaN` (ممنوعیت `.fillna(0)`).
- **`T16–T20` (بند ۷):** خطا در نبود `symbol_digits` و `exported_rounded_d`؛ تست نمادهای ۳ رقمی (`digits=3`) و ۵ رقمی (`digits=5`)؛ رد Fail-Closed همه مقادیر خالی/نامعتبر در `WouldAllowIfSlotFree` و `S4_WouldPass_R0..R4` تا سطح فایل CSV.
- **`T21–T22, T53` (بند ۸):** پارس موفق گزارش رسمی MT5 در هر دو فرمت **HTML** و **XML** و جداسازی کامل از `Estimated_SingleSeq_EqDD_Approx_USD`.
- **`T23–T24` (بند ۱۱):** کشف خودکار بازنویسی `RX_XAUUSD_Labels.csv` با `SHA-256` یکسان بین دو نسخه و پذیرش آرشیوهای ایزوله.
- **`T25–T52` (بند ۱۲):** پوشش کامل مرزهای عددی، جهت `DI+`/`DI-`، Warmup، گارد Lookahead، Fail-Open و ایزوله‌سازی ۵ فیلتر.
- **`T55` (سراسری End-to-End):** اجرای کامل و سبز `evaluate_real_mt5_run` همراه با لاگ پین‌شده، گزارش HTML رسمی MT5، CSV هفتادویک‌ستونی، تناظر یک‌به‌یک و تطبیق Control.

---

## ۷. فهرست کامل فایل‌های تحویلی بسته Stage 4.1 و فایل‌های فریز‌شده برای بک‌تست

### الف) فایل‌های فریز‌شده و نهایی برای MetaTrader 5 (بدون تغییر نسبت به Stage 4)
- `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5` (`SHA-256: 6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589`)
- `FAM_Stage4_MT5_Research_Builds/sets/R0_CONTROL.set` (`SHA-256: 1abf8b7a2e3ae2b5d058b08c7b0618f67c1e0064b6c6d746edf50e0f81ea9fb5`)
- `FAM_Stage4_MT5_Research_Builds/sets/R1_M14.set` (`SHA-256: add67b9ba8a2804bd7768830c4a565dac44a9886f2766a85c78819f5aa8c5f24`)
- `FAM_Stage4_MT5_Research_Builds/sets/R2_M14_NO_DBPS.set` (`SHA-256: 30f14c7f4c2605749039d9c6d2250cd27d8d1f334de2a6e61ff88c8920df2f4b`)
- `FAM_Stage4_MT5_Research_Builds/sets/R3_S01.set` (`SHA-256: 30bbd2d9c8353bf9c5a71a3130a28107e848ed3761232616d4b36b4257adc8e4`)
- `FAM_Stage4_MT5_Research_Builds/sets/R4_M15_ADX_ONLY.set` (`SHA-256: e439999d41020c5a5164d7317b5fe0ab166a20cca692b9e82329038f75af2263`)

### ب) فایل‌های جدید بسته اصلاحی Stage 4.1 (`FAM_Stage4_1_PreBacktest_Fix/`)
- `REPORT_STAGE4_1_PREBACKTEST_FIX_FA.md` — همین گزارش جامع
- `PROTOCOL_MT5_BACKTEST_AND_ARCHIVAL_FA.md` — دستورالعمل گام‌به‌گام اجرا (`2014.01.01–2026.08.21`, `Forward=No`) و ایزوله‌سازی آرشیو
- `tester_ini/R0_CONTROL_tester.ini` .. `tester_ini/R4_M15_ADX_ONLY_tester.ini` — ۵ قالب قفل‌شده Strategy Tester
- `scripts/archive_stage4_mt5_run.ps1` — اسکریپت PowerShell آرشیو و پاک‌سازی `Common\Files` پس از هر اجرا
- `validator/validate_stage4_1_prebacktest.py` — Validator v4.1 (بر پایه توابع Validator v4)
- `validator/validator_v4_1_summary.json` — خروجی ساختاریافته اعتبارسنجی پیش از بک‌تست
- `results/01_historical_reference_closedt_metrics.csv` — جدول مرجع تاریخی با `CloseDT` MaxDD و تفکیک کامل نتایج
- `results/02_r1_m14_stage1_stage2_setupid_reconciliation.csv` — بازبینی سطح `SetupID` اختلاف `R1` (`1,071` vs `1,069` / `$4.08`)
- `results/03_python_emulation_parity_summary.csv` — جدول صریح `PYTHON_EMULATION_PARITY_ONLY`
- `results/04_historical_yearly_closedt_breakdown.csv` — تفکیک سالانه با `CloseDT` MaxDD برای هر ۵ نسخه
- `results/05_unit_and_adversarial_test_results.csv` — نتایج کامل ۵۵ آزمون واحد و رگرسیون
- `SHA256_MANIFEST.csv` — مانیفست کامل SHA-256 بسته Stage 4.1 و فایل‌های فریز‌شده Stage 4
