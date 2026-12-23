"""Agent-1 locked parameters, extracted by re-running scripts/12_locked_thresholds.py logic on the same master
(train = setups with year<=2024, year = Step1 fill year). Exports: full sorted reference arrays of the 4 TRENDALIGN
features (exact empirical CDF = numpy searchsorted(left)/len(ref) incl. NaN entries in len), TRENDALIGN thresholds,
PRE_H1_DI locked thresholds (06 logic: NaN -> nanmedian(train), thr = quantile(train, 1-keep))."""
import pandas as pd, numpy as np, json
M=pd.read_parquet('/workspace/work/famres/out/master_aug.parquet'); T=M[M.year<=2024]
fs=['D_over_price','H1_DI_Aligned','M1_EMA200DistATR_dir','M15_RSI_dir']
out={'n_train':int(len(T)),'features':fs,'refs':{},'n_nan':{}}
for f in fs:
    v=T[f].values.astype(float); out['n_nan'][f]=int(np.isnan(v).sum())
    out['refs'][f]=np.sort(v[~np.isnan(v)]).tolist()
def cdf(f,x): ref=np.sort(T[f].values); return np.searchsorted(ref,x)/len(ref)
sc=sum(cdf(f,T[f].values) for f in fs)
out['trendalign_thr']={str(k):float(np.quantile(sc,1-k)) for k in [0.3,0.5,0.7]}
h=T.H1_DI_Aligned.values.astype(float); med=float(np.nanmedian(h)); hf=np.nan_to_num(h,nan=med)
out['h1di_nanmedian']=med; out['h1di_thr']={str(k):float(np.quantile(hf,1-k)) for k in [0.3,0.5,0.7]}
qs=np.linspace(0,1,21); out['table21']={f:T[f].quantile(qs).tolist() for f in fs}
json.dump(out,open('a1_locked_params.json','w'))
print({k:v for k,v in out.items() if k not in('refs','table21')})
