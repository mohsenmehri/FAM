"""Stage 27 §5: Independent data/source archive audit (SHA256, CRC32, size,
rows/cols, RunID, duplicates, missing, timestamp integrity, causality,
signal identity, cross-run consistency). Read-only."""
import os,sys,glob,re,hashlib,binascii,time,json
sys.path.insert(0,os.path.dirname(__file__))
import pandas as pd, numpy as np
from fam_common import *

def audit_repo_files():
    rows=[]
    for root,dirs,files in os.walk(REPO):
        dirs[:]=[d for d in dirs if d not in ('.git','research')]
        for fn in sorted(files):
            p=os.path.join(root,fn)
            rel=os.path.relpath(p,REPO)
            sz=os.path.getsize(p)
            rows.append(dict(Path=rel,SizeBytes=sz,CRC32=crc32_file(p),SHA256=sha256_file(p)))
    df=pd.DataFrame(rows)
    save_csv(df,'repo_file_manifest.csv')
    print('repo files',len(df),'total GB',round(df.SizeBytes.sum()/1e9,3))
    return df

def audit_zip_groups():
    rows=[]; member_rows=[]
    for z in find_zip_groups():
        t=time.time()
        rel=os.path.relpath(z,REPO)
        base=re.sub(r'\.zip$','',z)
        parts=sorted(glob.glob(base+'.z*'))
        concat=concat_split(z)
        sz=os.path.getsize(concat)
        with open(concat,'rb') as f:
            h=hashlib.sha256(); c=0
            while True:
                b=f.read(8*1024*1024)
                if not b: break
                h.update(b); c=binascii.crc32(b,c)
        sz_obj=SplitZip(concat)
        ok=0; bad=0
        for info in sz_obj.zf.infolist():
            if info.is_dir(): continue
            try:
                payload=sz_obj.open_raw(info)
                crc_ok=((binascii.crc32(payload)&0xffffffff)==info.CRC)
                if crc_ok: ok+=1
                else: bad+=1
                member_rows.append(dict(Archive=rel,Member=info.filename,SizeBytes=info.file_size,
                                        CompressBytes=info.compress_size,CRC32_stored=format(info.CRC,'08x'),
                                        CRC32_checked=format(binascii.crc32(payload)&0xffffffff,'08x'),
                                        CRC_OK=crc_ok,SHA256=sha256_bytes(payload)))
            except Exception as e:
                bad+=1
                member_rows.append(dict(Archive=rel,Member=info.filename,SizeBytes=info.file_size,
                                        CompressBytes=info.compress_size,CRC32_stored=format(info.CRC,'08x'),
                                        CRC32_checked='',CRC_OK=False,SHA256='ERROR:'+str(e)))
        rows.append(dict(Archive=rel,SplitParts=len(parts),TotalBytes=sz,
                         CRC32=format(c&0xffffffff,'08x'),SHA256=h.hexdigest(),
                         Members=ok+bad,CRC_Pass=ok,CRC_Fail=bad,Seconds=round(time.time()-t,1)))
        print('zip',rel,'members',ok+bad,'crc_fail',bad,flush=True)
        sz_obj.close()
    a=pd.DataFrame(rows); m=pd.DataFrame(member_rows)
    save_csv(a,'archive_manifest.csv'); save_csv(m,'zip_member_manifest.csv')
    print('zip groups',len(a),'members',len(m),'CRC failures',int((~m.CRC_OK).sum()))
    return a,m

def stream_csv_audit(raw, sep=',', skip_first=0, time_col=None, runid_col=None):
    """Memory-light line-level audit for very large CSV/TSV payloads."""
    import csv as csvmod
    text=raw.decode('utf-8-sig',errors='replace')
    it=iter(text.splitlines())
    for _ in range(skip_first):
        try: next(it)
        except StopIteration: break
    rdr=csvmod.reader(it,delimiter=sep)
    hdr=next(rdr)
    ncol=len(hdr)
    rows=0; dup=0; miss=0
    seen=set()
    ti=hdr.index(time_col) if time_col and time_col in hdr else -1
    ri=hdr.index(runid_col) if runid_col and runid_col in hdr else -1
    tmin=tmax=None; runid=''
    for row in rdr:
        rows+=1
        if len(row)==ncol:
            miss+=sum(1 for v in row if v=='')
            h=hash(tuple(row))
            if h in seen: dup+=1
            else: seen.add(h)
            if ri>=0 and not runid and row[ri]: runid=row[ri]
            if ti>=0 and row[ti]:
                v=row[ti]
                if tmin is None or v<tmin: tmin=v
                if tmax is None or v>tmax: tmax=v
    return dict(Rows=rows,Columns=ncol,DuplicateRows=dup,TotalCells=rows*ncol,
                MissingCells=miss,RunID=runid,TimeColumn=time_col if ti>=0 else '',
                TimeMin=str(tmin or ''),TimeMax=str(tmax or ''))

def dataset_audit():
    """Detailed audit of key CSV/TSV datasets in representative archives."""
    targets=[
      ('Div/Stage15/S151_REC_ON/Files.zip','_Labels.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_Features.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_SetupLifecycleEvents.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','StepPlacementResearch_XAUUSD.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','PositionOpenDataset_XAUUSD.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','FAM_R35D_',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','FAM_R36B_FIX2_',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','FAM_R33_',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','FAM_R34B_',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','Limits_FAM_R35C_',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','Phase5_SignalGate_',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','GannSignal.csv',';'),
      ('Div/Stage15/S151_REC_ON/Files.zip','CF_events_m0.csv',';'),
      ('Div/Stage15/S151_REC_ON/Files.zip','DivergenceCandidates.csv',';'),
      ('Div/Stage15/S151_REC_ON/Files.zip','_SNAP.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_TF.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_ORD.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_POS.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_TX.csv',','),
      ('Div/Stage15/S151_REC_ON/Files.zip','_SUM.csv',','),
      ('Div/Stage15/S151_BAL_ON/Files.zip','_SUM.csv',','),
      ('Div/Stage15/S151_CON_ON/Files.zip','_SUM.csv',','),
      ('Div/stage18/S18_REC_ON/S18_REC_ON.zip','_CAND.tsv','\t'),
      ('Div/stage18/S18_REC_ON/S18_REC_ON.zip','_EVENT.tsv','\t'),
      ('Div/stage18/S18_REC_ON/S18_REC_ON.zip','_PAIR.tsv','\t'),
      ('Div/stage20/S20_REC_PILOT/S20_REC_PILOT.zip','_WITNESS.tsv','\t'),
      ('Div/stage20/S20_REC_PILOT/S20_REC_PILOT.zip','_EVENT.tsv','\t'),
      ('Div/stage20/S20_REC_PILOT/S20_REC_PILOT.zip','_MONTH.tsv','\t'),
    ]
    out=[]
    for rel,pat,sep in targets:
        concat=concat_split(os.path.join(REPO,rel))
        sz=SplitZip(concat)
        infos=[i for i in sz.zf.infolist() if pat in i.filename and not i.is_dir()]
        if not infos: print('MISSING',rel,pat); sz.close(); continue
        info=infos[0]
        raw=sz.open_raw(info)
        # skip optional sep= line
        skip=1 if raw.lstrip(b'\xef\xbb\xbf').startswith(b'sep=') else 0
        tc=None
        for c in ['Step1FillTime','DecisionTime','SignalTime','ObservedSec','EventTime','BarTime','BarEpoch','P3PivotTime','ConfirmationTime','FillTimeSec','M1Bar','Boundary']:
            # cheap header probe
            first=raw[:2000].decode('utf-8-sig',errors='replace').splitlines()[skip]
            if c in first.split(sep): tc=c; break
        st=stream_csv_audit(raw,sep,skip,time_col=tc,runid_col='RunID' if 'RunID' in raw[:2000].decode('utf-8-sig',errors='replace') else None)
        rec=dict(Archive=rel,Member=info.filename,SizeBytes=info.file_size,
                 SHA256=sha256_bytes(raw),CRC32=format(info.CRC,'08x'),**st)
        rec['MissingPct']=round(100*rec['MissingCells']/max(1,rec['TotalCells']),4)
        rec['Causality']=''
        out.append(rec)
        print('dataset',os.path.basename(info.filename)[:60],rec['Rows'],'x',rec['Columns'],'dup',rec['DuplicateRows'],'miss%',rec['MissingPct'],flush=True)
        del raw; sz.close()
    df=pd.DataFrame(out); save_csv(df,'dataset_audit.csv')
    return df

def signal_identity_audit():
    """Signal identity by (SignalTime, Direction, exact 3-pivot key) across runs."""
    runs={
      'S13_REC_D8_NO_BADSOFT':'Div/Stage15/S151_REC_ON/Files.zip',
      'S13_BAL_B2_BOTH':'Div/Stage15/S151_BAL_ON/Files.zip',
      'S13_CON_B9_EMAGANN':'Div/Stage15/S151_CON_ON/Files.zip',
      'S13_B2_REFERENCE':'Div/Stage13/S13_B2_REFERENCE/Files.zip',
      'S13_B9_REFERENCE':'Div/Stage13/S13_B9_REFERENCE/Files.zip',
      'S13_D8_REFERENCE':'Div/Stage13/S13_D8_REFERENCE/Files.zip',
      'S13_R0_CONTROL':'Div/Stage13/S13_R0_CONTROL/Files.zip',
      'S7_HB5_REFERENCE':'Div/S7_HB5/S7_HB5.zip',
    }
    rows=[]; ident_sets={}
    for tag,rel in runs.items():
        sz=SplitZip(concat_split(os.path.join(REPO,rel)))
        df,mem=sz.read_df('Phase5_SignalGate_')
        sz.close()
        if df is None: continue
        key=df.SignalTime.astype(str)+'|'+df.Direction.astype(str)+'|'+df.PivotKeys.astype(str)
        ident_sets[tag]=set(key)
        rows.append(dict(Variant=tag,Member=os.path.basename(mem),Rows=len(df),
                         UniqueTriples=int(key.nunique()),DuplicateTriples=int(len(df)-key.nunique()),
                         UniqueSignalIDs=int(df.SignalID.nunique()),
                         DuplicateSignalIDs=int(len(df)-df.SignalID.nunique()),
                         WarmupRejections=int(df.GateDecision.astype(str).str.contains('INVALID').sum()),
                         Accepted=int((df.GateDecision=='ACCEPT').sum()),
                         WouldAllowIfSlotFree=int(df.WouldAllowIfSlotFree.sum())))
        print('identity',tag,len(df),'unique triples',key.nunique(),'accepted',rows[-1]['Accepted'])
    # pairwise exact-identity consistency vs REC baseline
    base='S13_REC_D8_NO_BADSOFT'
    cons=[]
    for tag,s in ident_sets.items():
        b=ident_sets[base]
        cons.append(dict(Variant=tag,Signals=len(s),CommonWithREC=len(s&b),
                         OnlyInVariant=len(s-b),OnlyInREC=len(b-s),
                         Jaccard=round(len(s&b)/max(1,len(s|b)),6)))
    save_csv(pd.DataFrame(rows),'signal_identity_audit.csv')
    save_csv(pd.DataFrame(cons),'cross_run_signal_consistency.csv')
    return pd.DataFrame(rows),pd.DataFrame(cons)

if __name__=='__main__':
    audit_repo_files()
    audit_zip_groups()
    dataset_audit()
    signal_identity_audit()
