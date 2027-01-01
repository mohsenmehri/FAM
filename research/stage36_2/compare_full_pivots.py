"""Match all logged Stage18 price and RSI observations with v1.3 FULL.
Not a signal-generation replay. No row is imputed."""
import csv,json,sys,pathlib,collections
d=pathlib.Path(sys.argv[1]); cands=list(csv.DictReader(open(sys.argv[2]))); out=pathlib.Path(sys.argv[3]);out.mkdir(exist_ok=True,parents=True)
assert len(cands)==8056 and sum(x['Rank']=='1' for x in cands)==7637
wanted={x[k] for x in cands for k in ('P1Time','P2Time','P3Time','R1Time','R2Time','R3Time','BarTime')}
bars={}; years={}
for f in sorted(d.glob('XAUUSD_M1_[0-9][0-9][0-9][0-9].csv')):
 with f.open() as inp:
  header=next(inp).strip().split(',');assert header[0]=='time_server' and header[11]=='rsi_engine'
  n=0
  for line in inp:
   n+=1; t=line[:19]
   if t in wanted:
    if t in bars:raise ValueError('duplicate timestamp '+t)
    r=line.strip().split(',');bars[t]=(float(r[3]),float(r[4]),float(r[11]) if r[11] else None)
  years[f.name]=n
  print(f.name,n,flush=True)
results={}
with (out/'PIVOT_RECONCILIATION.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['EventID','Rank','Side','Pivot','PriceTime','RSITime','ReferencePrice','ExportPrice','PriceAbsDiff','ReferenceRSI','ExportRSI','RSIAbsDiff'])
 for label,group in [('all',cands),('rank1',[r for r in cands if r['Rank']=='1']),('rivals',[r for r in cands if r['Rank']!='1'])]:
  n=collections.Counter();pmax=rmax=0.
  for r in group:
   allp=allr=True
   for j in (1,2,3):
    p,q=bars.get(r[f'P{j}Time']),bars.get(r[f'R{j}Time']);rp,rr=float(r[f'P{j}Price']),float(r[f'P{j}RSI'])
    op=None if p is None else p[1] if r['Side']=='BUY' else p[0];orr=None if q is None else q[2]
    ep=None if op is None else abs(op-rp);er=None if orr is None else abs(orr-rr)
    n['price_found']+=ep is not None;n['rsi_found']+=er is not None
    n['price_match']+=ep is not None and ep<=1e-8;n['rsi_match']+=er is not None and er<=1e-6
    if ep is not None:pmax=max(pmax,ep)
    if er is not None:rmax=max(rmax,er)
    allp &= ep is not None and ep<=1e-8;allr &= er is not None and er<=1e-6
    if label=='all': w.writerow([r['EventID'],r['Rank'],r['Side'],j,r[f'P{j}Time'],r[f'R{j}Time'],rp,op,ep,rr,orr,er])
   n['all3_price_match']+=allp;n['all3_rsi_match']+=allr;n['all6_match']+=allp and allr
  results[label]={'candidates':len(group),'counts':dict(n),'max_price_diff':pmax,'max_RSI_diff':rmax}
r={'rows':sum(years.values()),'year_counts':years,'wanted_timestamps':len(wanted),'matched_timestamps':len(bars),'groups':results,'scope':'Recorded-pivot parity only, NOT independent discovery.'}
(out/'PIVOT_SUMMARY.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
