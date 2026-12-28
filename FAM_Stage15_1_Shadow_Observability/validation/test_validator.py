"""Synthetic structural validator tests; never label them real MT5 data."""
import tempfile, unittest,csv,re
from pathlib import Path
from validate_stage15_1 import telemetry, compare, boolean, gate
P=Path(__file__).resolve().parents[1]
module=(P/'src/S151_module.mqh').read_text()
headers={k:re.findall(r'"([^"]+)"',line) for k,line in re.findall(r'FileWrite\(s151_h\[S151_(\w+)\],(.*)\)>0',module)}
class Tests(unittest.TestCase):
 def test_bool(self):
  self.assertTrue(boolean('true'));self.assertFalse(boolean('0'))
  with self.assertRaises(ValueError):boolean('')
 def fixture(self,root,change=None):
  run='synthetic';now=1500000000
  def write(k,rs):
   with (root/f'S151_{run}_{k}.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,headers[k]);w.writeheader()
    for r in rs:w.writerow(dict(RunID=run,**r))
  snap=dict(SnapshotID=1,SetupID=1,ObservedSec=now,M1Bar=now,QuoteValid=0,OrderScanStatus='OK_EMPTY',OrderCount=0,PositionScanStatus='OK_EMPTY',PositionCount=0)
  tf=[]
  for t,sec in [('M1',60),('M5',300),('M15',900),('M30',1800),('H1',3600),('H4',14400)]:
   b=now//sec*sec
   r=dict(SnapshotID=1,SetupID=1,ObservedSec=now,TF='PERIOD_'+t,ClosedBar=b-sec,FormingBar=b,TimeOK=1,ValidMask=16383)
   r.update({k:1 for k in headers['TF'][9:]});tf.append(r)
  z=dict(Status='COMPLETE_OBSERVER',FailedRows=0,AfterHalt=0,RestoreFailures=0,WrittenRows=8,AttemptedRows=8,SnapshotRows=1,TFRows=6,OrderRows=0,PositionRows=0,TxRows=1,GroupsAttempted=1,TxSeen=1,InvalidTFRows=0,LastEventID=2,PendingTxAtEnd=0)
  tx=dict(EventID=2,ObservedSec=now,QuoteValid=0,RequestPresent=0,TransType='TRADE_TRANSACTION_DEAL_ADD')
  if change=='future':tf[0]['ClosedBar']=now+60
  if change=='mask':tf[0]['RSI1']=''
  if change=='cap':z['Status']='INCOMPLETE'
  if change=='duplicate':tx['EventID']=1
  if change=='orphan':tf[0]['SetupID']=2
  if change=='request':tx['RequestPrice']='1'
  for k,rs in [('SNAP',[snap]),('TF',tf),('ORD',[]),('POS',[]),('TX',[tx]),('SUM',[z])]:write(k,rs)
 def test_valid(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);self.fixture(p);self.assertEqual(telemetry(p,'synthetic',{1})['counts']['TF'],6)
 def test_adversarial(self):
  for defect in ('future','mask','cap','duplicate','orphan','request'):
   with self.subTest(defect=defect),tempfile.TemporaryDirectory() as d:
    p=Path(d);self.fixture(p,defect)
    with self.assertRaises(ValueError):telemetry(p,'synthetic',{1})
 def test_comparison(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);a=p/'a';b=p/'b';a.mkdir();b.mkdir()
   (a/'test.csv').write_text('RunID,Profit\na,1.00\n');(b/'test.csv').write_text('RunID,Profit\nb,1.00\n')
   self.assertEqual(compare(a,b,('test.csv',)),{'test.csv':1})
   (b/'test.csv').write_text('RunID,Profit\nb,1.01\n')
   with self.assertRaises(ValueError):compare(a,b,('test.csv',))
if __name__=='__main__':unittest.main(verbosity=2)
