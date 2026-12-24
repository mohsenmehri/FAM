# گزارش جامع کالبدشکافی کیفیت سیگنال و استاپ‌ها — FAM Phase 4.2

> **وضعیت حاکمیتی و تفکیک سطوح داده (Tier Discipline):**
> - **مبدأ داده (Source Commit):** `mohsenmehri/FAM @ ea0d114d59b22242039443232e2a006bc98a29a9`
> - **داده واقعی Tier-1 (Real MT5 Strategy Tester, Real Ticks):** `2014.01.03` تا `2026.02.02` (`505,463,350` تیک واقعی، `3,936,439` کندل M1، `25,764` معامله/Deal، `12,882` پله بازشده، `6,341` ستاپ اجراشده شامل `6,235 TP`، `105 ACCOUNT_STOP` و `1 EOT_OPEN/Broker Stop-Out`، سود/زیان خالص **`-$10,001.37 USD`**، موجودی نهایی **`-$1.37 USD`**).
> - **داده کاندید تحقیقاتی (Unfiltered Research Universe):** `1,118,248` کاندید واگرایی در `DivergenceCandidates.csv` (`571,705 REGULAR` + `546,543 HIDDEN` در ۴ مقیاس).
> - **تحلیل‌های فیلتر زیرمجموعه (Tier-2 Offline Screening):** کاملاً جدا از Tier-1 گزارش شده‌اند و هیچ‌گاه جایگزین بک‌تست واقعی MT5 معرفی نمی‌شوند.
> - **محدودیت صفر-تغییر (Zero-Code-Change):** هیچ‌گونه تغییری در شاخه `main`، کد EA (`.mq5`)، لات، حجم، مدیریت پله‌ها، فاصله پله‌ها، TP یا منطق خروج اعمال نشده است.
> - **توضیح شاخه Git:** محیط Arena این نشست را به شاخه فعال `arena/a9d26105-fam` قفل کرده است؛ تمام خروجی‌های جدید روی همین شاخه ذخیره شده و با گزارش قبلی روی `research/fam-4.2-signal-quality-2026-12-24` (`fed2f231e6`) به‌صورت کامل تطبیق داده شده‌اند.

---

## ۱. چکیده مدیریتی و یافته‌های کلیدی (Executive Verdict)

1. **تطبیق ۱۰۰٪ لاگ MT5 و حل معمای `-$124.57`:** از فایل استخراج‌شده `20261223.log` (`794.2 MB`, `3,430,903` خط) ثابت شد حساب `$10,000` در تاریخ `2026.02.02 09:31:00` (۹۵٪ بازه تست) دچار **Broker Stop-Out واقعی در مارجین `-4.90%`** شده و دو پله باز `SetupID=6341` با زیان دقیق `-$61.47 + (-$63.10) = -$124.57` لیکوئید شده‌اند (`-$9,876.80 + -$124.57 = -$10,001.37` ← موجودی نهایی `-$1.37`).
2. **تطبیق دقیق ۱۰۵/۱۰۵ اسکرین‌شات استاپ + کشف صفر اسکرین‌شات برد:** تمامی `105` تصویر (`47 LONG`, `58 SHORT`, `1600×3690` RGB) با دقت ۱۰۰٪ روی `(SetupID, SignalTime, Direction, Folder, Scale=MINOR)` تطبیق داده شدند. همچنین با استناد به خط `L190` لاگ (`inp_win_screenshot_enable=false`) ثابت شد **صفر (0)** اسکرین‌شات برای معاملات موفق در آرشیو وجود دارد. برای هر ۱۰۵ استاپ، تصویر مقایسه بصری اختصاصی (ترکیب کراپ اسکرین‌شات واقعی استاپ + بازسازی دقیق هندسه P1→P2→P3 و مقایسه ۹ خانواده اندیکاتور برای ۵ معامله موفق مشابه) و اطلس ۱۰۶ صفحه‌ای PDF ساخته شد.
3. **تطبیق بایت‌به‌بایت `1,118,248` کاندید واگرایی و کشف دو سطح پیوت (Tier-A vs Tier-B):** فایل استخراج‌شده از ZIP با اتصال ۱۲ پارت CSV پس از حذف هدر تکراری، **تطبیق بایت‌به‌بایت ۱۰۰٪ (`CRC32=84e7d209`, `SHA256=4e7ce94b...`)** دارد. تمام `6,341` معامله اجراشده از نوع **`REGULAR MINOR`** هستند (**صفر `HIDDEN`** معامله شده). به دلیل تفاوت الگوریتم انتخاب در کد EA (`ReferenceResearchFindBest` مقابل `ReferenceFindPattern`)، `3,879` ستاپ (`54` استاپ) تطبیق دقیق ۳ پیوت (**Tier-A**) و `2,462` ستاپ (`51` استاپ) تطبیق دقیق P3+Confirmation با P1'/P2' جایگزین (**Tier-B**) دارند. نرخ استاپ در Tier-B برابر **`2.072%`** (۶۵٪ کل زیان) در برابر **`1.478%`** در Tier-A MINOR است.
4. **کالبدشکافی ۹ خانواده اندیکاتور (`RSI, ADX, DI, EMA, BB, CCI, MACD, Stochastic, Gann`) + مقایسه جفتی ۱۰۵ استاپ با ۵۲۵ برد مشابه هم‌دوره:**
   - در آزمون تک‌متغیره کل دوره (`233` ویژگی)، فقط ۳ گروه از آستانه سخت `BH-FDR q < 0.05` عبور کردند: **نوسان دلاری (`M1_ATR`, `d=+0.813`, `AUC=0.616`, `q=0.0102`)**، **طول موج گن (`Gann_H4_WaveBars`, `AUC=0.611`, `q=0.0107`)** و **شیب ۵-کندلی RSI تایم M5 (`M5_Dir_RSISlope5`, `AUC=0.607`, `q=0.0127` با ثبات فوق‌العاده OOS: Train `0.6043` ← Test `0.6083`)**.
   - **کشف بزرگ آزمون جفتی (Paired Wilcoxon — کنترل دقیق اثر رشد قیمت طلا از `$1,200` به `$5,300` با تطبیق ۵۲۵ برد در پنجره `±365` روز، میانه `145` روز):** وقتی هر استاپ را با ۵ معامله موفق هم‌دوره، هم‌جهت و هم‌شکل پیوتی مقایسه می‌کنیم، **۶ ویژگی با `FDR q < 0.05`** استاپ را از برد جدا می‌کنند که **۴ مورد آن در گزارش قبلی کاملاً غایب بودند**:
     1. **`M5_Dir_RSISlope5` (`RSI`):** `dz=+0.385`, `p=0.000098`, **`q=0.0049`** (`67.6%` استاپ‌ها بالاتر از بردهای مشابه ← **تله بازگشت مصرف‌شده M5 / ورود دیرهنگام پس از Dead-Cat Bounce!**)
     2. **`H1_BB_Width_ATR` (`Bollinger Bands`):** `dz=-0.270`, `p=0.000321`, **`q=0.0080`** (`69.5%` استاپ‌ها عرض باند بولینگر H1 فشرده‌تر دارند ← **تله فشردگی/Squeeze باند بولینگر H1 پیش از شکست انفجاری!**)
     3. **`M5_Dir_CCISlope5` (`CCI`):** `dz=+0.320`, `p=0.001068`, **`q=0.0178`** (`Stop=+1.83` در برابر `Win=-3.21`)
     4. **`H1_Dir_BB_Position` (`BB`):** `dz=-0.334`, `p=0.001703`, **`q=0.0213`**
     5. **`H4_Dir_Stoch_K` (`Stochastic`):** `dz=-0.282`, `p=0.004033`, **`q=0.0372`** (`Stop=-5.41` خلاف جهت، در برابر `Win=+1.77` هم‌جهت!)
     6. **`H1_Dir_RSI` (`RSI`):** `dz=-0.304`, `p=0.004461`, **`q=0.0372`** (و بلافاصله پس از آن **`M30_Dir_MACD_Signal_ATR`**, `p=0.0075`, `Stop=-0.134` مقابل `Win=+0.100`).
5. **حکم نهایی علمی (Strict Go/No-Go):** هیچ تک‌اندیکاتور و هیچ فیلتر تکی کیفیت پیوت به‌تنهایی استاپ‌ها را حذف نمی‌کند (`Max AUC = 0.616`؛ `QualityScore` و `Prominence` در استاپ‌ها حتی اندکی *بیشتر* از بردها هستند!). حکم **`NO-GO` فاز ۴.۱** برای فیلترهای تکی زنده ۱۰۰٪ تأیید می‌شود. مسیر پژوهشی مجاز بعدی صرفاً طراحی یک مدل ترکیبی **رژیم چندعاملی (H1 BB Squeeze + M5 Exhausted Bounce + H1/H4 Macro Trend Against + Multi-Scale `MID_MAJOR` Confirmation)** و آزمون آن در **Tier-1 MT5 Strategy Tester** (بدون دستکاری لات/پله/TP) است.

---

## ۲. ممیزی تمامیت داده، چک‌سام‌ها (CRC-32 / SHA-256) و تعداد دقیق رکوردها

### ۲.۱ فایل‌های ZIP مبدأ و تطبیق بایت‌به‌بایت ۱۲ پارت `DivergenceCandidates`
| دسته | مسیر / فایل | حجم (بایت) | CRC-32 | SHA-256 (۱۶ کاراکتر اول) | تعداد رکورد / فایل |
|---|---|---:|---|---|---:|
| `SOURCE_ZIP` | `FAM_Backtest_Data_CSVs_Log_Settings_Reports.zip` | 75,263,921 | `0f828b0f` | `2f57d51473c011020d26657fc200` | 21 |
| `SOURCE_ZIP` | `FAM_Backtest_LargeCSV_DivergenceCandidates.zip` | 70,249,639 | `3cb7f5c5` | `1b12ce366a63b9b0f28e8847fd88` | 1 |
| `SOURCE_ZIP` | `FAM_Backtest_Screenshots_PNG.zip` | 22,143,651 | `0d1c3994` | `e06d99cdb49ae83ced533a5c1c70` | 105 |
| `EXTRACTED_DIVCAND_CSV` | `divcand/Files/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_DivergenceCandidates.csv` | 553,991,326 | `84e7d209` | `4e7ce94b68702e599c1aa24834bc` | 1118248 |
| `EXTRACTED_PNG_SUMMARY` | `png/Files/StopScreenshots/{LONG,SHORT}/*.png` | 24,652,547 | `SEE_01_stop_png_105_checksums.csv` | `COUNT=105|LONG=47|SHORT=58|W` | 105 |

- **نتیجه آزمون تطبیق ۱۲ پارت CSV (`csv/DivergenceCandidates_parts/part01..12`) با فایل کامل داخل ZIP:** **تطبیق کامل بایت‌به‌بایت = `TRUE`** (`553,991,326` بایت، **`1,118,248`** ردیف داده، `55` ستون جداشده با `;`، `CRC32=84e7d209`، `SHA256=4e7ce94b68702e599c1aa24834bc2c2d517466c7932471b5251515163cbe1bab`). فهرست کامل تمام ۳۸ فایل مبدأ و چک‌سام تک‌تک ۱۰۵ PNG در `results/01_checksum_and_inventory_manifest.csv`، `results/01_divcand_12parts_parity.csv` و `results/01_stop_png_105_checksums.csv` ثبت شده است.

### ۲.۲ تطبیق متقابل لاگ MT5 (`20261223.log`) و تمام دیتاست‌های Tier-1
| دیتاست / منبع | تعداد ردیف | ستون | وضعیت تطبیق |
|---|---:|---:|---|
| `DivergenceCandidates.csv (ZIP = 12 parts)` | 1,118,248 | 55 | All 4 scales x Regular+Hidden research candidates (0 trading filter) |
| `FAM_R33 (All MINOR Trigger Signals)` | 7,237 | 26 | 6,341 executed Step-1 setups + 896 unexecuted/blocked while basket active |
| `GannSignal.csv (6 TFs x 7,237 signals)` | 43,422 | 31 | Exact 6 rows per R33 signal (M1..H4) |
| `RX_Features.csv (Executed Step-1 Setups)` | 6,341 | 463 | 6,341 executed setups (100% REGULAR MINOR; 0 HIDDEN) |
| `RX_Labels.csv (Executed Setup Outcomes)` | 6,341 | 33 | 6,235 TP + 105 ACCOUNT_STOP + 1 EOT_OPEN (SetupID 6341 broker stop-out) |
| `RX_SetupLifecycleEvents.csv` | 19,328 | 8 | Exact match with 20261223.log RX|EXPORT_DONE|Events=19328 |
| `FAM_R35D (Setup Drawdown/Margin Monitor)` | 6,341 | 20 | Status counts: {'TAKE_PROFIT': 6235, 'ACCOUNT_STOP': 105, 'EOT_OR_UNCONFIRMED': 1} |
| `FAM_R36B_FIX2 (Stop-Only Tick Forensics)` | 105 | 36 | 105 stops — exact 1:1 SetupID match with RX_Labels STOP & 105 PNGs |
| `FAM_R35C (Executed Position Fills)` | 12,882 | 30 | 12,882 opened legs = 25,764 deals / 2 |
| `Limits_FAM_R35C (Ladder Limit Orders)` | 25,364 | 6 | 25,364 accepted limit requests across 6,341 setups |
| `PositionOpenDataset_XAUUSD.csv` | 12,882 | 483 | 12,882 legs by Step: {1: 6341, 2: 3757, 3: 1785, 4: 725, 5: 274} |
| `StepPlacementResearch_XAUUSD.csv` | 12,882 | 76 | 12,882 legs exact match |
| `Step1_OutcomeComparison_XAUUSD.csv` | 3,310 | 2 | 3,309 subset comparison rows (non-complete subset) |
| `FAM_R34B (Multi-TF Event Snapshots)` | 310,944 | 36 | 310,275 CoreReadOK=True + 669 CoreReadOK=False (100% Jan-Feb 2014 EMA200 warmup) |
| `StopScreenshots PNG Archive` | 105 | 3 | 105 Stop PNGs (47 LONG, 58 SHORT, 1600x3690 RGB) + 0 Win PNGs |
| `20261223.log (MT5 Strategy Tester Journal)` | 3,430,903 | - | 25,764 deals, final balance -$1.37 USD, broker stop-out at 95% |

---

## ۳. کالبدشکافی `1,118,248` کاندید واگرایی: Regular در برابر Hidden و کیفیت پیوت‌های P1/P2/P3

![Regular vs Hidden Universe](charts/fig01_divcand_112m_regular_vs_hidden.png)

### ۳.۱ مقایسه ساختاری کل جهان `1,118,248` کاندید (`REGULAR` = `571,705` | `HIDDEN` = `546,543`)
| ویژگی ساختاری | میانگین REGULAR | انحراف معیار REGULAR | میانگین HIDDEN | انحراف معیار HIDDEN | Cohen's d (Reg-Hid) |
|---|---:|---:|---:|---:|---:|
| `QualityScore` | 61.6584 | 11.5866 | 59.6283 | 11.9138 | +0.1728 |
| `MinPromATR14` | 0.9219 | 0.3433 | 0.8940 | 0.3394 | +0.0817 |
| `RSISpread` | 12.0208 | 7.2603 | 11.5625 | 7.0777 | +0.0639 |
| `PriceSpreadATR14` | 3.7387 | 2.6172 | 3.8092 | 2.7555 | -0.0262 |
| `Span` | 65.2352 | 18.8047 | 65.9503 | 18.5355 | -0.0383 |
| `Gap12` | 28.2608 | 14.5519 | 28.7580 | 14.4623 | -0.0343 |
| `Gap23` | 36.9744 | 17.2419 | 37.1922 | 16.9903 | -0.0127 |
| `LineClearPass` | 0.0373 | 0.1896 | 0.0660 | 0.2482 | -0.1296 |
| `RSILag1` | 0.5482 | 0.6660 | 0.6698 | 0.7152 | -0.1760 |
| `RSILag3` | 0.6057 | 0.6985 | 0.5552 | 0.6484 | +0.0749 |
| `ConfirmDelaySec` | 106.9512 | 2595.2829 | 108.2083 | 2667.7100 | -0.0005 |

- **نکته بسیار مهم:** فقط **`3.73%`** از کاندیدهای `REGULAR` (و **`6.60%`** از `HIDDEN`) شرط `LineClearPass=1` را پاس می‌کنند. در اجرای واقعی EA، **`6,341 / 6,341` (۱۰۰٪)** معاملات از نوع `REGULAR MINOR` با `LineClearPass=1` بوده‌اند (**صفر `HIDDEN`** اجرا شده؛ `SetupID=2248` یک واگرایی منظم با سقف قیمتی برابر `1279.49` است).
- در `40` ستاپی که هم‌زمان یک کاندید `HIDDEN` هم‌جهت و در `70` ستاپی که یک `HIDDEN` خلاف‌جهت در لحظه تأیید وجود داشته، **صفر استاپ (`0/110`)** رخ داده است.

### ۳.۲ کیفیت پیوت‌های واقعی P1/P2/P3 (۱۰۵ استاپ در برابر ۶٬۲۳۵ برد)

![Pivot Quality & Multi-Scale Stop Rates](charts/fig02_pivot_quality_stop_vs_tp.png)

| ویژگی پیوت | دامنه ارزیابی | میانگین STOP | میانگین TP | Cohen's d | ROC-AUC | FDR q |
|---|---|---:|---:|---:|---:|---:|
| `DivPriceSlope` | `ALL_EXECUTED_RX` | 7.9202 | 3.7056 | +0.6732 | 0.5733 | 0.3411 |
| `DC_ProminenceScore` | `TIER_A_EXACT_3PIVOT_ONLY` | 12.6584 | 11.9008 | +0.1926 | 0.5558 | 0.8918 |
| `DC_MinPromATR14` | `TIER_A_EXACT_3PIVOT_ONLY` | 1.1508 | 1.0852 | +0.1782 | 0.5558 | 0.8918 |
| `Exact3PivotMatch` | `ALL_EXECUTED_DIVCAND` | 0.5143 | 0.6135 | -0.2036 | 0.4504 | 0.5925 |
| `DC_QualityScore` | `TIER_A_EXACT_3PIVOT_ONLY` | 63.1331 | 61.3085 | +0.1535 | 0.5481 | 0.8918 |
| `P3RSI_Extremeness` | `ALL_EXECUTED_RX` | 14.6562 | 15.3125 | -0.1466 | 0.4638 | 0.8918 |
| `P2RSI_Extremeness` | `ALL_EXECUTED_RX` | 18.7396 | 19.4912 | -0.1455 | 0.4639 | 0.8918 |
| `MultiScaleSameRegCount` | `ALL_EXECUTED_DIVCAND` | 3.5048 | 3.6202 | -0.1827 | 0.4664 | 0.8918 |
| `P1RSI_Extremeness` | `ALL_EXECUTED_RX` | 23.6314 | 24.3489 | -0.1104 | 0.4666 | 0.8918 |
| `PriceDivStrength` | `ALL_EXECUTED_RX` | 0.0010 | 0.0008 | +0.2033 | 0.5325 | 0.8918 |
| `Has_MID_MAJOR_Reg` | `ALL_EXECUTED_DIVCAND` | 0.8571 | 0.9219 | -0.2399 | 0.4676 | 0.3411 |
| `GapAsymmetry` | `ALL_EXECUTED_RX` | 0.3004 | 0.3257 | -0.1193 | 0.4713 | 0.9034 |

- **بینش کلیدی پیوت:**
  1. **`DivPriceSlope` در استاپ‌ها بیش از ۲ برابر بردهاست (`7.92` در برابر `3.71`, `d=+0.673`)** — استاپ‌ها هنگام سقوط/صعودهای بسیار تند و عمودی قیمتی بین P1 تا P3 رخ می‌دهند.
  2. **افزایش `QualityScore` (`63.13` vs `61.31`) یا `Prominence` (`1.151` vs `1.085`) هیچ محافظتی ایجاد نمی‌کند** (در استاپ‌ها حتی اندکی بیشتر است!).
  3. **تأیید چندمقیاسی (`Has_MID_MAJOR_Reg`):** وقتی `MINOR` بدون هم‌تأییدی `MID_MAJOR` سیگنال می‌دهد (`n=502`)، نرخ استاپ به **`2.988%`** (`1.94×` نرخ عادی `1.542%`) و امید ریاضی به **`-$5.64`** سقوط می‌کند.
  4. **تأخیر تأیید (`SignalTime - P3Time`):** روی تمام `6,341` معامله، `RightBars=1` بوده و `SignalTime - P3Time` به‌صورت دقیق برابر **`60` ثانیه** (۱ کندل M1) است؛ میانگین کل `ConfirmDelaySec` در جهان 1.12M (`107s`) ناشی از شکاف‌های آخرهفته/تعطیلات بین کندل P3 و کندل تأیید است.

---

## ۴. تحلیل کامل ۹ خانواده اندیکاتور (`RSI, ADX, DI, EMA, BB, CCI, MACD, Stochastic, Gann`) در ۶ تایم‌فریم

![9 Families MTF Heatmap](charts/fig03_nine_families_mtf_heatmap.png)

| رتبه | خانواده | تعداد ویژگی | تعداد FDR<0.05 | بهترین ویژگی | تایم | |ROC-AUC| | Cohen's d | FDR q | Train AUC (14-19) | OOS AUC (20-26) | هم‌علامت OOS |
|---:|---|---:|---:|---|---|---:|---:|---:|---:|---:|:---:|
| 1 | **Volatility_Aux** | 23 | 5 | `M1_ATR` | M1 | 0.6161 | +0.8134 | 0.0102 | 0.5772 | 0.6067 | YES |
| 2 | **Gann** | 33 | 2 | `Gann_H4_WaveBars_Num` | H4 | 0.6111 | +0.3642 | 0.0107 | 0.5322 | 0.6249 | YES |
| 3 | **RSI** | 18 | 1 | `M5_Dir_RSISlope5` | M5 | 0.6071 | +0.3524 | 0.0127 | 0.6043 | 0.6083 | YES |
| 4 | **CCI** | 18 | 0 | `M5_Dir_CCISlope5` | M5 | 0.5843 | +0.3016 | 0.0582 | 0.6063 | 0.5746 | YES |
| 5 | **MACD** | 24 | 0 | `M30_Dir_MACD_Signal_ATR` | M30 | 0.5822 | -0.2335 | 0.0637 | 0.4538 | 0.4039 | YES |
| 6 | **Stochastic** | 18 | 0 | `H4_Dir_Stoch_K` | H4 | 0.5802 | -0.2760 | 0.0666 | 0.4533 | 0.4077 | YES |
| 7 | **EMA** | 52 | 0 | `M30_Dir_EMAGap2050ATR` | M30 | 0.5777 | -0.2343 | 0.0673 | 0.4243 | 0.4223 | YES |
| 8 | **BB** | 12 | 0 | `H4_Dir_BB_Position` | H4 | 0.5730 | -0.2470 | 0.0769 | 0.4070 | 0.4367 | YES |
| 9 | **DI** | 21 | 0 | `M30_Abs_DIGap` | M30 | 0.5706 | +0.1924 | 0.0837 | 0.5672 | 0.5713 | YES |
| 10 | **ADX** | 12 | 0 | `M30_ADXSlope5` | M30 | 0.5529 | +0.1382 | 0.1940 | 0.5716 | 0.5452 | YES |
| 11 | **Structure_Aux** | 2 | 0 | `BreakOfStructureFlag` | MTF | 0.5420 | -0.1907 | 0.1806 | 0.4554 | 0.4615 | YES |

![OOS Stability](charts/fig06_oos_stability_train_vs_test.png)

---

## ۵. تحلیل مقایسه جفتی ۱۰۵ استاپ در برابر ۵۲۵ معامله موفق مشابه هم‌دوره (Paired Wilcoxon)

![Paired 105 vs 525 Contrasts](charts/fig04_matched_105_vs_525_contrast.png)

| ویژگی | خانواده | میانگین ۱۰۵ استاپ | میانگین ۵۲۵ برد مشابه | Paired dz | درصد استاپ بالاتر از برد | Wilcoxon p | FDR q |
|---|---|---:|---:|---:|---:|---:|---:|
| `M5_Dir_RSISlope5` | RSI | -0.4013 | -0.8119 | +0.3849 | 67.6% | 0.000098 | **0.0049** |
| `H1_BB_Width_ATR` | BB | 4.5822 | 5.3310 | -0.2700 | 30.5% | 0.000321 | **0.0080** |
| `M5_Dir_CCISlope5` | CCI | 1.8333 | -3.2093 | +0.3195 | 62.9% | 0.001068 | **0.0178** |
| `H1_Dir_BB_Position` | BB | -0.1461 | -0.0451 | -0.3342 | 39.0% | 0.001703 | **0.0213** |
| `H4_Dir_Stoch_K` | Stochastic | -5.4104 | 1.7657 | -0.2817 | 36.2% | 0.004033 | **0.0372** |
| `H1_Dir_RSI` | RSI | -5.0198 | -1.5771 | -0.3040 | 40.0% | 0.004461 | **0.0372** |
| `M30_Dir_MACD_Signal_ATR` | MACD | -0.1345 | 0.0999 | -0.2724 | 36.2% | 0.007492 | **0.0535** |
| `SpreadToLadderD` | Volatility_Aux | 0.2952 | 0.3186 | -0.1182 | 41.0% | 0.012367 | **0.0605** |
| `H1_Dir_CCI` | CCI | -42.2043 | -10.8619 | -0.2741 | 41.9% | 0.014145 | **0.0605** |
| `M30_Dir_MACD_Main_ATR` | MACD | -0.1809 | 0.0283 | -0.2644 | 39.0% | 0.014656 | **0.0605** |
| `H4_Dir_CCI` | CCI | -25.1874 | 5.9814 | -0.2657 | 41.9% | 0.014786 | **0.0605** |
| `M30_Abs_DIGap` | DI | 12.4575 | 10.6067 | +0.2459 | 59.0% | 0.015318 | **0.0605** |
| `Gann_M30_WaveBars_Num` | Gann | 811.9714 | 736.0362 | +0.2168 | 61.0% | 0.018550 | **0.0605** |
| `H1_Dir_MACD_Main_ATR` | MACD | -0.1941 | 0.0336 | -0.2621 | 41.9% | 0.020207 | **0.0605** |

### آناتومی سه‌عاملی واقعی یک استاپ در FAM
1. **فشردگی نوسان تایم میانی (`H1_BB_Width_ATR = 4.58` در برابر `5.33`, `q=0.0080`):** ورود خلاف‌جهت هنگام H1 Bollinger Squeeze، درست قبل از آزاد شدن موج شکست انفجاری.
2. **بازگشت مصرف‌شده در M5 (`M5_Dir_RSISlope5` `q=0.0049` و `M5_Dir_CCISlope5` `q=0.0178`):** اسیلاتور M5 پیش از تکمیل پیوت P3 در M1 یک بازگشت ضعیف را مصرف کرده و انرژی بازگشت به میانگین تخلیه شده است.
3. **هم‌ترازی کامل روند ماکرو خلاف معامله (`H1_Dir_BB_Position` `q=0.0213`, `H4_Dir_Stoch_K` `q=0.0372`, `H1_Dir_RSI` `q=0.0372`, `M30_Dir_MACD_Signal_ATR` `p=0.0075`, `Gann_H4/M30_WaveBars`) + نوسان دلاری بالا (`M1_ATR`):** با افزایش نوسان دلاری طلا، حد ضرر ثابت `-$300` به تعداد ATR بسیار کمتری فشرده می‌شود.

---

## ۶. تحلیل گن (Gann)، تکامل پله‌های ۱ تا ۵ (`12,882` پوزیشن) و منحنی سقوط تا Stop-Out

![Gann, Ladder Steps & Equity Stop-Out](charts/fig05_gann_step_and_equity_stopout.png)

| پله (Step) | کل پله‌های بازشده | پله متعلق به استاپ | نرخ شرطی استاپ (%) | میانگین D در استاپ (USD) | میانگین D در برد (USD) | لغزش/انحراف منفی پرشدن استاپ (ATR) |
|---:|---:|---:|---:|---:|---:|---:|
| Step 1 | 6,341 | 105 | 1.66% | 2.883 | 1.519 | -0.002 |
| Step 2 | 3,757 | 105 | 2.79% | 2.883 | 1.515 | +0.136 |
| Step 3 | 1,785 | 105 | 5.88% | 2.883 | 1.420 | +0.223 |
| Step 4 | 725 | 101 | 13.93% | 2.121 | 1.235 | +0.952 |
| Step 5 | 274 | 85 | 31.02% | 1.442 | 0.874 | +1.042 |

- **۴ استاپ** پیش از رسیدن به پله ۴ (در همان Step 3) و **۲۰ استاپ** پیش از رسیدن به پله ۵ (در Step 3 یا 4) سقف `-$300` را رد کرده‌اند؛ در Step 4 انحراف پرشدن منفی استاپ‌ها (`0.952 ATR`) تقریباً دو برابر بردها (`0.559 ATR`) است.
- در تحلیل گن ۶ تایم‌فریم، هم‌راستایی `0–1/6` تایم‌فریم (`n=2,763`) نرخ استاپ **`2.135%`** (`59` استاپ، `-$6,456` زیان) دارد در حالی که هم‌راستایی `≥2/6` (`n=3,577`) نرخ استاپ **`1.286%`** (`46` استاپ) و کاهش پیوسته `Step4+` از `13.22%` به `8.78%` را نشان می‌دهد.

---

## ۷. فهرست کامل خروجی‌های بازتولیدپذیر
- **اطلس بصری ۱۰۵ استاپ (PDF ۱۰۶ صفحه‌ای):** `reports/phase_4_2_signal_quality/FAM_Phase_4_2_Visual_Atlas_105_Stops.pdf`
- **۱۰۵ تصویر مقایسه بصری تک‌بهتک (PNG):** `reports/phase_4_2_signal_quality/visual_atlas/plates/STOP_001_...png` تا `STOP_105_...png`
- **گزارش تحلیلی کامل (Markdown + PDF):** `FAM_Phase_4_2_Full_Forensic_Report_FA.md` و `FAM_Phase_4_2_Full_Forensic_Report_FA.pdf`
- **گزارش رسمی اختلافات با شاخه قبلی:** `FAM_Phase_4_2_Discrepancy_Report_FA.md` و `results/06_discrepancy_audit_vs_prior_42.csv`
- **اکسل کامل ۱۵ شیتی:** `FAM_Phase_4_2_Complete_Forensics.xlsx`
- **اسکریپت‌ها و اجراکننده یکپارچه:** `run_all.sh` و `scripts/01..06_*.py`
- **جداول خام CSV و چک‌سام خروجی‌ها:** `results/01..06_*.csv`