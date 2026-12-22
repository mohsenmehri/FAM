"""Phase 2 – step 4: divergence-quality features, no prior ranking.
(a) inside D_band Mann-Whitney; (b) logistic outcome ~ z(feature) + log(D) + year FE; (c) OOS AUC (sign from 2014-2019,
measured 2020-2025); (d) expanding yearly AUC 2020-2025. BH-FDR over all feature x outcome tests of each kind.
Usage: python s04_features.py <OUT_DIR>
"""
import sys, warnings, numpy as np, pandas as pd
import statsmodels.api as sm
from scipy.stats import mannwhitneyu
from sklearn.metrics import roc_auc_score
from sklearn.linear_model import LogisticRegression
from statsmodels.stats.multitest import multipletests
warnings.filterwarnings('ignore')
OUT = sys.argv[1]
d = pd.read_csv(f'{OUT}/dataset.csv', parse_dates=['t'])
d['logD'] = np.log(d.D)

FEATS = {  # name -> (column, description); all known at signal/fill time
    'RSI_strength': ('absRSI', '|RSI(P1)-RSI(P3)|'),
    'Prom_min': ('MinPromATR14', 'min pivot prominence / ATR14'),
    'Prom_P3': ('PromP3ATR14', 'P3 prominence / ATR14'),
    'Price_disp': ('PriceSpreadATR14', '|P1-P3| price / ATR14'),
    'Symmetry': ('GapSymmetry', 'min(gap)/max(gap)'),
    'M5_DI': ('M5di', 'signed DI+ - DI- M5 (shift1)'),
    'M15_DI': ('M15di', 'signed DI M15'),
    'H1_DI': ('H1di', 'signed DI H1'),
    'H4_DI': ('H4di', 'signed DI H4'),
    'MTF_DI_align': ('MTFDIAlign', 'EA multi-TF DI alignment count'),
    'EMA200_dist': ('ema200dist_signed', 'signed distance to M1 EMA200 / ATR'),
    'EMA200_dist_H1': ('H1_EMA200DistATR', 'H1 EMA200 distance / ATR (unsigned as exported)'),
    'Gann_agree': ('gann_agree', '# TFs with primary fan agreeing'),
    'RSI_lag3': ('RSILag3', 'bars between RSI P3 and price P3'),
    'Lines_valid': ('line_ok', 'LineClearPass of traded combo (only 3,536 matched)'),
    'Span': ('Span', 'bars P1..P3'),
    'D_control': ('D', 'ladder distance (control, not a divergence feature)'),
    'Spread_over_D': ('spreadD', 'entry spread / D (cost)'),
}
OUTC = ['s4', 's5', 'stop']
band = d[(d.D >= 1) & (d.D < 3)]
rows = []
for fn, (col, desc) in FEATS.items():
    for o in OUTC:
        r = dict(feature=fn, column=col, outcome=o, desc=desc, n=int(d[col].notna().sum()))
        # (a) inside band
        x = band[[col, o]].dropna()
        a, b = x[x[o]][col], x[~x[o]][col]
        r['band_med_event'], r['band_med_noevent'] = a.median(), b.median()
        r['band_p_MWU'] = mannwhitneyu(a, b).pvalue if len(a) > 2 and x[col].nunique() > 1 else np.nan
        # (b) logistic with log(D) + year FE (D itself skipped)
        x = d[[col, o, 'logD', 'year']].dropna()
        if col != 'D' and x[col].std() > 0:
            X = pd.concat([((x[col] - x[col].mean()) / x[col].std()).rename('z'), x.logD,
                           pd.get_dummies(x.year, prefix='y', drop_first=True, dtype=float)], axis=1)
            try:
                m = sm.Logit(x[o].astype(float), sm.add_constant(X)).fit(disp=0, maxiter=200)
                r['logit_coef_z'], r['logit_p'] = m.params['z'], m.pvalues['z']
            except Exception:
                r['logit_coef_z'], r['logit_p'] = np.nan, np.nan
        # (c) OOS AUC
        tr, te = d[d.year <= 2019][[col, o]].dropna(), d[d.year >= 2020][[col, o]].dropna()
        if tr[col].nunique() > 1 and te[o].nunique() > 1:
            au = roc_auc_score(tr[o], tr[col]); sgn = 1 if au >= .5 else -1
            r['auc_train'] = max(au, 1 - au); r['dir'] = '+' if sgn > 0 else '-'
            r['auc_test'] = roc_auc_score(te[o], sgn * te[col])
            # bootstrap CI of test AUC
            rng = np.random.default_rng(1); bs = []
            for _ in range(500):
                s = te.sample(len(te), replace=True, random_state=int(rng.integers(1e9)))
                if s[o].nunique() > 1: bs.append(roc_auc_score(s[o], sgn * s[col]))
            r['auc_test_lo'], r['auc_test_hi'] = np.percentile(bs, [2.5, 97.5])
        # (d) expanding yearly AUC 2020..2025 (sign from past only)
        ys = []
        for Y in range(2020, 2026):
            tr2, te2 = d[d.year < Y][[col, o]].dropna(), d[d.year == Y][[col, o]].dropna()
            if tr2[col].nunique() > 1 and te2[o].nunique() > 1:
                sg2 = 1 if roc_auc_score(tr2[o], tr2[col]) >= .5 else -1
                ys.append(roc_auc_score(te2[o], sg2 * te2[col]))
        r['auc_yearly_mean'] = np.mean(ys) if ys else np.nan
        r['years_auc_gt_0.5'] = int(np.sum(np.array(ys) > .5)) if ys else 0
        rows.append(r)
R = pd.DataFrame(rows)
for c in ['band_p_MWU', 'logit_p']:
    ok = R[c].notna(); R.loc[ok, c.replace('_p', '_q').replace('p_', 'q_')] = multipletests(R.loc[ok, c], method='fdr_bh')[1]
R.round(4).to_csv(f'{OUT}/feature_tests.csv', index=False)

# multivariate yearly walk-forward like the Stop-Atlas wf_year (LR), for comparison of methods
sets = {'geom': ['absRSI', 'MinPromATR14', 'PriceSpreadATR14', 'GapSymmetry', 'RSILag3', 'Span'],
        'geom+D+cost': ['absRSI', 'MinPromATR14', 'PriceSpreadATR14', 'GapSymmetry', 'RSILag3', 'Span', 'logD', 'spreadD'],
        'geom+D+cost+MTF': ['absRSI', 'MinPromATR14', 'PriceSpreadATR14', 'GapSymmetry', 'RSILag3', 'Span', 'logD', 'spreadD',
                            'M5di', 'M15di', 'H1di', 'gann_agree', 'ema200dist_signed'],
        'D_only': ['logD']}
W = []
for nm, cols in sets.items():
    for o in OUTC:
        for Y in range(2020, 2026):
            tr, te = d[d.year < Y], d[d.year == Y]
            Xtr, Xte = tr[cols].fillna(tr[cols].median()), te[cols].fillna(tr[cols].median())
            mu, sd = Xtr.mean(), Xtr.std().replace(0, 1)
            m = LogisticRegression(max_iter=2000, C=1.0).fit((Xtr - mu) / sd, tr[o])
            W.append(dict(set=nm, outcome=o, year=Y, auc=roc_auc_score(te[o], m.predict_proba((Xte - mu) / sd)[:, 1]) if te[o].nunique() > 1 else np.nan))
W = pd.DataFrame(W); W.to_csv(f'{OUT}/feature_wf_logistic_yearly.csv', index=False)
pd.set_option('display.width', 250)
print(R[['feature', 'outcome', 'band_p_MWU', 'band_q_MWU', 'logit_coef_z', 'logit_p', 'logit_q', 'auc_train', 'auc_test', 'auc_test_lo', 'auc_test_hi', 'auc_yearly_mean', 'years_auc_gt_0.5']].round(3).to_string(index=False))
print(W.groupby(['set', 'outcome']).auc.mean().unstack().round(3))
