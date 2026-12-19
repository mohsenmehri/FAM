# ممیزی فنی عدم تحویل اسکرین‌شات‌ها و خروجی‌های بک‌تست (`TEST_ARTIFACT_AUDIT.md`)

* **مخزن و سورس ممیزی‌شده:** `mohsenmehri/FAM` — برنچ `audit/fam-923-profiler` (کامیت `7adff724d5d3a3fca39da28beaf4cd96a6a43180`)، فایل:
  `Bot/v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched.mq5` (`60,389` خط)
* **پوشه نتایج ممیزی‌شده:** برنچ `main` (کامیت `5cca9ebcd1062f2e1dd973715e618bf9abca5929`)، پوشه `test1/` (`15` فایل)
* **محدوده مأموریت:** ممیزی صرفاً تشخیصی بدون هیچ‌گونه تغییر در سورس `.mq5`، بدون تغییر در منطق استراتژی ۵ پله‌ای، بدون تغییر در ورودی‌های پیش‌فرض، و بدون کامیت روی برنچ‌های مرجع (`main` و `audit/fam-923-profiler`).
* **وضعیت محیط سندباکس (اجرای مجدد MT5):** ابزارهای `metaeditor64`، `terminal64` و `wine` در محیط لینوکس سندباکس موجود نیستند؛ بنابراین کامپایل و اجرای مجدد بک‌تست روی MT5 در این محیط **`NOT EXECUTED`** است و هیچ ادعایی درباره کامپایل یا تولید اسکرین‌شات واقعی MT5 مطرح نمی‌شود.

---

## خلاصه مدیریتی (Root Causes at a Glance)

عدم وجود اسکرین‌شات‌ها و برخی گزارش‌ها در `main:test1/` حاصل **چهار علت کاملاً مستقل و قابل تفکیک** است:

1. **اسکرین‌شات‌های STOP و WIN اصلاً در بک‌تست تولید نشده‌اند (مشکل تولید فایل — گارد پیش‌فرض کد):** کامیت `d742dc7` («Skip diagnostic screenshots by default in MT5 backtests») ورودی جدید `inp_tester_screenshot_enable = false` (خط `1295`) و دو تابع گارد `StopScreenshotEnabled()` (خط `13315`) و `WinScreenshotEnabled()` (خط `13319`) را اضافه کرده است. در نتیجه، در کل Strategy Tester (`g_testing == true`) با ورودی‌های پیش‌فرض، **هیچ تصویر PNG در هیچ پوشه‌ای (نه Agent و نه `FILE_COMMON`) تولید نمی‌شود** — حتی با وجود فعال بودن `inp_screenshot_on_stop = true` و `inp_win_screenshot_enable = true`.
2. **فایل `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` به دلیل حذف فراخواننده‌ها در کامیت `fa2bdc9` فقط Header دارد (مشکل تولید داده — Dead Registration Path):** تابع `ME_ExportCSV()` (خط `11320`) به‌درستی اجرا شده و هدر ۴٬۲۱۲ بایتی را نوشته است، اما دو تابع `ME_RegisterConfirmedDivergence()` (خط `11014`) و `ME_MarkExecuted()` (خط `11129`) در کل ۶۰٬۳۸۹ خط سورس **صفر فراخواننده (Zero Callers)** دارند؛ زیرا تنها محل فراخوانی آن‌ها درون موتور قدیمی Engine 2 (`DIV3`) بود که در کامیت `fa2bdc9` حذف شد و هرگز به Engine 1 (`Divergence.txt`) متصل نگردید. بنابراین `g_market_edge_count` همیشه `0` می‌ماند.
3. **گزارش‌های `ExportToExcel` (که در واقع CSV است نه XLSX) و زنجیره تحلیل سنگین (`ExportAllAnalysis`) و `ResearchProtocol` به دلیل پیش‌فرض `false` تولید نشده‌اند (مشکل تنظیمات پیش‌فرض):** ورودی‌های `inp_enable_export = false` (خط `1254`)، `inp_enable_excel_export = false` (خط `1269`)، `inp_enable_research_protocol = false` (خط `1092`) و تمام فلگ‌های HTML (خطوط `1272–1275`) همگی به‌صورت پیش‌فرض خاموش‌اند.
4. **دو فایلِ تولیدشده توسط اکسپرت در سندباکس محلی ایجنت (`PERF_AUDIT_*.csv` و `CF_events_m0.csv`) و کل آرتیفکت‌های بومی MT5 Tester (Report/Overview، Equity PNG، Settings PNG، Journal) به GitHub منتقل نشده‌اند (مشکل مسیر ذخیره بدون `FILE_COMMON` + مشکل فرآیند آپلود):** فایل‌های آپلودشده در `test1/` دقیقاً همان ۱۵ فایلی هستند که در `Terminal\Common\Files\` نوشته شده‌اند؛ هر فایلی که بدون `FILE_COMMON` نوشته شده یا خارج از کد EA (توسط رابط MT5 Tester) ساخته می‌شود در کامیت `5cca9eb` جا مانده است.

---

## ۱) ممیزی دقیق اسکرین‌شات‌ها و تابع `CaptureWinScreenshotForSetup`

### ۱-۱. نقشه کامل مسیرهای فراخوانی (Call Graph)

تمام نقاط فراخوانی اسکرین‌شات در سورس `audit/fam-923-profiler` به شرح زیر است:

| مسیر | فایل / تابع فراخواننده | شماره خط | شرط ورود | تابع هدف |
| :--- | :--- | :---: | :--- | :--- |
| WIN (بسته‌شدن از طریق EA) | `CloseSetupWithReason()` | `45179–45180` | `!is_stop_evt && realized > 0.0 && WinScreenshotEnabled()` | `CaptureWinScreenshotForSetup()` (`L54921`) |
| WIN (بسته‌شدن بیرونی / TP بروکر) | `HandleExternalClose()` | `48880–48881` | `!IsStopCloseEvent(reason, evt_str) && profit > 0.0 && WinScreenshotEnabled()` | `CaptureWinScreenshotForSetup()` (`L54921`) |
| STOP (در تستر، قبل از بستن) | `CloseSetupWithReason()` | `45123–45132` | `is_stop_evt && StopScreenshotEnabled() && !g_setup_stop_shot_taken[idx] && g_testing` | `CaptureStopScreenshotForSetup()` (`L54907`) |
| STOP (در لایو، پس از بستن) | `CloseSetupWithReason()` | `45177–45178` | `is_stop_evt && StopScreenshotEnabled() && !g_setup_stop_shot_taken[idx]` | `CaptureStopScreenshotForSetup()` (`L54907`) |
| STOP (بسته‌شدن بیرونی) | `HandleExternalClose()` | `48878–48879` | `IsStopCloseEvent(reason, evt_str)` | `CaptureStopScreenshotForSetup()` (`L54907`) |
| STOP حساب (پوزیشن یتیم) | `AccountStopCheck()` | `43848–43852`, `43871–43872` | `!had_active_setup && StopScreenshotEnabled()` | `CaptureStopScreenshotInternal()` (`L54718`) |

### ۱-۲. پاسخ مستند به ۸ پرسش مشخص بخش اسکرین‌شات

1. **آیا `CaptureWinScreenshotForSetup` واقعاً در بک‌تست فراخوانی می‌شود؟**
   * **خیر — با ورودی‌های پیش‌فرض هرگز فراخوانی نمی‌شود.** در هر دو نقطه فراخوانی (`L45179` و `L48880`) و نیز در اولین خط خود تابع (`L54924`) شرط `WinScreenshotEnabled()` بررسی می‌شود:
     ```mql5
     // Line 1295:
     input bool inp_tester_screenshot_enable = false; // Opt in to STOP/WIN PNGs in Strategy Tester; live behavior unchanged.

     // Lines 13315–13321 (اضافه‌شده در کامیت d742dc7):
     bool StopScreenshotEnabled()
     {
        return inp_screenshot_on_stop && (!g_testing || inp_tester_screenshot_enable);
     }
     bool WinScreenshotEnabled()
     {
        return inp_win_screenshot_enable && (!g_testing || inp_tester_screenshot_enable);
     }
     ```
     از آنجا که در `OnInit()` مقدار `g_testing = MQLInfoInteger(MQL_TESTER)` (`L46588`) برابر `true` است و پیش‌فرض `inp_tester_screenshot_enable` برابر `false` است، خروجی هر دو تابع `StopScreenshotEnabled()` و `WinScreenshotEnabled()` در کل طول بک‌تست برابر **`false`** است. حتی در `OnInit()` (خطوط `46599–46611`) هیچ لاگ `STOP_SCREENSHOT|Enabled=YES` یا `WIN_SCREENSHOT|Enabled=YES` چاپ نمی‌شود.

2. **چه شرط‌هایی مانع اجرای `CaptureWinScreenshotForSetup` می‌شوند؟**
   به ترتیب دقیق خطوط کد، **۹ گارد متوالی** می‌توانند مانع تولید تصویر شوند:
   1. `WinScreenshotEnabled() == false` (`L45179`, `L48880`, `L54924`): **مانع قطعی در بک‌تست پیش‌فرض** به دلیل `inp_tester_screenshot_enable = false` (`L1295`).
   2. `MQLInfoInteger(MQL_OPTIMIZATION)` (`L54925`): در حالت Optimization اسکرین‌شات را مسدود می‌کند.
   3. محدوده نامعتبر `idx < 0 || idx >= g_setup_cnt || idx >= MAX_SETUPS` (`L54926`).
   4. `g_setup_win_shot_taken[idx] == true` (`L54927`): جلوگیری از گرفتن بیش از یک تصویر برای یک ستاپ.
   5. `IsStopCloseEvent(reason, evt_str) == true` (`L54928`): معاملات استاپ از این تابع خارج می‌شوند (مسیر STOP جداست).
   6. `pnl <= 0.0` (`L45179`, `L48880`, `L54929`): تنها معاملات دارای سود خالص مثبت پذیرفته می‌شوند (مثلاً در `test1`، ستاپ `#22` با رویداد `TP` اما سود `-1.27` حذف می‌شود).
   7. `inp_win_screenshot_max_step > 0 && max_st > inp_win_screenshot_max_step` (`L1162`, `L54932`): مقدار پیش‌فرض `2` است؛ یعنی تمام بردهایی که به پله ۳، ۴ یا ۵ رسیده‌اند (۱۹ ستاپ در `test1`) نادیده گرفته می‌شوند.
   8. `side_elig != 1 && (side_elig % every_n) != 0` (`L1161`, `L54938–54940`): مقدار پیش‌فرض `inp_win_screenshot_every_n = 50` است؛ یعنی برای هر جهت (`LONG` و `SHORT`) فقط **اولین برد مجاز** و سپس هر **۵۰امین برد مجاز** ذخیره می‌شود.
   9. شکست خاموش در رندر/ذخیره (`L54975–54988`): اگر `SS_RenderStopMtfEmaPng()` مقدار `false` برگرداند، **هیچ شاخه `else Print("WIN_SCREENSHOT_FAILED|...")` وجود ندارد** و شکست بدون هیچ لاگی رخ می‌دهد.

3. **آیا برای اجرای آن Visual Mode ضروری است؟**
   * **خیر.** نه برای WIN و نه برای STOP در Strategy Tester نیازی به Visual Mode نیست:
     * `CaptureWinScreenshotForSetup()` (`L54975`) مستقیماً `SS_RenderStopMtfEmaPng()` (`L54090`) را صدا می‌زند که یک موتور رندر PNG صددرصد نرم‌افزاری با MQL5 خالص (بدون DLL و بدون وابستگی به چارت گرافیکی) است.
     * `CaptureStopScreenshotInternal()` (`L54806–54813`) نیز با شرط `if(g_testing || has_sig_snap)` همان `SS_RenderStopMtfEmaPng()` را اجرا می‌کند و اصلاً به بخش چارت زنده نمی‌رسد.

4. **آیا `ChartScreenShot` با موفقیت اجرا می‌شود؟**
   * **در Strategy Tester اصلاً فراخوانی نمی‌شود.**
   * در `CaptureWinScreenshotForSetup()` (`L54921–54989`) هیچ فراخوانی به `ChartScreenShot` یا `TryChartScreenShotWithFallbacks` وجود ندارد.
   * در `CaptureStopScreenshotInternal()` (`L54806–54848`) نیز به دلیل `if(g_testing || has_sig_snap) { ... return ...; }`، مسیر `TryChartScreenShotWithFallbacks()` (`L49928–49983` که `ChartScreenShot` را در خطوط `49938`, `49945`, `49959`, `49971` صدا می‌زند) فقط روی حساب Live/Demo و آن هم در حالت نداشتن اسنپ‌شات سیگنال (`!g_testing && !has_sig_snap`) اجرا می‌شود.

5. **مسیر ذخیره تصاویر کجاست؟**
   در صورت فعال شدن `inp_tester_screenshot_enable = true`، تابع `SS_SavePngBytesToFiles()` (`L50130–50162`) تصویر را در **دو مسیر هم‌زمان** می‌نویسد:
   * **مسیر محلی سندباکس (Local / Tester Agent — خط `50139` بدون `FILE_COMMON`):**
     * WIN: `<Agent_Data>\MQL5\Files\WinScreenshots\<LONG|SHORT>\WIN_SIG_<SYM>_<TF>_SIG<YYYYMMDD>_<HHMMSS>_S<ID>_<SIDE>_<SCALE>_<REASON>_<SEQ>.png`
     * STOP: `<Agent_Data>\MQL5\Files\StopScreenshots\<LONG|SHORT>\STOP_SIG_<SYM>_<TF>_SIG<YYYYMMDD>_<HHMMSS>_S<ID>_<SIDE>_<SCALE>_<REASON>_<SEQ>.png`
   * **مسیر مشترک ترمینال (`FILE_COMMON` — خط `50148`، چون `inp_stop_screenshot_copy_common = true` در خط `1157`):**
     * WIN: `<Terminal_Common>\Files\WinScreenshots\<LONG|SHORT>\WIN_SIG_*.png`
     * STOP: `<Terminal_Common>\Files\StopScreenshots\<LONG|SHORT>\STOP_SIG_*.png`

6. **آیا تصاویر در پوشه محلی Tester ذخیره می‌شوند ولی به GitHub منتقل نمی‌شوند؟**
   * **خیر.** در اجرای `test1` به دلیل `inp_tester_screenshot_enable = false` (`L1295`) هیچ فایلی نه در سندباکس محلی ایجنت و نه در `Terminal\Common\Files\` تولید نشده است.
   * **محاسبه دقیق تعداد تصاویر مورد انتظار در `test1` در صورت فعال‌سازی:** بر اساس داده‌های قطعی `test1/RX_XAUUSD_RX_1391212800_XAUUSD_Features.csv` و `Labels.csv` (۹۲ ستاپ):
     * **STOPها:** دقیقاً `1` ستاپ (`Setup #53`, `SELL`, `MaxStep=5`, `FinalProfit=-312.04`, `2014.03.14 12:46:52`) ← **`1` تصویر STOP** در `StopScreenshots\SHORT\`.
     * **WINهای مجاز (`pnl > 0`, `MaxStep <= 2`):** `36` ستاپ `BUY` (اولین: `Setup #2`, `2014.02.03 04:32:57`) و `35` ستاپ `SELL` (اولین: `Setup #1`, `2014.02.03 01:25:17`). با پیش‌فرض `inp_win_screenshot_every_n = 50` ← **`1` تصویر WIN در `WinScreenshots\LONG\`** و **`1` تصویر WIN در `WinScreenshots\SHORT\`**.
     * **سایر ستاپ‌ها (حذف‌شده توسط فیلتر):** `19` برد با `MaxStep >= 3` + `1` ستاپ `TP` با سود منفی (`Setup #22`, `BUY`, `-1.27`).
     * **جمع کل در صورت فعال بودن `inp_tester_screenshot_enable = true`:** دقیقاً **`3` فایل PNG** (`1` STOP + `2` WIN).

7. **آیا نام‌گذاری فایل‌ها یا محدودیت دسترسی باعث شکست ذخیره‌سازی می‌شود؟**
   * **خیر — عامل شکست نیستند.** تمام اجزای نام فایل (`folder`, `sym_tok`, `tf_tok`, `scale_tok`, `rsn_tok`) از `SanitizeFileToken()` عبور می‌کنند (`L54944–54966`), طول نام فایل حدود ۷۵–۸۵ کاراکتر است (بسیار کمتر از سقف ۲۶۰ کاراکتر ویندوز)، و ساخت پوشه‌ها دو مرحله‌ای با `FolderCreate()` برای هر دو مسیر محلی و `FILE_COMMON` انجام می‌شود (`L54733–54739`, `L54949–54955`).
   * با این حال **دو نقص تشخیصی** در کد وجود دارد: `SS_SavePngBytesToFiles()` (`L50139–50160`) در صورت `INVALID_HANDLE` خطای `GetLastError()` را لاگ نمی‌کند، و `CaptureWinScreenshotForSetup()` (`L54975–54988`) در صورت برگشت `false` سکوت می‌کند.

8. **آیا فقط معاملات خاصی اسکرین‌شات می‌گیرند؟**
   * **بله.** معاملات **STOP** (همه استاپ‌ها، یک تصویر به ازای هر ستاپ از طریق `CaptureStopScreenshotForSetup`) و معاملات **WIN تمیز** (فقط `pnl > 0.0`، `MaxStep <= 2`، نمونه‌برداری‌شده با قانون اولین برد هر سمت + هر ۵۰امین برد هر سمت از طریق `CaptureWinScreenshotForSetup`). معاملات با `MaxStep >= 3` که با TP بسته می‌شوند و معاملات TP با سود صفر/منفی هرگز اسکرین‌شات نمی‌گیرند.

---

## ۲) ممیزی کامل فایل‌های گزارش، Excel و File I/O

### ۲-۱. بررسی `ExportToExcel` و حقیقت فرمت CSV در برابر XLSX

* **در کل ۶۰٬۳۸۹ خط سورس، هیچ کد یا کتابخانه‌ای برای تولید فایل `.xlsx` یا `.xls` وجود ندارد** (`0` مورد تطابق برای `xlsx` و `.xls`).
* تابع `ExportToExcel()` (`L55582–55830`) صرفاً یک فایل **CSV با کدگذاری UTF-8 و پیشوند `sep=,`** با نام `inp_export_file_name + "_" + g_symbol_name + ".csv"` (با پیش‌فرض: `RUN_T0_BASELINE_XAUUSD.csv`) در `Terminal\Common\Files\` تولید می‌کند (`L55587`, `L55592`, `L55628`).
* **چرا تولید نشده است؟** خط `55585` یک گارد دوگانه دارد:
  ```mql5
  if(!inp_enable_export || !inp_enable_excel_export) return;
  ```
  هر دو ورودی در پیش‌فرض خاموش‌اند: `inp_enable_export = false` (`L1254`) و `inp_enable_excel_export = false` (`L1269`).

### ۲-۲. بررسی `RX_ExportAll`

* تابع `RX_ExportAll()` (`L13983–14047`) به‌صورت بدون شرط از `OnDeinit()` (`L47238`) فراخوانی می‌شود و با موفقیت کامل **هر ۵ فایل** خود را در `Terminal\Common\Files\` تولید کرده و هر ۵ فایل در `test1/` موجودند:
  * `RX_XAUUSD_RX_1391212800_XAUUSD_Features.csv` (`348,944 B`, `93` خط = `92` ستاپ) — `SafeOpenCSV(..., false)` (`L13994`)
  * `RX_XAUUSD_RX_1391212800_XAUUSD_Labels.csv` (`14,267 B`, `93` خط = `92` ستاپ) — `SafeOpenCSV(..., false)` (`L14001`)
  * `RX_XAUUSD_RX_1391212800_XAUUSD_SetupLifecycleEvents.csv` (`23,656 B`, `269` خط = `268` رویداد) — `SafeOpenCSV(..., false)` (`L14008`)
  * `RX_XAUUSD_RX_1391212800_XAUUSD_Manifest.json` (`8,230 B`, `17` خط) — `OpenTextUTF8(..., FILE_COMMON)` (`L14015`)
  * `RX_XAUUSD_RX_1391212800_XAUUSD_DatasetQualityReport.html` (`404 B`, `1` خط) — `SafeOpenHTML()` (`L14038`)

### ۲-۳. بررسی فایل‌های تولیدشده در Tester Agent (بدون `FILE_COMMON`) که به GitHub منتقل نشده‌اند

در ممیزی تمام `99` فراخوانی `FileOpen` در سورس، **دقیقاً دو فایل فعال در بک‌تست پیش‌فرض** پیدا شدند که **بدون پرچم `FILE_COMMON`** نوشته می‌شوند و بنابراین فقط در سندباکس محلی Tester Agent (`<Tester>\Agent-127.0.0.1-3000\MQL5\Files\`) ساخته می‌شوند نه در `Terminal\Common\Files\`:

1. **`PERF_AUDIT_<GetTickCount64>_<GetMicrosecondCount>.csv` (`FAMPerfReport()`, `L152–200`):**
   * در `OnInit()` خط `46589` تابع `FAMPerfStart(g_testing)` فعال می‌شود و در `OnDeinit()` خط `47241` تابع `FAMPerfReport(reason)` آن را تولید می‌کند.
   * در خط `158` و `168` عمداً بدون `FILE_COMMON` باز می‌شود:
     ```mql5
     // Tester-agent sandbox only; no FILE_COMMON and no overwriting older runs.
     h = FileOpen(filename, FILE_WRITE|FILE_CSV|FILE_ANSI, ',', CP_UTF8);
     ```
   * در نتیجه هنگام کپی کردن فایل‌ها از `Terminal\Common\Files\` به `test1/`، این فایل کلیدی پروفایلر اصلاً دیده و منتقل نشده است!

2. **`CF_events_m0.csv` (`CF_LogEvent()`, `L20191–20278`):**
   * در هر ورود پله ۱ (`L20811`) فراخوانی می‌شود (در `test1` برابر `92` بار).
   * **سه ایراد هم‌زمان در `CF_LogEvent()`:**
     1. خط `20201` بدون `FILE_COMMON` باز می‌شود (`FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ, ';')`) ← صرفاً در سندباکس Tester Agent می‌ماند و در `Terminal\Common\Files\` ظاهر نمی‌شود.
     2. هندل `static int fh` **هرگز با `FileClose(fh)` بسته نمی‌شود** (هیچ تابع بستنی در `OnDeinit` ندارد).
     3. خط `20277` فقط هر ۵۰۰ ردیف `FileFlush(fh)` می‌زند (`if((cf_rows % 500) == 0) FileFlush(fh);`)؛ بنابراین برای ۹۲ ستاپ در `test1` تا زمان بسته‌شدن اجباری ایجنت، بافر اصلاً Flush نشده است.

### ۲-۴. بررسی خطاهای `FileOpen` / `FileWrite` / `FileClose` و Encoding

| تابع / ماژول | خط | بررسی `FileOpen == INVALID_HANDLE` | بررسی مقدار برگشتی `FileWrite` / `FileWriteString` | بستن با `FileClose` | نکته فنی |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `SafeOpenCSV()` | `14608–14633` | بله (`LogError`) | خیر (روی BOM و `sep=,` چک نمی‌شود) | بله (بین فاز BIN و TXT) | دو مرحله‌ای (`FILE_BIN` سپس `OpenTextUTF8`) |
| `ExportToExcel()` | `55582–55830` | بله (`LogError`) | **بله** (`<= 0` در `L55611`, `L55806`) | بله | غیرفعال پیش‌فرض (`inp_enable_export=false`, `inp_enable_excel_export=false`) |
| `RX_ExportAll()` | `13983–14047` | بله (`!= INVALID_HANDLE`) | **خیر** (هیچ چک خطای نوشتن ندارد) | بله | بدون لاگ خطا اگر `OpenTextUTF8` شکست بخورد |
| `ME_ExportCSV()` | `11320–11384` | بله (`if(h==INVALID_HANDLE) return`) | **خیر** | بله + `FileFlush` | فقط Header نوشت چون `g_market_edge_count == 0` |
| `ExportPositionOpen*` (۵ CSV) | `19345–19992` | بله | **خیر** | بله | همگی در `FILE_COMMON` |
| `ExportPositionOpenSummaryReport()` | `19993–20055` | بله (بدون لاگ خطا) | **خیر** | بله | **بدون `FILE_ANSI`** (`L20002`) ← فایل **UTF-16LE با BOM** تولید کرده و Git آن را Binary تشخیص داده است (`5,774 B`) |
| `ReferenceResearchOpenCsv()` | `16792–16798` | بله (`Print("MT5_RESEARCH_IO_ERROR...")`) | **خیر** (در `L16922`, `L53506`) | بله (در هر تماس باز و بسته می‌شود) | روی `DivergenceCandidates.csv` در `test1` نزدیک به `19,337` بار باز و بسته شده است! |
| `FAMPerfReport()` | `152–200` | بله | **بله** (`csv_errors++` در `L176`, `L189`, `L196`) | بله | **بدون `FILE_COMMON`** (`L168`) |
| `CF_LogEvent()` | `20191–20278` | بله (بدون لاگ خطا) | **خیر** | **خیر (هرگز بسته نمی‌شود!)** | **بدون `FILE_COMMON`** (`L20201`) + Flush هر ۵۰۰ ردیف (`L20277`) |
| `SS_SavePngBytesToFiles()` | `50130–50162` | بله (بدون `GetLastError()`) | **بله** (`(int)w1 == n`, `(int)w2 == n`) | بله | بدون لاگ دلیل خطای OS در صورت شکست بازکردن |

---

## ۳) فهرست جامع فایل‌های مورد انتظار و وضعیت واقعی هرکدام در `test1/`

### گروه الف — فایل‌های تولیدشده در `Terminal\Common\Files\` و آپلودشده در `test1/` (`15` فایل)

| # | نام فایل واقعی در `test1/` | تابع مولد و شماره خط | مسیر ذخیره در کد | حجم و سطر در `test1/` | وضعیت واقعی |
| :-: | :--- | :--- | :--- | ---: | :--- |
| 1 | `FAM_MT5Research_TESTER_123456_XAUUSD_1391382060_448646453_DivergenceCandidates.csv` | `ReferenceResearchLogCandidates()` (`L16919`) | `FILE_COMMON` | `9,580,835 B` / `19,338` خط | **تولید و آپلود کامل** (`19,337` رکورد) |
| 2 | `FAM_MT5Research_TESTER_123456_XAUUSD_1391382060_448646453_GannSignal.csv` | `GannResearchExportAtSignal()` (`L53503`) | `FILE_COMMON` | `181,112 B` / `607` خط | **تولید و آپلود کامل** (`606` رکورد = `101` سیگنال × `6` TF) |
| 3 | `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` | `ME_ExportCSV()` (`L11320`, از `OnDeinit L47232`) | `FILE_COMMON` | `4,212 B` / `2` خط | **فقط Header (`0` رکورد داده!)** — باگ Dead Caller (بخش ۵) |
| 4 | `PositionOpenDataset_XAUUSD.csv` | `ExportPositionOpenDatasetCSV()` (`L19345`, `L47219`) | `FILE_COMMON` | `628,788 B` / `177` خط | **تولید و آپلود کامل** (`175` پوزیشن بازشده) |
| 5 | `PositionOpenIndicatorStats_XAUUSD.csv` | `ExportPositionOpenIndicatorStatsCSV()` (`L19912`, `L47223`) | `FILE_COMMON` | `42,758 B` / `482` خط | **تولید و آپلود کامل** (`480` ردیف آماری) |
| 6 | `PositionOpenSummary_XAUUSD.txt` | `ExportPositionOpenSummaryReport()` (`L19993`, `L47224`) | `FILE_COMMON` | `5,774 B` / `45` خط | **تولید و آپلود کامل** (نقص Encoding: UTF-16LE با BOM) |
| 7 | `ProfileStats_XAUUSD_D_FULL.csv` | `ExportProfileStatisticsCSV()` (`L17886`, `L47237`) | `FILE_COMMON` | `488 B` / `6` خط | **تولید و آپلود کامل** (هشدار: `TotalSignals=0, Entries=0` با وجود `Step1=92` — اثر `fa2bdc9`) |
| 8 | `RX_XAUUSD_RX_1391212800_XAUUSD_Features.csv` | `RX_ExportAll()` (`L13994`, `L47238`) | `FILE_COMMON` | `348,944 B` / `93` خط | **تولید و آپلود کامل** (`92` ستاپ) |
| 9 | `RX_XAUUSD_RX_1391212800_XAUUSD_Labels.csv` | `RX_ExportAll()` (`L14001`, `L47238`) | `FILE_COMMON` | `14,267 B` / `93` خط | **تولید و آپلود کامل** (`92` ستاپ، `Censored=0`) |
| 10 | `RX_XAUUSD_RX_1391212800_XAUUSD_SetupLifecycleEvents.csv` | `RX_ExportAll()` (`L14008`, `L47238`) | `FILE_COMMON` | `23,656 B` / `269` خط | **تولید و آپلود کامل** (`268` رویداد) |
| 11 | `RX_XAUUSD_RX_1391212800_XAUUSD_Manifest.json` | `RX_ExportAll()` (`L14015`, `L47238`) | `FILE_COMMON` | `8,230 B` / `17` خط | **تولید و آپلود کامل** |
| 12 | `RX_XAUUSD_RX_1391212800_XAUUSD_DatasetQualityReport.html` | `RX_ExportAll()` (`L14038`, `L47238`) | `FILE_COMMON` | `404 B` / `1` خط | **تولید و آپلود کامل** |
| 13 | `Step1_OutcomeComparison_XAUUSD.csv` | `ExportStep1OutcomeComparisonCSV()` (`L19683`, `L47221`) | `FILE_COMMON` | `105,847 B` / `48` خط | **تولید و آپلود کامل** (`46` ستاپ: `39` SingleStep + `7` Deep45) |
| 14 | `Step1_OutcomeComparison_Summary_XAUUSD.csv` | `ExportStep1OutcomeComparisonSummaryCSV()` (`L19763`, `L47222`) | `FILE_COMMON` | `2,223 B` / `44` خط | **تولید و آپلود کامل** (`42` ردیف) |
| 15 | `StepPlacementResearch_XAUUSD.csv` | `ExportStepPlacementResearchCSV()` (`L19807`, `L47220`) | `FILE_COMMON` | `82,988 B` / `177` خط | **تولید و آپلود کامل** (`175` ردیف) |

*(هیچ فایل صفر بایتی در `test1/` وجود ندارد؛ تنها فایلِ بدون ردیف داده، `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` است که فقط `sep=,` و Header دارد.)*

### گروه ب — فایل‌های تولیدشده در سندباکس محلی Tester Agent ولی **آپلودنشده به `test1/`** (`2` فایل)

| # | نام فایل مورد انتظار | تابع مولد و شماره خط | مسیر ذخیره واقعی | علت نبودن در `test1/` |
| :-: | :--- | :--- | :--- | :--- |
| 16 | `PERF_AUDIT_<tick>_<us>.csv` | `FAMPerfReport()` (`L152–200`, `OnDeinit L47241`) | **Tester Agent Sandbox** (`MQL5\Files\`, **بدون `FILE_COMMON`**) | فقط فایل‌های `Terminal\Common\Files\` به `test1/` منتقل شده‌اند. |
| 17 | `CF_events_m0.csv` | `CF_LogEvent()` (`L20191–20278`, از `L20811`) | **Tester Agent Sandbox** (`MQL5\Files\`, **بدون `FILE_COMMON`**) | نبود `FILE_COMMON` + عدم `FileClose` + Flush هر ۵۰۰ ردیف (`92 < 500`). |

### گروه ج — فایل‌هایی که به دلیل ورودی‌های پیش‌فرض (`false`) **اصلاً تولید نشده‌اند**

| # | نام فایل / پوشه مورد انتظار | تابع مولد و شماره خط | مسیر ذخیره (در صورت فعال‌بودن) | شرط / ورودی مسدودکننده پیش‌فرض |
| :-: | :--- | :--- | :--- | :--- |
| 18 | `StopScreenshots\<LONG\|SHORT>\STOP_SIG_*.png` | `CaptureStopScreenshotForSetup()` (`L54907`) ← `SS_RenderStopMtfEmaPng()` (`L54811`) | هر دو: `Agent\MQL5\Files\` و `FILE_COMMON` | `inp_tester_screenshot_enable = false` (`L1295`, `L13317`) |
| 19 | `WinScreenshots\<LONG\|SHORT>\WIN_SIG_*.png` | `CaptureWinScreenshotForSetup()` (`L54921`) ← `SS_RenderStopMtfEmaPng()` (`L54975`) | هر دو: `Agent\MQL5\Files\` و `FILE_COMMON` | `inp_tester_screenshot_enable = false` (`L1295`, `L13321`) + فیلتر `max_step=2` و `every_n=50` |
| 20 | `RUN_T0_BASELINE_XAUUSD.csv` (فایل `ExportToExcel` — CSV است نه XLSX) | `ExportToExcel()` (`L55582`) | `FILE_COMMON` | `inp_enable_export = false` (`L1254`) و `inp_enable_excel_export = false` (`L1269`) |
| 21 | `RUN_T0_BASELINE_XAUUSD_AutoFilters.csv` | `ExportAutoFilterSuggestionsCSV()` (`L48454`, از `L57467`) | `FILE_COMMON` | `inp_enable_export = false` (`L1254`, `L47234`) |
| 22 | `SignalRegistry_XAUUSD.csv` | `ExportSignalRegistryCSV()` (`L12343`, از `L57468`) | `FILE_COMMON` | `inp_enable_export = false` (`L1254`, `L47234`) |
| 23 | `FeatureDistribution_*.csv` / `FilterImpact_*.csv` | `ExportFeatureDistributionCSV()` (`L12843`) / `ExportFilterImpactCSV()` (`L11790`) | `FILE_COMMON` | `inp_enable_export = false` (`L1254`, `L47234`) |
| 24 | مجموعه RiskLab (`RL_ExportRaw`, `Summary`, `FeatureAnalysis`, `SingleFeatureLeaderboard`, `FeatureImportance`, `ThresholdValidation`) | `ExportAllAnalysis()` (`L57471–57486`) | `FILE_COMMON` | `inp_enable_export = false` (`L1254`, `L47234`) |
| 25 | `ResearchProtocol_TRIPLE_DIV_FEATURE_PROTOCOL_V2_XAUUSD.csv` | `ExportResearchProtocolCSV()` (`L11398`, `L47206–47207`) | `FILE_COMMON` | `inp_enable_research_protocol = false` (`L1092`) + Dead Caller در `RP_RegisterConfirmedDivergence` (`L17999`) |
| 26 | گزارش‌های HTML اختیاری (`inp_export_*_html`) | ورودی‌ها (`L1272–1275`) | `FILE_COMMON` | همگی پیش‌فرض `false` (ضمناً `ExportToHTML()` در این نسخه حذف شده است) |
| 27 | `C2M2_step34_*.csv` | `C2M2_LogStep34Decision()` (`L20313`) | `FILE_COMMON` (`L20331`) | `inp_cf_mode = 0` (`L1115`) و `inp_c2m2_collect_shift1_m0 = false` (`L1121`, `L20457`) |
| 28 | `Stats_*.txt` / `SetupID_*.txt` | `SaveStats()` (`L14851`) / `SaveSetupID()` (`L14837`) | `FILE_COMMON` | عمداً در تستر غیرفعال: `if(g_testing) return;` (`L14839`, `L14853`) |

### گروه د — آرتیفکت‌های بومی پلتفرم MT5 Strategy Tester (خارج از کد MQL5 — آپلودنشده)

| # | آرتیفکت | مولد | علت نبودن در `test1/` |
| :-: | :--- | :--- | :--- |
| 29 | گزارش Backtest MT5 (`Report.htm` / `.xml` / Overview) | رابط کاربری MT5 Strategy Tester (Save Report) | کد MQL5 آن را نمی‌سازد؛ دستی اکسپورت/آپلود نشده است. |
| 30 | نمودار Equity و Balance (`.png`) | رابط کاربری MT5 Strategy Tester (Graph tab / Report images) | دستی ذخیره و به `test1/` اضافه نشده است. |
| 31 | اسکرین‌شات تنظیمات تست (Settings tab) | اپراتور / اسکرین‌شات ویندوز | دستی ثبت و به `test1/` اضافه نشده است. |
| 32 | لاگ `Journal` تستر (`Tester\logs\YYYYMMDD.log`) | MT5 Tester Engine (شامل خروجی `PERF_AUDIT\|BEGIN..END`) | فایل لاگ MT5 به `test1/` کپی نشده است. |

---

## ۴) ممیزی اجرای Strategy Tester بر اساس شواهد قطعی در `test1/`

از تحلیل دقیق متادیتای ۱۵ فایل `test1/` حقایق زیر قابل اثبات است:

* **بازه و نماد تست:** `XAUUSD` تایم‌فریم `M1`، از `2014.02.01 00:00:00` (`RunID = RX_1391212800_XAUUSD`) تا `2014.04.20 23:59` (`PositionOpenSummary_XAUUSD.txt`). اولین کاندیدای واگرایی در `2014.02.02 23:01:00` (`RunId = 1391382060_448646453`) و اولین پوزیشن در `2014.02.03 00:20:00` ثبت شده‌اند. مجموعاً `92` ستاپ (`175` پوزیشن)، `91` خروج `TP` و `1` خروج `STOP` (`Setup #53`)، سود/زیان خالص `-95.26$`.
* **Visual Mode یا Non-Visual Mode؟**
  * به دلیل نبود فایل `Journal` یا `.set`/`.ini` در `test1/`، تشخیص ۱۰۰٪ قطعی Visual در برابر Non-Visual صرفاً از روی CSVها ممکن نیست (شفافیت فنی).
  * با این حال، تمام شواهد هم‌راستا با **Non-Visual Mode** (و فعال بودن `inp_fast_backtest_mode = true`) است و مهم‌تر از آن، **نبود اسکرین‌شات‌ها هیچ ربطی به Non-Visual بودن نداشته است**، زیرا هر دو مسیر STOP و WIN در تستر با رندرر خالص MQL5 کار می‌کنند و صرفاً توسط `inp_tester_screenshot_enable = false` (`L1295`) مسدود شده‌اند.
* **آیا Optimization فعال بوده؟**
  * **خیر (قطعاً Single Pass).** دلیل قطعی: تمامی فایل‌های `RX_*` و `FAM_MT5Research_*` دارای دقیقاً یک `RunID` واحد، `92` ستاپ پیوسته از `SetupID = 1` تا `92` بدون بازنویسی متقاطع و یک فایل `ProfileStats` واحد هستند.
* **Local Agent یا Cloud Agent؟**
  * **قطعاً Local Agent.** دلیل قطعی: ایجنت‌های MQL5 Cloud Network دسترسی به پوشه مشترک `Terminal\Common\Files\` روی سیستم کاربر ندارند، در حالی که هر ۱۵ فایل موجود در `test1/` از طریق `FILE_COMMON` در `Terminal\Common\Files\` نوشته و بازیابی شده‌اند.
* **آیا `OnDeinit` به‌درستی اجرا شده است؟**
  * **بله، با قطعیت ۱۰۰٪.** از ۱۵ فایل `test1/`، دقیقاً **۱۳ فایل** (`PositionOpen*` ۶ فایل + `MarketEdge` ۱ فایل + `ProfileStats` ۱ فایل + `RX_*` ۵ فایل) **منحصراً داخل `OnDeinit()`** (`L47177–47242`) نوشته می‌شوند. وجود کامل هر ۱۳ فایل، تاریخ پایانی `2014.04.20 23:59` و `Censored: 0` در `DatasetQualityReport.html` ثابت می‌کند `OnDeinit()` تا خط `47238` (`RX_ExportAll()`) و سپس خط `47241` (`FAMPerfReport(reason)`) بدون کرش به پایان رسیده است.
* **آیا فایل‌ها پس از پایان تست در دسترس بوده‌اند و انتقال به GitHub کامل بوده؟**
  * فایل‌های `Terminal\Common\Files\` (`15` فایل) کامل در دسترس بوده و در کامیت `5cca9eb` آپلود شده‌اند؛ **اما انتقال کامل نبوده است** چون:
    1. فایل‌های سندباکس محلی ایجنت (`PERF_AUDIT_*.csv` و `CF_events_m0.csv`) از پوشه ایجنت جمع‌آوری نشده‌اند.
    2. آرتیفکت‌های رابط MT5 Tester (`Journal`, `Report.htm`, `Equity PNG`, `Settings PNG`) جمع‌آوری و آپلود نشده‌اند.

---

## ۵) ریشه‌یابی قطعی فایل `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` (فقط Header)

فایل `test1/MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` دارای حجم دقیق **`4,212` بایت** و فقط **`2` خط** است: خط اول `sep=,` و خط دوم هدر ستون‌ها، با **صفر ردیف داده**.

### بررسی ۴ فرضیه ممکن و اثبات قطعی علت اصلی

| فرضیه | وضعیت | شواهد قطعی از کد |
| :--- | :---: | :--- |
| خطای نوشتن فایل رخ داده؟ | **رد شد** | `SafeOpenCSV(fn)` (`L11325`) فایل را باز کرده، BOM و `sep=,` و کل هدر `4,212` بایتی را نوشته، `FileFlush` و `FileClose` (`L11380`) با موفقیت اجرا شده‌اند. |
| Export اجرا نشده؟ | **رد شد** | `inp_enable_market_edge_collector = true` (`L1095`) است و `OnDeinit()` خطوط `47229–47233` مستقیماً `ME_CensorActiveOnDeinit()` و `ME_ExportCSV()` را فراخوانی کرده است. |
| داده‌ها فیلتر یا حذف شده‌اند؟ | **رد شد** | حلقه `for(int i=0; i<g_market_edge_count; i++)` (`L11335`) هیچ شرط حذفی ندارد و هر رکوردِ ثبت‌شده را می‌نویسد. |
| **شرایط/مسیر تولید رکورد برقرار نشده؟** | **تأیید قطعی (۱۰۰٪)** | **`g_market_edge_count` در کل اجرا برابر `0` می‌ماند زیرا تنها تابعِ اضافه‌کننده رکورد (`ME_RegisterConfirmedDivergence`, `L11014`) هیچ فراخواننده‌ای در کل سورس ندارد!** |

### زنجیره دقیق شواهد در کد و تاریخچه Git

1. در کل فایل ۶۰٬۳۸۹ خطی `audit/fam-923-profiler`، تنها خطی که `g_market_edge_count` را افزایش می‌دهد خط **`11066`** درون تابع `ME_RegisterConfirmedDivergence()` (`L11014–11066`) است:
   ```mql5
   g_market_edge_records[g_market_edge_count++] = rec;
   ```
2. جستجوی سرتاسری در کل فایل نشان می‌دهد:
   * `ME_RegisterConfirmedDivergence`: **دقیقاً `1` تطابق** (فقط خود تعریف تابع در خط `11014` — **صفر فراخوانی**!).
   * `ME_MarkExecuted`: **دقیقاً `1` تطابق** (فقط خود تعریف تابع در خط `11129` — **صفر فراخوانی**!).
   * تابع `ME_UpdateOnNewClosedBar()` در هر کندل بسته‌شده (`L48668–48669`) فراخوانی می‌شود، اما در خط `11071` روی شرط `if(!inp_enable_market_edge_collector || g_market_edge_count <= 0) return;` فوراً خارج می‌شود.
3. **اثبات از تاریخچه Git (`git show fa2bdc9`):**
   در کامیت `fa2bdc9` (*«Remove legacy Engine 2 (DIV3/profile pipeline) while preserving Engine 1 (Divergence.txt) unchanged»*)، بخش زیر از موتور قدیمی حذف شد و هرگز در موتور اصلی (`ReferenceHandleSignal` / `OpenReferenceTrade`) جایگزین نشد:
   ```diff
   - if(inp_enable_market_edge_collector && price_ok && rsi_ok && rp_distance_ok)
   -    ME_RegisterConfirmedDivergence(is_bull, oldest.pivot_time, middle.pivot_time,
   -                                   newest.pivot_time, newest.confirm_time, ...);
   ...
   - ME_MarkExecuted(expected_setup_id, bull_sig, ap3.pivot_time);
   ```
4. **یافته جانبی هم‌ریشه در همان کامیت `fa2bdc9`:**
   * توابع `RP_RegisterConfirmedDivergence()` (`L17999`) و `RP_MarkLatestExecuted()` (`L18056`) نیز دقیقاً به همین دلیل **صفر فراخواننده** دارند (به علاوه `inp_enable_research_protocol = false` که باعث درج `PROTOCOL_DISABLED` در `PositionOpenDataset_XAUUSD.csv` خط `19253` شده است).
   * شمارنده‌های `g_profile_stats[(int)TestProfile].confirmed_signals` و `.entries` نیز در موتور حذف‌شده آپدیت می‌شدند؛ به همین دلیل در `test1/ProfileStats_XAUUSD_D_FULL.csv` مقادیر `TotalSignals=0, Entries=0` با وجود `Step1=92, Completed=92` ثبت شده‌اند.

---

## ۶) تفکیک مشکلات «تولید فایل در کد» از مشکلات «آپلود به GitHub»

| دسته‌بندی | مشکل مشخص | فایل‌های متأثر | ماهیت دقیق |
| :--- | :--- | :--- | :--- |
| **تولید فایل (گارد کد پیش‌فرض)** | `inp_tester_screenshot_enable = false` (`L1295`) در کامیت `d742dc7` | `StopScreenshots\*.png`, `WinScreenshots\*.png` | فایل در بک‌تست اصلاً ساخته نمی‌شود (مگر با ست‌کردن `true` در ورودی تستر). |
| **تولید فایل (تنظیم پیش‌فرض خاموش)** | `inp_enable_export = false` (`L1254`), `inp_enable_excel_export = false` (`L1269`), `inp_enable_research_protocol = false` (`L1092`) | `RUN_T0_BASELINE_XAUUSD.csv`, `AutoFilters`, `SignalRegistry`, `RL_*`, `ResearchProtocol_*`, گزارش‌های HTML | به انتخاب تنظیمات پیش‌فرض تولید نشده‌اند. |
| **تولید داده (باگ اتصال Dead Code)** | حذف فراخوانی `ME_RegisterConfirmedDivergence` و `ME_MarkExecuted` در `fa2bdc9` | `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` (و متناظراً `RP_*` و ستون‌های `TotalSignals/Entries` در `ProfileStats`) | فایل ساخته می‌شود اما با `0` رکورد (فقط Header). |
| **تولید فایل (مسیر بدون `FILE_COMMON` + باگ Handle)** | نبود `FILE_COMMON` در `FAMPerfReport` (`L168`) و `CF_LogEvent` (`L20201`) + عدم `FileClose` در `CF_LogEvent` | `PERF_AUDIT_*.csv`, `CF_events_m0.csv` | فایل در سندباکس ایجنت ساخته می‌شود اما نه در `Terminal\Common\Files\`؛ برای `CF_events_m0.csv` ریسک Flush نشدن بافر هم وجود دارد. |
| **تولید فایل (نقص Encoding / نبود لاگ خطا)** | نبود `FILE_ANSI` در `ExportPositionOpenSummaryReport` (`L20002`)؛ نبود لاگ خطا در `CaptureWinScreenshotForSetup` (`L54975`) و `SS_SavePngBytesToFiles` (`L50139`) | `PositionOpenSummary_XAUUSD.txt` (UTF-16LE Binary در Git) و عیب‌یابی PNG | فایل ساخته می‌شود اما در Git به صورت Binary نمایش داده می‌شود / خطای احتمالی PNG بی‌صدا می‌ماند. |
| **آپلود به GitHub (فرآیند جمع‌آوری ناقص)** | کامیت `5cca9eb` صرفاً فایل‌های ریشه `Terminal\Common\Files\` را منتقل کرده است | `PERF_AUDIT_*.csv`, `CF_events_m0.csv`, زیرپوشه‌های `StopScreenshots\` / `WinScreenshots\` (پس از فعال‌سازی)، به علاوه `Report.htm`, `Equity PNG`, `Settings PNG`, `Tester Journal` | فایل‌های خارج از ریشه `Common\Files` و آرتیفکت‌های رابط MT5 توسط اسکریپت/اپراتور جمع‌آوری و کامیت نشده‌اند. |

---

## ۷) راهکارهای پیشنهادی اصلاح (فقط مستندسازی — بدون دستکاری سورس در این مرحله)

تمام راهکارهای زیر **صفر تغییر در منطق استراتژی ۵ پله‌ای، ورود/خروج و مدیریت Partial Fill** دارند و صرفاً پس از تأیید شما در فاز اصلاح قابل اعمال‌اند:

1. **برای تحویل اسکرین‌شات‌های بک‌تست (بدون تغییر پیش‌فرض یا با فایل `.set` اختصاصی تست):**
   * **فوری (بدون تغییر کد):** در فایل `.set` اجرای بک‌تست تشخیصی، مقدار `inp_tester_screenshot_enable = true` (و در صورت نیاز به نمونه‌های WIN بیشتر، `inp_win_screenshot_every_n` کوچک‌تر مثلاً `10` و `inp_win_screenshot_max_step = 0`) تنظیم شود.
   * **بهبود تشخیصی در کد (فاز بعدی):** افزودن `else Print("WIN_SCREENSHOT_FAILED|Setup=", setup_id, "|File=", rel_path, "|Err=", GetLastError());` در خط `54988` و چاپ `GetLastError()` در `SS_SavePngBytesToFiles()` (`L50139–50160`) تا هیچ شکست PNG خاموش نماند.
2. **برای رفع Header-Only بودن `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv`:**
   * اتصال مجدد فراخوانی صرفاً مشاهده‌ای (Shadow-Only) `ME_RegisterConfirmedDivergence(...)` در لحظه تأیید سیگنال Engine 1 (`ReferenceHandleSignal` / `ReferenceProcessConfirmedSignal`) و فراخوانی `ME_MarkExecuted(setup_id, is_bull, p3_time)` بلافاصله پس از ثبت موفق Step-1 در `OpenReferenceTrade()` — بدون کوچک‌ترین اثر روی سفارش‌ها. (در صورت نیاز پژوهشی، همان اتصال برای `RP_RegisterConfirmedDivergence`/`RP_MarkLatestExecuted` و شمارنده‌های `g_profile_stats` نیز احیا شود.)
3. **برای عدم جاماندن `PERF_AUDIT_*.csv` و `CF_events_m0.csv`:**
   * در `FAMPerfReport()` (`L168`): یا کپی دوم با `FILE_COMMON` اضافه شود یا در اسکریپت جمع‌آوری خروجی تست، مسیر `<Tester>\Agent-*\MQL5\Files\PERF_AUDIT_*.csv` نیز برداشته شود.
   * در `CF_LogEvent()` (`L20201`, `L20277`): افزودن `FILE_COMMON` (مشابه اصلاحی که از پیش برای `C2M2_LogStep34Decision` در خط `20331` انجام شده!)، افزودن `CF_CloseLog()` در `OnDeinit()` جهت `FileFlush` و `FileClose` قطعی، و چک خطای `FileOpen`.
4. **برای گزارش‌های `ExportToExcel` و زنجیره تحلیلی:**
   * اگر گزارش کامل CSV/تحلیلی در بک‌تست مورد نظر است، در فایل `.set` تست، `inp_enable_export = true` و `inp_enable_excel_export = true` فعال شود (با آگاهی از اینکه خروجی CSV با `sep=,` است، نه `.xlsx` باینری). در غیر این صورت، نام/مستندات پروژه شفاف‌سازی شود تا انتظار `.xlsx` ایجاد نشود.
5. **برای رفع Binary شدن `PositionOpenSummary_XAUUSD.txt` در Git:**
   * جایگزینی `FileOpen(fn, FILE_WRITE | FILE_TXT | FILE_COMMON)` در خط `20002` با `OpenTextUTF8(fn, FILE_WRITE | FILE_TXT | FILE_COMMON)` تا متن UTF-8 خوانا و قابل Diff در Git تولید شود.
6. **برای تضمین تحویل کامل آرتیفکت‌های MT5 به GitHub (چک‌لیست بسته‌بندی خروجی):**
   ایجاد یک چک‌لیست/اسکریپت بسته‌بندی خروجی پس از هر بک‌تست که هر ۴ منبع زیر را در یک پوشه واحد (مثلاً `test2/`) جمع کند:
   1. کل فایل‌های ریشه `Terminal\Common\Files\` **به علاوه زیرپوشه‌های `StopScreenshots\**` و `WinScreenshots\**`**
   2. فایل‌های سندباکس محلی ایجنت (`Tester\Agent-*\MQL5\Files\PERF_AUDIT_*.csv` و `CF_events_m0.csv`)
   3. خروجی‌های بومی MT5 Tester (`Report.htm` + تصاویر Equity/Balance از تب Backtest/Graph + اسکرین‌شات تب Settings/Inputs)
   4. فایل لاگ `Tester\logs\YYYYMMDD.log` (Journal کامل شامل خطوط `STOP_SCREENSHOT_SAVED`, `WIN_SCREENSHOT_SAVED`, `PERF_AUDIT|BEGIN..END`, `Market Edge dataset exported: ... | Rows=...`)

---

## ۸) وضعیت اجرای مجدد تشخیصی (MT5 / MetaEditor Availability)

* **بررسی محیط سندباکس:** اجرای بررسی ابزارها (`metaeditor64`, `metaeditor`, `terminal64`, `terminal`, `wine`, `wine64`) تأیید کرد هیچ‌یک از ابزارهای MetaTrader 5 در این کانتینر لینوکس نصب نیستند.
* **وضعیت اجرا:**
  * کامپایل MetaEditor: **`NOT EXECUTED`**
  * اجرای مجدد Strategy Tester و ثبت اسکرین‌شات Settings / Overview / Equity / Journal: **`NOT EXECUTED`**
* **دستورالعمل دقیق اجرای تست تشخیصی کوتاه روی MT5 شما (بدون تغییر سورس):**
  1. روی نسخه `audit/fam-923-profiler` (یا نسخه نهایی `arena/a9d26105-fam`) یک تست کوتاه `XAUUSD M1` (بازه ۱ تا ۲ هفته‌ای، Single Pass، Local Agent) اجرا کنید و فقط در تب Inputs مقدار `inp_tester_screenshot_enable = true` (و در صورت نیاز `inp_enable_export = true`, `inp_enable_excel_export = true`) را قرار دهید.
  2. پس از اتمام تست، از مسیر `Terminal\Common\Files\StopScreenshots\` و `Terminal\Common\Files\WinScreenshots\` وجود PNGها، از `Tester\Agent-*\MQL5\Files\` وجود `PERF_AUDIT_*.csv` و `CF_events_m0.csv`، و از MT5 Tester خروجی `Report.htm`، گراف Equity/Balance، اسکرین‌شات Settings و فایل `Journal` را ذخیره و مقایسه کنید.
