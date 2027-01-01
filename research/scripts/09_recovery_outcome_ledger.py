"""Stage 27-31.1 step 5: RECOVERY_OUTCOME_LEDGER.
Links every observed candidate identity (SignalTime+Direction+exact 3-pivot
identifier) across all 45 local runs so that candidates rejected by one
configuration receive *actually observed* outcomes from configurations that
executed them. No outcome is simulated or guessed; unexecuted = Unknown.
"""
import os,sys,glob,re
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from fam_common import *

FEAT=['SetupID','PositionID','RunID','SignalTime','Direction','P1Time','P2Time','P3Time',
      'P1Price','P2Price','P3Price','P1RSI','P2RSI','P3RSI','Step1FillTime',
      'DivGap12','DivGap23','DivSpan','DivPriceSlope','DivRSISlope','PriceDivStrength',
      'RSIDivStrength','M30_ADXSlope5','SpreadPoints','ATRDistance','ATR_M1' if False else 'M1_ATR']
LAB=['SetupID','Step1FillTime','FinalEvent','FinalProfit','MaxStep','MAEMoney','MFEMoney',
     'ReachedStep2','ReachedStep3','ReachedStep4','ReachedStep5','CloseTime']

def canon_time(series):
    v=pd.to_datetime(series,errors='coerce')
    return v.dt.strftime('%Y-%m-%d %H:%M:%S').fillna('')

def identity(f):
    def s(c):
        return canon_time(f[c])
    def pf(c):
        return f[c].map(lambda v: format(float(v),'.3f'))
    return (s('SignalTime')+'|'+f.Direction.astype(str)+'|'+s('P1Time')+'|'+s('P2Time')+'|'+s('P3Time')
            +'|'+pf('P1Price')+'|'+pf('P2Price')+'|'+pf('P3Price'))

def parse_pivotkeys(pk):
    out={}
    for part in str(pk).split(';'):
        if '=' in part and '|' in part:
            k,v=part.split('=',1)
            t,px,rsi=v.split('|')[:3]
            out[k.strip()]=dict(t=t.strip(),px=px.strip(),rsi=rsi.strip())
    return out

def identity_from_pivots(g):
    recs=[]
    for _,r in g.iterrows():
        p=parse_pivotkeys(r.PivotKeys)
        try:
            tt=lambda x: pd.to_datetime(x,errors='coerce').strftime('%Y-%m-%d %H:%M:%S') if pd.notna(pd.to_datetime(x,errors='coerce')) else ''
            recs.append((tt(r.SignalTime)+'|'+str(r.Direction)+'|'+tt(p['P1']['t'])+'|'+tt(p['P2']['t'])+'|'+tt(p['P3']['t'])
                +'|'+format(float(p['P1']['px']),'.3f')+'|'+format(float(p['P2']['px']),'.3f')+'|'+format(float(p['P3']['px']),'.3f')))
        except Exception:
            recs.append(None)
    return pd.Series(recs,index=g.index)

def run_tag(rel):
    m=re.search(r'Div/(.+)',rel)
    return m.group(1).replace('/','__').replace('.zip','')

def load_run(rel):
    sz=SplitZip(concat_split(os.path.join(REPO,rel)))
    try:
        f,_=sz.read_df('_Features.csv',usecols=[c for c in FEAT])
    except Exception:
        f,mem=sz.read_df('_Features.csv')
        f=f[[c for c in FEAT if c in f.columns]]
    l,_=sz.read_df('_Labels.csv',usecols=LAB)
    names=[i.filename for i in sz.zf.infolist()]
    gate=None
    try:
        g,_=sz.read_df('Phase5_SignalGate_')
        if g is not None: gate=g
    except Exception: pass
    sz.close()
    # keep only the main RunID family (exclude the 1593302400 re-run side set)
    if 'RunID' in f.columns:
        f=f[f.RunID.astype(str).str.contains('1388707200')|f.RunID.isna()]
    f=f.drop_duplicates('SetupID')
    l=l.drop_duplicates('SetupID')
    df=f.merge(l,on='SetupID',how='left',suffixes=('','_lab'))
    df['Identity']=identity(df)
    df['Run']=run_tag(rel)
    return df,gate

def main():
    zips=[z for z in find_zip_groups() if 'XAUUSD_2014' not in z]
    frames=[]; gates={}
    for z in zips:
        rel=os.path.relpath(z,REPO)
        try:
            df,gate=load_run(rel)
        except Exception as e:
            print('skip',rel,str(e)[:60]); continue
        frames.append(df[['Run','SetupID','Identity','SignalTime','Direction','P1Time','P2Time','P3Time',
                          'P1Price','P2Price','P3Price','P1RSI','P2RSI','P3RSI','Step1FillTime',
                          'DivGap12','DivGap23','DivSpan','DivPriceSlope','DivRSISlope',
                          'PriceDivStrength','RSIDivStrength','M30_ADXSlope5','SpreadPoints','ATRDistance',
                          'FinalEvent','FinalProfit','MaxStep','MAEMoney','MFEMoney']])
        if gate is not None:
            gates[run_tag(rel)]=gate
        print('loaded',rel,len(df),flush=True)
    allr=pd.concat(frames,ignore_index=True)
    allr.to_csv(os.path.join(TAB,'cross_run_setup_outcomes.csv.gz'),index=False,compression='gzip')
    print('total run-setup rows',len(allr),'unique identities',allr.Identity.nunique())

    # ---- cross-run consistency of identical identities ----
    g=allr.groupby('Identity').agg(Runs=('Run','nunique'),Events=('FinalEvent',lambda s:s.nunique()),
                                   Wins=('FinalEvent',lambda s:(s=='TP').sum()),
                                   Stops=('FinalEvent',lambda s:(s=='STOP').sum()),
                                   ProfitMin=('FinalProfit','min'),ProfitMax=('FinalProfit','max'),
                                   ProfitMean=('FinalProfit','mean'),MaxStepMax=('MaxStep','max'))
    multi=g[g.Runs>=2]
    same_event=(multi.Events==1).mean()
    cons=pd.DataFrame([dict(Identities=int(len(g)),MultiRun=int(len(multi)),
        SameFinalEventPct=round(100*same_event,3),
        MedianAbsProfitDiff=round(float((multi.ProfitMax-multi.ProfitMin).median()),4),
        P95AbsProfitDiff=round(float((multi.ProfitMax-multi.ProfitMin).quantile(.95)),4),
        MultiRunShareOfUniversePct=round(100*len(multi)/max(1,len(g)),3))])
    cons.to_csv(os.path.join(TAB,'cross_run_outcome_consistency.csv'),index=False)
    print(cons.to_string(index=False))

    # ---- candidate universe + per-run gate decisions ----
    gate_rows=[]
    for tag,gdf in gates.items():
        gdf=gdf.copy()
        gdf['Identity']=identity_from_pivots(gdf)
        gdf=gdf[gdf.Identity.notna()]
        gate_rows.append(gdf[['Identity','GateDecision','RejectReason','SetupID']].assign(Run=tag))
    gt=pd.concat(gate_rows,ignore_index=True) if gate_rows else pd.DataFrame()
    if len(gt):
        gt.to_csv(os.path.join(TAB,'cross_run_gate_decisions.csv.gz'),index=False,compression='gzip')
        print('gate rows',len(gt),'unique identities in gates',gt.Identity.nunique())

    rec_tag='Stage15__S151_REC_ON__Files'
    rec=allr[allr.Run==rec_tag]
    print('REC setups',len(rec))
    universe=set(gt.Identity) | set(allr.Identity)
    rec_ids=set(rec.Identity)
    rec_gate=gt[gt.Run==rec_tag].drop_duplicates('Identity').set_index('Identity')
    rejected=[i for i in universe if i not in rec_ids]
    print('rejected-by-REC identities with observed outcome elsewhere',len(rejected))

    # geometry + outcome for rejected candidates from the best-observed run
    best=allr[allr.Identity.isin(rejected)]
    pref=['Stage15__S151_CON_ON__Files','Stage15__S151_BAL_ON__Files','Stage13__S13_D8_REFERENCE__Files',
          'S7_HB5__S7_HB5','New__Files','New1__Files']
    def pick(df):
        for p in pref:
            s=df[df.Run==p]
            if len(s): return s.iloc[0]
        return df.iloc[0]
    rows=[]
    for ident,d in best.groupby('Identity'):
        r=pick(d)
        obs=d[d.FinalProfit.notna()]
        rows.append(dict(Identity=ident,SignalTime=r.SignalTime,Direction=r.Direction,
            P1Time=r.P1Time,P2Time=r.P2Time,P3Time=r.P3Time,
            P1Price=r.P1Price,P2Price=r.P2Price,P3Price=r.P3Price,
            P1RSI=r.P1RSI,P2RSI=r.P2RSI,P3RSI=r.P3RSI,
            DivGap12=r.DivGap12,DivGap23=r.DivGap23,DivSpan=r.DivSpan,
            PriceSlope=r.DivPriceSlope,RSISlope=r.DivRSISlope,
            PriceDivStrength=r.PriceDivStrength,RSIDivStrength=r.RSIDivStrength,
            M30_ADXSlope5=r.M30_ADXSlope5,SpreadPoints=r.SpreadPoints,
            SourceRun=r.Run,
            ObservedRuns=int(d.Run.nunique()),
            ObservedTrades=int(obs.shape[0]),
            EventConsistentAcrossRuns=bool(obs.FinalEvent.nunique()<=1),
            TP_AcrossRuns=int((obs.FinalEvent=='TP').sum()),
            STOP_AcrossRuns=int((obs.FinalEvent=='STOP').sum()),
            FinalEvent=r.FinalEvent,
            FinalProfit=round(float(r.FinalProfit),4) if pd.notna(r.FinalProfit) else np.nan,
            MaxStep=int(r.MaxStep) if pd.notna(r.MaxStep) else np.nan,
            MAEMoney=round(float(r.MAEMoney),3) if pd.notna(r.MAEMoney) else np.nan,
            MFEMoney=round(float(r.MFEMoney),3) if pd.notna(r.MFEMoney) else np.nan,
            REC_Decision=(rec_gate.GateDecision.get(ident,'NOT_IN_CANDIDATE_UNIVERSE') if len(rec_gate) else 'NA'),
            REC_RejectReason=(rec_gate.RejectReason.get(ident,'') if len(rec_gate) else ''),
            Group=('Unknown outcome' if not len(obs) else
                   ('Observed win (no stop observed)' if (obs.FinalEvent!='STOP').all() else
                    ('Observed stop' if (obs.FinalEvent=='STOP').any() else 'Observed other')))))
    led=pd.DataFrame(rows)
    led.to_csv(os.path.join(TAB,'RECOVERY_OUTCOME_LEDGER.csv'),index=False)
    print('ledger',len(led))
    print(led.Group.value_counts().to_string())
    summ=led.groupby('Group').agg(candidates=('Identity','size'),
        confirmed_tp=('FinalEvent',lambda s:int((s=='TP').sum())),
        confirmed_stop=('FinalEvent',lambda s:int((s=='STOP').sum())),
        net_profit=('FinalProfit',lambda s:round(float(s.fillna(0).sum()),2)),
        mean_profit=('FinalProfit',lambda s:round(float(s.mean()),4)),
        step4plus=('MaxStep',lambda s:int((s>=4).sum())),
        step5=('MaxStep',lambda s:int((s>=5).sum())),
        mae_mean=('MAEMoney',lambda s:round(float(s.mean()),3)),
        multi_run=('ObservedRuns',lambda s:int((s>=2).sum()))).reset_index()
    summ.to_csv(os.path.join(TAB,'recovery_ledger_summary.csv'),index=False)
    print(summ.to_string(index=False))

    # ---- family / geometry stats by group (acceptance-quality test) ----
    fam=[]
    for col in ['DivGap12','DivGap23','DivSpan','PriceDivStrength','RSIDivStrength',
                'M30_ADXSlope5','SpreadPoints','PriceSlope','RSISlope']:
        for grp,d in led.groupby('Group'):
            fam.append(dict(Feature=col,Group=grp,N=len(d),Mean=round(float(d[col].mean()),4),
                            Median=round(float(d[col].median()),4),P10=round(float(d[col].quantile(.1)),4),
                            P90=round(float(d[col].quantile(.9)),4)))
    pd.DataFrame(fam).to_csv(os.path.join(TAB,'recovery_ledger_geometry_by_group.csv'),index=False)

    # ---- concurrency-bypassed candidates that other runs executed ----
    if len(gt):
        byp=gt[(gt.Run==rec_tag)&(gt.RejectReason=='CONCURRENCY_SAME_DIRECTION_SETUP_ACTIVE')]
        byp_ids=set(byp.Identity)
        sub=led[led.Identity.isin(byp_ids)]
        cap=pd.DataFrame([dict(BypassedInREC=int(len(byp_ids)),
            ObservedElsewhere=int(len(sub)),
            Unknown=int(len(byp_ids)-len(sub)),
            ConfirmedTP=int((sub.FinalEvent=='TP').sum()),
            ConfirmedSTOP=int((sub.FinalEvent=='STOP').sum()),
            NetProfit=round(float(sub.FinalProfit.fillna(0).sum()),2),
            MeanProfit=round(float(sub.FinalProfit.mean()),4) if len(sub) else np.nan,
            Step4Plus=int((sub.MaxStep>=4).sum()),Step5=int((sub.MaxStep>=5).sum()))])
        cap['BypassedAlsoExecutedInREC']=int(len(byp_ids & rec_ids))
        cap.to_csv(os.path.join(TAB,'recovery_capacity_occupation.csv'),index=False)
        print(cap.to_string(index=False))

if __name__=='__main__': main()
