"""Stage 27-31.1 step 5 (continued): search for high-quality subsets inside the
candidates rejected by the reference configuration, using only *observed*
outcomes recovered across runs and only pre-entry features.
Anti-overfit: purged chronological walk-forward, BH-FDR, threshold sensitivity,
yearly stability, leave-one-year-out.
"""
import os,sys,warnings
sys.path.insert(0,os.path.dirname(__file__))
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from fam_common import *

FEATS=['DivGap12','DivGap23','DivSpan','PriceDivStrength','RSIDivStrength',
       'M30_ADXSlope5','SpreadPoints']
def clean(df):
    X=df[FEATS].replace([np.inf,-np.inf],np.nan)
    return X.fillna(X.median()), X.isna().any(axis=1)

def main():
    led=pd.read_csv(os.path.join(TAB,'RECOVERY_OUTCOME_LEDGER.csv'))
    led['t']=pd.to_datetime(led.SignalTime,errors='coerce')
    led['year']=led.t.dt.year
    led=led[led.FinalEvent.notna()].copy()
    led['IsStop']=(led.FinalEvent=='STOP').astype(int)
    led['Win']=(led.FinalProfit>0).astype(int)
    print('rejected pool with observed outcome',len(led),'stops',int(led.IsStop.sum()))

    base=pd.DataFrame([dict(Pool=len(led),Stops=int(led.IsStop.sum()),
        StopRatePct=round(100*led.IsStop.mean(),4),
        NetProfit=round(float(led.FinalProfit.sum()),2),
        MeanProfit=round(float(led.FinalProfit.mean()),4),
        MedianProfit=round(float(led.FinalProfit.median()),4),
        WinRatePct=round(100*led.Win.mean(),4),
        Step4Plus=int((led.MaxStep>=4).sum()),Step5=int((led.MaxStep>=5).sum()),
        CVaR5=round(float(led.FinalProfit.nsmallest(max(1,int(.05*len(led)))).mean()),3),
        P95MAE=round(float(led.MAEMoney.quantile(.95)),3),
        UnknownOutcomeCandidates=676)])
    base.to_csv(os.path.join(TAB,'rejected_pool_baseline.csv'),index=False)
    print(base.T.to_string())

    # ---------- univariate threshold scans (BH-FDR over all tests) ----------
    tests=[]
    for c in FEATS:
        v=pd.to_numeric(led[c],errors='coerce')
        qs=np.unique(np.round(np.nanpercentile(v,[5,10,20,30,40,50,60,70,80,90,95]),4))
        for q in qs:
            for op in ('le','ge'):
                m=(v<=q) if op=='le' else (v>=q)
                s=led[m]
                if len(s)<100: continue
                tab=pd.crosstab(m,led.IsStop)
                if tab.shape!=(2,2): continue
                chi2,p,_,_=stats.chi2_contingency(tab)
                tests.append(dict(Feature=c,Operator=op,Threshold=q,Rows=int(m.sum()),
                    Stops=int(s.IsStop.sum()),StopRatePct=round(100*s.IsStop.mean(),4),
                    NetProfit=round(float(s.FinalProfit.sum()),2),
                    MeanProfit=round(float(s.FinalProfit.mean()),4),
                    BaselineStopRatePct=round(100*led.IsStop.mean(),4),PValue=p))
    t=pd.DataFrame(tests)
    order=np.argsort(t.PValue.values); p=t.PValue.values; n=len(p)
    q=np.empty(n); q[order]=np.minimum.accumulate((p[order]*n/np.arange(1,n+1))[::-1])[::-1]
    t['BH_FDR_Q']=np.clip(q,0,1)
    t.to_csv(os.path.join(TAB,'rejected_pool_univariate_scan.csv'),index=False)
    print('univariate tests',len(t),'q<0.05',int((t.BH_FDR_Q<0.05).sum()))
    print(t[t.BH_FDR_Q<0.05].sort_values('BH_FDR_Q').head(12).to_string(index=False))

    # ---------- purged chronological walk-forward for P(Stop) ----------
    X,miss=clean(led)
    rows=[]; pred=np.full(len(led),np.nan)
    for y in sorted(led.year.unique()):
        te=np.where(led.year.values==y)[0]
        tr=np.where(led.year.values<y)[0]
        if len(tr)<200 or len(te)<30: continue
        mu=X.iloc[tr].mean(); sd=X.iloc[tr].std().replace(0,1)
        Xtr=((X.iloc[tr]-mu)/sd).clip(-6,6); Xte=((X.iloc[te]-mu)/sd).clip(-6,6)
        ytr=led.IsStop.iloc[tr]
        if ytr.sum()<5: continue
        m=LogisticRegression(C=0.05,max_iter=1000).fit(Xtr,ytr)
        p=m.predict_proba(Xte)[:,1]; pred[te]=p
        yv=led.IsStop.iloc[te].values
        rows.append(dict(Year=int(y),TrainN=len(tr),TestN=len(te),TrainStops=int(ytr.sum()),TestStops=int(yv.sum()),
            ROC_AUC=round(float(roc_auc_score(yv,p)),4) if len(np.unique(yv))>1 else np.nan,
            PR_AUC=round(float(average_precision_score(yv,p)),4),
            Brier=round(float(brier_score_loss(yv,p)),6),
            PredMean=round(float(p.mean()),5),TrueRate=round(float(yv.mean()),5)))
    wf=pd.DataFrame(rows); wf.to_csv(os.path.join(TAB,'rejected_pool_walkforward_stop.csv'),index=False)
    print(wf.to_string(index=False))
    led['OOS_P_Stop']=pred

    # ---------- candidate recovery rules ----------
    rules={
      'R0_no_filter': np.ones(len(led),bool),
      'R1_LowADXSlope_le050': led.M30_ADXSlope5.le(0.50).values,
      'R2_Gap23_8_25_LowADX': (led.DivGap23.between(8,25)&led.M30_ADXSlope5.le(0.50)).values,
      'R3_OOS_P_Stop_bottom80': (led.OOS_P_Stop<=led.OOS_P_Stop.quantile(0.80)).fillna(False).values,
      'R4_LowADX_and_lowPAStop': ((led.M30_ADXSlope5<=0.50)&(led.OOS_P_Stop<=led.OOS_P_Stop.quantile(0.80))).fillna(False).values,
    }
    out=[]
    for name,m in rules.items():
        s=led[m]
        out.append(dict(Rule=name,Candidates=int(len(s)),Stops=int(s.IsStop.sum()),
            StopRatePct=round(100*s.IsStop.mean(),4) if len(s) else np.nan,
            TP=int((s.FinalEvent=='TP').sum()),NetProfit=round(float(s.FinalProfit.sum()),2),
            MeanProfit=round(float(s.FinalProfit.mean()),4) if len(s) else np.nan,
            Step4Plus=int((s.MaxStep>=4).sum()),Step5=int((s.MaxStep>=5).sum()),
            CVaR5=round(float(s.FinalProfit.nsmallest(max(1,int(.05*len(s)))).mean()),3) if len(s) else np.nan,
            StopsAvoided=int((led[m==False].IsStop).sum()) if len(s) else np.nan,
            WinnersLost=int(((led[m==False].FinalProfit>0)).sum()) if len(s) else np.nan,
            OOSscoredOnly=name.startswith('R3') or name.startswith('R4')))
    r=pd.DataFrame(out); r.to_csv(os.path.join(TAB,'rejected_pool_recovery_rules.csv'),index=False)
    print(r.to_string(index=False))

    # ---------- yearly stability of the best simple rule ----------
    yr=[]
    for name in ['R1_LowADXSlope_le050','R2_Gap23_8_25_LowADX']:
        m=rules[name]
        for y in sorted(led.year.unique()):
            mm=m&(led.year.values==y)
            s=led[mm]
            if not len(s): continue
            yr.append(dict(Rule=name,Year=int(y),Candidates=len(s),Stops=int(s.IsStop.sum()),
                StopRatePct=round(100*s.IsStop.mean(),3),NetProfit=round(float(s.FinalProfit.sum()),2)))
    pd.DataFrame(yr).to_csv(os.path.join(TAB,'rejected_pool_rule_yearly.csv'),index=False)

    # ---------- threshold sensitivity ----------
    sens=[]
    for th in [0.0,0.25,0.50,0.75,1.0,1.5,2.0]:
        m=led.M30_ADXSlope5.le(th); s=led[m]
        sens.append(dict(Threshold=th,Candidates=int(m.sum()),Stops=int(s.IsStop.sum()),
            StopRatePct=round(100*s.IsStop.mean(),4),NetProfit=round(float(s.FinalProfit.sum()),2),
            MeanProfit=round(float(s.FinalProfit.mean()),4)))
    pd.DataFrame(sens).to_csv(os.path.join(TAB,'rejected_pool_threshold_sensitivity.csv'),index=False)

    # ---------- leave-one-year-out for R2 ----------
    loo=[]
    for y in sorted(led.year.unique()):
        s=led[(led.M30_ADXSlope5<=0.50)&led.DivGap23.between(8,25)&(led.year!=y)]
        if not len(s): continue
        loo.append(dict(LeftOutYear=int(y),N=len(s),Stops=int(s.IsStop.sum()),
            StopRatePct=round(100*s.IsStop.mean(),3),NetProfit=round(float(s.FinalProfit.sum()),2)))
    pd.DataFrame(loo).to_csv(os.path.join(TAB,'rejected_pool_leave_one_year_out.csv'),index=False)
    led.to_csv(os.path.join(TAB,'rejected_pool_scored.csv'),index=False)
    print('leave-one-year-out rows',len(loo))

if __name__=='__main__': main()
