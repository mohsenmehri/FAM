"""Final sensitivity, risk decomposition, reference comparison and source equality."""
import sys
from pathlib import Path
import numpy as np,pandas as pd
D,W,O=map(Path,sys.argv[1:4]);xs=pd.read_csv(O/'22_causal_feature_panel.csv').set_index('SignalID');ys=pd.read_csv(O/'23_observation_contract.csv').set_index('SignalID')
m=pd.read_csv(O/'38_candidate_decisions.csv.gz').set_index('SignalID');q=pd.read_csv(O/'39_candidate_full_metrics.csv');b=pd.read_csv(O/'46_paired_monthly_bootstrap.csv');reg=pd.read_csv(O/'37_candidate_registry.csv');yr=pd.to_datetime(xs.SignalTime).dt.year;co=ys.Complete.eq(True);win=co&ys.Win.eq(True);st=co&ys.Stop.eq(True);s4=co&ys.MaxStep.ge(4);s5=co&ys.MaxStep.ge(5)
baselines=['R0','CON','BAL','REC','D6','D8','SOFT']
# all stage13 gate and pre-decision R34B market snapshot invariance across same environment.
cols=['EventTime','Side','TF','ObservedAt','ClosedBar','FormingBar','TimeOK','CoreReadOK','RSI','RSI_Shift6','ATR','ADX','DIPlus','DIMinus','EMA20','EMA50','EMA100','EMA200','BBUpper','BBLower','Close']
def snap(build):
 f=list((W/build).rglob('FAM_R34B*'));assert len(f)==1
 a=pd.read_csv(f[0],usecols=['Event']+cols,low_memory=False);a=a[a.Event.eq('SIGNAL_OBS')].drop(columns='Event').sort_values(['EventTime','Side','TF']).reset_index(drop=True);assert len(a)==45822
 return a
ref=snap('S13_R0_CONTROL');rows=[]
for p in sorted(W.glob('S13_*')):
 a=snap(p.name);assert a[['EventTime','Side','TF']].equals(ref[['EventTime','Side','TF']])
 for c in cols[3:]:
  u=a[c];v=ref[c];same=u.eq(v)|(u.isna()&v.isna());d=(u-v).abs().max() if pd.api.types.is_numeric_dtype(u) and not pd.api.types.is_bool_dtype(u) else np.nan
  rows.append(dict(Build=p.name,Column=c,Rows=len(a),Different=int((~same).sum()),MaxAbsDiff=d))
pd.DataFrame(rows).to_csv(O/'49_signal_snapshot_cross_run_audit.csv',index=False)
print('snapshot differences',sum(r['Different'] for r in rows),flush=True)
# describe physical scale paradox; conditional counts from observed unique ledger, no censor extrapolation
db=pd.cut(xs.D_bps,[-np.inf,4,6,10,18,26,np.inf],right=False);vol=pd.cut(xs.H4_ATR_bps,[-np.inf,25,30,40,60,np.inf],right=False)
rows=[]
for name in ['R0','CON','BAL','REC','D6','D8']:
 z=m[name].eq(1)&co
 for typ,g in [('D_bps',db),('H4_ATR_bps',vol)]:
  for k in g.cat.categories:
   v=z&g.eq(k);n=v.sum()
   if n:rows.append(dict(Base=name,BinType=typ,Bin=str(k),N=n,Wins=(v&win).sum(),Stops=(v&st).sum(),Step4=(v&s4).sum(),Step5=(v&s5).sum(),StopRate=(v&st).sum()/n,S4Rate=(v&s4).sum()/n,S5Rate=(v&s5).sum()/n,Net=ys.loc[v,'FinalProfit'].sum()))
pd.DataFrame(rows).to_csv(O/'50_scale_tradeoff.csv',index=False)
# independent sensitivity: raw stop count, rate, use worst-known R36 for completed stop only.
# Selected non-validated hypotheses: highest volume under <=5 stops, closest ladder objective, max-Net, high-recovery mild veto.
# formula definitions in registry. Do not select as winners on observed outcomes.
chosen={'CON_ADD_GANN2_ORIG':('CON','RECOVERY_PROBE'), 'REC_H4VOL25':('REC','VOLATILITY_PROBE'),'REC_DI_SLOPE0.5':('REC','MILD_VETO_PROBE'),'BAL_DMIN5':('BAL','STEP5_PROBE'),'BAL_DMIN6':('BAL','FULL_LADDER_PROBE')}
rr=[];annual=[];sens=[];counts=[]
for n,(base,reason) in chosen.items():
 a=m[n].eq(1);r=m[base].eq(1)
 z=q[q.Candidate.eq(n)].iloc[0].to_dict();br=q[q.Candidate.eq(base)].iloc[0]
 o=b[(b.Candidate==n)&(b.Reference==base)&b.BlockMonths.eq(6)].iloc[0]
 rr.append(dict(**z,Parent=base,ProbePurpose=reason,DeltaNet=o.DeltaNet,CI95_Low=o.CI_low,CI95_High=o.CI_high,BH_q=o.BH_q,MaxT=o.MaxT_FWER,OneUnknownStopStress=int(z['Stops']+1),MaxUnknownStopsBound=int(z['Stops']+z['Unknown']),ActualUnseenValidation='NONE',Verdict='NO_GO_PRODUCTION_RESEARCH_ONLY'))
 for tag,v in [('ADDED',a&~r),('REMOVED',r&~a),('COMMON',a&r)]:
  counts.append(dict(Candidate=n,Parent=base,Cohort=tag,Raw=int(v.sum()),ObservedCompleted=int((v&co).sum()),Wins=int((v&win).sum()),Stops=int((v&st).sum()),S4=int((v&s4).sum()),S5=int((v&s5).sum()),Net=ys.loc[v&co,'FinalProfit'].sum(),Unknown=int((v&ys.OutcomeState.eq('UNKNOWN')).sum()),StopIDs='|'.join(map(str,xs.index[v&st]))))
 for year in sorted(yr.unique()):
  v=a&co&yr.eq(year);u=r&co&yr.eq(year);annual.append(dict(Candidate=n,Year=year,Completed=v.sum(),Wins=(v&win).sum(),Stops=(v&st).sum(),Net=ys.loc[v,'FinalProfit'].sum(),BaseNet=ys.loc[u,'FinalProfit'].sum(),Step4=(v&s4).sum(),Step5=(v&s5).sum()))
 g=reg.loc[reg.Candidate.eq(n),'GridGroup'].iloc[0]
 for z1 in reg[reg.GridGroup.eq(g)].itertuples():
  k=z1.Candidate if pd.isna(z1.DuplicateOf) or z1.DuplicateOf=='' else z1.DuplicateOf
  if k not in m:continue
  z2=q[q.Candidate.eq(k)].iloc[0]
  sens.append(dict(Probe=n,Neighbor=z1.Candidate,UniqueMask=k,Formula=z1.Formula,SymmetricDiff=int((m[k].ne(m[n])).sum()),Wins=z2.Wins,Stops=z2.Stops,Net=z2.Net,Step4Rate=z2.Step4Rate,Step5Rate=z2.Step5Rate,DD=z2.DD))
pd.DataFrame(rr).to_csv(O/'51_research_probes_not_winners.csv',index=False);pd.DataFrame(annual).to_csv(O/'52_probe_annual.csv',index=False);pd.DataFrame(sens).to_csv(O/'53_threshold_neighbor_sensitivity.csv',index=False);pd.DataFrame(counts).to_csv(O/'54_probe_cohort_changes.csv',index=False)
# Geometry and matched effect summary; no significance overclaims; p values descriptive with BH.
f=pd.read_csv(O/'26_multiobjective_features.csv');d=f[f.Feature.str.startswith('Pivot')].copy();d.to_csv(O/'55_geometry_all_tests.csv',index=False)
def bh(v):
 a=np.array(v);i=np.argsort(a);z=np.empty(len(a));z[i]=np.minimum.accumulate((a[i]*len(a)/np.arange(1,len(a)+1))[::-1])[::-1].clip(0,1);return z
f=pd.read_csv(O/'31_fill_risk_associations.csv');f['BH_q']=f.groupby(['Step','Target']).p.transform(bh);f.to_csv(O/'56_fill_risk_BH.csv',index=False)
# Exact static vs real references, preserve distinction and actual outcome discrepancy.
actual=pd.read_csv(D/'results/09_backtest_metrics.csv').set_index('Build')
refmap={'R0':'S13_R0_CONTROL','CON':'S13_CON_B9_EMAGANN','BAL':'S13_BAL_B2_BOTH','REC':'S13_REC_D8_NO_BADSOFT','D6':'S11_D6','D8':'S13_D8_REFERENCE','SOFT':'S11_SOFT_REFERENCE'}
rows=[]
for n,build in refmap.items():
 p=q[q.Candidate.eq(n)].iloc[0];r=actual.loc[build]
 rows.append(dict(Mask=n,ActualBuild=build,StaticWins=p.Wins,ActualWins=r.Wins,StaticStops=p.Stops,ActualStops=r.Stops,StaticNet=p.Net,ActualNet=r.Net,StaticUnknown=p.Unknown,StaticKnownExecFailed=p.KnownExecFailed))
pd.DataFrame(rows).to_csv(O/'57_static_vs_actual_reference.csv',index=False)
print(pd.DataFrame(rr)[['Candidate','Wins','Stops','Net','Step4Rate','Step5Rate','CI95_Low','CI95_High','BH_q','MaxT']].to_string(index=False))
