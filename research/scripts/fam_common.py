"""Common utilities for reproducible FAM Stage 27-31 offline research.
Handles WinZip split archives (.z01.. + .zip) with disk-relative central-directory
offsets by locating local headers and verifying CRC32 on decompressed payloads.
"""
import os, sys, re, glob, zipfile, struct, zlib, mmap, binascii, hashlib, io
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
RES  = os.path.join(REPO, 'research')
TAB  = os.path.join(RES, 'tables')
CHT  = os.path.join(RES, 'charts')
REP  = os.path.join(RES, 'reports')
EXC  = os.path.join(RES, 'excel')
CACHE = '/tmp/fam_cache'
for d in (TAB, CHT, REP, EXC, CACHE):
    os.makedirs(d, exist_ok=True)

def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()

def sha256_file(path, chunk=8*1024*1024):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while True:
            b=f.read(chunk)
            if not b: break
            h.update(b)
    return h.hexdigest()

def crc32_file(path, chunk=8*1024*1024):
    c=0
    with open(path,'rb') as f:
        while True:
            b=f.read(chunk)
            if not b: break
            c=binascii.crc32(b,c)
    return format(c & 0xffffffff,'08x')

def concat_split(zip_path, out_path=None):
    """Concatenate .zNN parts + final .zip into a single seekable file."""
    base=re.sub(r'\.zip$','',zip_path)
    parts=sorted(glob.glob(base+'.z*'))
    if out_path is None:
        out_path=os.path.join(CACHE, zip_path.replace('/','__'))
    if os.path.exists(out_path) and os.path.getsize(out_path)==sum(os.path.getsize(p) for p in parts+[zip_path]):
        return out_path
    with open(out_path,'wb') as w:
        for p in parts+[zip_path]:
            with open(p,'rb') as r:
                while True:
                    b=r.read(4*1024*1024)
                    if not b: break
                    w.write(b)
    return out_path

def find_zip_groups():
    return sorted(glob.glob(os.path.join(REPO,'Div','**','*.zip'), recursive=True))

class SplitZip:
    def __init__(self, path):
        self.path=path
        self.f=open(path,'rb')
        self.mm=mmap.mmap(self.f.fileno(),0,access=mmap.ACCESS_READ)
        self.zf=zipfile.ZipFile(path)
        self._idx=None
    def close(self):
        try: self.mm.close()
        except Exception: pass
        self.f.close(); self.zf.close()
    def _index(self):
        if self._idx is not None: return self._idx
        idx={}
        data=self.mm; pos=0; n=len(data)
        while True:
            p=data.find(b'PK\x03\x04',pos)
            if p<0 or p+30>n: break
            pos=p+4
            ver,flag,comp,mt,md,crc,csz,usz,fnl,exl=struct.unpack_from('<HHHHHIIIHH',data,p+4)
            if fnl>512 or exl>65535: continue
            fn=data[p+30:p+30+fnl].decode('utf-8','replace')
            ds=p+30+fnl+exl
            idx.setdefault((fn,crc,csz),[]).append(ds)
        self._idx=idx
        return idx
    def open_raw(self, info, verify=True):
        idx=self._index()
        key=(info.filename,info.CRC,info.compress_size)
        for ds in idx.get(key,[]):
            raw=self.mm[ds:ds+info.compress_size]
            try:
                if info.compress_type==0: out=raw
                elif info.compress_type==8:
                    d=zlib.decompressobj(-15); out=d.decompress(raw)+d.flush()
                else: raise ValueError('unsupported compression')
            except Exception: continue
            if len(out)==info.file_size and (binascii.crc32(out)&0xffffffff)==info.CRC:
                return bytes(out)
        if not verify:
            for ds in idx.get(key,[]):
                raw=self.mm[ds:ds+info.compress_size]
                try:
                    if info.compress_type==0: return bytes(raw)
                    d=zlib.decompressobj(-15); return d.decompress(raw)+d.flush()
                except Exception: pass
        raise RuntimeError('CRC/location failure: '+info.filename)
    def read_df(self, pattern, **kwargs):
        matches=[i for i in self.zf.infolist() if pattern in i.filename and not i.is_dir()]
        if not matches: return None, None
        info=matches[0]
        raw=self.open_raw(info)
        enc='utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8'
        try:
            df=pd.read_csv(io.BytesIO(raw),encoding=enc,**kwargs)
        except Exception:
            df=pd.read_csv(io.BytesIO(raw),encoding=enc,sep=';',**kwargs)
        return df, info.filename

def save_csv(df, name):
    p=os.path.join(TAB,name)
    df.to_csv(p,index=False,encoding='utf-8')
    return p

def load_csv(name, **kwargs):
    return pd.read_csv(os.path.join(TAB,name), **kwargs)
