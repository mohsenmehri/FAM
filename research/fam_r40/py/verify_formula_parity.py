"""Proof 1: the MQL logic (ported in r40_reference.py) reproduces each research script's mask setup-for-setup.
Proof 2: effect of using the EA's raw pre-order D (R33 RawD) instead of the CSV's 2-decimal D."""
import pandas as pd, numpy as np, json, sys
sys.path.insert(0,'.'); from r40_reference import evaluate, A1
M=pd.read_parquet('/workspace/work/famres/out/master_aug.parquet')
A2r=pd.read_csv('a2_reference_scores.csv').set_index('SetupID').loc[M.SetupID]
inp=pd.DataFrame({'Side':M.Direction.values,'D_bps':M.D_over_price.values,'M15_RSI':M.M15_RSI.values,'M30_RSI':M.M30_RSI.values,
   'M30_CCI':M.M30_CCI.values,'M15_BB_Position':M.M15_BB_Position.values,'H1_DI_Aligned':M.H1_DI_Aligned.values,
   'M1_EMA200DistATR':M.M1_EMA200DistATR.values,'DI_AgainstCount':M.DI_AgainstCount.values,'TrendAgainstCount':M.TrendAgainstCount.values})
E=evaluate(inp)
# research references
fs=['D_over_price','H1_DI_Aligned','M1_EMA200DistATR_dir','M15_RSI_dir']; T=M[M.year<=2024]
def cdf(f,x): ref=np.sort(T[f].values); return np.searchsorted(ref,x)/len(ref)
ta_ref=sum(cdf(f,M[f].values) for f in fs)
h=M.H1_DI_Aligned.values; hf=np.nan_to_num(h,nan=A1['h1di_nanmedian'])
ref={2:ta_ref>=A1['trendalign_thr']['0.5'],3:ta_ref>=A1['trendalign_thr']['0.3'],9:hf>=A1['h1di_thr']['0.3'],
     1:A2r.F02.values==1,4:A2r.F06.values==1,5:A2r.F12.values==1,6:A2r.F17.values==1,7:A2r.F08.values==1,8:A2r.F18.values==1}
rows=[]
for k,v in ref.items():
    rows.append(dict(mode=k,research_keep=int(v.sum()),mql_port_keep=int(E[f'Pass{k}'].sum()),mismatching_setups=int((v!=(E[f'Pass{k}']==1)).sum())))
rows.append(dict(mode=10,research_keep=None,mql_port_keep=int(E.Pass10.sum()),mismatching_setups=None))
R=pd.DataFrame(rows).sort_values('mode'); print(R.to_string())
print('max |TA_score diff|',np.max(np.abs(E.TA_Score.values-ta_ref)),' max |logit p diff|',np.max(np.abs(E.Logit_P.values-A2r.risk_p.values)),
      ' BadFlags mismatches',int((E.BadFlags.values!=A2r.bad.values).sum()))
# t21 method vs exact
E21=evaluate(inp,cdf_method=1); print('table21 vs exact decision diffs: mode2',int((E21.Pass2!=E.Pass2).sum()),'mode3',int((E21.Pass3!=E.Pass3).sum()))
# rounded user thresholds
print('user-rounded thr 1.954/2.449 diffs:',int(((E.TA_Score>=1.954)!=(E.Pass2==1)).sum()),int(((E.TA_Score>=2.449)!=(E.Pass3==1)).sum()))
# raw D (pre-order) from R33
import glob
R33=pd.read_csv(glob.glob('/workspace/work/famres/data/csv/FAM_R33*')[0]); o=R33[R33.Result=='OPEN_RETURN_TRUE'][['SignalBar','Side','RawD']].rename(columns={'SignalBar':'SignalTime','Side':'Direction'})
J=M[['SignalTime','Direction','PlannedEntry']].merge(o,on=['SignalTime','Direction'],how='left'); assert J.RawD.notna().all()
inp2=inp.copy(); inp2['D_bps']=1e4*J.RawD.values/J.PlannedEntry.values
E2=evaluate(inp2); flips={k:int((E2[f'Pass{k}']!=E[f'Pass{k}']).sum()) for k in range(1,11)}
print('pre-order raw-D vs research rounded-D decision flips:',flips)
R['raw_preorder_D_flips']=R['mode'].map(flips)
R.to_csv('../verify_formula_parity.csv',index=False)
json.dump({'max_ta_diff':float(np.max(np.abs(E.TA_Score.values-ta_ref))),'max_logit_diff':float(np.max(np.abs(E.Logit_P.values-A2r.risk_p.values))),
 'table21_diff_m2':int((E21.Pass2!=E.Pass2).sum()),'table21_diff_m3':int((E21.Pass3!=E.Pass3).sum())},open('../verify_formula_parity_summary.json','w'))
