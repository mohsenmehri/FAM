# گزارش بازبینی و ترمیم معماری و آماری اسکریپت اعتبارسنجی فاز ۵.۴ (`Validator Audit v4`)

> **شاخه کاری:** `arena/a9d26105-fam` (شاخه `main` مطلقاً دست‌نخورده است)  
> **مسیر بسته جدید:** `FAM_Phase_5_4_MT5_Validation/validator_audit_v4/`  
> **وضعیت اجرا:** `PRE_EXECUTION_VALIDATOR_V4_READY — HALTED_PENDING_FINAL_USER_APPROVAL`  
> **اجرای بکتست MT5:** **صفر** (هیچ بکتستی اجرا نشده و تا تأیید نهایی کاربر متوقف می‌ماند)  
> **وضعیت عدم تغییر اقلام قبلی:** اصل کد `FAM_Research_5_0_Fix1.mq5`، فایل‌های `.set`، هر ۳ بیلد ایزوله فاز ۵.۴، اسکریپت `v1`، پوشه `validator_audit_v2/` و پوشه `validator_audit_v3/` بایت‌به‌بایت بدون تغییر حفظ شده‌اند (اثبات‌شده در `FAM_Phase_5_4_Validator_V4_SHA256_Manifest.csv`).

---

## ۱. خلاصه اجرایی و پوشش کامل ۴ یافته بازبینی مستقل روی `v3`

در بازبینی مستقیم `validator_audit_v3`، **۳ نقص معماری** و **۱ نقص آماری** شناسایی شد. نسخه `validator_audit_v4` هر ۴ مورد را به‌صورت کامل برطرف کرده، تمام تضمین‌ها و تست‌های `v2` و `v3` را حفظ نموده، و با **۲۹ تست خودکار** (`29/29 PASS` در محیط پیش‌فرض با آرشیو واقعی فاز ۵.۱ و `PASS=0 / SKIP=3` در تست اثبات Skip در نبود آرشیو) بدون حتی یک هشدار (`0 warnings`) تأیید شده است:

| ردیف | یافته بازبینی مستقل (`v3`) | علت ریشه‌ای در `v3` | اصلاح انجام‌شده در `v4` (`02_validate_p54_real_mt5_outputs_v4.py`) | پوشش تست (Positive + Fault Injection) |
|---:|---|---|---|---|
| **۱** | **عدم اتمیک بودن خروجی (`Non-Atomic Output`)** | `v3` فایل‌های `01_*` و `02_*` را پیش از اجرای `MBB` و `Holm` روی دیسک می‌نوشت؛ در صورت بروز خطا در مراحل بعد، گزارش مقایسه‌ای ناقص روی دیسک باقی می‌ماند. | **اجرای کاملاً دو-مرحله‌ای اتمیک (`Phase A: In-Memory Compute & Serialize` ← `Phase B: Atomic os.replace`):** کل گیت‌های ۱ تا ۴، تمام شبیه‌سازی‌های `Circular MBB`، تمام تعدیل‌های `Holm` و تبدیل بافری همه فایل‌های CSV/JSON در حافظه انجام می‌شود. در صورت شکست هر گیت یا هر استثنا (از جمله در `MBB`، `Holm` یا حتی خطای دیسک میان انتشار فایل‌ها)، تمام فایل‌های `01_*..04_*` پاک/Roll-back شده و **تنها** `00_FAIL_CLOSED_AUDIT_BLOCKED.json` نوشته می‌شود و کد خروج `1` برمی‌گردد. | `test_fc_00`, `test_v4_01` (استثنای MBB + پاک‌سازی فایل کهنه), `test_v4_02` (استثنای Holm), `test_v4_07` (خطای I/O میان انتشار فایل #۳ و rollback کامل) |
| **۲** | **نبود پین محیط اجرایی (`Environment Pinning`)** | گیت ۱ در `v3` فقط تساوی مقادیر بین ۳ اجرا را بررسی می‌کرد و `is_debug_build` را مسدود نمی‌کرد؛ اگر هر ۳ اجرا روی بروکر/بیلد/تاریخ/مدلینگ غلط یا باینری Debug اجرا می‌شدند، عبور می‌کردند. | تعریف صریح دیکشنری ثابت `EXPECTED_MT5_ENVIRONMENT` و اعمال در `evaluate_gate1_environment_and_logs`: پین اجباری `broker_server="LiteFinance-MT5-Demo"`، `agent_build=6410`، `symbol="XAUUSD"`، `period="M1"`، `modeling="generating based on real ticks"`، `100000.0 USD`، `leverage="1:100"`، `effective_start_time="2014.01.03 00:00"`، `history_sync_range` و `ticks_sync_range="2014.01.01 to 2026.08.20"`، و **`allow_debug_build=False`** (`is_debug_build is False`). علاوه بر این، تساوی سه‌جانبه `ticks_generated` و `bars_generated` نیز همچنان اجباری است. | `test_v4_03` (۱۱ زیرتست تزریق خطای یکسان روی هر ۳ اجرا) + `test_real_p51_01` (اثبات شناسایی واقعی `is_debug_build=True` روی لاگ ۲۵۹ مگابایتی واقعی فاز ۵.۱!) |
| **۳** | **ناقص بودن قرنطینه Forward بین ۳ جدول (`Forward Quarantine`)** | `v3` تنها `Phase5_SignalGate` را با برش `SignalDT < 2026-08-21` جدا می‌کرد؛ بنابراین `SetupID`های بازه Forward در `RX_*_Labels` و `FAM_R35D` باقی می‌ماندند و به‌غلط به عنوان Cohort Orphan گزارش و مسدود می‌شدند. | تابع جدید `partition_cohort_and_forward_tables` با برش یکسان (`SignalDT >= 2026-08-21`) هر ۳ جدول `Phase5_SignalGate`، `RX_*_Labels` و `FAM_R35D` را هم‌زمان به دو پارتیشن مجزای `Cohort` و `Forward` تفکیک می‌کند (با بررسی عدم تلاقی `SetupID`). تناظر سه‌جانبه (`3-way SetupID bijection`) به‌صورت مستقل هم روی `Cohort` و هم روی `Forward` ممیزی می‌شود؛ ردیف‌های Forward جداگانه شمارش و با `Forward_Sample_Status` گزارش می‌شوند و مطلقاً وارد PnL/MBB کوهورت یا آمار Orphan کوهورت نمی‌شوند. | `test_v4_04` (کنترل مثبت با ردیف‌های Forward در هر ۳ جدول و سود `$9999+` بدون نشت و بدون Orphan غلط), `test_v4_05` (تزریق خطای Orphan در Forward + تزریق خطای Orphan واقعی در Cohort هم‌زمان با وجود Forward معتبر) |
| **۴** | **کوچک‌سازی خاموش خانواده در Holm (`Holm Adjustment`)** | `v3` فرضیه‌های `NOT_ESTIMABLE` (مانند `PF` در نبود زیان) را حذف و اندازه خانواده را به `m = len(sub)` کاهش می‌داد که منجر به تعدیل ضد-محافظه‌کارانه سایر p-valueها می‌شد. | تابع جدید `holm_adjust_with_policy` هرگز اندازه خانواده را به‌صورت خاموش کاهش نمی‌دهد. سیاست پیش‌فرض `PRESERVE_FULL_FAMILY_CONSERVATIVE` اندازه کامل خانواده برنامه‌ریزی‌شده (`M_planned`) را در ضریب `(M_planned - rank)` حفظ می‌کند (معادل درنظرگرفتن بدترین حالت محافظه‌کارانه `p = 1.0` برای فرضیه‌های `NOT_ESTIMABLE`) و ستون‌های صریح `Holm_Policy`، `Holm_Family_M_Planned`، `Holm_Family_M_Estimable`، `Holm_Family_M_NotEstimable`، `Estimability_Status`، `Estimability_Reason` و `Holm_Status` را ثبت می‌کند. همچنین سیاست سخت‌گیرانه اختیاری `--holm-policy FAIL_CLOSED_ON_NOT_ESTIMABLE` در صورت وجود هر فرضیه غیرقابل‌برآورد کل گزارش را Fail-Closed مسدود می‌کند. | `test_09` (تست ریاضی ضریب `4` و `3` به جای `2` و `1` + رد `p < 0` یا `p > 1`), `test_v4_06` (کنترل مثبت روی کاندیدای بدون زیان با `M_planned=8, M_estimable=6, M_not_estimable=2` + تزریق خطا تحت `FAIL_CLOSED_ON_NOT_ESTIMABLE`) |

---

## ۲. شفافیت کامل نتایج اجرای تست‌ها (`PASS / FAIL / ERROR / SKIP`)

گزارش ماشینی دقیق اجرای تست‌ها در فایل `test_execution_summary_v4.json` ذخیره شده است. اجرای کل مجموعه با فرمان `/tmp/fam_p53_venv/bin/python -B -W default FAM_Phase_5_4_MT5_Validation/validator_audit_v4/run_all_tests_v4.py` با **۰ خطا و ۰ هشدار** انجام شد:

| مجموعه تست (`Suite`) | فایل تست | `TOTAL` | `PASS` | `FAIL` | `ERROR` | `SKIP` | وضعیت |
|---|---|---:|---:|---:|---:|---:|---|
| **Suite A** — تست‌های واحد، تضمین‌های `v3` و تست‌های ۴گانه `v4` (کاملاً پرتابل) | `test_unit_fixtures_v4.py` | **26** | **26** | **0** | **0** | **0** | `OK` |
| **Suite B** — تست‌های سازگاری با آرشیو واقعی MT5 فاز ۵.۱ (`T01/T02` و لاگ `259 MB`) | `test_real_phase51_compat_v4.py` | **3** | **3** | **0** | **0** | **0** | `OK` |
| **مجموع کل در محیط با آرشیو واقعی** | `run_all_tests_v4.py` | **29** | **29** | **0** | **0** | **0** | `ALL_OK` |
| **Suite B Absent-Archive SkipProof** (اجرای زیرفرایند با مسیر ناموجود برای اثبات نبود False-PASS) | `test_real_phase51_compat_v4.py` | **3** | **0** | **0** | **0** | **3** | `SKIP_PROVEN` |

### فهرست تفکیکی ۲۹ تست اجراشده:
- **تست‌های واحد پایه (۹ تست — همه ۸ تست `v3` + تست جدید `Holm`):**
  - `test_01`: اثبات AST-based نبود `hash()` و یکسان‌بودن بیت‌به‌بیت MBB زیر `PYTHONHASHSEED=1` و `987654321`
  - `test_02`: تقویم پیوسته ۱۵۲ ماهه (`2014-01..2026-08`) و حفظ ماه‌های بدون معامله
  - `test_03`: محاسبه `Realized MaxDD` منحصراً بر اساس ترتیب واقعی `CloseDT`
  - `test_04`: تطبیق `Freed-Slot` صرفاً روی `SignalID` یکتا و تفکیک `Completed` از `EOT_OPEN`
  - `test_05`: تطابق دقیق اسکیما ۴۵ ستونی `Phase5_SignalGate` با هر ۳ فایل `.mq5` فاز ۵.۴
  - `test_06`: الزام سخت‌گیرانه ۷ ستون حیاتی در `partition_realized_vs_censored` (بدون هیچ مقدار پیش‌فرض مجاز)
  - `test_07`: حذف قطعی `EOT_OPEN` و ردیف‌های سانسور/نهایی‌نشده از Realized PnL
  - `test_08`: پارس لاگ `UTF-16LE` بیلد `6410`
  - `test_09` *(جدید v4)*: اثبات ریاضی `holm_adjust_with_policy` برای حفظ `M_planned` در حالت محافظه‌کارانه و خطادادن در حالت `FAIL_CLOSED_ON_NOT_ESTIMABLE` و p-value نامعتبر
- **تست‌های Fail-Closed منتقل‌شده از `v3` (۱۰ تست):**
  - `test_fc_00` (کنترل مثبت کامل و نبود فایل `.tmp_*` باقی‌مانده) تا `test_fc_09` (عدم تطابق تیک، نبود `Test passed`، خطای Fatal، نقض هم‌ترازی کنترل T01، انحراف هویت `SignalID`، وجود `SetupID` یتیم، حذف هر یک از ستون‌های اجباری Label، `NaN` در `DI_AgainstCount` برای سیگنال‌های بازنشده، و کد خروج غیرصفر CLI)
- **تست‌های اختصاصی ۴ یافته `v4` (۷ تست — شامل Positive Control و Fault Injection):**
  - `test_v4_01`: تزریق `RuntimeError` داخل `repaired_circular_mbb_pair` با پیش‌کاشت فایل‌های کهنه `01_*..04_*` ← پاک‌سازی کامل و باقی‌ماندن تنها `00_FAIL_CLOSED_AUDIT_BLOCKED.json`
  - `test_v4_02`: تزریق `RuntimeError` داخل `holm_adjust_with_policy` ← صفر فایل مقایسه‌ای روی دیسک
  - `test_v4_03`: ۱۱ زیرتست پین محیطی وقتی **هر ۳ اجرا** مقدار اشتباه یکسان دارند (`wrong_broker`, `wrong_build`, `wrong_symbol`, `wrong_period`, `wrong_modeling`, `wrong_deposit`, `wrong_leverage`, `wrong_effective_start`, `wrong_history_range`, `wrong_ticks_range`, `debug_ex5_build`) ← هر ۱۱ مورد `FAIL_CLOSED_BLOCKED`
  - `test_v4_04`: کنترل مثبت قرنطینه یکپارچه Forward در هر ۳ جدول با سود `$9999+` ← `exit_code=0`، `Orphan_Setup_Count=0`، `Net_PnL_USD=60.0` (صفر نشت Forward)، و ثبت دقیق آمار `Forward_Quarantined_*`
  - `test_v4_05`: تزریق دو خطای تفکیک‌شده: (الف) `SetupID` یتیم در بازه Forward (`forward_quarantine_3way_bijection_ok_FAILED`) و (ب) `SetupID` یتیم واقعی در Cohort هم‌زمان با وجود Forward معتبر (`zero_cohort_orphan_setups_FAILED`) ← هر دو `FAIL_CLOSED_BLOCKED`
  - `test_v4_06`: کاندیدای بدون زیان (`PF = NOT_ESTIMABLE`): (الف) تحت سیاست `PRESERVE_FULL_FAMILY_CONSERVATIVE` ← `exit_code=0` با `Holm_Family_M_Planned=8, Estimable=6, NotEstimable=2`؛ (ب) تحت `FAIL_CLOSED_ON_NOT_ESTIMABLE` ← `exit_code=1` و صفر فایل مقایسه‌ای
  - `test_v4_07`: تزریق خطای `OSError` حین انتشار اتمیک فایل سوم پس از نوشتن فایل‌های اول و دوم ← Roll-back کامل تمام فایل‌های مقایسه‌ای و باقی‌ماندن تنها `00_FAIL_CLOSED_AUDIT_BLOCKED.json`
- **تست‌های سازگاری واقعی فاز ۵.۱ (`Suite B` — ۳ تست):**
  - `test_real_p51_01`: پارس لاگ واقعی `259 MB` (`UTF-16LE` بیلد `6410`) و اثبات این‌که `v4` هر ۱۵ شرط پین محیطی را روی لاگ واقعی تأیید کرده و هم‌زمان `is_debug_build=True` بودن باینری Debug فاز ۵.۱ را دقیقاً کشف و تحت پین Release فاز ۵.۴ مسدود می‌کند!
  - `test_real_p51_02`: بازتولید دقیق `T01` (`$1,446.87`، `CloseDT MaxDD = $1,080.89`، `38` خروج خارج از ترتیب، `2,152` تناظر سه‌جانبه، `0` یتیم، `0` ردیف Forward)
  - `test_real_p51_03`: اثبات تطابق ۱۰۰٪ `7,637 / 7,637` شناسه `SignalID` بین `T01` و `T02` واقعی فاز ۵.۱ با `0` عدم تطابق

---

## ۳. اثبات عدم تغییر اقلام محافظت‌شده (`SHA-256 Manifest`)

فایل `FAM_Phase_5_4_MT5_Validation/validator_audit_v4/FAM_Phase_5_4_Validator_V4_SHA256_Manifest.csv` هش `SHA-256` تمامی اقلام زیر را ثبت و مطابقت کامل با مرجع قبلی را تضمین می‌کند:
1. کد مرجع دست‌نخورده `FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5` و فایل `sets/T01_RSI_30.set`
2. هر ۳ فایل `.mq5` و هر ۳ فایل `.set` مربوط به ۳ بیلد ایزوله فاز ۵.۴ (`P54_T01_CONTROL`, `P54_H5A_DI_LE5`, `P54_H4A_CONDGANN`)
3. اسکریپت `v1` (`scripts/02_validate_p54_real_mt5_outputs.py`)، پوشه `validator_audit_v2/` و پوشه `validator_audit_v3/` (همگی بایت‌به‌بایت بدون تغییر)
4. فایل‌های جدید تولیدشده در `validator_audit_v4/`

---

## ۴. فرمان اجرای اعتبارسنجی پس از تأیید نهایی و اجرای واقعی MT5

> **تذکر حاکمیتی:** تا پیش از صدور تأیید نهایی کاربر، هیچ بکتستی اجرا نمی‌شود. پس از اجرای ۳ بیلد **Release (غیر-Debug)** روی MetaTrader 5 واقعی ویندوز (`LiteFinance-MT5-Demo`، `Build 6410`، `XAUUSD`، `M1`، `Every tick based on real ticks`)، اعتبارسنجی با دستور زیر اجرا خواهد شد:

```bash
python3 FAM_Phase_5_4_MT5_Validation/validator_audit_v4/02_validate_p54_real_mt5_outputs_v4.py \
  --t01-dir /path/to/real_mt5_outputs/P54_T01_CONTROL \
  --h5a-dir /path/to/real_mt5_outputs/P54_H5A_DI_LE5 \
  --h4a-dir /path/to/real_mt5_outputs/P54_H4A_CONDGANN \
  --out-dir FAM_Phase_5_4_MT5_Validation/results_real_mt5 \
  --holm-policy PRESERVE_FULL_FAMILY_CONSERVATIVE
```
