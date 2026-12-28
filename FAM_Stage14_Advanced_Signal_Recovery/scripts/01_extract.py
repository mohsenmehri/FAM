"""Read-only extraction, pinned Git inputs. Run: python 01_extract.py REPO WORK OUTPUT"""
import sys, subprocess as sp, pathlib as P, zipfile, hashlib, json, tempfile, concurrent.futures as cf
import pandas as pd
from journal_parser_frozen import audit_journal, parse_set_file, compare_param
REPO,WORK,OUT=map(P.Path,sys.argv[1:4]); WORK.mkdir(exist_ok=True,parents=True);OUT.mkdir(exist_ok=True,parents=True)
S11='4886498ca31110bdab59976b5afdb5316663d692';S13='245836287f0590816dbdf2f253f8e6997e01f371'
SET11='edfb1e2dfe9ccc13b1231146110fd2990651b4da';SET13='aef9706ad4425ad3901092b23d9e786cc7317290'
def git(*args):return sp.check_output(['git','-C',str(REPO),*args])
def builds():
 for rev,folder,sr,sf in [(S11,'Div/NewTest',SET11,'FAM_Stage11_Adaptive_Recovery_MT5_Builds'),(S13,'Div/Stage13',SET13,'FAM_Stage13_1_PreBacktest_Hotfix')]:
  for line in git('ls-tree',rev+':'+folder).decode().splitlines():
   _,name=line.split('\t');yield rev,folder,name,sr,sf
def process(b):
 rev,folder,name,sr,sf=b;n=name.rstrip('!');dest=WORK/n;dest.mkdir(exist_ok=True)
 if (dest/'done.json').exists():return json.load(open(dest/'done.json'))
 parts=[];members=[]
 with tempfile.TemporaryDirectory(dir=WORK) as td:
  td=P.Path(td)
  for line in git('ls-tree','-l',rev+':'+folder+'/'+name).decode().splitlines():
   a,f=line.split('\t');_,typ,sha,size=a.split();assert typ=='blob';size=int(size)
   p=td/f
   with p.open('wb') as out:sp.run(['git','-C',str(REPO),'cat-file','blob',sha],stdout=out,check=True)
   h=hashlib.sha256();g=hashlib.sha1(('blob %d\0'%size).encode())
   with p.open('rb') as f1:
    for buf in iter(lambda:f1.read(2**20),b''):h.update(buf);g.update(buf)
   assert g.hexdigest()==sha and p.stat().st_size==size
   parts.append(dict(build=n,commit=rev,path=folder+'/'+name+'/'+f,size=size,blob=sha,sha256=h.hexdigest()))
  sp.run(['zip','-q','-s','0',str(td/'Files.zip'),'--out',str(td/'joined.zip')],check=True)
  with zipfile.ZipFile(td/'joined.zip') as z:
   seen=set()
   for e in z.infolist():
    if e.is_dir():continue
    p=P.Path(e.filename);assert not p.is_absolute() and '..' not in p.parts and e.filename not in seen;seen.add(e.filename)
    keep=any(x in p.name for x in ['Phase5_SignalGate','_Labels.csv','_Features.csv','FAM_R33','FAM_R34B','FAM_R35C','FAM_R35D','FAM_R36B','GannSignal.csv','SetupLifecycleEvents.csv']) or p.suffix.lower() in ['.log','.png']
    target=dest/p;h=hashlib.sha256();f=None
    if keep:target.parent.mkdir(parents=True,exist_ok=True);f=target.open('wb')
    with z.open(e) as src:
     for buf in iter(lambda:src.read(2**20),b''):
      h.update(buf)
      if f:f.write(buf)
    if f:f.close()
    members.append(dict(build=n,member=e.filename,size=e.file_size,crc32='%08x'%e.CRC,sha256=h.hexdigest(),extracted=keep))
  logs=list(dest.rglob('*.log'));assert len(logs)==1
  j=audit_journal(logs[0]);(dest/'journal.json').write_text(json.dumps(j,ensure_ascii=False));logs[0].unlink()
  runs=[r for r in j['runs'] if r.get('test_passed_line') and r['inputs'].get('inp_p5_run_tag')==n];assert len(runs)==1,(n,len(runs))
  r=runs[0];p=dest/'reference.set';p.write_bytes(git('show',sr+':'+sf+'/sets/'+n+'.set'));s=parse_set_file(p)
  diff=[(k,v,r['inputs'].get(k)) for k,v in s.items() if k not in r['inputs'] or compare_param(v,r['inputs'][k])=='MISMATCH']
  extra=set(r['inputs'])-set(s);assert len(s)==258 and not diff and not extra,(n,diff,extra)
  env=dict(build=n,params=len(s),mismatches=len(diff),ticks=r['ticks_generated'],bars=r['bars_generated'],from_date=r['from_date'],to_date=r['to_date'],deposit=r['deposit_line'],cpu=j['cpu_hardware'],broker=j['broker_server'],mt5=j['agent_build'],debug=j['ex5_is_debug'],ex5_size=r['ex5_loaded_bytes'],forward=j['forward_mentions'],fatal=r['fatal_or_oninit_errors'],mode=r['inputs']['inp_p5_filter_mode'],final_balance=r['final_balance_usd'],reconcile=r['gate_end_kv'].get('ReconcileOK'),run_id=r['gate_end_kv'].get('RunID'))
  assert env['ticks']==556507598 and env['bars']==4131559 and not env['debug'] and not env['forward'] and not env['fatal'] and env['reconcile']=='true'
  result=dict(parts=parts,members=members,env=env);(dest/'done.json').write_text(json.dumps(result,ensure_ascii=False));print('PASS',n,len(members),flush=True);return result
if __name__=='__main__':
 with cf.ThreadPoolExecutor(2) as ex:res=list(ex.map(process,builds()))
 for key in ['parts','members','env']:
  rows=[q for r in res for q in (r[key] if isinstance(r[key],list) else [r[key]])];pd.DataFrame(rows).to_csv(OUT/('01_'+key+'.csv'),index=False)
