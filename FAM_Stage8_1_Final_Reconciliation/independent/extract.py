from pathlib import Path
import subprocess as sp,zipfile,hashlib,zlib,os,time,csv,shutil,sys
repo=Path('repo')
sha='6760f50a25ca86918c1ee4ed02419fec223f528f'
def git(*args):return sp.check_output(['git','-C',str(repo),*args])
parts={}
import json
for path,blob,size in json.load(open("inventory.json")):
 parts.setdefault(path.split("/")[1],[]).append((path,blob,size))
assert len(parts)==11
def hashfile(p):
 h=hashlib.sha256();g=hashlib.sha1(('blob %d\0'%p.stat().st_size).encode());c=0
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk);g.update(chunk);c=zlib.crc32(chunk,c)
 return g.hexdigest(),h.hexdigest(),'%08x'%c
with open('audit/archive.csv','w') as o,open('audit/members.csv','w') as m:
 a=csv.writer(o);b=csv.writer(m);a.writerow(['Path','Bytes','Git_blob','SHA256','CRC32']);b.writerow(['Build','Member','Bytes','SHA256','Stored_CRC32','Actual_CRC32'])
 for name,ps in sorted(parts.items()):
  for path,blob,size in ps:
   p=repo/path
   while not p.exists() or p.stat().st_size!=size:time.sleep(1)
   g,h,c=hashfile(p);assert g==blob,path
   a.writerow([path,size,g,h,c]);o.flush()
  assert p.suffix=='.zip'
  dst=Path('unpacked')/name;dst.mkdir(parents=True,exist_ok=True)
  temp=dst/'verify.zip'
  if temp.exists():temp.unlink()
  sp.run(['zip','-q','-s','0',str(p),'--out',str(temp)],check=True)
  with zipfile.ZipFile(temp) as z:
   seen=set()
   for e in z.infolist():
    if e.is_dir():continue
    assert not Path(e.filename).is_absolute() and '..' not in Path(e.filename).parts and e.filename not in seen
    seen.add(e.filename)
    f=Path(z.extract(e,dst));_,h,c=hashfile(f);assert int(c,16)==e.CRC and e.file_size==f.stat().st_size
    b.writerow([name,e.filename,e.file_size,h,'%08x'%e.CRC,c])
   m.flush()
  temp.unlink()
  print(name,len(seen),flush=True)
