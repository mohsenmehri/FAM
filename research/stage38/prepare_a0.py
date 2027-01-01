import hashlib,sys
from pathlib import Path
s=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(s).hexdigest()=='f9926f0b5c4e17a4491a6b3f34f2c86991a1767f8b9939dcc199c364cf73d130'
a=b'int main(int argc,char **argv){'
assert s.count(a)==1
Path(sys.argv[2]).write_bytes(s.split(a)[0])
