import pandas as pd,numpy as np,itertools
d=pd.read_pickle('/workspace/work/audit/py/d.pkl')
grid=list(itertools.product([0,0.75,1,1.25,1.5],[2.5,3,3.5,4,99],[0,5,8,10,12,15],['none','or','and'],[False,True]))
def mask(x,p):
    dmin,dmax,r,h,lag=p
    m=(x.D>=dmin)&(x.D<dmax)
    rs=x.absRSI>=r if r>0 else pd.Series(True,index=x.index)
    hh=x.h1di>0
    if h=='none': c=rs
    elif h=='or': c=(rs|hh) if r>0 else rs
    else: c=rs&hh
    m=m&c
    if lag: m=m&(x.RSILag3==0)
    return m
Bp=(1,3,10,'or',True)
out=[]
for Y in range(2017,2026):
    tr=d[d.year<Y]; te=d[d.year==Y]
    best=None
    for p in grid:
        m=mask(tr,p)
        if m.sum()<0.15*len(tr): continue
        sc=tr[m].netUSD.sum()   # objective: total training net
        if best is None or sc>best[0]: best=(sc,p)
    p=best[1]; m=mask(te,p); mb=mask(te,Bp); ma0=(te.D>=1)&(te.D<3)
    f=lambda z:(len(z),int(z.stop.sum()),round(100*z.s5.mean(),2) if len(z) else 0,round(z.netUSD.sum(),1))
    out.append(dict(year=Y,chosen=str(p),**{f'base_{k}':v for k,v in zip(['n','stop','r5','net'],f(te))},**{f'wf_{k}':v for k,v in zip(['n','stop','r5','net'],f(te[m]))},**{f'B_{k}':v for k,v in zip(['n','stop','r5','net'],f(te[mb]))},**{f'D_{k}':v for k,v in zip(['n','stop','r5','net'],f(te[ma0]))}))
o=pd.DataFrame(out); pd.set_option('display.width',250); print(o.to_string())
print(o[[c for c in o.columns if c.endswith('_net') or c.endswith('_stop') or c.endswith('_n')]].sum())
o.to_csv('/workspace/work/audit/py/wf.csv',index=False)
# annual stability of B vs base
y=d.groupby('year').apply(lambda z: pd.Series(dict(n=len(z),stop=z.stop.sum(),r4=round(100*z.s4.mean(),1),r5=round(100*z.s5.mean(),1),net=round(z.netUSD.sum()),Bn=z.B.sum(),Bstop=(z.B&z.stop).sum(),Br4=round(100*z[z.B].s4.mean(),1),Br5=round(100*z[z.B].s5.mean(),1),Bnet=round(z[z.B].netUSD.sum()),Dn=z.A0.sum(),Dstop=(z.A0&z.stop).sum(),Dnet=round(z[z.A0].netUSD.sum()))))
print(y.to_string()); y.to_csv('/workspace/work/audit/py/year.csv')
