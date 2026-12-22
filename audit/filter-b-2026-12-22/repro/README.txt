FAM Filter-B independent audit - reproduction scripts
Inputs: File2 run folder (Labels, Features, TradingDivergenceSignals, DivergenceCandidates) + FAM_Stop_Atlas (setups.csv netUSD, factors.csv, matched.csv).
Edit paths R and A in build.py, then run in order: build.py, an1.py, an2.py, wf.py, feat.py, cand.py, stops.py
Seeds: random subsets 20261222; bootstrap random_state=i.
Output CSVs: exp_table.csv, wf.csv, year.csv, feature_auc.csv
No source, ladder logic or repository was modified.
