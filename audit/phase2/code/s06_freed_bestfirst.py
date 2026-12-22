"""Phase 2 – step 6: (a) signals that a filter could free (blocked by a same-direction active setup that the filter removes);
(b) Best-valid vs First-valid combination.
Usage: python s06_freed_bestfirst.py <RUN_DIR> <OUT_DIR> <ATLAS_DIR>
"""
import sys, glob, os, numpy as np, pandas as pd
RUN, OUT, ATL = sys.argv[1], sys.argv[2], sys.argv[3]
d = pd.read_csv(f'{OUT}/dataset.csv', parse_dates=['t', 'tclose'])
S = pd.read_csv(glob.glob(os.path.join(RUN, '*_TradingDivergenceSignals.csv'))[0], sep=';', low_memory=False)
mem = pd.read_csv(f'{OUT}/trades_membership.csv')

# ---------- (a) freed signals ----------
rej = S[S.RejectionReason == 'GATE_SAME_DIRECTION_SETUP_ACTIVE'].copy()
rej['ts'] = pd.to_datetime(rej.SignalTimestamp, format='%Y.%m.%d %H:%M:%S')
own = []
for _, r in rej.iterrows():
    c = d[(d.Direction == r.Side) & (d.t <= r.ts) & (d.tclose > r.ts)]
    own.append(c.SetupID.iloc[-1] if len(c) else np.nan)
rej['owner'] = own
# D estimate for the rejected signal: ATR14 = |P1-P3| / PriceSpreadATR14 -> D = 2.5*ATR14 (pivot-time ATR, approximation)
rej['D_est'] = 2.5 * (rej.P1Price - rej.P3Price).abs() / rej.PriceSpreadATR14
rej['absRSI'] = rej.RSISpread.abs()
rej = rej.merge(mem[['SetupID', 'B', 'A']].rename(columns={'SetupID': 'owner', 'B': 'owner_B', 'A': 'owner_A'}), on='owner', how='left')
band = (rej.D_est >= 1) & (rej.D_est < 3)
rej['B_lower'] = band & (rej.absRSI >= 10) & (rej.RSILag3 == 0)          # H1 unknown -> assume fails
rej['B_upper'] = band & (rej.RSILag3 == 0)                                # H1 unknown -> assume passes
rej['freed_B_lower'] = (rej.owner_B == 0) & rej.B_lower
rej['freed_B_upper'] = (rej.owner_B == 0) & rej.B_upper
# compare with Stop-Atlas estimate (other audit) when available
at = pd.read_csv(f'{ATL}/signals.csv', encoding='utf-8-sig')
rej = rej.merge(at[['SignalID', 'potential_B', 'potential_A', 'rawD']], on='SignalID', how='left')
rej[['SignalID', 'Side', 'SignalTimestamp', 'owner', 'owner_B', 'D_est', 'rawD', 'absRSI', 'RSILag3', 'B_lower', 'B_upper',
     'freed_B_lower', 'freed_B_upper', 'potential_B']].to_csv(f'{OUT}/freed_signals_B.csv', index=False)
fs = dict(blocked_same_direction=len(rej), owner_found=int(rej.owner.notna().sum()),
          freed_B_lower_bound=int(rej.freed_B_lower.sum()), freed_B_upper_bound=int(rej.freed_B_upper.sum()),
          atlas_potential_B=int(rej.potential_B.astype(str).eq('True').sum()),
          D_est_vs_atlas_rawD_maxabs=float((rej.D_est - rej.rawD).abs().max()),
          outcome_reproducible=False)
pd.Series(fs).to_csv(f'{OUT}/freed_signals_summary.csv', header=['value'])

# ---------- (b) best-valid vs first-valid ----------
x = d.copy()
x['best_found'] = x.best_RSILag3.notna()
x['best_absRSI'] = np.where(x.best_found, x.best_RSISpread.abs(), x.absRSI)
x['best_lag'] = np.where(x.best_found, x.best_RSILag3, x.RSILag3)
x['best_is_traded'] = x.best_found & (x.best_P1Time == x.P1Time) & (x.best_P2Time == x.P2Time) & (x.best_P3Time == x.P3Time)
band = (x.D >= 1) & (x.D < 3)
x['B_first'] = band & ((x.absRSI >= 10) | (x.H1di > 0)) & (x.RSILag3 == 0)
x['B_best'] = band & ((x.best_absRSI >= 10) | (x.H1di > 0)) & (x.best_lag == 0)
rows = []
for k, m in [('B_first_valid', x.B_first), ('B_best_valid', x.B_best), ('only_best', x.B_best & ~x.B_first), ('only_first', x.B_first & ~x.B_best)]:
    y = x[m]; rows.append(dict(set=k, n=len(y), r4=100 * y.s4.mean(), r5=100 * y.s5.mean(), stop=int(y.stop.sum()), net=round(y.net.sum(), 2)))
BF = pd.DataFrame(rows)
BF.round(3).to_csv(f'{OUT}/best_vs_first.csv', index=False)
pd.Series(dict(setups=len(x), research_best_found=int(x.best_found.sum()), best_equals_traded=int(x.best_is_traded.sum()))).to_csv(
    f'{OUT}/best_vs_first_coverage.csv', header=['value'])
x[['SetupID', 'P1Time', 'P2Time', 'P3Time', 'best_P1Time', 'best_P2Time', 'best_P3Time', 'absRSI', 'best_absRSI', 'RSILag3', 'best_lag',
   'B_first', 'B_best', 'MaxStep', 'FinalEvent', 'net']].to_csv(f'{OUT}/best_vs_first_trades.csv', index=False)
print(fs); print(BF.round(2)); print(x.best_found.sum(), x.best_is_traded.sum())
