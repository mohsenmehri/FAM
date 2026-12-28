"""Build lossless run-level ledgers, canonical observed ledger, and raw signal matrix."""
import sys,pathlib as P,json,re,hashlib
import numpy as np,pandas as pd
W,O=map(P.Path,sys.argv[1:3]); O.mkdir(exist_ok=True,parents=True)
N=['S13_R0_CONTROL','S13_B9_REFERENCE','S13_B2_REFERENCE','S13_D8_REFERENCE','S13_CON_B9_EMAGANN','S13_BAL_B2_BOTH','S13_REC_D8_NO_BADSOFT','S11_R0_CONTROL','S11_B9','S11_B2','S11_D8','S11_B2','S11_C2','S11_D6','S11_HB5_REFERENCE','S11_SOFT_REFERENCE']
N=list(dict.fromkeys(N));assert len(N)==15
def fp(n,p):
 a=list((W/n).rglob(p));assert len(a)==1,(n,p,a);return a[0]
def read(n,p,**kw):return pd.read_csv(fp(n,p),**kw)
def ts(x):return pd.to_datetime(x,format='%Y.%m.%d %H:%M:%S',errors='coerce')
def csv(d,n):d.to_csv(O/n,index=False)
def merge_keys(g,r,keys,how='left'):
 assert not r.duplicated(keys).any();m=g.merge(r,on=keys,how=how,validate='1:1',indicator=True);assert len(m)==len(g) and m._merge.eq('both').all();return m.drop(columns='_merge')
g0=read(N[0],'Phase5_SignalGate*');assert len(g0)==7637 and g0.SignalID.is_unique
rawkey=g0[['SignalID','SignalTime','Direction','PivotKeys']];rawkey['Epoch']=ts(rawkey.SignalTime).astype('int64')//10**9
rawidx=g0.set_index('SignalID');matrix=g0.copy();matrix['BaseRun']=N[0]
allout=[];allrx=[];allr36=[];allshots=[];qc=[];metrics=[];rawdiff=[];states=[]
# R33/Gann/R34B coverage for all signals, audited separately per run; raw matrix adds reference snapshots
for n in N:
 g=read(n,'Phase5_SignalGate*');assert len(g)==7637 and g.SignalID.is_unique
 assert g[['SignalID','SignalTime','Direction','PivotKeys']].equals(rawkey[['SignalID','SignalTime','Direction','PivotKeys']]),n
 cc=[x for x in g0 if x in g and ('WouldPass' in x) and not x.startswith('S4_')]
 assert (g[cc]==g0[cc]).all().all(),n
 r33=read(n,'FAM_R33*').rename(columns={'SignalBar':'SignalTime','Side':'Direction'});mapped=merge_keys(rawkey[['SignalID','SignalTime','Direction']],r33,['SignalTime','Direction'])
 r34=read(n,'FAM_R34B*');obs=r34[r34.Event.eq('SIGNAL_OBS')].copy();obs=obs.rename(columns={'EventTime':'Epoch','Side':'Direction'});obs=obs.merge(rawkey[['Epoch','Direction','SignalID']],on=['Epoch','Direction'],how='left',validate='m:1');assert len(obs)==7637*6 and obs.SignalID.notna().all() and not obs.duplicated(['SignalID','TF']).any()
 gan=read(n,'*GannSignal.csv',sep=';',low_memory=False).rename(columns={'Side':'Direction'});assert len(gan)==7637*6 and not gan.duplicated(['SignalTime','Direction','Timeframe']).any();gan=gan.merge(rawkey[['SignalTime','Direction','SignalID']],on=['SignalTime','Direction'],how='left',validate='m:1');assert gan.SignalID.notna().all()
 if n==N[0]:
  matrix=matrix.merge(mapped.drop(columns=['SignalTime','Direction']).rename(columns=lambda x:'R33_'+x if x!='SignalID' else x),on='SignalID',validate='1:1')
  for frame,tf,prefix,drop in [(obs,'TF','R34signal_', ['Epoch','Direction','Event','SetupID','Step','PositionID']),(gan,'Timeframe','Gann6_', ['SignalTime','Direction','RunId','Symbol','SchemaVersion'])]:
   q=frame.drop(columns=[x for x in drop if x in frame]).set_index(['SignalID',tf]).unstack(tf);q.columns=[prefix+str(b)+'_'+str(a) for a,b in q.columns];matrix=matrix.merge(q.reset_index(),on='SignalID',validate='1:1')
 # join run-specific opened and outcome artifacts
 op=g[g.ExecutionStatus.eq('OPENED')][['SignalID','SetupID','SignalTime','Direction','PivotKeys']];l=read(n,'RX_*_Labels.csv');f=read(n,'RX_*_Features.csv');r35=read(n,'FAM_R35D*');legs=read(n,'FAM_R35C_X*');life=read(n,'*LifecycleEvents.csv');rr=read(n,'FAM_R36B*')
 ids=set(op.SetupID);assert all(x.SetupID.is_unique and set(x.SetupID)==ids for x in [op,l,f,r35]);assert set(legs.SetupID)==set(life.SetupID)==ids
 assert set(r34[r34.SetupID.gt(0)].SetupID)==ids
 a=op.merge(l,on='SetupID',validate='1:1').merge(r35,on='SetupID',validate='1:1').merge(legs[legs.Step.eq(1)][['SetupID','SetupD']],on='SetupID',validate='1:1')
 assert (a.SetupID.map(legs.groupby('SetupID').Step.max())==a.MaxStep).all()
 a['Complete']=a.IsCensored.eq(0);a['Win']=a.Complete&a.FinalProfit.gt(0);a['Stop']=a.Complete&a.FinalEvent.eq('STOP');assert set(rr.SetupID)==set(a[a.Stop].SetupID)
 assert np.isfinite(a.FinalProfit).all() and a.SetupD.gt(0).all()
 a['MAE_D']=a.MAEPriceFromFirstFill/a.SetupD;a['MFE_D']=a.MFEPriceFromFirstFill/a.SetupD
 a['Build']=n;a['R0Bypassed']=a.SignalID.isin(g0[g0.GateDecision.eq('BYPASSED')].SignalID)
 a['R34B_rows']=a.SetupID.map(r34[r34.SetupID.gt(0)].groupby('SetupID').size());a['R35C_rows']=a.SetupID.map(legs.groupby('SetupID').size());a['Lifecycle_rows']=a.SetupID.map(life.groupby('SetupID').size())
 rr=rr.merge(op[['SetupID','SignalID']],on='SetupID',validate='1:1');rr['Build']=n;allr36.append(rr)
 shots=[]
 for png in (W/n).rglob('*.png'):
  m=re.search(r'_S(\d+)_(BUY|SELL)_',png.name);assert m,(n,png);sid=int(m.group(1));row=op[op.SetupID.eq(sid)];assert len(row)==1 and row.Direction.iloc[0]==m.group(2)
  shots.append(dict(Build=n,SetupID=sid,SignalID=int(row.SignalID.iloc[0]),Image=str(png.relative_to(W/n)),SHA256=hashlib.sha256(png.read_bytes()).hexdigest()))
 shots=pd.DataFrame(shots);assert set(shots.SetupID)==set(rr.SetupID) and shots.SetupID.is_unique
 allshots.append(shots)
 fx=op[['SignalID','SetupID']].merge(f,on='SetupID',validate='1:1');fx['Build']=n;allrx.append(fx)
 allout.append(a)
 j=json.load(open(W/n/'done.json'))['env'];z=a[a.Complete].sort_values(['CloseTime','SetupID']);p=z.FinalProfit;curve=np.r_[0,p.cumsum()]
 metrics.append(dict(Build=n,Raw=len(g),Opened=len(a),Completed=len(z),EOT=len(a)-len(z),Wins=int(z.Win.sum()),Stops=int(z.Stop.sum()),Net=p.sum(),NetEOT=j['final_balance']-100000,PF=p.clip(lower=0).sum()/-p.clip(upper=0).sum(),S4=int(z.MaxStep.ge(4).sum()),S5=int(z.MaxStep.ge(5).sum()),BalanceDD=max(np.maximum.accumulate(curve)-curve),R36_900=int(rr.MinGross.le(-900).sum()),R36_worst=rr.MinGross.min()))
 qc.append(dict(Build=n,SignalGate=len(g),R33=len(mapped),R34B_Signal_obs=len(obs),Gann=len(gan),Opened=len(op),Features=len(f),Labels=len(l),R35D=len(r35),R35C=len(legs),Lifecycle=len(life),R36=len(rr),PNG=len(shots),Unmatched=0,IdentityDiff=0,CounterfactualDiff=0))
 t=g[['SignalID','GateDecision','RejectReason','ExecutionStatus','SetupID','WouldAllowIfSlotFree']].copy();t['Build']=n;states.append(t)
 print('JOIN',n,len(a),int(a.Stop.sum()),flush=True)
long=pd.concat(allout,ignore_index=True);rx=pd.concat(allrx,ignore_index=True);r36=pd.concat(allr36,ignore_index=True);shots=pd.concat(allshots,ignore_index=True);st=pd.concat(states,ignore_index=True)
# prioritize S13 R0, then named refs and newer candidates; all observed variants retained and conflicts explicit
canonical=long.drop_duplicates('SignalID').copy();canonrx=rx.drop_duplicates('SignalID').copy()
compare=['FinalEvent','IsCensored','MaxStep','FinalProfit'];diff=[]
for sig,k in long.groupby('SignalID',sort=False):
 for c in compare:
  if k[c].nunique(dropna=False)>1:
   for _,r in k.iterrows():diff.append(dict(SignalID=sig,Field=c,Build=r.Build,Value=r[c]))
dis=pd.DataFrame(diff,columns=['SignalID','Field','Build','Value'])
canonical['OutcomeVariant']=canonical.SignalID.isin(dis.SignalID)
canonical['ClassConflict']=canonical.SignalID.isin(dis.loc[dis.Field.ne('FinalProfit'),'SignalID'])
canonical['SourceCount']=canonical.SignalID.map(long.groupby('SignalID').size())
canonical=canonical.sort_values('SignalID')
matrix=matrix.merge(canonrx.drop(columns=['SetupID']).rename(columns=lambda x:'RX_'+x if x!='SignalID' else x),on='SignalID',how='left',validate='1:1')
for n,k in st.groupby('Build',sort=False):
 v=k.drop(columns='Build').rename(columns=lambda x:n+'_'+x if x!='SignalID' else x);matrix=matrix.merge(v,on='SignalID',validate='1:1')
matrix['ObservedOutcome']=matrix.SignalID.isin(canonical.SignalID)
matrix['OutcomeClass']=matrix.SignalID.map(canonical.set_index('SignalID').FinalEvent)
matrix.loc[~matrix.ObservedOutcome,'OutcomeClass']='UNKNOWN'
csv(matrix,'02_unified_7637_signal_matrix.csv');csv(long,'03_run_trade_ledger.csv');csv(canonical,'04_unique_observed_trade_ledger.csv');csv(dis,'05_cross_run_outcome_discrepancies.csv');csv(r36,'06_r36_run_ledger.csv');csv(shots,'07_stop_image_index.csv');csv(pd.DataFrame(qc),'08_join_integrity.csv');csv(pd.DataFrame(metrics),'09_backtest_metrics.csv');csv(st,'10_run_signal_status.csv')
csv(canonrx,'11_unique_entry_snapshots.csv')
csv(canonical[canonical.Stop],'12_unique_stop_ledger.csv')
print('TOTAL',len(matrix),len(long),len(canonical),len(canonical[canonical.Stop]),len(dis),dis.SignalID.nunique(),flush=True)
