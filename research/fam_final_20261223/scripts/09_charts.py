"""09: charts for the report (out/charts/*.png)"""
import pandas as pd, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
plt.rcParams.update({'font.size':10,'figure.dpi':130})
M=pd.read_parquet('out/master_aug.parquet'); S=pd.read_csv('out/mgmt_simulations.csv'); M=M.merge(S[['SetupID','vMAE_D']],on='SetupID')
Y=M.groupby('year').agg(n=('SetupID','size'),deep=('deep45','mean'),stops=('stop','sum'),D=('D','median'),Dp=('D_over_price','median'),bal=('Balance','last'),pnl=('FinalProfit','sum'))
fig,ax=plt.subplots(2,2,figsize=(11,6.5))
ax[0,0].bar(Y.index,Y.n,color='#4c72b0'); ax[0,0].set_title('Setups per year'); 
ax[0,1].plot(Y.index,Y.deep*100,'o-',color='#c44e52'); ax[0,1].set_title('Reached step 4+ (%)')
ax[1,0].bar(Y.index,Y.stops,color='#dd8452'); ax2=ax[1,0].twinx(); ax2.plot(Y.index,Y.D,'k.-'); ax[1,0].set_title('Research $300 stops (bars) & median D in $ (line)')
ax[1,1].plot(Y.index,Y.bal,'g.-'); ax[1,1].set_title('Balance at last entry of year ($)')
plt.tight_layout(); plt.savefig('out/charts/c1_yearly.png'); plt.close()
B=pd.read_csv('out/bins_curated.csv')
fig,ax=plt.subplots(1,3,figsize=(12,3.6))
for a,f,t in zip(ax,['D_over_price','M1_EMA200DistATR_dir','H1_DI_Aligned'],['D / price (quintile)','M1 EMA200 distance, trade-signed','H1 DI aligned with trade']):
    b=B[B.feature==f]; a.plot(b['bin']+1,b.deep45*100,'o-',label='step4+ %'); a.plot(b['bin']+1,b.step5*100,'s-',label='step5 %'); a.plot(b['bin']+1,b.beyondL5*100,'^-',label='beyond L5+1D %')
    a.set_title(t); a.set_xlabel('quintile (1=low)'); a.legend(fontsize=7)
plt.tight_layout(); plt.savefig('out/charts/c2_quintiles.png'); plt.close()
V=pd.read_csv('out/FAM_Filter_Validation.csv')
fig,ax=plt.subplots(1,2,figsize=(11,3.8))
for m,c in [('TRENDALIGN','#c44e52'),('PRE_DoverPrice','#4c72b0'),('PRE_M1_EMA200dir','#55a868'),('PRE_H1_DI','#8172b2'),('PRE_DivGapRatio','#999999')]:
    v=V[V.method==m].sort_values('retention'); ax[0].plot(v.retention*100,v.deep45_RR,'o-',color=c,label=m); ax[1].plot(v.retention*100,v.step5_RR,'o-',color=c,label=m)
for a,t in zip(ax,['Step4+ relative risk vs all (OOS 2018-26)','Step5 relative risk vs all (OOS 2018-26)']):
    a.axhline(1,color='k',lw=.8,ls='--'); a.set_xlabel('signals kept (%)'); a.set_title(t); a.legend(fontsize=7)
plt.tight_layout(); plt.savefig('out/charts/c3_filter_curves.png'); plt.close()
T=pd.read_csv('out/tail_risk_variants.csv')
fig,ax=plt.subplots(1,2,figsize=(11,3.8))
t=T[T.variant!='NOSTOP_VIRTUAL']
ax[0].barh(t.variant,t.mean_pnl_in_D,color=['#dd8452' if v=='ACTUAL' else '#4c72b0' for v in t.variant]); ax[0].axvline(0,color='k'); ax[0].set_title('Mean P&L per setup in D units (all hypothetical except ACTUAL)')
ax[1].barh(T.variant,-T.worst_single_loss,color='#c44e52'); ax[1].set_xscale('log'); ax[1].set_title('Worst single-setup loss ($, log)')
plt.tight_layout(); plt.savefig('out/charts/c4_mgmt.png'); plt.close()
E=pd.read_csv('out/step_evolution_medians.csv')
fig,ax=plt.subplots(1,3,figsize=(12,3.5))
for a,f in zip(ax,['H1_RSI_dir','H1_ADX','H1_DI_aligned']):
    for g,c in [('STOP','#c44e52'),('S5_recovered','#dd8452'),('S4_max','#8172b2'),('S1-3','#55a868')]:
        e=E[E.group==g]; a.plot(e.StepNo,e[f],'o-',color=c,label=g)
    a.set_title(f+' at each step fill (median)'); a.set_xlabel('step'); a.legend(fontsize=7)
plt.tight_layout(); plt.savefig('out/charts/c5_step_evolution.png'); plt.close()
P=pd.read_csv('out/visual_proxy_baserates.csv'); VC=pd.read_csv('out/visual_code_summary.csv')
fig,ax=plt.subplots(1,2,figsize=(12,3.6))
ax[0].barh(VC.code,VC.pct,color='#4c72b0'); ax[0].set_title('Visual codes across 105 stops (%; multi-label)')
x=np.arange(len(P)); w=.27
for i,(col,c) in enumerate([('rate_STOP','#c44e52'),('rate_DEEP45_noSTOP','#dd8452'),('rate_HEALTHY_S1-3','#55a868')]):
    ax[1].bar(x+i*w,P[col]*100,w,color=c,label=col.replace('rate_',''))
ax[1].set_xticks(x+w); ax[1].set_xticklabels(['B trend','A impulse','C flatRSI','D spike','F 75D>$300'],fontsize=8); ax[1].legend(fontsize=7); ax[1].set_title('Same pattern measured on ALL setups (%)')
plt.tight_layout(); plt.savefig('out/charts/c6_visual.png'); plt.close()
PS=pd.read_csv('out/poststop_virtual.csv')
fig,ax=plt.subplots(figsize=(6,3.4)); ax.hist(np.log10(-PS.R36B_MinGross),bins=25,color='#c44e52'); ax.set_xlabel('log10 worst virtual floating loss after the $300 stop ($)'); ax.set_title('Post-stop virtual drawdown (105 stops)')
plt.tight_layout(); plt.savefig('out/charts/c7_poststop.png'); plt.close()
print('ok')
