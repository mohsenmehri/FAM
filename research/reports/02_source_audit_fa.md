# گزارش ممیزی سورس — Stage 28 و Stage 31

## دامنه

سورس‌های MQL5 موجود در مخزن به‌صورت استاتیک بررسی شدند. هیچ تغییری در موتور اصلی واگرایی داده نشد. چون حکم نهایی NO-GO است، هیچ نسخه پژوهشی جدید MQ5 و هیچ فایل SET ساخته نشد.

## موارد بررسی‌شده

| مورد | نتیجه |
|---|---|
| Static Audit | انجام شد |
| Source Diff | قابل اجرا نیست؛ نسخه جدید ساخته نشد |
| Function-Level Hash | 1,237 تابع مرتبط هش شد |
| Input Parameter Comparison | 725 اعلان input ثبت شد |
| Causality Audit | روی داده ثبت‌شده انجام شد |
| Synthetic Tests | اجرا نشد؛ MetaEditor در دسترس نیست |
| Boundary Tests | اجرا نشد؛ نسخه جدید ساخته نشد |
| OFF-Mode Parity | تأیید نشد و ادعا نمی‌شود |
| Fail-Closed Behavior | تأیید نشد؛ نسخه جدید ساخته نشد |
| Runtime Performance | فقط مشاهده‌ای از PERF_AUDIT |

فایل‌ها:

- `research/tables/stage28_mql5_function_hashes.csv`
- `research/tables/stage28_input_parameter_comparison.csv`
- `research/tables/stage31_source_static_audit.csv`

## موتور واگرایی

موارد زیر در سورس و داده بررسی شدند:

- Pivot Detection
- Price/RSI Pivot Pairing
- Pivot Confirmation Delay
- Pivot Prominence
- Pivot Separation
- Pivot Strength
- Three-Pivot Geometry
- Line Clearance
- Segment Clearance
- Active End
- Minimum Gap
- Maximum Gap
- Price Slope
- RSI Slope
- Divergence Duration
- Candidate Selection
- Duplicate Suppression
- Multi-Scale Confirmation

یافته مهم: در `DivergenceCandidates.csv`، 496,891 ردیف دارای هویت تکراری سه‌پیوت هستند. بنابراین حذف تکراری و انتخاب کاندیدا باید با هویت دقیق زمان+جهت+سه پیوت انجام شود، نه فقط SignalID.

## Gann واقعی در سورس

داده Gann نشان می‌دهد پیاده‌سازی مورد استفاده:

- `AnchorMode=SMART TREND FIT`
- `Preset=TV FIB+GANN (0.25..0.75)`
- `DirectionMode=AUTO TREND`
- `WaveBars` سن انکر است، نه شمارش موج کلاسیک Gann

پس نباید نام اندیکاتور را معادل عملکرد کلاسیک Gann فرض کرد.

## خانواده‌های ردشده

Stage20 WITNESS شامل 442 شاهد نزدیک‌خانواده است:

| خانواده | تعداد |
|---|---:|
| SEG_PRICE | 107 |
| SEG_RSI | 100 |
| LINE_PRICE | 92 |
| GAP12 | 40 |
| LINE_RSI | 32 |
| GAP23 | 29 |
| ACTIVE_END | 28 |
| SPAN | 14 |

این شاهدها فقط بزرگی نزدیک‌بودن به آستانه را نشان می‌دهند و نتیجه معاملاتی ندارند. بنابراین پذیرش گسترده این خانواده‌ها اثبات نشده است.

## نتیجه ممیزی سورس

هیچ تغییر سورسی تأیید نشد. هر نسخه آینده باید:

1. Stage 24 را دست‌نخورده نگه دارد.
2. فیلتر را toggleable کند.
3. در حالت OFF دقیقاً معادل Stage 24 باشد.
4. همه پذیرش/ردها و علت رد را ثبت کند.
5. فقط از ویژگی‌های causal استفاده کند.
6. قبل از ادعای OFF-parity در MT5 واقعی اجرا شود.
