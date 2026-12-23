"""06: nested expanding-window walk-forward of entry filters (train = years < y, test = year y, y=2018..2026).
Thresholds/feature selection/model fitting use TRAIN ONLY. Retention targets 30/50/70%.
Methods: PRE_* (pre-specified single hypotheses), TRENDALIGN (rank-average of 4 pre-specified), NESTED_BEST1, NESTED_LOGIT10, RANDOM.
Evaluation pooled OOS + per-year; permutation p (random same-size subsets per year, 2000 draws); BH-FDR across configs.
NOTE: subset analysis of executed setups (HISTORICAL SUBSET) - ignores signals blocked by an active same-direction setup.
Outputs: out/FAM_Filter_Validation.csv, out/wf_per_year.csv, out/wf_sensitivity.csv"""
import pandas as pd, numpy as np, re, warnings
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
warnings.filterwarnings('ignore')
rng=np.random.default_rng(20261223)
M=pd.read_parquet('out/master_aug.parquet')
SIM=pd.read_csv('out/mgmt_simulations.csv')[['SetupID','vMAE_D','pnl_EXIT_AT_L4','pnl_EXIT_AT_L5','pnl_STOP_L5_2D']]
M=M.merge(SIM,on='SetupID')
M['beyondL5']=(M.vMAE_D>=12).astype(int)
M['healthy']=((M.MaxStep<=3)&(M.stop==0)).astype(int)
U=pd.read_csv('out/univariate_screen.csv')
pool=sorted(set(U[(U.target=='deep45')&(~U.forming)].feature))
pool=[c for c in pool if M[c].notna().mean()>0.95 and c not in('D','ATRDistance','loss_at_L5','loss_at_L5_full','dollar_per_D_after_L5','R33_RawD')]  # exclude raw $ scale of D (non-stationary)
# pre-specified hypotheses: (feature, direction +1 = keep high values)
PRE={'PRE_DoverPrice':('D_over_price',1),'PRE_H1_DI':('H1_DI_Aligned',1),'PRE_M1_EMA200dir':('M1_EMA200DistATR_dir',1),
     'PRE_M15_RSIdir':('M15_RSI_dir',1),'PRE_M30_DI':('M30_DI_Aligned',1),'PRE_EMAcompM1':('M1_EMACompressionATR',-1),
     'PRE_DivGapRatio':('DivGapRatio',-1),'PRE_RSI_P3dir':('RSI_P3_dir',-1),'PRE_GannH1':('GANN_H1_SignedDistDir',1)}
def score_fit(tr,te,method):
    if method in PRE:
        f,d=PRE[method]; return d*tr[f].values, d*te[f].values
    if method=='TRENDALIGN':
        fs=[('D_over_price',1),('H1_DI_Aligned',1),('M1_EMA200DistATR_dir',1),('M15_RSI_dir',1)]
        s_tr=np.zeros(len(tr)); s_te=np.zeros(len(te))
        for f,d in fs:
            ref=np.sort(tr[f].values*d)
            s_tr+=np.searchsorted(ref,tr[f].values*d)/len(ref); s_te+=np.searchsorted(ref,te[f].values*d)/len(ref)
        return s_tr,s_te
    # nested univariate selection on train
    aucs=[]
    for f in pool:
        x=tr[f].astype(float); ok=x.notna()
        if x[ok].nunique()<2: continue
        aucs.append((abs(roc_auc_score(tr.deep45[ok],x[ok])-.5),f,np.sign(roc_auc_score(tr.deep45[ok],x[ok])-.5)))
    aucs.sort(reverse=True)
    if method=='NESTED_BEST1':
        _,f,s=aucs[0]; return -s*tr[f].values,-s*te[f].values
    if method=='NESTED_LOGIT10':
        fs=[a[1] for a in aucs[:10]]
        Xtr=tr[fs].astype(float); mu=Xtr.median(); Xtr=Xtr.fillna(mu); sd=Xtr.std().replace(0,1)
        Xte=te[fs].astype(float).fillna(mu)
        m=LogisticRegression(C=0.1,max_iter=2000).fit((Xtr-Xtr.mean())/sd,tr.deep45)
        return -m.decision_function((Xtr-Xtr.mean())/sd),-m.decision_function((Xte-Xtr.mean())/sd)
methods=list(PRE)+['TRENDALIGN','NESTED_BEST1','NESTED_LOGIT10']
years=list(range(2018,2027))
keep_masks={}; per=[]
for meth in methods:
    for y in years:
        tr=M[M.year<y]; te=M[M.year==y]
        s_tr,s_te=score_fit(tr,te,meth)
        s_tr=np.nan_to_num(s_tr,nan=np.nanmedian(s_tr)); s_te=np.nan_to_num(s_te,nan=np.nanmedian(s_tr))
        for r in [0.3,0.4,0.5,0.6,0.7,0.8]:
            thr=np.quantile(s_tr,1-r)
            keep_masks.setdefault((meth,r),{})[y]=(s_te>=thr)
def evaluate(mask_by_year,label):
    idx=[];
    for y in years:
        te=M[M.year==y]; idx.append(te[mask_by_year[y]])
    K=pd.concat(idx); T=M[M.year.isin(years)]
    return K,T
base=M[M.year.isin(years)]
B=dict(n=len(base),deep=base.deep45.mean(),step5=base.step5.mean(),bL5=base.beyondL5.mean(),stops=base.stop.sum())
rows=[]
nperm=2000
for (meth,r),mb in keep_masks.items():
    K,T=evaluate(mb,meth)
    # permutation: random subsets with same count per year
    obs=K.deep45.sum(); cnt={y:int(mb[y].sum()) for y in years}
    sims=np.zeros(nperm)
    for y in years:
        yy=M.loc[M.year==y,'deep45'].values
        if cnt[y]==0: continue
        # hypergeometric draw
        sims+=rng.hypergeometric(yy.sum(),len(yy)-yy.sum(),cnt[y],size=nperm)
    p=(np.sum(sims<=obs)+1)/(nperm+1)
    sims5=np.zeros(nperm)
    for y in years:
        yy=M.loc[M.year==y,'step5'].values
        if cnt[y]==0: continue
        sims5+=rng.hypergeometric(yy.sum(),len(yy)-yy.sum(),cnt[y],size=nperm)
    p5=(np.sum(sims5<=K.step5.sum())+1)/(nperm+1)
    yrs_better=sum(1 for y in years if mb[y].sum()>0 and M[(M.year==y)][mb[y]].deep45.mean()<M[M.year==y].deep45.mean())
    rows.append(dict(method=meth,target_retention=r,label='HISTORICAL_SUBSET_OOS',n_kept=len(K),retention=len(K)/len(T),
      healthy_kept_frac=K.healthy.sum()/T.healthy.sum(),deep45_rate=K.deep45.mean(),deep45_base=B['deep'],deep45_RR=K.deep45.mean()/B['deep'],
      step5_rate=K.step5.mean(),step5_RR=K.step5.mean()/B['step5'],beyondL5_rate=K.beyondL5.mean(),beyondL5_RR=K.beyondL5.mean()/B['bL5'],
      stops_kept=int(K.stop.sum()),stops_total=int(B['stops']),stops_removed_frac=1-K.stop.sum()/B['stops'],
      pnl_actual_kept=K.FinalProfit.sum(),pnl_actual_removed=T.FinalProfit.sum()-K.FinalProfit.sum(),
      pnl_exitL4_kept=K.pnl_EXIT_AT_L4.sum(),pnl_stopL5_2D_kept=K.pnl_STOP_L5_2D.sum(),
      years_improved=yrs_better,years=len(years),p_perm_deep45=p,p_perm_step5=p5))
V=pd.DataFrame(rows)
for col in ['p_perm_deep45','p_perm_step5']:
    p=V[col].values; n=len(p); o=np.argsort(p); q=np.empty(n); q[o]=np.minimum.accumulate((p[o]*n/np.arange(1,n+1))[::-1])[::-1]
    V[col.replace('p_perm','q_BH')]=np.minimum(q,1)
V['n_configs_tested']=len(V)
V=V.sort_values(['target_retention','deep45_RR'])
V.to_csv('out/FAM_Filter_Validation.csv',index=False)
# per-year detail for main retentions
py=[]
for (meth,r),mb in keep_masks.items():
    if r not in (0.3,0.5,0.7): continue
    for y in years:
        te=M[M.year==y]; k=te[mb[y]]
        py.append(dict(method=meth,target_retention=r,year=y,n=len(te),kept=len(k),deep_base=te.deep45.mean(),deep_kept=k.deep45.mean() if len(k) else np.nan,stops_base=te.stop.sum(),stops_kept=k.stop.sum(),pnl_base=te.FinalProfit.sum(),pnl_kept=k.FinalProfit.sum()))
pd.DataFrame(py).to_csv('out/wf_per_year.csv',index=False)
pd.set_option('display.width',250)
print(B)
print(V[V.target_retention.isin([0.3,0.5,0.7])][['method','target_retention','retention','healthy_kept_frac','deep45_RR','step5_RR','beyondL5_RR','stops_kept','pnl_actual_kept','years_improved','p_perm_deep45','q_BH_deep45','q_BH_step5']].to_string())
