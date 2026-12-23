"""Run after a Strategy-Tester run of FAM_Research_4_0 (any mode):
  python r40_parity_check.py FAM_R40_*.csv RX_..._Features.csv
1) MQL arithmetic check: recompute TA_Score / Logit_P / BadFlags / Pass0..10 from the CSV's own raw inputs with
   r40_reference.py (the line-by-line port) -> must match the EA's columns (|diff| < 1e-8, 0 flag mismatches).
2) Research-feature check (Mode 0 run): join OPEN_RETURN_TRUE rows to RX Features by SetupID and compare the
   pre-order values with the post-fill research values (RSI, CCI, BB position, DI, EMA200 distance, counts, D_bps).
3) Mode 0 equivalence: every OPEN_RETURN_TRUE SetupID / SignalTime / Side must equal the RX Labels of the 3.6B run."""
import sys, pandas as pd, numpy as np
from r40_reference import evaluate
R=pd.read_csv(sys.argv[1]); 
E=evaluate(R[['Side','D_bps','M15_RSI','M30_RSI','M30_CCI','M15_BB_Position','H1_DI_Aligned','M1_EMA200DistATR','DI_AgainstCount','TrendAgainstCount']])
print('rows',len(R),'| results',R.Result.value_counts().to_dict())
print('TA max diff',np.nanmax(np.abs(E.TA_Score-R.TA_Score)),'Logit max diff',np.nanmax(np.abs(E.Logit_P-R.Logit_P)),'BadFlags mism',int((E.BadFlags!=R.BadFlags).sum()))
for m in range(11): print(f'Pass{m} mismatches',int((E[f"Pass{m}"]!=R[f"Pass{m}"]).sum()))
if len(sys.argv)>2:
    F=pd.read_csv(sys.argv[2]); O=R[R.Result=='OPEN_RETURN_TRUE'].merge(F,on='SetupID',suffixes=('','_rx'))
    print('joined',len(O),'| side mismatches',int((O.Side!=O.Direction).sum()),'| signal-time mismatches',int((O.SignalBar!=O.SignalTime).sum()))
    pairs={'M15_RSI':'M15_RSI_rx','M30_RSI':'M30_RSI_rx','M30_CCI':'M30_CCI_rx','M15_BB_Position':'M15_BB_Position_rx','M1_EMA200DistATR':'M1_EMA200DistATR_rx',
           'H1_DI_Aligned':'H1_DI_Aligned_rx','DI_AgainstCount':'DI_AgainstCount_rx','TrendAgainstCount':'TrendAgainstCount_rx'}
    for a,b in pairs.items():
        if b in O: d=(O[a]-O[b]).abs(); print(f'{a}: max|diff| {d.max():.3g}  NaN-pattern mismatches {int((O[a].isna()!=O[b].isna()).sum())}')
    rb=1e4*O.ATRDistance/O.FillPrice; print('D_bps vs research (2dp D, FillPrice): max|diff|',(O.D_bps-rb).abs().max())
