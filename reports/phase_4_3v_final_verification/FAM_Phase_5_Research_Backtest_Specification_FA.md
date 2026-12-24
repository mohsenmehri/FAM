# مشخصات دقیق فنی و پروتکل اجرای بک‌تست پژوهشی MT5 (FAM فاز ۵)

**تاریخ تهیه:** 2026-12-15  
**وضعیت حاکمیتی:** **صرفاً مشخصات پژوهشی برای اجرای بک‌تست واقعی MT5 — هیچ فایل `.mq5` هنوز تغییر داده نشده و هیچ تاییدی برای حساب لایو صادر نشده است.**  
**محدودیت تغییرناپذیر:** لات، حجم پله‌ها، فاصله پله‌ها (`ATRDistance = ATR(14)*2.5`)، سطوح TP، استاپ پژوهشی `$300` (`ACCOUNT_STOP`)، و منطق مدیریت خروج به هیچ عنوان تغییر نخواهند کرد. تنها لایه مجاز به آزمایش، یک **گیت فیلتر پیش از ورود (Pre-Entry Risk Gate)** در کنار Baseline `M0` است.

---

## ۱. احکام رسمی ورود مدل‌ها به بک‌تست واقعی فاز ۵

| مدل | ویژگی‌های پیش از ورود | حکم فاز ۴.۳-V | اولویت در فاز ۵ |
|---|---|---|---|
| **`B0` (`M0_Baseline`)** | بدون فیلتر (کنترل اجباری) | **`GO FOR RESEARCH BACKTEST`** | کنترل اجباری در تمام تست‌ها |
| **`B1` (`M1_RSI_M5`)** | `M5_Dir_RSISlope5` (تک‌متغیره، صفر وابستگی به کندل باز) | **`GO FOR RESEARCH BACKTEST`** | **اولویت ۱ (ساده‌ترین و پایدارترین ۵/۵ فولد)** |
| **`B3` (`M2_RSI_Plus_Gann`)** | `M5_Dir_RSISlope5` + `Gann_M15_FanDir_Aligned` (عمود `r=-0.023`) | **`GO FOR RESEARCH BACKTEST`** | **اولویت ۱ (بهترین عملکرد در حفظ ۷۰–۸۰٪ و کاهش پله ۴/۵)** |
| **`B4` (`M3_RSI_Gann_NormATR`)** | `B3` + `ln(100 * M1_ATR4 / EntryPrice)` (نرمال‌شده به قیمت طلا) | **`CONDITIONAL GO`** | بازوی حساسیت ثانویه (فقط پس از `B1`/`B3`؛ هرگز ATR اسمی دلاری نباشد) |
| **`B2` (`Gann_M15` تنها)** | `Gann_M15_FanDir_Aligned` | **`NO-GO`** | ردشده (باینری با افت ۸۳٪ فروش و `OOS AUC=0.527`) |
| **`B5` (`B3 + M1_EMA200`)** | `B3` + `M1_Dir_EMA200DistATR` | **`NO-GO`** | ردشده برای فیلتر استاپ (وزن نزدیک به صفر `+0.0064` و تضعیف `B3`) |

---

## ۲. فرمول‌های دقیق، ضرایب قفل‌شده و آستانه‌های قطعی (بدون بهینه‌سازی مجدد)

تمامی ضرایب زیر روی کل دیتای توسعه‌ای بسته (`2014–2026`, `N=6,340`, `105` استاپ) با رگرسیون لجستیک `L2 (C=1.0)` قفل شده‌اند. در فاز ۵ **هیچ بهینه‌سازی (Optimization) روی ضرایب انجام نمی‌شود**؛ صرفاً سطوح حفظ قفل‌شده (`50% / 70% / 80%`) آزموده می‌شوند.

### الف) مدل `B1_RSI_M5` (فرمول مستقیم بدون نیاز به لجستیک — تک‌متغیره یکنوا)
- **فرمول دقیق MQL5:**
  ```mql5
  // Strictly completed closed M5 bars: shift=1 and shift=6 (ZERO forming bar!)
  double rsi_m5_1 = GetIndicatorBuffer(h_rsi_m5, 1);  // iRSI(_Symbol, PERIOD_M5, 14, PRICE_CLOSE)
  double rsi_m5_6 = GetIndicatorBuffer(h_rsi_m5, 6);
  double raw_slope = (rsi_m5_1 - rsi_m5_6) / 5.0;     // Units: RSI points per closed M5 bar
  double dir_sign  = (is_bullish ? 1.0 : -1.0);
  double m5_dir_rsi_slope5 = dir_sign * raw_slope;
  ```
- **قانون ورود (Pass Gate):** سیگنال مجاز است اگر **`m5_dir_rsi_slope5 <= tau_B1`** باشد (مقادیر منفی‌تر = شتاب تازه خلاف جهت پیش از واگرایی = ریسک کمتر!).
- **آستانه‌های قفل‌شده برای جدول تست MT5:**
  - حالت تهاجمی (`Keep ~50%`): **`tau_B1 = -0.7597`** (یا امتیاز Log-Odds: `z_B1 = -3.898490 + 0.298675 * m5_dir_rsi_slope5 <= -4.125407`)
  - حالت متعادل (`Keep ~70%`): **`tau_B1 = -0.2217`** (`z_B1 <= -3.964694`)
  - حالت محافظه‌کار (`Keep ~80%`): **`tau_B1 = +0.1106`** (`z_B1 <= -3.865443`)

### ب) مدل `B3_RSI_Plus_Gann` (۲ عامل عمود — اولویت ۱ برای حفظ ۷۰٪ تا ۸۰٪)
- **فرمول دقیق `Gann_M15_FanDir_Aligned` (نسخه قفل‌شده بدون کندل باز `M15 shift=1` برای پایداری حداکثری — ۹۷.۸۳٪ تطابق با `M1_REBUILD` و ۱۰۰٪ بدون نوسان میان‌کندلی؛ با گزینه سوئیچ `inp_p5_gann_use_m1_rebuild` جهت راستی‌آزمایی انطباق دقیق!):**
  ```mql5
  // Pure 1200-bar M15 Macro Donchian Range Regime Classifier (L53726-54013 exact math)
  // Does NOT require computing SmartFit angles or fan rays!
  bool ComputePrimaryFanBullishM15(const bool use_m1_rebuild, const datetime asof_time)
  {
     const int lb = 1200;
     MqlRates r[];
     ArraySetAsSeries(r, false); // chronological: 0=oldest .. n-1=newest
     int start_shift = (use_m1_rebuild ? 0 : 1); // shift=1 strictly closed M15 bar (recommended default!)
     int n = CopyRates(_Symbol, PERIOD_M15, start_shift, lb + 1, r);
     if(n < 20) return true; // fallback neutral if insufficient history
     if(use_m1_rebuild)
     {
        // Rebuild r[n-1] strictly from closed M1 bars <= asof_time (exact L54094-54116 parity)
        // [Identical to GannResearchExportAtSignal M1_REBUILD loop]
     }
     int startIdx = MathMax(0, n - 1 - lb);
     // 1) Bullish anchor uB1 = last absolute Low in [startIdx .. n-1]
     int uB1 = startIdx; double uP1 = r[startIdx].low;
     for(int i = startIdx; i < n; i++) if(r[i].low <= uP1) { uP1 = r[i].low; uB1 = i; }
     int bPeak = uB1; double pPeak = uP1;
     if(uB1 < n - 1) {
        pPeak = r[uB1 + 1].high; bPeak = uB1 + 1;
        for(int i = uB1 + 1; i < n; i++) if(r[i].high >= pPeak) { pPeak = r[i].high; bPeak = i; }
     }
     bool uValid = ((bPeak - uB1) >= 5 && pPeak > uP1);

     // 2) Bearish anchor dB1 = last absolute High in [startIdx .. n-1]
     int dB1 = startIdx; double dP1 = r[startIdx].high;
     for(int i = startIdx; i < n; i++) if(r[i].high >= dP1) { dP1 = r[i].high; dB1 = i; }
     int bTrough = dB1; double pTrough = dP1;
     if(dB1 < n - 1) {
        pTrough = r[dB1 + 1].low; bTrough = dB1 + 1;
        for(int i = dB1 + 1; i < n; i++) if(r[i].low <= pTrough) { pTrough = r[i].low; bTrough = i; }
     }
     bool dValid = ((bTrough - dB1) >= 5 && pTrough < dP1);

     bool isAutoBull = true;
     double close_now = r[n - 1].close;
     if(uValid && dValid) {
        double midRange = 0.5 * (dP1 + uP1);
        if(uB1 > dB1) {
           double postLowHigh = uP1;
           for(int i = uB1; i < n; i++) if(r[i].high > postLowHigh) postLowHigh = r[i].high;
           isAutoBull = (((n - 1) - uB1) >= 15 && postLowHigh > uP1 + (dP1 - uP1) * 0.15);
        } else {
           isAutoBull = (close_now >= midRange);
        }
     } else if(dValid && !uValid) {
        isAutoBull = false;
     }
     return isAutoBull;
  }
  int gann_m15_aligned = ((is_bullish && isAutoBull) || (!is_bullish && !isAutoBull)) ? 1 : 0;
  ```
- **فرمول امتیاز ریسک قفل‌شده `B3`:**
  ```mql5
  double z_B3 = -3.691674 + 0.292184 * m5_dir_rsi_slope5 - 0.516725 * (double)gann_m15_aligned;
  // Pass Gate: allow entry iff z_B3 <= tau_B3
  ```
  - *(معادل جبری خوانا: `m5_dir_rsi_slope5 - 1.7685 * gann_m15_aligned <= tau_equiv` — یعنی هم‌راستایی گن M15 معادل ۱.۷۷ واحد امتیاز به شیب RSI M5 کمک می‌کند و از حذف افراطی معاملات SELL جلوگیری می‌کند.)*
- **آستانه‌های قفل‌شده `z_B3`:**
  - `Keep ~50%`: **`z_B3 <= -4.161084`**
  - `Keep ~70%` (**نقطه تعادل پیشنهادی اول**): **`z_B3 <= -3.917483`**
  - `Keep ~80%` (**نقطه تعادل پیشنهادی دوم**): **`z_B3 <= -3.800858`**

### ج) مدل `B4_RSI_Gann_NormATR` (`CONDITIONAL GO` — فقط بازوی حساسیت ثانویه!)
- **فرمول قفل‌شده (مطلقاً بدون ATR اسمی دلاری و بدون Balance/Equity!):**
  ```mql5
  double atr4_m1 = GetIndicatorBuffer(h_atr4_m1, 1); // iATR(_Symbol, PERIOD_M1, 4), shift=1
  double px_ref  = iClose(_Symbol, PERIOD_M1, 1);
  double log_atr_pct = MathLog(MathMax(1e-6, 100.0 * atr4_m1 / px_ref));
  double z_B4 = -2.101939 + 0.242476 * m5_dir_rsi_slope5 - 0.500525 * (double)gann_m15_aligned + 0.472152 * log_atr_pct;
  ```
- **آستانه‌های قفل‌شده `z_B4`:** `Keep ~50%: <= -4.214664` | `Keep ~70%: <= -3.955958` | `Keep ~80%: <= -3.790664`.

---

## ۳. تنظیمات الزامی و ماتریس اجرای بک‌تست واقعی MT5 (فاز ۵)

1. **شرایط ثابت محیطی MT5:** نماد `XAUUSD M1`، مدل `Every tick based on real ticks`، همان بروکر/اسپرد و همان سرمایه اولیه `$10,000` و استاپ پژوهشی `$300` (با ثبت جداگانه هر `BROKER_STOP_OUT`).
2. **اجبار بازتولید دقیق قفل هم‌جهت (`SAME_DIRECTION_SETUP_ACTIVE`):** گیت فیلتر باید **پیش از ثبت معامله** در `ReferenceHandleSignal` قرار گیرد تا اثر واقعی آزادشدن ظرفیت برای سیگنال بعدی (`894` سیگنال مسدودشده تاریخی) در بک‌تست واقعی MT5 اندازه‌گیری شود.
3. **ماتریس ۶-اجرایی حداقلی (بدون بهینه‌سازی پارامتر):**
   - `Run 0`: `M0_Baseline` (بازتولید کامل Baseline فعلی به عنوان کنترل)
   - `Run 1`: `B1_RSI_M5` @ `Keep 50%` (`tau = -0.7597`)
   - `Run 2`: `B1_RSI_M5` @ `Keep 70%` (`tau = -0.2217`)
   - `Run 3`: `B3_RSI_Plus_Gann` (`M15 shift=1`) @ `Keep 70%` (`z <= -3.917483`)
   - `Run 4`: `B3_RSI_Plus_Gann` (`M15 shift=1`) @ `Keep 80%` (`z <= -3.800858`)
   - `Run 5` (حساسیت ثانویه): `B4_RSI_Gann_NormATR` @ `Keep 70%` (`z <= -3.955958`) + آزمون تطابق `Run 3B` با `M1_REBUILD=true`.
4. **بخش اجباری آینده‌نگر (Prospective Untouched OOS):** تمام ۶ اجرا باید **روی بازه جدید دست‌نخورده پس از `2026.02.02` (مثلاً `2026.02.03` تا تاریخ روز `2026.12.15`)** نیز به صورت کاملاً جداگانه اجرا شوند!

---

## ۴. معیارهای قبولی (Go/No-Go) پس از اجرای بک‌تست واقعی فاز ۵

مدل تنها در صورتی برای بررسی مرحله بعدی (تحقیق مدیریت سرمایه / سایزینگ) پذیرفته می‌شود که در **بک‌تست واقعی MT5** هم‌زمان شرایط زیر را احراز کند:
1. کاهش واقعی نرخ `ACCOUNT_STOP` و `ReachStep4/5` نسبت به `M0_Baseline` در **هر دو جهت BUY و SELL** (بدون حذف غیرمتعادل بیش از ۵۵٪ یک جهت در سطح حفظ ۷۰٪).
2. حفظ بهبود در بازه دست‌نخورده پس از `2026.02.02` (عدم فروپاشی OOS واقعی).
3. عدم افزایش افت سرمایه واقعی (`Balance/Equity Max DD`) نسبت به `M0_Baseline`.
4. تطابق ۱۰۰٪ شمارش‌ها و صفر نشت آینده در لاگ `RX_Features` و ژورنال جدید.
