import sys,importlib.util,pathlib,json,time,concurrent.futures
P=pathlib.Path
def mod(f):
 path=next(P('frozen/FAM_Stage8_0_Backtest_Integrity_Audit/scripts').glob(f+'*.py'))
 s=importlib.util.spec_from_file_location('audit'+f,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 m.OUT_DIR=P('audit');m.RAW_EXTRACTED_DIR=P('unpacked')
 return m
def parse(p):
 while not (P('unpacked')/p).exists() or (P('unpacked')/p/'verify.zip').exists() or not list((P('unpacked')/p).rglob('*.log')):time.sleep(1)
 path=next((P('unpacked')/p).rglob('*.log'))
 obj=j.audit_journal(path)
 print(p,len(obj['runs']),flush=True)
 return str(path),obj
if __name__=='__main__':
 j=mod('02')
 with concurrent.futures.ProcessPoolExecutor(4) as ex:
  results=dict(ex.map(parse,[i[0] for i in j.ORDERED_11_BUILDS]))
 j.audit_journal=lambda p:results[str(p)]
 j.main()
 m=mod('03');m.main()
