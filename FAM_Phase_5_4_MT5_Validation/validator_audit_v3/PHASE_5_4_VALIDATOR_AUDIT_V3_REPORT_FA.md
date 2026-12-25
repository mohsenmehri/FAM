# گزارش ممیزی نهایی و سخت‌سازی Fail-Closed اسکریپت اعتبارسنجی فاز 5.4 (`validator_audit_v3`)

**تاریخ ممیزی:** 2026-12-15  
**شاخه گیت:** `arena/a9d26105-fam`  
**مسیر انتشار:** `FAM_Phase_5_4_MT5_Validation/validator_audit_v3/`  
**اسکریپت اصلاح‌شده (Strictly Fail-Closed):** `02_validate_p54_real_mt5_outputs_v3.py`  
**تست‌های واحد و تزریق خطا (قابل حمل):** `test_unit_fixtures_v3.py`  
**تست‌های سازگاری آرشیو واقعی فاز 5.1 (جداشده با SKIP صریح):** `test_real_phase51_compat_v3.py`  
**اجراکننده ساختاریافته تست‌ها و خروجی شمارش PASS/FAIL/SKIP:** `run_all_tests_v3.py` و `test_execution_summary_v3.json`  
**مانیفست SHA-256:** `FAM_Phase_5_4_Validator_V3_SHA256_Manifest.csv`

> **تضمین کامل محدودیت‌ها:**  
> - **هیچ بک‌تستی اجرا نشده است.**  
> - **هیچ تغییری در سورس اصلی (`FAM_Research_5_0_Fix1.mq5`)، فایل‌های `.set`، سه بیلد ایزوله (`P54_T01_CONTROL`, `P54_H5A_DI_LE5`, `P54_H4A_CONDGANN`)، زیرپوشه `validator_audit_v2/`، شاخه `main` یا فازهای 5.1، 5.2 و 5.3 داده نشده است.**

---

## ۱. برطرف شدن هر ۳ ایراد باقی‌مانده از v2 (+ یک ایراد مرزی کشف‌شده در تست کنترل مثبت)

| ردیف | ایراد باقی‌مانده در v2 | اصلاح قطعی در v3 (`02_validate_p54_real_mt5_outputs_v3.py`) | تست اثبات |
|---|---|---|---|
| **۱** | وجود پیش‌فرض‌های permissive (`pd.Series(True)`) در `partition_realized_vs_censored` هنگام نبود ستون‌های `IsCensored`, `IsFinalized`, `CensorReason` | اجباری‌سازی هر ۷ ستون کلیدی `REQUIRED_LABEL_COLUMNS = ("SetupID", "FinalEvent", "CloseTime", "FinalProfit", "IsCensored", "IsFinalized", "CensorReason")`. نبود هر یک از این ستون‌ها — یا وجود مقدار `null` یا غیرباینری (خارج از `{0, 1}`) در `IsCensored` و `IsFinalized` — بلافاصله `ValueError` تولید کرده و اجرا را Fail-Closed متوقف می‌کند. | `test_06_partition_mandatory_columns_no_permissive_fallback` + `test_fc_07` (تک‌تک ستون‌ها حذف و آزموده شدند) |
| **۲** | خروج با کد `0` و تولید CSVهای گزارش مقایسه در v2 حتی هنگام شکست دروازه‌ها | پیاده‌سازی موتور کاملاً Fail-Closed در `run_validation_pipeline` روی ۴ دروازه اجباری (`Gate 1`: محیط/تیک/بار/Test Passed/صفر Fatal Error؛ `Gate 2`: `T01_CONTROL` Parity در ۹ شاخص؛ `Gate 3`: شمای ۴۵ ستونی + تطابق سه‌طرفه `SetupID` بین `SignalGate`/`Labels`/`R35D` بدون معامله یتیم + صفر `NaN` خام؛ `Gate 4`: هم‌راستایی کامل `SignalID` و Freed-Slot بدون مورد نامتطابق). در صورت شکست هر دروازه یا بروز خطا، تمام فایل‌های مقایسه (`01_*`، `02_*`، `03_*`، `04_*`) تولید **نمی‌شوند** (و هر خروجی قدیمی پاک می‌شود)، صرفاً `00_FAIL_CLOSED_AUDIT_BLOCKED.json` با `"comparison_report_authorized": false` ثبت شده و برنامه با کد خروج غیرصفر (`exit 1` یا `exit 2`) متوقف می‌شود. | ۱۰ تست کامل تزریق خطا (`test_fc_00 .. test_fc_09`) شامل تست مستقیم CLI با `subprocess` |
| **۳** | آمیختگی تست‌های آرشیو واقعی فاز 5.1 با تست‌های فیکسچر و احتمال `PASS` کاذب در نبود آرشیو واقعی | تفکیک کامل به دو فایل مستقل: `test_unit_fixtures_v3.py` (فیکسچرهای قابل حمل) و `test_real_phase51_compat_v3.py` با دکوراتور صریح `@unittest.skipUnless(...)`. در صورت نبود آرشیو واقعی، هر ۳ تست به‌طور صریح **`SKIP`** گزارش می‌شوند نه `PASS`. همچنین `run_all_tests_v3.py` شمارش جداگانه `PASS / FAIL / ERROR / SKIP` را ثبت و مسیر `SKIP` را با مسیر ناموجود به‌صورت تجربی راستی‌آزمایی می‌کند. | `run_all_tests_v3.py` + `test_execution_summary_v3.json` |
| **۴ (کشف تکمیلی)** | خطای `IndexError` در `np.percentile` درون `repaired_circular_mbb_pair` وقتی کاندیدا در زیرمجموعه یا نمونه بوت‌استرپ صفر معامله زیان‌ده (`gl == 0`) داشت + هشدار تقسیم بر صفر `np.where` | جایگزینی با `np.divide(..., where=...)` (حذف کامل `RuntimeWarning`) و مدیریت ایمن حالت `gl == 0` (`PF` تعریف‌نشده -> `None` بدون کرش و بدون شکستن `holm_adjust`). | `test_fc_00` + `test_01` (اجرای بدون حتی یک Warning) |

---

## ۲. جدول کامل نتایج تست‌ها با تفکیک دقیق `PASS / FAIL / ERROR / SKIP`

اجرای اسکریپت `run_all_tests_v3.py` (`test_execution_summary_v3.json`):

| مجموعه تست (Suite) | فایل | تعداد کل | `PASS` | `FAIL` | `ERROR` | `SKIP` | توضیح |
|---|---|---:|---:|---:|---:|---:|---|
| **Suite A — تست‌های واحد و تزریق خطای Fail-Closed (قابل حمل)** | `test_unit_fixtures_v3.py` | 18 | **18** | **0** | **0** | **0** | مستقل از `/tmp`؛ شامل ۸ تست واحد هسته + ۱۰ تست کامل End-to-End و CLI تزریق خطا |
| **Suite B — سازگاری با آرشیو واقعی فاز 5.1 (با حضور آرشیو)** | `test_real_phase51_compat_v3.py` | 3 | **3** | **0** | **0** | **0** | بررسی خواندنی ژورنال ۲۷۰MB واقعی `20261225.log`، بازتولید دقیق `T01` (`$1,446.87`، `MaxDD CloseDT $1,080.89`، `0` یتیم در `2,152` ستاپ) و تطابق `7,637/7,637` `SignalID` بین `T01` و `T02` |
| **جمع کل در محیط فعلی (Default Env)** | **Suite A + Suite B** | **21** | **21** | **0** | **0** | **0** | تمام ۲۱ تست با ۰ خطا و ۰ هشدار پاس شدند |
| **Suite B-SkipProof — راستی‌آزمایی نبود آرشیو واقعی** | `test_real_phase51_compat_v3.py` با `FAM_REAL_PHASE51_DIR=/nonexistent...` | 3 | **0** | **0** | **0** | **3** | اثبات قطعی: در نبود آرشیو واقعی، هر ۳ تست **صریحاً `SKIP`** می‌شوند و هیچ `PASS` کاذبی صادر نمی‌گردد |

---

## ۳. پوشش کامل سناریوهای تزریق خطای Fail-Closed (`test_fc_00 .. test_fc_09`)

در هر یک از سناریوهای خطای زیر تأیید شد که: (الف) کد خروج غیرصفر است (`exit_code != 0`)، (ب) هیچ‌یک از ۴ فایل گزارش نهایی (`01_*`, `02_*`, `03_*`, `04_*`) ساخته **نمی‌شود**، و (ج) فایل `00_FAIL_CLOSED_AUDIT_BLOCKED.json` با `"comparison_report_authorized": false` و نام دقیق دروازه شکست‌خورده تولید می‌شود:

1. `test_fc_00`: کنترل مثبت (۳ اجرای تمیز ۴۵ ستونه با تمام دروازه‌های پاس‌شده) ← `exit 0`، تولید هر ۴ فایل، `comparison_report_authorized = true` و `live_approval = NO_LIVE_APPROVAL`.
2. `test_fc_01`: اختلاف ۱ تیک بین اجراها (`ticks_generated` در H5a تغییر کرد) ← **FAIL-CLOSED (`exit 1`)**.
3. `test_fc_02`: نبود خط `Test passed in ...` در ژورنال H4a ← **FAIL-CLOSED (`exit 1`)**.
4. `test_fc_03`: تزریق خطای مهلک زمان اجرا (`array out of range`) در ژورنال H5a ← **FAIL-CLOSED (`exit 1`)**.
5. `test_fc_04`: انحراف `+$0.50` در سود خالص `T01_CONTROL` (خارج از تلورانس `±$0.05`) ← **FAIL-CLOSED (`exit 1`)**.
6. `test_fc_05`: تغییر جهت یک `SignalID` و حذف یک `SignalID` بین اجراها (عدم تطابق سیگنال‌ها) ← **FAIL-CLOSED (`exit 1`)**.
7. `test_fc_06`: تزریق معامله یتیم در `RX_*_Labels.csv` (`SetupID=999` بدون `OPENED`) و حذف `SetupID=2` از `FAM_R35D` (شکست تطابق سه‌طرفه `SetupID`) ← **FAIL-CLOSED (`exit 1`)**.
8. `test_fc_07`: حذف تک‌تک ستون‌های اجباری `IsCensored`, `IsFinalized`, `CensorReason`, `CloseTime`, `FinalProfit` از `RX_*_Labels.csv` ← **FAIL-CLOSED (`exit 1`) در هر ۵ حالت**.
9. `test_fc_08`: تزریق `NaN` در `DI_AgainstCount` روی ردیف `BYPASSED` (باز ماندن شکاف `NOT_LOGGED_FOR_UNOPENED`) ← **FAIL-CLOSED (`exit 1`)**.
10. `test_fc_09`: اجرای واقعی CLI با `subprocess` (نبود آرگومان ← `exit 2`؛ شکست دروازه ← `exit 1` و صفر فایل مقایسه روی دیسک).

---

## ۴. جمع‌بندی وضعیت پیش از شروع بک‌تست‌های ۱۲.۶ ساله

کلیه موارد ممیزی‌شده در `validator_audit_v3` با موفقیت کامل بسته شده و هش SHA-256 تمامی فایل‌های `validator_audit_v3` و فایل‌های مرجع دست‌نخورده در `FAM_Phase_5_4_Validator_V3_SHA256_Manifest.csv` ثبت و تأیید شده است. تا زمان اعلام تأیید نهایی شما، هیچ اجرای MT5 شروع نخواهد شد.
