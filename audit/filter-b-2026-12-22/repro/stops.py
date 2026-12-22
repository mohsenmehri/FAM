import pandas as pd,numpy as np
d=pd.read_pickle('/workspace/work/audit/py/d2.pkl')
at=pd.read_csv('/workspace/work/audit/FAM_Stop_Atlas/setups.csv',encoding='utf-8-sig')[['SetupID','night','mins','min5','maxLots','to5_loss_est']]
d=d.merge(at,on='SetupID')
s=d[d.stop]
print('stops',len(s),'net',s.netUSD.sum().round(1),'mean',s.netUSD.mean().round(1),'min',s.netUSD.min())
print(s.MaxStep.value_counts().sort_index().to_dict())
s['Dbin']=pd.cut(s.D,[0,1,3,4,100],right=False); print(s.Dbin.value_counts().sort_index().to_dict())
print('side',s.Direction.value_counts().to_dict(),'night',s.night.value_counts().to_dict())
print('stops with D>=4 by step',s[s.D>=4].MaxStep.value_counts().to_dict())
print('median min5->',s.min5.median(),'median total mins',s.mins.median())
print('stop rate given reached step5: base',round(100*d[d.s5].stop.mean(),1),'B',round(100*d[d.B&d.s5].stop.mean(),1))
print('by D band, P(stop|s5):',d[d.s5].groupby(pd.cut(d[d.s5].D,[0,1,2,3,100],right=False),observed=True).stop.agg(['count','mean']).round(3).to_dict())
print('Bstops'); print(d[d.B&d.stop][['SetupID','Direction','D','absRSI','h1di','MaxStep','netUSD','year']].to_string(index=False))
# matched winners
m=pd.read_csv('/workspace/work/audit/FAM_Stop_Atlas/matched.csv',encoding='utf-8-sig'); print(m.columns.tolist()[:12]); 
