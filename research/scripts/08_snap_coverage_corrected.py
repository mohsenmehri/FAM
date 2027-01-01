"""Stage 27-31.1 step 4: Corrected SNAP coverage audit.
Separates Missing Data from Not-Scheduled (market closed / weekend / daily break)
and from No-Tick minutes, using real tick ground truth for 2014-01-01..2014-05-01.
"""
import os,sys,zipfile,glob
sys.path.insert(0,os.path.dirname(__file__))
import numpy as np, pandas as pd
from fam_common import *

def minute_set_from_ticks():
    z=zipfile.ZipFile(os.path.join(REPO,'Div/XAUUSD_201401012300_201405011138.zip'))
    name=z.namelist()[0]
    mins=set(); total=0
    with z.open(name) as fh:
        for chunk in pd.read_csv(fh,sep='\t',usecols=['<DATE>','<TIME>'],chunksize=1_000_000,
                                 dtype=str,on_bad_lines='skip'):
            chunk.columns=['d','t']
            tt=chunk.t.str.rsplit('.',n=1).str[0]
            ts=pd.to_datetime(chunk.d+' '+tt,format='%Y.%m.%d %H:%M:%S',errors='coerce')
            e=((ts-pd.Timestamp('1970-01-01'))//pd.Timedelta(seconds=1)).dropna().astype('int64')
            mins.update((e//60*60).unique().tolist()); total+=len(chunk)
    return mins,total

def mow_of(minutes):
    dt=pd.to_datetime(minutes,unit='s')
    return (dt.day_of_week.values*24+dt.hour.values)*60+dt.minute.values

def main():
    concat=concat_split(os.path.join(REPO,'Div/Stage15/S151_REC_ON/Files.zip'))
    sz=SplitZip(concat)
    snap,_=sz.read_df('_SNAP.csv',usecols=['SnapshotID','SetupID','Cause','M1Bar','ObservedSec','CoreStep'])
    lab,_=sz.read_df('_Labels.csv',usecols=['SetupID','Step1FillTime','CloseTime','FinalEvent','MaxStep'])
    sz.close()
    snap['M1Bar']=snap.M1Bar.astype('int64')

    # ---- empirical minute-of-week calendar from ALL observed bars ----
    bars=pd.Series(snap.M1Bar.unique()).sort_values().values
    dt=pd.to_datetime(bars,unit='s',utc=True)
    dow=dt.dayofweek.values; hod=(dt.hour.values); moh=(dt.minute.values)
    mow=(dow*24+hod)*60+moh
    # number of distinct dates per weekday to normalise
    dates=pd.Series(dt.date)
    cal=pd.DataFrame({'mow':mow,'dow':dow,'tod_h':hod})
    grid=cal.groupby(['dow','tod_h']).size().unstack(fill_value=0)
    grid.to_csv(os.path.join(TAB,'corrective_observed_bars_by_weekday_hour.csv'))
    print('observed distinct bars',len(bars))
    print(grid.to_string())

    # Market-open minute-of-week mask: a minute-of-week is treated as *scheduled open*
    # if at least one observed bar exists in that slot on >=5% of matching weekdays' dates.
    counts=pd.Series(0,index=range(7*24*60),dtype='int64')
    for v in mow: counts.iloc[v]+=1
    n_dates=dates.nunique()
    occ_dates=pd.Series(dow).groupby(pd.Series(dow)).size()  # not per-date; use approximation below
    # proper: per (mow) count of distinct dates
    tmp=pd.DataFrame({'mow':mow,'date':dates.values})
    per=tmp.groupby('mow')['date'].nunique()
    date_dow=pd.Series(pd.to_datetime(sorted(set(dates.values))).dayofweek).value_counts()
    sched=[]
    for m in range(7*24*60):
        d=m//1440
        need=max(1,int(0.05*date_dow.get(d,1)))
        sched.append(per.get(m,0)>=need)
    sched=np.array(sched)
    print('scheduled-open minutes-of-week',int(sched.sum()),'of',len(sched))
    pd.DataFrame({'MinuteOfWeek':range(len(sched)),'ScheduledOpen':sched}).to_csv(
        os.path.join(TAB,'corrective_market_calendar_mow.csv'),index=False)

    # ---- per-setup expected vs observed ----
    lab['t_entry']=((pd.to_datetime(lab.Step1FillTime,format='%Y.%m.%d %H:%M:%S')-pd.Timestamp('1970-01-01'))//pd.Timedelta(seconds=1)).astype('int64')
    lab['t_exit']=((pd.to_datetime(lab.CloseTime,format='%Y.%m.%d %H:%M:%S')-pd.Timestamp('1970-01-01'))//pd.Timedelta(seconds=1)).astype('int64')
    obs=snap.groupby('SetupID').M1Bar.agg(lambda s:set(s.tolist()))
    rows=[]
    for _,L in lab.iterrows():
        sid=int(L.SetupID); t0=int(L.t_entry); t1=int(L.t_exit)
        if t1<t0: t1=t0
        minutes=np.arange(t0//60*60, t1+60, 60)
        mow_m=mow_of(minutes)
        open_mask=sched[mow_m]
        o=obs.get(sid,set())
        obs_mask=np.isin(minutes,list(o)) if o else np.zeros(len(minutes),bool)
        rows.append(dict(SetupID=sid,FinalEvent=L.FinalEvent,MaxStep=int(L.MaxStep),
            WindowMinutes=len(minutes),ScheduledOpenMinutes=int(open_mask.sum()),
            NotScheduledMinutes=int((~open_mask).sum()),
            ObservedMinutes=int(obs_mask.sum()),
            ObservedOnScheduledOpen=int((obs_mask&open_mask).sum()),
            ObservedOnClosed=int((obs_mask&~open_mask).sum()),
            MissingScheduled=int((open_mask&~obs_mask).sum()),
            WeekendClosed=int(((~open_mask)&(pd.to_datetime(minutes,unit='s').day_of_week.values>=5)).sum())))
    cov=pd.DataFrame(rows)
    cov['CoveragePctRaw']=np.round(100*cov.ObservedMinutes/cov.WindowMinutes,4)
    cov['CoveragePctCorrected']=np.round(100*cov.ObservedOnScheduledOpen/cov.ScheduledOpenMinutes.where(cov.ScheduledOpenMinutes>0,np.nan),4)
    cov.to_csv(os.path.join(TAB,'SNAP_COVERAGE_CORRECTED_PER_SETUP.csv'),index=False)

    # ---- tick ground truth for 2014 window ----
    ticks,total=minute_set_from_ticks()
    print('tick rows',total,'distinct tick minutes',len(ticks))
    tmin,tmax=min(ticks),max(ticks)
    sub=cov.merge(lab[['SetupID','t_entry','t_exit','Step1FillTime']],on='SetupID')
    sub=sub[(sub.t_entry>=tmin)&(sub.t_exit<=tmax)]
    tick_mask_map=ticks
    detail=[]
    for _,L in sub.merge(lab[['SetupID','t_entry','t_exit']],on='SetupID',suffixes=('','_y')).iterrows():
        sid=int(L.SetupID); t0=int(L.t_entry); t1=int(L.t_exit)
        minutes=np.arange(t0//60*60,t1+60,60)
        o=obs.get(sid,set())
        mow_m=mow_of(minutes)
        open_mask=sched[mow_m]
        obs_mask=np.isin(minutes,list(o)) if o else np.zeros(len(minutes),bool)
        tick_mask=np.isin(minutes,list(tick_mask_map))
        miss=open_mask&~obs_mask
        detail.append(dict(SetupID=sid,Window=int(len(minutes)),Open=int(open_mask.sum()),
            Observed=int(obs_mask.sum()),
            TickMinutes=int((tick_mask&open_mask).sum()),
            MissingOpen=int(miss.sum()),
            MissingWithTicks=int((miss&tick_mask).sum()),
            MissingNoTicks=int((miss&~tick_mask).sum()),
            ObservedWithoutTicks=int((obs_mask&open_mask&~tick_mask).sum()),
            ObservedDuringClosed=int((obs_mask&~open_mask).sum())))
    det=pd.DataFrame(detail)
    det.to_csv(os.path.join(TAB,'SNAP_COVERAGE_TICK_GROUNDTRUTH_2014.csv'),index=False)
    agg=dict(setups=len(det),window_minutes=int(det.Window.sum()),scheduled_open=int(det.Open.sum()),
             observed=int(det.Observed.sum()),tick_minutes=int(det.TickMinutes.sum()),
             missing_open=int(det.MissingOpen.sum()),missing_with_ticks=int(det.MissingWithTicks.sum()),
             missing_no_ticks=int(det.MissingNoTicks.sum()),observed_without_ticks=int(det.ObservedWithoutTicks.sum()),
             observed_during_closed=int(det.ObservedDuringClosed.sum()))
    agg['coverage_raw_pct']=round(100*agg['observed']/agg['window_minutes'],4)
    agg['coverage_corrected_pct']=round(100*agg['observed']/agg['scheduled_open'],4) if agg['scheduled_open'] else None
    agg['coverage_after_tick_filter_pct']=round(100*agg['observed']/agg['tick_minutes'],4) if agg['tick_minutes'] else None
    agg['missing_explained_no_tick_pct']=round(100*agg['missing_no_ticks']/max(1,agg['missing_open']),4)
    pd.DataFrame([agg]).to_csv(os.path.join(TAB,'SNAP_COVERAGE_TICK_GROUNDTRUTH_2014_SUMMARY.csv'),index=False)
    print(agg)

    # ---- cause / scheduling model evidence ----
    cause=snap.Cause.value_counts().rename_axis('Cause').reset_index(name='Rows')
    cause.to_csv(os.path.join(TAB,'corrective_snap_cause_counts.csv'),index=False)
    per=snap.groupby('SetupID').agg(Snapshots=('M1Bar','size'),Bars=('M1Bar','nunique'))
    per['DuplicateSnapshotsForBar']=per.Snapshots-per.Bars
    print('duplicate snapshot rows for same bar',int(per.DuplicateSnapshotsForBar.sum()))
    per.reset_index().to_csv(os.path.join(TAB,'corrective_snap_duplicates_per_setup.csv'),index=False)

    overall=pd.DataFrame([dict(
        Setups=len(cov),WindowMinutes=int(cov.WindowMinutes.sum()),
        RawMissingMinutes=int(cov.WindowMinutes.sum()-cov.ObservedMinutes.sum()),
        NotScheduledMinutes=int(cov.NotScheduledMinutes.sum()),
        ScheduledOpenMinutes=int(cov.ScheduledOpenMinutes.sum()),
        ObservedMinutes=int(cov.ObservedMinutes.sum()),
        MissingScheduledMinutes=int(cov.MissingScheduled.sum()),
        ObservedOnClosedMinutes=int(cov.ObservedOnClosed.sum()),
        CoverageRawPct=round(100*cov.ObservedMinutes.sum()/cov.WindowMinutes.sum(),4),
        CoverageCorrectedPct=round(100*cov.ObservedOnScheduledOpen.sum()/cov.ScheduledOpenMinutes.sum(),4),
        DuplicateSnapshotRowsSameBar=int(per.DuplicateSnapshotsForBar.sum()))])

    # ---- classification: observer omission vs market/data gap ----
    glob=set(int(x) for x in snap.M1Bar.unique().tolist())
    cls=[]
    for _,L in lab.iterrows():
        sid=int(L.SetupID); t0=int(L.t_entry); t1=int(L.t_exit)
        minutes=np.arange(t0//60*60,t1+60,60)
        open_mask=sched[mow_of(minutes)]
        o=obs.get(sid,set()); oa=np.fromiter((m in o for m in minutes),bool,len(minutes))
        miss=open_mask&~oa
        mm=minutes[miss]
        with_global=int(sum(1 for m in mm if int(m) in glob))
        cls.append(dict(SetupID=sid,Year=int(pd.to_datetime(t0,unit='s').year),
            MissingScheduled=int(miss.sum()),
            MissingBarExistsGlobally=with_global,
            MissingNoGlobalBar=int(miss.sum())-with_global))
    c=pd.DataFrame(cls)
    c.to_csv(os.path.join(TAB,'SNAP_MISSING_CLASSIFIED_PER_SETUP.csv'),index=False)
    yr=c.groupby('Year').agg(Setups=('SetupID','size'),MissingScheduled=('MissingScheduled','sum'),
        ObserverOmission=('MissingBarExistsGlobally','sum'),GapOrNoBar=('MissingNoGlobalBar','sum')).reset_index()
    yr['ObserverOmissionPct']=np.round(100*yr.ObserverOmission/yr.MissingScheduled.replace(0,np.nan),3)
    yr.to_csv(os.path.join(TAB,'SNAP_MISSING_CLASSIFIED_YEARLY.csv'),index=False)
    print(yr.to_string(index=False))
    tot=dict(MissingScheduled=int(c.MissingScheduled.sum()),
             ObserverOmission=int(c.MissingBarExistsGlobally.sum()),
             GapOrNoBar=int(c.MissingNoGlobalBar.sum()))
    pd.DataFrame([tot]).to_csv(os.path.join(TAB,'SNAP_MISSING_CLASSIFIED.csv'),index=False)
    print('classification',tot)
    return overall

if __name__=='__main__': main()
