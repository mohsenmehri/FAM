# گزارش پیاده‌سازی و اصلاحات فنی — Stage 7 (Adaptive Hybrid MT5 Builds)

**شاخه گیت:** `arena/a9d26105-fam`  
**پوشه تحویلی:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/`  
**پایه فریز شده (دست‌نخورده):** `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5` (`62,418` خط؛ `SHA-256: 6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589`)  
**خروجی مشترک Stage 7:** `FAM_Stage7_Adaptive_Hybrid_MT5_Builds/src/FAM_Stage7_Adaptive_Hybrid.mq5` (`63,214` خط؛ `+796` خط خالص؛ `SHA-256: af71f4ab240b2680139ffc486370df7262b965df5c6f9037580240e3e3cf9831`)

> **شفافیت وضعیت اجرا و کامپایل:**  
> ۱. هیچ تغییری روی شاخه `main` یا پوشه‌های مراحل قبل (`Phase 4..5.4`, `Stage 1..6`) اعمال نشده است.  
> ۲. در این مرحله هیچ آستانه‌یابی جدید یا تحقیق تکراری انجام نشده؛ صرفاً کاندیداهای تثبیت‌شده Stage 6 با اصلاحات فنی الزامی برای بک‌تست واقعی MT5 پیاده‌سازی شده‌اند.  
> ۳. به دلیل نبود باینری ویندوزی MetaEditor 5 در این محیط لینوکس، **هیچ ادعایی مبنی بر کامپایل در MetaEditor 5 مطرح نمی‌شود** و هیچ بک‌تست جدید MT5 نیز اجرا نشده است. در عوض، تمام بررسی‌های ایستای تراز آکولاد/پرانتز/نمادها، تطابق ۱۰۰٪ بایت‌به‌بایت هسته EA، تطابق ۱۰۶ ستونی CSV، ممیزی ۱۱ فایل `.set` و ۱۱ فایل `.ini` و ۲۲ تست واحد و خصمانه از طریق `Validator v4.2` با نتیجه **PASS (`22/22`)** تأیید شده‌اند.

---

## ۱. جدول انطباق کامل با هر ۱۴ الزام اصلاحی Stage 7

| # | الزام اصلاحی | پیاده‌سازی دقیق در Stage 7 | مدرک و تأیید خودکار |
|:-:|:---|:---|:---|
| **1** | **اصلاح نام‌گذاری اشتباه `NoDBps` برای `HB5`** | `HB5` همیشه سقف جهانی `D_bps <= 26.0` را اعمال می‌کند؛ نام اشتباه `HB5_PureMT5_NoDBps` به‌کلی حذف و به `S7_HB5` (متعادل با `D_bps <= 26.0`) اصلاح شد. برچسب `NO_DBPS` منحصراً برای بیلد ابلیشن `S7_HB1_NO_DBPS` استفاده شد. | `Validator v4.2`: `zero_hb5_nodbps_misnomer=True` + تست `UT05` + `results/04` (`CORR_02`) |
| **2** | **محاسبه دقیق `M30_ADXSlope5 = (ADX[1] - ADX[6]) / 5.0`** | استفاده از `P5_S4_ADX_SHIFT_NOW=1`، `P5_S4_ADX_SHIFT_PREV=6`، `P5_S4_ADX_SLOPE_BARS=5.0` و `(a1 - a6) / 5.0` با تطابق `0.000000` با `RX_Features`. | `Validator v4.2`: `m30_adx_slope5_formula_ok=True` + `results/03` (`2,148/2,148`, `MaxAbsDiff=0.0`) |
| **3** | **محاسبه تمام ۲۴ EMA (`20/50/100/200 × 6TF`) صرفاً از کندل‌های بسته‌شده (`shift=1`)** | تابع `P5_ComputeStage7EMAs24` تمام ۴ EMA را روی تمام ۶ تایم‌فریم (`M1..H4`) صرفاً با `P5_S7_CLOSED_SHIFT=1`، گارد Lookahead (`t1 + tf_sec - 1 <= asof_time`) و کنترل جابه‌جایی کندل می‌خواند. | `Validator v4.2`: `closed_bar_shift1_ok=True` + `diff/FAM_Stage4_vs_Stage7.diff` |
| **4** | **تطابق کامل `EMAs_Ag24`، `HTF_PriceAgEMA200` و `H4_ADX_Ag` با تعریف تحقیق Stage 5/6** | مقایسه `RefPrice` پیش‌ورود (Ask برای BUY، Bid برای SELL) با ۲۴ EMA بسته (`shift=1`) برای `EMAs_Ag24` و ۴ `EMA200` (`M15..H4`) برای `HTF_PriceAgEMA200`، و محاسبه `H4_ADX_Ag = (DIAligned < 0 ? H4_ADX : 0)` دقیقاً منطبق با `s03`. | `results/03`: `HTF_PriceAgEMA200` (`2,132/2,132` ۱۰۰٪)، `EMAs_Ag24` (`2,131/2,132`، `99.95%`؛ تنها ۱ ردیف با رانش تیک `$0.01`) |
| **5** | **ممنوعیت مطلق تبدیل `NaN`/Warmup به صفر یا هم‌جهت** | مقدار اولیه سنتینل `-1`، الزام `total_valid == 24` برای `EMAs_Ag24`، الزام `htf_e200_ok == 4` برای `HTF_PriceAgEMA200`، الزام `ok15 && ok30 && okh1 && okh4` برای `Gann_HTF4`، و سیاست Fail-Closed (`inp_p5_invalid_policy=0` → `REJECT_INVALID`). | تست‌های خصمانه `AT09`, `AT10`, `AT11`, `AT12` (`PASS`) + `nan_warmup_failclosed_ok=True` |
| **6** | **اعتبارسنجی ویژگی‌ها صرفاً برای ویژگی‌های موردنیاز فیلتر فعال + مصونیت ۱۰۰٪ `R0`** | `S7_R0_CONTROL` فقط `{RSI_M5}` را الزام می‌کند؛ `HC1/HB1/HB5/HHR2` هرگز به `EMAs/H4/Gann` وابسته نیستند؛ `HB1_NO_DBPS` به `D_bps` وابسته نیست؛ `HC6_STEAM` هیچ وابستگی به Gann ندارد. | تست‌های خصمانه `AT08`, `AT10`, `AT11`, `AT12` (`PASS`) + `r0_and_per_mode_isolation_ok=True` |
| **7** | **ثبت تمام ویژگی‌های Pre-Entry و تصمیم‌های Counterfactual برای همه `7,637` سیگنال خام (از جمله ردشده‌های T01)** | در `P5_EvaluateSignal` پیش از خروج فیلتر `T01`، تمام ویژگی‌های Stage 4 و Stage 7 و هر ۱۱ ستون `S7_WouldPass_*` محاسبه و در CSV ۱۰۶ ستونی `Phase5_SignalGate` برای هر سیگنال خام ثبت می‌شوند. | `Validator v4.2`: `csv_header_exact_106=True`, `csv_row_cols=106` |
| **8** | **راستی‌آزمایی مستقل تطابق Pre-Entry با `RX_Features` و `GannSignal`** | انجام ۸ آزمون مستقل روی داده‌های واقعی `d4ff61bc`: تطابق بیتی `0.000000` روی `M15 ADX/DI` (`2,150/2,150`) و `M30 ADXSlope5` (`2,148/2,148`)، `100.000%` روی `Gann M15` (`7,637/7,637`)، `100%` روی `HTF_PriceAgEMA200` (`2,132/2,132`)، و `99.95%` روی `EMAs_Ag24` (`2,131/2,132`). همچنین شناسایی دقیق ۱۹ ردیف Warmup `H4` اوایل ۲۰۱۴ و ۹ ردیف `Gann_H4` نامعتبر. | `results/03_stage7_preentry_vs_rx_features_parity_audit.csv` + تست `UT21` |
| **9** | **اصلاح صریح روایت OOS: `HB5` در `3` از `4` فولد دیده‌نشده بر `R1` پیروز شد (نه `4/4`)** | اصلاح رسمی در گزارش و جدول Errata: `HB5` در `4/4` فولد روی داده آموزش انتخاب شد و در فولدهای دیده‌نشده در **`3/4` فولد** پیروز شد (`F2_2017_2018: -$72.73 vs -$69.82 -> -$2.91`، `F3: +$309.69`، `F4: +$399.14`، `F5: +$373.51`؛ جمع کل OOS: `+$3,616.90 vs +$2,537.47`). | `results/04_stage7_oos_correction_and_stress_proxy_errata.csv` (`CORR_01`) + تست `UT22` |
| **10** | **برچسب‌گذاری صریح تست `$900` به‌عنوان `Stress Proxy`** | در تمامی جداول (`results/02`, `results/04`) و گزارش‌ها، محاسبه `$900` صراحتاً با نام `StressProxy_900USD_Cap_Net_USD` (پراکسی حسابی `NonStop_Net - sum(min(900, 300*(5/MaxStep)*max(1.5, D_bps/10)))`) معرفی شده و هرگز به عنوان شبیه‌سازی واقعی بدون استاپ MT5 ارائه نشده است. | `results/02` + `results/04` (`CORR_03`) |
| **11** | **پشتیبانی `Validator v4.2` از نام فایل‌های تایم‌استمپ‌دار و ژورنال‌های UTF-16 متاتریدر** | کشف فایل‌های تایم‌استمپ‌دار با الگوی مرز دقیق (`S7_HB1` با `S7_HB1_NO_DBPS` تداخل نمی‌کند) + خوانش جریانی (`streaming`) لاگ‌های `UTF-16LE / UTF-16BE / UTF-8` بدون پرشدن حافظه. | تست‌های خصمانه `AT13`, `AT14`, `AT15`, `AT16` (`PASS`) + تست End-to-End `--audit-runs` |
| **12** | **الزام `Forward=No` (`ForwardMode=0`) در تمام تنظیمات Stage 7** | قفل `ForwardMode=0` در هر ۱۱ فایل `.ini` و کنترل Fail-Closed در `Validator v4.2` هم روی `.ini`، هم روی ژورنال UTF-16 و هم روی گزارش رسمی HTML متاتریدر. | `inis_all_passed_forward_no=True` + تست‌های `AT14`, `AT18` (`PASS`) |
| **13** | **تفکیک صریح Observed CSV Equity DD از Official MT5 HTML/XML Equity DD** | گزارش جداگانه `csv_observed_eq_dd_usd_lower_bound` (کران پایین نمونه‌برداری‌شده در CSV) و `official_eq_dd_max_usd` / `%` (از گزارش رسمی MT5 HTML/XML) + رد خودکار در صورت نبود گزارش رسمی یا نقض نامساوی `CSV_Obs <= Official + $1`. | تست‌های `AT17`, `AT19` (`PASS`) + `results/04` (`CORR_04`) |
| **14** | **ثبت پیشینی معیارهای پذیرش (Go/No-Go) مجزا برای خانواده‌های Conservative، Balanced و High-Retention** | گیت‌های رسمی و غیرقابل‌تغییر در `results/01`، `PROTOCOL_STAGE7_MT5_EXECUTION_AND_ACCEPTANCE_FA.md` و تابع `evaluate_preregistered_gate` در `Validator v4.2` قفل شدند. | `results/01` + تست `AT20` (`PASS`) |

---

## ۲. مرجع تطبیقی ۱۱ بیلد روی زیرمجموعه تاریخی `R0` (سطح معرفتی B — صرفاً مرجع پیشینی پیش از MT5 واقعی)

> **هشدار سطح معرفتی:** اعداد جدول زیر صرفاً ارزیابی مجدد **با قانون سخت Fail-Closed روی NaN/Warmup** روی داده‌های تاریخی `R0` (سطح B) است و اثرات پویا و هم‌زمانی (Concurrency) بک‌تست واقعی MT5 (سطح D) را شامل نمی‌شود. برای `S7_HB5_T01_SOFT` هیچ پیش‌بینی سود/استاپی برای `926` سیگنال تازه‌آزادشده‌ای که قبلاً در `R0` اجرا نشده‌اند ساخته نشده است.

| بیلد (`BuildID`) | دسته (`Tier`) | ستاپ (زیرمجموعه R0) | حفظ بردها (`%`) | استاپ `$300` | سود خالص زیرمجموعه (`$`) | `PF` | `BalMaxDD` (`$`) | `StressProxy $900` (`$`) *(صرفاً پراکسی حسابی)* | بلاک `B1_SIG1861` |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| **`S7_R0_CONTROL`** | `CORE` (لنگر) | `2,151` | `100.00%` | `25` | `+$1,446.87` | `1.183` | `$1,080.89` | `-$5,029.93` | `0` |
| **`S7_R1_REFERENCE`** | `CORE` (لنگر) | `1,070` | `50.53%` | `3` | `+$2,908.99` | `3.772` | `$345.26` | `+$2,349.50` | `0` |
| **`S7_HC1`** | `CORE` (محافظه‌کار) | `1,242` | `58.49%` | `3` | `+$3,237.03` | `3.902` | `$338.45` | `+$2,677.54` | `0` |
| **`S7_HC4`** | `CORE` (محافظه‌کار) | `1,364` | `64.11%` | `3` | `+$3,739.63` | `4.338` | `$333.43` | `+$3,180.14` | `0` |
| **`S7_HB1`** | `CORE` (متعادل `D<=22`) | `1,478` | `69.34%` | `4` | `+$3,922.05` | `3.736` | `$566.43` | `+$3,214.22` | `0` |
| **`S7_HB5`** | `CORE` (متعادل `D<=26`) | `1,498` | `70.25%` | `4` | `+$4,165.66` | `3.898` | `$566.43` | `+$3,457.83` | `0` |
| **`S7_HHR2`** | `CORE` (حفظ بالا) | `1,696` | `79.41%` | `9` | `+$3,246.63` | `2.098` | `$609.33` | `+$1,659.88` | `0` |
| **`S7_HB4_STEAM`** | تکمیلی (ضد غلتک + Gann) | `1,215` | `56.96%` | `2` | `+$3,392.24` | `5.106` | `$350.15` | `+$3,095.24` | **`1` (بلاک)** |
| **`S7_HC6_STEAM`** | تکمیلی (ضد غلتک بدون Gann) | `1,107` | `51.92%` | `2` | `+$2,862.64` | `4.510` | `$349.59` | `+$2,565.64` | **`1` (بلاک)** |
| **`S7_HB1_NO_DBPS`** | ابلیشن (حذف کامل `D_bps`) | `1,531` | `71.74%` | `6` | `+$4,168.14` | `3.045` | `$637.81` | `+$2,261.11` | `0` |
| **`S7_HB5_T01_SOFT`** | اکتشافی (`T01=-0.80`) | *(نیازمند MT5 واقعی — `2,445` سیگنال خام پاس پیش‌ورود شامل `926` سیگنال مرزی تازه آزادشده؛ صفر پیش‌بینی سود!)* | — | — | — | — | — | — | — |

*(تفاوت بسیار جزئی در `S7_HC4` نسبت به جدول Stage 6، مثلاً `1,364` به‌جای `1,375`، دقیقاً نتیجه اعمال سیاست سخت Fail-Closed روی ۱۹ ردیف Warmup اوایل ۲۰۱۴ برای `H4_EMA200` است که در آن هرگز `NaN` به عنوان صفر یا هم‌جهت پذیرفته نمی‌شود.)*

---

## ۳. خلاصه مصونیت هسته EA و تغییرات خط‌به‌خط (`diff/`)

فایل `diff/FAM_Stage4_vs_Stage7.diff` و گزارش `diff/DIFF_REPORT_STAGE7_LINE_BY_LINE.md` تأیید می‌کنند که **تنها ۱۱ نقطه جراحی در لایه `Phase 5 Signal Gate`** ویرایش شده و تمام بخش‌های هسته EA شامل:
- خطوط `1..1303` (پیکربندی و ورودی‌های هسته EA)،
- خطوط پس از ورودی‌های `P5` تا شروع `P5` (`16,735` خط از جمله کل موتور پیوت، واگرایی، `RX_Features`، و محاسبه فاصله پله `D`)،
- کل بخش پس از `P5_LogGateRow` از `ReferenceHandleSignal` تا انتهای فایل (`43,054` خط شامل مدیریت پله‌های لدر، حجم‌گذاری، TPها و حد ضرر `$300`)

**۱۰۰.۰۰٪ بایت‌به‌بایت بدون تغییر (BYTE-EXACT)** باقی مانده‌اند.

---

## ۴. فهرست کل فایل‌های تحویلی Stage 7

- **کد مشترک EA:** `src/FAM_Stage7_Adaptive_Hybrid.mq5`
- **تفاوت و گزارش خط‌به‌خط:** `diff/FAM_Stage4_vs_Stage7.diff` و `diff/DIFF_REPORT_STAGE7_LINE_BY_LINE.md`
- **۱۱ فایل `.set` مستقل (UTF-8 BOM + CRLF، ۲۴۹ خط هرکدام):** `sets/S7_*.set`
- **۱۱ فایل `.ini` با `ForwardMode=0` (`Forward=No`):** `tester_ini/S7_*_tester.ini`
- **ممیز جامع `Validator v4.2` و خروجی آن:** `validator/validate_stage7_v4_2.py` و `validator/validator_v4_2_prebacktest_summary.json`
- **اسکریپت‌های تولید و آرشیو بدون آلودگی:** `scripts/build_stage7_package.py` و `scripts/archive_stage7_mt5_run.ps1`
- **جداول کمی (`01..05`):**
  - `results/01_stage7_11builds_registry_and_preregistered_gates.csv`
  - `results/02_stage7_historical_r0_subset_reference_metrics.csv`
  - `results/03_stage7_preentry_vs_rx_features_parity_audit.csv`
  - `results/04_stage7_oos_correction_and_stress_proxy_errata.csv`
  - `results/05_validator_v4_2_unit_and_adversarial_tests.csv`
- **مستندات فارسی:** `PROTOCOL_STAGE7_MT5_EXECUTION_AND_ACCEPTANCE_FA.md` و `REPORT_STAGE7_IMPLEMENTATION_AND_CORRECTIONS_FA.md`
- **مانیفست هش رمزنگاری:** `SHA256_MANIFEST.csv`
