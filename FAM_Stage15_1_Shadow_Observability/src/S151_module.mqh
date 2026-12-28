// === BEGIN S151 SHADOW MODULE (tester only, never returns trading decisions) ===
input bool inp_s151_shadow_enable = false;
input long inp_s151_max_rows = 6000000;
input int  inp_s151_max_mib = 2048;

enum S151_FILE { S151_SNAP=0,S151_TF=1,S151_ORD=2,S151_POS=3,S151_TX=4,S151_SUM=5,S151_FILES=6 };
int s151_h[S151_FILES]={INVALID_HANDLE,INVALID_HANDLE,INVALID_HANDLE,INVALID_HANDLE,INVALID_HANDLE,INVALID_HANDLE};
long s151_rows[S151_FILES]={0,0,0,0,0,0};
long s151_attempts=0,s151_written=0,s151_failed=0,s151_snapshots=0,s151_groups_attempted=0;
long s151_seq=0,s151_first_tx=0,s151_last_tx=0,s151_tx_pending=0,s151_tx_seen=0,s151_after_halt=0;
long s151_order_skips=0,s151_pos_skips=0,s151_restore_fail=0,s151_tf_invalid=0;
bool s151_started=false,s151_halted=false;
string s151_reason="NOT_STARTED",s151_prefix="";
datetime s151_last_bar=0;

string S151_N(const double v,const int digits=8)
{
   if(!MathIsValidNumber(v) || v==EMPTY_VALUE) return "";
   return DoubleToString(v,digits);
}
string S151_U(const ulong v) { return StringFormat("%I64u",v); }
string S151_Ticket(const ulong v)
{
   if(v==0 || v==REF_AWAITING_TICKET) return "";
   return S151_U(v);
}
string S151_RegistryState(const ulong v)
{
   if(v==0) return "NONE";
   if(v==REF_AWAITING_TICKET) return "AWAITING_TICKET";
   return "TICKET";
}
long S151_NextID() { s151_seq++; return s151_seq; }
void S151_Halt(const string reason)
{
   if(s151_halted) return;
   s151_halted=true;
   s151_reason=reason;
   Print("S151_SHADOW_HALT|reason=",reason,"|TradingDecisionUnchangedByDesign=YES");
}
bool S151_Reserve()
{
   if(!s151_started || s151_halted) return false;
   if(s151_written>=inp_s151_max_rows)
   {
      S151_Halt("ROW_CAP");
      return false;
   }
   return true;
}
void S151_Recorded(const int stream,const uint bytes)
{
   s151_attempts++;
   if(bytes==0)
   {
      s151_failed++;
      S151_Halt("FILE_WRITE_FAILED");
      return;
   }
   s151_rows[stream]++;
   s151_written++;
   // Byte budget checked every 1024 rows. At most one interval of overshoot.
   if(s151_written%1024==0)
   {
      ulong total=0;
      for(int j=0;j<S151_SUM;j++) total+=FileTell(s151_h[j]);
      if(total>=(ulong)inp_s151_max_mib*1048576) S151_Halt("BYTE_CAP");
   }
   if(s151_written%8192==0)
      for(int j=0;j<S151_SUM;j++) FileFlush(s151_h[j]);
}
void S151_CloseFiles()
{
   for(int j=0;j<S151_FILES;j++)
      if(s151_h[j]!=INVALID_HANDLE)
      {
         FileFlush(s151_h[j]);
         FileClose(s151_h[j]);
         s151_h[j]=INVALID_HANDLE;
      }
}
void S151_Start()
{
   if(!inp_s151_shadow_enable) return;
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) || _Period!=PERIOD_M1)
   { Print("S151_SHADOW_DISABLED|BAD_ENVIRONMENT"); return; }
   if(inp_s151_max_rows<1000 || inp_s151_max_mib<16 || g_p5_run_id=="")
   { Print("S151_SHADOW_DISABLED|BAD_LIMIT_OR_RUNID"); return; }
   // Agent-local sandbox only; never FILE_COMMON; never overwrite an existing prefix.
   s151_prefix="S151_"+g_p5_run_id+"_";
   string suffix[S151_FILES]={"SNAP","TF","ORD","POS","TX","SUM"};
   for(int j=0;j<S151_FILES;j++)
      if(FileIsExist(s151_prefix+suffix[j]+".csv"))
      { Print("S151_SHADOW_DISABLED|PREFIX_EXISTS|",s151_prefix); return; }
   for(int j=0;j<S151_FILES;j++)
   {
      s151_h[j]=FileOpen(s151_prefix+suffix[j]+".csv",FILE_WRITE|FILE_CSV|FILE_ANSI,',',CP_UTF8);
      if(s151_h[j]==INVALID_HANDLE)
      { Print("S151_SHADOW_DISABLED|OPEN_FAILED|",suffix[j]); S151_CloseFiles(); return; }
   }
   bool ok=true;
   ok=(FileWrite(s151_h[S151_SNAP],"RunID","SnapshotID","SetupID","Cause","M1Bar","ObservedSec","ObservedMonoUS","QuoteMsc","QuoteValid","Bid","Ask","Digits","TickSize","Side","CoreStep","MaxStep","SignalTime","D","Equity","Balance","Margin","FreeMargin","MarginLevelPct","MarginLevelValid","StopoutMode","StopoutCall","StopoutLevel","StopThreshold","StopEAOnly","AccountFloat","ResearchHeadroom","OrderScanStatus","OrderCount","PositionScanStatus","PositionCount","BasketVolume","BasketProfit","BasketSwap","FirstTxEvent","LastTxEvent","TxCount","PlanNext","Registry1","Registry2","Registry3","Registry4","Registry5","RegistryState1","RegistryState2","RegistryState3","RegistryState4","RegistryState5","FilledMask")>0)&&ok;
   ok=(FileWrite(s151_h[S151_TF],"RunID","SnapshotID","SetupID","TF","ClosedBar","FormingBar","ObservedSec","TimeOK","ValidMask","RSI1","RSI6","ATR1","ADX1","ADX6","DIPlus1","DIMinus1","EMA20","EMA50","EMA100","EMA200","BBUpper","BBLower","Close1")>0)&&ok;
   ok=(FileWrite(s151_h[S151_ORD],"RunID","SnapshotID","SetupID","Ticket","Step","MatchStatus","Symbol","Magic","Comment","OrderType","OrderState","SetupMsc","ExpirationSec","VolumeInitial","VolumeCurrent","PriceOpen","SL","TP","DistanceSigned","PositionID")>0)&&ok;
   ok=(FileWrite(s151_h[S151_POS],"RunID","SnapshotID","SetupID","Ticket","PositionID","Symbol","Magic","Comment","PositionType","OpenMsc","UpdateMsc","Volume","PriceOpen","SL","TP","Profit","Swap")>0)&&ok;
   ok=(FileWrite(s151_h[S151_TX],"RunID","EventID","ObservedSec","ObservedMonoUS","QuoteMsc","QuoteValid","Symbol","TransType","Order","Deal","Position","PositionBy","OrderType","OrderState","DealType","TimeType","ExpirationSec","Price","PriceSL","PriceTP","Volume","RequestPresent","RequestSymbol","RequestMagic","RequestAction","RequestOrder","RequestPosition","RequestType","RequestVolume","RequestPrice","ResultRetcode","ResultOrder","ResultDeal","ResultRequestID")>0)&&ok;
   ok=(FileWrite(s151_h[S151_SUM],"RunID","Status","Reason","DeinitReason","AttemptedRows","WrittenRows","FailedRows","SnapshotRows","TFRows","OrderRows","PositionRows","TxRows","GroupsAttempted","TxSeen","AfterHalt","OrderScanSkipped","PositionScanSkipped","RestoreFailures","InvalidTFRows","LastEventID","PendingTxAtEnd","MaxRows","MaxMiB")>0)&&ok;
   if(!ok) { Print("S151_SHADOW_DISABLED|HEADER_FAILED"); S151_CloseFiles(); return; }
   s151_started=true;
   s151_reason="RUNNING";
   Print("S151_SHADOW_INIT|RunID=",g_p5_run_id,"|Location=AGENT_LOCAL|Prefix=",s151_prefix,
      "|DataPath=",TerminalInfoString(TERMINAL_DATA_PATH),"|RowCap=",inp_s151_max_rows,"|MiBCap=",inp_s151_max_mib);
}
void S151_End(const int reason)
{
   if(!s151_started) return;
   string status=s151_halted ? "INCOMPLETE" : "COMPLETE_OBSERVER";
   string why=s151_halted ? s151_reason : "NORMAL_DEINIT";
   uint w=FileWrite(s151_h[S151_SUM],g_p5_run_id,status,why,reason,s151_attempts,s151_written,s151_failed,
      s151_rows[S151_SNAP],s151_rows[S151_TF],s151_rows[S151_ORD],s151_rows[S151_POS],s151_rows[S151_TX],
      s151_groups_attempted,s151_tx_seen,s151_after_halt,s151_order_skips,s151_pos_skips,s151_restore_fail,s151_tf_invalid,
      s151_seq,s151_tx_pending,inp_s151_max_rows,inp_s151_max_mib);
   Print("S151_SHADOW_END|Status=",status,"|Reason=",why,"|SummaryWrite=",w>0,"|Rows=",s151_written,
      "|Failed=",s151_failed,"|RestoreFailures=",s151_restore_fail,"|PendingTxAtEnd=",s151_tx_pending);
   S151_CloseFiles();
   s151_started=false;
}
// One raw observation per relevant callback, after original transaction handler.
// MqlTradeTransaction has no deal/event timestamp or magic. QuoteMsc is observation
// quote time, NOT the execution time. Request/result fields are valid only for REQUEST.
void S151_Transaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,const MqlTradeResult &result)
{
   if(!s151_started) return;
   bool req=(trans.type==TRADE_TRANSACTION_REQUEST);
   string symbol=req ? request.symbol : trans.symbol;
   bool ord=(trans.type==TRADE_TRANSACTION_ORDER_ADD || trans.type==TRADE_TRANSACTION_ORDER_UPDATE || trans.type==TRADE_TRANSACTION_ORDER_DELETE || trans.type==TRADE_TRANSACTION_HISTORY_ADD || trans.type==TRADE_TRANSACTION_HISTORY_UPDATE || trans.type==TRADE_TRANSACTION_HISTORY_DELETE);
   bool deal=(trans.type==TRADE_TRANSACTION_DEAL_ADD || trans.type==TRADE_TRANSACTION_DEAL_UPDATE || trans.type==TRADE_TRANSACTION_DEAL_DELETE);
   bool pos=(trans.type==TRADE_TRANSACTION_POSITION);
   bool px=(ord || deal || pos);
   if(symbol!="" && symbol!=_Symbol) return;
   s151_tx_seen++;
   if(!S151_Reserve()) { s151_after_halt++; return; }
   long id=S151_NextID();
   MqlTick q;
   bool qok=SymbolInfoTick(_Symbol,q) && q.time_msc>0 && q.bid>0 && q.ask>=q.bid && q.time_msc/1000<=TimeCurrent();
   S151_Recorded(S151_TX,FileWrite(s151_h[S151_TX],g_p5_run_id,id,(long)TimeCurrent(),S151_U(GetMicrosecondCount()),
      qok ? IntegerToString(q.time_msc) : "",qok,symbol,EnumToString(trans.type),(ord||deal)?S151_Ticket(trans.order):"",deal?S151_Ticket(trans.deal):"",
      (ord||deal)?S151_Ticket(trans.position):"",(ord||deal)?S151_Ticket(trans.position_by):"",ord?EnumToString(trans.order_type):"",ord?EnumToString(trans.order_state):"",
      (deal||pos)?EnumToString(trans.deal_type):"",ord?EnumToString(trans.time_type):"",ord?IntegerToString((long)trans.time_expiration):"",px?S151_N(trans.price,_Digits):"",
      px?S151_N(trans.price_sl,_Digits):"",px?S151_N(trans.price_tp,_Digits):"",px?S151_N(trans.volume):"",req,
      req?request.symbol:"",req?S151_U(request.magic):"",req?EnumToString(request.action):"",req?S151_Ticket(request.order):"",
      req?S151_Ticket(request.position):"",req?EnumToString(request.type):"",req?S151_N(request.volume):"",
      req?S151_N(request.price,_Digits):"",req?IntegerToString((long)result.retcode):"",req?S151_Ticket(result.order):"",
      req?S151_Ticket(result.deal):"",req?IntegerToString((long)result.request_id):""));
   if(s151_tx_pending==0) s151_first_tx=id;
   s151_last_tx=id;
   s151_tx_pending++;
}
string S151_Read(const int h,const int buffer,const int shift,const int minimum,const int bit,long &mask)
{
   double v[1];
   if(h==INVALID_HANDLE || BarsCalculated(h)<minimum || CopyBuffer(h,buffer,shift,1,v)!=1 ||
      !MathIsValidNumber(v[0]) || v[0]==EMPTY_VALUE) return "";
   if((bit==0 || bit==1 || (bit>=3 && bit<=6)) && (v[0]<0 || v[0]>100)) return "";
   if((bit==2 || bit>=7) && v[0]<=0) return "";
   mask|=((long)1<<bit);
   return S151_N(v[0]);
}
void S151_TFRow(const long id,const int sid,const int t,const datetime now)
{
   if(!S151_Reserve()) return;
   ENUM_TIMEFRAMES expected[6]={PERIOD_M1,PERIOD_M5,PERIOD_M15,PERIOD_M30,PERIOD_H1,PERIOD_H4};
   ENUM_TIMEFRAMES tf=g_tf[t].timeframe==PERIOD_CURRENT ? (ENUM_TIMEFRAMES)_Period : g_tf[t].timeframe;
   int sec=PeriodSeconds(tf);
   datetime a=iTime(_Symbol,tf,1),b=iTime(_Symbol,tf,0);
   bool time_ok=(tf==expected[t] && sec>0 && a>0 && a+sec<=b && b<=now && now<b+sec);
   long mask=0;
   string v[14];
   for(int j=0;j<14;j++) v[j]="";
   if(time_ok)
   {
      v[0]=S151_Read(g_tf[t].handle_rsi,0,1,inp_rsi_period+7,0,mask);
      v[1]=S151_Read(g_tf[t].handle_rsi,0,6,inp_rsi_period+7,1,mask);
      v[2]=S151_Read(g_tf[t].handle_atr,0,1,inp_atr_period+2,2,mask);
      v[3]=S151_Read(g_tf[t].handle_adx,0,1,2*inp_adx_period+7,3,mask);
      v[4]=S151_Read(g_tf[t].handle_adx,0,6,2*inp_adx_period+7,4,mask);
      v[5]=S151_Read(g_tf[t].handle_adx,1,1,2*inp_adx_period+7,5,mask);
      v[6]=S151_Read(g_tf[t].handle_adx,2,1,2*inp_adx_period+7,6,mask);
      v[7]=S151_Read(g_tf[t].handle_ema_20,0,1,22,7,mask);
      v[8]=S151_Read(g_tf[t].handle_ema_50,0,1,52,8,mask);
      v[9]=S151_Read(g_tf[t].handle_ema_100,0,1,102,9,mask);
      v[10]=S151_Read(g_tf[t].handle_ema_200,0,1,202,10,mask);
      v[11]=S151_Read(g_tf[t].handle_bb,1,1,22,11,mask);
      v[12]=S151_Read(g_tf[t].handle_bb,2,1,22,12,mask);
      double close=iClose(_Symbol,tf,1);
      if(MathIsValidNumber(close) && close>0 && close!=EMPTY_VALUE) { v[13]=S151_N(close,_Digits); mask|=((long)1<<13); }
      time_ok=(a==iTime(_Symbol,tf,1) && b==iTime(_Symbol,tf,0));
   }
   if(!time_ok) { mask=0; for(int j=0;j<14;j++) v[j]=""; }
   if(mask!=16383) s151_tf_invalid++;
   S151_Recorded(S151_TF,FileWrite(s151_h[S151_TF],g_p5_run_id,id,sid,EnumToString(expected[t]),
      (long)a,(long)b,(long)now,time_ok,mask,v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],v[9],v[10],v[11],v[12],v[13]));
}
// Selection cannot be restored to "no selection" in MQL5. Fail closed and skip
// enumeration if no restorable prior ticket; report UNKNOWN, never zero.
string S151_Orders(const int idx,const long id,const MqlTick &q,const bool qok,int &matched)
{
   matched=0;
   int total=OrdersTotal();
   if(total==0) return "OK_EMPTY";
   ulong saved=(ulong)OrderGetInteger(ORDER_TICKET);
   if(saved==0 || !OrderSelect(saved)) { s151_order_skips++; return "NO_RESTORABLE_SELECTION"; }
   string status="OK";
   string comment=BuildComment(g_setups[idx].setup_id);
   for(int i=0;i<total;i++)
   {
      if(!S151_Reserve()) { status="INCOMPLETE_CAP_OR_IO"; break; }
      ulong ticket=OrderGetTicket(i);
      if(ticket==0) { status="SCAN_READ_FAILED"; break; }
      if(OrderGetString(ORDER_SYMBOL)!=_Symbol || OrderGetInteger(ORDER_MAGIC)!=(long)inp_magic_number ||
         OrderGetString(ORDER_COMMENT)!=comment) continue;
      matched++;
      int step=0, matches=0;
      for(int j=0;j<5;j++)
         if(g_setups[idx].reference_order_tickets[j]==ticket && ticket!=REF_AWAITING_TICKET) { step=j+1; matches++; }
      string match=matches==1?"REGISTRY_MATCH":"UNKNOWN";
      ENUM_ORDER_TYPE typ=(ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
      double price=OrderGetDouble(ORDER_PRICE_OPEN);
      string dist="";
      if(qok && price>0)
      {
         if(typ==ORDER_TYPE_BUY_LIMIT) dist=S151_N(q.ask-price,_Digits);
         if(typ==ORDER_TYPE_SELL_LIMIT) dist=S151_N(price-q.bid,_Digits);
      }
      S151_Recorded(S151_ORD,FileWrite(s151_h[S151_ORD],g_p5_run_id,id,g_setups[idx].setup_id,S151_U(ticket),
         matches==1?IntegerToString(step):"",match,OrderGetString(ORDER_SYMBOL),OrderGetInteger(ORDER_MAGIC),OrderGetString(ORDER_COMMENT),
         EnumToString(typ),EnumToString((ENUM_ORDER_STATE)OrderGetInteger(ORDER_STATE)),OrderGetInteger(ORDER_TIME_SETUP_MSC),
         OrderGetInteger(ORDER_TIME_EXPIRATION),S151_N(OrderGetDouble(ORDER_VOLUME_INITIAL)),S151_N(OrderGetDouble(ORDER_VOLUME_CURRENT)),
         S151_N(price,_Digits),S151_N(OrderGetDouble(ORDER_SL),_Digits),S151_N(OrderGetDouble(ORDER_TP),_Digits),
         dist,S151_Ticket((ulong)OrderGetInteger(ORDER_POSITION_ID))));
   }
   if(OrdersTotal()!=total && status=="OK") status="COUNT_CHANGED";
   if(!OrderSelect(saved))
   { s151_restore_fail++; return "RESTORE_FAILED"; }
   if(s151_halted && status=="OK") status="INCOMPLETE_CAP_OR_IO";
   return status;
}
string S151_Positions(const int idx,const long id,int &matched,double &vol,double &profit,double &swap)
{
   matched=0;vol=0;profit=0;swap=0;
   int total=PositionsTotal();
   if(total==0) return "OK_EMPTY";
   ulong saved=(ulong)PositionGetInteger(POSITION_TICKET);
   if(saved==0 || !PositionSelectByTicket(saved)) { s151_pos_skips++; return "NO_RESTORABLE_SELECTION"; }
   string status="OK",comment=BuildComment(g_setups[idx].setup_id);
   for(int i=0;i<total;i++)
   {
      if(!S151_Reserve()) { status="INCOMPLETE_CAP_OR_IO"; break; }
      ulong ticket=PositionGetTicket(i);
      if(ticket==0) { status="SCAN_READ_FAILED"; break; }
      if(PositionGetString(POSITION_SYMBOL)!=_Symbol || PositionGetInteger(POSITION_MAGIC)!=(long)inp_magic_number ||
         PositionGetString(POSITION_COMMENT)!=comment) continue;
      matched++;
      double v=PositionGetDouble(POSITION_VOLUME),p=PositionGetDouble(POSITION_PROFIT),s=PositionGetDouble(POSITION_SWAP);
      vol+=v;profit+=p;swap+=s;
      S151_Recorded(S151_POS,FileWrite(s151_h[S151_POS],g_p5_run_id,id,g_setups[idx].setup_id,S151_U(ticket),
         S151_Ticket((ulong)PositionGetInteger(POSITION_IDENTIFIER)),PositionGetString(POSITION_SYMBOL),PositionGetInteger(POSITION_MAGIC),
         PositionGetString(POSITION_COMMENT),EnumToString((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE)),
         PositionGetInteger(POSITION_TIME_MSC),PositionGetInteger(POSITION_TIME_UPDATE_MSC),S151_N(v),
         S151_N(PositionGetDouble(POSITION_PRICE_OPEN),_Digits),S151_N(PositionGetDouble(POSITION_SL),_Digits),
         S151_N(PositionGetDouble(POSITION_TP),_Digits),S151_N(p,2),S151_N(s,2)));
   }
   if(PositionsTotal()!=total && status=="OK") status="COUNT_CHANGED";
   if(!PositionSelectByTicket(saved))
   { s151_restore_fail++; return "RESTORE_FAILED"; }
   if(s151_halted && status=="OK") status="INCOMPLETE_CAP_OR_IO";
   return status;
}
bool S151_ScanOK(const string s) { return s=="OK" || s=="OK_EMPTY"; }
void S151_Snapshot(const int idx,const datetime bar,const string cause)
{
   if(!S151_Reserve()) return;
   s151_groups_attempted++;
   long id=S151_NextID();
   datetime now=TimeCurrent();
   ulong mono=GetMicrosecondCount();
   MqlTick q;
   bool qok=SymbolInfoTick(_Symbol,q) && q.time_msc>0 && q.bid>0 && q.ask>=q.bid && q.time_msc/1000<=now;
   int sid=g_setups[idx].setup_id;
   int nc=0,np=0;
   double vol=0,profit=0,swap=0;
   // Snapshot at tail of OnTick after core; no trade/modify/delete/history selection.
   string os=S151_Orders(idx,id,q,qok,nc);
   string ps="SKIPPED_AFTER_RESTORE_FAILURE";
   if(os!="RESTORE_FAILED") ps=S151_Positions(idx,id,np,vol,profit,swap);
   if(os=="RESTORE_FAILED" || ps=="RESTORE_FAILED")
      Print("S151_SHADOW_RESTORE_FAILURE|SnapshotID=",id,"|Order=",os,"|Position=",ps);
   for(int t=0;t<TF_COUNT;t++) S151_TFRow(id,sid,t,now);
   if(!S151_Reserve()) return;
   double eq=AccountInfoDouble(ACCOUNT_EQUITY),bal=AccountInfoDouble(ACCOUNT_BALANCE);
   double margin=AccountInfoDouble(ACCOUNT_MARGIN),ml=AccountInfoDouble(ACCOUNT_MARGIN_LEVEL);
   bool mlok=margin>0 && MathIsValidNumber(ml) && ml>=0;
   int step=g_setups[idx].current_step,filled=0;
   for(int j=0;j<5;j++) if(g_setups[idx].reference_leg_filled[j]) filled|=(1<<j);
   string plan=(step>=1 && step<5)?S151_N(g_setups[idx].stop_levels[step],_Digits):"";
   bool ook=S151_ScanOK(os),pok=S151_ScanOK(ps);
   S151_Recorded(S151_SNAP,FileWrite(s151_h[S151_SNAP],g_p5_run_id,id,sid,cause,(long)bar,(long)now,S151_U(mono),
      qok?IntegerToString(q.time_msc):"",qok,qok?S151_N(q.bid,_Digits):"",qok?S151_N(q.ask,_Digits):"",_Digits,
      S151_N(SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE)),g_setups[idx].is_bullish?"BUY":"SELL",step,g_setups[idx].max_step_reached,
      (long)g_setups[idx].signal_time,S151_N(g_setups[idx].atr_distance),S151_N(eq,2),S151_N(bal,2),S151_N(margin,2),
      S151_N(AccountInfoDouble(ACCOUNT_MARGIN_FREE),2),mlok?S151_N(ml):"",mlok,
      EnumToString((ENUM_ACCOUNT_STOPOUT_MODE)AccountInfoInteger(ACCOUNT_MARGIN_SO_MODE)),
      S151_N(AccountInfoDouble(ACCOUNT_MARGIN_SO_CALL)),S151_N(AccountInfoDouble(ACCOUNT_MARGIN_SO_SO)),
      S151_N(inp_account_stop_dollars,2),inp_account_stop_ea_only,S151_N(eq-bal,2),
      (!inp_account_stop_ea_only && inp_account_stop_dollars>0)?S151_N(inp_account_stop_dollars+eq-bal,2):"",
      os,ook?IntegerToString(nc):"",ps,pok?IntegerToString(np):"",pok?S151_N(vol):"",pok?S151_N(profit,2):"",pok?S151_N(swap,2):"",
      s151_tx_pending>0?IntegerToString(s151_first_tx):"",s151_tx_pending>0?IntegerToString(s151_last_tx):"",s151_tx_pending,plan,
      S151_Ticket(g_setups[idx].reference_order_tickets[0]),S151_Ticket(g_setups[idx].reference_order_tickets[1]),
      S151_Ticket(g_setups[idx].reference_order_tickets[2]),S151_Ticket(g_setups[idx].reference_order_tickets[3]),S151_Ticket(g_setups[idx].reference_order_tickets[4]),
      S151_RegistryState(g_setups[idx].reference_order_tickets[0]),S151_RegistryState(g_setups[idx].reference_order_tickets[1]),
      S151_RegistryState(g_setups[idx].reference_order_tickets[2]),S151_RegistryState(g_setups[idx].reference_order_tickets[3]),
      S151_RegistryState(g_setups[idx].reference_order_tickets[4]),filled));
   s151_snapshots++;
   if(os=="RESTORE_FAILED" || ps=="RESTORE_FAILED") S151_Halt("SELECTION_RESTORE_FAILED");
}
void S151_Pulse(const datetime bar)
{
   if(!s151_started || bar<=0) return;
   bool new_bar=(bar!=s151_last_bar);
   if(!new_bar && s151_tx_pending==0) return;
   s151_last_bar=bar;
   if(s151_halted) { s151_after_halt++; s151_tx_pending=0; return; }
   string cause=new_bar?(s151_tx_pending>0?"NEW_M1_AND_TX":"NEW_M1"):"TX_DEFERRED";
   for(int i=0;i<g_setup_cnt && !s151_halted;i++)
      if(g_setups[i].is_active) S151_Snapshot(i,bar,cause);
   // The group is a deferred post-core observation, not a transaction-time snapshot.
   s151_tx_pending=0;
}
// === END S151 SHADOW MODULE ===
