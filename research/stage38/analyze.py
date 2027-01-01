"""Post-replay only. Never allocate historical PnL to altered or new geometry."""
import csv,json,math,hashlib,sys,statistics
from pathlib import Path
from collections import Counter,defaultdict
replay,base,ref,witness,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=True)
def rows(p):
    with p.open(newline='') as f:yield from csv.DictReader(f)
def save(n,r):
    with (out/n).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(r[0]));w.writeheader();w.writerows(r)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
assert sha(base)=='b1a20a69f54bd3d245ee5f876466add7ef22b01bc56f8899304718683811a37b'
assert sha(ref)=='0ff4bf279b9831da88f860639ab3a2672da347dd6e95d8d38bf332e0e1ac7fe3'
assert sha(witness)=='1181f200ffb379cc512b4854c67b4c899850e5e7edb51c5f1948e61b5f4d65dc'
tk=lambda r:(r['BarTime'],r['Side'])
KEYS=['BarTime','Side']+[f'{k}{j}Index' for k in 'PR' for j in (1,2,3)]
ik=lambda r:tuple(r[k] for k in KEYS)
b_all=list(rows(base));b={tk(r):r for r in b_all if r['Rank']=='1'}
bc=Counter(tk(r) for r in b_all)
b_groups=defaultdict(list)
for r in b_all:b_groups[tk(r)].append(r)
refall=list(rows(ref));ranks=[r for r in refall if r['Rank']=='1'];r1={ik(r):r for r in ranks}
assert len(b)==len(r1)==7637 and set(map(ik,b.values()))==set(r1)
# Ignore rank>1 entirely: legacy enriched table had outcome columns copied by event, not by exact selected geometry.
bad_rival_outcomes=[r for r in refall if r['Rank']!='1' and r['ObservedTrade']=='1']
assert len(bad_rival_outcomes)==58
known={k:r for k,r in r1.items() if r['ObservedTrade']=='1'}
completed={k:r for k,r in known.items() if r['FinalEvent']!='EOT_OPEN'}
assert len(known)==1882 and len(completed)==1881
def metrics(ks):
    a=[completed[k] for k in ks if k in completed]
    p=[float(r['FinalProfit']) for r in a];steps=[int(float(r['MaxStep'])) for r in a]
    assert all(map(math.isfinite,p))
    return dict(Completed=len(a),ProfitWins=sum(v>0 for v in p),STOP=sum(r['FinalEvent']=='STOP' for r in a),Step4Plus=sum(v>=4 for v in steps),Step5=sum(v>=5 for v in steps),Realized=round(sum(p),2))
assert metrics(completed)==dict(Completed=1881,ProfitWins=1834,STOP=7,Step4Plus=168,Step5=50,Realized=4540.59)
# Event-local Stage37 witnesses, never outcome labels.
local=defaultdict(dict)
for r in rows(witness):
    if r['HasCore']=='0' and r['OppositeCore']=='0':local[tk(r)][r['Family']]=float(r['MinMagnitude'])
groups=defaultdict(list)
for r in rows(replay/'signals.csv'):groups[r['Variant']].append(r)
stats={r['Variant']:r for r in rows(replay/'run_stats.csv')}
assert len(groups)==len(stats)==17
a0=groups['A0'];assert len(a0)==len(b)
for x,y in zip(a0,b.values()):
    assert ik(x)==ik(y) and x['Emitted']=='1' and x['ChosenRank']=='1'
    for k in ['Boundary','RefIndex','ActiveEnd','StateCount','P1Time','P2Time','P3Time','R1Time','R2Time','R3Time','SpanBars']:
        assert x[k]==y[k],(k,x,y)
    for k in ['P1Price','P2Price','P3Price','P1RSI','P2RSI','P3RSI','ATR14','Prom1','Prom2','Prom3','Score']:
        assert abs(float(x[k])-float(y[k]))<=1e-12
    assert int(x['EligibleTriples'])==bc[tk(x)]
basekeys=set(r1)
table=[];annual=[];quality=[];localtable=[];ranktable=[]
def grid_condition(s):
    if float(s['LineATR']):return {'LINE_PRICE':float(s['LineATR'])}
    if int(s['MinGap'])<8:return {'GAP12':8-int(s['MinGap']),'GAP23':8-int(s['MinGap'])}
    if int(s['MaxSpan'])>90:return {'SPAN':int(s['MaxSpan'])-90}
    if int(s['Match'])>3:return {'MATCH_LAG':int(s['Match'])-3}
    return {}
for name,z in groups.items():
    s=stats[name];em=[r for r in z if r['Emitted']=='1'];q={tk(r):r for r in em};assert len(q)==len(em)==int(s['Emitted'])
    ident={ik(r) for r in em};assert len(ident)==len(em)
    keep=ident&basekeys;newtimes=set(q)-set(b);removed=set(b)-set(q);common=set(q)&set(b)
    changed={k for k in common if ik(q[k])!=ik(b[k])}
    assert len(keep)+len(changed)+len(newtimes)==len(q)
    assert len(keep)+len(changed)+len(removed)==len(b)
    known_keep=keep&set(known);lost=set(known)-known_keep
    m=metrics(known_keep);l=metrics(lost)
    table.append(dict(Variant=name,Signals=len(q),NetChange=len(q)-7637,NewDirectionTime=len(newtimes),RemovedDirectionTime=len(removed),SameTimeChangedGeometry=len(changed),ExactRetained=len(keep),ExactRetentionPct=round(len(keep)*100/7637,4),HistoricalExactKnown=len(known_keep),HistoricalUnknown=len(q)-len(known_keep),HistoricalCompleted=m['Completed'],HistoricalProfitWins=m['ProfitWins'],HistoricalStops=m['STOP'],HistoricalStep4Plus=m['Step4Plus'],HistoricalStep5=m['Step5'],HistoricalKnownPnL=m['Realized'],HistoricalProfitWinsNotRetained=l['ProfitWins'],HistoricalStopsNotRetained=l['STOP'],HistoricalCompletedNotRetained=l['Completed'],EOTRetained=len(known_keep-set(completed)),NewGeometryUnknown=len(changed)+len(newtimes),OppositeConflicts=s['OppositeConflicts'],PostBlocked=s['PostBlocked']))
    cond=grid_condition(s)
    if cond:
        predicted={k for k,d in local.items() if any(d.get(f,math.inf)<=v for f,v in cond.items())}
        localtable.append(dict(Variant=name,LocalStage37=len(predicted),ActualNew=len(newtimes),LocalAndActual=len(predicted&newtimes),LocalNotEmitted=len(predicted-newtimes),NewWithoutSingleFailureWitness=len(newtimes-predicted),Note='Unmatched may include state changes or multiple violations of one parameter; not outcomes.'))
    for y in range(2014,2027):
        yr=lambda k:k[0].startswith(str(y))
        annual.append(dict(Variant=name,Year=y,Signals=sum(yr(k) for k in q),NewDirectionTime=sum(yr(k) for k in newtimes),RemovedDirectionTime=sum(yr(k) for k in removed),ChangedGeometry=sum(yr(k) for k in changed),ExactRetained=sum(yr(k) for k in common-changed)))
    # causal geometry descriptors, not financial quality
    for label,kk in [('RETAINED',common-changed),('CHANGED',changed),('NEW',newtimes)]:
        vals=[q[k] for k in kk]
        if not vals:continue
        quality.append(dict(Variant=name,Cohort=label,N=len(vals),MedianScore=statistics.median(float(x['Score']) for x in vals),MedianMinProm=statistics.median(float(x['MinProm']) for x in vals),MedianPriceATR=statistics.median(float(x['PriceAmplitudeATR']) for x in vals),MedianRSIAmplitude=statistics.median(float(x['RSIAmplitude']) for x in vals),MedianGapSymmetry=statistics.median(float(x['GapSymmetry']) for x in vals),MedianSpan=statistics.median(int(x['SpanBars']) for x in vals)))
    if name.startswith(('A1c','A1d')):
        for k in sorted(changed):
            x=q[k];y=b[k];pmin=min(float(y['Prom'+str(j)]) for j in (1,2,3))
            ranktable.append(dict(Variant=name,BarTime=k[0],Side=k[1],SelectedRank=x['ChosenRank'],ScoreDelta=float(x['Score'])-float(y['Score']),MinPromDelta=float(x['MinProm'])-pmin,OriginalHistoricalOutcomeKnown=int(ik(y) in known),AlternateOutcome='UNKNOWN'))
    if name in ('A1c_SCORE','A1d_MINPROM'):
        assert not newtimes and not removed
        b_lookup={ik(r):r for r in b_all}
        assert all(ik(r) in b_lookup and r['ChosenRank']==b_lookup[ik(r)]['Rank'] for r in em)
        measure=(lambda x:float(x['Score'])) if name=='A1c_SCORE' else (lambda x:min(float(x['Prom'+str(j)]) for j in (1,2,3)))
        assert all(ik(r)==ik(max(b_groups[tk(r)],key=measure)) for r in em)
    if name=='A1a_POST_030':assert not newtimes and not changed and len(removed)==54
transitions=[]
for seq in [['A0','LINE_0010','LINE_0025','LINE_0050','LINE_0100'],['A0','GAP7','GAP6'],['A0','SPAN95','SPAN100','SPAN110'],['A0','MATCH4','MATCH5','MATCH6','MATCH8']]:
    for low,high in zip(seq,seq[1:]):
        a={tk(r):ik(r) for r in groups[low] if r['Emitted']=='1'};b2={tk(r):ik(r) for r in groups[high] if r['Emitted']=='1'}
        transitions.append(dict(From=low,To=high,Added=len(set(b2)-set(a)),Removed=len(set(a)-set(b2)),ChangedGeometry=sum(a[k]!=b2[k] for k in set(a)&set(b2)),ExactShared=sum(a[k]==b2[k] for k in set(a)&set(b2))))
save('threshold_transitions.csv',transitions)
save('variant_reconciliation.csv',table);save('annual_reconciliation.csv',annual);save('geometric_profiles.csv',quality);save('local_vs_recursive.csv',localtable);save('ranking_changes.csv',ranktable)
report=dict(variants=len(table),a0_exact_events=len(a0),a0_candidates_count_matches=sum(int(x['EligibleTriples']) for x in a0),historical_baseline=metrics(completed),historical_opened=len(known),rank_gt1_with_copied_outcome=len(bad_rival_outcomes),rank_gt1_with_copied_stop=sum(r['FinalEvent']=='STOP' for r in bad_rival_outcomes),rank1_legacy_Win_is_not_profit_positive=sum(r['Win']=='1' and float(r['FinalProfit'])<=0 for r in completed.values()),scope='Observed historical outcome is retained only on exact six-index identity of S18 rank1; no candidate PnL/backtest; all novel geometry UNKNOWN; actual entry gating and concurrency not modeled.',hashes={str(p.name):sha(p) for p in (replay/'signals.csv',replay/'run_stats.csv',base,ref,witness)})
(out/'SUMMARY.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
