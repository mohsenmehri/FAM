import csv, json, math, statistics as s, collections as C, pathlib, sys
from verify_historical_export_v1_3 import Engine
root=pathlib.Path(sys.argv[3]); root.mkdir(parents=True,exist_ok=True); target=pathlib.Path(sys.argv[1])
cands=list(csv.DictReader(pathlib.Path(sys.argv[2]).open()))
wanted={r[k] for r in cands for k in ('P1Time','P2Time','P3Time','R1Time','R2Time','R3Time','BarTime')}
bars={}; n=0; prev_atr=None; prev_close=None; off=0; raw_grid=0; tr_match=0; tr_error=0; tr_max=0; engine=Engine(); samples=[]; daily=C.Counter(); before=0
for f in sorted(target.glob('XAUUSD_M1_[0-9][0-9][0-9][0-9].csv')):
 with f.open() as inp:
  hdr=next(inp).strip().split(',')
  for line in inp:
   r=line.strip().split(','); n+=1; ts=r[0]; o,h,l,c=map(float,r[2:6]); a=float(r[15]) if r[15] else None
   calc=engine.push(h,l,c)
   if ts in wanted:bars[ts]=(h,l,float(r[11]) if r[11] else None,calc[0],float(r[13]) if r[13] else None)
   if prev_atr is not None and a is not None:
    tr=4*a-3*prev_atr
    d=abs(tr-round(tr,2)); off+=d>0.000004
    raw_grid+=abs(tr-round(tr,3))<=0.000004
    rounded=max(h-l,abs(h-prev_close),abs(l-prev_close))
    err=abs(tr-rounded); tr_match+=err<=0.000004; tr_error+=err; tr_max=max(tr_max,err)
    if d>0.000004 and len(samples)<10:samples.append(dict(time=ts,atr_implied_tr=round(tr,9),csv_tr=round(rounded,9)))
   prev_atr=a; prev_close=c
   if ts<'2014.01.03':before+=1
 print(f.name,n,flush=True)
stats={}; matched=[]
for subset,rows in [('all',cands),('rank1',[r for r in cands if r['Rank']=='1'])]:
 out=C.Counter(); p_err=[]; r_err=[]; r_calc_err=[]; event_r=[]; event_p=[]
 for r in rows:
  prs=[]; rrs=[]
  for j in range(1,4):
   p=bars.get(r[f'P{j}Time']); q=bars.get(r[f'R{j}Time'])
   if p is not None:
    out['price_found']+=1; ref=float(r[f'P{j}Price']); obs=p[1] if r['Side']=='BUY' else p[0]; e=abs(obs-ref); p_err.append(e); out['price_exact']+=e<1e-8; out['price_within_half_cent']+=e<=.005000001; out['price_within_cent']+=e<=.010000001; out['ref_subcent']+=abs(ref-round(ref,2))>1e-8; prs.append(e)
   if q is not None and q[2] is not None:
    out['rsi_found']+=1; ref=float(r[f'P{j}RSI']); e=abs(q[2]-ref); r_err.append(e); out['rsi_match_1e-6']+=e<=1e-6; out['rsi_match_1e-3']+=e<=.001; rrs.append(e)
    if q[3] is not None:r_calc_err.append(abs(q[3]-ref))
   if subset=='rank1': matched.append([r['EventID'],j,r['Side'],r[f'P{j}Time'],r[f'R{j}Time'],r[f'P{j}Price'],None if p is None else p[1] if r['Side']=='BUY' else p[0],r[f'P{j}RSI'],None if q is None else q[2],None if q is None else q[3]])
  if len(prs)==3: out['all3_prices_found']+=1; out['all3_prices_exact']+=max(prs)<1e-8; out['all3_prices_halfcent']+=max(prs)<=.005000001
  if len(rrs)==3:out['all3_rsi_found']+=1; out['all3_rsi_match_1e-6']+=max(rrs)<=1e-6; out['all3_rsi_match_1e-3']+=max(rrs)<=.001
 def summary(a):return dict(median=s.median(a),mean=s.mean(a),max=max(a),n=len(a)) if a else {}
 stats[subset]=dict(rows=len(rows),counts=dict(out),price_error=summary(p_err),rsi_export_error=summary(r_err),rsi_from_rounded_ohlc_error=summary(r_calc_err))
out=dict(rows=n,pre_jan3=before,atr4_inverse=dict(n=n-4,off_cent=off,on_mill=raw_grid,matching_rounded_TR=tr_match,mean_abs_error=tr_error/(n-4),max_abs_error=tr_max,samples=samples),matched_timestamps=len(bars),wanted_timestamps=len(wanted),candidate_stats=stats)
(root/'audit_result.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
with (root/'pivot_rank1_reconciliation.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['EventID','Pivot','Side','PTime','RTime','ReferencePrice','RoundedExportPrice','ReferenceRSI','ExportRSI','RecomputedRoundedRSI']);w.writerows(matched)
