"""07: MAE/MFE/time-underwater/margin analysis + post-stop virtual loss + tail risk by management variant (in $ and in D units, and % of balance).
Outputs out/risk_by_maxstep.csv, out/tail_risk_variants.csv, out/poststop_virtual.csv, out/adaptive_step4_rules.csv"""
import pandas as pd, numpy as np
M=pd.read_parquet('out/master_aug.parquet')
S=pd.read_csv('out/mgmt_simulations.csv'); M=M.merge(S[['SetupID','vMAE_D','vDD_NOSTOP']+[c for c in S.columns if c.startswith('pnl_')]],on='SetupID')
M['grp']=np.where(M.stop==1,'STOP',M.MaxStep.astype(str))
R=M.groupby('grp').agg(n=('SetupID','size'),D_med=('D','median'),MAE_D_med=('vMAE_D','median'),MAE_D_p90=('vMAE_D',lambda x:x.quantile(.9)),
   MFE_D_med=('MFE_D','median'),underwater_min_med=('underwater_min','median'),underwater_min_p90=('underwater_min',lambda x:x.quantile(.9)),
   dur_h_med=('R35D_LastObservedMsc',lambda x:np.nan),margin_min_med=('margin_min','median'),margin_min_min=('margin_min','min'),
   maxDD_med=('MaxDDMoney','median'),pnl_mean=('FinalProfit','mean'))
M['dur_h']=(M.R35D_LastObservedMsc-M.R35D_FirstObservedMsc)/3.6e6
R['dur_h_med']=M.groupby('grp').dur_h.median()
R.to_csv('out/risk_by_maxstep.csv'); print(R.to_string())
# margin level buckets
print(pd.cut(M.margin_min,[0,50,100,200,500,1000,1e9]).value_counts().sort_index())
# post-stop virtual
P=M[M.stop==1][['SetupID','t','Direction','MaxStep','D','FinalProfit','R36B_Status','R36B_MinGross','R36B_LastGross','R36B_BalanceAtCapture','R36B_EquityAtCapture','R36B_MarginAtCapture','R36B_StopoutLevelAtCapture','R36B_StartMsc','R36B_TargetHitMsc','R36B_EndMsc','vMAE_D']].copy()
P['days_to_target']=(P.R36B_TargetHitMsc-P.R36B_StartMsc)/864e5
P['days_tracked']=(P.R36B_EndMsc-P.R36B_StartMsc)/864e5
P['virtual_extra_loss']=P.R36B_MinGross-P.FinalProfit
P['minGross_pct_balance']=-P.R36B_MinGross/P.R36B_BalanceAtCapture*100
P['would_margin_call']=(-P.R36B_MinGross>P.R36B_EquityAtCapture)  # equity would be wiped before recovery (stop-out approx)
P.to_csv('out/poststop_virtual.csv',index=False)
print(P[['days_to_target','days_tracked','virtual_extra_loss','minGross_pct_balance']].describe().T)
print('would wipe equity:',P.would_margin_call.sum(),'of',len(P),' status',P.R36B_Status.value_counts().to_dict())
# tail-risk by variant as % of balance at entry and in D units
rows=[]
for v in [c for c in M.columns if c.startswith('pnl_')]:
    p=M[v]
    if v=='pnl_NOSTOP_VIRTUAL': worst_each=M.vDD_NOSTOP
    elif v=='pnl_ACTUAL': worst_each=np.minimum(-M.MaxDDMoney,M.FinalProfit)
    else: worst_each=np.minimum(p,np.where(p<0,p,-M.MaxDDMoney))
    pct=-worst_each/M.Balance*100
    rows.append(dict(variant=v[4:],sum_pnl=p.sum(),sum_pnl_in_D=(p/M.D).sum(),mean_pnl_in_D=(p/M.D).mean(),
      worst_single_loss=worst_each.min(),n_worst_gt_10pct_balance=int((pct>10).sum()),n_worst_gt_50pct_balance=int((pct>50).sum()),n_worst_gt_100pct_balance=int((pct>100).sum())))
T=pd.DataFrame(rows); T.to_csv('out/tail_risk_variants.csv',index=False); print(T.to_string())
# adaptive step-4 rules (walk-forward thresholds on train years<y): at step-4 fill, if trend-against flag -> no step5, exit at L5 touch
Pp=pd.read_csv('data/csv/PositionOpenDataset_XAUUSD.csv',encoding='utf-8-sig',skiprows=1,low_memory=False)
s4=Pp[Pp.StepNo==4][['SetupID','H1_DI_SIGNED','M15_RSI','M30_RSI','H1_ADX','AdverseFillVsPlannedATR','MinutesSincePrevStep']].merge(M[['SetupID','is_buy','year','MaxStep','stop','D','vMAE_D','pnl_ACTUAL','pnl_NOSTOP_VIRTUAL','pnl_EXIT_AT_L5']],on='SetupID')
sg=np.where(s4.is_buy==1,1,-1)
s4['H1_DI_aligned']=s4.H1_DI_SIGNED*sg; s4['M30_RSI_dir']=np.where(s4.is_buy==1,s4.M30_RSI,100-s4.M30_RSI)
rules={'M30_RSI_dir_low':('M30_RSI_dir',-1),'H1_DI_aligned_low':('H1_DI_aligned',-1),'MinutesSincePrev_high':('MinutesSincePrevStep',1),'H1_ADX_high':('H1_ADX',1)}
out=[]
for name,(f,d) in rules.items():
    for q in [0.3,0.5,0.7]:
        pnl_rule=[];flag_n=0
        for y in range(2018,2027):
            tr=s4[s4.year<y]; te=s4[s4.year==y]
            thr=np.quantile(d*tr[f].dropna(),1-q)
            flag=(d*te[f])>=thr; flag_n+=flag.sum()
            reach=(te.MaxStep>=5)|((te.stop==1)&(te.vMAE_D>=11))
            alt=np.where(flag&reach,-75*te.D,te.pnl_ACTUAL)
            pnl_rule.append(pd.DataFrame({'pnl_rule':alt,'pnl_actual':te.pnl_ACTUAL.values,'pnl_nostop':te.pnl_NOSTOP_VIRTUAL.values,'D':te.D.values,'flag':flag.values,'reachL5':reach.values}))
        X=pd.concat(pnl_rule)
        out.append(dict(rule=name,flag_frac_target=q,flagged=int(X.flag.sum()),n_step4=len(X),reachL5_flagged=int((X.flag&X.reachL5).sum()),reachL5_unflagged=int((~X.flag&X.reachL5).sum()),
          pnl_rule=X.pnl_rule.sum(),pnl_actual=X.pnl_actual.sum(),pnl_rule_in_D=(X.pnl_rule/X.D).sum(),pnl_actual_in_D=(X.pnl_actual/X.D).sum(),precision_L5=(X.flag&X.reachL5).sum()/max(1,X.flag.sum()),base_L5=X.reachL5.mean()))
A=pd.DataFrame(out); A.to_csv('out/adaptive_step4_rules.csv',index=False); print(A.to_string())
