#!/usr/bin/env python3
"""Independent geometry and chronological state-transition verification of Stage38 emissions."""
import csv,glob,math,sys,json,hashlib
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import pandas as pd
raw,signalfile,statsfile,output=sys.argv[1:]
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
def vline(x,i,j,bull,tol):
    u,v=x[i],x[j]
    for k in range(i+1,j):
        a=x[k];b=u+(v-u)*(k-i)/(j-i)
        z=cmp(a,b-tol if bull else b+tol)
        if z<0 if bull else z>0:return False
    return True
stats={x['Variant']:x for x in csv.DictReader(open(statsfile))}
last={};counts=Counter();emissions=Counter();maxscore=0.;errors=[]
def verify(w,check_state=True):
    global maxscore
    v=stats[w['Variant']];bull=w['Side']=='BUY';sg=1 if bull else -1;x=l if bull else h
    i=int(w['RefIndex']);p=[int(w['P'+str(j)+'Index']) for j in range(1,4)];rp=[int(w['R'+str(j)+'Index']) for j in range(1,4)]
    active=int(w['ActiveEnd']);key=(w['Variant'],w['Side'])
    if check_state and key in last and active!=last[key]:raise ValueError('active transition')
    if not (active<p[0]<p[1]<p[2]==i-1 and rp[0]<rp[1]<rp[2]<=p[2] and 0<=i-rp[0]<2000):raise ValueError('chronology')
    if not all(0<=a-b<=int(v['Match']) for a,b in zip(p,rp)):raise ValueError('pair lag')
    if datetime.fromtimestamp(e[i],timezone.utc).strftime('%Y.%m.%d %H:%M:%S')!=w['BarTime']:raise ValueError('time')
    if datetime.fromtimestamp(e[i+1],timezone.utc).strftime('%Y.%m.%d %H:%M:%S')!=w['Boundary']:raise ValueError('boundary')
    if abs(atr[i]-float(w['ATR14']))>1e-9:raise ValueError('ATR')
    for j,(a,b) in enumerate(zip(p,rp),1):
        if not pivot(x,a,bull) or not pivot(r,b,bull):raise ValueError('pivot')
        if any(pivot(r,z,bull) for z in range(b+1,a+1)):raise ValueError('latest RSI')
        if float(w[f'P{j}Price'])!=x[a] or abs(float(w[f'P{j}RSI'])-r[b])>1e-9:raise ValueError('pivot value')
        if datetime.fromtimestamp(e[a],timezone.utc).strftime('%Y.%m.%d %H:%M:%S')!=w[f'P{j}Time'] or datetime.fromtimestamp(e[b],timezone.utc).strftime('%Y.%m.%d %H:%M:%S')!=w[f'R{j}Time']:raise ValueError('pivot time')
    a,b,cc=p;aa,bb,rr=rp
    if cc-a>int(v['MaxSpan']) or not all(int(v['MinGap'])<=g<=150 for g in (b-a,cc-b)):raise ValueError('span/gap')
    if sg*cmp(x[cc],x[a])>=0 or sg*cmp(r[rr],r[aa])<=0:raise ValueError('endpoint')
    if sg*cmp(x[b],x[a])>0 or sg*cmp(x[cc],x[b])>0 or sg*cmp(r[bb],r[aa])<0 or sg*cmp(r[rr],r[bb])<0:raise ValueError('segment')
    tol=atr[i]*float(v['LineATR'])
    if not(vline(x,a,b,bull,tol) and vline(x,b,cc,bull,tol) and vline(r,aa,bb,bull,0) and vline(r,bb,rr,bull,0)):raise ValueError('line')
    prom=[]
    for j in p:
        z=(min(max(h[j-3:j]),h[j+1])-l[j]) if bull else h[j]-max(min(l[j-3:j]),l[j+1])
        prom.append(max(0,z)/atr[i])
    clamp=lambda z:max(0,min(1,z))
    mp=min(prom);amp=abs(x[cc]-x[a])/atr[i];ra=abs(r[rr]-r[aa]);sym=min(b-a,cc-b)/max(b-a,cc-b)
    score=28*clamp(amp/2)+22*clamp(ra/20)+22*clamp(mp/2)+17*sym+11*clamp(((50-r[rr]) if bull else (r[rr]-50))/25)
    delta=abs(score-float(w['Score']));maxscore=max(maxscore,delta)
    if delta>1e-9 or abs(mp-float(w['MinProm']))>1e-9:raise ValueError('score')
    if not 1<=int(w['ChosenRank'])<=int(w['EligibleTriples']):raise ValueError('rank')
    if check_state:last[key]=cc
seen=set();first=None
with open(signalfile) as f:
    for w in csv.DictReader(f):
        if first is None:first=w.copy()
        key=(w['Variant'],w['BarTime'],w['Side'])
        assert key not in seen;seen.add(key)
        try:verify(w);counts[w['Variant']]+=1;emissions[w['Variant']]+=int(w['Emitted'])
        except ValueError as ex:errors.append(dict(key=key,error=str(ex)))
for v,s in stats.items():
    assert counts[v]==int(s['OutputRows']) and emissions[v]==int(s['Emitted']),(v,counts[v])
controls={}
for field,value in [('P3Index','1'),('R1Index','1'),('Score','999'),('BarTime','2000.01.01 00:00:00')]:
    m=first.copy();m[field]=value
    old=maxscore
    try:verify(m,False);controls[field]=False
    except ValueError:controls[field]=True
    maxscore=old
assert all(controls.values())
report=dict(rows=len(seen),checks_by_variant=dict(counts),failures=len(errors),errors=errors[:20],max_score_abs_diff=maxscore,negative_controls=controls,scope='Every emitted or suppressed candidate: independent OHLC geometry/RSI/ATR, score, next boundary, latest confirmed pivot, and chronological ActiveEnd transitions after first captured event. Not independent enumeration of nonselected candidates or MT5 execution.')
Path(output).write_text(json.dumps(report,indent=2)+'\n')
print(report);assert not errors
