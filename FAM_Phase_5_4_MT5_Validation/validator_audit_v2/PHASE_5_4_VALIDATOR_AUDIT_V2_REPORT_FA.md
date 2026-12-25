# گزارش ممیزی مستقل و اصلاح اسکریپت اعتبارسنجی فاز 5.4 (`validator_audit_v2`)

**تاریخ ممیزی:** 2026-12-15  
**شاخه گیت:** `arena/a9d26105-fam`  
**محدوده ممیزی:** بررسی مستقل و بازسازی اسکریپت اعتبارسنجی خروجی‌های واقعی MT5 پیش از شروع بک‌تست‌های ۱۲.۶ ساله  
**نسخه اصلاح‌شده:** `FAM_Phase_5_4_MT5_Validation/validator_audit_v2/02_validate_p54_real_mt5_outputs_v2.py`  
**تست‌های واحد:** `FAM_Phase_5_4_MT5_Validation/validator_audit_v2/test_validate_p54_v2.py` (**۸/۸ PASS**)  
**مانیفست SHA-256:** `FAM_Phase_5_4_MT5_Validation/validator_audit_v2/FAM_Phase_5_4_Validator_V2_SHA256_Manifest.csv`

> **تضمین رعایت محدودیت‌ها:**  
> - **هیچ بک‌تستی اجرا نشده است.**  
> - **هیچ تغییری در سورس اصلی (`FAM_Research_5_0_Fix1.mq5`)، فایل‌های `.set`، سه بیلد ایزوله فاز 5.4، شاخه `main` یا فازهای 5.1، 5.2 و 5.3 ایجاد نشده است.**  
> - کلیه خروجی‌های اصلاح‌شده و ممیزی در زیرپوشه جدید و مستقل `FAM_Phase_5_4_MT5_Validation/validator_audit_v2/` منتشر شده‌اند.

---

## ۱. فهرست ۴ ایراد اعلام‌شده + ۳ ایراد اضافی کشف‌شده در ممیزی مستقل (جمعاً ۷ اصلاح اساسی)

| ردیف | ایراد در نسخه v1 (`scripts/02_...py`) | اثر بالقوه روی ارزیابی ۱۲.۶ ساله | اصلاح انجام‌شده در نسخه v2 (`validator_audit_v2/02_..._v2.py`) | وضعیت تست |
|---|---|---|---|---|
| **۱ (درخواستی)** | استفاده از `hash(metric) % 97` در `repaired_circular_mbb_pair` | در پایتون، تابع داخلی `hash()` با `PYTHONHASHSEED` در هر اجرا تصادفی می‌شود و p-valueها و بازه‌های اطمینان MBB تکرارپذیر نیستند. | حذف کامل `hash()` (تأییدشده با AST scan) و جایگزینی با نگاشت صریح و ثابت `METRIC_SEED_OFFSET` در `deterministic_boot_seed(metric, L)` (`NetPnL:11, Expectancy:23, Stop_Rate:37, PF:53, MaxDD:71`). | **PASS** (`test_01` با دو پردازش مستقل تحت `PYTHONHASHSEED=1` و `987654321`) |
| **۲ (درخواستی)** | ساخت فهرست ماه‌های MBB صرفاً از اجتماع ماه‌های دارای معامله (`set(cand) \| set(ctrl)`) | در صورت نبود معامله در یک ماه در هر دو استراتژی، آن ماه از سری زمانی حذف می‌شد و ساختار همبستگی بلوکی دایره‌ای (`L=1,3,6,12`) تحریف می‌گشت. | جایگزینی با تقویم کامل و پیوسته `build_contiguous_monthly_calendar("2014-01", "2026-08")` (`pd.period_range`, دقیقاً **۱۵۲ ماه متوالی**) و مقداردهی صریح ماه‌های بدون معامله به `0` در `aggregate_monthly_contiguous` + ثبت تعداد ماه‌های صفر حفظ‌شده. | **PASS** (`test_02` با ۳ ماه متوالی بدون معامله مشترک) |
| **۳ (درخواستی)** | محاسبه `MaxDD` به ترتیب ردیف‌های CSV (`SetupID` / ترتیب ورود) به‌جای ترتیب خروج واقعی | در تست واقعی فاز 5.1 روی `T01`، **۳۸ معامله** به ترتیبی متفاوت از `SetupID` بسته شده‌اند؛ ترتیب `SetupID` عدد اشتباه **`$1,082.72`** می‌داد در حالی که مقدار واقعی **`$1,080.89`** است. | پیاده‌سازی `compute_realized_maxdd`: کنترل غیرخالی بودن `CloseTime`/`CloseDT`، مرتب‌سازی قطعی با `["CloseDT", "SetupID"]` (`mergesort`)، محاسبه `MaxDD_Realized_CloseDT_USD`، `MaxDD_Realized_CloseDT_Pct`، زمان قله/دره و شمارش `OutOfOrder_CloseDT_vs_SetupID`. | **PASS** (`test_03` روی معاملات همپوشان + تطابق `$1,080.89` با `diff = $0.00` روی دیتای واقعی فاز 5.1) |
| **۴ (درخواستی)** | تطبیق Freed-Slot صرفاً بر اساس `(SignalTime, Direction)` بدون بررسی یکتایی | امکان ادغام اشتباه یا دوتایی در سیگنال‌های هم‌زمان و نبود کنترل هم‌راستایی کامل موتور واگرایی بین ۳ اجرا. | پیاده‌سازی `validate_signal_id_integrity` و `compute_freed_slot_telemetry`: تطبیق `one_to_one` صرفاً روی `SignalID` صحیح و یکتا، کنترل برابری کامل مجموعه `SignalID` بین کنترل و کاندیدا، راستی‌آزمایی `(SignalTime, Direction, PivotKeys)` روی ۱۰۰٪ سیگنال‌ها، و تفکیک معاملات `EOT_OPEN`/سانسورشده از سود تحقق‌یافته Freed-Slot. | **PASS** (`test_04` شامل سیگنال‌های هم‌زمان، تکرار `SignalID`، نبود تساوی مجموعه و خطای هویت) |
| **۵ (کشف مستقل)** | عدم سازگاری regexهای پارس ژورنال MT5 v1 با فرمت واقعی `20261225.log` (Build 6410، ۲۷۰ مگابایت UTF-16LE) | regex قدیمی (`ticks processed`) روی لاگ واقعی فاز 5.1 مقدار `None` برمی‌گرداند و خواندن یک‌جا کل فایل ۲۷۰ مگابایتی را در RAM دیکود می‌کرد. | بازنویسی استریم‌شده `parse_mt5_tester_log_file` با تشخیص خودکار BOM/UTF-16LE و استخراج دقیق `symbol=XAUUSD`, `period=M1`, `broker_server=LiteFinance-MT5-Demo`, `agent_build=6410`, `ticks_generated=556507598`, `bars_generated=4131559`, `initial_deposit=100000.0`, `leverage=1:100`, `effective_start=2014.01.03 00:00`, `test_passed`, `Margin Call`, `Stop Out`, `Fatal Error`. | **PASS** (`test_07` روی فیکسچر UTF-16LE و روی فایل واقعی ۲۷۰ مگابایتی `20261225.log`) |
| **۶ (کشف مستقل)** | نبود کنترل صریح شمای کامل **۴۵ ستون** `Phase5_SignalGate_*.csv` | در صورت نقص، جابه‌جایی یا کمبود هر یک از ۱۷ ستون جدید فاز 5.4 (مثل `DI_AgainstCount` یا `WouldAllowIfSlotFree`)، خطا به‌موقع متوقف نمی‌شد. | افزودن `P54_SIGNAL_GATE_45_COLUMNS` و `validate_signal_gate_schema(..., strict_p54_45=True)` با بررسی دقیق نام و ترتیب هر ۴۵ ستون و تطابق زنده با هر سه سورس `.mq5` فاز 5.4. | **PASS** (`test_05` تأیید ۴۵/۴۵ ستون روی هر سه بیلد `.mq5`) |
| **۷ (کشف مستقل)** | جداسازی ناقص معاملات سانسورشده (در v1 فقط `FinalEvent in {'TP','STOP'}` چک می‌شد و ستون‌های `IsCensored`, `IsFinalized`, `CensorReason`, `CloseDT` بررسی نمی‌شدند) | احتمال نشت ردیف‌های دارای `IsCensored=1` یا `IsFinalized=0` یا فاقد `CloseDT` به سود تحقق‌یافته، MaxDD یا MBB. | پیاده‌سازی `partition_realized_vs_censored` با شرط ۵گانه هم‌زمان (`FinalEvent in {'TP','STOP'}` و `IsCensored==0` و `IsFinalized==1` و `CensorReason` خالی و `CloseDT` معتبر) و گزارش جداگانه `EOT_Open_Setups` و `Censored_Or_Excluded_Setups`. | **PASS** (`test_06` با تزریق `EOT_OPEN`، سانسور دستی و ردیف ناتمام) |

---

## ۲. دروازه کنترل ۲ (`T01_CONTROL` vs فاز 5.1 `T01`) با تلورانس‌های از پیش تعیین‌شده

در نسخه v2 تابع `evaluate_t01_control_parity_gate` با مرجع قفل‌شده فاز 5.1 (`PHASE51_T01_REF`) و تلورانس‌های صریح (`T01_CONTROL_PARITY_TOLERANCES`) پیاده‌سازی و روی فایل‌های واقعی فاز 5.1 (به‌صورت فقط-خواندنی، بدون اجرای بک‌تست) راستی‌آزمایی شد:

| شاخص کنترلی | مرجع واقعی فاز 5.1 (`T01`) | خروجی اسکریپت v2 روی آرشیو فاز 5.1 | اختلاف (`diff`) | تلورانس مجاز از پیش تعیین‌شده (`±`) | وضعیت |
|---|---|---|---|---|---|
| `raw_signals` | `7,637` | `7,637` | `0` | `0` (دقیق) | **PASS** |
| `opened_setups` | `2,152` | `2,152` | `0` | `0` (دقیق) | **PASS** |
| `completed_setups` (تحقق‌یافته) | `2,151` *(۱ مورد `EOT_OPEN` جدا شد)* | `2,151` | `0` | `0` (دقیق) | **PASS** |
| `completed_stops` | `25` | `25` | `0` | `0` (دقیق) | **PASS** |
| `completed_net_usd` | `+$1,446.87` | `+$1,446.87` | `$0.00` | `±$0.05` | **PASS** |
| `completed_pf` | `1.182976` | `1.182976` | `0.000000` | `±0.0005` | **PASS** |
| `completed_maxdd_closedt_usd` | `$1,080.89` *(بر اساس `CloseDT`)* | `$1,080.89` | `$0.00` | `±$0.05` | **PASS** |
| `ticks_generated` | `556,507,598` | `556,507,598` | `0` | `0` (دقیق) | **PASS** |
| `bars_generated` | `4,131,559` | `4,131,559` | `0` | `0` (دقیق) | **PASS** |

علاوه بر این، آزمون متقاطع Freed-Slot بر اساس `SignalID` بین آرشیوهای واقعی فاز 5.1 (`T01` و `T02`، صرفاً خواندنی) نیز اجرا شد و هم‌راستایی کامل **`7,637 / 7,637`** سیگنال (`SignalID_Identity_Verified = True`, `Unmatched = 0`) را تأیید کرد.

---

## ۳. خلاصه اجرای تست‌های واحد (`test_validate_p54_v2.py`)

```text
python -m unittest -v FAM_Phase_5_4_MT5_Validation/validator_audit_v2/test_validate_p54_v2.py
----------------------------------------------------------------------
test_01_deterministic_seed_no_hash_and_cross_pythonhashseed ... ok
test_02_contiguous_monthly_calendar_preserves_zero_trade_months ... ok
test_03_realized_maxdd_strictly_ordered_by_closedt ... ok
test_04_freed_slot_strict_signalid_uniqueness_and_identity ... ok
test_05_45_column_schema_matches_all_3_mq5_builds ... ok
test_06_eot_open_and_censored_trades_strictly_excluded ... ok
test_07_real_phase51_mt5_journal_format_and_live_log ... ok
test_08_t01_control_parity_gate_tolerances_and_real_phase51_reproduction ... ok
----------------------------------------------------------------------
Ran 8 tests in 22.129s — OK
```

همچنین گارد CLI تأیید شد که بدون ارائه هر ۳ مسیر واقعی (`--t01-dir`, `--h5a-dir`, `--h4a-dir`) از اجرا امتناع می‌کند (`exit=2`).

---

## ۴. جمع‌بندی آمادگی پیش از شروع بک‌تست‌های ۱۲.۶ ساله

اسکریپت **`02_validate_p54_real_mt5_outputs_v2.py`** تمامی ۴ اصلاح درخواستی و ۳ مورد سخت‌سازی تکمیلی (ژورنال واقعی Build 6410، شمای کامل ۴۵ ستون، تفکیک ۵گانه `EOT_OPEN`/سانسور، و دروازه تلورانس `T01_CONTROL`) را با **۸/۸ تست واحد PASS** و **۰.۰۰ خطا روی آرشیو واقعی فاز 5.1** پشت سر گذاشته است. تمامی فایل‌های این زیرپوشه به همراه هش‌های SHA-256 در `FAM_Phase_5_4_Validator_V2_SHA256_Manifest.csv` ثبت شده‌اند.
