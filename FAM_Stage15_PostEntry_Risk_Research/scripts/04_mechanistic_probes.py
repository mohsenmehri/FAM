"""Fixed mechanistic rules (illustrative, NOT intervention recommendations)."""
import sys
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import fisher_exact
O=Path(sys.argv[1]);a=pd.read_csv(O/'01_landmark_panel.csv.gz',parse_dates=['LandmarkDT','CloseDT'])
a=a[a.Step.isin([2,3,4])&a.Complete&a.ChronologyOK&a.RiskSnapshotOK&a.ValidTF.eq(6)&a.PrevValidTF.eq(6)].copy()
rules={
 'M15_AG_ADX30':a.M15_ADXOpp.gt(30),
 'M15_AG_REACCEL':a.M15_ADXOpp.gt(30)&a.Delta_M15_ADXOpp.gt(5),
 'M30_AG_REACCEL':a.M30_ADXOpp.gt(30)&a.Delta_M30_ADXOpp.gt(5),
 'M15_M30_AG30':a.M15_ADXOpp.gt(30)&a.M30_ADXOpp.gt(30),
 'EMA22_DI5':a.EMA24.ge(22)&a.DIOppCount.ge(5),
 'HEADROOM60':a.HeadroomFrac.le(.6),
 'HEADROOM40':a.HeadroomFrac.le(.4),
 'M15_AG30_DI_WORSEN':a.M15_ADXOpp.gt(30)&a.Delta_M15_DI.lt(-5),
}
rows=[];cases=[]
for name,b in rules.items():
 for step in [2,3,4]:
  for era,sel in [('FULL',a.Year.notna()),('2014_2020',a.Year.le(2020)),('2021_2026',a.Year.ge(2021))]:
   q=a[a.Step.eq(step)&sel];h=b.loc[q.index];n=len(q);nf=int(h.sum())
   for endpoint in ['Next','Adverse','Stop']:
    y=q[endpoint];tp=int((h&y).sum());fp=nf-tp;fn=int(y.sum())-tp;tn=n-nf-fn
    odds,p=fisher_exact([[tp,fp],[fn,tn]],alternative='greater')
    rows.append(dict(Rule=name,Step=step,Era=era,Target=endpoint,N=n,Flagged=nf,Events=int(y.sum()),FlaggedEvents=tp,FlaggedWins=int(q.loc[h,'Win'].sum()),Rate=nf/n,Recall=tp/y.sum() if y.sum() else np.nan,Precision=tp/nf if nf else np.nan,OR=odds,p=p))
 for sid in [6756,1920,7472,1861,3444]:
  q=a[a.SignalID.eq(sid)]
  for ix in q.index:cases.append(dict(Rule=name,SignalID=sid,Step=a.loc[ix,'Step'],Flag=bool(b.loc[ix]),M15_ADXOpp=a.loc[ix,'M15_ADXOpp'],M30_ADXOpp=a.loc[ix,'M30_ADXOpp'],EMA24=a.loc[ix,'EMA24'],Headroom=a.loc[ix,'HeadroomFrac']))
r=pd.DataFrame(rows);r['BH_q']=np.nan
for era,g in r.groupby('Era'):
 p=g.p.to_numpy();o=np.argsort(p);out=np.empty_like(p);out[o]=np.minimum(1,np.minimum.accumulate((p[o]*len(p)/np.arange(1,len(p)+1))[::-1])[::-1]);r.loc[g.index,'BH_q']=out
r.to_csv(O/'18_fixed_mechanism_probes.csv',index=False);pd.DataFrame(cases).to_csv(O/'19_resistant_stop_probe_trace.csv',index=False)
print(r[(r.Era=='2021_2026')].sort_values('BH_q').head(10).to_string(index=False))
