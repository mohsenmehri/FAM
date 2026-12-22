"""Phase 2 – step 2: fixed rule registry, membership + reasons, per-period/annual tables, Fisher + BH, discrepancy items.
Usage: python s02_rules.py <OUT_DIR> <ATLAS_DIR>
"""
import sys, numpy as np, pandas as pd
from scipy.stats import fisher_exact
from statsmodels.stats.multitest import multipletests

OUT, ATL = sys.argv[1], sys.argv[2]
d = pd.read_csv(f'{OUT}/dataset.csv', parse_dates=['t', 'tclose'])

band = (d.D >= 1) & (d.D < 3)
h = lambda k: d.H1di > k          # NaN -> False
r = lambda k: d.absRSI >= k
lag0 = d.RSILag3 == 0
RULES = {
    'R00_Baseline': pd.Series(True, index=d.index),
    'D_ge1': d.D >= 1, 'D_lt3': d.D < 3, 'D_band': band,
    'H1_gt0': h(0), 'H1_gt5': h(5), 'H1_gt10': h(10), 'H1_gt20': h(20),
    'band_H1_gt0': band & h(0), 'band_H1_gt5': band & h(5), 'band_H1_gt10': band & h(10), 'band_H1_gt20': band & h(20),
    'RSI_ge5': r(5), 'RSI_ge10': r(10), 'RSI_ge15': r(15),
    'band_RSI_ge5': band & r(5), 'band_RSI_ge10': band & r(10), 'band_RSI_ge15': band & r(15),
    'Lag0': lag0, 'band_Lag0': band & lag0,
    'A': band & (r(10) | h(0)),
    'B': band & (r(10) | h(0)) & lag0,
    'B_h5': band & (r(10) | h(5)) & lag0, 'B_h10': band & (r(10) | h(10)) & lag0, 'B_h20': band & (r(10) | h(20)) & lag0,
}

# membership + first failing reason for B (order: D_low, D_high, no_RSI_no_H1, lag)
mem = d[['SetupID', 'SignalID', 'Direction', 't', 'year', 'D', 'absRSI', 'H1di', 'RSILag3', 'MaxStep', 'FinalEvent', 'net']].copy()
for k, m in RULES.items():
    mem[k] = m.astype(int)
reason = np.select([d.D < 1, d.D >= 3, ~(r(10) | h(0)), ~lag0],
                   ['REJ_D_below_1', 'REJ_D_3_or_more', 'REJ_no_RSI10_no_H1DI', 'REJ_RSILag3_not_0'], 'SELECTED')
mem['B_reason'] = reason
mem['H1_missing'] = d.H1di.isna().astype(int)
mem.to_csv(f'{OUT}/trades_membership.csv', index=False)

def summ(x):
    return pd.Series(dict(n=len(x), n4=int(x.s4.sum()), n5=int(x.s5.sum()), stop=int(x.stop.sum()),
                          r4=100 * x.s4.mean() if len(x) else np.nan, r5=100 * x.s5.mean() if len(x) else np.nan,
                          rstop=100 * x.stop.mean() if len(x) else np.nan,
                          stop_given_s5=100 * x[x.s5].stop.mean() if x.s5.any() else np.nan,
                          net=round(x.net.sum(), 2), avg=x.net.mean() if len(x) else np.nan,
                          pf=x.net[x.net > 0].sum() / -x.net[x.net < 0].sum() if (x.net < 0).any() else np.nan))

periods = {'all': d.year > 0, '2014-2018': d.year <= 2018, '2019-2024': d.year.between(2019, 2024), '2025': d.year == 2025,
           '2025_Jan-Apr(bal>1000)': (d.year == 2025) & (d.t.dt.month <= 4), '2025_May-Oct(bal<1600)': (d.year == 2025) & (d.t.dt.month >= 5)}
rows, tests = [], []
for k, m in RULES.items():
    for pn, pm in periods.items():
        s = summ(d[m & pm]); s['rule'] = k; s['period'] = pn; rows.append(s)
        if k != 'R00_Baseline':
            for o in ['s4', 's5', 'stop']:
                a, b = d[m & pm][o], d[~m & pm][o]
                if len(a) and len(b):
                    p = fisher_exact([[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]])[1]
                    tests.append(dict(rule=k, period=pn, outcome=o, rate_in=100 * a.mean(), rate_out=100 * b.mean(), p=p))
R = pd.DataFrame(rows)[['rule', 'period', 'n', 'n4', 'n5', 'stop', 'r4', 'r5', 'rstop', 'stop_given_s5', 'net', 'avg', 'pf']]
R.round(4).to_csv(f'{OUT}/rule_results_by_period.csv', index=False)
T = pd.DataFrame(tests)
T['q_BH'] = np.nan
for (pn, o), g in T.groupby(['period', 'outcome']):
    T.loc[g.index, 'q_BH'] = multipletests(g.p, method='fdr_bh')[1]
T.round(5).to_csv(f'{OUT}/rule_fisher_tests.csv', index=False)

# conditional tests inside D_band (is there anything beyond D?)
cond = []
db = d[band]
for nm, m in {'H1_gt0': db.H1di > 0, 'H1_gt5': db.H1di > 5, 'H1_gt10': db.H1di > 10, 'H1_gt20': db.H1di > 20,
              'RSI_ge5': db.absRSI >= 5, 'RSI_ge10': db.absRSI >= 10, 'RSI_ge15': db.absRSI >= 15, 'Lag0': db.RSILag3 == 0}.items():
    for o in ['s4', 's5', 'stop']:
        a, b = db[m][o], db[~m][o]
        p = fisher_exact([[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]])[1]
        cond.append(dict(feature=nm, outcome=o, n_in=len(a), rate_in=100 * a.mean(), n_out=len(b), rate_out=100 * b.mean(),
                         net_in=db[m].net.sum(), net_out=db[~m].net.sum(), p=p))
# inside A: lag effect
A = d[RULES['A']]
for o in ['s4', 's5', 'stop']:
    m = A.RSILag3 == 0; a, b = A[m][o], A[~m][o]
    cond.append(dict(feature='Lag0_within_A', outcome=o, n_in=len(a), rate_in=100 * a.mean(), n_out=len(b), rate_out=100 * b.mean(),
                     net_in=A[m].net.sum(), net_out=A[~m].net.sum(),
                     p=fisher_exact([[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]])[1]))
C = pd.DataFrame(cond); C['q_BH'] = multipletests(C.p, method='fdr_bh')[1]
C.round(5).to_csv(f'{OUT}/conditional_within_Dband.csv', index=False)

# annual table
Y = []
for y, g in d.groupby('year'):
    for k in ['R00_Baseline', 'D_ge1', 'D_band', 'band_H1_gt0', 'A', 'B']:
        s = summ(g[RULES[k].loc[g.index]]); s['year'] = y; s['rule'] = k; Y.append(s)
Y = pd.DataFrame(Y)[['year', 'rule', 'n', 'n4', 'n5', 'stop', 'r4', 'r5', 'rstop', 'net']]
Y.round(3).to_csv(f'{OUT}/annual_comparison.csv', index=False)

# random-subset null for B and for D_band-based rules (same size, drawn inside D_band and inside all)
rng = np.random.default_rng(20261222)
null = []
for k in ['B', 'A', 'band_H1_gt0', 'band_RSI_ge10', 'band_Lag0']:
    n = int(RULES[k].sum()); obs = d[RULES[k]]
    for pool_name, pool in [('D_band', d[band]), ('all', d)]:
        st, net, s5 = pool.stop.values, pool.net.values, pool.s5.values
        sim = np.array([[st[i].sum(), net[i].sum(), s5[i].mean()] for i in (rng.choice(len(pool), n, replace=False) for _ in range(10000))])
        null.append(dict(rule=k, pool=pool_name, n=n, obs_stop=int(obs.stop.sum()), p_stop_le=(sim[:, 0] <= obs.stop.sum()).mean(),
                         obs_net=round(obs.net.sum(), 2), p_net_ge=(sim[:, 1] >= obs.net.sum()).mean(),
                         obs_r5=100 * obs.s5.mean(), p_r5_le=(sim[:, 2] <= obs.s5.mean()).mean()))
pd.DataFrame(null).round(5).to_csv(f'{OUT}/random_subset_null.csv', index=False)

# reconciliation with the Stop-Atlas (other audit)
at = pd.read_csv(f'{ATL}/setups.csv', encoding='utf-8-sig')[['SetupID', 'D', 'B', 'A', 'netUSD', 'MaxStep', 'stop']]
at = at.rename(columns={c: c + '_atl' for c in ['D', 'B', 'A', 'MaxStep', 'stop']})
x = d.merge(at, on='SetupID')
rec = dict(D_equal_2dp=(abs(x.D - x.D_atl) < 0.005).mean(), B_equal=(RULES['B'] == x.B_atl.astype(bool)).mean(),
           A_equal=(RULES['A'] == x.A_atl.astype(bool)).mean(), net_equal=(abs(x.net - x.netUSD) < 0.005).mean(),
           maxstep_equal=(x.MaxStep == x.MaxStep_atl).mean(), stop_equal=(x.stop == x.stop_atl.astype(bool)).mean())
pd.Series(rec).to_csv(f'{OUT}/reconciliation_vs_atlas.csv', header=['share_equal'])
# journal account stops vs label STOP close times
js = pd.read_csv(f'{OUT}/journal_account_stops.csv'); js['time'] = pd.to_datetime(js.time, format='%Y.%m.%d %H:%M:%S')
ls = d[d.FinalEvent == 'STOP'][['SetupID', 'tclose', 'net']].sort_values('tclose')
mm = pd.merge_asof(ls, js.sort_values('time'), left_on='tclose', right_on='time', direction='nearest', tolerance=pd.Timedelta('2min'))
mm.to_csv(f'{OUT}/reconciliation_journal_stops.csv', index=False)
print(R[(R.period == 'all')].round(2).to_string(index=False))
print(rec, 'journal-matched stops:', mm.time.notna().sum())
