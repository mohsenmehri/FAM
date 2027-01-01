"""Stage 27-31.1: divergence-candidate geometry census, corrective verdict table
and SHA256SUMS.txt manifest."""
import os,sys,glob,hashlib
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from fam_common import *

def geometry_census():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    df,_=sz.read_df('DivergenceCandidates.csv',sep=';',low_memory=False)
    sz.close()
    df['K']=df.ConfirmationTime.astype(str)+'|'+df.Side.astype(str)+'|'+df.P1Time.astype(str)+'|'+df.P2Time.astype(str)+'|'+df.P3Time.astype(str)
    rows=[]
    rows.append(dict(Metric='rows_total',Value=len(df)))
    rows.append(dict(Metric='unique_3pivot_geometries',Value=df.K.nunique()))
    rows.append(dict(Metric='scale_rows_per_geometry_mean',Value=round(len(df)/df.K.nunique(),4)))
    for c in ['PatternType','PivotScale','LineClearPass','LegacyFiltersPass','LegacyZonePass','PriceWick','RSISource','ChartTF']:
        for k,v in df[c].value_counts().items():
            rows.append(dict(Metric=f'{c}={k}',Value=int(v)))
    for c in ['MinGap','MaxGap','MaxSpan','LeftBars','RightBars','MatchBars','PriceToleranceATR','RSITolerance','RSIPeriod']:
        if df[c].nunique()<=6:
            rows.append(dict(Metric=f'{c}_distinct',Value=str(sorted(df[c].drop_duplicates().tolist()))))
        else:
            rows.append(dict(Metric=f'{c}_range',Value=f'{df[c].min()}..{df[c].max()}'))
    # geometry-boundary occupancy
    for c,thr in [('Gap12',8),('Gap12',150),('Gap23',8),('Gap23',150),('Span',16),('Span',90)]:
        rows.append(dict(Metric=f'{c}_eq_{thr}_rows',Value=int((df[c]==thr).sum())))
    # deduplicated geometry-level view
    g=df.sort_values('QualityScore',ascending=False).drop_duplicates('K')
    rows.append(dict(Metric='unique_geometries_line_clear_pass',Value=int(g.LineClearPass.sum())))
    rows.append(dict(Metric='unique_geometries_regular',Value=int((g.PatternType=='REGULAR').sum())))
    rows.append(dict(Metric='unique_geometries_hidden',Value=int((g.PatternType=='HIDDEN').sum())))
    rows.append(dict(Metric='quality_score_median_unique',Value=round(float(g.QualityScore.median()),3)))
    census=pd.DataFrame(rows); census.to_csv(os.path.join(TAB,'DIVERGENCE_GEOMETRY_CENSUS.csv'),index=False)
    print(census.head(40).to_string(index=False))
    # quality score distribution for accepted-for-entry vs not
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    feat,_=sz.read_df('_Features.csv',usecols=['SetupID','SignalTime','Direction','P1Time','P2Time','P3Time','P3RSI','DivGap12','DivGap23','DivSpan','RSIDivStrength','PriceDivStrength','M30_ADXSlope5'])
    sz.close()
    feat['K']=feat.SignalTime.astype(str)+'|'+feat.Direction.astype(str)+'|'+feat.P1Time.astype(str)+'|'+feat.P2Time.astype(str)+'|'+feat.P3Time.astype(str)
    ex=df.drop_duplicates('K').set_index('K')
    joined=feat.join(ex[['QualityScore','LineClearPass','PatternType','PromP3ATR14','MinPromATR14','GapSymmetry','PriceSpreadATR14','RSISpread']],on='K',how='left')
    joined.to_csv(os.path.join(TAB,'executed_signal_geometry.csv'),index=False)
    print('executed signals matched to candidate geometry',int(joined.QualityScore.notna().sum()),'of',len(joined))
    st=joined[['QualityScore','PromP3ATR14','MinPromATR14','GapSymmetry','PriceSpreadATR14','RSISpread']].describe().T.round(4)
    st.to_csv(os.path.join(TAB,'executed_signal_geometry_stats.csv'))

def corrective_verdicts():
    rows=[
     dict(ID='C01',Topic='Stage24 baseline reachability',PriorVerdict='REJECTED (baseline not reproducible)',
          CorrectedVerdict='BLOCKED',Reason='Stage24 packages were never available; inaccessible data is not a failed reproduction. Arithmetic self-consistency of the 10 stated Stage24 metrics verified (see STAGE24_RECONCILIATION.csv).'),
     dict(ID='C02',Topic='Baseline identity',PriorVerdict='Compared to Stage24',
          CorrectedVerdict='RECLASSIFIED',Reason='All local evidence is Stage13/15/18/20 lineage (1,882 setups). It is a Stage21-era reference, not Stage24. No Stage24-relative claim is made anywhere in this corrective work.'),
     dict(ID='C03',Topic='SNAP coverage 64.80%',PriorVerdict='64.80% coverage, 107,861 missing minutes',
          CorrectedVerdict='CORRECTED',Reason='Raw 63.89%. Scheduled-open denominator 219,690 min gives 88.94%. Only 18 min are observer omissions; 24,282 min have no bar anywhere (feed gaps / holidays / no-tick). 2014 tick ground truth: 29 of 2,276 scheduled-open minutes truly missed (1.27%).'),
     dict(ID='C04',Topic='Stage20 442 witnesses',PriorVerdict='Only 442 near-misses, insufficient',
          CorrectedVerdict='CORRECTED_SCOPE',Reason='Witnesses come from a single-month pilot (Jan-2024) and 2 scales only. They are used only as a pilot-boundary illustration, never as a history-wide estimate.'),
     dict(ID='C05',Topic='Recovery candidates',PriorVerdict='6,397 recovery rows unavailable, 209+419 unknown',
          CorrectedVerdict='PARTIALLY_RESOLVED',Reason='Stage21/22 not provided. Recovered observed outcomes for 5,079 of 5,755 candidates rejected by the reference configuration via exact identity matching across 45 runs (99.852% cross-run event agreement). 676 remain Unknown.'),
     dict(ID='C06',Topic='1,880 REC-passing candidates',PriorVerdict='treated as potential winners',
          CorrectedVerdict='CORRECTED',Reason='REC-passing candidates are not observed profitable trades. Only identities actually executed in some run carry an observed outcome; the rest stay Unknown in RECOVERY_OUTCOME_LEDGER.csv.'),
     dict(ID='C07',Topic='Margin conclusion',PriorVerdict='Margin risk immaterial for the system',
          CorrectedVerdict='SCOPE_LIMITED',Reason='Telemetry shows min margin level 94,410.95% and equity DD 717.43 USD for the observed runs only, which all used the 300 USD research stop. This is not evidence about stop-free operation; 7 unguarded virtual R36 paths reach -2,558.98 USD.'),
     dict(ID='C08',Topic='Filter rejection',PriorVerdict='Filters A/B/C rejected as Stage24 improvements',
          CorrectedVerdict='SCOPE_LIMITED',Reason='Filters were evaluated only against the local 1,882-setup reference. No claim is made about Stage24. In addition, all recovery rules tested on the recovered rejected pool lose money (best -5,097 USD over 2,488 trades).'),
     dict(ID='C09',Topic='GAP23 + M30_ADXSlope5<=0.50 value',PriorVerdict='SUPPORTED_ON_LOCAL_DATA',
          CorrectedVerdict='WEAKENED',Reason='On the full recovered rejected pool the same rule keeps 2,988 candidates with 66 stops and -7,916.20 USD net. The earlier support came from the observed subset only.'),
     dict(ID='C10',Topic='Duplicate divergence identities',PriorVerdict='496,891 duplicate identities (42.2%)',
          CorrectedVerdict='RECLASSIFIED',Reason='Duplicates are deliberate per-scale rows: the same 3-pivot geometry is logged once per active PivotScale (MINOR/SUPER_MINOR/MID_MAJOR/MAJOR). 1,177,591 rows = 680,700 geometries. Identity matching must therefore include scale or deduplicate.')]
    df=pd.DataFrame(rows); df.to_csv(os.path.join(TAB,'CORRECTIVE_VERDICTS.csv'),index=False)
    print('corrective verdicts',len(df))

def sha256sums():
    lines=[]
    for root,dirs,files in os.walk(os.path.join(REPO,'research')):
        dirs[:]=[d for d in dirs if d!='__pycache__']
        for fn in sorted(files):
            if fn=='SHA256SUMS.txt': continue
            p=os.path.join(root,fn)
            lines.append(f"{hashlib.sha256(open(p,'rb').read()).hexdigest()}  {os.path.relpath(p,REPO)}")
    out=os.path.join(REPO,'research','SHA256SUMS.txt')
    open(out,'w').write('\n'.join(sorted(lines))+'\n')
    print('SHA256SUMS.txt entries',len(lines))


def log_vs_execution():
    """Does the DivergenceCandidates audit log reproduce the executed signals?"""
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    df,_=sz.read_df('DivergenceCandidates.csv',sep=';',usecols=['ConfirmationTime','P3PivotTime','Side',
                    'P1Time','P2Time','P3Time','Gap12','Gap23','Span','PivotScale','LineClearPass'])
    feat,_=sz.read_df('_Features.csv',usecols=['SetupID','SignalTime','Direction','P1Time','P2Time','P3Time','DivGap12','DivGap23','DivSpan'])
    sz.close()
    df['Kfull']=df.ConfirmationTime.astype(str)+'|'+df.Side.astype(str)+'|'+df.P1Time.astype(str)+'|'+df.P2Time.astype(str)+'|'+df.P3Time.astype(str)
    df['Kpiv']=df.Side.astype(str)+'|'+df.P1Time.astype(str)+'|'+df.P2Time.astype(str)+'|'+df.P3Time.astype(str)
    df['K13']=df.Side.astype(str)+'|'+df.P1Time.astype(str)+'|'+df.P3Time.astype(str)
    feat['Kfull']=feat.SignalTime.astype(str)+'|'+feat.Direction.astype(str)+'|'+feat.P1Time.astype(str)+'|'+feat.P2Time.astype(str)+'|'+feat.P3Time.astype(str)
    feat['Kpiv']=feat.Direction.astype(str)+'|'+feat.P1Time.astype(str)+'|'+feat.P2Time.astype(str)+'|'+feat.P3Time.astype(str)
    feat['K13']=feat.Direction.astype(str)+'|'+feat.P1Time.astype(str)+'|'+feat.P3Time.astype(str)
    full=set(df.Kfull); piv=set(df.Kpiv); p13=set(df.K13)
    m_full=feat.Kfull.isin(full); m_piv=feat.Kpiv.isin(piv); m13=feat.K13.isin(p13)
    rows=[dict(Metric='executed_signals',Value=len(feat)),
          dict(Metric='matched_full_identity',Value=int(m_full.sum())),
          dict(Metric='matched_without_signal_time',Value=int(m_piv.sum())),
          dict(Metric='matched_by_P1_P3_only',Value=int(m13.sum())),
          dict(Metric='P1P3_found_but_P2_different',Value=int((m13&~m_piv).sum())),
          dict(Metric='no_P1P3_in_candidate_log',Value=int((~m13).sum()))]
    pd.DataFrame(rows).to_csv(os.path.join(TAB,'DIVERGENCE_LOG_VS_EXECUTION.csv'),index=False)
    print(pd.DataFrame(rows).to_string(index=False))
    # geometry difference for the P2-mismatch group
    diff=feat[m13&~m_piv].merge(df.drop_duplicates('K13'),on='K13',how='left',suffixes=('_exec','_log'))
    if len(diff):
        cmp=pd.DataFrame([
          dict(Metric='exec_gap23_mean',Value=round(float(diff.DivGap23.mean()),3)),
          dict(Metric='log_gap23_mean',Value=round(float(diff.Gap23.mean()),3)),
          dict(Metric='exec_gap12_mean',Value=round(float(diff.DivGap12.mean()),3)),
          dict(Metric='log_gap12_mean',Value=round(float(diff.Gap12.mean()),3)),
          dict(Metric='exec_span_mean',Value=round(float(diff.DivSpan.mean()),3)),
          dict(Metric='log_span_mean',Value=round(float(diff.Span.mean()),3)),
          dict(Metric='log_line_clear_pass_share',Value=round(float(diff.LineClearPass.mean()),4))])
        cmp.to_csv(os.path.join(TAB,'DIVERGENCE_LOG_VS_EXECUTION_GEOMETRY.csv'),index=False)
        print(cmp.to_string(index=False))

if __name__=='__main__':
    geometry_census(); log_vs_execution(); corrective_verdicts(); sha256sums()
