# Stage 13 — پیاده‌سازی فیلترهای تطبیقی نسل بعد در MT5

- **شاخه فعال:** `arena/53546dc1-fam`
- **مبنای سورس:** `FAM_Stage11_Adaptive_Recovery.mq5` (کامیت `edfb1e2dfe9ccc13b1231146110fd2990651b4da`)
- **سورس مشترک جدید:** `src/FAM_Stage13_Adaptive_Filter.mq5`

## ۱. اصلاحیه Stage 12.6.1 (ثبت صریح محدودیت‌های آماری)
در `10_stage12_6_validation.py`:
- `Nested Purged Walk-Forward` واقعی با انتخاب تودرتو انجام نشده و صرفاً گزارش سالانه ۲۰۱۸–۲۰۲۶ تولید شده است.
- `Block Bootstrap` فقط با بلوک ۶ماهه اجرا شده است (نه ۳/۶/۱۲ماهه).
- `CSCV/PBO` و `White Max-T` اجرا نشده‌اند.
- انتخاب نهایی سه فیلتر به شکل دستی (`final_picks`) بوده است.
- تاریخچه ۲۰۱۴ تا اوت ۲۰۲۶ Holdout مستقل واقعی نیست؛ بنابراین این سه فیلتر به‌عنوان **فرضیه‌های پژوهشی منجمد برای بک‌تست واقعی MT5** وارد Stage 13 شده‌اند.

## ۲. هفت فایل SET و Tester INI تولیدشده

| Run Tag | Filter Mode | مبنای Stage 11 | قانون |
|---|---:|---|---|
| `S13_R0_CONTROL` | 1 | `S11_R0_CONTROL` | کنترل مرجع R0 |
| `S13_B9_REFERENCE` | 21 | `S11_B9` | مرجع B9 |
| `S13_B2_REFERENCE` | 19 | `S11_B2` | مرجع B2 |
| `S13_D8_REFERENCE` | 23 | `S11_D8` | مرجع D8 |
| **`S13_CON_B9_EMAGANN`** | **24** | `S11_B9` | `B9 OR (D8 AND SoftBand AND EMAs_Ag24>=21 AND Gann_HTF4>=1)` |
| **`S13_BAL_B2_BOTH`** | **25** | `S11_B2` | `B2 OR (D8 AND SoftBand AND (Gann_HTF4>=2 OR (EMAs_Ag24>=21 AND Gann_HTF4>=1)))` |
| **`S13_REC_D8_NO_BADSOFT`** | **26** | `S11_D8` | `D8 AND NOT (SoftBand AND EMAs_Ag24<=20 AND Gann_HTF4==0)` |

- در هر سه فیلتر جدید، شرط‌های `B9`, `B2`, `D8` مستقیماً با فراخوانی تابع اصلی `P5_EvaluateStage11Mode(...)` اجرا می‌شوند.
- تمامی مقادیر `SoftBand` از `ev.rsi_slope5` جهت‌دار استفاده می‌کنند (`-1.3185 < rsi_slope5 <= -0.80`) بدون وارونه‌سازی مجدد برای `SELL`.
- در شرط `NOT` فیلتر `S13_REC_D8_NO_BADSOFT` سیاست **Fail-Closed** اعمال شده است: اگر `s7_emas_valid` یا `s7_gann_htf4_valid` نامعتبر باشد، `bad_soft = true` شده و معامله رد می‌شود.

## ۳. بررسی تک‌تعریفی توابع رویداد MQL5
- `OnInit()`: خط `49841` (یکتا ✅)
- `OnDeinit(const int reason)`: خط `50456` (یکتا ✅)
- `OnTick()`: خط `51950` (یکتا ✅)
