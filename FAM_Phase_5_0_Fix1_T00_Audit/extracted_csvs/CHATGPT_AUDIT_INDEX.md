# فهرست فایل‌های استخراج‌شده و قطعات متنی برای ممیزی مستقل (ChatGPT / Human Audit Index)

این پوشه شامل فایل‌های استخراج‌شده از `New1/Files.z01..Files.zip` (تأییدشده با `155/155 CRC32 PASS`) به صورت فایل‌های CSV مستقل و قطعات متنی کوچک (`<= 1.8 MB`، با تکرار سطر هدر در تمام قطعات) است تا بدون نیاز به دانلود آرشیو 172 مگابایتی یا ابزار بازگشایی Split-ZIP به‌طور مستقیم از GitHub قابل ممیزی باشند.

## ۱. فایل‌های مستقل ۱۰۰٪ کامل (`extracted_csvs/standalone/`)
| فایل | حجم (بایت) | پوشش |
|---|---|---|
| `extracted_csvs/standalone/FAM_R33_XAUUSD_M0_1388707200_7523.csv` | `1,947,323` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_SetupLifecycleEvents.csv` | `1,888,743` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R35D_XAUUSD_M0_1388707200_6637.csv` | `1,153,855` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv` | `1,065,614` | 100% COMPLETE |
| `extracted_csvs/standalone/Limits_FAM_R35C_XAUUSD_M0_1388707200_5994.csv` | `1,004,170` | 100% COMPLETE |
| `extracted_csvs/standalone/PositionOpenIndicatorStats_XAUUSD.csv` | `100,440` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R36B_FIX2_XAUUSD_1388707200_6992.csv` | `44,554` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_Manifest.json` | `8,251` | 100% COMPLETE |
| `extracted_csvs/standalone/PositionOpenSummary_XAUUSD.txt` | `5,758` | 100% COMPLETE |
| `extracted_csvs/standalone/MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` | `4,214` | 100% COMPLETE |
| `extracted_csvs/standalone/Step1_OutcomeComparison_Summary_XAUUSD.csv` | `2,422` | 100% COMPLETE |
| `extracted_csvs/standalone/ProfileStats_XAUUSD_D_FULL.csv` | `514` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_DatasetQualityReport.html` | `412` | 100% COMPLETE |

## ۲. فایل‌های بزرگ ۱۰۰٪ کامل تقسیم‌شده به قطعات کوچک (`extracted_csvs/chunks/`)
| دیتاست | تعداد قطعات | محدوده سطرها و فایل‌ها |
|---|---|---|
| **Phase5_SignalGate** (`100% کامل`, `7,637` سطر، `3.13 MB`) | `2` | `Phase5_SignalGate_part01.csv` (1..4268), `Phase5_SignalGate_part02.csv` (4269..7637) |
| **FAM_R35C** (`100% کامل`, `13,555` سطر، `3.04 MB`) | `2` | `FAM_R35C_part01.csv` (1..7825), `FAM_R35C_part02.csv` (7826..13555) |
| **StepPlacementResearch** (`100% کامل`, `13,555` سطر، `6.40 MB`) | `4` | `StepPlacementResearch_part01.csv` (1..3720), `StepPlacementResearch_part02.csv` (3721..7430), `StepPlacementResearch_part03.csv` (7431..11137), `StepPlacementResearch_part04.csv` (11138..13555) |
| **Step1_OutcomeComparison** (`100% کامل`, `3,499` سطر، `7.87 MB`) | `5` | `Step1_OutcomeComparison_part01.csv` (1..777), `Step1_OutcomeComparison_part02.csv` (778..1555), `Step1_OutcomeComparison_part03.csv` (1556..2331), `Step1_OutcomeComparison_part04.csv` (2332..3110), `Step1_OutcomeComparison_part05.csv` (3111..3499) |
| **GannSignal** (`100% کامل`, `45,822` سطر، `13.68 MB`) | `8` | `GannSignal_part01.csv` (1..5868), `GannSignal_part02.csv` (5869..11731), `GannSignal_part03.csv` (11732..17594), `GannSignal_part04.csv` (17595..23453), `GannSignal_part05.csv` (23454..29322), `GannSignal_part06.csv` (29323..35184), `GannSignal_part07.csv` (35185..41037), `GannSignal_part08.csv` (41038..45822) |
| **RX_Features** (`100% کامل`, `6,695` سطر، `25.74 MB`) | `15` | `RX_Features_part01.csv` (1..464), `RX_Features_part02.csv` (465..918), `RX_Features_part03.csv` (919..1372), `RX_Features_part04.csv` (1373..1826), `RX_Features_part05.csv` (1827..2280), `RX_Features_part06.csv` (2281..2735), `RX_Features_part07.csv` (2736..3189), `RX_Features_part08.csv` (3190..3643), `RX_Features_part09.csv` (3644..4097), `RX_Features_part10.csv` (4098..4551), `RX_Features_part11.csv` (4552..5005), `RX_Features_part12.csv` (5006..5460), `RX_Features_part13.csv` (5461..5915), `RX_Features_part14.csv` (5916..6369), `RX_Features_part15.csv` (6370..6695) |

## ۳. قطعات ممیزی استخراج‌شده از ۴ فایل فوق‌حجیم (`1.59 GB` خام)
> به دلیل محدودیت حجم مخزن گیت و سقف Snapshot، از ۴ فایل فوق‌حجیم (`20261224.log` 842 MB، `DivergenceCandidates.csv` 585 MB، `FAM_R34B` 113 MB، `PositionOpenDataset` 49 MB) برش‌های کامل ممیزی (تمام 13,555 سطر کلیدی معاملات، تمام 45,822 سطر `SIGNAL_OBS` در هر ۶ تایم‌فریم، تمام لاگ‌های Init/Inputs/Stops/Summary و پنجره کامل انحراف `2026.02.02`) استخراج شده‌اند. فایل‌های کامل خام در `main/New1/Files.z01..Files.zip` موجود بوده و اسکریپت `scripts/01_extract_and_verify_crc32.py` آن‌ها را بازتولید می‌کند.

| بخش استخراج‌شده | فایل | حجم (بایت) | سطرها / بازه |
|---|---|---|---|
| **PositionOpenDataset_All13555_CoreCols** | `extracted_csvs/chunks/PositionOpenDataset_CoreCols/PositionOpen_CoreCols_part01.csv` | `1,749,959` | `7,120` (1..7120) |
| **PositionOpenDataset_All13555_CoreCols** | `extracted_csvs/chunks/PositionOpenDataset_CoreCols/PositionOpen_CoreCols_part02.csv` | `1,596,175` | `6,435` (7121..13555) |
| **PositionOpenDataset_Full483_DivergenceSlice** | `extracted_csvs/chunks/PositionOpenDataset_CoreCols/PositionOpen_Full483Cols_Setup6335_to_6355.csv` | `137,942` | `37` (SetupID 6335..6355) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part01.csv` | `1,749,988` | `5,401` (1..5401) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part02.csv` | `1,749,879` | `5,398` (5402..10799) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part03.csv` | `1,749,913` | `5,396` (10800..16195) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part04.csv` | `1,749,814` | `5,395` (16196..21590) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part05.csv` | `1,749,843` | `5,396` (21591..26986) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part06.csv` | `1,749,696` | `5,396` (26987..32382) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part07.csv` | `1,749,954` | `5,396` (32383..37778) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part08.csv` | `1,749,736` | `5,391` (37779..43169) |
| **FAM_R34B_All45822_SIGNAL_OBS_6TF** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_SIGNAL_OBS_part09.csv` | `861,688` | `2,653` (43170..45822) |
| **FAM_R34B_DivergenceWindow** | `extracted_csvs/chunks/FAM_R34B_SignalObs/FAM_R34B_AllEvents_2026_02_02_DivergenceWindow.csv` | `33,592` | `96` (2026.02.02 00:00..15:00) |
| **DivergenceCandidates_2026_02_02_Window** | `extracted_csvs/chunks/DivergenceCandidates_AuditSlices/DivergenceCandidates_2026_02_02_DivergenceWindow.csv` | `186,422` | `375` (2026.02.02 all rows) |
| **DivergenceCandidates_HeadTail** | `extracted_csvs/chunks/DivergenceCandidates_AuditSlices/DivergenceCandidates_First500_and_Last500_Rows.csv` | `495,907` | `1,000` (first 500 + last 500) |
| **Journal_20261224_UTF8** | `extracted_csvs/chunks/Journal_20261224_UTF8/20261224_Part01_Init_Inputs_Summary_Stops_Errors.txt` | `129,118` | `1,042` (Run1+Run2 Init/227 Inputs/All 125 Stops/Summary/PerfAudit/EOT) |
| **Journal_20261224_UTF8** | `extracted_csvs/chunks/Journal_20261224_UTF8/20261224_Part02_DivergenceWindow_2026_02_02_0912_to_1030.txt` | `68,085` | `542` (Verbatim 2026.02.02 09:12..10:30 Setup 6341 survival & TP) |
