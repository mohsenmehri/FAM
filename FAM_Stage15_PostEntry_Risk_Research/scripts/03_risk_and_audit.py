"""Actual margin and R36 conditional path audit. No counterfactual intervention."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
D,W,O=map(Path,sys.argv[1:4]);R=D/'results'
l=pd.read_csv(R/'04_unique_observed_trade_ledger.csv',low_memory=False)
r=pd.read_csv(R/'03_run_trade_ledger.csv',low_memory=False)
v=pd.read_csv(R/'06_r36_run_ledger.csv',low_memory=False)
a=pd.read_csv(O/'01_landmark_panel.csv.gz',parse_dates=['LandmarkDT','CloseDT'])
p=pd.read_csv(O/'04_oos_predictions.csv.gz',parse_dates=['LandmarkDT'])
key=['Build','SignalID','SetupID'];u=v.merge(l[key+['FinalProfit','MaxStep','CloseTime','MinAccountMarginLevelPct']],on=key,validate='1:1')
assert len(u)==l.Stop.sum()
u['VirtualDurationHours']=(u.EndMsc-u.StartMsc)/3.6e6
u['VirtualLossPctCaptureEquity']=-u.MinGross/u.EquityAtCapture*100
u.to_csv(O/'12_unique_R36_conditional_risk.csv',index=False)
rows=[]
for build,g in r.groupby('Build'):
 z=v[v.Build.eq(build)]
 rows.append(dict(Build=build,N=len(g),Stops=g.Stop.sum(),MarginMin=g.MinAccountMarginLevelPct.min(),MarginP01=g.MinAccountMarginLevelPct.quantile(.01),Below100pct=g.MinAccountMarginLevelPct.lt(100).sum(),Below20pct=g.MinAccountMarginLevelPct.lt(20).sum(),R36_900=z.MinGross.le(-900).sum(),R36_10k=z.MinGross.le(-10000).sum(),R36_worst=z.MinGross.min(),R36_EOT=z.Status.str.contains('CENSOR').sum(),R36_TargetHit=z.Status.eq('MODEL_TARGET_HIT').sum()))
pd.DataFrame(rows).to_csv(O/'13_by_run_actual_vs_virtual.csv',index=False)
# fixed research flag headroom<=40%/20%, not actual exits or optimized thresholds
rows=[]
for step,g in a[a.Complete&a.ChronologyOK&a.RiskSnapshotOK].groupby('Step'):
 for limit in [.2,.4,.6]:
  h=g[g.HeadroomFrac.le(limit)]
  rows.append(dict(Step=step,HeadroomLimit=limit,All=len(g),Flagged=len(h),StopFlagged=h.Stop.sum(),WinsFlagged=h.Win.sum(),NextFlagged=h.Next.sum(),TotalStop=g.Stop.sum(),MedianHeadroom=g.HeadroomFrac.median(),FlagRate=len(h)/len(g)))
pd.DataFrame(rows).to_csv(O/'14_headroom_flags.csv',index=False)
# Earliest flags across multiple landarks: count each signal once, report missed STOPs including no scores.
p=p[p.Target.eq('Stop')];yr=l[pd.to_datetime(l.SignalTime).dt.year.ge(2018)&l.Complete]
rows=[]
for m in ['ENTRY','CURRENT','CHANGE','HEADROOM']:
 for cap in [10,20,30]:
  s=p[p[f'{m}_alert{cap}']].sort_values('LandmarkDT').drop_duplicates('SignalID')
  f=yr.merge(s[['SignalID','Step','LandmarkDT']],on='SignalID',how='inner')
  st=f[f.Stop];lead=(pd.to_datetime(st.CloseTime)-st.LandmarkDT).dt.total_seconds()/60
  rows.append(dict(Model=m,TrainAlertPct=cap,AllCompleted=len(yr),AllStops=yr.Stop.sum(),ScoredSignals=p.SignalID.nunique(),Flagged=len(f),FlaggedStops=st.shape[0],FlaggedWins=f.Win.sum(),FlaggedOther=len(f)-st.shape[0]-f.Win.sum(),MissedStops=yr.Stop.sum()-len(st),LeadMinMedian=lead.median(),LeadMinP10=lead.quantile(.1),FlagsAt2=f.Step.eq(2).sum(),FlagsAt3=f.Step.eq(3).sum(),FlagsAt4=f.Step.eq(4).sum()))
pd.DataFrame(rows).to_csv(O/'15_earliest_stop_alert_dedup.csv',index=False)
# Exact market reads across all 15 runs compared to selected unique signal/step/TF.
fields=['EventTime','ObservedAt','ClosedBar','FormingBar','TimeOK','RSI','RSI_Shift6','ATR','ADX','DIPlus','DIMinus','EMA20','EMA50','EMA100','EMA200','BBUpper','BBLower','Close','CoreReadOK']
base=[]
def rows_for(build,z):
 f=next((W/build/'Files').glob('FAM_R34B*'));x=pd.read_csv(f,usecols=['Event','SetupID','Step','TF']+fields)
 x=x[x.Event.eq('FILL_OBS')].merge(z[['SetupID','SignalID']],on='SetupID',validate='m:1')
 assert not x.duplicated(['SignalID','Step','TF']).any()
 return x.set_index(['SignalID','Step','TF'])[fields]
for build,g in l.groupby('Build'):base.append(rows_for(build,g))
base=pd.concat(base);assert base.index.is_unique
audit=[];diff=[]
for build,g in r.groupby('Build'):
 x=rows_for(build,g);y=base.reindex(x.index);assert x.index.isin(base.index).all()
 for col in fields:
  mask=~(x[col].eq(y[col])|(x[col].isna()&y[col].isna()))
  audit.append(dict(Build=build,Field=col,Rows=len(x),Mismatch=mask.sum()))
  if mask.any():
   b=x.loc[mask,[col]].reset_index();b.columns=['SignalID','Step','TF','RunValue'];b['UniqueValue']=y.loc[mask,col].values;b['Build']=build;b['Field']=col;diff.append(b)
pd.DataFrame(audit).to_csv(O/'16_cross_run_market_fill_parity.csv',index=False)
if diff:pd.concat(diff).to_csv(O/'17_market_fill_discrepancies.csv',index=False)
else:pd.DataFrame(columns=['SignalID','Step','TF','RunValue','UniqueValue','Build','Field']).to_csv(O/'17_market_fill_discrepancies.csv',index=False)
print(pd.DataFrame(audit).groupby('Field').Mismatch.sum())
