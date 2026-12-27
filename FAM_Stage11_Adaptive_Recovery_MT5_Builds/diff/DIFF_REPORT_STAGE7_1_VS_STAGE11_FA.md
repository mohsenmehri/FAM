# گزارش Diff جراحی مرحله ۱۱ در برابر نسخه مرجع Stage 7.1
**نسخه مبنا (Read-Only):** `FAM_Stage7_1_Runtime_Hotfix/src/FAM_Stage7_1_Adaptive_Hybrid.mq5` (`63,261` خط)  
**نسخه جدید (Standalone):** `FAM_Stage11_Adaptive_Recovery_MT5_Builds/src/FAM_Stage11_Adaptive_Recovery.mq5` (`63,661` خط)  
**فایل Diff کامل:** `FAM_Stage11_Adaptive_Recovery_MT5_Builds/diff/FAM_Stage7_1_vs_Stage11.diff`  
**میزان تغییر کل:** **`+408` خط افزوده / `-9` خط ویرایش‌شده** (`0` هانک خارج از ماژول Phase 5 / Stage 11)

---

## ۱. تضمین عدم دست‌کاری هسته معاملاتی (Zero-Touch Core Engine Guarantee)

تست خودکار فایل Diff (`validate_stage11_parity.py`) اثبات می‌کند که **۱۰۰٪ تغییرات** صرفاً در دو ناحیه زیر محدود است:
1. **خطوط `1322–1379`** (توسعه `ENUM_P5_FILTER_MODE` و افزودن ۱۳ ورودی ثابت‌شده `inp_p5_s11_*`)
2. **خطوط `18264–20599`** (ماژول `Phase 5 / Stage 11 Pre-OrderSend Filter & Diagnostics`)

بخش‌های زیر در هسته معاملاتی **بایت‌به‌بایت بدون تغییر (Zero Diff)** باقی مانده‌اند:
- موتور تشخیص واگرایی (`Divergence Engine`)، پیوت‌ها و تولید `SignalID` خام
- حجم معاملات (`Lot Sizing`)، فاصله پله‌ها (`Step Distances`)، حد سود (`Take Profit`) و مدیریت پوزیشن (`Trade Management`)
- استاپ پژوهشی `$300` (`inp_max_setup_loss = 300.0`, پژوهش‌محور / Research-Only)
- سیاست‌های هم‌زمانی، فیلتر سشن و روال باز کردن اوردرها (`OrderSend`)
- کلیه پارامترهای پایه فایل‌های `.set` (تمامی پارامترهای مشترک با `S7_R0_CONTROL.set` به جز `inp_p5_filter_mode`, `inp_p5_threshold`, `inp_p5_run_tag` بایت‌به‌بایت یکسان‌اند)

---

## ۲. فهرست دقیق تمام بخش‌های افزوده‌شده در Diff

| # | موقعیت در فایل مبنا | تغییر انجام‌شده | هدف و منطق Fail-Closed |
|---|---|---|---|
| **1** | `L1322–1328` | افزودن ۵ حالت جدید به `ENUM_P5_FILTER_MODE`: `P5_MODE_S11_B2=19`, `P5_MODE_S11_C2=20`, `P5_MODE_S11_B9=21`, `P5_MODE_S11_D6=22`, `P5_MODE_S11_D8=23` | تفکیک شفاف ۵ بیلد کاندیدای مرحله ۱۰ بدون تغییر در کدهای `0..18` مراحل قبلی |
| **2** | `L1360–1379` | افزودن ۱۳ ورودی ثابت‌شده (`inp_p5_s11_*`) با مقادیر پیش‌فرض دقیق مرحله ۱۰ (بدون هیچ‌گونه تیونینگ یا بازبهینه‌سازی) | شفافیت کامل آستانه‌ها در `.set` و قابلیت ممیزی مستقیم (`Mild30=30.0/20`, `FullStack=22/4/0`, `B2=20/2`, `C2=21/1`, `B9=20/1`, `D8 M5_E200=5.0`) |
| **3** | `L18264–18376` | افزودن فیلدهای `s11_m5_*` (۶ فیلد) و `s11_wp_*` (۸ پرچم Counterfactual) به `SP5GateEval` و مقداردهی اولیه امن در `Reset()` | ذخیره‌سازی هم‌زمان ویژگی جدید `M5_AgainstEMA200_ATR` و تصمیم هر ۸ بیلد روی هر سیگنال خام |
| **4** | `L18354–18518` | توسعه `P5_ModeName`, افزودن `P5_IsStage11Mode`, به‌روزرسانی توابع `P5_Req*` و `P5_Need*` (شامل `P5_ReqS11M5E200` و `P5_NeedS11M5E200`) | مشخص کردن دقیق وابستگی هر حالت: فقط `S11_B9` به `H4_ADX` و فقط `S11_D8` به `M5_E200_ATR` وابسته است؛ سه بیلد مرجع (`R0/HB5/SOFT`) هیچ وابستگی الزامی به ویژگی‌های Stage 7/11 ندارند |
| **5** | `L18582–18669` | افزودن بررسی Fail-Closed هندل‌های `g_tf[TF_IDX_M5].handle_ema_200` و `handle_atr` در `P5_Init()` | در `S11_D8` در صورت نامعتبر بودن هندل یا TF، `OnInit` به صورت Fail-Closed متوقف می‌شود؛ در ۷ بیلد دیگر صرفاً هشدار تشخیصی چاپ شده و معامله متأثر نمی‌شود |
| **6** | `L18606–18720` | افزودن ۱۴ ستون جدید به هدر CSV (`106 -> 120` ستون) و چاپ نسخه `S11Ver=11.0` و `S11_M5AtrPeriod` در لاگ `PHASE5_GATE_INIT` | ثبت کامل مقادیر دقیق پیش‌ازورود `S11_M5_*` و ۸ ستون `S11_WouldPass_*` |
| **7** | `L19824–20195` | افزودن سه تابع: `P5_ComputeStage11M5Ema200Atr`, `P5_EvalStage11Rule`, `P5_ComputeStage11Counterfactuals` | محاسبه کاملاً بدون Lookahead روی کندل بسته‌شده (`shift=1`, `inp_atr_period=4`) بدون هیچ مقدار پیش‌فرض `0.0` در خطا؛ و استفاده از **منبع واحد حقیقت (Single Source of Truth)** بین تصمیم واقعی و Counterfactual |
| **8** | `L20207–20256` | فراخوانی `P5_ComputeStage11M5Ema200Atr` و `P5_ComputeStage11Counterfactuals` در `P5_EvaluateSignal` و مسیردهی `P5_IsStage11Mode` به `P5_EvalStage11Rule` | اجرای دقیق و هم‌تراز در زمان پیش از `OrderSend` |
| **9** | `L20435–20599` | افزودن ۱۴ مقدار متناظر در `P5_LogGateRow` | تطابق دقیق `120 == 120` ستون بین هدر و هر ردیف CSV |

---

## ۳. بررسی دقیق ضد-Lookahead و Fail-Closed در تابع جدید `P5_ComputeStage11M5Ema200Atr`

این تابع دقیقاً فرمول `R34B` را پیش از ورود و روی کندل بسته‌شده (`shift=1`) اجرا می‌کند:
$$\text{M5\_AgainstEMA200\_ATR} = \frac{(\text{M5\_EMA200}_{t-1} - \text{RefPrice}) \times \text{DirSign}}{\text{M5\_ATR}(4)_{t-1}}$$

در هر یک از ۹ شرایط زیر، پرچم `s11_m5_e200_valid = false` شده و در بیلد `S11_D8` تصمیم **قطعاً `REJECT_INVALID` (Fail-Closed)** برگردانده می‌شود (هرگز به `0.0` بازگردانده نمی‌شود):
1. `eff_m5 != PERIOD_M5` یا `handle_ema_200 == INVALID_HANDLE` یا `handle_atr == INVALID_HANDLE` (`INVALID_M5_E200_ATR_HANDLE`)
2. `Bars(M5) <= 201` یا `BarsCalculated(h_e200) <= 201` (`INVALID_M5_EMA200_WARMUP`)
3. `Bars(M5) <= 1 + inp_atr_period` یا `BarsCalculated(h_atr) <= 1 + inp_atr_period` (`INVALID_M5_ATR_WARMUP`)
4. `m5_t1 <= 0` (`INVALID_M5_BAR_TIME`)
5. `(m5_t0 > 0 && m5_t1 >= m5_t0)` یا `(m5_t1 + 299) > asof_time` (`INVALID_M5_LOOKAHEAD_GUARD`)
6. نامعتبر بودن `RefPrice` (`INVALID_M5_REF_TICK` / `INVALID_M5_REF_PRICE`)
7. شکست `CopyBuffer` یا تغییر ناگهانی کندل حین کپی (`INVALID_M5_COPY_FAILED` / `INVALID_M5_BAR_SHIFTED`)
8. مقدار `EMPTY_VALUE` یا `NaN` یا `<= 0` برای `EMA200` یا `ATR` (`INVALID_M5_EMA200_VALUE` / `INVALID_M5_ATR_VALUE`)
9. مقدار `NaN` برای خروجی نهایی (`INVALID_M5_RESULT_NAN`)

---

## ۴. نتیجه راستی‌آزمایی استاتیک و Parity روی فایل Diff

| معیار راستی‌آزمایی | نتیجه |
|---|---|
| هانک‌های خارج از محدوده Phase 5 / Stage 11 | **`0`** |
| تعداد ستون‌های هدر CSV در برابر ردیف CSV | **`120 == 120`** |
| توازن آکولاد `{}` و پرانتز `()` نسبت به Stage 7.1 | **۱۰۰٪ متوازن** |
| تطابق سمبل‌ها و امضای توابع فراخوانی‌شده با هسته Stage 7.1 | **۱۰۰٪ (`0` سمبل مفقود)** |
| فایل‌های `.set` تأییدشده با حفظ ۱۰۰٪ پارامترهای پایه | **`8 / 8`** |
| تست‌های واحد مرزی، Warmup و Fail-Closed | **`55 / 55 PASS`** |
| تطابق تصمیم روی تمام `7,637 × 8 = 61,096` جفت سیگنال-بیلد | **`61,096 / 61,096` (`0` اختلاف)** |

> **تذکر صریح کامپایل:** در این محیط ابری (Linux Sandbox)، ابزار **MetaEditor / MT5 نصب نیست**. بنابراین راستی‌آزمایی بالا مبتنی بر ممیزی استاتیک سورس MQL5 و شبیه‌سازی خط‌به‌خط پایتون است و **جایگزین کامپایل واقعی در MetaEditor (`.ex5`) و اجرای End-to-End در Strategy Tester متاتریدر ۵ نمی‌شود**.
