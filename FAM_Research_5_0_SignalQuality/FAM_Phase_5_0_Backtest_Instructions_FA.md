# دستورالعمل گام‌به‌گام کامپایل و اجرای ۱۰ بک‌تست فاز ۵.۰ در MetaTrader 5
**اکسپرت:** `FAM_Research_5_0_SignalQuality.mq5`  
**شاخه GitHub برای دانلود فایل‌ها:** `arena/a9d26105-fam` (پوشه `FAM_Research_5_0_SignalQuality/`)  

---

## گام ۱: دانلود دقیق فایل‌ها از شاخه `arena/a9d26105-fam` و جایگذاری در MT5

فایل‌های زیر را دقیقاً از پوشه `FAM_Research_5_0_SignalQuality/` در شاخه `arena/a9d26105-fam` دانلود کنید:

1. **فایل اکسپرت (۱ فایل):**
   - `FAM_Research_5_0_SignalQuality/FAM_Research_5_0_SignalQuality.mq5`
   - مسیر قرارگیری در MT5 (`File -> Open Data Folder`):
     ```text
     MQL5\Experts\FAM_Research_5_0_SignalQuality.mq5
     ```
2. **فایل‌های تنظیمات Strategy Tester (۱۰ فایل `.set`):**
   - کل فایل‌های پوشه `FAM_Research_5_0_SignalQuality/sets/`:
     - `T00_Baseline.set`
     - `T01_RSI_30.set`
     - `T02_RSI_50.set`
     - `T03_RSI_70.set`
     - `T04_RSI_80.set`
     - `T05_RSI_Gann_50.set`
     - `T06_RSI_Gann_70.set`
     - `T07_RSI_Gann_80.set`
     - `T08_RSI_Gann_ATR_70.set`
     - `T09_Gann_Parity_70.set`
   - مسیر قرارگیری در MT5:
     ```text
     MQL5\Profiles\Tester\
     ```
3. *(اختیاری — جهت بررسی اصالت فایل‌ها)* فایل `FAM_Phase_5_0_SHA256_Manifest.csv` را با دستور PowerShell `Get-FileHash -Algorithm SHA256` تطبیق دهید.

---

## گام ۲: کامپایل در MetaEditor (حالت Release، نه Debug!)

1. فایل `MQL5\Experts\FAM_Research_5_0_SignalQuality.mq5` را در **MetaEditor** باز کنید.
2. کلید **`F7` (Compile)** را بزنید (**از `F5` یا Debug استفاده نکنید** تا نسخه Release سریع ساخته شود).
3. تایید کنید که در تب `Errors`:
   - **`0 error(s)`** نمایش داده شود.
   - فایل `MQL5\Experts\FAM_Research_5_0_SignalQuality.ex5` ساخته شده باشد.

---

## گام ۳: تنظیمات ثابت Strategy Tester (دقیقاً مطابق Baseline در `20261223.log`)

در تمام ۱۰ اجرا (`T00` تا `T09`) تنظیمات تب **Settings** در Strategy Tester را **دقیقاً** مطابق جدول زیر قفل کنید و هرگز تغییر ندهید:

| پارامتر Strategy Tester | مقدار دقیق الزامی |
|---|---|
| **Expert** | `FAM_Research_5_0_SignalQuality.ex5` |
| **Broker / Server** | `LiteFinance-MT5-Demo` (**حساب Hedging**) |
| **Symbol** | `XAUUSD` |
| **Timeframe (Period)** | `M1` |
| **Date Range** | `Custom period`: از **`2014.01.01`** تا **`2026.08.21`** *(دقیقاً بازه مرجع Baseline)* |
| **Forward** | `No` |
| **Delays** | `Zero latency, ideal execution` *(مطابق اجرای خط پایه)* |
| **Modeling** | **`Every tick based on real ticks`** |
| **Deposit** | **`10000` USD** |
| **Leverage** | **`1:100`** |
| **Optimization** | `Disabled` |
| **Visual mode** | **خاموش (تیک نخورده)** |

---

## گام ۴: گیت اجباری صفر — راستی‌آزمایی هم‌ارزی ۱۰۰٪ خط پایه (`T00_Baseline.set`)

**پیش از اجرای `T01` تا `T09`، حتماً ابتدا فقط `T00_Baseline.set` را اجرا و کنترل کنید:**

1. در تب **Inputs** روی صفحه کلیک راست -> `Load` -> فایل `T00_Baseline.set` را بارگذاری کنید.
2. مطمئن شوید `inp_p5_filter_mode = P5_MODE_OFF (0)` و `inp_p5_log_gate_csv = true` است.
3. تست را اجرا کنید (`Start`).
4. **چک‌لیست قبولی `T00` (باید ۱۰۰٪ مطابق `FAM_Research_3_6B_fix2_PNG.mq5` باشد):**
   - تعداد کل ستاپ‌های اجراشده: **`6,341`** (تعداد TP: **`6,235`**، تعداد `$300` STOP: **`105`**، `BROKER_STOP_OUT`: **`1`**).
   - سود/زیان خالص (Total Net Profit): **`-$10,001.37`** (یا هم‌ارزی کامل با آخرین اجرای `3_6B_fix2_PNG` روی همین دیتای تیک).
   - در تب `Journal`: وجود خط `PHASE5_GATE_INIT|Mode=OFF` و در انتها `PHASE5_GATE_END|Mode=OFF|Rows=...|Allowed=6341|Rejected=0|Invalid=0`.
   - وجود فایل `Phase5_SignalGate.csv` در پوشه مشترک (`Common\Files`):
     ```text
     %APPDATA%\MetaQuotes\Terminal\Common\Files\Phase5_SignalGate.csv
     ```
5. **اگر و فقط اگر `T00` با Baseline هم‌ارز `100%` بود، به گام ۵ بروید.**

---

## گام ۵: اجرای ترتیبی `T00` تا `T09` و آرشیو اجباری خروجی پس از **هر** اجرا

> ### ⚠️ هشدار بسیار مهم (جلوگیری از رونویسی فایل‌ها!)
> فایل `Phase5_SignalGate.csv` (در پوشه `%APPDATA%\MetaQuotes\Terminal\Common\Files\`) در شروع هر اجرای جدید **رونویسی (Overwrite)** می‌شود!  
> **بلافاصله پس از پایان هر یک از ۱۰ اجرا (`T00` تا `T09`)** یک پوشه با نام همان تست (مثلاً `T00_Baseline/`، `T01_RSI_30/`، ...، `T09_Gann_Parity_70/`) بسازید و فایل‌های زیر را به آن منتقل / کپی کنید:
> 1. فایل `Phase5_SignalGate.csv` -> تغییر نام به `Txx_Phase5_SignalGate.csv`
> 2. گزارش کامل Strategy Tester (راست‌کلیک در تب `Backtest` -> `Report -> Open XML (MS Office Excel)` و `HTML`) -> نام‌گذاری `Txx_Report.html` و `Txx_Report.xml`
> 3. فایل لاگ `Journal` آن اجرا (راست‌کلیک در تب `Journal` -> `Open` -> کپی آخرین فایل `.log` روز جاری) -> نام‌گذاری `Txx_Tester.log`
> 4. فایل‌های تحقیقاتی جدید ساخته‌شده در `Common\Files\` (`RX_*_Features.csv`, `FAM_R33_*.csv`) -> انتقال به پوشه همان `Txx` (تا برای اجرای بعدی پوشه تمیز باشد).

### جدول ترتیب اجرای ۱۰ تست
| ترتیب | فایل `.set` | مدل و آستانه | حالت Gann M15 | هدف علمی تست |
|---|---|---|---|---|
| 1 | `T00_Baseline.set` | `OFF` | `M1_REBUILD` | تایید هم‌ارزی ۱۰۰٪ خط پایه (`Gate 0`) |
| 2 | `T01_RSI_30.set` | `B1: RSI_M5 <= -1.3185` | `M1_REBUILD` | حفظ ~۳۰٪ ستاپ‌ها (حداکثر حذف STOP) |
| 3 | `T02_RSI_50.set` | `B1: RSI_M5 <= -0.7597` | `M1_REBUILD` | حفظ ~۵۰٪ ستاپ‌ها |
| 4 | `T03_RSI_70.set` | `B1: RSI_M5 <= -0.2217` | `M1_REBUILD` | حفظ ~۷۰٪ ستاپ‌ها |
| 5 | `T04_RSI_80.set` | `B1: RSI_M5 <= +0.1106` | `M1_REBUILD` | حفظ ~۸۰٪ ستاپ‌ها |
| 6 | `T05_RSI_Gann_50.set` | `B3: Z <= -4.161084` | `M1_REBUILD` | ترکیب RSI + Gann در ۵۰٪ |
| 7 | `T06_RSI_Gann_70.set` | `B3: Z <= -3.917483` | `M1_REBUILD` | ترکیب RSI + Gann در ۷۰٪ (مرجع اصلی) |
| 8 | `T07_RSI_Gann_80.set` | `B3: Z <= -3.800858` | `M1_REBUILD` | ترکیب RSI + Gann در ۸۰٪ |
| 9 | `T08_RSI_Gann_ATR_70.set` | `B4: Z <= -3.955958` | `M1_REBUILD` | تست `CONDITIONAL GO` (افزودن NormATR) |
| 10 | `T09_Gann_Parity_70.set` | `B3: Z <= -3.917483` | **`M15_CLOSED`** | مقایسه مستقیم اثر `M15_CLOSED` در برابر `T06` |

---

## گام ۶: بسته‌بندی و ارسال نتایج برای تحلیل فاز ۵.۱

پس از اتمام هر ۱۰ اجرا، ۱۰ پوشه (`T00_Baseline` تا `T09_Gann_Parity_70`) شامل:
- `Txx_Report.html` / `Txx_Report.xml`
- `Txx_Phase5_SignalGate.csv`
- `Txx_Tester.log`
- فایل‌های `RX_*` و `FAM_R33_*` مربوطه

را در یک فایل فشرده (`FAM_Phase5_0_MT5_Results.zip`) قرار داده و برای تحلیل نهایی هم‌ارزی واقعی، اثر همزمانی پویا (Dynamic Concurrency)، تفکیک Dev/OOS و تصمیم نهایی Go/No-Go ارسال کنید.
