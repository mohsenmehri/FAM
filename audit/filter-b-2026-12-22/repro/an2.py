import pandas as pd,numpy as np
d=pd.read_pickle('/workspace/work/audit/py/d.pkl')
rng=np.random.default_rng(20261222)
x=d[d.A0].reset_index(drop=True); n=956
st=x.stop.values; s5=x.s5.values; s4=x.s4.values; net=x.netUSD.values
R=20000; res=np.zeros((R,4))
for i in range(R):
    idx=rng.choice(len(x),n,replace=False); res[i]=[st[idx].sum(),s5[idx].mean()*100,s4[idx].mean()*100,net[idx].sum()]
B=d[d.B]
print('random 956 from D-band: P(stop<=6)=',(res[:,0]<=6).mean(),'P(r5<=2.82)=',(res[:,1]<=2.8243).mean(),'P(r4<=8.89)',(res[:,2]<=8.8913).mean(),'P(net>=1797)=',(res[:,3]>=1796.96).mean())
print('random median stop',np.median(res[:,0]),'net median',np.median(res[:,3]))
# from full base
x=d.reset_index(drop=True); st=x.stop.values; net=x.netUSD.values; s5=x.s5.values
res=np.zeros((R,3))
for i in range(R):
    idx=rng.choice(len(x),n,replace=False); res[i]=[st[idx].sum(),s5[idx].mean()*100,net[idx].sum()]
print('random 956 from all: P(stop<=6)=',(res[:,0]<=6).mean(),'P(r5<=2.82)',(res[:,1]<=2.8243).mean(),'P(net>=1797)',(res[:,2]>=1796.96).mean())
# bootstrap B net, by month block
B=B.copy(); B['ym']=B.t.dt.to_period('M')
months=B.ym.unique(); g=B.groupby('ym').netUSD.sum()
bs=[g.sample(len(g),replace=True,random_state=i).sum() for i in range(10000)]
print('B net month-bootstrap 95%CI',np.percentile(bs,[2.5,50,97.5]).round(0),'P(net<0)',np.mean(np.array(bs)<0))
# PF, wins
for k,m in [('base',d.SetupID>0),('B',d.B),('A0',d.A0)]:
    y=d[m].netUSD; print(k,'PF',round(y[y>0].sum()/-y[y<0].sum(),3),'avgwin',round(y[y>0].mean(),2),'avgloss',round(y[y<0].mean(),2),'winrate',round((y>0).mean()*100,2),'stops$',round(d[m&d.stop].netUSD.sum(),1),'non-stop$',round(d[m&~d.stop].netUSD.sum(),1))
# step5 non-stop outcome
for k,m in [('base',d.SetupID>0),('B',d.B)]:
    y=d[m]
    print(k, y.groupby('MaxStep').apply(lambda z: pd.Series(dict(n=len(z),stop=z.stop.sum(),net=z.netUSD.sum().round(1),avg=z.netUSD.mean().round(2)))).to_string())
