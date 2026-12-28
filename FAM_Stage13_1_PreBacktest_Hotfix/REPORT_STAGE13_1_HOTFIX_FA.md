# گزارش اصلاحیه بحرانی Stage 13.1 — پیش از بک‌تست واقعی MT5

- **شاخه فعال:** `arena/53546dc1-fam`
- **کامیت مبنای Stage 13:** `3b3214d9ac97090e9677b1f431e2804035c968f0`
- **پوشه اصلاح‌شده:** `FAM_Stage13_1_PreBacktest_Hotfix/`
- **وضعیت کامپایل MetaEditor:** **`NOT COMPILED`** (کامپایلر MetaEditor در محیط لینوکسی موجود نیست)

## ۱. اصلاحات اعمال‌شده
1. **اصلاح نام تابع و امضا:** تمامی فراخوانی‌های `P5_EvaluateStage11Mode(...)` به **`P5_EvalStage11Rule(...)`** با آرگومان آخر `string dummy_v` (به جای `double dummy_t`) تغییر یافتند.
2. **اصلاح عضو RSI:** تمامی ارجاعات `ev.rsi_slope5` به **`ev.rsi_slope`** (شیب جهت‌دار صحیح در `SP5GateEval`) اصلاح شدند و شرط `ev.rsi_valid` در تعریف `SoftBand` اضافه شد.
3. **افزودن ۳ ستون Counterfactual به `Phase5_SignalGate`:**
   - `S13_WouldPass_CON_B9_EMAGANN`
   - `S13_WouldPass_BAL_B2_BOTH`
   - `S13_WouldPass_REC_D8_NO_BADSOFT`
   تمام ۱۲۰ ستون قبلی بدون هیچ تغییری حفظ شدند.
4. **اعتبارسنجی ایستا (`validation/validate_stage13_1.py`):**
   - هیچ اثری از `P5_EvaluateStage11Mode` یا `ev.rsi_slope5` باقی نمانده است. ✅
   - `OnInit()`، `OnDeinit()` و `OnTick()` هرکدام دقیقاً یک‌بار تعریف شده‌اند. ✅
   - هر ۷ فایل `.set` و ۷ فایل `.ini` با `inp_p5_filter_mode`، `inp_p5_run_tag` و نام `FAM_Stage13_Adaptive_Filter` تطبیق دارند. ✅
5. **Diff کامل نسبت به Stage 13:** در `validation/DIFF_VS_STAGE13.patch` (۱۰۴ خط) ذخیره شده است.

## ۲. گام بعدی
فایل `src/FAM_Stage13_Adaptive_Filter.mq5` را روی ویندوز در MetaEditor کامپایل کنید و ۷ بک‌تست واقعی Stage 13 را با `.set` و `.ini` همین پوشه اجرا نمایید.
