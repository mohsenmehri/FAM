"""Stage 14.3: unique actual fill observations, competing terminal outcomes; NOT gate inputs."""
import sys
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import mannwhitneyu
D,W,O=map(Path,sys.argv[1:4]);R=D/'results';l=pd.read_csv(R/'04_unique_observed_trade_ledger.csv',low_memory=False)
tfseconds={'PERIOD_CURRENT':60,'PERIOD_M5':300,'PERIOD_M15':900,'PERIOD_M30':1800,'PERIOD_H1':3600,'PERIOD_H4':14400}
tfname={'PERIOD_CURRENT':'M1','PERIOD_M5':'M5','PERIOD_M15':'M15','PERIOD_M30':'M30','PERIOD_H1':'H1','PERIOD_H4':'H4'}
frames=[];checks=[]
for build,z in l.groupby('Build'):
 f=list((W/build).rglob('FAM_R34B*'));assert len(f)==1
 a=pd.read_csv(f[0],low_memory=False);a=a[a.Event.eq('FILL_OBS')&a.SetupID.isin(z.SetupID)].copy()
 assert not a.duplicated(['SetupID','Step','TF']).any()
 a=a.merge(z[['SetupID','SignalID','MaxStep','Complete','Stop','Win','CloseTime','Direction','Step1FillTime','Step2Time','Step3Time','Step4Time','Step5Time','FinalProfit']],on='SetupID',validate='m:1')
 assert len(a)==int(z.MaxStep.sum())*6 and a.groupby(['SignalID','Step']).size().eq(6).all()
 a['TFName']=a.TF.map(tfname);a['Valid']=a.CoreReadOK.eq(True)&a.TimeOK.eq(True)&a.ClosedBar.lt(a.FormingBar)&(a.ClosedBar+a.TF.map(tfseconds)-1<=a.ObservedAt)
 t=pd.Series(index=a.index,dtype='datetime64[ns]')
 for j in range(1,6):
  k=a.Step.eq(j);t.loc[k]=pd.to_datetime(a.loc[k,'Step1FillTime' if j==1 else f'Step{j}Time'],format='%Y.%m.%d %H:%M:%S')
 a['LabelFillTime']=t.astype('int64')//10**9
 checks.append(dict(Build=build,Rows=len(a),Invalid=int((~a.Valid).sum()),EventTimeDiff=int(a.EventTime.ne(a.LabelFillTime).sum()),ObservedBeforeFill=int(a.ObservedAt.lt(a.LabelFillTime).sum())))
 a['Build']=build;frames.append(a)
a=pd.concat(frames,ignore_index=True)
assert not a.duplicated(['SignalID','Step','TF']).any()
# signed fill-state statistics, conditional on reaching the step; fail-closed on invalid observations
sgn=a.Direction.map({'BUY':1,'SELL':-1});a['DI_dir']=(a.DIPlus-a.DIMinus)*sgn;a['RSI_dir']=(a.RSI-50)*sgn;a['RSI_slope_dir']=(a.RSI-a.RSI_Shift6)*sgn/5
a['EMA200_dir_ATR']=(a.Close-a.EMA200)*sgn/a.ATR.where(a.ATR.gt(0))
a['EMA20_50_dir_ATR']=(a.EMA20-a.EMA50)*sgn/a.ATR.where(a.ATR.gt(0))
a['BB_width_ATR']=(a.BBUpper-a.BBLower)/a.ATR.where(a.ATR.gt(0));a['BB_pos_dir']=((a.Close-a.BBLower)/(a.BBUpper-a.BBLower).where(a.BBUpper.gt(a.BBLower))-.5)*sgn
a['D_over_ATR']=a.SetupD/a.ATR.where(a.ATR.gt(0));a['ATR_bps']=a.ATR/a.Close.where(a.Close.gt(0))*10000
features=['ADX','DI_dir','RSI_dir','RSI_slope_dir','EMA200_dir_ATR','EMA20_50_dir_ATR','BB_width_ATR','BB_pos_dir','D_over_ATR','ATR_bps']
a.loc[~a.Valid,features]=np.nan
a['NextStep']=a.MaxStep.gt(a.Step)&a.Complete
a['StopAtStep']=a.Stop&a.MaxStep.eq(a.Step)&a.Complete
a['ExitWithoutNext']=a.MaxStep.eq(a.Step)&a.Complete&~a.Stop
a['Censored']=~a.Complete
a['State']=np.select([a.Censored,a.NextStep,a.StopAtStep,a.ExitWithoutNext],['CENSORED','NEXT_STEP','STOP_AT_STEP','EXIT_WITHOUT_NEXT'],default='INVALID')
assert not a.State.eq('INVALID').any()
pd.DataFrame(checks).to_csv(O/'29_fill_audit.csv',index=False)
# outcome transitions, exact denominator and competing stop. EOT kept separate.
z=a[a.TFName.eq('M1')];q=z.groupby(['Step','State']).size().unstack(fill_value=0).reindex(columns=['NEXT_STEP','STOP_AT_STEP','EXIT_WITHOUT_NEXT','CENSORED'],fill_value=0);q['Reached']=q.sum(axis=1);q['CompletedReached']=q.Reached-q.CENSORED
q['P_next_completed']=q.NEXT_STEP/q.CompletedReached;q['P_stop_at_step_completed']=q.STOP_AT_STEP/q.CompletedReached;q.to_csv(O/'30_ladder_competing_transitions.csv')
res=[]
for (step,tf),g in a[a.Complete].groupby(['Step','TFName']):
 for c in features:
  for endpoint,flag in [('NEXT_STEP','NextStep'),('EVENTUAL_STOP','Stop')]:
   u=g.loc[g[flag],c].dropna();v=g.loc[~g[flag],c].dropna()
   if len(u)<3 or len(v)<3:continue
   r=mannwhitneyu(u,v,alternative='two-sided');res.append(dict(Step=step,TF=tf,Feature=c,Target=endpoint,N_event=len(u),N_control=len(v),Median_event=u.median(),Median_control=v.median(),AUC=r.statistic/(len(u)*len(v)),p=r.pvalue))
pd.DataFrame(res).to_csv(O/'31_fill_risk_associations.csv',index=False)
# within-trade evolution from preceding fill. Only conditional on current fill, not future access.
a=a.sort_values(['SignalID','TFName','Step']);deltas=a.groupby(['SignalID','TFName'])[features].diff();deltas.columns=['delta_'+c for c in features];a=pd.concat([a,deltas],axis=1)
rows=[]
for (step,tf,state),g in a[a.Step.gt(1)].groupby(['Step','TFName','State']):
 for c in deltas.columns:rows.append(dict(Step=step,TF=tf,State=state,Feature=c,N=g[c].count(),Median=g[c].median(),P10=g[c].quantile(.1),P90=g[c].quantile(.9)))
pd.DataFrame(rows).to_csv(O/'32_fill_change_from_previous.csv',index=False)
# compact per-stop fill traces with 6TF numeric states
a.loc[a.Stop,['Build','SignalID','SetupID','Step','TFName','EventTime','ObservedAt','Valid','State']+features+list(deltas.columns)].to_csv(O/'33_unique_stop_fill_traces.csv',index=False)
# durations; only reached next step; label exact and not averaged across repeats
rows=[]
for j in range(1,5):
 z=l[l.MaxStep.gt(j)].copy();d=(pd.to_datetime(z[f'Step{j+1}Time'])-pd.to_datetime(z['Step1FillTime' if j==1 else f'Step{j}Time'])).dt.total_seconds()/60
 assert d.ge(0).all();rows.append(dict(FromStep=j,ToStep=j+1,N=len(d),MedianMinutes=d.median(),P90Minutes=d.quantile(.9),P95Minutes=d.quantile(.95)))
pd.DataFrame(rows).to_csv(O/'34_ladder_duration.csv',index=False)
# independent entry-fill indicators not logged across raw rejected universe (not candidate inputs).
r=pd.read_csv(R/'11_unique_entry_snapshots.csv',low_memory=False).merge(l[['SignalID','Complete','Stop','MaxStep','Win']],on='SignalID',validate='1:1');rows=[]
for tf in tfname.values():
 k=tf+'_';valid=r[k+'Valid'].eq(1)&r[k+'Shift'].eq(1)&r[k+'Forming'].eq(0)
 for c in ['CCI','MACD_Hist','Stoch_K','Stoch_D','WPR','BB_Width_ATR','BB_Position','RSI','ADX']:
  for name,den,event in [('STOP',r.Complete,r.Stop),('STEP4',r.Complete,r.MaxStep.ge(4)),('STEP5_COND4',r.Complete&r.MaxStep.ge(4),r.MaxStep.ge(5))]:
   u=r.loc[valid&den&event,k+c].dropna();v=r.loc[valid&den&~event,k+c].dropna()
   if len(u)<3 or len(v)<3:continue
   m=mannwhitneyu(u,v);rows.append(dict(Timing='ENTRY_FILL_DESCRIPTIVE_ONLY',TF=tf,Feature=c,Target=name,N_event=len(u),N_control=len(v),EventMedian=u.median(),ControlMedian=v.median(),AUC=m.statistic/(len(u)*len(v)),p=m.pvalue))
pd.DataFrame(rows).to_csv(O/'35_rx_fill_descriptive_only.csv',index=False)
print(q.to_string());print('fill audit',pd.DataFrame(checks).sum(numeric_only=True).to_dict())
