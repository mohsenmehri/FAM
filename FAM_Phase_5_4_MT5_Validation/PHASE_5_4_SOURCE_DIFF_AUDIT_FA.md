# گزارش ممیزی مقایسه سورس ۳ بیلد فاز 5.4 با `FAM_Research_5_0_Fix1.mq5` و `T01_RSI_30.set`

**تاریخ ممیزی:** 2026-12-15  
**شاخه گیت:** `arena/a9d26105-fam`  
**سورس مرجع (دست‌نخورده):** `FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5` (`61,869` خط، `2,670,288` بایت، SHA-256: `91c04d203dfe6c10bef03642a75ca09a2420cd761d4c7e142aecb39bf8f38f67`)  
**فایل SET مرجع (دست‌نخورده):** `FAM_Research_5_0_Fix1/sets/T01_RSI_30.set` (`227` پارامتر، `6,784` بایت، SHA-256: `3a10fae56608ca5fefcb97ac9b377066b3c3fff9b92cf8fce8d62c7cfcfd7913`)  
**فایل کامل Unified Diff:** `FAM_Phase_5_4_MT5_Validation/patches/P54_vs_FAM_Research_5_0_Fix1.patch`

---

## ۱. نتیجه ممیزی تطبیقی ۳ بیلد مستقل (`P54_T01_CONTROL`، `P54_H5A_DI_LE5`، `P54_H4A_CONDGANN`)

هر سه بیلد از یک کد منبع واحد و ایزوله (`62,048` خط؛ `+189` خط اضافه و `-10` خط اصلاح‌شده نسبت به سورس مرجع، با SHA-256 یکسان `64687290f1bf9f44e5808b33b8022feb3bd0653b39553d1d3e8b0134025ff0b0`) ساخته شده‌اند تا موتور پایه میان هر سه اجرای MT5 دقیقاً ۱۰۰٪ یکسان باشد، و انتخاب گیت صرفاً از طریق پارامتر `inp_p5_filter_mode` در فایل `.set` مستقل هر بیلد انجام می‌شود:

| بیلد | فایل `.mq5` | تغییر خطوط vs مرجع | فایل `.set` | پارامترهای تغییریافته vs `T01_RSI_30.set` (از ۲۲۷ پارامتر) | فایل `.ini` |
|---|---|---|---|---|---|
| **`P54_T01_CONTROL`** | `builds/P54_T01_CONTROL/FAM_P54_T01_CONTROL.mq5` | `+189 / -10` | `P54_T01_CONTROL.set` (`6,942 B`) | فقط `inp_p5_run_tag = P54_T01_CONTROL` (`inp_p5_filter_mode=1` بدون تغییر) | `P54_T01_CONTROL_tester.ini` |
| **`P54_H5A_DI_LE5`** | `builds/P54_H5A_DI_LE5/FAM_P54_H5A_DI_LE5.mq5` | `+189 / -10` | `P54_H5A_DI_LE5.set` (`6,907 B`) | فقط `inp_p5_filter_mode: 1 -> 4` و `inp_p5_run_tag = P54_H5A_DI_LE5` | `P54_H5A_DI_LE5_tester.ini` |
| **`P54_H4A_CONDGANN`** | `builds/P54_H4A_CONDGANN/FAM_P54_H4A_CONDGANN.mq5` | `+189 / -10` | `P54_H4A_CONDGANN.set` (`6,942 B`) | فقط `inp_p5_filter_mode: 1 -> 5` و `inp_p5_run_tag = P54_H4A_CONDGANN` | `P54_H4A_CONDGANN_tester.ini` |

---

## ۲. فهرست دقیق تمام اسکوپ‌های تغییریافته در سورس MQL5

مقایسه خط‌به‌خط مستقل هر سه فایل `.mq5` با `FAM_Research_5_0_Fix1.mq5` تأیید کرد که **تمام ۲۲ نقطه تغییر (diff opcodes)** صرفاً در ۲ ناحیه مربوط به گیت ورودی فاز 5 قرار دارند:

1. **ناحیه اول (`L1306..L1313`):**
   - `enum ENUM_P5_FILTER_MODE`: افزودن ۲ حالت جدید پیش از `OrderSend`:
     - `P5_MODE_H5A_DI_LE5 = 4`: شرط `(RSI_M5_Slope5 <= -1.318500) && (DI_AgainstCount <= 5)`
     - `P5_MODE_H4A_CONDGANN = 5`: شرط `(RSI_M5_Slope5 <= -1.318500) && ((RSI_M5_Slope5 <= -1.60) || (Gann_M15_Aligned == 1))`
2. **ناحیه دوم (`L18134..L18904`):**
   - `struct SP5GateEval` (`L18109`): افزودن فیلدهای خواندنی ۶-تایم‌فریمه `DI` (`di_evaluated`, `di_valid`, `di_valid_tfs`, `di_against_count`, `di_with_count`, `di_tf_mask`, `di_reason`).
   - `P5_ModeName` (`L18160`) و توابع کمکی `P5_ReqGann` / `P5_ReqDi` / `P5_NeedDiEval` (`L18221..L18226`).
   - `P5_Init` (`L18228`): گسترش هدر `Phase5_SignalGate_*.csv` از ۲۸ ستون به **۴۵ ستون** (بستن شکاف `NOT_LOGGED_FOR_UNOPENED`).
   - `P5_ComputeDiAgainst6TF` و `P5_CaptureConcurrencySnapshot` (جدید، ۱۰۰٪ Read-Only با `CopyBuffer(..., RX_FEATURE_SHIFT, 1)` بدون هیچ تغییری روی بافرهای `g_tf[]` یا وضعیت معامله).
   - `P5_EvaluateSignal` (`L18662`): افزودن منطق ارزیابی `P5_MODE_H5A_DI_LE5` و `P5_MODE_H4A_CONDGANN` با رفتار Fail-Closed در صورت نامعتبر بودن داده.
   - `P5_LogGateRow` (`L18762`): ثبت هر ۴۵ ستون (شامل `DI_*`، `WouldAllowIfSlotFree`، `ActiveSetupsTotal/SameDir/OppDir/IDs`، `AccountBalance/Equity/Margin/FreeMargin/MarginLevel/FloatingPnL` و `SpreadPoints`) با تطابق ۴۵/۴۵ هدر و ردیف.
   - `ReferenceHandleSignal` (`L18817`): جابه‌جایی فراخوانی خواندنی `P5_EvaluateSignal(bullish, asof_time, p5_ev)` به پیش از خروجی‌های زودهنگام (`DIRECTION` / `SESSION` / `CONCURRENCY` / `R33`) جهت ثبت کامل ۱۰۰٪ سیگنال‌های خام (بازشده و بازنشده)، در حالی که خود مسدودسازی گیت (`if(!p5_ev.allow)`) دقیقاً در همان نقطه پیش از `OpenReferenceTrade` باقی مانده است.

---

## ۳. اثبات صفر تغییر در زیرسیستم‌های حساس معاملاتی (Non-Negotiable Invariants)

بررسی مستقل تداخل خطوط تغییریافته (`L1306..L1313` و `L18134..L18904`) با خطوط زیرسیستم‌های عملیاتی در `FAM_Research_5_0_Fix1.mq5` نشان می‌دهد **همپوشانی دقیقاً برابر صفر (`0`) است**:

| زیرسیستم ممنوع برای تغییر | توابع و خطوط واقعی در `FAM_Research_5_0_Fix1.mq5` | تعداد خطوط تغییریافته در ۳ بیلد | وضعیت |
|---|---|---|---|
| **اندازه لات (Lot Sizing)** | `GetLotSize()` (`L14279`), `ValidateBrokerLotStrict()` (`L19908`), `NormalizeBrokerLot()` (`L19955`), `ReferenceStepLot()` (`L22258`) | **`0`** | **PASS** |
| **پله‌ها و فاصله پله‌ها (Ladder & Step Spacing)** | `ReferenceStepMultiplier()` (`L14702`), `ReferenceStepDistance()` (`L17115`), `GetStepDistance()` (`L19565`), `SaveStepData*` (`L22563..L22625`) | **`0`** | **PASS** |
| **اجرای سفارش (Order Execution)** | `OpenReferenceTrade()` (`L19889`), `g_trade.Buy/Sell` (`L22527..L22528`), `g_trade.BuyLimit/SellLimit` (`L46228..L46229`) | **`0`** | **PASS** |
| **حد سود و حد ضرر (TP / SL)** | `ReferenceBasketDisasterSL()` (`L22268`), `ApplyBrokerProtectionSLForSetup()` (`L22319`), `g_trade.PositionModify()` (`L22391`, `L46122`) | **`0`** | **PASS** |
| **مدیریت خروج و بستن پوزیشن (Exit Management)** | `CanSubmitPositionClose()` (`L14328`), `GetAccountStopFloatingPnL()` (`L22472`), `g_trade.PositionClose()` (`L45273`, `L46890`) | **`0`** | **PASS** |
| **موتور واگرایی (Divergence Engine)** | `ReferenceProcessClosedBar()` (`L18995+`) و تمام توابع تشخیص پیوت و الگوی واگرایی | **`0`** | **PASS** |

---

## ۴. یادآوری شفاف وضعیت اجرا

- **هیچ بک‌تستی در این مرحله اجرا نشده است.** این گزارش صرفاً ممیزی استاتیک کد منبع، فایل‌های `.set`/`.ini`، پچ و اسکریپت اعتبارسنجی فاز 5.4 است.
- کامپایل `.ex5` در MetaEditor 5 و اجرای ۳ تست مستقل واقعی Strategy Tester در MetaTrader 5 روی تیک واقعی `XAUUSD` (`2014.01.03 .. 2026.08.20`) همچنان پیش‌نیاز اجباری صدور هرگونه نتیجه واقعی فاز 5.4 است.
