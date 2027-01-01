// Included only in offline A0 research replay, after frozen detector functions.
// No modification of state or of selected triples. Each witness relaxes exactly
// one constraint against the unchanged A0 state. No simulated trading outcomes.
#include <map>
#include <tuple>
#include <cstdint>
enum F { ACTIVE, SPAN, END_P, END_R, GAP12, GAP23, SEG_P, SEG_R, LINE_P, LINE_R, LAG, NF };
const char *names[NF]={"ACTIVE_END","SPAN","END_PRICE","END_RSI","GAP12","GAP23","SEG_PRICE","SEG_RSI","LINE_PRICE","LINE_RSI","MATCH_LAG"};
struct Witness { long long n=0; double mag=0; Triple t{}; };
struct PivotStats {long long price=0,paired=0,lag=0,reuse=0,lag_no_prior=0,lag_4_5=0,lag_6_8=0,lag_9plus=0,lag_also_reuse=0,lag_appendable=0,core=0,no_core=0;};
map<pair<int,bool>,PivotStats> stats;
ofstream witness,pivotfile;
long long checks=0,triples=0,core_triples=0,single_triples=0,multi_triples=0,lag_tested_triples=0,lag_single_triples=0;
void obs_start(){
 const char* dir=getenv("S37_OUT");if(!dir)throw runtime_error("set S37_OUT");
 witness.open(string(dir)+"/witnesses.csv");pivotfile.open(string(dir)+"/pivot_year.csv");if(!witness||!pivotfile)throw runtime_error("observer output");
 witness<<setprecision(17)<<"BarTime,Side,RefIndex,Family,HasCore,OppositeCore,TripleCount,MinMagnitude,P1,P2,P3,R1,R2,R3,ActiveEnd,ATR14\n";
 pivotfile<<"Year,Side,PricePivots,Paired,LagRejected,ReuseRejected,LagNoPrior,Lag4_5,Lag6_8,Lag9Plus,LagAlsoReuse,LagAppendable,Core,PairedNoCore\n";
}
// Count a violation only on the same round-to-9 predicate as the source.
double ld(Pair a,Pair b,bool bull,bool osc){
 int x=osc?a.r:a.p,y=osc?b.r:b.p;double u=osc?a.rsi:a.price,v=osc?b.rsi:b.price,d=0;
 if(y<=x)throw runtime_error("non-monotone pair");
 if(y-x>=2000)throw runtime_error("reference history exceeded");
 for(int j=x+1;j<y;j++){
 double actual=sample(j,bull,osc),expected=u+(v-u)*(j-x)/(y-x);
 if(!isfinite(actual))throw runtime_error("invalid interior sample");
 if(bull?cmp(actual,expected)<0:cmp(actual,expected)>0)d=max(d,abs(actual-expected));
 }return d;
}
void scan(const vector<Pair>& pairs,int active,bool bull,int index,double atr,const vector<Triple>& core,bool opposite,bool lag){
 if(pairs.size()<3||!isfinite(atr)||atr<=0){if(!core.empty())throw runtime_error("core not reproduced");return;}
 array<Witness,NF> w{};vector<Triple> actual;
 int k=(int)pairs.size()-1;Pair c=pairs[k];double sg=bull?1:-1;
 for(int i=0;i<k-1;i++){Pair a=pairs[i];for(int j=i+1;j<k;j++){Pair b=pairs[j];
 if(index-a.p>=2000||index-a.r>=2000)throw runtime_error("reference history exceeded");
 if(lag)lag_tested_triples++;else triples++;
 int n=lag?1:0, f=lag?LAG:-1;double mag=lag?c.p-c.r-MATCH:0;
 auto mark=[&](bool fail,int family,double magnitude){if(fail){++n;f=family;mag=max(0.0,magnitude);}};
 int g=b.p-a.p,h=c.p-b.p;
 mark(a.p<=active,ACTIVE,active-a.p+1);
 mark(c.p-a.p>MAX_SPAN,SPAN,c.p-a.p-MAX_SPAN);
 mark(bull?cmp(c.price,a.price)>=0:cmp(c.price,a.price)<=0,END_P,sg*(c.price-a.price)/atr);
 mark(bull?cmp(c.rsi,a.rsi)<=0:cmp(c.rsi,a.rsi)>=0,END_R,sg*(a.rsi-c.rsi));
 mark(g<MIN_GAP||g>MAX_GAP,GAP12,max(MIN_GAP-g,g-MAX_GAP));
 mark(h<MIN_GAP||h>MAX_GAP,GAP23,max(MIN_GAP-h,h-MAX_GAP));
 bool pr=bull?cmp(b.price,a.price)<=0&&cmp(c.price,b.price)<=0:cmp(b.price,a.price)>=0&&cmp(c.price,b.price)>=0;
 bool rs=bull?cmp(b.rsi,a.rsi)>=0&&cmp(c.rsi,b.rsi)>=0:cmp(b.rsi,a.rsi)<=0&&cmp(c.rsi,b.rsi)<=0;
 mark(!pr,SEG_P,max(sg*(b.price-a.price),sg*(c.price-b.price))/atr);
 mark(!rs,SEG_R,max(sg*(a.rsi-b.rsi),sg*(b.rsi-c.rsi)));
 // A triple already failing >=2 predicates cannot be a single-failure witness.
 if(n<=1){double d=max(ld(a,b,bull,false),ld(b,c,bull,false));mark(d>0,LINE_P,d/atr);}
 if(n<=1){double d=max(ld(a,b,bull,true),ld(b,c,bull,true));mark(d>0,LINE_R,d);}
 if(n==0){actual.push_back({a,b,c});core_triples++;}
 else if(n==1){if(lag)lag_single_triples++;else single_triples++;
 auto &z=w[f];if(z.n==0||mag<z.mag){z.mag=mag;z.t={a,b,c};}z.n++;
 }else if(!lag)multi_triples++;
 }}
 if(!lag){
 if(actual.size()!=core.size())throw runtime_error("observer/core count mismatch");
 for(size_t i=0;i<actual.size();i++)for(int j=0;j<3;j++)if(actual[i][j].p!=core[i][j].p||actual[i][j].r!=core[i][j].r)throw runtime_error("observer/core order mismatch");
 checks++;
 }else if(!actual.empty())throw runtime_error("lag witness passed all conditions");
 for(int f=0;f<NF;f++){auto &z=w[f];if(!z.n)continue;
 witness<<bars[index].time<<','<<(bull?"BUY":"SELL")<<','<<index<<','<<names[f]<<','<<!core.empty()<<','<<opposite<<','<<z.n<<','<<z.mag;
 for(auto p:z.t)witness<<','<<p.p;for(auto p:z.t)witness<<','<<p.r;
 witness<<','<<active<<','<<atr<<'\n';
 }
}
void observe(const State& s,bool bull,int index,double atr,const vector<Triple>& core,bool opposite){
 int p=index-RIGHT;if(!pivot(p,bull,false))return;
 int year=stoi(bars[index].time.substr(0,4));auto &z=stats[{year,bull}];z.price++;
 if(!s.pairs.empty()&&s.pairs.back().p==p){
 z.paired++;if(core.empty())z.no_core++;else z.core++;
 scan(s.pairs,s.active,bull,index,atr,core,opposite,false);return;
 }
 int r=s.latest;
 if(r<0||r>p||p-r>MATCH){
 z.lag++;
 if(r<0||r>p){z.lag_no_prior++;return;}
 int d=p-r;if(d<=5)z.lag_4_5++;else if(d<=8)z.lag_6_8++;else z.lag_9plus++;
 if(!s.pairs.empty()&&r<=s.pairs.back().r){z.lag_also_reuse++;return;}
 if(index-r>=2000)return;
 z.lag_appendable++;auto copy=s.pairs;if(copy.size()==DEPTH)copy.erase(copy.begin());
 copy.push_back({p,r,sample(p,bull,false),sample(r,bull,true)});
 scan(copy,s.active,bull,index,atr,{},opposite,true);
 }else{if(s.pairs.empty()||r>s.pairs.back().r)throw runtime_error("unclassified pivot rejection");z.reuse++;}
}
void obs_end(){
 for(auto &kv:stats){auto y=kv.first;auto z=kv.second;
 if(z.price!=z.paired+z.lag+z.reuse||z.paired!=z.core+z.no_core)throw runtime_error("partition failure");
 pivotfile<<y.first<<','<<(y.second?"BUY":"SELL")<<','<<z.price<<','<<z.paired<<','<<z.lag<<','<<z.reuse<<','<<z.lag_no_prior<<','<<z.lag_4_5<<','<<z.lag_6_8<<','<<z.lag_9plus<<','<<z.lag_also_reuse<<','<<z.lag_appendable<<','<<z.core<<','<<z.no_core<<'\n';
 }
 cerr<<"S37 checks="<<checks<<" triples="<<triples<<" core_triples="<<core_triples<<" single_triples="<<single_triples<<" multi_triples="<<multi_triples<<" lag_tested_triples="<<lag_tested_triples<<" lag_single_triples="<<lag_single_triples<<'\n';
 if(triples!=core_triples+single_triples+multi_triples)throw runtime_error("triple partition failure");
}
