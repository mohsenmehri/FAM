"""Proof 2: compare every top-level function and every input of 3.6B fix2 vs 4.0 (byte level, after BOM strip).
Reports changed/added/removed functions and a whitelist check that only signal-entry plumbing changed."""
import re, hashlib, sys, difflib, json
def strip(s):
    # remove comments and string contents for brace matching only
    out=[];i=0;n=len(s)
    while i<n:
        c=s[i]
        if s.startswith('//',i): j=s.find('\n',i); j=n if j<0 else j; out.append(' '*(j-i)); i=j
        elif s.startswith('/*',i): j=s.find('*/',i+2); j=n if j<0 else j+2; out.append(re.sub(r'[^\n]',' ',s[i:j])); i=j
        elif c in '"\'':
            j=i+1
            while j<n and s[j]!=c:
                j+= 2 if s[j]=='\\' else 1
            out.append(c+' '*(j-i-1)+c); i=j+1
        else: out.append(c); i+=1
    return ''.join(out)
SIG=re.compile(r'(?m)^[A-Za-z_][\w<>,\s\*&:]*?\b([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*(const)?\s*\{')
def funcs(src):
    st=strip(src); res={}; depth=0; i=0; n=len(st)
    # find top-level '{' positions with depth 0 and match the signature before it
    pos=0
    while True:
        m=SIG.search(st,pos)
        if not m: break
        # make sure it's top level: compute depth at m.start()
        start=m.start(); b=st.index('{',m.end()-1)
        d=0; j=b
        while j<n:
            if st[j]=='{': d+=1
            elif st[j]=='}':
                d-=1
                if d==0: break
            j+=1
        key=f"{m.group(1)}({re.sub(r'\s+',' ',m.group(2).strip())})"
        body=src[start:j+1]
        res.setdefault(key,[]).append(hashlib.sha256(body.encode()).hexdigest())
        pos=j+1
    return res
a=open(sys.argv[1],encoding='utf-8-sig').read(); b=open(sys.argv[2],encoding='utf-8-sig').read()
FA,FB=funcs(a),funcs(b)
same=[k for k in FA if k in FB and FA[k]==FB[k]]; changed=[k for k in FA if k in FB and FA[k]!=FB[k]]
removed=[k for k in FA if k not in FB]; added=[k for k in FB if k not in FA]
inA=set(re.findall(r'(?m)^input .*$',a)); inB=set(re.findall(r'(?m)^input .*$',b))
WATCH=['CreateSetupWithPrediction','PlaceEntry','ReferenceBuildLadder','ReferenceStepDistance','OpenReferenceTrade','ManagePositions','NormalizeBrokerLot',
 'ValidateBrokerLotStrict','ReferenceSyncFirstFill','CheckAccountStop','R33Pass','R33Capture','GetStepLot','ReferenceCanOpenNewSetup']
watch={w:[k for k in FA if k.startswith(w+'(')] for w in WATCH}
watch_status={k:('IDENTICAL' if FA[k]==FB.get(k) else 'CHANGED') for w,ks in watch.items() for k in ks}
mgmt_kw=re.compile(r'(?i)(lot|step|ladder|target|tp|break.?even|be_|close|exit|stop|trail|sl|order|position|basket|margin|volume)')
mgmt_funcs=[k for k in FA if mgmt_kw.search(k.split('(')[0])]
mgmt_changed=[k for k in mgmt_funcs if k in changed or k in removed]
diff=list(difflib.unified_diff(a.splitlines(),b.splitlines(),lineterm='',n=0))
minus=[l for l in diff if l.startswith('-') and not l.startswith('---')]; plus=[l for l in diff if l.startswith('+') and not l.startswith('+++')]
rep=dict(functions_base=len(FA),functions_new=len(FB),identical=len(same),changed=changed,removed=removed,added=added,
 inputs_removed=sorted(inA-inB),inputs_added=sorted(inB-inA),watch=watch_status,
 management_named_functions=len(mgmt_funcs),management_named_changed=mgmt_changed,
 diff_removed_lines=minus,diff_added_line_count=len(plus))
json.dump(rep,open(sys.argv[3],'w'),indent=1)
print(json.dumps({k:v for k,v in rep.items() if k not in('added',)},indent=1)[:6000]); print('added functions:',added)
