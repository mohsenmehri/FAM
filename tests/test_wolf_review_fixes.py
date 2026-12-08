"""Static regressions and Python specifications; not Pine or TradingView runtime tests."""
import re
import unittest
from pathlib import Path

SRC = Path('indicator/Wolf_MA_v43_Decision_Desk.pine').read_text()


def find_anchor(times, highs, target, interval, depth=480):
    """Simple intended newest-first search, None instead of fabricated anchor."""
    limit = min(len(times) - 1, depth)
    if target is None or interval <= 0 or target < times[limit]:
        return None
    hits = [(highs[i], i) for i in range(limit + 1) if target <= times[i] < target + interval]
    return max(hits)[1] if hits else None


def fresh(stamp, bar_close, wall_clock, realtime, enabled, seconds, age_hours):
    # Live-edge guard: wall clock only when timenow is within one period + 1m of bar close.
    # In Replay timenow is real-world time, far ahead of the replay bar -> bar clock is used.
    tol = (seconds * 1000 if seconds is not None else 60000) + 60000
    live_edge = realtime and enabled and wall_clock is not None and bar_close is not None and wall_clock - bar_close <= tol
    ref = wall_clock if live_edge else bar_close
    return stamp is not None and ref is not None and seconds is not None and ref - stamp <= max(age_hours * 3600000, seconds * 3000)


class ReviewFixes(unittest.TestCase):
    def test_exact_anchor_or_missing_not_fake_current_or_oldest(self):
        times = list(reversed([i * 60000 for i in range(500)]))
        highs = list(range(500))
        self.assertIsNone(find_anchor(times, highs, 0, 60000))
        self.assertIsNone(find_anchor(times, highs, 60000 * 700, 60000))
        self.assertEqual(find_anchor(times, highs, 60000 * 490, 60000), 9)
        body = SRC[SRC.index('f_findHtfAnchorBar('):SRC.index('f_htfSwingState() =>')]
        self.assertIn('int _res = na', body)
        self.assertNotIn('_res := bar_index - _lim', body)
        self.assertIn('not _htfAnchorMissing', SRC)
        self.assertIn('HTF anchor guide unavailable', SRC)

    def test_guide_fallback_true_slope_clamped_to_window(self):
        self.assertIn('float _gP1   = fibA1Price + _slope * (_gT1 - fibA1Time)', SRC)
        self.assertIn('ta.highest(high, MAX_DRAW_HIST)', SRC)
        self.assertIn('ta.lowest(low, MAX_DRAW_HIST)', SRC)
        self.assertIn('float _tAtHi = fibA1Time + (_winHi - fibA1Price) / _slope', SRC)
        self.assertNotIn('_gP1   = _inWin ? fibA1Price + _slope * (_gT1 - fibA1Time) : fibA1Price', SRC)

    def test_mono_color_wave_mode_reuses_tf_states(self):
        self.assertIn("'Mono-Color Wave (Auto TF)'", SRC)
        self.assertIn('var int _monoLatch', SRC)
        self.assertIn('_fibTimeLocked', SRC)
        self.assertIn('_mMono1', SRC)
        self.assertEqual(SRC.count('f_tfState()'), 11)
        self.assertIn('_mOkAll = array.from(_mOk0, _mOkC0, _m3Mn and _m3Dir != 0 and 180 >= _chartSec', SRC)
        self.assertIn('_mMono1 and _mDir1 != 0 and _tfSec1 >= _chartSec', SRC)
        # TF equal to the chart is eligible too, so a daily wave also draws
        # on the daily chart (not only on 3m/5m charts via the fixed context).
        self.assertIn('_m1DMn and _m1DDir != 0 and 86400 >= _chartSec', SRC)
        # Fixed TFs now reuse f_tfState (same structure engine as chart/slots),
        # so a wave detected on its own chart TF latches identically from a 1m chart.
        self.assertNotIn('f_monoState', SRC)
        self.assertIn("43200 > _chartSec ? '720' : timeframe.period, f_tfState()", SRC)
        # Lower-TF contexts are replaced by the chart TF (memory-limit safety:
        # a 3m context under a 1D chart has tens of thousands of bars).
        self.assertIn("_tfSec1 > _chartSec ? ticker1TFCustom : timeframe.period, f_tfState()", SRC)
        self.assertIn("180 > _chartSec ? '3' : timeframe.period, f_tfState()", SRC)
        self.assertIn("_htfSwSec > _htfChartSec ? htfSwingTF : timeframe.period, f_htfSwingState()", SRC)
        # Fixed-length contexts: identical TF history on every chart TF,
        # so mono results (e.g. [1D] fib) are consistent across charts.
        self.assertEqual(SRC.count('calc_bars_count = 3000'), 27)
        self.assertEqual(SRC.count('f_tfState(), lookahead = barmerge.lookahead_off'), 6)
        self.assertIn('_monoLatch <= 21', SRC)
        self.assertIn('for _mi = 1 to 21', SRC)
        for _decl in ('bool[] _mTOk', 'float[] _mTS', 'float[] _mTL', 'int[] _mTD', 'int[] _mTST', 'int[] _mTLT', 'string[] _mTT'):
            self.assertNotIn(_decl, SRC)
        _iMono = SRC.index("if _effFibMode == 'Mono-Color Wave (Auto TF)'")
        self.assertLess(SRC.index('_cfMono1] = request.security'), _iMono)
        self.assertLess(SRC.index('_la1 = _tfSec1'), SRC.index('_cfMono1] = request.security'))
        self.assertLess(SRC.index('_chartSec = timeframe.in_seconds()'), _iMono)
        self.assertIn('int _off = bar_index - _to + _k', SRC)
        # Only candles strictly between anchors 0 and 1 are checked (endpoints excluded).
        self.assertIn('for _k = 1 to _to - _from - 1', SRC)
        self.assertIn('_to - _from >= 2', SRC)
        # Direction convention must match f_stepStructure: 2=bullish, 1=bearish.
        self.assertIn('_dir == 2 ? close[_off] < open[_off] : close[_off] > open[_off]', SRC)
        self.assertIn('bar_index - _from <= 3000', SRC)
        self.assertNotIn('close[_bi]', SRC)
        self.assertIn("input.string('Mono-Color Wave (Auto TF)', 'Fibo Anchor Mode'", SRC)
        self.assertIn('htfSwingLock       = input.bool(false,', SRC)
        self.assertIn('_cfMono1', SRC)
        self.assertIn('_mOkAll', SRC)
        self.assertIn('_cfDir := _sDir', SRC)
        self.assertIn('_monoLatch <= 1 or _mdir != 0', SRC)
        self.assertIn('fibA1Time  := array.get(_mTST, _ti)', SRC)
        self.assertIn('fibA0Time  := array.get(_mTLT, _ti)', SRC)
        self.assertIn("fibTfSuffix := ' [mono:chart]'", SRC)
        self.assertNotIn('[mono:none]', SRC)
        self.assertNotIn('_monoLatch := 0', SRC)
        self.assertIn('_monoLatch >= 0 and _hi > _lo', SRC)
        self.assertIn("fibTfSuffix := ' [mono:conf]'", SRC)
        # Mono-run fallback: suffix run ending at leg end can become the wave
        # (e.g. consolidation-top -> drop-low manual wave) when the structure
        # leg is mixed, provided the run covers >= 50% of the leg range.
        self.assertIn('f_monoRunStart', SRC)
        self.assertIn("[mono:run]", SRC)
        self.assertIn('_run0Ok', SRC)
        self.assertIn('>= 0.5 * math.abs(_cLegP - _cStrongP)', SRC)
        # TF-latch level lines must start at the anchor chart bars, not at
        # the 500-bar clamp (fibA1Idx was 0 -> lines spanned the whole chart).
        self.assertIn('f_findHtfAnchorBar(fibA1Time', SRC)
        self.assertIn('_fibTcA1Idx', SRC)
        self.assertNotIn('fibA1Idx   := 0', SRC)
        # Confirmed-leg latch must release when that TF's current direction
        # reverses away from the fib direction (no stale fib after reversal).
        self.assertIn('_mTCurDir', SRC)
        self.assertIn('_latchDirOk', SRC)
        # Mono result for fixed anchor indices is immutable; cache it so the
        # 500-bar scan does not rerun on every bar (Replay timeout safety).
        self.assertIn('var int _c1t', SRC)
        self.assertIn('var int _c2t', SRC)
        # Anchor-time history refs must stay within the bars-back limit
        # (unguarded: 'Invalid number of bars back' runtime error, image-47).
        self.assertIn('bar_index - _oSi <= ANCHOR_SEARCH_BARS ? time[bar_index - _oSi]', SRC)
        self.assertIn('bar_index - _tfLi <= ANCHOR_SEARCH_BARS ? time[bar_index - _tfLi]', SRC)
        self.assertIn('bar_index - _cfOSi <= ANCHOR_SEARCH_BARS ? time[bar_index - _cfOSi]', SRC)
        self.assertIn('bar_index - _cfLi <= ANCHOR_SEARCH_BARS ? time[bar_index - _cfLi]', SRC)

    def test_htf_anchor_search_runs_once_per_anchor(self):
        self.assertNotIn('or na(_htfA1ChartIdx))', SRC)
        self.assertNotIn('or na(_htfA0ChartIdx))', SRC)
        self.assertIn('(_dirChg or na(_prevHtfST) or _htfStrongT != _prevHtfST)', SRC)
        self.assertIn('(_dirChg or na(_prevHtfLT) or _htfLegT != _prevHtfLT)', SRC)
        self.assertIn('if na(_htfStrongT)\n        _htfA1ChartIdx := na', SRC)
        self.assertIn('if na(_htfLegT)\n        _htfA0ChartIdx := na', SRC)

    def test_wall_clock_only_realtime_historical_bar_clock(self):
        # Historical bar: bar clock (30m old stamp within 1h tolerance).
        self.assertTrue(fresh(0, 1800000, 9000000, False, True, 60, 1))
        # Replay-like gap: wall clock 2h ahead of bar close -> bar clock used, still fresh.
        self.assertTrue(fresh(0, 1800000, 9000000, True, True, 60, 1))
        # Live edge: wall clock within one period + 1m of close -> wall clock used (2.5h old -> stale).
        self.assertFalse(fresh(0, 9000000 - 30000, 9000000, True, True, 60, 1))
        # Wall clock disabled: bar clock.
        self.assertTrue(fresh(0, 1800000, 9000000, True, False, 60, 1))
        self.assertIn('bool _liveEdge = deskLiveClock and barstate.isrealtime', SRC)
        self.assertIn('timenow - _tc <= _tolMs', SRC)
        self.assertIn('_liveEdge ? timenow : _tc', SRC)
        self.assertNotIn('deskLiveClock and barstate.isrealtime ? timenow : time_close', SRC)
        self.assertIn('request.security(_symSlot1, timeframe.period, [close, time_close]', SRC)

    def test_paxg_and_xaut_recognition(self):
        self.assertIn("str.pos(_autoTicker, 'PAXG') == 0", SRC)
        self.assertIn("str.contains(_autoTicker, 'XAU')", SRC)
        self.assertIn("marketMode != 'Auto' or _autoGold or _autoCrypto", SRC)

    def test_table_lifecycle_and_collision_guard(self):
        self.assertNotIn('tableInfo1', SRC)
        self.assertIn('table.delete(violetMatrix)', SRC)
        self.assertIn('deskPos == pos1 and Stable1', SRC)

    def test_ema_unconditional(self):
        self.assertIn('_curSlot4RawUp = f_upFlag(_rawSlot4)', SRC)
        self.assertNotIn('isGoldMode ? false : f_upFlag(_rawSlot4)', SRC)
        # Order Block system (incl. its volume-range fallback) removed per user request.
        self.assertNotIn('allowObRangeFallback', SRC)
        self.assertNotIn('ob_set_order_blocks', SRC)
        self.assertNotIn('fvgBoxes', SRC)

    def test_original_alert_ids_preserved_and_warning_visible(self):
        for name in ('AI Long Signal', 'AI Short Signal', 'Bullish BOS', 'Bullish OB Formed'):
            self.assertNotIn("'" + name + "'", SRC)
        for name in ('Decision Desk LONG confirmed', 'Decision Desk SHORT confirmed'):
            self.assertIn("'" + name + "'", SRC)
        self.assertIn('legacy alerts raw', SRC)
        self.assertEqual(len(re.findall(r'\brequest\.security\(', SRC)), 32)

if __name__ == '__main__': unittest.main()
