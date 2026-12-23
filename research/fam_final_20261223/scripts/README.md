# FAM final research — reproducible scripts

Data: `exports/backtest_new_20261223/csv` of github.com/mohsenmehri/FAM at commit ea0d114.

```bash
pip install pandas numpy scipy scikit-learn openpyxl matplotlib pyarrow pillow weasyprint
mkdir -p data out/charts out/atlas/pages out/visual_grids fonts
ln -s <repo>/exports/backtest_new_20261223/csv data/csv
# screenshots: unzip <repo>/exports/backtest_new_20261223/FAM_Backtest_Screenshots_PNG.zip -d raw/
# fonts: Vazirmatn-Regular.ttf / Vazirmatn-Bold.ttf into fonts/ (report + atlas only)
python scripts/01_build_master.py
python scripts/02_augment_and_univariate.py
python scripts/03_bins_geometry_D_mtf.py
python scripts/04_step_evolution.py
python scripts/05_management_simulations.py
python scripts/06_walkforward_filters.py      # seed 20261223
python scripts/07_risk_margin_mae.py
python scripts/08_stop_atlas_matching.py       # needs out/visual_codes_raw.txt (manual visual coding)
python scripts/08b_visual_proxy_check.py
python scripts/09_charts.py
python scripts/10_build_atlas.py
python scripts/12_locked_thresholds.py
python scripts/11_build_excel.py               # needs out/hypotheses.csv
python scripts/13_build_report.py
```
`out/visual_codes_raw.txt` is the manual visual coding of all 105 stop screenshots (one line per stop: SetupID|codes|note).
`out/hypotheses.csv` is the hypothesis register written from the outputs.
