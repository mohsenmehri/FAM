//+------------------------------------------------------------------+
//|  FAM_Historical_Data_Exporter.mq5                                |
//|  Stage 35.1 - standalone MT5 SCRIPT (not an Expert Advisor)      |
//|                                                                  |
//|  PURPOSE                                                         |
//|    Export the M1 history that is actually available in THIS      |
//|    terminal for one symbol, bar by bar, with Wilder RSI and ATR  |
//|    aligned to the same bars, plus the symbol specification.      |
//|                                                                  |
//|  HARD RULES (enforced by construction, not by a flag)            |
//|    * It is a Script: it has no OnTick, no OnTrade and no event   |
//|      handlers other than OnStart.                                |
//|    * It includes no trade library and calls no trade function.   |
//|      There is no CTrade, no OrderSend, no PositionOpen, no       |
//|      OrderSendAsync anywhere in this file (grep-verifiable).     |
//|    * It never constructs a bar. Missing ranges are REPORTED,     |
//|      never filled.                                               |
//|    * It never writes an unfinished bar.                          |
//|                                                                  |
//|  WHY A SCRIPT AND NOT AN EA                                      |
//|    A script runs once in the terminal context and can only read  |
//|    history. An EA would need to be attached to a chart with a    |
//|    running chart state, and its OnTick would fire repeatedly,    |
//|    which is exactly the risk this research stage forbids.        |
//+------------------------------------------------------------------+
#property copyright "FAM research - Stage 35.1"
#property version   "1.00"
#property description "Standalone M1 history exporter. Read-only. Sends no orders."
#property script_show_inputs
#property strict

//--- inputs ---------------------------------------------------------
input string   InpSymbol            = "";                  // empty = chart symbol
input datetime InpFrom              = D'2014.01.01 00:00'; // first bar (inclusive)
input datetime InpTo                = D'2026.08.21 23:59'; // last bar (inclusive)
input int      InpChunkBars         = 50000;               // bars per CopyRates block
input int      InpRsiPeriod         = 14;                  // Wilder RSI period
input int      InpAtrPeriod         = 14;                  // Wilder ATR period
input string   InpOutDir            = "FAM_HIST_EXPORT";  // folder inside MQL5\Files
input bool     InpWritePerYearFiles = true;                // one CSV per calendar year
input bool     InpWriteGapFile      = true;                // write the missing-range log
input bool     InpAbortOnDuplicate  = false;               // true = stop at a duplicate stamp
input int      InpMaxGapLogRows     = 2000000;             // safety cap on the gap log

//--- constants ------------------------------------------------------
#define TF             PERIOD_M1
#define BAR_SECONDS    60
#define EXPORT_VERSION "1.0.0"

//--- per-year accumulator -------------------------------------------
struct YearStat
{
   int      year;
   string   file;
   long     rows;
   long     dup_times;
   long     non_monotonic;
   long     gaps;
   long     gaps_gt_1d;
   long     missing_minutes;
   long     flat_bars;          // open==high==low==close
   long     invalid_hl;         // high<low or high<open etc.
   long     zero_tick_volume;
   long     skipped_incomplete;
   datetime first_time;
   datetime last_time;
   int      handle;
};

//--- globals --------------------------------------------------------
string   g_symbol     = "";
YearStat g_year;
long     g_total_rows = 0;
long     g_empty_blocks = 0;
bool     g_real_volume_available = false;

//+------------------------------------------------------------------+
//| small helpers                                                    |
//+------------------------------------------------------------------+
string DateText(const datetime t)
{
   if(t <= 0) return "";
   return TimeToString(t, TIME_DATE | TIME_SECONDS);
}

string Num(const double v, const int digits)
{
   if(v == EMPTY_VALUE || !MathIsValidNumber(v)) return "";
   return DoubleToString(v, digits);
}

string Int64(const long v) { return IntegerToString(v); }

string Csv(const string s)
{
   // CSV-safe: quote only when needed, never emit a raw newline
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

bool Fail(const string msg)
{
   PrintFormat("FAM_EXPORT_FATAL | %s", msg);
   return false;
}

//+------------------------------------------------------------------+
//| symbol specification block: written once, so any consumer can    |
//| convert prices <-> points <-> money without guessing             |
//+------------------------------------------------------------------+
bool WriteSymbolSpec(const string symbol, const string path)
{
   int h = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) return Fail("cannot open " + path);
   FileWrite(h, "field", "value");
   FileWrite(h, "export_version",        EXPORT_VERSION);
   FileWrite(h, "export_utc_time",       DateText(TimeCurrent()));
   FileWrite(h, "terminal_build",        Int64((long)TerminalInfoInteger(TERMINAL_BUILD)));
   FileWrite(h, "terminal_company",      Csv(TerminalInfoString(TERMINAL_COMPANY)));
   FileWrite(h, "account_server",        Csv(AccountInfoString(ACCOUNT_SERVER)));
   FileWrite(h, "symbol",                Csv(symbol));
   FileWrite(h, "symbol_description",    Csv(SymbolInfoString(symbol, SYMBOL_DESCRIPTION)));
   FileWrite(h, "path",                  Csv(SymbolInfoString(symbol, SYMBOL_PATH)));
   FileWrite(h, "digits",                Int64(SymbolInfoInteger(symbol, SYMBOL_DIGITS)));
   FileWrite(h, "point",                 Num(SymbolInfoDouble(symbol, SYMBOL_POINT), 10));
   FileWrite(h, "trade_tick_size",       Num(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE), 10));
   FileWrite(h, "trade_tick_value",      Num(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE), 10));
   FileWrite(h, "trade_tick_value_profit", Num(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE_PROFIT), 10));
   FileWrite(h, "trade_tick_value_loss", Num(SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE_LOSS), 10));
   FileWrite(h, "trade_contract_size",   Num(SymbolInfoDouble(symbol, SYMBOL_TRADE_CONTRACT_SIZE), 4));
   FileWrite(h, "volume_min",            Num(SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN), 4));
   FileWrite(h, "volume_step",           Num(SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP), 4));
   FileWrite(h, "volume_max",            Num(SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX), 4));
   FileWrite(h, "stops_level_points",    Int64(SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL)));
   FileWrite(h, "filling_mode_flags",    Int64(SymbolInfoInteger(symbol, SYMBOL_FILLING_MODE)));
   FileWrite(h, "spread_float_flag",     Int64(SymbolInfoInteger(symbol, SYMBOL_SPREAD_FLOAT)));
   FileWrite(h, "trade_mode",            Int64(SymbolInfoInteger(symbol, SYMBOL_TRADE_MODE)));
   FileWrite(h, "m1_bars_in_terminal",   Int64(Bars(symbol, TF)));
   FileWrite(h, "m1_first_date_series",  DateText((datetime)SeriesInfoInteger(symbol, TF, SERIES_FIRSTDATE)));
   FileWrite(h, "m1_last_date_series",   DateText((datetime)SeriesInfoInteger(symbol, TF, SERIES_LASTBAR_DATE)));
   FileWrite(h, "m1_sync_flag",          Int64(SeriesInfoInteger(symbol, TF, SERIES_SYNCHRONIZED)));
   FileWrite(h, "export_from",           DateText(InpFrom));
   FileWrite(h, "export_to",             DateText(InpTo));
   FileClose(h);
   PrintFormat("FAM_EXPORT | symbol spec written | %s", path);
   return true;
}

//+------------------------------------------------------------------+
//| year file lifecycle                                              |
//+------------------------------------------------------------------+
string YearFile(const string symbol, const int year)
{
   string label = InpWritePerYearFiles ? IntegerToString(year) : "ALL";
   return InpOutDir + "\\" + symbol + "_M1_" + label + ".csv";
}

bool CloseYear()
{
   if(g_year.handle != INVALID_HANDLE && g_year.handle > 0)
   {
      FileClose(g_year.handle);
      g_year.handle = INVALID_HANDLE;

      // per-year record count and first/last candle, persisted (not only printed)
      if(g_year_handle != INVALID_HANDLE)
         FileWrite(g_year_handle,
                   Int64(g_year.year), Csv(g_year.file), Int64(g_year.rows),
                   DateText(g_year.first_time), DateText(g_year.last_time),
                   Int64(g_year.dup_times), Int64(g_year.non_monotonic),
                   Int64(g_year.gaps), Int64(g_year.gaps_gt_1d),
                   Int64(g_year.missing_minutes), Int64(g_year.flat_bars),
                   Int64(g_year.invalid_hl), Int64(g_year.zero_tick_volume),
                   Int64(g_year.skipped_incomplete));

      PrintFormat("FAM_EXPORT_YEAR | %s | rows=%s | first=%s | last=%s | dup=%s | gaps=%s",
                  g_year.file, Int64(g_year.rows), DateText(g_year.first_time),
                  DateText(g_year.last_time), Int64(g_year.dup_times), Int64(g_year.gaps));
   }
   return true;
}

bool OpenYearIndex(const string symbol)
{
   string path = InpOutDir + "\\" + symbol + "_M1_YEARS.csv";
   g_year_handle = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_year_handle == INVALID_HANDLE) return Fail("cannot open " + path);
   FileWrite(g_year_handle, "year", "file", "rows", "first_candle_utc", "last_candle_utc",
             "duplicate_times", "non_monotonic", "gaps", "gaps_over_1_day",
             "missing_minutes", "flat_bars", "invalid_high_low", "zero_tick_volume",
             "skipped_incomplete");
   return true;
}

bool OpenYear(const int year)
{
   CloseYear();
   // explicit reset: ZeroMemory on a struct that owns strings is not safe in MQL5
   g_year.year              = year;
   g_year.file              = "";
   g_year.rows              = 0;
   g_year.dup_times         = 0;
   g_year.non_monotonic     = 0;
   g_year.gaps              = 0;
   g_year.gaps_gt_1d        = 0;
   g_year.missing_minutes   = 0;
   g_year.flat_bars         = 0;
   g_year.invalid_hl        = 0;
   g_year.zero_tick_volume  = 0;
   g_year.skipped_incomplete= 0;
   g_year.first_time        = 0;
   g_year.last_time         = 0;
   g_year.handle            = INVALID_HANDLE;
   g_year.file   = YearFile(g_symbol, year);
   g_year.handle = FileOpen(g_year.file, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_year.handle == INVALID_HANDLE) return Fail("cannot open " + g_year.file);
   FileWrite(g_year.handle,
             "time_utc", "epoch", "open", "high", "low", "close",
             "tick_volume", "real_volume", "real_volume_available", "spread_points",
             "rsi_wilder", "atr_wilder", "bar_complete", "hour", "dow",
             "is_gap_after_prev", "gap_minutes_before");
   return true;
}

//+------------------------------------------------------------------+
//| gap log: the ONLY place where a missing range is expressed       |
//| Nothing is ever written to the price file to stand in for a gap. |
//+------------------------------------------------------------------+
int  g_year_handle = INVALID_HANDLE;   // one row per year, always written
int  g_gap_handle  = INVALID_HANDLE;
long g_gap_rows   = 0;

bool OpenGapFile(const string symbol)
{
   if(!InpWriteGapFile) return true;
   string path = InpOutDir + "\\" + symbol + "_M1_GAPS.csv";
   g_gap_handle = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_gap_handle == INVALID_HANDLE) return Fail("cannot open " + path);
   FileWrite(g_gap_handle, "prev_time_utc", "next_time_utc", "missing_minutes",
             "kind", "prev_close", "next_open", "price_jump");
   PrintFormat("FAM_EXPORT | gap log opened | %s", path);
   return true;
}

void WriteGap(const datetime prev, const datetime next, const double prev_close,
              const double next_open)
{
   if(!InpWriteGapFile || g_gap_handle == INVALID_HANDLE) return;
   if(g_gap_rows >= InpMaxGapLogRows) return;
   long mins = (long)((next - prev) / BAR_SECONDS) - 1;
   if(mins <= 0) return;
   string kind = "HOLE";
   if(mins >= 1400 && mins <= 3300)      kind = "WEEKEND";
   else if(mins >= 15 && mins <= 240)    kind = "SESSION_BREAK";
   else if(mins > 3300)                  kind = "LONG_HOLE";
   FileWrite(g_gap_handle, DateText(prev), DateText(next), Int64(mins), kind,
             Num(prev_close, 5), Num(next_open, 5), Num(next_open - prev_close, 5));
   g_gap_rows++;
   g_year.gaps++;
   g_year.missing_minutes += mins;
   if(mins > 1440) g_year.gaps_gt_1d++;
}

//+------------------------------------------------------------------+
//| main                                                             |
//+------------------------------------------------------------------+
void OnStart()
{
   g_symbol = (StringLen(InpSymbol) > 0) ? InpSymbol : _Symbol;
   g_year.handle = INVALID_HANDLE;

   PrintFormat("FAM_EXPORT_START | symbol=%s from=%s to=%s version=%s",
               g_symbol, DateText(InpFrom), DateText(InpTo), EXPORT_VERSION);

   //--- 0) symbol must be selectable and have M1 history
   if(!SymbolSelect(g_symbol, true))
   {
      PrintFormat("FAM_EXPORT_FATAL | SymbolSelect failed for %s", g_symbol);
      return;
   }
   if(PeriodSeconds(TF) != BAR_SECONDS)
   {
      PrintFormat("FAM_EXPORT_FATAL | timeframe is not M1");
      return;
   }

   //--- 1) output folder
   FolderCreate(InpOutDir);
   if(!WriteSymbolSpec(g_symbol, InpOutDir + "\\" + g_symbol + "_SYMBOL.csv")) return;
   if(!OpenYearIndex(g_symbol)) return;
   if(!OpenGapFile(g_symbol)) return;

   //--- 2) series extent
   int total = Bars(g_symbol, TF);
   if(total <= 2) { PrintFormat("FAM_EXPORT_FATAL | no M1 bars"); return; }

   int left_pos  = iBarShift(g_symbol, TF, InpFrom, false);   // oldest requested bar
   int right_pos = iBarShift(g_symbol, TF, InpTo,   false);   // newest requested bar
   if(left_pos < 0)  left_pos  = total - 1;
   if(right_pos < 0) right_pos = 0;
   if(left_pos < right_pos)
   {
      PrintFormat("FAM_EXPORT_FATAL | empty range: left=%d right=%d", left_pos, right_pos);
      return;
   }

   //--- 3) indicator handles (M1, closed prices)
   int rsi_h = INVALID_HANDLE, atr_h = INVALID_HANDLE;
   if(InpRsiPeriod > 0)
   {
      rsi_h = iRSI(g_symbol, TF, InpRsiPeriod, PRICE_CLOSE);
      if(rsi_h == INVALID_HANDLE) { PrintFormat("FAM_EXPORT_FATAL | iRSI failed"); return; }
   }
   if(InpAtrPeriod > 0)
   {
      atr_h = iATR(g_symbol, TF, InpAtrPeriod);
      if(atr_h == INVALID_HANDLE) { PrintFormat("FAM_EXPORT_FATAL | iATR failed"); return; }
   }

   int chunk = MathMax(64, MathMin(InpChunkBars, 200000));
   datetime prev_time  = 0;
   double   prev_close = 0.0;
   bool     have_prev   = false;
   int      cur_year    = -1;

   //--- 4) walk the series from oldest to newest, in blocks -------------
   for(int p = left_pos; p >= right_pos; p -= chunk)
   {
      int cnt   = MathMin(chunk, p - right_pos + 1);
      int start = p - cnt + 1;

      //--- the series right edge can move while the script runs; if it did, the block
      //--- boundaries shifted by one or more bars, so this block must be re-read.
      datetime last_before = (datetime)SeriesInfoInteger(g_symbol, TF, SERIES_LASTBAR_DATE);

      MqlRates rates[];
      double   rsi[], atr[];
      int got = CopyRates(g_symbol, TF, start, cnt, rates);
      if(got != cnt)
      {
         PrintFormat("FAM_EXPORT_WARN | CopyRates short read start=%d want=%d got=%d err=%d",
                     start, cnt, got, GetLastError());
         if(got <= 0) { g_empty_blocks++; continue; }
      }
      int have_rsi = (rsi_h != INVALID_HANDLE) ? CopyBuffer(rsi_h, 0, start, cnt, rsi) : 0;
      int have_atr = (atr_h != INVALID_HANDLE) ? CopyBuffer(atr_h, 0, start, cnt, atr) : 0;
      if(rsi_h != INVALID_HANDLE && have_rsi != got)
         PrintFormat("FAM_EXPORT_WARN | RSI short read start=%d want=%d got=%d", start, got, have_rsi);
      if(atr_h != INVALID_HANDLE && have_atr != got)
         PrintFormat("FAM_EXPORT_WARN | ATR short read start=%d want=%d got=%d", start, got, have_atr);

      datetime last_after = (datetime)SeriesInfoInteger(g_symbol, TF, SERIES_LASTBAR_DATE);
      if(last_before != last_after)
      {
         PrintFormat("FAM_EXPORT_WARN | series right edge moved during block start=%d; "
                     "bar alignment is not guaranteed for this block, re-reading", start);
         // Re-read the same series positions; the caller loop is not advanced.
         got = CopyRates(g_symbol, TF, start, cnt, rates);
         if(rsi_h != INVALID_HANDLE) have_rsi = CopyBuffer(rsi_h, 0, start, cnt, rsi);
         if(atr_h != INVALID_HANDLE) have_atr = CopyBuffer(atr_h, 0, start, cnt, atr);
      }

      int digits = (int)SymbolInfoInteger(g_symbol, SYMBOL_DIGITS);
      datetime now_edge = (datetime)SeriesInfoInteger(g_symbol, TF, SERIES_LASTBAR_DATE);

      //--- RSI/ATR buffers are ordered like rates[]: index 0 = oldest of the block
      for(int i = 0; i < got; i++)
      {
         datetime t = rates[i].time;

         //--- (a) range filter -------------------------------------
         if(t < InpFrom || t > InpTo) continue;

         //--- (b) never write an unfinished bar --------------------
         if(t + BAR_SECONDS > TimeCurrent() || t == now_edge)
         {
            g_year.skipped_incomplete++;
            prev_time  = t;              // keep the chain contiguous for gap detection
            prev_close = rates[i].close;
            have_prev  = true;
            continue;
         }

         //--- (c) duplicate timestamp control ----------------------
         if(have_prev && t == prev_time)
         {
            g_year.dup_times++;
            if(InpAbortOnDuplicate)
            {
               PrintFormat("FAM_EXPORT_FATAL | duplicate timestamp %s - aborting by input",
                           DateText(t));
               CloseYear();
               if(g_year_handle != INVALID_HANDLE) FileClose(g_year_handle);
               if(g_gap_handle != INVALID_HANDLE) FileClose(g_gap_handle);
               return;
            }
            continue;                     // the second copy is dropped, never averaged
         }
         if(have_prev && t < prev_time) g_year.non_monotonic++;

         //--- (d) structural validity ------------------------------
         bool bad_hl = (rates[i].high < rates[i].low ||
                        rates[i].high < rates[i].open || rates[i].high < rates[i].close ||
                        rates[i].low  > rates[i].open || rates[i].low  > rates[i].close);
         if(bad_hl) g_year.invalid_hl++;
         if(rates[i].open == rates[i].high && rates[i].high == rates[i].low &&
            rates[i].low == rates[i].close) g_year.flat_bars++;
         if(rates[i].tick_volume == 0) g_year.zero_tick_volume++;

         //--- (e) real volume availability -------------------------
         if(rates[i].real_volume > 0) g_real_volume_available = true;

         //--- (f) gap bookkeeping (reported, never filled) ---------
         long gap_minutes = 0;
         bool gap_after   = false;
         if(have_prev && t > prev_time + BAR_SECONDS)
         {
            WriteGap(prev_time, t, prev_close, rates[i].open);
            gap_after   = true;
            gap_minutes = (long)((t - prev_time) / BAR_SECONDS) - 1;
         }

         //--- (g) yearly file rotation -----------------------------
         MqlDateTime st;
         TimeToStruct(t, st);
         if(g_year.handle == INVALID_HANDLE || (InpWritePerYearFiles && st.year != cur_year))
         {
            cur_year = st.year;
            if(!OpenYear(cur_year)) return;
         }

         //--- (h) write one fully-formed row -----------------------
         double rsi_v = (have_rsi == got && rsi_h != INVALID_HANDLE) ? rsi[i] : EMPTY_VALUE;
         double atr_v = (have_atr == got && atr_h != INVALID_HANDLE) ? atr[i] : EMPTY_VALUE;
         double real_v = rates[i].real_volume;

         FileWrite(g_year.handle,
                   DateText(t),
                   Int64((long)t),
                   Num(rates[i].open,  digits),
                   Num(rates[i].high,  digits),
                   Num(rates[i].low,   digits),
                   Num(rates[i].close, digits),
                   Int64(rates[i].tick_volume),
                   Int64(rates[i].real_volume),
                   (real_v > 0 ? "YES" : "NO"),
                   Int64(rates[i].spread),
                   Num(rsi_v, 6),
                   Num(atr_v, 6),
                   "TRUE",                       // bar_complete: (b) guarantees it
                   Int64(st.hour),
                   Int64(st.day_of_week),
                   (gap_after ? "TRUE" : "FALSE"),
                   Int64(gap_minutes));

         g_year.rows++;
         g_total_rows++;
         if(g_year.first_time == 0) g_year.first_time = t;
         g_year.last_time = t;
         prev_time  = t;
         prev_close = rates[i].close;
         have_prev  = true;
      }
   }

   //--- 5) close everything and write the manifest --------------------
   CloseYear();
   if(g_year_handle != INVALID_HANDLE) { FileClose(g_year_handle); g_year_handle = INVALID_HANDLE; }
   if(g_gap_handle != INVALID_HANDLE) { FileClose(g_gap_handle);  g_gap_handle  = INVALID_HANDLE; }

   string man = InpOutDir + "\\" + g_symbol + "_M1_MANIFEST.csv";
   int h = FileOpen(man, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h != INVALID_HANDLE)
   {
      FileWrite(h, "symbol",          Csv(g_symbol));
      FileWrite(h, "export_version",  EXPORT_VERSION);
      FileWrite(h, "export_utc_time", DateText(TimeCurrent()));
      FileWrite(h, "from",            DateText(InpFrom));
      FileWrite(h, "to",              DateText(InpTo));
      FileWrite(h, "total_rows",      Int64(g_total_rows));
      FileWrite(h, "real_volume_available", (g_real_volume_available ? "YES" : "NO"));
      FileWrite(h, "rsi_period",      Int64(InpRsiPeriod));
      FileWrite(h, "atr_period",      Int64(InpAtrPeriod));
      FileWrite(h, "rsi_method",      "Wilder (MQL5 iRSI, PRICE_CLOSE)");
      FileWrite(h, "atr_method",      "Wilder (MQL5 iATR)");
      FileWrite(h, "gap_log_rows",    Int64(g_gap_rows));
      FileWrite(h, "empty_blocks",    Int64(g_empty_blocks));
      FileWrite(h, "note_terminal_vs_tester",
                "This file is the TERMINAL history. It is not proof of the Strategy Tester "
                "tick history used by a backtest. See HISTORICAL_DATA_CONTRACT.md section 6.");
      FileClose(h);
   }

   PrintFormat("FAM_EXPORT_DONE | rows=%s | gaps=%s | dup=%s | non_monotonic=%s | "
               "flat=%s | invalid_hl=%s | zero_vol=%s | real_volume=%s",
               Int64(g_total_rows), Int64(g_gap_rows), Int64(g_year.dup_times),
               Int64(g_year.non_monotonic), Int64(g_year.flat_bars),
               Int64(g_year.invalid_hl), Int64(g_year.zero_tick_volume),
               (g_real_volume_available ? "YES" : "NO"));

   if(rsi_h != INVALID_HANDLE) IndicatorRelease(rsi_h);
   if(atr_h != INVALID_HANDLE) IndicatorRelease(atr_h);
}
//+------------------------------------------------------------------+
