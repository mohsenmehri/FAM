import pathlib
import re
import unittest

SRC = pathlib.Path('indicator/Wolf_MA_v44_MTF_Fib.pine').read_text()
V43 = pathlib.Path('indicator/Wolf_MA_v43_Decision_Desk.pine').read_text()


def array_len(name, src=SRC):
    m = re.search(name + r' = array\.from\(([^)]*)\)', src)
    assert m, name
    return m.group(1).count(',') + 1


class WolfV44MTFFibTests(unittest.TestCase):
    def test_request_count_verified_34(self):
        # v4.3 has exactly 32 request.security calls; v44 adds the 45m and
        # 1W contexts -> 34, under Pine's 40 unique request.* limit.
        self.assertEqual(V43.count('request.security('), 32)
        self.assertEqual(SRC.count('request.security('), 34)
        self.assertEqual(SRC.count('calc_bars_count = 3000'), 29)

    def test_new_rungs_45m_and_weekly(self):
        self.assertIn("2700 > _chartSec ? '45' : timeframe.period, f_tfState()", SRC)
        self.assertIn("604800 > _chartSec ? 'W' : timeframe.period, f_tfState()", SRC)
        self.assertIn('_m45Mn and _m45Dir != 0 and 2700 >= _chartSec', SRC)
        self.assertIn('_mWMn and _mWDir != 0 and 604800 >= _chartSec', SRC)

    def test_ladder_order(self):
        i30 = SRC.index('_m30Mn and _m30Dir')
        i45 = SRC.index('_m45Mn and _m45Dir')
        i60 = SRC.index('_mMono3 and _mDir3')
        iD = SRC.index('_m1DMn and _m1DDir')
        iW = SRC.index('_mWMn and _mWDir')
        self.assertTrue(i30 < i45 < i60 < iD < iW)

    def test_ladder_array_sizes(self):
        self.assertEqual(array_len('_mOkAll'), 26)   # chart cur/conf + 12 rungs x2
        self.assertEqual(array_len('_mTDir'), 24)
        self.assertEqual(array_len('_mTCurDir'), 24)
        self.assertEqual(array_len('_mTRun'), 24)
        self.assertEqual(array_len('_mTT'), 24)
        self.assertEqual(array_len('_rungSec'), 13)
        self.assertEqual(array_len('_mTSP'), 24)
        self.assertEqual(array_len('_mTLP'), 24)
        self.assertEqual(array_len('_mTST'), 24)
        self.assertEqual(array_len('_mTLT'), 24)

    def test_wave_validity_function_and_explicit_doji_rule(self):
        self.assertIn('f_waveValidity(int _dir, int _from, int _to)', SRC)
        self.assertIn('bool _isDoji = _c == _o', SRC)
        self.assertIn('if _opposite and not _isDoji', SRC)
        self.assertNotIn('f_monoBetween', SRC)

    def test_run_tier_flags_in_tfstate_tuple(self):
        self.assertIn('bool _monoRun = false', SRC)
        self.assertIn('_monoRun := true', SRC)
        self.assertIn('_cfMonoRun[1]', SRC)
        self.assertIn('_m45Run, _c45Run', SRC)
        self.assertIn('_mWRun, _cWRun', SRC)

    def test_smart_latch_is_rung_level(self):
        self.assertIn('var int _srcRung', SRC)
        self.assertIn('f_rungValid(int _r, bool[] _okAll', SRC)
        self.assertNotIn('if _srcRung < 0 or not f_rungValid(_srcRung', SRC)
        self.assertIn('_srcRung := -1', SRC)
        self.assertNotIn('_latchDirOk', SRC)

    def test_chart_rung_closed_bars_only(self):
        self.assertIn('f_waveValidity(_cDir[1]', SRC)
        self.assertIn('fibA1Idx   := _cStrongIdx[1]', SRC)
        self.assertIn('_cLegIdx[1]', SRC)
        self.assertIn('fibTipConf := _cWeakConf[1]', SRC)

    def test_strict_run_labels_and_panel_row(self):
        self.assertIn('·STRICT', SRC)
        self.assertIn('·RUN', SRC)
        self.assertIn('"FIB SRC"', SRC)
        self.assertIn('_fibPanelTxt', SRC)
        self.assertIn('_lab + "✓"', SRC)
        self.assertIn('_lab + "✗"', SRC)
        self.assertNotIn('" Valid"', SRC)
        self.assertNotIn('" Invalid"', SRC)
        self.assertNotIn('" VALID "', SRC)
        self.assertIn('_fibReason := _srcRung >= 0 ? _chain : "— none valid"', SRC)

    def test_no_lower_tf_on_higher_chart(self):
        # Eligibility is TF >= chart everywhere in the ladder.
        self.assertIn('bool _elig = _r == 0 or (not na(_rsec) and _rsec >= _chartSec)', SRC)
        self.assertIn('180 >= _chartSec', SRC)
        self.assertIn('604800 >= _chartSec', SRC)

    def test_d5_confirmed_leg_requires_explicit_direction_match(self):
        self.assertIn('bool _dOk0 = _confDir1 != 0 and _chartDir1 == _confDir1', SRC)
        self.assertIn('bool _dOk = _cdir != 0 and _tcur == _cdir', SRC)
        self.assertNotIn('_tcur == 0 or _tcur == _cdir', SRC)
        self.assertNotIn('_chartDir1 == 0 or _chartDir1 == _confDir1', SRC)
        # Origin-break rule: close beyond the origin (1.0) anchor invalidates.
        self.assertIn('_cfMonoRun[1], close[1]', SRC)
        self.assertIn('float[] _tOrgPx, float[] _tClose', SRC)
        self.assertIn('_clx < _orgC', SRC)
        self.assertIn('_clx > _orgC', SRC)
        self.assertIn('_chartClose1 < _chartCurOrg', SRC)
        self.assertIn('_mTClose = array.from', SRC)
        # TF arrays have 24 entries: rung r current index is 2*(r-1), and
        # the confirmed flag in the 26-entry _okAll is 2*r+1 (image-65).
        self.assertIn('array.get(_tOrgPx, _ui)', SRC)
        self.assertIn('array.get(_okAll, 2 * _r + 1)', SRC)
        self.assertNotIn('array.get(_tOrgPx, 2 * _r)', SRC)
        self.assertNotIn('array.get(_okAll, _ci)', SRC)

    def test_d5_direction_truth_table(self):
        # Mirror of f_rungValid (TF-rung branch) after the D5 correction.
        def rung_valid(cur_ok, conf_ok, cdir, tcur, brk_cur=False, brk_conf=False):
            d_ok = (cdir != 0) and (tcur == cdir)
            return (cur_ok and not brk_cur) or (conf_ok and d_ok and not brk_conf)
        # Current direction undefined (0): confirmed leg must NOT validate.
        self.assertFalse(rung_valid(False, True, 2, 0))
        self.assertFalse(rung_valid(False, True, 1, 0))
        # Opposite directions: invalid.
        self.assertFalse(rung_valid(False, True, 2, 1))
        self.assertFalse(rung_valid(False, True, 1, 2))
        # Same non-zero direction: confirmed leg can validate the rung.
        self.assertTrue(rung_valid(False, True, 2, 2))
        self.assertTrue(rung_valid(False, True, 1, 1))
        # Zero confirmed direction never validates via the confirmed leg.
        self.assertFalse(rung_valid(False, True, 0, 0))
        # A valid current leg stands alone regardless of the confirmed leg.
        self.assertTrue(rung_valid(True, False, 0, 0))
        # Origin break: broken current leg falls through to the confirmed leg.
        self.assertTrue(rung_valid(True, True, 2, 2, brk_cur=True))
        # Origin break on both legs: rung invalid despite valid waves.
        self.assertFalse(rung_valid(True, True, 2, 2, brk_cur=True, brk_conf=True))
        self.assertFalse(rung_valid(True, False, 2, 2, brk_cur=True))
        self.assertFalse(rung_valid(True, True, 1, 1, brk_cur=True, brk_conf=True))

    def test_fixed_contexts_lookahead_on_uniform_confirmation(self):
        # f_tfState returns only [1]-shifted values, so lookahead_on aligns
        # every TF context to "state as of last closed TF bar" - the same
        # effective confirmation point as slot contexts and the [1] chart rung.
        self.assertEqual(SRC.count('lookahead = barmerge.lookahead_on, calc_bars_count = 3000'), 8)
        self.assertEqual(SRC.count('lookahead = barmerge.lookahead_off, calc_bars_count = 3000'), 0)

    def test_anchor_transfer_uses_context_values_unchanged(self):
        # Anchor prices/times come from the source-TF context tuple, never
        # recomputed from chart candles; the chart bar is resolved by time.
        self.assertIn('array.get(_mTST, _ti)', SRC)
        self.assertIn('array.get(_mTLT, _ti)', SRC)
        self.assertIn('array.get(_mTSP, _ti)', SRC)
        self.assertIn('array.get(_mTLP, _ti)', SRC)
        self.assertIn('f_findHtfAnchorBar(fibA1Time', SRC)
        self.assertIn('f_findHtfAnchorBar(fibA0Time', SRC)

    def test_input_minvals_and_autodetect_fixes(self):
        # Review hardening: minval guards on degenerate inputs.
        self.assertIn("'Strong bars to confirm direction', minval = 1", SRC)
        self.assertIn("'Weak or opposite bars before WAIT', minval = 1", SRC)
        self.assertIn("'Maximum macro age in hours', minval = 0", SRC)
        self.assertIn("'Volatility body multiple (xATR)', minval = 0.1", SRC)
        self.assertIn("'Label spacing in ATR', minval = 0.0", SRC)
        self.assertEqual(SRC.count('minval = 1, maxval = 500'), 2)
        self.assertIn('minval = 1, maxval = 200', SRC)
        self.assertIn('minval = 1, maxval = 3', SRC)
        # str.pos(x) == 0 only matches at position 0; use str.contains.
        self.assertNotIn('str.pos(', SRC)
        self.assertIn("str.contains(_autoTicker, 'PAXG')", SRC)
        self.assertIn("str.contains(_autoTicker, 'BTC')", SRC)
        self.assertIn('str.contains(_tkrUp, "BTCUSD")', SRC)
        # Dead single-option style input removed (Violet path was unconditional).
        self.assertNotIn('matrixStyle', SRC)
        self.assertIn('f_r1(float v)', SRC)

    def test_auto_unsupported_symbol_is_neutral_not_gold(self):
        # v4.4 scope is Crypto + Gold/Forex; other symbols in Auto must not
        # silently fall back to Gold/Forex rules.
        self.assertIn("_autoForex = syminfo.type == 'forex'", SRC)
        self.assertIn('_autoSupported = _autoGold or _autoCrypto or _autoForex', SRC)
        self.assertIn("marketMode == 'Auto' and (_autoGold or _autoForex)", SRC)
        self.assertNotIn("(marketMode == 'Auto' and not _autoCrypto)", SRC)
        self.assertIn("_deskMarketOk = marketMode != 'Auto' or _autoSupported", SRC)
        self.assertIn('Unsupported symbol in Auto', SRC)
        self.assertIn('UNSUPPORTED SYMBOL', SRC)
        self.assertNotIn('Choose the correct market', SRC)

    def test_presentation_closed_bar_labels_and_fib_row(self):
        # Closed-bar presentation layer (visual only, engine untouched).
        self.assertIn('HTF CLOSED (RAW)', SRC)
        self.assertIn('CURRENT LOCK', SRC)
        self.assertNotIn('CLOSED-BAR MATRIX', SRC)
        self.assertIn('"CLOSE SIGNAL"', SRC)
        self.assertIn('f_violetSignalText', SRC)
        self.assertIn('f_deskStatusIcon()', SRC)
        self.assertIn('f_deskStatusBg()', SRC)
        self.assertIn('"STATUS"', SRC)
        self.assertIn('△ EARLY LONG', SRC)
        self.assertNotIn('▽ EARLY LONG', SRC)
        self.assertIn('⊘ N/A • set Market Mode', SRC)
        # FIB SRC must not overwrite the RISK row (_rCau-1 == _rRisk before).
        self.assertIn('deskCompact ? 8 : 10, "FIB SRC"', SRC)
        self.assertNotIn('f_deskCell(0, _rCau - 1', SRC)
        self.assertNotIn('f_deskCell(1, _rCau - 1', SRC)

    def test_context_anchor_times_use_ring_buffer_not_time_history(self):
        # Security-context `time` buffers can be smaller than the 3000 guard
        # ("beyond the historical buffer" runtime error, image-55).
        self.assertEqual(SRC.count('array.new_int(3001, na)'), 2)
        self.assertNotIn('array.new(3001, na)', SRC)
        self.assertNotIn('array.new<int>', SRC)
        self.assertNotIn('time[bar_index - _oSi]', SRC)
        self.assertNotIn('time[bar_index - _tfLi]', SRC)
        self.assertNotIn('time[bar_index - _cfOSi]', SRC)
        self.assertNotIn('time[bar_index - _cfLi]', SRC)
        self.assertNotIn('time[_offS]', SRC)
        self.assertNotIn('time[_offL]', SRC)
        self.assertIn('array.get(_tRing, _oSi % 3001)', SRC)
        self.assertIn('array.get(_tRing, _hSi % 3001)', SRC)


if __name__ == '__main__':
    unittest.main()
