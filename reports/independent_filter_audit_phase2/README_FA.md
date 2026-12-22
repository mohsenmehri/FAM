# پکیج ممیزی مستقل تکمیلی (فاز ۲) — تحقیقات فیلتر پروژه FAM

این پوشه شامل گزارش نهایی، تمام اسکریپت‌های ماژولار Python، تمامی ۱۷ فایل CSV نتایج، لیست کامل معاملات انتخاب‌شده و حذف‌شده با کد دقیق دلیل، و فهرست هش‌های `SHA-256` برای بازتولید ۱۰۰٪ مستقل ممیزی فاز ۲ است.

> **تضمین عدم دستکاری پروژه اصلی:** هیچ فایلی در شاخه `main` یا کد منبع اکسپرت (`V5.txt` / فایل‌های `.mq5`) تغییر داده نشده است. تمام فایل‌ها منحصراً روی شاخه `arena/a9d26105-fam` در مسیر `reports/independent_filter_audit_phase2/` قرار دارند.

---

## ساختار پوشه

```text
reports/independent_filter_audit_phase2/
├── FAM_FILTER_AUDIT_PHASE2_REPORT_FA.md      # گزارش جامع فارسی (بخش‌های ۱ تا ۷)
├── LIMITATIONS_AND_DISCREPANCIES_FA.md       # خروجی شماره ۹: خطاهای احتمالی، باگ‌ها و محدودیت‌ها
├── README_FA.md                              # راهنمای بازتولید و معرفی فایل‌ها
├── SHA256SUMS.txt                            # خروجی شماره ۸: هش SHA-256 همه ورودی‌ها، کدها و خروجی‌ها
├── code/                                     # خروجی شماره ۲: کد کامل ماژولار و قابل اجرا
│   ├── common_data.py                        # لودر واحد خام File2 + پارسر لاگ MT5 + استریمر MarketEdge
│   ├── mod1_reconciliation.py                # بخش ۲: موارد ۱–۴، ۶ و ۸ (آبلِیشن، H1 DI، RSI/Lag، هم‌زمانی، Best vs First)
│   ├── mod2_risk_structure.py                # بخش ۳: فیزیک نردبان ۵پله، افت سرمایه شناور، تورم طلا و ۲۰۲۵ فصلی
│   ├── mod3_divergence_quality.py            # بخش ۴: ۹ خانواده ویژگی Real-Time و ممیزی ۵۵۸ هزار کاندیدای LineClear
│   ├── mod4_walkforward_stats.py             # بخش ۵: WF سه‌بخشی پیش‌ثبت‌شده، پایداری رژیمی و آزمون‌های آماری (شامل WRC)
│   ├── mod5_export_decisions_and_hashes.py   # خروجی‌های ۶.۴، ۶.۵، ۶.۶ و ۶.۸
│   └── run_phase2_audit.py                   # نقطه ورود اجرایی (یک دستور برای تولید کل ۱۷ CSV)
└── results/                                  # خروجی‌های شماره ۳ تا ۸ (۱۷ فایل CSV)
    ├── 01_reconciliation_ablation.csv
    ├── 02_h1_di_thresholds_and_bins.csv
    ├── 03_rsi_spread_and_lag_audit.csv
    ├── 04_concurrency_unlocked_signals.csv
    ├── 05_best_vs_first_audit.csv
    ├── 06_risk_structure_ladder_physics.csv
    ├── 07_risk_structure_drawdown_concurrency.csv
    ├── 08_risk_regime_gold_price_and_2025q.csv
    ├── 09_divergence_quality_9features.csv
    ├── 10_line_clear_market_edge_audit.csv
    ├── 11_walkforward_reconciliation_3way.csv
    ├── 12_walkforward_regime_stability.csv
    ├── 13_statistical_tests_master.csv
    ├── 14_yearly_comparison_2014_2025.csv
    ├── 15_trade_decisions_5742_setups.csv
    ├── 16_rejected_signals_1311_concurrency.csv
    └── 17_checksums_sha256.csv
```

---

## نحوه بازتولید کامل از فایل‌های خام `origin/main`

### ۱) پیش‌نیازها
Python 3.10+ با کتابخانه‌های `numpy`, `pandas`, `scipy`, `scikit-learn`, `statsmodels`.

### ۲) استخراج فایل‌های خام `File2` (در صورت نیاز، در پوشه موقت خارج از مخزن)
فایل `File2` روی شاخه `main` یک آرشیو ZIP است (و `XAUUSD_201401012300_201405011138.zip` شامل تیک‌های ژانویه–مه ۲۰۱۴ است). پس از اکسترکت کردن در مسیر دلخواه (مثلاً `/tmp/fam_audit`):

### ۳) اجرای کل پایپ‌لاین ممیزی با یک دستور
```bash
python reports/independent_filter_audit_phase2/code/run_phase2_audit.py \
  --run-dir /path/to/File2/Files/FAM_Runs/20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1 \
  --log-path /path/to/File2/Files/20261221.log \
  --ticks-csv /path/to/XAUUSD_201401012300_201405011138.csv \
  --v5-path /path/to/V5.txt \
  --atlas-dir /path/to/FAM_Stop_Atlas \
  --study-pdf /path/to/FAM_Stop_Study_FA.pdf \
  --out-dir reports/independent_filter_audit_phase2/results
```

- اجرای اول (شامل خوانش تک‌گذره فایل `4.27 GB` `MarketEdge.csv`) حدود **۹۰ ثانیه** و اجراهای بعدی با `--cache-dir` حدود **۳۵ ثانیه** زمان می‌برد.
- تمامی آزمون‌های تصادفی (جایگشت `10,000`، بوت‌استرپ ماهانه `5,000` و White's Reality Check) با `Seed = 20261222` قفل شده‌اند و خروجی‌های عددی کاملاً قطعی (Deterministic) تولید می‌کنند.
- برای راستی‌آزمایی سلامت فایل‌ها، هش‌های ثبت‌شده در `SHA256SUMS.txt` و `results/17_checksums_sha256.csv` قابل تطبیق با دستور `sha256sum` هستند.
