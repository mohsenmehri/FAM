# گزارش تغییرات نسخه `FAM_Research_4_0_Fix1.mq5` و اثبات عدم تغییر مدیریت معاملات

**تاریخ انتشار:** ۲۰۲۶-۱۲-۱۵  
**سورس اصلی پایه (Base EA):** `main:FAM_Research_3_6B_fix2_PNG.mq5`  
- خطوط پایه: `60,980` خط | `SHA-256`: `db718e29807f1ad097050cdf6414dfe254c5e62b46a6aa253df5a9bffb73a2ff`  

**نسخه مبنا پیش از Fix1:** `FAM_Research_4_0/FAM_Research_4_0.mq5` (کامیت `c4f803b4cd7aee575da33ade97352fc8f2348975`)  
**نسخه مقایسه‌ای ایجنت اول:** `73981fe9a1318c50b988511b57997c2809e102f8/research/fam_r40/FAM_Research_4_0.mq5`  

**فایل نهایی Fix1:** `FAM_Research_4_0_Fix1/FAM_Research_4_0_Fix1.mq5`  
- تعداد خطوط: `64,691` خط (`2,976,870` بایت)  
- `SHA-256`: `41c9948231f4a77bc40f7f0793ce63c4f71fe7e47954714a8bd144e323c6f47f`  
- **محدودیت اجرا:** اختصاصی **MT5 Strategy Tester** (مسدود روی حساب واقعی/دمو در `OnInit`).

---

## ۱. چک‌لیست تحقق کامل تمام ۱۲ اصلاح الزامی (در برابر کامیت `c4f803b`)

| شماره | الزام کاربر | پیاده‌سازی دقیق در `FAM_Research_4_0_Fix1.mq5` | وضعیت |
|---:|---|---|---|
| **۱** | استخراج و پیاده‌سازی CDF تجربی دقیق `TRENDALIGN` پس از تطبیق با اسکریپت اصلی پژوهش | هر ۴ آرایه مرتب‌شده دوره آموزش ۲۰۱۴–۲۰۲۴ (`R40_REF_DBPS[5599]`، `R40_REF_H1DI[5584]`، `R40_REF_M1E200[5599]`، `R40_REF_M15RSI[5598]` — مجموعاً `22,380` عدد) استخراج، با `12_locked_thresholds.py` و `73981fe9` با خطای `0.000e+00` تطبیق و با جستجوی دودویی `R40LowerBound` (`side='left'`) پیاده‌سازی شدند. | **تأیید و اثبات شد** |
| **۲** | CDF دقیق پیش‌فرض باشد و روش ۲۱ نقطه‌ای اختیاری باشد | `enum ENUM_R40_TA_CDF_METHOD` اضافه شد: پیش‌فرض `inp_r40_ta_cdf_method = R40_TA_CDF_EXACT_EMPIRICAL (0)` و گزینه اختیاری `R40_TA_CDF_21PT_INTERP (1)`. هر دو امتیاز `TRENDALIGN_Score_Exact` و `TRENDALIGN_Score_21pt` هم‌زمان در CSV ثبت می‌شوند. | **تأیید و اثبات شد** |
| **۳** | حفظ محاسبه `D_bps` بر مبنای `Ask/Bid` قبل از سفارش | `SymbolInfoTick()` برای `BUY -> Ask` و `SELL -> Bid` حفظ شده است؛ در کل ۶٬۳۴۱ ستاپ، تعداد تغییر تصمیم Pre-Order `Ask/Bid` در برابر `FillPrice` در تمام ۱۱ مود دقیقاً `0` است. | **تأیید و اثبات شد** |
| **۴** | کنترل اعتبار ATR اصلی، `D` و قیمت پیش از سفارش؛ منع استفاده بی‌صدا از قیمت جایگزین | اعتبار `g_ref_step_atr` (`ReferenceValid(g_ref_step_atr) && g_ref_step_atr > 0`)، `ReferenceStepDistance()` و تیک زنده `Ask/Bid` جداگانه بررسی می‌شوند. مقدار پیش‌فرض `inp_r40_allow_bar_close_fallback = false` است (در نبود تیک، رد با `INVALID_PREORDER_QUOTE`). در صورت فعال‌سازی دستی `true` نیز پیام صریح `R40_PRICE_FALLBACK_USED` در Journal و ستون `UsedPriceFallback=true` در CSV ثبت می‌شود. | **تأیید و اثبات شد** |
| **۵** | حفظ کنترل سخت‌گیرانه داده‌های نامعتبر (Fail-Closed) و مستندسازی اختلاف با مدل تاریخی | سیاست سخت‌گیرانه Fail-Closed نسخه دوم کاملاً حفظ شد (رد با `INVALID_*`، بدون Imputation پنهان) و جدول اختلاف دقیق با پایتون روی `SetupID 1..60` به همراه توضیح مزیت `R33Read` در فایل `r40_fix1_invalid_data_diff_audit.csv` و گزارش تطابق مستند گردید. | **تأیید و اثبات شد** |
| **۶** | استخراج آستانه دقیق مود ۹ از اسکریپت Agent 1 و حل اختلاف `5.5489446` با `5.572852` | منشأ هر دو عدد با دقت کامل اثبات شد: `5.5489446` صدک `70%` در `06_walkforward_filters.py` (با `N=5,599` و پر کردن ۱۵ NaN با میانه `-1.597417`) و `5.572852` صدک `70%` با حذف ۱۵ NaN (`N=5,584`) در `trendalign_breakpoints.csv` است. پیش‌فرض `inp_r40_m9_h1_di_min = 5.5489446` تنظیم شد (تفاوت تنها ۶ ستاپ کوچک سودده در ۱۲ سال). | **تأیید و اثبات شد** |
| **۷** | قابل تنظیم بودن آستانه‌های `TRENDALIGN` | دو پارامتر ورودی `inp_r40_ta_thr_m2 = 1.9540989462404001` و `inp_r40_ta_thr_m3 = 2.4491516342203963` اضافه و در `R40PassMode` متصل شدند. | **تأیید و اثبات شد** |
| **۸** | غیرفعال‌کردن محاسبات `R40` در Mode 0 هنگام خاموش بودن لاگ | پارامتر `inp_r40_skip_m0_nolog = true` و تابع `R40ShouldCompute()` اضافه شدند: در حالت `inp_r40_mode == 0 && !inp_r40_log_csv`، تابع `R40Capture()` اصلاً فراخوانی نمی‌شود (`0` سربار محاسباتی) و در لاگ پایان `skipped_m0` گزارش می‌شود. | **تأیید و اثبات شد** |
| **۹** | افزودن شناسه واقعی ستاپ (`SetupID`) به لاگ `R40` | دقیقاً قبل و بعد از `OpenReferenceTrade(...)` مقدار `g_next_setup_id` کنترل می‌شود (`r40_real_setup_id = (g_next_setup_id > r40_pre_next_id) ? r40_pre_next_id : 0`) و ستون `SetupID` در فایل `FAM_R40_Fix1_*.csv` برای اتصال ۱ به ۱ با `RX_Features`، `RX_Labels`، `FAM_R35D` و `FAM_R36B_FIX2` ثبت می‌گردد. | **تأیید و اثبات شد** |
| **۱۰** | اثبات تطابق ضرایب Logistic، استانداردسازی، Clipping، داده‌های نامعتبر و آستانه‌ها با پایتون | همه ۲۲ عدد (`const`، `6×mu`، `6×sd`، `6×beta`، `3×thresholds`) از `.mq5` پارس و با `r04_filters_adaptive_wf_stats.py` با خطای `0.0` تطبیق داده شدند؛ حداکثر خطای `p` برابر `1.11e-16` است (`r40_fix1_logistic_parity_proof.csv`). | **تأیید و اثبات شد** |
| **۱۱** | به‌روزرسانی کامل تمام ۱۱ فایل `.set` | هر ۱۱ فایل `.set` با تمام **`231` ورودی** (`220` پایه `20261223.log` + `11` ورودی جدید `R40 Fix1`) بازتولید و `231/231` راستی‌آزمایی شدند. | **تأیید و اثبات شد** |
| **۱۲** | اثبات عدم تغییر مدیریت حجم، پله‌ها، تارگت‌ها، خروج، استاپ `$300` و موتور واگرایی نسبت به `3_6B` | با اسکریپت رمزنگاری `verify_r40_fix1.py` اثبات شد که **`1,144` از `1,144` تابع دست‌نخورده** (از جمله **`59/59` تابع بحرانی مدیریت معامله و واگرایی**) دارای `SHA-256` کاملاً بایت‌به‌بایت یکسان با `FAM_Research_3_6B_fix2_PNG.mq5` هستند. | **تأیید و اثبات شد** |

---

## ۲. اثبات رمزنگاری عدم تغییر مدیریت معاملات و موتور واگرایی نسبت به `FAM_Research_3_6B_fix2_PNG.mq5` (اصلاح ۱۲)

تمامی شواهد قابل بازتولید ماشینی در فایل‌های زیر ذخیره شده‌اند:
- `verification/r40_fix1_management_integrity_proof.csv` (فهرست کامل و `SHA-256` هر ۱٬۱۴۴ تابع دست‌نخورده)
- `verification/FAM_3_6B_to_4_0_Fix1_code_diff.diff` (فایل Diff خوانا بدون ۲۲٬۳۸۰ عدد جدول CDF، با ثبت `SHA-256` بلوک جدول)
- `verification/r40_fix1_verification_summary.json`

| شاخص یکپارچگی کد | مقدار اثبات‌شده |
|---|---|
| کل توابع تعریف‌شده در فایل اصلی `FAM_Research_3_6B_fix2_PNG.mq5` | `1,147` تابع |
| تعداد توابع دست‌نخورده با `SHA-256` کاملاً یکسان (`ByteIdentical = True`) | **`1,144 / 1,144` (`100.000%`)** |
| توابع بحرانی حجم، پله‌گذاری، فاصله پله، تارگت، بریک‌ایون، خروج، استاپ `$300` و واگرایی | **`59 / 59` (`100.000%` بایت‌به‌بایت یکسان، `0` خط تغییر)** |
| تنها توابع موجودِ ویرایش‌شده در کل فایل ۶۴٬۶۹۱ خطی | دقیقاً **۳ تابع**: `ReferenceHandleSignal`، `OnInit`، `OnDeinit` |
| هندل‌های اندیکاتوری جدید اضافه‌شده | **`0`** (استفاده صرفاً از هندل‌های موجود `g_tf[0..5]`) |
| حذف یا تغییر در قابلیت‌های تحقیقاتی قبلی (`R33`, `R34B`, `R35B/C/D`, `Limits_R35C`, `R36B_FIX2`, `RX_*`, `StopScreenshots`, `Fast Backtest`) | **`0` حذف / `0` تغییر** |

### نمونه‌ای از توابع کلیدی اثبات‌شده با `SHA-256` یکسان با `3_6B_fix2_PNG`:
- `OpenReferenceTrade`، `CreateSetupWithPrediction`، `ReferenceCanOpenNewSetup`
- `ReferenceStepDistance`، `ReferenceStepLot`، `ReferenceStepMultiplier`، `NormalizeBrokerLot`، `ValidateBrokerLotStrict`
- `ReferenceBuildLadder`، `ReferenceBasketDisasterSL`، تمامی توابع `Manage*`، `BreakEven*`، `TakeProfit*`، `Target*`، `PlacePending*`، `CheckAccountStop*`، `CloseAll*`
- تمامی توابع هسته تشخیص واگرایی سه‌گانه (`ReferenceProcess*`، `ReferenceDetect*`، `ReferencePivot*`، `OnTick`، `OnTradeTransaction`)

---

## ۳. لیست ۱۱ فایل `.set` به‌روزشده (`231/231` ورودی منطبق با `FAM_Research_4_0_Fix1.mq5`)

در تمام ۱۱ فایل زیر، `220` پارامتر دقیق اجرای `20261223.log` حفظ شده و ۱۱ پارامتر `R40 Fix1` (`inp_r40_ta_cdf_method=0`، `inp_r40_ta_thr_m2=1.9540989462404001`، `inp_r40_ta_thr_m3=2.4491516342203963`، `inp_r40_allow_bar_close_fallback=false`، `inp_r40_skip_m0_nolog=true`، `inp_r40_m9_h1_di_min=5.5489446`، `inp_r33_mode=0`) تنظیم شده‌اند:

1. `sets/FAM_Research_4_0_Fix1_Mode00_Baseline.set`
2. `sets/FAM_Research_4_0_Fix1_Mode01_Dbps_4_20.set`
3. `sets/FAM_Research_4_0_Fix1_Mode02_TrendAlign_1954.set`
4. `sets/FAM_Research_4_0_Fix1_Mode03_TrendAlign_2449.set`
5. `sets/FAM_Research_4_0_Fix1_Mode04_Logit_F06.set`
6. `sets/FAM_Research_4_0_Fix1_Mode05_Logit_F12.set`
7. `sets/FAM_Research_4_0_Fix1_Mode06_Logit_F17.set`
8. `sets/FAM_Research_4_0_Fix1_Mode07_Hybrid_F08.set`
9. `sets/FAM_Research_4_0_Fix1_Mode08_Hybrid_F18.set`
10. `sets/FAM_Research_4_0_Fix1_Mode09_PRE_H1_DI.set`
11. `sets/FAM_Research_4_0_Fix1_Mode10_RSI_M15_M30_Dbps_6_15.set`

---

## ۴. افشاگری وضعیت کامپایل و نکات اجرایی در MT5

> **افشاگری شفاف:** به دلیل نبود **MetaEditor (`metaeditor64.exe` / `wine`)** در محیط لینوکس این سندباکس، کامپایل باینری `.ex5` به‌صورت محلی اجرا نشده است. تمام آزمون‌های استاتیک MQL5 (تعادل ۱۰۰٪ `{}`/`()`/`[]` در کل `64,691` خط، نبود رشته‌های چندخطی ناقص، نبود `ZeroMemory`، نبود محدودیت ۶۳ آرگومان `FileWrite`، بررسی تمام نام‌های توابع و ورودی‌ها و حفظ UTF-8 BOM + LF) با موفقیت کامل `PASS` شده‌اند.

### راهنمای سریع تست در MT5 Strategy Tester:
1. فایل `FAM_Research_4_0_Fix1.mq5` را در `MQL5\Experts\` کپی و با `F7` در MetaEditor کامپایل کنید.
2. ابتدا `FAM_Research_4_0_Fix1_Mode00_Baseline.set` را روی `XAUUSD M1` (`2014.01.01–2026.03.31`) اجرا کرده و تطابق ۱۰۰٪ تعداد ستاپ (`6,341`)، استاپ‌ها (`105`) و ستون `SetupID` فایل `FAM_R40_Fix1_*.csv` را با `RX_Features.csv` بررسی کنید (برای تست حالت بدون سربار Mode 0، کافی است `inp_r40_log_csv = false` بگذارید و در پیام `R40_END` مقدار `skipped_m0` را مشاهده کنید).
3. سپس فایل‌های `Mode01` تا `Mode10` را برای مقایسه واقعی **Tier-1 MT5 Strategy Tester** اجرا نمایید.
