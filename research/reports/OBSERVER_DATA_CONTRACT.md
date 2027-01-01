# Observer Data Contract — طراحی و قرارداد داده

## وضعیت

**DESIGN ONLY — BLOCKED FOR IMPLEMENTATION.**

پیاده‌سازی Observer نیازمند سورس مرجع Stage 24 است که در دسترس نیست. این سند قرارداد داده و طرح را تعریف می‌کند؛ هیچ کد MQL5 ساخته و هیچ ادعای کامپایل یا OFF-parity مطرح نمی‌شود.

## هدف

ثبت دقیق داده‌های لازم برای تحلیل «مسیر بین پله‌ها» و «اعتبار واگرایی بعد از ورود»، بدون هیچ تغییری در تصمیم معاملاتی.

## اصول غیرقابل نقض

1. Observer **هیچ** تصمیمی را تغییر نمی‌دهد: بدون تغییر ورود، لات، تعداد پله، فاصله پله، TP، خروج، یا ترتیب سفارش‌ها.
2. فقط در بازه فعال بودن ستاپ ثبت می‌کند.
3. فقط از کندل بسته‌شده استفاده می‌کند.
4. در حالت OFF، خروجی صفر و رفتار عیناً برابر Stage 24 است.
5. هیچ وابستگی به داده آینده ندارد.
6. ثبت تکراری در هر تیک ممنوع است؛ هر رکورد باید به یک کلید یکتا گره بخورد.

## کلید یکتا و جلوگیری از تکرار

| سطح | کلید یکتا | قاعده |
|---|---|---|
| Snapshot | `(RunID, SetupID, M1BarEpoch)` | حداکثر یک رکورد در هر کندل بسته M1 برای هر ستاپ |
| TF Snapshot | `(RunID, SetupID, M1BarEpoch, Timeframe)` | حداکثر یک رکورد |
| Signal Candidate | `(RunID, SignalTime, Direction, P1Time, P2Time, P3Time, PivotScale)` | هویت دقیق سه‌پیوت + مقیاس |
| Decision | `(RunID, CandidateKey, DecisionSeq)` | هر تصمیم یک رکورد |
| Step Event | `(RunID, SetupID, StepNumber)` | یک رکورد در هر پله |
| Trade Path | `(RunID, SetupID)` | یک رکورد خلاصه در پایان ستاپ |

## فایل‌ها و شِماها

### 1) `OBS_SNAPSHOT.csv`

یک رکورد در هر کندل بسته M1 برای هر ستاپ فعال.

| ستون | نوع | توضیح |
|---|---|---|
| RunID | string | شناسه ران |
| SetupID | int | شناسه ستاپ |
| M1BarEpoch | long | زمان باز شدن کندل بسته M1 |
| RecordedAt | long | زمان ثبت |
| Side | enum | BUY / SELL |
| CoreStep | int | پله فعلی |
| MaxStep | int | بیشترین پله رسیده |
| Bid, Ask | double | قیمت لحظه ثبت |
| Equity, Balance | double | وضعیت حساب |
| Margin, FreeMargin, MarginLevelPct | double | وضعیت مارجین |
| AccountFloat | double | سود/زیان شناور سبد |
| ResearchHeadroom | double | فاصله تا استاپ تحقیقاتی |
| BasketVolume | double | حجم سبد |
| NextStepPrice | double | قیمت سفارش پله بعد |
| DistanceToNextStepATR | double | فاصله تا پله بعد نرمال‌شده با ATR |
| MAE_USD, MFE_USD | double | زیان/سود حداکثری تا این لحظه |
| MAE_Price, MFE_Price | double | نسخه قیمتی |
| TimeInLossSec, TimeInProfitSec | long | مدت حضور در زیان/سود |

### 2) `OBS_TF.csv`

یک رکورد در هر کندل M1 بسته × هر تایم‌فریم.

| ستون | نوع | توضیح |
|---|---|---|
| RunID, SetupID, M1BarEpoch | | کلید |
| Timeframe | enum | M1, M5, M15, M30, H1, H4 |
| BarTime | long | زمان کندل بسته استفاده‌شده |
| RSI | double | RSI(14) |
| RSISlope5, RSIAccel | double | شیب و شتاب RSI |
| ADX, ADXSlope5, ADXAccel | double | ADX و مشتقات |
| DIPlus, DIMinus, DIGap | double | جهت‌دار |
| EMA20, EMA50, EMA100, EMA200 | double | |
| EMA200DistATR, EMACompressionATR | double | نرمال‌شده با ATR |
| ATR | double | |
| BBWidthATR, BBPosition | double | |
| CCI, MACDHist, StochK, StochD | double | |
| GannDirection, GannAligned, GannWaveBars | mixed | طبق پیاده‌سازی واقعی SMART TREND FIT |
| Valid | bool | warmup / داده ناکافی |

### 3) `OBS_CANDIDATE.csv`

یک رکورد برای **هر** کاندیدای واگرایی که موتور بررسی می‌کند، شامل ردشده‌ها.

| ستون | نوع | توضیح |
|---|---|---|
| RunID | string | |
| CandidateKey | string | `SignalTime\|Side\|P1\|P2\|P3\|Scale` |
| PivotScale | enum | MAJOR, MID_MAJOR, MINOR, SUPER_MINOR |
| P1Time, P2Time, P3Time | long | |
| P1Price, P2Price, P3Price | double | |
| P1RSI, P2RSI, P3RSI | double | |
| RSILag1, RSILag2, RSILag3 | int | تأخیر جفت‌سازی |
| Gap12, Gap23, Span | int | |
| PriceToleranceATR, RSITolerance | double | مقادیر مؤثر |
| PromP1ATR14, PromP2ATR14, PromP3ATR14 | double | برجستگی |
| LineClearPass, SegmentClearPass | bool | |
| ActiveEndBarrier | int | مقدار `active_end` در لحظه بررسی |
| Stage24FilterVerdict | enum | ACCEPT / REJECT_FILTER / REJECT_GEOMETRY / REJECT_CONCURRENCY |
| Stage24RejectReason | string | دلیل دقیق |
| WouldBlockIfSlotFree | bool | اثر ظرفیت |

### 4) `OBS_DECISION.csv`

| ستون | نوع | توضیح |
|---|---|---|
| RunID, CandidateKey, DecisionSeq | | کلید |
| DecisionTime | long | |
| Decision | enum | ENTER / SKIP |
| Reason | string | دلیل ساختاری |
| ActiveSetupIDs | string | ستاپ‌های باز و جهت آن‌ها |
| CapacityBlocked | bool | |
| WarmupInvalid | bool | |

### 5) `OBS_STEP.csv`

| ستون | نوع | توضیح |
|---|---|---|
| RunID, SetupID, StepNumber | | کلید |
| FillTime, FillPrice | | |
| BarsSinceEntry, MinutesSinceEntry | int | |
| AdversePriceMove, AdverseVelocity, AdverseAccel | double | سرعت و شتاب مخالف |
| MAE_USD_atFill, MFE_USD_atFill | double | |
| SpreadAtFill, SpreadMaxInSegment | double | |
| ATRAtFill | double | |
| FailedReversals | int | |
| StructureBreakFlag | bool | |
| DivergenceStillValid | bool | اعتبار P1/P2/P3 در لحظه پله |
| NewDivergenceSameDir | bool | |
| NewDivergenceOpposite | bool | |

### 6) `OBS_TRADE.csv`

یک رکورد در پایان هر ستاپ.

| ستون | نوع |
|---|---|
| RunID, SetupID, Side, OpenTime, CloseTime | |
| MaxStepAtClose, FinalEvent | |
| FinalProfit, MFEMoney, MAEMoney, MaxDDMoney | |
| TimeInLossSec, TimeInProfitSec | |
| HitResearchStop, ResearchStopTime | |
| MinMarginLevelPct, MinFreeMargin, MaxMarginUsed | |
| CloseReason | |

### 7) `OBS_RUN_SUMMARY.csv`

شمارش Attempted / Written / Failed به تفکیک فایل، نسخه شِما، و پرچم‌های warmup.

## قواعد محاسبه

1. همه ویژگی‌ها با `shift=1` روی کندل بسته محاسبه می‌شوند.
2. `M1BarEpoch` هرگز جلوتر از `RecordedAt` نیست.
3. `AccountFloat` و `MAE/MFE` تجمعی از لحظه ورود هستند.
4. `DistanceToNextStepATR` فقط اگر سفارش پله بعد ثبت شده باشد مقدار دارد.
5. رکوردی که `Valid=false` است در تحلیل کنار گذاشته می‌شود، نه صفر.

## بودجه حجم و کارایی

| فایل | نرخ | تخمین برای ۲٬۰۰۰ ستاپ |
|---|---|---|
| OBS_SNAPSHOT | ۱ ردیف / دقیقه / ستاپ | ~۳۰۰٬۰۰۰ ردیف |
| OBS_TF | ۶ ردیف / دقیقه / ستاپ | ~۱٬۸۰۰٬۰۰۰ ردیف |
| OBS_CANDIDATE | فقط کاندیداهای واقعی | ~۱۰٬۰۰۰ ردیف |
| OBS_STEP | ۱ ردیف / پله | ~۴٬۰۰۰ ردیف |
| OBS_TRADE | ۱ ردیف / ستاپ | ~۲٬۰۰۰ ردیف |

برای مقایسه: ران Stage15 با تنظیمات مشابه ۱٬۶۶۸٬۰۶۰ ردیف TF و ۲۷۸٬۰۱۰ ردیف SNAP تولید کرد و `PERF_AUDIT` میانگین ۰.۵۱۲ میکروثانیه برای OnTick و ۸.۶۷۱ میکروثانیه برای ProcessNewBar را ثبت کرد. بنابراین سربار اصلی، I/O فایل است، نه محاسبه.

## معیارهای پذیرش Observer

1. حالت OFF: صفر ردیف خروجی و رفتار معاملاتی یکسان با Stage 24 در MT5 واقعی.
2. حالت ON: تعداد معاملات، پله‌ها، TP و خروج **دقیقاً** برابر حالت OFF.
3. هر رکورد کلید یکتا داشته باشد؛ صفر تکرار.
4. صفر خطای CRC در خروجی.
5. هیچ تصمیمی به وجود Observer وابسته نباشد (fail-closed: اگر Observer خطا داد، معامله ادامه یابد).

## چیزهایی که Observer حل می‌کند

- ردیابی ۲۸.۸٪ سیگنال‌های اجراشده که در `DivergenceCandidates.csv` نیستند.
- ثبت دلیل دقیق رد هر کاندیدا در لحظه تصمیم.
- ثبت `active_end` و اثر سرکوب هم‌پوشانی.
- ثبت پوشش واقعی M1 به‌جای استنتاج از فاصله‌ها.
