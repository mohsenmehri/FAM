"""Phase 2 – step 5: common walk-forward protocol exactly as registered in PROTOCOL.md.
Usage: python s05_walkforward.py <OUT_DIR>
"""
import sys, itertools, numpy as np, pandas as pd
OUT = sys.argv[1]
d = pd.read_csv(f'{OUT}/dataset.csv', parse_dates=['t'])
GRID = list(itertools.product([0, 0.75, 1, 1.25], [3, 4, np.inf], ['none', 0, 5, 10], [0, 10], [False, True]))

def mask(x, p):
    dmin, dmax, h1, rsi, lag = p
    m = (x.D >= dmin) & (x.D < dmax)
    hh = (x.H1di > h1) if h1 != 'none' else None
    rr = (x.absRSI >= rsi) if rsi > 0 else None
    if hh is not None and rr is not None: m &= (hh | rr)
    elif hh is not None: m &= hh
    elif rr is not None: m &= rr
    if lag: m &= (x.RSILag3 == 0)
    return m

def ncond(p):
    return int(p[0] > 0) + int(np.isfinite(p[1])) + int(p[2] != 'none') + int(p[3] > 0) + int(p[4])

def name(p):
    return f"D[{p[0]},{p[1]}) H1>{p[2]} RSI>={p[3]} lag0={p[4]}"

sel, test_rows = [], []
for Y in range(2019, 2026):
    tr, va, te = d[d.year <= Y - 2], d[d.year == Y - 1], d[d.year == Y]
    cands = []
    for p in GRID:
        m = mask(tr, p)
        if m.sum() < 0.20 * len(tr): continue
        cands.append((tr[m].net.mean(), p))
    cands.sort(key=lambda z: -z[0]); top = [p for _, p in cands[:5]]
    vbest = sorted(top, key=lambda p: (-va[mask(va, p)].net.sum(), ncond(p)))[0]
    m = mask(te, vbest)
    sel.append(dict(test_year=Y, train=f'2014-{Y-2}', validation=Y - 1, top5_by_train=' | '.join(name(p) for p in top),
                    chosen=name(vbest), val_net=round(va[mask(va, vbest)].net.sum(), 2)))
    for k, mm in [('selected', m), ('baseline', pd.Series(True, index=te.index))]:
        x = te[mm]
        test_rows.append(dict(test_year=Y, arm=k, n=len(x), n4=int(x.s4.sum()), n5=int(x.s5.sum()), stop=int(x.stop.sum()),
                              net=round(x.net.sum(), 2)))
    te_sel = te.assign(selected=m.astype(int), chosen_rule=name(vbest))
    te_sel[['SetupID', 'year', 'selected', 'chosen_rule', 'MaxStep', 'FinalEvent', 'net']].to_csv(
        f'{OUT}/wf_trades_{Y}.csv', index=False)
S = pd.DataFrame(sel); T = pd.DataFrame(test_rows)
S.to_csv(f'{OUT}/wf_selection_log.csv', index=False); T.to_csv(f'{OUT}/wf_test_results.csv', index=False)

# pooled by reporting period + random-subset null (same size per test year)
rng = np.random.default_rng(20261222)
out = []
for per, yrs in [('2019-2024', range(2019, 2025)), ('2025', [2025])]:
    t = T[T.test_year.isin(yrs)]
    s = t[t.arm == 'selected'][['n', 'n4', 'n5', 'stop', 'net']].sum(); b = t[t.arm == 'baseline'][['n', 'n4', 'n5', 'stop', 'net']].sum()
    sims = np.zeros((10000, 2))
    for Y in yrs:
        te = d[d.year == Y]; k = int(t[(t.test_year == Y) & (t.arm == 'selected')].n.iloc[0])
        net, st = te.net.values, te.stop.values
        for i in range(10000):
            idx = rng.choice(len(te), k, replace=False); sims[i, 0] += net[idx].sum(); sims[i, 1] += st[idx].sum()
    out.append(dict(period=per, sel_n=s.n, sel_r4=100 * s.n4 / s.n, sel_r5=100 * s.n5 / s.n, sel_stop=s.stop, sel_net=s.net,
                    base_n=b.n, base_r4=100 * b.n4 / b.n, base_r5=100 * b.n5 / b.n, base_stop=b.stop, base_net=b.net,
                    p_random_net_ge=(sims[:, 0] >= s.net).mean(), p_random_stop_le=(sims[:, 1] <= s.stop).mean()))
P = pd.DataFrame(out); P.round(4).to_csv(f'{OUT}/wf_pooled.csv', index=False)

# fixed (pre-named) rules, same periods, for comparison — no selection involved
fixed = {'D_ge1': d.D >= 1, 'D_band': (d.D >= 1) & (d.D < 3), 'band_H1_gt0': (d.D >= 1) & (d.D < 3) & (d.H1di > 0),
         'B': (d.D >= 1) & (d.D < 3) & ((d.absRSI >= 10) | (d.H1di > 0)) & (d.RSILag3 == 0)}
F = []
for per, msk in [('2014-2018', d.year <= 2018), ('2019-2024', d.year.between(2019, 2024)), ('2025', d.year == 2025)]:
    for k, m in fixed.items():
        x = d[m & msk]; F.append(dict(period=per, rule=k, n=len(x), r4=100 * x.s4.mean(), r5=100 * x.s5.mean(), stop=int(x.stop.sum()), net=round(x.net.sum(), 2),
                                      note='in-sample (rule named after seeing 2014-2025)'))
pd.DataFrame(F).round(3).to_csv(f'{OUT}/wf_fixed_rules_by_period.csv', index=False)
pd.set_option('display.width', 250)
print(S[['test_year', 'chosen', 'val_net']].to_string(index=False)); print(T.to_string(index=False)); print(P.round(3).to_string(index=False))
