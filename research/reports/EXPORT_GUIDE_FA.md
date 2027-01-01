# راهنمای استخراج دادهٔ تاریخی — گام‌به‌گام
## `FAM_Historical_Data_Exporter.mq5` نسخه ۱.۱.۰

**مسیر فایل در مخزن:** `research/mq5/FAM_Historical_Data_Exporter.mq5`
**بازبین مستقل:** `research/scripts/verify_historical_export.py`
**قرارداد داده:** `research/reports/EXPORTER_DATA_CONTRACT.md`
**ممیزی ایستا:** `research/reports/EXPORTER_STATIC_AUDIT.md`

> وضعیت کامپایل و اجرا: **NOT_TESTED**. در محیط پژوهشی نه MetaEditor هست و نه ترمینال
> MT5. این راهنما دستور کار است، نه گزارش اجرا.

---

## گام ۰ — پیش‌نیازهای الزامی (اگر رد شوند، خروجی ناقص می‌شود)

1. **تنظیم «Max bars in chart» روی Unlimited**
   `Tools → Options → Charts → Max bars in chart → Unlimited` سپس ترمینال را **ری‌استارت** کنید.
   دلیل: پیش‌فرض اغلب ۱۰۰٬۰۰۰ کندل است؛ ۱۲ سال M1 حدود ۶٬۲ میلیون کندل می‌شود. اگر این
   تنظیم را انجام ندهید، اسکریپت وضعیت `PARTIAL` می‌دهد و بازبین آن را **FAIL** اعلام می‌کند.
2. **دانلود کامل تاریخچهٔ M1**
   `Ctrl+U` → نماد `XAUUSD` → تب **Bars** → دکمه **Request** → بازهٔ `2014.01.01` تا الان.
   سپس همان‌جا تب **Ticks** را هم اگر می‌خواهید بررسی کنید (برای این اسکریپت لازم نیست).
3. **فضای دیسک:** برای ۶٫۲ میلیون کندل با ۲۶ ستون حدود **۶۰۰ مگابایت تا ۱ گیگابایت** آزاد.
4. **زمان:** ۵ تا ۲۰ دقیقه بسته به سرعت دیسک. حین اجرا ترمینال را نبندید و چارت را عوض نکنید.

## گام ۱ — نصب اسکریپت

1. در MetaEditor: `File → Open Data Folder` → پوشهٔ `MQL5\Scripts`.
2. پوشه‌ای به نام `FAM` بسازید و فایل `FAM_Historical_Data_Exporter.mq5` را داخل آن کپی کنید.
3. فایل را در MetaEditor باز کنید و **F7** (Compile) بزنید.
   انتظار: `0 errors`. اگر خطایی دیدید، **گزارش خطا را همان‌طور که هست بفرستید** — در این
   محیط کامپایل نشده است و اولین بازخورد واقعی از سیستم شما می‌آید.

## گام ۲ — اجرا

1. یک چارت `XAUUSD` با تایم‌فریم **M1** باز کنید (اسکریپت به تایم‌فریم چارت وابسته نیست،
   ولی M1 امن‌ترین است).
2. در پنل `Navigator` → `Scripts` → `FAM` → روی
   `FAM_Historical_Data_Exporter` دوبار کلیک کنید.
3. پنجرهٔ ورودی‌ها باز می‌شود. **مقادیر پیش‌فرض درست هستند** و نیازی به تغییر ندارند:

| ورودی | پیش‌فرض | توضیح |
|---|---|---|
| `InpSymbol` | خالی | خالی = نماد چارت |
| `InpFrom` | `2014.01.01 00:00` | شروع بازهٔ درخواستی |
| `InpTo` | `2026.08.21 23:59` | پایان بازهٔ درخواستی |
| `InpWarmupBars` | ۲۰٬۰۰۰ | کندل‌های قبل از `InpFrom` برای گرم‌کردن RSI/ATR |
| `InpChunkBars` | ۲۵٬۰۰۰ | اندازهٔ بلوک (کنترل RAM) |
| `InpRetryCount` | ۳ | تعداد تلاش مجدد در خطا |
| `InpRsiPeriod` | ۱۴ | باید برابر `inp_reference_rsi_period` موتور باشد |
| `InpAtrTolerancePeriod` | ۱۴ | `g_ref_atr14` در موتور ثابت ۱۴ است |
| `InpAtrStepPeriod` | ۱۴ | `inp_reference_atr_period` |
| `InpAtrResearchPeriod` | ۴ | `inp_atr_period` (ATR پژوهشی/DBPS) |
| `InpExportMetaquotes` | true | خروجی `iRSI`/`iATR` برای مقایسه |
| `InpOutDir` | `FAM_HIST_EXPORT` | پوشه داخل `MQL5\Files` |
| `InpReferenceBars` | ۴٬۱۳۱٬۵۵۹ | فقط برای مقایسهٔ تعداد، نه اثبات برابری |
| `InpProgressEveryN` | ۴ | هر چند بلوک یک خط پیشرفت چاپ شود |

4. `OK` بزنید. در تب **Experts** پیشرفت را ببینید:

```
FAM_EXPORT_START|symbol=XAUUSD|from=2014.01.01 00:00|to=2026.08.21 23:59|version=1.1.0|...
FAM_EXPORT_PROGRESS|block=4|pos=...|read=25000|rows=...|elapsed=3.2s|rows_per_s=...|eta=...s
...
FAM_EXPORT_STATUS|COMPLETE||rows=4131559
```

## گام ۳ — خروجی‌ها

در `MQL5\Files\FAM_HIST_EXPORT\`:

```
XAUUSD_SYMBOL.csv        مشخصات نماد + TERMINAL_MAXBARS + بازهٔ واقعی تاریخچه + روش اندیکاتورها
XAUUSD_M1_2014.csv …     کندل‌ها، یک فایل برای هر سال (۲۶ ستون)
XAUUSD_M1_YEARS.csv      تعداد رکورد و اولین/آخرین کندل هر سال
XAUUSD_M1_GAPS.csv       هر بازهٔ فاقد داده با نوع: WEEKEND / HOLIDAY_SUSPECTED / UNKNOWN_HOLE
XAUUSD_M1_PROGRESS.csv   پیشرفت اجرا
XAUUSD_M1_STATUS.csv     تنها مرجع وضعیت: COMPLETE / PARTIAL / FAILED
```

## گام ۴ — بازبینی اجباری (قبل از هر پژوهشی)

پوشهٔ `FAM_HIST_EXPORT` را روی رایانه‌ای که پایتون دارد کپی کنید و اجرا کنید:

```bash
python3 research/scripts/verify_historical_export.py \
        --dir "C:/.../FAM_HIST_EXPORT" --symbol XAUUSD --reference-bars 4131559
```

خروجی نمونه:

```
[PASS] schema_header              all yearly files carry the declared 26-column header
[PASS] atr14_engine_recomputation 0 mismatch(es), worst |delta| = ...
[PASS] rsi_engine_recomputation   0 mismatch(es), worst |delta| = ...
[WARN] reference_bar_count        exported=4131559 reference=4131559 delta=+0. Equal counts do NOT prove equal data...
[FAIL] completeness               TERMINAL_MAXBARS clipped the series
VERDICT: FAIL
```

**کد خروج:** `0` = PASS، `1` = PARTIAL، `2` = FAIL، `3` = فایل‌های لازم نیست.

تفسیر نتایج:

| یافته | معنا | کار |
|---|---|---|
| `duplicate_timestamps` = FAIL | دادهٔ تکراری در سری | دوباره استخراج کنید؛ اگر تکرار شد، مشکل سمت بروکر است |
| `rsi_engine_recomputation` = FAIL | ستون RSI از OHLC بازتولید نمی‌شود | فایل خراب/دستکاری‌شده است؛ استفاده نکنید |
| `completeness` = FAIL با پیام `TERMINAL_MAXBARS` | تاریخچه بریده شده | گام ۰ بند ۱ را انجام دهید و دوباره اجرا کنید |
| `completeness` = FAIL با پیام `history_clipped` | سرور بروکر قبل از ۲۰۱۴ داده ندارد | بازه را با `m1_series_firstdate` هم‌تراز کنید و این را در گزارش ثبت کنید |
| `reference_bar_count` = WARN | تعداد با ۴٬۱۳۱٬۵۵۹ برابر نیست | **اثبات نابرابری داده نیست**؛ باید مقایسهٔ کندل‌به‌کندل انجام شود |
| `warmup_rows_present` = WARN | `InpWarmupBars=0` بوده | RSI/ATR در ابتدای بازه همگرا نیست؛ با ۲۰٬۰۰۰ دوباره اجرا کنید |

## گام ۵ — چه چیزی را برای من بفرستید

1. `XAUUSD_M1_STATUS.csv`
2. `XAUUSD_SYMBOL.csv`
3. `XAUUSD_M1_YEARS.csv`
4. `XAUUSD_M1_GAPS.csv`
5. `XAUUSD_VERIFY_REPORT.csv` (خروجی بازبین)

فایل‌های کندل سالانه حجیم‌اند؛ لازم نیست همه را بفرستید، مگر برای بررسی خاصی که بخواهم.

---

## پرسش‌های متداول

**۱. چرا RSI خروجی با اندیکاتور RSI خود متاتریدر فرق دارد؟**
چون موتور Stage 24 از `iRSI` استفاده نمی‌کند. RSI خودش را با `ta.rma` می‌سازد
(بذر = میانگین ۱۴ نمونهٔ اول، سپس α=۱/۱۴). `iRSI` فقط برای کشیدن پنجرهٔ چارت استفاده شده است.
هر دو ستون در فایل هست: `rsi_engine` (مرجع) و `rsi_metaquotes` (مقایسه).

**۲. چرا `rsi_engine` در چند سطر اول خالی است؟**
چون زنجیرهٔ بازگشتی تا ۱۴ نمونهٔ اول مقدار ندارد و سطر اول اصلاً تغییر ندارد. این عیناً
رفتار موتور است، نه نقص فایل.

**۳. چرا این فایل «دادهٔ تستر» نیست؟**
تاریخچهٔ ترمینال از آرشیو M1 بروکر می‌آید و تستر از تیک‌های خودش OHLC می‌سازد؛ `spread` و
`tick_volume` هم قابل مقایسه نیستند. جزئیات در `EXPORTER_DATA_CONTRACT.md` §7.

**۴. اگر وسط اجرا قطع شد چه؟**
فایل `_M1_STATUS.csv` یا نوشته نمی‌شود یا `FAILED/PARTIAL` است. اجرای نیمه‌کاره هرگز
COMPLETE نیست؛ پوشه را پاک کنید و دوباره از ابتدا اجرا کنید.

**۵. آیا این اسکریپت می‌تواند معامله کند؟**
نه. اسکریپت است، نه اکسپرت: تنها هندلرش `OnStart()` است و هیچ `OrderSend`/`CTrade` در آن
وجود ندارد. «بدون سفارش» با ساختار کد تضمین شده، نه با یک پرچم.
