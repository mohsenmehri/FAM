"""Test verifier on a deliberately synthetic local fixture made from RUN2 January OHLC.
This is NOT a MetaTrader export and does not establish runtime parity."""
import csv, sys, tempfile, pathlib, subprocess, shutil
from verify_historical_export_v1_3 import Engine
src=pathlib.Path(sys.argv[1])
script=pathlib.Path(__file__).with_name('verify_historical_export_v1_3.py')
def loadkv(p):
 with p.open() as f:
  rows=list(csv.reader(f)); return {r[0]:','.join(r[1:]) for r in rows[1:]}
def savekv(p,d):
 with p.open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['field','value']);w.writerows(d.items())
with tempfile.TemporaryDirectory() as temp:
 p=pathlib.Path(temp); base='XAUUSD_M1_'; old=src/(base+'2014.csv')
 e=Engine(); count=0; first=last=None; gaps=0
 with old.open() as f,(p/(base+'2014.csv')).open('w',newline='') as g:
  reader=csv.DictReader(f);w=csv.DictWriter(g,fieldnames=reader.fieldnames);w.writeheader()
  for r in reader:
   if r['time_server']>='2014.02.01':break
   count+=1;first=first or r['time_server'];last=r['time_server'];gaps+=r['is_gap_after_prev']=='TRUE'
   for k,value in zip(('rsi_engine','atr14_engine','atr_step_engine','atr4_research_engine'),e.push(*map(float,(r['high'],r['low'],r['close'])))):
    r[k]='' if value is None else f'{value:.6f}'
   for k in ('open','high','low','close'):r[k]=f'{float(r[k]):.12f}'
   w.writerow(r)
 assert count==30024
 st=loadkv(src/(base+'STATUS.csv')); spec=loadkv(src/'XAUUSD_SYMBOL.csv')
 for d in (st,spec): d.update(exporter_version='1.3.0',requested_to='2014.01.31 23:59:00',reference_start_inclusive='2014.01.03 00:00:00',ohlc_decimal_places='12')
 st.update(status='COMPLETE',status_reason='',history_clipped='NO',maxbars_limited='NO',actual_last_written=last,rows_written=str(count),requested_rows=str(count),reference_rows='28585',reference_bars_input='28585',backtest_end_exclusive='2014.02.01 00:00:00',blocks_total='1',blocks_ok='1',row_count_delta_vs_reference='0',row_count_equal_to_reference='YES',gaps=str(gaps),gap_log_rows=str(gaps))
 savekv(p/(base+'STATUS.csv'),st);savekv(p/'XAUUSD_SYMBOL.csv',spec)
 with (p/(base+'YEARS.csv')).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['year','file','rows','first_candle','last_candle']);w.writerow([2014,base+'2014.csv',count,first,last])
 with (p/(base+'BLOCKS.csv')).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['kind','from','to','bars_read','rows_written','first_read','last_read','status']);w.writerow(['REQUEST','2014.01.01 00:00:00','2014.01.31 23:59:00',count,count,first,last,'OK'])
 with (src/(base+'GAPS.csv')).open() as f,(p/(base+'GAPS.csv')).open('w',newline='') as g:
  r=csv.DictReader(f);w=csv.DictWriter(g,fieldnames=r.fieldnames);w.writeheader();w.writerows(x for x in r if x['next_time']<'2014.02.01')
 def run(expect,label):
  proc=subprocess.run([sys.executable,str(script),'--dir',str(p)],capture_output=True,text=True)
  print(label,proc.returncode,proc.stdout,sep='\n');assert proc.returncode==expect
 run(0,'Positive fixture')
 with (p/(base+'2014.csv')).open() as f: rows=f.readlines()
 parts=rows[100].strip().split(',');parts[11]='1.000000';rows[100]=','.join(parts)+'\n'
 (p/(base+'2014.csv')).write_text(''.join(rows))
 run(2,'Negative: corrupted RSI')
