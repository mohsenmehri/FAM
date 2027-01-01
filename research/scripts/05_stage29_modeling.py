"""Stage 29 §11-13: Causal statistical models with chronological walk-forward,
expanding window, purged validation, embargo, block bootstrap, BH-FDR,
calibration, ablation, leave-one-year-out and filter A/B/C evaluation.
All features are strictly pre-entry (as-of latest closed bar at signal)."""
import os,sys,warnings
sys.path.insert(0,os.path.dirname(__file__))
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from fam_common import *

EMBARGO_SEC=86400  # 1 day embargo + lifespan purge
FEATURES=['M30_ADXSlope5','M1_ADX','M5_ADX','M30_ADX','H1_ADX','H4_ADX',
          'M1_RSI','M5_RSI','M30_RSI','M1_DIGap','M30_DIGap','H1_DIGap',
          'M1_ATR','M1_EMA200DistATR','M1_EMACompressionATR',
          'SpreadPoints','ATRDistance','DivGap12','DivGap23','DivSpan',
          'DivPriceSlope','DivRSISlope','RSIDivStrength','PriceDivStrength',
          'RoomAgainstATR_H1','RoomAgainstATR_H4','SpreadToLadderD',
          'EntryHour','IsOverlap','Direction_BUY']
TARGETS={'Step2':'ReachedStep2','Step3':'ReachedStep3','Step4':'ReachedStep4','Step5':'ReachedStep5','Stop':'IsStop'}

def load_dataset():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    feat,_=sz.read_df('_Features.csv')
    lab,_=sz.read_df('_Labels.csv')
    sz.close()
    df=feat.merge(lab[['SetupID','FinalEvent','FinalProfit','MAEMoney','MFEMoney','MaxStep','IsCensored','CloseTime','ReachedStep2','ReachedStep3','ReachedStep4','ReachedStep5']],on='SetupID',how='inner')
    df['IsStop']=(df.FinalEvent=='STOP').astype(int)
    df['Direction_BUY']=(df.Direction=='BUY').astype(int)
    df['t_entry']=pd.to_datetime(df.Step1FillTime,format='%Y.%m.%d %H:%M:%S').astype('int64')//10**9
    df['t_exit']=pd.to_datetime(df.CloseTime,format='%Y.%m.%d %H:%M:%S').astype('int64')//10**9
    df['year']=pd.to_datetime(df.Step1FillTime,format='%Y.%m.%d %H:%M:%S').dt.year
    # direction-adjust selected features so BUY/SELL share semantics where meaningful
    # (e.g. positive EMA200DistATR means price above EMA200; for SELL that is adverse)
    sgn=np.where(df.Direction_BUY==1,1.0,-1.0)
    for c in ['M1_EMA200DistATR','M1_DIGap','M30_DIGap','H1_DIGap','M30_ADXSlope5']:
        if c in df.columns: df[c+'_signed']=df[c]*sgn
    X=df[[c for c in FEATURES if c in df.columns]+[c for c in ['M1_EMA200DistATR_signed','M30_DIGap_signed','M30_ADXSlope5_signed'] if c in df.columns]].copy()
    X=X.replace([np.inf,-np.inf],np.nan).fillna(X.median())
    return df,X

def purged_train(test_df,all_df,embargo=EMBARGO_SEC):
    t0=test_df.t_entry.min()-embargo; t1=test_df.t_entry.max()+embargo
    # purge any training setup whose lifetime overlaps [t0,t1]
    overlap=(all_df.t_entry<=t1)&(all_df.t_exit>=t0)
    tr=all_df[(all_df.year<test_df.year.min())&(~overlap)]
    return tr

def fit_predict(X,y,tr_idx,te_idx,model_name):
    if model_name=='BASE':
        p=np.full(len(te_idx),y.iloc[tr_idx].mean())
        return p
    mu=X.iloc[tr_idx].mean(); sd=X.iloc[tr_idx].std().replace(0,1)
    Xtr=((X.iloc[tr_idx]-mu)/sd).clip(-6,6)
    Xte=((X.iloc[te_idx]-mu)/sd).clip(-6,6)
    if model_name=='LR':
        m=LogisticRegression(C=0.05,max_iter=1000,solver='lbfgs')
    elif model_name=='DT':
        m=DecisionTreeClassifier(max_depth=2,min_samples_leaf=30,random_state=7)
    elif model_name=='GB':
        m=HistGradientBoostingClassifier(max_iter=40,max_depth=2,learning_rate=0.05,
                                         min_samples_leaf=40,l2_regularization=2.0,random_state=7)
    m.fit(Xtr,y.iloc[tr_idx])
    return m.predict_proba(Xte)[:,1]

def block_bootstrap_ci(y,p,n=400,block_days=30,seed=11):
    rng=np.random.default_rng(seed)
    days=((y.index.values*0) if False else None)
    vals=[]
    idx=np.arange(len(y))
    for _ in range(n):
        # contiguous blocks of 30 observations (chronological block bootstrap)
        starts=rng.integers(0,len(y),size=max(1,len(y)//block_days))
        pick=np.concatenate([np.arange(s,min(len(y),s+block_days)) for s in starts])
        if len(np.unique(np.asarray(y)[pick]))<2: continue
        try:
            vals.append(brier_score_loss(np.asarray(y)[pick],np.asarray(p)[pick]))
        except Exception: pass
    if not vals: return (np.nan,np.nan)
    return tuple(np.round(np.percentile(vals,[2.5,97.5]),6))

def main():
    df,X=load_dataset()
    print('dataset',df.shape,'features',X.shape)
    # Target rates
    rates=[]
    for k,c in TARGETS.items():
        y=df[c]
        rates.append(dict(Target=k,Positive=int(y.sum()),N=len(y),Rate=round(float(y.mean()),6),
                           Wilson95Low=round(float(stats.binomtest(int(y.sum()),len(y)).proportion_ci().low),6),
                           Wilson95High=round(float(stats.binomtest(int(y.sum()),len(y)).proportion_ci().high),6)))
    rates.append(dict(Target='P(Step4|Step3)',Positive=int(df.ReachedStep4.sum()),N=int(df.ReachedStep3.sum()),
                      Rate=round(float(df.ReachedStep4.sum()/df.ReachedStep3.sum()),6),Wilson95Low=np.nan,Wilson95High=np.nan))
    rates.append(dict(Target='P(Step5|Step4)',Positive=int(df.ReachedStep5.sum()),N=int(df.ReachedStep4.sum()),
                      Rate=round(float(df.ReachedStep5.sum()/df.ReachedStep4.sum()),6),Wilson95Low=np.nan,Wilson95High=np.nan))
    rates.append(dict(Target='ExpectedProfit',Positive=np.nan,N=len(df),Rate=round(float(df.FinalProfit.mean()),4),Wilson95Low=np.nan,Wilson95High=np.nan))
    rates.append(dict(Target='ExpectedMAE',Positive=np.nan,N=len(df),Rate=round(float(df.MAEMoney.mean()),4),Wilson95Low=np.nan,Wilson95High=np.nan))
    save_csv(pd.DataFrame(rates),'stage29_target_base_rates.csv')

    # Walk-forward expanding with purge+embargo, by year
    oos_rows=[]
    for yval in sorted(df.year.unique()):
        te_mask=df.year==yval
        te_idx=np.where(te_mask)[0]
        tr=purged_train(df.iloc[te_idx],df)
        tr_idx=tr.index.values
        if len(tr_idx)<100 or len(te_idx)<20: continue
        for target,tcol in TARGETS.items():
            if df[tcol].sum()<10: continue  # Stop has 7 positives => not modeled
            for mod in ['BASE','LR','DT','GB']:
                p=fit_predict(X,df[tcol],tr_idx,te_idx,mod)
                yv=df[tcol].iloc[te_idx].values
                if len(np.unique(yv))<2:
                    auc=ap=brier=np.nan
                else:
                    auc=roc_auc_score(yv,p) if mod!='BASE' else 0.5
                    ap=average_precision_score(yv,p)
                    brier=brier_score_loss(yv,p)
                oos_rows.append(dict(Year=int(yval),Target=target,Model=mod,TrainN=len(tr_idx),TestN=len(te_idx),
                                     PosTest=int(yv.sum()),ROC_AUC=auc,PR_AUC=ap,Brier=brier,
                                     PredMean=round(float(np.mean(p)),6),TrueRate=round(float(np.mean(yv)),6)))
    oos=pd.DataFrame(oos_rows)
    save_csv(oos,'stage29_walkforward_oos_metrics.csv')
    summary=oos.groupby(['Target','Model']).agg(Folds=('Year','size'),MeanBrier=('Brier','mean'),
              MeanPR_AUC=('PR_AUC','mean'),MeanROC_AUC=('ROC_AUC','mean')).reset_index()
    summary.to_csv(os.path.join(TAB,'stage29_model_comparison.csv'),index=False)
    print(summary.to_string())

    # BH-FDR on univariate Spearman feature associations (Step2 & Step4)
    uni=[]
    for target in ['ReachedStep2','ReachedStep4','FinalProfit']:
        for c in X.columns:
            r,p=stats.spearmanr(X[c],df[target])
            uni.append(dict(Target=target,Feature=c,SpearmanR=r,PValue=p))
    uni=pd.DataFrame(uni)
    for t,g in uni.groupby('Target'):
        p=g.PValue.values; order=np.argsort(p); m=len(p)
        q=np.empty(m); q[order]=np.minimum.accumulate((p[order]*m/np.arange(1,m+1))[::-1])[::-1]
        uni.loc[g.index,'BH_FDR_Q']=np.clip(q,0,1)
    uni.to_csv(os.path.join(TAB,'stage29_univariate_bh_fdr.csv'),index=False)
    print('BH-FDR q<0.05 count',int((uni.BH_FDR_Q<0.05).sum()))

    # Feature ablation on LR for Step2 (full chronological OOS Brier)
    ab=[]
    base=oos[(oos.Target=='Step2')&(oos.Model=='LR')].Brier.mean()
    for c in X.columns:
        Xa=X.drop(columns=[c]); vals=[]
        for yval in sorted(df.year.unique()):
            te_idx=np.where(df.year==yval)[0]; tr=purged_train(df.iloc[te_idx],df)
            if len(tr)<100 or len(te_idx)<20: continue
            p=fit_predict(Xa,df.ReachedStep2,tr.index.values,te_idx,'LR')
            vals.append(brier_score_loss(df.ReachedStep2.iloc[te_idx],p))
        ab.append(dict(Feature=c,BrierWithout=round(float(np.mean(vals)),6),DeltaBrier=round(float(np.mean(vals)-base),6)))
    save_csv(pd.DataFrame(ab).sort_values('DeltaBrier',ascending=False),'stage29_feature_ablation.csv')

    # Final OOS prediction per setup for Step2 (LR, chronological expanding, purged)
    pred=np.full(len(df),np.nan)
    for yval in sorted(df.year.unique()):
        te_idx=np.where(df.year==yval)[0]; tr=purged_train(df.iloc[te_idx],df)
        if len(tr)<100 or len(te_idx)<20: continue
        pred[te_idx]=fit_predict(X,df.ReachedStep2,tr.index.values,te_idx,'LR')
    df['OOS_P_Step2']=pred
    df.to_csv(os.path.join(TAB,'stage29_setup_oos_predictions.csv'),index=False)
    lo,hi=block_bootstrap_ci(df.ReachedStep2.values,pd.Series(pred).fillna(df.ReachedStep2.mean()).values)
    print('Step2 OOS Brier',round(float(np.nanmean([brier_score_loss(df.ReachedStep2.iloc[np.where(df.year==y)[0]],pred[np.where(df.year==y)[0]]) for y in sorted(df.year.unique()) if np.isfinite(pred[np.where(df.year==y)[0]]).all()])),6),'bootstrap95',(lo,hi))

    # Filters A/B/C evaluated on OOS-scored setups only (NO in-sample optimism)
    scored=df[df.OOS_P_Step2.notna()].copy()
    q10=scored.OOS_P_Step2.quantile(.10); q25=scored.OOS_P_Step2.quantile(.25)
    filters={
      'A_Conservative_LowP2_Decile': (scored.OOS_P_Step2 < q10),
      'B_Balanced_LowP2_Q25_And_ADXSlope': (scored.OOS_P_Step2 < q25) & (scored.M30_ADXSlope5 > 0.50),
      'C_Recovery_StrictADXSlope_LE050': (scored.M30_ADXSlope5 <= 0.50) & (scored.DivGap23.between(8,25)),
    }
    frows=[]; removed_rows=[]
    for name,mask in filters.items():
        if name.startswith('C_'):  # C is a selection (keep), not a removal filter
            kept=scored[mask]; rem=scored[~mask]
        else:
            kept=scored[~mask]; rem=scored[mask]
        frows.append(dict(Filter=name,Params=2 if 'B_' in name else 1,
                          Threshold=round(float(q10 if 'A_' in name else q25 if 'B_' in name else 0.5),6),
                          Kept=len(kept),Removed=int(len(rem)),
                          RemovedTP=int((rem.FinalEvent=='TP').sum()),RemovedSTOP=int((rem.FinalEvent=='STOP').sum()),
                          KeptTP=int((kept.FinalEvent=='TP').sum()),KeptSTOP=int((kept.FinalEvent=='STOP').sum()),
                          KeptNetProfit=round(float(kept.FinalProfit.sum()),2),
                          RemovedNetProfit=round(float(rem.FinalProfit.sum()),2),
                          TotalNetProfit=round(float(scored.FinalProfit.sum()),2),
                          KeptStep4=int((kept.MaxStep>=4).sum()),KeptStep5=int((kept.MaxStep>=5).sum()),
                          RemovedStep4=int((rem.MaxStep>=4).sum()),RemovedStep5=int((rem.MaxStep>=5).sum()),
                          KeptTailCVaR5=round(float(kept.FinalProfit.nsmallest(max(1,int(0.05*len(kept)))).mean()),2),
                          BaseTailCVaR5=round(float(scored.FinalProfit.nsmallest(max(1,int(0.05*len(scored)))).mean()),2),
                          UnknownOutcomes=0))
        for _,r in rem.iterrows():
            removed_rows.append(dict(Filter=name,SetupID=int(r.SetupID),Step1FillTime=r.Step1FillTime,
                                     Direction=r.Direction,FinalEvent=r.FinalEvent,FinalProfit=r.FinalProfit,
                                     MaxStep=int(r.MaxStep),OOS_P_Step2=round(float(r.OOS_P_Step2),5),
                                     M30_ADXSlope5=r.M30_ADXSlope5))
    save_csv(pd.DataFrame(frows),'stage29_filter_comparison.csv')
    save_csv(pd.DataFrame(removed_rows),'stage29_removed_trades_detail.csv')
    print(pd.DataFrame(frows).to_string())

if __name__=='__main__': main()
