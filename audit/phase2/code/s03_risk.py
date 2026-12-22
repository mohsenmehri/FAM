"""Phase 2 – step 3: risk structure of the 5-step ladder.
Usage: python s03_risk.py <OUT_DIR> <JOURNAL>
"""
import sys, re, numpy as np, pandas as pd
OUT, JOURNAL = sys.argv[1], sys.argv[2]
d = pd.read_csv(f'{OUT}/dataset.csv', parse_dates=['t', 'tclose'])

# ---- 1. ladder geometry (verified from Features levels) ----
fill = d.FillPrice; sg = d.sg
for k in [2, 3, 4, 5]:
    d[f'gap{k}_D'] = sg * (fill - d[f'Step{k}Level']) / d.D     # distance of step k from step-1 fill, in D units
geo = d[[f'gap{k}_D' for k in [2, 3, 4, 5]]].describe(percentiles=[.05, .5, .95]).T

# lots per step from journal deals of setup 1..N is constant; verify from journal 'deal #' volumes of opening deals
vols = {}
with open(JOURNAL, encoding='utf-16', errors='replace') as f:
    for line in f:
        m = re.search(r'deal #\d+ (buy|sell) ([\d.]+) XAUUSD at', line)
        if m:
            vols[m.group(2)] = vols.get(m.group(2), 0) + 1
lots = np.array([0.01, 0.02, 0.03, 0.04, 0.05]); dist = np.array([0, 1, 3, 6, 11])   # in D units (nominal)
rows = []
for k in range(1, 6):
    cum_lots = lots[:k].sum()
    loss_at_k = (100 * lots[:k] * (dist[k - 1] - dist[:k])).sum()        # USD per 1 USD of D, at fill of step k
    rows.append(dict(step=k, lot=lots[k - 1], cum_lots=cum_lots, cum_oz=100 * cum_lots, dist_from_L1_D=dist[k - 1],
                     floating_loss_at_fill_in_D_usd=loss_at_k))
lad = pd.DataFrame(rows)
lad['D_at_which_300_reached_at_this_fill'] = 300 / lad.floating_loss_at_fill_in_D_usd.replace(0, np.nan)
lad.to_csv(f'{OUT}/risk_ladder_theory.csv', index=False)
pd.Series(vols).sort_index().to_csv(f'{OUT}/risk_journal_deal_volumes.csv', header=['deals'])

# remaining adverse room after step 5 before the 300 USD account stop (in USD price and in D)
d['loss_at_L5'] = 75 * d.D
d['room_after_L5_usd'] = (300 - d.loss_at_L5) / 15           # 0.15 lot = 15 oz
d['room_after_L5_D'] = d.room_after_L5_usd / d.D

# ---- 2. by year: price, D, D/price, spread/D, probabilities ----
def yr(g):
    return pd.Series(dict(n=len(g), price_med=g.FillPrice.median(), D_med=g.D.median(), D_bps_med=g.D_bps.median(),
                          spreadD_med=g.spreadD.median(), loss_L5_med=g.loss_at_L5.median(),
                          share_L5_unreachable=100 * (g.loss_at_L5 >= 300).mean(),
                          p_s4=100 * g.s4.mean(), p_s5=100 * g.s5.mean(), p_stop=100 * g.stop.mean(),
                          p_stop_given_s5=100 * g[g.s5].stop.mean() if g.s5.any() else np.nan,
                          broker_SO=int(g.brokerSO.sum()), net=g.net.sum(),
                          bal_start=g.Balance.iloc[0], bal_min=g.Balance.min()))
Y = d.sort_values('t').groupby('year').apply(yr)
Y.round(3).to_csv(f'{OUT}/risk_by_year.csv')

# by D bucket
d['Dbin'] = pd.cut(d.D, [0, .5, .75, 1, 1.5, 2, 2.5, 3, 4, 100], right=False)
B = d.groupby('Dbin', observed=True).apply(lambda g: pd.Series(dict(
    n=len(g), p_s4=100 * g.s4.mean(), p_s5=100 * g.s5.mean(), p_stop=100 * g.stop.mean(),
    p_stop_given_s4=100 * g[g.s4].stop.mean(), p_stop_given_s5=100 * g[g.s5].stop.mean() if g.s5.any() else np.nan,
    stops_at_step4=int((g.stop & (g.MaxStep == 4)).sum()), net=g.net.sum(), avg=g.net.mean(),
    spreadD_med=g.spreadD.median())))
B.round(3).to_csv(f'{OUT}/risk_by_Dbin.csv')

# ---- 3. step outcome table ----
S = d.groupby('MaxStep').apply(lambda g: pd.Series(dict(n=len(g), stops=int(g.stop.sum()), net=g.net.sum(), avg=g.net.mean(),
                                                         maxdd_med=g.MaxDDMoney.median(), maxdd_max=g.MaxDDMoney.max())))
S.round(2).to_csv(f'{OUT}/risk_by_maxstep.csv')

# ---- 4. balance curve and drawdowns ----
c = d[['SetupID', 'tclose', 'net', 'MaxDDMoney', 't', 'Balance']].sort_values('tclose')
c['bal'] = 10000 + c.net.cumsum()
c['peak'] = c.bal.cummax()
c['dd'] = c.peak - c.bal
bal_dd = dict(max_balance_dd_usd=c.dd.max(), max_balance_dd_pct=100 * (c.dd / c.peak).max(),
              final_balance=c.bal.iloc[-1], peak_balance=c.peak.max(), peak_time=str(c.loc[c.bal.idxmax(), 'tclose']))
# equity DD lower bound: balance peak before the setup minus (balance at entry - MaxDDMoney of that setup)
e = d.sort_values('t')[['t', 'Balance', 'MaxDDMoney']].copy()
e['peak'] = e.Balance.cummax()
e['eq_low'] = e.Balance - e.MaxDDMoney.abs()
bal_dd['equity_dd_lower_bound_usd'] = (e.peak - e.eq_low).max()
bal_dd['equity_dd_lower_bound_pct'] = 100 * ((e.peak - e.eq_low) / e.peak).max()
pd.Series(bal_dd).to_csv(f'{OUT}/risk_drawdown.csv', header=['value'])
c[['SetupID', 'tclose', 'net', 'bal', 'peak', 'dd']].to_csv(f'{OUT}/risk_balance_curve.csv', index=False)

# ---- 5. concurrency ----
K = d.groupby(np.minimum(d.concurrent, 3)).apply(lambda g: pd.Series(dict(
    n=len(g), p_s4=100 * g.s4.mean(), p_s5=100 * g.s5.mean(), p_stop=100 * g.stop.mean(), net=g.net.sum())))
K.index = K.index.map(lambda v: f'{v}+' if v == 3 else str(v))
K.round(3).to_csv(f'{OUT}/risk_concurrency.csv')
# stops that happened while another setup was also open
d['open_at_close'] = [int(((d.t < d.tclose.iloc[i]) & (d.tclose > d.tclose.iloc[i])).sum()) for i in range(len(d))]
stp = d[d.stop]
pd.Series(dict(stops=len(stp), stops_with_other_setup_open=int((stp.open_at_close > 0).sum()),
               stops_entered_while_other_open=int((stp.concurrent > 0).sum()))).to_csv(f'{OUT}/risk_concurrency_stops.csv', header=['value'])

# ---- 6. price-level terciles (structure change with gold price) ----
d['price_tercile'] = pd.qcut(d.FillPrice, 3, labels=['low', 'mid', 'high'])
P = d.groupby('price_tercile', observed=True).apply(lambda g: pd.Series(dict(
    price_range=f'{g.FillPrice.min():.0f}-{g.FillPrice.max():.0f}', n=len(g), D_med=g.D.median(), D_bps_med=g.D_bps.median(),
    p_s5=100 * g.s5.mean(), p_stop=100 * g.stop.mean(), share_D_ge3=100 * (g.D >= 3).mean(), net=g.net.sum())))
P.to_csv(f'{OUT}/risk_by_price_tercile.csv')
d[['SetupID', 'gap2_D', 'gap3_D', 'gap4_D', 'gap5_D', 'loss_at_L5', 'room_after_L5_usd', 'room_after_L5_D', 'open_at_close']].to_csv(
    f'{OUT}/risk_per_setup.csv', index=False)
print(geo.round(3)); print(lad); print(Y.round(2).to_string()); print(B.round(2).to_string()); print(bal_dd); print(K.round(2)); print(P)
