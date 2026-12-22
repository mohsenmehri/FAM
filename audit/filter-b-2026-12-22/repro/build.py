import pandas as pd,os,numpy as np
R="/workspace/work/audit/Files/FAM_Runs/20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1/"
A="/workspace/work/audit/FAM_Stop_Atlas/"
g=lambda s:R+[f for f in os.listdir(R) if f.endswith(s)][0]
L=pd.read_csv(g('Labels.csv'),low_memory=False)
F=pd.read_csv(g('Features.csv'),low_memory=False)
S=pd.read_csv(g('TradingDivergenceSignals.csv'),sep=';',low_memory=False)
S=S[S.WasExecuted==1]
print('exec signals',len(S),S.SetupID.nunique())
fcols=['SetupID','Direction','Step1FillTime','SignalTime','FeatureAsOfTime','ATRDistance','SpreadPoints','Balance','H1_BarTime','H1_Valid','H1_DIPlus','H1_DIMinus','H1_ADX','M15_DIPlus','M15_DIMinus','M15_ADX','M15_Valid','M1_ATR','M1_ATRRegime','M1_ADX','M1_RSI','M1_EMA200DistATR','H1_EMA200DistATR','M5_DIPlus','M5_DIMinus','M5_Valid','H4_DIPlus','H4_DIMinus','H4_Valid','ConfirmationAfterP3','RSIReclaimAfterP3','DivSpan','DivGapRatio','CounterEMA200','M1_EMAOrder','H1_EMAOrder','M1_TrendRegime','H1_TrendRegime','H1_ATRRegime','M15_ATRRegime']
fcols=[c for c in fcols if c in F.columns]
scols=['SetupID','SignalID','ConfirmationTime','ConfirmationAvailableTime','P1Time','P2Time','P3Time','P1RSITime','P3RSITime','P1Price','P3Price','P1RSI','P2RSI','P3RSI','RSILag1','RSILag2','RSILag3','Gap12','Gap23','Span','PriceSpreadATR14','RSISpread','MinPromATR14','PromP3ATR14','GapSymmetry','PriceSlope12PerBar','PriceSlope23PerBar']
d=L[['SetupID','MaxStep','FinalEvent','FinalProfit','MaxDDMoney','CloseTime']].merge(F[fcols],on='SetupID').merge(S[scols],on='SetupID',how='left')
d['t']=pd.to_datetime(d.Step1FillTime,format='%Y.%m.%d %H:%M:%S')
d['year']=d.t.dt.year
d['buy']=(d.Direction=='BUY')
sg=np.where(d.buy,1,-1)
d['h1di']=np.where(d.H1_Valid==1,sg*(d.H1_DIPlus-d.H1_DIMinus),np.nan)
d['m15di']=np.where(d.M15_Valid==1,sg*(d.M15_DIPlus-d.M15_DIMinus),np.nan)
d['h4di']=np.where(d.H4_Valid==1,sg*(d.H4_DIPlus-d.H4_DIMinus),np.nan) if 'H4_Valid' in d else np.nan
d['D']=d.ATRDistance
d['absRSI']=d.RSISpread.abs()
d['stop']=d.FinalEvent.isin(['STOP','EOT_OPEN'])
d['s4']=d.MaxStep>=4; d['s5']=d.MaxStep>=5
d['A0']=(d.D>=1)&(d.D<3)
d['r10']=d.absRSI>=10
d['h1ok']=d.h1di>0
d['A']=d.A0&(d.r10|d.h1ok)
d['B']=d.A&(d.RSILag3==0)
# atlas join
at=pd.read_csv(A+'setups.csv',encoding='utf-8-sig')
d=d.merge(at[['SetupID','netUSD','A','B','D','H1di','RSISpread']].rename(columns={'A':'A_atl','B':'B_atl','D':'D_atl','H1di':'H1di_atl','RSISpread':'RSI_atl'}),on='SetupID')
d.to_pickle('/workspace/work/audit/py/d.pkl')
print(d.shape)
print('D match',(abs(d.D-d.D_atl)<0.005).mean(),'B match',(d.B==d.B_atl).mean(),'A match',(d.A==d.A_atl).mean())
print('h1 match',np.nanmax(abs(d.h1di-d.H1di_atl)))
def st(m,pnl='netUSD'):
    x=d[m];return dict(n=len(x),r4=round(100*x.s4.mean(),2),r5=round(100*x.s5.mean(),2),stop=int(x.stop.sum()),net=round(x[pnl].sum(),2),netLabel=round(x.FinalProfit.sum(),2))
for k,m in [('base',d.SetupID>0),('A0',d.A0),('A',d.A),('B',d.B)]: print(k,st(m))
