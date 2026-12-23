"""Line-by-line Python port of the MQL5 R40 block (R40Capture derived features, scores, pass flags).
Input: a DataFrame with the raw R40 inputs per signal: Side, D_bps, M15_RSI, M30_RSI, M30_CCI, M15_BB_Position,
H1_DI_Aligned, M1_EMA200DistATR, DI_AgainstCount, TrendAgainstCount (NaN = missing).
Used (1) to prove the MQL formulas reproduce the research masks and (2) to check a real FAM_R40 CSV."""
import json, numpy as np, pandas as pd, os
H=os.path.dirname(os.path.abspath(__file__))
A1=json.load(open(f'{H}/a1_locked_params.json')); A2=json.load(open(f'{H}/a2_logit_params.json'))
REF={k:(np.array(A1['refs'][f]),len(A1['refs'][f])+A1['n_nan'][f]) for k,f in
     zip(['DBPS','H1DI','M1E200','M15RSI'],A1['features'])}
T21={k:np.array(A1['table21'][f]) for k,f in zip(['DBPS','H1DI','M1E200','M15RSI'],A1['features'])}
def cdf_exact(k,v):
    ref,tot=REF[k]; v=np.asarray(v,float); out=np.searchsorted(ref,np.nan_to_num(v,nan=0.0),side='left')/tot
    return np.where(np.isnan(v),len(ref)/tot,out)
def cdf_t21(k,v):
    ref,tot=REF[k]; v=np.asarray(v,float); o=np.interp(np.nan_to_num(v,nan=0.0),T21[k],np.linspace(0,1,21))
    return np.where(np.isnan(v),len(ref)/tot,o)
def z(v,c):
    v=np.asarray(v,float); return np.where(np.isnan(v),0.0,np.clip((v-A2['mu'][c])/A2['sd'][c],-5,5))
def evaluate(df,ta_thr_m2=A1['trendalign_thr']['0.5'],ta_thr_m3=A1['trendalign_thr']['0.3'],h1di_thr=A1['h1di_thr']['0.3'],cdf_method=0):
    buy=(df.Side.values=='BUY'); sg=np.where(buy,1.0,-1.0)
    dbps=df.D_bps.values.astype(float)
    m15=df.M15_RSI.values.astype(float); m30=df.M30_RSI.values.astype(float)
    m1d=sg*df.M1_EMA200DistATR.values.astype(float); h1=df.H1_DI_Aligned.values.astype(float)
    m15dir=np.where(buy,m15,100-m15)
    f=cdf_exact if cdf_method==0 else cdf_t21
    ta=f('DBPS',dbps)+f('H1DI',h1)+f('M1E200',m1d)+f('M15RSI',m15dir)
    m15s=sg*(m15-50); m30c=sg*df.M30_CCI.values.astype(float); bbs=sg*(df.M15_BB_Position.values.astype(float)-0.5)
    dia=df.DI_AgainstCount.values.astype(float); tra=df.TrendAgainstCount.values.astype(float)
    logd=np.where(np.isnan(dbps),np.nan,np.log(np.maximum(dbps,0.5)))
    c=A2['coef']
    eta=(c['const']+c['M15_RSI_Signed']*z(m15s,'M15_RSI_Signed')+c['M30_CCI_Signed']*z(m30c,'M30_CCI_Signed')
         +c['M15_BBPos_Signed']*z(bbs,'M15_BBPos_Signed')+c['DI_AgainstCount']*z(dia,'DI_AgainstCount')
         +c['M1_EMA200Dist_Signed']*z(m1d,'M1_EMA200Dist_Signed')+c['log_Dbps']*z(logd,'log_Dbps'))
    p=1/(1+np.exp(-eta))
    with np.errstate(invalid='ignore'):
        bad=(m15s<-15).astype(int)+(m30c<-120).astype(int)+(bbs<-0.38).astype(int)+(dia>=5).astype(int)+(tra>=4).astype(int)
        inr=lambda lo,hi:(dbps>=lo)&(dbps<=hi)
        h1f=np.where(np.isnan(h1),A1['h1di_nanmedian'],h1)
        rsi_both=np.where(buy,(m15>50)&(m30>50),(m15<50)&(m30<50))
    th=A2['thresholds']
    P={0:np.ones(len(df),bool),1:inr(4,20),2:ta>=ta_thr_m2,3:ta>=ta_thr_m3,4:p<=th['F06_q72'],5:p<=th['F12_q52'],6:p<=th['F17_q32'],
       7:inr(4.2,20)&(bad<=3),8:inr(4.5,20)&(bad<=1),9:h1f>=h1di_thr,10:rsi_both&inr(6,15)}
    out=pd.DataFrame({'TA_Score':ta,'Logit_P':p,'BadFlags':bad,'M1_EMA200DistATR_dir':m1d,'M15_RSI_dir':m15dir},index=df.index)
    for k,v in P.items(): out[f'Pass{k}']=v.astype(int)
    return out
