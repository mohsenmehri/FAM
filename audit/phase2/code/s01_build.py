"""Phase 2 – step 1: build the single common dataset from raw MT5 run files.
Usage: python s01_build.py <RUN_DIR> <JOURNAL_UTF8_OR_UTF16> <OUT_DIR>
"""
import sys, os, glob, re, hashlib
import numpy as np, pandas as pd

RUN, JOURNAL, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
g = lambda s: glob.glob(os.path.join(RUN, '*' + s))[0]

L = pd.read_csv(g('_Labels.csv'), low_memory=False)
F = pd.read_csv(g('_Features.csv'), low_memory=False)
S = pd.read_csv(g('_TradingDivergenceSignals.csv'), sep=';', low_memory=False)
G = pd.read_csv(g('_GannSignal.csv'), sep=';', low_memory=False)

# ---------- outcomes ----------
lab = L[['SetupID', 'MaxStep', 'FinalEvent', 'FinalProfit', 'MaxDDMoney', 'CloseTime', 'IsCensored']].copy()
lab['net'] = lab.FinalProfit

# journal: account stops, broker stop-out, margin rejections
def read_journal(p):
    raw = open(p, 'rb').read(4)
    enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8'
    with open(p, encoding=enc, errors='replace') as f:
        for line in f:
            yield line.rstrip('\r\n')

acct_stop, stopout_pos, margin_rej, stopout_deals = [], [], [], []
prev_so = None
pat_t = re.compile(r'(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})')
for line in read_journal(JOURNAL):
    if 'ACCOUNT_STOP|AccountFloating=' in line and 'Action=CLOSE_ALL_EA_POSITIONS' in line:
        t = pat_t.search(line).group(1); v = float(re.search(r'AccountFloating=(-?[\d.]+)', line).group(1))
        acct_stop.append((t, v))
    elif 'position stop out triggered' in line:
        stopout_pos.append(line)
        m = re.search(r'\[#\d+ (buy|sell) ([\d.]+) XAUUSD ([\d.]+)', line); prev_so = (m.group(1), float(m.group(2)), float(m.group(3)))
    elif prev_so is not None and 'deal #' in line:
        m = re.search(r'deal #\d+ (buy|sell) ([\d.]+) XAUUSD at ([\d.]+)', line)
        side, vol, op = prev_so; cp = float(m.group(3)); sgn = 1 if side == 'buy' else -1
        stopout_deals.append(round(100 * vol * sgn * (cp - op), 4)); prev_so = None
    elif 'not enough money' in line:
        margin_rej.append(pat_t.search(line).group(1))
pd.DataFrame(acct_stop, columns=['time', 'floating']).to_csv(f'{OUT}/journal_account_stops.csv', index=False)
pd.DataFrame({'time': margin_rej}).to_csv(f'{OUT}/journal_margin_rejections.csv', index=False)

# single override: broker stop-out setup labelled EOT_OPEN with FinalProfit 0 -> journal loss
# loss recomputed from the journal: each 'position stop out triggered' line + the following closing deal.
OVR = {5742: round(sum(stopout_deals), 2)}   # contract size 100 oz/lot
print('broker stop-out loss from journal deals:', OVR)
for k, v in OVR.items():
    lab.loc[lab.SetupID == k, 'net'] = v

# ---------- entry features ----------
fc = ['SetupID', 'Direction', 'Step1FillTime', 'SignalTime', 'FillPrice', 'SpreadPoints', 'Balance', 'ATRDistance',
      'Step2Level', 'Step3Level', 'Step4Level', 'Step5Level', 'EMA200AtEntry', 'CounterEMA200',
      'ConfirmationAfterP3', 'RSIReclaimAfterP3', 'MTFDIAlign', 'MTFEMA200Align',
      'M1_ATRRegime', 'H1_ATRRegime', 'M1_ADX', 'H1_ADX', 'M15_ADX', 'M1_EMA200DistATR', 'M15_EMA200DistATR',
      'H1_EMA200DistATR', 'H1_TrendRegime', 'H1_BarTime', 'H1_Shift', 'H1_Forming']
for tf in ['M5', 'M15', 'H1', 'H4']:
    fc += [f'{tf}_Valid', f'{tf}_DIPlus', f'{tf}_DIMinus', f'{tf}_EMAOrder']
fc = [c for c in dict.fromkeys(fc) if c in F.columns]
fe = F[fc].copy()

se = S[S.WasExecuted == 1][['SetupID', 'SignalID', 'ConfirmationTime', 'P1Time', 'P2Time', 'P3Time', 'P1RSI', 'P3RSI',
                             'RSILag1', 'RSILag2', 'RSILag3', 'Gap12', 'Gap23', 'Span', 'PriceSpreadATR14', 'RSISpread',
                             'PromP1ATR14', 'PromP2ATR14', 'PromP3ATR14', 'MinPromATR14', 'GapSymmetry']]

d = lab.merge(fe, on='SetupID', how='left').merge(se, on='SetupID', how='left')
assert len(d) == 5742 and d.SetupID.is_unique

d['t'] = pd.to_datetime(d.Step1FillTime, format='%Y.%m.%d %H:%M:%S')
d['tclose'] = pd.to_datetime(d.CloseTime, format='%Y.%m.%d %H:%M:%S', errors='coerce')
d['year'] = d.t.dt.year
d['sg'] = np.where(d.Direction == 'BUY', 1, -1)
d['D'] = d.ATRDistance
for tf in ['M5', 'M15', 'H1', 'H4']:
    d[f'{tf}di'] = np.where(d[f'{tf}_Valid'] == 1, d.sg * (d[f'{tf}_DIPlus'] - d[f'{tf}_DIMinus']), np.nan)
d['absRSI'] = d.RSISpread.abs()
d['s4'] = d.MaxStep >= 4
d['s5'] = d.MaxStep >= 5
d['stop'] = d.FinalEvent.isin(['STOP', 'EOT_OPEN'])
d['brokerSO'] = d.FinalEvent.eq('EOT_OPEN')
d['spread_usd'] = d.SpreadPoints * 0.01
d['spreadD'] = d.spread_usd / d.D
d['D_bps'] = 1e4 * d.D / d.FillPrice
d['ema200dist_signed'] = d.sg * (d.FillPrice - d.EMA200AtEntry) / (d.D / 2.5)   # +: price above EMA for BUY

# ---------- Gann: number of TFs whose primary fan agrees with trade side (Valid==1, AsOfTime <= fill) ----------
G = G[G.SetupID.notna()].copy()
G['SetupID'] = G.SetupID.astype(int)
G = G.merge(d[['SetupID', 'Step1FillTime']], on='SetupID')
G['ok_time'] = pd.to_datetime(G.AsOfTime, format='%Y.%m.%d %H:%M:%S') <= pd.to_datetime(G.Step1FillTime, format='%Y.%m.%d %H:%M:%S')
G['agree'] = (G.Valid == 1) & (G.PrimaryFanBullish == np.where(G.Side == 'BUY', 1, 0)) & G.ok_time
gann = G.groupby('SetupID').agg(gann_agree=('agree', 'sum'), gann_tfs=('Valid', 'size'), gann_time_ok=('ok_time', 'all'))
d = d.merge(gann, on='SetupID', how='left')

# ---------- line validity of the traded combination (DivergenceCandidates, exact pivots) ----------
cand_path = g('_DivergenceCandidates.csv')
cols = ['ConfirmationTime', 'Side', 'PatternType', 'P1Time', 'P2Time', 'P3Time', 'LineClearPass', 'LegacyFiltersPass',
        'QualityScore', 'ValidComboCountOnPivot', 'RSISpread', 'RSILag3', 'PriceSpreadATR14', 'MinPromATR14', 'PivotScale']
C = pd.read_csv(cand_path, sep=';', usecols=cols)
C = C[C.PatternType == 'REGULAR'].rename(columns={'Side': 'Direction'})
key = ['ConfirmationTime', 'Direction', 'P1Time', 'P2Time', 'P3Time']
exact = C.merge(d[['SetupID'] + key], on=key)
ex = exact.groupby('SetupID').agg(line_ok=('LineClearPass', 'max'), legacy_ok=('LegacyFiltersPass', 'max'),
                                  valid_combos=('ValidComboCountOnPivot', 'max'))
d = d.merge(ex, on='SetupID', how='left')
d['cand_exact_found'] = d.line_ok.notna()
# best-scoring candidate on same confirmation bar & side (any scale): its RSI/lag for the best-valid test
best = (C.merge(d[['SetupID', 'ConfirmationTime', 'Direction']], on=['ConfirmationTime', 'Direction'])
          .query('LineClearPass == 1 and LegacyFiltersPass == 1')
          .sort_values(['SetupID', 'QualityScore'], ascending=[True, False]).groupby('SetupID').head(1))
best = best[['SetupID', 'P1Time', 'P2Time', 'P3Time', 'RSISpread', 'RSILag3', 'QualityScore']].rename(
    columns=lambda c: c if c == 'SetupID' else 'best_' + c)
d = d.merge(best, on='SetupID', how='left')

# ---------- concurrency: setups open at the moment each setup starts ----------
st = d.t.values; en = d.tclose.fillna(d.t.max()).values
d['concurrent'] = [int(((st < st[i]) & (en > st[i])).sum()) for i in range(len(d))]

d = d.sort_values('SetupID').reset_index(drop=True)
d.to_csv(f'{OUT}/dataset.csv', index=False)

chk = dict(n=len(d), stops=int(d.stop.sum()), acct_stop_journal=len(acct_stop), broker_stopout_positions=len(stopout_pos),
           margin_rejections=len(margin_rej), net=round(d.net.sum(), 2), labels_net=round(L.FinalProfit.sum(), 2),
           cand_exact_found=int(d.cand_exact_found.sum()), gann_found=int(d.gann_agree.notna().sum()),
           h1_shift1_all=bool((d.H1_Shift == 1).all() and (d.H1_Forming == 0).all()))
pd.Series(chk).to_csv(f'{OUT}/build_checks.csv', header=['value'])
print(chk)
