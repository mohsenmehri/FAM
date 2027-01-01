"""Stage 31: Hypothesis verdicts, removed/recovered trade tables, static source
audit summary, statistical charts, analytical Excel workbook, SHA256 manifest."""
import os,sys,glob,hashlib
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from fam_common import *

def hypotheses():
    H=[
     ('H01','Stage15 ORD/POS/SNAP/SUM/TF/TX contain continuous inter-step market data, not only events',
      'ACCEPTED','278,010 SNAP rows over 1,882 setups; 1,668,060 TF rows (6 TFs x 278,010); 198,563 distinct M1 bars; 64.80% M1 coverage within active windows; 107,861 missing minutes mostly 1-hour feed gaps','stage27_temporal_coverage_yearly.csv'),
     ('H02','All inter-step M1 bars within active windows are present (zero missing)',
      'REJECTED','64.80% coverage; 251/1,882 setups have gaps; 107,861 missing M1 minutes; global M1 series has 2,245 gaps>1 (252 of exactly 61 min)','stage27_temporal_coverage_per_setup.csv'),
     ('H03','Stage 24 baseline (2,023 trades, 5 stops, $5,778.45) is independently verifiable from local archives',
      'REJECTED','All 45 local label archives scanned: max 6,695 trades/125 stops; closest 1,882 trades/7 stops; Stage24 Google Drive & ChatGPT Library packages inaccessible','all_runs_labels_scan_local.csv'),
     ('H04','Gann module implements classical W.D. Gann time/price squares and wave counting',
      'REJECTED','45,822 GannSignal rows all AnchorMode=SMART TREND FIT, Preset=TV FIB+GANN (0.25..0.75), DirectionMode=AUTO TREND; WaveBars is anchor age (0..1200), not wave count','stage27_gann_implementation.csv'),
     ('H05','Gann direction/alignment/HTF agreement are recorded pre-entry; Gann reversal and persistence are not',
      'ACCEPTED','GannDirection, GannAligned, S7_Gann_HTF4_Aligned present; Gann Reversal/Persistence absent from all recorded datasets','stage27_mtf_feature_inventory.csv'),
     ('H06','M30_ADXSlope5<=0.50 enriches structurally valid GAP23 candidates (Stage 23/24 claim)',
      'SUPPORTED_ON_LOCAL_DATA','4,856 core candidates with slope<=0.50 yield 1,597 observed trades, 5 stops, $4,451.75 net; slope>0.50 yields 285 observed, 2 stops, $88.84; 3,259+2,496 candidates have no observed outcome','stage28_gap23_adx050_subset.csv'),
     ('H07','Rejected families (LINE_PRICE, SEG_PRICE, GAP12, LINE_RSI, SEG_RSI, ACTIVE_END, SPAN) can be broadly re-enabled safely',
      'NOT_ESTABLISHED','Stage20 WITNESS provides 442 near-miss magnitudes on Jan-2024 pilot only; no outcome labels for these near-miss events; Stage21 14,034-row recovery table unavailable','stage20_witness_family_magnitudes.csv'),
     ('H08','SetupID/SignalID alone uniquely identify divergence signals',
      'REJECTED','DivergenceCandidates.csv: 1,177,591 rows but 680,700 unique (ConfirmationTime,Side,P1/P2/P3 times) => 496,891 duplicate identities (42.2%); Phase5_SignalGate 7,637 rows unique by exact triple','stage28_divergence_candidates_identity.csv'),
     ('H09','Stop probability P(Stop|Entry) can be modeled reliably on available data',
      'REJECTED','Only 7 STOP setups of 1,882 (0.3718%, Wilson 95% CI 0.154%-0.766%); insufficient positives for walk-forward discrimination','stage29_target_base_rates.csv'),
     ('H10','Simple regularized logistic regression outperforms prevalence baseline out-of-sample for P(Step2|Entry)',
      'MARGINALLY_SUPPORTED','Purged expanding walk-forward OOS: LR Brier 0.244449 vs BASE 0.246665; PR-AUC 0.6234 vs 0.5615; ROC-AUC 0.5632; improvement too small for robust trade filtering','stage29_model_comparison.csv'),
     ('H11','Complex models (GB/DT) materially beat simple LR out-of-sample',
      'REJECTED','DT Brier 0.244775, GB 0.245311 vs LR 0.244449; no measurable gain; GB PR-AUC 0.611 < LR 0.623 for Step2','stage29_model_comparison.csv'),
     ('H12','Conservative filter A (drop bottom-decile OOS P(Step2)) improves net profit and tail risk without overfitting',
      'REJECTED_FOR_ADOPTION','Removes 140 trades incl. 137 TP and 2 of 7 STOP; net +$61.55 on 1,692 OOS-scored setups (+1.4%); CVaR5 -15.91 vs -23.01; depends on only 2 stops -> fails anti-overfit rule','stage29_filter_comparison.csv'),
     ('H13','Balanced filter B (low P2 & M30_ADXSlope5>0.5) improves results',
      'REJECTED','Removes 70 trades (69 TP, 0 STOP); net falls by $216.09; tail CVaR5 worsens (-24.06 vs -23.01)','stage29_filter_comparison.csv'),
     ('H14','Recovery filter C (strict ADX<=0.5 & Gap23 8..25) increases healthy trade count',
      'REJECTED','Keeps 986 of 1,692 scored setups, discards 403 TP and 1 STOP; net falls by $1,171.37; unobserved recovery candidates (419 non-core + 209 concurrency-bypassed) have NO outcome labels','stage29_filter_comparison.csv'),
     ('H15','Actual margin-call risk in Stage15 REC_ON run was material at 1:100 / $100k',
      'REJECTED','Min MarginLevelPct=94,410.95% (4,720x 20% stopout); min FreeMargin=$99,691.90; max margin used=$109.08; max equity DD=$717.43 (0.714%)','stage30_actual_margin_equity.csv'),
     ('H16','$300 Research Stop bounds worst-case loss across all modeled paths',
      'REJECTED','Recorded STOP setups bottom at -$299.73, but 7 unguarded virtual R36 paths reach -$2,558.98 MinGross (all 7 below -$300); stop protection is essential and cannot be assumed','stage30_virtual_r36_paths.csv'),
     ('H17','OFF-mode parity of a hypothetical new Stage24 research EA is verified',
      'NOT_VERIFIED','No MetaEditor/MT5 available; no Stage24 source or SET in accessible sources; no compilation or MT5 parity test performed','stage31_source_static_audit.csv'),
     ('H18','Stage 24 engine improvement is scientifically justified now',
      'REJECTED_NO_GO','Stage24 authoritative baseline inaccessible; OOS predictive signal weak; no candidate filter meets acceptance rules; no Stage21 14,034-row recovery outcomes','stage31_hypotheses.csv'),
    ]
    df=pd.DataFrame(H,columns=['ID','Hypothesis','Verdict','Evidence','EvidenceFile'])
    save_csv(df,'stage31_hypotheses.csv')
    return df

def removed_and_recovery():
    det=pd.read_csv(os.path.join(TAB,'stage29_removed_trades_detail.csv'))
    win=det[(det.FinalEvent=='TP')][['Filter','SetupID','Step1FillTime','Direction','FinalProfit','MaxStep','OOS_P_Step2']]
    stp=det[(det.FinalEvent=='STOP')][['Filter','SetupID','Step1FillTime','Direction','FinalProfit','MaxStep','OOS_P_Step2']]
    save_csv(win,'stage31_removed_winning_trades.csv')
    save_csv(stp,'stage31_removed_stop_trades.csv')
    # Recovery candidates without observed outcome (concurrency-bypassed + non-core CAND)
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    gate,_=sz.read_df('Phase5_SignalGate_')
    sz.close()
    byp=gate[gate.GateDecision=='BYPASSED'][['SignalID','SignalTime','Direction','PivotKeys','RejectReason','WouldAllowIfSlotFree']].copy()
    byp['RecoverySource']='CONCURRENCY_BYPASSED'
    byp['OutcomeStatus']='UNKNOWN_NO_OBSERVED_TRADE'
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/stage18/S18_REC_ON/S18_REC_ON.zip')))
    cand,_=sz.read_df('_CAND.tsv',sep='\t')
    sz.close()
    nc=cand[cand.CoreFirst==0][['EventID','BarTime','Side','PivotKeys','Gap12','Gap23','SpanBars','Score']].copy()
    nc=nc.rename(columns={'EventID':'SignalID','BarTime':'SignalTime','Side':'Direction'})
    nc['RecoverySource']='NON_CORE_CANDIDATE'
    nc['OutcomeStatus']='UNKNOWN_NO_OBSERVED_TRADE'
    rec=pd.concat([byp,nc],ignore_index=True,sort=False)
    rec.to_csv(os.path.join(TAB,'stage31_recovery_candidates_unknown.csv'),index=False)
    print('removed winners',len(win),'removed stops',len(stp),'recovery unknown',len(rec))
    return win,stp,rec

def static_source_audit():
    fun=pd.read_csv(os.path.join(TAB,'stage28_mql5_function_hashes.csv'))
    par=pd.read_csv(os.path.join(TAB,'stage28_input_parameter_comparison.csv'))
    rows=[
      dict(Check='Static Audit',Result='PASS_PARTIAL',Detail=f'{len(fun)} divergence-relevant functions hashed across 8 MQ5 files; no MetaEditor compile'),
      dict(Check='Source Diff',Result='NOT_APPLICABLE',Detail='No new MQ5 produced (NO-GO); Stage24 source not in accessible storage'),
      dict(Check='Function-Level Hash',Result='PASS',Detail=f'{len(fun)} SHA256 function hashes recorded in stage28_mql5_function_hashes.csv'),
      dict(Check='Input Parameter Comparison',Result='PASS',Detail=f'{len(par)} input declarations recorded in stage28_input_parameter_comparison.csv'),
      dict(Check='Causality Audit',Result='PASS_ON_RECORDED_DATA',Detail='RX Manifest capture_policy uses last_completed shift=1; Features 0% missing; TF TimeOK=True for all 1,668,060 rows; forming columns diagnostic only'),
      dict(Check='Synthetic Tests',Result='NOT_RUN',Detail='No new EA built; no MetaEditor available'),
      dict(Check='Boundary Tests',Result='NOT_RUN',Detail='No new EA built'),
      dict(Check='OFF-Mode Parity',Result='NOT_VERIFIED',Detail='MT5 execution required; explicitly NOT claimed'),
      dict(Check='Fail-Closed Behavior',Result='NOT_VERIFIED',Detail='No new EA built; Stage24 source unavailable'),
      dict(Check='Runtime Performance Review',Result='OBSERVATIONAL_ONLY',Detail='PERF_AUDIT: OnTick 556,507,598 calls, avg 0.512us, max 544,522us; ProcessNewBar avg 8.671us; observer telemetry adds file I/O not benchmarked on Stage24')]
    df=pd.DataFrame(rows); save_csv(df,'stage31_source_static_audit.csv')
    return df

def charts():
    plt.rcParams['font.size']=9
    # 1 yearly coverage
    c=pd.read_csv(os.path.join(TAB,'stage27_temporal_coverage_yearly.csv'))
    fig,ax=plt.subplots(figsize=(9,4))
    ax.bar(c['Year'],c['observed_minutes'],label='Observed M1')
    ax.bar(c['Year'],c['missing_minutes'],bottom=c['observed_minutes'],alpha=.6,label='Missing M1')
    ax.set_title('Stage15 Observer: M1 coverage inside active setup windows'); ax.set_ylabel('Minutes'); ax.legend()
    fig.tight_layout(); fig.savefig(os.path.join(CHT,'01_coverage_yearly.png'),dpi=130); plt.close(fig)
    # 2 step risk
    s=pd.read_csv(os.path.join(TAB,'stage30_step_risk_summary.csv'))
    fig,ax=plt.subplots(figsize=(9,4))
    ax.bar(s.Segment,s.P95MAE_USD,label='P95 MAE (USD)')
    ax.bar(s.Segment,s.MaxMAE_USD,alpha=.45,label='Max MAE (USD)')
    ax.set_title('Reconstructed inter-step adverse excursion'); ax.set_ylabel('USD'); ax.legend(); ax.tick_params(axis='x',rotation=20)
    fig.tight_layout(); fig.savefig(os.path.join(CHT,'02_step_risk_mae.png'),dpi=130); plt.close(fig)
    # 3 model comparison
    m=pd.read_csv(os.path.join(TAB,'stage29_model_comparison.csv'))
    fig,ax=plt.subplots(figsize=(9,4))
    for tgt in ['Step2','Step3','Step4']:
        sub=m[m.Target==tgt]
        ax.plot(sub.Model,sub['MeanPR_AUC'],marker='o',label=tgt+' PR-AUC')
    ax.set_title('Purged expanding walk-forward OOS PR-AUC'); ax.legend(); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(os.path.join(CHT,'03_model_pr_auc.png'),dpi=130); plt.close(fig)
    # 4 filter effect
    f=pd.read_csv(os.path.join(TAB,'stage29_filter_comparison.csv'))
    fig,ax=plt.subplots(figsize=(9,4))
    x=np.arange(len(f)); w=.35
    ax.bar(x-w/2,f.RemovedTP,w,label='Removed TP')
    ax.bar(x+w/2,f.RemovedSTOP,w,label='Removed STOP')
    ax.set_xticks(x); ax.set_xticklabels(f.Filter,rotation=15,ha='right'); ax.set_yscale('log'); ax.legend()
    ax.set_title('Filter A/B/C: removed winning trades vs stops (log scale)')
    fig.tight_layout(); fig.savefig(os.path.join(CHT,'04_filter_removed.png'),dpi=130); plt.close(fig)
    # 5 witness families
    w=pd.read_csv(os.path.join(TAB,'stage20_witness_family_magnitudes.csv'))
    fig,ax=plt.subplots(figsize=(9,4))
    ax.barh(w['Family'],w['count'],color='steelblue')
    ax.set_title('Stage20 Jan-2024 near-family witnesses (no outcome labels)'); ax.set_xlabel('Witness count')
    fig.tight_layout(); fig.savefig(os.path.join(CHT,'05_witness_families.png'),dpi=130); plt.close(fig)
    # 6 margin/equity
    snap_path=os.path.join(CACHE,'Div__Stage15__S151_REC_ON__Files.zip')
    print('charts written')

def build_excel():
    path=os.path.join(EXC,'FAM_Stage27_31_Research.xlsx')
    summary=pd.DataFrame([
      ['Verdict','NO-GO for Stage24 engine/filter change'],
      ['Reason 1','Stage24 authoritative baseline (2,023 trades / 5 stops / $5,778.45) inaccessible (Google Drive sign-in + ChatGPT Library unavailable)'],
      ['Reason 2','Local archives contain 45 runs; none matches Stage24 baseline (closest 1,882 trades / 7 stops / $4,540.59)'],
      ['Reason 3','OOS walk-forward predictive gain weak (Step2 PR-AUC 0.623 vs 0.561 baseline; ROC-AUC 0.563)'],
      ['Reason 4','Filters A/B/C fail acceptance: A depends on 2 stops, B/C reduce net profit'],
      ['Reason 5','Stage21 14,034 recovery rows and Stage20 near-family outcomes unavailable'],
      ['Data coverage','278,010 SNAP; 1,668,060 TF; 64.80% M1 coverage in active windows; 107,861 missing minutes'],
      ['Margin telemetry','Min MarginLevelPct 94,410.95%; Max Equity DD $717.43 (0.714%); min FreeMargin $99,691.90'],
      ['Virtual R36 warning','7 unguarded paths reach MinGross -$2,558.98; Research Stop $300 is not sufficient safety proof'],
      ['Reproduce','bash research/scripts/run_all.sh']],columns=['Item','Value'])
    with pd.ExcelWriter(path,engine='openpyxl') as w:
        summary.to_excel(w,sheet_name='00_Summary',index=False)
        for f in sorted(glob.glob(os.path.join(TAB,'*.csv'))):
            name=os.path.basename(f)[:-4][:31]
            try:
                df=pd.read_csv(f,low_memory=False)
                if len(df)>20000: df=df.head(20000)
                df.to_excel(w,sheet_name=name,index=False)
            except Exception as e: print('excel skip',f,e)
    print('excel',path,os.path.getsize(path))

def manifest():
    rows=[]
    for root,dirs,files in os.walk(os.path.join(REPO,'research')):
        for fn in sorted(files):
            p=os.path.join(root,fn)
            if fn=='SHA256_MANIFEST.csv': continue
            rows.append(dict(Path=os.path.relpath(p,REPO),SizeBytes=os.path.getsize(p),SHA256=sha256_file(p),CRC32=crc32_file(p)))
    df=pd.DataFrame(rows).sort_values('Path')
    df.to_csv(os.path.join(REPO,'research','SHA256_MANIFEST.csv'),index=False)
    print('manifest rows',len(df))

if __name__=='__main__':
    hypotheses(); removed_and_recovery(); static_source_audit(); charts(); build_excel(); manifest()
