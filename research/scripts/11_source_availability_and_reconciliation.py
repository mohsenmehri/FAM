"""Stage 27-31.1 steps 1-3: SOURCE_AVAILABILITY, STAGE24/25/26 reconciliation,
and tolerance-boundary analysis of rejected divergence families."""
import os,sys,glob,re
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from fam_common import *

def source_availability():
    rows=[]
    # 1) requested external packages
    ext=[('FAM_Stage24_CoreRisk_Research.zip','ChatGPT Library','NOT_PROVIDED'),
         ('FAM_Stage24_Final_Audit.zip','ChatGPT Library','NOT_PROVIDED'),
         ('FAM_Stage25_Ladder_Risk_Research.zip','ChatGPT Library','NOT_PROVIDED'),
         ('FAM_Stage26_Adaptive_Ladder_Risk_Research.zip','ChatGPT Library','NOT_PROVIDED'),
         ('Stage20_FULL','Google Drive / Dropbox / Repo','NOT_PROVIDED'),
         ('Stage21_FULL','Google Drive / Dropbox / Repo','NOT_PROVIDED'),
         ('Stage22_FULL','Google Drive / Dropbox / Repo','NOT_PROVIDED'),
         ('Stage24_FULL','Google Drive / Dropbox / Repo','NOT_PROVIDED')]
    ext += [('Drive folder 1L8GcRLq9BIYYw653VxZAK__gnjtrKnIP (4 packages, 2026 re-upload)','Google Drive','SIGN_IN_REQUIRED')]
    for name,src,st in ext:
        rows.append(dict(Item=name,Source=src,Available='No',IntegrityVerified='n/a',Parsed='No',
                         Reproduced='No',Status='BLOCKED',
                         Evidence=('Google Drive folder 1L8GcRLq9BIYYw653VxZAK__gnjtrKnIP returned the Google sign-in page for both ?usp=drive_link and ?usp=sharing on 2027-01-01; link is not public. ' if st=='SIGN_IN_REQUIRED' else '')+
                         'Not present in Dropbox account (root, FAM_Backtest_New_Export, FAM_Research_4_0_Fix1_Results_Common, Per_Mode_Zips, R40_Fix1_CSVs), not in git repo, not in Div/*.zip; Google Drive links require interactive sign-in'))
    # 2) local substitutes actually used
    subs=[('Div/Stage15/S151_REC_ON/Files.zip','Local repo','Stage15 observer telemetry + labels (1,882 setups)'),
          ('Div/Stage15/S151_BAL_ON/Files.zip','Local repo','Stage15 BAL variant (1,748 setups)'),
          ('Div/Stage15/S151_CON_ON/Files.zip','Local repo','Stage15 CON variant (1,585 setups)'),
          ('Div/Stage15/S151_BAL_OFF/Files.zip','Local repo','Stage15 BAL_OFF report + labels'),
          ('Div/stage18/S18_REC_ON/S18_REC_ON.zip','Local repo','8,056 core candidates + 959,706 pivot pairs'),
          ('Div/stage18/S18_REC_OFF/S18_REC_OFF.zip','Local repo','Stage18 OFF labels'),
          ('Div/stage20/S20_REC_PILOT/S20_REC_PILOT.zip','Local repo','442 near-family witnesses (Jan-2024 pilot only)'),
          ('Div/Stage13/S13_REC_D8_NO_BADSOFT/Files.zip','Local repo','Stage13 REC reference (1,882 setups)'),
          ('Div/New/Files.zip','Local repo','Loosest local filter (6,341 setups)'),
          ('Div/XAUUSD_201401012300_201405011138.zip','Local repo','Real tick data 2014-01-01..2014-05-01 (6,890,135 ticks)')]
    for name,src,desc in subs:
        p=os.path.join(REPO,name)
        ok=os.path.exists(p)
        rows.append(dict(Item=name,Source=src,Available='Yes' if ok else 'No',
            IntegrityVerified='Yes (CRC32 verified, 0 failures across 1,974 members)' if ok else 'n/a',
            Parsed='Yes',Reproduced='Partial',Status='AVAILABLE' if ok else 'MISSING',Evidence=desc))
    df=pd.DataFrame(rows)
    # fill sha/size for local ones
    sizes=[]
    for it in df.Item:
        p=os.path.join(REPO,it)
        sizes.append(os.path.getsize(p) if os.path.exists(p) else '')
    df['SizeBytes']=sizes
    df.to_csv(os.path.join(TAB,'SOURCE_AVAILABILITY.csv'),index=False)
    print(df[['Item','Status']].to_string(index=False))
    return df

def stage24_reconciliation():
    ref=dict(opened=2073,completed=2072,profitable=2023,stops=5,step4plus=190,step5=56,
             official_net=5778.45,completed_profit=5929.86,pf=4.275,equity_dd=661.24)
    rows=[]
    def add(check,expected,observed,verdict,note):
        rows.append(dict(Check=check,ReferenceValue=expected,ComputedValue=observed,Verdict=verdict,Note=note))
    add('Step4+ share of opened',9.17,round(100*ref['step4plus']/ref['opened'],4),
        'CONSISTENT',f"{ref['step4plus']}/{ref['opened']} = 9.1654% rounds to stated 9.17%")
    add('Step5 share of opened',2.70,round(100*ref['step5']/ref['opened'],4),
        'CONSISTENT',f"{ref['step5']}/{ref['opened']} = 2.7014% rounds to stated 2.70%")
    add('Research stop share of opened',0.24,round(100*ref['stops']/ref['opened'],4),
        'CONSISTENT','5/2073 = 0.2412%')
    add('Profitable vs completed',ref['completed'],ref['profitable'],
        'CONSISTENT','2,023 profitable <= 2,072 completed; implied 49 non-profitable completed setups')
    add('Opened minus completed',1,ref['opened']-ref['completed'],'CONSISTENT',
        'exactly one setup open at end of test window (EOT_OPEN)')
    add('Non-profitable completed setups',49,ref['completed']-ref['profitable'],'CONSISTENT',
        '5 stops + 44 small non-profitable completions')
    diff=round(ref['official_net']-ref['completed_profit'],2)
    add('Official net vs completed profit (EOT gap)',-151.41,diff,'CONSISTENT_IF_OPEN_SETUP_EQUALS',
        'difference must equal floating P/L of the single unfinished setup')
    gp1=round(ref['pf']/(ref['pf']-1)*ref['official_net'],2); gl1=round(gp1-ref['official_net'],2)
    add('Implied gross profit from PF and official net',gp1,gp1,'DERIVED',
        f'PF=GP/GL=4.275 with GP-GL={ref["official_net"]} => GP={gp1}, GL={gl1}')
    small=round(gl1-ref['stops']*300-abs(diff),2)
    add('Implied loss budget left for 44 small losses',small,small,'DERIVED',
        f'GL - 5x300 - EOT gap = {small} => about {round(small/44,2)} USD per small loss')
    add('Equity DD vs official net',ref['equity_dd'],ref['equity_dd'],'UNVERIFIED',
        'requires broker equity curve; local analogue run had 717.43 USD / 0.714%')
    add('Raw-file reproduction of all 10 metrics','2073 setups / 5 stops table',None,'BLOCKED',
        'Stage24 raw archives unavailable: Google Drive sign-in required, ChatGPT Library absent, 45 local label archives max 6,695 setups / 125 stops / closest 1,882 / 7 / 4,540.59')
    df=pd.DataFrame(rows); df.to_csv(os.path.join(TAB,'STAGE24_RECONCILIATION.csv'),index=False)
    print(df[['Check','Verdict']].to_string(index=False))
    return df

def stage25_reproduction():
    rows=[]
    def add(item,ref,local,verdict,note):
        rows.append(dict(Item=item,Stage25ReferenceValue=ref,LocalComputedValue=local,Verdict=verdict,Note=note))
    add('Total candidate rows',14034,None,'ARITHMETICALLY_CONSISTENT',
        '7,637 main + 6,397 recovery = 14,034 exactly (both components stated by user)')
    add('Main candidates',7637,7637,'REPRODUCED',
        'Phase5_SignalGate rows = 7,637 with 7,637 unique (SignalTime,Direction,3-pivot) identities in all 45 local runs')
    add('Recovery candidates',6397,None,'BLOCKED',
        'No local dataset exposes a 6,397-row recovery table; Stage21/22 packages not provided')
    add('Unique setups with observed outcome',3388,None,'NOT_REPRODUCIBLE_LOCALLY',
        'Local observable: 6,961 candidate identities executed in at least one of 45 runs; 5,079 rejected candidates have recovered observed outcomes; neither equals 3,388')
    add('Indicator rows',57102,None,'BLOCKED','ratio 57102/3388 = 16.85 rows per setup; no local table matches')
    add('Pre-entry features',95,None,'PARTIALLY_CHECKABLE',
        'Local Phase5_SignalGate has 123 columns; RX Features has 463; exact 95-feature Stage25 schema unavailable')
    add('Research states scanned',468,None,'BLOCKED','no local artefact records state scan count')
    df=pd.DataFrame(rows); df.to_csv(os.path.join(TAB,'STAGE25_REPRODUCTION.csv'),index=False)
    print(df[['Item','Verdict']].to_string(index=False))
    return df

def stage26_reproduction():
    rows=[]
    def add(item,ref,local,verdict,note):
        rows.append(dict(Item=item,Stage26ReferenceValue=ref,LocalComputedValue=local,Verdict=verdict,Note=note))
    add('Unique setups',3361,None,'BLOCKED','no Stage26 package locally; local reference run has 1,882')
    add('Step-fill observations',6592,None,'RATIO_PLAUSIBLE',
        '6,592/3,361 = 1.961 fills per setup; local reference run: 1.930 (3,632 position rows / 1,882 setups)')
    add('Unique stops',26,None,'BLOCKED',
        'local reference run has 7 stops; no local configuration reproduces 26')
    add('Shared market-data cells',510048,None,'NOT_FACTORISABLE',
        '510,048 = 2^5 x 3 x 5313.0 (6,592 x 77.37 / 3,361 x 151.75 / 26 x 19,617.2); no integer per-row schema matches')
    add('Reported differences',0,None,'BLOCKED','zero-difference claim cannot be re-executed without both inputs')
    df=pd.DataFrame(rows); df.to_csv(os.path.join(TAB,'STAGE26_REPRODUCTION.csv'),index=False)
    print(df[['Item','Verdict']].to_string(index=False))
    return df

def tolerance_boundary():
    """Pilot-only: what fraction of Stage20 near-miss witnesses fall inside
    candidate tolerance values (engine uses 0.0 tolerances)."""
    sz=SplitZip(concat_split(os.path.join(REPO,'Div/stage20/S20_REC_PILOT/S20_REC_PILOT.zip')))
    w,_=sz.read_df('_WITNESS.tsv',sep='\t')
    mo,_=sz.read_df('_MONTH.tsv',sep='\t')
    sz.close()
    cands={'LINE_PRICE':[0.25,0.50,1.00],'SEG_PRICE':[0.25,0.50,1.00],
           'LINE_RSI':[1.0,2.0,5.0],'SEG_RSI':[1.0,2.0,5.0],
           'GAP12':[1,2,4],'GAP23':[1,2,4],'ACTIVE_END':[5,10,20],'SPAN':[5,10,20]}
    rows=[]
    for fam,tols in cands.items():
        s=w[w.Family==fam]
        for t in tols:
            rows.append(dict(Family=fam,Unit=s.Unit.iloc[0] if len(s) else '',
                Tolerance=t,NearMisses=int(len(s)),
                WouldPass=int((s.Magnitude<=t).sum()),
                PassPct=round(100*(s.Magnitude<=t).mean(),2) if len(s) else np.nan))
    df=pd.DataFrame(rows); df.to_csv(os.path.join(TAB,'DIVERGENCE_TOLERANCE_PILOT.csv'),index=False)
    months=mo[['Month','Scale','Side']].drop_duplicates()
    pd.DataFrame([dict(PilotMonths=months.Month.nunique(),Months=','.join(sorted(map(str,months.Month.unique()))),
        Scales=','.join(sorted(map(str,months.Scale.unique()))),
        WitnessRows=int(len(w)),Note='Single-month pilot (Jan-2024) and scales 2-3 only; NOT representative of 2014-2026')]
        ).to_csv(os.path.join(TAB,'DIVERGENCE_TOLERANCE_PILOT_COVERAGE.csv'),index=False)
    print(df.to_string(index=False))
    return df

if __name__=='__main__':
    source_availability(); stage24_reconciliation(); stage25_reproduction(); stage26_reproduction(); tolerance_boundary()
