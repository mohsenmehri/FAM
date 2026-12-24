# گزارش مستقل مغایرت‌ها و خطاهای روش‌شناختی (FAM فاز ۴.۳ در برابر فاز ۴.۲)

**تاریخ تهیه:** 2026-12-15  
**مرجع خام بازتولید:** `ea0d114d59b22242039443232e2a006bc98a29a9` + کد دقیق `FAM_Research_3_6B_fix2_PNG.mq5` (blob `e39e129b`)  
**گزارش ممیزی‌شده:** فاز ۴.۲ (`f79ac6e5a263600852444a41c48eaeaa6cb3d7ee`)  
**شاخه اجرایی:** `arena/a9d26105-fam` (ثابت‌شده توسط پلتفرم Arena؛ شاخه `main` و تمام فایل‌های `.mq5` بدون هرگونه تغییر)

---

## ۱. جمع‌بندی اجرایی ممیزی (چرا ممیزی مستقل فاز ۴.۳ ضروری بود؟)

بازتولید کامل از صفر نشان داد که **اعداد پایه حسابداری و شمارش‌های خام فاز ۴.۲** (`6,341` ستاپ، `6,235` TP، `105` `ACCOUNT_STOP`، `1` `BROKER_STOP_OUT`، سود/زیان `-$9,876.80` بسته و `-$10,001.37` واقعی) **۱۰۰٪ درست و قابل تکرار هستند**. با این حال، ممیزی عمیق کد MQL5 و بازآزمایی آماری فاز ۴.۳ **۱۰ مغایرت یا کاستی روش‌شناختی کلیدی** را آشکار کرد که بدون اصلاح آن‌ها، تعدادی از فرضیه‌های ضعیف یا مصنوعی به اشتباه وارد فاز ۵ می‌شدند.

---

## ۲. جدول کامل بازتولید مستقل شاخص‌های کلیدی (فاز ۴.۲ در برابر فاز ۴.۳)

| # | شاخص / ادعای فاز ۴.۲ | مقدار گزارش‌شده در فاز ۴.۲ | مقدار بازتولید مستقل در فاز ۴.۳ | اختلاف | علت ریشه‌ای و وضعیت |
|---:|---|---|---|---|---|
| 1 | Total M1 Bars (MT5 Journal) | `3,936,439` | `3,936,439` | `0` | **EXACT_MATCH** — Verified verbatim from 20261223.log summary |
| 2 | Total Real Ticks (MT5 Journal) | `505,463,350` | `505,463,350` | `0` | **EXACT_MATCH** — Verified verbatim from 20261223.log summary |
| 3 | MT5 Journal Lines (20261223.log) | `3,430,903` | `3,430,903` | `0` | **EXACT_MATCH** — UTF-16LE streaming line count |
| 4 | Total Emitted Signals (FAM_R33 & Log) | `7,237` | `7,237 (Log=7,237)` | `0` | **EXACT_MATCH** — Exact parity across FAM_R33 and 20261223.log |
| 5 | Total Executed Setups (RX_Features) | `6,341` | `6,341` | `0` | **EXACT_MATCH** — 100% DIVERGENCE_TXT_MINOR (894 blocked by active-same-dir gate + 2 OPEN_RETURN_FALSE) |
| 6 | Closed Setups (TP + Research STOP) | `6,340` | `6,340` | `0` | **EXACT_MATCH** — 6,235 TP + 105 ACCOUNT_STOP |
| 7 | Successful TP Setups | `6,235` | `6,235` | `0` | **EXACT_MATCH** — 98.3438% of closed setups (98.3283% of all 6,341) |
| 8 | Research ACCOUNT_STOP ($300 threshold) | `105` | `105` | `0` | **EXACT_MATCH** — 1.6562% of closed setups (105/105 matched in FAM_R36B & PNGs) |
| 9 | Final BROKER_STOP_OUT (SetupID=6341) | `1 (labeled EOT_OPEN in RX)` | `1 (BROKER_STOP_OUT at -4.90% margin)` | `0 (reclassified as true failure)` | **RECLASSIFIED** — Must be included in total failure risk: 106 total failures / 6,341 = 1.6717% |
| 10 | Total Opened Ladder Legs (S1..S5) | `12,882` | `12,882 (S1=6341, S2=3757, S3=1785, S4=725, S5=274)` | `0` | **EXACT_MATCH** — Exact 1-to-1 match with RX MaxStep>=k |
| 11 | MT5 Executed Trade Deals vs Max Deal ID | `25,764 deals` | `25,764 trade deals (#2..#25765)` | `Max Deal ID is #25,765 (+1 Deposit Deal #1)` | **CLARIFICATION** — Deal #1 is $10,000 initial balance deposit; Deals #2..#25765 = 25,764 trade deals (12,882 opens + 12,882 closes) |
| 12 | Closed Setups Net PnL (6,340 setups) | `-$9,876.80` | `$-9,876.80` | `$0.00` | **EXACT_MATCH** — Gross Profit=$24,335.56 vs Gross Loss=-$34,212.36 (closed only) |
| 13 | SetupID=6341 Broker Stop-Out PnL | `-$124.57` | `-$124.57 (-$63.10 + -$61.47)` | `$0.00` | **EXACT_MATCH** — Deal #25764 (-$63.10) + Deal #25765 (-$61.47) at 4703.045 |
| 14 | Total Realized Net PnL (All 6,341) | `-$10,001.37` | `$-10,001.37` | `$0.00` | **EXACT_MATCH** — Final MT5 balance = -$1.37 USD |
| 15 | Profit Factor (Closed / Incl. 6341) | `Not separately reported in P4.2 summary` | `Closed=0.7010 | True=0.6983` | `NEWLY_COMPUTED` | **NEW_METRIC** — GrossProfit=$23,152.64 / GrossLoss=$33,029.44 (or $33,154.01) |
| 16 | Peak-to-Trough Balance Drawdown | `Not separately reported in P4.2 summary` | `$10,206.41 (100.01% from peak $10,205.04)` | `NEWLY_COMPUTED` | **NEW_METRIC** — Full account wipeout (100.01% of peak balance) |
| 17 | Minimum Observed Margin Level (R35D/Log) | `-4.90% at stop-out` | `R35D min=5.83% | Stop-out=-4.90% | <100%: 2 setups | <500%: 7` | `NEWLY_COMPUTED` | **NEW_METRIC** — Margin stress escalated rapidly in 2025-2026 as Gold > $3,000-$4,600 & balance shrank |
| 18 | DivergenceCandidates Total Rows | `1,118,248 (571,705 REG / 546,543 HID)` | `1,118,248 (571,705 REG / 546,543 HID)` | `0` | **EXACT_MATCH** — 100% parity with full ZIP CSV |
| 19 | Stop PNG Screenshots Verified | `105 (47 LONG / 58 SHORT)` | `105 (47 LONG / 58 SHORT)` | `0` | **EXACT_MATCH** — 0 Win PNGs (inp_win_screenshot_enable=false) |
| 20 | Execution Engine Scale Identity | `Claimed 226 TIER_A_OTHER_SCALE` | `100% (6,341/6,341) executed on MINOR ONLY` | `Misleading label on 226 setups` | **DISCREPANCY_FOUND** — Log L054-L057 proves ONLY inp_reference_use_minor=true; 226 rows were MINOR executions whose exact 3 pivots happened to be logged under another scale in DC |
| 21 | Tier-B DC Logger Quality/Prominence Join | `Joined wrong (P1',P2') DC scores onto 2,462 Tier-B setups` | `Marked DC_* as UNKNOWN on 2,462 Tier-B setups; Exec P1..P3 100% exact via RX+Log` | `2,462 rows contaminated in P4.2 DC_* stats` | **DISCREPANCY_FOUND** — ReferenceResearchFindBest maximizes QualityScore ignoring LineClear/active_end, picking different (P1',P2') on 2,462 setups |
| 22 | M1..H4 ATR Period in RX_Features | `P4.2 called RX M1_ATR generic ATR` | `Verified ATR(4) in RX_Features vs ATR(14)*2.5 in ATRDistance` | `Period clarification` | **CLARIFICATION** — MQ5 L47200 INDICATOR_AUDIT: DiagMtfATR=ATR(4), LadderATR=ATR(14)x2.50, DatasetFastEMA=EMA20, DiagPngFastEMA=EMA30 |
| 23 | Matched 525 Wins Unique Count | `Presented as 525 matched wins (no reuse adjustment)` | `499 unique wins + 26 reused twice` | `26 duplicate win slots unadjusted` | **DISCREPANCY_FOUND** — Re-tested in Mission 3 with Method A (no replace), Method B (dependence adj), Method C (regime controlled) |
| 24 | Paired Wilcoxon Feature Scope & FDR | `Tested only 50 hand-picked features (m=50 BH-FDR)` | `233 univariate in P4.2 (463 raw RX cols) -> ALL eligible features tested in Mission 4` | `Post-selection m=50 vs full m~233 FDR inflation (~4.6x)` | **DISCREPANCY_FOUND** — Re-tested across ALL eligible features with full BH-FDR, Holm, and Block Bootstrap in Mission 4 |
| 25 | Real Tick Price History Availability | `P4.2 stated NO OHLC/tick history available` | `Found real XAUUSD ticks 2014.01.01–2014.05.01 (310 MB CSV on origin/main)` | `Covers 138 setups incl. STOP_001 (S0091) + 70 SELL wins` | **DISCREPANCY_FOUND** — Reconstructed 100% real M1 candlesticks for covered 2014 window; refused synthetic candles for uncovered 2014.05–2026.02 |

---

## ۳. تشریح دقیق ۱۰ مغایرت و کشف جدید فاز ۴.۳

### مغایرت ۱ (بحرانی — هویت پیوت و آلودگی داده‌های `DivCand`):
- **ادعای ضمنی فاز ۴.۲:** اتصال جدول `DivCand` (`1,118,248` ردیف) روی `(P3Time, Side)` منجر به `3,653` تطابق `Tier-A MINOR`، `226` تطابق `Other-Scale` و `2,462` تطابق `Tier-B` شد و روی امتیازهای `DC_QualityScore` و `DC_ProminenceScore` تحلیل صورت گرفت.
- **کشف قطعی فاز ۴.۳ (کدکاوی خط‌به‌خط MQL5):**
  1. **۱۰۰٪ (`6,341/6,341`) پیوت‌های واقعی اجرا** در `RX_Features` با ژورنال (`DIVERGENCE_TXT_SIGNAL`) و `FAM_R33` تطابق کامل دارند و همه `6,341` اجرا صرفاً `DIVERGENCE_TXT_MINOR` بوده‌اند (حتی `226` مورد `Other-Scale` نیز در اجرا `MINOR` بودند!).
  2. بین تابع اجرای زنده `ReferenceFindPattern` (`L16981`) و لاگر تحقیقاتی `ReferenceResearchFindBest` (`L16806`) **۴ تفاوت کدی** وجود دارد (جستجوی نخستین `(i,j)` معتبر در برابر بیشینه `QualityScore`؛ گیت سخت `LineClear` در برابر پرچم غیرفعال؛ قفل هم‌پوشانی `a.pi <= state.active_end`؛ گیت سخت `CheckZoneConfig`).
  3. **۹۹.۰٪ (`2,437/2,461`) ردیف‌های `Tier-B`** به این دلیل دچار واگرایی پیوت `(P1', P2')` شده‌اند که لاگر تحقیقاتی یک واگرایی عریض‌تر (`56.95` در برابر `42.75` کندل) را انتخاب کرده که در تست `LineClearPass` **رد شده است (`0`)**!
  4. **نتیجه مهلک روی امتیازهای `DivCand`:** با حذف `2,462` ردیف آلوده `Tier-B`، روی `3,879` معامله دارای تطابق دقیق سه‌پیوت (`Tier-A`)، هر دو امتیاز **`DC_QualityScore` (`MW p = 0.2239`)** و **`DC_ProminenceScore` (`MW p = 0.1582`) کاملاً بی‌معنی (`REJECTED`)** می‌شوند!

### مغایرت ۲ (بحرانی — تکرار بردها در مطالعه جفت‌سازی ۵۲۵تایی):
- **فاز ۴.۲:** ۵۲۵ اسلات جفت‌شده برای ۱۰۵ استاپ (نسبت ۱:۵) بدون گزارش صریح تکرار و بدون تعدیل واریانس وابستگی ساخته شد.
- **بازتولید فاز ۴.۳:** ممیزی فایل `05_matched_525_stop_win_pairs.csv` نشان داد این ۵۲۵ اسلات تنها شامل **`499` برد یکتا** بوده است (`473` برد یک‌بار و **`26` برد دو بار**) که بدون تعدیل همبستگی کنترل مشترک تحلیل شده بودند.
- **اصلاح فاز ۴.۳:** اجرای ۳ روش مستقل (روش A: بدون جایگذاری بهینه سراسری با `linear_sum_assignment` و **۵۲۵ برد کاملاً یکتا**؛ روش B: با جایگذاری + تعدیل دقیق کوواریانس کنترل مشترک و اندازه نمونه موثر `Kish N_eff`؛ روش C: کنترل رژیم بازار با Leave-Family-Out غیرچرخشی) در ۴ پنجره سخت‌گیرانه `±30, ±90, ±180, ±365` روز بدون هیچ‌گونه گسترش پنهان پنجره.

### مغایرت ۳ (بحرانی — سوگیری پس‌انتخاب `m=50` در برابر `m=243` در اصلاح BH-FDR):
- **فاز ۴.۲:** در بخش جفت‌سازی (`05_match_525_wins_and_build_visual_atlas.py`) تنها **`50` ویژگی دست‌چین‌شده** پس از مشاهده آزمون‌های تک‌متغیره وارد آزمون جفتی و BH-FDR شدند؛ این کار مقادیر `FDR q` را حدود **۴.۶ برابر خوش‌بینانه‌تر** از آزمون کامل `m=243` نشان داد!
- **اثر اصلاح در فاز ۴.۳:** با آزمون کامل هر **`243` ویژگی واجدشرایط** (`2` ویژگی نامعتبر `ChangeOfCharacterFlag` با واریانس صفر و `ExactMatched_DC_QualityScore` با ۳۸.۸٪ نبودداده حذف شدند):
  - **`H1_BB_Width_ATR`** (`PairA q = 0.0633`, `Holm p = 0.608`, `PairC LFO p = 0.071`) به `PARTIALLY_VALIDATED` تنزل یافت.
  - **`H1_Dir_BB_Position`** (`PairA q = 0.0851` + **تغییر علامت بین دوره ۲۰۱۴–۲۰۱۹ و ۲۰۲۰–۲۰۲۶!**) به `INCONCLUSIVE` تنزل یافت.
  - **`H4_Dir_Stoch_K`** (`q = 0.1124`) و **`H1_Dir_RSI`** (`q = 0.1064`, `PairC p = 0.244`) به `PARTIALLY_VALIDATED` تنزل یافتند.
  - **`M30_Dir_MACD_Signal_ATR`** (`q = 0.1234`, `BlockBoot p = 0.059`, `PairC p = 0.051`) به **`REJECTED`** تنزل یافت.
  - در مقابل، ۲ ویژگی جدید که در فهرست ۵۰تایی فاز ۴.۲ اصلاً نبودند (**`M5_Dir_ROC5_ATR`** و **`Gann_M15_FanDir_Aligned`**) از تمامی آزمون‌های سخت‌گیرانه فاز ۴.۳ سربلند بیرون آمدند و **`VALIDATED`** شدند!

### مغایرت ۴ (بحرانی — فروپاشی کامل `DivPriceSlope` زیر کنترل رژیم و داده‌های پرت):
- **فاز ۴.۲:** برای `DivPriceSlope` اندازه اثر تک‌متغیره بزرگ (`d = +0.673`) گزارش شد.
- **فاز ۴.۳:** این اثر **۱۰۰٪ مصنوعی و ناشی از تورم قیمت اسمی طلا (`$1,200 -> $4,600`) و چولگی راست شدید** بود. در روش A (`Wilcoxon p = 0.115`, `q = 0.283`) و روش C کنترل رژیم (**`p = 0.9198`!**) کاملاً نابود شد (`0/12` پیکربندی در Wilcoxon) -> حکم قطعی **`REJECTED`**.

### مغایرت ۵ (مهم — ناپایداری پنجره‌ای `Gann_H4_WaveBars_Num`):
- در پنجره وسیع `±365` روز `Gann_H4_WaveBars_Num` از `PairA BH-FDR q = 0.0451` و `PairC p = 0.0090` عبور می‌کند، اما در پنجره‌های محلی تنگ‌تر (`±30d` و `±90d`) **فرو می‌ریزد (`C90 p = 0.4506`) و حتی در یک پیکربندی تغییر علامت می‌دهد (`7/12` Wilcoxon، `SignConsistent = 0`)**. بنابراین برخلاف ظاهر اولیه، به **`PARTIALLY_VALIDATED` (حساس به پنجره و رژیم)** محدود شد.

### مغایرت ۶ (مهم — ابهام در `ConfirmDelaySec = 60s`):
- **فاز ۴.۲:** ذکر شده بود `ConfirmDelaySec` در ۱۰۰٪ موارد ۶۰ ثانیه است.
- **فاز ۴.۳:** مقدار دقیق **`6,327 / 6,341` (`99.78%`)** برابر `60s` است و در **`14` معامله (`0.22%`)** که پیوت P3 درست پیش از شکاف رول‌اوور روزانه یا آخر هفته قرار داشته، تاخیر تایید بین `120s` تا `180,060s` بوده است.

### مغایرت ۷ (مهم — شمارش دقیق استاپ‌ها در دوره ۱ و ۲):
- بر مبنای `SignalTime`، دوره اول (`2014–2019`) شامل **`31` استاپ از `2,571` معامله (`1.206%`)** و دوره دوم (`2020–2026`) شامل **`74` استاپ از `3,769` معامله (`1.963%`)** است (در برخی ارجاعات روایی `32/73` ذکر شده بود).

### مغایرت ۸ (بسیار مهم — اثبات ریشه کدی باگ `QCNoFutureLeak = 0` / `QCValid = 0`):
- **فاز ۴.۳ (اثبات خط‌به‌خط MQL5):** در خط `19015` (`ReferenceHandleSignal`) زمان کندل بسته‌شده `bar.time` (`t1`) به جای `TimeCurrent()` (`t0`) به عنوان `sn.entry_time` پاس داده می‌شود. سپس در خط `22876` (`Fill_QC`) شرط `if(... || t0 > sn.entry_time)` چون `t0 = M1_FormingBarTime` همیشه ۱ دقیقه جلوتر از `t1` است، در **`6,341 / 6,341` (`100.00%`)** موارد خطای کاذب `bars_strictly_closed = false` -> `QCNoFutureLeak = 0` -> `QCValid = 0` تولید می‌کند؛ در حالی که ممیزی مستقل روی هر ۶ تایم‌فریم ثابت کرد **صفر نشت آینده واقعی (`0 / 98,582` بررسی)** رخ داده است.

### مغایرت ۹ (بسیار مهم — راستی‌آزمایی `EMA20` در برابر `EMA30` و `ATR4` در برابر `ATR14` با تیک واقعی):
- با تجمیع `111,448` کندل واقعی M1 از آرشیو تیک ۲۰۱۴ و مقایسه روی هر `138` معامله پوشش‌داده‌شده، به شکل عددی ثابت شد: `M1 Close` خطای میانه `0.0000 USD`، **`M1_ATR` در دیتاست دقیقاً `ATR(4)`** (`err=0.032 USD`) و **`ATRDistance` دقیقاً `ATR(14) × 2.50`** (`err=0.0024 USD`) است، و PNGها `EMA(30)` رسم می‌کنند در حالی که دیتاست `EMA(20)` دارد (`err=0.0023 USD`).

### مغایرت ۱۰ (بسیار مهم — پرونده کامل `SetupID=6341` و جداسازی از `ACCOUNT_STOP`):
- زیان واقعی `-$124.57` سنت‌به‌سنت از ژورنال بازتولید شد (`Deal #25765: -$61.47` + `Deal #25764: -$63.10` = `-$124.57` -> موجودی نهایی `-$1.37` در سطح مارجین `-4.90%`). ثابت شد `OnDeinit` صرفاً به دلیل `RuntimePositionCount=0` این ورشکستگی واقعی را `EOT_OPEN (0.00)` ثبت کرده بود.

---

## ۴. هشدارهای حاکمیتی که در فاز ۴.۳ به شکل صریح تثبیت شدند
1. **هیچ هولدآوت دست‌نخورده (Untouched Holdout) پس از ۲۰۲۶ وجود ندارد:** کل داده `2014–2026` پیش‌تر در فاز ۴.۲ مشاهده شده است؛ بنابراین نتایج Walk-Forward تو در تو (`AUC = 0.614–0.659`) یک آزمون فشار زمانی بدون نشت داخلی هستند و نه تایید نهایی آینده‌نگر.
2. **هیچ زیرمجموعه تاریخی معادل بک‌تست واقعی MT5 نیست:** فیلترکردن ردیف‌های تاریخی، هم‌پوشانی و قفل هم‌جهت (`894` سیگنال مسدودشده `SAME_DIRECTION_SETUP_ACTIVE`) را بازشبیه‌سازی نمی‌کند.
3. **هیچ تغییری در EA عملیاتی یا `main` اعمال نشده و نباید اعمال شود** تا زمانی که آزمون آینده‌نگر و بک‌تست واقعی MT5 در فاز ۵ انجام گیرد.
