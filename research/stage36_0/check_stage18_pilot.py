"""After the genuine v1.3 pilot export and verifier PASS, check all 45 January
Stage18 candidate rows (41 Rank1, 4 rivals) against their original price/RSI."""
import csv, json, sys, pathlib
d=pathlib.Path(sys.argv[1]); source=pathlib.Path(sys.argv[2])
rows=[r for r in csv.DictReader(source.open()) if '2014.01.03'<=r['BarTime']<'2014.02.01']
if len(rows)!=45 or sum(r['Rank']=='1' for r in rows)!=41:raise ValueError('Unexpected reference census')
bars={r['time_server']:r for r in csv.DictReader((d/'XAUUSD_M1_2014.csv').open())}
p_err=[];r_err=[];missing=[]
for r in rows:
 for i in range(1,4):
  p,q=r[f'P{i}Time'],r[f'R{i}Time']
  if p not in bars or q not in bars or not bars[q]['rsi_engine']:
   missing.append((r['EventID'],i,p,q));continue
  p_err.append(abs(float(bars[p]['low' if r['Side']=='BUY' else 'high'])-float(r[f'P{i}Price'])))
  r_err.append(abs(float(bars[q]['rsi_engine'])-float(r[f'P{i}RSI'])))
ok=not missing and len(p_err)==len(r_err)==135 and max(p_err)<=1e-8 and max(r_err)<=1e-6
result=dict(candidates=len(rows),rank1=41,pivots=len(p_err),price_match=sum(e<=1e-8 for e in p_err),rsi_match=sum(e<=1e-6 for e in r_err),max_price_error=max(p_err,default=None),max_rsi_error=max(r_err,default=None),missing=missing,verdict='PASS' if ok else 'FAIL',scope='Logged pivot parity only; NOT full reconstruction')
print(json.dumps(result,indent=2));sys.exit(0 if ok else 2)
