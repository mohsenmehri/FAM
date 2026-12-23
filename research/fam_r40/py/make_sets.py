"""SET files: the exact input values of the 3.6B fix2 baseline run (parsed from tester journal 20261223.log)
+ the R40 inputs. Only inp_r40_mode differs between the 11 files. UTF-16LE with BOM, CRLF (MT5 tester format)."""
import re, json, sys
src=open(sys.argv[1],encoding='utf-8-sig').read(); logi=sys.argv[2]
names=re.findall(r'(?m)^input\s+\w+\s+(\w+)\s*=',src)
vals={}
for l in open(logi):
    l=l.strip()
    if '=' in l and not l.startswith('='):
        k,v=l.split('=',1); vals[k]=v
A1=json.load(open('py/a1_locked_params.json'))
label={0:'Baseline',1:'Dbps_4_20',2:'TRENDALIGN_1954',3:'TRENDALIGN_2449',4:'Logit_F06',5:'Logit_F12',6:'Logit_F17',7:'Hybrid_F08',8:'Hybrid_F18',9:'H1DI_PRE',10:'RSI_M15M30_Dbps_6_15'}
for m,lab in label.items():
    lines=[f'; FAM_Research_4_0 | Mode {m} {lab} | baseline inputs = 3.6B fix2 run of 2026-12-23 (journal 20261223.log)']
    for n in names:
        if n.startswith('inp_r40_'): continue
        lines.append(f'{n}={vals[n]}')
    r40={'inp_r40_mode':m,'inp_r40_export':'true','inp_r40_ta_cdf_method':0,'inp_r40_ta_thr_m2':repr(A1['trendalign_thr']['0.5']),
         'inp_r40_ta_thr_m3':repr(A1['trendalign_thr']['0.3']),'inp_r40_h1di_thr':repr(A1['h1di_thr']['0.3']),'inp_r40_dbps_round_d_2dp':'false'}
    lines+= [f'{k}={v}' for k,v in r40.items()]
    open(f'sets/FAM_R40_Mode{m:02d}_{lab}.set','w',encoding='utf-16',newline='\r\n').write('\n'.join(lines)+'\n')
print(len(names))
