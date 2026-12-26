# پروتکل نهایی اجرای ۵ بک‌تست MT5 و ایزوله‌سازی آرشیو FILE_COMMON (Stage 4.1)

> **وضعیت اجرایی:** آماده اجرا در MetaTrader 5 (هیچ بک‌تستی در این مرحله اجرا نشده است).  
> **هدف:** اجرای ۵ نسخه پژوهشی (`R0_CONTROL`, `R1_M14`, `R2_M14_NO_DBPS`, `R3_S01`, `R4_M15_ADX_ONLY`) در شرایط **۱۰۰٪ یکسان، پین‌شده و عاری از اختلاط فایل‌های `FILE_COMMON`**.

---

## ۱. تنظیمات قطعی و قفل‌شده Strategy Tester (مورد ۱ ممیزی)

تمامی ۵ اجرا **الزاماً** باید با تنظیمات زیر (قفل‌شده در ۵ فایل `tester_ini/*.ini`) اجرا شوند:

| پارامتر MT5 Strategy Tester | مقدار اجباری و قفل‌شده | وضعیت در Validator v4.1 |
|---|---|---|
| **Expert** | `FAM_Stage4\FAM_Stage4_Research_Filters.ex5` (**Release Build ONLY** — هرگز Debug نباشد!) | Fail-Closed در برابر Debug Build |
| **Symbol** | `XAUUSD` | Fail-Closed |
| **Period** | `M1` | Fail-Closed |
| **Modeling** | `Every tick based on real ticks` (`Model=4`) | Fail-Closed |
| **FromDate** | **`2014.01.01`** | Fail-Closed |
| **ToDate** | **`2026.08.21`** | Fail-Closed |
| **Forward** | **`No` (`ForwardMode=0`)** | Fail-Closed در برابر هرگونه Forward != 0 |
| **Deposit / Currency / Leverage** | `100000` / `USD` / `1:100` | Fail-Closed |
| **ExecutionMode / Optimization** | `0` (Zero artificial delay) / `0` (Disabled) | Fail-Closed |
| **Invalid Feature Policy** | `P5_INVALID_REJECT (0)` (در هر ۵ فایل `.set`) | Fail-Closed |

---

## ۲. فایل‌های ورودی ثابت و بدون تغییر (مورد ۱۲ ممیزی)

- **سورس واحد MQL5 (بدون تغییر نسبت به Stage 4):**
  - مسیر در مخزن: `FAM_Stage4_MT5_Research_Builds/src/FAM_Stage4_Research_Filters.mq5`
  - `SHA-256`: `6cb35d8d846548bbab8c138aec4dd7cc1e9e4b2940a51cd0fea4a7a23c724589`
  - **کامپایل در MetaEditor64:** یک‌بار با گزینه استاندارد **Compile (F7 / Release)** کامپایل کنید (هرگز گزینه Start Debugging / F5 را نزنید). مطمئن شوید خروجی `0 errors` است و در Tester Journal عبارت `is a debug version` وجود ندارد.
- **۵ فایل `.set` ثابت و بدون تغییر:**
  1. `FAM_Stage4_MT5_Research_Builds/sets/R0_CONTROL.set` (`SHA-256: 1abf8b7a...`)
  2. `FAM_Stage4_MT5_Research_Builds/sets/R1_M14.set` (`SHA-256: add67b9b...`)
  3. `FAM_Stage4_MT5_Research_Builds/sets/R2_M14_NO_DBPS.set` (`SHA-256: 30f14c7f...`)
  4. `FAM_Stage4_MT5_Research_Builds/sets/R3_S01.set` (`SHA-256: 30bbd2d9...`)
  5. `FAM_Stage4_MT5_Research_Builds/sets/R4_M15_ADX_ONLY.set` (`SHA-256: e439999d...`)
- **۵ فایل قالب Strategy Tester `.ini` (جدید در Stage 4.1 — قفل‌شده روی `2014.01.01` تا `2026.08.21` با `ForwardMode=0`):**
  1. `FAM_Stage4_1_PreBacktest_Fix/tester_ini/R0_CONTROL_tester.ini`
  2. `FAM_Stage4_1_PreBacktest_Fix/tester_ini/R1_M14_tester.ini`
  3. `FAM_Stage4_1_PreBacktest_Fix/tester_ini/R2_M14_NO_DBPS_tester.ini`
  4. `FAM_Stage4_1_PreBacktest_Fix/tester_ini/R3_S01_tester.ini`
  5. `FAM_Stage4_1_PreBacktest_Fix/tester_ini/R4_M15_ADX_ONLY_tester.ini`

---

## ۳. قانون طلایی ایزوله‌سازی خروجی‌ها و جلوگیری از بازنویسی `FILE_COMMON` (مورد ۱۱ ممیزی)

### چرا اجرای پشت‌سرهم بدون آرشیو خطای کشنده است؟
اگرچه فایل `Phase5_SignalGate_<RunID>.csv` نام یکتای مختص هر نسخه دارد، اما فایل‌های خروجی هسته پژوهشی دست‌نخورده در پوشه مشترک `%APPDATA%\MetaQuotes\Terminal\Common\Files\` نام ثابت دارند:
- `RX_XAUUSD_Features.csv`
- `RX_XAUUSD_Labels.csv`
- `RX_XAUUSD_Manifest.json`
- `RX_XAUUSD_SetupLifecycleEvents.csv`
- `FAM_R33_XAUUSD.csv` (و فایل‌های `FAM_R34B_*` / `FAM_R35*` / `MarketEdge_*`)

در نتیجه، اگر پس از اتمام `R0_CONTROL` بلافاصله `R1_M14` را اجرا کنید، فایل‌های `RX_XAUUSD_Features.csv` و `RX_XAUUSD_Labels.csv` مربوط به `R0_CONTROL` **بازنویسی (Overwrite)** و برای همیشه نابود می‌شوند!

### روش اجباری: «یک اجرا ← بلافاصله آرشیو و پاک‌سازی `Common\Files` ← اجرای بعدی»

پیش از شروع اولین اجرا (`R0_CONTROL`)، مطمئن شوید در پوشه `Common\Files` هیچ فایل قدیمی از `Phase5_SignalGate_*.csv` یا `RX_XAUUSD_*` باقی نمانده است. سپس برای **هر نسخه به ترتیب زیر** عمل کنید:

1. **اجرای نسخه در MT5 Strategy Tester** (با `.set` و `.ini` متناظر؛ `2014.01.01` تا `2026.08.21`، `Forward=No`).
2. **ذخیره گزارش رسمی MT5 Strategy Tester** (برای مورد ۸ ممیزی — تفکیک Official Equity DD از Estimated EqDD):
   - در تب `Backtest` راست‌کلیک ← `Report` ← ذخیره هر دو فرمت **HTML (`.htm`)** و در صورت تمایل **Open XML (`.xml`)** با نام نسخه (مثلاً `R0_CONTROL.htm`).
   - همچنین لاگ همان روز را از پوشه `Tester\logs\YYYYMMDD.log` کپی کنید.
3. **اجرای فوری اسکریپت آرشیو PowerShell (`scripts\archive_stage4_mt5_run.ps1`):**

```powershell
# مثال پس از پایان اجرای R0_CONTROL:
.\FAM_Stage4_1_PreBacktest_Fix\scripts\archive_stage4_mt5_run.ps1 `
    -BuildName R0_CONTROL `
    -ArchiveRoot "D:\FAM_Stage4_MT5_Archives" `
    -Mt5ReportPath "D:\MT5\Reports\FAM_Stage4\R0_CONTROL\R0_CONTROL.htm" `
    -TesterLogPath "D:\MT5\Tester\logs\20261215.log"
```

این اسکریپت به‌صورت **Fail-Closed**:
- بررسی می‌کند دقیقاً **یک** فایل `Phase5_SignalGate_*<BuildName>*.csv` در `Common\Files` موجود باشد و هیچ فایل مربوط به نسخه دیگری آنجا نباشد.
- همه فایل‌های `Phase5_SignalGate_*.csv`، `RX_*`، `FAM_*`، `MarketEdge_*` و غیره را به پوشه اختصاصی `D:\FAM_Stage4_MT5_Archives\<BuildName>\common_files\` **منتقل (Move)** می‌کند تا `Common\Files` برای اجرای بعدی **۱۰۰٪ پاک** شود.
- گزارش رسمی HTML/XML و لاگ Tester را در `D:\FAM_Stage4_MT5_Archives\<BuildName>\mt5_reports\` کپی می‌کند.
- فایل `ARCHIVE_SHA256_MANIFEST.csv` و `archive_metadata.json` را برای همان نسخه قفل و ثبت می‌کند.

سپس همین چرخه را به ترتیب برای `R1_M14`، `R2_M14_NO_DBPS`، `R3_S01` و `R4_M15_ADX_ONLY` تکرار کنید تا ساختار آرشیو زیر ساخته شود:

```text
D:\FAM_Stage4_MT5_Archives\
├── R0_CONTROL\      (common_files\ + mt5_reports\ + ARCHIVE_SHA256_MANIFEST.csv)
├── R1_M14\          (common_files\ + mt5_reports\ + ARCHIVE_SHA256_MANIFEST.csv)
├── R2_M14_NO_DBPS\  (common_files\ + mt5_reports\ + ARCHIVE_SHA256_MANIFEST.csv)
├── R3_S01\          (common_files\ + mt5_reports\ + ARCHIVE_SHA256_MANIFEST.csv)
└── R4_M15_ADX_ONLY\ (common_files\ + mt5_reports\ + ARCHIVE_SHA256_MANIFEST.csv)
```

---

## ۴. اجرای Validator v4.1 پس از تکمیل هر ۵ بک‌تست واقعی

پس از آرشیو کامل هر ۵ نسخه، اعتبارسنجی یکپارچه (همراه با کشف خودکار هرگونه اختلاط/بازنویسی فایل بین اجراها، تطبیق واقعی MQL5، تفکیک `EOT_OPEN`، محاسبه `CloseDT+SetupID` MaxDD، استخراج Official MT5 Equity DD، و محاسبه Freed Slot و `PreservedWins` واقعی) را با یک دستور اجرا کنید:

```bash
python3 FAM_Stage4_1_PreBacktest_Fix/validator/validate_stage4_1_prebacktest.py \
    --evaluate-mt5-suite \
    --archive-root /path/to/FAM_Stage4_MT5_Archives \
    --out-json /path/to/stage4_real_mt5_validation_verdict.json
```

> **تذکر مهم:** تنها پس از موفقیت (`overall_passed: true`) در این اجرای واقعی روی خروجی‌های MetaTrader 5 است که وضعیت `Real_MQL5_MT5_Parity_Status` از `PENDING_REAL_MT5_COMPILATION_AND_BACKTEST` به تأیید واقعی MQL5 تغییر می‌یابد.
