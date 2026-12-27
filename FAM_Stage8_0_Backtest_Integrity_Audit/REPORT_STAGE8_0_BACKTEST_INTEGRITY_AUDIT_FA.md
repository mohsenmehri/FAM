# گزارش ممیزی مستقل و فارنزیک یکپارچگی و کامل‌بودن بک‌تست‌های MT5 — مرحله ۸.۰ (Stage 8.0)

**محدوده و مرجع قطعی ممیزی (Read-Only Forensic Audit):**
- **برنچ منبع داده‌های خام بک‌تست (فقط‌خواندنی):** `origin/main` در کامیت پین‌شده `7f157cce61bc94da6091890d9147d3c452e85864` (مسیر `Div/`)
- **مرجع فریز‌شده Stage 7:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/` در کامیت `0e9c6ebdaa2880feb8e2d6b6d99aca6ccdc3ad8f`
- **مرجع هات‌فیکس Stage 7.1:** `FAM_Stage7_1_Runtime_Hotfix/` در کامیت `d0f47ef7222524e16274d25ac12a7706645eb486`
- **محیط اجرای ممیزی:** اسکریپت‌های مستقل Pure-Stdlib Python در `FAM_Stage8_0_Backtest_Integrity_Audit/scripts/` (بدون هیچ‌گونه تغییر در فایل‌های خام بک‌تست، بدون تغییر در کد Stage 7 / 7.1 و بدون مرج با `main`)
- **اصل حاکم:** `Fail-Closed Audit` — هیچ نتیجه‌ای بر اساس نام پوشه، پیام کامیت یا حافظه پذیرفته نشده و هر حکم صرفاً بر پایه شواهد مستقیم استخراج‌شده از لاگ‌های UTF-16، فایل‌های CSV/JSON، هدر ستون‌ها، هش‌های SHA-256 و بررسی CRC32 صادر شده است.
- **مرزبندی علمی:** این گزارش صرفاً ممیزی **Integrity / Completeness / Parity** (مرحله ۸.۰) است؛ هیچ‌گونه انتخاب برنده، رتبه‌بندی استراتژی، تحلیل علمی-اقتصادی Stage 8.1 یا صدور حکم Go/No-Go نهایی در این سند انجام **نشده** است.

---

## خلاصه اجرایی (Executive Summary)

از مجموع **۱۱ بیلد رسمی Stage 7 / 7.1**:
- **۱۰ پوشه** در `origin/main:Div/` وجود دارد (۲۲ فایل آرشیو، ۳۳۲ فایل استخراج‌شده به حجم کل `8,219,154,418` بایت معادل `8.22 GB`؛ سلامت `CRC32` برای `10/10` آرشیو `OK`) و **۱ بیلد (`S7_HHR2`) به‌طور کامل مفقود (`MISSING`)** است.
- **۰ بیلد** حکم `PASS` بدون قید و شرط دریافت می‌کند؛ زیرا در **هیچ‌یک از ۱۰ آرشیو**، «گزارش رسمی MT5 Strategy Tester به فرمت HTML/XML» (منبع انحصاری **Official MT5 Equity DD** و تایید صریح `Delays: Zero latency`) و فایل‌های `.ex5` / `.mq5` / `.set` / `Compile Log` آپلود نشده است.
- **۹ بیلد** (هر ۹ اجرای انجام‌شده روی **Machine B**: یعنی `S7_R1_REFERENCE` + ۸ بیلد Stage 7.1 شامل `S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HB4_STEAM`, `S7_HC6_STEAM`, `S7_HB1_NO_DBPS`, `S7_HB5_T01_SOFT`) حکم **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** می‌گیرند:
  - هر **۸ بیلد Stage 7.1** از نظر اجرای معاملات، هات‌فیکس 24/24 EMA (`S7Hotfix=7.1|MainEffTF=M1|EMA24Handles=24/24`)، تطابق `245/245` پارامترهای `.set`، تک‌پاس پیوسته `Forward=No` در بازه `2014.01.01 -> 2026.08.21`، صفر خطای Lookahead، صفر اختلاف با `py_eval_stage7_rule` (در `76,370` سطر کل)، صفر رکورد یتیم Join، و یکسانی `100%` محیط Machine B کاملاً سالم هستند و محدودیت آن‌ها **صرفاً نبود فایل‌های خارجی گزارش رسمی HTML/XML و EX5/Compile Log** است.
  - بیلد **`S7_R1_REFERENCE`** نیز از نظر اجرای واقعی معاملات `S4_R1_M14` روی همان Machine B و در همان بازه تک‌پاس کاملاً سالم است (`$0.00` اختلاف Balance و `0` اختلاف قانون)، اما علاوه بر نبود HTML/XML و EX5، به دلیل اجرا با **Stage 7.0** دارای **باگ `PERIOD_CURRENT` در ستون‌های تشخیصی و Counterfactualِ EMA24** (`0/7,637` معتبر) است.
- **۱ بیلد (`S7_R0_CONTROL`)** حکم قطعی **`CONFIG_MISMATCH`** می‌گیرد و برای مقایسه علمی با ۹ بیلد دیگر و نیز برای استفاده به عنوان دیتاست مرجع ۱۱ فیلتر **نامعتبر** است؛ زیرا هم‌زمان به **۵ نقص مستقل و اثبات‌شده** دچار است:
  1. اجرای دوپاسه با **`Forward = 1/2`** و **`ToDate = 2026.12.24`** (تقسیم در `2020.06.28` با **ریست میان‌دوره‌ای حساب به `$100,000`**)،
  2. اجرا روی **سیستم متفاوت (Machine A: `i7-4810MQ` با مشخصات نماد `XAUUSD = 3,880 B`)** به‌جای **Machine B (`i5-11400` با `XAUUSD = 3,720 B`)** که باعث باز شدن **`120/121` معامله‌ای** شده که در هر ۹ بیلد Machine B به‌طور ۱۰۰٪ قطعی در ساعات Rollover رد شده‌اند،
  3. **بازنویسی تخریبی `FILE_COMMON` (`C5 FAIL`)** که در آن پاس ۲ (`1,216` ستاپ `2020–2026`) کل `936` ستاپ پاس ۱ (`2014–2020`) را در ۶ فایل مشترک بی‌تگ پاک و جایگزین کرده است،
  4. اجرا با **Stage 7.0** (بدون هات‌فیکس 7.1) -> `S7_EMAs_Valid = 0/7,637` (`INVALID_EMA_TF_MISMATCH_M1`) و تخریب کامل ستون‌های `S7_WouldPass_HC4/HB4_STEAM/HC6_STEAM`،
  5. نبود گزارش رسمی MT5 HTML/XML و فایل‌های EX5/Compile Log.

| وضعیت نهایی (`Final Verdict`) | تعداد | بیلدها |
|---|---:|---|
| `PASS` | **0** | *(Fail-Closed: هیچ آرشیوی شامل Official MT5 HTML/XML Report و EX5/Compile Log نیست)* |
| `PASS_WITH_DIAGNOSTIC_LIMITATIONS` | **9** | **8 بیلد Stage 7.1 (Machine B):** `S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HB4_STEAM`, `S7_HC6_STEAM`, `S7_HB1_NO_DBPS`, `S7_HB5_T01_SOFT` *(داده معاملاتی و Stage 7.1 کامل؛ فقط HTML/XML و EX5 مفقود)*<br>**1 بیلد Stage 7.0 (Machine B):** `S7_R1_REFERENCE` *(معاملات واقعی R1 کامل؛ علاوه بر HTML/XML و EX5، ستون‌های تشخیصی/CF مربوط به EMA24 خراب است)* |
| `CONFIG_MISMATCH` | **1** | `S7_R0_CONTROL` *(Forward=1/2، ریست `$100k`، Machine A 3,880B، بازنویسی FILE_COMMON، Stage 7.0)* |
| `MISSING` | **1** | `S7_HHR2` *(در کل `origin/main` وجود ندارد)* |
| `FAILED_RUN` / `INCOMPLETE` / `UNVERIFIED` | **0** | — |

---

## وظیفه ۱: ممیزی موجودی پوشه‌ها، سلامت آرشیوها و هش SHA-256

خروجی‌های ماشین‌خوان: `results/01_archive_parts_manifest.csv`، `results/01_extracted_files_sha256_manifest.csv`، `results/01_file_completeness_matrix.csv`، `results/01_archive_inventory_summary.json`.

- **پوشه‌های موجود در `origin/main:Div/`:** دقیقاً ۱۰ پوشه (`S7_R0_CONTROL`, `S7_R1_REFERENCE`, `S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HB4_STEAM`, `S7_HC6_STEAM`, `S7_HB1_NO_DBPS`, `S7_HB5_T01_SOFT`).
- **پوشه مفقود:** `S7_HHR2` در `Div/` و در کل درخت `origin/main@7f157cce61` وجود ندارد.
- **سلامت فشرده‌سازی:** تمام ۲۲ پارت آرشیو (`S7_R0_CONTROL` در ۳ پارت؛ ۹ بیلد دیگر هرکدام در ۲ پارت، جمعاً `979,017,031` بایت فشرده) پس از بازترکیب (`zip -s 0`) و آزمون کامل `zipfile.testzip()` همگی دارای `CRC32_bad = None` (**`10/10 OK`**) بودند و به **۳۳۲ فایل** با حجم کل `8,219,154,418` بایت استخراج شدند.
- **اصالت و عدم تکرار فایل بین اجراها:** هش `SHA-256` تمامی فایل‌های `20261227.log`، `Phase5_SignalGate_*.csv`، `RX_*_Labels.csv`، `RX_*_Features.csv` و `RX_*_Manifest.json` در هر ۱۰ پوشه بررسی شد؛ **هیچ دو بیلدی فایل لاگ، SignalGate یا RX تکراری/کپی‌شده ندارند** (تمامی هش‌ها یکتا). تنها فایل‌های کاملاً هم‌هش در ۹ بیلد Machine B، فایل‌های خام مشترک بازار (`DivergenceCandidates_XAUUSD_*.csv` با `583,387,881 B` و `GannSignal_XAUUSD_*.csv` با `13,678,381 B`) هستند که خود اثبات ریاضی یکسان‌بودن ۱۰۰٪ خوراک تاریخچه قیمتی و کاندیداهای واگرایی در هر ۹ اجرای Machine B است!
- **فایل‌های غیرموجود در کل ۱۰ آرشیو:**
  - `Official_MT5_HTML_XML_Report_Count = 0` در تمام ۱۰ بیلد (فایل‌های `RX_*_DatasetQualityReport.html` موجود در آرشیوها صرفاً گزارش ۴۱۰ بایتی ساخته‌شده توسط خود EA هستند و گزارش رسمی MT5 Strategy Tester نیستند).
  - `EX5_File_Count = 0`، `MQ5_File_Count = 0`، `SET_File_Count = 0`، `CompileLog_Count = 0` در تمام ۱۰ بیلد.

---

## وظیفه ۲: ممیزی نسخه EA اجراشده، کامپایل و اصالت باینری

خروجی ماشین‌خوان: `results/02_journal_version_and_env_parity.csv` و `results/02_journal_all_runs_detail.json`.

بررسی دقیق خطوط لود باینری و هدرهای `PHASE5_INIT` در ۱۰ لاگ UTF-16LE (با کل ۱۲ اجرای ثبت‌شده) سه دسته دقیق و بدون ابهام را آشکار کرد:

| گروه | بیلدها | نام فایل EX5 در لاگ | معماری و حجم لودشده در Agent | تگ runtime در `PHASE5_INIT` | نسخه واقعی اثبات‌شده | وضعیت اثبات هش EX5 |
|---|---|---|---|---|---|---|
| **۱** | `S7_R0_CONTROL` | `Experts\FAM_Stage7_Adaptive_Hybrid.ex5` | `X64`, `2,104,072 bytes` (Release) | *ندارد* (`S7Hotfix=NONE`, `MainEffTF=NONE`, `EMA24Handles=NONE`) | **Stage 7.0** (قبل از هات‌فیکس) | آپلود نشده (فقط بایت‌سایز و لاگ) |
| **۲** | `S7_R1_REFERENCE` | `Experts\FAM_Stage7_Adaptive_Hybrid.ex5` | `AVX2`, `2,104,812 bytes` (Release) | *ندارد* (`S7Hotfix=NONE`, `MainEffTF=NONE`, `EMA24Handles=NONE`) | **Stage 7.0** (قبل از هات‌فیکس) | آپلود نشده (فقط بایت‌سایز و لاگ) |
| **۳-الف** | `S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HB4_STEAM`, `S7_HB5_T01_SOFT` | `Experts\FAM_Stage7_Adaptive_Hybrid.ex5` | `AVX2`, `2,107,778 bytes` (Release؛ `+2,966 B` نسبت به 7.0) | **`S7Hotfix=7.1 \| MainEffTF=M1 \| EMA24Handles=24/24`** | **Stage 7.1** (اثبات مستقیم باینری + Runtime) | آپلود نشده (اثبات غیرمستقیم از سایز `2,107,778 B` + تگ Runtime) |
| **۳-ب** | `S7_HC6_STEAM`, `S7_HB1_NO_DBPS` | `Experts\FAM_Stage7_Adaptive_Hybrid.ex5` | `AVX2`, **کش‌شده در Core 01** (`EX5_LoadedBytes` چاپ نشده) | **`S7Hotfix=7.1 \| MainEffTF=M1 \| EMA24Handles=24/24`** | **Stage 7.1** (اثبات مستقیم Runtime + `7,571/7,637` EMA معتبر) | آپلود نشده (کش داخلی MT5 Agent بین اجراهای متوالی) |

**تاییدهای تکمیلی وظیفه ۲:**
- **خطاهای کامپایل / Debug / Fatal:** هیچ نشانه‌ای از Debug build (`Debug` = False در ۱۰/۱۰) یا خطای `OnInit` / `array out of range` / `invalid pointer` / `zero divide` وجود ندارد (`FatalOrInitErrors = 0` و `Phase5DiagWarns = 0` در هر ۱۰ بیلد).
- **زمان‌بندی واقعی اجرای تست‌ها در تاریخ `2026.12.27`:**
  1. `06:06:16` — `S7_R0_CONTROL` (Machine A، Stage 7.0 X64)
  2. `10:56:15` — `S7_R1_REFERENCE` (Machine B، Stage 7.0 AVX2)
  3. `12:41:56` تا `19:03:29` — به ترتیب ۸ بیلد **Stage 7.1 AVX2** روی Machine B: `S7_HC1` (`12:41`)، `S7_HC4` (`13:18`)، `S7_HB1` (`13:55`)، `S7_HB5` Run#1 لغوشده (`14:32:54–14:33:11`) و Run#2 سالم (`14:33:48`)، `S7_HB4_STEAM` (`15:52`)، `S7_HC6_STEAM` (`16:33`)، `S7_HB1_NO_DBPS` (`17:27`)، `S7_HB5_T01_SOFT` (`18:22–19:03`).
  *(دلیل اجرای `R0` و `R1` با Stage 7.0 این بوده که آن دو تست پیش از کامپایل و نصب هات‌فیکس Stage 7.1 در حدود ساعت ۱۲:۴۱ اجرا شده‌اند.)*

---

## وظیفه ۳: ممیزی ۱۰۰٪ تطابق پارامترهای ورودی (`.set` Diff Audit)

خروجی‌های ماشین‌خوان: `results/02_input_parameter_match_summary.csv` و `results/02_input_parameter_full_diff_245x12.csv`.

تمامی `245` پارامتر ورودی چاپ‌شده در بخش `inputs:` لاگ MT5 برای **هر ۱۲ اجرا/پاس** (شامل هر دو پاس `S7_R0_CONTROL` و هر دو اجرای `S7_HB5`) به‌صورت خودکار در برابر فایل‌های مرجع `.set` در `FAM_Stage7_1_Runtime_Hotfix/sets/` (که از نظر بایتی با `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/sets/` یکسان‌اند) مقایسه شدند:

- **تطابق کلی:** **`EXACT_245_OF_245` در هر ۱۲/۱۲ اجرا/پاس** (`0` پارامتر مغایر، `0` پارامتر مفقود، `0` پارامتر اضافه).
- **جزئیات دقیق ۲۳۳ + ۱۲ پارامتر:** در هر اجرا، **۲۳۳ پارامتر** تطابق رشته‌ای عین‌به‌عین و **۱۲ پارامتر اعشاری** صرفاً تفاوت قالب نمایش عددی MT5 بدون هیچ تغییر مقدار دارند (مثلاً `30.000000` در `.set` در برابر `30.00` یا `30.0` در لاگ، `0.000000` در برابر `0.0`، `-1.318500` در برابر `-1.3185`، `35.000000` در برابر `35.00`).
- **تایید کلیدهای بحرانی در تمام ۱۰ بیلد موجود:**
  - `inp_p5_run_tag`، `inp_p5_ema_filter_mode` و `inp_p5_s7_t01_thresh` در هر ۱۰ بیلد **۱۰۰٪ مطابق با مشخصات رسمی Stage 7** هستند (`Mode 1, 6, 10, 11, 12, 13, 15, 16, 17, 18` و آستانه `-1.3185` برای ۹ بیلد اول و `-0.5` برای `S7_HB5_T01_SOFT`).
  - `inp_p5_s7_enable_diag = true`، `inp_p5_allow_hedging = true`، `inp_use_spread_filter = false`، `inp_use_session_filter = false`، `inp_enable_m1_rebuild = true` و `inp_rx_enable = true` در هر ۱۰ بیلد کاملاً یکسان‌اند.

---

## وظیفه ۴: ممیزی هم‌ترازی محیط MT5 و کشف فارنزیک تفاوت Machine A و Machine B

خروجی‌های ماشین‌خوان: `results/02_journal_version_and_env_parity.csv` و `results/04_machine_a_vs_b_session_parity_proof.json`.

### ۴.۱. مولفه‌های یکسان در هر ۱۰ بیلد
- **پلتفرم و بروکر:** `LiteFinance-MT5-Demo`، بیلد Agent `6410`، نماد `XAUUSD`، تایم‌فریم `M1`، مدل‌سازی `generating based on real ticks`، سرمایه اولیه `100000.00 USD`، لوریج `1:100`، `Optimization: Disabled`.
- **حجم دقیق تیک‌ها، کندل‌ها و سیگنال‌ها:** در هر ۱۰ بیلد دقیقاً **`556,507,598` تیک**، **`4,131,559` کندل M1** و **`7,637` سیگنال خام واگرایی** (`2014.01.03 00:00` تا `2026.08.20`) پردازش شده است. (در `S7_R0_CONTROL` مجموع دو پاس `253,884,113 + 302,623,485 = 556,507,598` تیک و `3,224 + 4,413 = 7,637` سیگنال است.)
- **محدودیت مشترک `Delays`:** لاگ MT5 Agent خط `Delays` را چاپ نمی‌کند؛ بنابراین بدون Official MT5 HTML/XML Report، تایید قطعی `Zero latency / no artificial delay` به حالت `UNVERIFIED (No HTML Report)` ثبت می‌شود.

### ۴.۲. دو ناهماهنگی محیطی بحرانی کشف‌شده در ممیزی

#### الف) نقض پیکربندی Strategy Tester در `S7_R0_CONTROL` (`Forward=1/2` + `ToDate=2026.12.24` + ریست حساب)
- هر ۹ بیلد Machine B به صورت تک‌پاس پیوسته در بازه `2014.01.01 00:00 -> 2026.08.21 00:00` با **`Forward = No`** اجرا شده‌اند.
- اما `S7_R0_CONTROL` با بازه بیرونی **`2014.01.01 00:00 -> 2026.12.24 00:00`** و حالت **`Forward = 1/2`** اجرا شده که MT5 را وادار به اجرای دو پاس جداگانه کرده است:
  - **پاس ۱ (`2014.01.01 -> 2020.06.28`):** `3,224` سیگنال، `936` ستاپ، `7` استاپ، موجودی پایانی `$99,771.17` (`-$228.83`)
  - **پاس ۲ (`2020.06.28 -> 2026.12.24`؛ دیتای موجود تا `2026.08.20`):** **ریست کامل حساب به `$100,000.00`**، `4,413` سیگنال، `1,216` ستاپ، `18` استاپ، موجودی پایانی `$101,524.29` (`+$1,524.29`).

#### ب) کشف کلیدی: شکاف مشخصات نماد `XAUUSD` بین Machine A (`3,880 B`) و Machine B (`3,720 B`) و علت ۱۰۰٪ قطعی `ExecutionFailed`
مقایسه لاگ‌ها و فایل‌های `Phase5_SignalGate` نشان داد که در `S7_R0_CONTROL` نرخ `EXECUTION_FAILED` برابر **`1 / 2,153 (0.05%)`** بوده، در حالی که در **هر ۹ بیلد دیگر** نرخ `EXECUTION_FAILED` دقیقاً حدود **`~8.5%`** (`93` تا `187` سیگنال) بوده است. ریشه‌یابی کد و دیتای خام علت دقیق را به‌طور ۱۰۰٪ قطعی اثبات کرد:

| شاخص | **Machine A** (`S7_R0_CONTROL`) | **Machine B** (هر ۹ بیلد دیگر: `R1` + ۸ بیلد Stage 7.1) |
|---|---|---|
| پردازنده و هسته | `Intel Core i7-4810MQ @ 2.80GHz` (`Core 1`, `X64`) | `11th Gen Intel Core i5-11400 @ 2.60GHz` (`Core 01`, `AVX2`) |
| لیست نمادها در کش MT5 | `2,007 bytes (379 symbols)` | `2,017 bytes (381 symbols)` |
| **سایز مشخصات نماد `XAUUSD`** | **`3,880 bytes`** | **`3,720 bytes`** |
| رفتار `OpenReferenceTrade()` (`IsMarketOpen()` -> `SymbolInfoSessionTrade()`) | بازه `00:00–01:03` دوشنبه تا جمعه و `22:00–23:59` یکشنبه را **باز** می‌شناسد | بازه `00:00–00:59` (`153` مورد)، `01:00–01:03` (`9` مورد)، یکشنبه `22:00–23:59` (`27` مورد) و سه‌شنبه `23:59` (`1` مورد) را **بسته** می‌شناسد |
| **آزمون قطعیت در ۹ بیلد Machine B** | — | از **`2,447`** سیگنال یکتای `ALLOW` در کل ۹ بیلد Machine B: **`2,257` همیشه `OPENED`**، **`190` همیشه `EXECUTION_FAILED`**، و **`0` مورد ناسازگاری (`INCONSISTENT = 0`)**! |
| **رفتار Machine A روی همان ۱۹۰ سیگنال ردشده Machine B** | از ۱۲۱ سیگنال مشترکی که در `R0` مجوز `ALLOW` داشته‌اند: **`120` معامله `OPENED`** و فقط **`1` معامله `EXECUTION_FAILED`** (`2025.07.15 23:59`)! | هر ۱۹۰ مورد به‌طور ۱۰۰٪ یکنواخت در هر ۹ بیلد `EXECUTION_FAILED` |

> **نتیجه حاکمیتی بسیار مهم:** هر **۹ بیلد Machine B** در یک محیط کاملاً هم‌تراز، تکرارپذیر و ۱۰۰٪ سازگار با هم (`0` ناسازگاری) اجرا شده‌اند. اما **`S7_R0_CONTROL` (Machine A)** روی مشخصات نماد متفاوت اجرا شده و مقایسه آن با ۹ بیلد Machine B عملاً مقایسه دو جلسه معاملاتی متفاوت است. بنابراین **اجرای مجدد `S7_R0_CONTROL` و اجرای جدید `S7_HHR2` الزاماً باید روی همان Machine B (`i5-11400`, `3,720-byte XAUUSD`) انجام شود** (نه روی Machine A!).

#### ج) مورد خاص لاگ `S7_HB5` (اجرای اول لغوشده توسط کاربر)
در فایل `S7_HB5/20261227.log` دو اجرا ثبت شده است:
1. **Run #1 (`14:32:54–14:33:11`, RunID `..._4628`):** در سطر `L361` پس از ۱۶ ثانیه با پیغام `tester forced to stop` متوقف شده و **`0` فایل CSV خروجی** باقی گذاشته است.
2. **Run #2 (`14:33:48–15:18:10`, RunID `..._5542`):** اجرای کامل `2014.01.01 -> 2026.08.21` (`556,507,598` تیک، `1,385` ستاپ، `ReconcileOK=true`) که تنها منبع تمامی فایل‌های CSV در آرشیو است. هیچ آلودگی از Run #1 وجود ندارد.

---

## وظیفه ۵: ممیزی کامل‌بودن فایل‌ها، ساختار ستون‌ها و تفکیک نبود گزارش رسمی از نبود داده معاملاتی

خروجی ماشین‌خوان: `results/01_file_completeness_matrix.csv`.

در این ممیزی میان **«کامل‌بودن داده معاملاتی و تحقیقاتی»** و **«نبود گزارش رسمی MT5 / فایل باینری»** تفکیک دقیق قائل شده‌ایم:

1. **داده معاملاتی و تحقیقاتی (در هر ۹ بیلد Machine B کاملاً `100%` کامل؛ در `R0` آسیب‌دیده از بازنویسی):**
   - `Phase5_SignalGate_*.csv`: در **۱۰/۱۰ بیلد** دارای دقیقاً **`106` ستون مطابق اسکیمای رسمی Stage 7** و **`7,637` سطر** (در `R0` تقسیم‌شده در دو فایل `3,224 + 4,413`).
   - مجموعه `RX_*` (`Features`, `Labels`, `LifecycleEvents`, `Manifest`, `DatasetQualityReport.html` استاب ۴۱۰ بایتی): در تمام ۹ بیلد Machine B هرکدام `1` فایل کامل؛ در `R0` دو سری کامل (`1388707200` و `1593302400`).
   - فایل‌های داخلی FAM (`FAM_R33`, `FAM_R34B`, `FAM_R35C`, `Limits_FAM_R35C`, `FAM_R35D`, `FAM_R36B`)، `DivergenceCandidates`، `GannSignal`، `MarketEdge`: در ۱۰/۱۰ بیلد موجود.
   - فایل‌های `FILE_COMMON` بدون پسوند RunID (`ProfileStats`, `StepPlacementResearch`, `Step1_OutcomeComparison`, `Step1_OutcomeComparison_Summary`, `PositionOpenDataset`, `PositionOpenIndicatorStats`, `PositionOpenSummary`): در ۹ بیلد Machine B کامل و منطبق با کل بازه `2014–2026`؛ در `S7_R0_CONTROL` فقط نسخه بازنویسی‌شده پاس ۲ (`2020–2026`).
   - تصاویر استاپ (`Stop_*.png`): در **۱۰/۱۰ بیلد** تعداد فایل‌های PNG **دقیقاً برابر با تعداد STOP** در `RX_Labels` است (`25, 5, 5, 5, 7, 7, 4, 3, 9, 18`).
   - **توضیح دو Timestamp طبیعی (`1388707200` و `1388708522`):** بررسی زمان‌بندی فایل‌ها تایید کرد `1388707200` (`2014.01.03 00:00:00`) زمان شروع `OnInit` (مورد استفاده در نام‌گذاری `SignalGate` و `RX_*`) و `1388708522` (`2014.01.03 00:22:02`) زمان اولین رویداد ثبت‌شده در `FAM_R33–R36B` / `DivergenceCandidates` / `GannSignal` در همان اجرای واحد است و نشانه‌ای از آلودگی دو اجرا نیست.
2. **فایل‌های حاکمیتی خارجی مفقود در هر ۱۰ آرشیو (علت صدور نشدن `PASS` مطلق):**
   - **گزارش رسمی MT5 Strategy Tester (`.htm` / `.html` / `.xml`) = `0 / 10`** -> بدون آن، مقدار **Official MT5 Equity Drawdown (Maximal & Relative)** و تنظیم **Delays** قابل استخراج و تایید نیست. (طبق استاندارد فریز‌شده `validate_stage7_v4_2.py`، دراوداون استخراج‌شده از CSV صرفاً **کران پایین پراکنده `Observed CSV EqDD Lower Bound`** است و جایگزین Official EqDD نمی‌شود.)
   - **باینری `.ex5`، سورس `.mq5`، فایل `.set` ذخیره‌شده از تستر و `MetaEditor Compile Log` = `0 / 10`** -> تایید کریپتوگرافیک `SHA-256` باینری اجراشده ممکن نیست.

---

## وظیفه ۶: ممیزی هویت اجرا، عدم آلودگی و آزمون بازنویسی `FILE_COMMON` (چک‌های `C1–C9`)

خروجی‌های ماشین‌خوان: `results/03_identity_anticontamination_9checks.csv`، `results/03_file_common_overwrite_check.csv` و `results/03_hc4_vs_hb5_nonswap_proof.json`.

| چک | شرح | `S7_R0_CONTROL` | هر ۹ بیلد Machine B |
|---|---|---|---|
| **C1** | تطابق `RunTag` پوشه با نام فایل، `RunID` و `inp_p5_run_tag` | `PASS` | `PASS` (9/9) |
| **C2** | یکتایی و تطابق `ActiveRule` در کل فایل‌های `SignalGate` و `Manifest` | `PASS` | `PASS` (9/9) |
| **C4** | تطابق `1:1` تعداد ستاپ‌ها بین لاگ، `SignalGate` (`OPENED`)، `RX_Features` و `RX_Labels` (صفر یتیم) | `PASS` (`936+1216=2152`, 0 orphan) | `PASS` (9/9، 0 orphan) |
| **C5** | **آزمون بازنویسی فایل‌های مشترک `FILE_COMMON`** | **`FAIL` (بازنویسی تخریبی B2 روی B1)** | `PASS` (9/9، تطابق کامل `2014–2026`) |
| **C6** | عدم جابه‌جایی فایل بین بیلدها (به‌ویژه اثبات عدم جابه‌جایی `S7_HC4` و `S7_HB5`) | `PASS` | `PASS` (9/9) |
| **C7** | تطابق دقیق کلید `(RunID, SetupID)` بین `SignalGate <-> RX_Features <-> RX_Labels` | `PASS` (0 orphan) | `PASS` (9/9، 0 orphan) |
| **C8** | تطابق `1:1` تعداد `Stop_*.png` با تعداد `FinalEvent == STOP` | `PASS` (`25==25`) | `PASS` (9/9) |
| **C9** | تک‌پاس بودن و یکتایی `RunID` در کل آرشیو | **`DUAL_PASS_SEPARATED_BY_RUNID`** | `SINGLE_PASS_CLEAN` (9/9) |

**شواهد عددی `C5 FAIL` در `S7_R0_CONTROL`:**
- کل ستاپ‌های بازشده `S7_R0_CONTROL`: `936` (پاس ۱: `2014.01.03–2020.06.26`) + `1,216` (پاس ۲: `2020.06.30–2026.08.20`) = **`2,152` ستاپ**.
- اما در فایل‌های مشترک `FILE_COMMON`:
  - `PositionOpenDataset_XAUUSD.csv`: فقط **`1,216`** ستاپ یکتا، تاریخ `2020.06.30 09:20:00` تا `2026.08.20 14:57:02`!
  - `StepPlacementResearch_XAUUSD.csv`: فقط **`1,216`** ستاپ یکتا، تاریخ `2020.06.30` تا `2026.08.20`!
  - `ProfileStats_XAUUSD_D_FULL.csv` (Step 1): دقیقاً **`1,216`** ستاپ!
  - تمام `936` ستاپ سال‌های `2014–2020` در این ۶ فایل مشترک نابود شده است.

**اثبات عدم جابه‌جایی `S7_HC4` و `S7_HB5` (`03_hc4_vs_hb5_nonswap_proof.json`):**
- در `S7_HC4`: `Mode=11`، `ActiveRule=S7_HC4`، `InvalidRejected=66` (به دلیل الزام EMA24 در warmup 2014)، `Gate_ALLOW=1,370`، `Exec_OPENED=1,256`، `Stops=5`، `FinalBalance=$102,815.64`، `0` اختلاف با `py_eval_stage7_rule("S7_HC4")`.
- در `S7_HB5`: `Mode=13`، `ActiveRule=S7_HB5`، `InvalidRejected=0` (به دلیل عدم نیاز به EMA24)، `Gate_ALLOW=1,505`، `Exec_OPENED=1,385`، `Stops=7`، `FinalBalance=$102,939.29`، `0` اختلاف با `py_eval_stage7_rule("S7_HB5")`.

---

## وظیفه ۷: ممیزی فارنزیک باگ `PERIOD_CURRENT` در EMA24 (Stage 7.0 در برابر Stage 7.1)

خروجی ماشین‌خوان: `results/03_ema_period_current_bug_audit.csv`.

بررسی ستون‌های `S7_EMAs_Valid`، `S7_EMAs_ValidCnt`، `S7_EMAs_TFCounts`، `S7_EMAs_Reason`، `S7_EMAs_Ag24` و ستون‌های Counterfactual (`S7_WouldPass_HC4`, `S7_WouldPass_HB4_STEAM`, `S7_WouldPass_HC6_STEAM`) در تمام `76,370` سطر ۱۰ بیلد، مرز کاملاً تیز میان Stage 7.0 و Stage 7.1 را ثابت کرد:

| شاخص EMA24 | **Stage 7.0** (`S7_R0_CONTROL`, `S7_R1_REFERENCE`) | **Stage 7.1** (هر ۸ بیلد دیگر) |
|---|---|---|
| `S7_EMAs_Valid == 1` | **`0 / 7,637 (0.00%)`** | **`7,571 / 7,637 (99.136%)`** |
| `S7_EMAs_Valid == 0` | `7,637` (`7,510` مورد پس از Q1 2014!) | **`66` مورد** (**`0` مورد پس از `2014.02.13 23:27:00`**) |
| دلیل `Valid == 0` (`S7_EMAs_Reason`) | `INVALID_EMA_TF_MISMATCH_M1: 7,637` | warmup واقعی تاریخچه 2014: `H4_200 (40)`, `H1_200 (10)`, `H4_100 (8)`, `M30_200 (7)`, `M30_100 (1)` |
| توزیع `S7_EMAs_ValidCnt` | حداکثر **`20`** (`M5` = `NA` در `NA\|4\|4\|4\|4\|4`) | **`24`** در کل `7,571` سطر معتبر (`4\|4\|4\|4\|4\|4`) |
| مقادیر `S7_EMAs_Ag24` | `<EMPTY>` در `7,637/7,637` سطر | `0..24` در سطرهای معتبر (`62` صفر واقعی) و `<EMPTY>` در `66` سطر warmup |
| `S7_WouldPass_HC4 / HB4_STEAM / HC6_STEAM` | **`0 / 0 / 0`** (کاملاً شکسته؛ اختلاف `1,382 / 1,227 / 1,118` سطر با Stage 7.1) | دقیقاً **`1,382 / 1,227 / 1,118`** یکسان در هر ۸ بیلد (`0` اختلاف بین ۸ بیلد!) |
| **اثر روی معاملات واقعی بیلد** | **بی‌اثر روی قانون فعال `R0` و `R1`** (چون `R0` و `R1` از EMA24 استفاده نمی‌کنند؛ `0` اختلاف `py_eval`) | **کاملاً سالم** (تنها `66` رد Fail-Closed warmup اولیه در `HC4`/`HB4_STEAM`/`HC6_STEAM`؛ بعلاوه `2` رد Fail-Closed مستقل Gann در `S7_HB4_STEAM` برای `SigID 2098` و `6698` با دلیل `INVALID_GANN_H4_M1_REBUILD_FAILED`) |
| **اثر روی دیتاست تشخیصی / CF** | **کاملاً تخریب‌شده** | **کاملاً معتبر و بدون خطا** |

---

## وظیفه ۸: هم‌ترازی سیگنال‌های خام، Zero-Lookahead، تطابق قانون، تسویه سنت‌به‌سنت EOT و شاخص‌های سلامت

خروجی‌های ماشین‌خوان: `results/03_raw_signal_alignment_and_cf_parity.csv`، `results/03_sanity_metrics_integrity_only.csv`، `results/03_per_pass_breakdown.csv`.

### ۸.۱. چک‌های فنی یکپارچگی (۱۰۰٪ PASS در کل ۱۰ بیلد موجود)
- **هم‌ترازی سیگنال‌های خام:** دقیقاً **`7,637 / 7,637` (`100.00%`)** سیگنال خام در هر ۱۰ بیلد دارای زمان، جهت (`BUY`/`SELL`) و قیمت ورودی کاملاً هم‌تراز هستند.
- **Zero-Lookahead:** **`0` نقض** (`EntryTime < SignalBarClose` = `0`) در تمام `76,370` سطر ۱۰ بیلد.
- **تطابق قانون فعال با ارزیاب مرجع پایتون (`validate_stage7_v4_2.py:py_eval_stage7_rule`):**
  - `ActiveVsWouldPass_Mismatches = 0 / 76,370`
  - **`ActiveVsPyEvalV42_Mismatches = 0 / 76,370`** (تطابق ریاضی ۱۰۰.۰۰۰۰٪ در هر ۱۰ بیلد!).
- **تطابق ویژگی‌های Pre-Entry (`Phase5_SignalGate`) با `RX_Features`:** روی شاخص‌های مشترک `S4_M15_ADX vs M15_ADX`، `S4_M30_ADXSlope5 vs M30_ADXSlope5` و `S7_H4_ADX vs H4_ADX` در تمام ۱۰ بیلد بیشینه اختلاف مطلق برابر **`0.000000`** است.
- **رفتار Hedging هم‌جهت/خلاف‌جهت:** `MaxConcurrentActiveSetups = 2` در هر ۱۰ بیلد و بین `32` تا `92` سیگنال هم‌زمان در جهت مخالف تایید شد.
- **تسویه سنت‌به‌سنت اختلاف `JournalNet - RX_RealizedNet` (`-$151.41 USD`):**
  - در ۳ بیلد بدون معامله باز در پایان تست (`EOT = 0`: `S7_R1_REFERENCE`, `S7_HB4_STEAM`, `S7_HC6_STEAM`) اختلاف دقیقاً **`$0.00`** است.
  - در هر ۷ بیلد دارای `EOT = 1` (`S7_R0_CONTROL`, `S7_HC1`, `S7_HC4`, `S7_HB1`, `S7_HB5`, `S7_HB1_NO_DBPS`, `S7_HB5_T01_SOFT`) اختلاف دقیقاً برابر **`-$151.41 USD`** است؛ بررسی مستقیم لاگ نشان داد این دقیقاً همان ستاپ SELL سه‌پله‌ای باز در آخرین دقیقه تست است که MT5 در `2026.08.20 23:59:57` با عبارت `end of test` در قیمت `4526.815` به‌اجبار بسته است (`-$42.99 - $66.60 - $41.82 = -$151.41 USD`) و `RX_Labels` آن را طبق طراحی به‌درستی با `FinalEvent=EOT_OPEN` و `CensorReason=EOT_CENSOR|RealizedPnLIgnored=YES` سانسور کرده است.

### ۸.۲. جدول شاخص‌های سلامت (صرفاً جهت ممیزی یکپارچگی — نه انتخاب برنده!)

> **هشدار:** اعداد زیر صرفاً جهت تایید سازگاری داخلی (`Sanity Check`) آورده شده‌اند. ردیف `S7_R0_CONTROL` به دلیل `CONFIG_MISMATCH` (Machine A + Forward=1/2 + ریست `$100k`) **قابل مقایسه با ۹ بیلد Machine B نیست**. ستون `Observed EqDD` صرفاً کران پایین پراکنده استخراج‌شده از CSV است و جایگزین **Official MT5 Equity DD** نیست.

| BuildID | محیط | Raw | Allow | Opened | ExFail | Completed (`TP+STP+EMA`) | EOT | Deals | Journal Net ($) | RX Realized Net ($) | Gap ($) | PF (RX) | Bal MaxDD ($) | Observed CSV EqDD ($) | Official MT5 EqDD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `S7_R0_CONTROL` *(نامعتبر)* | Machine A / 2-Pass | 7,637 | 2,153 | 2,152 | 1 | 2,151 (`2126+25+0`) | 1 | 8,498 | +1,295.46 *(B1:-228.83, B2:+1,524.29)* | +1,446.87 | -151.41 | 1.183 | B1:1,080.89 / B2:995.17 | B1:1,129.07 / B2:995.74 | `MISSING` |
| `S7_R1_REFERENCE` | Machine B / S7.0 | 7,637 | 1,075 | 982 | 93 | 982 (`977+5+0`) | 0 | 3,848 | +2,092.31 | +2,092.31 | 0.00 | 2.267 | 588.61 | 588.64 | `MISSING` |
| `S7_HC1` | Machine B / S7.1 | 7,637 | 1,247 | 1,142 | 105 | 1,141 (`1136+5+0`) | 1 | 4,432 | +2,238.99 | +2,390.40 | -151.41 | 2.392 | 646.60 | 649.54 | `MISSING` |
| `S7_HC4` | Machine B / S7.1 | 7,637 | 1,370 | 1,256 | 114 | 1,255 (`1249+5+1`) | 1 | 4,842 | +2,815.64 | +2,967.05 | -151.41 | 2.725 | 640.61 | 643.55 | `MISSING` |
| `S7_HB1` | Machine B / S7.1 | 7,637 | 1,485 | 1,366 | 119 | 1,365 (`1357+7+1`) | 1 | 5,336 | +2,696.37 | +2,847.78 | -151.41 | 2.220 | 644.07 | 647.01 | `MISSING` |
| `S7_HB5` | Machine B / S7.1 | 7,637 | 1,505 | 1,385 | 120 | 1,384 (`1376+7+1`) | 1 | 5,396 | +2,939.29 | +3,090.70 | -151.41 | 2.324 | 644.07 | 647.01 | `MISSING` |
| `S7_HHR2` | — | — | — | — | — | — | — | — | — | — | — | — | — | — | `MISSING` |
| `S7_HB4_STEAM` | Machine B / S7.1 | 7,637 | 1,216 | 1,118 | 98 | 1,118 (`1113+4+1`) | 0 | 4,284 | +2,657.46 | +2,657.46 | 0.00 | 2.861 | 357.58 | 360.70 | `MISSING` |
| `S7_HC6_STEAM` | Machine B / S7.1 | 7,637 | 1,109 | 1,016 | 93 | 1,016 (`1012+3+1`) | 0 | 3,834 | +2,473.58 | +2,473.58 | 0.00 | 3.226 | 357.02 | 360.14 | `MISSING` |
| `S7_HB1_NO_DBPS` | Machine B / S7.1 | 7,637 | 1,538 | 1,417 | 121 | 1,416 (`1406+9+1`) | 1 | 5,514 | +2,865.33 | +3,016.74 | -151.41 | 2.025 | 735.81 | 735.74 | `MISSING` |
| `S7_HB5_T01_SOFT` | Machine B / S7.1 | 7,637 | 2,401 | 2,214 | 187 | 2,213 (`2191+18+4`) | 1 | 8,724 | +2,534.60 | +2,686.01 | -151.41 | 1.468 | 902.49 | 902.24 | `MISSING` |

---

## جدول جامع احکام ۱۱ بیلد (Master 11-Build Verdict Table)

نسخه CSV کامل: `results/04_stage8_0_master_11_build_verdict_table.csv`

| Expected BuildID | Folder Exists | EA Version Executed | SET Match | Env Parity | File Completeness | Identity/Contamination | EMA Bug Impact | Raw Signals | Opened | Completed | Stops | Net Profit | PF | Observed EqDD | Official EqDD | Final Verdict | Evidence |
|---|---|---|---|---|---|---|---|---:|---:|---:|---:|---|---:|---|---|---|---|
| `S7_R0_CONTROL` | YES | Stage 7.0 (`X64`, 2,104,072B; NO `S7Hotfix=7.1`; EX5 unuploaded) | 245/245 (0 mismatch) | **FAIL** (`ToDate=2026.12.24`, `Forward=1/2` @`2020.06.28` + `$100k` reset, Machine A `3,880B XAUUSD`) | 62 files (B1+B2, CRC32 OK; B2 overwrote `FILE_COMMON`; NO HTML/XML; NO EX5/CompileLog) | **FAIL C5** (`FILE_COMMON` overwrite B2->B1) & C9 dual-pass; C1,C2,C4,C6,C7,C8 PASS | **BROKEN S7.0** (0/7,637 valid `INVALID_EMA_TF_MISMATCH_M1`; R0 active rule OK; Diag & HC4/HB4_ST/HC6_ST CFs broken) | 7,637 | 2,152 (Fail:1) | 2,151 (EOT:1) | 25 (PNG:25) | J:+$1,295.46 (B1:-$228.83, B2:+$1,524.29) \| RX:+$1,446.87 | 1.183 | B1:$1,129.07 \| B2:$995.74 | **MISSING** | **`CONFIG_MISMATCH`** | 5 نقض اثبات‌شده: Forward=1/2 + ریست `$100k` + Machine A 3,880B (120/121 سیگنال ردشده Machine B باز شده) + بازنویسی FILE_COMMON + باگ EMA Stage 7.0 + نبود HTML/EX5. الزام به اجرای مجدد روی Machine B با Stage 7.1. |
| `S7_R1_REFERENCE` | YES | Stage 7.0 (`AVX2`, 2,104,812B; NO `S7Hotfix=7.1`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`i5-11400`, `3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 28 files (106-col SG, RX, R33–R36B, 5 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **BROKEN S7.0** (0/7,637 valid; Active `S4_R1_M14` unaffected, 0 `py_eval` diffs; Diag & CFs broken) | 7,637 | 982 (Fail:93) | 982 (EOT:0) | 5 (PNG:5) | J:+$2,092.31 \| RX:+$2,092.31 | 2.267 | $588.64 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | معاملات واقعی R1 روی Machine B کاملاً سالم و سازگار (`0` LA، `0` mismatch، `$0.00` gap)؛ محدودیت دوگانه: باگ تشخیصی/CF در EMA24 (Stage 7.0) + نبود Official HTML/XML و EX5. |
| `S7_HC1` | YES | Stage 7.1 (`AVX2`, 2,107,778B; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 28 files (106-col SG, RX, R33–R36B, 5 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **FIXED S7.1** (7,571/7,637=99.14% valid 24/24; 66 real 2014 warmup only; 0 CF diffs) | 7,637 | 1,142 (Fail:105) | 1,141 (EOT:1) | 5 (PNG:5) | J:+$2,238.99 \| RX:+$2,390.40 | 2.392 | $649.54 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و تشخیصی Stage 7.1 روی Machine B کاملاً سالم (`0` LA، `0` `py_eval` diff، `0` orphan، تسویه `-$151.41`)؛ محدودیت صرفاً نبود Official HTML/XML (EqDD/Delays) و EX5/CompileLog. |
| `S7_HC4` | YES | Stage 7.1 (`AVX2`, 2,107,778B; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 28 files (106-col SG, RX, R33–R36B, 5 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans; non-swap vs HB5 verified) | **FIXED S7.1** (99.14% valid 24/24; 66 Fail-Closed 2014 warmup rejects only; 0 post-warmup invalid) | 7,637 | 1,256 (Fail:114) | 1,255 (EOT:1) | 5 (PNG:5) | J:+$2,815.64 \| RX:+$2,967.05 | 2.725 | $643.55 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و EMA24 واقعی Stage 7.1 روی Machine B کاملاً سالم (`0` LA، `0` `py_eval` diff، `66` warmup reject معتبر)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |
| `S7_HB1` | YES | Stage 7.1 (`AVX2`, 2,107,778B; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 30 files (106-col SG, RX, R33–R36B, 7 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **FIXED S7.1** (99.14% valid 24/24; 0 post-warmup invalid; 0 CF diffs) | 7,637 | 1,366 (Fail:119) | 1,365 (EOT:1) | 7 (PNG:7) | J:+$2,696.37 \| RX:+$2,847.78 | 2.220 | $647.01 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و تشخیصی Stage 7.1 روی Machine B کاملاً سالم (`0` LA، `0` `py_eval` diff، `0` orphan)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |
| `S7_HB5` | YES | Stage 7.1 (`AVX2`, 2,107,778B; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 30 files (106-col SG, RX, R33–R36B, 7 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; Run#1 `_4628` aborted L361 left 0 CSVs) | **FIXED S7.1** (99.14% valid 24/24; 0 post-warmup invalid; 0 CF diffs) | 7,637 | 1,385 (Fail:120) | 1,384 (EOT:1) | 7 (PNG:7) | J:+$2,939.29 \| RX:+$3,090.70 | 2.324 | $647.01 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | اجرای دوم (`_5542`) روی Machine B کاملاً سالم (`0` آلودگی از Run#1 لغوشده، `0` LA، `0` `py_eval` diff)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |
| `S7_HHR2` | **NO** | MISSING | MISSING | MISSING | 0 files (مفقود در کل `origin/main@7f157cc`) | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | **MISSING** | **`MISSING`** | در پوشه `Div/` و کل برنچ `origin/main` وجود ندارد؛ الزام به اجرا روی Machine B با Stage 7.1 و آپلود کامل. |
| `S7_HB4_STEAM` | YES | Stage 7.1 (`AVX2`, 2,107,778B; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 27 files (106-col SG, RX, R33–R36B, 4 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **FIXED S7.1** (99.14% valid 24/24; 66 warmup + 2 Fail-Closed `GANN_H4_M1_REBUILD_FAILED` SigID 2098/6698) | 7,637 | 1,118 (Fail:98) | 1,118 (EOT:0) | 4 (PNG:4) | J:+$2,657.46 \| RX:+$2,657.46 | 2.861 | $360.70 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و EMA24+Gann Stage 7.1 روی Machine B کاملاً سالم (`$0.00` gap، `0` LA، `0` `py_eval` diff)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |
| `S7_HC6_STEAM` | YES | Stage 7.1 (`AVX2`, Core 01 cached; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 26 files (106-col SG, RX, R33–R36B, 3 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **FIXED S7.1** (99.14% valid 24/24; 66 warmup rejects; 0 post-warmup invalid; 0 CF diffs) | 7,637 | 1,016 (Fail:93) | 1,016 (EOT:0) | 3 (PNG:3) | J:+$2,473.58 \| RX:+$2,473.58 | 3.226 | $360.14 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و Stage 7.1 روی Machine B کاملاً سالم (`$0.00` gap، `0` LA، `0` `py_eval` diff؛ کش Agent روی Core 01)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |
| `S7_HB1_NO_DBPS` | YES | Stage 7.1 (`AVX2`, Core 01 cached; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 32 files (106-col SG, RX, R33–R36B, 9 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **FIXED S7.1** (99.14% valid 24/24; 0 post-warmup invalid; 0 CF diffs) | 7,637 | 1,417 (Fail:121) | 1,416 (EOT:1) | 9 (PNG:9) | J:+$2,865.33 \| RX:+$3,016.74 | 2.025 | $735.74 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و Stage 7.1 روی Machine B کاملاً سالم (`0` LA، `0` `py_eval` diff، تسویه `-$151.41`؛ کش Agent روی Core 01)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |
| `S7_HB5_T01_SOFT` | YES | Stage 7.1 (`AVX2`, 2,107,778B; `S7Hotfix=7.1\|M1\|24/24`; EX5 unuploaded) | 245/245 (0 mismatch) | PASS Machine B (`3,720B XAUUSD`, `Forward=No`, `2014.01.01->2026.08.21`; Delays unverified) | 41 files (106-col SG, RX, R33–R36B, 18 PNGs, CRC32 OK; NO HTML/XML; NO EX5/CompileLog) | ALL PASS (C1–C9 clean; 0 orphans) | **FIXED S7.1** (99.14% valid 24/24; 0 post-warmup invalid; 0 CF diffs) | 7,637 | 2,214 (Fail:187) | 2,213 (EOT:1) | 18 (PNG:18) | J:+$2,534.60 \| RX:+$2,686.01 | 1.468 | $902.24 | **MISSING** | **`PASS_WITH_DIAGNOSTIC_LIMITATIONS`** | داده معاملاتی و Stage 7.1 روی Machine B کاملاً سالم (`0` LA، `0` `py_eval` diff، تسویه `-$151.41`)؛ محدودیت صرفاً نبود Official HTML/XML و EX5/CompileLog. |

---

## پاسخ صریح به ۶ پرسش پایانی ممیزی (Stage 8.0 Closing Answers)

1. **از ۱۱ بیلد رسمی Stage 7، دقیقاً چند بیلد واقعاً اجرا شده‌اند؟**
   - دقیقاً **۱۰ بیلد از ۱۱ بیلد** در `origin/main:Div/` وجود دارند و تا `Test passed` اجرا شده‌اند؛ **۱ بیلد (`S7_HHR2`)** اصلاً در مخزن وجود ندارد (`MISSING`). (از این ۱۰ بیلد، `S7_R0_CONTROL` به اشتباه به‌صورت دوپاسه `Forward=1/2` روی Machine A اجرا شده است.)
2. **چند بیلد دقیقاً مطابق `.set` مرجع بوده‌اند؟**
   - **هر ۱۰ بیلد موجود (`10/10`)** تطابق دقیق **`245/245`** در تمام پارامترهای ورودی EA داشته‌اند (`0` مغایرت، `0` پارامتر اضافه/مفقود؛ ۱۲ تفاوت صرفاً فرمت اعشاری نمایشی). اما در تنظیمات بیرونی Strategy Tester، بیلد `S7_R0_CONTROL` با پروتکل مرجع مغایر بوده است (`Forward=1/2`، `ToDate=2026.12.24`، Machine A).
3. **چند بیلد برای تحلیل علمی مقایسه‌ای قابل‌قبول هستند؟**
   - برای **صدور گواهی رسمی Stage 7 شامل شرط Official Equity DD Go/No-Go:** فعلاً **`0 / 11`** (به دلیل نبود Official MT5 HTML/XML Report در تمام ۱۰ آرشیو).
   - برای **تحلیل مقایسه‌ای داخلی معاملات/بالانس/استاپ/PF در محیط هم‌تراز Machine B:** **`9 / 11`** بیلد (هر ۹ اجرای Machine B یعنی `S7_R1_REFERENCE` + ۸ بیلد Stage 7.1؛ زیرا هر ۹ بیلد دارای محیط ۱۰۰٪ یکسان `3,720 B XAUUSD` و `0` ناسازگاری Execution روی `2,447` سیگنال `ALLOW` هستند)، که از این میان **`8 / 11`** بیلد دارای ستون‌های کامل و سالم Stage 7.1 EMA24 نیز هستند.
   - `S7_R0_CONTROL` برای مقایسه با ۹ بیلد Machine B **نامعتبر** و `S7_HHR2` **مفقود** است.
4. **کدام بیلدها باید مجدداً اجرا شوند و دقیقاً به چه دلیل؟**
   - **اجبار قطعی ۱ — `S7_R0_CONTROL` (روی Machine B با Stage 7.1، `Forward=No`، `2014.01.01 -> 2026.08.21`):** به ۵ دلیل مستقل (Forward=1/2 و ریست `$100k`، `ToDate=2026.12.24`، Machine A `3,880 B` در برابر Machine B `3,720 B`، بازنویسی `FILE_COMMON`، و باگ Stage 7.0 EMA24).
   - **اجبار قطعی ۲ — `S7_HHR2` (روی Machine B با Stage 7.1، `Forward=No`، `2014.01.01 -> 2026.08.21`):** چون در مخزن موجود نیست (`MISSING`).
   - **پیشنهادی (و اجباری در صورت نبود فایل HTML/XML) — `S7_R1_REFERENCE` (روی Machine B با Stage 7.1):** معاملات واقعی R1 روی Machine B هم‌اکنون سالم است؛ اگر گزارش رسمی MT5 HTML/XML آن نزد کاربر ذخیره شده، برای مقایسه معاملات کافی است، اما برای یکپارچه‌سازی همه ۱۱ بیلد روی Stage 7.1 و رفع باگ تشخیصی EMA24 (یا اگر HTML آن ذخیره نشده باشد) اجرای مجدد آن روی Machine B با Stage 7.1 توصیه می‌شود.
   - **شرطی — ۸ بیلد Stage 7.1 موجود (`HC1`, `HC4`, `HB1`, `HB5`, `HB4_STEAM`, `HC6_STEAM`, `HB1_NO_DBPS`, `HB5_T01_SOFT`):** اگر گزارش رسمی MT5 HTML/XML آن‌ها ذخیره نشده و کاربر بخواهد Official Equity DD رسمی در Stage 8.1 ممیزی شود، صرفاً برای گرفتن HTML/XML نیاز به اجرا دارند؛ وگرنه داده‌های CSV/Log/RX فعلی آن‌ها ۱۰۰٪ سالم است.
5. **کاربر دقیقاً چه فایل‌ها یا بک‌تست‌هایی را هنوز باید آپلود کند؟**
   1. آرشیو کامل + **Official MT5 HTML/XML Report** اجرای جدید **`S7_R0_CONTROL`** روی **Machine B (`i5-11400`, `3,720 B XAUUSD`)** با **Stage 7.1** و **`Forward: No`** در بازه **`2014.01.01 -> 2026.08.21`**.
   2. آرشیو کامل + **Official MT5 HTML/XML Report** اجرای **`S7_HHR2`** روی همان **Machine B** با **Stage 7.1** و **`Forward: No`** در بازه **`2014.01.01 -> 2026.08.21`**.
   3. **Official MT5 Strategy Tester HTML (یا XML) Reports** برای هر ۹ بیلد موجود Machine B (`S7_R1_REFERENCE` + ۸ بیلد Stage 7.1) جهت تایید Official Equity DD و `Delays: Zero latency`.
   4. فایل کامپایل‌شده **`FAM_Stage7_1_Adaptive_Hybrid.ex5`** (همان باینری `2,107,778 B` اجراشده روی Machine B) به همراه **`MetaEditor Compile Log`** (تایید `0 errors`) برای ثبت هش کریپتوگرافیک `SHA-256`.
   5. *(پیشنهادی)* اجرای مجدد **`S7_R1_REFERENCE`** روی Machine B با Stage 7.1 (اگر HTML آن ذخیره نشده یا برای یکسان‌سازی کامل EMA24 diagnostics).
   - **هشدار عملیاتی حیاتی:** پیش از اجرای `S7_R0_CONTROL` و `S7_HHR2`، حتماً بررسی کنید که روی **همان سیستم Machine B (`Intel Core i5-11400`)** اجرا شوند، گزینه **`Forward: No`** فعال باشد، تاریخ دقیق **`2014.01.01` تا `2026.08.21`** تنظیم باشد، و پیش از شروع هر تست پوشه `MQL5/Files` / `FILE_COMMON` از خروجی تست قبلی تمیز شود.
6. **آیا دیتاست `R0` برای پژوهش‌های بعدی روی هر ۱۱ فیلتر کامل است؟**
   - **خیر (`NO`).** به چهار دلیل اثبات‌شده: (۱) در `S7_R0_CONTROL` فعلی تمام `7,637` سطر دارای `S7_EMAs_Valid = 0` (`INVALID_EMA_TF_MISMATCH_M1`) هستند و `S7_EMAs_Ag24` و Counterfactualهای `HC4 / HB4_STEAM / HC6_STEAM` کاملاً تخریب شده‌اند؛ (۲) تقسیم `Forward=1/2` با ریست `$100,000` پیوستگی منحنی سود و `SetupID` را شکسته است؛ (۳) بازنویسی `FILE_COMMON` کل `936` ستاپ `2014–2020` را در ۶ فایل تحقیقاتی پاک کرده است؛ (۴) اجرا روی Machine A (`3,880 B XAUUSD`) باعث ناهماهنگی جلسه معاملاتی با ۹ بیلد Machine B (`120/121` معامله اضافه در ساعات Rollover) شده است.
   - *(توضیح تکمیلی: هرچند ستون‌های Pre-Entry و Counterfactual هر ۱۱ فیلتر روی `7,637` سیگنال خام در فایل‌های `Phase5_SignalGate`ِ ۸ بیلد Stage 7.1 موجود کاملاً سالم هستند، اما آن بیلدها نتیجه واقعی معاملات سیگنال‌های فیلترشده را ندارند؛ بنابراین اجرای تک‌پاس `S7_R0_CONTROL` با Stage 7.1 روی Machine B برای تکمیل «دیتاست مرجع ۱۱ فیلتر با برچسب معاملاتی کامل» کاملاً الزامی است.)*
