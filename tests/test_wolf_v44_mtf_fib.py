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
        self.assertIn('if _srcRung < 0 or not f_rungValid(_srcRung', SRC)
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
        self.assertIn('_fibReason := _srcRung >= 0 ? _chain : "— none valid"', SRC)

    def test_no_lower_tf_on_higher_chart(self):
        # Eligibility is TF >= chart everywhere in the ladder.
        self.assertIn('bool _elig = _r == 0 or (not na(_rsec) and _rsec >= _chartSec)', SRC)
        self.assertIn('180 >= _chartSec', SRC)
        self.assertIn('604800 >= _chartSec', SRC)


if __name__ == '__main__':
    unittest.main()
