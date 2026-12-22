# بسته اصلاحات روش‌شناختی فاز ۲.۱ — ممیزی مستقل فیلترهای FAM

این پوشه به‌صورت **کاملاً مستقل و ایزوله** ساخته شده و هیچ تغییری در فایل‌های EA یا خروجی‌های منتشرشده فاز ۲ (`reports/independent_filter_audit_phase2/`) ایجاد نمی‌کند.

*(توضیح شاخه گیت: شاخه کاری این نشست `arena/a9d26105-fam` ثابت است و قابلیت تغییر شاخه ندارد؛ بنابراین کل کار فاز ۲.۱ بدون دست‌کاری فاز ۲ در این مسیر مستقل ثبت و منتشر شده است.)*

## ساختار پوشه

- `FAM_PHASE2_1_METHODOLOGY_FIXES_REPORT_FA.md` — گزارش کامل فارسی هر ۷ اصلاح روش‌شناختی به همراه جداول مقایسه مستقیم قبل/بعد
- `code/`
  - `fix_common.py` — لایه خوانش فقط-خواندنی داده فاز ۲، رفع باگ `CloseTime_dt` برای `SetupID=5742` (`2025-10-27 11:36:00`)، توابع افت بسته بر مبنای `CloseTime` و افت رویدادمحور هم‌پوشان (`Open+Close`)
  - `fix1_drawdown_audit.py` — اصلاح شماره ۱: ممیزی افت سرمایه (`CloseTime` و `Overlap`)
  - `fix2_block_bootstrap_and_wrc.py` — اصلاحات شماره ۲، ۳ و ۴: تشخیص وابستگی زمانی (`ACF`, `Ljung-Box`, `Politis-White L*`)، بوت‌استرپ‌های `MBB`, `SB`, `CBB` و آزمون‌های `WRC` / `Hansen SPA` در `L ∈ {1,2,3,4,5,6,9,12}`
  - `fix3_logistic_is_oos_fdr.py` — اصلاح شماره ۵: تفکیک سخت‌گیرانه `IS (2014–2018)` در برابر `OOS (2019–2025 / 2019–2024 / 2025)`، اعمال جداگانه `BH-FDR` بدون‌شرط و دومرحله‌ای، و ارزیابی پیش‌بینی `Frozen-IS` با `SB L=6`
  - `fix4_walkforward_sensitivity.py` — اصلاح شماره ۶: ممیزی حساسیت `Top-K ∈ {1,3,5,8,12,20,49}`، `6` طراحی پنجره Rolling، `6` برش Fixed-Macro، دو تابع هدف (`ObjA` و `ObjB`) و اثر حالت DD بر انتخاب Walk-Forward
  - `fix5_comparison_and_manifest.py` — اصلاح شماره ۷: راستی‌آزمایی `SHA-256` دست‌نخوردگی فاز ۲، جدول مقایسه عددی قبل/بعد، و تولید مانیفست `SHA-256`
  - `run_phase2_1_fixes.py` — اجراکننده یکپارچه کل خط لوله
- `results/`
  - `01_drawdown_fix_closetime_and_overlap.csv`
  - `02_temporal_dependence_and_optimal_block.csv`
  - `03_bootstrap_block_length_sensitivity.csv`
  - `04_whites_reality_check_temporal_sensitivity.csv`
  - `05_logistic_is_oos_split_and_fdr.csv`
  - `06_walkforward_topk_window_sensitivity.csv`
  - `07_before_vs_after_numerical_comparison.csv`
  - `08_checksums_sha256.csv`
- `SHA256SUMS.txt` — هش `SHA-256` تمامی کدها، جداول CSV و گزارش‌های فارسی این پوشه

## نحوه بازتولید کامل

```bash
python reports/independent_filter_audit_phase2_1_methodology_fixes/code/run_phase2_1_fixes.py \
  --run-dir <PATH_TO_FILE2_RUN_DIR> \
  --log-path <PATH_TO_20261221.log> \
  --cache-dir <PATH_TO_CACHE_DIR> \
  --out-dir reports/independent_filter_audit_phase2_1_methodology_fixes/results
```

برای راستی‌آزمایی اصالت فایل‌ها:

```bash
cd reports/independent_filter_audit_phase2_1_methodology_fixes && sha256sum -c SHA256SUMS.txt
```
