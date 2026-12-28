"""Descriptive matched case control. No new thresholds optimized, no predictions."""
import sys,pathlib as P,re
import numpy as np,pandas as pd
from scipy.stats import mannwhitneyu, wilcoxon
O=P.Path(sys.argv[1]);m=pd.read_csv(O/'02_unified_7637_signal_matrix.csv',low_memory=False).set_index('SignalID');l=pd.read_csv(O/'04_unique_observed_trade_ledger.csv').set_index('SignalID');long=pd.read_csv(O/'03_run_trade_ledger.csv');r36=pd.read_csv(O/'06_r36_run_ledger.csv');a=m.join(l[['Win','Stop','Complete','ClassConflict']]);a['dt']=pd.to_datetime(a.SignalTime,format='%Y.%m.%d %H:%M:%S')
a['session_bin']=(a.dt.dt.hour//6).astype(int)
# derive exact pivot geometry from gate key, not outcome. Price normalized by ATR, signed by trade.
def geom(s):
 parts=s.split(';');assert len(parts)==3
 w=[p.split('=',1)[1].split('|') for p in parts];times=[pd.Timestamp(i[0].replace('.','-')) for i in w];prices=[float(i[1]) for i in w];rs=[float(i[2]) for i in w]
 return [(times[1]-times[0]).total_seconds()/60,(times[2]-times[1]).total_seconds()/60,prices[2]-prices[0],rs[2]-rs[0]]
a[['p12_min','p23_min','p13_price','p13_rsi']]=pd.DataFrame(list(map(geom,a.PivotKeys)),index=a.index)
a['pivot_span']=a.p12_min+a.p23_min;a['pivot_gap_ratio']=a.p12_min/a.p23_min;a['pivot_price_ATR']=a.p13_price/a.ATR_M1*np.where(a.Direction=='BUY',1,-1);a['pivot_rsi_dir']=a.p13_rsi*np.where(a.Direction=='BUY',1,-1)
a['log_ATR']=np.log(a.ATR_M1.where(a.ATR_M1.gt(0)));a['log_Dbps']=np.log(a.S4_PreEntry_D_bps.where(a.S4_PreEntry_D_bps.gt(0)));a['log_span']=np.log(a.pivot_span.where(a.pivot_span.gt(0)));a['log_gap_ratio']=np.log(a.pivot_gap_ratio.where(a.pivot_gap_ratio.gt(0)))
# validity mask; raw values preserved in matrix, only valid entries used here.
for col,flag in [('S7_EMAs_Ag24','S7_EMAs_Valid'),('S7_HTF_PriceAgEMA200','S7_HTF_E200_Valid'),('S7_Gann_HTF4_Aligned','S7_Gann_HTF4_Valid'),('S4_M30_ADXSlope5','S4_M30_Valid'),('S4_M15_ADX_AgainstOnly','S4_M15_Valid'),('DI_AgainstCount','DI_Valid'),('S11_M5_AgEMA200_ATR','S11_M5_E200_Valid')]:a[col]=a[col].where(a[flag].eq(1))
match=['log_ATR','log_Dbps','log_span','log_gap_ratio','pivot_price_ATR','pivot_rsi_dir','S7_HTF_PriceAgEMA200','DI_AgainstCount','S7_EMAs_Ag24','S4_M30_ADXSlope5']
wins=a[a.Win.eq(True)&a.Complete.eq(True)&~a.ClassConflict.eq(True)].copy();stops=a[a.Stop.eq(True)&a.Complete.eq(True)&~a.ClassConflict.eq(True)].copy()
iqr=wins[match].quantile(.75)-wins[match].quantile(.25);assert (iqr>0).all()
pairs=[]
for sid,s in stops.iterrows():
 valid=[c for c in match if pd.notna(s[c])];assert len(valid)>=8
 d=wins[wins.Direction.eq(s.Direction)&wins.session_bin.eq(s.session_bin)].copy();d['timegap_days']=(d['dt']-s['dt']).abs().dt.total_seconds()/86400;d=d[d.timegap_days.le(730)].dropna(subset=valid)
 fallback=False
 if len(d)<10:
  fallback=True;d=wins[wins.Direction.eq(s.Direction)&wins.session_bin.eq(s.session_bin)].copy();d['timegap_days']=(d['dt']-s['dt']).abs().dt.total_seconds()/86400;d=d.dropna(subset=valid)
 d['dist']=np.sqrt((((d[valid]-s[valid].astype(float))/iqr[valid])**2).mean(axis=1)+(d.timegap_days/730)**2)
 for rank,(wid,w) in enumerate(d.sort_values(['dist','timegap_days']).head(10).iterrows(),1):
  p=dict(StopSignalID=sid,WinSignalID=wid,Rank=rank,Distance=w.dist,DaysApart=w.timegap_days,Fallback=fallback,ValidMatchFeatures=len(valid),MissingStopMatchFeatures='|'.join(set(match)-set(valid)),Direction=s.Direction,SessionBin=s.session_bin)
  p.update({f'Stop_{c}':s[c] for c in match});p.update({f'Win_{c}':w[c] for c in match});pairs.append(p)
p=pd.DataFrame(pairs);p.to_csv(O/'13_stop_matched_wins.csv',index=False)
# descriptive closed signal-time indicators across 6 TFs, Gann; raw signal timestamps already joined
features=['ATR_M1','S4_PreEntry_D_bps','RSI_M5_Slope5','DI_AgainstCount','S7_EMAs_Ag24','S7_HTF_PriceAgEMA200','S7_Gann_HTF4_Aligned','S4_M15_ADX_AgainstOnly','S4_M30_ADXSlope5','S11_M5_AgEMA200_ATR','pivot_span','pivot_gap_ratio','pivot_price_ATR','pivot_rsi_dir']
direction=np.where(a.Direction.eq('BUY'),1,-1)
for tf in ['CURRENT','M5','M15','M30','H1','H4']:
 k='R34signal_PERIOD_'+tf+'_';valid=a[k+'CoreReadOK'].eq(True)&a[k+'TimeOK'].eq(True)
 for f in ['RSI','ATR','ADX','DIPlus','DIMinus','EMA20','EMA50','EMA100','EMA200','BBUpper','BBLower']:
  a[k+f]=pd.to_numeric(a[k+f],errors='coerce').where(valid)
 a[k+'DI_dir']=(a[k+'DIPlus']-a[k+'DIMinus'])*direction
 a[k+'RSI_dir']=(a[k+'RSI']-50)*direction
 a[k+'EMA200_dist_dir_ATR']=(a[k+'Close']-a[k+'EMA200'])*direction/a[k+'ATR'].where(a[k+'ATR'].gt(0))
 a[k+'BB_width_ATR']=(a[k+'BBUpper']-a[k+'BBLower'])/a[k+'ATR'].where(a[k+'ATR'].gt(0))
 features += [k+x for x in ['ADX','ATR','DI_dir','RSI_dir','EMA200_dist_dir_ATR','BB_width_ATR']]
 t='M1' if tf=='CURRENT' else tf;s='Gann6_'+t+'_';v=a[s+'Valid'].eq(1)
 a[s+'Aligned']=np.where(v,np.where(a[s+'PrimaryFanBullish'].eq(1)==a.Direction.eq('BUY'),1,0),np.nan)
 a[s+'SignedDistanceDir']=pd.to_numeric(a[s+'SignedDistance1x1ATR'],errors='coerce').where(v)*direction
 features += [s+'Aligned',s+'SignedDistanceDir']
# RX closed entry snapshots only; explicit separate timing, not matching inputs
for tf in ['M1','M5','M15','M30','H1','H4']:
 k='RX_'+tf+'_';valid=a[k+'Valid'].eq(1)&a[k+'Shift'].eq(1)&a[k+'Forming'].eq(0)
 for f in ['CCI','MACD_Hist','Stoch_K','Stoch_D','WPR','BB_Width_ATR','BB_Position','RSI','ADX']:
  col=k+f
  if col in a:
   a[col]=pd.to_numeric(a[col],errors='coerce').where(valid)
   features.append(col)
rows=[]
for col in features:
 x=a.loc[stops.index,col].dropna();y=a.loc[wins.index,col].dropna();matched=[]
 for sid,k in p.groupby('StopSignalID'):
  if pd.notna(a.at[sid,col]):
   v=pd.to_numeric(a.loc[k.WinSignalID,col],errors='coerce').dropna()
   if len(v):matched.append((a.at[sid,col],v.median()))
 b=np.array(matched,dtype=float).reshape(-1,2);u=float(mannwhitneyu(x,y).statistic/(len(x)*len(y))) if len(x) and len(y) else np.nan
 rows.append(dict(Feature=col,Timing='ENTRY_SNAPSHOT_DESCRIPTIVE' if col.startswith('RX_') else 'PRE_ENTRY',StopN=len(x),WinN=len(y),StopMedian=x.median(),WinMedian=y.median(),AUC=u,MatchedPairs=len(b),MatchedMedianDelta=np.median(b[:,0]-b[:,1]) if len(b) else np.nan,MatchedWinMedian=np.median(b[:,1]) if len(b) else np.nan))
pd.DataFrame(rows).to_csv(O/'14_stop_feature_comparison.csv',index=False)
# each stop with named features and matched medians. Regime definitions frozen as descriptive, not candidate rules.
rows=[]
for sid,s in stops.iterrows():
 k=p[p.StopSignalID.eq(sid)];r=r36[r36.SignalID.eq(sid)];trade=l.loc[sid]
 t=dict(SignalID=sid,SignalTime=s.SignalTime,Direction=s.Direction,Build=trade.Build,SetupID=trade.SetupID,MaxStep=trade.MaxStep,FinalProfit=trade.FinalProfit,R36Worst=r.MinGross.min(),R36Statuses='|'.join(sorted(set(r.Status))),Freed=bool(trade.R0Bypassed),InCON=int(s.S13_WouldPass_CON_B9_EMAGANN),InBAL=int(s.S13_WouldPass_BAL_B2_BOTH),InREC=int(s.S13_WouldPass_REC_D8_NO_BADSOFT),MatchN=len(k),MatchDistanceMedian=k.Distance.median(),StrictFullStack=bool(s.S7_EMAs_Ag24>=22 and s.S7_HTF_PriceAgEMA200==4 and s.S7_Gann_HTF4_Aligned==0),BroadOpposition=bool(s.S7_EMAs_Ag24>=21 and s.S7_Gann_HTF4_Aligned<=1),ToxicCore=bool(s.S4_M15_ADX_AgainstOnly>30 and s.S4_M30_ADXSlope5>.5))
 for c in features:
  t['Stop_'+c]=s[c] if c in s else a.at[sid,c]
  t['PeerMedian_'+c]=a.loc[k.WinSignalID,c].median()
 rows.append(t)
forensics=pd.DataFrame(rows);forensics.to_csv(O/'15_stop_forensics.csv',index=False)
f=forensics[forensics.SignalID.isin([1084,1861,1920,3444,6756,7088,7472])];f.to_csv(O/'16_resistant_stops.csv',index=False)
# 6TF rows for every stop: pre-entry indicators and raw snapshots for 10 peers
cols=['ADX','DI_dir','RSI_dir','EMA200_dist_dir_ATR','BB_width_ATR','ATR'];tfrows=[]
for sid in stops.index:
 k=p[p.StopSignalID.eq(sid)]
 for tf in ['CURRENT','M5','M15','M30','H1','H4']:
  q={'SignalID':sid,'TF':'M1' if tf=='CURRENT' else tf}
  for c in cols:
   col='R34signal_PERIOD_'+tf+'_'+c;q[c]=a.at[sid,col];q['PeerMedian_'+c]=a.loc[k.WinSignalID,col].median()
  tfrows.append(q)
pd.DataFrame(tfrows).to_csv(O/'17_stop_6tf_comparison.csv',index=False)
print('matched',len(p),'unique wins',p.WinSignalID.nunique(),'max reuse',p.WinSignalID.value_counts().max(),'fallback',p.Fallback.sum())
print('families',forensics[['StrictFullStack','BroadOpposition','ToxicCore','Freed']].sum().to_dict())
print('resistant',f[['SignalID','MaxStep','R36Worst','StrictFullStack','BroadOpposition','ToxicCore','Freed','Stop_S7_EMAs_Ag24','Stop_S7_HTF_PriceAgEMA200','Stop_S7_Gann_HTF4_Aligned','Stop_S4_M30_ADXSlope5','Stop_S4_M15_ADX_AgainstOnly','Stop_S11_M5_AgEMA200_ATR']].to_string(index=False))
old=set(long[long.Build.str.startswith('S11')].SignalID);new=set(long[long.Build.str.startswith('S13')].SignalID);print('new observed',sorted(new-old),l.loc[list(new-old),['Build','FinalProfit','FinalEvent']].to_dict('index'))
