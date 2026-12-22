"""Phase 2 – step 7: regime stability of fixed rules + SHA-256 of all inputs and outputs.
Usage: python s07_regimes_hashes.py <OUT_DIR> <INPUT_FILES...>
"""
import sys, os, glob, hashlib, numpy as np, pandas as pd
OUT, INPUTS = sys.argv[1], sys.argv[2:]
d = pd.read_csv(f'{OUT}/dataset.csv', parse_dates=['t'])
band = (d.D >= 1) & (d.D < 3)
rules = {'Baseline': d.D > -1, 'D_ge1': d.D >= 1, 'D_band': band, 'band_H1_gt0': band & (d.H1di > 0),
         'band_H1_gt5': band & (d.H1di > 5), 'A': band & ((d.absRSI >= 10) | (d.H1di > 0)),
         'B': band & ((d.absRSI >= 10) | (d.H1di > 0)) & (d.RSILag3 == 0)}
d['price_tercile'] = pd.qcut(d.FillPrice, 3, labels=['low', 'mid', 'high']).astype(str)
d['session'] = pd.cut(d.t.dt.hour, [-1, 7, 15, 23], labels=['Asia(0-7)', 'Europe(8-15)', 'US(16-23)']).astype(str)
d['h1_trend'] = d.H1_TrendRegime.astype(str)
d['vol_regime'] = pd.qcut(d.H1_ATRRegime.rank(method='first'), 3, labels=['lowvol', 'midvol', 'highvol']).astype(str)
rows = []
for dim in ['Direction', 'price_tercile', 'session', 'h1_trend', 'vol_regime']:
    for lv, g in d.groupby(dim):
        base = g
        for k, m in rules.items():
            x = g[m.loc[g.index]]
            rows.append(dict(dimension=dim, level=lv, rule=k, n=len(x), r4=100 * x.s4.mean() if len(x) else np.nan,
                             r5=100 * x.s5.mean() if len(x) else np.nan, stop=int(x.stop.sum()), net=round(x.net.sum(), 2),
                             delta_r5_vs_base=(100 * x.s5.mean() - 100 * base.s5.mean()) if len(x) else np.nan))
pd.DataFrame(rows).round(3).to_csv(f'{OUT}/regime_stability.csv', index=False)

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
H = [dict(kind='input', file=os.path.basename(p), bytes=os.path.getsize(p), sha256=sha(p)) for p in INPUTS]
for p in sorted(glob.glob(f'{OUT}/*.csv')):
    if os.path.basename(p) != 'hashes.csv':
        H.append(dict(kind='output', file=os.path.basename(p), bytes=os.path.getsize(p), sha256=sha(p)))
pd.DataFrame(H).to_csv(f'{OUT}/hashes.csv', index=False)
print(pd.DataFrame(rows).query("rule in ['Baseline','D_band','band_H1_gt5','B']").pivot_table(index=['dimension','level'], columns='rule', values='r5').round(2))
