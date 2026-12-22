import pandas as pd,numpy as np
from sklearn.metrics import roc_auc_score
d=pd.read_pickle('/workspace/work/audit/py/d.pkl')
fa=pd.read_csv('/workspace/work/audit/FAM_Stop_Atlas/factors.csv',encoding='utf-8-sig')
fa=fa.drop(columns=['D','H1di','RSISpread','PriceSpreadATR14','MinPromATR14'])
for c in fa.columns:
    if fa[c].dtype==object: fa[c]=fa[c].map({'True':1,'False':0})
d=d.merge(fa,on='SetupID',how='left')
d['hour']=d.t.dt.hour
d['spreadD']=d.SpreadPoints*0.01/d.D
feats=['D','absRSI','h1di','m15di','RSILag3','MinPromATR14','PriceSpreadATR14','Span','Gap12','Gap23','GapSymmetry','spreadD','M1_ATRRegime','H1_ATRRegime','M1_ADX','H1_ADX','M1_EMA200DistATR','H1_EMA200DistATR','hour','zone','z1','r23','prom3','gann','nAgainst','ndi','targetD','clv','bounce','return2','score','M1vol','M1adxs','M15adx','sym','slow','confirm','r50','late','crossgap','M1against','counter']
feats=[f for f in feats if f in d.columns]
tr=d[d.year<=2019]; te=d[d.year>=2020]
rows=[]
for f in feats:
    r={'feature':f}
    for o in ['s4','s5','stop']:
        a=tr[[f,o]].dropna(); b=te[[f,o]].dropna()
        if a[f].nunique()<2: continue
        au=roc_auc_score(a[o],a[f]); sgn=1 if au>=0.5 else -1
        r[o+'_tr']=round(max(au,1-au),3); r[o+'_te']=round(roc_auc_score(b[o],sgn*b[f]),3)
        r[o+'_dir']='+' if sgn>0 else '-'
    rows.append(r)
R=pd.DataFrame(rows).sort_values('s5_te',ascending=False); pd.set_option('display.width',250)
print(R.to_string(index=False)); R.to_csv('/workspace/work/audit/py/feature_auc.csv',index=False)
d.to_pickle('/workspace/work/audit/py/d2.pkl')
