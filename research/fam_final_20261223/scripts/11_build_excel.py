"""11: FAM_Final_Analysis.xlsx - every table of the study, each sheet labelled with its evidence class."""
import pandas as pd, numpy as np
M=pd.read_parquet('out/master_aug.parquet'); S=pd.read_csv('out/mgmt_simulations.csv')
keep=['SetupID','SignalTime','Step1FillTime','Direction','year','MaxStep','FinalEvent','FinalProfit','D','D_over_ATR','D_over_price','D_over_spread','MAE_D','MFE_D','margin_min','underwater_min',
 'M1_EMA200DistATR_dir','H1_EMA200DistATR_dir','M15_RSI_dir','H1_DI_Aligned','M30_DI_Aligned','H1_ADX','DivGap12','DivGap23','DivSpan','DivGapRatio','PriceDivStrength','RSIDivStrength','DivergenceAngle','ConfirmationAfterP3','GANN_H1_SignedDistDir','Balance']
X=M[keep].merge(S[['SetupID','vMAE_D','vDD_NOSTOP','pnl_EXIT_AT_L4','pnl_EXIT_AT_L5','pnl_STOP_L5_2D']],on='SetupID')
Y=M.groupby('year').agg(setups=('SetupID','size'),step4plus_rate=('deep45','mean'),step5_rate=('step5','mean'),stops=('stop','sum'),pnl=('FinalProfit','sum'),median_price=('FillPrice','median'),median_D=('D','median'),median_D_bps=('D_over_price','median'),balance_end=('Balance','last')).reset_index()
readme=pd.DataFrame({'item':['source','dataset','evidence classes','targets','walk-forward','multiple testing','research stop','reproduce'],
 'text':['github.com/mohsenmehri/FAM @ ea0d114 exports/backtest_new_20261223/csv',
 '6341 setups (2014-01-03..2026-01-30), 105 research $300 account stops, 12882 position-open rows, R35C/R35D/R36B trackers, Gann 6 TF, 105 stop screenshots',
 'REAL_BACKTEST = numbers straight from the MT5 run; HISTORICAL_SUBSET = subsets of executed setups (ignores 894 signals blocked by an active same-direction setup); HYPOTHETICAL = deterministic re-pricing of ladder variants from step reach and MAE (no slippage/spread/swap modelling)',
 'deep45 = MaxStep>=4; step5 = MaxStep=5; beyondL5 = virtual MAE >= 12D; stop = research $300 account stop',
 'expanding window, train years < y, test year y, y=2018..2026; thresholds/selection/fits on train only',
 'Benjamini-Hochberg FDR across all univariate features and across all 54 filter configs; permutation (hypergeometric, 2000 draws, stratified by year)',
 'the $300 account stop is research-only; results are also shown without it (post-stop virtual path from R36B)',
 'python scripts/01..11 in order (see scripts/README.md)']})
sheets={'README':readme,'Year_summary [REAL]':Y,'Setups [REAL+HYP]':X,
 'Univariate [REAL]':pd.read_csv('out/univariate_screen.csv'),'Quintiles [REAL]':pd.read_csv('out/bins_curated.csv'),
 'Step_evolution [REAL]':pd.read_csv('out/step_evolution_medians.csv'),'Step_cond_AUC [REAL]':pd.read_csv('out/step_conditional_auc.csv'),
 'Risk_by_MaxStep [REAL]':pd.read_csv('out/risk_by_maxstep.csv'),'PostStop_virtual [HYP]':pd.read_csv('out/poststop_virtual.csv'),
 'Mgmt_variants [HYP]':pd.read_csv('out/mgmt_summary.csv'),'Tail_risk [HYP]':pd.read_csv('out/tail_risk_variants.csv'),'Adaptive_step4 [HYP]':pd.read_csv('out/adaptive_step4_rules.csv'),
 'Filter_validation [SUBSET]':pd.read_csv('out/FAM_Filter_Validation.csv'),'WF_per_year [SUBSET]':pd.read_csv('out/wf_per_year.csv'),
 'Atlas_matches [REAL]':pd.read_csv('out/atlas_matches.csv'),'Atlas_paired_tests [REAL]':pd.read_csv('out/atlas_paired_tests.csv'),
 'Visual_coding [REAL]':pd.read_csv('out/visual_coding.csv'),'Visual_proxy_base [REAL]':pd.read_csv('out/visual_proxy_baserates.csv'),
 'Hypotheses [ALL]':pd.read_csv('out/hypotheses.csv')}
with pd.ExcelWriter('out/FAM_Final_Analysis.xlsx',engine='openpyxl') as w:
    for n,df in sheets.items():
        sn=n.replace('[','(').replace(']',')')[:31]
        df.to_excel(w,sheet_name=sn,index=False)
        ws=w.sheets[sn]; ws.freeze_panes='A2'
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width=min(40,max(10,len(str(col[0].value))+2))
print('ok')
