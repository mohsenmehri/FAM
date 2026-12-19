# متمم ممیزی فورنزیک آرتیفکت‌های بک‌تست `test1` (Provenance، اسکرین‌شات، MarketEdge و OnDeinit/Performance)

**تاریخ تهیه:** `2026-12-15` (مطابق ساعت محیط سندباکس)  
**شاخه مستقل این متمم:** `arena/a9d26105-fam` (مبتنی بر `TEST_ARTIFACT_AUDIT.md` در کامیت `9a14b49dd9e6b922ffb9eca050e3affcfa3143aa`)  
**گزارش مرجع پیشین:** `TEST_ARTIFACT_AUDIT.md`  
**محدوده و قیود اجرا:** ممیزی صرفاً خواندنی (Read-Only) روی تاریخچه گیت، کدهای مرجع و فایل‌های `origin/main:test1/`؛ **صفر تغییر در هرگونه فایل `.mq5`**، **صفر Merge**، و **عدم وجود MetaEditor / MT5 / Wine** در محیط سندباکس (هیچ کامپایل یا بازاجرایی انجام نشده است).

---

## خلاصه اجرایی و جدول اصلاح موارد نیازمند تصحیح در `TEST_ARTIFACT_AUDIT.md`

هدف این متمم، رفع ابهام‌های منشأ (Provenance) و اصلاح هرگونه نتیجه‌گیری بیش‌ازحد قطعی در `TEST_ARTIFACT_AUDIT.md` با تفکیک دقیق بین **نسخه `9.242`** (فایل موجود در `origin/main` کنار `test1/`) و **خانواده نسخه `9.243`** (`8a4d4fe` تا `7adff72`) است.

| موضوع | برداشت پیشین در `TEST_ARTIFACT_AUDIT.md` | حکم دقیق و اصلاح‌شده در این متمم | سطح قطعیت |
| :--- | :--- | :--- | :--- |
| **سورس و EX5 واقعیِ `test1`** | فرض شد `test1/` قطعاً خروجی کامیت `7adff72` (`audit/fam-923-profiler`) است. | **۱)** فایل `9.242` روی `origin/main` (`Bot/...patched - Copy.mq5`) و سایر فایل‌های روی `main` با ۵ مدرک مستقل **۱۰۰٪ رد می‌شوند**.<br>**۲)** `test1/` قطعاً توسط یک بیلد از **نسخه `9.243` از کامیت `8a4d4fe` به بعد** تولید شده است.<br>**۳)** تفکیک قطعی میان ۴ کامیت `8a4d4fe`، `508da0d`، `d742dc7` و `7adff72` (یا بیلد محلی کامیت‌نشده روی آن‌ها) صرفاً از روی ۱۵ فایل `test1/` ممکن نیست (**`UNKNOWN`**)؛ زیرا هر ۴ کامیت ۱۵ فایل `FILE_COMMON` را بایت‌به‌بایت یکسان تولید می‌کنند. همچنین `.set`، `.ex5`، `EX5 SHA256`، Compile Journal و Backtest Report همگی **`UNKNOWN`** (موجود در مخزن نیستند). | **رد `9.242`: قطعی (۱۰۰٪)**<br>**اثبات `9.243 >= 8a4d4fe`: قطعی (۱۰۰٪)**<br>**تک‌کامیت دقیق و EX5/SET: `UNKNOWN`** |
| **علت نبود اسکرین‌شات‌ها** | صرفاً به گیت `inp_tester_screenshot_enable = false` در `7adff72` نسبت داده شد. | تفکیک کامل دو نسخه ضروری است:<br>- در **`9.242`**: اصلاً هیچ کد اسکرین‌شاتی وجود ندارد (`0` خط).<br>- در **`9.243` (`8a4d4fe` / `508da0d`)**: گیت `inp_tester_screenshot_enable` هنوز وجود ندارد و با پیش‌فرض باید `3` PNG (`1` STOP + `2` WIN) تولید می‌شد (نبودن آن‌ها فقط با تغییر `.set` یا آپلود نشدن پوشه‌های PNG توجیه می‌شود).<br>- در **`9.243` (`d742dc7` / `7adff72`)**: گیت `inp_tester_screenshot_enable = false` (`L1295`) در Tester هر دو مسیر STOP و WIN را به `0` فایل مسدود می‌کند. | **مکانیزم هر نسخه: قطعی**<br>**علت قطعی در `test1`: وابسته به زیرنسخه (`d742dc7`/`7adff72` در برابر `8a4d4fe`/`508da0d`) و نبود `.set`** |
| **علت خالی بودن `MarketEdge`** | صرفاً به نبود Call Site در `9.243` (`7adff72`) اشاره شد. | ردیابی کامل Runtime برای هر دو نسخه:<br>- در **`9.242`**: با وجود ۱ Call Site برای هرکدام از `ME_RegisterConfirmedDivergence` (`L16992`) و `ME_MarkExecuted` (`L18074`)، در حالت پیش‌فرض (`inp_use_divergence_reference_strategy = true` در `L851` و `inp_div3_span_shadow_enabled = false` در `L1012`) شرط خروج زودهنگام `ProcessNewBar()` (`L49399`) و انشعاب `OnTick()` (`L49090`) تعداد فراخوانی Runtime را **دقیقاً به `0`** می‌رسانند؛ و در حالت `shadow_audit_only = true` نیز `OnDeinit` در `L47568` پیش از `ME_ExportCSV()` (`L47620`) با `return` خارج می‌شود!<br>- در **`9.243`**: هر دو تابع از کامیت `fa2bdc9` به بعد `0` Call Site دارند و مستقل از هر `.set`، فراخوانی Runtime = `0` است. | **قطعی (۱۰۰٪)** برای هر دو نسخه |
| **اجرای `FAMPerfReport()` در `OnDeinit`** | وجود ۵ فایل `RX_*` به‌عنوان نشانه رسیدن `OnDeinit` به `FAMPerfReport(reason)` تعبیر شد. | **اصلاح مهم:** وجود ۵ فایل `RX_*` تنها ثابت می‌کند `OnDeinit` حداقل تا `RX_ExportAll()` (`L47238`) اجرا شده است؛ **ثابت نمی‌کند `FAMPerfReport()` (`L47241`) اصلاً در EX5 وجود داشته یا اجرا شده باشد!** (زیرا ۳ کامیت `8a4d4fe`/`508da0d`/`d742dc7` اصلاً `FAMPerfReport` ندارند، `FAMPerfReport` پس از `GannFanDeleteChartObjects()` و `S2D_FinalCleanupOnly()` آخرین خط `OnDeinit` است، و نه `PERF_AUDIT_*.csv` و نه Tester Journal موجود نیست). وضعیت واقعی اجرای `FAMPerfReport()` در `test1`: **`UNKNOWN`**. | **قطعی (`UNKNOWN` بودن اثبات اجرا)** |

---

## بخش ۱: ممیزی دقیق منشأ سورس و EX5 برای بک‌تست `test1`

### ۱.۱. وضعیت تمام آرتیفکت‌های منشأ (Provenance Checklist) در کل مخزن و تاریخچه گیت

کل شاخه‌های ریموت (`14` شاخه روی `origin`) و تاریخچه کامل قابل‌دسترس گیت برای یافتن فایل‌های `.ex5`، `.set`، لاگ کامپایل (Compile Journal) و گزارش بک‌تست MT5 (`.htm`/`.html`/`.xml`/`.log`) جست‌وجو شد:

| آرتیفکت منشأ | وضعیت در مخزن / کامیت `5cca9eb` / کل شاخه‌ها | مقدار / حکم رسمی |
| :--- | :--- | :--- |
| **فایل تنظیمات (`.set`)** | هیچ فایل `*.set` در هیچ شاخه یا کامیتی وجود ندارد. | **`UNKNOWN`** (موجود نیست) |
| **فایل اجرایی کامپایل‌شده (`.ex5`)** | هیچ فایل `*.ex5` در هیچ شاخه یا کامیتی وجود ندارد. | **`UNKNOWN`** (موجود نیست) |
| **هش `SHA256` فایل `.ex5`** | بدون وجود باینری `.ex5` یا لاگ معتبر، غیرقابل محاسبه است. | **`UNKNOWN`** |
| **لاگ کامپایل (MetaEditor Compile Journal)** | هیچ لاگ کامپایلی در مخزن وجود ندارد. | **`UNKNOWN`** (موجود نیست) |
| **گزارش بک‌تست MT5 (`Report.htm` / `Report.xml`)** | هیچ گزارش HTML/XML در مخزن وجود ندارد. | **`UNKNOWN`** (موجود نیست) |
| **لاگ Strategy Tester Journal مربوط به `test1`** | هیچ لاگ Tester مربوط به `test1` وجود ندارد. *(توضیح در بخش ۱.۴: فایل `20261215.log` روی شاخه `audit/fam-923-profiler` متعلق به یک تست دیگر در `2026-12-15` است و به `test1` ربطی ندارد.)* | **`UNKNOWN`** (موجود نیست) |
| **خانواده سورس تولیدکننده `test1/`** | اثبات‌شده با ۵ اثرانگشت مستقل ساختاری و عددی روی فایل‌های `origin/main:test1/` | **نسخه `9.243`، کامیت `>= 8a4d4fe` (`2026-12-19 23:41:53 +0330`)** |
| **تک‌فایل سورس دقیق (`Source SHA256`) درون خانواده `9.243`** | `4` کامیت در مخزن (`8a4d4fe`, `508da0d`, `d742dc7`, `7adff72`) با ۱۵ فایل `FILE_COMMON` در `test1/` سازگارند و بایت‌به‌بایت همین ۱۵ فایل را می‌سازند. | **تعیین تک‌کامیت قطعی = `UNKNOWN`** *(نامزدهای سازگار در جدول ۱.۲ فهرست شده‌اند)* |

---

### ۱.۲. ماتریس اثرانگشت فورنزیک: مقایسه `9.242` (`patched - Copy.mq5`) و سایر کاندیداها در برابر `test1/`

در کامیت `5cca9ebcd1062f2e1dd973715e618bf9abca5929` روی `origin/main` (`2026-12-20 01:05:45 +0330`، پیام کامیت: `re`) علاوه بر پوشه `test1/`، فایل زیر نیز به مخزن اضافه شده است:
`Bot/v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched - Copy.mq5`

بررسی دقیق محتوا و مقایسه تمام نامزدهای `.mq5` موجود در شاخه‌های `origin`:

| نامزد سورس (شاخه / کامیت / مسیر) | تاریخ کامیت | نسخه (`#property version`) | خطوط / حجم (بایت) | `SHA256` سورس | وجود `DivergenceCandidates` | وجود `GannSignal` | وجود ستون `PrimaryFanBullish` | ضرایب پله `1,2,3,4,5` (`ReferenceStepMultiplier`) | گیت `inp_tester_screenshot_enable` | وجود `FAMPerfReport` | سازگاری با `test1/` |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`origin/main` (`5cca9eb`)**<br>`Bot/...patched - Copy.mq5` | `2026-12-20 01:05:45 +0330` | **`9.242`** | `54,471` / `2,306,927` | `77d6ea221e7909f58b0db61d5c87961c5a03bee2d6e8e106730cae5d9599bff8` | **خیر** | **خیر** | **خیر** | خیر *(فرمول قدیمی)* | **خیر** *(اسکرین‌شات ندارد)* | **خیر** | **رد قطعی (ناممکن)** |
| **`origin/main` (`5cca9eb`)**<br>`Bot/V3.mq5` | `2026-12-20 01:05:45 +0330` | `9.242` | — | `a8864dd0...` | **خیر** | **خیر** | **خیر** | خیر | خیر | خیر | **رد قطعی (ناممکن)** |
| **`origin/main` (`5cca9eb`)**<br>`Bot/v2_patched.mq5` | `2026-12-20 01:05:45 +0330` | `9.241` | — | `3bd4a8ae...` | **خیر** | **خیر** | **خیر** | خیر | خیر | خیر | **رد قطعی (ناممکن)** |
| **`origin/arena/a9d26105-fam` (`ce3d3f4`)**<br>`Bot/...patched.mq5` | پیش از `8b7a68a` | `9.242` | — | `614ca712cc3ff6cbad864a9a4013709e2c4f52e7784d086e1401eee3cddfdb38` | **خیر** | **خیر** | **خیر** | خیر | خیر | خیر | **رد قطعی (ناممکن)** |
| **`origin/review/fam-safety-audit-2026-12-19` (`8a4d4fe`)**<br>`Bot/...patched.mq5` | `2026-12-19 23:41:53 +0330` | **`9.243`** | `60,135` / `2,582,732` | `a4c86706ae4aebcee83b1b4c2dc0014412775bcec0424ea25d28f13bf5a9988b` | **بله** | **بله** | **بله** | **بله (`1,2,3,4,5`)** | **خیر** | **خیر** | **سازگار (از نظر CSV)** *(نبود PNG نیازمند توضیح `.set` یا حذف دستی)* |
| **`origin/review/fam-mtf-cache-fast-defaults-2026-12-20` (`508da0d`)**<br>`Bot/...patched.mq5` | `2026-12-20 00:16:24 +0330` | **`9.243`** | `60,151` / `2,583,410` | `0fb7b54722082284e6399ef62f8751d201ea3457018ca0eeb49d06bd12cbf86e` | **بله** | **بله** | **بله** | **بله (`1,2,3,4,5`)** | **خیر** | **خیر** | **سازگار (از نظر CSV)** *(نبود PNG نیازمند توضیح `.set` یا حذف دستی)* |
| **`origin/review/fam-fast-backtest-no-png-2026-12-20` (`d742dc7`)**<br>`Bot/...patched.mq5` | `2026-12-20 00:24:40 +0330` | **`9.243`** | `60,160` / `2,583,787` | `a3b694916e2367e0fe827889b3f3ca9a2718d2987e504d13340c80c716c645e9` | **بله** | **بله** | **بله** | **بله (`1,2,3,4,5`)** | **بله (`false`)** | **خیر** | **سازگار کامل (CSV + نبود PNG با پیش‌فرض)** |
| **`origin/audit/fam-923-profiler` (`7adff72`)**<br>`Bot/...patched.mq5` | `2026-12-20 00:50:41 +0330` | **`9.243`** | `60,389` / `2,603,556` | `8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99` | **بله** | **بله** | **بله** | **بله (`1,2,3,4,5`)** | **بله (`false`)** | **بله** | **سازگار کامل (CSV + نبود PNG با پیش‌فرض + نزدیک‌ترین زمان به `5cca9eb`)** |

---

### ۱.۳. پنج اثبات قطعی برای رد کامل `9.242` (`patched - Copy.mq5`) و دلیل عدم تفکیک قطعی میان ۴ کامیت `9.243`

#### الف) چرا `9.242` (`patched - Copy.mq5`) قطعاً سورس اجرای `test1` نبوده است؟
1. **فایل `FAM_MT5Research_TESTER_123456_XAUUSD_1391382060_448646453_DivergenceCandidates.csv` (`9,580,835` بایت، `19,337` ردیف، `MT5_DIV_CANDIDATE_V1`):** اکسپورتر `ReferenceResearchLogCandidates` اصلاً در `9.242` وجود ندارد و اولین‌بار در کامیت `8b7a68a` (`9.243`, `2026-12-19 23:37:16 +0330`) وارد کد شده است.
2. **فایل `FAM_MT5Research_TESTER_123456_XAUUSD_1391382060_448646453_GannSignal.csv` (`181,112` بایت، `606` ردیف، `MT5_GANN_SIGNAL_V1`):** کل سیستم Gann Signal Exporter در `9.242` غایب است.
3. **ستون دقیق `PrimaryFanBullish` در هدر `..._GannSignal.csv`:** این ستون فقط از کامیت `8a4d4fe` (`2026-12-19 23:41:53 +0330`) به بعد به کد اضافه شده است.
4. **ریاضیات دقیق BE پله‌های ۱ تا ۵ در `test1/RX_XAUUSD_RX_1391212800_XAUUSD_Features.csv` (ردیف اول، `SetupID=1`, `SELL`):**
   - `PlannedEntry = 1243.68`, `Step2 = 1244.34`, `Step3 = 1245.68`, `Step4 = 1247.68`, `Step5 = 1251.02`
   - مقادیر ثبت‌شده در فایل: `BE2 = 1244.12`, `BE3 = 1244.90`, `BE4 = 1246.01`, `BE5Nominal = 1247.68`
   - بررسی فرمول میانگین وزنی با ضرایب خطی `1x, 2x, 3x, 4x, 5x` (تابع `ReferenceStepMultiplier` در `9.243` خط `L14668`، معرفی‌شده در `bb78e6e`):
     - `(1*1243.68 + 2*1244.34)/3 = 1244.12` (تطابق کامل)
     - `(1*1243.68 + 2*1244.34 + 3*1245.68)/6 = 1244.90` (تطابق کامل)
     - `(1*1243.68 + 2*1244.34 + 3*1245.68 + 4*1247.68)/10 = 1246.012` (تطابق کامل)
     - `(1*1243.68 + 2*1244.34 + 3*1245.68 + 4*1247.68 + 5*1251.02)/15 = 1247.681` (تطابق کامل)
5. **نتیجه:** حضور فایل `9.242` (`patched - Copy.mq5`) در کامیت `5cca9eb` روی `main` صرفاً به دلیل آپلود/ثبت هم‌زمان نسخه قدیمی‌تر (Copy) روی `main` بوده و هیچ رابطه تولیدی با پوشه `test1/` ندارد.

#### ب) چرا تفکیک قطعی بین `8a4d4fe`، `508da0d`، `d742dc7` و `7adff72` از روی `test1/` غیرممکن (`UNKNOWN`) است؟
با بررسی کامل `git diff 8a4d4fe..d742dc7` و `git show --stat 7adff72`:
- **`8a4d4fe -> 508da0d`:** تنها ۳ تغییر دارد: (۱) پیش‌فرض `inp_reference_tester_replay` از `true` به `false` (فقط روی Journal اثر دارد، نه فایل‌های `FILE_COMMON`)؛ (۲) حذف رسم لیبل `DIVSIG_*` روی چارت در Tester غیربصری؛ (۳) کشینگ بازخوانی `g_tf[1..5]` در `ProcessNewBar()` به ازای باز شدن بار جدید هر تایم‌فریم. بررسی تمام مصرف‌کنندگان `g_tf[1..5]` نشان داد که همگی یا صرفاً بارهای بسته‌شده (`shift >= 1`) را می‌خوانند یا (مثل `RX_CaptureStep1Snapshot` و `CF_LogEvent`) قبل از خواندن بار `0` راساً `CopyIndicatorBuffers` صدا می‌زنند (بررسی ردیف‌های هم‌بار H4 در `test1/RX_..._Features.csv` مثل `Setup 36/37` در `2014.02.28 08:00` تأیید کرد `H4_RSIForming` از `48.058825` به `50.602016` تغییر کرده و توسط `508da0d` فریز نشده است). پس `508da0d` هیچ تغییر قابل‌مشاهده‌ای در ۱۵ فایل `test1/` ایجاد نمی‌کند.
- **`508da0d -> d742dc7`:** تنها افزودن `inp_tester_screenshot_enable = false` و `StopScreenshotEnabled()`/`WinScreenshotEnabled()` است. این تغییر هیچ تغییری در ۱۵ فایل CSV/JSON/TXT نمی‌دهد، اما **تولید PNGها در Tester را به صفر می‌رساند** (که با نبود هرگونه PNG در `test1/` همخوانی دارد).
- **`d742dc7 -> 7adff72`:** تنها افزودن پروفایلر `FAMPerf*` است که خروجی خود را فقط در **Tester Journal** و **Sandbox محلی Agent** (`PERF_AUDIT_*.csv` بدون `FILE_COMMON`) می‌نویسد و ۱۵ فایل `FILE_COMMON` را بایت‌به‌بایت بدون تغییر نگه می‌دارد.
- **قرائن غیرقطعی (Circumstantial Evidence — نه اثبات):** کامیت `7adff72` در ساعت `00:50:41 +0330` ثبت شده و دقیقاً ۱۵ دقیقه بعد کامیت `5cca9eb` پوشه `test1/` را در `01:05:45 +0330` روی `main` پوش کرده است؛ همچنین نبودن هیچ PNG در `test1/` با رفتار پیش‌فرض `d742dc7` و `7adff72` سازگارتر است تا `8a4d4fe`/`508da0d`. با این حال، بدون `.ex5`، `EX5 SHA256`، `.set` یا Tester Journal، انتخاب قطعی یک تک‌کامیت از میان `{8a4d4fe, 508da0d, d742dc7, 7adff72}` (یا یک بیلد محلی کامیت‌نشده) از نظر فورنزیک **`UNKNOWN`** اعلام می‌شود.

---

### ۱.۴. تعیین تکلیف فایل `20261215.log` (موجود روی شاخه `audit/fam-923-profiler`)

برای پرهیز از هرگونه خطای انتساب، فایل `20261215.log` (`6,511` خط) بررسی شد و **به‌طور قطعی نامرتبط با `test1/`** تشخیص داده شد:
- **نام باینری در خط ۱:** `debug version of "v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched (1).ex5" detected`
- **خروجی `TV_REPLAY` فعال است:** خطوط پایانی شامل `TV_REPLAY|Bar=2014.03.13 05:27|...` است (در حالی که از `508da0d` به بعد پیش‌فرض `inp_reference_tester_replay = false` شده است).
- **زمان توقف تست:** `2014.03.13 05:28:02` با خط پایانی `Tester stopped by user` — در حالی که اجرای `test1/` به‌طور کامل تا `2014.04.20` ادامه داشته و به اتمام طبیعی رسیده است (`Censored = 0`).

---

## بخش ۲: ممیزی مجدد علت نبود اسکرین‌شات‌ها به‌تفکیک نسخه (`9.242` در برابر `9.243`)

### ۲.۱. وضعیت در نسخه `9.242` (`origin/main:Bot/...patched - Copy.mq5`)
- جست‌وجوی کامل روی تمام `54,471` خط نشان داد **هیچ‌یک** از توابع و ورودی‌های زیر در `9.242` وجود **ندارد** (`0` مورد):
  - `inp_screenshot_on_stop`, `inp_win_screenshot_enable`, `inp_tester_screenshot_enable`
  - `CaptureStopScreenshotForSetup`, `CaptureStopScreenshotInternal`, `CaptureWinScreenshotForSetup`
  - `SavePng24Bitmap`, `ChartScreenShot`
- **علت نبود اسکرین‌شات در `9.242`:** این قابلیت در نسخه `9.242` اساساً پیاده‌سازی نشده است (`0` فایل PNG در هر حالت).

### ۲.۲. وضعیت در نسخه `9.243` (دو زیرمجموعه متمایز)

#### زیرمجموعه ۲.۲.الف — کامیت‌های `8a4d4fe` و `508da0d` (پیش از `d742dc7`)
- کد کامل رندر خالص MQL5 (`SavePng24Bitmap`، `CaptureStopScreenshotInternal`، `CaptureWinScreenshotForSetup`) **وجود دارد** و در حالت Strategy Tester غیربصری نیز کار می‌کند (مستقل از `ChartScreenShot`).
- ورودی `inp_tester_screenshot_enable` هنوز **وجود ندارد**.
- شروط پیش‌فرض:
  - `inp_screenshot_on_stop = true`، `inp_stop_screenshot_copy_common = true`
  - `inp_win_screenshot_enable = true`، `inp_win_screenshot_every_n = 50`، `inp_win_screenshot_max_step = 2`
- اگر `test1/` با یکی از این دو کامیت و با پیش‌فرض‌ها اجرا شده باشد، برای داده‌های `test1` (`1` استاپ Setup #53 + `91` برد TP) باید **حداقل `3` فایل PNG** (`1` STOP + `2` WIN برای برد اول و ۵۱ام) هم در Agent Sandbox و هم در `FILE_COMMON` (`StopScreenshots\` و `WinScreenshots\`) ایجاد می‌شد؛ در این صورت نبود PNG در `test1/` تنها می‌تواند ناشی از خاموش کردن ورودی‌ها در `.set` (`UNKNOWN`) یا کپی نکردن زیرپوشه‌های PNG هنگام ایجاد پوشه `test1/` باشد.

#### زیرمجموعه ۲.۲.ب — کامیت‌های `d742dc7` و `7adff72` (`audit/fam-923-profiler`)
- در `d742dc7` (و باقی‌مانده در `7adff72`) ورودی و گیت‌های زیر اضافه شده‌اند:
  - `input bool inp_tester_screenshot_enable = false;` (`L1295` در `7adff72`)
  - `bool StopScreenshotEnabled() { return inp_screenshot_on_stop && (!g_testing || inp_tester_screenshot_enable); }` (`L13344`)
  - `bool WinScreenshotEnabled() { return inp_win_screenshot_enable && (!g_testing || inp_tester_screenshot_enable); }` (`L13348`)
- تمام نقاط فراخوانی اسکرین‌شات (`OnInit` `L46599/46605`، `AccountStopCheck` `L43850/43873`، `CloseSetupWithReason` `L45119/45173/45175`، `HandleExternalClose` `L48873`، `CaptureStopScreenshotInternal` `L54712`، `CaptureStopScreenshotForSetup` `L54900`، `CaptureWinScreenshotForSetup` `L54913`) به این دو تابع متصل شده‌اند.
- در Strategy Tester (`g_testing == true`) با مقدار پیش‌فرض `inp_tester_screenshot_enable = false`:
  - `StopScreenshotEnabled() == false` -> **`0` فایل STOP PNG**
  - `WinScreenshotEnabled() == false` -> **`0` فایل WIN PNG**
  - هیچ فایلی نه در Agent Sandbox و نه در `FILE_COMMON` ساخته نمی‌شود.

### ۲.۳. جمع‌بندی علت نبود اسکرین‌شات برای نسخه واقعیِ `test1`
از آنجا که بخش ۱ ثابت کرد `test1` قطعاً توسط `9.243 (>= 8a4d4fe)` اجرا شده (و **قطعاً توسط `9.242` نبوده است**):
- **علت منتسب به `9.242` (نبود کد اسکرین‌شات) برای `test1` منتفی است.**
- اگر بیلد اجراشده در `test1` از `d742dc7` یا `7adff72` با تنظیمات پیش‌فرض بوده باشد، **علت دقیق و مستقیمِ کد**: گیت `inp_tester_screenshot_enable = false` است که هر دو مسیر STOP و WIN را در Strategy Tester مسدود کرده است.
- اگر بیلد اجراشده از `8a4d4fe`/`508da0d` بوده یا `.set` متفاوتی به کار رفته باشد، علت به تنظیمات `.set` یا عدم کپی پوشه‌های `StopScreenshots\`/`WinScreenshots\` برمی‌گردد (به علت نبود `.set`/`.ex5`/Journal، تشخیص قطعی میان این دو زیرحالت = **`UNKNOWN`**).

---

## بخش ۳: ممیزی مجدد MarketEdge برای هر دو نسخه (`9.242` و `9.243`) — ردیابی کامل مسیر Runtime و شروط

این بخش صرفاً به وجود یا نبود Call Site بسنده نمی‌کند و **تمامی مسیرهای اجرا (Call Graph) و تمامی گیت‌های شرطی در زمان اجرا (Runtime Guards)** را از `OnInit` و `OnTick` تا `OnDeinit` برای هر دو نسخه ردیابی می‌کند.

### ۳.۱. ردیابی کامل Runtime در نسخه `9.242` (`origin/main:Bot/...patched - Copy.mq5`)

در نسخه `9.242` هر ۶ تابع چرخه حیات MarketEdge و Call Siteهای آن‌ها در کد وجود دارند:
- `ME_Init` (`L10532`) <- فراخوانی در `OnInit` (`L47022`)
- `ME_UpdateOnNewClosedBar` (`L10853`) <- فراخوانی در `OnTick` (`L49082`)
- `ME_RegisterConfirmedDivergence` (`L10800`) <- **۱ Call Site** در `DIV3_AuditCurrentTriple` (`L16992`)
- `ME_MarkExecuted` (`L10913`) <- **۱ Call Site** در `EvaluateArmedDivergencePipeline` (`L18074`)
- `ME_CensorActiveOnDeinit` (`L10926`) <- فراخوانی در `OnDeinit` (`L47619`)
- `ME_ExportCSV` (`L11104`) <- فراخوانی در `OnDeinit` (`L47620`)

#### زنجیره دقیق شروط Runtime برای رسیدن به `ME_RegisterConfirmedDivergence` در `9.242`:
1. **ورودی‌های پیش‌فرض در `9.242`:**
   - `inp_use_divergence_reference_strategy = true` (`L851`)
   - `inp_enable_market_edge_collector = true` (`L940`)
   - `inp_enable_research_protocol = false` (`L937`)
   - `inp_div3_audit_enabled = false` (`L1004`)
   - `inp_div3_span_shadow_enabled = false` (`L1012`)
   - `inp_div3_span_shadow_audit_only = false` (`L1013`)
   - `inp_use_pivot_distance_filter = false` (`L968`)
   - `inp_rsi_relaxed_3pivot = false` (`L907`)
2. **گیت ۱ — `OnTick()` (`L49048` و `L49074–49096`):**
   - با پیش‌فرض (`shadow_audit_only == false`)، در هر کندل جدید: `ME_UpdateOnNewClosedBar()` (`L49082`) اجرا می‌شود اما چون `g_market_edge_count == 0` است هیچ کاری انجام نمی‌دهد؛ سپس `ProcessNewBar()` (`L49084`) صدا زده می‌شود.
   - پس از آن در `L49090`:
     ```mql5
     if(inp_use_divergence_reference_strategy)
        ReferenceProcessNewBar(cur_bar);
     else
     {
        CheckLiveThreePivotDivergence();
        EvaluateArmedDivergencePipeline(); // <-- تنها Call Site تابع ME_MarkExecuted (L18074)
     }
     ```
     در حالت پیش‌فرض (`inp_use_divergence_reference_strategy == true`)، شاخه `else` **هرگز اجرا نمی‌شود**؛ پس `ME_MarkExecuted()` در حالت پیش‌فرض **`0` بار** صدا زده می‌شود.
3. **گیت ۲ — خروج زودهنگام در `ProcessNewBar()` (`L49399`):**
   ```mql5
   if(inp_use_divergence_reference_strategy && !(inp_div3_span_shadow_enabled && inp_div3_span_shadow_audit_only)) return;
   DetectPivots();
   ...
   CheckDivergence(); // -> DIV3_AuditCurrentTriples() -> DIV3_AuditCurrentTriple() -> ME_RegisterConfirmedDivergence()
   ```
   - با مقادیر پیش‌فرض: `true && !(false && false)` => **`true`** -> **خروج فوری (`return;`) پیش از `DetectPivots()` (`L49400`) و `CheckDivergence()` (`L49407`)!**
   - در نتیجه در حالت پیش‌فرض نسخه `9.242`، با وجود آنکه Call Site در `L16992` وجود دارد و `inp_enable_market_edge_collector = true` است، مسیر اجرا **هرگز** به `DetectPivots()`، `CheckDivergence()` یا `DIV3_AuditCurrentTriple()` نمی‌رسد!
4. **گیت ۳ — داخل `DIV3_AuditCurrentTriple()` (`L16925–16996`, تنها در صورت عبور از گیت ۲):**
   - `L16927`: یکی از `inp_div3_audit_enabled`، `inp_div3_span_shadow_enabled`، `inp_enable_research_protocol` یا `inp_enable_market_edge_collector` باید `true` باشد.
   - `L16932`: `cnt >= 3` (حداقل ۳ پیوت در جهت مربوطه)
   - `L16946`: سه‌تایی `(oldest, middle, newest)` تکراری نباشد (`g_div3_last_audit_triplet`)
   - `L16958`: ترتیب شیفت معتبر (`s0 > 0 && s1 > 0 && s2 > 0 && s2 > s1 && s1 > s0`)
   - `L16969–16980`: `price_ok && rsi_ok` (واگرایی قیمتی ۳ پیوت + واگرایی RSI بر اساس `inp_rsi_relaxed_3pivot`)
   - `L16987–16988`: `rp_distance_ok` (یا `!inp_use_pivot_distance_filter` یا رعایت `dc_ok`, `d01`, `d12`, `span_ok`)
   - `L16991`: `inp_enable_market_edge_collector && price_ok && rsi_ok && rp_distance_ok` -> فراخوانی `ME_RegisterConfirmedDivergence(...)` (`L16992`)
   - داخل `ME_RegisterConfirmedDivergence` (`L10807–10812`): `t0_time > 0` و عدم تکرار `ME_FindByKey(key) < 0` -> ثبت در `g_market_edge_records[g_market_edge_count++]`.
5. **گیت ۴ (نکته کلیدی در `OnDeinit()` نسخه `9.242`، خطوط `L47564–47621`):**
   - اگر کاربری بخواهد در حالت `inp_use_divergence_reference_strategy = true` با روشن کردن `inp_div3_span_shadow_enabled = true` و `inp_div3_span_shadow_audit_only = true` از گیت ۲ عبور کند:
     - در `OnTick` (`L49048–49069`) فقط در بازه `dev_start..dev_end_exclusive`، `ProcessNewBar()` و `CheckDivergence()` اجرا می‌شوند و `ME_RegisterConfirmedDivergence` می‌تواند در RAM رکورد ثبت کند (در حالی که `ME_UpdateOnNewClosedBar()` در `L49082` اصلاً اجرا نمی‌شود!).
     - اما در `OnDeinit()` خط `L47564–47569`:
       ```mql5
       if(inp_div3_span_shadow_enabled && inp_div3_span_shadow_audit_only)
       {
          ...
          DIV3_SpanShadowMinimalCleanup();
          return;
       }
       ```
       خروج زودهنگام **پیش از رسیدن به `ME_ExportCSV()` (`L47620`)** رخ می‌دهد! بنابراین در این حالت نیز **`0` رکورد اکسپورت می‌شود** و فایل `MarketEdge_V1_*.csv` اصلاً نوشته نمی‌شود.
   - تنها حالتی که در `9.242` منجر به ثبت **و** اکسپورت غیرصفر در `MarketEdge_V1_*.csv` می‌شود، تغییر صریح تنظیم به **`inp_use_divergence_reference_strategy = false`** (بازگشت به موتور قدیمی Legacy DIV3) همراه با `inp_enable_market_edge_collector = true` و `shadow_audit_only = false` است.

---

### ۳.۲. ردیابی کامل Runtime در نسخه `9.243` (`8a4d4fe` / `508da0d` / `d742dc7` / `7adff72`) — نسخه واقعیِ `test1`

- از کامیت `fa2bdc9` (حذف موتور دوم / `DIV3` Legacy) به بعد، توابع `DetectPivots`، `CheckDivergence`، `DIV3_AuditCurrentTriple` و `EvaluateArmedDivergencePipeline` به‌کلی حذف شده‌اند.
- جست‌وجو روی کل `60,389` خط در `7adff72` (و سایر کامیت‌های `9.243`):
  - `ME_RegisterConfirmedDivergence`: فقط تعریف در `L11014` -> **`0` Call Site**
  - `ME_MarkExecuted`: فقط تعریف در `L11129` -> **`0` Call Site**
  - `ME_Initialize()` (`L46613`)، `ME_UpdateOnNewClosedBar()` (`L48669`)، `ME_CensorActiveOnDeinit()` (`L47231`) و `ME_ExportCSV()` (`L47232`) همچنان در Runtime اجرا می‌شوند.
- نتیجه حتمی در زمان اجرا (مستقل از هر `.set` ممکن):
  - `g_market_edge_count` در طول کل بک‌تست ثابت برابر **`0`** می‌ماند.
  - `ME_UpdateOnNewClosedBar()` روی هر بار جدید حلقه `for(int i=0; i<0; i++)` را با `0` تکرار اجرا می‌کند.
  - `ME_ExportCSV()` در `OnDeinit()` (`L47232`) فایل `MarketEdge_V1_XAUUSD.csv` را فقط با **۱ خط هدر (`1,916` بایت) و `0` ردیف داده** می‌نویسد (مطابق دقیق با `origin/main:test1/MarketEdge_V1_XAUUSD.csv`).
- **تذکر مهم درباره `19,337` کاندید در `DivergenceCandidates.csv`:** این `19,337` ردیف مربوط به سامانه کاملاً مجزای `ReferenceResearchLogCandidates()` (`MT5_DIV_CANDIDATE_V1`) هستند که هیچ فراخوانی یا پیوندی به `ME_RegisterConfirmedDivergence()` ندارد؛ بنابراین تعداد کاندیدهای ارزیابی‌شده در مسیر `MarketEdge` دقیقاً **`0`** است.

---

### ۳.۳. جدول جمع‌بندی ۴ متریک MarketEdge برای هر دو نسخه و اجرای `test1`

| نسخه و پیکربندی Runtime | تعداد فراخوانی `ME_RegisterConfirmedDivergence` | تعداد کاندید واجدشرایط ارزیابی‌شده در مسیر MarketEdge | تعداد رکورد ثبت‌شده (`g_market_edge_count`) | تعداد رکورد اکسپورت‌شده در `MarketEdge_*.csv` | توضیح دقیق |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`9.242` — حالت پیش‌فرض** (`inp_use_divergence_reference_strategy=true`, `shadow_audit_only=false`) | **`0`** | **`0`** | **`0`** | **`0`** *(فایل فقط ۱ خط هدر)* | `ProcessNewBar` در `L49399` پیش از `CheckDivergence()` برمی‌گردد؛ `ME_MarkExecuted` در `L49095` دور زده می‌شود. |
| **`9.242` — حالت `shadow_audit_only=true`** (`reference=true`, `shadow_enabled=true`, `audit_only=true`) | **`>= 0` (`UNKNOWN` بدون اجرای MT5)** | **`>= 0` (`UNKNOWN` بدون اجرای MT5)** | **`>= 0` (`UNKNOWN` در RAM)** | **`0`** *(فایل اصلاً ساخته نمی‌شود)* | `OnDeinit` در `L47568` پیش از رسیدن به `ME_ExportCSV()` (`L47620`) با `return` خارج می‌شود؛ `ME_UpdateOnNewClosedBar` نیز اجرا نمی‌شود. |
| **`9.242` — حالت غیرپیش‌فرض Legacy** (`inp_use_divergence_reference_strategy=false`, `shadow_audit_only=false`) | **`UNKNOWN` (نیازمند اجرای MT5)** | **`UNKNOWN` (نیازمند اجرای MT5)** | **`UNKNOWN` (نیازمند اجرای MT5)** | **`UNKNOWN` (برابر ثبت‌شده‌ها)** | تنها حالت فعال برای `MarketEdge` در `9.242`؛ این پیکربندی در `test1` اجرا نشده است. |
| **`9.243` (`8a4d4fe`..`7adff72`) — هر پیکربندی `.set`** | **`0`** | **`0`** | **`0`** | **`0`** *(فایل فقط ۱ خط هدر)* | کد یتیم (`0` Call Site از `fa2bdc9` به بعد)؛ مستقل از ورودی‌ها. |
| **اجرای واقعی `test1/` (تطبیق با آرتیفکت واقعی)** | **`0`** | **`0`** *(با وجود `19,337` کاندید در فایل جداگانه `DivergenceCandidates.csv`)* | **`0`** | **`0`** *(اثبات مستقیم از `MarketEdge_V1_XAUUSD.csv`: `1,916` بایت، `1` هدر + `0` ردیف)* | ۱۰۰٪ همخوان با `9.243` (و نیز با رفتار پیش‌فرض `9.242`، اما `9.242` در بخش ۱ رد شد). |

---

## بخش ۴: ممیزی `OnDeinit`، وضعیت اجرای `FAMPerfReport()` و مسیرهای واقعی ذخیره `PERF_AUDIT` و `CF_events_m0`

### ۴.۱. توالی دقیق اجرا در `OnDeinit()` نسخه `9.243 / Commit 7adff72` (`L47177–L47242`)

```mql5
47177: void OnDeinit(const int reason)
47178: {
47179:    EventKillTimer();
47180:    FlushPendingStopShots(true);
47181:    Print("=== OnDeinit START ===");
47182:    SaveStats();
47183:    SaveSetupID(g_next_setup_id);
47186:    if(g_testing) { ... FinalizePositionOpenRecordsForSetup(...); RX_CensorOpenSetups(); }
47198:    ExportUnexportedSetups(reason);
47199:    SaveStats();
...
47214:    if(inp_export_position_open_dataset) { if(!inp_enable_export) { /* 6 فایل PositionOpen/StepPlacement/... */ } }
47229:    if(inp_enable_market_edge_collector) { ME_CensorActiveOnDeinit(); ME_ExportCSV(); }
47234:    if(inp_enable_export) ExportAllAnalysis();
47236:    PrintProfileStatistics();
47237:    ExportProfileStatisticsCSV();
47238:    RX_ExportAll();              // <-- آخرین خروجی‌های مشهود در test1/ (۵ فایل RX_*)
47239:    GannFanDeleteChartObjects(); // <-- بعد از RX_ExportAll
47240:    S2D_FinalCleanupOnly(reason);// <-- بعد از RX_ExportAll (AnalyzeStepDistances + آزادسازی هندل‌ها و آرایه‌ها)
47241:    FAMPerfReport(reason);       // <-- آخرین خط OnDeinit (فقط در کامیت 7adff72 وجود دارد!)
47242: }
```

### ۴.۲. آیا اجرای واقعی `FAMPerfReport()` در `test1` قابل اثبات است؟

**پاسخ قطعی: خیر — وضعیت اجرای `FAMPerfReport()` در `test1` دقیقاً `UNKNOWN` است.**  
وجود ۵ فایل `RX_*` در `test1/` به ۳ دلیل مستقل **اثبات‌کننده اجرای `FAMPerfReport()` نیست**:
1. **عدم اثبات وجود تابع در EX5 اجراشده:** از میان ۴ کامیت سازگار `9.243`، سه کامیت اول (`8a4d4fe`, `508da0d`, `d742dc7`) اصلاً تابع `FAMPerfReport()` را در سورس ندارند و با این حال عیناً ۵ فایل `RX_*` را در `L47238` (معادل آن در آن کامیت‌ها) تولید می‌کنند.
2. **ترتیب اجرا در `OnDeinit()`:** حتی اگر EX5 دقیقاً از `7adff72` کامپایل شده باشد، `RX_ExportAll()` در خط `L47238` اجرا می‌شود و پس از آن دو تابع `GannFanDeleteChartObjects()` (`L47239`) و `S2D_FinalCleanupOnly(reason)` (`L47240`) پیش از `FAMPerfReport(reason)` (`L47241`) قرار دارند. فایل‌های `RX_*` فقط ثابت می‌کنند که `OnDeinit` تا پایان `L47238` اجرا شده است؛ عبور موفق از `L47239–47240` و اجرای بدون خطای `L47241` بدون مشاهده خروجی آن قابل اثبات نیست.
3. **غیبت هر دو خروجی قابل راستی‌آزمایی `FAMPerfReport()`:** این تابع دو خروجی تولید می‌کند:
   - فایل CSV با نام `PERF_AUDIT_<GetTickCount64>_<GetMicrosecondCount>[_<suffix>].csv` (`L156–168`)
   - بلوک لاگ متنی در Journal از `PERF_AUDIT|BEGIN|...` تا `PERF_AUDIT|END|csv=...|csv_write_errors=...` (`L172–199`)
   هیچ‌یک از این دو خروجی در مخزن یا در `test1/` وجود ندارد؛ لذا وضعیت اجرای واقعی `FAMPerfReport()` در `test1` صراحتاً **`UNKNOWN`** اعلام می‌شود.

---

### ۴.۳. مسیرهای واقعی ذخیره `PERF_AUDIT_*.csv` و `CF_events_m0.csv` در MT5

بررسی دقیق تمام `FileOpen`های بدون فلگ `FILE_COMMON` در نسخه `9.243` (`7adff72`):

| فایل خروجی | محل تعریف و فراخوانی در `7adff72` | فلگ‌های دقیق `FileOpen` | آیا وارد `FILE_COMMON` می‌شود؟ | مسیر واقعی روی دیسک در Strategy Tester (ویندوز / MT5) | مسیر واقعی روی Chart زنده / Demo | علت نبودن در `test1/` |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| **`PERF_AUDIT_<tick64>_<us64>.csv`** *(یا با پسوند `_1`..`_999` در صورت وجود نام تکراری)* | تعریف و باز شدن: `FAMPerfReport()` خطوط `L156–168`<br>شرط فعال‌سازی: `FAMPerfStart(g_testing)` در `OnInit` (`L46588–46589`) -> فقط وقتی `MQL_TESTER != 0` | `FileOpen(filename, FILE_WRITE \| FILE_CSV \| FILE_ANSI, ',', CP_UTF8)` | **خیر** *(صراحتاً بدون `FILE_COMMON`؛ کامنت خط `L158`: `Tester-agent sandbox only; no FILE_COMMON`)* | `%APPDATA%\MetaQuotes\Tester\<TERMINAL_HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\PERF_AUDIT_<tick64>_<us64>.csv`<br>*(معمولاً `PORT=3000` برای Core 1؛ یا زیر `<MT5_DATA_DIR>\Tester\Agent-127.0.0.1-<PORT>\MQL5\Files\` در حالت `/portable`)* | **ساخته نمی‌شود** (`g_fam_perf_enabled == false` در خارج از Tester) | ۱) `test1/` فقط کپی فایل‌های `Common\Files\` است؛<br>۲) وضعیت اجرای `FAMPerfReport` (`7adff72` در برابر `d742dc7`/قبل) اساساً `UNKNOWN` است. |
| **متن `PERF_AUDIT\|BEGIN ... END`** | `Print(...)` در `FAMPerfReport()` خطوط `L172–199` | خروجی کنسول `Print()` | **خیر** | `<MT5_DATA_DIR>\Tester\logs\YYYYMMDD.log`<br>*(و در تب **Journal** پنجره Strategy Tester)* | نوشته نمی‌شود | فایل لاگ Tester مربوط به `test1` در مخزن آپلود نشده است (`UNKNOWN`). |
| **`CF_events_m0.csv`** *(در حالت کلی `CF_events_m<inp_cf_mode>.csv`، با پیش‌فرض `inp_cf_mode = 0` در `L1115`)* | باز شدن: `CF_LogEvent()` خطوط `L20197–20201`<br>فراخوانی: `CreateSetupWithPrediction()` خط `L20811` (فراخوانی‌شده از `OpenReferenceTrade()` خط `L18495` برای هر ورود Step 1؛ در `test1` معادل `92` ستاپ) | `FileOpen(path, FILE_WRITE \| FILE_CSV \| FILE_ANSI \| FILE_SHARE_READ, ';')` | **خیر** *(بدون `FILE_COMMON`!)* | `%APPDATA%\MetaQuotes\Tester\<TERMINAL_HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\CF_events_m0.csv`<br>*(یا در حالت `/portable`: `<MT5_DATA_DIR>\Tester\Agent-127.0.0.1-<PORT>\MQL5\Files\CF_events_m0.csv`)* | `<MT5_DATA_DIR>\MQL5\Files\CF_events_m0.csv`<br>*(یعنی `%APPDATA%\MetaQuotes\Terminal\<TERMINAL_HASH>\MQL5\Files\CF_events_m0.csv`)* | `test1/` فقط شامل فایل‌های `FILE_COMMON` (`%APPDATA%\MetaQuotes\Terminal\Common\Files\`) است؛ `CF_events_m0.csv` در Sandbox محلیِ Agent نوشته می‌شود و به `Common\Files\` نمی‌رود. |

> **نکته کلیدی درباره ۱۵ فایل موجود در `test1/`:** هر ۱۵ فایل موجود در `origin/main:test1/` توسط توابعی نوشته شده‌اند که از فلگ `FILE_COMMON` استفاده می‌کنند و بنابراین مسیر واقعی آن‌ها روی سیستم میزبان MT5 پوشه مشترک زیر بوده است:  
> `%APPDATA%\MetaQuotes\Terminal\Common\Files\`  
> در مقابل، هر دو فایل `PERF_AUDIT_*.csv` و `CF_events_m0.csv` **بدون `FILE_COMMON`** باز می‌شوند و بنابراین در **پوشه Sandbox محلی Agent** (`...\Tester\<TERMINAL_HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\`) ذخیره می‌شوند و هرگز در پوشه `Common\Files\` ظاهر نخواهند شد.

---

## بخش ۵: چک‌لیست پیشنهادی جمع‌آوری مدارک برای بستن کامل پرونده Provenance (در سیستم MT5 کاربر)

برای تبدیل موارد `UNKNOWN` به اثبات ۱۰۰٪ در اجرای بعدی (بدون هرگونه تغییر در منطق استراتژی یا کد):
1. ثبت هش `SHA256` فایل `.mq5` و باینری `.ex5` کامپایل‌شده درست پیش از اجرای Strategy Tester (در PowerShell: `Get-FileHash <path> -Algorithm SHA256`).
2. ذخیره مستقیم فایل `.set` از تب **Inputs** پنجره Strategy Tester و خروجی **Compile Journal** از MetaEditor.
3. ذخیره گزارش کامل بک‌تست MT5 (`Report.htm` / `Report.xml`) و فایل **Tester Journal** (`<MT5_DATA_DIR>\Tester\logs\YYYYMMDD.log`) از همان تاریخ اجرا.
4. جمع‌آوری هر دو مجموعه خروجی پس از پایان تست:
   - پوشه مشترک: `%APPDATA%\MetaQuotes\Terminal\Common\Files\`
   - پوشه محلی Agent: `%APPDATA%\MetaQuotes\Tester\<TERMINAL_HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\` (برای `PERF_AUDIT_*.csv` و `CF_events_m0.csv`).
