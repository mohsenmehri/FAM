"""Fail-closed post-run shadow validation. Does not modify any input artifacts.
Run: python validate_stage15_1.py --off OFF --on ON --historical STAGE13_BAL
"""
from pathlib import Path
import argparse,csv,json,hashlib,itertools,math,re,sys
from collections import Counter,defaultdict
from journal_parser_frozen import audit_journal,parse_set_file,compare_param
P=Path(__file__).resolve().parents[1]
EXPERT='FAM_Stage15_1_Shadow_Observability'
PATTERNS=('Phase5_SignalGate_*.csv','RX_*_Features.csv','RX_*_Labels.csv','RX_*_SetupLifecycleEvents.csv','FAM_R33_*.csv','FAM_R34B_*.csv','FAM_R35C_*.csv','Limits_FAM_R35C_*.csv','FAM_R35D_*.csv','FAM_R36B_FIX2_*.csv')
def require(x,msg):
 if not x:raise ValueError(msg)
def one(root,pat):
 f=list(root.rglob(pat));require(len(f)==1,f'{root}: {pat}: {len(f)} files');return f[0]
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:
  rd=csv.DictReader(f); require(rd.fieldnames and len(rd.fieldnames)==len(set(rd.fieldnames)),f'{p}: bad header')
  for r in rd:
   require(None not in r and all(v is not None for v in r.values()),f'{p}: broken row {rd.line_num}')
   yield r
def boolean(v):
 require(v.lower() in ('true','false','0','1'),f'invalid boolean {v!r}');return v.lower() in ('true','1')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def compare(a,b,patterns=PATTERNS):
 out={}
 for pat in patterns:
  x,y=one(a,pat),one(b,pat);n=0
  for n,(r,s) in enumerate(itertools.zip_longest(rows(x),rows(y)),1):
   require(r is not None and s is not None,f'{pat}: row count mismatch at {n}')
   require(r.keys()==s.keys(),f'{pat}: header mismatch')
   diff=[k for k in r if k!='RunID' and r[k]!=s[k]]
   require(not diff,f'{pat}: row {n} differences {diff[:10]}')
  require(n>0,f'{pat}: empty');out[pat]=n
 return out
def gate(root):
 g=list(rows(one(root,PATTERNS[0]))); require(len(g)==7637,'raw signal count')
 require(len({x['SignalID'] for x in g})==len(g),'duplicate SignalID')
 require(len({x['RunID'] for x in g})==1,'mixed RunID')
 opened=[x for x in g if x['ExecutionStatus']=='OPENED'];sids={int(x['SetupID']) for x in opened}
 require(len(sids)==len(opened) and min(sids)>0,'opened SetupID mismatch')
 labels=list(rows(one(root,'RX_*_Labels.csv')))
 require(len(labels)==len(sids) and {int(x['SetupID']) for x in labels}==sids,'label SetupID mismatch')
 return g[0]['RunID'],sids
def journal(root,role):
 m=audit_journal(one(root,'*.log'));require(len(m['runs'])==1,'journal must contain one run');r=m['runs'][0]
 require(not m['ex5_is_debug'] and not r['fatal_or_oninit_errors'] and not m['global_errors'] and not r['phase5_init_errors'] and not r['phase5_csv_errors'],'journal debug/fatal')
 require(r['test_passed_line'] and not r['aborted_line'] and any(z['line']>r['test_passed_line'] for z in m['thread_finished_lines']),'incomplete run')
 require(r['symbol']=='XAUUSD' and r['timeframe']=='M1' and r['from_date']=='2014.01.01 00:00' and r['to_date']=='2026.08.21 00:00','tester range/symbol')
 require((r['ticks_generated'],r['bars_generated'])==(556507598,4131559),'tick/bar mismatch')
 require('real ticks' in m['modeling_mode'].lower() and m['agent_build']=='6410' and 'i5-11400' in m['cpu_hardware'] and 'LiteFinance-MT5-Demo' in m['broker_server'] and ('3720' in m['xauusd_symbol_info_bytes'].replace(' ','').replace(',','') or 'synchronized already, 18 bytes received' in m['xauusd_symbol_info_bytes']),'environment mismatch')
 require('100000.00 USD' in r['deposit_line'] and '1:100' in r['deposit_line'] and EXPERT+'.ex5' in r['ex5_path'],'deposit/expert')
 require(r['gate_end_kv'].get('ReconcileOK','').lower()=='true','gate reconciliation')
 params=parse_set_file(P/'sets'/f'S151_{role}.set')
 require(not r['duplicate_input_keys'] and set(r['inputs'])==set(params),'SET keys')
 require(all(compare_param(v,r['inputs'][k])!='MISMATCH' for k,v in params.items()),'SET values')
 return {'final_balance':r['final_balance_usd'],'ticks':r['ticks_generated'],'bars':r['bars_generated'],'parameters':len(params),'symbol_sync_evidence':m['xauusd_symbol_info_bytes']}
def telemetry(root,run,sids):
 paths={k:one(root,f'S151_{run}_{k}.csv') for k in ('SNAP','TF','ORD','POS','TX','SUM')}
 require(len(list(root.rglob('S151_*.csv')))==6,'extra telemetry files')
 summ=list(rows(paths['SUM']));require(len(summ)==1,'summary count');z=summ[0]
 require(z['RunID']==run and z['Status']=='COMPLETE_OBSERVER','observer incomplete')
 for k in ('FailedRows','AfterHalt','RestoreFailures'):require(int(z[k])==0,k)
 require(int(z['WrittenRows'])==int(z['AttemptedRows']),'write counts')
 counts=Counter();snap={};event_ids=set();tfseen=defaultdict(set);scans=Counter();bad=Counter();seen=set()
 def stream(k):
  for r in rows(paths[k]):
   require(r['RunID']==run,'mixed RunID');counts[k]+=1;yield r
 for r in stream('SNAP'):
  i=int(r['SnapshotID']);sid=int(r['SetupID']);t=int(r['ObservedSec'])
  require(i>0 and i not in event_ids and sid in sids and int(r['M1Bar'])<=t,'snapshot identity/time')
  require(not boolean(r['QuoteValid']) or int(r['QuoteMsc'])//1000<=t,'snapshot quote future')
  event_ids.add(i);snap[i]=(sid,t,r['OrderScanStatus'],r['OrderCount'],r['PositionScanStatus'],r['PositionCount'],[r['Registry'+str(j)] for j in range(1,6)]);seen.add(sid)
  for k,status,c in [('ORD',r['OrderScanStatus'],r['OrderCount']),('POS',r['PositionScanStatus'],r['PositionCount'])]:
   if status in ('OK','OK_EMPTY'):require(c!='' and int(c)>=0,'missing valid scan count');scans[k]+=1
   else:require(c=='','invalid scan count not blank')
 require(snap,'empty snapshots')
 sec={'PERIOD_M1':60,'PERIOD_M5':300,'PERIOD_M15':900,'PERIOD_M30':1800,'PERIOD_H1':3600,'PERIOD_H4':14400}
 fields=['RSI1','RSI6','ATR1','ADX1','ADX6','DIPlus1','DIMinus1','EMA20','EMA50','EMA100','EMA200','BBUpper','BBLower','Close1']
 for r in stream('TF'):
  i=int(r['SnapshotID']);tf=r['TF'];require(i in snap and int(r['SetupID'])==snap[i][0] and int(r['ObservedSec'])==snap[i][1] and tf in sec and tf not in tfseen[i],'TF identity')
  tfseen[i].add(tf);mask=int(r['ValidMask']);require(0<=mask<=16383,'mask range')
  valid=boolean(r['TimeOK'])
  if valid:require(0<int(r['ClosedBar']) and int(r['ClosedBar'])+sec[tf]<=int(r['FormingBar'])<=snap[i][1]<int(r['FormingBar'])+sec[tf],'TF lookahead')
  else:require(mask==0,'time invalid with mask')
  for j,k in enumerate(fields):
   require(bool(mask&(1<<j))==(r[k]!=''),'mask/field mismatch')
   if r[k]!='':require(math.isfinite(float(r[k])),'nonfinite')
  if mask!=16383:bad['all']+=1
  if snap[i][1]>=1392336000:bad['post_total']+=1;bad['post_bad']+=mask!=16383
 require(all(len(tfseen[i])==6 for i in snap),'six TF group incomplete')
 for k,offset in [('ORD',2),('POS',4)]:
  per=Counter();keys=set()
  for r in stream(k):
   i=int(r['SnapshotID']);key=(i,r['Ticket']);require(i in snap and int(r['SetupID'])==snap[i][0] and key not in keys and int(r['Ticket'])>0,'order/position orphan or duplicate')
   keys.add(key);per[i]+=1
   if k=='ORD':
    if r['MatchStatus']=='REGISTRY_MATCH':
     step=int(r['Step']);require(1<=step<=5 and snap[i][6][step-1]==r['Ticket'],'registry mismatch')
    else:require(r['MatchStatus']=='UNKNOWN' and r['Step']=='','unknown order step')
  for i,x in snap.items():
   if x[offset] in ('OK','OK_EMPTY'):require(per[i]==int(x[offset+1]),'scan count reconciliation')
 for r in stream('TX'):
  i=int(r['EventID']);require(i>0 and i not in event_ids,'duplicate event')
  event_ids.add(i);req=boolean(r['RequestPresent'])
  require(req==(r['TransType']=='TRADE_TRANSACTION_REQUEST'),'request type')
  if not req:require(all(not v for k,v in r.items() if k.startswith(('Request','Result')) and k!='RequestPresent'),'invalid request fields')
  require(not boolean(r['QuoteValid']) or int(r['QuoteMsc'])//1000<=int(r['ObservedSec']),'TX quote future')
 for k,name in [('SNAP','SnapshotRows'),('TF','TFRows'),('ORD','OrderRows'),('POS','PositionRows'),('TX','TxRows')]:require(counts[k]==int(z[name]),'summary '+k)
 require(sum(counts.values())==int(z['WrittenRows']) and counts['SNAP']==int(z['GroupsAttempted']) and counts['TX']==int(z['TxSeen']) and bad['all']==int(z['InvalidTFRows']),'summary/group counts')
 require(len(event_ids)==int(z['LastEventID']) and min(event_ids)==1 and max(event_ids)==len(event_ids),'event ID gap')
 coverage={k:scans[k]/len(snap) for k in ('ORD','POS')}
 require(min(coverage.values())>=.99,'insufficient valid selection scan coverage')
 require(bad['post_total']>0 and bad['post_bad']/bad['post_total']<=.01,'post-warmup TF coverage')
 return {'counts':dict(counts),'scan_coverage':coverage,'setup_coverage':len(seen)/len(sids),'setup_count':len(seen),'tf_invalid':dict(bad),'pending_tx_at_end':int(z['PendingTxAtEnd'])}
def provenance(root,role):
 p=root/'Provenance'; require(p.is_dir(),'missing provenance')
 names=[EXPERT+'.ex5',EXPERT+'.mq5',f'S151_{role}.set']
 for n in names+['Compile_Log.txt','MT5_Report.html','MT5_Report.xml','PRE_TEST_SHA256.txt','POST_TEST_SHA256.txt']:require((p/n).is_file() and (p/n).stat().st_size>0,'missing provenance '+n)
 actual={n:sha(p/n) for n in names}
 require(actual[names[1]]==sha(P/'src'/names[1]) and actual[names[2]]==sha(P/'sets'/names[2]),'source or SET changed')
 for fn in ('PRE_TEST_SHA256.txt','POST_TEST_SHA256.txt'):
  d={}
  for line in (p/fn).read_text(encoding='utf-8-sig').splitlines():
   a,b=line.split(None,1);d[b.strip()]=a.lower()
  require(d==actual,'provenance hash mismatch '+fn)
 return actual[names[0]]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--off',type=Path,required=True);ap.add_argument('--on',type=Path,required=True);ap.add_argument('--historical',type=Path,required=True);args=ap.parse_args()
 try:
  require(args.off.resolve()!=args.on.resolve(),'same directory')
  a,b=journal(args.off,'BAL_OFF'),journal(args.on,'BAL_ON');require(all(a[k]==b[k] for k in ('final_balance','ticks','bars','parameters')),'journal metrics mismatch')
  require(provenance(args.off,'BAL_OFF')==provenance(args.on,'BAL_ON'),'different EX5')
  require(not list(args.off.rglob('S151_*.csv')),'observer active in OFF')
  ron,sids=gate(args.on);gate(args.off)
  pair=compare(args.off,args.on);hist=compare(args.historical,args.off)
  t=telemetry(args.on,ron,sids)
  print(json.dumps({'status':'OBSERVATION_PARITY_PASS_PENDING_OFFICIAL_REVIEW','journal':a,'off_on_rows':pair,'historical_rows':hist,'telemetry':t},indent=2))
 except (ValueError,KeyError,OSError,TypeError) as e:
  print(json.dumps({'status':'FAIL_OR_MISSING','reason':str(e)},indent=2));sys.exit(1)
if __name__=='__main__':main()
