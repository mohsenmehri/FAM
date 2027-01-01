#!/usr/bin/env python3
"""Compare independent A0 output against frozen S18 ledger, never feed S18 to reconstruction."""
import argparse,csv,json,math,hashlib
from collections import Counter
from pathlib import Path
EXACT="EventID Rank Scale Side BarTime Boundary RefIndex StateCount LeftBars RightBars P1Index P2Index P3Index R1Index R2Index R3Index P1Time P2Time P3Time R1Time R2Time R3Time Gap12 Gap23 SpanBars ScoreValid TimingOK CoreFirst LineCheckEnabled".split()
NUM="P1Price P2Price P3Price P1RSI P2RSI P3RSI ATR14 Prom1 Prom2 Prom3 PriceScore RSIScore PromScore SymScore ZoneScore Score".split()
ID="BarTime Side P1Index P2Index P3Index R1Index R2Index R3Index".split()
TOL=1e-9
def read(p):
    with open(p,newline='') as f:return list(csv.DictReader(f))
def key(r):return tuple(r[k] for k in ID)
def compare(a,b):
    if len(a)!=8056 or len(b)!=8056:raise ValueError("frozen ledger length mismatch")
    for c in [a,b]:
        if len(set(map(key,c)))!=len(c):raise ValueError("duplicate triple")
    diffs=[]; maxima={k:0. for k in NUM};counts=Counter(); years=Counter()
    for i,(x,y) in enumerate(zip(a,b)):
        for k in EXACT+['ActiveEnd']:
            if x[k]!=y[k]:diffs.append(dict(row=i+1,event=y['EventID'],field=k,generated=x[k],reference=y[k]));counts[k]+=1
        for k in NUM:
            u,v=float(x[k]),float(y[k])
            if not(math.isfinite(u) and math.isfinite(v)):raise ValueError("nonfinite numeric")
            d=abs(u-v);maxima[k]=max(maxima[k],d)
            if d>(0 if k.endswith('Price') and k.startswith('P') and k[1].isdigit() else TOL):
                diffs.append(dict(row=i+1,event=y['EventID'],field=k,generated=x[k],reference=y[k]));counts[k]+=1
        if x['Emitted']!='1':raise ValueError("non-emitted candidate")
        years[x['BarTime'][:4], 'core' if x['Rank']=='1' else 'rivals']+=1
    got=set(map(key,a));want=set(map(key,b))
    allowed=[dict(row=1,event='1',field='ActiveEnd',generated='-1',reference='818')]
    core=Counter(r['Side'] for r in a if r['Rank']=='1')
    verdict='PASS_SIGNAL_PARITY_WITH_WARMUP_STATE_LIMITATION' if diffs==allowed and got==want and sum(core.values())==7637 else 'FAIL'
    return dict(verdict=verdict,rows=len(a),core=dict(core),core_count=sum(core.values()),rival_count=len(a)-sum(core.values()),rival_events=len({r['EventID'] for r in a if r['Rank']!='1'}),identity_matches=len(got&want),extra=len(got-want),missing=len(want-got),exact_fields=len(EXACT),numeric_fields=len(NUM),numeric_tolerance=TOL,exact_cell_comparisons=len(a)*len(EXACT),numeric_cell_comparisons=len(a)*len(NUM),max_abs_difference=maxima,discrepancies=diffs,warmup_state_allowed=allowed,yearly=[dict(year=y,core=years[y,'core'],rivals=years[y,'rivals']) for y in sorted({y for y,k in years})])
def main():
    p=argparse.ArgumentParser();p.add_argument('generated');p.add_argument('reference');p.add_argument('output');args=p.parse_args()
    a,b=read(args.generated),read(args.reference)
    got=compare(a,b)
    # Mutation tests: no pass with altered identities, rank, state, score, or missing record.
    tests={}
    for name,field,value in [('wrong_rank','Rank','99'),('wrong_price','P1Price','0'),('wrong_score','Score','0'),('wrong_time','BarTime','2000.01.01 00:00:00'),('wrong_state','ActiveEnd','12345')]:
        old=a[0][field];a[0][field]=value
        tests[name]=compare(a,b)['verdict']=='FAIL';a[0][field]=old
    try:compare(a[:-1],b);tests['missing_row']=False
    except ValueError:tests['missing_row']=True
    got['negative_controls']=tests
    got['input_sha256']={k:hashlib.sha256(Path(v).read_bytes()).hexdigest() for k,v in [('generated',args.generated),('reference',args.reference)]}
    Path(args.output).write_text(json.dumps(got,indent=2)+'\n')
    print(got['verdict'],got['core_count'],got['rival_count'],got['identity_matches'],got['discrepancies'],tests)
    if got['verdict']=='FAIL' or not all(tests.values()):raise SystemExit(1)
if __name__=='__main__':main()
