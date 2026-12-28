"""Stage14.6 chronological selection + monthly paired circular MBB + CSCV.
All results are retrospective observed subsets; UNKNOWN never assigned realized PnL.
"""
import sys,os
os.environ['OPENBLAS_NUM_THREADS']='2';os.environ['OMP_NUM_THREADS']='2'
from pathlib import Path
import itertools
import numpy as np,pandas as pd
O=Path(sys.argv[1]);x=pd.read_csv(O/'22_causal_feature_panel.csv').set_index('SignalID');y=pd.read_csv(O/'23_observation_contract.csv').set_index('SignalID');M=pd.read_csv(O/'38_candidate_decisions.csv.gz').set_index('SignalID');q=pd.read_csv(O/'39_candidate_full_metrics.csv').set_index('Candidate');reg=pd.read_csv(O/'37_candidate_registry.csv').set_index('Candidate')
assert M.index.equals(x.index) and M.index.equals(y.index)
names=M.columns.to_numpy();mask=M.to_numpy(dtype=bool)
dt=pd.to_datetime(x.SignalTime);close=pd.to_datetime(y.CloseTime,errors='coerce')
comp=y.Complete.eq(True).to_numpy();win=y.Win.eq(True).to_numpy()&comp;stop=y.Stop.eq(True).to_numpy()&comp;s4=y.MaxStep.ge(4).to_numpy()&comp;s5=y.MaxStep.ge(5).to_numpy()&comp
# Only actual completed observations have outcome contribution. Zero is a bookkeeping no-contribution, NOT a fabricated outcome.
profits=np.where(comp,y.FinalProfit.to_numpy(float),0.);assert np.isfinite(profits).all()
v=np.stack([profits,win,stop,s4,s5,comp,comp&y.R36_min.le(-900).to_numpy(),comp&y.R36_min.le(-10000).to_numpy()],axis=1).astype(float)
def sums(tm):return mask[tm].T@v[tm]
def idx(n):return int(np.where(names==n)[0][0])
# monthly paired time series, signal-calendar month; whole observed outcome credited to signal month, no execution simulation
period=pd.period_range(dt.min().to_period('M'),dt.max().to_period('M'),freq='M');month=dt.dt.to_period('M')
series=np.stack([sums(month.eq(m).to_numpy()) for m in period]);np.savez_compressed(O/'41_monthly_components.npz',data=series,candidates=names.astype(str),months=np.array(period.astype(str)),columns=np.array(['Net','Wins','Stops','Step4','Step5','Completed','R36_900','R36_10k']))
# Family selectors use three fixed objective weights. Inner chronological folds choose policy; outer chooses from purged past only.
# score = net + reward wins - penalties on stop, S4, S5; arbitrary research ranking units, not financial expectation.
families={'CONSERVATIVE':(np.where((q.reindex(names).Family.eq('CONSERVATIVE')|pd.Series(names,index=names).eq('CON')).to_numpy())[0],'CON',.70),
'BALANCED':(np.where((q.reindex(names).Family.eq('BALANCED')|pd.Series(names,index=names).eq('BAL')).to_numpy())[0],'BAL',.75),
'HIGH_RECOVERY':(np.where((q.reindex(names).Family.eq('HIGH_RECOVERY')|pd.Series(names,index=names).isin(['REC','D6','D8'])).to_numpy())[0],'REC',.85),
'LADDER':(np.where(np.array(['DMIN' in n or 'H4VOL' in n or n=='BAL' for n in names]))[0],'BAL',.45)}
policies={'CONSERVATIVE':[(1,120,4,10),(1,200,3,8),(2,100,5,12)],'BALANCED':[(3,100,3,8),(2,150,5,12),(4,75,3,6)],'HIGH_RECOVERY':[(6,100,2,5),(8,75,2,5),(4,150,3,8)],'LADDER':[(1,100,15,40),(1,100,25,60),(2,100,10,25)]}
def score(z,w):return z[:,0]+w[0]*z[:,1]-w[1]*z[:,2]-w[2]*z[:,3]-w[3]*z[:,4]
train_cache={}
for year in range(2016,2027):
 cut=pd.Timestamp(f'{year}-01-01')-pd.Timedelta(days=14)
 # Only completed labels whose close is before 14-day cut. Other labels remain unobserved in the selector.
 tm=(dt.lt(cut)&close.lt(cut)).to_numpy()&comp;train_cache[year]=sums(tm)
def select(fam,year,policy):
 cand,base,minratio=families[fam];z=train_cache[year];b=idx(base)
 eligible=cand[(z[cand,1]>=minratio*z[b,1])&(z[cand,5]>=40)]
 if len(eligible)==0:return b
 w=policies[fam][policy];sc=score(z,w);return int(eligible[np.argmax(sc[eligible])])
rows=[];inner=[];yearly=[]
for year in range(2018,2027):
 # inner validation outcome labels must close before outer purge cut (otherwise excluded).
 outer_cut=pd.Timestamp(f'{year}-01-01')-pd.Timedelta(days=14)
 for fam,(cand,base,minratio) in families.items():
  # Fixed family evaluation weights (first policy), not own changing objective; policy chosen using earlier inner folds.
  ev=policies[fam][0];ps=[]
  for i in range(3):
   total=0.
   for iy in range(2016,year):
    chosen=select(fam,iy,i)
    tm=(dt.dt.year.eq(iy)&close.lt(outer_cut)).to_numpy()&comp
    zz=sums(tm)
    val=float(score(zz,ev)[chosen]-score(zz,ev)[idx(base)]);total+=val
    inner.append(dict(OuterYear=year,Family=fam,Policy=i,InnerYear=iy,Selected=names[chosen],DeltaScore=val,ResolvedN=int(tm.sum())))
   ps.append(total)
  i=int(np.argmax(ps));c=select(fam,year,i);tm=dt.dt.year.eq(year).to_numpy();zz=sums(tm)
  tr=train_cache[year];row=dict(OuterYear=year,Family=fam,Policy=i,Selected=names[c],Baseline=base,InnerDeltaScore=ps[i],TrainWins=int(tr[c,1]),TrainStops=int(tr[c,2]),TestRaw=int(tm.sum()),TestAccepted=int((mask[:,c]&tm).sum()),TestUnknown=int((mask[:,c]&tm&y.OutcomeState.eq('UNKNOWN').to_numpy()).sum()))
  for j,k in enumerate(['Net','Wins','Stops','Step4','Step5','Completed','R36_900','R36_10k']):row[k]=zz[c,j];row['Base_'+k]=zz[idx(base),j]
  rows.append(row)
 for n in ['R0','CON','BAL','REC','D6','D8','SOFT']:
  c=idx(n);zz=sums(dt.dt.year.eq(year).to_numpy());yearly.append(dict(Year=year,Candidate=n,Net=zz[c,0],Wins=zz[c,1],Stops=zz[c,2],Step4=zz[c,3],Step5=zz[c,4],Completed=zz[c,5]))
wf=pd.DataFrame(rows);wf.to_csv(O/'42_nested_walk_forward.csv',index=False);pd.DataFrame(inner).to_csv(O/'43_inner_selection.csv',index=False);pd.DataFrame(yearly).to_csv(O/'44_reference_yearly.csv',index=False)
ag=wf.groupby('Family')[['Net','Wins','Stops','Step4','Step5','Completed','R36_900','R36_10k','Base_Net','Base_Wins','Base_Stops','Base_Step4','Base_Step5','Base_Completed','Base_R36_900','Base_R36_10k','TestUnknown']].sum();ag['Step4Rate']=ag.Step4/ag.Completed;ag['Step5Rate']=ag.Step5/ag.Completed;ag['BaseStep4Rate']=ag.Base_Step4/ag.Base_Completed;ag['BaseStep5Rate']=ag.Base_Step5/ag.Base_Completed;ag['PositiveYears']=wf.groupby('Family').Net.apply(lambda z:z.gt(0).sum());ag['BeatBaseYears']=wf.assign(beat=wf.Net> wf.Base_Net).groupby('Family').beat.sum();ag.to_csv(O/'45_walk_forward_summary.csv')
# Paired monthly circular MBB, identical draws across candidates and reference, testing all distinct rules.
def bh(p):
 p=np.array(p);o=np.argsort(p);z=np.empty(len(p));z[o]=np.minimum.accumulate((p[o]*len(p)/np.arange(1,len(p)+1))[::-1])[::-1].clip(0,1);return z
B=5000;T=len(period);rng=np.random.default_rng(20261228);stats=[]
for L in [3,6,12]:
 starts=rng.integers(0,T,(B,int(np.ceil(T/L))));draw=(starts[:,:,None]+np.arange(L))%T;draw=draw.reshape(B,-1)[:,:T]
 w=np.zeros((B,T),dtype=np.float32)
 for i,o in enumerate(draw):w[i]=np.bincount(o,minlength=T)
 bp=w@series[:,:,0];bs=w@series[:,:,2];point=series.sum(axis=0)
 for ref in ['R0','CON','BAL','REC']:
  k=idx(ref);delta=bp-bp[:,[k]];pdiff=point[:,0]-point[k,0];center=delta-pdiff;sd=center.std(axis=0,ddof=1);usable=sd>1e-9
  Z=np.full_like(center,-np.inf);Z[:,usable]=center[:,usable]/sd[usable]
  maxT=Z.max(axis=1);obs=np.divide(pdiff,sd,out=np.zeros_like(pdiff),where=usable)
  p1=(1+(center>=pdiff[None,:]).sum(axis=0))/(B+1);p1[~usable]=1
  pmax=(1+(maxT[:,None]>=obs[None,:]).sum(axis=0))/(B+1);pmax[~usable]=1
  qq=bh(p1);ci=np.quantile(delta,[.025,.975],axis=0);ds=bs-bs[:,[k]];cstop=np.quantile(ds,[.025,.975],axis=0)
  for j,n in enumerate(names):
   stats.append(dict(Candidate=n,Reference=ref,BlockMonths=L,B=B,DeltaNet=pdiff[j],CI_low=ci[0,j],CI_high=ci[1,j],p_one_sided=p1[j],BH_q=qq[j],MaxT_FWER=pmax[j],DeltaStops=point[j,2]-point[k,2],StopCI_low=cstop[0,j],StopCI_high=cstop[1,j],ProbFewerStops=float((ds[:,j]<0).mean())))
 print('bootstrap',L,'done',flush=True)
pboot=pd.DataFrame(stats);pboot.to_csv(O/'46_paired_monthly_bootstrap.csv',index=False)
# CSCV PBO: 12 chronological month groups, select winner on six, rank on other six. Two objectives. Non-chronological descriptive check only.
grp=np.array_split(np.arange(T),12);allg=set(range(12));prows=[]
for ids in itertools.combinations(range(12),6):
 train=np.concatenate([grp[i] for i in ids]);test=np.concatenate([grp[i] for i in sorted(allg-set(ids))])
 for obj in ['MonthlyNetSharpe','PenalizedNet']:
  def objscore(ix):
   z=series[ix];net=z[:,:,0]
   if obj=='MonthlyNetSharpe':return np.divide(net.mean(axis=0),net.std(axis=0,ddof=1),out=np.zeros(net.shape[1]),where=net.std(axis=0,ddof=1)>0)
   return score(z.sum(axis=0),(3,100,3,8))
  tr=objscore(train);te=objscore(test);j=int(np.argmax(tr));rank=(np.sum(te<te[j])+.5*np.sum(te==te[j]))/len(te);prows.append(dict(Objective=obj,TrainBlocks='|'.join(map(str,ids)),Selected=names[j],TestPercentile=rank,BelowMedian=rank<.5))
cscv=pd.DataFrame(prows);cscv.to_csv(O/'47_cscv_pbo.csv',index=False)
cs=cscv.groupby('Objective').BelowMedian.agg(['count','mean']).rename(columns={'mean':'PBO'});cs.to_csv(O/'48_pbo_summary.csv')
print(ag.round(3).to_string());print(cs.to_string())
