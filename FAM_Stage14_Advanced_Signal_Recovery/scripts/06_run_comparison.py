import sys,pathlib as P,numpy as np,pandas as pd
O=P.Path(sys.argv[1]);l=pd.read_csv(O/'03_run_trade_ledger.csv',low_memory=False);s=pd.read_csv(O/'10_run_signal_status.csv');m=pd.read_csv(O/'09_backtest_metrics.csv');base=set(l[(l.Build=='S13_R0_CONTROL')&l.Win].SignalID)
out=[]
for n in m.Build:
 z=l[l.Build.eq(n)];v=z[z.Complete];w=set(v[v.Win].SignalID);fs=z[z.R0Bypassed];s1=s[s.Build.eq(n)]
 d=dict(Build=n,PreservedWins=len(base&w),PreservedPct=100*len(base&w)/len(base),NewWins=len(w-base),LostR0Wins=len(base-w),Freed=len(fs),FreedStops=int(fs.Stop.sum()),FreedNet=fs.FinalProfit.sum(),ExFail=int(s1.ExecutionStatus.eq('EXECUTION_FAILED').sum()),StopPct=100*v.Stop.mean(),Step4Pct=100*v.MaxStep.ge(4).mean(),Step5Pct=100*v.MaxStep.ge(5).mean(),P_S5_given_S4=v.MaxStep.ge(5).sum()/v.MaxStep.ge(4).sum(),P_Stop_given_S4=(v.Stop&v.MaxStep.ge(4)).sum()/v.MaxStep.ge(4).sum())
 for i in range(1,6):d[f'ReachedStep{i}']=int(v.MaxStep.ge(i).sum())
 for k in ['MAE_D','MFE_D']:d[k+'_Median']=v[k].median();d[k+'_P95']=v[k].quantile(.95)
 out.append(d)
pd.DataFrame(out).to_csv(O/'20_run_comparative_metrics.csv',index=False)
pairs=[('S13_R0_CONTROL','S11_R0_CONTROL'),('S13_B2_REFERENCE','S11_B2'),('S13_B9_REFERENCE','S11_B9'),('S13_D8_REFERENCE','S11_D8')]
rows=[]
for new,old in pairs:
 a=l[l.Build.eq(new)].set_index('SignalID').sort_index();b=l[l.Build.eq(old)].set_index('SignalID').sort_index();assert a.index.equals(b.index)
 cols=['FinalEvent','MaxStep','FinalProfit','IsCensored'];assert a[cols].equals(b[cols])
 x=s[s.Build.eq(new)].set_index('SignalID').sort_index();y=s[s.Build.eq(old)].set_index('SignalID').sort_index();assert x[['GateDecision','ExecutionStatus','SetupID']].equals(y[['GateDecision','ExecutionStatus','SetupID']])
 rows.append(dict(New=new,Old=old,SignalCount=len(x),TradeCount=len(a),IdentityDiff=0,StatusDiff=0,OutcomeDiff=0))
pd.DataFrame(rows).to_csv(O/'21_reference_run_parity.csv',index=False)
q=s[s.ExecutionStatus.isin(['OPENED','EXECUTION_FAILED'])].groupby('SignalID').ExecutionStatus.nunique();assert q.max()==1
print('OPEN/FAILED universe',len(q),'discrepancies',int(q.gt(1).sum()))
