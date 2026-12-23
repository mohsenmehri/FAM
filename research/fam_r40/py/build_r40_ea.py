"""Builds FAM_Research_4_0.mq5 from FAM_Research_3_6B_fix2_PNG.mq5 by exact, asserted text insertions only."""
import json,sys
base=open(sys.argv[1],encoding='utf-8-sig').read(); out=sys.argv[2]
A1=json.load(open('py/a1_locked_params.json'))
params=open('r40_params.mqh.txt').read(); logic=open('r40_logic.mqh.txt').read()
def rep(s,old,new,count=1):
    n=s.count(old); assert n==count,(n,old[:80]); return s.replace(old,new)
s=base
# 1 header description (metadata only)
s=rep(s,'#property description "FAM Research 3.3 | Tester only | V5 9.243"','#property description "FAM Research 4.0 (entry-filter research on 3.6B fix2) | Tester only | V5 9.243"')
# 2 inputs, appended right after inp_r33_mode
anchor='input int inp_r33_mode = 0; // 0 Base, 1 D, 2 D+RSI15, 3 D+RSI30, 4 D+EMA5, 5 D+DI60, 6 B\n'
inputs=(anchor+'input group "=============== FAM Research 4.0 Entry Filter (R40, tester only) ==============="\n'
 'input int    inp_r40_mode = 0; // 0 Base,1 Dbps 4-20,2 TA>=1.954,3 TA>=2.449,4 Logit F06,5 F12,6 F17,7 Hybrid F08,8 Hybrid F18,9 H1 DI,10 RSI M15+M30 & Dbps 6-15\n'
 'input bool   inp_r40_export = true; // FAM_R40_*.csv: every signal, all features, all mode scores, decision\n'
 'input int    inp_r40_ta_cdf_method = 0; // 0 exact empirical CDF (research script), 1 21-point table interpolation\n'
 f'input double inp_r40_ta_thr_m2 = {A1["trendalign_thr"]["0.5"]!r}; // Mode 2 TRENDALIGN keep 50% (locked 2014-2024)\n'
 f'input double inp_r40_ta_thr_m3 = {A1["trendalign_thr"]["0.3"]!r}; // Mode 3 TRENDALIGN keep 30% (locked 2014-2024)\n'
 f'input double inp_r40_h1di_thr = {A1["h1di_thr"]["0.3"]!r}; // Mode 9 PRE_H1_DI keep 30% (50%: {A1["h1di_thr"]["0.5"]!r}, 70%: {A1["h1di_thr"]["0.7"]!r})\n'
 'input bool   inp_r40_dbps_round_d_2dp = false; // true = round D to 0.01 like the CSV ATRDistance column used by the research\n')
s=rep(s,anchor,inputs)
# 3 module after the R33 core block (before R33Read)
a3='// END SHARED R33 CORE\n'
s=rep(s,a3,a3+params+logic)
# 4 OnInit: validate r40 inputs (tester-only guard already present) and open the R40 file
old_init='''      inp_rsi_period!=14 || inp_adx_period!=14)
   {
      Print("R33 requires Strategy Tester M1, mode 0..6, TFs 5/15/30/60, RSI and ADX 14");'''
new_init='''      inp_rsi_period!=14 || inp_adx_period!=14 || inp_r40_mode<0 || inp_r40_mode>10 ||
      inp_r40_ta_cdf_method<0 || inp_r40_ta_cdf_method>1)
   {
      Print("R33/R40 requires Strategy Tester M1, mode 0..6, r40 mode 0..10, TFs 5/15/30/60, RSI and ADX 14");'''
s=rep(s,old_init,new_init)
old_r33s='''   if(!R33Start())
   {
      Print("R33 audit file creation failed ",GetLastError());
      return INIT_FAILED;
   }
   return INIT_SUCCEEDED;'''
s=rep(s,old_r33s,old_r33s.replace('   return INIT_SUCCEEDED;','''   if(!R40Start())
   {
      Print("R40 audit file creation failed ",GetLastError());
      return INIT_FAILED;
   }
   return INIT_SUCCEEDED;'''))
# 5 OnDeinit close
old_d='''      Print("R33_END|mode=",inp_r33_mode,"|rows=",r33_rows);
   }'''
s=rep(s,old_d,old_d+'''
   if(r40_file!=INVALID_HANDLE)
   {
      FileClose(r40_file);
      r40_file=INVALID_HANDLE;
      Print("R40_END|mode=",inp_r40_mode,"|rows=",r40_rows);
   }''')
# 6 ReferenceHandleSignal hooks
s=rep(s,'''   R33Snapshot r33;
   R33Capture(bullish,pattern,r33);
''','''   R33Snapshot r33;
   R33Capture(bullish,pattern,r33);
   R40Snapshot r40;
   bool r40_cap=(inp_r40_export || inp_r40_mode>0);
   if(r40_cap) R40Capture(bullish,bar,r40); else ZeroMemory(r40);
''')
for res in ['"DIRECTION"','"SESSION_FILTER"','"GATE_"+gate_reason','"FILTER_REJECT"']:
    old=f'      R33Log(r33,bar.time,{res});\n'
    reason = '"R33_MODE_REJECT"' if res=='"FILTER_REJECT"' else res
    s=rep(s,old,old+f'      R40Log(r40,r40_cap,{"\"R33_FILTER_REJECT\"" if res=="\"FILTER_REJECT\"" else res},{reason},0);\n')
old_f='''   if(!R33Pass(r33,inp_r33_mode))
   {
      R33Log(r33,bar.time,"FILTER_REJECT");
      R40Log(r40,r40_cap,"R33_FILTER_REJECT","R33_MODE_REJECT",0);
      return;
   }
'''
s=rep(s,old_f,old_f+'''   if(!R40Pass(r40,inp_r40_mode))
   {
      R33Log(r33,bar.time,"R40_FILTER_REJECT");
      R40Log(r40,r40_cap,"R40_FILTER_REJECT",R40RejectReason(r40,inp_r40_mode),0);
      return;
   }
''')
old_o='''   bool opened = OpenReferenceTrade(bullish, bar, source);
   R33Log(r33,bar.time,opened ? "OPEN_RETURN_TRUE" : "OPEN_RETURN_FALSE");
'''
s=rep(s,old_o,'''   int r40_expected_id = g_next_setup_id;
'''+old_o+'''   R40Log(r40,r40_cap,opened ? "OPEN_RETURN_TRUE" : "OPEN_RETURN_FALSE",inp_r40_mode>0 ? "R40_PASS" : "BASELINE",opened ? r40_expected_id : 0);
''')
open(out,'w',encoding='utf-8-sig').write(s)
print('ok',len(s))
