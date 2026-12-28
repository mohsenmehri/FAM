"""Reconstruct pinned source and SETs in memory; fail closed on any unapproved edit."""
import hashlib, json, re, subprocess, sys
from pathlib import Path
from journal_parser_frozen import parse_set_file
P=Path(__file__).resolve().parents[1]
repo=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
ref='aef9706ad4425ad3901092b23d9e786cc7317290'
base='FAM_Stage13_1_PreBacktest_Hotfix/'
def get(path):return subprocess.check_output(['git','-C',str(repo),'show',ref+':'+base+path])
src=P/'src/FAM_Stage15_1_Shadow_Observability.mq5'; raw=src.read_bytes(); s=raw.decode()
mod=(P/'src/S151_module.mqh').read_text()
checks={}
def ck(k,v):checks[k]=bool(v)
def strip(s):
 return re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '',s)
r=s.replace(mod+'\n','',1)
repl=[
('   S151_Start(); // S151 hook (observer only)\n',''),
('   S151_End(reason); // S151 hook (observer only)\n',''),
('   if(s151_started && (cur_bar!=s151_last_bar || s151_tx_pending>0)) S151_Pulse(cur_bar); // S151 hook (post-core)\n',''),
('      (trans.deal_type != DEAL_TYPE_BUY && trans.deal_type != DEAL_TYPE_SELL))\n   {\n      S151_Transaction(trans,request,result); // S151 hook (non-core event)\n      return;\n   }','      (trans.deal_type != DEAL_TYPE_BUY && trans.deal_type != DEAL_TYPE_SELL)) return;'),
('   S151_Transaction(trans,request,result); // S151 hook (after core deal)\n','')]
for i,(a,b) in enumerate(repl):
 ck('hook_'+str(i),r.count(a)==1);r=r.replace(a,b,1)
ck('module_unique',s.count(mod)==1)
ck('exact_base_reconstruction',r.encode()==get('src/FAM_Stage13_Adaptive_Filter.mq5'))
clean=strip(s);stack=[];good=True
for ch in clean:
 if ch in '([{':stack.append(ch)
 elif ch in ')]}':
  if not stack or stack.pop()!='([{ ' [')]}'.index(ch)]:good=False;break
ck('balanced_delimiters',good and not stack)
for e in ('OnInit','OnDeinit','OnTick','OnTradeTransaction'):
 ck(e+'_unique',len(re.findall(r'\b(?:void|int)\s+'+e+r'\s*\([^)]*\)\s*\{',clean))==1)
m=strip(mod)
ck('no_trade_commands',not re.search(r'\b(?:OrderSend(?:Async)?|OrderDelete|PositionClose|PositionModify|OrderModify|HistorySelect|FileDelete)\s*\(',m))
ck('no_common_flag',not re.search(r'\bFILE_COMMON\b',m))
ck('no_engine_assignments',not re.search(r'g_(?:setups|tf)\[[^\]]+\]\.[A-Za-z_]\w*(?:\[[^\]]+\])?\s*(?:[+*/-]?=(?!=)|\+\+|--)',m))
# Count top-level FileWrite arguments after masking quoted strings.
def callargs(start):
 depth=1;count=1
 for ch in m[start:]:
  if ch=='(': depth+=1
  if ch==')':
   depth-=1
   if depth==0:return count-1 # file handle excluded
  if ch==',' and depth==1: count+=1
 raise ValueError('unterminated call')
# Quoted field names were erased, but separators remain.
sizes={}
for match in re.finditer(r'FileWrite\(s151_h\[(S151_\w+)\],',m):
 sizes.setdefault(match.group(1),[]).append(callargs(match.start()+len('FileWrite(')))
for name,counts in sizes.items():ck(name+'_width',len(counts)==2 and counts[0]==counts[1] and counts[0]<=63)
ck('six_streams',len(sizes)==6)
for role,orig in [('BAL_OFF','S13_BAL_B2_BOTH'),('BAL_ON','S13_BAL_B2_BOTH'),('CON_ON','S13_CON_B9_EMAGANN'),('REC_ON','S13_REC_D8_NO_BADSOFT')]:
 p=P/'sets'/('S151_'+role+'.set'); old=get('sets/'+orig+'.set'); params=parse_set_file(p)
 ck(role+'_base_bytes',p.read_bytes().startswith(old))
 ck(role+'_261_params',len(params)==261)
 ck(role+'_observer',params['inp_s151_shadow_enable']==str(role!='BAL_OFF').lower())
 ini=(P/'tester_ini'/('S151_'+role+'_tester.ini')).read_text()
 ck(role+'_ini',all(x in ini.splitlines() for x in ('ExpertParameters=S151_'+role+'.set','Symbol=XAUUSD','Period=M1','FromDate=2014.01.01','ToDate=2026.08.21','ForwardMode=0','Model=4','Optimization=0','ExecutionMode=0')))
report={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'stream_widths':sizes,'source_sha256':hashlib.sha256(raw).hexdigest(),'base_sha256':hashlib.sha256(get('src/FAM_Stage13_Adaptive_Filter.mq5')).hexdigest(),'compiled':False,'runtime_tested':False}
print(json.dumps(report,indent=2));sys.exit(0 if all(checks.values()) else 1)
