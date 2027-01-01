import csv,sys
from pathlib import Path
with open(sys.argv[1]) as a,open(sys.argv[2]) as b:
    r=csv.DictReader(a);p=csv.DictReader(b);n=0
    for y in p:
        x=next(r);assert x==y and int(x['RefIndex'])<1500000;n+=1
    x=next(r);assert int(x['RefIndex'])>=1500000
Path(sys.argv[3]).write_text(f'cutoff_index_exclusive=1500000\nfuture_OHLC_poisoned=YES\nidentical_rows={n}\nPASS\n')
