# فهرست فایل‌های CSV و قطعات متنی ممیزی مستقل T02 (ChatGPT / Human Audit Index)

تمام فایل‌های این بسته زیر `2.0 MB` با فرمت UTF-8 و تکرار سطر هدر در تمام قطعات آماده بررسی مستقیم از روی GitHub هستند.

## ۱. جداول تحلیلی و خروجی‌های ممیزی (`results/`)
- `results/01_t02_crc32_manifest.csv` و `results/01_t00_crc32_manifest.csv` — مانیفست کامل CRC32 + SHA-256 هر ۶۸ فایل `New2` و ۱۵۵ فایل `New1`
- `results/02_inputs_comparison_227.csv` — مقایسه تک‌تک ۲۲۷ پارامتر ورودی T02 با `T02_RSI_50.set` و `T00`
- `results/02_headline_metrics_t00_vs_t02.csv` — مقایسه کامل شاخص‌ها در ۴ پنجره (کل ۱۲.۶ سال، پیش از `2026.02.02`، برش `09:31`، پس از `2026.02.02`)
- `results/03_annual_comparison_t00_vs_t02.csv` و `results/03_monthly_comparison_152m_t00_vs_t02.csv` — مقایسه کامل سالانه (`2014..2026` + تفکیک `2026`) و ۱۵۲ ماه
- `results/03_era_regime_decomposition.csv` و `results/03_step_level_pnl_pre_vs_post.csv` — کالبدشکافی تمرکز سود در 2026 و مکانیسم ATR در برابر استاپ ثابت `$300`
- `results/04_45_remaining_stops_and_png_forensics.csv` — جدول کامل هر ۴۵ استاپ باقی‌مانده T02 و ممیزی هر ۴۵ تصویر PNG
- `results/04_t02_new_concurrency_freed_trades.csv` و `results/04_both_opened_path_divergent.csv` — جدول کامل ۱۹۰ معامله جدید آزادشده هم‌زمانی و ۴ معامله اختلاف جزئی
- `results/05_frozen_next_test_matrix_t00_to_t09.csv` — ماتریس مقایسه تمام ۱۰ فایل `.set` فریز‌شده (`T00..T09`) برای انتخاب تست بعدی بدون تغییر ضرایب

## ۲. فایل‌های CSV مستقل ۱۰۰٪ کامل استخراج‌شده از `New2` (`extracted_csvs/standalone/`)
| فایل | حجم (بایت) | پوشش |
|---|---|---|
| `extracted_csvs/standalone/FAM_R33_XAUUSD_M0_1388707200_7453.csv` | `1,939,625` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R35C_XAUUSD_M0_1388707200_5531.csv` | `1,583,620` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_SetupLifecycleEvents.csv` | `978,584` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R35D_XAUUSD_M0_1388707200_6621.csv` | `608,411` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv` | `559,352` | 100% COMPLETE |
| `extracted_csvs/standalone/Limits_FAM_R35C_XAUUSD_M0_1388707200_5531.csv` | `525,324` | 100% COMPLETE |
| `extracted_csvs/standalone/PositionOpenIndicatorStats_XAUUSD.csv` | `100,183` | 100% COMPLETE |
| `extracted_csvs/standalone/FAM_R36B_FIX2_XAUUSD_1388707200_7009.csv` | `16,184` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_Manifest.json` | `8,251` | 100% COMPLETE |
| `extracted_csvs/standalone/PositionOpenSummary_XAUUSD.txt` | `5,744` | 100% COMPLETE |
| `extracted_csvs/standalone/MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv` | `4,214` | 100% COMPLETE |
| `extracted_csvs/standalone/Step1_OutcomeComparison_Summary_XAUUSD.csv` | `2,421` | 100% COMPLETE |
| `extracted_csvs/standalone/ProfileStats_XAUUSD_D_FULL.csv` | `509` | 100% COMPLETE |
| `extracted_csvs/standalone/RX_XAUUSD_RX_1388707200_XAUUSD_DatasetQualityReport.html` | `412` | 100% COMPLETE |

## ۳. فایل‌های بزرگ ۱۰۰٪ کامل تقسیم‌شده به قطعات کوچک (`extracted_csvs/chunks/`)
| دیتاست | قطعات | فایل‌ها و بازه سطر |
|---|---|---|
| **Phase5_SignalGate_T02** (`100% کامل`، `7,637` سطر، `3.40 MB`) | `2` | `Phase5_SignalGate_T02_part01.csv` (1..3931), `Phase5_SignalGate_T02_part02.csv` (3932..7637) |
| **StepPlacementResearch_T02** (`100% کامل`، `7,049` سطر، `3.33 MB`) | `2` | `StepPlacementResearch_T02_part01.csv` (1..3713), `StepPlacementResearch_T02_part02.csv` (3714..7049) |
| **Step1_OutcomeComparison_T02** (`100% کامل`، `1,831` سطر، `4.12 MB`) | `3` | `Step1_OutcomeComparison_T02_part01.csv` (1..777), `Step1_OutcomeComparison_T02_part02.csv` (778..1554), `Step1_OutcomeComparison_T02_part03.csv` (1555..1831) |
| **RX_Features_T02** (`100% کامل`، `3,536` سطر، `13.60 MB`) | `8` | `RX_Features_T02_part01.csv` (1..459), `RX_Features_T02_part02.csv` (460..913), `RX_Features_T02_part03.csv` (914..1367), `RX_Features_T02_part04.csv` (1368..1821), `RX_Features_T02_part05.csv` (1822..2275), `RX_Features_T02_part06.csv` (2276..2729), `RX_Features_T02_part07.csv` (2730..3184), `RX_Features_T02_part08.csv` (3185..3536) |

## ۴. برش‌های کامل ممیزی از فایل‌های فوق‌حجیم `New2` و جدول تطبیق ۷,۶۳۷ سیگنال
| بخش | فایل | حجم (بایت) | سطرها / بازه |
|---|---|---|---|
| **PositionOpenDataset_T02_All7049_CoreCols** | `extracted_csvs/chunks/PositionOpenDataset_CoreCols_T02/PositionOpen_T02_CoreCols_part01.csv` | `1,657,857` | `7,049` (1..7049) |
| **GannSignal_T02_All7637_M15** | `extracted_csvs/chunks/GannSignal_M15_T02/GannSignal_T02_M15_part01.csv` | `1,749,880` | `5,950` (1..5950) |
| **GannSignal_T02_All7637_M15** | `extracted_csvs/chunks/GannSignal_M15_T02/GannSignal_T02_M15_part02.csv` | `496,862` | `1,687` (5951..7637) |
| **FAM_R34B_T02_All15274_M1_M5_SIGNAL_OBS** | `extracted_csvs/chunks/FAM_R34B_M1M5_SignalObs_T02/FAM_R34B_T02_M1M5_SIGOBS_part01.csv` | `1,749,887` | `5,375` (1..5375) |
| **FAM_R34B_T02_All15274_M1_M5_SIGNAL_OBS** | `extracted_csvs/chunks/FAM_R34B_M1M5_SignalObs_T02/FAM_R34B_T02_M1M5_SIGOBS_part02.csv` | `1,749,943` | `5,375` (5376..10750) |
| **FAM_R34B_T02_All15274_M1_M5_SIGNAL_OBS** | `extracted_csvs/chunks/FAM_R34B_M1M5_SignalObs_T02/FAM_R34B_T02_M1M5_SIGOBS_part03.csv` | `1,474,507` | `4,524` (10751..15274) |
| **Journal_20261224_T02_UTF8** | `extracted_csvs/chunks/Journal_20261224_T02_UTF8/20261224_T02_Init_227Inputs_45Stops_Summary_PerfAudit.txt` | `753,766` | `4,183` (Init/227 Inputs/45 Stops/ExecFailed/Summary/PerfAudit/EOT) |
| **SignalMatched_Master_7637_Chunks** | `extracted_csvs/chunks/SignalMatched_Master_7637/SignalMatched_Master_7637_part01.csv` | `1,749,888` | `3,736` (1..3736) |
| **SignalMatched_Master_7637_Chunks** | `extracted_csvs/chunks/SignalMatched_Master_7637/SignalMatched_Master_7637_part02.csv` | `1,749,739` | `3,727` (3737..7463) |
| **SignalMatched_Master_7637_Chunks** | `extracted_csvs/chunks/SignalMatched_Master_7637/SignalMatched_Master_7637_part03.csv` | `82,119` | `174` (7464..7637) |
