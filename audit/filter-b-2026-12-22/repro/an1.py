import pandas as pd,numpy as np
from scipy.stats import fisher_exact
d=pd.read_pickle('/workspace/work/audit/py/d.pkl')
def st(m):
    x=d[m];return pd.Series(dict(n=len(x),r4=100*x.s4.mean(),r5=100*x.s5.mean(),stop=int(x.stop.sum()),rst=100*x.stop.mean(),net=x.netUSD.sum(),avg=x.netUSD.mean()))
rows={}
rows['Baseline']=st(d.SetupID>0)
rows['D 1-3 only']=st(d.A0)
rows['RSI>=10 only']=st(d.r10)
rows['H1DI only']=st(d.h1ok)
rows['Lag3=0 only']=st(d.RSILag3==0)
rows['RSI|H1 (no D)']=st(d.r10|d.h1ok)
rows['D & RSI']=st(d.A0&d.r10)
rows['D & H1']=st(d.A0&d.h1ok)
rows['D & lag0']=st(d.A0&(d.RSILag3==0))
rows['A = D&(RSI|H1)']=st(d.A)
rows['B']=st(d.B)
rows['D<3 only']=st(d.D<3)
rows['D>=1 only']=st(d.D>=1)
T=pd.DataFrame(rows).T.round(2); print(T.to_string()); T.to_csv('/workspace/work/audit/py/exp_table.csv')
# D bins
d['Dbin']=pd.cut(d.D,[0,0.5,0.75,1,1.5,2,2.5,3,4,100],right=False)
print(d.groupby('Dbin',observed=True).apply(lambda x:pd.Series(dict(n=len(x),r4=100*x.s4.mean(),r5=100*x.s5.mean(),stop=x.stop.sum(),net=x.netUSD.sum(),avg=x.netUSD.mean()))).round(2).to_string())
d['Rbin']=pd.cut(d.absRSI,[0,3,5,8,10,12,15,20,100],right=False)
print(d.groupby('Rbin',observed=True).apply(lambda x:pd.Series(dict(n=len(x),r4=100*x.s4.mean(),r5=100*x.s5.mean(),stop=x.stop.sum(),net=x.netUSD.sum()))).round(2).to_string())
print(d.groupby(d.RSILag3,observed=True).apply(lambda x:pd.Series(dict(n=len(x),r4=100*x.s4.mean(),r5=100*x.s5.mean(),stop=x.stop.sum(),net=x.netUSD.sum()))).round(2).to_string())
d['H1bin']=pd.cut(d.h1di,[-100,-10,-5,0,5,10,100])
print(d.groupby('H1bin',observed=True).apply(lambda x:pd.Series(dict(n=len(x),r4=100*x.s4.mean(),r5=100*x.s5.mean(),stop=x.stop.sum(),net=x.netUSD.sum()))).round(2).to_string())
# within D band marginal tests
x=d[d.A0]
for c,m in [('r10',x.r10),('h1ok',x.h1ok),('lag0',x.RSILag3==0)]:
    for o in ['s4','s5','stop']:
        a=[[ (m&x[o]).sum(), (m&~x[o]).sum()],[(~m&x[o]).sum(),(~m&~x[o]).sum()]]
        print('withinD',c,o,'in',round(100*x[m][o].mean(),2),'out',round(100*x[~m][o].mean(),2),'p2',round(fisher_exact(a)[1],4))
# B vs A-not-B
x=d[d.A]; m=x.RSILag3==0
for o in ['s4','s5','stop']:
    a=[[ (m&x[o]).sum(), (m&~x[o]).sum()],[(~m&x[o]).sum(),(~m&~x[o]).sum()]]
    print('lag within A',o,round(100*x[m][o].mean(),2),round(100*x[~m][o].mean(),2),'p2',round(fisher_exact(a)[1],4),'net in/out',x[m].netUSD.sum().round(1),x[~m].netUSD.sum().round(1))
