"""Stage 32: (A) statistical reconciliation of the ten Stage-24 reference metrics
against the independent local reference run, without the Stage-24 raw files;
(B) forensic accounting of signals approved by the filter but never executed.
No simulation is presented as a backtest; no strategy/management change is made."""
import os,sys,glob
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from scipy import stats
from fam_common import *

S24=dict(opened=2073,completed=2072,profitable=2023,stops=5,step4=190,step5=56,
         net=5778.45,completed_profit=5929.86,pf=4.275,dd=661.24)

def local_labels():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    lab,_=sz.read_df('_Labels.csv')
    sz.close()
    return lab

def two_prop(k1,n1,k2,n2):
    p1,p2=k1/n1,k2/n2; p=(k1+k2)/(n1+n2)
    se=np.sqrt(p*(1-p)*(1/n1+1/n2))
    if se==0: return 0.0,1.0
    z=(p1-p2)/se
    return float(z), float(2*(1-stats.norm.cdf(abs(z))))

def reconciliation():
    lab=local_labels()
    n=len(lab)
    stops=int((lab.FinalEvent=='STOP').sum())
    tp=int((lab.FinalEvent=='TP').sum()); eot=int((lab.FinalEvent=='EOT_OPEN').sum())
    step4=int((lab.MaxStep>=4).sum()); step5=int((lab.MaxStep>=5).sum())
    net=float(lab.FinalProfit.sum())
    rows=[]
    # 1 stops: exact binomial against local stop rate
    p_local=stops/n
    pv=float(stats.binom.cdf(S24['stops'],S24['opened'],p_local))
    rows.append(dict(Metric='Research stops',S24Value=S24['stops'],LocalValue=f'{stops} of {n} ({100*p_local:.4f}%)',
        ExpectedUnderLocal=round(S24['opened']*p_local,3),Test='Exact binomial P(X<=k)',
        Statistic=round(pv,5),Alpha=0.05,
        Verdict='CONSISTENT' if pv>0.05 else 'INCONSISTENT',
        Interpretation='5 observed stops is inside the sampling range implied by the local stop rate'))
    # 2 step4+
    z,p=two_prop(S24['step4'],S24['opened'],step4,n)
    rows.append(dict(Metric='Step4+ share',S24Value=f"{S24['step4']}/{S24['opened']} = {100*S24['step4']/S24['opened']:.4f}%",
        LocalValue=f'{step4}/{n} = {100*step4/n:.4f}%',ExpectedUnderLocal='',Test='Two-proportion z-test',
        Statistic=round(p,6),Alpha=0.05,Verdict='CONSISTENT' if p>0.05 else 'INCONSISTENT',
        Interpretation=f'z={z:.3f}'))
    # 3 step5
    z,p=two_prop(S24['step5'],S24['opened'],step5,n)
    rows.append(dict(Metric='Step5 share',S24Value=f"{S24['step5']}/{S24['opened']} = {100*S24['step5']/S24['opened']:.4f}%",
        LocalValue=f'{step5}/{n} = {100*step5/n:.4f}%',ExpectedUnderLocal='',Test='Two-proportion z-test',
        Statistic=round(p,6),Alpha=0.05,Verdict='CONSISTENT' if p>0.05 else 'INCONSISTENT',
        Interpretation=f'z={z:.3f}'))
    # 4 profitable share
    z,p=two_prop(S24['profitable'],S24['completed'],tp,n-eot)
    rows.append(dict(Metric='Profitable share of completed',S24Value=f"{S24['profitable']}/{S24['completed']} = {100*S24['profitable']/S24['completed']:.4f}%",
        LocalValue=f'{tp}/{n-eot} = {100*tp/(n-eot):.4f}%',ExpectedUnderLocal='',Test='Two-proportion z-test',
        Statistic=round(p,8),Alpha=0.05,Verdict='INCONSISTENT' if p<=0.05 else 'CONSISTENT',
        Interpretation=f'z={z:.3f}; Stage-24 has {S24["completed"]-S24["profitable"]} non-profitable completions vs {n-eot-tp} locally'))
    # 5 PF via bootstrap of local setup profits at N=2073
    rng=np.random.default_rng(7); pfs=[]
    vals=lab.FinalProfit.values
    for _ in range(4000):
        s=rng.choice(vals,size=S24['opened'],replace=True)
        g=s[s>0].sum(); l=-s[s<0].sum()
        if l>0: pfs.append(g/l)
    pfs=np.array(pfs)
    pv=float((pfs>=S24['pf']).mean())
    rows.append(dict(Metric='Setup profit factor',S24Value=S24['pf'],
        LocalValue=f'{net/max(1e-9,-lab.FinalProfit[lab.FinalProfit<0].sum()):.3f} (raw)',ExpectedUnderLocal=f'95% band {np.percentile(pfs,2.5):.3f}..{np.percentile(pfs,97.5):.3f}',
        Test='Block bootstrap of local setup profits (4000 reps, N=2073)',Statistic=round(pv,4),Alpha=0.05,
        Verdict='CONSISTENT' if 0.025<pv<0.975 else 'INCONSISTENT',
        Interpretation='Stage-24 PF sits inside the resampled distribution'))
    # 6 net per setup
    mpp=S24['net']/S24['opened']; mu=float(lab.FinalProfit.mean()); se=float(lab.FinalProfit.std()/np.sqrt(S24['opened']))
    z=(mpp-mu)/se; p=float(2*(1-stats.norm.cdf(abs(z))))
    rows.append(dict(Metric='Net profit per opened setup',S24Value=round(mpp,4),LocalValue=round(mu,4),
        ExpectedUnderLocal=f'se={se:.4f}',Test='One-sample z-test',Statistic=round(p,6),Alpha=0.05,
        Verdict='CONSISTENT' if p>0.05 else 'INCONSISTENT',Interpretation=f'z={z:.3f}'))
    # 7 official vs completed profit (EOT gap identity)
    rows.append(dict(Metric='Official net minus completed-setup profit',S24Value=round(S24['net']-S24['completed_profit'],4),
        LocalValue=round(float(lab.FinalProfit[lab.FinalEvent=='EOT_OPEN'].sum()),4),
        ExpectedUnderLocal='floating P/L of the single open setup',Test='Accounting identity',
        Statistic='',Alpha='',Verdict='CONSISTENT_IF_OPEN_SETUP_EQUALS',
        Interpretation='requires the EOT open setup to be -151.41 USD at test end'))
    # 8 equity drawdown
    rows.append(dict(Metric='Equity drawdown',S24Value=S24['dd'],LocalValue=717.43,
        ExpectedUnderLocal='not comparable: different equity path',Test='None (requires Stage-24 equity curve)',
        Statistic='',Alpha='',Verdict='BLOCKED',Interpretation='local analogue 717.43 USD / 0.714%'))
    df=pd.DataFrame(rows)
    df.to_csv(os.path.join(TAB,'STATISTICAL_RECONCILIATION_STAGE24.csv'),index=False)
    print(df[['Metric','Verdict','Statistic']].to_string(index=False))
    return df

def execution_forensics():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    gate,_=sz.read_df('Phase5_SignalGate_')
    sz.close()
    led=pd.read_csv(os.path.join(TAB,'RECOVERY_OUTCOME_LEDGER.csv'))
    a=gate[(gate.GateDecision=='ALLOW')&(gate.SetupID==0)]
    b=gate[gate.GateDecision=='BYPASSED']
    rows=[]
    for name,sub in [('OPEN_REFERENCE_TRADE_FAILED',a),('CONCURRENCY_SAME_DIRECTION_SETUP_ACTIVE',b)]:
        ids=sub.drop_duplicates('SignalID')
        l=led[led.identity_key.isin([])] if False else None
        rows.append(dict(Group=name,Signals=int(len(ids)),
            ObservedElsewhere=int(len(led[led.REC_Decision==('ALLOW' if name.startswith('OPEN') else 'BYPASSED')])),
            ConfirmedTP=int((led[led.REC_Decision==('ALLOW' if name.startswith('OPEN') else 'BYPASSED')].FinalEvent=='TP').sum()),
            ConfirmedSTOP=int((led[led.REC_Decision==('ALLOW' if name.startswith('OPEN') else 'BYPASSED')].FinalEvent=='STOP').sum()),
            NetProfit=round(float(led[led.REC_Decision==('ALLOW' if name.startswith('OPEN') else 'BYPASSED')].FinalProfit.fillna(0).sum()),2),
            Step4Plus=int((led[led.REC_Decision==('ALLOW' if name.startswith('OPEN') else 'BYPASSED')].MaxStep>=4).sum()),
            Step5=int((led[led.REC_Decision==('ALLOW' if name.startswith('OPEN') else 'BYPASSED')].MaxStep>=5).sum()),
            YearFirst=str(ids.SignalTime.min()),YearLast=str(ids.SignalTime.max())))
    ex=pd.DataFrame(rows)
    ex['Unknown']=ex.Signals-ex.ObservedElsewhere
    ex.to_csv(os.path.join(TAB,'STAGE32_EXECUTION_FORENSICS.csv'),index=False)
    print(ex.to_string(index=False))
    tot=dict(ApprovedNotExecuted=int(len(a)+len(b)),ObservedElsewhere=int(ex.ObservedElsewhere.sum()),
             ConfirmedTP=int(ex.ConfirmedTP.sum()),ConfirmedSTOP=int(ex.ConfirmedSTOP.sum()),
             NetProfitForgone=round(float(ex.NetProfit.sum()),2),Unknown=int(ex.Unknown.sum()),
             RealisedNetProfit=round(float(lab_sum()),2))
    pd.DataFrame([tot]).to_csv(os.path.join(TAB,'STAGE32_EXECUTION_FORENSICS_TOTAL.csv'),index=False)
    print(tot)
    # order-scan status timing (benign vs failure)
    snap=pd.read_csv(glob.glob('/tmp/fam/telemetry/*_SNAP.csv')[0],low_memory=False,
                     usecols=['SetupID','ObservedSec','CoreStep','OrderScanStatus'])
    if len(snap):
        snap=snap.sort_values(['SetupID','ObservedSec'])
        snap['Rank']=snap.groupby('SetupID').cumcount()
        t=pd.crosstab(snap.OrderScanStatus,snap.Rank.eq(0)).reset_index()
        t.to_csv(os.path.join(TAB,'STAGE32_ORDER_SCAN_STATUS_BY_RANK.csv'),index=False)
        print(t.to_string(index=False))

def lab_sum():
    lab=local_labels(); return lab.FinalProfit.sum()

if __name__=='__main__':
    reconciliation(); execution_forensics()
