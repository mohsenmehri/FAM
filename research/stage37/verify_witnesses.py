#!/usr/bin/env python3
"""Independent geometric verification of every selected witness; state metadata is observer evidence."""
import csv,glob,math,sys,json,hashlib
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import pandas as pd
raw,wfile,output=sys.argv[1:]
d=pd.concat([pd.read_csv(p,usecols=['epoch','high','low','close']) for p in sorted(glob.glob(raw+'/XAUUSD_M1_20[12][0-9].csv'))],ignore_index=True)
assert len(d)==4132998 and np.all(np.diff(d.epoch.to_numpy())>0)
h,l,c,e=(d[k].to_numpy().tolist() for k in ('high','low','close','epoch'))
del d
r=[float('nan')]*len(c);atr=r.copy();u=v=t=0.;alpha=1./14
for i in range(len(c)):
    tr=h[i]-l[i] if not i else max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1]))
    if i<14:
        t+=tr
        if i==13:t/=14
    else:t=alpha*tr+(1-alpha)*t
    if i>=13:atr[i]=t
    if not i:continue
    ch=c[i]-c[i-1];up=max(ch,0.);dn=max(-ch,0.)
    if i<=14:
        u+=up;v+=dn
        if i==14:u/=14;v/=14
    else:u=alpha*up+(1-alpha)*u;v=alpha*dn+(1-alpha)*v
    if i>=14:r[i]=100 if v==0 else 0 if u==0 else 100-100/(1+u/v)
def q(x):
    a=x*1e9;b=math.floor(a);return b+(a-b>=.5)
def cmp(x,y):return (q(x)>q(y))-(q(x)<q(y))
def pivot(x,i,bull):
    if i<3 or not math.isfinite(x[i]):return False
    for j in range(i-3,i+2):
        if j==i:continue
        if not math.isfinite(x[j]):return False
        z=cmp(x[j],x[i])
        if (z<0 if bull else z>0) or (z==0 and j>i):return False
    return True
def line(x,i,j,bull):
    u,v=x[i],x[j];m=0
    for k in range(i+1,j):
        a=x[k];b=u+(v-u)*(k-i)/(j-i);z=cmp(a,b)
        if z<0 if bull else z>0:m=max(m,abs(a-b))
    return m
counts=Counter();bad=[];first=None;maxdelta=0;seen=set()
def verify(w):
    global maxdelta
    i=int(w['RefIndex']);p=[int(w['P'+str(j)]) for j in range(1,4)];rp=[int(w['R'+str(j)]) for j in range(1,4)]
    bull=w['Side']=='BUY';sg=1 if bull else -1;x=l if bull else h
    if not (p[0]<p[1]<p[2]==i-1 and rp[0]<rp[1]<rp[2]<=p[2] and all(a<=b for a,b in zip(rp,p)) and i-rp[0]<2000):raise ValueError('chronology')
    if datetime.fromtimestamp(e[i],timezone.utc).strftime('%Y.%m.%d %H:%M:%S')!=w['BarTime']:raise ValueError('time')
    if abs(atr[i]-float(w['ATR14']))>1e-9:raise ValueError('ATR')
    for a,b in zip(p,rp):
        if not pivot(x,a,bull) or not pivot(r,b,bull):raise ValueError('pivot')
        if any(pivot(r,z,bull) for z in range(b+1,a+1)):raise ValueError('not latest RSI')
    fail={}
    def mark(cond,name,mag):
        if cond:fail[name]=max(0,mag)
    active=int(w['ActiveEnd']);a,b,cc=p;aa,bb,rr=rp
    if p[0]-rp[0]>3 or p[1]-rp[1]>3:raise ValueError('previous pair lag')
    mark(cc-rr>3,'MATCH_LAG',cc-rr-3)
    mark(a<=active,'ACTIVE_END',active-a+1)
    mark(cc-a>90,'SPAN',cc-a-90)
    mark(sg*cmp(x[cc],x[a])>=0,'END_PRICE',sg*(x[cc]-x[a])/atr[i])
    mark(sg*cmp(r[rr],r[aa])<=0,'END_RSI',sg*(r[aa]-r[rr]))
    for name,g in [('GAP12',b-a),('GAP23',cc-b)]:mark(not 8<=g<=150,name,max(8-g,g-150))
    mark(sg*cmp(x[b],x[a])>0 or sg*cmp(x[cc],x[b])>0,'SEG_PRICE',max(sg*(x[b]-x[a]),sg*(x[cc]-x[b]))/atr[i])
    mark(sg*cmp(r[bb],r[aa])<0 or sg*cmp(r[rr],r[bb])<0,'SEG_RSI',max(sg*(r[aa]-r[bb]),sg*(r[bb]-r[rr])))
    v=max(line(x,a,b,bull),line(x,b,cc,bull));mark(v>0,'LINE_PRICE',v/atr[i])
    v=max(line(r,aa,bb,bull),line(r,bb,rr,bull));mark(v>0,'LINE_RSI',v)
    if set(fail)!={w['Family']}:raise ValueError(str(fail))
    delta=abs(fail[w['Family']]-float(w['MinMagnitude']));maxdelta=max(maxdelta,delta)
    if delta>1e-9:raise ValueError('magnitude')
with open(wfile) as f:
    for w in csv.DictReader(f):
        if first is None:first=w.copy()
        k=(w['BarTime'],w['Side'],w['Family'])
        if k in seen:raise ValueError('duplicate witness')
        seen.add(k)
        try:verify(w);counts[w['Family']]+=1
        except ValueError as ex:bad.append(dict(key=k,error=str(ex)))
valid_maxdelta=maxdelta
controls={}
for field,value in [('Family','GAP12'),('MinMagnitude','999999'),('P3','1'),('BarTime','2000.01.01 00:00:00')]:
    mutated=first.copy();mutated[field]=value
    try:verify(mutated);controls[field]=False
    except ValueError:controls[field]=True
assert all(controls.values())
report=dict(negative_controls=controls,witnesses=len(seen),checked_by_family=dict(counts),failed=len(bad),max_magnitude_abs_diff=valid_maxdelta,errors=bad[:20],scope='local geometry, exact pivot and latest RSI, causal timing, one failure; ActiveEnd/state membership from frozen observer')
Path(output).write_text(json.dumps(report,indent=2)+'\n')
print(report);assert not bad
