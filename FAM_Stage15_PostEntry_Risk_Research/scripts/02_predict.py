"""Fixed model families, expanding temporal folds; no threshold fitting to test."""
import sys
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score,average_precision_score,brier_score_loss,log_loss
from scipy.stats import rankdata
O=Path(sys.argv[1]);a=pd.read_csv(O/'01_landmark_panel.csv.gz',parse_dates=['LandmarkDT','CloseDT'])
# Compact, fixed mechanistic features; no selection on OOS and no outcome variables in X.
basic=['M15_ADXOpp','M30_ADXOpp','H1_ADXOpp','M15_DI','M30_DI','EMA24','H4_ATRbps','M5_EMA200Dir']
cols={'ENTRY':['Entry_'+c for c in basic]+['SetupD'],
      'CURRENT':basic+['SetupD'],
      'CHANGE':basic+['SetupD','ElapsedMin']+['Delta_'+c for c in ['M15_ADXOpp','M30_ADXOpp','M15_DI','M30_DI','EMA24']],
      'HEADROOM':basic+['SetupD','ElapsedMin']+['Delta_'+c for c in ['M15_ADXOpp','M30_ADXOpp','M15_DI','M30_DI','EMA24']]+['HeadroomFrac','SpreadD','FloatPerLot']}
pred=[];fold=[];cov=[];coef=[]
for step in [2,3,4]:
 q=a[a.Step.eq(step)].copy();allfeat=list(set(sum(cols.values(),[])))
 valid=q.Complete&q.ChronologyOK&q.RiskSnapshotOK&q.ValidTF.eq(6)&q.PrevValidTF.eq(6)&q[allfeat].notna().all(axis=1)&np.isfinite(q[allfeat]).all(axis=1)
 cov.append(dict(Step=step,Reached=len(q),Completed=int(q.Complete.sum()),Eligible=int(valid.sum()),StopsEligible=int(q.loc[valid,'Stop'].sum()),AdverseEligible=int(q.loc[valid,'Adverse'].sum()),NextEligible=int(q.loc[valid,'Next'].sum())))
 q=q[valid].copy()
 for target in ['Next','Adverse','Stop']:
  for year in range(2018,2027):
   cutoff=pd.Timestamp(year,1,1);end=pd.Timestamp(year+1,1,1)
   tr=q[q.CloseDT.lt(cutoff-pd.Timedelta(days=14))&q.LandmarkDT.lt(cutoff-pd.Timedelta(days=14))]
   te=q[q.LandmarkDT.ge(cutoff)&q.LandmarkDT.lt(end)]
   y=tr[target].astype(int);yt=te[target].astype(int)
   enough=len(tr)>=50 and y.sum()>=5 and (len(y)-y.sum())>=5 and len(te)>0
   fold.append(dict(Step=step,Target=target,Year=year,Train=len(tr),TrainEvents=y.sum(),Test=len(te),TestEvents=yt.sum(),Status='SCORED' if enough else 'INSUFFICIENT'))
   if not enough:continue
   x=te[['SignalID','LandmarkDT','CloseDT','Win','Stop','Next','Adverse','FinalProfit','MAE_D','MinAccountMarginLevelPct']].copy()
   x['Step']=step;x['Target']=target;x['Year']=year;x['Event']=yt;x['BASE']=y.mean()
   for m,cc in cols.items():
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=1000,solver='lbfgs'))
    model.fit(tr[cc],y);x[m]=model.predict_proba(te[cc])[:,1];pt=model.predict_proba(tr[cc])[:,1]
    for cap in [10,20,30]:x[f'{m}_alert{cap}']=x[m].ge(np.quantile(pt,1-cap/100))
    for c,v in zip(cc,model[-1].coef_[0]):coef.append(dict(Step=step,Target=target,Year=year,Model=m,Feature=c,StandardizedCoefficient=v))
   pred.append(x)
p=pd.concat(pred,ignore_index=True);p.to_csv(O/'04_oos_predictions.csv.gz',index=False,compression='gzip')
pd.DataFrame(fold).to_csv(O/'05_temporal_fold_audit.csv',index=False);pd.DataFrame(cov).to_csv(O/'06_model_coverage.csv',index=False);pd.DataFrame(coef).to_csv(O/'07_coefficients.csv',index=False)
rows=[];alerts=[];cal=[];boots=[];rng=np.random.default_rng(1502)
for (s,t),g in p.groupby(['Step','Target']):
 y=g.Event.astype(int).to_numpy();base=g.BASE.to_numpy()
 for m in ['BASE']+list(cols):
  pp=g[m].to_numpy()
  rows.append(dict(Step=s,Target=t,Model=m,N=len(y),Events=y.sum(),Prevalence=y.mean(),ROC_AUC=roc_auc_score(y,pp),PR_AUC=average_precision_score(y,pp),Brier=brier_score_loss(y,pp),LogLoss=log_loss(y,pp,labels=[0,1])))
  if m=='BASE':continue
  for cap in [10,20,30]:
   b=g[f'{m}_alert{cap}'].astype(bool);n=int(b.sum());tp=int(g.loc[b,'Event'].sum())
   alerts.append(dict(Step=s,Target=t,Model=m,TrainAlertPct=cap,TestN=len(g),Events=int(y.sum()),Flagged=n,FlaggedEvents=tp,FlaggedWins=int(g.loc[b,'Win'].sum()),FlaggedStops=int(g.loc[b,'Stop'].sum()),FlaggedNext=int(g.loc[b,'Next'].sum()),Rate=n/len(g),Recall=tp/y.sum(),Precision=tp/n if n else np.nan,Lift=(tp/n)/y.mean() if n else np.nan))
  for j in range(5):
   b=pd.cut(pp,np.linspace(0,1,6),include_lowest=True,labels=False)==j
   if b.any():cal.append(dict(Step=s,Target=t,Model=m,Bin=j,N=b.sum(),Predicted=pp[b].mean(),Observed=y[b].mean()))
 # Moving blocks of contiguous calendar months, including empty months; paired, fixed predictions.
 month=g.LandmarkDT.dt.to_period('M'); months=pd.period_range(month.min(),month.max(),freq='M'); idx=[np.flatnonzero(month.eq(k)) for k in months]
 em=g.ENTRY.to_numpy(); vals={m:g[m].to_numpy() for m in ['CURRENT','CHANGE','HEADROOM']}
 for L in [3,6,12]:
  ds={m:[] for m in vals}
  for _ in range(1000):
   starts=rng.integers(0,len(idx),size=int(np.ceil(len(idx)/L)));sel=np.concatenate([idx[(k+j)%len(idx)] for k in starts for j in range(L)][:len(idx)])
   if len(sel)==0 or len(np.unique(y[sel]))<2:continue
   for m,v in vals.items():ds[m].append(np.mean((y[sel]-em[sel])**2-(y[sel]-v[sel])**2))
  for m,x in ds.items():
   x=np.asarray(x);d=np.mean((y-em)**2-(y-vals[m])**2)
   boots.append(dict(Step=s,Target=t,Model=m,BlockMonths=L,B=len(x),DeltaBrierImprovement=d,Low=np.quantile(x,.025),High=np.quantile(x,.975),P_nonpositive=(1+(x<=0).sum())/(1+len(x))))
pd.DataFrame(rows).to_csv(O/'08_oos_metrics.csv',index=False);pd.DataFrame(alerts).to_csv(O/'09_alert_tradeoffs.csv',index=False);pd.DataFrame(cal).to_csv(O/'10_calibration.csv',index=False)
b=pd.DataFrame(boots)
def bh(p):
 p=np.asarray(p);o=np.argsort(p);r=np.minimum.accumulate((p[o]*len(p)/np.arange(1,len(p)+1))[::-1])[::-1];out=np.empty_like(r);out[o]=np.minimum(r,1);return out
b['BH_q']=np.nan
for L,q in b.groupby('BlockMonths'):b.loc[q.index,'BH_q']=bh(q.P_nonpositive)
b.to_csv(O/'11_paired_block_bootstrap.csv',index=False)
print(pd.DataFrame(cov).to_string(index=False));print(pd.DataFrame(rows).round(4).to_string(index=False))
