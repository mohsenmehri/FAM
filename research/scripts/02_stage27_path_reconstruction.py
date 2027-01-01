"""Stage 27 §5-6: Continuous inter-step market path reconstruction from
Stage15 shadow telemetry (SNAP/TF/ORD) + RX lifecycle events.
Descriptive (post-entry) path metrics; explicitly NOT used as pre-entry predictors."""
import os,sys,glob
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from fam_common import *

def ts_epoch(s):
    v=pd.to_datetime(s,errors='coerce')
    return (v.astype('int64')//10**6).where(v.notna())

def main():
    concat=concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip'))
    sz=SplitZip(concat)
    lab,_=sz.read_df('_Labels.csv')
    feat,_=sz.read_df('_Features.csv')
    life,_=sz.read_df('_SetupLifecycleEvents.csv')
    snap,_=sz.read_df('_SNAP.csv')
    tf,_=sz.read_df('_TF.csv')
    ord_,_=sz.read_df('_ORD.csv')
    sz.close()

    snap=snap[['SnapshotID','SetupID','ObservedSec','ObservedMonoUS','QuoteMsc','Bid','Ask','CoreStep',
               'Equity','Balance','Margin','FreeMargin','MarginLevelPct','AccountFloat','ResearchHeadroom',
               'BasketProfit','BasketVolume','Cause']].copy()
    snap['mid']=(snap.Bid+snap.Ask)/2.0
    snap['spread_pts']=(snap.Ask-snap.Bid)*100.0
    tf1=tf[tf.TF=='PERIOD_M1'][['SnapshotID','SetupID','ATR1','RSI1','ADX1','DIPlus1','DIMinus1','EMA20','EMA200','Close1']].copy()
    snap=snap.merge(tf1,on=['SnapshotID','SetupID'],how='left')
    snap=snap.sort_values(['SetupID','ObservedMonoUS','ObservedSec']).reset_index(drop=True)

    lab=lab[['SetupID','PositionID','Step1FillTime','MaxStep',
             'ReachedStep2','ReachedStep3','ReachedStep4','ReachedStep5','FinalEvent','FinalProfit','MFEMoney','MAEMoney',
             'IsCensored','CensorReason']].copy()
    lab=lab.merge(feat[['SetupID','Direction','Step2Level','Step3Level','Step4Level','Step5Level','SpreadPoints','ATRDistance']],on='SetupID',how='left')
    lab['t_entry']=ts_epoch(lab.Step1FillTime)

    ev=life.copy(); ev['t']=ts_epoch(ev.EventTime)
    step_times=ev[ev.EventName.str.startswith('STEP')].pivot_table(index='SetupID',columns='EventName',values='t',aggfunc='first')
    exit_t=ev[ev.EventName.isin(['EXTERNAL_CLOSE','EXIT_COMPLETED','CENSORED_EOT_OPEN'])].groupby('SetupID').t.min().rename('t_exit')
    lab=lab.merge(step_times,left_on='SetupID',right_index=True,how='left').merge(exit_t,left_on='SetupID',right_index=True,how='left')
    step_cols=['STEP1_OPEN','STEP2_OPEN','STEP3_OPEN','STEP4_OPEN','STEP5_OPEN']
    for c in step_cols:
        if c not in lab.columns: lab[c]=np.nan
    # exact step fill prices from lifecycle
    step_px=ev[ev.EventName.isin(step_cols)&(ev.EventPrice>0)].pivot_table(index='SetupID',columns='EventName',values='EventPrice',aggfunc='first')
    for c in step_cols:
        lab['px_'+c]=lab.SetupID.map(step_px[c] if c in step_px else pd.Series(dtype=float))

    # --- Temporal coverage table (within active setup windows) ---
    cov=snap.groupby('SetupID').agg(active_min=('M1Bar' if 'M1Bar' in snap else 'ObservedSec','count'),
                                    first_sec=('ObservedSec','min'),last_sec=('ObservedSec','max'),
                                    snaps=('ObservedSec','size'))
    # reconstruct M1Bar = floor(ObservedSec/60)*60
    snap['M1Bar']=(snap.ObservedSec//60)*60
    cov=snap.groupby('SetupID').M1Bar.agg(['min','max','nunique','count'])
    cov=cov.rename(columns={'nunique':'obs_min'})
    cov['span_min']=(cov['max']-cov['min'])//60+1
    cov['missing_min']=cov['span_min']-cov['obs_min']
    cov['coverage_pct']=100*cov['obs_min']/cov['span_min']
    cov=cov.join(lab.set_index('SetupID')[['t_entry','t_exit','FinalEvent']])
    cov['year']=pd.to_datetime(cov.t_entry,unit='s').dt.year
    yearly=cov.groupby('year').agg(setups=('span_min','size'),active_minutes=('span_min','sum'),
                                   observed_minutes=('obs_min','sum'),missing_minutes=('missing_min','sum'))
    yearly['coverage_pct']=np.round(100*yearly.observed_minutes/yearly.active_minutes,3)
    yearly.reset_index().rename(columns={'year':'Year'}).to_csv(os.path.join(TAB,'stage27_temporal_coverage_yearly.csv'),index=False)
    cov.reset_index().to_csv(os.path.join(TAB,'stage27_temporal_coverage_per_setup.csv'),index=False)
    print('coverage overall%',round(100*cov['obs_min'].sum()/cov.span_min.sum(),3),'missing',int(cov.missing_min.sum()))

    # --- Segment path reconstruction ---
    seg_defs=[('Entry->Step2','t_entry','STEP2_OPEN',2),
              ('Step2->Step3','STEP2_OPEN','STEP3_OPEN',3),
              ('Step3->Step4','STEP3_OPEN','STEP4_OPEN',4),
              ('Step4->Step5','STEP4_OPEN','STEP5_OPEN',5),
              ('Step5->Exit','STEP5_OPEN','t_exit',5)]
    rows=[]; per_setup_stop=[]
    for sid,d in snap.groupby('SetupID',sort=False):
        if sid not in lab.SetupID.values: continue
        L=lab[lab.SetupID==sid].iloc[0]
        side=str(L.Direction).upper(); adverse=-1.0 if side=='BUY' else 1.0
        d=d.reset_index(drop=True)
        t_first=L.t_entry; t_last=L.t_exit if pd.notna(L.t_exit) else d.ObservedSec.max()
        # research stop time: first snapshot where ResearchHeadroom <= 0
        st=d[(d.ObservedSec>=t_first)&(d.ResearchHeadroom<=0.0)]
        t_stop=float(st.ObservedSec.min()) if len(st) else np.nan
        per_setup_stop.append(dict(SetupID=sid,Side=side,HitResearchStop=int(pd.notna(t_stop)),
                                   ResearchStopTime=t_stop,FinalEvent=L.FinalEvent,
                                   MinAccountFloat=float(d.AccountFloat.min()),
                                   MaxAccountFloat=float(d.AccountFloat.max()),
                                   MinResearchHeadroom=float(d.ResearchHeadroom.min()),
                                   MinMarginLevelPct=float(d.MarginLevelPct.min()),
                                   MinFreeMargin=float(d.FreeMargin.min())))
        for name,c0,c1,stepno in seg_defs:
            t0=L[c0] if c0 in L.index else np.nan
            t1=L[c1] if c1 in L.index else np.nan
            if pd.isna(t0) or pd.isna(t1) or t1<=t0: continue
            s=d[(d.ObservedSec>=t0)&(d.ObservedSec<=t1)].copy()
            if len(s)<2: continue
            s=s.sort_values('ObservedSec')
            dt=s.ObservedSec.diff().fillna(0).values
            mid=s.mid.values; af=s.AccountFloat.values
            p0=mid[0]; p1=mid[-1]
            chg=adverse*(p1-p0)
            dur_min=max(1e-6,(t1-t0)/60.0)
            vel=chg/dur_min
            half=len(s)//2
            v1=(adverse*(mid[half]-mid[0]))/max(1e-6,(s.ObservedSec.iloc[half]-s.ObservedSec.iloc[0])/60.0) if half>0 else 0.0
            v2=(adverse*(mid[-1]-mid[half]))/max(1e-6,(s.ObservedSec.iloc[-1]-s.ObservedSec.iloc[half])/60.0) if half<len(s)-1 else 0.0
            adv_exc=float(np.max(adverse*(p0-mid)))
            fav_exc=float(np.max(adverse*(mid-p0)))
            # consecutive adverse minutes
            dmid=adverse*np.diff(mid)
            run=0; maxrun=0
            for v in dmid:
                run=run+1 if v>0 else 0
                maxrun=max(maxrun,run)
            # failed reversals: local favorable peaks followed by smaller favorable peak
            rev=0; prev_peak=0.0
            for v in adverse*mid:
                if v>prev_peak: prev_peak=v
                elif prev_peak>0 and v<prev_peak-0.05:
                    rev+=1; prev_peak=0.0   # reset on reversal
            # next step distance (adverse price distance from segment start to next planned level)
            nxt_col=f'Step{stepno+1}Level'
            next_lvl=L[nxt_col] if nxt_col in L.index else np.nan
            dist_next=adverse*(next_lvl-p0) if pd.notna(next_lvl) else np.nan
            struct_break=int(pd.notna(next_lvl) and adverse*(mid[-1]-next_lvl)>0)
            atr=float(s.ATR1.mean()) if s.ATR1.notna().any() else np.nan
            rows.append(dict(SetupID=sid,Side=side,Segment=name,Snaps=len(s),DurationSec=t1-t0,
                             PriceChangeAdverse=round(chg,4),AdverseVelocityPerMin=round(vel,5),
                             AdverseAcceleration=round(v2-v1,5),MAE_PriceAdverse=round(adv_exc,4),
                             MFE_PriceFavorable=round(fav_exc,4),MAE_Money=round(float(-af.min()),3),
                             MFE_Money=round(float(af.max()),3),
                             TimeInLossSec=float(dt[af<0].sum()),TimeInProfitSec=float(dt[af>0].sum()),
                             DistToNextStepAtStart=round(dist_next,4) if pd.notna(dist_next) else np.nan,
                             FailedReversals=rev,StructuralBreakNextStep=struct_break,
                             SpreadPtsMean=round(float(s.spread_pts.mean()),3),
                             SpreadPtsMax=round(float(s.spread_pts.max()),3),
                             ATR_M1_Mean=round(atr,4) if pd.notna(atr) else np.nan,
                             MaxAdverseRunSnaps=maxrun,FinalEvent=L.FinalEvent))
        # Entry -> Research Stop (300 USD)
        if pd.notna(t_stop) and t_stop>=t_first:
            s=d[(d.ObservedSec>=t_first)&(d.ObservedSec<=t_stop)].copy()
            mid=s.mid.values; p0=mid[0]
            rows.append(dict(SetupID=sid,Side=side,Segment='Entry->ResearchStop',Snaps=len(s),
                             DurationSec=t_stop-t_first,PriceChangeAdverse=round(adverse*(mid[-1]-p0),4),
                             AdverseVelocityPerMin=round(adverse*(mid[-1]-p0)/max(1e-6,(t_stop-t_first)/60),5),
                             AdverseAcceleration=np.nan,MAE_PriceAdverse=round(float(np.max(adverse*(p0-mid))),4),
                             MFE_PriceFavorable=round(float(np.max(adverse*(mid-p0))),4),
                             MAE_Money=round(float(-s.AccountFloat.min()),3),MFE_Money=round(float(s.AccountFloat.max()),3),
                             TimeInLossSec=np.nan,TimeInProfitSec=np.nan,DistToNextStepAtStart=np.nan,
                             FailedReversals=np.nan,StructuralBreakNextStep=np.nan,
                             SpreadPtsMean=round(float(s.spread_pts.mean()),3),SpreadPtsMax=round(float(s.spread_pts.max()),3),
                             ATR_M1_Mean=round(float(s.ATR1.mean()),4) if s.ATR1.notna().any() else np.nan,
                             MaxAdverseRunSnaps=np.nan,FinalEvent=L.FinalEvent))
    seg=pd.DataFrame(rows)
    seg.to_csv(os.path.join(TAB,'stage27_segment_paths.csv'),index=False)
    pd.DataFrame(per_setup_stop).to_csv(os.path.join(TAB,'stage27_setup_risk_path.csv'),index=False)
    print('segments',seg.shape)
    print(seg.groupby('Segment').agg(n=('SetupID','size'),setups=('SetupID','nunique'),
          mean_dur_min=('DurationSec',lambda x: round(x.mean()/60,1)),
          mean_adv_price=('PriceChangeAdverse','mean'),mean_mae_money=('MAE_Money','mean')).to_string())
    return seg

if __name__=='__main__': main()
