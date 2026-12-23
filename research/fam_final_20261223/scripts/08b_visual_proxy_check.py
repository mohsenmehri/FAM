"""08b: quantitative proxies for the visual codes, applied to ALL setups, to test whether a visual pattern seen in stops is
distinctive (base-rate check). Output out/visual_proxy_baserates.csv"""
import pandas as pd, numpy as np
M=pd.read_parquet('out/master_aug.parquet')
M['RSI_div_abs']=(M.P3RSI-M.P1RSI).abs()
prox={'B_entrenched_counter_trend':(M.M1_EMA200DistATR_dir<-1)&(M.M1_EMA200Slope5ATR_dir<0)&(M.H1_EMA200DistATR_dir<0),
      'A_counter_impulse(M15 ROC10 against >2 ATR)':(M.M15_ROC10_ATR_dir< -2),
      'C_flat_RSI_div(|P3-P1|<5)':M.RSI_div_abs<5,
      'D_spike_bar(CandleATRNorm>3)':M.CandleATRNorm>3,
      'F_large_D(75D>300$)':75*M.D>300}
grp={'STOP':M.stop==1,'DEEP45_noSTOP':(M.deep45==1)&(M.stop==0),'HEALTHY_S1-3':(M.MaxStep<=3)&(M.stop==0)}
rows=[]
for k,m in prox.items():
    r=dict(proxy=k)
    for g,gm in grp.items(): r['rate_'+g]=m[gm].mean()
    r['stop_rate_if_true']=M.stop[m].mean(); r['stop_rate_if_false']=M.stop[~m].mean()
    r['deep45_if_true']=M.deep45[m].mean(); r['deep45_if_false']=M.deep45[~m].mean(); r['n_true']=int(m.sum())
    rows.append(r)
P=pd.DataFrame(rows); P.to_csv('out/visual_proxy_baserates.csv',index=False); print(P.to_string())
