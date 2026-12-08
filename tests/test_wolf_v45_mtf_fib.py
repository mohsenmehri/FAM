import hashlib
import pathlib
import re
import unittest

SRC = pathlib.Path('indicator/Wolf_MA_v45_MTF_Fib.pine').read_text()
V44 = pathlib.Path('indicator/Wolf_MA_v44_MTF_Fib.pine').read_text()
PIV = pathlib.Path('piv/Wolf_MA_v45_PIV_Test.pine').read_text()

V44_SHA = '2f50cb1a51aa30ee6d6eec2ab0dd1903fe4b752c0561425b78040d1940482609'
PIV_SHA = 'b1404c4b280ab717b9a14682450aa676a8626a5b40416922138fa3b74472b237'


def type_fields(name, src=SRC):
    m = re.search(r'type ' + name + r'\n((?:    .+\n)+)', src)
    assert m, name
    return [ln.strip() for ln in m.group(1).splitlines() if ln.strip()]


class WolfV45Tests(unittest.TestCase):
    def test_immutable_baselines_unchanged(self):
        self.assertEqual(hashlib.sha256(V44.encode()).hexdigest(), V44_SHA)
        self.assertEqual(hashlib.sha256(PIV.encode()).hexdigest(), PIV_SHA)
        self.assertEqual(V44.count('request.security('), 34)

    def test_request_budget_35_with_chart_rung(self):
        # v44 34 sites + 1 chart-rung TfState request = 35/40 calls.
        # UDT objects count as 1 element each: 13 TfState + 1 HtState + 42 desk.
        self.assertEqual(SRC.count('request.security('), 35)
        self.assertIn("indicator('Wolf M-A v4.5", SRC)
        self.assertIn('TfState.new(', SRC)
        self.assertIn('HtState.new(', SRC)
        self.assertEqual(len(type_fields('TfState')), 29)
        self.assertEqual(len(type_fields('HtState')), 9)

    def test_pivotright_two_layer_guard(self):
        # Layer 1: minval=1 on all four PivotRight source inputs.
        for name in ('dualSwingPivR', 'atrPivRight', 'structPivotRight', 'structPivotLen'):
            m = re.search(r'^' + name + r'\s*= input\.int\(.*$', SRC, flags=re.M)
            self.assertIsNotNone(m, name)
            self.assertIn('minval = 1', m.group(0))
        # Layer 2: single internal guard at the only _effSwPivR assignment.
        self.assertEqual(SRC.count('_effSwPivR      ='), 1)
        self.assertIn('math.max(1, (_isProfDual or _isProfAll)', SRC)

    def test_experimental_thresholds_are_initial_baseline(self):
        for text in ("input.float(1.5, 'Min wave range / ATRref (G2)'",
                     "input.float(40.0, 'Early birth min score'",
                     "input.float(35.0, 'Early drop score (hysteresis)'",
                     "input.float(55.0, 'Promotion min confScore'",
                     "input.int(2, 'Pullback witness bars (path 2)'",
                     "input.int(14,"):
            self.assertIn(text, SRC)
        self.assertIn('INITIAL EXPERIMENTAL values', SRC)
        self.assertIn('No optimality claim', SRC)

    def test_method_a_main_c_only_comparison(self):
        self.assertIn("input.string('A - First Valid Upward', 'Source selection method'", SRC)
        self.assertIn("'C - Tier/Streak (Comparison)'", SRC)
        self.assertIn('C ONLY: freshness bars', SRC)
        self.assertIn('C ONLY: selection streak N', SRC)
        # Action selection falls back to A unless C is explicitly chosen.
        self.assertIn("qSelMethod == 'C - Tier/Streak (Comparison)' ? _qSelC : _qSelA", SRC)

    def test_two_slots_and_promotion_order(self):
        self.assertIn('var bool _qeAct = false', SRC)
        self.assertIn('var bool _qcAct = false', SRC)
        # No new Early birth on a Promotion bar.
        self.assertIn('not _qPromoBar and not _qeAct', SRC)
        # G6-bind equality at binding moment only.
        self.assertIn('_tfBT == _tfLP and _tfBTi == _tfLi', SRC)
        # G7: bindBar > bosTgtIdx; IDM same-bar wave stays Early for life.
        self.assertIn('_qbBindBar > _qbBosIdx', SRC)
        self.assertIn('PROMOTION_REJECTED_IDM_SAMEBAR', SRC)
        # Both Promotion paths require a BOS close.
        self.assertIn('bool _bosClose = _qbBound and', SRC)
        self.assertIn('bool _path1 = _bosClose and _tfWC', SRC)
        self.assertIn('bool _path2 = _bosClose and not _tfWC', SRC)

    def test_score_formula_components(self):
        self.assertIn('f_qFive(int _dir, float _orgPx, int _orgIdx, float _endPx, int _endIdx, float _atr, int _bindBar, float _bosPx)', SRC)
        self.assertIn('25.0 * math.max(0.0, math.min(1.0, (_range / _atr) / 3.0))', SRC)
        self.assertIn('20.0 * math.max(0.0, math.min(1.0, _net / _path))', SRC)
        self.assertIn('0.382', SRC)
        self.assertIn('/ 85.0 * 100.0', SRC)

    def test_score_identity_mirror_numeric(self):
        # Design numeric example: Origin 2600@100, bosTgt 2700@110, bind 115,
        # Promotion 117, ATRref 40. Frozen five = 57.6958.., pbDepth 0.20.
        closes_wave = [2605, 2610, 2622, 2635, 2648, 2660, 2672, 2680, 2688, 2692, 2696]
        path = sum(abs(b - a) for a, b in zip(closes_wave, closes_wave[1:]))
        net = abs(closes_wave[-1] - closes_wave[0])
        rng, atr, gap = 100.0, 40.0, 10
        disp = 25.0 * min(1.0, (rng / atr) / 3.0)
        eff = 20.0 * min(1.0, net / path)
        cont = 15.0 * (1.0 - 8.0 / rng)          # oppBodies = 8 (design example)
        bos = 15.0 * min(1.0, ((2703 - 2700) / atr) / 2.0)
        speed = 10.0 * min(1.0, (rng / gap) / atr)
        five = disp + eff + cont + bos + speed
        self.assertAlmostEqual(five, 57.6958, places=3)
        early_at_promo = five / 85.0 * 100.0
        pb_depth = (2700 - 2680) / rng
        pb_pts = 15.0 * max(0.0, min(1.0, 1.0 - abs(pb_depth - 0.382) / 0.382))
        conf = five + pb_pts
        self.assertAlmostEqual(conf, 0.85 * early_at_promo + pb_pts, places=9)
        self.assertAlmostEqual(conf, 65.549, places=2)

    def test_entry_scan_contract(self):
        self.assertIn('f_qEntryInit(int _dir, float _orgPx, float _endPx, int _endIdx, int _promoIdx)', SRC)
        self.assertIn('(1.0 - 0.707)', SRC)
        self.assertIn('_win > 500', SRC)
        self.assertIn('_dir == 2 ? _lo <= _e : _hi >= _e', SRC)

    def test_registry_retire_before_allocate_and_caps(self):
        # Retire (state=3/reason=2) is recorded before the first allocation push.
        self.assertLess(SRC.index('array.set(_rState, _liveIdx, 3)'),
                        SRC.index('array.push(_rRung, _r)'))
        self.assertIn('array.set(_rReason, _liveIdx, 2)', SRC)
        self.assertIn('REGISTRY_SATURATED', SRC)
        self.assertIn('input.int(512,', SRC)
        self.assertIn('input.int(4096,', SRC)
        self.assertIn('PROVISIONAL - pending overflow/memory test', SRC)
        # Parallel record arrays stay in sync: 19 pushes / 19 removes.
        self.assertEqual(SRC.count('array.push(_r'), 19)
        self.assertEqual(SRC.count('array.remove(_r'), 19)

    def test_gap_table_selected_only(self):
        self.assertIn('_gcode := 15', SRC)   # OPEN_AT_LEVEL
        self.assertIn('_gcode := 13', SRC)   # LEVEL_TRADED_THROUGH
        self.assertIn('_gcode := 14', SRC)   # LEVEL_TOUCHED
        # Background touches are log-only (obs flag), never terminal state=2.
        self.assertIn('array.set(_rObs, _bi, true)', SRC)

    def test_ce10117_token_reductions(self):
        # TV run: CE10117 at 100631 tokens (limit 100256). Unused chart-side
        # extractions and the dead f_rungValid helper were removed; the UDT
        # fields themselves (29) and in-context logic are unchanged.
        self.assertNotIn('f_rungValid(int _r', SRC)
        for var in ('_eScore0', '_cEv0', '_cOrgIdx0', '_mRun0', '_cfRun0',
                    '_eScore3m', '_m3Run', '_c3Run', '_mWRun', '_cWRun'):
            self.assertNotIn(var + ' = na(', SRC)
        self.assertNotIn('_qOrgIdxA = array.from(', SRC)
        self.assertNotIn('_fibTcA1T', SRC)
        # Fields still delivered by the UDT (design contract unchanged).
        self.assertEqual(len(type_fields('TfState')), 29)

    def test_ce10117_live_code_reduction(self):
        # The first CE10117 fix removed only dead code, which the Pine
        # compiler eliminates before token counting (count stayed 100631).
        # This cut removes LIVE display-only code instead: the optional
        # Early fib fallback (default off), its _qCur* arrays, the mono-field
        # chart extractions that fed only that fallback, and the panel
        # record-text lookup loop. Core slots/score/registry are unchanged.
        self.assertNotIn('_earlyShown', SRC)
        self.assertNotIn('_qCurDirA', SRC)
        self.assertNotIn('qShowEarly', SRC)
        self.assertNotIn('_recTxt', SRC)
        self.assertNotIn('_mDir0 = na(', SRC)
        self.assertNotIn('_m3Dir = na(', SRC)
        self.assertNotIn('_mWDir = na(', SRC)
        # Core paths still present.
        self.assertIn('bool _qcAct = false', SRC)
        self.assertIn('f_qFive(', SRC)
        self.assertIn('_qSelAct = qSelMethod ==', SRC)

    def test_no_legacy_tuple_destructuring_for_tfstate(self):
        self.assertNotIn('[_trend[1], math.round(_conf[1])', SRC)
        self.assertNotIn('_cfOSP', SRC)
        self.assertNotIn('f_rungValid(_r, _mOkAll', SRC)


if __name__ == '__main__':
    unittest.main()
