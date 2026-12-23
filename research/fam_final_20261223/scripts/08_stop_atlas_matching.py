"""08: stop atlas - for each of the 105 research stops: 5 nearest SUCCESSFUL setups (MaxStep<=3, TP, same direction)
matched on regime features; paired comparison of non-matched indicators (Wilcoxon signed-rank + BH);
merges manual visual coding (out/visual_codes_raw.txt, coded by viewing every stop screenshot).
Outputs: out/atlas_matches.csv, out/atlas_paired_tests.csv, out/visual_coding.csv, out/visual_code_summary.csv"""
import pandas as pd, numpy as np
from scipy.stats import wilcoxon
M=pd.read_parquet('out/master_aug.parquet')
MATCH=['D_over_price','D_over_ATR','M1_EMA200DistATR_dir','H1_EMA200DistATR_dir','M1_ATRRegime','H1_ADX','EntryHour','year']
W=M[(M.MaxStep<=3)&(M.stop==0)]
Z=M[MATCH].astype(float); med=Z.median(); iqr=(Z.quantile(.75)-Z.quantile(.25)).replace(0,1)
Zs=(Z-med)/iqr; Zs['year']=Zs['year']*2   # emphasise time proximity
rows=[]
for _,s in M[M.stop==1].iterrows():
    cand=W[W.Direction==s.Direction]
    d=np.sqrt(((Zs.loc[cand.index]-Zs.loc[s.name])**2).sum(axis=1))
    nn=d.nsmallest(5)
    for rank,(i,dist) in enumerate(nn.items(),1):
        rows.append(dict(StopSetupID=s.SetupID,rank=rank,WinSetupID=M.loc[i,'SetupID'],distance=dist,WinMaxStep=M.loc[i,'MaxStep'],WinProfit=M.loc[i,'FinalProfit'],WinTime=M.loc[i,'Step1FillTime']))
A=pd.DataFrame(rows); A.to_csv('out/atlas_matches.csv',index=False)
TEST=[c for c in ['M1_RSI_dir','M5_RSI_dir','M15_RSI_dir','M30_RSI_dir','H1_RSI_dir','H4_RSI_dir','M1_ADX','M5_ADX','M15_ADX','M30_ADX','H1_ADX','H4_ADX',
 'M1_DI_Aligned','M5_DI_Aligned','M15_DI_Aligned','M30_DI_Aligned','H1_DI_Aligned','H4_DI_Aligned','M5_EMA200DistATR_dir','M15_EMA200DistATR_dir','M30_EMA200DistATR_dir','H4_EMA200DistATR_dir',
 'M1_EMA200Slope5ATR_dir','M15_EMA200Slope5ATR_dir','H1_EMA200Slope5ATR_dir','M1_BB_Position_dir','M15_BB_Position_dir','H1_BB_Position_dir','M1_BB_Width_ATR','M15_BB_Width_ATR','H1_BB_Width_ATR',
 'M1_CCI_dir','M15_CCI_dir','H1_CCI_dir','M1_MACD_Hist_dir','M15_MACD_Hist_dir','H1_MACD_Hist_dir','M1_Stoch_K_dir','M15_Stoch_K_dir','H1_Stoch_K_dir',
 'GANN_M15_SignedDistDir','GANN_H1_SignedDistDir','GANN_H4_SignedDistDir','GANN_H1_FanWithTrade',
 'DivGap12','DivGap23','DivSpan','DivGapRatio','PriceDivStrength','RSIDivStrength','DivPriceSlope','DivRSISlope','DivergenceAngle','ConfirmationAfterP3','RSI_P3_dir','R33_RSISpread',
 'TrendAgainstCount','DI_AgainstCount','RoomAgainstATR_H1','RoomWithATR_H1','SignalCLV','SignalBodyRatio','CandleATRNorm','SpreadATRNorm','M1_EMACompressionATR','M1_ROC10_ATR_dir','M15_ROC10_ATR_dir','H1_ROC10_ATR_dir'] if c in M]
idx=M.set_index('SetupID')
pt=[]
for f in TEST:
    diffs=[]
    for sid,g in A.groupby('StopSetupID'):
        sv=idx.at[sid,f]; wv=idx.loc[g.WinSetupID,f].mean()
        if pd.notna(sv) and pd.notna(wv): diffs.append(sv-wv)
    diffs=np.array(diffs)
    if len(diffs)<30 or np.allclose(diffs,0): continue
    p=wilcoxon(diffs).pvalue
    pt.append(dict(feature=f,n_pairs=len(diffs),median_diff_stop_minus_win=np.median(diffs),mean_diff=diffs.mean(),frac_stop_higher=(diffs>0).mean(),p=p,
       scale_iqr_all=(M[f].quantile(.75)-M[f].quantile(.25)),std_effect=np.median(diffs)/max(1e-9,(M[f].quantile(.75)-M[f].quantile(.25)))))
T=pd.DataFrame(pt); p=T.p.values; n=len(p); o=np.argsort(p); q=np.empty(n); q[o]=np.minimum.accumulate((p[o]*n/np.arange(1,n+1))[::-1])[::-1]; T['q_BH']=np.minimum(q,1)
T=T.sort_values('p'); T.to_csv('out/atlas_paired_tests.csv',index=False)
print(T.head(20).to_string())
V=pd.read_csv('out/visual_codes_raw.txt',sep='|',header=None,names=['SetupID','codes','note'])
CODE={'A':'counter_impulse_breakout','B':'entrenched_counter_trend','C':'flat_shallow_RSI_div','D':'news_spike_bar','E':'no_clear_visual_flaw','F':'stopped_before_S5_due_to_large_D'}
for k,v in CODE.items(): V[v]=V.codes.str.contains(k).astype(int)
V=V.merge(M[['SetupID','Step1FillTime','Direction','MaxStep','D','D_over_price','FinalProfit','year','P1RSI','P3RSI','M1_EMA200DistATR_dir','H1_DI_Aligned']],on='SetupID')
V.to_csv('out/visual_coding.csv',index=False)
S=pd.DataFrame({'code':list(CODE.values()),'n':[V[v].sum() for v in CODE.values()]}); S['pct']=S.n/len(V)*100
S.to_csv('out/visual_code_summary.csv',index=False); print(S)
# quantitative check of visual hypothesis C (flat RSI): |P3RSI-P1RSI| stops vs matched winners
M['RSI_div_abs']=(M.P3RSI-M.P1RSI).abs()
sv=idx.loc[A.StopSetupID.unique()].assign(r=lambda d:(d.P3RSI-d.P1RSI).abs()).r
wv=A.groupby('StopSetupID').WinSetupID.apply(lambda w:(idx.loc[w,'P3RSI']-idx.loc[w,'P1RSI']).abs().mean())
print('RSI div abs: stops median',sv.median(),'matched winners median',wv.median(),'wilcoxon p',wilcoxon(sv.values-wv.loc[sv.index].values).pvalue)
