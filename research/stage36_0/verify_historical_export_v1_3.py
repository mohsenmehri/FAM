#!/usr/bin/env python3
"""Streaming independent v1.3 pilot/full checks. Exit 0 = local checks pass, 1 = partial, 2 = invalid.
No export, including one with the reference count, proves tester data parity."""
import argparse, csv, math, calendar
from pathlib import Path
from datetime import datetime, timedelta, timezone
from collections import Counter
FMT="%Y.%m.%d %H:%M:%S"
START=datetime(2014,1,1); END=datetime(2026,8,21,23,59); REFEND=datetime(2026,8,21)
REFSTART=datetime(2014,1,3)
REF=4131559
HEADER="time_server epoch open high low close tick_volume real_volume real_volume_available spread_points spread_price rsi_engine rsi_metaquotes atr14_engine atr_step_engine atr4_research_engine atr14_metaquotes in_requested_range warmup bar_complete hour minute dow is_gap_after_prev gap_minutes_before gap_kind".split()
EXTRA=["chain_state","mq_compare"]

def dt(s): return datetime.fromisoformat(s.replace(".", "-", 2))
def kv(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        data=list(csv.reader(f))
    if data[0]!=["field","value"] or any(len(r)!=2 for r in data): raise ValueError("invalid key/value file "+str(p))
    if len({r[0] for r in data})!=len(data): raise ValueError("duplicate keys")
    return dict(data[1:])

class RMA:
    def __init__(self,p): self.p=p; self.n=0; self.v=0.
    def push(self,x):
        if self.n<self.p:
            self.n+=1; self.v+=x
            if self.n<self.p:return None
            self.v/=self.p
        else:self.v=x/self.p+(1-1/self.p)*self.v
        return self.v

class Engine:
    def __init__(self):
        self.up=RMA(14); self.dn=RMA(14); self.atr=[RMA(14),RMA(14),RMA(4)]; self.prev=None
    def push(self,h,l,c):
        tr=h-l if self.prev is None else max(h-l,abs(h-self.prev),abs(l-self.prev))
        a=[x.push(tr) for x in self.atr]; r=None
        if self.prev is not None:
            d=c-self.prev; u=self.up.push(max(d,0)); v=self.dn.push(max(-d,0))
            if u is not None and v is not None:r=100. if v==0 else 0. if u==0 else 100-100/(1+u/v)
        self.prev=c
        return [r,*a]

def match(text,want):
    if want is None:return text==""
    try: x=float(text); return math.isfinite(x) and abs(x-want)<=1.1e-6
    except ValueError:return False

def check(folder,symbol):
    report=[]; fails=Counter(); notes=Counter()
    def require(ok,label):
        if not ok:fails[label]+=1
    def warn(ok,label):
        if not ok:notes[label]+=1
    prefix=folder/(symbol+"_M1_")
    def path(s):return Path(str(prefix)+s+".csv")
    st=kv(path("STATUS")); spec=kv(folder/(symbol+"_SYMBOL.csv"))
    version=st.get("exporter_version"); legacy=False
    if version!="1.3.0": raise ValueError("v1.3 required")
    global END, REFEND, REF
    profiles={datetime(2014,1,31,23,59):(datetime(2014,2,1),28585),datetime(2026,8,21,23,59):(datetime(2026,8,21),4131559)}
    END=dt(st["requested_to"])
    if END not in profiles: raise ValueError("unapproved range")
    REFEND,REF=profiles[END]
    require(st["reference_start_inclusive"]==REFSTART.strftime(FMT) and spec["reference_start_inclusive"]==REFSTART.strftime(FMT),"reference start")
    require(st["ohlc_decimal_places"]=="12" and spec["ohlc_decimal_places"]=="12","price encoding")
    require(int(st["reference_bars_input"])==REF,"reference count input")
    require(version=="1.3.0","version")
    warn(not legacy,"legacy 26-column export cannot qualify")
    require(st.get("symbol")==symbol and spec.get("symbol")==symbol,"symbol")
    require(st.get("requested_from")==START.strftime(FMT) and st.get("requested_to")==END.strftime(FMT),"requested range")
    require(st.get("status") in ("COMPLETE","PARTIAL","FAILED"),"status value")
    require(st.get("status")!="FAILED","exporter failed")
    warn(st.get("status")=="COMPLETE","exporter not COMPLETE")
    digits=int(spec["ohlc_decimal_places"]); engine=Engine(); count=Counter(); month=Counter(); years={}; prev=None; first=None; total=0; ref=0; warm=0; requested=0; probe=0
    files=sorted(folder.glob(symbol+"_M1_[0-9][0-9][0-9][0-9].csv"))
    require(bool(files),"year files missing")
    with path("GAPS").open(encoding="utf-8-sig",newline="") as gf:
        gap_iter=iter(csv.DictReader(gf))
        for p in files:
            with p.open(encoding="utf-8-sig",newline="") as f:
                rd=csv.DictReader(f)
                require(rd.fieldnames==HEADER+( [] if legacy else EXTRA),"header")
                for r in rd:
                    total+=1; t=dt(r["time_server"]); y=t.year; w=t<START
                    if first is None:first=t
                    require(p.stem.endswith(str(y)),"year filename")
                    require(prev is None or t>prev,"nonmonotone/duplicate")
                    require(int(r["epoch"])==int(t.replace(tzinfo=timezone.utc).timestamp()) and t.second==0,"timestamp/epoch")
                    require(t<=END and r["bar_complete"]=="TRUE","date/closed")
                    require(r["warmup"]==str(w).upper() and r["in_requested_range"]==str(not w).upper(),"warmup flags")
                    o,h,l,c=map(float,(r["open"],r["high"],r["low"],r["close"]))
                    require(all(math.isfinite(x) and x>0 for x in (o,h,l,c)) and h>=max(o,l,c) and l<=min(o,c),"OHLC")
                    require(all(len(r[k].partition(".")[2])<=digits for k in ("open","high","low","close")),"precision")
                    missing=max(0,int((t-prev).total_seconds()/60)-1) if prev else 0
                    require(int(r["gap_minutes_before"])==missing and r["is_gap_after_prev"]==str(missing>0).upper(),"gap flag")
                    if missing:
                        g=next(gap_iter,None)
                        require(g is not None and g["prev_time"]==prev.strftime(FMT) and g["next_time"]==t.strftime(FMT) and int(g["missing_minutes"])==missing and g["gap_kind"]==r["gap_kind"],"gap ledger")
                    for k,v in zip(("rsi_engine","atr14_engine","atr_step_engine","atr4_research_engine"),engine.push(h,l,c)):
                        require(match(r[k],v),"engine "+k)
                    if not legacy:
                        kind="SEEDED" if prev is None else ("AFTER_GAP" if r["gap_kind"] in ("UNKNOWN_HOLE","LONG_HOLE_UNCLASSIFIED") else "CONTINUOUS")
                        require(r["chain_state"]==kind,"chain state")
                        mqs=r["mq_compare"]; require(mqs in ("OK","SHORT","MISSING"),"mq label")
                        vals=[bool(r[k]) for k in ("rsi_metaquotes","atr14_metaquotes")]
                        require(mqs==("OK" if all(vals) else "SHORT" if any(vals) else "MISSING"),"mq consistency")
                        count[mqs]+=1
                    if w:warm+=1
                    else:
                        requested+=1; month[t.strftime("%Y-%m")]+=1
                        ref+=REFSTART<=t<REFEND
                        probe+=t<datetime(2014,2,1,15,19)
                    count[y]+=1
                    years[y]=(years.get(y,(t,t))[0],t)
                    prev=t
        require(next(gap_iter,None) is None,"extra gap records")
    with path("YEARS").open(encoding="utf-8-sig",newline="") as f:
        idx=list(csv.DictReader(f))
    require(len(idx)==len(years) and len({r["year"] for r in idx})==len(idx),"year index length/unique")
    for r in idx:
        y=int(r["year"])
        require(y in years and count[y]==int(r["rows"]) and years[y]==(dt(r["first_candle"]),dt(r["last_candle"])),"year index mismatch")
    require(total==int(st["rows_written"]),"status total")
    if first is not None: require(dt(st["actual_first_written"])==first and dt(st["actual_last_written"])==prev,"status endpoints")
    if not legacy:
        require(requested==int(st["requested_rows"]) and ref==int(st["reference_rows"]) and warm==int(st["actual_warmup_rows"]),"status counters")
        require(st["probe_result"]=="PASS" and int(st["probe_count"])==30024,"probe result")
        require(probe==30024,"January data count")
        require(st["backtest_end_exclusive"]==REFEND.strftime(FMT),"reference end")
        with path("BLOCKS").open(encoding="utf-8-sig",newline="") as f: blocks=list(csv.DictReader(f))
        expected=[f"{y:04d}-{m:02d}" for y in range(2014,2027) for m in range(1,13) if (y,m)<=(END.year,END.month)]
        seen=[]
        for b in blocks:
            lo,hi=dt(b["from"]),dt(b["to"]); rows=int(b["rows_written"]); read=int(b["bars_read"])
            require(rows>=0 and (read<=0 and rows==0 or read>=rows),"block row bounds")
            if read>0:
                require(lo<=dt(b["first_read"])<=dt(b["last_read"])<=hi,"block endpoints")
            if b["kind"]=="REQUEST":
                m=lo.strftime("%Y-%m"); seen.append(m)
                require(lo.day==1 and lo.hour==lo.minute==lo.second==0 and hi==min(END,lo.replace(day=calendar.monthrange(lo.year,lo.month)[1],hour=23,minute=59,second=59)),"block date boundaries")
                require(rows==month[m],"block month count")
                warn(rows>0 and b["status"]=="OK","empty or unstable request")
            elif b["kind"]=="WARMUP":require(rows==warm and hi<START,"warmup block")
            else:require(False,"unknown block kind")
        require(seen==expected[:len(seen)] and len(seen)<=len(expected),"block order")
        warn(seen==expected,"missing requested months")
        require(sum(int(b["rows_written"]) for b in blocks)==total,"block total")
        warn(all(month[m]>0 for m in expected),"missing month rows")
    warn(ref==REF,"reference count mismatch (not proof of parity)")
    warn(requested==REF+1439,"requested row count differs from RUN2")
    warn(warm>=int(spec.get("warmup_bars_requested",spec.get("warmup_bars_seeded",20000))),"warmup shortage")
    warn(st.get("history_clipped")=="NO" and st.get("maxbars_limited")=="NO","clipping flag")
    # A COMPLETE status must not conceal any observed data deficiency.
    if st.get("status")=="COMPLETE":require(not notes,"false COMPLETE")
    for k,n in fails.items():report.append((k,"FAIL",n))
    for k,n in notes.items():report.append((k,"WARN",n))
    report.append(("row counts","INFO",f"all={total}; requested={requested}; warmup={warm}; ref={ref}; probe={probe}"))
    report.append(("source parity","INFO","UNVERIFIED; count agreement is insufficient"))
    code=2 if fails else 1 if notes else 0
    return code,report

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--dir",required=True,type=Path); ap.add_argument("--symbol",default="XAUUSD"); a=ap.parse_args()
    try: code,rows=check(a.dir,a.symbol)
    except (OSError,ValueError,KeyError,IndexError,TypeError) as e: code,rows=2,[("read/parse","FAIL",str(e))]
    verdict=("PASS","PARTIAL","FAIL")[code]
    try:
        with (a.dir/(a.symbol+"_VERIFY_REPORT.csv")).open("w",newline="",encoding="utf-8") as f:
            w=csv.writer(f);w.writerow(["check","status","detail"]);w.writerows(rows);w.writerow(["VERDICT",verdict,""])
    except OSError: code=2; verdict="FAIL"
    for r in rows:print(*r,sep=" | ")
    print("VERDICT:",verdict)
    return code

if __name__=="__main__":raise SystemExit(main())
