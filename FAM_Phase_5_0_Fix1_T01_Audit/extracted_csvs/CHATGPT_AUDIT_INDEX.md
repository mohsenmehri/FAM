# فهرست فایل‌های CSV، اکسل و قطعات متنی ممیزی مستقل و خصمانه T01_RSI_30 (New3)

تمام فایل‌های این بسته زیر `2.0 MB` با فرمت UTF-8 و تکرار سطر هدر در تمام قطعات برای بررسی مستقیم آماده هستند.

## ۱. گزارش فارسی و فایل اکسل ۱۲ شیتی
- `FAM_Phase_5_0_Fix1_T01_Audit_Report_FA.md` — گزارش جامع ممیزی مستقل و خصمانه
- `FAM_Phase_5_0_Fix1_T01_Audit_Workbook.xlsx` — فایل Excel ۱۲ شیتی شامل خلاصه اجرایی، مقایسه ۲۲۷ پارامتر، سه‌گانه T00/T02/T01، سالانه، ۱۵۲ ماه، پل‌های علی، ۱۳۲ معامله جدید، ۲۵ استاپ، ۷۵ جفت برد مشابه، آزمون تفکیک ۲۸ ویژگی، رجیستر ۱۰ مغایرت و مانیفست CRC32

## ۲. جداول تحلیلی ممیزی (`results/`)
- `results/01_t01_crc32_manifest.csv` — مانیفست کامل CRC32 + SHA-256 هر ۴۸ فایل `New3`
- `results/02_inputs_comparison_227.csv` — مقایسه تک‌تک ۲۲۷ پارامتر با `T01_RSI_30.set`، `T00` و `T02`
- `results/02_threeway_headline_metrics_t00_t02_t01.csv` — مقایسه سه‌گانه در ۵ پنجره زمانی
- `results/03_annual_threeway_t00_t02_t01.csv` و `results/03_monthly_152m_threeway_t00_t02_t01.csv` — مقایسه سه‌گانه سالانه و ۱۵۲ ماه
- `results/04_t01_new_concurrency_freed_trades.csv` — جدول کامل هر ۱۳۲ معامله آزادشده از هم‌زمانی
- `results/04_25_t01_stops_and_png_forensics.csv` — ممیزی هر ۲۵ استاپ و هر ۲۵ فایل PNG
- `results/04_25_stops_vs_75_matched_similar_tp_wins.csv` و `results/04_stops_vs_similar_wins_feature_discrimination.csv` — مقایسه ۲۵ استاپ با معاملات موفق مشابه و بازیابی‌های عمیق پله ۴–۵
- `results/05_adversarial_discrepancy_and_unprovable_register.csv` — رجیستر کامل ۱۰ مغایرت، خطای احتمالی و مورد غیرقابل اثبات

## ۳. فایل‌های CSV مستقل ۱۰۰٪ کامل استخراج‌شده از `New3` (`extracted_csvs/standalone/`)
| فایل | حجم (بایت) | پوشش |
|---|---|---|
| `extracted_csvs/standalone/FAM_R33_XAUUSD_M0_1388707200_6996.csv` | `1,936,537` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R35C_XAUUSD_M0_1388707200_5648.csv` | `952,410` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_SetupLifecycleEvents.csv` | `589,600` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R35D_XAUUSD_M0_1388707200_6311.csv` | `369,809` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv` | `338,693` | 100% COMPLETE |
| `extracted_csvs/standalone/Limits_FAM_R35C_XAUUSD_M0_1388707200_5648.csv` | `315,486` | 100% COMPLETE |
| `extracted_csvs/standalone/PositionOpenIndicatorStats_XAUUSD.csv` | `100,004` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R36B_FIX2_XAUUSD_1388707200_6553.csv` | `9,176` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_Manifest.json` | `8,250` | 100% COMPLETE |
| `extracted_csvs/standalone/PositionOpenSummary_XAUUSD.txt` | `5,728` | 100% COMPLETE |
| `extracted_csvs/standalone/MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` | `4,214` | 100% COMPLETE |
| `extracted_csvs/standalone/Step1_OutcomeComparison_Summary_XAUUSD.csv` | `2,377` | 100% COMPLETE |
| `extracted_csvs/standalone/ProfileStats_XAUUSD_D_FULL.csv` | `508` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_DatasetQualityReport.html` | `410` | 100% COMPLETE |

## ۴. فایل‌های بزرگ ۱۰۰٪ کامل تقسیم‌شده به قطعات کوچک (`extracted_csvs/chunks/`)
| دیتاست | قطعات | فایل‌ها و بازه سطر |
|---|---|---|
| **Phase5_SignalGate_T01** (`100% کامل`، `7,637` سطر، `3.47 MB`) | `2` | `Phase5_SignalGate_T01_part01.csv` (1..3857), `Phase5_SignalGate_T01_part02.csv` (3858..7637) |
| **StepPlacementResearch_T01** (`100% کامل`، `4,249` سطر، `2.01 MB`) | `2` | `StepPlacementResearch_T01_part01.csv` (1..3707), `StepPlacementResearch_T01_part02.csv` (3708..4249) |
| **Step1_OutcomeComparison_T01** (`100% کامل`، `1,118` سطر، `2.52 MB`) | `2` | `Step1_OutcomeComparison_T01_part01.csv` (1..777), `Step1_OutcomeComparison_T01_part02.csv` (778..1118) |
| **RX_Features_T01** (`100% کامل`، `2,152` سطر، `8.28 MB`) | `5` | `RX_Features_T01_part01.csv` (1..457), `RX_Features_T01_part02.csv` (458..911), `RX_Features_T01_part03.csv` (912..1365), `RX_Features_T01_part04.csv` (1366..1819), `RX_Features_T01_part05.csv` (1820..2152) |

## ۵. برش‌های کامل ممیزی از فایل‌های فوق‌حجیم `New3` و جدول تطبیق ۷,۶۳۷ سیگنال
| بخش | فایل | حجم (بایت) | سطرها / بازه |
|---|---|---|---|
| **PositionOpenDataset_T01_All4251_CoreCols** | `extracted_csvs/chunks/PositionOpenDataset_CoreCols_T01/PositionOpen_T01_CoreCols_part01.csv` | `996,100` | `4,249` (1..4249) |
| **GannSignal_T01_All7637_M15** | `extracted_csvs/chunks/GannSignal_M15_T01/GannSignal_T01_M15_part01.csv` | `1,749,957` | `5,991` (1..5991) |
| **GannSignal_T01_All7637_M15** | `extracted_csvs/chunks/GannSignal_M15_T01/GannSignal_T01_M15_part02.csv` | `481,511` | `1,646` (5992..7637) |
| **FAM_R34B_T01_All15274_M1_M5_SIGNAL_OBS** | `extracted_csvs/chunks/FAM_R34B_M1M5_SignalObs_T01/FAM_R34B_T01_M1M5_SIGOBS_part01.csv` | `1,749,946` | `5,374` (1..5374) |
| **FAM_R34B_T01_All15274_M1_M5_SIGNAL_OBS** | `extracted_csvs/chunks/FAM_R34B_M1M5_SignalObs_T01/FAM_R34B_T01_M1M5_SIGOBS_part02.csv` | `1,749,723` | `5,356` (5375..10730) |
| **FAM_R34B_T01_All15274_M1_M5_SIGNAL_OBS** | `extracted_csvs/chunks/FAM_R34B_M1M5_SignalObs_T01/FAM_R34B_T01_M1M5_SIGOBS_part03.csv` | `1,488,566` | `4,544` (10731..15274) |
| **Journal_20261225_T01_UTF8** | `extracted_csvs/chunks/Journal_20261225_T01_UTF8/20261225_T01_Init_227Inputs_25Stops_Summary_PerfAudit.txt` | `50,803` | `474` (Init/227 Inputs/25 Stops/ExecFailed/Summary/PerfAudit/EOT) |
| **SignalMatched_Master_7637_ThreeWay_Chunks** | `extracted_csvs/chunks/SignalMatched_Master_7637/SignalMatched_Master_7637_part01.csv` | `1,749,817` | `3,176` (1..3176) |
| **SignalMatched_Master_7637_ThreeWay_Chunks** | `extracted_csvs/chunks/SignalMatched_Master_7637/SignalMatched_Master_7637_part02.csv` | `1,749,414` | `3,164` (3177..6340) |
| **SignalMatched_Master_7637_ThreeWay_Chunks** | `extracted_csvs/chunks/SignalMatched_Master_7637/SignalMatched_Master_7637_part03.csv` | `715,233` | `1,297` (6341..7637) |
