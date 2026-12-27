"""Stage 9 retrospective research; no candidate rule search or MT5 execution.
Run from parent of unpacked/ and stage9/ or pass --raw and --out."""
import argparse, hashlib, itertools, math
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu
p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,default=Path('unpacked'));p.add_argument('--out',type=Path,default=Path('stage9/results'));args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
R='S7_R0_CONTROL';S='S7_HB5_T01_SOFT';H='S7_HB5'
order=[R,'S7_R1_REFERENCE','S7_HC1','S7_HC4','S7_HB1',H,'S7_HHR2','S7_HB4_STEAM','S7_HC6_STEAM','S7_HB1_NO_DBPS',S]
# Canonical union prioritizes R0 then soft then other existing runs; not a tradable strategy.
priority=[R,S]+[b for b in order if b not in [R,S]]
def save(x,n):pd.DataFrame(x).to_csv(args.out/(n+'.csv'),index=False,float_format='%.8g')
def file(b,pat):
 f,=list((args.raw/b).rglob(pat));return f
def read(b,pat,cols=None):return pd.read_csv(file(b,pat),usecols=cols,encoding='utf-8-sig')
def time(x):return pd.to_datetime(x,format='%Y.%m.%d %H:%M:%S',errors='coerce')
g={};a={};shadow=[];ident=['SignalID','SignalTime','Direction','PivotKeys']
for b in order:
 s=read(b,'Phase5_SignalGate_*.csv').set_index('SignalID',drop=False);assert s.index.is_unique and len(s)==7637
 if b==R: ref=s
 else: assert s[ident].equals(ref[ident])
 g[b]=s
 l=read(b,'RX_*_Labels.csv');d=read(b,'FAM_R35D_*.csv');c=read(b,'FAM_R35C_*.csv');f=read(b,'RX_*_Features.csv',['SetupID','ATRDistance'])
 z=s.loc[s.ExecutionStatus=='OPENED',['SignalID','SignalTime','Direction','SetupID']].reset_index(drop=True).merge(l,on='SetupID',validate='1:1').merge(d,on='SetupID',validate='1:1').merge(c[c.Step==1][['SetupID','SetupD']],on='SetupID',validate='1:1').merge(f,on='SetupID',validate='1:1')
 assert len(z)==len(l)==len(d) and (z.SetupD>0).all()
 assert (z.MaxStep==z.SetupID.map(c.groupby('SetupID').Step.max())).all()
 z['Complete']=z.FinalEvent.isin(['TP','STOP','EMA']);assert ((z.IsCensored==0)==z.Complete).all()
 z['Win']=z.Complete&(z.FinalProfit>0);z['Stop']=z.Complete&(z.FinalEvent=='STOP')
 z['S4']=z.Complete&(z.MaxStep>=4);z['S5']=z.Complete&(z.MaxStep>=5)
 z['MAED']=z.MAEPriceFromFirstFill/z.SetupD;z['MFED']=z.MFEPriceFromFirstFill/z.SetupD
 z['Year']=time(z.SignalTime).dt.year;z['Month']=time(z.SignalTime).dt.to_period('M').astype(str);z['Build']=b
 z=z.set_index('SignalID',drop=False);a[b]=z
 sh=read(b,'FAM_R36B_FIX2_*.csv').merge(z[['SignalID','SetupID','SignalTime','FinalProfit','MaxStep','SetupD','Build']].reset_index(drop=True),on='SetupID',validate='1:1')
 assert set(sh.SignalID)==set(z[z.Stop].SignalID)
 sh['MinutesObserved']=(sh.EndMsc-sh.StartMsc)/60000
 sh['MinGrossLoss']=(-sh.MinGross).clip(lower=0);shadow.append(sh)
 print(b,len(z),z.Win.sum(),z.Stop.sum(),flush=True)
sh=pd.concat(shadow,ignore_index=True)
# Only measured labels, missing means unknown, no replacement with zero except policy cash-flow on no execution.
def metric(z):
 v=z[z.Complete];n=len(v);gp=v.FinalProfit.clip(lower=0).sum();gl=-v.FinalProfit.clip(upper=0).sum()
 return dict(Opened=len(z),Completed=n,EOT=len(z)-n,ProfitWins=int(v.Win.sum()),Stops=int(v.Stop.sum()),StopPct=100*v.Stop.mean() if n else np.nan,S4=int(v.S4.sum()),S4Pct=100*v.S4.mean() if n else np.nan,S5=int(v.S5.sum()),S5Pct=100*v.S5.mean() if n else np.nan,SGiven4Pct=100*v.S5.sum()/v.S4.sum() if v.S4.sum() else np.nan,StopGiven4Pct=100*(v.S4&v.Stop).sum()/v.S4.sum() if v.S4.sum() else np.nan,RealizedNet=v.FinalProfit.sum(),PF=gp/gl if gl>0 else np.nan,MAED_median=v.MAED.median(),MAED_p95=v.MAED.quantile(.95),MFED_median=v.MFED.median(),MAE6D=int((v.MAED>=6).sum()),MAE11D=int((v.MAED>=11).sum()),MAE6DPct=100*(v.MAED>=6).mean() if n else np.nan,MAE11DPct=100*(v.MAED>=11).mean() if n else np.nan,MinMLObserved=z.MinAccountMarginLevelPct.min())
def select(z,ids):return z.loc[z.index.intersection(ids)]
r=a[R];s=a[S];h=a[H];rwin=set(r[r.Win].index);swin=set(s[s.Win].index)
coh={};def_empty=set()
coh['R0_shared_wins']=select(r,rwin&swin)
coh['R0_lost_wins']=select(r,rwin-swin)
coh['SOFT_nonR0_wins']=select(s,swin-rwin)
coh['SOFT_shared_open']=select(s,r.index)
coh['SOFT_open_not_R0']=s.loc[~s.index.isin(r.index)]
coh['R0_open_not_SOFT']=r.loc[~r.index.isin(s.index)]
coh['SOFT_new_vs_HB5']=s.loc[~s.index.isin(h.index)]
coh['HB5_lost_vs_SOFT']=h.loc[~h.index.isin(s.index)]
basepass=ref.S7_WouldPass_R0.eq(1)
band=(ref.RSI_M5_Slope5> -1.3185)&(ref.RSI_M5_Slope5<=-.8)
coh['SOFT_relaxed_band']=select(s,ref.index[band])
coh['SOFT_original_band']=select(s,ref.index[basepass])
coh['SOFT_outside_both']=s.loc[~s.index.isin(ref.index[band|basepass])]
coh['SOFT_Freed_R0']=select(s,ref.index[ref.GateDecision.eq('BYPASSED')])
save([{'Cohort':k,**metric(v)} for k,v in coh.items()],'01_cohort_summary')
# Every R0 winner missing from Soft, distinguish altered outcome from filtering, concurrency, etc.
lost=coh['R0_lost_wins'].copy();lost['SoftGate']=g[S].GateDecision;lost['SoftExec']=g[S].ExecutionStatus;lost['SoftReason']=g[S].RejectReason;lost['SoftProfit']=s.FinalProfit;lost['SoftFinalEvent']=s.FinalEvent
save(lost[['SignalID','SignalTime','Direction','SetupID','FinalEvent','FinalProfit','MaxStep','SoftGate','SoftExec','SoftReason','SoftProfit','SoftFinalEvent']],'02_lost_r0_wins_ledger')
save([{'Gate':k[0],'Exec':k[1],'Reason':k[2],**metric(v)} for k,v in lost.groupby(['SoftGate','SoftExec','SoftReason'],dropna=False)],'03_lost_r0_reason_summary')
new=coh['SOFT_open_not_R0'].copy();new['R0Gate']=ref.GateDecision;new['R0Exec']=ref.ExecutionStatus;new['R0Reason']=ref.RejectReason;new['HB5Gate']=g[H].GateDecision;new['HB5Exec']=g[H].ExecutionStatus
save(new[['SignalID','SignalTime','Direction','SetupID','FinalEvent','Complete','Win','Stop','FinalProfit','MaxStep','MAED','R0Gate','R0Exec','R0Reason','HB5Gate','HB5Exec']],'04_new_soft_open_ledger')
save([{'R0Gate':k[0],'R0Exec':k[1],'R0Reason':k[2],**metric(v)} for k,v in new.groupby(['R0Gate','R0Exec','R0Reason'],dropna=False)],'05_new_soft_reason_summary')
# Actual measured recoveries across all builds. Non-executed outcomes retained as missing.
canonical=pd.concat([a[b] for b in priority]).drop_duplicates('SignalID')
stack=pd.concat([a[b] for b in order],ignore_index=True)
agg=stack.groupby('SignalID').agg(Runs=('Build','size'),Outcomes=('FinalEvent','nunique'),MinNet=('FinalProfit','min'),MaxNet=('FinalProfit','max'),MinStep=('MaxStep','min'),MaxStep=('MaxStep','max'),WinAny=('Win','any'),StopAny=('Stop','any'))
agg['NetRange']=agg.MaxNet-agg.MinNet
save(agg.reset_index(),'06_cross_run_observed_outcome_variation')
union=canonical[['SignalID','SignalTime','Direction','Build','FinalEvent','FinalProfit','MaxStep','SetupD','MAED','MFED','Complete','Win','Stop']].reset_index(drop=True).join(agg,on='SignalID',rsuffix='_all')
save(union,'07_unique_observed_ledger')
# Matched known recoveries from other real policies, every candidate keeps actual recorded run.
rec=[]
for b in order:
 for key,ids in [('R0_lost_by_soft',rwin-swin),('Not_R0_open',set(ref.index)-set(r.index)),('Soft_rejected_or_bypassed',set(ref.index)-set(s.index))]:
  z=select(a[b],ids)
  rec.append({'Build':b,'Cohort':key,**metric(z)})
save(rec,'08_observed_recovery_opportunity')
# All stop instances + one canonical stop per signal, chosen in priority order.
st=stack[stack.Stop].copy()
st['R0Gate']=st.SignalID.map(ref.GateDecision);st['HB5Gate']=st.SignalID.map(g[H].GateDecision);st['SoftGate']=st.SignalID.map(g[S].GateDecision)
st['BandRelaxed']=st.SignalID.isin(ref.index[band]);st['R0Opened']=st.SignalID.isin(r.index)
st['R0Bypassed']=st.R0Gate.eq('BYPASSED')
sh=sh.merge(st[['Build','SignalID','R0Gate','HB5Gate','SoftGate','BandRelaxed','R0Opened','R0Bypassed']],on=['Build','SignalID'],validate='1:1')
# R36 model gross tick path. Cannot infer full-account survival.
sh['PostStopProgressed']=sh.FinalStep>sh.InitialStep
sh['TargetHit']=sh.Status.eq('MODEL_TARGET_HIT')
sh['GrossLossGE900']=sh.MinGrossLoss>=900
sh['GrossLossGE3000']=sh.MinGrossLoss>=3000
sh['GrossLossGE10000']=sh.MinGrossLoss>=10000
save(sh[['Build','SignalID','SignalTime','Side','SetupID','R0Gate','SoftGate','BandRelaxed','R0Bypassed','FinalProfit','MaxStep','InitialStep','FinalStep','Status','Samples','MinGross','MinGrossMsc','LastGross','TargetHitMsc','MinutesObserved','PostStopProgressed','TargetHit','BalanceAtCapture','EquityAtCapture','MarginAtCapture']],'09_actual_stops_and_r36_paths')
uniq=sh.sort_values('Build',key=lambda q:q.map({b:i for i,b in enumerate(priority)})).drop_duplicates('SignalID')
def shadow_metric(z):
 return dict(StopInstances=len(z),Initial3=int((z.InitialStep==3).sum()),Initial4=int((z.InitialStep==4).sum()),Initial5=int((z.InitialStep==5).sum()),Progressed=int(z.PostStopProgressed.sum()),Final5=int((z.FinalStep==5).sum()),TargetHit=int(z.TargetHit.sum()),EOT=int(z.Status.eq('EOT_CENSORED').sum()),OtherStatus=int((~z.Status.isin(['MODEL_TARGET_HIT','EOT_CENSORED'])).sum()),GE900=int(z.GrossLossGE900.sum()),GE3000=int(z.GrossLossGE3000.sum()),GE10000=int(z.GrossLossGE10000.sum()),WorstGrossLoss=z.MinGrossLoss.max(),MedianGrossLoss=z.MinGrossLoss.median(),MedianObservedHours=z.MinutesObserved.median()/60)
save([{'Build':b,**shadow_metric(v)} for b,v in sh.groupby('Build')]+[{'Build':'UNIQUE_STOP_SIGNALS',**shadow_metric(uniq)}],'10_r36_risk_summary')
save([{'Cohort':k,**shadow_metric(v)} for k,v in [('SOFT_relaxed',sh[(sh.Build==S)&sh.BandRelaxed]),('SOFT_original',sh[(sh.Build==S)&~sh.BandRelaxed]),('R0_unique',uniq[uniq.SignalID.isin(r[r.Stop].index)]),('Not_R0_stop',uniq[~uniq.SignalID.isin(r[r.Stop].index)])]],'11_r36_risk_cohorts')
# Historical characteristics using only pre-entry data with availability flags, no cutoff optimization.
X=pd.DataFrame(index=ref.index)
for col,flag in [
 ('RSI_M5_Slope5',None),('S4_M15_ADX_AgainstOnly','S4_M15_Valid'),('S4_M15_DIAligned','S4_M15_Valid'),('S4_M30_ADXSlope5','S4_M30_Valid'),('S4_PreEntry_D_bps','S4_DBps_Valid'),('S7_EMAs_Ag24','S7_EMAs_Valid'),('S7_HTF_PriceAgEMA200','S7_HTF_E200_Valid'),('S7_H4_ADX_AgainstOnly','S7_H4_Valid'),('S7_Gann_HTF4_Aligned','S7_Gann_HTF4_Valid'),('DI_AgainstCount','DI_Valid'),('ATR_M1',None),('SpreadPoints',None),('ReferencePrice',None)]:
 X[col]=ref[col].where(ref[flag].eq(1)) if flag else ref[col]
raw=read(R,'FAM_R34B_*.csv');raw=raw[raw.Event.eq('SIGNAL_OBS')].copy()
assert len(raw)==6*len(ref);raw['SignalID']=np.repeat(ref.index,6)
assert np.array_equal(raw.EventTime.values[::6],time(ref.SignalTime).astype('int64').values//10**9)
assert np.array_equal(raw.Side.values[::6],ref.Direction)
dur={'PERIOD_CURRENT':60,'PERIOD_M5':300,'PERIOD_M15':900,'PERIOD_M30':1800,'PERIOD_H1':3600,'PERIOD_H4':14400}
tfshort={'PERIOD_CURRENT':'M1',**{k:k[7:] for k in dur if k!='PERIOD_CURRENT'}}
for tf,z in raw.groupby('TF'):
 z=z.set_index('SignalID').reindex(ref.index);duration=dur[tf];valid=z.TimeOK.eq(True)&z.CoreReadOK.eq(True)&(z.ClosedBar+duration-1<=time(ref.FeatureAsOfTime).astype('int64')//10**9)&z.ClosedBar.gt(0)
 sign=np.where(ref.Direction.eq('BUY'),1,-1);di=(z.DIPlus-z.DIMinus)*sign
 for name,val in [('ADX',z.ADX),('AgainstDI',-di),('ADXAgainst',z.ADX.where(di<0,0)),('ATRbps',1e4*z.ATR/ref.ReferencePrice),('SignedRSI',(z.RSI-50)*sign),('AgainstEMA200_ATR',(z.EMA200-ref.ReferencePrice)*sign/z.ATR),('AgainstEMA20_ATR',(z.EMA20-ref.ReferencePrice)*sign/z.ATR)]:
  X[tfshort[tf]+'_'+name]=pd.to_numeric(val,errors='coerce').where(valid).where(lambda q:q.abs()<1e100).replace([np.inf,-np.inf],np.nan)
# Geometry strictly from logged pivot keys, available on all raw signals.
pv=ref.PivotKeys.str.extract(r'P1=([^|]+)\|([^|;]+)\|([^;]+);P2=([^|]+)\|([^|;]+)\|([^;]+);P3=([^|]+)\|([^|;]+)\|([^;]+)')
for j in [1,2,4,5,7,8]:pv[j]=pd.to_numeric(pv[j],errors='coerce')
for j in [0,3,6]:pv[j]=pd.to_datetime(pv[j],format='%Y.%m.%d %H:%M',errors='coerce')
assert pv.notna().all().all()
X['PivotSpanMin']=(pv[6]-pv[0]).dt.total_seconds()/60
X['PivotLastGapMin']=(pv[6]-pv[3]).dt.total_seconds()/60
X['PivotPriceChangeATR']=(pv[7]-pv[1]).abs()/ref.ATR_M1.where(ref.ATR_M1>0)
X['PivotRSIChangeAbs']=(pv[8]-pv[2]).abs()
# A priori existing rule masks and min-price guard only; no new filters or selected thresholds.
conditions={
 'T01_base':basepass,'T01_relaxed_band':band,
 'M15_ADX_Ag_LE30':ref.S4_M15_Valid.eq(1)&ref.S4_M15_ADX_AgainstOnly.le(30),
 'M30_Slope_LE0p5':ref.S4_M30_Valid.eq(1)&ref.S4_M30_ADXSlope5.le(.5),
 'D_bps_LE22':ref.S4_DBps_Valid.eq(1)&ref.S4_PreEntry_D_bps.le(22),
 'D_bps_LE26':ref.S4_DBps_Valid.eq(1)&ref.S4_PreEntry_D_bps.le(26),
 'EMA24_Against_LE20':ref.S7_EMAs_Valid.eq(1)&ref.S7_EMAs_Ag24.le(20),
 'M15_DI_Aligned':ref.S4_M15_Valid.eq(1)&ref.S4_M15_DIAligned.ge(0),
}
for col in ref.columns:
 if col.startswith('S7_WouldPass_'):conditions[col]=ref[col].eq(1)
save([{'Cohort':name,'Condition':k,'Status':'Observed membership; no execution inference',**metric(select(z,ref.index[mask]))} for name,z in {'R0':r,'SOFT':s,'SOFT_relaxed_band':coh['SOFT_relaxed_band'],'R0_lost_by_soft':lost,'SOFT_open_not_R0':new}.items() for k,mask in conditions.items()],'12_existing_rule_membership')
# rank exploratory effect sizes by cohorts; separately older and newer, not untouched holdout.
def bh(ps):
 ps=np.asarray(ps,float);i=np.argsort(ps);q=np.minimum.accumulate((ps[i]*len(ps)/np.arange(1,len(ps)+1))[::-1])[::-1];o=np.empty(len(ps));o[i]=q.clip(0,1);return o
tests=[]
for name,z in [('R0',r),('SOFT',s),('SOFT_relaxed_band',coh['SOFT_relaxed_band']),('SOFT_original_band',coh['SOFT_original_band'])]:
 v=z[z.Complete];pos=v[v.Win];neg=v[v.Stop]
 for col in X:
  def stats(s0,s1):
   xx=X.loc[s0.index,col].dropna().astype(float);yy=X.loc[s1.index,col].dropna().astype(float)
   if len(xx)<3 or len(yy)<10:return (len(xx),len(yy),np.nan,np.nan,np.nan,np.nan)
   t=mannwhitneyu(xx,yy,alternative='two-sided');return (len(xx),len(yy),xx.median(),yy.median(),t.statistic/(len(xx)*len(yy)),t.pvalue)
  n,m,ms,mw,auc,pv=stats(neg,pos)
  early=stats(neg[neg.Year<=2020],pos[pos.Year<=2020]);late=stats(neg[neg.Year>=2021],pos[pos.Year>=2021])
  tests.append(dict(Cohort=name,Feature=col,N_stop=n,N_win=m,Median_stop=ms,Median_win=mw,AUC_stop=auc,Nominal_p=pv,Early_stops=early[0],Early_auc=early[4],Late_stops=late[0],Late_auc=late[4]))
T=pd.DataFrame(tests);ok=T.Nominal_p.notna();T.loc[ok,'BH_q_all_cohorts_features']=bh(T.loc[ok,'Nominal_p']);save(T,'13_preentry_stop_vs_win_associations')
# Stratified control matching for novel soft cohort: match year and direction, nearest time, no replacement within each stop, reuse allowed across stops.
pairs=[]
z=coh['SOFT_relaxed_band'];ns=z[z.Stop];ws=z[z.Win]
for sid,rr in ns.iterrows():
 pool=ws[(ws.Year==rr.Year)&(ws.Direction==rr.Direction)].copy()
 pool['DistHours']=(time(pool.SignalTime)-time(pd.Series([rr.SignalTime],index=[sid])).iloc[0]).abs().dt.total_seconds()/3600
 for wi,ww in pool.sort_values(['DistHours','SignalTime']).head(5).iterrows():
  pairs.append({'StopID':sid,'WinID':wi,'Year':rr.Year,'Direction':rr.Direction,'DistHours':ww.DistHours})
P=pd.DataFrame(pairs);save(P,'14_relaxed_stop_matched_controls')
if len(P):
 comp=[]
 for col in X:
  for sid,pool in P.groupby('StopID'):
   xx=X.loc[sid,col];yy=X.loc[pool.WinID,col].dropna()
   if pd.notna(xx) and len(yy):comp.append({'Feature':col,'StopID':sid,'StopValue':xx,'WinMedian':yy.median(),'Delta':xx-yy.median()})
 Q=pd.DataFrame(comp);save(Q,'15_matched_feature_differences')
# Annual paired comparison, all known history. Full execution policy cash flow includes zero on absent signal;
# zero here is only realized cash contribution, never an imputed trade outcome.
all_year=sorted(time(ref.SignalTime).dt.year.unique())
annual=[]
for b in order:
 for year in all_year:
  annual.append({'Build':b,'Year':year,**metric(a[b][a[b].Year==year])})
for k,v in [('SOFT_relaxed_band',coh['SOFT_relaxed_band']),('SOFT_original_band',coh['SOFT_original_band'])]:
 for year in all_year:annual.append({'Build':k,'Year':year,**metric(v[v.Year==year])})
save(annual,'16_annual_metrics')
# circular moving block resampling monthly paired differences. Fixed blocks, descriptive intervals,
# NOT independent OOS or a significance claim after past selection.
months=pd.period_range(time(ref.SignalTime).min(),time(ref.SignalTime).max(),freq='M').astype(str)
mon=[];boot=[];rng=np.random.default_rng(9027)
for b in order:
 v=a[b][a[b].Complete];gr=v.groupby('Month').agg(Net=('FinalProfit','sum'),Wins=('Win','sum'),Stops=('Stop','sum'),S4=('S4','sum'),S5=('S5','sum')).reindex(months,fill_value=0)
 rr=r[r.Complete].groupby('Month').agg(Net=('FinalProfit','sum'),Wins=('Win','sum'),Stops=('Stop','sum'),S4=('S4','sum'),S5=('S5','sum')).reindex(months,fill_value=0)
 diff=gr-rr
 for mo,row in diff.iterrows():mon.append({'Build':b,'Month':mo,**row.to_dict()})
 for L in [3,6,12]:
  n=len(diff);starts=rng.integers(n,size=(5000,math.ceil(n/L)));idx=((starts[:,:,None]+np.arange(L))%n).reshape(5000,-1)[:,:n]
  draws=diff.values[idx].sum(axis=1)
  for j,name in enumerate(diff.columns):
   boot.append({'Build':b,'BlockMonths':L,'Metric':name,'ObservedDelta':diff[name].sum(),'Lo95':np.quantile(draws[:,j],.025),'Hi95':np.quantile(draws[:,j],.975),'FractionPositive':(draws[:,j]>0).mean(),'FractionNegative':(draws[:,j]<0).mean()})
save(mon,'17_monthly_paired_policy_deltas');save(boot,'18_historical_block_resampling')
# Per-run actual risk characterization incl observed pre-stop excursions and post-stop modeled continuation.
save([{'Build':b,**metric(a[b])} for b in order],'19_ladder_and_pre_stop_risk')
# input archive member hashes computed in Stage8.1; exact files used tracked here.
manifest=[]
for b in order:
 for pat in ['Phase5_SignalGate_*.csv','RX_*_Labels.csv','RX_*_Features.csv','FAM_R35D_*.csv','FAM_R35C_*.csv','FAM_R36B_FIX2_*.csv']+(['FAM_R34B_*.csv'] if b==R else []):
  p=file(b,pat);manifest.append({'Build':b,'Name':p.name,'Bytes':p.stat().st_size,'SHA256':hashlib.sha256(p.read_bytes()).hexdigest()})
save(manifest,'20_input_manifest')
print('DONE',len(union),'unique executed',len(uniq),'unique stopped',len(sh),'stop run instances')
# Further descriptive cohorts of existing conditions, with unknowns explicitly separated.
fail=r.loc[~r.index.isin(s.index)].copy()
fail['SoftGate']=g[S].GateDecision;fail['SoftReason']=g[S].RejectReason
save([{'Gate':k[0],'Reason':k[1],**metric(v)} for k,v in fail.groupby(['SoftGate','SoftReason'],dropna=False)],'21_all_R0_removed_by_soft')
rel=coh['SOFT_relaxed_band'].copy()
rel['EMAGroup']=np.select([rel.index.isin(ref.index[conditions['EMA24_Against_LE20']]),rel.index.isin(ref.index[ref.S7_EMAs_Valid.eq(1)])],['EXISTING_LE20','EXISTING_GT20'],default='NOT_VALID')
tem=[]
for k,z in rel.groupby('EMAGroup'):
 for period,t in [('ALL',z),('2014_2020',z[z.Year<=2020]),('2021_2026',z[z.Year>=2021])]+[(str(y),z[z.Year==y]) for y in all_year]:
  tem.append({'ExistingEMACohort':k,'Period':period,**metric(t),**{('R36_'+key):val for key,val in shadow_metric(sh[(sh.Build==S)&sh.SignalID.isin(t.index)]).items()}})
save(tem,'22_relaxed_EMA_existing_strata')
# Actual stop instances deduplication by full raw identity previously asserted; preserve all runs in separate file.
u=uniq[['Build','SignalID','SignalTime','InitialStep','FinalStep','MinGross','Status','MinutesObserved','R0Bypassed','BandRelaxed']].copy().set_index('SignalID',drop=False)
u=u.join(X);u['StopsAcrossRuns']=u.SignalID.map(st.groupby('SignalID').size());u['RunsOpened']=u.SignalID.map(agg.Runs)
save(u,'23_unique_stop_preentry_profiles')
# Absolute outcome deltas vs R0 for common paths and separate contribution of entries/exits.
rows=[]
for b,z in a.items():
 both=z.index.intersection(r.index);z0=select(r,both);z1=select(z,both);old=select(r,r.index.difference(z.index));new=select(z,z.index.difference(r.index))
 common_delta=(z1[z1.Complete].FinalProfit.sum()-z0[z0.Complete].FinalProfit.sum())
 net_new=new[new.Complete].FinalProfit.sum();net_old=old[old.Complete].FinalProfit.sum()
 rows.append({'Build':b,'OverlapOpened':len(both),'NewOpened':len(new),'NewWins':int(new.Win.sum()),'NewStops':int(new.Stop.sum()),'NewRealizedNet':net_new,'LostOpened':len(old),'LostWins':int(old.Win.sum()),'LostStops':int(old.Stop.sum()),'LostRealizedNet':net_old,'SharedRealizedDelta':common_delta,'TotalRealizedDelta':common_delta+net_new-net_old})
save(rows,'24_paired_net_decomposition')
# $300 censor geometry: true initial/terminal step, separate D at capture from actual rounded level geometry.
geom=[]
for b,z in a.items():
 stz=z[z.Stop];ss=sh[sh.Build==b].set_index('SignalID')
 for step in [3,4,5]:
  w=stz[stz.MaxStep==step];j=select(ss,w.index)
  geom.append({'Build':b,'ObservedStopStep':step,'N':len(w),'SetupD_min':w.SetupD.min(),'SetupD_median':w.SetupD.median(),'SetupD_max':w.SetupD.max(),'R36_Progressed':int(j.PostStopProgressed.sum()),'R36_Final5':int((j.FinalStep==5).sum()),'R36_GrossLossGE900':int(j.GrossLossGE900.sum()),'R36_EOT':int(j.Status.eq('EOT_CENSORED').sum())})
save(geom,'25_stop_geometry')
# Direct comparison Soft vs HB5, and historical cohort contribution by existing EMA group.
# Resampling estimates historical sensitivity only.
paired=[]
for name,plus,minus in [('SOFT_minus_HB5',s,h),('RELAXED_ALL_OBSERVED',rel,rel.iloc[:0]),('RELAXED_EXISTING_EMA_LE20_OBSERVED',rel[rel.EMAGroup=='EXISTING_LE20'],rel.iloc[:0])]:
 def monthly(v):
  v=v[v.Complete];return v.groupby('Month').agg(Net=('FinalProfit','sum'),Wins=('Win','sum'),Stops=('Stop','sum'),S4=('S4','sum'),S5=('S5','sum')).reindex(months,fill_value=0)
 diff=monthly(plus)-monthly(minus)
 for L in [3,6,12]:
  n=len(diff);starts=rng.integers(n,size=(5000,math.ceil(n/L)));idx=((starts[:,:,None]+np.arange(L))%n).reshape(5000,-1)[:,:n];draws=diff.values[idx].sum(axis=1)
  for j,key in enumerate(diff.columns):
   paired.append({'Contrast':name,'BlockMonths':L,'Metric':key,'Delta':diff[key].sum(),'Lo95':np.quantile(draws[:,j],.025),'Hi95':np.quantile(draws[:,j],.975)})
save(paired,'26_incremental_vs_HB5_and_ema_cohort_resampling')
