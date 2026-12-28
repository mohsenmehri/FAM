"""Establish whether future ladder orders were already placed at each landmark."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
D,W,O=map(Path,sys.argv[1:4]);l=pd.read_csv(D/'results/04_unique_observed_trade_ledger.csv',low_memory=False)
a=pd.read_csv(O/'01_landmark_panel.csv.gz',parse_dates=['LandmarkDT'])
rows=[];aud=[]
for b,g in l.groupby('Build'):
 p=W/b/'Files';q=pd.read_csv(next(p.glob('Limits_FAM_R35C*')));q=q[q.SetupID.isin(g.SetupID)]
 n=pd.read_csv(next(p.glob('FAM_R35C*')));n=n[n.SetupID.isin(g.SetupID)]
 q=q.merge(g[['SignalID','SetupID']],on='SetupID',validate='m:1')
 z=q.groupby(['SignalID','Step']).agg(FirstAccepted=('ObservedAtSec','min'),AcceptanceRecords=('OrderTicket','size'),TicketCount=('OrderTicket','nunique')).reset_index()
 x=a[a.Build.eq(b)&a.Step.lt(5)][['SignalID','Step','LandmarkDT','Next','Stop','Complete']].copy();x['NextOrderStep']=x.Step+1
 x=x.merge(z,left_on=['SignalID','NextOrderStep'],right_on=['SignalID','Step'],how='left',suffixes=('','_requested'),validate='1:1')
 x['Build']=b;x['SecondsAcceptMinusLandmark']=x.FirstAccepted-x.LandmarkDT.astype('int64')//10**9
 x['Status']=np.select([x.FirstAccepted.isna(),x.SecondsAcceptMinusLandmark.lt(0),x.SecondsAcceptMinusLandmark.eq(0),x.SecondsAcceptMinusLandmark.gt(0)],['NO_ACCEPT_RECORD','BEFORE_LANDMARK','SAME_SECOND','AFTER_LANDMARK'],default='INVALID')
 rows.append(x);aud.append(dict(Build=b,LimitRows=len(q),DistinctSetupStep=len(z),MultipleAcceptRecords=int(z.AcceptanceRecords.gt(1).sum()),R35C_rows=len(n),NonzeroNextTicket=int(n.NextOrderTicket.ne(0).sum()),NonNullNextPrice=n.NextOrderPrice.count(),NonNullPlannedNextPrice=n.PlannedNextPrice.count(),AccountStopEAOnlyTrue=int(n.AccountStopEAOnly.eq(True).sum())))
d=pd.concat(rows,ignore_index=True);d.to_csv(O/'20_pending_order_timing.csv.gz',index=False,compression='gzip')
d.groupby(['Step','Status']).agg(N=('SignalID','size'),NextFilled=('Next','sum'),Stops=('Stop','sum')).reset_index().to_csv(O/'21_pending_order_summary.csv',index=False)
pd.DataFrame(aud).to_csv(O/'22_pending_order_field_audit.csv',index=False)
print(pd.read_csv(O/'21_pending_order_summary.csv').to_string(index=False));print(pd.DataFrame(aud).sum(numeric_only=True))
