"""Read-only landmark reconstruction; no execution counterfactual."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
D,W,O=map(Path,sys.argv[1:4]);l=pd.read_csv(D/'results/04_unique_observed_trade_ledger.csv',low_memory=False)
r36=pd.read_csv(D/'results/06_r36_run_ledger.csv')
tfmap={'PERIOD_CURRENT':'M1','PERIOD_M5':'M5','PERIOD_M15':'M15','PERIOD_M30':'M30','PERIOD_H1':'H1','PERIOD_H4':'H4'}
sec=dict(zip(tfmap,[60,300,900,1800,3600,14400]))
frames=[];audit=[]
for build,z in l.groupby('Build'):
 p=W/build/'Files'
 a=pd.read_csv(next(p.glob('FAM_R34B*')),low_memory=False);a=a[a.Event.eq('FILL_OBS')&a.SetupID.isin(z.SetupID)].copy()
 b=pd.read_csv(next(p.glob('FAM_R35C*')),low_memory=False);b=b[b.SetupID.isin(z.SetupID)].copy()
 assert not a.duplicated(['SetupID','Step','TF']).any() and not b.duplicated(['SetupID','Step']).any()
 a=a.merge(z,on='SetupID',validate='m:1')
 assert len(a)==6*z.MaxStep.sum() and len(b)==z.MaxStep.sum()
 a['Valid']=a.CoreReadOK.eq(True)&a.TimeOK.eq(True)&a.ClosedBar.lt(a.FormingBar)&(a.ClosedBar+a.TF.map(sec)-1<=a.ObservedAt)
 a['TFName']=a.TF.map(tfmap);sgn=a.Direction.map({'BUY':1,'SELL':-1})
 a['DI']=sgn*(a.DIPlus-a.DIMinus);a['RSIDir']=sgn*(a.RSI-50);a['RSISlope']=sgn*(a.RSI-a.RSI_Shift6)/5
 a['EMA200Dir']=sgn*(a.Close-a.EMA200)/a.ATR.where(a.ATR.gt(0));a['ATRbps']=a.ATR/a.Close.where(a.Close.gt(0))*1e4
 a['EMAOpp']=sum((sgn*(a.Close-a[c])<0).astype(int) for c in ['EMA20','EMA50','EMA100','EMA200'])
 a['ADXOpp']=a.ADX.where(a.DI.lt(0),0)
 feats=['ADX','DI','RSIDir','RSISlope','EMA200Dir','ATRbps','EMAOpp','ADXOpp']
 a.loc[~a.Valid,feats]=np.nan
 assert a.groupby(['SignalID','Step']).size().eq(6).all()
 pivot=a.pivot(index=['SignalID','Step'],columns='TFName',values=feats);pivot.columns=[f'{tf}_{f}' for f,tf in pivot.columns]
 timing=a.groupby(['SignalID','Step']).agg(ObservationSec=('ObservedAt','max'),EventSec=('EventTime','max'),ValidTF=('Valid','sum'),EarliestEvent=('EventTime','min'))
 assert timing.EventSec.eq(timing.EarliestEvent).all()
 base=b.merge(z,on='SetupID',validate='m:1',suffixes=('','_label')).set_index(['SignalID','Step'])
 x=base.join(pivot).join(timing)
 assert len(x)==len(b) and x.FillTimeSec.eq(x.EventSec).all()
 for j in range(1,6):
  q=x.index.get_level_values('Step')==j
  t=pd.to_datetime(x.loc[q,'Step1FillTime' if j==1 else f'Step{j}Time'],format='%Y.%m.%d %H:%M:%S').astype('int64')//10**9
  assert x.loc[q,'FillTimeSec'].eq(t).all()
 x['LandmarkSec']=x[['ObservationSec','ObservedAtSec']].max(axis=1)
 x['CloseSec']=pd.to_datetime(x.CloseTime,errors='coerce').astype('int64')//10**9
 x['NextSec']=np.nan
 for j in range(1,5):
  q=(x.index.get_level_values('Step')==j)&x.MaxStep.gt(j)
  x.loc[q,'NextSec']=pd.to_datetime(x.loc[q,f'Step{j+1}Time']).astype('int64')//10**9
 x['ChronologyOK']=x.LandmarkSec.ge(x.FillTimeSec)&((~x.Complete)|x.CloseSec.gt(x.LandmarkSec))&(x.NextSec.isna()|x.NextSec.gt(x.LandmarkSec))
 x['RiskSnapshotOK']=x.ObservedAtSec.ge(x.FillTimeSec)&x.CurrentQuoteMsc.ge(x.FillTimeSec*1000)&x.CurrentQuoteMsc.lt((x.ObservedAtSec+1)*1000)&x.OpenVolume.gt(0)&x.SetupD.gt(0)
 x['HeadroomFrac']=x.AccountStopHeadroom/300
 x['SpreadD']=(x.CurrentAsk-x.CurrentBid)/x.SetupD
 x['FloatPerLot']=(x.FloatingProfit+x.OpenSwap)/x.OpenVolume
 x.loc[~x.RiskSnapshotOK,['HeadroomFrac','SpreadD','FloatPerLot']]=np.nan
 x['Year']=pd.to_datetime(x.SignalTime).dt.year
 x['Next']=x.MaxStep.gt(x.index.get_level_values('Step'))
 x['StopAtStep']=x.Stop&~x.Next
 x['Adverse']=x.Next|x.Stop
 x['LandmarkDT']=pd.to_datetime(x.LandmarkSec,unit='s')
 x['CloseDT']=pd.to_datetime(x.CloseTime)
 x['ElapsedMin']=(x.LandmarkSec-pd.to_datetime(x.Step1FillTime).astype('int64')//10**9)/60
 x['EMA24']=x[[c for c in pivot if c.endswith('_EMAOpp')]].sum(axis=1,min_count=6)
 x['DIOppCount']=x[[c for c in pivot if c.endswith('_DI')]].lt(0).sum(axis=1).where(x.ValidTF.eq(6))
 audit.append(dict(Build=build,Landmarks=len(x),All6Valid=int(x.ValidTF.eq(6).sum()),ChronologyFail=int((~x.ChronologyOK).sum()),RiskSnapshotFail=int((~x.RiskSnapshotOK).sum())))
 cols=['SetupID','Build','Direction','Year','Complete','Win','Stop','MaxStep','Next','StopAtStep','Adverse','LandmarkDT','CloseDT','ChronologyOK','RiskSnapshotOK','ValidTF','ElapsedMin','HeadroomFrac','SpreadD','FloatPerLot','EMA24','DIOppCount','SetupD','FinalProfit','MAE_D','MinAccountMarginLevelPct']+list(pivot.columns)
 frames.append(x[cols].reset_index())
a=pd.concat(frames,ignore_index=True).sort_values(['SignalID','Step'])
assert not a.duplicated(['SignalID','Step']).any()
features=[c for c in a if c.split('_')[0] in tfmap.values()]+['EMA24','DIOppCount']
prev=a.groupby('SignalID')[features].shift()
for c in features:a['Delta_'+c]=a[c]-prev[c]
entry=a[a.Step.eq(1)].set_index('SignalID')
for c in features:a['Entry_'+c]=a.SignalID.map(entry[c])
a['PrevValidTF']=a.groupby('SignalID').ValidTF.shift()
a['PreviousChronologyOK']=a.groupby('SignalID').ChronologyOK.shift()
a.to_csv(O/'01_landmark_panel.csv.gz',index=False,compression='gzip')
pd.DataFrame(audit).to_csv(O/'02_landmark_audit.csv',index=False)
q=a.groupby('Step').agg(Reached=('SignalID','size'),Completed=('Complete','sum'),All6Valid=('ValidTF',lambda x:x.eq(6).sum()),ChronologyOK=('ChronologyOK','sum'),RiskSnapshotOK=('RiskSnapshotOK','sum'));q.to_csv(O/'03_landmark_coverage.csv')
print(q)
print(pd.DataFrame(audit).sum(numeric_only=True))
