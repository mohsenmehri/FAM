"""Stage14.4/5. All candidate rules and evaluations are static historical masks, NOT MT5."""
import sys,json,itertools
from pathlib import Path
import numpy as np,pandas as pd
O=Path(sys.argv[1]);x=pd.read_csv(O/'22_causal_feature_panel.csv').set_index('SignalID');y=pd.read_csv(O/'23_observation_contract.csv').set_index('SignalID')
assert x.index.equals(y.index) and len(x)==7637
m={n[5:]:x[n].eq(1) for n in x if n.startswith('mask_')};dt=pd.to_datetime(x.SignalTime);complete=y.Complete.eq(True);wins=y.Win.eq(True)&complete;stop=y.Stop.eq(True)&complete;s4=y.MaxStep.ge(4)&complete;s5=y.MaxStep.ge(5)&complete;p=y.FinalProfit.where(complete);close=pd.to_datetime(y.CloseTime,errors='coerce')
basewins=set(pd.read_csv(Path(sys.argv[2])/'results/03_run_trade_ledger.csv',usecols=['Build','SignalID','Win']).query("Build=='S13_R0_CONTROL' and Win").SignalID)
assert len(basewins)==1914
actual_r0=x.index.isin(basewins)
def valid(cols):return x[list(cols)].notna().all(axis=1)
def cond(cols,expr):return valid(cols)&expr
# descriptive recovery cohorts: no new outcomes created
cohorts={'R0_not_REC':m['R0']&~m['REC'],'R0_not_BAL':m['R0']&~m['BAL'],'REC_not_BAL':m['REC']&~m['BAL'],'BAL_not_CON':m['BAL']&~m['CON'],'D6_not_REC':m['D6']&~m['REC'],'SOFT_not_REC':m['SOFT']&~m['REC'],'REC_not_R0':m['REC']&~m['R0'],'R0_not_CON':m['R0']&~m['CON']}
pool=m['R0']|m['SOFT']|m['D6']|m['D8']
orig=x.RSI_slope.le(-1.3185);soft=x.RSI_slope.gt(-1.3185)&x.RSI_slope.le(-.8)
# metrics denominator explicit; known failed and truly unknown separated; conservative no fill inference.
def metrics(a,tm=None):
 if tm is not None:a=a&tm
 q=a&complete;w=int((q&wins).sum());st=int((q&stop).sum());step4=int((q&s4).sum());step5=int((q&s5).sum());n=int(q.sum());pr=p[q];profit=pr.sum()
 z=pr.sort_index().to_frame('p').assign(close=close.loc[pr.index]).sort_values(['close','SignalID']).p
 curve=np.r_[0,z.cumsum()];loss=-pr.clip(upper=0).sum()
 return dict(Accepted=int(a.sum()),Completed=n,Wins=w,Preserved_R0=int((q&wins&actual_r0).sum()),NewWins=w-int((q&wins&actual_r0).sum()),Stops=st,StopRate=st/n if n else np.nan,Step4=step4,Step4Rate=step4/n if n else np.nan,Step5=step5,Step5Rate=step5/n if n else np.nan,P_S5_S4=step5/step4 if step4 else np.nan,P_STOP_S4=int((q&s4&stop).sum())/step4 if step4 else np.nan,Net=profit,PF=pr.clip(lower=0).sum()/loss if loss else np.nan,DD=float(np.max(np.maximum.accumulate(curve)-curve)),Unknown=int((a&y.OutcomeState.eq('UNKNOWN')).sum()),KnownExecFailed=int((a&y.OutcomeState.eq('OBSERVED_EXECUTION_FAILED')).sum()),Censored=int((a&y.OutcomeState.eq('CENSORED')).sum()),FreedObserved=int((q&y.R0Bypassed.eq(True)).sum()),FreedStops=int((q&stop&y.R0Bypassed.eq(True)).sum()),R36_900=int((q&y.R36_min.le(-900)).sum()),R36_10k=int((q&y.R36_min.le(-10000)).sum()),WorstR36=y.loc[q&stop,'R36_min'].min(),MAE_D_p95=y.loc[q,'MAE_D'].quantile(.95))
rows=[]
for n,a in cohorts.items():
 for band,b in [('ALL',x.RSI_slope.notna()),('ORIGINAL',orig),('SOFT',soft)]:
  rows.append(dict(Cohort=n,Band=band,**metrics(a&b)))
pd.DataFrame(rows).to_csv(O/'36_recovery_cohorts.csv',index=False)
# Systematic grid, all thresholds declared here. These are exploratory fixed hypotheses, not pre-registered before historical inspection.
safe={}
def saf(n,cols,expr,formula,group):safe[n]=(cond(cols,expr),formula,group)
for t in [22,23,24]:
 saf(f'EMAHTF{t}',['EMA24','HTF_E200'],~((x.EMA24>=t)&(x.HTF_E200>=3)),f'NOT(EMA24>={t} AND HTF_E200>=3)','EMAHTF')
for t in [1,2]:
 saf(f'EMA_GANN{t}',['EMA24','Gann4'],~((x.EMA24>=21)&(x.Gann4<t)),f'NOT(EMA24>=21 AND Gann4<{t})','EMA_GANN')
for t in [.5,1,1.5]:
 saf(f'DI_SLOPE{t}',['DI_Ag','M30_ADX_slope'],~((x.DI_Ag>=5)&(x.M30_ADX_slope>t)),f'NOT(DI_Ag>=5 AND M30_ADX_slope>{t})','DI_SLOPE')
for t in [10,15,20]:
 saf(f'RSI_PRESS{t}',['M15_RSI_dir','M30_RSI_dir'],~((x.M15_RSI_dir<-t)&(x.M30_RSI_dir<-t/2)),f'NOT(M15_RSI_dir<-{t} AND M30_RSI_dir<-{t/2})','RSI_PRESS')
for t in [3,4,5]:
 saf(f'M5_EXT{t}',['M5_E200_AgATR','EMA24'],~((x.M5_E200_AgATR>t)&(x.EMA24>=20)),f'NOT(M5_E200_AgATR>{t} AND EMA24>=20)','M5_EXT')
for t in [18,22,26]:
 saf(f'DCAP{t}',['D_bps','M15_ADX_Ag'],~((x.D_bps>t)&(x.M15_ADX_Ag>30)),f'NOT(D_bps>{t} AND M15_ADX_Ag>30)','DCAP')
for t in [3,4,5,6]:
 saf(f'DMIN{t}',['D_bps'],x.D_bps.ge(t),f'D_bps>={t}','DMIN')
for t in [25,30,35,40]:
 saf(f'H4VOL{t}',['H4_ATR_bps'],x.H4_ATR_bps.ge(t),f'H4_ATR_bps>={t}','H4VOL')
for t in [2,4,6]:
 saf(f'PIVOT_RSI{t}',['Pivot13_RSI'],x.Pivot13_RSI.ge(t),f'Pivot13_RSI>={t}','PIVOT_RSI')
for t in [2,3,4]:
 saf(f'PIVOT_PRICE{t}',['Pivot13_price_ATR'],x.Pivot13_price_ATR.ge(-t),f'Pivot13_price_ATR>=-{t}','PIVOT_PRICE')
# Second branch requires all added features valid. Base branch is independently accepted by its frozen rule.
greens={}
def green(n,cols,expr,formula):greens[n]=(cond(cols,expr),formula)
green('GANN2',['Gann4','M30_ADX_slope'],(x.Gann4>=2)&(x.M30_ADX_slope<=.5),'Gann4>=2 AND M30_ADX_slope<=0.5')
green('EMA20',['EMA24','Gann4'],(x.EMA24<=20)&(x.Gann4>=1),'EMA24<=20 AND Gann4>=1')
green('EMA18',['EMA24','Gann4'],(x.EMA24<=18)&(x.Gann4>=1),'EMA24<=18 AND Gann4>=1')
green('DI4',['DI_Ag','Gann4'],(x.DI_Ag<=4)&(x.Gann4>=1),'DI_Ag<=4 AND Gann4>=1')
green('DI5',['DI_Ag','M30_ADX_slope','Gann4'],(x.DI_Ag<=5)&(x.M30_ADX_slope<=.5)&(x.Gann4>=1),'DI_Ag<=5 AND M30_ADX_slope<=0.5 AND Gann4>=1')
green('M15_ADX30',['M15_ADX_Ag','M30_ADX_slope','EMA24'],(x.M15_ADX_Ag<=30)&(x.M30_ADX_slope<=.5)&(x.EMA24<=20),'M15_ADX_Ag<=30 AND M30_ADX_slope<=0.5 AND EMA24<=20')
green('RSI_RELIEF',['M15_RSI_dir','M30_RSI_dir','Gann4'],(x.M15_RSI_dir>=-10)&(x.M30_RSI_dir>=-5)&(x.Gann4>=1),'M15_RSI_dir>=-10 AND M30_RSI_dir>=-5 AND Gann4>=1')
green('HTF_WITH',['HTF_E200','Gann4','M15_ADX_Ag'],(x.HTF_E200<=1)&(x.Gann4>=2)&(x.M15_ADX_Ag<=30),'HTF_E200<=1 AND Gann4>=2 AND M15_ADX_Ag<=30')
green('D_MIN4',['D_bps','Gann4','EMA24'],(x.D_bps>=4)&(x.Gann4>=1)&(x.EMA24<=20),'D_bps>=4 AND Gann4>=1 AND EMA24<=20')
# Added branch is constrained to prior observed policy universe AND valid core, <=26 bps, RSI<=-0.80; still UNKNOWN for unexecuted rows.
core_valid=valid(['RSI_slope','D_bps','M15_ADX_Ag','M30_ADX_slope','EMA24','Gann4','DI_Ag','HTF_E200'])
pool=pool&core_valid&x.D_bps.le(26)&x.RSI_slope.le(-.8)
registry=[];masks={};seen={}
def register(n,family,a,formula,parent,group):
 assert a.dtype==bool and a.index.equals(x.index)
 key=np.packbits(a.to_numpy()).tobytes();duplicate=seen.get(key,'')
 if not duplicate:seen[key]=n;masks[n]=a
 registry.append(dict(Candidate=n,Family=family,Parent=parent,GridGroup=group,Formula=formula,DuplicateOf=duplicate,EligibleForSelection=not bool(duplicate)))
for n,a in m.items():register(n,'REFERENCE',a,n,n,'BASELINE')
for base in ['CON','BAL','REC','D8','D6','SOFT']:
 for n,(r,form,group) in safe.items():
  family='CONSERVATIVE' if base=='CON' else ('HIGH_RECOVERY' if base in ['D6','SOFT'] else 'BALANCED')
  register(f'{base}_{n}',family,m[base]&r,f'{base} AND ({form})',base,base+'_'+group)
# dual physical ladder / opposition restriction: limited factorial, not vast optimization.
for base in ['BAL','REC','D6','SOFT']:
 for s in ['EMAHTF23','RSI_PRESS15','DI_SLOPE1','M5_EXT4']:
  for v in ['DMIN3','DMIN4','H4VOL25','H4VOL30']:
   a,af,_=safe[s];b,bf,_=safe[v]
   register(f'{base}_{s}_{v}','HIGH_RECOVERY' if base in ['D6','SOFT'] else 'BALANCED',m[base]&a&b,f'{base} AND ({af}) AND ({bf})',base,f'{base}_{s}_{safe[v][2]}')
# recovery branches. ALL means both original & soft; separate orig/soft so branch behavior inspectable.
for base in ['CON','BAL','REC','D8']:
 for g,(ok,expr) in greens.items():
  for band,binmask in [('ALL',orig|soft),('ORIG',orig),('SOFT',soft)]:
   ab=m[base]|(pool&ok&binmask)
   register(f'{base}_ADD_{g}_{band}','HIGH_RECOVERY' if base in ['REC','D8'] else 'BALANCED',ab,f'{base} OR (POOL_VALID AND {band} AND ({expr}))',base,f'{base}_ADD_{g}')
   if base in ['REC','D8'] and band=='ALL':
    for sn in ['EMAHTF23','DI_SLOPE1','RSI_PRESS15']:
     sa,sf,_=safe[sn];register(f'{base}_ADD_{g}_{sn}','HIGH_RECOVERY',ab&sa,f'({base} OR (POOL_VALID AND ALL AND ({expr}))) AND ({sf})',base,f'{base}_ADD_{g}_VETO')
r=pd.DataFrame(registry);r.to_csv(O/'37_candidate_registry.csv',index=False);z=pd.DataFrame(masks,index=x.index).astype('uint8');z.to_csv(O/'38_candidate_decisions.csv.gz',compression={'method':'gzip','mtime':0})
rows=[]
for n,a in masks.items():
 rec=r.loc[r.Candidate.eq(n)].iloc[0]
 rows.append(dict(Candidate=n,Family=rec.Family,**metrics(a)))
q=pd.DataFrame(rows)
q['All4Targets']=(q.Wins>=2000)&(q.Stops<=5)&(q.Step4Rate<.08)&(q.Step5Rate<.02)
# Pareto dominance on win count, stops, step4/5 rates, net and DD; not selected by only one winner metric
v=q[['Wins','Stops','Step4Rate','Step5Rate','Net','DD']].to_numpy()*np.array([1,-1,-1,-1,1,-1]);pareto=[]
for i,ri in enumerate(v):pareto.append(not bool(np.any(np.all(v>=ri,axis=1)&np.any(v>ri,axis=1))))
q['Pareto6']=pareto;q.to_csv(O/'39_candidate_full_metrics.csv',index=False);q[q.Pareto6].to_csv(O/'40_pareto6.csv',index=False)
print('registry',len(r),'distinct',len(q),'Pareto',sum(pareto),'All4',q.All4Targets.sum())
print(q[(q.Stops<=5)&(q.Wins>=1300)].sort_values('Wins',ascending=False).head(10)[['Candidate','Wins','Stops','Step4Rate','Step5Rate','Net','Unknown']].to_string(index=False))
print(q[(q.Wins>=1900)].sort_values(['Stops','Step5Rate']).head(10)[['Candidate','Wins','Stops','Step4Rate','Step5Rate','Net','Unknown']].to_string(index=False))
print(q.sort_values('Net',ascending=False).head(10)[['Candidate','Wins','Stops','Step4Rate','Step5Rate','Net','Unknown']].to_string(index=False))
