"""Stage 14.2: verified, causal-at-decision feature panel; outcomes never imputed."""
from pathlib import Path
import sys,hashlib,re,json
import numpy as np,pandas as pd
from scipy.stats import mannwhitneyu
D=Path(sys.argv[1]);O=Path(sys.argv[2]);O.mkdir(parents=True,exist_ok=True)
M=pd.read_csv(D/'SHA256_MANIFEST.csv')
for r in M.itertuples():
 p=D/r.path; assert p.stat().st_size==r.bytes and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==r.sha256,r.path
R=D/'results'; a=pd.read_csv(R/'02_unified_7637_signal_matrix.csv',low_memory=False).set_index('SignalID');l=pd.read_csv(R/'04_unique_observed_trade_ledger.csv',low_memory=False).set_index('SignalID');rr=pd.read_csv(R/'06_r36_run_ledger.csv');s=pd.read_csv(R/'10_run_signal_status.csv');pairs=pd.read_csv(R/'13_stop_matched_wins.csv')
assert len(a)==7637 and a.index.is_unique and len(l)==2827 and l.index.is_unique and not l.ClassConflict.any()
x=pd.DataFrame(index=a.index); meta=[]
def feat(n,v,timing,src):
 x[n]=pd.to_numeric(v,errors='coerce').replace([np.inf,-np.inf],np.nan);meta.append(dict(Feature=n,Timing=timing,Source=src,Valid=int(x[n].notna().sum())))
sgn=a.Direction.map({'BUY':1,'SELL':-1});dt=pd.to_datetime(a.SignalTime,format='%Y.%m.%d %H:%M:%S');asof=pd.to_datetime(a.FeatureAsOfTime);decision=pd.to_datetime(a.DecisionTime);de=decision.astype('int64')//10**9;assert (asof<=decision).all()
# Recorded feature validity, no sentinels interpreted as true or zero.
spec={'RSI_slope':('RSI_M5_Slope5','FeatureValidity'),'ATR_M1':('ATR_M1','FeatureValidity'),'D_bps':('S4_PreEntry_D_bps','S4_DBps_Valid'),'D_rounded':('S4_PreEntry_RoundedD','S4_DBps_Valid'),'M15_ADX_Ag':('S4_M15_ADX_AgainstOnly','S4_M15_Valid'),'M15_DI_dir':('S4_M15_DIAligned','S4_M15_Valid'),'M30_ADX_slope':('S4_M30_ADXSlope5','S4_M30_Valid'),'DI_Ag':('DI_AgainstCount','DI_Valid'),'EMA24':('S7_EMAs_Ag24','S7_EMAs_Valid'),'HTF_E200':('S7_HTF_PriceAgEMA200','S7_HTF_E200_Valid'),'Gann4':('S7_Gann_HTF4_Aligned','S7_Gann_HTF4_Valid'),'H4_ADX_Ag':('S7_H4_ADX_AgainstOnly','S7_H4_Valid'),'M5_E200_AgATR':('S11_M5_AgEMA200_ATR','S11_M5_E200_Valid')}
for n,(c,v) in spec.items():
 valid=a[v].eq('VALID') if v=='FeatureValidity' else a[v].eq(1)
 feat(n,a[c].where(valid),'GATE',c)
feat('D_over_ATR_M1',x.D_rounded/x.ATR_M1.where(x.ATR_M1.gt(0)),'GATE','D_rounded/ATR_M1')
feat('ATR_M1_bps',10000*x.ATR_M1/a.ReferencePrice.where(a.ReferencePrice.gt(0)),'GATE','ATR_M1/ReferencePrice')
# pivot geometry (no RX outcomes or retrospective pivot selection)
ts=[];prices=[];rsis=[]
for i in range(1,4):
 q=a.PivotKeys.str.extract(r'P'+str(i)+r'=([^|]+)\|([^|;]+)\|([^|;]+)')
 ts.append(pd.to_datetime(q[0],format='%Y.%m.%d %H:%M'));prices.append(pd.to_numeric(q[1]));rsis.append(pd.to_numeric(q[2]))
 assert ts[-1].notna().all() and (ts[-1]<=asof).all()
d12=(ts[1]-ts[0]).dt.total_seconds()/60;d23=(ts[2]-ts[1]).dt.total_seconds()/60
assert (d12>0).all() and (d23>0).all()
v=x.ATR_M1.where(x.ATR_M1.gt(0))
geom={'Pivot_span':d12+d23,'Pivot_gap_ratio':d12/d23,'Pivot_gap_logabs':np.abs(np.log(d12/d23)),'Pivot12_price_ATR':(prices[1]-prices[0])*sgn/v,'Pivot23_price_ATR':(prices[2]-prices[1])*sgn/v,'Pivot13_price_ATR':(prices[2]-prices[0])*sgn/v,'Pivot12_RSI':(rsis[1]-rsis[0])*sgn,'Pivot23_RSI':(rsis[2]-rsis[1])*sgn,'Pivot13_RSI':(rsis[2]-rsis[0])*sgn,'Pivot3_RSI_dir':(rsis[2]-50)*sgn,'Pivot_confirm_min':(dt-ts[2]).dt.total_seconds()/60}
geom['Pivot_price_slope_ATR_per_min']=geom['Pivot13_price_ATR']/(d12+d23)
geom['Pivot_RSI_slope_per_min']=geom['Pivot13_RSI']/(d12+d23)
geom['Pivot_price_angle_deg']=np.degrees(np.arctan(geom['Pivot_price_slope_ATR_per_min']))
geom['Pivot_RSI_angle_deg']=np.degrees(np.arctan(geom['Pivot_RSI_slope_per_min']))
geom['Pivot_RSI_curvature']=geom['Pivot23_RSI']/d23-geom['Pivot12_RSI']/d12
geom['Pivot_price_curvature']=geom['Pivot23_price_ATR']/d23-geom['Pivot12_price_ATR']/d12
for n,z in geom.items(): feat(n,z,'GATE_PIVOT','PivotKeys; signed and ATR normalized where stated')
audit=[]
for tf,sec in [('M1',60),('M5',300),('M15',900),('M30',1800),('H1',3600),('H4',14400)]:
 k='R34signal_PERIOD_'+('CURRENT' if tf=='M1' else tf)+'_';valid=a[k+'CoreReadOK'].eq(True)&a[k+'TimeOK'].eq(True)
 eligible=valid & a[k+'ObservedAt'].le(de) & (a[k+'ClosedBar']+sec-1).le(de) & a[k+'ClosedBar'].lt(a[k+'FormingBar'])
 audit.append(dict(TF=tf,Source='R34_SIGNAL_OBS',Rows=len(a),Valid=int(valid.sum()),Eligible=int(eligible.sum()),AfterDecision=int((a[k+'ObservedAt']>de).sum())))
 def g(c):return pd.to_numeric(a[k+c],errors='coerce').where(eligible)
 atr=g('ATR').where(g('ATR').gt(0));cl=g('Close');ema=g('EMA200');di=(g('DIPlus')-g('DIMinus'))*sgn
 upper=g('BBUpper');lower=g('BBLower')
 features={'ADX':g('ADX'),'DI_dir':di,'RSI_dir':(g('RSI')-50)*sgn,'RSI_slope_dir':(g('RSI')-g('RSI_Shift6'))*sgn/5,'EMA200_dir_ATR':(cl-ema)*sgn/atr,'EMA20_50_dir_ATR':(g('EMA20')-g('EMA50'))*sgn/atr,'EMA50_200_dir_ATR':(g('EMA50')-ema)*sgn/atr,'BB_width_ATR':(upper-lower)/atr,'BB_pos_dir':((cl-lower)/(upper-lower).where(upper.gt(lower))-.5)*sgn,'ATR_bps':atr*10000/cl.where(cl.gt(0)),'D_over_ATR':x.D_rounded/atr}
 for n,z in features.items():feat(tf+'_'+n,z,'SIGNAL_OBS_AT_DECISION',k)
 k='Gann6_'+tf+'_';v=a[k+'Valid'].eq(1)&pd.to_datetime(a[k+'AsOfTime'],errors='coerce').le(asof)
 audit.append(dict(TF=tf,Source='Gann_M1_REBUILD',Rows=len(a),Valid=int(a[k+'Valid'].eq(1).sum()),Eligible=int(v.sum()),AfterDecision=0))
 for n,z in {'Gann_align':pd.Series(np.where(a[k+'PrimaryFanBullish'].eq(1)==sgn.eq(1),1,0),index=a.index),'Gann_signed_ATR':a[k+'SignedDistance1x1ATR']*sgn,'Gann_age':a[k+'AnchorAgeBars'],'Gann_wave_bars':a[k+'WaveBars']}.items():feat(tf+'_'+n,z.where(v),'GANN_ASOF',k)
 # RX CCI, MACD, stochastic etc.: observation after entry; use only descriptive, never included in new filter features.
# save separate outcome metadata; explicit OOS label timing 
x.insert(0,'Direction',a.Direction);x.insert(0,'SignalTime',a.SignalTime)
for n,c in {'R0':'S11_WouldPass_R0','HB5':'S11_WouldPass_HB5','SOFT':'S11_WouldPass_SOFT','B9':'S11_WouldPass_B9','B2':'S11_WouldPass_B2','C2':'S11_WouldPass_C2','D6':'S11_WouldPass_D6','D8':'S11_WouldPass_D8','CON':'S13_WouldPass_CON_B9_EMAGANN','BAL':'S13_WouldPass_BAL_B2_BOTH','REC':'S13_WouldPass_REC_D8_NO_BADSOFT'}.items():
 assert a[c].isin([0,1]).all();x['mask_'+n]=a[c]
# outcome ledger and explicit UNKNOWN / EXECUTION_FAILED / censored.
failed=set(s.loc[s.ExecutionStatus.eq('EXECUTION_FAILED'),'SignalID']);assert not failed.intersection(l.index)
y=l[['Complete','Win','Stop','MaxStep','FinalProfit','CloseTime','Step1FillTime','MAE_D','MFE_D','R0Bypassed','Build','SetupID']].reindex(a.index)
y['Observed']=a.index.isin(l.index);y['ExecutionFailedObserved']=a.index.isin(failed)
y['OutcomeState']=np.select([y.Observed&y.Complete.eq(True),y.Observed,y.ExecutionFailedObserved],['COMPLETED','CENSORED','OBSERVED_EXECUTION_FAILED'],default='UNKNOWN')
y['R36_min']=rr.groupby('SignalID').MinGross.min().reindex(a.index)
y['R36_end']=pd.to_datetime(rr.groupby('SignalID').EndMsc.max(),unit='ms',errors='coerce').reindex(a.index)
y['R36_resolved']=~rr.groupby('SignalID').Status.apply(lambda z:z.str.contains('CENSORED',case=False).any()).reindex(a.index).eq(True)
x.to_csv(O/'22_causal_feature_panel.csv',float_format='%.9g');y.to_csv(O/'23_observation_contract.csv')
pd.DataFrame(meta).to_csv(O/'24_feature_dictionary.csv',index=False);pd.DataFrame(audit).to_csv(O/'25_time_eligibility.csv',index=False)
# Univariate descriptive AUC, with multiple testing per endpoint; no selection based on these exact p values.
def bh(p):
 p=np.array(p);o=np.argsort(p);q=np.empty(len(p));q[o]=np.minimum.accumulate((p[o]*len(p)/np.arange(1,len(p)+1))[::-1])[::-1].clip(0,1);return q
complete=y.Complete.eq(True);stop=y.Stop.eq(True);s4=y.MaxStep.ge(4);s5=y.MaxStep.ge(5)
endpoints={'STOP':(complete,stop),'STEP4':(complete,s4),'STEP5_GIVEN_S4':(complete&s4,s5),'STOP_GIVEN_S4':(complete&s4,stop)}
rows=[]
for name,(den,events) in endpoints.items():
 for n in [z['Feature'] for z in meta]:
  for period,tm in [('ALL',pd.Series(True,index=x.index)),('2014_2020',dt.dt.year.le(2020)),('2021_2026',dt.dt.year.ge(2021))]:
   u=x.loc[den&events&tm,n].dropna();v=x.loc[den&~events&tm,n].dropna()
   if len(u)<3 or len(v)<3:continue
   r=mannwhitneyu(u,v,alternative='two-sided');rows.append(dict(Target=name,Feature=n,Period=period,EventN=len(u),NonEventN=len(v),AUC=r.statistic/(len(u)*len(v)),EventMedian=u.median(),NonEventMedian=v.median(),p=r.pvalue))
v=pd.DataFrame(rows);v['q_BH']=v.groupby(['Target','Period']).p.transform(bh);v.to_csv(O/'26_multiobjective_features.csv',index=False)
# matched feature comparisons. exact 10 peers, differences are descriptive only.
rows=[]
for sid,z in pairs.groupby('StopSignalID'):
 for n in [z['Feature'] for z in meta]:
  vals=x.loc[z.WinSignalID,n].dropna();rows.append(dict(SignalID=sid,Feature=n,StopValue=x.at[sid,n],MatchedMedian=vals.median(),MatchedN=len(vals)))
q=pd.DataFrame(rows);q['Delta']=q.StopValue-q.MatchedMedian;q.to_csv(O/'27_matched_feature_deltas.csv',index=False)
q[q.SignalID.isin([1084,1861,1920,3444,6756,7088,7472])].to_csv(O/'28_resistant_stop_features.csv',index=False)
print('features',len(meta),'states',y.OutcomeState.value_counts().to_dict(),'time violations',sum(z['AfterDecision'] for z in audit))
print(v[(v.Period=='ALL') & (v.Target.isin(['STOP','STEP4','STEP5_GIVEN_S4']))].assign(Strength=lambda z:abs(z.AUC-.5)).sort_values(['Target','Strength'],ascending=[True,False]).groupby('Target').head(8)[['Target','Feature','AUC','q_BH']].to_string(index=False))
