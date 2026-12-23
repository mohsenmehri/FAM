"""01: Build master setup table (one row per setup) from raw FAM backtest CSVs (export 2026-12-23).
Reproducible: python scripts/01_build_master.py  -> out/master_setups.parquet"""
import pandas as pd, numpy as np, os
C='data/csv/'
L=pd.read_csv(C+'RX_XAUUSD_RX_1388707200_XAUUSD_Labels.csv',encoding='utf-8-sig')
F=pd.read_csv(C+'RX_XAUUSD_RX_1388707200_XAUUSD_Features.csv',encoding='utf-8-sig',low_memory=False)
D=pd.read_csv(C+'FAM_R35D_XAUUSD_M0_1388707200_6922.csv')
S=pd.read_csv(C+'FAM_R36B_FIX2_XAUUSD_1388707200_7479.csv')
P=pd.read_csv(C+'FAM_R35C_XAUUSD_M0_1388707200_5943.csv')
assert L.SetupID.is_unique and F.SetupID.is_unique
dup=[c for c in F.columns if c in L.columns and c not in('SetupID',)]
M=L.merge(F.drop(columns=[c for c in dup if c!='SetupID']),on='SetupID',how='left',validate='1:1')
D=D.add_prefix('R35D_').rename(columns={'R35D_SetupID':'SetupID'})
M=M.merge(D,on='SetupID',how='left',validate='1:1')
S=S.add_prefix('R36B_').rename(columns={'R36B_SetupID':'SetupID'})
M=M.merge(S,on='SetupID',how='left',validate='1:1')
M=M.copy()
M["t"]=pd.to_datetime(M.Step1FillTime,format='%Y.%m.%d %H:%M:%S')
M['year']=M.t.dt.year
M['is_buy']=(M.Direction.astype(str).str.upper().str.startswith(('B','L'))|(M.Direction.astype(str)=='1')).astype(int)
M['deep45']=(M.MaxStep>=4).astype(int)
M['step5']=(M.MaxStep>=5).astype(int)
M['stop']=(M.FinalEvent=='STOP').astype(int)
M['D']=M.ATRDistance
M['D_over_ATR']=M.D/M.M1_ATR
M['D_over_price']=M.D/M.FillPrice*1e4   # bps
M['D_over_spread']=M.D/(M.SpreadPoints*0.01)
M['loss_at_L5']=75*M.D   # $ loss if price reaches 11D with steps1-4 (lots 1..4 x0.01)
M['loss_at_L5_full']=M.D*(1*11+2*10+3*8+4*5)  # same, explicit
# step-5 floating loss at a further k*D: steps1-5 exposure 15 units, avg entry at 6.73D? compute $ per D beyond L5 = 15
M['dollar_per_D_after_L5']=15*M.D
M['margin_min']=M.R35D_MinAccountMarginLevelPct
M['underwater_min']=M.R35D_LongestUnderwaterObservedMsc/60000
M['MAE_D']=M.R35D_MAEPriceFromFirstFill/M.D
M['MFE_D']=M.R35D_MFEPriceFromFirstFill/M.D
M.to_parquet('out/master_setups.parquet')
print(M.shape, M.stop.sum(), M.deep45.sum(), M.step5.sum())
print(M[['D','D_over_ATR','D_over_price','D_over_spread','MAE_D','MFE_D','margin_min','underwater_min']].describe().T)
print(M.Direction.value_counts())
