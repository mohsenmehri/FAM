"""Stage 30 §14: Actual margin telemetry, equity drawdown, virtual R36 path,
step/tail risk, and explicitly-assumed stress scenarios (NOT a margin-call verdict)."""
import os,sys
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from fam_common import *

def main():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    snap,_=sz.read_df('_SNAP.csv')
    r36,_=sz.read_df('FAM_R36B_FIX2_',keep_default_na=True)
    lab,_=sz.read_df('_Labels.csv')
    sz.close()
    snap=snap.sort_values(['ObservedSec','ObservedMonoUS']).reset_index(drop=True)
    snap['dd_usd']=snap.Equity-snap.Equity.cummax()
    snap['dd_pct']=100*snap.dd_usd/snap.Equity.cummax()
    margin=pd.DataFrame([
        dict(Metric='DepositInitial',Value=100000.0),
        dict(Metric='BrokerStopoutMode',Value=str(snap.StopoutMode.iloc[0])),
        dict(Metric='BrokerStopoutLevelPct',Value=float(snap.StopoutLevel.iloc[0])),
        dict(Metric='ResearchStopUSD',Value=float(snap.StopThreshold.iloc[0])),
        dict(Metric='EAOnlyStop',Value=bool(snap.StopEAOnly.iloc[0])),
        dict(Metric='Snapshots',Value=int(len(snap))),
        dict(Metric='MinEquity',Value=float(snap.Equity.min())),
        dict(Metric='MaxEquity',Value=float(snap.Equity.max())),
        dict(Metric='MaxEquityDrawdownUSD',Value=float(-snap.dd_usd.min())),
        dict(Metric='MaxEquityDrawdownPct',Value=float(-snap.dd_pct.min())),
        dict(Metric='MaxMarginUsedUSD',Value=float(snap.Margin.max())),
        dict(Metric='MinMarginUsedUSD',Value=float(snap.Margin.min())),
        dict(Metric='MinFreeMarginUSD',Value=float(snap.FreeMargin.min())),
        dict(Metric='MinMarginLevelPct',Value=float(snap.MarginLevelPct.min())),
        dict(Metric='MinMarginLevelToStopoutRatio',Value=float(snap.MarginLevelPct.min()/snap.StopoutLevel.iloc[0])),
        dict(Metric='MinAccountFloatUSD',Value=float(snap.AccountFloat.min())),
        dict(Metric='MinResearchHeadroomUSD',Value=float(snap.ResearchHeadroom.min())),
        dict(Metric='SetupsHittingResearchStop',Value=int((snap.ResearchHeadroom<=0).sum()))])
    save_csv(margin,'stage30_actual_margin_equity.csv')
    print(margin.to_string(index=False))

    # Virtual R36 path (no research stop applied) vs recorded STOP setups
    r36_s=r36[['SetupID','Status','Side','StartMsc','EndMsc','MinGross','MaxGross','ModelTarget','TargetHitMsc','TotalVolume']].copy()
    r36_s['MinGross']=pd.to_numeric(r36_s.MinGross,errors='coerce')
    r36_s['MaxGross']=pd.to_numeric(r36_s.MaxGross,errors='coerce')
    r36_s.to_csv(os.path.join(TAB,'stage30_virtual_r36_paths.csv'),index=False)
    print('R36 virtual paths',len(r36_s),'worst MinGross',r36_s.MinGross.min(),'setups below -300',int((r36_s.MinGross<-300).sum()))
    # Detailed 7 recorded STOP setups (from Labels)
    stops=lab[lab.FinalEvent=='STOP'][['SetupID','Step1FillTime','CloseTime','FinalProfit','MAEMoney','MFEMoney','MaxStep']].copy()
    stops=stops.merge(pd.read_csv(os.path.join(TAB,'stage27_setup_risk_path.csv'))[['SetupID','MinAccountFloat','MinResearchHeadroom','MinMarginLevelPct','MinFreeMargin']],on='SetupID',how='left')
    stops.to_csv(os.path.join(TAB,'stage30_recorded_stop_setups.csv'),index=False)
    print('recorded stops',len(stops))

    # Step-level risk from reconstructed segments
    seg=pd.read_csv(os.path.join(TAB,'stage27_segment_paths.csv'))
    segsum=seg.groupby('Segment').agg(Segments=('SetupID','size'),Setups=('SetupID','nunique'),
        MeanDurMin=('DurationSec',lambda x:round(x.mean()/60,2)),
        MedianDurMin=('DurationSec',lambda x:round(x.median()/60,2)),
        MeanAdvPrice=('PriceChangeAdverse','mean'),MedianAdvPrice=('PriceChangeAdverse','median'),
        P95AdvPrice=('PriceChangeAdverse',lambda x:round(x.quantile(.95),3)),
        MeanMAE_USD=('MAE_Money','mean'),P95MAE_USD=('MAE_Money',lambda x:round(x.quantile(.95),2)),
        MaxMAE_USD=('MAE_Money','max'),MeanMFE_USD=('MFE_Money','mean'),
        MeanSpreadPts=('SpreadPtsMean','mean'),MaxSpreadPts=('SpreadPtsMax','max'),
        MeanATRM1=('ATR_M1_Mean','mean'),StructBreakRate=('StructuralBreakNextStep','mean'),
        MeanFailedReversals=('FailedReversals','mean')).round(4)
    save_csv(segsum.reset_index(),'stage30_step_risk_summary.csv')
    print(segsum.to_string())

    # Tail risk on setup outcomes
    tail=pd.DataFrame([
        dict(Metric='N',Value=len(lab)),
        dict(Metric='MeanProfitUSD',Value=round(lab.FinalProfit.mean(),3)),
        dict(Metric='MedianProfitUSD',Value=round(lab.FinalProfit.median(),3)),
        dict(Metric='StdProfitUSD',Value=round(lab.FinalProfit.std(),3)),
        dict(Metric='WorstProfitUSD',Value=round(lab.FinalProfit.min(),3)),
        dict(Metric='P01ProfitUSD',Value=round(lab.FinalProfit.quantile(.01),3)),
        dict(Metric='P05ProfitUSD',Value=round(lab.FinalProfit.quantile(.05),3)),
        dict(Metric='CVaR01_USD',Value=round(lab.FinalProfit.nsmallest(max(1,int(.01*len(lab)))).mean(),3)),
        dict(Metric='CVaR05_USD',Value=round(lab.FinalProfit.nsmallest(max(1,int(.05*len(lab)))).mean(),3)),
        dict(Metric='ProfitFactor',Value=round(lab.FinalProfit.clip(lower=0).sum()/max(1e-9,-lab.FinalProfit.clip(upper=0).sum()),3)),
        dict(Metric='MeanMAEMoney',Value=round(lab.MAEMoney.mean(),3)),
        dict(Metric='P95MAEMoney',Value=round(lab.MAEMoney.quantile(.95),3)),
        dict(Metric='P99MAEMoney',Value=round(lab.MAEMoney.quantile(.99),3)),
        dict(Metric='MaxMAEMoney',Value=round(lab.MAEMoney.max(),3)),
        dict(Metric='CountMAE_gt_100',Value=int((lab.MAEMoney>100).sum())),
        dict(Metric='CountMAE_gt_200',Value=int((lab.MAEMoney>200).sum())),
        dict(Metric='CountMAE_gt_300',Value=int((lab.MAEMoney>300).sum()))])
    save_csv(tail,'stage30_tail_risk.csv')
    print(tail.to_string(index=False))

    # Illustrative stress scenarios (explicit assumptions, NOT broker-specific)
    base_margin=float(snap.Margin.max()); base_equity=float(snap.Equity.min())
    scen=[]
    for spread_mult in [1,2,5,10]:
        for shock_usd in [0,10,25,50]:
            # assume worst observed margin + shock & spread cost on 0.15 lot (max observed basket ~0.15)
            add_cost=spread_mult*0.36*15 + shock_usd*15  # 15 units of 0.01 lot exposure
            eq=100000-add_cost
            lev_margin=base_margin*(1+shock_usd/1300.0)
            scen.append(dict(Scenario=f'SpreadX{spread_mult}_Shock{shock_usd}USD',
                SpreadMultiplier=spread_mult,AdverseShockUSD=shock_usd,
                AssumedTotalCostUSD=round(add_cost,2),AssumedEquityUSD=round(eq,2),
                AssumedMarginUSD=round(lev_margin,2),
                AssumedFreeMarginUSD=round(eq-lev_margin,2),
                AssumedMarginLevelPct=round(100*eq/max(1e-9,lev_margin),2),
                AboveStopout20Pct=bool(100*eq/max(1e-9,lev_margin)>20)))
    save_csv(pd.DataFrame(scen),'stage30_stress_scenarios_assumed.csv')
    print('stress rows',len(scen),'min assumed margin level',min(x['AssumedMarginLevelPct'] for x in scen))
    return margin

if __name__=='__main__': main()
