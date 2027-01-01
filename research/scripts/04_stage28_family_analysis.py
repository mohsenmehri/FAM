"""Stage 28 §9-10: MQL5 divergence engine static/function-level audit and
rejected-family evidence from Stage18 CAND/PAIR and Stage20 WITNESS."""
import os,sys,re,glob,hashlib
sys.path.insert(0,os.path.dirname(__file__))
import pandas as pd, numpy as np
from fam_common import *

def extract_functions(path):
    lines=open(path,encoding='utf-8',errors='replace').read().splitlines()
    pat=re.compile(r'^(?:static\s+)?(?:void|bool|int|uint|long|double|float|string|datetime|color|ENUM_\w+|[A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*\(')
    funcs=[]
    for i,l in enumerate(lines):
        m=pat.match(l)
        if not m: continue
        name=m.group(1)
        if name in ('if','for','while','switch','return','sizeof'): continue
        # find opening brace of body within next 15 lines
        j=i; depth=0; started=False
        while j<min(len(lines),i+400):
            for ch in lines[j]:
                if ch=='{': depth+=1; started=True
                elif ch=='}': depth-=1
            if started and depth==0: break
            j+=1
        if not started or depth!=0: continue
        body='\n'.join(lines[i:j+1])
        funcs.append((name,i+1,j+1,hashlib.sha256(body.encode('utf-8')).hexdigest(),len(body)))
    return funcs,lines

def audit_source():
    rows=[]; params=[]
    for p in sorted(glob.glob(os.path.join(REPO,'**','*.mq5'),recursive=True)):
        rel=os.path.relpath(p,REPO)
        funcs,lines=extract_functions(p)
        for name,s,e,h,n in funcs:
            if any(k in name.lower() for k in ['pivot','div','line','gann','confirm','reject','triple','anchor','fan','filter','gate','rsi','adx','ema']):
                rows.append(dict(File=rel,Function=name,StartLine=s,EndLine=e,BodyLines=e-s+1,
                                 BodyChars=n,FunctionSHA256=h,FileSHA256=sha256_file(p)))
        for i,l in enumerate(lines):
            if re.match(r'^\s*input\s+',l) and any(k in l.lower() for k in
                    ['pivot','gap','span','line','rsi','adx','div3','min_','max_','prom','confirm','end_','active']):
                params.append(dict(File=rel,Line=i+1,Declaration=l.strip()))
    f=pd.DataFrame(rows); p=pd.DataFrame(params)
    save_csv(f,'stage28_mql5_function_hashes.csv'); save_csv(p,'stage28_input_parameter_comparison.csv')
    print('functions',len(f),'params',len(p))
    return f,p

def stage18_and_gate():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/stage18/S18_REC_ON/S18_REC_ON.zip')))
    cand,_=sz.read_df('_CAND.tsv',sep='\t')
    sz.close()
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    gate,_=sz.read_df('Phase5_SignalGate_')
    lab,_=sz.read_df('_Labels.csv')
    feat,_=sz.read_df('_Features.csv')
    sz.close()
    # core event identity: unique (SignalTime, Direction, PivotKeys)
    cand['Identity']=cand.BarTime.astype(str)+'|'+cand.Side.astype(str)+'|'+cand.PivotKeys.astype(str)
    gate['Identity']=gate.SignalTime.astype(str)+'|'+gate.Direction.astype(str)+'|'+gate.PivotKeys.astype(str)
    g=gate[['Identity','GateDecision','RejectReason','S4_M30_ADXSlope5','S4_M30_Valid',
            'S13_WouldPass_REC_D8_NO_BADSOFT','WouldAllowIfSlotFree','S4_PreEntry_RawD','S4_PreEntry_RoundedD']].copy()
    m=cand.merge(g,on='Identity',how='left')
    m['year']=pd.to_datetime(m.BarTime,errors='coerce').dt.year
    m['M30_ADXSlope5_le_050']=np.where(pd.to_numeric(m.S4_M30_ADXSlope5,errors='coerce').notna(),
                                       (pd.to_numeric(m.S4_M30_ADXSlope5,errors='coerce')<=0.50).astype(int),np.nan)
    # map executed outcomes via SignalTime+Direction from Features/Labels (setup identity)
    lab['t']=pd.to_datetime(lab.Step1FillTime,errors='coerce').dt.strftime('%Y.%m.%d %H:%M:%S')
    out=lab[['SetupID','FinalEvent','FinalProfit','MaxStep','MFEMoney','MAEMoney']].copy()
    fmap=feat[['SetupID','SignalTime','Direction']].drop_duplicates('SetupID').rename(columns={'SignalTime':'sig_time','Direction':'sig_dir'})
    out=out.merge(fmap[['SetupID','sig_time','sig_dir']],on='SetupID',how='left')
    out['OutcomeKey']=out.sig_time.astype(str)+'|'+out.sig_dir.astype(str)
    m['OutcomeKey']=m.BarTime.astype(str)+'|'+m.Side.astype(str)
    m=m.merge(out[['OutcomeKey','FinalEvent','FinalProfit','MaxStep','MFEMoney','MAEMoney']],on='OutcomeKey',how='left')
    m['ObservedTrade']=m.FinalEvent.notna().astype(int)
    m['Win']=(m.FinalEvent=='TP').astype(int)
    m['Stop']=(m.FinalEvent=='STOP').astype(int)
    m['UnknownOutcome']=(~m.FinalEvent.notna()).astype(int)
    # note: BarTime = signal bar, SignalTime in Features = signal bar too (verify below)
    save_csv(m,'stage28_stage18_candidates_enriched.csv')
    agg=m.groupby('M30_ADXSlope5_le_050').agg(candidates=('Identity','size'),core_first=('CoreFirst','sum'),
        observed=('ObservedTrade','sum'),wins=('Win','sum'),stops=('Stop','sum'),unknown=('UnknownOutcome','sum'),
        net_profit=('FinalProfit','sum'),step4plus=('MaxStep',lambda s:int((s>=4).sum())),step5=('MaxStep',lambda s:int((s>=5).sum())))
    save_csv(agg.reset_index(),'stage28_gap23_adx050_subset.csv')
    print(agg.to_string())
    # yearly stability of core + ADX subset
    yr=m[m.M30_ADXSlope5_le_050==1].groupby('year').agg(n=('Identity','size'),observed=('ObservedTrade','sum'),
        wins=('Win','sum'),stops=('Stop','sum'),net=('FinalProfit','sum'))
    save_csv(yr.reset_index(),'stage28_adx050_yearly.csv')
    # threshold sensitivity around M30_ADXSlope5
    thresholds=[-10,0.0,0.25,0.5,0.75,1.0,1.5,2.0,5.0,10.0]
    rows=[]
    slope=pd.to_numeric(m.S4_M30_ADXSlope5,errors='coerce')
    for th in thresholds:
        s=m[slope<=th]
        rows.append(dict(Threshold=th,Candidates=len(s),Observed=int(s.ObservedTrade.sum()),
                         Wins=int(s.Win.sum()),Stops=int(s.Stop.sum()),Unknown=int(s.UnknownOutcome.sum()),
                         NetProfit=round(float(s.FinalProfit.sum()),2),
                         Step4Plus=int((s.MaxStep>=4).sum()),Step5=int((s.MaxStep>=5).sum())))
    save_csv(pd.DataFrame(rows),'stage28_adx_slope_sensitivity.csv')
    return m

def stage20_witness():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/stage20/S20_REC_PILOT/S20_REC_PILOT.zip')))
    w,_=sz.read_df('_WITNESS.tsv',sep='\t')
    e,_=sz.read_df('_EVENT.tsv',sep='\t')
    sz.close()
    g=w.groupby(['Family','Unit']).Magnitude.agg(['count','min','median','mean','max']).reset_index()
    g['P10']=w.groupby(['Family','Unit']).Magnitude.quantile(.10).values
    g['P90']=w.groupby(['Family','Unit']).Magnitude.quantile(.90).values
    save_csv(g,'stage20_witness_family_magnitudes.csv')
    print(g.to_string())
    return w

def divergence_candidates_stats():
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip')))
    df,mem=sz.read_df('DivergenceCandidates.csv',sep=';',low_memory=False)
    sz.close()
    print('DivergenceCandidates',df.shape)
    rows=[]
    for c in ['PatternType','PivotScale','LineClearPass','LegacyFiltersPass','LegacyZonePass','PriceWick','RSISource','RSIPeriod','MinGap','MaxGap','MaxSpan']:
        v=df[c].value_counts(dropna=False).head(15)
        for k,n in v.items(): rows.append(dict(Column=c,Value=str(k),Rows=int(n),Pct=round(100*n/len(df),4)))
    save_csv(pd.DataFrame(rows),'stage28_divergence_candidates_distribution.csv')
    # signal identity by ConfirmationTime + Side + 3 pivot times
    key=df.ConfirmationTime.astype(str)+'|'+df.Side.astype(str)+'|'+df.P1Time.astype(str)+'|'+df.P2Time.astype(str)+'|'+df.P3Time.astype(str)
    ident=pd.DataFrame([dict(Total=int(len(df)),UniqueIdentity=int(key.nunique()),
                            DuplicateIdentity=int(len(df)-key.nunique()),
                            UniqueConfirmationTime=int(df.ConfirmationTime.nunique()),
                            UniquePivotTriples=int(df[['P1Time','P2Time','P3Time']].drop_duplicates().shape[0]),
                            MinGap12=int(df.Gap12.min()),MaxGap12=int(df.Gap12.max()),
                            MinGap23=int(df.Gap23.min()),MaxGap23=int(df.Gap23.max()),
                            MinSpan=int(df.Span.min()),MaxSpan=int(df.Span.max()),
                            QualityScoreMin=float(df.QualityScore.min()),QualityScoreMax=float(df.QualityScore.max()))])
    save_csv(ident,'stage28_divergence_candidates_identity.csv')
    print(ident.to_string())
    return df

if __name__=='__main__':
    audit_source()
    stage18_and_gate()
    stage20_witness()
    divergence_candidates_stats()
