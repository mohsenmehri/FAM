#!/usr/bin/env python3
"""Stage39 exact logged feature replay, partial coverage, never attach PnL to new geometry."""
import csv,zipfile,gzip,json,sys,hashlib,math,io,re
from datetime import datetime,timezone
from collections import Counter,defaultdict
from pathlib import Path
package,final,signals,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=True)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
assert sha(package)=='b372c823002a3c407fb666d8fcb5f17284d5813a31df27c39787bfb488fffce7'
assert sha(final)=='87e113464dfcb954ca8d157382c59e3f66ae1a6ee275add1270d4ad4538da02a'
assert sha(signals)=='4e6610f9f915b48b7a1a9c26ed55bf993674fc6108b4dd3e4f6bed37871aded4'
z=zipfile.ZipFile(package);assert z.testzip() is None
def get(s):
    keys=[n for n in z.namelist() if n.endswith(s)];assert len(keys)==1;return z.read(keys[0])
old=json.loads(gzip.decompress(get('stage21_frozen.json.gz')))
f=old['features'];assert len(f)==14034 and len(old['gate'])==7637 and len(old['witnesses'])==6397
s23=list(csv.DictReader(io.StringIO(get('/results/signal_outcomes.csv').decode())))
r23={r['BarEpoch']:r for r in s23};assert len(r23)==len(s23)==14034
assert set(f)==set(r23)
# The source package contains Stage23 results, not S24 final results.
def metrics(rows):
    a=[r for r in rows if r['ExecutionStatus']=='OPENED'];b=[r for r in a if r['FinalEvent']!='EOT_OPEN']
    return dict(opened=len(a),completed=len(b),profit_wins=sum(float(r['Profit'])>0 for r in b),stops=sum(r['FinalEvent']=='STOP' for r in b),net=round(sum(float(r['Profit']) for r in b),2))
assert metrics(s23)==dict(opened=2103,completed=2102,profit_wins=2051,stops=7,net=5488.66)
fz=zipfile.ZipFile(final);assert fz.testzip() is None
m24=json.loads(fz.read('results/metrics.json'));assert m24['all']['opened']==2073 and m24['all']['realized']==5929.86 and m24['all']['stops']==5
settings=dict(line.split('=',1) for line in get('/sets/S24_CORE_ADX_VETO.set').decode('utf-8-sig').splitlines() if '=' in line and not line.startswith(';'))
def param(k):return float(settings['inp_p5_'+k])
assert settings['inp_p5_filter_mode']=='26' and settings['inp_p5_invalid_policy']=='0'
assert settings['inp_s24_weak_adx_veto']=='true' and settings['inp_s23_gap23_guard']=='true'
FLAG=['RSIValid','M15Valid','M30Valid','DValid','EMAValid','HTFE200Valid','GannValid','M5E200Valid']
def n(r,k):
    x=float(r[k]);assert math.isfinite(x),(k,r);return x
def rec(r):
    for k in FLAG+['TickOK','AllValid','WouldPassREC']:assert r[k] in ('0','1')
    valid=all(r[k]=='1' for k in FLAG+['TickOK']);assert valid==(r['AllValid']=='1')
    if not valid:return 'INVALID'
    rsi=n(r,'RSISlope');d=n(r,'Dbps');ag=n(r,'M15ADXAg');sl=n(r,'M30Slope');e=n(r,'EMAAg24');g=n(r,'GannHTF4');ht=n(r,'HTFE200Ag');m5=n(r,'M5AgEMA200ATR');with_di=n(r,'M15DIAligned')>=0
    orig=rsi<=param('s7_t01_base_thr');soft=not orig and rsi<=param('s7_t01_soft_thr')
    if not(orig or soft) or d>param('s7_dbps_relaxed_max'):return 'REJECT_REC'
    hc1=ag<=param('s4_m15_adx_max') and (with_di or sl<=param('s4_m30_adx_slope5_max'))
    exh=ag<=param('s7_exhaust_m15_adx_max') and sl<=param('s4_m30_adx_slope5_max') and e<=param('s7_exhaust_emas_ag_max')
    mild=ag<=param('s11_mild30_m15_adx_max') and sl<=param('s7_mild_m30_slope_max') and e<=param('s11_mild30_emas_ag_max')
    hb=(ag<=param('s7_exhaust_m15_adx_max') and sl<=param('s4_m30_adx_slope5_max')) or with_di or (ag<=param('s7_mild_m15_adx_max') and sl<=param('s7_mild_m30_slope_max'))
    fs=e>=param('s11_fs_emas_ag_min') and ht==param('s11_fs_htf_e200_eq') and g==param('s11_fs_gann_htf4_eq')
    if orig:ok=(hb or mild) and not (ag>param('s4_m15_adx_max') and fs)
    else:ok=hb and not(e>=param('s11_fs_emas_ag_min') and (g==param('s11_fs_gann_htf4_eq') or m5>param('s11_d8_soft_m5_e200_max'))) and not(e<=20 and g==0)
    if not ok:return 'REJECT_REC'
    return 'VETO_CORE' if n(r,'M15ADX')<=20 and sl>.5 else 'PASS_CORE'
dec={};max_dbps_error=0
for k,r in f.items():
    assert r['BarEpoch']==k and r['Side'] in ('BUY','SELL')
    b,a=int(r['BoundaryEpoch']),int(r['AsOfEpoch'])
    assert int(k)<b and a==b-1
    if r['TickOK']=='1':
        assert b*1000<=int(r['TickTimeMsc'])<(b+60)*1000
        assert n(r,'Ask')>=n(r,'Bid')>0
    for flag,t,seconds in [('RSIValid','RSIT1',300),('RSIValid','RSIT6',300),('M15Valid','M15T1',900),('M30Valid','M30T1',1800),('M30Valid','M30T6',1800),('M5E200Valid','M5T1',300)]:
        if r[flag]=='1':assert 0<int(r[t])<=a-seconds+1,(k,flag,t)
    if r['DValid']=='1':
        px=n(r,'Ask' if r['Side']=='BUY' else 'Bid')
        assert abs(n(r,'DRefPrice')-px)<=1e-9
        d=abs(n(r,'Dbps')-10000*n(r,'RoundedD')/px);max_dbps_error=max(max_dbps_error,d);assert d<1e-8
    if r['M15Valid']=='1':assert abs(n(r,'M15ADXAg')-(n(r,'M15ADX') if n(r,'M15DIAligned')<0 else 0))<1e-8
    dec[k]=rec(r);assert (dec[k] in ('VETO_CORE','PASS_CORE'))==(r['WouldPassREC']=='1'),(k,dec[k],r)
    assert (dec[k]=='INVALID')==(r['AllValid']=='0')
    assert r23[k]['Side']==r['Side'] and r23[k]['Role']==r['Role']
assert sum(dec[k]=='VETO_CORE' for k in old['gate'])==34
# Reproduce test controls using representative valid rows and mutated feature state.
positive=next(r for k,r in f.items() if dec[k]=='PASS_CORE');negative={}
for key,value,expected in [('RSISlope','100','REJECT_REC'),('Dbps','100','REJECT_REC')]:
    q=positive.copy();q[key]=value;negative[key]=rec(q)==expected
q=positive.copy();q['EMAValid']='0';q['AllValid']='0';negative['invalid']=rec(q)=='INVALID'
assert all(negative.values())
def ep(t):return str(int(datetime.strptime(t,'%Y.%m.%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp()))
def ident(r):return tuple(r[k] for k in ('Side','BarTime','P1Index','P2Index','P3Index','R1Index','R2Index','R3Index'))
def compat(w,key):
    if not key:return False
    chunks=key.split(';')
    if len(chunks)!=3:return False
    for j,c in enumerate(chunks,1):
        m=re.fullmatch(r'P([123])=(.*?)\|([^|]+)\|([^|]+)',c)
        if not m or int(m[1])!=j or m[2]!=w[f'P{j}Time'][:16]:return False
        if abs(float(m[3])-float(w[f'P{j}Price']))>.0050000001 or abs(float(m[4])-float(w[f'P{j}RSI']))>.0000500001:return False
    return True
G=defaultdict(dict);max_d_error=0.;badD=[]
with signals.open() as fi:
    for r in csv.DictReader(fi):
        if r['Emitted']!='1':continue
        key=(ep(r['BarTime']),r['Side'])
        assert key not in G[r['Variant']]
        G[r['Variant']][key]=r
a0=G['A0'];assert len(a0)==7637
for (t,s),r in a0.items():
    assert t in old['gate'] and old['gate'][t]['Direction']==s
    assert compat(r,old['gate'][t]['PivotKeys'])
    assert old['gate'][t]['PivotKeys']==f[t]['PivotKeys']
    assert int(ep(r['Boundary']))==int(f[t]['BoundaryEpoch'])
def ctx(k,r):
    global max_d_error
    t,s=k;x=f.get(t)
    if x is None:return 'UNKNOWN_NO_FEATURE'
    if s!=x['Side'] or ep(r['Boundary'])!=x['BoundaryEpoch']:return 'UNKNOWN_SIDE_BOUNDARY'
    if x['DValid']=='1':
        d=abs(n(x,'RawD')-float(r['ATR14'])*2.5)
        max_d_error=max(max_d_error,d)
        if d>1e-8:badD.append((r['Variant'],k,d));return 'UNKNOWN_D_MISMATCH'
    return dec[t]
classes=['PASS_CORE','VETO_CORE','REJECT_REC','INVALID','UNKNOWN_NO_FEATURE','UNKNOWN_SIDE_BOUNDARY','UNKNOWN_D_MISMATCH']
table=[];annual=[];nearrows=[];baselabel={k:ctx(k,r) for k,r in a0.items()};assert not any(v.startswith('UNKNOWN') for v in baselabel.values())
assert Counter(baselabel.values())=={'PASS_CORE':2045,'VETO_CORE':34,'REJECT_REC':5490,'INVALID':68}
near_dispatch={t:r for t,r in r23.items() if r['Role']=='NEAR_WITNESS' and r['Route']=='DISPATCH'}
assert len(near_dispatch)==275
for v,g in G.items():
    cache={k:ctx(k,r) for k,r in g.items()}
    for label,subset in [('ALL',set(g)),('RETAINED',{k for k in g if k in a0 and ident(g[k])==ident(a0[k])}),('CHANGED',{k for k in g if k in a0 and ident(g[k])!=ident(a0[k])}),('NEW',set(g)-set(a0))]:
        c=Counter(cache[k] for k in subset);unk=sum(c[x] for x in classes if x.startswith('UNKNOWN'))
        orig_pass_lost=sum(baselabel[k]=='PASS_CORE' for k in set(a0)-set(g)) if label=='ALL' else ''
        new_pass=sum(cache[k]=='PASS_CORE' for k in set(g)-set(a0)) if label=='ALL' else ''
        table.append(dict(Variant=v,Cohort=label,Signals=len(subset),**{x:c[x] for x in classes},Covered=len(subset)-unk,PassLower=c['PASS_CORE'],PassUpper=c['PASS_CORE']+unk,PriorCorePassTimeRemoved=orig_pass_lost,NewKnownCorePass=new_pass))
        if label=='NEW':
            for period,start,end in [('2014_2020',2014,2020),('2021_2026',2021,2026)]:
                k2=[k for k in subset if start<=int(g[k]['BarTime'][:4])<=end];s2=Counter(cache[k] for k in k2);u=sum(s2[x] for x in classes if x.startswith('UNKNOWN'))
                annual.append(dict(Variant=v,Period=period,New=len(k2),Covered=len(k2)-u,Unknown=u,KnownPass=s2['PASS_CORE'],KnownVeto=s2['VETO_CORE'],KnownRejected=s2['REJECT_REC']+s2['INVALID']))
    dispatched=[];opened=[];compatible=[];blocked=[];pass_overlap=[];opposite=[]
    for t,r in near_dispatch.items():
        k=(t,r['Side'])
        if k not in g:
            if (t,'SELL' if r['Side']=='BUY' else 'BUY') in g:opposite.append(t)
            continue
        dispatched.append(t)
        if r['ExecutionStatus']=='OPENED':opened.append(t)
        if cache[k]=='PASS_CORE':pass_overlap.append(t)
        if cache[k]=='VETO_CORE':blocked.append(t)
        if compat(g[k],old['witnesses'][t]['chosen']['PivotKeys']):compatible.append(t)
    nearrows.append(dict(Variant=v,PriorNearDispatchSameSide=len(dispatched),PriorNearDispatchOppositeSide=len(opposite),PriorNearOpenedSameSide=len(opened),RoundedWitnessKeyCompatible=len(compatible),SameSideKnownPassCore=len(pass_overlap),SameSideCoreVeto=len(blocked),Scope='Stage23 historical dispatch, same time/direction or rounded geometry only; new outcomes UNKNOWN.'))
assert not badD,badD[:5]
def write(n,rows):
    with (out/n).open('w',newline='') as fi:
        w=csv.DictWriter(fi,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
write('gate_coverage.csv',table);write('new_gate_temporal.csv',annual);write('near_route_overlap.csv',nearrows)
report=dict(features=len(f),core=len(old['gate']),near=len(old['witnesses']),rec_decisions_exact=len(f),core_context=dict(Counter(baselabel.values())),all_context=dict(Counter(dec.values())),max_Dbps_difference=max_dbps_error,max_raw_D_difference=max_d_error,negative_controls=negative,stage23_from_source_package=metrics(s23),stage24_final_report=m24['all'],stage24_validator_status=m24['frozen_validator'],stage23_near_dispatch=len(near_dispatch),stage23_near_opened=sum(r['ExecutionStatus']=='OPENED' for r in near_dispatch.values()),scope='Feature time/side/boundary exact and RawD matched; partial historical context only. No future inference, no altered-geometry PnL. Actual MT5 features and execution need rerun.')
(out/'SUMMARY.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
