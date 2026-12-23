"""12: locked thresholds for the MT5 forward A/B test, computed ONLY on 2014-2024 setups (train).
TRENDALIGN score = sum over 4 features of the empirical CDF value (0..1) using the decile breakpoints below.
Outputs out/locked_thresholds.csv, out/trendalign_breakpoints.csv"""
import pandas as pd, numpy as np
M=pd.read_parquet('out/master_aug.parquet'); T=M[M.year<=2024]
fs=['D_over_price','H1_DI_Aligned','M1_EMA200DistATR_dir','M15_RSI_dir']
qs=np.linspace(0,1,21)
BP=pd.DataFrame({f:T[f].quantile(qs).values for f in fs},index=qs.round(2)); BP.index.name='cdf'; BP.to_csv('out/trendalign_breakpoints.csv')
def cdf(f,x): ref=np.sort(T[f].values); return np.searchsorted(ref,x)/len(ref)
T=T.assign(score=sum(cdf(f,T[f].values) for f in fs))
rows=[]
for r in [0.3,0.5,0.7]:
    rows.append(dict(rule='TRENDALIGN score >=',keep=r,threshold=np.quantile(T.score,1-r)))
    rows.append(dict(rule='D_over_price (bps of price) >=',keep=r,threshold=np.quantile(T.D_over_price,1-r)))
    rows.append(dict(rule='M1_EMA200DistATR signed by trade >=',keep=r,threshold=np.quantile(T.M1_EMA200DistATR_dir,1-r)))
L=pd.DataFrame(rows); L.to_csv('out/locked_thresholds.csv',index=False); print(L.to_string()); print(BP.iloc[::2].to_string())
# check on held-out 2025-26 (pseudo-forward)
H=M[M.year>=2025].copy(); H['score']=sum(cdf(f,H[f].values) for f in fs)
for r in [0.3,0.5,0.7]:
    th=L[(L.rule.str.startswith('TREND'))&(L.keep==r)].threshold.iloc[0]; k=H[H.score>=th]
    print(r,'holdout keep',len(k)/len(H),'deep',k.deep45.mean(),'vs',H.deep45.mean(),'step5',k.step5.mean(),'vs',H.step5.mean(),'stops',k.stop.sum(),'/',H.stop.sum())
