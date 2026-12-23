"""04: indicator evolution from step 1 to 5 (PositionOpenDataset, indicator shift=1 at each fill).
(a) medians per step split by outcome group; (b) conditional AUC at step k for 'reaches step k+1' and 'STOP';
(c) change vs step1 features.  Outputs out/step_evolution_medians.csv, out/step_conditional_auc.csv"""
import pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
P=pd.read_csv('data/csv/PositionOpenDataset_XAUUSD.csv',encoding='utf-8-sig',skiprows=1,low_memory=False)
M=pd.read_parquet('out/master_aug.parquet')[['SetupID','MaxStep','stop','is_buy','D','year','FinalProfit']]
P=P.merge(M,on='SetupID',how='left')
sgn=np.where(P.is_buy==1,1,-1)
tfs=['M1','M5','M15','M30','H1','H4']
feat=[]
for tf in tfs:
    P[f'{tf}_RSI_dir']=np.where(P.is_buy==1,P[f'{tf}_RSI'],100-P[f'{tf}_RSI'])
    P[f'{tf}_EMA200_dir']=P[f'{tf}_EMA200_DIST_ATR']*sgn
    P[f'{tf}_EMA200Slope_dir']=P[f'{tf}_EMA200_SLOPE5_ATR']*sgn
    P[f'{tf}_DI_aligned']=P[f'{tf}_DI_SIGNED']*sgn if f'{tf}_DI_SIGNED' in P else np.nan
    P[f'{tf}_CCI_dir']=P[f'{tf}_CCI']*sgn
    P[f'{tf}_MACDh_dir']=P[f'{tf}_MACD_HIST']*sgn/P[f'{tf}_ATR']
    P[f'{tf}_BBpos_dir']=np.where(P.is_buy==1,P[f'{tf}_BB_POSITION'],1-P[f'{tf}_BB_POSITION'])
    P[f'{tf}_Stoch_dir']=np.where(P.is_buy==1,P[f'{tf}_STOCH_K'],100-P[f'{tf}_STOCH_K'])
    P[f'{tf}_ROC10_dir']=P[f'{tf}_ROC10_ATR']*sgn
    feat+= [f'{tf}_{c}' for c in ['RSI_dir','ADX','EMA200_dir','EMA200Slope_dir','DI_aligned','CCI_dir','MACDh_dir','BBpos_dir','Stoch_dir','ROC10_dir','ATR_REGIME','BB_WIDTH_ATR']]
feat+=['MinutesSincePrevStep','SignalAgeMinutes','AdverseFillVsPlannedATR','FillBarATRNorm','FillBarTickVolumeZ20','RangePositionLastN','SweepDepthATR','DistToPriorDayHighATR','DistToPriorDayLowATR','MTF_EMA200_Align','MTF_DI_Align']
P['group']=np.select([P.stop==1,P.MaxStep>=5,P.MaxStep==4],['STOP','S5_recovered','S4_max'],'S1-3')
med=P.groupby(['StepNo','group'])[feat].median().reset_index(); med.to_csv('out/step_evolution_medians.csv',index=False)
rows=[]
for k in [2,3,4]:
    Q=P[P.StepNo==k]
    for tgt,y in [('next_step',(Q.MaxStep>k).astype(int)),('stop',Q.stop)]:
        for f in feat:
            x=Q[f].astype(float); ok=x.notna()
            if ok.sum()<100 or y[ok].sum()<10 or (1-y[ok]).sum()<10: continue
            a=roc_auc_score(y[ok],x[ok])
            # time stability: early vs late halves
            e=ok&(Q.year<=2019); l=ok&(Q.year>=2020)
            ae=roc_auc_score(y[e],x[e]) if y[e].nunique()==2 else np.nan
            al=roc_auc_score(y[l],x[l]) if y[l].nunique()==2 else np.nan
            rows.append(dict(at_step=k,target=tgt,feature=f,n=int(ok.sum()),pos=int(y[ok].sum()),auc=a,auc_2014_19=ae,auc_2020_26=al,strength=abs(a-.5),stable=int(np.sign(ae-.5)==np.sign(al-.5))))
A=pd.DataFrame(rows).sort_values(['at_step','target','strength'],ascending=[True,True,False])
A.to_csv('out/step_conditional_auc.csv',index=False)
for k in [3,4]:
  for t in ['next_step','stop']:
    print(k,t); print(A[(A.at_step==k)&(A.target==t)&(A.stable==1)].head(10).to_string())
# evolution of key indicator across steps (all setups reaching step5 vs reaching step2 but recovering at 2)
key=['M5_RSI_dir','M15_RSI_dir','H1_RSI_dir','M15_ADX','H1_ADX','M15_EMA200_dir','H1_EMA200_dir','M15_DI_aligned','H1_DI_aligned','MinutesSincePrevStep']
print(med[med.group.isin(['STOP','S5_recovered','S1-3'])][['StepNo','group']+key].to_string())
