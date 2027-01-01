import csv,json,sys,hashlib,statistics,re
from pathlib import Path
from collections import Counter,defaultdict
base=Path(sys.argv[1]); dest=Path(sys.argv[2]);dest.mkdir(exist_ok=True)
def read(n):
    with (base/n).open() as f:return list(csv.DictReader(f))
def write(n,rows):
    with (dest/n).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
w=read('witnesses.csv'); p=read('pivot_year.csv'); a=read('generated.csv')
keys=lambda r:(r['BarTime'],r['Side'])
cores={keys(r):r for r in a if r['Rank']=='1'}
assert len(cores)==7637
for r in w:
    assert int(r['HasCore'])==(keys(r) in cores)
    assert int(r['OppositeCore'])==((r['BarTime'],'BUY' if r['Side']=='SELL' else 'SELL') in cores)
assert len(set((*keys(r),r['Family']) for r in w))==len(w)
new=[r for r in w if r['HasCore']=='0' and r['OppositeCore']=='0']
newkeys=set(map(keys,new))
groups=defaultdict(list)
for r in new:groups[keys(r)].append(r['Family'])
conflict=Counter(t for t,s in newkeys)
famrows=[];grid=[];years=[]
families=['ACTIVE_END','SPAN','END_PRICE','END_RSI','GAP12','GAP23','SEG_PRICE','SEG_RSI','LINE_PRICE','LINE_RSI','MATCH_LAG']
# Descriptive pre-defined units; not selected or tuned by outcomes.
levels={'SPAN':[5,10,20,30],'GAP12':[1,2,3],'GAP23':[1,2,3],'LINE_PRICE':[.01,.025,.05,.1,.2,.5],'LINE_RSI':[.25,.5,1,2,4],'MATCH_LAG':[1,2,3,5],'SEG_PRICE':[.025,.05,.1,.2],'SEG_RSI':[.25,.5,1,2],'ACTIVE_END':[1,5,10,20],'END_PRICE':[0],'END_RSI':[0]}
for f in families:
    z=[r for r in w if r['Family']==f];n=[r for r in new if r['Family']==f]
    m=[float(r['MinMagnitude']) for r in n]
    unit='ATR14' if f in ['END_PRICE','SEG_PRICE','LINE_PRICE'] else 'RSI_points' if f in ['END_RSI','SEG_RSI','LINE_RSI'] else 'bars'
    famrows.append(dict(Family=f,WitnessTriples=sum(int(r['TripleCount']) for r in z),EventFamilyRows=len(z),SameSideCore=sum(r['HasCore']=='1' for r in z),OppositeCore=sum(r['OppositeCore']=='1' for r in z),NewDirectionTime=len(n),ExclusiveFamily=sum(len(groups[keys(r)])==1 for r in n),MedianMinViolation=statistics.median(m) if m else '',Units=unit,New2014_2020=sum(r['BarTime'][:4]<='2020' for r in n),New2021_2026=sum(r['BarTime'][:4]>='2021' for r in n)))
    for v in levels[f]:
        b=[r for r in n if float(r['MinMagnitude'])<=v]
        grid.append(dict(Family=f,MaxViolation=v,Units=unit,LocalNewDirectionTime=len(b),Early=sum(r['BarTime'][:4]<='2020' for r in b),Late=sum(r['BarTime'][:4]>='2021' for r in b),RealPnL='UNKNOWN',Evaluation='LOCAL_FROZEN_STATE_ONLY'))
    for y in range(2014,2027):
        b=[r for r in n if r['BarTime'].startswith(str(y))]
        years.append(dict(Year=y,Family=f,NewDirectionTime=len(b),BUY=sum(r['Side']=='BUY' for r in b),SELL=sum(r['Side']=='SELL' for r in b)))
write('family_summary.csv',famrows);write('descriptive_grid.csv',grid);write('year_family.csv',years)
rivals=[r for r in a if r['Rank']!='1']; assert len(rivals)==419
rv=[]
for r in rivals:
    core=cores[keys(r)]
    same=lambda j:all(r[k+str(j)+'Index']==core[k+str(j)+'Index'] for k in ['P','R'])
    prom=lambda x:min(float(x['Prom'+str(i)]) for i in range(1,4))
    rv.append(dict(EventID=r['EventID'],Rank=r['Rank'],BarTime=r['BarTime'],Side=r['Side'],SharedP1_R1=int(same(1)),SharedP2_R2=int(same(2)),SharedP3_R3=int(same(3)),SpanDelta=int(r['SpanBars'])-int(core['SpanBars']),ScoreDelta=float(r['Score'])-float(core['Score']),MinimumProminenceDelta=prom(r)-prom(core),EndpointPriceAmplitudeDelta=abs(float(r['P3Price'])-float(r['P1Price']))-abs(float(core['P3Price'])-float(core['P1Price'])),AlternateOutcome='UNKNOWN'))
write('rival_geometry.csv',rv)
totals={k:sum(int(row[k]) for row in p) for k in p[0] if k not in ('Year','Side')}
assert totals['PricePivots']==totals['Paired']+totals['LagRejected']+totals['ReuseRejected']
assert totals['Paired']==totals['Core']+totals['PairedNoCore']
assert totals['Core']==len(cores)
h=lambda n:hashlib.sha256((base/n).read_bytes()).hexdigest()
assert h('generated.csv')=='b1a20a69f54bd3d245ee5f876466add7ef22b01bc56f8899304718683811a37b'
assert sum(int(r['TripleCount']) for r in w if r['Family']!='MATCH_LAG')==67334
assert sum(int(r['TripleCount']) for r in w if r['Family']=='MATCH_LAG')==373
report=dict(pivots=totals,observer_line=(base/'run.log').read_text().splitlines()[0],event_family_rows=len(w),local_new_direction_time=len(newkeys),local_new_unique_times=len(conflict),both_sides_new_times=sum(v==2 for v in conflict.values()),new_events_multi_family=sum(len(v)>1 for v in groups.values()),new_events_exclusive=sum(len(v)==1 for v in groups.values()),new_same_time_existing_core=0,rivals=dict(count=len(rv),events=len(set(r['EventID'] for r in rv)),same_p3_r3=sum(r['SharedP3_R3'] for r in rv),same_p2_r2=sum(r['SharedP2_R2'] for r in rv),higher_score=sum(r['ScoreDelta']>0 for r in rv),events_higher_score=len(set(r['EventID'] for r in rv if r['ScoreDelta']>0)),higher_min_prominence=sum(r['MinimumProminenceDelta']>0 for r in rv),shorter_span=sum(r['SpanDelta']<0 for r in rv),equal_span=sum(r['SpanDelta']==0 for r in rv),equal_span_events=[r['EventID'] for r in rv if r['SpanDelta']==0],greater_endpoint_price_amplitude=sum(r['EndpointPriceAmplitudeDelta']>0 for r in rv)),sha256={n:h(n) for n in ('generated.csv','witnesses.csv','pivot_year.csv','run.log')},scope='No state mutation, local one-failure opportunities only, no PnL assigned.')
(dest/'SUMMARY.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
