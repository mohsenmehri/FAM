#!/usr/bin/env python3
"""
FAM Phase 5.0-V — Script 04:
Generates the final Persian independent audit report, revised 3-track MT5 backtest manual,
and complete SHA-256 manifest for FAM_Research_5_0_Fix1/.

Outputs:
  - FAM_Research_5_0_Fix1/FAM_Phase_5_0V_Independent_Audit_FA.md
  - FAM_Research_5_0_Fix1/FAM_Phase_5_0V_Backtest_Instructions_FA.md
  - FAM_Research_5_0_Fix1/FAM_Phase_5_0V_SHA256_Manifest.csv
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path("/home/user/FAM")
PKG = ROOT / "FAM_Research_5_0_Fix1"
VER = PKG / "verification"

BASE_EA = Path("/tmp/fam_p43_raw/main_artifacts/FAM_Research_3_6B_fix2_PNG.mq5")
P50_EA = ROOT / "FAM_Research_5_0_SignalQuality" / "FAM_Research_5_0_SignalQuality.mq5"
FIX1_EA = PKG / "FAM_Research_5_0_Fix1.mq5"
PATCH_BASE = PKG / "FAM_Phase_5_0_Fix1_vs_Base_3_6B.patch"
PATCH_50 = PKG / "FAM_Phase_5_0_Fix1_vs_5_0.patch"

AUDIT_JSON = json.loads((VER / "02_fix1_audit_and_unit_tests.json").read_text(encoding="utf-8"))
FORENSIC_JSON = json.loads((VER / "03_forensic_verification_summary.json").read_text(encoding="utf-8"))


def count_patch_changes(p: Path) -> dict[str, int]:
    added = removed = 0
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.startswith("+++") or ln.startswith("---"):
            continue
        if ln.startswith("+"):
            added += 1
        elif ln.startswith("-"):
            removed += 1
    return {"added": added, "removed": removed}


def get_build_meta() -> dict:
    return {
        "base_lines": len(BASE_EA.read_text(encoding="utf-8-sig").splitlines()),
        "p50_lines": len(P50_EA.read_text(encoding="utf-8-sig").splitlines()),
        "fix1_lines": len(FIX1_EA.read_text(encoding="utf-8-sig").splitlines()),
        "fix1_sha256": sha256_file(FIX1_EA),
        "diff_vs_base": count_patch_changes(PATCH_BASE),
        "diff_vs_5_0": count_patch_changes(PATCH_50),
    }

AUDIT_MD = PKG / "FAM_Phase_5_0V_Independent_Audit_FA.md"
GUIDE_MD = PKG / "FAM_Phase_5_0V_Backtest_Instructions_FA.md"
MANIFEST_CSV = PKG / "FAM_Phase_5_0V_SHA256_Manifest.csv"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_audit_report() -> None:
    BUILD_META = get_build_meta()
    sa = AUDIT_JSON["static_mql5_audit"]
    ut = AUDIT_JSON["adversarial_unit_tests"]
    acc = FORENSIC_JSON["signal_accounting_R33_baseline"]
    r34 = FORENSIC_JSON["r34b_signal_obs_vs_rx_features"]
    gn = FORENSIC_JSON["gann_fix1_strict_causality_and_warmup_2014"]
    uw = FORENSIC_JSON["untouched_window_proof"]

    md = f"""# گزارش ممیزی مهندسی مستقل — FAM Phase 5.0-V (`FAM_Research_5_0_Fix1`)

- **دامنه ممیزی:** بررسی مستقل، خصمانه (Adversarial) و خط‌به‌خط اکسپرت `FAM_Research_5_0_SignalQuality.mq5` در کامیت هدف `c122949a679333456eacec525d35673cd9f6cff8` پیش از اجرای بک‌تست‌های طولانی MT5
- **اکسپرت اصلاح‌شده خروجی:** `FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5` (`{BUILD_META['fix1_lines']:,}` خط | SHA-256: `{BUILD_META['fix1_sha256']}`)
- **شاخه گیت:** `arena/a9d26105-fam` (شاخه `main` کاملاً دست‌نخورده؛ `FAM_Research_3_6B_fix2_PNG.mq5`، `FAM_Research_4_0_Fix1.mq5` و `FAM_Research_5_0_SignalQuality.mq5` کاملاً دست‌نخورده)
- **وضعیت کامپایل MQL5 در محیط Sandbox:** `NO_METAEDITOR_IN_SANDBOX` — ابزار `metaeditor64.exe` / MT5 در این محیط موجود نیست؛ بنابراین **هیچ ادعای کامپایل واقعی `.ex5` یا اجرای واقعی MQL5 مطرح نمی‌شود**. تمامی `{ut['passed']}/{ut['total']}` تست واحد، تست‌های **آینه‌ای پایتون (Python Spec-Mirror)** به همراه ممیزی استاتیک کد MQL5 و تطبیق جنایی (Forensic) روی داده‌های خام واقعی MT5 هستند. کامپایل واقعی با MetaEditor و تست `T00` نخستین گام اجباری در MT5 است.

---

## ۱. خلاصه اجرایی و حکم مهندسی

در ممیزی مستقل فاز **5.0-V**، تمامی ادعاهای فاز `5.0` بدون هیچ پیش‌فرضی و با رویکرد «اثبات‌نشده تا زمان ارائه مدرک» بررسی شدند. ممیزی **۷ ایراد مهندسی اثبات‌شده (`DEF-01` تا `DEF-07`)** و **۶ مورد تأییدشده / ردشده به عنوان غیرباگ (`OK-01` تا `OK-06`)** را آشکار کرد:

- **هسته معاملاتی و پارامترهای علمی فاز 4.3-V سالم و دست‌نخورده هستند:** هر `{sa['critical_functions_immutable']['count']}/{sa['critical_functions_immutable']['count']}` تابع بحرانی هسته (واگرایی، حجم، لدر/استپ، TP، فاصله استپ، توقف دلاری `$300`، مدیریت خروج، و `GannComputeFanForRates`) **بایت‌به‌بایت** با اکسپرت پایه `FAM_Research_3_6B_fix2_PNG.mq5` یکسان هستند و تمامی ضرایب و آستانه‌های فریز‌شده فاز `4.3-V` بدون تغییر حفظ شده‌اند.
- **اما اکسپرت فاز `5.0` پیش از اجرای بک‌تست‌های طولانی MT5 به نسخه اصلاح‌شده `FAM_Research_5_0_Fix1.mq5` نیاز داشت**؛ زیرا:
  1. شرط بازسازی کندل در حال تشکیل `M15` در گن (`P5_ComputeGannM15`) و کندل `M1` در ATR (`P5_ComputeAtrM1AndRefPrice`) فقط زمان **باز شدن** کندل را چک می‌کرد نه بسته شدن کامل (`open + 59 <= asof_time`) و حذف صریح کندل در حال تشکیل (`open < forming_open`).
  2. وضعیت `ALLOCATED_UNFILLED` (مصرف شدن `g_next_setup_id++` در `CreateSetupWithPrediction` و سپس شکست `ReferenceSyncFirstFill`) و دو رویداد واقعی `OPEN_RETURN_FALSE` در تاریخچه پایه باعث **عدم تطابق SetupID** و **پیش‌بینی غلط `Allowed=6,341` به‌جای `6,343`** در راهنمای فاز `5.0` شده بود.
  3. نام فایل `Phase5_SignalGate.csv` ایستا بود (خطر بازنویسی در اجراهای متعدد)، خطای `FileWrite` شمارش نمی‌شد، و شکست باز کردن فایل CSV حتی در حالت `OFF` کل `OnInit` را متوقف می‌کرد (`INIT_FAILED`).
  4. پروتکل بک‌تست فاز `5.0` کل بازه `2014.01.01–2026.08.21` را در یک اجرا ادغام می‌کرد؛ در حالی که ممیزی جنایی ثابت کرد داده‌های پس از **`2026.02.02`** هرگز در فاز `4.3`/`4.3-V` دیده نشده‌اند و باید در **مسیر C (ارزیابی دست‌نخورده)** کاملاً جدا از بازه تاریخی نگهداری شوند.
- **حکم نهایی:** اجرای بک‌تست‌های طولانی با **`FAM_Research_5_0_Fix1.mq5`** و پروتکل سه‌مسیره (`Track A / B / C`) پس از کامپایل موفق در MetaEditor و عبور از گیت تطبیق `T00` **تأیید (GO)** است.

---

## ۲. جدول جامع ایرادهای تأییدشده در برابر موارد ردشده / سالم

### الف) ایرادهای مهندسی تأییدشده و رفع‌شده در `FAM_Research_5_0_Fix1.mq5` (`DEF-01` تا `DEF-07`)

| شناسه | محور ممیزی | شدت | ایراد اثبات‌شده در `FAM_Research_5_0_SignalQuality.mq5` | اصلاح انجام‌شده در `FAM_Research_5_0_Fix1.mq5` | اثر بر هم‌ارزی پژوهشی |
|---|---|---|---|---|---|
| **DEF-01** | ۱. علیت گن (`M1_REBUILD`) | **بالا** | در `P5_ComputeGannM15` شرط فیلتر کندل‌های `M1` فقط `m1_rates[k].time <= asof_time` بود. اگر `asof_time` میانه یک دقیقه باشد یا `M1` جاری (`time == m1_forming_open`) از `CopyRates` بازگردد، یا اگر بازسازی `M15` در حال تشکیل هیچ کندل بسته‌ای نیابد، احتمال نشت کندل باز یا باقی ماندن OHLC کل `M15` در حال تشکیل وجود داشت. | شرط بسته شدن کامل و حذف کندل جاری اعمال شد: `(m1_t + 59) <= asof_time && m1_t < m1_forming_open`. در صورت نبود حتی یک `M1` بسته داخل `M15` جاری، مقدار `INVALID_GANN_FORMING_M15_UNREBUILT` برگردانده می‌شود و هرگز به OHLC خام `M15` جاری برگشت نمی‌کند. | **صفر (`0/150` در ۲۰۱۴ — تطبیق `100.00%`)**؛ فقط مرزهای غیرعادی/تأخیر را ایمن می‌کند. |
| **DEF-02** | ۲. هم‌ترازی زمانی RSI/ATR و دقت ATR | **متوسط** | `P5_ComputeAtrM1AndRefPrice` فقط `m1_time[0] <= asof_time` را بررسی می‌کرد (نه بسته شدن کامل `m1_t1 + 59 <= asof_time` و نه `m1_t1 < m1_t0`)؛ تایم‌استمپ واقعی کندل‌های `M5[1]`, `M5[6]`, `M1[1]`, `Gann_M15` و `Gann_M15_BarsUsed` در CSV ثبت نمی‌شد؛ و `ATR_M1` فقط با `_Digits=2` رقم لاگ می‌شد. همچنین کشف جنایی نشان داد `RX_Features` مقدار `M1_ATR` را به ۲ رقم گرد کرده بود ولی `iATR` با دقت کامل `double` کار می‌کند (`13/6,341` فلیپ در `B4@70%`). | بررسی سخت‌گیرانه بسته شدن کامل `M1` (`(m1_t1 + 59) <= asof_time && m1_t1 < m1_t0`) و بررسی ترتیب/حذف کندل جاری `M5` اضافه شد؛ ۵ ستون تایم‌استمپ + `Gann_M15_BarsUsed` به CSV افزوده شد؛ `ATR_M1` با **۸ رقم اعشار** لاگ می‌شود. فرمول فریز‌شده `B4` دست‌نخورده ماند و هر ۱۳ ستاپ مرزی در `FAM_Phase_5_0V_B4_ATR_Precision_Audit.csv` مستند شد. | در `B1`/`B3`: **صفر فلیپ (`0/6,341`)**؛ در `B4@70%`: **`13/6,341` (`0.205%`)** اختلاف دقت ۲-رقمی `RX` در برابر دقت کامل `iATR` (مستندشده). |
| **DEF-03** | ۴. یکپارچگی `SetupID` | **بالا** | در `FAM_Research_3_6B_fix2_PNG.mq5` تابع `CreateSetupWithPrediction` ابتدا `g_next_setup_id++` را مصرف می‌کند و سپس `ReferenceSyncFirstFill` ممکن است شکست بخورد (`is_active=false`، بدون آنکه `g_next_setup_id` برگردد). نسخه `5.0` فقط `opened_ok` را می‌دید و در حالت `ALLOCATED_UNFILLED` عدد `SetupID=-1` ثبت می‌کرد و نمی‌دانست آیا آیدی مصرف شده است یا خیر. | پس از بازگشت `OpenReferenceTrade`، تابع موجود پایه `FindSetupIndexById(p5_pre_setup_id)` (خط `16496`) بررسی می‌شود و یکی از ۴ وضعیت دقیق ثبت می‌گردد: `OPENED`، `OPENED_AWAITING_FILL`، `ALLOCATED_UNFILLED` (با ثبت `SetupID` واقعی مصرف‌شده)، و `EXECUTION_FAILED` (`SetupID=-1` وقتی هیچ آیدی مصرف نشده). | صفر تغییر در اجرای معاملات؛ ممیزی کامل چرخه `SetupID`. |
| **DEF-04** | ۵. حسابداری سیگنال و آشتی `T00` | **بالا** | نسخه `5.0` شمارنده‌های مستقل برای `DirectionBlocked`، `SessionBlocked`، `ConcurrencyBlocked`، `R33Rejected` و `ExecutionFailed` نداشت و در راهنمای `5.0` به‌اشتباه انتظار `Allowed=6,341` برای `T00` ذکر شده بود، در حالی که ۲ سیگنال (`2017.11.06 23:58 BUY` و `2025.07.15 23:58 SELL`) مجاز به عبور از گیت هستند اما به دلیل بسته بودن بازار در rollover با `OPEN_RETURN_FALSE` شکست می‌خورند (`GateAllowed=6,343` و `OpenedSetups=6,341`). | هر ۱۰ شمارنده مستقل (`RawSignals`، `DirectionBlocked`، `SessionBlocked`، `ConcurrencyBlocked`، `R33Rejected`، `FilterRejected`، `InvalidRejected`، `GateAllowed`، `ExecutionFailed`، `OpenedSetups`) به‌علاوه `InvalidAllowed`، `AllocatedUnfilled`، `RowsWritten`، `WriteErrors`، `HeaderWriteError` و ۳ معادله آشتی (`ReconcileOK`) در `P5_LogSummary` اضافه شد. | معادله آشتی روی `R33` پایه با دقت ۱۰۰٪ تأیید شد (`7,237 = 894 + 6,343` و `6,343 = 6,341 + 2`). |
| **DEF-05** | ۶. جداسازی خروجی و خطای نوشتن | **بالا** | فایل خروجی همیشه `Phase5_SignalGate.csv` بود و اجرای دوم خروجی اجرای اول را کاملاً پاک (overwrite) می‌کرد. بازگشت `FileWrite(...) == 0` چک نمی‌شد. همچنین ۳ فایل CSV ایستا در اکسپرت پایه (`RX_*`, `PositionOpenDataset_*`, `Step1_OutcomeComparison_*`) شناسایی شدند که در اجراهای متوالی هم‌پوشانی دارند. | پارامتر ورودی `inp_p5_run_tag` و شناسه یکتای `RunID` (`<Tag>_M<mode>_<sym>_<yyyyMMdd_HHmmss>_<tick>_<rnd>`) اضافه شد، نام فایل به `Phase5_SignalGate_<RunID>.csv` تغییر یافت، و تمامی خطاهای `FileWrite` در `g_p5_write_errors` و خطای هدر در `g_p5_header_write_error` شمارش می‌شوند. روش آرشیو فایل‌های پایه در دستورالعمل جدید درج شد. | صفر تغییر در رفتار معاملاتی؛ تضمین عدم بازنویسی و ممیزی تعداد سطرها. |
| **DEF-06** | ۸. تاب‌آوری `OFF` و ایمنی `Deinit` | **بالا** | در `5.0` اگر باز کردن فایل CSV (`FileOpen`) یا هندل اندیکاتورهای اختیاری شکست می‌خورد، حتی در حالت `OFF` (`inp_p5_filter_mode=0`) کل `OnInit` با `INIT_FAILED` متوقف می‌شد. همچنین `P5_Deinit()` فاقد گارد `g_p5_initialized` بود و در صورت خروج زودهنگام (مثل Live-block) خلاصه صفر چاپ می‌کرد. | در `Fix1` شکست `iRSI`/`iATR` **فقط** زمانی `OnInit` را متوقف می‌کند که حالت فعال (`inp_p5_filter_mode != 0`) به آن اندیکاتور نیاز داشته باشد؛ شکست باز کردن CSV هرگز `OnInit` را متوقف نمی‌کند (با چاپ `CRITICAL_WARNING` و ثبت خطا)؛ و `P5_Deinit()` دارای گارد `if(!g_p5_initialized) return;` است. | حالت `OFF` حتی در نبود دسترسی نوشتن CSV هم ۱۰۰٪ مطابق اکسپرت پایه اجرا می‌شود. |
| **DEF-07** | ۷. اختلاط بازه تاریخی و داده دست‌نخورده | **بالا** | پروتکل بک‌تست فاز `5.0` اجرای همه `.set`ها را یکجا روی `2014.01.01–2026.08.21` تجویز می‌کرد که داده توسعه‌ای (`2014–2017`)، OOS پیشین (`2018–2026.02.02`) و بازه دست‌نخورده (`2026.02.03–2026.08.21`) را در یک گزارش ترکیب می‌کرد. | پروتکل بک‌تست به **۳ مسیر مستقل** تفکیک شد: **مسیر A** (بازتولید دقیق Baseline)، **مسیر B** (بک‌تست تاریخی `2014.01.01–2026.02.02`) و **مسیر C** (ارزیابی کاملاً دست‌نخورده `2026.02.03–2026.08.21` با موجودی تازه `$10,000`). | جلوگیری از آلودگی ارزیابی آینده‌نگر و حفظ کامل اعتبار علمی. |

### ب) موارد ممیزی‌شده و تأییدشده به عنوان سالم / غیرباگ (`OK-01` تا `OK-06`)

| شناسه | محور ممیزی | ادعا / نگرانی بررسی‌شده | نتیجه ممیزی مستقل و مدرک جنایی |
|---|---|---|---|
| **OK-01** | ۳. Warmup گن (`25` در برابر `1200`) | چرا حداقل `25` کندل در الگوریتمی با `lookback=1200` پذیرفته شده است؟ آیا باگ است؟ | **تأیید تطابق با نسخه آموزش / پایه (غیرباگ):** در اکسپرت پایه (`FAM_Research_3_6B_fix2_PNG.mq5` خط `21208`، `GannComputeFanForRates`) نیز دقیقاً `if(n < 25) return false;` و `int s = MathMax(0, n - 1 - lb);` به کار رفته است. در سال ۲۰۱۴، دقیقاً **`{gn['Warmup_LT_1200_RawSignals']}` سیگنال خام (`{gn['Warmup_LT_1200_ExecutedSetups']}` ستاپ اجراشده)** بین `2014.01.03 11:54` (`144` کندل) تا `2014.01.20 06:18` (`1,134` کندل) کمتر از `1200` کندل داشته‌اند و **هر `20/20` ستاپ اجراشده با `TP` بسته شده‌اند (`0` استاپ)**. تغییر حداقل به `1200` هم‌ارزی پژوهشی را می‌شکست؛ لذا سیاست `min=25` دست‌نخورده حفظ و ستون `Gann_M15_BarsUsed` برای شفافیت کامل به CSV افزوده شد. |
| **OK-02** | ۸. قفل اجرای Live | آیا اکسپرت پژوهشی واقعاً روی حساب Live اجرا نمی‌شود؟ | **تأیید کامل:** در ابتدای `OnInit()` اکسپرت پایه (خط `47798` در Base، خط `48668` در Fix1)، `AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL` پیش از هر عملیات معاملاتی و پیش از `P5_Init()` منجر به `INIT_FAILED` می‌شود. همچنین `inp_allow_live_account` در تمام `.set`ها `false` و `MQLInfoInteger(MQL_TESTER)` بررسی می‌شود. |
| **OK-03** | ۸. ممیزی فایل‌های `.set` | آیا همه ۲۲۰ پارامتر پایه در `.set`ها با لاگ مرجع `20261223.log` برابرند؟ | **تأیید `220/220`:** تطبیق خودکار هر ۱۰ فایل `.set` (`T00` تا `T09`) با لاگ مرجع `20261223.log` (شامل `inp_test_profile=3`، `inp_account_stop_dollars=300.0`، `inp_reference_step_distance_factor=1.5` و تمام تنظیمات R33/R34/R35/RX) برابر با **`220/220` انطباق کامل** و **`223/223` پارامتر غیرمتغیر یکسان** میان همه ۱۰ فایل بود. |
| **OK-04** | ۲. هم‌ترازی زمانی `M5` و `M1` | آیا `next_open - 1` باعث انتخاب کندل اشتباه یا کندل باز در مرزهای `M5` (`:04/:09/.../:59`) می‌شود؟ | **تأیید کامل روی داده واقعی MT5:** در `FAM_R34B` (`SIGNAL_OBS` در زمان تصمیم واقعی)، برای کل `7,237` سیگنال خام: **`{r34['M5_Unclosed_Count_7237']}` کندل M5 باز**، **`{r34['M1_Unclosed_Count_7237']}` کندل M1 باز**، **`{r34['M5_Boundary_04_09_Exact']}` تطابق دقیق در مرزهای M5** (`:04/:09/.../:59`)، **`{r34['M5_ClosedBar_Mismatches']}` اختلاف `ClosedBar`** بین زمان سیگنال و زمان Fill، و حداکثر اختلاف `M5_Dir_RSISlope5` برابر `{r34['M5_RSISlope5_MaxAbsDiff']:.2e}` (**۰ فلیپ** در تمام آستانه‌های `B1` و `B3`). |
| **OK-05** | ۷. اثبات دست‌نخورده بودن بازه پس از `2026.02.02` | آیا داده پس از `2026.02.02` در آموزش یا انتخاب مدل فاز `4.3`/`4.3-V` استفاده شده بود؟ | **اثبات قطعی دست‌نخورده بودن:** در کل دیتاست‌های فاز ۴ (`features_6341.pkl`، `FAM_R33`، `RX_Features`، `GannSignal.csv`) بیشینه `SignalTime` برابر **`{uw['Max_SignalTime_features_6341']}`** است و در `20261223.log` اجرای پایه در **`2026.02.02 09:31:00`** به دلیل `stop out (95%)` خاتمه یافته است. بنابراین بازه **`2026.02.03` تا `2026.08.21`** هرگز دیده نشده و واجد شرایط کامل برای **مسیر C** است. |
| **OK-06** | هسته معاملاتی و ضرایب | آیا هیچ تغییر ناخواسته‌ای در هسته معاملاتی یا فرمول‌های فریز‌شده رخ داده است؟ | **تأیید بایت‌به‌بایت:** همه `{sa['critical_functions_immutable']['count']}/{sa['critical_functions_immutable']['count']}` تابع بحرانی هسته بدون حتی یک بایت تغییر نسبت به `FAM_Research_3_6B_fix2_PNG.mq5` هستند و ضرایب و آستانه‌های `B1`/`B3`/`B4` دقیقاً با `04_phase5_frozen_dev_specifications.csv` منطبق‌اند. |

---

## ۳. تحلیل دقیق ۸ محور ممیزی مستقل

### محور ۱: علیت بازسازی `M15` گن (`P5_ComputeGannM15` و `M1_REBUILD`)

تفکیک دقیق سه تایم‌استمپ در لحظه فراخوانی `ReferenceHandleSignal(const datetime signal_bar_time, ...)`:
- **زمان باز شدن کندل سیگنال (`signal_bar_time`):** شروع کندل `M1` تازه بسته‌شده (مثلاً `10:04:00`).
- **زمان بسته شدن واقعی کندل سیگنال (`asof_time`):** `signal_bar_time + 59` (مثلاً `10:04:59`) — آخرین ثانیه متعلق به کندل بسته `M1`.
- **زمان تصمیم واقعی در `OnTick` (`next_open`):** `signal_bar_time + 60` (`10:05:00`) یا نخستین تیک پس از باز شدن کندل بعدی (که ممکن است در گپ آخر هفته یا وقفه نقدینگی چند دقیقه یا چند ساعت بعدتر باشد).

**ایراد کشف‌شده (`DEF-01`):** در نسخه `5.0`، شرط `m1_rates[k].time <= asof_time` فقط زمان **باز شدن** کندل `M1` را کنترل می‌کرد و دو سناریوی مخرب را باز می‌گذاشت: (الف) اگر `asof_time` میانه یک دقیقه باشد یا کندل `M1` در حال تشکیل در آرایه بیاید، کندل باز وارد `High/Low/Close` بازسازی‌شده می‌شود؛ (ب) اگر در کندل `M15` در حال تشکیل هیچ کندل `M1` بسته‌ای موجود نباشد (`!rebuilt`)، نسخه `5.0` با `CopyRates` خام ادامه می‌داد که می‌توانست OHLC آینده/تشکیل‌شونده همان `M15` را شامل شود.

**اصلاح در `Fix1`:**
1. تعیین دقیق `m1_forming_open = iTime(_Symbol, PERIOD_M1, 0)` و اعمال شرط سه‌گانه:
   ```mql5
   if(m1_t < forming_open) continue;
   if(m1_t >= m1_forming_open) continue;     // حذف مطلق کندل M1 در حال تشکیل
   if((m1_t + 59) > asof_time) continue;     // الزام بسته شدن کامل پیش از asof_time
   ```
2. در صورت `is_forming_m15 && !rebuilt`: بازگشت فوری `false` با کد خطای `INVALID_GANN_FORMING_M15_UNREBUILT` (عدم بازگشت به OHLC خام کندل جاری).
3. **آزمون تجربی روی کل سال ۲۰۱۴ (`m1_ohlc_2014.pkl` و `GannSignal.csv`):** با شرط سخت‌گیرانه `Fix1`، نتیجه روی **`{gn['Fix1_Strict_M1Rebuild_Match_GannCSV']}`** سیگنال خام (`138/138` ستاپ اجراشده) با `GannSignal.csv` یکسان بود (**تأثیر بر هم‌ارزی پژوهشی: `{gn['Impact_Of_DEF01_Fix_On_Parity']}`**).

---

### محور ۲: هم‌ترازی زمانی `RSI(M5)` و `ATR(M1)` و کشف دقت `B4`

1. **ممیزی `M5` RSI (`shift=1` و `shift=6`):**
   - وقتی سیگنال روی `signal_bar_time = 10:04:00` رخ می‌دهد، `asof_time = 10:04:59` و `next_open = 10:05:00` است. کندل `10:00:00–10:04:59` در لحظه `10:05:00` کاملاً بسته شده و `shift=1` دقیقاً `10:00:00` و `shift=6` دقیقاً `09:35:00` است. در `10:03:00` (`asof=10:03:59`, `next_open=10:04:00`)، کندل `10:00` هنوز در حال تشکیل (`shift=0`) است و `shift=1` برابر `09:55:00` است.
   - برای ایمنی در برابر تأخیر تیک (مثلاً باز شدن کندل جدید `M5` بین زمان سیگنال و زمان تصمیم) از `iBarShift(_Symbol, PERIOD_M5, asof_time, false)` به همراه حلقه پس‌روی `while((m5_t + 299) > asof_time || m5_t >= m5_forming_open)` استفاده می‌شود تا تضمین شود `ClosedBar + 299 <= asof_time` و هرگز `shift=0` انتخاب نگردد.
   - **تأیید روی داده واقعی `FAM_R34B`:** از `7,237` سیگنال خام (`1,300` مورد دقیقاً روی مرزهای `:04/:09/.../:59`)، **`{r34['M5_Boundary_04_09_Exact']}`** دقیقاً مطابق پیش‌بینی بود، **`0`** کندل باز رخ داد و حداکثر اختلاف `M5_Dir_RSISlope5` نسبت به `RX_Features` برابر **`{r34['M5_RSISlope5_MaxAbsDiff']:.2e}`** بود (**`0/6,341` فلیپ در `B1` و `B3`**).
2. **ممیزی `M1` ATR (`shift=1`) و کشف جنایی دقت `B4`:**
   - در کل `7,237` سیگنال خام، `M1 ClosedBar == SignalBarTime` (`0` خطا) و `0` کندل باز بوده است. در `Fix1` شرط سخت‌گیرانه `(m1_t1 + 59) <= asof_time && m1_t1 < m1_t0` اضافه شد.
   - **کشف مهم مهندسی (`DEF-02`):** ستون `M1_ATR` در `RX_Features` (که آموزش فاز ۴ روی آن انجام شد) با `DoubleToString(..., 2)` گرد شده بود (حداکثر خطای گرد کردن `±0.005`)، اما در MT5 تابع `iATR` عدد `double` کامل را برمی‌گرداند. مقایسه کامل روی `6,341` ستاپ نشان داد:
     - حداکثر اختلاف `|ΔZ_B4|` برابر **`{r34['B4_FullPrec_iATR_vs_RX2dec_MaxAbsDiff_Z']:.6f}`** است.
     - دقیقاً **`{r34['B4_FullPrec_iATR_vs_RX2dec_Flips_6341']}` ستاپ از `6,341` (`0.205%`)** در آستانه `B4@70%` (`-3.955958`) بین `ALLOW` و `REJECT` تغییر وضعیت می‌دهند (`12 TP` و `1 STOP`؛ در بازه OOS `2018–2026.02.02` دقیقاً `8` ستاپ، همگی `TP` با خالص `+2 TP` و `0` تغییر در `STOP`).
     - مطابق قید پروژه، **فرمول و آستانه فریز‌شده `B4` تغییر داده نشد**؛ `ATR_M1` در `Fix1` با **۸ رقم اعشار** ثبت می‌شود و فهرست کامل هر ۱۳ ستاپ در فایل `FAM_Phase_5_0V_B4_ATR_Precision_Audit.csv` ارائه شده است.
3. **ستون‌های تایم‌استمپ افزوده‌شده به CSV در `Fix1`:** `M5_Bar1Time`، `M5_Bar6Time`، `M1_Bar1Time`، `Gann_M15_LastBarTime` و `Gann_M15_BarsUsed`.

---

### محور ۳: بررسی Warmup گن (`25` در برابر `1200` کندل)

- در تابع پایه `GannComputeFanForRates` (`FAM_Research_3_6B_fix2_PNG.mq5`، خط `21208`) دقیقاً نوشته شده است: `if(n < 25) return false;` و `int s = MathMax(0, n - 1 - lb);`. بنابراین نسخه آموزش/پژوهش دقیقاً با حداقل `25` کندل کار کرده است.
- روی تاریخچه واقعی ۲۰۱۴ (`m1_ohlc_2014.pkl` + `GannSignal.csv`):
  - سیگنال با `< 25` کندل: **`{gn['Warmup_LT_25_Bars']}`**.
  - سیگنال با `< 1200` کندل: **`{gn['Warmup_LT_1200_RawSignals']}` سیگنال خام** (`{gn['Warmup_LT_1200_ExecutedSetups']}` ستاپ اجراشده، از `{gn['First_Signal_M15_Bars'][0]}` با `{gn['First_Signal_M15_Bars'][1]}` کندل تا `{gn['Last_LT1200_Signal_M15_Bars'][0]}` با `{gn['Last_LT1200_Signal_M15_Bars'][1]}` کندل).
  - نتیجه کل `{gn['Warmup_LT_1200_ExecutedSetups']}` ستاپ اجراشده در بازه warmup: **`20 TP` و `0 STOP`**.
- **تصمیم مهندسی:** سیاست `min=25` برای حفظ ۱۰۰٪ هم‌ارزی پژوهشی **تغییر داده نشد** و ستون `Gann_M15_BarsUsed` برای هر سیگنال در CSV ثبت می‌شود تا در صورت نیاز، تحلیل حساسیت پس‌از‌بک‌تست به‌راحتی با فیلتر `Gann_M15_BarsUsed >= 1200` انجام شود.

---

### محور ۴: یکپارچگی `SetupID` (`g_next_setup_id`)

ردیابی کامل مسیر اجرا در `FAM_Research_3_6B_fix2_PNG.mq5`:
1. در `ReferenceHandleSignal`، متغیر `p5_pre_setup_id = g_next_setup_id` پیش از فراخوانی `OpenReferenceTrade(...)` ذخیره می‌شود.
2. `OpenReferenceTrade` ابتدا `PlaceEntry(...)` را اجرا می‌کند:
   - اگر `PlaceEntry` شکست بخورد (مانند ۲ رویداد `OPEN_RETURN_FALSE` در rollover)، تابع پیش از صدا زدن `CreateSetupWithPrediction` برمی‌گردد؛ **`g_next_setup_id` تغییر نمی‌کند** (`post == pre`).
   - اگر `PlaceEntry` موفق شود، `CreateSetupWithPrediction` اجرا شده و `id = g_next_setup_id++` تخصیص می‌یابد و در `g_setups[]` ثبت می‌شود.
   - سپس `ReferenceSyncFirstFill` ممکن است به دلیل عدم Fill (یا پاسخ غیرمنتظره بروکر) شکست بخورد و `s.is_active = false` کند و `OpenReferenceTrade` مقدار `false` برگرداند، **در حالی که `g_next_setup_id` قبلاً افزایش یافته است** (`ALLOCATED_UNFILLED`)!
3. در **`Fix1`**، پس از بازگشت `OpenReferenceTrade`، وجود آیدی در آرایه از طریق تابع موجود پایه `FindSetupIndexById(p5_pre_setup_id)` بررسی می‌شود:
   - `opened_ok && idx >= 0 && g_setups[idx].is_active` → **`OPENED`** (`SetupID = p5_pre_setup_id`)
   - `opened_ok && idx >= 0 && !g_setups[idx].is_active` → **`OPENED_AWAITING_FILL`** (`SetupID = p5_pre_setup_id`)
   - `!opened_ok && post > pre && idx >= 0` → **`ALLOCATED_UNFILLED`** (`SetupID = p5_pre_setup_id`، شمارش در `g_p5_cnt_allocated_unfilled` و `ExecutionFailed`)
   - `!opened_ok && post == pre` → **`EXECUTION_FAILED`** (`SetupID = -1`، شمارش در `ExecutionFailed`)
4. **اثبات تاریخی روی `RX_Features`:** در کل بازه پایه (`6,341` ستاپ)، `SetupID`ها دقیقاً `1..6341` بدون حتی یک حفره (`Missing = {acc['Missing_SetupIDs_1_to_6341']}`) هستند و هر ۲ شکست در `PlaceEntry` رخ داده‌اند (`EXECUTION_FAILED` بدون مصرف ID).

---

### محور ۵: حسابداری سیگنال و معادلات آشتی دقیق

در `FAM_Research_5_0_Fix1.mq5` هر ۱۰ شمارنده مستقل در هر مسیر خروج `ReferenceHandleSignal` به‌روزرسانی می‌شوند و ۳ معادله آشتی به‌صورت خودکار در `P5_LogSummary` ارزیابی می‌گردند:

1. **معادله ۱ (آشتی مسیرهای پیش‌اجرا):**
   `RawSignals = DirectionBlocked + SessionBlocked + ConcurrencyBlocked + R33Rejected + FilterRejected + InvalidRejected + GateAllowed`
2. **معادله ۲ (آشتی اجرای سفارش):**
   `GateAllowed = OpenedSetups + ExecutionFailed`
3. **معادله ۳ (آشتی ثبت CSV):**
   `RowsWritten + WriteErrors = RawSignals`

**تأیید دقیق روی `FAM_R33` تاریخچه پایه (`T00` با `mode=OFF`):**
- `RawSignals = {acc['RawSignals']:,}`
- `DirectionBlocked = {acc['DirectionBlocked']}` | `SessionBlocked = {acc['SessionBlocked']}` | `ConcurrencyBlocked = {acc['ConcurrencyBlocked']:,}` | `R33Rejected = {acc['R33Rejected']}` | `FilterRejected = 0` | `InvalidRejected = 0`
- **`GateAllowed = {acc['GateAllowed']:,}`** (اصلاح خطای عدد `6,341` در راهنمای `5.0`)
- **`OpenedSetups = {acc['OpenedSetups']:,}`** و **`ExecutionFailed = {acc['ExecutionFailed']}`**:
  1. `2017.11.06 23:58:00` (`DecisionTime: 2017.11.06 23:59:00`, `BUY`) — رد بروکر در دقیقه rollover
  2. `2025.07.15 23:58:00` (`DecisionTime: 2025.07.15 23:59:00`, `SELL`) — رد بروکر در دقیقه rollover

---

### محور ۶: جداسازی خروجی و ممیزی تداخل فایل‌ها

- **خروجی Phase 5:** نام فایل به `Phase5_SignalGate_<RunID>.csv` (`28` ستون) تغییر یافت؛ هر فایل `.set` دارای برچسب اختصاصی `inp_p5_run_tag` (`T00_Baseline` تا `T09_Gann_Parity_70`) است و `RunID` از ترکیب برچسب، حالت، نماد، زمان اجرا، `GetTickCount64` و عدد تصادفی ساخته می‌شود؛ بنابراین بازنویسی خروجی عملاً غیرممکن است.
- **ممیزی `152` محل `FileOpen` در اکسپرت پایه:** فایل‌های `FAM_R33_*`، `FAM_R34B_*` و `FAM_MT5Research_*_GannSignal.csv` به دلیل وجود timestamp/seed در نام فایل یکتا هستند، **اما سه دسته فایل پایه نام ایستا یا نیمه‌ثابت دارند** و در صورت اجراهای پی‌درپی روی همان بازه شروع (`start_time`) همدیگر را بازنویسی می‌کنند:
  1. `RX_<Symbol>_RX_<StartTime>_<Symbol>_Features.csv`
  2. `PositionOpenDataset_<Symbol>.csv`
  3. `Step1_OutcomeComparison_<Symbol>.csv`
  - **دستورالعمل الزامی:** پس از پایان هر اجرای MT5، کل پوشه `MQL5/Files` باید به پوشه اختصاصی آن اجرا آرشیو و سپس پاک‌سازی شود (در `FAM_Phase_5_0V_Backtest_Instructions_FA.md` گام‌به‌گام درج شده است).

---

### محور ۷: جداسازی سه‌مسیره پروتکل بک‌تست

با اثبات جنایی اینکه هیچ داده‌ای پس از **`2026.02.02 09:13:00`** در فاز `4.3` یا `4.3-V` دیده نشده است (`OK-05`)، پروتکل بک‌تست بدون هرگونه اختلاط به ۳ مسیر تفکیک شد:
- **مسیر A — بازتولید پایه (`Baseline Reproduction`):** فقط `T00` روی `2014.01.01–2026.08.21` برای اثبات هم‌ارزی کامل با لاگ `20261223.log` (`6,341` ستاپ، `2` شکست rollover، `ReconcileOK=1`).
- **مسیر B — بک‌تست تاریخی (`Historical Development & Prior-OOS`):** همه `T00..T09` دقیقاً روی `2014.01.01–2026.02.02` با تفکیک گزارش `Dev (2014–2017)` و `Prior-OOS (2018–2026.02.02)`.
- **مسیر C — ارزیابی دست‌نخورده (`Untouched Forward Evaluation`):** همه `T00..T09` با موجودی تازه `$10,000` روی **`2026.02.03–2026.08.21`** با **ممنوعیت مطلق ادغام نتایج با مسیر B** و **ممنوعیت مطلق تغییر آستانه‌ها/ضرایب پس از مشاهده نتایج C**.

---

### محور ۸: کنترل‌های تکمیلی، ممیزی استاتیک و آزمون‌های خصمانه

نتایج خروجی اسکریپت‌های تکرارپذیر `01_build_fix1_ea_and_sets.py`، `02_adversarial_audit_and_unit_tests.py` و `03_historical_forensic_verification.py`:
- **حجم تغییر کد (`Diff`):**
  - نسبت به `FAM_Research_3_6B_fix2_PNG.mq5` (`{BUILD_META['base_lines']:,}` خط): **`+{BUILD_META['diff_vs_base']['added']} / -{BUILD_META['diff_vs_base']['removed']}`** خط (`FAM_Phase_5_0_Fix1_vs_Base_3_6B.patch`)
  - نسبت به `FAM_Research_5_0_SignalQuality.mq5` (`{BUILD_META['p50_lines']:,}` خط): **`+{BUILD_META['diff_vs_5_0']['added']} / -{BUILD_META['diff_vs_5_0']['removed']}`** خط (`FAM_Phase_5_0_Fix1_vs_5_0.patch`)
- **ممیزی استاتیک MQL5 (`02_fix1_audit_and_unit_tests.json`):**
  - توازن آکولاد و پرانتز در کل `{sa['total_lines']:,}` خط: **`PASS`** (`braces=0`, `parens=0`)
  - توابع بحرانی هسته بدون تغییر بایت‌به‌بایت: **`{sa['critical_functions_immutable']['count']}/{sa['critical_functions_immutable']['count']} PASS`**
  - تداخل نام شناسه `P5_*`/`inp_p5_*`/`g_p5_*` با پایه: **`0`**
  - توابع کمکی بدون ارجاع: **`0`**
  - هر `10/10` قید مهندسی `Fix1` (`DEF-01..06` + Live-block): **`PASS`**
  - تطبیق تمام ۱۰ فایل `.set` با لاگ مرجع `20261223.log`: **`220/220` دقیق** و `223/223` یکسان میان `T00..T09`.
- **تست‌های واحد خصمانه آینه‌ای پایتون (Python Spec-Mirror — نه اجرای واقعی MQL5!):**
  - **`{ut['passed']}/{ut['total']} PASSED`**: پوشش مرز دقیقه، مرز `M15` (`:14/:15/:29/:30`), کندل `M1` در حال تشکیل، `M15` در حال تشکیل بدون `M1` بسته (`INVALID_GANN_FORMING_M15_UNREBUILT`)، گپ آخر هفته، تأخیر تأیید چنددقیقه‌ای، مرز `M5` (`:04/:09/:59`)، ترتیب معکوس `M5`، بسته نبودن `M1` برای ATR، بررسی ۴ حالت `SetupID` (`OPENED`, `OPENED_AWAITING_FILL`, `ALLOCATED_UNFILLED`, `EXECUTION_FAILED`)، هر ۳ معادله آشتی، خطای نوشتن CSV و شکست هدر، بقای حالت `OFF` هنگام شکست فایل/اندیکاتور، یکتایی `RunID` و صحت فرمول فریز‌شده `B1/B3/B4`.

---

## ۴. چک‌لیست الزامی پیش از بک‌تست‌های طولانی MT5

1. کامپایل `FAM_Research_5_0_Fix1.mq5` در **MetaEditor** با `0 errors` و `0 warnings` (نخستین گام واقعی MQL5).
2. اجرای **مسیر A (`T00_Baseline.set`)** و بررسی خط `P5_SUMMARY` در ژورنال MT5:
   - `ReconcileOK=1` و `WriteErrors=0` و `HeaderWriteError=0`
   - `Raw=7237`, `ConcurBlk=894`, `GateAllowed=6343`, `Opened=6341`, `ExecFail=2`, `AllocUnfilled=0`
3. تنها در صورت عبور ۱۰۰٪ از گام ۱ و ۲، اجرای **مسیر B** و سپس **مسیر C** با آرشیو کامل `MQL5/Files` پس از هر اجرا.
"""
    AUDIT_MD.write_text(md, encoding="utf-8")


def write_backtest_instructions() -> None:
    md = """# دستورالعمل بازنگری‌شده اجرای بک‌تست MT5 — FAM Phase 5.0-V (`FAM_Research_5_0_Fix1`)

این سند جایگزین دستورالعمل فاز `5.0` برای اجرای بک‌تست‌های واقعی MT5 با اکسپرت اصلاح‌شده **`FAM_Research_5_0_Fix1.mq5`** است. تمامی ضرایب مدل و آستانه‌های فریز‌شده فاز `4.3-V` بدون کوچک‌ترین تغییری حفظ شده‌اند.

---

## ۱. پیش‌نیازهای اجباری (یک‌بار پیش از شروع)

1. **کامپایل واقعی در MetaEditor:**
   - فایل `FAM_Research_5_0_Fix1/FAM_Research_5_0_Fix1.mq5` را در پوشه `MQL5/Experts/` کپی و در **MetaEditor** کامپایل کنید.
   - شرط ورود به بک‌تست: **`0 errors`**. (تست‌های مخزن پایتونی بوده و جایگزین کامپایل MetaEditor نیستند.)
2. **تنظیمات ثابت Strategy Tester (یکسان برای تمام مسیرها):**
   - **Broker / Server:** `LiteFinance-MT5-Demo` (حساب Hedging)
   - **Symbol / Timeframe:** `XAUUSD` | `M1`
   - **Modeling:** `Every tick based on real ticks`
   - **Deposit / Leverage / Currency:** `$10,000` | `1:100` | `USD`
   - **Delay / Commission / Spread:** دقیقاً مطابق اجرای مرجع `20261223.log` (بدون تغییر)
3. **قانون حیاتی آرشیو فایل‌ها (`DEF-05`):**
   - خروجی گیت فاز ۵ اکنون نام یکتای `Phase5_SignalGate_<RunID>.csv` دارد و بازنویسی نمی‌شود؛ **اما** اکسپرت پایه فایل‌های ایستا (`RX_*_Features.csv`, `PositionOpenDataset_XAUUSD.csv`, `Step1_OutcomeComparison_XAUUSD.csv`) تولید می‌کند.
   - **پس از پایان هر اجرا (T00..T09)، کل محتوای پوشه `MQL5/Files` و گزارش HTML/XML و لاگ ژورنال MT5 را به یک پوشه اختصاصی منتقل و `MQL5/Files` را برای اجرای بعدی خالی کنید.**

---

## ۲. جدول ۱۰ فایل `.set` نهایی (`FAM_Research_5_0_Fix1/sets/`)

| کد | فایل `.set` | `inp_p5_run_tag` | `inp_p5_filter_mode` | `inp_p5_gann_mode` | `inp_p5_threshold` | توضیح |
|---|---|---|---|---|---|---|
| **T00** | `T00_Baseline.set` | `T00_Baseline` | `0 (OFF)` | `0 (M1_REBUILD)` | `-0.221700` *(غیرفعال)* | بازتولید پایه ۱۰۰٪ بدون فیلتر |
| **T01** | `T01_RSI_30.set` | `T01_RSI_30` | `1 (B1: RSI)` | `0 (M1_REBUILD)` | `<= -1.318500` | `M5_Dir_RSISlope5` پوشش ~30% |
| **T02** | `T02_RSI_50.set` | `T02_RSI_50` | `1 (B1: RSI)` | `0 (M1_REBUILD)` | `<= -0.759700` | `M5_Dir_RSISlope5` پوشش ~50% |
| **T03** | `T03_RSI_70.set` | `T03_RSI_70` | `1 (B1: RSI)` | `0 (M1_REBUILD)` | `<= -0.221700` | `M5_Dir_RSISlope5` پوشش ~70% |
| **T04** | `T04_RSI_80.set` | `T04_RSI_80` | `1 (B1: RSI)` | `0 (M1_REBUILD)` | `<= +0.110600` | `M5_Dir_RSISlope5` پوشش ~80% |
| **T05** | `T05_RSI_Gann_50.set` | `T05_RSI_Gann_50` | `2 (B3: Logit)` | `0 (M1_REBUILD)` | `<= -4.161084` | `Logit(S, Gann)` پوشش ~50% |
| **T06** | `T06_RSI_Gann_70.set` | `T06_RSI_Gann_70` | `2 (B3: Logit)` | `0 (M1_REBUILD)` | `<= -3.917483` | `Logit(S, Gann)` پوشش ~70% *(کاندید اصلی)* |
| **T07** | `T07_RSI_Gann_80.set` | `T07_RSI_Gann_80` | `2 (B3: Logit)` | `0 (M1_REBUILD)` | `<= -3.800858` | `Logit(S, Gann)` پوشش ~80% |
| **T08** | `T08_RSI_Gann_ATR_70.set` | `T08_RSI_Gann_ATR_70` | `3 (B4: Logit+ATR)` | `0 (M1_REBUILD)` | `<= -3.955958` | `Logit(S, Gann, ln(ATR%))` پوشش ~70% *(مشروط)* |
| **T09** | `T09_Gann_Parity_70.set` | `T09_Gann_Parity_70` | `2 (B3: Logit)` | `1 (CLOSED_M15_ONLY)` | `<= -3.917483` | آزمون حساسیت گن فقط با کندل بسته `M15` |

> **نکته شفافیت `T08 (B4)`:** به دلیل دقت کامل `iATR` در MT5 در برابر گرد شدن ۲-رقمی `M1_ATR` در `RX_Features`، حداکثر `13` ستاپ مرزی از `6,341` (`0.205%`) ممکن است در مرز `-3.955958` تغییر وضعیت دهند (فهرست دقیق در `FAM_Phase_5_0V_B4_ATR_Precision_Audit.csv`). `ATR_M1` با `8` رقم اعشار در فایل `Phase5_SignalGate_<RunID>.csv` ثبت می‌شود.

---

## ۳. اجرای سه‌مسیره بدون اختلاط نتایج (`Track A / B / C`)

### مسیر A — بازتولید پایه (`Baseline Reproduction Gate`) — **اجباری پیش از مسیرهای B و C**
- **بازه زمانی:** `2014.01.01` تا `2026.08.21` (دقیقاً مطابق اجرای مرجع `20261223.log`)
- **فایل `.set`:** فقط **`T00_Baseline.set`**
- **معیار عبور قطعی (از خط `P5_SUMMARY` در ژورنال MT5 و گزارش MT5):**
  1. `ReconcileOK=1` و `WriteErrors=0` و `HeaderWriteError=0`
  2. `Raw=7237` | `DirBlk=0` | `SessBlk=0` | `ConcurBlk=894` | `R33Rej=0` | `FiltRej=0` | `InvRej=0`
  3. **`GateAllowed=6343`** | **`Opened=6341`** | **`ExecFail=2`** | `AllocUnfilled=0`
  4. توقف حساب (`Stop Out`) در `2026.02.02 09:31:00` و تطابق کامل سود/زیان خالص (`-$10,001.37`) و تعداد ستاپ‌ها (`6,341`) با اجرای مرجع `FAM_Research_3_6B_fix2_PNG.mq5`.
- **در صورت عدم تطابق حتی ۱ ستاپ در مسیر A، مسیرهای B و C را شروع نکنید و لاگ `Phase5_SignalGate_<RunID>.csv` را بررسی کنید.**

---

### مسیر B — بک‌تست تاریخی (`Historical Development & Prior-OOS Backtest`)
- **بازه زمانی:** **`2014.01.01` تا `2026.02.02`** (دقیقاً همان بازه تاریخی بررسی‌شده در فاز `4.3` و `4.3-V`)
- **فایل‌های `.set`:** هر ۱۰ فایل **`T00` تا `T09`** (با آرشیو کامل `MQL5/Files` پس از هر اجرا)
- **ساختار گزارش‌دهی اجباری:**
  - نتایج هر `.set` باید در تحلیل پس‌از‌اجرا به دو زیربازه تفکیک شود:
    - **`Dev` (`2014.01.01 – 2017.12.31`)** — فقط برای بررسی هم‌ارزی با آموزش
    - **`Prior-OOS` (`2018.01.01 – 2026.02.02`)** — برای بررسی اثر واقعی در MT5 (پویایی استپ‌ها، هم‌زمانی بازشدن ستاپ‌ها پس از حذف سیگنال‌های بد، افت سرمایه واقعی و بقا)
  - برای هر اجرا، `ReconcileOK=1` و `WriteErrors=0` در `P5_SUMMARY` را چک کنید.
  - یادداشت: این بازه قبلاً در فاز ۴ برای ارزیابی مدل‌ها بررسی شده است، بنابراین نباید به عنوان «آزمون آینده‌نگر کاملاً جدید» معرفی شود.

---

### مسیر C — ارزیابی کاملاً دست‌نخورده (`Untouched Forward Evaluation`)
- **اثبات صلاحیت:** ممیزی جنایی فاز `5.0-V` ثابت کرد هیچ سیگنالی پس از `2026.02.02 09:13:00` هرگز در فاز `4.3` یا `4.3-V` مشاهده یا در انتخاب مدل استفاده نشده است.
- **بازه زمانی:** **`2026.02.03` تا `2026.08.21`** (موجودی اولیه تازه `$10,000`؛ MT5 به‌صورت خودکار تاریخچه کافی قبل از `2026.02.03` را برای Warmup اندیکاتورها و گن `1200` کندل `M15` بارگذاری می‌کند — پس از اجرا مقدار `Gann_M15_BarsUsed >= 1200` را در CSV تأیید کنید!)
- **فایل‌های `.set`:** هر ۱۰ فایل **`T00` تا `T09`** (با آرشیو مستقل در پوشه جداگانه `TrackC_Untouched/`)
- **قوانین علمی غیرقابل‌نقض برای مسیر C:**
  1. **هرگز** آمار مسیر C را با آمار مسیر B در یک جدول واحد جمع نزنید؛ گزارش مسیر C باید کاملاً مستقل باشد.
  2. **هرگز** پس از مشاهده نتایج مسیر C، آستانه‌ها یا ضرایب را تغییر ندهید (در غیر این صورت بازه دست‌نخورده آلوده می‌شود).
  3. توجه به اندازه نمونه: بازه `~6.5` ماهه دارای تعداد ستاپ محدودتر و احتمال وقوع استاپ‌های کم‌تر است؛ بنابراین تفسیر نتایج مسیر C باید به همراه فاصله اطمینان و نرخ استاپ/سود واقعی نسبت به `T00` در همان بازه انجام شود.

---

## ۴. چک‌لیست کنترل سلامت هر فایل `Phase5_SignalGate_<RunID>.csv`

پس از هر اجرا در مسیرهای A، B و C موارد زیر را کنترل کنید:
- [ ] `ReconcileOK=1` در خط `P5_SUMMARY` ژورنال MT5
- [ ] `WriteErrors=0` و `HeaderWriteError=0`
- [ ] تعداد سطرهای داده در CSV برابر دقیق `RawSignals` در `P5_SUMMARY` (تعداد کل خطوط فایل = `RawSignals + 1`)
- [ ] نبود هیچ `INVALID_GANN_FORMING_M15_UNREBUILT` یا `INVALID_*` غیرمنتظره (و بررسی دقیق علت هر مورد `INVALID_*` در صورت وقوع)
- [ ] در مسیر C: تمامی سطرها دارای `Gann_M15_BarsUsed >= 1200`
- [ ] در مسیرهای فیلتردار (`T01..T09`): کنترل مقادیر `M5_Bar1Time`، `M1_Bar1Time` و `Gann_M15_LastBarTime` در نمونه تصادفی برای اطمینان از `ClosedBar <= AsOfTime`.
"""
    GUIDE_MD.write_text(md, encoding="utf-8")


def write_manifest() -> int:
    files = sorted(
        p for p in PKG.rglob("*")
        if p.is_file()
        and p != MANIFEST_CSV
        and "__pycache__" not in p.parts
        and p.suffix != ".pyc"
    )
    rows = []
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        rows.append((rel, p.stat().st_size, sha256_file(p)))
    with MANIFEST_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["relative_path", "bytes", "sha256"])
        w.writerows(rows)
    return len(rows)


def main() -> None:
    write_audit_report()
    write_backtest_instructions()
    n = write_manifest()
    print(f"[04] Wrote {AUDIT_MD.name} ({AUDIT_MD.stat().st_size:,} bytes)")
    print(f"[04] Wrote {GUIDE_MD.name} ({GUIDE_MD.stat().st_size:,} bytes)")
    print(f"[04] Wrote {MANIFEST_CSV.name} ({n} files hashed)")


if __name__ == "__main__":
    main()
