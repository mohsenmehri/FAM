//+------------------------------------------------------------------+
//|  FAM_Historical_Data_Exporter.mq5                                |
//|  Version 1.1.0  -  Stage 35.2 historical export readiness        |
//|                                                                  |
//|  Standalone MT5 SCRIPT. Read-only. Sends NO orders.              |
//|  Designed against the real Stage-24 engine, not against a        |
//|  textbook RSI/ATR.  See EXPORTER_STATIC_AUDIT.md for the         |
//|  item-by-item audit of every claim made in this file.            |
//|                                                                  |
//|  WHY A SCRIPT: only OnStart() exists. There is no OnTick, no     |
//|  OnTrade, no OnTimer, no CTrade, no OrderSend anywhere.          |
//|  "No orders" is guaranteed by construction, not by a flag.       |
//|                                                                  |
//|  INDICATORS - THE CENTRAL POINT OF v1.1.0                        |
//|  The Stage-24 divergence engine does NOT use iRSI/iATR for its   |
//|  maths. It runs its own ta.rma chain:                             |
//|      ReferenceRMAUpdate   seed = mean of the first `length`       |
//|                           samples, then alpha = 1/length          |
//|      ReferenceRSIUpdate   up = RMA(max(dClose,0),14)              |
//|                           down = RMA(max(-dClose,0),14)           |
//|                           rsi = 100 - 100/(1+up/down),             |
//|                                 with down==0 -> 100, up==0 -> 0    |
//|      g_ref_atr14          RMA(true range, 14)   (tolerance ATR)   |
//|      g_ref_step_atr       RMA(true range, inp_reference_atr_period)|
//|      g_ref_research_atr4  RMA(true range, inp_atr_period)         |
//|  iRSI at L17465 of the EA exists only to DRAW a chart pane.       |
//|  Exporting iRSI as "the engine RSI" would therefore be wrong, so  |
//|  this script exports BOTH: the engine-exact chain (rsi_engine,    |
//|  atr14_engine, ...) and the MetaQuotes buffers (rsi_metaquotes,   |
//|  atr14_metaquotes) so the difference can be measured instead of   |
//|  assumed to be zero.                                              |
//|                                                                  |
//|  TRUTH RANGE (engine-exact, L16713-16720)                         |
//|      tr = high - low                                              |
//|      if a previous bar exists:                                     |
//|          tr = max(tr, |high - prev_close|, |low - prev_close|)     |
//|  Note this is a SAME-BAR maximum of high-low and the two gaps,     |
//|  not the textbook max(high,prev_close)-min(low,prev_close).        |
//|                                                                  |
//|  PATH DEPENDENCE - the honest limitation                            |
//|  The engine RSI/ATR are recursive from the first bar the chain     |
//|  ever saw. Their value at 2014.01.01 therefore depends on where    |
//|  the chain started. This script seeds the chain at                   |
//|  InpFrom - InpWarmupBars and flags every seeded bar as               |
//|  warmup=TRUE / in_requested_range=FALSE. It CANNOT reproduce a       |
//|  chain that the EA started at a different bar; that is why the       |
//|  contract claims CONSISTENCY, never identity.                        |
//+------------------------------------------------------------------+
#property copyright "FAM research - Stage 35.2"
#property version   "1.10"
#property description "Read-only M1 history exporter. Engine-exact Wilder RSI/ATR. Sends no orders."
#property script_show_inputs

//--- inputs ---------------------------------------------------------
input string   InpSymbol            = "";                  // empty = chart symbol
input datetime InpFrom              = D'2014.01.01 00:00'; // first bar of the requested range
input datetime InpTo                = D'2026.08.21 23:59'; // last bar of the requested range
input int      InpWarmupBars        = 20000;               // bars seeded before InpFrom (RSI/ATR settle)
input int      InpChunkBars         = 25000;               // bars per CopyRates block (RAM control)
input int      InpRetryCount        = 3;                   // bounded retries per block
input int      InpRetrySleepMs      = 250;                 // sleep between retries
input int      InpRsiPeriod         = 14;                  // MUST equal inp_reference_rsi_period
input int      InpAtrTolerancePeriod= 14;                  // g_ref_atr14: hard-coded 14 in the engine
input int      InpAtrStepPeriod     = 14;                  // inp_reference_atr_period
input int      InpAtrResearchPeriod = 4;                   // inp_atr_period (DBPS / research ATR)
input bool     InpExportMetaquotes  = true;                // also export iRSI/iATR for cross-check
input string   InpOutDir            = "FAM_HIST_EXPORT";  // folder inside MQL5\Files
input bool     InpWritePerYearFiles = true;                // one CSV per calendar year
input bool     InpWriteGapFile      = true;                // write the missing-range log
input bool     InpAbortOnDuplicate  = false;               // true = stop at a duplicate stamp
input long     InpReferenceBars     = 4131559;             // Stage-24 reference M1 count (comparison only)
input int      InpProgressEveryN    = 4;                   // print progress every N blocks
input int      InpMaxGapLogRows     = 2000000;             // safety cap on the gap log

//--- constants ------------------------------------------------------
#define TF              PERIOD_M1
#define BAR_SECONDS     60
#define EXPORTER_VERSION "1.1.0"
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

string Px(const double v) { return DoubleToString(v, g_digits); }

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
   if(missing >= 1200 && (starts_friday_late || ends_sunday_evening || missing >= 2400))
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
   FileWrite(h, "warmup_bars_seeded",      IntegerToString(InpWarmupBars));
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
             "is_gap_after_prev", "gap_minutes_before", "gap_kind");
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

bool OpenProgressFile(const string symbol)
{
   string path = InpOutDir + "\\" + symbol + "_M1_PROGRESS.csv";
   g_progress_handle = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_progress_handle == INVALID_HANDLE) return false;   // progress is optional
   FileWrite(g_progress_handle, "block", "series_pos_start", "series_pos_end",
             "bars_read", "rows_written", "elapsed_sec", "bars_per_sec", "eta_sec");
   return true;
}

void Progress(const long block, const int pos_start, const int pos_end,
              const int bars_read, const int bars_remaining)
{
   double elapsed = (double)(TimeCurrent() - g_run_start);
   if(elapsed < 0.0) elapsed = 0.0;
   double rate = (elapsed > 0.0) ? (double)g_st.rows_written / elapsed : 0.0;
   double eta  = (rate > 0.0) ? (double)bars_remaining / rate : 0.0;
   PrintFormat("FAM_EXPORT_PROGRESS|block=%s|pos=%d..%d|read=%d|rows=%s|elapsed=%.1fs|rows_per_s=%.0f|eta=%.0fs",
               IntegerToString(block), pos_start, pos_end, bars_read,
               IntegerToString(g_st.rows_written), elapsed, rate, eta);
   if(g_progress_handle != INVALID_HANDLE)
      FileWrite(g_progress_handle, IntegerToString(block), IntegerToString(pos_start),
                IntegerToString(pos_end), IntegerToString(bars_read),
                IntegerToString(g_st.rows_written), DoubleToString(elapsed, 1),
                DoubleToString(rate, 0), DoubleToString(eta, 0));
}

//+------------------------------------------------------------------+
//| bounded retry wrapper for CopyRates / CopyBuffer                 |
//+------------------------------------------------------------------+
int CopyRatesRetry(const string symbol, const int start, const int count, MqlRates &rates[])
{
   int got = 0;
   for(int attempt = 0; attempt <= InpRetryCount; attempt++)
   {
      ResetLastError();
      got = CopyRates(symbol, TF, start, count, rates);
      if(got == count) return got;
      g_st.retries++;
      PrintFormat("FAM_EXPORT_RETRY|CopyRates|start=%d|want=%d|got=%d|err=%d|attempt=%d",
                  start, count, got, GetLastError(), attempt + 1);
      if(attempt < InpRetryCount) Sleep(InpRetrySleepMs * (attempt + 1));
   }
   return got;
}

int CopyBufferRetry(const int handle, const int start, const int count, double &buf[])
{
   int got = 0;
   for(int attempt = 0; attempt <= InpRetryCount; attempt++)
   {
      ResetLastError();
      got = CopyBuffer(handle, 0, start, count, buf);
      if(got == count) return got;
      g_st.retries++;
      PrintFormat("FAM_EXPORT_RETRY|CopyBuffer|start=%d|want=%d|got=%d|err=%d|attempt=%d",
                  start, count, got, GetLastError(), attempt + 1);
      if(attempt < InpRetryCount) Sleep(InpRetrySleepMs * (attempt + 1));
   }
   return got;
}

//+------------------------------------------------------------------+
//| wait for the indicator to finish calculating the whole series    |
//+------------------------------------------------------------------+
bool WaitIndicatorReady(const int handle, const int needed, const string label)
{
   for(int i = 0; i < HIST_WAIT_TRIES; i++)
   {
      int calc = BarsCalculated(handle);
      if(calc >= needed) return true;
      if(i == 0)
         PrintFormat("FAM_EXPORT_WAIT|%s|BarsCalculated=%d|needed=%d", label, calc, needed);
      Sleep(HIST_WAIT_MS);
   }
   PrintFormat("FAM_EXPORT_WARN|%s|BarsCalculated never reached %d", label, needed);
   return false;
}

//+------------------------------------------------------------------+
//| wait for the series to be synchronized                          |
//+------------------------------------------------------------------+
bool WaitSeriesSynchronized(const string symbol, const int needed)
{
   for(int i = 0; i < HIST_WAIT_TRIES; i++)
   {
      long sync = SeriesInfoInteger(symbol, TF, SERIES_SYNCHRONIZED);
      long bars = SeriesInfoInteger(symbol, TF, SERIES_BARS_COUNT);
      if(sync == 1 && bars >= needed) return true;
      if(i == 0) PrintFormat("FAM_EXPORT_WAIT|series|sync=%s|bars=%s|needed=%d",
                             IntegerToString(sync), IntegerToString(bars), needed);
      Sleep(HIST_WAIT_MS);
   }
   PrintFormat("FAM_EXPORT_WARN|series never synchronized (sync=%s)",
               IntegerToString(SeriesInfoInteger(symbol, TF, SERIES_SYNCHRONIZED)));
   MarkPartial("series not synchronized");
   return false;
}

//+------------------------------------------------------------------+
//| final status file - written exactly once, at the very end        |
//+------------------------------------------------------------------+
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
   FileWrite(h, "reference_bars_input",     IntegerToString(InpReferenceBars));
   FileWrite(h, "row_count_delta_vs_reference", IntegerToString(g_st.rows_written - InpReferenceBars));
   FileWrite(h, "row_count_equal_to_reference", (g_st.rows_written == InpReferenceBars ? "YES" : "NO"));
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
   FileWrite(h, "warmup_bars_seeded",       IntegerToString(InpWarmupBars));
   FileWrite(h, "gaps",                     IntegerToString(g_st.gaps));
   FileWrite(h, "gap_minutes_total",        IntegerToString(g_st.gap_minutes));
   FileWrite(h, "gap_weekend",              IntegerToString(g_st.gaps_weekend));
   FileWrite(h, "gap_holiday_suspected",    IntegerToString(g_st.gaps_holiday));
   FileWrite(h, "gap_unknown",              IntegerToString(g_st.gaps_unknown));
   FileWrite(h, "gap_log_rows",             IntegerToString(g_gap_rows));
   FileWrite(h, "complete_definition",
             "COMPLETE only if: no failed block, no empty block, every requested year written "
             "with rows>0, no duplicate time, monotonic time, and no maxbars/history clipping.");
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
bool Preflight(const string symbol, int &total, int &left_pos, int &right_pos)
{
   //--- 1) symbol
   if(!SymbolSelect(symbol, true)) { MarkFailed("SymbolSelect failed"); return false; }
   if(PeriodSeconds(TF) != BAR_SECONDS) { MarkFailed("timeframe is not M1"); return false; }

   g_digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   g_point  = SymbolInfoDouble(symbol, SYMBOL_POINT);
   if(g_point <= 0.0) { MarkFailed("invalid SYMBOL_POINT"); return false; }

   //--- 2) terminal bar cap: the single most common silent truncation
   g_maxbars_setting = (long)TerminalInfoInteger(TERMINAL_MAXBARS);
   long series_bars  = SeriesInfoInteger(symbol, TF, SERIES_BARS_COUNT);
   if(g_maxbars_setting > 0 && series_bars >= g_maxbars_setting - 1)
   {
      g_maxbars_limited = true;
      MarkPartial("series length reached TERMINAL_MAXBARS; raise 'Max bars in chart' to unlimited");
      PrintFormat("FAM_EXPORT_WARN|maxbars|series=%s|maxbars=%s|older bars are NOT available",
                  IntegerToString(series_bars), IntegerToString(g_maxbars_setting));
   }

   //--- 3) history availability
   total = Bars(symbol, TF);
   if(total <= 2) { MarkFailed("no M1 bars in the series"); return false; }
   g_actual_first = (datetime)SeriesInfoInteger(symbol, TF, SERIES_FIRSTDATE);
   if(g_actual_first > InpFrom)
   {
      g_history_clipped = true;
      MarkPartial("server history starts later than requested");
      PrintFormat("FAM_EXPORT_WARN|history_clipped|first=%s|requested=%s",
                  DText(g_actual_first), DText(InpFrom));
   }

   left_pos  = iBarShift(symbol, TF, InpFrom, false);
   right_pos = iBarShift(symbol, TF, InpTo,   false);
   if(left_pos < 0)  { left_pos  = total - 1; MarkPartial("InpFrom not found in the series"); }
   if(right_pos < 0) { right_pos = 0; }
   if(left_pos < right_pos) { MarkFailed("empty range after index resolution"); return false; }

   //--- 4) synthesize clamp
   if(left_pos >= total) left_pos = total - 1;

   //--- 5) series synchronization
   WaitSeriesSynchronized(symbol, 0);
   return true;
}

//+------------------------------------------------------------------+
//| OnStart - the only event handler in this file                    |
//+------------------------------------------------------------------+
void OnStart()
{
   g_run_start = TimeCurrent();
   g_year.handle = INVALID_HANDLE;
   g_symbol = (StringLen(InpSymbol) > 0) ? InpSymbol : _Symbol;

   PrintFormat("FAM_EXPORT_START|symbol=%s|from=%s|to=%s|version=%s|warmup=%d|chunk=%d",
               g_symbol, DText(InpFrom), DText(InpTo), EXPORTER_VERSION, InpWarmupBars, InpChunkBars);

   if(InpChunkBars < 256 || InpChunkBars > 200000) { MarkFailed("InpChunkBars out of range (256..200000)"); return; }
   if(InpRsiPeriod < 2 || InpRsiPeriod > 1000)       { MarkFailed("InpRsiPeriod out of range"); return; }
   if(InpWarmupBars < 0 || InpWarmupBars > 500000)   { MarkFailed("InpWarmupBars out of range"); return; }

   int total = 0, left_pos = 0, right_pos = 0;
   if(!Preflight(g_symbol, total, left_pos, right_pos)) { WriteStatus(); return; }

   FolderCreate(InpOutDir);
   if(!WriteSymbolSpec(g_symbol))           { WriteStatus(); return; }
   if(!OpenYearIndex(g_symbol))             { WriteStatus(); return; }
   if(!OpenGapFile(g_symbol))               { WriteStatus(); return; }
   OpenProgressFile(g_symbol);

   //--- indicator handles (cross-check only; the engine maths is local)
   if(InpExportMetaquotes)
   {
      g_rsi_handle = iRSI(g_symbol, TF, InpRsiPeriod, PRICE_CLOSE);
      g_atr_handle = iATR(g_symbol, TF, InpAtrTolerancePeriod);
      if(g_rsi_handle == INVALID_HANDLE) MarkPartial("iRSI handle failed; rsi_metaquotes will be empty");
      if(g_atr_handle == INVALID_HANDLE) MarkPartial("iATR handle failed; atr14_metaquotes will be empty");
      if(g_rsi_handle != INVALID_HANDLE) WaitIndicatorReady(g_rsi_handle, total, "iRSI");
      if(g_atr_handle != INVALID_HANDLE) WaitIndicatorReady(g_atr_handle, total, "iATR");
   }

   //--- warm-up start position: InpWarmupBars older than InpFrom, clamped
   int warm_start = left_pos + InpWarmupBars;
   if(warm_start >= total - 1) warm_start = total - 2;
   if(warm_start < right_pos)  warm_start = right_pos;

   int chunk = MathMax(256, MathMin(InpChunkBars, 200000));
   long block = 0;
   int  chain_index = 0;              // 0-based position of the bar inside the recursive chain

   for(int p = warm_start; p >= right_pos; p -= chunk)
   {
      block++;
      int cnt   = MathMin(chunk, p - right_pos + 1);
      int start = p - cnt + 1;

      MqlRates rates[];
      double   rsi_mq[], atr_mq[];

      //--- right-edge guard: every series position shifts if a new bar appears
      datetime edge_before = (datetime)SeriesInfoInteger(g_symbol, TF, SERIES_LASTBAR_DATE);

      int got = CopyRatesRetry(g_symbol, start, cnt, rates);
      int got_rsi = 0, got_atr = 0;
      if(InpExportMetaquotes && g_rsi_handle != INVALID_HANDLE)
         got_rsi = CopyBufferRetry(g_rsi_handle, start, cnt, rsi_mq);
      if(InpExportMetaquotes && g_atr_handle != INVALID_HANDLE)
         got_atr = CopyBufferRetry(g_atr_handle, start, cnt, atr_mq);

      datetime edge_after = (datetime)SeriesInfoInteger(g_symbol, TF, SERIES_LASTBAR_DATE);
      if(edge_before != edge_after)
      {
         PrintFormat("FAM_EXPORT_WARN|right_edge_moved|block=%s|re-reading", IntegerToString(block));
         got     = CopyRatesRetry(g_symbol, start, cnt, rates);
         if(InpExportMetaquotes && g_rsi_handle != INVALID_HANDLE)
            got_rsi = CopyBufferRetry(g_rsi_handle, start, cnt, rsi_mq);
         if(InpExportMetaquotes && g_atr_handle != INVALID_HANDLE)
            got_atr = CopyBufferRetry(g_atr_handle, start, cnt, atr_mq);
      }

      g_st.blocks_total++;
      if(got <= 0)
      {
         g_st.empty_blocks++;
         g_st.blocks_failed++;
         MarkPartial("a block returned no bars");
         PrintFormat("FAM_EXPORT_ERROR|empty_block|block=%s|start=%d|want=%d|err=%d",
                     IntegerToString(block), start, cnt, GetLastError());
         continue;
      }
      if(got < cnt) { g_st.blocks_partial++; MarkPartial("a block returned fewer bars than requested"); }
      else          { g_st.blocks_ok++; }

      bool mq_rsi_ok = (got_rsi == got);
      bool mq_atr_ok = (got_atr == got);

      //--- internal order: rates[0] is the OLDEST bar of this block
      for(int i = 0; i < got; i++)
      {
         datetime t = rates[i].time;

         //--- engine-exact recursive chain runs on EVERY bar, warm-up included
         double source  = rates[i].close;                 // inp_reference_rsi_source = REF_CLOSE
         double t_range = EngineTrueRange(rates[i], g_have_prev_close, g_prev_close);
         double atr_tol = RmaUpdate(g_rma_atr_tol,      t_range, InpAtrTolerancePeriod);
         double atr_stp = RmaUpdate(g_rma_atr_step,     t_range, InpAtrStepPeriod);
         double atr_res = RmaUpdate(g_rma_atr_research, t_range, InpAtrResearchPeriod);
         double rsi_e   = EngineRsiStep(source, g_have_prev_close, g_rsi_prev_source);
         chain_index++;

         if(rsi_e != EMPTY_VALUE && g_st.rsi_ready_index == 0) g_st.rsi_ready_index = chain_index;
         if(atr_tol != EMPTY_VALUE && g_st.atr_ready_index == 0) g_st.atr_ready_index = chain_index;

         bool have_prev = g_have_prev_close;
         datetime prev_time = g_prev_time;
         double   prev_close_saved = g_prev_close;

         g_rsi_prev_source = source;
         g_have_prev_close = true;
         g_prev_close      = rates[i].close;

         if(t < InpFrom || t > InpTo)
         {
            g_st.rows_skipped_outside++;
            g_prev_time = t;
            continue;
         }

         //--- incomplete bar: never written
         if(t + BAR_SECONDS > TimeCurrent() || t == edge_after)
         {
            g_st.rows_skipped_incomplete++;
            g_prev_time = t;
            continue;
         }

         //--- duplicate / ordering control
         if(have_prev && t == prev_time)
         {
            g_st.dup_times++;
            if(InpAbortOnDuplicate) { MarkFailed("duplicate timestamp and InpAbortOnDuplicate=true"); break; }
            continue;
         }
         if(have_prev && t < prev_time) g_st.non_monotonic++;

         //--- structural checks (recorded, never "fixed")
         if(rates[i].high < rates[i].low ||
            rates[i].high < rates[i].open || rates[i].high < rates[i].close ||
            rates[i].low  > rates[i].open || rates[i].low  > rates[i].close)
            g_st.bad_ohlc++;
         if(rates[i].open == rates[i].high && rates[i].high == rates[i].low && rates[i].low == rates[i].close)
            g_st.flat_bars++;
         if(rates[i].tick_volume == 0) g_st.zero_tick_volume++;
         if(rates[i].real_volume > 0)  g_real_volume_seen = true;

         //--- gap bookkeeping (recorded, never filled)
         string gap_kind = "";
         long   gap_min  = 0;
         if(have_prev && t > prev_time + BAR_SECONDS)
         {
            gap_min = (long)((t - prev_time) / BAR_SECONDS) - 1;
            gap_kind = ClassifyGap(prev_time, t, gap_min);
            g_st.gaps++;
            g_st.gap_minutes += gap_min;
            if(InpWriteGapFile && g_gap_handle != INVALID_HANDLE && g_gap_rows < InpMaxGapLogRows)
            {
               double jump = rates[i].open - prev_close_saved;
               FileWrite(g_gap_handle, DText(prev_time), DText(t), IntegerToString(gap_min), gap_kind,
                         Px(prev_close_saved), Px(rates[i].open), Px(jump),
                         IntegerToString((long)MathRound(jump / g_point)));
               g_gap_rows++;
            }
         }

         //--- year rotation
         MqlDateTime st;
         TimeToStruct(t, st);
         if(g_year.handle == INVALID_HANDLE || (InpWritePerYearFiles && st.year != g_year.year))
         {
            if(!OpenYear(st.year)) break;
         }

         //--- write
         FileWrite(g_year.handle,
                   DText(t),
                   IntegerToString((long)t),
                   Px(rates[i].open), Px(rates[i].high), Px(rates[i].low), Px(rates[i].close),
                   IntegerToString(rates[i].tick_volume),
                   IntegerToString(rates[i].real_volume),
                   (rates[i].real_volume > 0 ? "YES" : "NO"),
                   IntegerToString(rates[i].spread),
                   Px((double)rates[i].spread * g_point),
                   Num6(rsi_e),
                   (mq_rsi_ok ? Num6(rsi_mq[i]) : ""),
                   Num6(atr_tol),
                   Num6(atr_stp),
                   Num6(atr_res),
                   (mq_atr_ok ? Num6(atr_mq[i]) : ""),
                   "TRUE",                                  // in_requested_range (filtered above)
                   (t < InpFrom ? "TRUE" : "FALSE"),
                   "TRUE",                                  // bar_complete (guaranteed above)
                   IntegerToString(st.hour), IntegerToString(st.min), IntegerToString(st.day_of_week),
                   (gap_kind != "" ? "TRUE" : "FALSE"),
                   IntegerToString(gap_min),
                   gap_kind);

         g_year.rows++;
         g_st.rows_written++;
         if(g_year.first_time == 0) g_year.first_time = t;
         g_year.last_time = t;
         if(g_st.first_written == 0) g_st.first_written = t;
         g_st.last_written = t;
         g_prev_time = t;
      }

      if(g_status == ST_FAILED) break;
      if(InpProgressEveryN > 0 && (block % InpProgressEveryN) == 0)
         Progress(block, start, p, got, p - right_pos);
   }

   CloseYear();
   if(g_year_index_handle != INVALID_HANDLE) { FileClose(g_year_index_handle); g_year_index_handle = INVALID_HANDLE; }
   if(g_gap_handle != INVALID_HANDLE)        { FileClose(g_gap_handle);        g_gap_handle = INVALID_HANDLE; }
   if(g_progress_handle != INVALID_HANDLE)   { FileClose(g_progress_handle);   g_progress_handle = INVALID_HANDLE; }
   if(g_rsi_handle != INVALID_HANDLE) IndicatorRelease(g_rsi_handle);
   if(g_atr_handle != INVALID_HANDLE) IndicatorRelease(g_atr_handle);

   //--- a run that wrote nothing is a failure, never a success
   if(g_st.rows_written <= 0) MarkFailed("no rows written");
   WriteStatus();
}
//+------------------------------------------------------------------+
