# گزارش تغییرات و راهنمای اجرای اکسپرت `FAM_Research_4_0.mq5`

**تاریخ انتشار:** ۲۰۲۶-۱۲-۱۵  
**فایل پایه (Base Source):** `main:FAM_Research_3_6B_fix2_PNG.mq5`  
- تعداد خطوط پایه: `60,980` خط (`2,635,212` بایت)  
- `SHA-256` فایل پایه: `db718e29807f1ad097050cdf6414dfe254c5e62b46a6aa253df5a9bffb73a2ff`  

**فایل خروجی جدید:** `FAM_Research_4_0/FAM_Research_4_0.mq5`  
- تعداد خطوط جدید: `61,716` خط (`+736` خط خالص، `2,665,310` بایت)  
- `SHA-256` فایل جدید: `5dbf76b3e25ff3d9371c2286fed6add184bcb7fd60287a4cb64029eca3aa0f96`  
- **محدودیت محیط اجرا:** اختصاصی **MT5 Strategy Tester** (اجرا روی حساب واقعی/دمو در `OnInit` با `INIT_PARAMETERS_INCORRECT` مسدود است).

---

## ۱. خلاصه مهندسی تغییرات (تنها ۵ نقطه جراحی دقیق)

در کل `60,980` خط و `1,147` تابع فایل پایه `FAM_Research_3_6B_fix2_PNG.mq5`، **دقیقاً ۱۰ هانک (Diff Hunk)** در **۵ ناحیه مشخص** اعمال شده است و **۱٬۱۴۴ تابع از ۱٬۱۴۷ تابع (۱۰۰٪ توابع مدیریت معامله، حجم، فاصله پله‌ها، تارگت‌ها، بریک‌ایون، خروج‌ها، استاپ ۳۰۰ دلاری و هسته تشخیص واگرایی) بدون تغییر حتی ۱ بایت** باقی مانده‌اند:

| ردیف | ناحیه تغییر در کد | خطوط جدید | شرح دقیق تغییر |
|---|---|---|---|
| ۱ | هدر `#property description` | `2–9` | به‌روزرسانی توضیحات به `FAM Research 4.0` و ثبت ثابت‌های مرجع `R40_BASE_VERSION` و `R40_BASE_SHA256` |
| ۲ | ورودی‌های کاربری (`input`) | `1297–1323` | افزودن `enum ENUM_R40_MODE` (`0..10`) و گروه `FAM Research 4.0 Entry Filter` با ۶ پارامتر ورودی (مقدار پیش‌فرض `inp_r40_mode = 0` یعنی Baseline) |
| ۳ | ماژول مستقل `R40` | `18048–18745` | افزودن ۱۲ تابع مستقل و بدون Look-Ahead (`R40Capture`، `R40InterpCDF21`، `R40ReadClosedClose`، `R40PassMode`، `R40RejectReason`، `R40Start`، `R40Log`، `R40End` و توابع کمکی فرمت‌دهی) به همراه جدول فریز شده ۲۱ نقطه‌ای `TRENDALIGN` (Agent 1) و ضرایب فریز شده IS `Logit` (Agent 2) |
| ۴ | قلاب ورودی `ReferenceHandleSignal` | `18746–18825` | فراخوانی `R40Capture` پس از `R33Capture`، ثبت تمام خروجی‌ها (پذیرفته‌شده و ردشده) در `R40Log` و اعمال دروازه ورود `if(!R40PassMode(r40, (int)inp_r40_mode)) return;` **دقیقاً قبل از** `OpenReferenceTrade` |
| ۵ | `OnInit` و `OnDeinit` | `47846–48488` | کنترل اجباری Strategy Tester، تایم‌فریم `M1`، تایم‌فریم‌های کمکی `5/15/30/60/240`، دوره‌های `RSI=14, ADX=14, CCI=14, ATR=4`، منع هم‌زمانی `inp_r33_mode != 0 && inp_r40_mode != 0` و فراخوانی `R40Start()` / `R40End()` |

---

## ۲. حفظ کامل تمام قابلیت‌های نسخه پایه `3_6B_fix2_PNG`

تمامی قابلیت‌ها و خروجی‌های نسخه پایه به شکل **۱۰۰٪ بدون تغییر** حفظ شده‌اند:
- حالت اجرای سریع بکتست (`inp_fast_backtest_mode = true`)
- تمام خروجی‌های پژوهشی قبلی (`FAM_R33`، `FAM_R34B`، `FAM_R35B`، `FAM_R35C`، `Limits_FAM_R35C`، `FAM_R35D`، `FAM_R36B_FIX2` و فایل‌های `RX_*`)
- عکس‌برداری خودکار استاپ‌ها (`StopScreenshots/` و `inp_tester_screenshot_enable`)
- هسته تشخیص واگرایی سه‌گانه (Triple Divergence) روی کندل بسته‌شده (`shift=1`)
- تمام منطق پله‌گذاری، حجم‌ها، تارگت پله ۱ و ۲ در خلاف `EMA200`، بریک‌ایون، خروج‌ها و استاپ حساب `$300`
- **تضمین رفتار پیش‌فرض:** در حالت `inp_r40_mode = 0` (پیش‌فرض)، تابع `R40PassMode(x, 0)` به شکل غیرشرطی `true` برمی‌گرداند و کوچک‌ترین تغییری در معاملات نسبت به `FAM_Research_3_6B_fix2_PNG.mq5` رخ نمی‌دهد؛ تنها فایل لاگ تشخیصی `FAM_R40_*.csv` اضافه می‌شود.

---

## ۳. معرفی ۱۱ مود فیلتر ورودی (`inp_r40_mode = 0..10`)

| مود | نام (`ENUM_R40_MODE`) | قانون دقیق فیلتر (Zero Look-Ahead، فقط کندل بسته‌شده `shift=1` و قیمت پیش از ارسال سفارش) | منبع پژوهشی و وضعیت تأیید |
|---|---|---|---|
| `0` | `R40_MODE_0_BASELINE` | بدون فیلتر (`return true`) — ۱۰۰٪ معادل `3_6B_fix2_PNG` | **تأییدشده (پایه مرجع)** |
| `1` | `R40_MODE_1_DBPS_4_20` | `4.0 <= D_bps <= 20.0` | **تأییدشده (Agent 2 — `F02_DBPS_BAND_4_20`)** |
| `2` | `R40_MODE_2_TRENDALIGN_1954` | `TRENDALIGN_Score >= 1.9540989462404001` (مجموع ۴ CDF تیکه‌خطی ۲۱ نقطه‌ای روی `D_bps`, `H1_DI_Aligned`, `sgn*M1_EMA200DistATR`, `M15_RSI_Dir`) | **تأییدشده (Agent 1 — `keep50`، جدول `trendalign_breakpoints.csv` و `locked_thresholds.csv`)** |
| `3` | `R40_MODE_3_TRENDALIGN_2449` | `TRENDALIGN_Score >= 2.4491516342203963` (همان امتیاز `TRENDALIGN` با آستانه `keep30`) | **تأییدشده (Agent 1 — `keep30`، جدول `trendalign_breakpoints.csv` و `locked_thresholds.csv`)** |
| `4` | `R40_MODE_4_LOGIT_F06` | `Logit_P(Step4+) <= 0.137032275577505` (مدل لجستیک ۶ ویژگی فریز شده روی IS 2014–2019، صدک `72%` IS) | **تأییدشده (Agent 2 — `F06_IS_LOGIT_TOP75`)** |
| `5` | `R40_MODE_5_LOGIT_F12` | `Logit_P(Step4+) <= 0.123138764183367` (مدل لجستیک فریز شده روی IS 2014–2019، صدک `52%` IS) | **تأییدشده (Agent 2 — `F12_IS_LOGIT_TOP55`)** |
| `6` | `R40_MODE_6_LOGIT_F17` | `Logit_P(Step4+) <= 0.110281142365802` (مدل لجستیک فریز شده روی IS 2014–2019، صدک `32%` IS) | **تأییدشده (Agent 2 — `F17_IS_LOGIT_TOP35`)** |
| `7` | `R40_MODE_7_HYBRID_F08` | `4.2 <= D_bps <= 20.0` **و** `Hybrid_BadFlags <= 3` (از ۵ پرچم خلاف روند MTF) | **تأییدشده (Agent 2 — `F08_HYBRID_58_SCALE_MTF`)** |
| `8` | `R40_MODE_8_HYBRID_F18` | `4.5 <= D_bps <= 20.0` **و** `Hybrid_BadFlags <= 1` (از ۵ پرچم خلاف روند MTF) | **تأییدشده (Agent 2 — `F18_HYBRID_35_STRICT`)** |
| `9` | `R40_MODE_9_PRE_H1_DI` | `H1_DI_Aligned >= inp_r40_m9_h1_di_min` (مقدار پیش‌فرض `+5.572852000000003`، قابل تنظیم) | **افشاگری شفاف:** ویژگی در Agent 1 (`06_walkforward_filters.py`) تأیید شده ولی آستانه عددی واحد در `locked_thresholds.csv` قفل نشده بود؛ مقدار پیش‌فرض دقیقاً نقطه `cdf=0.70` (`keep=30%`) از `trendalign_breakpoints.csv` است و برای تست حساسیت به صورت `input` باز گذاشته شده است. |
| `10` | `R40_MODE_10_RSI_M15_M30_DBPS_6_15` | `6.0 <= D_bps <= 15.0` **و** هم‌جهتی `RSI(14)` در هر دو تایم‌فریم `M15` و `M30` (`BUY: RSI15>50 & RSI30>50`، `SELL: RSI15<50 & RSI30<50`) | **افشاگری شفاف (آزمایشی/تأییدنشده):** این ترکیب در اسکریپت‌های Agent 1 یا Agent 2 وجود نداشته و به درخواست کاربر با پیروی از قرارداد جهت‌دار `R33Pass` (مودهای ۲ و ۳) و به صورت کاملاً قابل‌تنظیم (`inp_r40_m10_*`) اضافه شده است؛ نرخ حفظ آن بسیار پایین (`8.56%`) است و نیازمند بکتست واقعی Tier-1 در MT5 است. |

---

## ۴. ساختار فایل لاگ CSV جدید (`FAM_R40_*.csv`)

در هر اجرای بکتست (وقتی `inp_r40_log_csv = true` باشد)، یک فایل UTF-8 CSV در مسیر `Terminal\Common\Files\` با نام:
```
FAM_R40_<Symbol>_M<mode>_<YYYYMMDD_HHMMSS>_<microseconds>.csv
```
ذخیره می‌شود و **برای تک‌تک سیگنال‌ها (چه پذیرفته‌شده، چه ردشده توسط فیلتر R40 و چه مسدودشده توسط گیت‌های دیگر)**، ۶۸ ستون زیر را ثبت می‌کند:
- **مشخصات تصمیم:** `SignalBar`, `DecisionTime`, `Side`, `ActiveMode`, `ActiveModeName`, `ActiveFilterPassed`, `Outcome`, `RejectReason`, `TradeOpened`
- **قیمت پیش از سفارش و مقیاس D:** `PreOrderPrice`, `PreOrderPriceSource` (`TICK_ASK`/`TICK_BID`/`BAR_CLOSE_FALLBACK`), `RawD`, `D_bps`, `LogDbps`, `ValidD`
- **ویژگی‌های اندیکاتوری کندل بسته‌شده (`shift=1`):** `M1_Close`, `M1_EMA200`, `M1_ATR4`, `M1_EMA200DistATR`, `M1_EMA200Dist_Dir`, `M15_RSI`, `M15_RSI_Dir`, `M15_RSI_Signed`, `M30_RSI`, `M30_RSI_Dir`, `M30_CCI`, `M30_CCI_Signed`, `M15_Close`, `M15_BBUpper`, `M15_BBLower`, `M15_BBPos`, `M15_BBPos_Signed`, `H1_DIPlus`, `H1_DIMinus`, `H1_DI_Aligned`, `DI_AgainstCount`, `DI_ValidTFs`, `TrendAgainstCount`, `Trend_ValidTFs`
- **امتیاز تمام مدل‌ها (به‌طور هم‌زمان برای همه سیگنال‌ها):** `TA_CDF_Dbps`, `TA_CDF_H1DI`, `TA_CDF_M1EMA`, `TA_CDF_M15RSI`, `TRENDALIGN_Score`, `Logit_Eta`, `Logit_P_Step4Plus`, `Hybrid_BadFlags`, `Hybrid_FlagsMask`
- **نتیجه قبولی/رد هر ۱۱ مود روی همان سیگنال:** `PassM0` تا `PassM10`

---

## ۵. لیست ۱۱ فایل `.set` آماده برای MT5 Strategy Tester

هر ۱۱ فایل `.set` در پوشه `FAM_Research_4_0/sets/` شامل دقیقاً تمام **۲۲۰ پارامتر پایه** از لاگ `20261223.log` به همراه **۶ پارامتر جدید `R40`** (`226/226` تطابق کامل با سورس `.mq5`) هستند و در تمام آن‌ها `inp_r33_mode = 0`، `inp_account_stop_dollars = 300.0` و `inp_reference_base_lot = 0.01` تنظیم شده است:

1. `sets/FAM_Research_4_0_Mode00_Baseline.set`
2. `sets/FAM_Research_4_0_Mode01_Dbps_4_20.set`
3. `sets/FAM_Research_4_0_Mode02_TrendAlign_1954.set`
4. `sets/FAM_Research_4_0_Mode03_TrendAlign_2449.set`
5. `sets/FAM_Research_4_0_Mode04_Logit_F06.set`
6. `sets/FAM_Research_4_0_Mode05_Logit_F12.set`
7. `sets/FAM_Research_4_0_Mode06_Logit_F17.set`
8. `sets/FAM_Research_4_0_Mode07_Hybrid_F08.set`
9. `sets/FAM_Research_4_0_Mode08_Hybrid_F18.set`
10. `sets/FAM_Research_4_0_Mode09_PRE_H1_DI.set`
11. `sets/FAM_Research_4_0_Mode10_RSI_M15_M30_DBPS_6_15.set`

---

## ۶. افشاگری وضعیت کامپایل و چک‌لیست اجرای تست در MT5

> **افشاگری الزامی (وضعیت کامپایل):** در محیط لینوکس این سندباکس، برنامه **MetaEditor (`metaeditor64.exe` / `wine`) نصب نیست**؛ بنابراین کامپایل باینری به `.ex5` در این محیط قابل اجرا نبوده است. در عوض، فایل نهایی تحت **ممیزی استاتیک کامل MQL5** (تعادل ۱۰۰٪ آکولاد/پرانتز/کروشه در کل `61,716` خط، نبود رشته‌های چندخطی ناقص، نبود `ZeroMemory` روی struct رشته‌دار، نبود `FileWrite` با بیش از ۶۳ آرگومان، بررسی تمام نام‌های توابع و ورودی‌ها، حفظ UTF-8 BOM + LF، نبود هرگونه `shift=0` / Look-Ahead و اثبات رمزنگاری SHA-256 برای ۱٬۱۴۴ تابع دست‌نخورده) قرار گرفته و **تمام چک‌ها PASS** شده‌اند.

### راهنمای گام‌به‌گام کامپایل و تست مقایسه‌ای ۱۱ مود در MT5:
1. فایل `FAM_Research_4_0.mq5` را در پوشه `MQL5\Experts\` کپی کرده و در **MetaEditor** با `F7` کامپایل کنید (`0 errors`).
2. در **Strategy Tester** روی نماد `XAUUSD`، تایم‌فریم `M1`، بازه `2014.01.01` تا `2026.03.31`، مدل `Every tick based on real ticks` (یا مدل دقیق مطابق اجرای `20261223.log`) و حساب Hedging اجرا کنید.
3. ابتدا فایل `FAM_Research_4_0_Mode00_Baseline.set` را بارگذاری و اجرا کنید و در لاگ Journal بررسی کنید:
   - پیام `R40_START|mode=0|name=M0_BASELINE|file=FAM_R40_XAUUSD_M0_...csv` ثبت شده باشد.
   - تعداد ستاپ‌ها (`6,341`)، تعداد استاپ‌های ۳۰۰ دلاری (`105`) و سود/زیان خالص (`-$10,001.37`) دقیقاً مطابق بکتست `FAM_Research_3_6B_fix2_PNG` باشد.
4. سپس فایل‌های `Mode01` تا `Mode10` را یکی‌یکی اجرا کرده و گزارش واقعی **Tier-1 MT5 Strategy Tester** (شامل اثر هم‌پوشانی ظرفیت ستاپ‌ها) را با جدول Tier-2 مقایسه نمایید.
