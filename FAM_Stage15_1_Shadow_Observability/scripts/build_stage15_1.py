"""Generate self-contained EA with only observer event hooks. No compilation claim."""
from pathlib import Path
import subprocess,hashlib,re,sys
P=Path(__file__).resolve().parents[1]
REF='aef9706ad4425ad3901092b23d9e786cc7317290'
BASE='FAM_Stage13_1_PreBacktest_Hotfix'
repo=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
def git(path):return subprocess.check_output(['git','-C',str(repo),'show',f'{REF}:{BASE}/{path}'])
orig=git('src/FAM_Stage13_Adaptive_Filter.mq5');s=orig.decode('utf-8')
module=(P/'src/S151_module.mqh').read_text()
def once(a,b):
 global s
 assert s.count(a)==1, f'anchor count {s.count(a)}: {a[:100]}'
 s=s.replace(a,b,1)
once('int OnInit()\n{',module+'\nint OnInit()\n{')
once('      P5_Deinit();\n      return INIT_FAILED;\n   }\n   return INIT_SUCCEEDED;\n}', '      P5_Deinit();\n      return INIT_FAILED;\n   }\n   S151_Start(); // S151 hook (observer only)\n   return INIT_SUCCEEDED;\n}')
once('   FAMPerfReport(reason);\n}\n#define AFM_MAX_CANDIDATES', '   FAMPerfReport(reason);\n   S151_End(reason); // S151 hook (observer only)\n}\n#define AFM_MAX_CANDIDATES')
once('   if(r35b_file!=INVALID_HANDLE) r35b_quote_valid=SymbolInfoTick(_Symbol,r35b_last_quote);\n}\nvoid OnTimer()', '   if(r35b_file!=INVALID_HANDLE) r35b_quote_valid=SymbolInfoTick(_Symbol,r35b_last_quote);\n   if(s151_started && (cur_bar!=s151_last_bar || s151_tx_pending>0)) S151_Pulse(cur_bar); // S151 hook (post-core)\n}\nvoid OnTimer()')
once('      (trans.deal_type != DEAL_TYPE_BUY && trans.deal_type != DEAL_TYPE_SELL)) return;\n   for(int i = 0; i < g_setup_cnt; i++)\n      if(g_setups[i].is_active) ManageReferenceSetup(i);\n}', '      (trans.deal_type != DEAL_TYPE_BUY && trans.deal_type != DEAL_TYPE_SELL))\n   {\n      S151_Transaction(trans,request,result); // S151 hook (non-core event)\n      return;\n   }\n   for(int i = 0; i < g_setup_cnt; i++)\n      if(g_setups[i].is_active) ManageReferenceSetup(i);\n   S151_Transaction(trans,request,result); // S151 hook (after core deal)\n}')
out=P/'src/FAM_Stage15_1_Shadow_Observability.mq5';out.write_bytes(s.encode('utf-8'))
for role,source,enable in [('BAL_OFF','S13_BAL_B2_BOTH',False),('BAL_ON','S13_BAL_B2_BOTH',True),('CON_ON','S13_CON_B9_EMAGANN',True),('REC_ON','S13_REC_D8_NO_BADSOFT',True)]:
 name='S151_'+role
 raw=git('sets/'+source+'.set')
 assert raw.endswith(b'\r\n')
 extra=f'; Stage15.1 observer settings only; original assignments above unchanged.\r\ninp_s151_shadow_enable={str(enable).lower()}\r\ninp_s151_max_rows=6000000\r\ninp_s151_max_mib=2048\r\n'.encode()
 (P/'sets'/f'{name}.set').write_bytes(raw+extra)
 ini=f'''; Stage 15.1 research; load matching set; verify all settings in GUI, one run only.
[Tester]
Expert=FAM_Stage15_1_Shadow_Observability.ex5
ExpertParameters={name}.set
Symbol=XAUUSD
Period=M1
Model=4
ExecutionMode=0
Optimization=0
FromDate=2014.01.01
ToDate=2026.08.21
ForwardMode=0
Deposit=100000
Currency=USD
Leverage=100
UseLocal=1
UseRemote=0
UseCloud=0
Visual=0
Report={name}_Report
ReplaceReport=0
ShutdownTerminal=0
'''
 (P/'tester_ini'/f'{name}_tester.ini').write_bytes(ini.replace('\n','\r\n').encode())
print('base',hashlib.sha256(orig).hexdigest(),'built',hashlib.sha256(out.read_bytes()).hexdigest(),len(s.splitlines()))
