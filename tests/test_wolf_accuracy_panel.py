"""Accuracy/usefulness regressions for the Decision Desk panel.

Static source checks only: Pine is not compiled and TradingView runtime
behavior (feeds, Replay, alerts) is not exercised here.
"""
import re
import unittest
from pathlib import Path

S = Path('indicator/Wolf_MA_v43_Decision_Desk.pine').read_text()


class AccuracyPanelChecks(unittest.TestCase):
    def test_bias_is_rule_index_not_percent(self):
        # f_biasText / f_shortBias must not append "%" (read as probability/win rate).
        self.assertNotIn('"Long " + str.tostring(_lb, "#.#") + "%"', S)
        self.assertNotIn('"Short " + str.tostring(_sb, "#.#") + "%"', S)
        self.assertNotIn('"L" + str.tostring(_lb, "#.#") + "%"', S)
        self.assertNotIn('"N50%"', S)
        self.assertIn('"Neutral 50"', S)
        self.assertIn('"LONG idx "', S)

    def test_trend_confidence_not_hyped_as_score(self):
        self.assertIn('"T-IDX"', S)
        self.assertNotIn('"T-CONF"', S)
        self.assertNotIn('str.tostring(_v) + "🔥"', S)
        self.assertIn('idx≠win%', S)

    def test_mixed_direction_never_rendered_as_bear_or_weak(self):
        for helper in ('f_dirBullBear', 'f_dirInv', 'f_dirDxy', 'f_dirY10', 'f_dirVix'):
            self.assertIn(helper, S)
        self.assertIn('_d == -1 ? "Bear 🔴" : "— ?"', S)
        self.assertIn('_d == -1 ? "Weak 🟢" : "— ?"', S)
        # TF labels are built from the three-state direction, not the boolean up-flag.
        self.assertIn('btcd_tf1 = f_dirBullBear(_md2_1)', S)
        self.assertIn('usdtd_tf4 = f_dirInv(_md3_4)', S)
        self.assertIn('dxy_cur = f_dirDxy(_deskDir1)', S)
        self.assertNotIn('f_bullBear(slot', S)
        self.assertNotIn('f_dxyLbl(slot', S)

    def test_frozen_plan_captured_at_confirmation(self):
        for var in ('deskEntry', 'deskSL', 'deskTP1', 'deskTP2', 'deskRiskAtr', 'deskStateAge'):
            self.assertIn('var float ' + var if var != 'deskStateAge' else 'var int deskStateAge', S)
        self.assertIn('int _deskPrevState = deskState', S)
        self.assertIn('deskState == 1 and _deskPrevState != 1', S)
        self.assertIn('deskSL := close - _deskRiskLong', S)
        self.assertIn('deskSL := close + _deskRiskShort', S)
        self.assertIn('deskStateAge += 1', S)
        # Plan clears when no confirmed state remains.
        self.assertIn('deskSL := na', S)

    def test_live_r_multiple_and_breach_flag(self):
        self.assertIn('float deskCurR', S)
        self.assertIn('(close - deskEntry) / deskRisk', S)
        self.assertIn('deskCurR <= -1', S)
        self.assertIn('" • SL breached"', S)
        self.assertIn('"PLAN @CONFIRM"', S)
        self.assertIn('"RISK • LIVE"', S)

    def test_htf_snapshot_distinguishes_range_from_unset(self):
        self.assertIn('"HTF RANGE/NEUTRAL"', S)
        self.assertIn('"NO HTF SET (TF<=CHART)"', S)
        self.assertIn('" • vs HTF"', S)

    def test_gold_zone_row_instead_of_duplicate_dxy(self):
        self.assertIn('deskClosedZone := na(midPoint)', S)
        self.assertIn('isGoldMode ? "ZONE • CLOSE" : "DXY • CLOSE"', S)
        self.assertIn('" • premium zone"', S)
        self.assertIn('" • discount zone"', S)

    def test_desk_transition_alerts_carry_plan_prices(self):
        self.assertIn("'🐺 DESK ' + (deskNewLong ? 'LONG' : 'SHORT')", S)
        self.assertIn('if (deskNewLong or deskNewShort) and not na(deskSL)', S)
        self.assertIn("alert('🐺 DESK WAIT | '", S)
        self.assertIn('if (deskEarlyLong or deskEarlyShort) and not na(deskEarlySL)', S)

    def test_drawings_clamped_to_safe_buffer(self):
        # 4500 caused runtime errors in Replay (historical buffer limit ~3417):
        # offset beyond buffer at the fibo line draw. 500 stays within buffers
        # and matches the 480-bar HTF anchor search depth.
        self.assertIn('MAX_DRAW_HIST = 500', S)
        self.assertNotIn('MAX_DRAW_HIST = 4500', S)

    def test_decision_latched_on_closed_bar_gate(self):
        self.assertIn('var bool deskDataOkClosed = false', S)
        self.assertIn('deskDataOkClosed := _deskDataOkEff', S)
        self.assertIn('not deskDataOkClosed ? "WAIT" : deskState == 0 and deskEarlyDir == 1 ? "EARLY LONG (" + deskEarlyKind + ")"', S)

    def test_fibo_levels_drawn_when_guide_anchor_unavailable(self):
        # The diagonal guide is drawn by exact HTF anchor times (bar_time), clipped/extended
        # across the draw window, so it no longer hides when the leg predates the chart
        # search window; levels always draw from HTF-state prices.
        self.assertIn('if isCurrentStructToShow and fibDir != 0', S)
        self.assertIn('bool _guideOk = showFiboAnchorGuide and not _htfAnchorMissing', S)
        self.assertIn('na(fibA1Idx) ? math.max(bar_index - MAX_DRAW_HIST, 0)', S)
        self.assertIn('_offS >= 0 and _offS <= _maxBack ? time[_offS] : na', S)
        self.assertIn('_offL >= 0 and _offL <= _maxBack ? time[_offL] : na', S)
        self.assertIn('HTF anchor guide unavailable • levels shown', S)
        # Anchor search depth must cover multi-day legs on a 1m chart (was 480 bars = 8h).
        self.assertIn('ANCHOR_SEARCH_BARS = 3000', S)
        self.assertIn('int _lim = math.min(bar_index, ANCHOR_SEARCH_BARS)', S)
        self.assertIn('line.set_xy1(fiboAnchorLine, _gVis ? _gT1 : int(na), _gVis ? _gP1 : float(na))', S)
        self.assertIn('float _gP1   = fibA1Price + _slope * (_gT1 - fibA1Time)', S)
        self.assertIn('label.set_xy(fiboAnchor1Dot, fibA1Time, fibA1Price)', S)
        self.assertIn('fibA1Time   := _htfStrongT', S)
        self.assertIn('_htfAnchorMissing = _htfLockActive and (fibDir == 0 or na(fibA1Time)', S)

    def test_panel_macro_rows_use_closed_bar_snapshot(self):
        self.assertIn('var int deskClosedDir1 = 0', S)
        self.assertIn('deskClosedDir1 := _deskDir1', S)
        self.assertIn('f_deskStatus(deskClosedDir2, deskClosedSlotTime2)', S)
        self.assertIn('"DXY • CLOSE"', S)
        self.assertNotIn('"DXY • LIVE"', S)
        self.assertIn('_macroSnapDue', S)
        self.assertIn('time_close % int(_htfSwSec * 1000.0) == 0', S)
        self.assertNotIn('"DATA • LIVE"', S)

    def test_review_fixes_buffer_theme_compact(self):
        self.assertIn('max_bars_back = 3000', S)
        self.assertIn('table.delete(desk)', S)
        self.assertIn("chartTheme  = input.string('Dark', 'Chart Theme'", S)
        self.assertIn('_isLight ? _pc244_244_248 : tblBg', S)
        self.assertIn('deskCompact ? 11 : 13', S)
        self.assertIn('bar_index - fibA1Idx <= ANCHOR_SEARCH_BARS', S)
        self.assertNotIn('time[fibA1Idx]', S)
        self.assertNotIn('time[fibA0Idx]', S)
        self.assertIn('time[bar_index - fibA1Idx]', S)
        self.assertIn('time[bar_index - fibA0Idx]', S)
        self.assertIn("fiboCustomLevels = input.string('', 'Custom fibo values (override)'", S)
        self.assertIn("str.split(fiboCustomLevels, ',')", S)

    def test_early_layer_and_risk_inputs(self):
        self.assertIn('var int deskEarlyDir = 0', S)
        self.assertIn('"EARLY LONG ("', S)
        self.assertIn('"EARLY SHORT ("', S)
        self.assertIn("'Decision Desk EARLY LONG SETUP'", S)
        self.assertIn("'Decision Desk EARLY LONG STREAK'", S)
        self.assertIn("'Decision Desk EARLY SHORT SETUP'", S)
        self.assertIn("deskTP1Mult = input.float(1.0", S)
        self.assertIn('deskStreak >= deskConfirmBars and _deskRiskOk', S)
        self.assertIn('_deskRiskLong * deskTP1Mult', S)
        self.assertIn('Risk out of range • confirmation rejected', S)
        self.assertNotIn('? :', S)
        self.assertIn('deskDataOkClosed ? _pc180_30_50 : deskState == 0', S)

    def test_soft_macro_early_setup_and_vol_guard(self):
        self.assertIn("deskMacroMode = input.string('Hard gate', 'Macro gate mode'", S)
        self.assertIn("_deskDataOkEff = deskMacroMode == 'Soft (advisory)' ? _deskDataOkSoft : deskMacroMode == 'Ignore macro' ? _deskDataOkIgnore : _deskDataOk", S)
        self.assertIn('deskDataOkClosed := _deskDataOkEff', S)
        self.assertIn('_earlyLongSetup = deskEarlySetup and _deskVolOk and _sweepLow3 and _dispBull3 and _iBull5', S)
        self.assertIn('deskStreak >= deskConfirmBars and _deskRiskOk and _deskVolOk', S)
        self.assertIn('_regimeVolatile =', S)
        self.assertIn('range: reversals only', S)

    def test_conf_array_is_int(self):
        self.assertIn('int[]  _aCONF', S)
        self.assertNotIn('float[]  _aCONF', S)

    def test_ignore_macro_early_kinds_and_legacy_vol_gate(self):
        self.assertIn("'Ignore macro'", S)
        self.assertIn('_deskDataOkIgnore = _deskMarketOk', S)
        self.assertIn('macro ignored', S)
        self.assertIn('var string deskEarlyKind', S)
        self.assertIn('deskEarlyKind :=', S)
        self.assertIn('_legacyVolOk = not deskVolGateLegacy or not _regimeVolatile', S)
        self.assertEqual(S.count('and _legacyVolOk'), 1)  # only unified RULE alert if remains; 16 legacy alertconditions removed for CE10117 (104893 > 100256)

    def test_directional_gold_macro_and_risk_range_gate(self):
        self.assertIn('_macro == "RiskOff" ? -20.0', S)
        self.assertIn('_macro == "Inflation" ? -10.0', S)
        self.assertIn('_macro == "TightUSD" ? -20.0', S)
        self.assertIn('_macro == "TightUSD" ? 22.0', S)
        self.assertIn("deskMinRiskAtr = input.float(0.0", S)
        self.assertIn("deskMaxRiskAtr = input.float(3.0", S)
        self.assertIn('bool _deskRiskOkLong = (deskMaxRiskAtr <= 0 or _deskRiskAtrLong <= deskMaxRiskAtr)', S)
        self.assertIn('bool _deskRiskOkShort = (deskMaxRiskAtr <= 0 or _deskRiskAtrShort <= deskMaxRiskAtr)', S)
        self.assertIn('bool _deskRiskOk = deskRaw == 1 ? _deskRiskOkLong : _deskRiskOkShort', S)
        self.assertEqual(S.count('and _deskRiskOkLong'), 2)
        self.assertEqual(S.count('and _deskRiskOkShort'), 2)
        self.assertIn('_macro == "AltSeason" ? 20.0', S)
        self.assertIn('_macro == "AltSeason" ? -20.0', S)

    def test_f_px_helper_not_recursive(self):
        self.assertIn('f_px(float v) =>\n    str.tostring(v, format.mintick)', S)
        self.assertNotIn('f_px(float v) =>\n    f_px(v)', S)

    def test_no_new_request_security_sites(self):
        # 32 request.security executions: 26 original + 6 fixed-list mono TFs
        # (3m/30m/2H/3H/12H/1D) added per user order; calls stay unrolled/direct.
        self.assertEqual(len(re.findall(r'\brequest\.security\(', S)), 32)
        self.assertNotIn('f_slotReq', S)


if __name__ == '__main__':
    unittest.main()
