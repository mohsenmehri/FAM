"""02: add Gann (6 TF) + R33 gate fields; univariate screen of every numeric pre-entry feature vs
deep45 (MaxStep>=4), step5 and STOP. Time-split stability + Benjamini-Hochberg FDR.
Outputs: out/master_aug.parquet, out/univariate_screen.csv"""
import pandas as pd, numpy as np, re
from scipy.stats import mannwhitneyu
from sklearn.metrics import roc_auc_score
M=pd.read_parquet('out/master_setups.parquet')
G=pd.read_csv('data/csv/FAM_MT5Research_TESTER_123456_XAUUSD_1388708522_61805703_GannSignal.csv',sep=';')
G['key']=G.SignalTime+'|'+G.Side
G=G.drop_duplicates(['key','Timeframe'])
gcols=['SignedDistance1x1ATR','Above1x1','PrimaryFanBullish','SlopePricePerBar','AnchorAgeBars','Valid']
GP=G.pivot(index='key',columns='Timeframe',values=gcols)
GP.columns=[f'GANN_{tf}_{c}' for c,tf in GP.columns]
M['key']=M.SignalTime+'|'+M.Direction
M=M.merge(GP,left_on='key',right_index=True,how='left')
# direction-signed gann: + means price on the trade-favourable side of 1x1
sgn=np.where(M.is_buy==1,1,-1)
for tf in ['M1','M5','M15','M30','H1','H4']:
    M[f'GANN_{tf}_SignedDistDir']=M[f'GANN_{tf}_SignedDistance1x1ATR']*sgn
    M[f'GANN_{tf}_FanWithTrade']=(M[f'GANN_{tf}_PrimaryFanBullish']==M.is_buy).astype(float)
R=pd.read_csv('data/csv/FAM_R33_XAUUSD_M0_1388707200_7854.csv')
R=R[R.Result=='OPEN_RETURN_TRUE'].drop_duplicates('DecisionTime')
R=R[['DecisionTime','RawD','RSI15','RSI30','Close5','EMA200_5','AlignedDI','RSISpread','Lag3']].add_prefix('R33_')
M=M.merge(R,left_on='Step1FillTime',right_on='R33_DecisionTime',how='left')
# direction-signed versions of key directional indicators
for tf in ['M1','M5','M15','M30','H1','H4']:
    M[f'{tf}_RSI_dir']=np.where(M.is_buy==1,M[f'{tf}_RSI'],100-M[f'{tf}_RSI'])
    M[f'{tf}_EMA200DistATR_dir']=M[f'{tf}_EMA200DistATR']*sgn
    M[f'{tf}_CCI_dir']=M[f'{tf}_CCI']*sgn
    M[f'{tf}_MACD_Hist_dir']=M[f'{tf}_MACD_Hist']*sgn/M[f'{tf}_ATR']
    M[f'{tf}_BB_Position_dir']=np.where(M.is_buy==1,M[f'{tf}_BB_Position'],1-M[f'{tf}_BB_Position'])
    M[f'{tf}_Stoch_K_dir']=np.where(M.is_buy==1,M[f'{tf}_Stoch_K'],100-M[f'{tf}_Stoch_K'])
    M[f'{tf}_EMA200Slope5ATR_dir']=M[f'{tf}_EMA200Slope5ATR']*sgn
    M[f'{tf}_ROC10_ATR_dir']=M[f'{tf}_ROC10_ATR']*sgn
M['RSI_P3_dir']=np.where(M.is_buy==1,M.P3RSI,100-M.P3RSI)
M['period']=pd.cut(M.year,[2013,2019,2022,2027],labels=['P1_2014_19','P2_2020_22','P3_2023_26'])
M.to_parquet('out/master_aug.parquet')
LEAK=set(['MaxStep','ReachedStep2','ReachedStep3','ReachedStep4','ReachedStep5','HitTP1','HitTP2','HitTP3','HitEMA200','FinalProfit','MFEMoney','MAEMoney','MaxDDMoney','MaxDDPct','IsFinalized','IsCensored','IsExternalClose','deep45','step5','stop','SetupID','PositionID','year','is_buy','Balance','Equity','MAE_D','MFE_D','margin_min','underwater_min'])
PRICE_LEVEL=re.compile(r'(_EMA(20|50|100|200)(Forming)?$|_BB_(Upper|Lower|Middle)$|^Candle(Open|High|Low|Close)$|^(FillPrice|PlannedEntry|EMA200AtEntry|P[123]Price|TP[123]|BE[2345]|BE5Nominal|Step[2345]Level|R33_Close5|R33_EMA200_5)$|_MACD_(Main|Signal|Hist)$)')
num=[c for c in M.columns if M[c].dtype.kind in 'fi' and c not in LEAK and not c.startswith(('R35D_','R36B_')) and not c.endswith(('BarTime','Shift','FormingBarTime')) and 'Time' not in c and not PRICE_LEVEL.search(c)]
rows=[]
for tgt in ['deep45','step5','stop']:
    y=M[tgt].values
    for c in num:
        x=M[c].astype(float); ok=x.notna()&np.isfinite(x)
        if ok.sum()<500 or x[ok].nunique()<2: continue
        yy=y[ok]; xx=x[ok]
        if yy.sum()<20: continue
        auc=roc_auc_score(yy,xx)
        p=mannwhitneyu(xx[yy==1],xx[yy==0]).pvalue
        per={}
        for pr in M.period.cat.categories:
            m=ok&(M.period==pr)
            per[pr]=roc_auc_score(y[m],x[m]) if y[m].sum()>=5 and (y[m]==0).sum()>5 and x[m].nunique()>1 else np.nan
        signs=[np.sign(v-0.5) for v in per.values() if pd.notna(v)]
        rows.append(dict(target=tgt,feature=c,n=int(ok.sum()),pos=int(yy.sum()),auc=auc,auc_strength=abs(auc-0.5),p=p,
            **{'auc_'+k:v for k,v in per.items()},sign_stable=int(len(set(signs))==1 and len(signs)==3),
            forming='Forming' in c))
U=pd.DataFrame(rows)
for tgt in U.target.unique():
    m=U.target==tgt; p=U.loc[m,'p'].values; n=len(p); o=np.argsort(p); q=np.empty(n)
    q[o]=np.minimum.accumulate((p[o]*n/np.arange(1,n+1))[::-1])[::-1]; U.loc[m,'q_BH']=np.minimum(q,1)
U=U.sort_values(['target','auc_strength'],ascending=[True,False])
U.to_csv('out/univariate_screen.csv',index=False)
for tgt in ['deep45','step5','stop']:
    print(tgt, (U[(U.target==tgt)].q_BH<0.05).sum(), 'of', (U.target==tgt).sum())
    print(U[(U.target==tgt)&(U.sign_stable==1)&(~U.forming)].head(30)[['feature','auc','q_BH','auc_P1_2014_19','auc_P2_2020_22','auc_P3_2023_26']].to_string())
