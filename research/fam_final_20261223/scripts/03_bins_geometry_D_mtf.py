"""03: quintile tables (deep45, step5, stop, beyond-L5, mean actual PnL) for curated feature families:
divergence geometry, D normalisations, MTF indicators (RSI/ADX/DI/EMA/BB/CCI/MACD/Stoch), Gann, structure.
Output: out/bins_curated.csv, out/feature_families.csv"""
import pandas as pd, numpy as np
from scipy.stats import spearmanr
M=pd.read_parquet('out/master_aug.parquet')
M['beyondL5']=(M.MAE_D>12).astype(int)
fam={}
fam['geometry']=['DivGap12','DivGap23','DivSpan','DivGapRatio','PriceDivStrength','RSIDivStrength','DivPriceSlope','DivRSISlope','DivergenceAngle','ConfirmationAfterP3','RSIReclaimAfterP3','RSI_P3_dir','R33_RSISpread','R33_Lag3','BarsSinceSignal']
fam['D_norm']=['D','D_over_ATR','D_over_price','D_over_spread','SpreadToLadderD','M1_ATRRegime','M5_ATRRegime','H1_ATRRegime']
tfs=['M1','M5','M15','M30','H1','H4']
for ind,cols in {'RSI':['RSI_dir'],'ADX':['ADX','ADXSlope5'],'DI':['DI_Aligned','DIGap'],'EMA':['EMA200DistATR_dir','EMA200Slope5ATR_dir','EMACompressionATR'],'BB':['BB_Position_dir','BB_Width_ATR'],'CCI':['CCI_dir'],'MACD':['MACD_Hist_dir'],'Stoch':['Stoch_K_dir'],'ROC':['ROC10_ATR_dir']}.items():
    fam[ind]=[f'{tf}_{c}' for tf in tfs for c in cols]
fam['Gann']=[f'GANN_{tf}_{c}' for tf in tfs for c in ['SignedDistDir','FanWithTrade','AnchorAgeBars']]
fam['structure']=['BreakOfStructureFlag','ChangeOfCharacterFlag','BarsSinceBOS','BarsSinceCHoCH','StructureEventDirectionMatch','RangePositionSinceBOS','TrendAgainstCount','TrendWithCount','DI_AgainstCount','RoomAgainstATR_H1','RoomWithATR_H1','RoomAgainstATR_H4','RoomWithATR_H4','MTFEMA200Align','MTFDIAlign','CounterEMA200']
fam['session_candle']=['EntryHour','SessionID','SignalCLV','SignalBodyRatio','CandleATRNorm','SpreadATRNorm','TickVolume']
rows=[]; frows=[]
for f,cols in fam.items():
    for c in cols:
        if c not in M: continue
        frows.append(dict(family=f,feature=c))
        x=M[c].astype(float)
        ok=x.notna()
        if x[ok].nunique()<=6: b=x
        else: b=pd.qcut(x.rank(method='first'),5,labels=False)
        g=M[ok].groupby(b[ok])
        t=g.agg(n=('SetupID','size'),lo=(c,'min'),hi=(c,'max'),deep45=('deep45','mean'),step5=('step5','mean'),stop=('stop','sum'),beyondL5=('beyondL5','mean'),pnl_mean=('FinalProfit','mean'))
        rho=spearmanr(t.index,t.deep45).correlation if len(t)>2 else np.nan
        for i,r in t.reset_index().iterrows():
            rows.append(dict(family=f,feature=c,bin=i,**r.drop(labels=[t.index.name or 'index'],errors='ignore').to_dict(),bins_spearman_deep=rho))
B=pd.DataFrame(rows); B.to_csv('out/bins_curated.csv',index=False)
pd.DataFrame(frows).to_csv('out/feature_families.csv',index=False)
# summarise spread between best and worst bin for deep45
S=B.groupby(['family','feature']).agg(deep_min=('deep45','min'),deep_max=('deep45','max'),rho=('bins_spearman_deep','first'),stop_min=('stop','min'),stop_max=('stop','max')).reset_index()
S['deep_ratio']=S.deep_max/S.deep_min.clip(lower=1e-3)
print(S.sort_values('deep_ratio',ascending=False).head(40).to_string())
print(B[B.feature.isin(['D_over_price','D','M1_EMA200DistATR_dir','DivGapRatio','RSI_P3_dir','H1_DI_Aligned'])].to_string())
