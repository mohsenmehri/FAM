from journal import *
import pandas as pd,numpy as np
m=mod('03')
base=pd.read_csv('audit/03_sanity_metrics_integrity_only.csv').set_index('BuildID')
out=[]; checks=[]; sessions={}; cf=[]
def dt(x):return pd.to_datetime(x,format='%Y.%m.%d %H:%M:%S',errors='coerce')
for b,mode,thr,tag,wp in m.ORDERED_11_BUILDS:
 def file(p):
  f,=list((P('unpacked')/b).rglob(p+'*.csv'));return f
 def read(p,cols=None):return pd.read_csv(file(p),usecols=cols)
 s=read('Phase5_SignalGate_')
 assert s.shape==(7637,106) and s.SignalID.is_unique
 ids=s[['SignalID','SignalTime','Direction','PivotKeys']]
 if not out: ref=s;refids=ids
 assert ids.equals(refids)
 sessions[b]=s.ExecutionStatus.where(s.GateDecision=='ALLOW')
 op=s[s.ExecutionStatus=='OPENED'][['SignalID','SetupID']]
 l=read('RX_*_Labels');d=read('FAM_R35D_');c=read('FAM_R35C_')
 a=op.merge(l,validate='1:1').merge(d,validate='1:1').merge(c[c.Step==1][['SetupID','SetupD']],validate='1:1')
 assert len(a)==len(l)==len(op)==len(d) and a.SetupD.gt(0).all()
 assert all(a.SetupID.map(c.groupby('SetupID').Step.max())==a.MaxStep)
 z=a[a.FinalEvent.isin(['TP','STOP','EMA'])]
 r=base.loc[b];wins=set(z[z.FinalProfit>0].SignalID)
 print(a.FinalEvent.value_counts(),len(z),len(wins),z.FinalProfit.sum())
 assert len(z)==r.Completed_Realized and len(wins)==r.ProfitWins_GT0 and abs(z.FinalProfit.sum()-r.RX_Realized_NetProfit_USD)<.005
 if not out: win0=wins
 freed=a[a.SignalID.isin(ref[ref.GateDecision=='BYPASSED'].SignalID)]
 f=freed[freed.FinalEvent.isin(['TP','STOP','EMA'])]
 row=dict(Build=b,Raw=len(s),Opened=len(a),Completed=len(z),EOT=len(a)-len(z),ExecFailed=r.Exec_FAILED,Wins=len(wins),MatchedWins=len(wins&win0),RetainedPct=100*len(wins&win0)/len(win0),Stops=r.Stops_Count,StopPct=100*r.Stops_Count/len(z))
 for k in range(1,6):
  n=(z.MaxStep>=k).sum();row['Step'+str(k)]=n;row['Step'+str(k)+'Pct']=100*n/len(z)
 q=z[z.MaxStep>=4]
 row.update(S5given4Pct=100*row['Step5']/len(q),Stops4=(q.FinalEvent=='STOP').sum(),StopGiven4Pct=100*(q.FinalEvent=='STOP').mean())
 for key in ['MAE','MFE']:
  v=z[key+'PriceFromFirstFill']/z.SetupD;assert np.isfinite(v).all()
  row.update({key+'D_mean':v.mean(),key+'D_median':v.median(),key+'D_p95':v.quantile(.95)})
 e=read('FAM_R34B_', 'Event EventTime Side TF ClosedBar TimeOK Bid Ask EMA20 EMA50 EMA100 EMA200 AccountEquity QuoteTimeMsc'.split())
 eq=np.r_[100000,e.AccountEquity];assert np.isfinite(eq).all()
 row.update(NetInclEOT=r.Journal_NetProfit_USD,NetCompleted=r.RX_Realized_NetProfit_USD,PF=r.RX_ProfitFactor,BalDD_Completed=r.MaxBalanceDD_Realized_USD,ObservedEqDD_R34B=max(np.maximum.accumulate(eq)-eq),OfficialEqDD='MISSING',MinMarginPct=d.MinAccountMarginLevelPct.min(),Freed=len(freed),FreedStops=(f.FinalEvent=='STOP').sum(),FreedRealized=f.FinalProfit.sum(),Verdict='ACTIVE_ONLY_EMA_BROKEN' if mode==6 else 'INTERNAL_ONLY')
 out.append(row)
 t=e[e.Event=='SIGNAL_OBS'];assert len(t)==6*len(s)
 x=t.iloc[::6]
 assert np.array_equal(x.EventTime,(dt(s.SignalTime)-pd.Timestamp('1970-01-01')).dt.total_seconds()) and np.array_equal(x.Side,s.Direction)
 ema=t[['EMA20','EMA50','EMA100','EMA200']].values.reshape(len(s),6,4)
 buy=(s.Direction=='BUY').values[:,None,None];px=np.where(buy,x.Ask.values[:,None,None],x.Bid.values[:,None,None])
 val=s.S7_EMAs_Valid==1
 ag=np.where(buy,px<ema,px>ema).sum(axis=2)
 ok=np.isfinite(ema)&(ema>0)&(ema<1e100)
 dif=(pd.Series(['|'.join(map(str,u)) for u in ag])!=s.S7_EMAs_TFCounts)&val
 asof=dt(s.FeatureAsOfTime)
 late=(asof>=dt(s.DecisionTime)).sum()
 for key,sec in zip('RSI_M5_Shift1_Time RSI_M5_Shift6_Time ATR_M1_Shift1_Time S4_M15_BarTime S4_M30_BarTime1 S4_M30_BarTime6 S7_H4_BarTime Gann_M15_LastBarTime'.split(),[300,300,60,900,1800,1800,14400,1]):
  late+=(dt(s[key])+pd.Timedelta(seconds=sec-1)>asof).sum()
 checks.append(dict(Build=b,ValidEMA=val.sum(),BadRawEMA=(~ok[val].all(axis=(1,2))).sum(),TFCountDiff=dif.sum(),Late=late,TimeBad=(~t.TimeOK).sum(),QuoteBack=(e.QuoteTimeMsc.diff()<0).sum(),MinMarginMissing=d.MinAccountMarginLevelPct.isna().sum(),LastInvalid=s.loc[~val,'SignalTime'].max()))
 inv=(s.S4_PreEntry_RoundedD*1e4/s.S4_PreEntry_D_bps).values[:,None,None]
 def counts(p):return np.where(buy,p<ema,p>ema).sum(axis=2)[val]
 tr=np.array(s.S7_EMAs_TFCounts[val].str.split('|').tolist(),int).reshape(-1,6)
 delta=(s.S4_PreEntry_RoundedD*1e4/(s.S4_PreEntry_D_bps-.0000005)).values[:,None,None]-inv+1e-8
 checks[-1].update(InvDiff=(counts(inv)!=tr).any(axis=1).sum(),Uncertain=(counts(inv+delta)!=counts(inv-delta)).any(axis=1).sum(),Ag24Diff=(tr.sum(axis=1)!=s.S7_EMAs_Ag24[val]).sum(),ActiveDiff=r.ActiveVsPyEvalV42_Mismatches,FeatureComparison=r.PreEntry_vs_RX_MaxAbsDiffs)
 if mode==1:
  tmp=s.loc[dif,['SignalID','SignalTime','ReferencePrice','S4_PreEntry_RoundedD','S4_PreEntry_D_bps','S7_EMAs_TFCounts']].copy()
  tmp['ImpliedRef']=inv[dif].flatten();tmp.to_csv('audit/ema_precision.csv',index=False)
 features=[m.build_feature_dict_for_v42(i) for i in m.read_csv_rows(file('Phase5_SignalGate_'))[1]]
 for other,*_,col in m.ORDERED_11_BUILDS:
  calc=[int(m.PY_EVAL_STAGE7_RULE(other,i,True)[0]) for i in features]
  cf.append(dict(Build=b,Flag=col,PythonDiff=(s[col]!=calc).sum(),R0Diff=(s[col]!=ref[col]).sum()))
 print(b,checks[-1],flush=True)
for name,data in [('master',out),('checks',checks),('cf',cf)]:pd.DataFrame(data).round(6).to_csv('audit/'+name+'.csv',index=False)
u=pd.DataFrame(sessions);old=u.drop(columns=['S7_R0_CONTROL','S7_HHR2'])
print(u.stack().value_counts(),(u.nunique(axis=1)>1).sum())
for y in [old,u]:
 print(y.bfill(axis=1).iloc[:,0].value_counts())
for bid in ['S7_R0_CONTROL','S7_HHR2']:
 print(bid,u[bid][old.notna().any(axis=1)].value_counts())
v=pd.concat([ids.iloc[:,:3],u],axis=1);v['Conflict']=u.nunique(axis=1)>1
v[(u=='EXECUTION_FAILED').any(axis=1)|v.Conflict].to_csv('audit/session.csv',index=False)
f=pd.read_csv('audit/session.csv').merge(ref[['SignalID','DecisionTime']]);f.to_csv('audit/session.csv',index=False)
