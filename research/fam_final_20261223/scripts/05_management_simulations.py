"""05: deterministic HYPOTHETICAL ladder-management variants (no price path needed; uses step reach + MAE in D units).
Lots 0.01..0.05 => $ per $1 move per step = 1..5. Ladder levels from L1: 0,1D,3D,6D,11D.
Variants:
  ACTUAL         : backtest result with research $300 account stop (REAL BACKTEST)
  NOSTOP_VIRTUAL : stopped setups replaced by their post-stop virtual path (R36B): target hit -> LastGross, censored -> LastGross (open loss)
  EXIT_AT_L4     : never fill step4; close basket when L4 touched: loss = 25D  (MaxStep>=4)
  EXIT_AT_L5     : never fill step5; close basket when L5 touched: loss = 75D  (MaxStep>=5)
  STOP_L5_kD     : full 5 steps, structural basket stop at L5-kD: loss = 75D+15kD if virtual MAE >= 11+k D
Outputs out/mgmt_simulations.csv (per-setup) and out/mgmt_summary.csv"""
import pandas as pd, numpy as np
M=pd.read_parquet('out/master_aug.parquet')
fill=M.FillPrice
worst=np.where(M.is_buy==1,M.R36B_MinGrossBid,M.R36B_MinGrossAsk)
vMAE=np.where(M.stop==1,np.where(M.is_buy==1,fill-worst,worst-fill),M.R35D_MAEPriceFromFirstFill)
M['vMAE_D']=vMAE/M.D
nostop=np.where(M.stop==1,M.R36B_LastGross,M.FinalProfit)
M['pnl_ACTUAL']=M.FinalProfit
M['pnl_NOSTOP_VIRTUAL']=nostop
M['vDD_NOSTOP']=np.where(M.stop==1,M.R36B_MinGross,-M.MaxDDMoney)
reachL4=(M.MaxStep>=4)|((M.stop==1)&(M.vMAE_D>=6))
reachL5=(M.MaxStep>=5)|((M.stop==1)&(M.vMAE_D>=11))
M['pnl_EXIT_AT_L4']=np.where(reachL4,-25*M.D,np.where(M.stop==1,nostop,M.FinalProfit))
M['pnl_EXIT_AT_L5']=np.where(reachL5,-75*M.D,np.where(M.stop==1,nostop,M.FinalProfit))
for k in [1,2,3,5]:
    hit=M.vMAE_D>=11+k
    M[f'pnl_STOP_L5_{k}D']=np.where(hit,-(75+15*k)*M.D,nostop)
# lot-scaled variant: lots scaled so loss at structural stop (L5-2D) equals fixed $ budget B (0.01 granularity ignored -> continuous)
rows=[]
for v in ['ACTUAL','NOSTOP_VIRTUAL','EXIT_AT_L4','EXIT_AT_L5','STOP_L5_1D','STOP_L5_2D','STOP_L5_3D','STOP_L5_5D']:
    p=M['pnl_'+v]
    rows.append(dict(variant=v,label='HYPOTHETICAL' if v!='ACTUAL' else 'REAL_BACKTEST',total=p.sum(),mean=p.mean(),
      worst=p.min(),n_loss_gt100=(p<-100).sum(),n_loss_gt300=(p<-300).sum(),
      total_2014_19=p[M.year<=2019].sum(),total_2020_22=p[(M.year>=2020)&(M.year<=2022)].sum(),total_2023_26=p[M.year>=2023].sum()))
S=pd.DataFrame(rows); S.to_csv('out/mgmt_summary.csv',index=False); print(S.to_string())
keep=['SetupID','year','Direction','MaxStep','stop','D','vMAE_D','vDD_NOSTOP']+[c for c in M.columns if c.startswith('pnl_')]
M[keep].to_csv('out/mgmt_simulations.csv',index=False)
print(pd.cut(M.vMAE_D,[0,6,11,12,13,14,16,20,1e9]).value_counts().sort_index())
print('NOSTOP worst DD',M.vDD_NOSTOP.min(),' n DD<-1000',(M.vDD_NOSTOP<-1000).sum())
