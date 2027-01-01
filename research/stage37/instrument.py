# Build an ephemeral observer atop exact immutable Stage36.3 source.
import hashlib, sys
from pathlib import Path
src=Path(sys.argv[1]).read_bytes()
expected=sys.argv[3]
assert hashlib.sha256(src).hexdigest()==expected
s=src.decode()
edits=[
 ('int main(int argc,char **argv){','#include "observer.h"\nint main(int argc,char **argv){\n obs_start();'),
 ('if(capture){eligible++;','if(capture){observe(bs,true,i,atr,b,!s.empty()); observe(ss,false,i,atr,s,!b.empty());}\n if(capture){eligible++;'),
 ('cerr<<"bars="','obs_end();\n cerr<<"bars="')]
for a,b in edits:
 assert s.count(a)==1
 s=s.replace(a,b)
Path(sys.argv[2]).write_text(s)
