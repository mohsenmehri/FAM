// Frozen MINOR 3/1 reference detector, read-only offline replay.
// Inputs: yearly v1.3 CSV paths in chronological order. No reference logs read.
// Source: Stage24 c55a910... ReferencePushBar, ReferenceIsPivot,
// ReferenceAddPair, ReferenceFindPattern, ReferenceProcessClosedBar, S18_Enumerate.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
constexpr int LEFT=3, RIGHT=1, DEPTH=40, MATCH=3, MIN_GAP=8, MAX_GAP=150, MAX_SPAN=90;
constexpr long long START=1388707200, END=1787270400; // 2014-01-03 / 2026-08-21 server epoch
const double NaN=numeric_limits<double>::quiet_NaN();
struct Bar { long long t; double h,l,c,r; string time; };
struct RMA { int n=0; double v=0; double update(double x) {
  if(n<14){v+=x; if(++n<14)return NaN; v/=14;}
  else {double alpha=1.0/14; v=alpha*x+(1-alpha)*v;} return v;
}};
struct Pair {int p,r; double price,rsi;};
using Triple=array<Pair,3>;
struct State {int latest=-1,active=-1; vector<Pair> pairs; long long pp=0,rp=0,paired=0,events=0,lag=0,reuse=0;};
vector<Bar> bars;
int cmp(double a,double b){double x=round(a*1e9),y=round(b*1e9);return x<y?-1:x>y?1:0;}
double sample(int i,bool bull,bool osc){return osc?bars[i].r:bull?bars[i].l:bars[i].h;}
bool pivot(int p,bool bull,bool osc){
 if(p<LEFT)return false; double v=sample(p,bull,osc);if(!isfinite(v))return false;
 for(int i=p-LEFT;i<=p+RIGHT;i++){if(i==p)continue;double a=sample(i,bull,osc);if(!isfinite(a))return false;
 int c=cmp(a,v);if((bull?c<0:c>0)||(c==0&&i>p))return false;}return true;
}
bool line(int x1,double y1,int x2,double y2,bool bull,bool osc){
 if(x2<=x1)return false;for(int i=x1+1;i<x2;i++){
 double a=sample(i,bull,osc),b=y1+(y2-y1)*(i-x1)/(x2-x1);
 if(!isfinite(a)||(bull?cmp(a,b)<0:cmp(a,b)>0))return false;}return true;
}
bool segment(Pair a,Pair b,bool bull){return line(a.p,a.price,b.p,b.price,bull,false)&&line(a.r,a.rsi,b.r,b.rsi,bull,true);}
vector<Triple> advance(State &s,int p,bool bull,double atr){
 if(pivot(p,bull,true)){s.latest=p;s.rp++;}
 if(!pivot(p,bull,false))return {};s.pp++;
 int r=s.latest;if(r<0||r>p||p-r>MATCH){s.lag++;return {};}
 if(!s.pairs.empty()&&(r<=s.pairs.back().r||p<=s.pairs.back().p)){s.reuse++;return {};}
 if(s.pairs.size()==DEPTH)s.pairs.erase(s.pairs.begin());
 s.pairs.push_back({p,r,sample(p,bull,false),sample(r,bull,true)});s.paired++;
 vector<Triple> out;int k=(int)s.pairs.size()-1;if(k<2||!isfinite(atr))return out;
 Pair c=s.pairs[k];for(int i=0;i<k-1;i++){
 Pair a=s.pairs[i];if(a.p<=s.active||c.p-a.p>MAX_SPAN)continue;
 int pc=cmp(c.price,a.price),rc=cmp(c.rsi,a.rsi);
 if(bull?(pc>=0||rc<=0):(pc<=0||rc>=0))continue;
 for(int j=i+1;j<k;j++){Pair b=s.pairs[j];int g=b.p-a.p,h=c.p-b.p;
 if(g<MIN_GAP||g>MAX_GAP||h<MIN_GAP||h>MAX_GAP)continue;
 bool pr=bull?cmp(b.price,a.price)<=0&&cmp(c.price,b.price)<=0:cmp(b.price,a.price)>=0&&cmp(c.price,b.price)>=0;
 bool rs=bull?cmp(b.rsi,a.rsi)>=0&&cmp(c.rsi,b.rsi)>=0:cmp(b.rsi,a.rsi)<=0&&cmp(c.rsi,b.rsi)<=0;
 if(pr&&rs&&segment(a,b,bull)&&segment(b,c,bull))out.push_back({a,b,c});
 }}return out;
}
double prom(Pair p,bool bull,double atr){
 double l=bull?-1e100:1e100,r=l;
 for(int i=p.p-LEFT;i<p.p;i++)l=bull?max(l,bars[i].h):min(l,bars[i].l);
 for(int i=p.p+1;i<=p.p+RIGHT;i++)r=bull?max(r,bars[i].h):min(r,bars[i].l);
 return max(0.0,bull?min(l,r)-p.price:p.price-max(l,r))/atr;
}
double clamp01(double a){return max(0.0,min(1.0,a));}
int main(int argc,char **argv){
 if(argc<2)throw runtime_error("provide yearly CSVs");
 bars.reserve(4200000); RMA up,dn,tr;long long last=0;
 for(int f=1;f<argc;f++){
 ifstream in(argv[f]);if(!in)throw runtime_error("input inaccessible");string row;getline(in,row);
 if(row.rfind("time_server,epoch,open,high,low,close,",0)!=0)throw runtime_error("schema");
 while(getline(in,row)){array<string,6> v;size_t p=0;for(auto &x:v){size_t q=row.find(',',p);if(q==string::npos)throw runtime_error("short row");x=row.substr(p,q-p);p=q+1;}
 long long t=stoll(v[1]);double h=stod(v[3]),l=stod(v[4]),c=stod(v[5]),o=stod(v[2]);
 if(t<=last||!isfinite(h)||!isfinite(l)||!isfinite(c)||!isfinite(o)||h<max(o,c)||l>min(o,c)||h<l)throw runtime_error("invalid OHLC/time");
 if(t>=END)throw runtime_error("unexpected terminal boundary");
 bars.push_back({t,h,l,c,NaN,v[0]});last=t;
 }}
 if(bars.size()!=4132998||bars.front().t!=1388617200)throw runtime_error("unexpected frozen source coverage");
 State bs,ss;long long events=0,emitted=0,rivals=0,both=0,warm=0,rows=0;long long eligible=0;
 cout<<"EventID,Rank,Scale,Side,BarTime,Boundary,RefIndex,ActiveEnd,StateCount,LeftBars,RightBars,P1Index,P2Index,P3Index,R1Index,R2Index,R3Index,P1Time,P2Time,P3Time,R1Time,R2Time,R3Time,P1Price,P2Price,P3Price,P1RSI,P2RSI,P3RSI,Gap12,Gap23,SpanBars,ATR14,Prom1,Prom2,Prom3,ScoreValid,PriceScore,RSIScore,PromScore,SymScore,ZoneScore,Score,TimingOK,CoreFirst,LineCheckEnabled,Emitted\n";
 cout<<setprecision(17);
 for(int i=0;i+1<(int)bars.size();i++){
 auto &bar=bars[i];double true_range=bar.h-bar.l;
 if(i){double prev=bars[i-1].c,d=bar.c-prev;true_range=max(true_range,max(abs(bar.h-prev),abs(bar.l-prev)));
 double u=up.update(max(d,0.0)),v=dn.update(max(-d,0.0));
 if(isfinite(u)&&isfinite(v))bar.r=v==0?100:u==0?0:100-100/(1+u/v);}
 double atr=tr.update(true_range);if(i<LEFT+RIGHT)continue;
 auto b=advance(bs,i-RIGHT,true,atr),s=advance(ss,i-RIGHT,false,atr);
 // Warmup consumes detector state, but produces no logged events.
 if(i==819 && getenv("A0_TRACE_WARMUP")){
 cerr<<"TRACE i="<<i<<" time="<<bar.time<<" bull latest="<<bs.latest<<" active="<<bs.active<<" pairs="<<bs.pairs.size()<<" valid="<<b.size()<<" atr="<<atr<<"\n";
 for(auto z:bs.pairs)cerr<<z.p<<","<<z.r<<","<<z.price<<","<<z.rsi<<"\n";
 }
 bool capture=bar.t>=START;bool signal=b.empty()!=s.empty();
 if(capture){eligible++;emitted+=signal;both+=!b.empty()&&!s.empty();}
 else warm+=signal;
 for(int dir=0;dir<2;dir++){
 bool bull=dir==0;auto &state=bull?bs:ss;auto &vec=bull?b:s;if(vec.empty())continue;
 state.events++;
 if(capture){events++;rivals+=vec.size()-1;
 for(size_t rank=0;rank<vec.size();rank++){
 auto x=vec[rank];int g=x[1].p-x[0].p,h=x[2].p-x[1].p;double p1=prom(x[0],bull,atr),p2=prom(x[1],bull,atr),p3=prom(x[2],bull,atr);
 double ps=28*clamp01(abs(x[2].price-x[0].price)/atr/2),rs=22*clamp01(abs(x[2].rsi-x[0].rsi)/20),prs=22*clamp01(min(p1,min(p2,p3))/2),gs=17*((double)min(g,h)/max(g,h)),zs=11*(bull?clamp01((50-x[2].rsi)/25):clamp01((x[2].rsi-50)/25)); 
 cout<<events<<','<<rank+1<<",2,"<<(bull?"BUY":"SELL")<<','<<bar.time<<','<<bars[i+1].time<<','<<i<<','<<state.active<<','<<state.pairs.size()<<",3,1";
 for(auto z:x)cout<<','<<z.p;for(auto z:x)cout<<','<<z.r;for(auto z:x)cout<<','<<bars[z.p].time;for(auto z:x)cout<<','<<bars[z.r].time;for(auto z:x)cout<<','<<z.price;for(auto z:x)cout<<','<<z.rsi;
 cout<<','<<g<<','<<h<<','<<x[2].p-x[0].p<<','<<atr<<','<<p1<<','<<p2<<','<<p3<<",1,"<<ps<<','<<rs<<','<<prs<<','<<gs<<','<<zs<<','<<ps+rs+prs+gs+zs<<",1,"<<(rank==0)<<",1,"<<signal<<'\n';rows++;
 }}
 state.active=i-RIGHT;
 }}
 cerr<<"bars="<<bars.size()<<" processed="<<bars.size()-1<<" capture_bars="<<eligible<<" warmup_signals="<<warm<<" events="<<events<<" emitted="<<emitted<<" rivals="<<rivals<<" rows="<<rows<<" simultaneous="<<both<<"\n";
 for(auto *p:{&bs,&ss})cerr<<"price_pivots="<<p->pp<<" rsi_pivots="<<p->rp<<" paired="<<p->paired<<" lag="<<p->lag<<" reuse="<<p->reuse<<" events_including_warmup="<<p->events<<"\n";
}
