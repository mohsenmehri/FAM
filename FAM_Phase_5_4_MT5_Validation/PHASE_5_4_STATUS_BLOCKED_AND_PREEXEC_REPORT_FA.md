# گزارش وضعیت و بسته پیش‌اجرای فاز 5.4 — اعتبارسنجی واقعی MT5 (`T01_CONTROL`، `H5a`، `H4a`)

**تاریخ گزارش:** 2026-12-15  
**مبنای کد و آمار:** `mohsenmehri/FAM` — کامیت پایه `39839edd94795e0b1363e0ec045ce645519e51f5` (فاز 5.3 تکمیل‌شده)  
**پروتکل حاکم:** `FAM_Phase_5_4_MT5_Validation/PHASE_5_4_EXECUTION_PROTOCOL_FA.md` و `PHASE_5_4_DOT_HANDOFF_FA.md` (برگرفته از `e6b8babd48ca195bc86906aba1be88fb0968b090`)  
**شاخه کاری این نشست:** `arena/a9d26105-fam` *(شاخه ثابت نشست Arena — شاخه `main` و تمام فایل‌های عملیاتی و فازهای 5.1/5.2/5.3 بدون کوچک‌ترین تغییر دست‌نخورده باقی مانده‌اند)*  

---

## ۱. وضعیت اجرایی صریح (`STATUS: BLOCKED — NOT EXECUTED ON MT5`)

> **هشدار حاکمیتی و شفافیت کامل:**  
> **هیچ‌یک از ۳ اجرای واقعی Strategy Tester متاتریدر ۵ (`P54_T01_CONTROL`، `P54_H5A_DI_LE5`، `P54_H4A_CONDGANN`) در این محیط اجرا نشده‌اند و هیچ عددی به‌عنوان نتیجه واقعی MT5 حدس، برآورد یا شبیه‌سازی نشده است.**  
> طبق بند غیرقابل‌مذاکره پروتکل فاز 5.4، نتایج شبیه‌سازی ایستا (Static-Subset) فاز 5.3 به‌هیچ‌وجه جایگزین اجرای واقعی MT5 نیستند و تا پایان ۳ اجرای مستقل روی Strategy Tester واقعی، **هیچ مجوز Live/Demo صادر نمی‌شود (`NO_LIVE_APPROVAL`)**.

### فهرست دقیق پیش‌نیازهای ناموجود که مانع اجرای واقعی MT5 در این سندباکس شده‌اند

| ردیف | پیش‌نیاز الزامی فاز 5.4 | وضعیت بررسی‌شده در این سندباکس | مدرک فنی بررسی |
|---|---|---|---|
| ۱ | **ترمینال و Strategy Tester واقعی MetaTrader 5** (`terminal64.exe` / `metatester64.exe`، Build `6410` منطبق با فاز 5.1) | **موجود نیست (`MISSING`)** | محیط اجرا `Linux 6.1.158+ x86_64` بدون GUI و بدون `wine` / `wine64` است. |
| ۲ | **کامپایلر رسمی MQL5 (`metaeditor64.exe` / `mql5`)** برای ساخت فایل‌های `.ex5`، ثبت لاگ کامپایل بدون خطا و محاسبه SHA-256 فایل‌های `.ex5` | **موجود نیست (`MISSING`)** | هیچ باینری `metaeditor64.exe` یا `.ex5` در سندباکس یا مخزن موجود نیست. |
| ۳ | **دیتاست تیک واقعی خام XAUUSD بروکر مرجع (`LiteFinance-MT5-Demo`)** در بازه `2014.01.01` تا `2026.08.20` (شروع مؤثر `2014.01.03`) با مشخصات دقیق نماد، اسپرد، سوآپ، مارجین و حجم تیک (`556,507,598` تیک / `4,131,559` کندل M1 در فاز 5.1) | **موجود نیست (`MISSING`)** | در مخزن فقط آرشیوهای خروجی CSV/Log فاز 5.1 (`New1..New4`) وجود دارد، نه فایل‌های `.tkc`/`.hcc` تیک واقعی بروکر. |
| ۴ | **دسترسی به پروفایل ترمینال و Broker Symbol Specification** (`XAUUSD`, Hedging, `$100,000`, `1:100`) جهت اجرای `Model=4 (Every tick based on real ticks)` | **موجود نیست (`MISSING`)** | تنها از روی هدر ژورنال UTF-16 فاز 5.1 (`20261225.log`) مستندسازی و در فایل‌های `.ini` قالب‌بندی شده است. |

---

## ۲. یافته‌های ممیزی فنی پیش از اجرا (Forensic Pre-Execution Audit)

پیش از آماده‌سازی ۳ نسخه ایزوله، کد اصلی `FAM_Research_5_0_Fix1.mq5` (`61,869` خط)، فایل `T01_RSI_30.set` (`227` پارامتر) و لاگ واقعی فاز 5.1 (`20261225.log`) به‌صورت کامل ممیزی شدند:

1. **تأیید ۱۰۰٪ دست‌نخوردگی فایل‌های اصلی (SHA-256 Verified):**
   - `FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5`: `91c04d203dfe6c10bef03642a75ca09a2420cd761d4c7e142aecb39bf8f38f67` (**دست‌نخورده**)
   - `FAM_Research_5_0_Fix1/sets/T01_RSI_30.set`: `3a10fae56608ca5fefcb97ac9b377066b3c3fff9b92cf8fce8d62c7cfcfd7913` (**دست‌نخورده**، تطابق `227/227` پارامتر با فاز 5.1)
2. **مشخصات دقیق محیط مرجع فاز 5.1 (استخراج‌شده از ژورنال واقعی `20261225.log`):**
   - سرور بروکر: `LiteFinance-MT5-Demo` | ایجنت: `MetaTester 5` Build `6410`
   - نماد و تایم‌فریم: `XAUUSD, M1` | مدل تیک: `Every tick based on real ticks (Model=4)`
   - بازه درخواستی: `2014.01.01 .. 2026.08.21` (تنظیم خودکار تستر به شروع مؤثر `2014.01.03` و پایان `2026.08.20`)
   - سرمایه اولیه: `$100,000 USD` | اهرم: `1:100` | حجم تیک فاز 5.1: `556,507,598` تیک و `4,131,559` کندل
3. **نکته حیاتی درباره باینری فاز 5.1 (لزوم اجرای مجدد `P54_T01_CONTROL`):**
   - در گزارش ممیزی فاز 5.1 مشخص شد که در اجراهای قدیمی‌تر، فایل کامپایل‌شده `FAM_Research_4۱_0.ex5` بین `T00/T02` (`3,553,174` بایت) و `T01/T05` (`3,552,956` بایت — تفاوت `218` بایت) دو بیلد Debug متفاوت بوده و فایل `.ex5` در مخزن ذخیره نشده است. بنابراین اجرای مجدد `P54_T01_CONTROL` از همان کد منبع یکسان فاز 5.4 و مطابقت دادن آن با مرجع فاز 5.1 (`2,151` ستاپ تکمیل‌شده، `25` استاپ، `+$1,446.87`، `PF 1.183`، `MaxDD $1,080.89`) به‌عنوان **دروازه کنترل ۲ (Gate 2)** کاملاً الزامی است.
4. **بستن کامل شکاف `NOT_LOGGED_FOR_UNOPENED` بدون تغییر در منطق معاملاتی:**
   - در `FAM_Research_5_0_Fix1.mq5`، خروجی‌های زودهنگام (`DIRECTION`، `SESSION_FILTER`، `ReferenceCanOpenNewSetup` و `R33Pass`) پیش از فراخوانی `P5_EvaluateSignal` برمی‌گشتند و باعث می‌شد روی `265` سیگنال `BYPASSED` (مسدودشده توسط Concurrency) مقادیر `RSI_M5_Slope5`، `GannAligned` و `DI_AgainstCount` ثبت نشود.
   - در پچ ایزوله فاز 5.4 (`patches/P54_vs_FAM_Research_5_0_Fix1.patch`)، تابع خواندنی (Read-Only) `P5_EvaluateSignal` به همراه `P5_ComputeDiAgainst6TF` (دقیقاً منطبق با منطق ۶ تایم‌فریم `g_tf[0..5]` و `RX_FEATURE_SHIFT=1` در `RX_CaptureStep1Snapshot` بدون دستکاری هیچ بافری) **پیش از** خروجی‌های زودهنگام اجرا می‌شود و روی **۱۰۰٪ سیگنال‌های خام** (بازشده و بازنشده)، تمام ۴۵ ستون شامل `DI_AgainstCount`، `DI_WithCount`، `DI_ValidTFs`، `DI_TFMask`، `WouldAllowIfSlotFree`، `ActiveSetupsTotal`، `ActiveSameDirSetups`، `ActiveOppDirSetups`، `ActiveSetupIDs`، `AccountBalance`، `AccountEquity`، `AccountMargin`، `AccountFreeMargin`، `AccountMarginLevel`، `AccountFloatingPnL` و `SpreadPoints` ثبت می‌شوند.
   - تله‌متری تکمیلی هر ستاپ (`MaxStep`، `ReachedStep2..5`، `FinalEvent`، `FinalProfit`، `MFEMoney`، `MAEMoney`، `MaxDDMoney`، `MaxDDPct`) همچنان توسط `RX_*_Labels.csv` و حداقل سطح مارجین (`MinAccountMarginLevelPct`) توسط `FAM_R35D_*.csv` بدون هیچ تغییری ثبت می‌شود.

---

## ۳. بسته پیش‌اجرای آماده‌شده (۳ نسخه مستقل و ایزوله — آماده کامپایل در Windows MT5)

اسکریپت `scripts/01_build_p54_isolated_research_copies.py` با موفقیت اجرا شد و تمام کنترل‌های استاتیک زیر را با وضعیت **PASS** گذراند:
- **صفر خط تغییر** در منطق لات، پله‌های لدر (`Step1..Step5`)، فاصله پله‌ها، TP، SL، مدیریت خروج یا تشخیص واگرایی.
- **محدوده دقیق diff**: صرفاً خطوط enum/struct/تابع گیت فاز 5 (`1306..1313` و `18134..18904` در فایل مرجع)، قابل بررسی کامل در `patches/P54_vs_FAM_Research_5_0_Fix1.patch`.
- **تطابق کامل ستون‌های CSV**: هدر `FileWrite` = **۴۵ ستون** و ردیف `FileWrite` = **۴۵ آرگومان** (توازن کامل آکولادها و پرانتزها تأیید شده).
- **تطابق کامل `.set`ها**: در هر ۳ فایل `.set`، تمام ۲۲۵ پارامتر عملیاتی ۱۰۰٪ با `T01_RSI_30.set` یکسان‌اند و فقط `inp_p5_run_tag` و `inp_p5_filter_mode` تغییر داده شده‌اند.

| نسخه ایزوله | `inp_p5_filter_mode` | قانون دقیق گیت پیش از `OrderSend` | مسیر فایل‌های آماده |
|---|---|---|---|
| **1) `P54_T01_CONTROL`** | `1` (`P5_MODE_RSI_M5`) | `RSI_M5_Slope5 <= -1.318500` *(کنترل دقیق فاز 5.1 + لاگ کامل ۱۰۰٪ سیگنال‌های خام)* | `builds/P54_T01_CONTROL/` |
| **2) `P54_H5A_DI_LE5`** | `4` (`P5_MODE_H5A_DI_LE5`) | `(RSI_M5_Slope5 <= -1.318500) && (DI_AgainstCount <= 5)` *(ارزیابی ۶ تایم‌فریم بسته‌شده `M1..H4` پیش از `OrderSend`؛ Fail-Closed در نبود داده معتبر)* | `builds/P54_H5A_DI_LE5/` |
| **3) `P54_H4A_CONDGANN`** | `5` (`P5_MODE_H4A_CONDGANN`) | `(RSI_M5_Slope5 <= -1.318500) && ((RSI_M5_Slope5 <= -1.60) || (Gann_M15_Aligned == 1))` *(پیش از `OrderSend`؛ Fail-Closed در نبود داده معتبر)* | `builds/P54_H4A_CONDGANN/` |

> **نکته قابل تأیید پیش از شروع تست ویندوز (Gate-Stacking Confirmation):**  
> مطابق دقیق فازهای 5.2 و 5.3 که در آن‌ها `H5a` و `H4a` به‌عنوان پالایش (Refinement) روی `T01` تعریف و ارزیابی شده‌اند، در هر دو نسخه کاندیدا، شرط پایه `T01` (`RSI_M5_Slope5 <= -1.318500`) حفظ شده و شرط کاندیدا روی آن سوار شده است. در صورت تمایل به اجرای مستقل بدون شرط پایه `T01` (مثلاً روی `T00`)، پیش از کامپایل اطلاع دهید تا در همان نسخه ایزوله تنظیم شود.

---

## ۴. چک‌لیست اجرای واقعی روی Windows MetaTrader 5 و اسکریپت تحلیل خودکار پس از اجرا

### گام‌های الزامی روی سیستم ویندوز دارای MT5 (ترجیحاً Build 6410، حساب `LiteFinance-MT5-Demo`):
1. هر ۳ پوشه زیر `FAM_Phase_5_4_MT5_Validation/builds/` را به پوشه `MQL5\Experts\FAM_Phase_5_4\` در MetaTrader 5 کپی کنید و فایل‌های `.set` را در `MQL5\Profiles\Tester\` قرار دهید.
2. هر ۳ فایل `.mq5` را در **MetaEditor 5** کامپایل کنید (`0 errors, 0 warnings`) و **لاگ کامپایل + SHA-256 هر سه فایل `.ex5`** را ذخیره نمایید.
3. هر ۳ اجرا را به‌صورت **جداگانه و با کش تمیز** در Strategy Tester با تنظیمات کاملاً یکسان (`builds/*/*_tester.ini`) اجرا کنید:
   - `Symbol = XAUUSD`, `Period = M1`, `Model = Every tick based on real ticks`
   - `Date = 2014.01.03 .. 2026.08.20` *(بازه Forward از `2026.08.21` به بعد دست‌نخورده و قرنطینه بماند!)*
   - `Deposit = 100,000 USD`, `Leverage = 1:100`, `Hedging`, `Optimization = Disabled`, `Visual = Off`
4. پس از پایان هر اجرا، فایل‌های زیر را از مسیر `Tester\Agent-127.0.0.1-3000\MQL5\Files\` و لاگ تستر جمع‌آوری و در ۳ پوشه جداگانه (`P54_T01_CONTROL`, `P54_H5A_DI_LE5`, `P54_H4A_CONDGANN`) زیپ کرده و در اختیار بگذارید:
   - `Phase5_SignalGate_*.csv` (نسخه ۴۵ ستونه جدید)
   - `RX_*_Labels.csv`, `RX_*_Features.csv`, `RX_*_SetupLifecycleEvents.csv`
   - `FAM_R35D_*.csv` و `FAM_R34B_*.csv`
   - ژورنال کامل MT5 Tester (`.log`) + گزارش HTML/XML تستر + فایل‌های `.ex5` (یا هش SHA-256 و لاگ کامپایل آن‌ها)

### گام ۵ — اعتبارسنجی خودکار ۸-دروازه‌ای و تولید جدول مقایسه و MBB پس از دریافت خروجی‌های واقعی:
اسکریپت **`scripts/02_validate_p54_real_mt5_outputs.py`** آماده و تست‌شده (`--self-test PASS`) در مخزن قرار دارد. به‌محض بارگذاری ۳ پوشه خروجی واقعی MT5، با اجرای فرمان زیر تمامی خروجی‌های فاز 5.4 (تطابق تیک/محیط، کنترل `T01` با فاز 5.1، بسته شدن `NOT_LOGGED_FOR_UNOPENED`، شمارش و سود واقعی سیگنال‌های **Freed-Slot** که جایگزین `93`/`38` مورد غیرقابل‌مشاهده فاز 5.3 می‌شوند، استاپ‌ها، مارجین‌کال و حداقل Margin Level، MAE/MFE، Step4/Step5، پایداری سالانه، آزمون **Circular MBB اصلاح‌شده فاز 5.3** با `B=20,000` و `L=1,3,6,12` به روش Hall-Wilson Centered + تعدیل Holm، و مانیفست SHA-256) به‌صورت خودکار محاسبه می‌شوند:

```bash
python3 FAM_Phase_5_4_MT5_Validation/scripts/02_validate_p54_real_mt5_outputs.py \
  --t01-dir <path/to/P54_T01_CONTROL> \
  --h5a-dir <path/to/P54_H5A_DI_LE5> \
  --h4a-dir <path/to/P54_H4A_CONDGANN> \
  --out-dir FAM_Phase_5_4_MT5_Validation/results_real_mt5
```

---

## ۵. فهرست تحویلی‌های پیش‌اجرا و تضمین یکپارچگی (SHA-256)

تمام فایل‌های این بسته پیش‌اجرا و SHA-256 هر فایل در فایل `FAM_Phase_5_4_MT5_Validation/FAM_Phase_5_4_PreExec_SHA256_Manifest.csv` و جزئیات ممیزی در `FAM_Phase_5_4_PreExec_Provenance_Audit.json` ثبت شده‌اند. فایل‌های اصلی (`FAM_Research_5_0_Fix1.mq5` و `T01_RSI_30.set`) و تمامی پوشه‌های فازهای 5.1، 5.2 و 5.3 بدون کوچک‌ترین تغییر محفوظ هستند.
