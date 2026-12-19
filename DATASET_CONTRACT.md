# قرارداد جامع دیتاست پژوهشی و برنامه اصلاحات Observational — FAM 9.243 (آماده‌سازی بک‌تست ۱۲ ساله)

**نسخه سند:** `1.0 (Phase 1 — Documentation & Design Only)`  
**تاریخ تهیه:** `2026-12-15` (مطابق ساعت محیط سندباکس)  
**مبنای کد مرجع بررسی‌شده:**
- **کامیت مرجع پژوهشی:** `d742dc7b7ba2c1781a53d7eec0b01243db7fcdd5` (`origin/review/fam-fast-backtest-no-png-2026-12-20`) — سورس `60,160` خط، `SHA256 = a3b694916e2367e0fe827889b3f3ca9a2718d2987e504d13340c80c716c645e9`
- **شاخه و کامیت پروفایلر:** `origin/audit/fam-923-profiler` / `7adff724d5d3a3fca39da28beaf4cd96a6a43180` — سورس `60,389` خط، `SHA256 = 8cad559dddf690dab16b82dc3570ebc2584136284fd8468a07fba93164f01d99`
- **آرتیفکت نمونه راستی‌آزمایی‌شده:** `origin/main:test1/` (`15` فایل خروجی `FILE_COMMON` از بک‌تست `2014.02.01–2014.04.20` روی `XAUUSD`)

**وضعیت شاخه گیت و قیود محیط:**
- این سند روی شاخه ثابت نشست Arena یعنی **`arena/a9d26105-fam`** ثبت و پوش شده است (نام شاخه فعال نشست توسط پلتفرم قفل است و امکان ایجاد/تغییر شاخه به `research/fam-923-dataset-contract` درون این نشست وجود ندارد؛ در صورت نیاز کاربر می‌تواند به‌صورت محلی دستور `git checkout -b research/fam-923-dataset-contract 7adff72` را اجرا و این سند را روی آن منتقل کند).
- **صفر تغییر در فایل‌های `.mq5`**، **صفر Merge**، و **عدم دسترسی به MetaEditor / MT5 / Wine** در محیط سندباکس (هیچ کامپایل یا بک‌تست واقعی در این مرحله اجرا نشده است).
- تمام شماره خطوط ارجاع‌شده در این سند (مگر آنکه صراحتاً `d742dc7` قید شود) منطبق با سورس `7adff72` در مسیر `Bot/v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched.mq5` هستند.

---

## اصول غیرقابل‌مذاکره (Non-Negotiable Invariants)

1. **ممنوعیت مطلق تغییر در منطق معاملاتی:** هیچ تغییری در منطق ورود و خروج، تشخیص سیگنال معاملاتی (`ReferenceFindPattern` / `ReferenceProcessPivot` / `ReferenceNewSignal`)، فیلترهای ورود (`ReferenceReadFilters` / `ReferenceFiltersOK` / `ReferenceCanOpenNewSetup`)، مدیریت Partial Fill، مدیریت پنج پله (`ManageReferenceSetup`)، ضرایب پله‌ها (`ReferenceStepMultiplier`: `1x, 2x, 3x, 4x, 5x`)، محاسبات سود/زیان/BE/TP/SL و مقادیر پیش‌فرض تمام `input`ها مجاز نیست.
2. **حفظ کامل تمام قابلیت‌های پژوهشی:** هیچ قابلیت پژوهشی حذف یا خاموش نمی‌شود.
3. **اصل Observational Purity:** تمام مسیرهای ثبت، بافرینگ، انتقال فایل و تولید Manifest باید کاملاً **مشاهده‌ای (Read-Only نسبت به وضعیت معاملاتی)** باشند؛ یعنی خروجی معاملات (`SetupID`، زمان/قیمت ورود و خروج، تعداد پله‌ها، PnL، تیکت‌ها و توالی سفارش‌ها) باید قبل و بعد از هر اصلاح **بایت‌به‌بایت هم‌ارز** باقی بماند.
4. **دست‌نخوردگی شاخه‌های مرجع:** `d742dc7`، `7adff72` و `main` بدون تغییر باقی می‌مانند و هیچ Merge انجام نمی‌شود.

---

## بخش ۱: نمودار کامل زنجیره تولید داده‌ها (End-to-End Data Lineage — FAM 9.243 / `7adff72`)

```text
====================================================================================================
                                 چرخه حیات اجرای بک‌تست FAM 9.243 (7adff72)
====================================================================================================

[1] OnInit() (L46584)
 ├── FAMPerfStart(g_testing) (L46589)            ──► فعال‌سازی تایمرها و شمارنده‌های پروفایلر (فقط در Tester؛ در d742dc7 وجود ندارد)
 ├── ME_Initialize() (L46613)                    ──► صفر کردن g_market_edge_records[500]  (⚠️ بدون هیچ Caller برای ثبت!)
 ├── StopScreenshotEnabled() / WinScreenshotEnabled() (L46599/46605)
 │                                               ──► در Tester با پیش‌فرض inp_tester_screenshot_enable=false (L1295): خاموش
 └── RX_BeginRun() (L46864)                      ──► تولید RunID = "RX_<TimeCurrent>_<_Symbol>" و آماده کردن g_rx_rows/g_rx_events

[2] OnTick() (L48653) — روی هر تیک و هر کندل جدید
 ├── FlushPendingStopShots(false) (L48657/48713) ──► صف اسکرین‌شات‌های معوق STOP (با پیش‌فرض Tester: خالی)
 ├── [روی کندل جدید cur_bar != last_bar]
 │    ├── ME_UpdateOnNewClosedBar() (L48669)     ──► حلقه روی g_market_edge_count (فعلاً 0 تکرار ⚠️)
 │    └── ProcessNewBar() (L48671)               ──► بازخوانی اندیکاتورهای M1 و کشینگ MTF (M5..H4 فقط روی بار جدید هر TF)
 │
 └── ReferenceProcessNewBar(cur_bar) (L17622)    ──► موتور اصلی واگرایی 9.243 (روی کندل‌های بسته‌شده بدون Lookahead)
      └── ReferenceProcessClosedBar(bar, boundary, may_trade, replay, research_log_allowed) (L17587)
           ├── [مسیر A — مشاهده‌ای/پژوهشی: ALL 4 SCALES + REGULAR & HIDDEN]
           │    └── ReferenceResearchProcessClosedBar(long_ok, short_ok, bar.time, !warmup) (L16943)
           │         └── برای scale ∈ {MAJOR, MID_MAJOR, MINOR, SUPER_MINOR} × {BUY, SELL}:
           │              └── ReferenceResearchProcessPivot() (L16933)
           │                   └── ReferenceResearchLogCandidates() (L16911)
           │                        ├── ReferenceResearchFindBest(..., hidden=false) ──► بهترین کاندید REGULAR
           │                        ├── ReferenceResearchFindBest(..., hidden=true)  ──► بهترین کاندید HIDDEN (اگر inp_div_research_hidden)
           │                        └── [FILE_COMMON | Open/Seek/Write/Close در هر بار!]
           │                             ──► [DS-02] FAM_MT5Research_*_DivergenceCandidates.csv (55 ستون، ';')
           │
           └── [مسیر B — موتور سیگنال معاملاتی: فقط REGULAR و فقط Scaleهای فعال (پیش‌فرض: MINOR)]
                └── ReferenceProcessPivot(g_ref_bull/bear[scale], ...) (L17605/17611)
                     └── ReferenceFindPattern() (L16954)  ──► فقط REGULAR + Zone + LineClear + Filters
                          └── if(ReferenceNewSignal && may_trade) ──► ReferenceHandleSignal() (L17514)
                               ├── GannResearchExportAtSignal(bullish, bar.time, asof_time, bar.close) (L17520)
                               │    └── [FILE_COMMON | 6 تایم‌فریم M1..H4 | Open/Write/Close]
                               │         ──► [DS-03] FAM_MT5Research_*_GannSignal.csv (31 ستون، ';')
                               │             (⚠️ اجرا قبل از گیت‌های DIRECTION / SESSION / CanOpenNewSetup!)
                               └── [پس از عبور از گیت‌های معاملاتی] ──► OpenReferenceTrade() (L17570)
                                    └── CreateSetupWithPrediction() (L20740)
                                         ├── CF_LogEvent(idx, 0, 1, ..., "A", "NONE", ...) (L20811)
                                         │    └── [AGENT_SANDBOX بدون FILE_COMMON | static fh بدون Close ⚠️]
                                         │         ──► [DS-08] CF_events_m0.csv (28 ستون، ';')
                                         └── PlaceEntry(..., step=1) ──► ReferenceSyncFirstFill() (L20818)
                                              ├── RecordPositionOpenRowsForOrder(idx, 1, ...) (L20732) ──► g_position_open_records[]
                                              └── RX_CaptureStep1Snapshot(idx, pos_id, ...) (L20733)   ──► g_rx_rows[] + g_rx_events[]

[3] چرخه حیات پوزیشن (ManageSetups / ManageReferenceSetup / CloseSetupWithReason / HandleExternalClose)
 ├── پر شدن پله‌های 2..5 (ReferenceSyncPendingOrders)
 │    ├── RecordPositionOpenRowsForOrder(idx, step, ...) (L44478) ──► g_position_open_records[]
 │    └── RX_RecordStepOpen(idx, step, fill_price) (L44480)       ──► g_rx_rows[] + g_rx_events[]
 ├── بسته شدن ستاپ (CloseSetupWithReason L45100 / HandleExternalClose L48850)
 │    ├── FinalizePositionOpenRecordsForSetup() (L45193 / L48895) ──► نهایی‌سازی لیبل‌های PositionOpen & StepPlacement
 │    ├── RX_RecordExitRequested() / RX_FinalizeSetup() (L45135/45195/48897) ──► نهایی‌سازی لیبل‌های RX
 │    ├── CaptureStopScreenshotForSetup() (L45132/45178/48879)    ──► [DS-10a] StopScreenshots\LONG|SHORT\*.png (در Tester فعلاً مسدود)
 │    └── CaptureWinScreenshotForSetup()  (L45180/48881)          ──► [DS-10b] WinScreenshots\LONG|SHORT\*.png  (در Tester فعلاً مسدود)

[4] OnDeinit(reason) (L47177) — خروجی نهایی و پاک‌سازی
 ├── L47180: FlushPendingStopShots(true)
 ├── L47186–47196: if(g_testing) { FinalizePositionOpenRecordsForSetup("EOT_OPEN"); RX_CensorOpenSetups(); }
 ├── L47214–47225: if(inp_export_position_open_dataset && !inp_enable_export)  [FILE_COMMON | SafeOpenCSV]
 │    ├── ExportPositionOpenDatasetCSV()             ──► [DS-06] PositionOpenDataset_<SYM>.csv (483 ستون)
 │    ├── ExportStepPlacementResearchCSV()           ──► [DS-07] StepPlacementResearch_<SYM>.csv (76 ستون)
 │    ├── ExportStep1OutcomeComparisonCSV()          ──► Step1_OutcomeComparison_<SYM>.csv (279 ستون)
 │    ├── ExportStep1OutcomeComparisonSummaryCSV()   ──► Step1_OutcomeComparison_Summary_<SYM>.csv (7 ستون)
 │    ├── ExportPositionOpenIndicatorStatsCSV()      ──► PositionOpenIndicatorStats_<SYM>.csv (11 ستون)
 │    └── ExportPositionOpenSummaryReport()          ──► PositionOpenSummary_<SYM>.txt
 ├── L47229–47233: if(inp_enable_market_edge_collector)  [FILE_COMMON | SafeOpenCSV]
 │    ├── ME_CensorActiveOnDeinit()                  ──► (فعلاً 0 رکورد ⚠️)
 │    └── ME_ExportCSV()                             ──► [DS-04] MarketEdge_<VER>_<SYM>.csv (303 ستون؛ فعلاً 0 ردیف ⚠️)
 ├── L47237: ExportProfileStatisticsCSV()            ──► ProfileStats_<SYM>_<PROFILE>.csv (20 ستون)
 ├── L47238: RX_ExportAll()                          ──► [DS-05] RX_<SYM>_<RunID>_{Features(463), Labels(33),
 │                                                       SetupLifecycleEvents(8), Manifest.json, DatasetQualityReport.html}
 ├── L47239: GannFanDeleteChartObjects()
 ├── L47240: S2D_FinalCleanupOnly(reason)
 └── L47241: FAMPerfReport(reason)                   ──► [DS-09] AGENT_SANDBOX: PERF_AUDIT_<tick>_<us>.csv (11 ستون، بدون FILE_COMMON ⚠️)
                                                         + Journal: PERF_AUDIT|BEGIN ... END  (فقط در 7adff72؛ در d742dc7 غایب)
     (⚠️ CF_LogEvent دارای static int fh است و هرگز در OnDeinit بسته یا Flush نهایی نمی‌شود!)
```

---

## بخش ۲: خلاصه تطبیقی قرارداد ۱۰ دیتاست (Contract Overview Matrix)

| شناسه | نام Dataset | محل ذخیره فعلی | قالب / جداکننده | تعداد ستون | وضعیت فعلی در `7adff72` (`d742dc7`) |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **DS-01** | **Regular & Hidden Divergence** *(دو مسیر تولید: سیگنال معاملاتی و کاندید پژوهشی)* | سیگنال: Journal + `PositionOpen`/`RX`/`Gann`<br>کاندید: `FILE_COMMON` (`DS-02`) | ترکیبی (در `DS-02`: `;`، بدون BOM/Excel `sep=`) | در `DS-02`: `55` | فعال (Regular در هر دو مسیر؛ Hidden فقط در مسیر پژوهشی `DS-02`) |
| **DS-02** | **DivergenceCandidates** (`FAM_MT5Research_*_DivergenceCandidates.csv`) | `FILE_COMMON` | CSV (`;`)، UTF-8، بدون `sep=,` | `55` | فعال (`19,337` ردیف در `test1`) — ⚠️ Open/Close روی هر کاندید |
| **DS-03** | **GannSignal** (`FAM_MT5Research_*_GannSignal.csv`) | `FILE_COMMON` | CSV (`;`)، UTF-8، بدون `sep=,` | `31` | فعال فقط روی سیگنال‌های موتور Reference (`606` ردیف = `101×6` در `test1`) — ⚠️ بدون پوشش کاندیدهای غیرسیگنالی و بدون `SetupID` |
| **DS-04** | **MarketEdge** (`MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_<SYM>.csv`) | `FILE_COMMON` | CSV (`,`)، UTF-8 BOM + `sep=,` | `303` | ❌ **خالی (`0` ردیف)** — توابع ثبت `ME_RegisterConfirmedDivergence` و `ME_MarkExecuted` بدون Caller هستند |
| **DS-05** | **RX Features** (+ `Labels`, `Events`, `Manifest`, `QualityHTML`) | `FILE_COMMON` | CSV (`,`)، UTF-8 BOM، بدون `sep=,` | Features: `463`<br>Labels: `33`<br>Events: `8` | فعال (`92` ستاپ / `268` رویداد در `test1`) — ⚠️ `ArrayResize` بدون `reserve` + `FileClose` بدون `FileFlush` صریح |
| **DS-06** | **PositionOpenDataset** (+ ۴ گزارش مکمل) | `FILE_COMMON` | CSV (`,`)، UTF-8 BOM + `sep=,` | `483` | فعال (`175` پوزیشن در `test1`) — ⚠️ نام فایل ایستا (بدون `RunId`؛ بازنویسی بین اجراها) |
| **DS-07** | **StepPlacement** (`StepPlacementResearch_<SYM>.csv`) | `FILE_COMMON` | CSV (`,`)، UTF-8 BOM + `sep=,` | `76` | فعال (`175` ردیف در `test1`) — ⚠️ نام فایل ایستا (بدون `RunId`) |
| **DS-08** | **CF Events** (`CF_events_m<inp_cf_mode>.csv`) | ❌ **Agent Sandbox (بدون `FILE_COMMON`)** | CSV (`;`)، ANSI/UTF-8، `\n` | `28` | ⚠️ فقط Step `0->1` لاگ می‌شود؛ خارج از `FILE_COMMON`؛ **`static fh` هرگز در `OnDeinit` بسته نمی‌شود** |
| **DS-09** | **Performance Audit** (`PERF_AUDIT_<tick>_<us>.csv` + Journal) | ❌ **Agent Sandbox (بدون `FILE_COMMON`)** | CSV (`,`)، UTF-8 (`CP_UTF8`) | `11` | فعال فقط در `7adff72` (در `d742dc7` وجود ندارد) — خارج از `FILE_COMMON` |
| **DS-10** | **Stop & Win Screenshots** (`StopScreenshots\`, `WinScreenshots\`) | Agent Sandbox **و** `FILE_COMMON` (با `copy_common=true`) | PNG 24-bit خالص MQL5 | باینری PNG | در `d742dc7` و `7adff72` با پیش‌فرض `inp_tester_screenshot_enable=false` در Tester غیرفعال (`0` فایل) |

---

## بخش ۳: قرارداد تفصیلی هر ۱۰ دیتاست (هر دیتاست با ۹ بند الزامی)

---

### DS-01: Regular & Hidden Divergence (تولید دوگانه: سیگنال معاملاتی در برابر کاندید پژوهشی)

1. **نام Dataset:**  
   - **مسیر معاملاتی (فقط Regular):** خروجی مستقل CSV ندارد؛ سیگنال تأییدشده در Journal با پیشوند `DIVERGENCE_TXT_SIGNAL|...` (`L17522`) ثبت شده و هندسه `P1/P2/P3` آن از طریق متغیرهای سراسری `g_live_div_*` (`L17546–17567`) به `GannSignal` (`DS-03`)، `RX Features` (`DS-05`)، `PositionOpenDataset` (`DS-06`) و `Stop/Win Screenshots` (`DS-10`) تزریق می‌شود.  
   - **مسیر پژوهشی (Regular + Hidden):** در فایل `FAM_MT5Research_<MODE>_<MAGIC>_<SYM>_<RunId>_DivergenceCandidates.csv` (`DS-02`) ذخیره می‌شود و نوع آن با ستون `PatternType ∈ {"REGULAR", "HIDDEN"}` تفکیک می‌گردد.
2. **تابع تولیدکننده:**  
   - **مسیر معاملاتی (Regular):** `ReferenceFindPattern()` (`L16954`) + `ReferenceProcessPivot()` + `ReferenceHandleSignal()` (`L17514`)  
   - **مسیر پژوهشی (Regular & Hidden):** `ReferenceResearchFindBest()` (`L16804–16878`) + `ReferenceResearchLogCandidates()` (`L16911–16932`)
3. **زنجیره فراخوانی واقعی:**  
   - `OnTick()` (`L48653`) → `ReferenceProcessNewBar(cur_bar)` (`L17622`) → `ReferenceProcessClosedBar(...)` (`L17587`)  
   - انشعاب پژوهشی (`L17597`): `ReferenceResearchProcessClosedBar()` (`L16943`) → `ReferenceResearchProcessPivot()` (`L16933`) → `ReferenceResearchLogCandidates()` (`L16911`) → `ReferenceResearchFindBest(..., hidden=false)` و `ReferenceResearchFindBest(..., hidden=true)`.  
   - انشعاب معاملاتی (`L17601–17620`): حلقه `scale = 0..3` → `ReferenceProcessPivot()` → `ReferenceFindPattern()` → `ReferenceNewSignal()` → `ReferenceHandleSignal()` (`L17514`).
4. **شروط فعال‌شدن ثبت:**  
   - **مسیر پژوهشی (Regular):** `inp_div_research_export = true` (`L1061`)، `!warmup` (`L17641`)، تشکیل پیوت قیمتی معتبر و جفت‌شدن با RSI در بازه `inp_reference_match_bars = 3` (`ReferenceAddPair`)، حداقل ۳ پیوت (`state.count >= 3`)، رعایت `inp_reference_min_gap = 8`، `inp_reference_max_gap = 150`، `inp_reference_max_span = 90`، و شرط هندسی Regular (`BUY`: قیمت LL با تلرانس `pt` و RSI HL با تلرانس `rt`؛ `SELL`: قیمت HH و RSI LH — خطوط `L16829–16834`). روی **هر ۴ مقیاس** (`MAJOR=8`, `MID_MAJOR=5`, `MINOR=3`, `SUPER_MINOR=2`) مستقل از فیلترهای معاملاتی اجرا می‌شود.  
   - **مسیر پژوهشی (Hidden):** تمام شروط بالا به‌علاوه `inp_div_research_hidden = true` (`L1062`) و شرط هندسی Hidden (`BUY`: قیمت HL و RSI LL؛ `SELL`: قیمت LH و RSI HH — خطوط `L16838–16843`).  
   - **مسیر معاملاتی (فقط Regular):** علاوه بر شروط هندسی Regular، مقیاس باید فعال باشد (پیش‌فرض: فقط `inp_reference_use_minor = true` در `L1014`)، `CheckZoneConfig` برای هر سه پیوت pass شود (`L16960/16969/16978`)، `ReferenceSegmentClear` (`inp_reference_check_line = true`) برقرار باشد، `ReferenceFiltersOK` (`long_ok`/`short_ok`) و `ReferenceNewSignal` (عدم هم‌زمانی مخالف و رعایت `inp_reference_min_signal_bars`) pass شوند، و `may_trade = !warmup && latest` باشد (`L17639`).
5. **ستون‌های خروجی:**  
   - در مسیر پژوهشی: عیناً ۵۵ ستون `DS-02` با کلیدهای تفکیک `Side ∈ {BUY, SELL}`، `PatternType ∈ {REGULAR, HIDDEN}`، `PivotScale ∈ {MAJOR, MID_MAJOR, MINOR, SUPER_MINOR}` و پرچم‌های تطبیق با موتور معاملاتی (`LineClearPass`, `LegacyFiltersPass`, `LegacyZonePass`).  
   - در مسیر معاملاتی: ستون‌های `DIV_P1..P3_Price/RSI/Shift`, `DIV_Gap12/23/Span` در `PositionOpenDataset` (`DS-06`) و `P1..P3Time/Price/RSI`, `SignalSource` در `RX Features` (`DS-05`).
6. **مسیر ذخیره فایل:**  
   - مسیر پژوهشی: `%APPDATA%\MetaQuotes\Terminal\Common\Files\FAM_MT5Research_<MODE>_<MAGIC>_<SYM>_<RunId>_DivergenceCandidates.csv` (`FILE_COMMON`).  
   - مسیر معاملاتی: تعبیه‌شده در فایل‌های `FILE_COMMON` (`DS-03`, `DS-05`, `DS-06`) و لاگ Tester Journal (`<MT5_DATA_DIR>\Tester\logs\YYYYMMDD.log`).
7. **نحوه Flush و Close:**  
   - مسیر پژوهشی: مطابق `DS-02` (`FileOpen` / `FileWrite` / `FileClose` در هر کاندید).  
   - مسیر معاملاتی: مطابق فایل‌های مقصد (`DS-03`, `DS-05`, `DS-06`).
8. **روش تشخیص داده ناقص یا تکراری:**  
   - **تکرار:** کلید یکتا در سطح پژوهشی برابر `(RunId, ConfirmationTime, Side, PatternType, PivotScale)` است؛ به دلیل منطق `ReferenceResearchFindBest` حداکثر **۱ ردیف REGULAR** و **۱ ردیف HIDDEN** به ازای هر ترکیب `(ConfirmationTime, Side, PivotScale)` مجاز است. وجود >1 ردیف با کلید یکسان نشانه Append روی فایل قدیمی یا تکرار بار است.  
   - **ناقصی:** بررسی وجود هر دو مقدار `REGULAR` و `HIDDEN` در `PatternType`، پوشش هر ۴ مقدار `PivotScale`، برقراری ترتیب زمانی اکید `P1Time < P2Time < P3Time < ConfirmationTime`، و اینکه هر سیگنال معاملاتی ثبت‌شده در `GannSignal`/`RX` باید زیرمجموعه‌ای از کاندیدهای `REGULAR` با `LegacyFiltersPass=1`، `LegacyZonePass=1` و `LineClearPass=1` در `DivergenceCandidates` باشد.
9. **معیار تأیید صحت Dataset:**  
   - `0` ردیف با `P1Time >= P2Time` یا `P2Time >= P3Time` یا `P3Time >= ConfirmationTime`.  
   - `100%` سیگنال‌های Regular معامله‌شده (`DS-05`/`DS-06`) با `(ConfirmationTime/SignalTime, Side, P1Price, P2Price, P3Price)` در `DS-02` قابل تطبیق باشند.  
   - برای هر ردیف `REGULAR` (خرید): `P3Price < P1Price` و `P3RSI > P1RSI` (در تلرانس تنظیم‌شده)؛ برای هر ردیف `HIDDEN` (خرید): `P3Price > P1Price` و `P3RSI < P1RSI` (و قرینه برای فروش).

---

### DS-02: DivergenceCandidates

1. **نام Dataset:**  
   `FAM_MT5Research_<TESTER|LIVE>_<inp_magic_number>_<Symbol>_<RunId>_DivergenceCandidates.csv`  
   *(نمونه واقعی در `test1`: `FAM_MT5Research_TESTER_123456_XAUUSD_1391382060_448646453_DivergenceCandidates.csv`، `9,580,835` بایت، `19,337` ردیف داده)*
2. **تابع تولیدکننده:**  
   - `ReferenceResearchLogCandidates()` (`L16911–16932`)  
   - `ReferenceResearchFindBest()` (`L16804–16878`)  
   - `ReferenceResearchWriteCandidate()` (`L16879–16910`)  
   - `ReferenceResearchOpenCsv()` (`L16792–16798`)
3. **زنجیره فراخوانی واقعی:**  
   `OnTick()` (`L48653`) → `ReferenceProcessNewBar()` (`L17622`) → `ReferenceProcessClosedBar()` (`L17587`, خط `L17597`) → `ReferenceResearchProcessClosedBar()` (`L16943`) → `ReferenceResearchProcessPivot()` (`L16933`) → `ReferenceResearchLogCandidates()` (`L16911`) → `ReferenceResearchOpenCsv("_DivergenceCandidates.csv")` + `ReferenceResearchWriteCandidate()`.
4. **شروط فعال‌شدن ثبت:**  
   - `inp_div_research_export == true` (`L1061`, پیش‌فرض: `true`)  
   - `log_allowed == !warmup` (`L17641`)  
   - `center = g_ref_index - inp_reference_pivot_right >= left` (`L16937–16938`)  
   - تشکیل پیوت قیمتی معتبر و موفقیت `ReferenceAddPair()` (`L16940`)  
   - حداقل یکی از `has_regular` یا (`inp_div_research_hidden && has_hidden`) مقدار `true` باشد (`L16916–16918`).  
   - **توجه گرانولاریتی:** `ReferenceResearchFindBest()` برای هر `(ConfirmationTime, Side, PivotScale)` فقط **بهترین کاندید Regular** (بیشترین `quality_score`) و در صورت فعال بودن Hidden، **بهترین کاندید Hidden** را برمی‌گرداند (نه تمام سه‌تایی‌های ممکن).
5. **ستون‌های خروجی (`55` ستون، جداکننده `';'`، بدون `sep=,`، کدگذاری UTF-8):**  
   `SchemaVersion`, `RunId`, `Symbol`, `ChartTF`, `P3PivotTime`, `ConfirmationTime`, `Side`, `PatternType`, `PivotScale`, `LeftBars`, `RightBars`, `PriceWick`, `RSISource`, `RSIPeriod`, `MatchBars`, `PriceToleranceATR`, `RSITolerance`, `MinGap`, `MaxGap`, `MaxSpan`, `P1Time`, `P2Time`, `P3Time`, `P1RSITime`, `P2RSITime`, `P3RSITime`, `P1Price`, `P2Price`, `P3Price`, `P1RSI`, `P2RSI`, `P3RSI`, `RSILag1`, `RSILag2`, `RSILag3`, `Gap12`, `Gap23`, `Span`, `PriceSpreadATR4`, `PriceSpreadATR14`, `RSISpread`, `PromP1ATR14`, `PromP2ATR14`, `PromP3ATR14`, `MinPromATR14`, `GapSymmetry`, `LineClearPass`, `LegacyFiltersPass`, `LegacyZonePass`, `QualityScore`, `PriceScore`, `RSIScore`, `ProminenceScore`, `SymmetryScore`, `ZoneScore`.
6. **مسیر ذخیره فایل:**  
   - فلگ `FileOpen` (`L16795`): `FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_COMMON`, جداکننده `';'`, `CP_UTF8`.  
   - مسیر روی دیسک (Tester و Live): `%APPDATA%\MetaQuotes\Terminal\Common\Files\FAM_MT5Research_<MODE>_<MAGIC>_<SYM>_<RunId>_DivergenceCandidates.csv`.
7. **نحوه Flush و Close:**  
   - **وضعیت فعلی:** در **هر فراخوانی `ReferenceResearchLogCandidates()`** فایل باز (`FileOpen`), به انتها برده (`FileSeek(SEEK_END)`), ۱ یا ۲ ردیف نوشته (`FileWrite`) و بلافاصله بسته (`FileClose` در `L16931`) می‌شود (`FileFlush` صریح ندارد اما `FileClose` بافر را تخلیه می‌کند).  
   - **ریسک ۱۲ ساله:** در بک‌تست ۱۲ ساله (~`1.1M+` فراخوانی) باعث سربار شدید I/O و ریسک خطای `MT5_RESEARCH_IO_ERROR` می‌شود؛ همچنین اگر دو اجرا به `RunId` یکسان برسند، بدون پاک‌سازی به انتهای فایل قبلی Append می‌شود.
8. **روش تشخیص داده ناقص یا تکراری:**  
   - بررسی یکنواختی زمانی غیرنزولی `ConfirmationTime` در کل فایل (برای یک `RunId` واحد).  
   - بررسی یکتایی کلید `(RunId, ConfirmationTime, Side, PatternType, PivotScale)` -> شمارش تکرارها باید `0` باشد.  
   - بررسی تعداد دقیق ستون هر ردیف (`== 55`) و خالی نبودن فیلدهای اجباری (`SchemaVersion == "MT5_DIV_CANDIDATE_V1"`, `P1..P3Time`, `P1..P3Price`, `P1..P3RSI`, `QualityScore`).  
   - بررسی وجود لاگ `MT5_RESEARCH_IO_ERROR` در Tester Journal (هر مورد به معنای از دست رفتن ۱–۲ ردیف است).
9. **معیار تأیید صحت Dataset:**  
   - `0` خطای `MT5_RESEARCH_IO_ERROR` در Journal.  
   - `0` کلید تکراری و `0` ردیف با تعداد ستون `!= 55`.  
   - `min(Gap12, Gap23) >= inp_reference_min_gap`, `max(Gap12, Gap23) <= inp_reference_max_gap`, `Span <= inp_reference_max_span`, `QualityScore ∈ [0, 100]`, و پوشش کامل بازه تاریخی بک‌تست (اولین و آخرین `ConfirmationTime` مطابق بازه پس از Warmup تا انتهای تست).

---

### DS-03: GannSignal

1. **نام Dataset:**  
   `FAM_MT5Research_<TESTER|LIVE>_<inp_magic_number>_<Symbol>_<RunId>_GannSignal.csv`  
   *(نمونه واقعی در `test1`: `FAM_MT5Research_TESTER_123456_XAUUSD_1391382060_448646453_GannSignal.csv`، `181,112` بایت، `606` ردیف = `101` سیگنال × `6` تایم‌فریم)*
2. **تابع تولیدکننده:**  
   - `GannResearchExportAtSignal()` (`L53499–53574`)  
   - `GannComputeFanForRates()` (محاسبه لنگرها و پرتوهای Gann)  
   - `ReferenceResearchOpenCsv("_GannSignal.csv")` (`L53503`)
3. **زنجیره فراخوانی واقعی:**  
   `OnTick()` → `ReferenceProcessNewBar()` (`L17622`) → `ReferenceProcessClosedBar()` (`L17587`) → `if(ReferenceNewSignal(bull, bear) && may_trade)` (`L17618–17620`) → `ReferenceHandleSignal()` (`L17514`) → خط `L17520`: `GannResearchExportAtSignal(bullish, bar.time, asof_time, bar.close)`.
4. **شروط فعال‌شدن ثبت:**  
   - `inp_gann_enable == true` (`L1184`) **و** `inp_gann_research_export == true` (`L1063`)  
   - `signal_time > 0 && asof_time > 0` (`L53502`)  
   - وقوع سیگنال معاملاتی موتور Reference (`ReferenceHandleSignal`؛ پیش‌فرض: فقط `REGULAR` روی مقیاس `MINOR` پس از `ReferenceNewSignal` و `may_trade == true`).  
   - **نکته حیاتی:** `GannResearchExportAtSignal` در خط `L17520`، **پیش از** گیت‌های `DIRECTION` (`L17526`)، `SESSION_FILTER` (`L17531`) و `ReferenceCanOpenNewSetup` (`L17538`) اجرا می‌شود؛ به همین دلیل در `test1` برای `101` سیگنال (`606` ردیف) Gann ثبت شده، در حالی که `92` ستاپ باز شده (`9` سیگنال پس از ثبت Gann بلاک شده‌اند) و برای `19,337` کاندید پژوهشی دیگر هیچ ردیف Gann ثبت نشده است.
5. **ستون‌های خروجی (`31` ستون، جداکننده `';'`، بدون `sep=,`، کدگذاری UTF-8):**  
   `SchemaVersion`, `RunId`, `Symbol`, `SignalTime`, `AsOfTime`, `Side`, `Timeframe`, `Valid`, `Reason`, `AnchorMode`, `Preset`, `DirectionMode`, `LookbackBars`, `PivotLen`, `ATRMult`, `P2TimeRatio`, `UseWicks`, `Anchor1Time`, `Anchor1Price`, `Anchor2Time`, `Anchor2Price`, `AnchorAgeBars`, `SlopePricePerBar`, `ATR14`, `SignedDistance1x1ATR`, `Above1x1`, `PrimaryFanBullish`, `Zone`, `WaveBars`, `SignalClose`, `Main1x1`.
6. **مسیر ذخیره فایل:**  
   - فلگ `FileOpen`: عین `ReferenceResearchOpenCsv()` (`FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_COMMON`, `';'`, `CP_UTF8`).  
   - مسیر روی دیسک: `%APPDATA%\MetaQuotes\Terminal\Common\Files\FAM_MT5Research_<MODE>_<MAGIC>_<SYM>_<RunId>_GannSignal.csv`.
7. **نحوه Flush و Close:**  
   - در هر سیگنال، پس از نوشتن دقیقاً `6` ردیف (`M1, M5, M15, M30, H1, H4`)، خط `L53573` تابع `FileClose(h)` را صدا می‌زند (`FileFlush` صریح پیش از `FileClose` ندارد؛ روی هر سیگنال Open/Seek/Write/Close کامل انجام می‌شود).
8. **روش تشخیص داده ناقص یا تکراری:**  
   - تعداد کل ردیف‌های داده باید دقیقاً مضربی از **`6`** باشد (`rows % 6 == 0`) و به ازای هر کلید `(RunId, SignalTime, AsOfTime, Side)` دقیقاً هر ۶ تایم‌فریم `{M1, M5, M15, M30, H1, H4}` یک‌بار حضور داشته باشند.  
   - کنترل علیت (No-Lookahead): `Anchor1Time < Anchor2Time <= AsOfTime` برای تمام ردیف‌های با `Valid == 1`.  
   - کنترل دلایل نامعتبر: رصد نرخ `Reason ∈ {NO_SIGNAL_BAR_SHIFT, INSUFFICIENT_HISTORY, HISTORICAL_BAR_AFTER_CUTOFF, M1_REBUILD_FAILED, NO_VALID_FAN, INVALID_ANCHOR}` (وجود `HISTORICAL_BAR_AFTER_CUTOFF` نشانه نقض برش زمانی است).
9. **معیار تأیید صحت Dataset:**  
   - `rows == 6 * unique_signals` و `0` کلید `(RunId, SignalTime, Side, Timeframe)` تکراری.  
   - `100%` ستاپ‌های بازشده در `RX Features` (`DS-05`) دارای گروه ۶تایی متناظر در `GannSignal` بر اساس `(SignalTime, Side)` باشند.  
   - نرخ `Valid == 1` پس از دوره Warmup تاریخچه (به‌ویژه در `H4` پس از `LookbackBars`) بالا و فاقد `M1_REBUILD_FAILED` سیستماتیک باشد، و تمام مقادیر عددی در ردیف‌های `Valid == 1` متناهی (`NaN/Inf = 0`) باشند.

---

### DS-04: MarketEdge

1. **نام Dataset:**  
   `MarketEdge_<inp_market_edge_version>_<Symbol>.csv`  
   *(با پیش‌فرض `inp_market_edge_version = "MARKET_EDGE_MFE_ATR_12_V1"` در `L1096`: `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_XAUUSD.csv`؛ در `test1`: `4,212` بایت، `0` ردیف داده)*
2. **تابع تولیدکننده:**  
   - `ME_Initialize()` (`L10746`)  
   - `ME_RegisterConfirmedDivergence()` (`L11014`) — **❌ بدون Caller (کد یتیم)**  
   - `ME_UpdateOnNewClosedBar()` (`L11068`) — به‌روزرسانی افق ۱۲ کندلی آینده (`T0+1 .. T0+12`, قرارداد `BID_OHLC`)  
   - `ME_MarkExecuted()` (`L11129`) — **❌ بدون Caller (کد یتیم)**  
   - `ME_CensorActiveOnDeinit()` (`L11142`)  
   - `ME_ExportCSV()` (`L11320–11381`) + `MEV2_Capture()` / `MEV2_Header()` (`L11218`)
3. **زنجیره فراخوانی واقعی (وضعیت فعلی در `d742dc7` و `7adff72`):**  
   - `OnInit()` (`L46613`) → `ME_Initialize()`  
   - `OnTick()` (`L48669`) → `ME_UpdateOnNewClosedBar()` *(با `g_market_edge_count == 0`)*  
   - `OnDeinit()` (`L47229–47233`) → `ME_CensorActiveOnDeinit()` → `ME_ExportCSV()`  
   - **زنجیره قطع‌شده:** پس از حذف موتور دوم (`DIV3`) در کامیت `fa2bdc9`، هیچ تابعی در کل `60,389` خط `ME_RegisterConfirmedDivergence()` یا `ME_MarkExecuted()` را صدا نمی‌زند!
4. **شروط فعال‌شدن ثبت:**  
   - `inp_enable_market_edge_collector == true` (`L1095`, پیش‌فرض: `true`)  
   - درون `ME_RegisterConfirmedDivergence()` (در صورت اتصال): `t0_time = iTime(_Symbol, PERIOD_CURRENT, 1) > 0` و یکتا بودن `ME_BuildSignalKey(is_bull, p1_time, p2_time, p3_time, t0_time)` (`ME_FindByKey(key) < 0`).  
   - **وضعیت فعلی:** به دلیل نبود Call Site، صرف‌نظر از هر تنظیم `.set`، تعداد ثبت واقعی = **`0`**.
5. **ستون‌های خروجی (`303` ستون = `49` ستون هسته + `254` ستون `MEV2_Header()`، جداکننده `','`، UTF-8 BOM + خط اول `sep=,`):**  
   - **۴۹ ستون هسته (`L11326–11333`):** `MarketSignalID`, `MarketSignalKey`, `Symbol`, `Timeframe`, `Direction`, `PriceSource`, `P1Time`, `P2Time`, `P3Time`, `SignalTime`, `ConfirmationTime`, `DetectorEvaluationTime`, `T0BarTime`, `T0Close`, `T0ATR`, `T0ATRPeriod`, `T0ATRTimeframe`, `T0ATRShift`, `T0ATRValid`, `HorizonBars`, `CompletedFutureBars`, `HorizonComplete`, `FutureMFE`, `FutureMAE`, `FutureMFE_ATR`, `FutureMAE_ATR`, `TargetVersion`, `TargetATRMultiple`, `TargetHit`, `BarsToTarget`, `DataGapDetected`, `MaxInterBarGapSeconds`, `CensorReason`, `ExecutionQCAvailableAtT0`, `ExecutionQCPassAtT0`, `EventualProfileStatus`, `EventualWasExecuted`, `EventualExecutedSetupID`, `WasExecuted`, `ExecutedSetupID`, `ActualOutcomeJoinStatus`, `StrategyOutcomeComplete`, `StrategyStep4Plus`, `StrategyStopFlag`, `StrategyFinalPnL`, `BaselineCommit`, `BaselineSHA256`, `ResearchProtocolVersion`, `SchemaVersion`.  
   - **۲۵۴ ستون ویژگی `MEV2_Header()` (`L11218–11239`):** ۵ ستون متادیتای اسنپ‌شات (`FeatureSnapshotVersion..Error`) + ۶ ستون تقویمی `T0*` + ۸ ستون گپ پیوت‌ها + ۱۱ ستون هندسه قیمت پیوت + ۱۱ ستون هندسه RSI پیوت + ۱۱ ستون کندل `T0` + ۷ ستون نوسان/اسپرد `T0` + `6 × 31 = 186` ستون MTF برای `{M1, M5, M15, M30, H1, H4}` (`FeatureBarTime_*` تا `BBSqueeze_*`) + ۸ ستون تجمیعی `MTF*` (`MTFValidCount` تا `MTFAggregateValid`).
6. **مسیر ذخیره فایل:**  
   - باز شدن با `SafeOpenCSV(fn)` (`L14608`): `FILE_COMMON`، حذف فایل قبلی در صورت وجود، نوشتن BOM + `sep=,\r\n`، باز کردن UTF-8.  
   - مسیر روی دیسک: `%APPDATA%\MetaQuotes\Terminal\Common\Files\MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_<Symbol>.csv`.
7. **نحوه Flush و Close:**  
   - در `ME_ExportCSV()` (`L11380`): پس از نوشتن کل آرایه در `OnDeinit()`، صراحتاً `FileFlush(h); FileClose(h);` اجرا می‌شود.  
   - **ریسک ۱۲ ساله پس از اتصال:** نگه داشتن کل رکوردهای ۱۲ سال در آرایه RAM (`g_market_edge_records[]` با رشد `+500`) قبل از اکسپورت در `OnDeinit()` می‌تواند مصرف حافظه را به چند گیگابایت برساند (نیازمند استریمینگ پس از بسته شدن افق ۱۲ کندلی؛ بخش ۴، P1).
8. **روش تشخیص داده ناقص یا تکراری:**  
   - `MarketSignalID` باید اکیداً صعودی `1..N` و `MarketSignalKey` صددرصد یکتا باشد.  
   - برای تمام ردیف‌ها به‌جز حداکثر ۱۲ کندل آخر بک‌تست، `HorizonComplete == 1` و `CompletedFutureBars == 12` (یا `CensorReason != ""` برای موارد سانسورشده در EOT).  
   - بررسی اینکه `BaselineCommit` دیگر مقدار منسوخ `5d926eed...` نباشد، و تعداد ردیف‌های با `WasExecuted == 1` دقیقاً با تعداد ستاپ‌های بازشده (`RX` / `PositionOpen StepNo=1`) هم‌خوانی داشته باشد.
9. **معیار تأیید صحت Dataset (پس از اصلاح P1):**  
   - `rows > 0` و منطبق با تعداد کاندیدهای ثبت‌شده از موتور فعال `9.243`.  
   - `0` کلید تکراری `MarketSignalKey`، `0` ردیف با `HorizonComplete == 1 && FutureMFE < 0` یا `FutureMAE < 0`، و نرخ `FeatureSnapshotComplete == 1` پس از Warmup نزدیک به `100%`.  
   - تطبیق ۱۰۰٪ ردیف‌های `WasExecuted == 1` با `SetupID` در `PositionOpenDataset` و `RX Labels`.

---

### DS-05: RX Features (و ۴ فایل مکمل لایه RX)

1. **نام Dataset (مجموعه ۵ فایل هم‌گروه با پیشوند `stem = RX_<Symbol>_<RunID>` که `RunID = RX_<started_at>_<Symbol>` است):**  
   - `RX_<SYM>_RX_<TS>_<SYM>_Features.csv` *(جدول ویژگی‌های لحظه پرشدن Step 1 — بدون هیچ ستون لیبل آینده)*  
   - `RX_<SYM>_RX_<TS>_<SYM>_Labels.csv` *(جدول لیبل‌های پس از خروج — قابل Join با `(RunID, SetupID)`)*  
   - `RX_<SYM>_RX_<TS>_<SYM>_SetupLifecycleEvents.csv` *(رویدادهای ترتیبی چرخه حیات هر ستاپ)*  
   - `RX_<SYM>_RX_<TS>_<SYM>_Manifest.json` *(اسکیمای محلی لایه RX)*  
   - `RX_<SYM>_RX_<TS>_<SYM>_DatasetQualityReport.html` *(خلاصه کیفی HTML)*  
   *(نمونه واقعی در `test1`: `92` ردیف Features، `92` ردیف Labels، `268` رویداد Lifecycle)*
2. **تابع تولیدکننده:**  
   - `RX_BeginRun()` (`L13538`)  
   - `RX_CaptureStep1Snapshot()` (`L13559`)  
   - `RX_RecordStepOpen()` (`L13850`), `RX_RecordTPTouch()`, `RX_RecordExitRequested()`, `RX_FinalizeSetup()` (`L13869`)  
   - `RX_CensorOpenSetups()` (`L13879`)  
   - `RX_ExportAll()` (`L13983–14047`)
3. **زنجیره فراخوانی واقعی:**  
   - شروع: `OnInit()` (`L46864`) → `RX_BeginRun()`.  
   - ثبت Step 1: `ReferenceHandleSignal()` → `OpenReferenceTrade()` → `CreateSetupWithPrediction()` → `ReferenceSyncFirstFill()` (`L20733`) → `RX_CaptureStep1Snapshot()`.  
   - رویدادهای پله ۲ تا ۵: `ManageReferenceSetup()` / `ReferenceSyncPendingOrders()` (`L44480`) → `RX_RecordStepOpen()`.  
   - خروج: `CloseSetupWithReason()` (`L45135/45195`) یا `HandleExternalClose()` (`L48897`) → `RX_FinalizeSetup()`.  
   - پایان تست: `OnDeinit()` (`L47196`) → `if(g_testing) RX_CensorOpenSetups()` → خط `L47238` → `RX_ExportAll()`.
4. **شروط فعال‌شدن ثبت:**  
   - همیشه فعال (`g_rx_ready = true` در `OnInit` بدون Input خاموش‌کننده).  
   - در `RX_CaptureStep1Snapshot()`: `g_rx_ready && setup_idx ∈ [0, g_setup_cnt)` و جلوگیری از تکرار با `if(RX_Find(id) >= 0) return;` (`L13564`).  
   - در `RX_ExportAll()`: `g_rx_ready && !g_rx_exported` (`L13986`).
5. **ستون‌های خروجی (جداکننده `','`، UTF-8 BOM، بدون خط `sep=,`، `\r\n`):**  
   - **`Features.csv` (`463` ستون — `RX_FeatureHeader()` `L13887–13915`):**  
     - `51` ستون پایه: `RunID`, `SetupID`, `PositionID`, `SignalTime`, `Step1FillTime`, `FeatureAsOfTime`, `Direction`, `SignalSource`, `FillPrice`, `PlannedEntry`, `SpreadPoints`, `Balance`, `Equity`, `ATRDistance`, `Step2..5Level`, `BE2..BE4`, `BE5Nominal`, `TP1..3`, `EMA200AtEntry`, `UseEMA200Target`, `CounterEMA200`, `P1..P3Time`, `P1..P3Price`, `P1..P3RSI`, `DivGap12/23/Span/Ratio`, `PriceDivStrength`, `RSIDivStrength`, `DivPriceSlope`, `DivRSISlope`, `DivergenceAngle`, `ConfirmationAfterP3`, `RSIReclaimAfterP3`, `MTFValid`, `MTFEMA200Align`, `MTFDIAlign`.  
     - `6 × 56 = 336` ستون MTF برای `{M1, M5, M15, M30, H1, H4}`: در هر TF شامل `30` ستون بار بسته‌شده (`shift=1`: `BarTime..PriceAboveEMA200`) + `11` ستون تشخیصی بار در حال تشکیل (`FormingBarTime..EMA200Forming`) + `15` ستون فیلتر عمق/مومنتوم (`DI_Signed`, `DI_Aligned`, `ROC5/10_ATR`, `MACD_*`, `BB_*`, `Stoch_*`, `WPR`).  
     - `76` ستون تکمیلی ML و ساختار بازار: `13` زمان/سشن (`EntryHour..MinutesSinceSignal`) + `19` کندل (`CandleOpen..IsInsideBar`) + `13` کنترل کیفیت (`QCValid..QCHasWilliamsData`) + `2` OB (`OBDistPct`, `OBInTol`) + `10` ساختار بازار (`BreakOfStructureFlag..RangePositionSinceBOS`) + `4` گیت RSI (`RSIGateEnabled..Passed`) + `15` اسکالر عمق/اتاق حرکت (`TrendAgainstCount..H4_EntryCandleCLV`).  
   - **`Labels.csv` (`33` ستون — `RX_LabelHeader()` `L13967–13970`):** `RunID`, `SetupID`, `PositionID`, `Step1FillTime`, `MaxStep`, `ReachedStep2..5`, `HitTP1..3`, `HitEMA200`, `Step2..5Time`, `TP1..3Time`, `EMA200Time`, `CloseTime`, `FinalEvent`, `EventPath`, `FinalProfit`, `MFEMoney`, `MAEMoney`, `MaxDDMoney`, `MaxDDPct`, `IsFinalized`, `IsCensored`, `CensorReason`, `IsExternalClose`.  
   - **`SetupLifecycleEvents.csv` (`8` ستون — `L14011`):** `RunID`, `SetupID`, `Sequence`, `EventName`, `EventTime`, `EventPrice`, `Step`, `Source`.
6. **مسیر ذخیره فایل:**  
   - هر ۵ فایل در `%APPDATA%\MetaQuotes\Terminal\Common\Files\` (`FILE_COMMON` از طریق `SafeOpenCSV(..., false)`، `OpenTextUTF8(..., FILE_COMMON)` و `SafeOpenHTML`).
7. **نحوه Flush و Close:**  
   - در `RX_ExportAll()` (`L13994–14045`): هر ۵ فایل در پایان اجرا ساخته و با `FileClose()` بسته می‌شوند (**فاقد `FileFlush()` صریح پیش از `FileClose()`**).  
   - **نکته عملکردی ۱۲ ساله:** `ArrayResize(g_rx_rows, g_rx_row_count + 1)` (`L13565`) و `ArrayResize(g_rx_events, g_rx_event_count + 1)` (`L13554`) بدون پارامتر `reserve_size` هستند (تخصیص مجدد روی هر ستاپ/رویداد). همچنین `RunID` فقط از `TimeCurrent()` (زمان شروع بار تست) ساخته می‌شود که در دو بک‌تست با تاریخ شروع یکسان روی یک نماد **دقیقاً یکسان** خواهد بود و فایل‌های تست قبلی را بازنویسی می‌کند!
8. **روش تشخیص داده ناقص یا تکراری:**  
   - برابری دقیق تعداد ردیف: `len(Features) == len(Labels) == Manifest.rows` و `len(Events) == Manifest.events`.  
   - یکتایی ۱۰۰٪ کلید `(RunID, SetupID)` در هر دو فایل `Features` و `Labels` و تطابق ۱:۱ مجموعه‌های `SetupID`.  
   - ضدنشت داده (No Future Leak): برای همه ستون‌های `*_BarTime` (غیر Forming)، `TF_BarTime < FeatureAsOfTime` و `QCNoFutureLeak == 1`؛ و تمام ردیف‌های `Labels` دارای `IsFinalized == 1` (یا `IsCensored == 1` برای ستاپ‌های باز در EOT).  
   - بررسی ترتیب `Sequence` در `Events`: اکیداً صعودی `1..events` بدون گپ.
9. **معیار تأیید صحت Dataset:**  
   - وجود کامل هر ۵ فایل RX و اعتبار ساختاری JSON در `Manifest.json`.  
   - تطابق ۱۰۰٪ تعداد ستاپ‌های `Features` با تعداد ردیف‌های `StepNo == 1` در `PositionOpenDataset` (`DS-06`) و تطابق `FinalProfit` با `SetupFinalProfit`.  
   - `0` مقدار خالی یا غیرمتناهی در ستون‌های کلیدی ورود (`FillPrice`, `PlannedEntry`, `ATRDistance`, `Step2..5Level`, `BE2..5`).

---

### DS-06: PositionOpenDataset (و ۴ فایل گزارش مکمل)

1. **نام Dataset:**  
   - اصلی: `PositionOpenDataset_<Symbol>.csv` *(در `test1`: `628,788` بایت، `175` ردیف = تمام پله‌های `1..5` پرشده برای `92` ستاپ)*  
   - ۴ فایل مکمل هم‌مسیر: `Step1_OutcomeComparison_<SYM>.csv` (`279` ستون)، `Step1_OutcomeComparison_Summary_<SYM>.csv` (`7` ستون)، `PositionOpenIndicatorStats_<SYM>.csv` (`11` ستون)، `PositionOpenSummary_<SYM>.txt`.
2. **تابع تولیدکننده:**  
   - ثبت در زمان بازشدن پوزیشن: `RecordPositionOpenRowsForOrder()` (`L44361`) → `RecordPositionOpenBySetup()` (`L18869`)  
   - نهایی‌سازی لیبل در زمان بسته شدن: `FinalizePositionOpenRecordsForSetup()` (`L19257`)  
   - اکسپورت نهایی: `ExportPositionOpenDatasetCSV()` (`L19345–19676`)
3. **زنجیره فراخوانی واقعی:**  
   - Step 1: `CreateSetupWithPrediction()` → `ReferenceSyncFirstFill()` (`L20732`) → `RecordPositionOpenRowsForOrder(idx, 1, ...)` → `RecordPositionOpenBySetup()`.  
   - Steps 2..5: `ManageReferenceSetup()` → `ReferenceSyncPendingOrders()` (`L44478`) → `RecordPositionOpenRowsForOrder(idx, step, ...)` → `RecordPositionOpenBySetup()`.  
   - بسته شدن: `CloseSetupWithReason()` (`L45193`) / `HandleExternalClose()` (`L48895`) / `OnDeinit()` EOT (`L47193`) → `FinalizePositionOpenRecordsForSetup()`.  
   - اکسپورت: `OnDeinit()` (`L47214–47225`, در حالت `inp_export_position_open_dataset && !inp_enable_export`) یا داخل `ExportAllAnalysis()` (`L47234`, وقتی `inp_enable_export == true`) → `ExportPositionOpenDatasetCSV()`.
4. **شروط فعال‌شدن ثبت:**  
   - ثبت در RAM در طول اجرا بدون شرط خاموش‌کننده (هر پله پرشده با `step_no ∈ [1..5]` و `setup_idx` معتبر).  
   - شرط اکسپورت در `OnDeinit()`: `inp_export_position_open_dataset == true` (`L1261`, پیش‌فرض: `true`) و `g_position_open_count > 0` (`L19348`).  
   - **توجه ظرفیت ۱۲ ساله:** آرایه `g_position_open_records[]` به صورت داینامیک در گام‌های `+1000` رشد می‌کند (`L18880`)؛ ماکرو `MAX_POSITION_OPEN_RECORDS = 100000` (`L3047`) تعریف شده (در `RecordPositionOpenBySetup` رشد داینامیک است، اما بررسی سقف حافظه و هر جایی که `MAX_POSITION_OPEN_RECORDS` استفاده می‌شود ضروری است).
5. **ستون‌های خروجی (`483` ستون، جداکننده `','`، UTF-8 BOM + خط اول `sep=,`):**  
   - `136` ستون هسته (`L19361–19383`): شناسه‌ها و کلیدهای Join (`RecordID`, `SetupID`, `ResearchSignalID`, `ResearchP3Time`, `ResearchJoinStatus`, `ActualOutcomeSource`, `ActualOutcomeJoinKey`, `PositionID`, `StepNo`, `OpenTime`, `Signal`, `SignalSource`, `IndicatorShiftUsed`) + سطوح قیمت/پله/سشن (`FillPrice..SessionID`) + لیبل‌های نهایی (`SetupFinalEvent..PositionRealizedProfit`) + هندسه واگرایی (`DIV_P1..DistToEntry`) + تجمیع MTF + هندسه نردبان ۵ پله (`BaseATRDistance..FillVsPlannedLadderRatio`) + زمان‌بندی و کندل Fill (`SignalAgeMinutes..FillBarOutside`) + سوئینگ/سویپ/ساختار بازار/OB/گیت RSI (`BarsSinceSwingHigh..RSIGatePassed`).  
   - `6 × 55 = 330` ستون MTF برای `{M1, M5, M15, M30, H1, H4}` (`L19384–19444`): `19` ستون پایه (`*_RSI..PRICE_ABOVE_EMA200`) + `32` ستون تکمیلی v9 (`*_MACD_*`, `STOCH_*`, `WPR`, `BB_*`, `*_SLOPE5`, `ATR_REGIME`, `EMA*_SLOPE5_ATR`, `EMA_GAP_*`, `HAS_*`) + `4` ستون فیلتر عمق (`DI_SIGNED`, `DI_ALIGNED`, `ROC5_ATR`, `ROC10_ATR`).  
   - `17` ستون اسکالر عمق و کندل H1/H4 (`L19446–19449`): `TrendAgainstCount..H4_EntryCandleCLV`.
6. **مسیر ذخیره فایل:**  
   - `SafeOpenCSV("PositionOpenDataset_" + _Symbol + ".csv")` → `%APPDATA%\MetaQuotes\Terminal\Common\Files\PositionOpenDataset_<Symbol>.csv` (`FILE_COMMON`).  
   - **ریسک:** نام فایل فاقد `RunId` است و هر اجرای جدید، خروجی اجرای قبلی روی همان نماد را با `FileDelete` پاک و بازنویسی می‌کند!
7. **نحوه Flush و Close:**  
   - در پایان `ExportPositionOpenDatasetCSV()` (`L19675–19676`): صراحتاً `FileFlush(h); FileClose(h);` اجرا می‌شود (و همین الگو در ۴ فایل مکمل نیز برقرار است).
8. **روش تشخیص داده ناقص یا تکراری:**  
   - `RecordID` باید پیوسته `1..N` بدون گپ و تکرار باشد.  
   - کلید `(SetupID, StepNo, PositionID)` یکتا باشد (بیش از یک ردیف برای همان پله فقط در Partial Fill با چند `PositionID` مجاز است).  
   - هر `SetupID` باید دقیقاً دارای `StepNo == 1` باشد و توالی پله‌ها بدون پرش باشد (`max(StepNo) == SetupMaxStep`).  
   - نبود ردیف‌های نهایی‌نشده: `SetupFinalEvent != ""` و `StrategyOutcomeComplete == 1` (یا `SetupFinalEvent == "EOT_OPEN"` برای سانسور EOT).  
   - بررسی ستون `ResearchSignalID` (در وضعیت فعلی چون `MarketEdge`/`ResearchProtocol` غیرمتصل است، `0` و `ResearchJoinStatus` خالی/نامتصل است).
9. **معیار تأیید صحت Dataset:**  
   - `count(StepNo == 1) == len(RX_Features)` و `sum(PositionRealizedProfit) ≈ TotalPnL` گزارش تستر (و `SetupFinalProfit` در تمام پله‌های یک `SetupID` برابر باشد).  
   - `0` ردیف با تعداد ستون `!= 483`، `IndicatorShiftUsed == 1` در همه ردیف‌ها، و `100%` ردیف‌ها دارای `OpenTime` درون بازه تست.

---

### DS-07: StepPlacement

1. **نام Dataset:**  
   `StepPlacementResearch_<Symbol>.csv` *(نمونه در `test1`: `82,988` بایت، `175` ردیف)*
2. **تابع تولیدکننده:**  
   `ExportStepPlacementResearchCSV()` (`L19807–19910`) — تغذیه‌شده از همان رجیستری مشترک `g_position_open_records[]` (`DS-06`).
3. **زنجیره فراخوانی واقعی:**  
   همان مسیر ثبت `DS-06` (`RecordPositionOpenBySetup` + `FinalizePositionOpenRecordsForSetup`) → اکسپورت در `OnDeinit()` خط `L47220` (`if(inp_export_position_open_dataset && !inp_enable_export)`) یا داخل `ExportAllAnalysis()` (`L47234`).
4. **شروط فعال‌شدن ثبت:**  
   - `inp_export_position_open_dataset == true` (`L1261`) و `g_position_open_count > 0` (`L19810`).
5. **ستون‌های خروجی (`76` ستون، جداکننده `','`، UTF-8 BOM + خط اول `sep=,` — خط `L19822`):**  
   `RecordID`, `SetupID`, `StepNo`, `OpenTime`, `Signal`, `SignalSource`, `FillPrice`, `PlannedEntryLevel`, `BaseATRDistance`, `AdverseFillVsPlannedPoints`, `AdverseFillVsPlannedATR`, `StepGapFromPrevPoints`, `StepGapFromPrevATR`, `StepGapFromStep1Points`, `StepGapFromStep1ATR`, `ActualBasketBE`, `RecoveryToActualBEPoints`, `RecoveryToActualBEATR`, `NominalPrevBE`, `RecoveryToPrevBEPoints`, `RecoveryToPrevBEATR`, `CurrentTargetPrice`, `RecoveryToCurrentTargetPoints`, `RecoveryToCurrentTargetATR`, `NextStepPrice`, `AdverseToNextStepPoints`, `AdverseToNextStepATR`, `FillVsPlannedLadderRatio`, `SignalAgeMinutes`, `MinutesSincePrevStep`, `BarsSinceSignalLive`, `FillBarATRNorm`, `FillBarBodyRatio`, `FillBarCLV`, `FillBarTickVolumeRatio20`, `FillBarTickVolumeZ20`, `BarsSinceSwingHigh`, `BarsSinceSwingLow`, `DistToSwingHighATR`, `DistToSwingLowATR`, `SweptPriorHigh`, `SweptPriorLow`, `SweepDepthATR`, `CloseBackInsidePriorRange`, `SweepRejectionWickRatio`, `DistToPriorDayHighATR`, `DistToPriorDayLowATR`, `BreakOfStructureFlag`, `ChangeOfCharacterFlag`, `BarsSinceBOS`, `BarsSinceCHOCH`, `RangePositionLastN`, `BOSBreakDistanceATR`, `CHOCHBreakDistanceATR`, `BarsBetweenSwingAndBOS`, `LastStructureEventType`, `StructureEventDirectionMatch`, `OBDistPct`, `OBInTol`, `OBAgeBars`, `OBWidthATR`, `RSIGateEnabled`, `RSIHighGate`, `RSILowGate`, `RSIGatePassed`, `M1_RSI`, `M1_ADX`, `M1_ATR`, `M1_EMA200DistATR`, `SetupFinalEvent`, `SetupMaxStep`, `SetupFinalProfit`, `SetupFinalStop`, `SetupFinalTarget`, `SetupReachedStep5`, `PositionRealizedProfit`.
6. **مسیر ذخیره فایل:**  
   `SafeOpenCSV("StepPlacementResearch_" + _Symbol + ".csv")` → `%APPDATA%\MetaQuotes\Terminal\Common\Files\StepPlacementResearch_<Symbol>.csv` (`FILE_COMMON`؛ بدون `RunId`).
7. **نحوه Flush و Close:**  
   در `L19906–19907`: `FileFlush(h); FileClose(h);` صراحتاً اجرا می‌شود.
8. **روش تشخیص داده ناقص یا تکراری:**  
   - تطبیق ۱:۱ دقیق با `PositionOpenDataset`: `len(StepPlacement) == len(PositionOpenDataset)` و برابری `RecordID`, `SetupID`, `StepNo`, `FillPrice`, `SetupFinalEvent` در هر ردیف.  
   - بررسی اینکه برای `StepNo == 1` مقدار `StepGapFromStep1Points == 0` و برای `StepNo >= 2` مقدار `ActualBasketBE > 0` و `RecoveryToActualBEPoints >= 0` باشد.
9. **معیار تأیید صحت Dataset:**  
   - تطبیق ۱۰۰٪ ردیف‌به‌ردیف کلید `(RecordID, SetupID, StepNo)` با `PositionOpenDataset` (`DS-06`) و `0` ردیف با تعداد ستون `!= 76`.

---

### DS-08: CF Events

1. **نام Dataset:**  
   `CF_events_m<inp_cf_mode>.csv` *(با پیش‌فرض `inp_cf_mode = 0` در `L1115`: `CF_events_m0.csv`)*
2. **تابع تولیدکننده:**  
   `CF_LogEvent()` (`L20191–20278`)
3. **زنجیره فراخوانی واقعی:**  
   `ReferenceHandleSignal()` (`L17514`) → `OpenReferenceTrade()` (`L17570`) → `CreateSetupWithPrediction()` (`L20740`) → خط `L20811`: `CF_LogEvent(idx, 0, 1, is_bull, tk1, "A", "NONE", 0.0, 0)`.  
   - **نکته مهم:** در کل نسخه `9.243` تنها همین **۱ Call Site** (`step_from=0, step_to=1, ev="A"`) وجود دارد؛ پله‌های `2..5` و رویدادهای VETO در موتور Reference این تابع را صدا نمی‌زنند.
4. **شروط فعال‌شدن ثبت:**  
   - همیشه در هر تلاش ایجاد ستاپ جدید (Step 1) وقتی `setup_idx ∈ [0, g_setup_cnt)` و `SymbolInfoTick(_Symbol, tk1)` موفق باشد (`L20810`).  
   - مستقل از `inp_cf_mode` (مد فقط در نام فایل و ستون `Mode` اثر دارد؛ در مد `0` صرفاً لاگ مشاهده‌ای است).
5. **ستون‌های خروجی (`28` ستون، جداکننده `';'`، بدون BOM، بدون `sep=,`، پایان خط `\n` — خطوط `L20204–20206`):**  
   `Event`, `SetupID`, `DecisionTime`, `StepFrom`, `StepTo`, `Direction`, `Bid`, `Ask`, `SpreadPoints`, `ATR`, `ATRPct100`, `ATRRegime`, `ADX`, `DIPlus`, `DIMinus`, `RSI`, `MACDHist`, `EMA200DistATR`, `EMA200Slope5ATR`, `FloatingPnLNoCost`, `OpenPositions`, `BasketBE`, `Session`, `OpenHour`, `Mode`, `Rule`, `FillPrice`, `FillTime`.
6. **مسیر ذخیره فایل:**  
   - فلگ `FileOpen` (`L20201`): `FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ` با جداکننده `';'` — **❌ بدون `FILE_COMMON`!**  
   - **مسیر واقعی در Strategy Tester:** `%APPDATA%\MetaQuotes\Tester\<TERMINAL_HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\CF_events_m0.csv` *(خارج از `Common\Files\`؛ دلیل غیبت در `test1/`).*  
   - **مسیر واقعی در Live/Demo:** `<MT5_DATA_DIR>\MQL5\Files\CF_events_m0.csv`.
7. **نحوه Flush و Close (❌ نقص بحرانی فعلی):**  
   - هندل فایل به‌صورت متغیر محلی `static int fh = INVALID_HANDLE;` (`L20197`) تعریف شده و از بیرون تابع (`OnDeinit`) **غیرقابل‌دسترسی** است.  
   - `FileFlush(fh)` فقط روی مضارب ۵۰۰ ردیف (`if((cf_rows % 500) == 0) FileFlush(fh);`, خط `L20277`) اجرا می‌شود.  
   - **`FileClose(fh)` در هیچ جای کد صدا زده نمی‌شود!** در نتیجه `1..499` ردیف پایانی تا بسته شدن فرآیند Agent توسط MT5 صرفاً در بافر حافظه باقی می‌مانند و در تست‌های زیر ۵۰۰ ستاپ (مثل `test1` با `92` ستاپ) یا در اجرای پشت‌سرهم روی یک Agent، ریسک ازدست‌رفتن انتهای فایل یا ماندگاری هندل کهنه وجود دارد.
8. **روش تشخیص داده ناقص یا تکراری:**  
   - مقایسه تعداد ردیف‌های `Event == "A" && StepTo == 1` با تعداد کل تلاش‌های بازشدن ستاپ (باید `>= len(RX_Features)` باشد؛ تفاوت تنها برابر تعداد تلاش‌های ناموفق `PlaceEntry` است).  
   - بررسی نبود بریدگی در آخرین خط فایل (داشتن دقیقاً `28` ستون و `\n` پایانی) برای تشخیص Flush ناقص.  
   - بررسی عدم وجود `SetupID` تکراری برای `(Event="A", StepFrom=0, StepTo=1)`.
9. **معیار تأیید صحت Dataset (پس از اصلاح P4 و P5):**  
   - انتقال/آینه‌سازی فایل به `FILE_COMMON`، بستن قطعی هندل با `FileFlush + FileClose` در `OnDeinit()`، `0` ردیف بریده در انتهای فایل، و پوشش ۱۰۰٪ تمام `SetupID`های موجود در `RX Features`.

---

### DS-09: Performance Audit

1. **نام Dataset:**  
   - فایل CSV: `PERF_AUDIT_<GetTickCount64>_<GetMicrosecondCount>[_<suffix>].csv` *(فقط در `7adff72`؛ در `d742dc7` وجود ندارد)*  
   - خروجی متنی هم‌زمان در Journal: بلوک `PERF_AUDIT|BEGIN|...` تا `PERF_AUDIT|END|csv=...|csv_write_errors=...`
2. **تابع تولیدکننده:**  
   - شروع و شمارش: `FAMPerfStart(bool tester)` (`L55`) + کلاس `CFAMPerfScope` (`L85`) + رپرهای `FAMPerfString`/`FAMPerfInt`  
   - گزارش نهایی: `FAMPerfReport(const int reason)` (`L152–200`)
3. **زنجیره فراخوانی واقعی:**  
   - `OnInit()` (`L46589`) → `FAMPerfStart(g_testing)`  
   - در طول اجرا: ۱۷ اسکوپ زمان‌سنج (`FAM_PF_*`، زمان‌سنجی `inclusive` بر حسب میکروثانیه با ۱۸ سطل هیستوگرام) و ۶ شمارنده عملیات پژوهشی (`FAM_PO_*`: `CopyRates`, `FileOpen`, `FileWrite`, `FileClose`, ...).  
   - پایان اجرا: `OnDeinit(reason)` آخرین خط (`L47241`) → `FAMPerfReport(reason)`.
4. **شروط فعال‌شدن ثبت:**  
   - `g_fam_perf_enabled == true` که فقط زمانی برقرار است که `MQLInfoInteger(MQL_TESTER) != 0` باشد (`L46588–46589`, `L57`). در Chart زنده اصلاً اجرا نمی‌شود.  
   - عدم خروج زودهنگام یا کرش پیش از خط `L47241` در `OnDeinit()`.  
   - توجه: در کامیت پایه `d742dc7` این سیستم اصلاً وجود ندارد و فقط از `7adff72` (`audit/fam-923-profiler`) اضافه شده است.
5. **ستون‌های خروجی (`11` ستون، جداکننده `','`، UTF-8 `CP_UTF8` — خط `L175–176`):**  
   `record_type` (`"FUNCTION"` یا `"OP"`), `name`, `calls`, `total_us`, `avg_us`, `max_us`, `hist_bins_us`, `hist_counts`, `symbol`, `timeframe`, `deinit_reason`.  
   *(تعداد ردیف استاندارد = `17` ردیف `FUNCTION` + `6` ردیف `OP` = **`23` ردیف داده** + `1` هدر).*
6. **مسیر ذخیره فایل:**  
   - فلگ `FileOpen` (`L168`): `FILE_WRITE | FILE_CSV | FILE_ANSI`, `','`, `CP_UTF8` — **❌ بدون `FILE_COMMON`!**  
   - **مسیر واقعی در Strategy Tester:** `%APPDATA%\MetaQuotes\Tester\<TERMINAL_HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\PERF_AUDIT_<tick64>_<us64>.csv`  
   - **مسیر Journal:** `<MT5_DATA_DIR>\Tester\logs\YYYYMMDD.log`.
7. **نحوه Flush و Close:**  
   - در `L198`: `if(h != INVALID_HANDLE) FileClose(h);` (بدون `FileFlush(h)` صریح پیش از `FileClose`) و سپس در `L199` چاپ `PERF_AUDIT|END|csv=<filename|UNAVAILABLE>|csv_write_errors=<n>`.
8. **روش تشخیص داده ناقص یا تکراری:**  
   - در Journal: وجود هر دو نشانگر `PERF_AUDIT|BEGIN` و `PERF_AUDIT|END` و بررسی `csv != UNAVAILABLE` و `csv_write_errors == 0`.  
   - در فایل CSV: دقیقاً `23` ردیف داده (`17 FUNCTION + 6 OP`)، جمع مقادیر `hist_counts` برای هر ردیف `FUNCTION` باید دقیقاً برابر `calls` آن تابع باشد، و `max_us <= total_us` برای `calls > 0`.
9. **معیار تأیید صحت Dataset:**  
   - `csv_write_errors == 0`، تطابق ۱۰۰٪ اعداد فایل CSV با خطوط `PERF_AUDIT|FUNCTION|...` و `PERF_AUDIT|OP|...` در Journal، وجود فایل در محل قابل‌دسترس (`FILE_COMMON` پس از اصلاح P4)، و هم‌خوانی `OP:FILE_OPEN` / `OP:FILE_CLOSE` (تفاوت نشانگر هندل‌های بازمانده مثل `CF_events_m0` است!).

---

### DS-10: Stop & Win Screenshots

1. **نام Dataset:**  
   - **STOP:** `<inp_stop_screenshot_folder>\LONG|SHORT\STOP_SIG_<SYM>_<TF>_SIG<YYYYMMDD_HHMMSS>_S<SetupID>_<BUY|SELL>_<Scale>_<Reason>_<seq>.png` *(پیش‌فرض پوشه: `StopScreenshots`)*  
   - **WIN:** `<inp_win_screenshot_folder>\LONG|SHORT\WIN_SIG_<SYM>_<TF>_SIG<YYYYMMDD_HHMMSS>_S<SetupID>_<BUY|SELL>_<Scale>_<Reason>_<seq>.png` *(پیش‌فرض پوشه: `WinScreenshots`)*
2. **تابع تولیدکننده:**  
   - `CaptureStopScreenshotForSetup()` (`L54907`) / `CaptureStopScreenshotInternal()` (`L54718`) / `FlushPendingStopShots()` (`L54615`)  
   - `CaptureWinScreenshotForSetup()` (`L54921–54989`)  
   - موتور رندر خالص MQL5 بدون DLL: `SS_RenderStopMtfEmaPng()` → `SS_WritePngFile()` (`L50132–50162`)
3. **زنجیره فراخوانی واقعی:**  
   - STOP: `AccountStopCheck()` (`L43852/43872`)، `CloseSetupWithReason()` (`L45132/45178`)، `HandleExternalClose()` (`L48879`)، و صف معوق در `OnTick()` (`L48657/48713`) / `OnDeinit()` (`L47180`: `FlushPendingStopShots(true)`).  
   - WIN: `CloseSetupWithReason()` (`L45180`) و `HandleExternalClose()` (`L48881`) → `CaptureWinScreenshotForSetup()`.
4. **شروط فعال‌شدن ثبت:**  
   - **گیت اصلی در `d742dc7` و `7adff72` (`L1295`, `L13344–13350`):**  
     - `StopScreenshotEnabled() = inp_screenshot_on_stop && (!g_testing || inp_tester_screenshot_enable)`  
     - `WinScreenshotEnabled() = inp_win_screenshot_enable && (!g_testing || inp_tester_screenshot_enable)`  
     - با پیش‌فرض **`inp_tester_screenshot_enable = false`** (`L1295`): در Strategy Tester **هر دو مسیر خاموش (`0` PNG)** هستند (در Live/Demo همچنان فعال‌اند). برای گرفتن PNG در بک‌تست، کاربر باید در فایل `.set` تست به‌صورت صریح `inp_tester_screenshot_enable = true` قرار دهد (بدون تغییر پیش‌فرض کد!).  
   - **شروط اضافی غیربهینه‌سازی:** `!MQLInfoInteger(MQL_OPTIMIZATION)`.  
   - **شروط WIN sampling (`L54928–54940`):** `!IsStopCloseEvent`، `pnl > 0`، `max_step <= inp_win_screenshot_max_step` (پیش‌فرض: `2`)، و نمونه‌برداری برد اول هر جهت (`side_elig == 1`) به‌علاوه هر `inp_win_screenshot_every_n = 50` برد واجدشرایط در هر جهت (`LONG` و `SHORT` جداگانه).  
   - ضدتکرار درون‌اجرایی: `g_setup_stop_shot_taken[idx]` و `g_setup_win_shot_taken[idx]`.
5. **ستون‌های خروجی / ساختار فایل:**  
   فایل باینری استاندارد **PNG 24-bit RGB** (شروع با امضای ۸ بایتی `89 50 4E 47 0D 0A 1A 0A` و ختم به چانک `IEND`، حداقل اندازه معتبر `>= 67` بایت در `L50138`)، رندرشده با `SS_RenderStopMtfEmaPng()` شامل پنل‌های MTF، EMAها، هندسه واگرایی، خطوط پله‌ها، و فن Gann (`SS_DrawGannFanRaysOnPanel`).
6. **مسیر ذخیره فایل:**  
   - **مسیر اول (همیشه):** Agent Sandbox در Tester (`...\Agent-127.0.0.1-<PORT>\MQL5\Files\<Stop|Win>Screenshots\LONG|SHORT\*.png`) یا `<MT5_DATA_DIR>\MQL5\Files\...` در Live (`L50139`).  
   - **مسیر دوم (با پیش‌فرض `inp_stop_screenshot_copy_common = true`):** کپی مستقیم در `%APPDATA%\MetaQuotes\Terminal\Common\Files\<Stop|Win>Screenshots\LONG|SHORT\*.png` (`L50148`).
7. **نحوه Flush و Close:**  
   - در `SS_WritePngFile()` (`L50139–50155`): نوشتن کامل بافر باینری با `FileWriteArray()`، سپس `FileClose()` و بررسی دقیق `w1 == n` / `w2 == n` برای هر دو مسیر Local و Common (بدون `FileFlush` صریح پیش از `FileClose`).
8. **روش تشخیص داده ناقص یا تکراری:**  
   - بررسی امضای هدر PNG (`\x89PNG\r\n\x1a\n`)، وجود چانک پایانی `IEND` و سایز `> 10 KB` (جلوگیری از فایل ۰ بایتی یا نیمه‌نوشته).  
   - بررسی `Local=OK|Common=OK` در لاگ `STOP_SCREENSHOT_SAVED` / `WIN_SCREENSHOT_SAVED` در Journal.  
   - یکتایی `SetupID` در نام فایل‌ها (حداکثر ۱ STOP یا ۱ WIN به ازای هر ستاپ).
9. **معیار تأیید صحت Dataset:**  
   - در حالت `inp_tester_screenshot_enable = false` (پیش‌فرض): دقیقاً `0` فایل PNG در هر دو مسیر.  
   - در حالت `inp_tester_screenshot_enable = true` (پروفایل `.set` تصویری): تعداد STOP PNG دقیقاً برابر تعداد ستاپ‌های `SetupFinalStop == 1` در `RX Labels`/`PositionOpenDataset`، و تعداد WIN PNG دقیقاً منطبق با فرمول نمونه‌برداری `1 + floor(elig_side / N)` (برای `elig_side >= 1`) در هر جهت `LONG` و `SHORT`، و ۱۰۰٪ فایل‌ها قابل رمزگشایی بدون خطا.

---

## بخش ۴: مرحله دوم — فهرست مشکلات شناسایی‌شده و راهکارهای پیشنهادی (کاملاً Observational)

تمام راهکارهای زیر به‌گونه‌ای طراحی شده‌اند که **صفر تغییر** در منطق معاملاتی، فیلترها، مدیریت ۵ پله، ضرایب، Partial Fill، PnL یا مقادیر پیش‌فرض `input` ایجاد کنند. **هیچ‌یک از این اصلاحات هنوز در سورس پیاده‌سازی نشده‌اند و منتظر تأیید نهایی شما هستند.**

---

### مشکل P1: قطع بودن کامل جمع‌آوری `MarketEdge` (`0` ردیف در `9.243`) + ریسک مصرف RAM در بک‌تست ۱۲ ساله

- **شرح دقیق مشکل:**  
  1. در `d742dc7` و `7adff72`، توابع `ME_RegisterConfirmedDivergence()` (`L11014`) و `ME_MarkExecuted()` (`L11129`) دارای **`0` Call Site** هستند؛ بنابراین فایل `MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_<SYM>.csv` همواره با `0` ردیف داده ساخته می‌شود.  
  2. همچنین `ME_BuildSignalKey(is_bull, p1, p2, p3, t0)` مقیاس (`PivotScale`) و نوع (`REGULAR/HIDDEN`) را در کلید ندارد؛ و نگه داشتن تمام رکوردهای ۱۲ سال (~`1M+` کاندید × `303` ستون) در آرایه `g_market_edge_records[]` در RAM تا `OnDeinit()` ریسک جدی خطای کمبود حافظه (OOM) در Tester Agent ایجاد می‌کند.
- **راهکار پیشنهادی (Observational):**  
  1. **اتصال ثبت واگرایی به موتور پژوهشی فعال `9.243`:** فراخوانی `ME_RegisterConfirmedDivergence(...)` از داخل `ReferenceResearchLogCandidates()` (`L16911`) برای کاندیدهای `REGULAR` (و در صورت توافق اسکیما، ثبت جداگانه یا افزودن ستون‌های `PivotScale` و `PatternType` به `ME_BuildSignalKey` تا کاندیدهای ۴ مقیاس و Hidden بدون برخورد کلید ثبت شوند).  
  2. **اتصال ثبت اجرا (`ME_MarkExecuted`):** فراخوانی مشاهده‌ای `ME_MarkExecuted(g_setups[idx].setup_id, is_bull, p3_time)` بلافاصله پس از موفقیت ورود Step 1 در `ReferenceSyncFirstFill()` (دقیقاً کنار `RX_CaptureStep1Snapshot()` در `L20733`، بدون هرگونه دخالت در مسیر سفارش).  
  3. **استریمینگ و پاک‌سازی امن RAM برای بک‌تست ۱۲ ساله:** باز کردن فایل `MarketEdge` یک‌بار در اولین ثبت (با `RunId` یکتا)، و در `ME_UpdateOnNewClosedBar()` هر رکوردی که افق `12` کندلی آن کامل شده (`horizon_complete == true`) **و** وضعیت `WasExecuted` آن قطعی است (غیرمعامله‌شده یا پس از بسته شدن ستاپِ معامله‌شده) بلافاصله روی دیسک Flush/Write شده و از آرایه فعال RAM حذف (Compact/Ring-evict) شود؛ در نتیجه حافظه مصرفی در کل ۱۲ سال ثابت و زیر چند مگابایت باقی می‌ماند و در `OnDeinit()` تنها رکوردهای فعالِ ۱۲ کندل آخر سانسور و نوشته می‌شوند.  
  4. **به‌روزرسانی متادیتا:** جایگزین کردن ماکروهای منسوخ `V923_BASELINE_COMMIT` / `V923_BASELINE_SHA256` (`L7–8`) با شناسه واقعی بیلد/کامیت.
- **تأثیر بر معاملات:** **صفر** (کاملاً Read-Only).

---

### مشکل P2: سربار شدید I/O، ریسک برخورد `RunId`، و شفافیت گرانولاریتی در `DivergenceCandidates`

- **شرح دقیق مشکل:**  
  1. `ReferenceResearchLogCandidates()` (`L16919–16931`) به ازای **هر کاندید** (`~1.1M+` بار در ۱۲ سال) عملیات کامل `FileOpen + FileSeek + FileWrite + FileClose` را روی NTFS اجرا می‌کند که گلوگاه اصلی سرعت بک‌تست ۱۲ ساله خواهد بود.  
  2. `ReferenceResearchRunId()` (`L16781`) از `TimeLocal() + "_" + GetTickCount()` (با دقت پایین و سرریز ۳۲ بیتی `GetTickCount`) استفاده می‌کند و `ReferenceResearchOpenCsv()` با `FILE_READ|FILE_WRITE` + `SEEK_END` باز می‌شود که در صورت برخورد نام، به‌صورت خاموش داده تکراری Append می‌کند.  
  3. `ReferenceResearchFindBest()` (`L16804`) به ازای هر `(ConfirmationTime, Side, PivotScale)` تنها **۱ بهترین Regular** و **۱ بهترین Hidden** را ثبت می‌کند و تعداد کل سه‌تایی‌های واجدشرایط آن بار یا ارتباط آن با سیگنال معامله‌شده را نشان نمی‌دهد.
- **راهکار پیشنهادی (Observational):**  
  1. **هندل پایدار و بافرشده (`g_ref_div_fh`):** باز کردن فایل یک‌بار در اولین نوشتن با `FILE_WRITE` (ایجاد فایل تازه برای هر اجرا)، اجرای `FileFlush(g_ref_div_fh)` دوره‌ای (مثلاً هر `1,000` ردیف)، و `FileFlush + FileClose` تضمینی در `OnDeinit()`.  
  2. **`RunId` یکتای سراسری:** تولید یک `g_fam_run_id` واحد در `OnInit()` مبتنی بر `TimeLocal() + GetTickCount64() + GetMicrosecondCount()` + حلقه ضدبرخورد `FileIsExist`، مشترک بین تمام دیتاست‌ها (`DivergenceCandidates`, `GannSignal`, `RX`, `MarketEdge`, `PositionOpen`, `StepPlacement`, `CF`, `PERF_AUDIT`, `Manifest`).  
  3. **تضمین ثبت کامل و ردیابی کاندیدها:** افزودن شمارنده‌های تشخیصی مشاهده‌ای در `ReferenceResearchFindBest()` (مثل شمارش کل سه‌تایی‌های معتبرِ همان P3 در یک ستون `ValidTriplesAtP3` و ستون‌های `IsTradingScale`, `CandidateSeqID`، و ثبت صریح هرگونه `WarmupReset` در Manifest/Journal؛ در صورت نیاز پژوهشی به ذخیره **تمام** سه‌تایی‌ها نه فقط بهترین، یک مسیر جانبی Opt-in بدون تغییر پیش‌فرض قابل افزودن است).  
  4. **محافظ مرزی ایمن:** افزودن گارد `MathMin(k, 59)` پیش از دسترسی به `prominence[60]` (`L16814`) جهت ایمنی کامل در ۱۲ سال.
- **تأثیر بر معاملات:** **صفر**.

---

### مشکل P3: پوشش محدود و نبود کلید Join صریح در `GannSignal`

- **شرح دقیق مشکل:**  
  1. `GannResearchExportAtSignal()` (`L17520`) تنها برای سیگنال‌های موتور معاملاتی (پیش‌فرض: فقط `REGULAR` روی مقیاس `MINOR`) صدا زده می‌شود و برای `19,236` کاندید دیگر (مقیاس‌های `MAJOR/MID_MAJOR/SUPER_MINOR` و `HIDDEN`) هیچ داده Gann ثبت نمی‌شود.  
  2. همچنین `GannResearchExportAtSignal` پیش از گیت‌های `DIRECTION`/`SESSION`/`CanOpenNewSetup` اجرا می‌شود و فاقد ستون `SetupID` یا `ExecutionStatus` (`OPENED` در برابر `BLOCKED:<reason>`) است؛ بنابراین تفکیک `9` سیگنال بلاک‌شده از `92` ستاپ بازشده در `test1` و Join قطعی با `PositionOpen`/`RX` بدون تطبیق تقریبی زمان ممکن نیست.  
  3. در هر سیگنال عملیات کامل `FileOpen/FileClose` تکرار می‌شود.
- **راهکار پیشنهادی (Observational):**  
  1. **هندل پایدار (`g_gann_fh`):** همانند `P2` با `FileFlush` دوره‌ای و `FileFlush + FileClose` در `OnDeinit()`.  
  2. **افزودن کلید Join قطعی:** اضافه کردن ستون‌های مشاهده‌ای `SignalSeqID` و (پس از عبور از گیت‌های `ReferenceHandleSignal` یا در یک جدول Join سبک) ثبت نگاشت `(SignalSeqID, SignalTime, Side) -> (ExecutionStatus, BlockReason, SetupID)` بدون جابه‌جایی زمان ارسال سفارش (به هیچ وجه محاسبه Gann نباید به تأخیر در ارسال سفارش اضافه کند؛ حتی در حالت Live/Tester می‌توان اسنپ‌شات Gann را پس از `OpenReferenceTrade()` با همان `asof_time` علیتی و بدون تغییر در زمان اجرای سفارش نوشت!).  
  3. **پوشش Gann برای کاندیدهای واگرایی (در صورت نیاز پژوهش ۱۲ ساله):** افزودن یک لایه کشینگ Gann بر حسب `(Timeframe, ClosedBarTime)` تا در صورت فعال‌سازی ثبت Gann برای همه کاندیدهای `DivergenceCandidates` (در فایل جداگانه `..._GannCandidates.csv` یا Opt-in)، برای هر بار بسته‌شده H4/H1/M30/M15/M5 محاسبه Gann تکراری نشود و سرعت ۱۲ ساله حفظ شود.
- **تأثیر بر معاملات:** **صفر**.

---

### مشکل P4: ایزوله‌بودن فایل‌های Agent Sandbox (`PERF_AUDIT_*.csv` و `CF_events_m0.csv`) و بازنویسی نام‌های ایستا در `FILE_COMMON`

- **شرح دقیق مشکل:**  
  1. هر دو فایل `PERF_AUDIT_*.csv` (`L168`) و `CF_events_m0.csv` (`L20201`) بدون فلگ `FILE_COMMON` باز می‌شوند و درون مسیر موقت/پراکنده Agent (`%APPDATA%\MetaQuotes\Tester\<HASH>\Agent-127.0.0.1-<PORT>\MQL5\Files\`) جا می‌مانند؛ در نتیجه هنگام جمع‌آوری خروجی از `Common\Files\` (مانند `test1/`) به‌کلی مفقود می‌شوند.  
  2. فایل‌های `PositionOpenDataset_<SYM>.csv`، `StepPlacementResearch_<SYM>.csv`، `MarketEdge_*_<SYM>.csv` و `ProfileStats_*.csv` نام ایستا بدون `RunId` دارند و در اجرای بعدی روی همان نماد بی‌صدا بازنویسی می‌شوند.
- **راهکار پیشنهادی (Observational):**  
  1. **آینه‌سازی (Mirror/Copy) تضمینی فایل‌های Agent به `FILE_COMMON` در `OnDeinit()`:** بدون حذف مسیر Agent محلی (برای سازگاری کامل با `7adff72`)، پس از `FileFlush + FileClose` هر دو فایل `CF_events_m<mode>.csv` و `PERF_AUDIT_*.csv`، با استفاده از الگوی آزموده‌شده `FileCopy(src, 0, dst, FILE_COMMON | FILE_REWRITE)` + فال‌بک خواندن/نوشتن باینری (`L49891–49917`)، یک کپی قطعی از آن‌ها درون پوشه اختصاصی اجرا در `FILE_COMMON` (`FAM_Runs\<RunId>\`) قرار داده شود.  
  2. **ایزوله‌سازی خروجی‌های هر اجرا (`FAM_Runs\<RunId>\`):** ایجاد یک پوشه یکتای اجرا زیر `FILE_COMMON` (`FolderCreate("FAM_Runs\\" + g_fam_run_id, FILE_COMMON)`) و کپی/ذخیره یکپارچه تمام ۱۰ دیتاست + Manifest درون آن (ضمن حفظ فایل‌های ریشه در صورت نیاز به سازگاری عقب‌رو با اسکریپت‌های فعلی).
- **تأثیر بر معاملات:** **صفر**.

---

### مشکل P5: هندل‌های بازمانده و ترتیب Flush/Close در `OnDeinit()` (به‌ویژه `CF_LogEvent` و تخصیص حافظه `RX`)

- **شرح دقیق مشکل:**  
  1. در `CF_LogEvent()` (`L20197`)، هندل `static int fh` محلی است، تنها هر ۵۰۰ ردیف `FileFlush` می‌شود (`L20277`)، و **هرگز در `OnDeinit()` بسته نمی‌شود** -> ریسک قطعی ازدست‌رفتن `1..499` ردیف پایانی یا ماندن هندل باز.  
  2. در `RX_ExportAll()` (`L13994–14045`)، `FAMPerfReport()` (`L198`) و `SS_WritePngFile()` (`L50143/50152`)، قبل از `FileClose()` فراخوانی صریح `FileFlush()` وجود ندارد و خطاهای نوشتن برای `RX` و `CF` شمارش نمی‌شوند.  
  3. در `RX_CaptureStep1Snapshot()` (`L13565`) و `RX_Event()` (`L13554`)، `ArrayResize` بدون `reserve_size` است که در بک‌تست ۱۲ ساله باعث کپی مکرر آرایه‌های بزرگ می‌شود.  
  4. وجود ۵ فایل `RX_*` فعلاً ثابت نمی‌کند `OnDeinit()` از `GannFanDeleteChartObjects()` (`L47239`)، `S2D_FinalCleanupOnly()` (`L47240`) و `FAMPerfReport()` (`L47241`) با موفقیت عبور کرده است.
- **راهکار پیشنهادی (Observational):**  
  1. ارتقای هندل `CF_LogEvent` به متغیر سراسری `g_cf_fh` + تابع `CF_Close()` (`FileFlush` + `FileClose` + ریست شمارنده‌ها).  
  2. ایجاد تابع متمرکز **`ResearchFlushAndCloseAll()`** در `OnDeinit()` با ترتیب قطعی زیر:  
     `FlushPendingStopShots(true)` → نهایی‌سازی EOT برای `PositionOpen` و `RX` و `MarketEdge` → اکسپورت `PositionOpen`/`StepPlacement`/`MarketEdge`/`ProfileStats`/`RX_ExportAll` (همگی با `FileFlush` صریح پیش از `FileClose` و شمارش خطا) → بستن هندل‌های جریانی (`g_ref_div_fh`, `g_gann_fh`, `g_me_fh`, `g_cf_fh`) → `GannFanDeleteChartObjects()` → `S2D_FinalCleanupOnly()` → `FAMPerfReport(reason)` (با `FileFlush + FileClose`) → انتقال/آینه‌سازی فایل‌های Agent به `FILE_COMMON\FAM_Runs\<RunId>\` → نوشتن نهایی **`FAM_RunManifest_<RunId>.json`** و چاپ خط تایید نهایی `FAM_DEINIT|STATUS=COMPLETE|RunId=...|WriteErrors=0`.  
  3. افزودن `reserve_size` (`2048`) به `ArrayResize`های `g_rx_rows` و `g_rx_events` جهت حذف سربار $O(N^2)$ در اجرای ۱۲ ساله.
- **تأثیر بر معاملات:** **صفر**.

---

### مشکل P6: نبود Manifest جامع اجرا (Provenance کامل نسخه، کامیت، تنظیمات، بازه زمانی و کنترل یکپارچگی)

- **شرح دقیق مشکل:**  
  همان‌طور که در `TEST_ARTIFACT_AUDIT_ADDENDUM.md` اثبات شد، در `test1/` بدون `.set`، `.ex5`، `SHA256` و Journal نمی‌توان حتی تک‌کامیت اجراشده (`8a4d4fe` در برابر `508da0d`، `d742dc7` یا `7adff72`) یا اجرای واقعی `FAMPerfReport()` را اثبات کرد؛ `RX_..._Manifest.json` فعلی نیز فقط ۳ فایل RX را پوشش می‌دهد و هیچ‌یک از ورودی‌ها، کامیت یا وضعیت ۹ دیتاست دیگر را ثبت نمی‌کند.
- **راهکار پیشنهادی (Observational):**  
  تولید خودکار فایل **`FAM_RunManifest_<RunId>.json`** در آخرین گام `OnDeinit()` داخل `FILE_COMMON` (و درون `FAM_Runs\<RunId>\`) با ساختار استاندارد زیر:
  ```json
  {
    "manifest_version": "FAM_RUN_MANIFEST_V1",
    "run_id": "<unified_run_id>",
    "build": {
      "ea_version": "9.243",
      "source_commit": "<FAM_BUILD_COMMIT>",
      "source_branch": "<FAM_BUILD_BRANCH>",
      "compile_date": "__DATE__",
      "compile_time": "__TIME__",
      "mql_debug": false,
      "terminal_build": 0
    },
    "execution": {
      "mode": "TESTER|LIVE",
      "is_visual": false,
      "is_optimization": false,
      "symbol": "XAUUSD",
      "timeframe": "PERIOD_M1",
      "digits": 2,
      "point": 0.01,
      "account_margin_mode": "HEDGING",
      "broker": "...",
      "first_bar_time": "2014.01.01 00:00:00",
      "last_bar_time": "2026.01.01 00:00:00",
      "bars_processed": 0,
      "warmup_bars": 0,
      "deinit_reason": 0,
      "on_deinit_completed": true
    },
    "inputs_snapshot": {
      "inp_reference_use_minor": true,
      "inp_div_research_export": true,
      "inp_div_research_hidden": true,
      "inp_gann_research_export": true,
      "inp_enable_market_edge_collector": true,
      "inp_export_position_open_dataset": true,
      "inp_cf_mode": 0,
      "inp_tester_screenshot_enable": false
    },
    "summary_metrics": {
      "total_setups": 0,
      "total_positions": 0,
      "tp_count": 0,
      "stop_count": 0,
      "censored_count": 0,
      "total_realized_pnl": 0.0
    },
    "datasets": [
      {
        "id": "DS-02",
        "name": "DivergenceCandidates",
        "filename": "...",
        "storage_scope": "FILE_COMMON",
        "schema_version": "MT5_DIV_CANDIDATE_V1",
        "delimiter": ";",
        "excel_sep_header": false,
        "rows": 0,
        "bytes": 0,
        "write_errors": 0,
        "flushed_and_closed": true
      }
    ]
  }
  ```
  - **مکمل سمت سیستم میزبان MT5 (برای `EX5 SHA256` و `Source SHA256`):** از آنجا که MQL5 به خارج از Sandbox (فایل `.ex5` و `.mq5`) دسترسی خواندن ندارد، یک اسکریپت کوتاه PowerShell (۳ خطی) در سمت کاربر همراه با اجرای بک‌تست، `source_sha256`، `ex5_sha256` و مسیر گزارش `Report.htm` و `Tester\logs\YYYYMMDD.log` را در فایل کنار آن (`FAM_HostProvenance_<RunId>.json`) ذخیره می‌کند تا پرونده Provenance صددرصد بسته شود.
- **تأثیر بر معاملات:** **صفر**.

---

### مشکل P7: نبود استاندارد یکنواخت Dialect و راستی‌آزمایی خودکار پس از بک‌تست ۱۲ ساله

- **شرح دقیق مشکل:**  
  در وضعیت فعلی ۵ Dialect مختلف CSV وجود دارد (`;` بدون BOM در `DS-02/03/08`، `,` با `sep=,` و BOM در `DS-04/06/07`، `,` بدون `sep=,` با BOM در `DS-05`، `,` بدون BOM در `DS-09`) که در نبود Manifest توصیف‌گر باعث خطای پارسینگ در خط‌لوله تحلیل ۱۲ ساله (Python / DuckDB / Parquet) می‌شود.
- **راهکار پیشنهادی (Observational):**  
  1. بدون تغییر فرمت فایل‌های موجود (برای حفظ سازگاری کامل با ابزارهای فعلی)، فیلد دقیق `csv_dialect` (`delimiter`, `bom`, `excel_sep_header`, `line_terminator`, `column_count`) برای تک‌تک فایل‌ها درون `FAM_RunManifest_<RunId>.json` ثبت شود.  
  2. همراه با مرحله پیاده‌سازی، یک اسکریپت راستی‌آزمایی مستقل Python (`scripts/verify_dataset_contract.py`) اضافه شود که پس از هر بک‌تست MT5، تمام ۹ بند صحت‌سنجی هر ۱۰ دیتاست (تعداد ستون، یکتایی کلیدها، نبود Lookahead، تطابق شمارش بین دیتاست‌ها، صحت فایل‌های PNG، و `write_errors == 0`) را به‌صورت خودکار چک و گزارش PASS/FAIL صادر کند.
- **تأثیر بر معاملات:** **صفر**.

---

## بخش ۵: نقشه راه مرحله بعدی (منوط به تأیید صریح شما)

پس از بررسی و تأیید شما روی این قرارداد و انتخاب اولویت اصلاحات (P1 تا P7)، گام بعدی پیاده‌سازی می‌تواند در قالب فازهای کوچک، مستقل و قابل راستی‌آزمایی روی کد پایه `7adff72` انجام شود:
1. **فاز ۲.۱ (زیرساخت ایمن فایل و Manifest):** `g_fam_run_id` یکتا، `CF_Close()`، `ResearchFlushAndCloseAll()`، هندل پایدار برای `DivergenceCandidates` و `GannSignal`، آینه‌سازی `CF_events` و `PERF_AUDIT` به `FILE_COMMON`، و تولید `FAM_RunManifest_<RunId>.json`.
2. **فاز ۲.۲ (احیای Observational برای MarketEdge):** اتصال `ME_RegisterConfirmedDivergence` و `ME_MarkExecuted` به موتور فعال `9.243` + استریمینگ ضد-OOM برای بک‌تست ۱۲ ساله.
3. **فاز ۲.۳ (تکمیل پوشش و کلیدهای Join برای Gann و کاندیدهای واگرایی):** افزودن `SignalSeqID`/`ExecutionStatus` و (در صورت تأیید شما) کشینگ Gann برای کاندیدها + اسکریپت راستی‌آزمایی قرارداد (`verify_dataset_contract.py`).
4. **آزمون هم‌ارزی معاملاتی (Parity Gate روی سیستم MT5 شما):** مقایسه بک‌تست قبل و بعد از اصلاح روی همان بازه مرجع (`2014.02.01–2014.04.20`) جهت تأیید برابری ۱۰۰٪ (`92` ستاپ، `175` پوزیشن، `91` TP، `1` STOP، `TotalPnL = -95.26` با `0` اختلاف در ورود/خروج) پیش از آغاز بک‌تست ۱۲ ساله.
