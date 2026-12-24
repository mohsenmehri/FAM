# گزارش فنی پیاده‌سازی و راستی‌آزمایی هم‌ارزی اجرایی — FAM Phase 5.0
**عنوان فاز:** Research EA Implementation & Execution Parity (`FAM_Research_5_0_SignalQuality.mq5`)  
**شاخه تحقیقاتی (Git Branch):** `arena/a9d26105-fam` (بدون هرگونه تغییر یا Merge به `main`)  
**مرجع علمی تاییدشده (Phase 4.3-V Commit):** `3fb587c569d1c0e42b01b6bec1055717b8ba54cc`  
**اکسپرت پایه (Base EA):** `FAM_Research_3_6B_fix2_PNG.mq5` (از شاخه `main`، دست‌نخورده)  
**SHA-256 اکسپرت پایه:** `db718e29807f1ad097050cdf6414dfe254c5e62b46a6aa253df5a9bffb73a2ff`  
**SHA-256 اکسپرت جدید:** `6d225cc01c805676c978fdbcd2842c3b4f7f33568dbf8d7db29567dbf39ee8fa`  

---

## ۱. خلاصه اجرایی و افشای صادقانه وضعیت محیط کامپایل (MetaEditor / MT5)

در فاز ۵.۰، گیت پیش‌ورودی کیفیت سیگنال (Pre-Entry Signal Quality Gate) دقیقاً مطابق مشخصات قفل‌شده‌ی فاز `4.3-V` و بدون هیچ‌گونه بهینه‌سازی جدید، بر پایه اکسپرت `FAM_Research_3_6B_fix2_PNG.mq5` پیاده‌سازی شد.

> **افشای شفاف محیط اجرا (Honest Engineering Disclosure):**  
> در محیط سندباکس لینوکس، نرم‌افزارهای **MetaEditor** و **MetaTrader 5** (و همین‌طور `wine`) نصب نیستند. بنابراین **هیچ ادعایی مبنی بر کامپایل واقعی فایل `.ex5` یا اجرای بک‌تست واقعی در MT5 مطرح نمی‌شود.**  
> به جای آن، کل کد MQL5 تحت **ممیزی استاتیک در سطح لکسر/کامپایلر** (بررسی توازن کامل آکولاد/پرانتز/براکت روی کل `61,661` خط، عدم برخورد نام‌گذاری، عدم وجود Lookahead، آزادسازی کامل هندل‌ها، و یکسان‌بودن بایت‌به‌بایت ۱۶ تابع حیاتی معاملاتی)، **۲۶ تست واحد (Unit Tests)** و **آزمون هم‌ارزی ۱۰۰٪ تاریخی روی تمام `6,341` ستاپ (`2014–2026`) و `138` ستاپ تیک واقعی سال `2014`** قرار گرفت و همگی با موفقیت کامل پاس شدند. مرحله کامپایل در MetaEditor و اجرای ۱۰ تست Strategy Tester باید روی سیستم MT5 شما انجام شود (دستورالعمل دقیق در `FAM_Phase_5_0_Backtest_Instructions_FA.md`).

### خلاصه شاخص‌های کلیدی راستی‌آزمایی
| معیار کنترلی | نتیجه راستی‌آزمایی |
|---|---|
| اندازه Diff جراحی‌شده نسبت به `FAM_Research_3_6B_fix2_PNG.mq5` | **`+684 / -3` خط** (فقط ۵ نقطه تماس کنترل‌شده؛ شاخه `main` و تمام EAهای قبلی دست‌نخورده) |
| توابع حیاتی معاملاتی، مدیریت خروج، Stop $300 و موتور واگرایی | **`16 / 16` تابع `100%` بایت‌به‌بایت یکسان** |
| توازن ساختاری کل کد MQL5 (`61,661` خط) | Braces `6242/6242`, Parens `33926/33926`, Brackets `15785/15785` — کاملاً متوازن، `0` خطای لکسیکال |
| تست‌های واحد (BUY/SELL، مرزهای دقیق، تاریخچه نامعتبر، هم‌ارزی `OFF`) | **`26 / 26` PASSED** |
| هم‌ارزی `RSI_M5` روی تمام `6,341` ستاپ تاریخی | **`max |ΔS| = 0.0`** (`100.00%` دقیق) |
| هم‌ارزی `B1@30%` (`-1.3185` گردشده در برابر `-1.3184887` دقیق Dev q30) | **`0 / 6,341` تفاوت تصمیم** (`100.00%` یکسان) |
| هم‌ارزی `Gann M15` با `GannSignal.csv` روی `6,341` ستاپ | **`6341/6341`** (`100.00%`) و `B3 max |ΔZ| = 0.0` |
| بازسازی تیک واقعی `M1_REBUILD` روی `138` ستاپ سال `2014` | **`138/138`** (`100.00%` هم‌ارزی مطلق با `GannSignal.csv`) |
| مقایسه `M15_CLOSED` در برابر `M1_REBUILD` روی `138` ستاپ `2014` | **`136/138`** (`98.55%`؛ `2` اختلاف و `1` تغییر تصمیم `B3@70%` ثبت‌شده) |
| هم‌ارزی `B4` با قیمت مرجع `LiveQuote (Ask/Bid)` در برابر `FillPrice` آموزش | **`max |ΔZ| = 3.96e-06`**، **`0 / 6,341` تغییر تصمیم** (در حالی که `CandleClose` باعث `1` تغییر تصمیم در `SetupID=1965` می‌شود) |
| یکسانی پارامترهای غیرفیلتری در ۱۰ فایل `.set` (`T00..T09`) | **`223 / 223` پارامتر غیرفیلتری `100%` یکسان** (`220` پارامتر پایه `20261223.log` + `3` پارامتر لاگ/سیاست فاز ۵) |

---

## ۲. معماری جراحی‌شده (Surgical Diff) و اثبات عدم دستکاری استراتژی پایه

برای تضمین هم‌ارزی ۱۰۰٪ در حالت `OFF` و جلوگیری از هرگونه اثر جانبی ناخواسته، تغییرات نسبت به `FAM_Research_3_6B_fix2_PNG.mq5` (مشاهده کامل در `FAM_Phase_5_0_Code_Diff.patch`) دقیقاً به **۵ نقطه تماس (Touchpoints)** محدود شده است:

1. **سرآیند فایل (`L0005–0006`):** به‌روزرسانی `#property description` جهت شناسایی شفاف نسخه تحقیقاتی ۵.۰.
2. **ورودی‌های جدید (`L1298–1327`):** افزودن دقیقاً **۶ پارامتر ورودی** تحت گروه `Phase 5.0 Signal Quality Gate` بعد از `inp_tester_screenshot_enable`:
   - `inp_p5_filter_mode` (پیش‌فرض: `P5_MODE_OFF = 0`)
   - `inp_p5_threshold` (پیش‌فرض: `-0.2217`)
   - `inp_p5_gann_mode` (پیش‌فرض: `P5_GANN_M1_REBUILD = 0`)
   - `inp_p5_invalid_policy` (پیش‌فرض: `P5_INVALID_REJECT = 0` — سیاست Fail-Closed بدون Fallback پنهان)
   - `inp_p5_log_gate_csv` (پیش‌فرض: `true` — فقط خروجی CSV، صفر اثر روی معاملات)
   - `inp_p5_log_all_feats` (پیش‌فرض: `false` — در فایل‌های `.set` تست‌ها `true` گذاشته شده تا هر سه ویژگی برای تحلیل تشخیصی در CSV ثبت شوند بدون آنکه نامعتبر بودن ویژگی غیرضروری باعث رد گیت شود)
3. **ماژول مستقل `P5_*` (`L18058–18666`):** تمامی ساختارها (`SP5GateEval`)، هندل‌ها (`g_p5_h_rsi_m5`, `g_p5_h_atr_m1`, `g_p5_gate_file`) و توابع محاسبه/لاگ با پیشوند انحصاری `P5_` / `g_p5_` قبل از `ReferenceHandleSignal` قرار دارند (`0` برخورد نام با کد پایه).
4. **نقطه اعمال دقیق در `ReferenceHandleSignal` (`L18667–18785`):** دقیقاً پس از عبور از فیلتر جهت، سشن، ظرفیت همزمانی (`ReferenceCanOpenNewSetup`) و `R33Pass`، و **قبل از** تغییر هرگونه وضعیت هندسه/ستاپ (`g_live_div_*`, `OpenReferenceTrade`).
5. **چرخه حیات هندل‌ها (`OnInit` / `OnDeinit`):** فراخوانی `P5_Init()` در انتهای `OnInit()` و `P5_Deinit()` در **اولین خط `OnDeinit()`** جهت بستن امن فایل CSV و آزادسازی `IndicatorRelease`.

### اثبات یکسانی بایت‌به‌بایت ۱۶ تابع حیاتی استراتژی پایه
هیچ تغییری در حجم لات، حجم استپ‌ها، فاصله استپ‌ها، TP، توقف `$300`، مدیریت خروج، یا موتور واگرایی و حافظه `active_end` داده نشده است:

| نام تابع در اکسپرت | موقعیت و طول بدنه تابع (`Base -> Phase 5.0`) | وضعیت نسبت به Base EA |
|---|---|---|
| `ReferenceFindPattern` | `L16981 -> L17011` (`42` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceProcessPivot` | `L17042 -> L17072` (`15` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceProcessClosedBar` | `L18113 -> L18787` (`35` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceNewSignal` | `L17057 -> L17087` (`8` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceCanOpenNewSetup` | `L17495 -> L17525` (`46` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `OpenReferenceTrade` | `L19007 -> L19681` (`17` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `CreateSetupWithPrediction` | `L21268 -> L21942` (`87` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `PlaceEntry` | `L21614 -> L22288` (`67` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceBuildLadder` | `L17089 -> L17119` (`23` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceStepDistance` | `L17083 -> L17113` (`6` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceStepLot` | `L21129 -> L21803` (`13` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `ReferenceSyncFirstFill` | `L21074 -> L21748` (`194` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `GetAccountStopFloatingPnL` | `L21590 -> L22264` (`24` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `GannComputeFanForRates` | `L53663 -> L54344` (`410` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `GannResearchExportAtSignal` | `L17541 -> L17571` (`8` خط) | `100% یکسان با Base EA (Byte-Identical)` |
| `OnTick` | `L49224 -> L49905` (`59` خط) | `100% یکسان با Base EA (Byte-Identical)` |

---

## ۳. فرمول‌های قفل‌شده، آستانه‌ها و اثبات دقیق استخراج‌ها (بدون بهینه‌سازی جدید)

### ۳.۱ مدل `B1` (`P5_MODE_RSI_M5 = 1`)
- **فرمول دقیق:**
  `S = DirectionSign * (iRSI(M5, 14, shift=1) - iRSI(M5, 14, shift=6)) / 5.0`
  که در آن `DirectionSign = +1` برای `BUY` و `-1` برای `SELL` است. این فرمول دقیقاً مطابق `RX_CaptureStep1Features` (`L18329–18332` در Base EA) است.
- **قانون پذیرش:** اجازه ورود اگر و تنها اگر `S <= Threshold`.
- **آستانه‌های قفل‌شده (استخراج‌شده صرفاً از Dev 2014–2017 در فاز `4.3-V`):**
  - `30%` (`T01_RSI_30`): **`-1.3185`** — استخراج مستقیم از فایل قفل‌شده `04_phase5_frozen_dev_specifications.csv` (`Threshold_q30` از کوانتیل ۳۰٪ مجموعه آموزش `Dev 2014–2017`, `n=1,648`؛ مقدار دقیق `q30 = -1.3184887`). بررسی کامل روی تمام `6,341` ستاپ ثابت کرد تفاوت گردکردن ۴ رقمی (`-1.3185` در برابر `-1.3184887`) دقیقاً **`0 / 6,341` تغییر تصمیم** ایجاد می‌کند.
  - `50%` (`T02_RSI_50`): **`-0.7597`**
  - `70%` (`T03_RSI_70`): **`-0.2217`**
  - `80%` (`T04_RSI_80`): **`+0.1106`**

### ۳.۲ مدل `B3` (`P5_MODE_RSI_GANN_M15 = 2`)
- **فرمول دقیق:**
  `Z = -3.691674 + 0.292184 * S - 0.516725 * GannAligned`
  که در آن `GannAligned` در مجموعه `{0, 1}` است (`1` در صورت هم‌جهتی `BUY` با فن `BULL` یا `SELL` با فن `BEAR`).
- **قانون پذیرش:** اجازه ورود اگر و تنها اگر `Z <= Threshold`.
- **آستانه‌های قفل‌شده:** `50%`: **`-4.161084`** (`T05`)، `70%`: **`-3.917483`** (`T06`, `T09`)، `80%`: **`-3.800858`** (`T07`).

### ۳.۳ مدل `B4` (`P5_MODE_RSI_GANN_NORM_ATR = 3`) و اثبات قیمت مرجع (`ReferencePrice`)
- **فرمول دقیق:**
  `Z = -2.101939 + 0.242476 * S - 0.500525 * GannAligned + 0.472152 * ln(max(1e-6, 100.0 * iATR(M1, 4, shift=1) / ReferencePrice))`
- **آستانه قفل‌شده `70%` (`T08`):** **`-3.955958`**.
- **اثبات کد و داده برای `ReferencePrice` (بدون هیچ فرض نادرست درباره Close قبلی):**
  1. در کد آموزش فاز ۴.۳ (`reports/phase_4_3_scientific_validation/scripts/fam_features.py`, خط ۴۴)، متغیر نرمال‌شده دقیقاً `M1_ATR_Pct = 100.0 * M1_ATR / FillPrice` بوده است.
  2. در کد اجرای Base EA (`PlaceEntry`, خطوط `L21644–L21646`)، سفارش مارکت `BUY` روی قیمت زنده **`SYMBOL_ASK`** و `SELL` روی **`SYMBOL_BID`** اجرا می‌شود و دقیقاً همان قیمت در `PlannedEntry` ثبت می‌گردد.
  3. بررسی روی تمام `6,341` ستاپ ثابت کرد:
     - **`SymbolInfoTick` (`tk.ask` برای `BUY` و `tk.bid` برای `SELL` — معادل `PlannedEntry`):** کاملاً علّی (پیش از ورود و بدون Lookahead)، با حداکثر اختلاف **`max |ΔZ| = 3.96e-06`** نسبت به `FillPrice` آموزش و **`0 / 6,341` تغییر تصمیم (`100.00%` هم‌ارزی کامل)**!
     - **در مقابل، استفاده ساده‌انگارانه از `CandleClose` (Close کندل قبلی):** اسپرد خرید (میانه `+$0.33`) و گپ بین کندل‌ها را نادیده می‌گیرد و باعث **`1` تغییر تصمیم واقعی روی `SetupID=1965`** (`2018.09.13 15:43:00`, BUY: امتیاز آموزش `-3.956051` مجاز، اما با `CandleClose` برابر `-3.955957` مردود!) می‌شود.
  - بنابراین پیاده‌سازی نهایی در `P5_ComputeAtrM1AndRefPrice` از **`SymbolInfoTick` زنده (`tk.ask` / `tk.bid`)** استفاده می‌کند و آن را صریحاً در ستون `ReferencePrice` فایل `Phase5_SignalGate.csv` ثبت می‌نماید.

---

## ۴. هم‌ارزی دقیق `Gann M15` (`M1_REBUILD` در برابر `M15_CLOSED`) و ثبت تمام اختلاف‌ها

### ۴.۱ تحلیل کد مرجع `GannResearchExportAtSignal` در اکسپرت پایه
در بررسی خطوط `L53730–L54150` از `FAM_Research_3_6B_fix2_PNG.mq5` مشخص شد اکسپرت پایه برای تولید `GannSignal.csv` (منبع داده آموزش فاز ۴.۳ و `4.3-V` با `7,237/7,237` ردیف معتبر):
- از `Lookback = 1200` (با `req = 1260` کندل)، `UseWicks = true` و منطق `AUTO_TREND` استفاده می‌کند.
- برای کندل جاری M15 که `asof_time` درون آن قرار دارد، جهت جلوگیری از Lookahead از کندل‌های کامل‌شده **M1** در بازه `[bar_open .. asof_time]` برای بازسازی OHLC همان کندل M15 استفاده می‌کند (`M1_REBUILD`).
- **نکته امنیتی مهم:** در ماژول فاز ۵.۰، محاسبه `P5_ComputeGannM15` کاملاً از `inp_gann_enable` جدا شده تا حتی در حالت `inp_gann_enable=false` (که حالت استاندارد فایل‌های `.set` پایه است) دقیقاً با پارامترهای قفل‌شده اجرا شود.
- **حذف کامل Fallback پنهان:** در صورت کمبود تاریخچه (`< 25` کندل M15)، یا وجود کندل آینده (`time > asof_time`)، یا نامعتبر بودن هر دو لنگر (`!uValid && !dValid`)، هرگز مقدار پیش‌فرض `Bullish=true` برگردانده نمی‌شود؛ بلکه وضعیت صریحاً `INVALID_GANN_*` ثبت شده و مطابق `inp_p5_invalid_policy` عمل می‌شود.

### ۴.۲ نتایج آزمون هم‌ارزی تیک واقعی روی تمام `138` ستاپ سال `2014` (`m1_ohlc_2014.pkl`)
- **`M1_REBUILD` (حالت اصلی — مرجع تطابق با آموزش در `T05..T08`):**  
  تطابق **`138 / 138` (`100.00%`)** با `GannSignal.csv` واقعی MT5 — **صفر اختلاف!**
- **`M15_CLOSED` (حالت ثانویه — آزمون هم‌ارزی مجزا در `T09_Gann_Parity_70.set`):**  
  تطابق **`136 / 138` (`98.55%`)** با `M1_REBUILD`. دقیقاً **۲ اختلاف** (در سیگنال‌هایی که درون یک کندل M15 جهت فن بر اثر حرکت جدید تغییر کرده بود) کشف و در `FAM_Phase_5_0_Parity_Test.csv` ثبت شد:

| SetupID | SignalTime | Direction | `M1_REBUILD` (آموزش) | `M15_CLOSED` (کندل بسته قبلی) | اثر روی تصمیم `B3@70%` |
|---|---|---|---|---|---|
| `43` | `2014.02.04 20:41:00` | `SELL` | `BEAR (0)` | `BULL (1)` | `بله (تغییر تصمیم B3@70%)` |
| `44` | `2014.02.05 08:03:00` | `SELL` | `BULL (1)` | `BEAR (0)` | `خیر` |

این یافته دقیقاً ضرورت وجود **`T09_Gann_Parity_70.set`** را برای اندازه‌گیری اثر ۱۲ساله `M15_CLOSED` در MT5 اثبات می‌کند.

---

## ۵. نقطه اعمال فیلتر و ساختار لاگ ۲۱ ستونی `Phase5_SignalGate.csv`

### ۵.۱ ترتیب دقیق اجرای گیت در `ReferenceHandleSignal`
1. تشخیص واگرایی و به‌روزرسانی حافظه موتور واگرایی (`active_end` و سیگنال‌های خام) **پیش از ورود به گیت** و بدون هیچ‌گونه تغییر انجام می‌شود.
2. ثبت مشاهده در `R33Capture` / `R34Observe` و `GannResearchExportAtSignal` (در صورت فعال بودن).
3. بررسی جهت (`DIRECTION`) -> در صورت مسدودیت، ثبت ردیف در `Phase5_SignalGate.csv` با `ConcurrencyStatus=DIRECTION_DISABLED`, `RejectReason=DIRECTION`.
4. بررسی سشن (`SESSION_FILTER`) -> ثبت با `ConcurrencyStatus=SESSION_BLOCKED`, `RejectReason=SESSION_FILTER`.
5. بررسی ظرفیت همزمانی (`ReferenceCanOpenNewSetup`: مثل `ACTIVE_SAME_SIDE` یا `MAX_CONCURRENT`) -> ثبت با `ConcurrencyStatus=<gate_reason>`, `RejectReason=CONCURRENCY_<gate_reason>` (کاملاً جدا از رد فیلتر!).
6. بررسی `R33Pass` -> در حالت پایه `inp_r33_mode=0` همیشه عبور می‌کند.
7. **گیت کیفیت سیگنال فاز ۵.۰ (`P5_EvaluateSignal`):**
   - اگر `OFF`: عبور مستقیم (`GateDecision=PASS_OFF`) بدون هیچ تغییری در رفتار معاملاتی.
   - اگر `REJECT_FILTER` یا `REJECT_INVALID`: ثبت ردیف در `Phase5_SignalGate.csv` (`ExecutionStatus=SKIPPED_BY_FILTER`, `SetupID=0`) و خروج پیش از `g_live_div_*` و `OpenReferenceTrade`.
8. اگر مجاز بود (`ALLOW` / `PASS_OFF` / `ALLOW_INVALID`): فراخوانی `OpenReferenceTrade` و ثبت نتیجه واقعی اجرا:
   - موفقیت: `ExecutionStatus=OPENED` و ثبت دقیق `SetupID` ایجادشده (`g_next_setup_id` قبل و بعد از `OpenReferenceTrade`).
   - خطای اجرایی بروکر/تستر: `ExecutionStatus=EXECUTION_FAILED`, `RejectReason=OPEN_REFERENCE_TRADE_FAILED`, `SetupID=0` (کاملاً جدا از رد فیلتر و مسدودیت همزمانی!).

### ۵.۲ شمای کامل ۲۱ ستون فایل `Phase5_SignalGate.csv` (مسیر: `FILE_COMMON\Files\`)
`SignalID`, `SignalTime`, `Direction`, `PivotKeys`, `RSI_M5_Shift1`, `RSI_M5_Shift6`, `RSI_M5_Slope5`, `GannDirection`, `GannAligned`, `GannCalcMode`, `ATR_M1`, `ReferencePrice`, `RiskScore`, `Threshold`, `GateDecision`, `RejectReason`, `FeatureValidity`, `FeatureAsOfTime`, `ConcurrencyStatus`, `ExecutionStatus`, `SetupID`.

---

## ۶. کنترل‌های مهندسی (هندل، حافظه، سرعت، Zero-Lookahead) و نتایج ۲۶ تست واحد

- **مدیریت هندل و حافظه:** هندل‌های `iRSI(M5,14)` و `iATR(M1,4)` فقط یک بار در `P5_Init()` ساخته شده و در `P5_Deinit()` (اولین خط `OnDeinit`) آزاد می‌شوند. آرایه‌های محلی `buf[]`, `rates[]`, `m1r[]` پس از هر سیگنال آزاد می‌شوند (صفر نشت حافظه).
- **سرعت اجرا (Lazy Signal-Only Evaluation):** هیچ محاسبه‌ای در `OnTick` یا هر کندل انجام نمی‌شود؛ گیت **فقط در لحظه صدور سیگنال واگرایی** فراخوانی می‌شود (~۷٬۰۰۰ بار در ۱۲ سال!). علاوه بر این، اگر `inp_p5_filter_mode=OFF` و `inp_p5_log_all_feats=false` باشد، هیچ هندلی ساخته نمی‌شود.
- **قفل ضدنگاه‌به‌آینده (Zero-Lookahead Guards):**
  - `RSI_M5`: شرط صریح `(iTime(M5, 1) + 300 - 1) <= asof_time` (فقط کندل‌های بسته `shift=1` و `shift=6`).
  - `ATR_M1`: شرط صریح `iTime(M1, 1) <= asof_time` (فقط کندل بسته `shift=1`) + قیمت مرجع زنده لحظه تصمیم (`SymbolInfoTick`).
  - `Gann M15`: در هر دو حالت شرط `rates[copied-1].time <= asof_time`؛ در `M1_REBUILD` فیلتر صریح `bar_open <= m1r[j].time <= asof_time`؛ در `M15_CLOSED` شرط `(rates[copied-1].time + 900 - 1) <= asof_time`.

### جدول نتایج ۲۶ تست واحد (`02_static_mql5_audit_and_unit_tests.py`)
| # | نام تست | وضعیت | جزئیات |
|---|---|---|---|
| 01 | `T01_BUY_fresh_flush_allow` | `PASS` | `S=-2.0` |
| 02 | `T02_SELL_same_bars_opposite_sign_reject` | `PASS` | `S=2.0` |
| 03 | `T03_SELL_fresh_rally_allow_at_30pct` | `PASS` | `S=-2.0` |
| 04 | `T_Boundary_B1_30_exact_allow` | `PASS` | `S=-1.3185000000 <= -1.3185000000` |
| 05 | `T_Boundary_B1_30_eps_reject` | `PASS` | `S=-1.3184999800 > -1.3185000000` |
| 06 | `T_Boundary_B1_50_exact_allow` | `PASS` | `S=-0.7597000000 <= -0.7597000000` |
| 07 | `T_Boundary_B1_50_eps_reject` | `PASS` | `S=-0.7596999800 > -0.7597000000` |
| 08 | `T_Boundary_B1_70_exact_allow` | `PASS` | `S=-0.2217000000 <= -0.2217000000` |
| 09 | `T_Boundary_B1_70_eps_reject` | `PASS` | `S=-0.2216999800 > -0.2217000000` |
| 10 | `T_Boundary_B1_80_exact_allow` | `PASS` | `S=0.1106000000 <= 0.1106000000` |
| 11 | `T_Boundary_B1_80_eps_reject` | `PASS` | `S=0.1106000200 > 0.1106000000` |
| 12 | `T10_B3_BUY_GannBull_aligned_allow` | `PASS` | `Z=-4.208399` |
| 13 | `T11_B3_BUY_GannBear_notaligned_reject` | `PASS` | `Z=-3.691674` |
| 14 | `T12_B3_SELL_GannBear_aligned_allow` | `PASS` | `Z=-4.208399` |
| 15 | `T13_B4_formula_exact` | `PASS` | `Z=-4.58665181` |
| 16 | `T14_B4_boundary_le_vs_gt` | `PASS` | `exact=ALLOW, eps=REJECT_FILTER` |
| 17 | `T15_Gann_insufficient_history_invalid_no_fallback` | `PASS` | `INVALID_GANN_INSUFFICIENT_HISTORY` |
| 18 | `T16_Gann_flat_no_valid_fan_invalid_no_fallback` | `PASS` | `INVALID_GANN_NO_VALID_FAN` |
| 19 | `T17_Gann_pure_uptrend_valid_bull` | `PASS` | `valid=True, bull=True` |
| 20 | `T18_Gann_pure_downtrend_valid_bear` | `PASS` | `valid=True, bull=False` |
| 21 | `T19_Invalid_RSI_NaN_fail_closed` | `PASS` | `INVALID_RSI` |
| 22 | `T20_Lookahead_guard_triggers_invalid` | `PASS` | `INVALID_RSI_LOOKAHEAD_GUARD` |
| 23 | `T21_Invalid_Gann_fail_open_policy` | `PASS` | `ALLOW_INVALID` |
| 24 | `T22_Unused_invalid_Gann_ATR_does_not_reject_RSI_M5` | `PASS` | `ALLOW` |
| 25 | `T23_B4_zero_refprice_fail_closed` | `PASS` | `INVALID_ATR_OR_REF_PRICE` |
| 26 | `T24_Mode_OFF_100pct_baseline_parity` | `PASS` | `PASS_OFF` |

---

## ۷. بنچمارک آفلاین ۱۰ فایل `.set` (مرجع تطبیق پس از اجرای MT5)

> **هشدار علمی مهم:** اعداد زیر از **پالایش ایستا (Static Pruning)** روی `6,341` ستاپ خط پایه استخراج شده‌اند. در اجرای واقعی Strategy Tester متاتریدر، رد شدن یک ستاپ پرریسک باعث **آزاد شدن زودتر ظرفیت همزمانی هم‌جهت (`ACTIVE_SAME_SIDE`)** می‌شود و ممکن است سیگنال بعدی که قبلاً مسدود بود اکنون باز شود. بنابراین مقادیر واقعی MT5 (به‌ویژه تعداد معاملات، PnL و DD) باید دقیقاً توسط ۱۰ اجرای Strategy Tester اندازه‌گیری و در فاز ۵.۱ تحلیل شوند. تنها **`T00_Baseline.set`** باید **۱۰۰٪ با خط پایه `FAM_Research_3_6B_fix2_PNG.mq5` برابر باشد (`6,341` ستاپ، `105` STOP، `1` BROKER_STOP_OUT، `-$10,001.37`)**.

| کد تست و فایل `.set` | Mode | Threshold | Gann Mode | ماندگاری کل (آفلاین `6,341`) | ماندگاری OOS `2018–2026` (`4,693`) | حذف STOP در OOS (از `82`) |
|---|---|---|---|---|---|---|
| `T00_Baseline.set` | `OFF (0)` | `-` | `M1_REBUILD` | `6,341 (100.0%)` | `4,693 (100.0%)` | `0 (0.0%)` |
| `T01_RSI_30.set` | `RSI_M5 (1)` | `-1.3185` | `M1_REBUILD` | `1,902 (30.0%)` | `1,383 (29.5%)` | `69 / 82 (84.1%)` |
| `T02_RSI_50.set` | `RSI_M5 (1)` | `-0.7597` | `M1_REBUILD` | `3,170 (50.0%)` | `2,335 (49.8%)` | `60 / 82 (73.2%)` |
| `T03_RSI_70.set` | `RSI_M5 (1)` | `-0.2217` | `M1_REBUILD` | `4,436 (70.0%)` | `3,308 (70.5%)` | `32 / 82 (39.0%)` |
| `T04_RSI_80.set` | `RSI_M5 (1)` | `+0.1106` | `M1_REBUILD` | `5,070 (80.0%)` | `3,764 (80.2%)` | `22 / 82 (26.8%)` |
| `T05_RSI_Gann_50.set` | `RSI_GANN_M15 (2)` | `-4.161084` | `M1_REBUILD` | `3,170 (50.0%)` | `2,320 (49.4%)` | `61 / 82 (74.4%)` |
| `T06_RSI_Gann_70.set` | `RSI_GANN_M15 (2)` | `-3.917483` | `M1_REBUILD` | `4,439 (70.0%)` | `3,288 (70.1%)` | `42 / 82 (51.2%)` |
| `T07_RSI_Gann_80.set` | `RSI_GANN_M15 (2)` | `-3.800858` | `M1_REBUILD` | `5,073 (80.0%)` | `3,757 (80.1%)` | `28 / 82 (34.1%)` |
| `T08_RSI_Gann_ATR_70.set` | `RSI_GANN_NORM_ATR (3)` | `-3.955958` | `M1_REBUILD` | `4,438 (70.0%)` | `3,288 (70.1%)` | `40 / 82 (48.8%)` |
| `T09_Gann_Parity_70.set` | `RSI_GANN_M15 (2)` | `-3.917483` | `M15_CLOSED` | آزمون هم‌ارزی `M15_CLOSED` در MT5 | مقایسه مستقیم با `T06` | اندازه‌گیری اختلاف واقعی ۱۲ساله |
