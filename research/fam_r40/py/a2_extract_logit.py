"""Re-run Agent-2 r04._fit_is_mtf_risk_score exactly (same features, IS<=2019, mean/std, clip +-5, statsmodels Logit)
and export coefficients + quantile thresholds q72/q52/q32 for F06/F12/F17. Also F08/F18 BadFlags."""
import pandas as pd, numpy as np, statsmodels.api as sm, json, sys
sys.path.insert(0,'/workspace/work/a2')
from r00_common_loader import read_smart_csv
import pathlib
R=pathlib.Path('/workspace/work/famres/data/csv')
feat=read_smart_csv(R/'RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv'); lbl=read_smart_csv(R/'RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv')
df=feat.merge(lbl.drop(columns=[c for c in ['RunID','PositionID','Step1FillTime'] if c in lbl]),on='SetupID',how='inner'); assert len(df)==6341
df['Year']=pd.to_datetime(df.Step1FillTime,format='%Y.%m.%d %H:%M:%S').dt.year
df['IsStep4Plus']=(df.ReachedStep4==1).astype(int)
sg=np.where(df.Direction=='BUY',1.0,-1.0)
df['D']=pd.to_numeric(df.ATRDistance,errors='coerce'); df['D_bps']=1e4*df.D/df.FillPrice
df['M15_RSI_Signed']=sg*(pd.to_numeric(df.M15_RSI,errors='coerce')-50); df['M30_CCI_Signed']=sg*pd.to_numeric(df.M30_CCI,errors='coerce')
df['M15_BBPos_Signed']=sg*(pd.to_numeric(df.M15_BB_Position,errors='coerce')-0.5); df['M1_EMA200Dist_Signed']=sg*pd.to_numeric(df.M1_EMA200DistATR,errors='coerce')
feats=["M15_RSI_Signed","M30_CCI_Signed","M15_BBPos_Signed","DI_AgainstCount","M1_EMA200Dist_Signed","log_Dbps"]
df['log_Dbps']=np.log(np.clip(df.D_bps.values,0.5,None))
is_m=df.Year<=2019
mu={c:float(df.loc[is_m,c].mean()) for c in feats}; sd={c:max(float(df.loc[is_m,c].std()),1e-6) for c in feats}
def X(sub):
    x=pd.DataFrame({'const':1.0},index=sub.index)
    for c in feats: x[c]=np.clip((sub[c].fillna(mu[c]).values-mu[c])/sd[c],-5,5)
    return x
mdl=sm.Logit(df.loc[is_m,'IsStep4Plus'].values.astype(float),X(df.loc[is_m])).fit(disp=False,maxiter=100)
p=mdl.predict(X(df)).values
q={k:float(np.quantile(p[is_m.values],v)) for k,v in {'F06_q72':0.72,'F12_q52':0.52,'F17_q32':0.32}.items()}
out=dict(features=feats,mu=mu,sd=sd,coef={k:float(v) for k,v in mdl.params.items()},thresholds=q,n_is=int(is_m.sum()),
         is_nan_counts={c:int(df.loc[is_m,c].isna().sum()) for c in feats})
bad=((df.M15_RSI_Signed<-15).astype(int)+(df.M30_CCI_Signed<-120).astype(int)+(df.M15_BBPos_Signed<-0.38).astype(int)+(df.DI_AgainstCount>=5).astype(int)+(df.TrendAgainstCount>=4).astype(int))
m={'F06':p<=q['F06_q72'],'F12':p<=q['F12_q52'],'F17':p<=q['F17_q32'],
   'F08':(df.D_bps>=4.2)&(df.D_bps<=20)&(bad<=3),'F18':(df.D_bps>=4.5)&(df.D_bps<=20)&(bad<=1),'F02':(df.D_bps>=4)&(df.D_bps<=20)}
out['full_sample_keep_n']={k:int(v.sum()) for k,v in m.items()}
json.dump(out,open('a2_logit_params.json','w'),indent=1,default=float)
pd.DataFrame({'SetupID':df.SetupID,'risk_p':p,'bad':bad,'D_bps':df.D_bps,**{k:v.astype(int) for k,v in m.items()}}).to_csv('a2_reference_scores.csv',index=False)
print(json.dumps(out,indent=1,default=float))
