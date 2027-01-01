// Stage38 research only. Include the frozen A0 implementation, no change to it.
#include "a0_frozen_functions.h"
#include <map>
struct Config {string name; int match=3,gap=8,span=90;double line_atr=0;int rank=0;double post_prom=0;};
// Predeclared structural grid. No outcome data is read by replay.
const vector<Config> cfgs={
 {"A0"},{"A1c_SCORE",3,8,90,0,1},{"A1d_MINPROM",3,8,90,0,2},
 {"A1a_POST_030",3,8,90,0,0,.30},
 {"LINE_0010",3,8,90,.01},{"LINE_0025",3,8,90,.025},{"LINE_0050",3,8,90,.05},{"LINE_0100",3,8,90,.1},
 {"GAP7",3,7},{"GAP6",3,6},
 {"SPAN95",3,8,95},{"SPAN100",3,8,100},{"SPAN110",3,8,110},
 {"MATCH4",4},{"MATCH5",5},{"MATCH6",6},{"MATCH8",8}
};
struct Stats {long long capture_matches=0,emitted=0,blocked=0,both=0,rows=0,warm=0;};
struct Branch {State b,s;Stats m;};
bool vline(int x1,double y1,int x2,double y2,bool bull,bool osc,double tol){
 if(x2<=x1)return false;
 for(int i=x1+1;i<x2;i++){double a=sample(i,bull,osc),b=y1+(y2-y1)*(i-x1)/(x2-x1);
 if(!isfinite(a)||(bull?cmp(a,b-tol)<0:cmp(a,b+tol)>0))return false;}
 return true;
}
bool vseg(Pair a,Pair b,bool bull,double tol){
 return vline(a.p,a.price,b.p,b.price,bull,false,tol)&&vline(a.r,a.rsi,b.r,b.rsi,bull,true,0);
}
vector<Triple> step(State& s,int p,bool bull,double atr,const Config& v,bool rp,bool pp){
 if(rp){s.latest=p;s.rp++;}if(!pp)return {};s.pp++;
 int r=s.latest;if(r<0||r>p||p-r>v.match){s.lag++;return {};}
 if(!s.pairs.empty()&&(r<=s.pairs.back().r||p<=s.pairs.back().p)){s.reuse++;return {};}
 if(s.pairs.size()==DEPTH)s.pairs.erase(s.pairs.begin());
 s.pairs.push_back({p,r,sample(p,bull,false),sample(r,bull,true)});s.paired++;
 vector<Triple> out;int k=(int)s.pairs.size()-1;if(k<2||!isfinite(atr)||atr<=0)return out;
 Pair c=s.pairs[k];double tol=v.line_atr*atr;
 for(int i=0;i<k-1;i++){Pair a=s.pairs[i];
 if(a.p<=s.active||c.p-a.p>v.span)continue;
 if(p+RIGHT-a.r>=2000)throw runtime_error("REF_HISTORY exceeded");
 int pc=cmp(c.price,a.price),rc=cmp(c.rsi,a.rsi);
 if(bull?(pc>=0||rc<=0):(pc<=0||rc>=0))continue;
 for(int j=i+1;j<k;j++){Pair b=s.pairs[j];int g=b.p-a.p,h=c.p-b.p;
 if(g<v.gap||g>MAX_GAP||h<v.gap||h>MAX_GAP)continue;
 bool pr=bull?cmp(b.price,a.price)<=0&&cmp(c.price,b.price)<=0:cmp(b.price,a.price)>=0&&cmp(c.price,b.price)>=0;
 bool rs=bull?cmp(b.rsi,a.rsi)>=0&&cmp(c.rsi,b.rsi)>=0:cmp(b.rsi,a.rsi)<=0&&cmp(c.rsi,b.rsi)<=0;
 if(pr&&rs&&vseg(a,b,bull,tol)&&vseg(b,c,bull,tol))out.push_back({a,b,c});
 }}return out;
}
struct Quality {double prom1,prom2,prom3,minprom,score,amp,rsi,sym;};
Quality qual(const Triple& x,bool bull,double atr){
 double p1=prom(x[0],bull,atr),p2=prom(x[1],bull,atr),p3=prom(x[2],bull,atr);
 double mp=min(p1,min(p2,p3));int g=x[1].p-x[0].p,h=x[2].p-x[1].p;
 double amp=abs(x[2].price-x[0].price)/atr,rs=abs(x[2].rsi-x[0].rsi),sym=(double)min(g,h)/max(g,h);
 double score=28*clamp01(amp/2)+22*clamp01(rs/20)+22*clamp01(mp/2)+17*sym+11*(bull?clamp01((50-x[2].rsi)/25):clamp01((x[2].rsi-50)/25));
 return {p1,p2,p3,mp,score,amp,rs,sym};
}
int main(int argc,char** argv){
 if(argc<3)throw runtime_error("output dir then yearly CSVs");
 string dir=argv[1];bars.reserve(4200000);RMA up,dn,tr;long long last=0;
 for(int f=2;f<argc;f++){ifstream in(argv[f]);if(!in)throw runtime_error("input inaccessible");string row;getline(in,row);
 if(row.rfind("time_server,epoch,open,high,low,close,",0)!=0)throw runtime_error("schema");
 while(getline(in,row)){array<string,6> v;size_t p=0;for(auto &x:v){size_t q=row.find(',',p);if(q==string::npos)throw runtime_error("short row");x=row.substr(p,q-p);p=q+1;}
 long long t=stoll(v[1]);double h=stod(v[3]),l=stod(v[4]),c=stod(v[5]),o=stod(v[2]);
 if(t<=last||!isfinite(h)||!isfinite(l)||!isfinite(c)||!isfinite(o)||h<max(o,c)||l>min(o,c)||h<l)throw runtime_error("invalid OHLC/time");
 if(t>=END)throw runtime_error("unexpected terminal boundary");bars.push_back({t,h,l,c,NaN,v[0]});last=t;
 }}
 if(bars.size()!=4132998||bars.front().t!=1388617200)throw runtime_error("coverage");
 // Optional PREFIX_BARS: later OHLC is never consulted. Poison it to detect accidental access.
 int limit=bars.size()-1;if(const char* e=getenv("PREFIX_BARS")){limit=stoi(e);if(limit<1440||limit>=(int)bars.size())throw runtime_error("prefix");}
 if(getenv("POISON_TAIL")){if(limit==(int)bars.size()-1)throw runtime_error("poison requires prefix");for(size_t j=limit;j<bars.size();j++){bars[j].h=bars[j].l=bars[j].c=NaN;}}
 vector<Branch> state(cfgs.size());ofstream out(dir+"/signals.csv"),stats(dir+"/run_stats.csv");
 if(!out||!stats)throw runtime_error("output");
 out<<setprecision(17)<<"Variant,Side,BarTime,Boundary,RefIndex,ActiveEnd,StateCount,EligibleTriples,ChosenRank,P1Index,P2Index,P3Index,R1Index,R2Index,R3Index,P1Time,P2Time,P3Time,R1Time,R2Time,R3Time,P1Price,P2Price,P3Price,P1RSI,P2RSI,P3RSI,ATR14,Prom1,Prom2,Prom3,MinProm,Score,PriceAmplitudeATR,RSIAmplitude,GapSymmetry,SpanBars,Emitted\n";
 stats<<"Variant,Match,MinGap,MaxSpan,LineATR,RankMode,PostMinProm,CaptureMatches,Emitted,PostBlocked,OppositeConflicts,WarmupMatches,BuyPairs,SellPairs,BuyLag,SellLag,BuyReuse,SellReuse,OutputRows\n";
 for(int i=0;i<limit;i++){
 auto &bar=bars[i];double tv=bar.h-bar.l;
 if(i){double prev=bars[i-1].c,d=bar.c-prev;tv=max(tv,max(abs(bar.h-prev),abs(bar.l-prev)));
 double u=up.update(max(d,0.0)),v=dn.update(max(-d,0.0));if(isfinite(u)&&isfinite(v))bar.r=v==0?100:u==0?0:100-100/(1+u/v);}
 double atr=tr.update(tv);if(i<LEFT+RIGHT)continue;
 int p=i-RIGHT;bool br=pivot(p,true,true),bp=pivot(p,true,false),sr=pivot(p,false,true),sp=pivot(p,false,false);
 if(!br&&!bp&&!sr&&!sp)continue;
 bool capture=bar.t>=START;
 for(size_t vi=0;vi<cfgs.size();vi++){
 auto &v=cfgs[vi];auto &st=state[vi];
 auto b=step(st.b,p,true,atr,v,br,bp),s=step(st.s,p,false,atr,v,sr,sp);
 bool conflict=!b.empty()&&!s.empty();if(capture)st.m.both+=conflict;
 for(int side=0;side<2;side++){
 bool bull=side==0;auto &stside=bull?st.b:st.s;auto &vec=bull?b:s;
 if(vec.empty())continue;
 if(!capture){st.m.warm++;stside.active=p;continue;}
 st.m.capture_matches++;
 size_t best=0;Quality q=qual(vec[0],bull,atr);
 if(v.rank)for(size_t rank=1;rank<vec.size();rank++){
 Quality y=qual(vec[rank],bull,atr);
 if((v.rank==1&&y.score>q.score)||(v.rank==2&&y.minprom>q.minprom)){best=rank;q=y;}
 }
 bool blocked=!conflict&&q.minprom<v.post_prom;bool emit=!conflict&&!blocked;
 st.m.blocked+=blocked;st.m.emitted+=emit;st.m.rows++;
 auto x=vec[best];
 out<<v.name<<','<<(bull?"BUY":"SELL")<<','<<bar.time<<','<<bars[i+1].time<<','<<i<<','<<stside.active<<','<<stside.pairs.size()<<','<<vec.size()<<','<<best+1;
 for(auto z:x)out<<','<<z.p;for(auto z:x)out<<','<<z.r;for(auto z:x)out<<','<<bars[z.p].time;for(auto z:x)out<<','<<bars[z.r].time;for(auto z:x)out<<','<<z.price;for(auto z:x)out<<','<<z.rsi;
 out<<','<<atr<<','<<q.prom1<<','<<q.prom2<<','<<q.prom3<<','<<q.minprom<<','<<q.score<<','<<q.amp<<','<<q.rsi<<','<<q.sym<<','<<x[2].p-x[0].p<<','<<emit<<'\n';
 // As in A0 both directional states consume P3 even on double-side conflict;
 // post-entry prominence veto never changes detector state.
 stside.active=p;
 }
 }
 }
 for(size_t j=0;j<cfgs.size();j++){auto v=cfgs[j];auto &s=state[j];auto m=s.m;
 stats<<v.name<<','<<v.match<<','<<v.gap<<','<<v.span<<','<<v.line_atr<<','<<v.rank<<','<<v.post_prom<<','<<m.capture_matches<<','<<m.emitted<<','<<m.blocked<<','<<m.both<<','<<m.warm<<','<<s.b.paired<<','<<s.s.paired<<','<<s.b.lag<<','<<s.s.lag<<','<<s.b.reuse<<','<<s.s.reuse<<','<<m.rows<<'\n';
 if(m.capture_matches!=m.emitted+m.blocked+2*m.both||m.rows!=m.capture_matches)throw runtime_error("signal partition");
 }
 cerr<<"processed="<<limit<<" variants="<<cfgs.size()<<"\n";
}
