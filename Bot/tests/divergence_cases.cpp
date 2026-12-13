// Offline adapter for the MQL5 strategy tests. All rates are chronological;
// rates[PERIOD_CURRENT].back() is an unfinished candle and must never be used for signals.
#include <algorithm>
#include <cassert>
#include <cfloat>
#include <cmath>
#include <map>
#include <string>
#include <vector>
using std::string;
using datetime = long;
constexpr double EMPTY_VALUE = DBL_MAX;
constexpr int MAX_LOOKBACK_BARS = 30000, _Symbol = 0;
constexpr int SYMBOL_TRADE_TICK_SIZE = 1, SYMBOL_POINT = 2;
enum ENUM_TIMEFRAMES { PERIOD_CURRENT = 0, PERIOD_M1 = 1, PERIOD_M15 = 15, PERIOD_H1 = 60, PERIOD_D1 = 1440 };
ENUM_TIMEFRAMES _Period = PERIOD_M1;
struct MqlRates { datetime time; double open, high, low, close; };
std::map<ENUM_TIMEFRAMES, std::vector<MqlRates>> rates;
bool g_testing = true, fail_copy = false;
int _Digits = 2;
double tick = 0.01;
#define MathMax std::max
#define MathMin std::min
#define MathRound std::round
#define MathAbs std::abs
#define MathIsValidNumber std::isfinite
#define MathFloor std::floor
#define MathCeil std::ceil
#define ZeroMemory(x) ((x) = {})
void LogError(string) {}
template<class... T> void Print(T...) {}
double SymbolInfoDouble(int, int) { return tick; }
double NormalizeDouble(double v, int d) { double p = std::pow(10.0, d); return std::round(v*p)/p; }
int PeriodSeconds(ENUM_TIMEFRAMES tf) { return (tf == PERIOD_CURRENT ? _Period : tf) * 60; }
int Bars(int, ENUM_TIMEFRAMES tf) { return int(rates[tf].size()); }
datetime iTime(int, ENUM_TIMEFRAMES tf, int shift) {
    int i = Bars(0, tf)-shift-1;
    return i < 0 ? 0 : rates[tf].at(i).time;
}
int iBarShift(int, ENUM_TIMEFRAMES tf, datetime t, bool exact) {
    for (int i=0; i<Bars(0, tf); i++) {
        auto b = iTime(0, tf, i);
        if (b == t || (!exact && b < t)) return i;
    }
    return -1;
}
int CopyRates(int, ENUM_TIMEFRAMES tf, int shift, int count, std::vector<MqlRates> &dst) {
    assert(shift > 0);
    if (fail_copy || Bars(0,tf) < shift + count) return -1;
    auto end = rates[tf].end() - shift;
    dst.assign(end-count, end);
    return count;
}
int CopyClose(int, ENUM_TIMEFRAMES tf, int shift, int count, std::vector<double> &dst) {
    std::vector<MqlRates> bars;
    if (CopyRates(0, tf, shift, count, bars) != count) return -1;
    for(auto &b: bars) dst.push_back(b.close);
    return count;
}
#include "reference.inc"

int signals = 0, drawn = 0;
bool last_bull;
SReferencePattern last_pattern;
struct Fill { string event; datetime time; double price; };
std::vector<Fill> fills;
void ReferenceReplayLog(string event, datetime t, double p) { fills.push_back({event,t,p}); }
void ReferenceDrawPattern(bool, const SReferencePattern &) { ++drawn; }
void ReferenceHandleSignal(bool bull, const SReferencePattern &p, const MqlRates &) {
    ++signals; last_bull = bull; last_pattern = p;
}
bool near(double x, double y) { return std::abs(x-y) < 1e-8; }

// A tiny hedging-account fixture for the broker-facing average and TP code.
using ulong = unsigned long;
using uint = unsigned int;
enum { POSITION_SYMBOL, POSITION_COMMENT, POSITION_MAGIC, POSITION_TYPE, POSITION_TYPE_BUY,
       POSITION_VOLUME, POSITION_PRICE_OPEN, POSITION_TP, POSITION_SL,
       TRADE_RETCODE_DONE, TRADE_RETCODE_NO_CHANGES };
constexpr int inp_magic_number=123456;
struct Position { double lots, price, tp; string comment; };
std::vector<Position> positions;
struct Setup { int setup_id; bool is_bullish; } g_setups[] = {{7,true}};
int pos = 0;
string BuildComment(int id) { return std::to_string(id); }
int PositionsTotal() { return int(positions.size()); }
ulong PositionGetTicket(int i) { pos=i; return i+1; }
bool PositionSelectByTicket(ulong t) { pos=int(t)-1; return pos>=0 && pos<PositionsTotal(); }
string PositionGetString(int key) { return key==POSITION_SYMBOL ? "TEST" : positions.at(pos).comment; }
int PositionGetInteger(int key) { return key==POSITION_MAGIC ? inp_magic_number : POSITION_TYPE_BUY; }
double PositionGetDouble(int key) {
    auto &p=positions.at(pos);
    if(key==POSITION_VOLUME) return p.lots;
    if(key==POSITION_PRICE_OPEN) return p.price;
    if(key==POSITION_SL) return 85;
    assert(key==POSITION_TP);
    return p.tp;
}
struct Broker {
    bool reject=false;
    int changes=0;
    bool PositionModify(ulong t,double sl,double tp) {
        assert(sl==85);
        if(!reject) { positions.at(t-1).tp=tp; changes++; }
        return true; // CTrade true alone does not imply server acceptance
    }
    uint ResultRetcode() { return reject ? 0 : TRADE_RETCODE_DONE; }
} g_trade;
bool ShouldLog() { return false; }
#define _Symbol "TEST"
#include "positions.inc"
#undef _Symbol

// Four scales all qualify for a P1/P2/P3 at 25,35,45. Mirror around 100
// to exercise the other side. No one has access to the next candle's OHLC.
MqlRates fixture(int i, bool bear=false) {
    int k = (i-25)%10;
    double c = i < 25 ? 103+i%2 : k == 0 ? 90+4*((i-25)/10) : 99+k;
    double l = i >= 25 && k == 0 ? 89-2*((i-25)/10) : c-1;
    if(bear) return {i+1,200-c,200-l,199-c,200-c};
    return {i+1,c,c+1,l,c};
}
void signals_case(bool bear) {
    assert(ReferenceLeft(2)==3 && ReferenceLeft(0)==0);
    inp_reference_use_major = inp_reference_use_mid_major = inp_reference_use_super_minor = true;
    assert(ReferenceLeft(0)==8 && ReferenceLeft(1)==5 && ReferenceLeft(3)==2);
    auto &chart = rates[PERIOD_CURRENT];
    for(int i=0;i<=46;i++) chart.push_back(fixture(i,bear));
    ReferenceProcessNewBar(chart.back().time);
    assert(g_ref_index==45 && !signals && !drawn && fills.empty());
    chart.push_back({48,150,200,1,70});
    fail_copy=true; ReferenceProcessNewBar(48); assert(g_ref_index==45);
    fail_copy=false; ReferenceProcessNewBar(48); ReferenceProcessNewBar(48);
    assert(signals==1 && drawn==4 && last_bull==!bear && g_ref_index==46);
    for(int i=0;i<3;i++) {
        assert(last_pattern.points[i].pi==25+10*i && last_pattern.points[i].ri==25+10*i);
        assert(last_pattern.points[i].price==(bear?111+2*i:89-2*i));
    }
    for(int s=0;s<4;s++) assert((bear?g_ref_bear[s]:g_ref_bull[s]).active_end==45);
    assert(fills.size()==1 && fills[0].event=="CLOSE_ENTRY" && fills[0].price==100 && fills[0].time==47);
}
int main(int argc, char **argv) {
    assert(argc==2);
    string test=argv[1];
    ReferenceReset();
    if(test=="indicators") {
        inp_reference_rsi_period=3; inp_reference_atr_period=3;
        ReferencePushBar({1,10,11,9,10});
        ReferencePushBar({2,11,12,10,11});
        ReferencePushBar({3,10,11,9,10});
        assert(g_ref_rsi.value==EMPTY_VALUE && g_ref_step_atr==2);
        ReferencePushBar({4,12,14,11,12});
        assert(near(g_ref_rsi.value,75) && near(g_ref_step_atr,8.0/3));
        ReferencePushBar({5,11,12,10,11});
        assert(near(g_ref_rsi.value,100.0*6/11) && near(g_ref_step_atr,22.0/9));
        assert(g_ref_atr14==EMPTY_VALUE);
        inp_reference_rsi_source=REF_OHLC4;
        assert(ReferenceSource({6,1,9,0,2})==3);
        for(int i=6;i<=14;i++) ReferencePushBar({i,11,12,10,11});
        assert(near(g_ref_atr14,30.0/14));
    } else if(test=="ties") {
        g_ref_index=4;
        for(bool bull: {true,false}) for(bool oscillator: {true,false}) {
            for(int i=0;i<=4;i++) {
                double p=(i==1 || i==3) ? 50 : (bull ? 51 : 49);
                g_ref_history[i]={i+1,p,p,p,p};
            }
            assert(ReferenceIsPivot(3,3,bull,oscillator)); // earlier equal
            g_ref_history[4]={5,50,50,50,50};
            assert(!ReferenceIsPivot(3,3,bull,oscillator)); // later equal
        }
    } else if(test=="pairs") {
        auto &s=g_ref_bull[2];
        g_ref_index=15;
        s.latest_rsi=7; assert(ReferenceAddPair(s,10,true));
        assert(!ReferenceAddPair(s,11,true));
        s.latest_rsi=14; assert(!ReferenceAddPair(s,13,true));
        assert(ReferenceAddPair(s,14,true) && !ReferenceAddPair(s,15,true));
        assert(s.count==2 && g_ref_bear[2].count==0 && g_ref_bull[1].count==0);
        g_ref_history[12].low=90; g_ref_history[12].close=105;
        assert(!ReferenceLineClear(11,100,13,100,true,false,0));
        inp_reference_line_uses_close=true;
        assert(ReferenceLineClear(11,100,13,100,true,false,0));
        assert(!ReferenceLineClear(11,10,13,10,true,true,0));
    } else if(test=="filters") {
        assert(ReferenceInputsValid());
        _Period=PERIOD_H1;
        inp_reference_ma_order_check=true;
        assert(!ReferenceInputsValid()); // enabled M15 SMA on H1
        _Period=PERIOD_M1;
        inp_reference_check_higher=true; inp_reference_higher_tf=PERIOD_M1;
        assert(!ReferenceInputsValid());
        inp_reference_higher_tf=PERIOD_H1;
        assert(ReferenceInputsValid());
        inp_reference_ma3_mode=REF_MA_TREND;
        assert(ReferenceFiltersOK({1,2,3,49},4,true));
        assert(!ReferenceFiltersOK({1,2,3,49},3,true));
        assert(!ReferenceFiltersOK({1,2,3,50},4,true));
        assert(!ReferenceFiltersOK({1,2,3,EMPTY_VALUE},4,true));
        assert(!ReferenceFiltersOK({1,3,2,35},4,true));
        assert(ReferenceFiltersOK({4,3,2,51},1,false));
        assert(ReferenceMergedShift(1,0,false)==2 && ReferenceMergedShift(0,0,false)==2);
        assert(ReferenceMergedShift(0,0,true)==1);
        for(int i=0;i<6;i++) rates[PERIOD_H1].push_back({1+i*60,0,0,0,double(i)});
        inp_reference_rsi_period=2;
        assert(ReferenceHigherRSI(241,242,false)==100);
        assert(g_ref_higher.last_time==121);
        assert(ReferenceHigherRSI(300,301,false)==100 && g_ref_higher.last_time==181);
        assert(ReferenceSMA(g_ref_sma[0],PERIOD_H1,2,REF_MA_TREND,300,301,false)==2.5);
    } else if(test=="bull" || test=="bear") {
        signals_case(test=="bear");
    } else if(test=="zones") {
        inp_pivot_zone_config_1=PIVOT_IN_OVER_ZONE;
        inp_pivot_zone_config_2=PIVOT_OUT_OVER_ZONE;
        inp_pivot_zone_config_3=PIVOT_IN_OVER_ZONE;
        for(int i=0;i<=46;i++) ReferenceProcessClosedBar(fixture(i),i+2,true,false);
        assert(!signals && g_ref_bull[2].count>=3 && g_ref_bull[2].active_end<0);
        inp_pivot_zone_config_3=PIVOT_OUT_OVER_ZONE;
        assert(ReferenceFindPattern(g_ref_bull[2],true,last_pattern));
        inp_reference_min_signal_bars=3;
        assert(!ReferenceNewSignal(true,true) && ReferenceNewSignal(true,false));
        g_ref_index+=2; assert(!ReferenceNewSignal(false,true));
        g_ref_index++; assert(ReferenceNewSignal(false,true));
    } else if(test=="overlap") {
        auto &s=g_ref_bull[2];
        g_ref_index=2050; g_ref_atr14=2; inp_reference_check_line=false;
        s.count=5;
        for(int i=0;i<5;i++) s.pairs[i]={2009+i*10,2008+i*10,100.0-i,30.0+i};
        assert(ReferenceFindPattern(s,true,last_pattern));
        assert(last_pattern.points[0].pi==2009 && last_pattern.points[1].pi==2019);
        s.active_end=2019; assert(ReferenceFindPattern(s,true,last_pattern));
        assert(last_pattern.points[0].pi==2029);
        s.active_end=2029; assert(!ReferenceFindPattern(s,true,last_pattern));
    } else if(test=="ladder") {
        SReferenceLadder p;
        for(bool bull:{true,false}) {
            ReferenceBuildLadder(bull,100,6,p);
            int sign=bull?1:-1;
            assert(p.levels[1]==100-sign*6 && p.levels[2]==100-sign*18);
            assert(p.levels[3]==100-sign*36 && p.levels[4]==100-sign*66);
            assert(p.targets[0]==100+sign*6 && p.targets[1]==100-sign && p.targets[2]==100-sign*8);
            assert(p.targets[3]==100-sign*21 && p.targets[4]==100-sign*36);
        }
        tick=0.25;
        ReferenceBuildLadder(true,100,0.36,p);
        assert(p.levels[1]==99.75 && p.targets[1]==100); // half-tick rounds up
    } else if(test=="fees") {
        double t;
        assert(ReferenceActiveTarget(true,4,120,100,t) && near(t,100.02));
        assert(ReferenceActiveTarget(false,5,80,100,t) && near(t,99.98));
        assert(ReferenceActiveTarget(true,2,101,100,t) && t==101);
        assert(ReferenceActiveTarget(false,3,101,100,t) && near(t,99.98));
        assert(!ReferenceActiveTarget(true,1,100,EMPTY_VALUE,t) && t==0);
        inp_reference_entry_fee_percent=0.2; inp_reference_exit_fee_percent=0.1;
        assert(ReferenceNetBreakEven(true,100,t) && near(t,100.32));
        assert(ReferenceNetBreakEven(false,100,t) && near(t,99.69));
    } else if(test=="path") {
        g_ref_step_atr=2.4;
        ReferenceReplayStart(true,{1,110,150,10,100});
        assert(fills.size()==1 && fills.back().price==100);
        ReferenceReplayBar({2,100,101,94,97}); // high precedes L2, cannot fill its new TP
        assert(g_ref_replay.step==2 && g_ref_replay.target==99);
        ReferenceReplayBar({3,97,100,96,98});
        assert(!g_ref_replay.step && fills.back().price==99 && fills.back().time==3);
        ReferenceReplayStart(false,{4,110,150,10,100});
        ReferenceReplayBar({5,100,106,99,103});
        assert(g_ref_replay.step==2 && g_ref_replay.target==101);
    } else if(test=="gaps") {
        g_ref_step_atr=2.4;
        ReferenceReplayStart(true,{1,100,100,100,100});
        ReferenceReplayBar({2,60,62,55,60});
        assert(g_ref_replay.step==4 && near(g_ref_replay.target,64.02));
        assert(fills.size()==4 && fills.back().price==60);
        ReferenceReplayBar({3,70,80,60,70});
        assert(!g_ref_replay.step && fills.back().price==70);
    } else if(test=="positions") {
        positions={{0.01,100,0,"7"}, {0.015,95,0,"7"}, {0.25,150,77,"70"}};
        double avg=0, t=0;
        assert(ReferenceBasketAverage(0,avg) && near(avg,97)); // partial L2
        assert(ReferenceActiveTarget(true,2,96,avg,t) && near(t,97.02));
        assert(ReferenceSetPositionTargets(0,t) && g_trade.changes==2);
        assert(ReferenceSetPositionTargets(0,t) && g_trade.changes==2); // no resubmission
        assert(positions[2].tp==77);
        g_trade.reject=true;
        assert(!ReferenceSetPositionTargets(0,0));
        g_trade.reject=false;
        assert(ReferenceSetPositionTargets(0,0) && positions[0].tp==0);
        positions.clear();
        assert(!ReferenceBasketAverage(0,avg) && !ReferenceSetPositionTargets(0,t));
    } else return 2;
}
