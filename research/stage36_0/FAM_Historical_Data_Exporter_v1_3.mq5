#property copyright "FAM research - Stage 36.0"
#property version   "1.30"
#property description "Read-only M1 history exporter. Engine-exact Wilder RSI/ATR. Sends no orders."
#property script_show_inputs

//--- inputs ---------------------------------------------------------
input string   InpSymbol            = "";                  // empty = chart symbol
input datetime InpFrom              = D'2014.01.01 00:00'; // first bar of the requested range
input datetime InpTo                = D'2014.01.31 23:59'; // last bar of the requested range
input int      InpWarmupBars        = 0;               // bars seeded before InpFrom (RSI/ATR settle)
input int      InpProbeAttempts     = 30;                  // max attempts per calendar block
input int      InpRetrySleepMs      = 1000;                 // sleep between retries
input int      InpRsiPeriod         = 14;                  // MUST equal inp_reference_rsi_period
input int      InpAtrTolerancePeriod= 14;                  // g_ref_atr14: hard-coded 14 in the engine
input int      InpAtrStepPeriod     = 14;                  // inp_reference_atr_period
input int      InpAtrResearchPeriod = 4;                   // inp_atr_period (DBPS / research ATR)
input bool     InpExportMetaquotes  = true;                // also export iRSI/iATR for cross-check
input string   InpOutDir            = "FAM_HIST_EXPORT_V13_PILOT";  // folder inside MQL5\Files
input bool     InpWritePerYearFiles = true;                // one CSV per calendar year
input bool     InpWriteGapFile      = true;                // write the missing-range log
input datetime InpBacktestEnd       = D'2014.02.01 00:00'; // exclusive tester end
input long     InpReferenceBars     = 28585;             // Stage-24 reference M1 count (comparison only)
input int      InpMaxGapLogRows     = 2000000;             // safety cap on the gap log

//--- constants ------------------------------------------------------
#define TF              PERIOD_M1
#define BAR_SECONDS     60
#define EXPORTER_VERSION "1.3.0"
#define EXPORT_PRICE_DECIMALS 12
#define REFERENCE_START D'2014.01.03 00:00'
#define HIST_WAIT_TRIES 200        // 200 x 100 ms = 20 s max wait for history/indicator
#define HIST_WAIT_MS    100

//--- status codes ---------------------------------------------------
#define ST_COMPLETE "COMPLETE"
#define ST_PARTIAL  "PARTIAL"
#define ST_FAILED   "FAILED"

//+------------------------------------------------------------------+
//| state                                                            |
//+------------------------------------------------------------------+
struct ExporterStats
{
   long     rows_written;
   long     rows_skipped_incomplete;
   long     rows_skipped_outside;
   long     dup_times;
   long     non_monotonic;
   long     bad_ohlc;
   long     flat_bars;
   long     zero_tick_volume;
   long     gaps;
   long     gap_minutes;
   long     gaps_weekend;
   long     gaps_holiday;
   long     gaps_unknown;
   long     blocks_total;
   long     blocks_ok;
   long     blocks_partial;
   long     blocks_failed;
   long     retries;
   long     empty_blocks;
   datetime first_written;
   datetime last_written;
   int      rsi_ready_index;      // first bar index (1-based within the chain) with a valid RSI
   int      atr_ready_index;
};

struct YearBucket
{
   int      year;
   string   file;
   int      handle;
   long     rows;
   datetime first_time;
   datetime last_time;
};

//--- engine-exact recursive state (mirrors SReferenceRMA / SReferenceRSI) ---
struct RmaState { int count; double value; };

RmaState g_rma_up, g_rma_down;                 // RSI up/down (length = InpRsiPeriod)
RmaState g_rma_atr_tol, g_rma_atr_step, g_rma_atr_research;
double   g_rsi_prev_source = EMPTY_VALUE;
bool     g_have_prev_close  = false;
double   g_prev_close       = 0.0;
datetime g_prev_time        = 0;

//--- file handles / globals -----------------------------------------
ExporterStats g_st;
YearBucket    g_year;
string        g_symbol = "";
int           g_year_index_handle  = INVALID_HANDLE;
int           g_gap_handle         = INVALID_HANDLE;
int           g_blocks_handle      = INVALID_HANDLE;
long          g_requested_rows=0, g_reference_rows=0, g_warmup_rows=0;
int           g_probe_count=0;
string        g_probe_result="NOT_RUN";
int           g_progress_handle    = INVALID_HANDLE;
long          g_gap_rows           = 0;
int           g_digits             = 2;
double        g_point              = 0.01;
bool          g_real_volume_seen   = false;
string        g_status             = ST_COMPLETE;
string        g_status_reason      = "";
bool          g_maxbars_limited    = false;
bool          g_history_clipped    = false;
long          g_maxbars_setting    = 0;
datetime      g_actual_first       = 0;
long          g_reference_bars     = 0;
int           g_rsi_handle         = INVALID_HANDLE;
int           g_atr_handle         = INVALID_HANDLE;
datetime      g_run_start          = 0;

//+------------------------------------------------------------------+
//| formatting helpers                                               |
//+------------------------------------------------------------------+
string DText(const datetime t) { return (t > 0) ? TimeToString(t, TIME_DATE | TIME_SECONDS) : ""; }

string Num6(const double v)
{
   if(v == EMPTY_VALUE || !MathIsValidNumber(v)) return "";
   return DoubleToString(v, 6);
}

// Retain price precision independently of symbol display digits.
string Px(const double v) { return DoubleToString(v, EXPORT_PRICE_DECIMALS); }

string CsvQuote(const string s)
{
   string t = s;
   StringReplace(t, "\r", " ");
   StringReplace(t, "\n", " ");
   if(StringFind(t, ",") >= 0 || StringFind(t, "\"") >= 0)
   {
      StringReplace(t, "\"", "\"\"");
      return "\"" + t + "\"";
   }
   return t;
}

void MarkPartial(const string why)
{
   if(g_status == ST_COMPLETE) g_status = ST_PARTIAL;
   if(StringLen(g_status_reason) < 400) g_status_reason += (StringLen(g_status_reason) > 0 ? " | " : "") + why;
}

void MarkFailed(const string why)
{
   g_status = ST_FAILED;
   g_status_reason = why;
}

//+------------------------------------------------------------------+
//| engine-exact ta.rma (ReferenceRMAUpdate, L16678)                 |
//|   seed = arithmetic mean of the first `length` samples           |
//|   then value = alpha*sample + (1-alpha)*value, alpha = 1/length  |
//+------------------------------------------------------------------+
double RmaUpdate(RmaState &st, const double sample, const int length)
{
   if(length <= 0) return EMPTY_VALUE;
   if(st.count < length)
   {
      st.value += sample;
      st.count++;
      if(st.count < length) return EMPTY_VALUE;
      st.value /= (double)length;
   }
   else
   {
      double alpha = 1.0 / (double)length;
      st.value = alpha * sample + (1.0 - alpha) * st.value;
   }
   return st.value;
}

//+------------------------------------------------------------------+
//| engine-exact true range (L16713)                                 |
//+------------------------------------------------------------------+
double EngineTrueRange(const MqlRates &bar, const bool have_prev, const double prev_close)
{
   double tr = bar.high - bar.low;
   if(have_prev)
      tr = MathMax(tr, MathMax(MathAbs(bar.high - prev_close), MathAbs(bar.low - prev_close)));
   return tr;
}

//+------------------------------------------------------------------+
//| engine-exact RSI step (ReferenceRSIUpdate, L16696)                |
//+------------------------------------------------------------------+
double EngineRsiStep(const double source, const bool have_prev, const double previous)
{
   if(!have_prev) return EMPTY_VALUE;
   double change = source - previous;
   double up   = RmaUpdate(g_rma_up,   MathMax(change, 0.0),  InpRsiPeriod);
   double down = RmaUpdate(g_rma_down, MathMax(-change, 0.0), InpRsiPeriod);
   if(up == EMPTY_VALUE || down == EMPTY_VALUE) return EMPTY_VALUE;
   if(down == 0.0) return 100.0;
   if(up == 0.0)   return 0.0;
   return 100.0 - 100.0 / (1.0 + up / down);
}

//+------------------------------------------------------------------+
//| gap classification - HEURISTIC, never authoritative              |
//+------------------------------------------------------------------+
string ClassifyGap(const datetime prev, const datetime next, const long missing)
{
   // Broker server time is used, not UTC. The windows below are therefore
   // approximate by construction and are reported as such.
   MqlDateTime a, b;
   TimeToStruct(prev, a);
   TimeToStruct(next, b);
   // weekend: Friday >= 21:00  ->  Sunday <= 23:59 (typical XAUUSD venue clock)
   bool starts_friday_late = (a.day_of_week == 5 && a.hour >= 21);
   bool ends_sunday_evening = (b.day_of_week == 0);
   if(missing >= 1200 && starts_friday_late && (ends_sunday_evening || b.day_of_week==1) && missing<=4500)
   {
      g_st.gaps_weekend++;
      return "WEEKEND";
   }
   // holiday suspects: a long hole that lands on a well-known market holiday window.
   if(missing >= 600)
   {
      int m = b.mon, d = b.day;
      bool new_year  = (m == 1 && d <= 2);
      bool christmas = (m == 12 && d >= 24 && d <= 26);
      bool july4     = (m == 7 && d >= 3 && d <= 5);
      bool easter_w  = (m == 3 && d >= 25) || (m == 4 && d <= 2);
      if(new_year || christmas || july4 || easter_w)
      {
         g_st.gaps_holiday++;
         return "HOLIDAY_SUSPECTED";
      }
   }
   if(missing >= 600) { g_st.gaps_holiday++; return "LONG_HOLE_UNCLASSIFIED"; }
   g_st.gaps_unknown++;
   return "UNKNOWN_HOLE";
}

//+------------------------------------------------------------------+
//| symbol spec                                                      |
//+------------------------------------------------------------------+
bool WriteSymbolSpec(const string symbol)
{
   string path = InpOutDir + "\\" + symbol + "_SYMBOL.csv";
   int h = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) { MarkFailed("cannot open " + path); return false; }
   FileWrite(h, "field", "value");
   FileWrite(h, "exporter_version",        EXPORTER_VERSION);
   FileWrite(h, "export_server_time",      DText(TimeCurrent()));
   FileWrite(h, "terminal_build",          IntegerToString((long)TerminalInfoInteger(TERMINAL_BUILD)));
   FileWrite(h, "terminal_company",        CsvQuote(TerminalInfoString(TERMINAL_COMPANY)));
   FileWrite(h, "terminal_data_path",      CsvQuote(TerminalInfoString(TERMINAL_DATA_PATH)));
   FileWrite(h, "terminal_maxbars",        IntegerToString((long)TerminalInfoInteger(TERMINAL_MAXBARS)));
   FileWrite(h, "account_server",          CsvQuote(AccountInfoString(ACCOUNT_SERVER)));
   FileWrite(h, "account_number",          "not_exported");
   FileWrite(h, "symbol",                  CsvQuote(symbol));
   FileWrite(h, "symbol_description",      CsvQuote(SymbolInfoString(symbol, SYMBOL_DESCRIPTION)));
   FileWrite(h, "symbol_path",             CsvQuote(SymbolInfoString(symbol, SYMBOL_PATH)));
   FileWrite(h, "digits",                  IntegerToString(SymbolInfoInteger(symbol, SYMBOL_DIGITS)));
   FileWrite(h, "ohlc_decimal_places", IntegerToString(EXPORT_PRICE_DECIMALS));
   FileWrite(h, "reference_start_inclusive", DText(REFERENCE_START));
   FileWrite(h, "point",                   DoubleToString(SymbolInfoDouble(symbol, SYMBOL_POINT), 10));
   FileWrite(h, "trade_tick_size",         DoubleToString(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE), 10));
   FileWrite(h, "trade_tick_value",        DoubleToString(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE), 10));
   FileWrite(h, "trade_tick_value_profit", DoubleToString(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE_PROFIT), 10));
   FileWrite(h, "trade_tick_value_loss",   DoubleToString(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE_LOSS), 10));
   FileWrite(h, "trade_contract_size",     DoubleToString(SymbolInfoDouble(symbol, SYMBOL_TRADE_CONTRACT_SIZE), 4));
   FileWrite(h, "volume_min",              DoubleToString(SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN), 4));
   FileWrite(h, "volume_step",             DoubleToString(SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP), 4));
   FileWrite(h, "volume_max",              DoubleToString(SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX), 4));
   FileWrite(h, "stops_level_points",      IntegerToString(SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL)));
   FileWrite(h, "filling_mode_flags",      IntegerToString(SymbolInfoInteger(symbol, SYMBOL_FILLING_MODE)));
   FileWrite(h, "spread_float_flag",       IntegerToString(SymbolInfoInteger(symbol, SYMBOL_SPREAD_FLOAT)));
   FileWrite(h, "trade_mode",              IntegerToString(SymbolInfoInteger(symbol, SYMBOL_TRADE_MODE)));
   FileWrite(h, "m1_bars_in_series",       IntegerToString(Bars(symbol, TF)));
   FileWrite(h, "m1_series_firstdate",     DText((datetime)SeriesInfoInteger(symbol, TF, SERIES_FIRSTDATE)));
   FileWrite(h, "m1_series_lastbar",       DText((datetime)SeriesInfoInteger(symbol, TF, SERIES_LASTBAR_DATE)));
   FileWrite(h, "m1_series_synchronized",  IntegerToString(SeriesInfoInteger(symbol, TF, SERIES_SYNCHRONIZED)));
   FileWrite(h, "rsi_engine_method",       "ta.rma seed-mean alpha=1/" + IntegerToString(InpRsiPeriod) + " on close (ReferenceRSIUpdate L16696)");
   FileWrite(h, "atr_engine_method",       "ta.rma seed-mean on engine true range (L16713-16720)");
   FileWrite(h, "atr_tolerance_period",    IntegerToString(InpAtrTolerancePeriod));
   FileWrite(h, "atr_step_period",         IntegerToString(InpAtrStepPeriod));
   FileWrite(h, "atr_research_period",     IntegerToString(InpAtrResearchPeriod));
   FileWrite(h, "warmup_bars_requested",      IntegerToString(InpWarmupBars));
   FileWrite(h, "requested_from",          DText(InpFrom));
   FileWrite(h, "requested_to",            DText(InpTo));
   FileClose(h);
   PrintFormat("FAM_EXPORT|symbol_spec|%s", path);
   return true;
}

//+------------------------------------------------------------------+
//| year / gap / progress / status files                             |
//+------------------------------------------------------------------+
string YearPath(const string symbol, const int year)
{
   string label = InpWritePerYearFiles ? IntegerToString(year) : "ALL";
   return InpOutDir + "\\" + symbol + "_M1_" + label + ".csv";
}

bool CloseYear()
{
   if(g_year.handle != INVALID_HANDLE)
   {
      FileClose(g_year.handle);
      g_year.handle = INVALID_HANDLE;
      if(g_year_index_handle != INVALID_HANDLE)
         FileWrite(g_year_index_handle,
                   IntegerToString(g_year.year), CsvQuote(g_year.file),
                   IntegerToString(g_year.rows),
                   DText(g_year.first_time), DText(g_year.last_time));
      PrintFormat("FAM_EXPORT_YEAR|%s|rows=%s|first=%s|last=%s",
                  g_year.file, IntegerToString(g_year.rows),
                  DText(g_year.first_time), DText(g_year.last_time));
   }
   return true;
}

bool OpenYear(const int year)
{
   CloseYear();
   g_year.year       = year;
   g_year.file       = YearPath(g_symbol, year);
   g_year.rows       = 0;
   g_year.first_time = 0;
   g_year.last_time  = 0;
   g_year.handle     = FileOpen(g_year.file, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_year.handle == INVALID_HANDLE) { MarkFailed("cannot open " + g_year.file); return false; }
   FileWrite(g_year.handle,
             "time_server", "epoch", "open", "high", "low", "close",
             "tick_volume", "real_volume", "real_volume_available", "spread_points", "spread_price",
             "rsi_engine", "rsi_metaquotes",
             "atr14_engine", "atr_step_engine", "atr4_research_engine", "atr14_metaquotes",
             "in_requested_range", "warmup", "bar_complete",
             "hour", "minute", "dow",
             "is_gap_after_prev", "gap_minutes_before", "gap_kind", "chain_state", "mq_compare");
   return true;
}

bool OpenYearIndex(const string symbol)
{
   string path = InpOutDir + "\\" + symbol + "_M1_YEARS.csv";
   g_year_index_handle = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_year_index_handle == INVALID_HANDLE) { MarkFailed("cannot open " + path); return false; }
   FileWrite(g_year_index_handle, "year", "file", "rows", "first_candle", "last_candle");
   return true;
}

bool OpenGapFile(const string symbol)
{
   if(!InpWriteGapFile) return true;
   string path = InpOutDir + "\\" + symbol + "_M1_GAPS.csv";
   g_gap_handle = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_gap_handle == INVALID_HANDLE) { MarkFailed("cannot open " + path); return false; }
   FileWrite(g_gap_handle, "prev_time", "next_time", "missing_minutes", "gap_kind",
             "prev_close", "next_open", "price_jump", "jump_in_points");
   return true;
}

void WriteStatus()
{
   string path = InpOutDir + "\\" + g_symbol + "_M1_STATUS.csv";
   int h = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) { PrintFormat("FAM_EXPORT_FATAL|cannot write status file"); return; }
   FileWrite(h, "field", "value");
   FileWrite(h, "exporter_version",         EXPORTER_VERSION);
   FileWrite(h, "status",                   g_status);
   FileWrite(h, "status_reason",            CsvQuote(g_status_reason));
   FileWrite(h, "symbol",                   CsvQuote(g_symbol));
   FileWrite(h, "requested_from",           DText(InpFrom));
   FileWrite(h, "requested_to",             DText(InpTo));
   FileWrite(h, "actual_first_written",     DText(g_st.first_written));
   FileWrite(h, "actual_last_written",      DText(g_st.last_written));
   FileWrite(h, "rows_written",             IntegerToString(g_st.rows_written));
   FileWrite(h, "requested_rows", IntegerToString(g_requested_rows));
   FileWrite(h, "reference_rows", IntegerToString(g_reference_rows));
   FileWrite(h, "backtest_end_exclusive", DText(InpBacktestEnd));
   FileWrite(h, "reference_start_inclusive", DText(REFERENCE_START));
   FileWrite(h, "ohlc_decimal_places", IntegerToString(EXPORT_PRICE_DECIMALS));
   FileWrite(h, "actual_warmup_rows", IntegerToString(g_warmup_rows));
   FileWrite(h, "probe_count", IntegerToString(g_probe_count));
   FileWrite(h, "probe_result", g_probe_result);
   FileWrite(h, "reference_bars_input",     IntegerToString(InpReferenceBars));
   FileWrite(h, "row_count_delta_vs_reference", IntegerToString(g_reference_rows - InpReferenceBars));
   FileWrite(h, "row_count_equal_to_reference", (g_reference_rows == InpReferenceBars ? "YES" : "NO"));
   FileWrite(h, "count_equality_is_not_proof",
             "Equal row counts do not prove equal data. Only a bar-by-bar comparison can.");
   FileWrite(h, "terminal_maxbars",         IntegerToString(g_maxbars_setting));
   FileWrite(h, "maxbars_limited",          (g_maxbars_limited ? "YES" : "NO"));
   FileWrite(h, "history_clipped",          (g_history_clipped ? "YES" : "NO"));
   FileWrite(h, "series_firstdate",         DText(g_actual_first));
   FileWrite(h, "blocks_total",             IntegerToString(g_st.blocks_total));
   FileWrite(h, "blocks_ok",                IntegerToString(g_st.blocks_ok));
   FileWrite(h, "blocks_partial",           IntegerToString(g_st.blocks_partial));
   FileWrite(h, "blocks_failed",            IntegerToString(g_st.blocks_failed));
   FileWrite(h, "empty_blocks",             IntegerToString(g_st.empty_blocks));
   FileWrite(h, "copy_retries",             IntegerToString(g_st.retries));
   FileWrite(h, "duplicate_times",          IntegerToString(g_st.dup_times));
   FileWrite(h, "non_monotonic_times",      IntegerToString(g_st.non_monotonic));
   FileWrite(h, "skipped_incomplete_bars",  IntegerToString(g_st.rows_skipped_incomplete));
   FileWrite(h, "skipped_outside_range",    IntegerToString(g_st.rows_skipped_outside));
   FileWrite(h, "bad_ohlc_bars",            IntegerToString(g_st.bad_ohlc));
   FileWrite(h, "flat_bars",                IntegerToString(g_st.flat_bars));
   FileWrite(h, "zero_tick_volume_bars",    IntegerToString(g_st.zero_tick_volume));
   FileWrite(h, "real_volume_available",    (g_real_volume_seen ? "YES" : "NO"));
   FileWrite(h, "rsi_engine_first_valid_bar_index", IntegerToString(g_st.rsi_ready_index));
   FileWrite(h, "atr_engine_first_valid_bar_index", IntegerToString(g_st.atr_ready_index));
   FileWrite(h, "warmup_bars_requested",       IntegerToString(InpWarmupBars));
   FileWrite(h, "gaps",                     IntegerToString(g_st.gaps));
   FileWrite(h, "gap_minutes_total",        IntegerToString(g_st.gap_minutes));
   FileWrite(h, "gap_weekend",              IntegerToString(g_st.gaps_weekend));
   FileWrite(h, "gap_holiday_suspected",    IntegerToString(g_st.gaps_holiday));
   FileWrite(h, "gap_unknown",              IntegerToString(g_st.gaps_unknown));
   FileWrite(h, "gap_log_rows",             IntegerToString(g_gap_rows));
   FileWrite(h, "complete_definition",
             CsvQuote("COMPLETE only if no failed block, no empty block, each requested year written, exact January probe, reference count match, valid OHLC and no failures; source parity unverified."));
   FileWrite(h, "compile_status",           "NOT_TESTED - no MetaEditor in the research environment");
   FileWrite(h, "runtime_status",           "NOT_TESTED - no MT5 terminal in the research environment");
   FileClose(h);
   PrintFormat("FAM_EXPORT_STATUS|%s|%s|rows=%s", g_status, g_status_reason,
               IntegerToString(g_st.rows_written));
   PrintFormat("FAM_EXPORT|status_file|%s", path);
}

//+------------------------------------------------------------------+
//| preflight                                                        |
//+------------------------------------------------------------------+

datetime NextMonth(datetime t)
{
   MqlDateTime m;
   TimeToStruct(t,m);
   m.day=1; m.hour=0; m.min=0; m.sec=0;
   m.mon++;
   if(m.mon>12) { m.mon=1; m.year++; }
   return StructToTime(m);
}

// Date-based requests only; never clamp to the initially materialized series.
// Two identical positive responses are a stability check, not proof of completeness.
int ReadRange(datetime lo, datetime hi, MqlRates &rates[], bool &stable, int expected=-1)
{
   stable=false;
   int prior=-1; datetime first=0,last=0;
   ArraySetAsSeries(rates,false);
   int got=-1;
   for(int a=0; a<InpProbeAttempts && !IsStopped(); a++)
   {
      ResetLastError();
      got=CopyRates(g_symbol,TF,lo,hi,rates);
      int e=GetLastError();
      if(got>0)
      {
         bool same=(got==prior && first==rates[0].time && last==rates[got-1].time);
         if(same && (expected<0 || got==expected) &&
            SeriesInfoInteger(g_symbol,TF,SERIES_SYNCHRONIZED)==1)
         { stable=true; return got; }
         prior=got; first=rates[0].time; last=rates[got-1].time;
      }
      PrintFormat("FAM_V13_RANGE|%s|%s|got=%d|error=%d|try=%d",DText(lo),DText(hi),got,e,a+1);
      g_st.retries++;
      if(a+1<InpProbeAttempts) Sleep(InpRetrySleepMs);
   }
   return got;
}

// CopyBuffer by time, only publish comparison if the timestamps match the OHLC block.
bool CompareBuffer(int handle,datetime lo,datetime hi,MqlRates &rates[],int n,double &out[])
{
   if(handle==INVALID_HANDLE || BarsCalculated(handle)<=0) return false;
   datetime times[];
   ArraySetAsSeries(times,false);
   ArraySetAsSeries(out,false);
   if(CopyTime(g_symbol,TF,lo,hi,times)!=n) return false;
   for(int j=0;j<n;j++) if(times[j]!=rates[j].time) return false;
   if(CopyBuffer(handle,0,lo,hi,out)!=n) return false;
   if(CopyTime(g_symbol,TF,lo,hi,times)!=n) return false;
   for(int j=0;j<n;j++) if(times[j]!=rates[j].time) return false;
   return true;
}

bool WriteBar(const MqlRates &r,double mq_rsi,double mq_atr,string mq_state)
{
   datetime t=r.time;
   if(g_have_prev_close && t<=g_prev_time)
   {
      if(t==g_prev_time) g_st.dup_times++; else g_st.non_monotonic++;
      MarkFailed("duplicate or nonmonotonic timestamp");
      return false;
   }
   if(r.low<=0 || r.high<r.low || r.high<r.open || r.high<r.close ||
      r.low>r.open || r.low>r.close)
   { g_st.bad_ohlc++; MarkFailed("invalid OHLC"); return false; }
   if(t+BAR_SECONDS>TimeCurrent())
   { g_st.rows_skipped_incomplete++; MarkPartial("unclosed bar skipped"); return true; }

   string gap_kind="";
   long gap_min=0;
   if(g_have_prev_close && t>g_prev_time+BAR_SECONDS)
   {
      gap_min=(long)((t-g_prev_time)/BAR_SECONDS)-1;
      gap_kind=ClassifyGap(g_prev_time,t,gap_min);
      g_st.gaps++; g_st.gap_minutes+=gap_min;
      if(g_gap_handle!=INVALID_HANDLE && g_gap_rows<InpMaxGapLogRows)
      {
         if(FileWrite(g_gap_handle,DText(g_prev_time),DText(t),IntegerToString(gap_min),gap_kind,
            Px(g_prev_close),Px(r.open),Px(r.open-g_prev_close),
            IntegerToString((long)MathRound((r.open-g_prev_close)/g_point)))==0)
         { MarkFailed("gap write failed"); return false; }
         g_gap_rows++;
      }
      else if(InpWriteGapFile) MarkPartial("gap log truncated");
   }
   // Gap labels are heuristic. Preserve the reference recurrence on observed bars;
   // AFTER_GAP is an uncertainty marker, not a fabricated reset.
   string chain_state=!g_have_prev_close ? "SEEDED" :
      ((gap_kind=="UNKNOWN_HOLE" || gap_kind=="LONG_HOLE_UNCLASSIFIED") ? "AFTER_GAP" : "CONTINUOUS");
   double tr=EngineTrueRange(r,g_have_prev_close,g_prev_close);
   double a1=RmaUpdate(g_rma_atr_tol,tr,InpAtrTolerancePeriod);
   double a2=RmaUpdate(g_rma_atr_step,tr,InpAtrStepPeriod);
   double a3=RmaUpdate(g_rma_atr_research,tr,InpAtrResearchPeriod);
   double rs=EngineRsiStep(r.close,g_have_prev_close,g_rsi_prev_source);
   if(rs!=EMPTY_VALUE && g_st.rsi_ready_index==0) g_st.rsi_ready_index=(int)g_st.rows_written+1;
   if(a1!=EMPTY_VALUE && g_st.atr_ready_index==0) g_st.atr_ready_index=(int)g_st.rows_written+1;
   MqlDateTime st; TimeToStruct(t,st);
   if(g_year.handle==INVALID_HANDLE || (InpWritePerYearFiles && st.year!=g_year.year))
      if(!OpenYear(st.year)) return false;
   bool warm=(t<InpFrom);
   if(FileWrite(g_year.handle,DText(t),IntegerToString((long)t),Px(r.open),Px(r.high),Px(r.low),Px(r.close),
       IntegerToString(r.tick_volume),IntegerToString(r.real_volume),(r.real_volume>0?"YES":"NO"),
       IntegerToString(r.spread),Px(r.spread*g_point),Num6(rs),Num6(mq_rsi),Num6(a1),Num6(a2),Num6(a3),Num6(mq_atr),
       (warm?"FALSE":"TRUE"),(warm?"TRUE":"FALSE"),"TRUE",
       IntegerToString(st.hour),IntegerToString(st.min),IntegerToString(st.day_of_week),
       (gap_kind!=""?"TRUE":"FALSE"),IntegerToString(gap_min),gap_kind,chain_state,mq_state)==0)
   { MarkFailed("bar write failed"); return false; }
   g_year.rows++; g_st.rows_written++;
   if(g_year.first_time==0) g_year.first_time=t;
   g_year.last_time=t;
   if(g_st.first_written==0) g_st.first_written=t;
   g_st.last_written=t;
   if(warm) g_warmup_rows++;
   else { g_requested_rows++; if(t>=REFERENCE_START && t<InpBacktestEnd) g_reference_rows++; }
   if(r.open==r.high && r.high==r.low && r.low==r.close) g_st.flat_bars++;
   if(r.tick_volume==0) g_st.zero_tick_volume++;
   if(r.real_volume>0) g_real_volume_seen=true;
   g_prev_close=r.close; g_rsi_prev_source=r.close; g_have_prev_close=true; g_prev_time=t;
   return true;
}

bool RunBlock(datetime lo,datetime hi,bool warm)
{
   g_st.blocks_total++;
   MqlRates rates[]; bool stable=false;
   int n=ReadRange(lo,hi,rates,stable);
   long before=g_st.rows_written;
   string state="OK";
   datetime first=0,last=0;
   if(n<=0 || !stable)
   {
      state=(n<=0?"EMPTY":"UNSTABLE");
      g_st.blocks_failed++;
      if(n<=0) g_st.empty_blocks++;
      // Warm-up may not exist; this does not authorize inventing any history.
      MarkPartial(warm?"warmup unavailable or unstable":"requested block unavailable or unstable");
   }
   if(n>0)
   {
      first=rates[0].time; last=rates[n-1].time;
      double mr[],ma[];
      bool rok=InpExportMetaquotes && CompareBuffer(g_rsi_handle,lo,hi,rates,n,mr);
      bool aok=InpExportMetaquotes && CompareBuffer(g_atr_handle,lo,hi,rates,n,ma);
      int start=warm?MathMax(0,n-InpWarmupBars):0;
      for(int j=start;j<n && !IsStopped();j++)
      {
         if(rates[j].time<lo || rates[j].time>hi) { MarkFailed("range violation"); break; }
         double rv=rok?mr[j]:EMPTY_VALUE;
         double av=aok?ma[j]:EMPTY_VALUE;
         bool rvalid=(rv!=EMPTY_VALUE && MathIsValidNumber(rv));
         bool avalid=(av!=EMPTY_VALUE && MathIsValidNumber(av));
         string mqs=!InpExportMetaquotes?"MISSING":(rvalid && avalid?"OK":(rvalid || avalid?"SHORT":"MISSING"));
         if(!WriteBar(rates[j],rv,av,mqs)) break;
      }
   }
   if(g_status==ST_FAILED || IsStopped()) state="FAILED";
   if(state=="OK") g_st.blocks_ok++;
   if(FileWrite(g_blocks_handle,warm?"WARMUP":"REQUEST",DText(lo),DText(hi),IntegerToString(n),
       IntegerToString(g_st.rows_written-before),DText(first),DText(last),state)==0)
      MarkFailed("block manifest write failed");
   FileFlush(g_blocks_handle);
   if(g_year.handle!=INVALID_HANDLE) FileFlush(g_year.handle);
   PrintFormat("FAM_V13_BLOCK|%s|%s|read=%d|written=%s|%s",DText(lo),DText(hi),n,
      IntegerToString(g_st.rows_written-before),state);
   return g_status!=ST_FAILED && !IsStopped();
}

void OnStart()
{
   g_year.handle=INVALID_HANDLE;
   g_symbol=StringLen(InpSymbol)>0?InpSymbol:_Symbol;
   // Refuse overwrite of a previous export, including incomplete runs.
   if(FileIsExist(InpOutDir+"\\"+g_symbol+"_M1_STATUS.csv") || FileIsExist(InpOutDir+"\\"+g_symbol+"_M1_BLOCKS.csv") || !FolderCreate(InpOutDir))
   {
      Print("FAM_V13_FATAL|Choose a new output directory (FolderCreate failed): ",InpOutDir);
      return;
   }
   g_maxbars_setting=TerminalInfoInteger(TERMINAL_MAXBARS);
   bool pilot=(InpTo==D'2014.01.31 23:59' && InpBacktestEnd==D'2014.02.01 00:00' && InpReferenceBars==28585);
   bool full=(InpTo==D'2026.08.21 23:59' && InpBacktestEnd==D'2026.08.21 00:00' && InpReferenceBars==4131559);
   if(InpFrom!=D'2014.01.01 00:00' || (!pilot && !full) ||
      InpProbeAttempts<2 || InpProbeAttempts>60 || InpRetrySleepMs<100 ||
      InpWarmupBars<0 || InpWarmupBars>50000 ||
      InpRsiPeriod!=14 || InpAtrTolerancePeriod!=14 || InpAtrStepPeriod!=14 ||
      InpAtrResearchPeriod!=4 || !InpWritePerYearFiles || !InpWriteGapFile)
   { MarkFailed("invalid or non-reference inputs"); WriteStatus(); return; }
   if(!SymbolSelect(g_symbol,true) || !SymbolInfoInteger(g_symbol,SYMBOL_CUSTOM))
   { MarkFailed("local custom symbol required"); WriteStatus(); return; }
   g_digits=(int)SymbolInfoInteger(g_symbol,SYMBOL_DIGITS);
   g_point=SymbolInfoDouble(g_symbol,SYMBOL_POINT);
   if(g_point<=0) { MarkFailed("invalid symbol point"); WriteStatus(); return; }
   if(g_maxbars_setting<5000000)
   { g_maxbars_limited=true; MarkFailed("raise Max bars in chart above 5 million"); WriteStatus(); return; }

   MqlRates probe[]; bool stable=false;
   g_probe_count=ReadRange(D'2014.01.01 00:00',D'2014.02.01 15:18',probe,stable,30024);
   g_probe_result=(stable && g_probe_count==30024)?"PASS":"SHORT_OR_UNSTABLE";
   ArrayFree(probe);
   g_actual_first=(datetime)SeriesInfoInteger(g_symbol,TF,SERIES_FIRSTDATE);
   if(g_probe_result!="PASS")
   { g_history_clipped=true; MarkFailed("January 2014 probe failed"); WriteStatus(); return; }
   if(!WriteSymbolSpec(g_symbol) || !OpenYearIndex(g_symbol) || !OpenGapFile(g_symbol))
   { WriteStatus(); return; }
   g_blocks_handle=FileOpen(InpOutDir+"\\"+g_symbol+"_M1_BLOCKS.csv",FILE_WRITE|FILE_CSV|FILE_ANSI,',');
   if(g_blocks_handle==INVALID_HANDLE) { MarkFailed("cannot open block manifest"); WriteStatus(); return; }
   FileWrite(g_blocks_handle,"kind","from","to","bars_read","rows_written","first_read","last_read","status");
   if(InpExportMetaquotes)
   {
      g_rsi_handle=iRSI(g_symbol,TF,InpRsiPeriod,PRICE_CLOSE);
      g_atr_handle=iATR(g_symbol,TF,InpAtrTolerancePeriod);
   }
   // Up to 120 calendar days before the start, retain the newest N existing bars.
   if(InpWarmupBars>0)
   {
      RunBlock(InpFrom-120*86400,InpFrom-1,true);
      if(g_warmup_rows<InpWarmupBars) MarkPartial("warmup shorter than requested");
   }
   datetime lo=InpFrom;
   while(lo<=InpTo && !IsStopped() && g_status!=ST_FAILED)
   {
      datetime next=NextMonth(lo);
      datetime hi=(next-1<InpTo?next-1:InpTo);
      if(!RunBlock(lo,hi,false)) break;
      lo=next;
   }
   if(IsStopped()) MarkFailed("interrupted");
   if(g_requested_rows<=0) MarkFailed("no requested rows");
   if(g_reference_rows!=InpReferenceBars) { MarkPartial("reference count differs; source parity unverified"); }
   CloseYear();
   if(g_year_index_handle!=INVALID_HANDLE) FileClose(g_year_index_handle);
   if(g_gap_handle!=INVALID_HANDLE) FileClose(g_gap_handle);
   FileClose(g_blocks_handle);
   if(g_rsi_handle!=INVALID_HANDLE) IndicatorRelease(g_rsi_handle);
   if(g_atr_handle!=INVALID_HANDLE) IndicatorRelease(g_atr_handle);
   WriteStatus();
}
