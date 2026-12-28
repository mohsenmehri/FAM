import pathlib as P,sys,re
import pandas as pd
O=P.Path(sys.argv[1]);a=pd.read_csv(O/'02_unified_7637_signal_matrix.csv',low_memory=False)
t=lambda s:pd.to_datetime(s,errors='coerce')
asof=t(a.FeatureAsOfTime);dec=t(a.DecisionTime);rows=[]
def check(name,valid,bad,scope):
 rows.append(dict(Check=name,Checked=int(valid.sum()),Violations=int((valid&bad).sum()),Scope=scope));assert not (valid&bad).any(),name
check('FeatureAsOf<=Decision',asof.notna(),asof>dec,'gate')
for c,sec in [('RSI_M5_Shift1_Time',300),('RSI_M5_Shift6_Time',300),('ATR_M1_Shift1_Time',60),('S4_M15_BarTime',900),('S4_M30_BarTime1',1800),('S4_M30_BarTime6',1800),('S7_H4_BarTime',14400),('S11_M5_BarTime',300)]:
 b=t(a[c]);check(c,b.notna(),b+pd.to_timedelta(sec-1,unit='s')>asof,'closed gate bar')
b=t(a.Gann_M15_LastBarTime);check('Gann M1_REBUILD open<=asof',b.notna(),b>asof,'source rebuilds unfinished HTF from closed M1; not closed HTF check')
for tf,sec in [('CURRENT',60),('M5',300),('M15',900),('M30',1800),('H1',3600),('H4',14400)]:
 k='R34signal_PERIOD_'+tf+'_';v=a[k+'CoreReadOK']&a[k+'TimeOK'];check(k+'ClosedBar',v,a[k+'ClosedBar']+sec-1>a[k+'ObservedAt'],'at SIGNAL_OBS; not entry fill')
 k='Gann6_'+('M1' if tf=='CURRENT' else tf)+'_';v=a[k+'Valid'].eq(1);check(k+'AsOfTime',v,t(a[k+'AsOfTime'])>asof,'Gann export'); 
 for col in ['Anchor1Time','Anchor2Time']:
  b=t(a[k+col]);check(k+col,v&b.notna(),b>asof,'Gann anchor timestamp')
for i in range(1,4):
 b=t(a.PivotKeys.str.extract(r'P'+str(i)+r'=([^|]+)')[0]);check('Pivot'+str(i),b.notna(),b>asof,'pivot timestamp only')
pd.DataFrame(rows).to_csv(O/'18_timestamp_checks.csv',index=False)
# conservative schema: availability and role, NOT a blanket model whitelist
schema=[]
for c in a:
 if c.startswith('RX_'): role='ENTRY_SNAPSHOT_OR_POST_ENTRY_NOT_MODEL_ELIGIBLE'
 elif c.startswith(('S11_','S13_')) and c.endswith(('ExecutionStatus','SetupID','GateDecision','RejectReason','WouldAllowIfSlotFree')):role='RUN_DEPENDENT_NOT_MODEL_ELIGIBLE'
 elif 'WouldPass' in c or c in ['GateDecision','RejectReason','ExecutionStatus','ConcurrencyStatus','SetupID','WouldAllowIfSlotFree','RiskScore','Threshold','BaseRun','RunID','ObservedOutcome','OutcomeClass'] or 'ActiveSetup' in c or 'ActiveSame' in c or 'ActiveOpp' in c or 'Account' in c or 'Request' in c or c.startswith('R33_Pass') or c=='R33_Result':role='DECISION_OR_STATE_NOT_MODEL_ELIGIBLE'
 elif c.startswith('R34signal_'):role='SIGNAL_OBSERVATION_CHECK_VALIDITY_AND_ASOF'
 elif c.startswith('Gann6_'):role='GANN_ASOF_CHECK_VALIDITY_AND_M1_REBUILD'
 elif c in ['SignalID','SignalTime','Direction','PivotKeys']:role='IDENTITY_OR_GEOMETRY'
 else:role='GATE_OR_R33_REQUIRES_FIELD_LEVEL_CAUSAL_REVIEW'
 schema.append(dict(Column=c,Role=role,NonMissing=int(a[c].notna().sum())))
pd.DataFrame(schema).to_csv(O/'19_matrix_schema.csv',index=False)
print(len(rows),sum(x['Checked'] for x in rows),len(schema))
