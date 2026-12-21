from pathlib import Path
import csv,json,collections,hashlib,re,os
C=collections.Counter
root=Path('out')
manifest=next(root.rglob('FAM_RunManifest*.json'))
m=json.loads(manifest.read_text('utf-8-sig'))
b=manifest.parent
def rows(pattern,sep=','):
 f=next(b.glob(pattern)).open(encoding='utf-8-sig')
 with f:
  if not f.readline().startswith('sep='): f.seek(0)
  yield from csv.DictReader(f,delimiter=sep)
r=list(rows('*Labels.csv'))
s=list(rows('*TradingDivergenceSignals.csv',';'))
si={x['SetupID']:x for x in s if x['WasExecuted']=='1'}
ri={x['SetupID']:x for x in r}
def money(x):return round(float(x['FinalProfit'])*100)
def stats(a):
 v=[money(x) for x in a if x['IsCensored']=='0']
 pos=sum(max(x,0) for x in v)/100;neg=sum(min(x,0) for x in v)/100
 return [len(a),len(v),sum(x>0 for x in v),sum(x<0 for x in v),sum(x['FinalEvent']=='STOP' for x in a),sum(x['FinalEvent']=='TP' and money(x)<0 for x in a),pos,neg,sum(v)/100,round(-pos/neg,3) if neg else None]
def group(key,data=r):
 d=collections.defaultdict(list)
 for x in data:d[key(x)].append(x)
 return [[k]+stats(a) for k,a in sorted(d.items())]
