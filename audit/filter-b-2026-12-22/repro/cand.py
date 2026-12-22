import pandas as pd,numpy as np,glob
f=glob.glob('/workspace/work/audit/Files/FAM_Runs/*/*DivergenceCandidates.csv')[0]
cols=['ConfirmationTime','Side','PatternType','PivotScale','P1Time','P2Time','P3Time','RSILag3','RSISpread','LineClearPass','LegacyFiltersPass','LegacyZonePass','QualityScore','ValidComboCountOnPivot','CandidateRankOnPivot','RunnerUpQualityScore','PriceSpreadATR14','MinPromATR14','GapSymmetry']
C=pd.read_csv(f,sep=';',usecols=cols)
print(C.shape); print(C.PatternType.value_counts()); print(C.PivotScale.value_counts()); print(C.CandidateRankOnPivot.value_counts().head()); print(C.ValidComboCountOnPivot.describe())
d=pd.read_pickle('/workspace/work/audit/py/d2.pkl')
C=C[(C.PatternType=='REGULAR')]
k=C.merge(d[['SetupID','ConfirmationTime','Direction','P1Time','P2Time','P3Time','RSILag3','RSISpread','B','A0','h1ok','s4','s5','stop','netUSD']].rename(columns={'Direction':'Side'}),on=['ConfirmationTime','Side'],suffixes=('_c',''))
print('matched rows',len(k),'setups',k.SetupID.nunique())
k['same']=(k.P1Time_c==k.P1Time)&(k.P2Time_c==k.P2Time)&(k.P3Time_c==k.P3Time)
print('same combo share',k.groupby('SetupID').same.any().mean())
k['valid']=(k.LineClearPass==1)&(k.LegacyFiltersPass==1)
# best candidate per setup (any scale), valid
g=k.sort_values('QualityScore',ascending=False).groupby('SetupID').head(1)
g['bestB_parts']=((g.RSISpread_c.abs()>=10)|g.h1ok)&(g.RSILag3_c==0)
g['tradeB_parts']=((g.RSISpread.abs()>=10)|g.h1ok)&(g.RSILag3==0)
x=g[g.A0]
print('D-band setups with candidate',len(x))
print('trade combo passes RSI|H1 & lag0:',x.tradeB_parts.sum(),' best-score combo passes:',x.bestB_parts.sum(),' either:',(x.tradeB_parts|x.bestB_parts).sum())
for lab,m in [('trade-combo B',x.tradeB_parts),('best-combo B',x.bestB_parts),('best-only (new)',x.bestB_parts&~x.tradeB_parts),('trade-only (lost)',x.tradeB_parts&~x.bestB_parts)]:
    y=x[m]; print(lab,len(y),'r4',round(100*y.s4.mean(),2),'r5',round(100*y.s5.mean(),2),'stop',int(y.stop.sum()),'net',round(y.netUSD.sum(),1))
print('valid combos per pivot among exec:',g.ValidComboCountOnPivot.value_counts().sort_index().head(10).to_dict())
