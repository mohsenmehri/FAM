"""Static regression checks; these do not compile or execute Pine."""
import re
import unittest
from pathlib import Path

S = Path('indicator/Wolf_MA_Violet_Emerald.pine').read_text()

class WolfDashboardChecks(unittest.TestCase):
    def test_request_budget_and_multiplexing(self):
        self.assertEqual(len(re.findall(r'\brequest\.security\(', S)), 25)
        self.assertIn('macroSlot1 = isGoldMode ? symDxy : symTotal', S)

    def test_data_gates_and_timeframe_guards(self):
        self.assertIn('macroReadyCur := macroReadyCur and marketReady', S)
        self.assertIn('sig_cur := marketReady ? "DATA?" : "CHECK MARKET"', S)
        for i in range(1, 5):
            self.assertIn(f'tfSecs{i} > chartSecs', S)
            self.assertIn(f'if not readyTF{i}', S)
            self.assertIn(f'lookahead = barmerge.lookahead_on, ignore_invalid_symbol = true)', S)

    def test_direction_uses_three_states_and_freshness(self):
        self.assertIn('src < e and e < e[1] ? -1 : 0', S)
        self.assertIn('time_close - stamp <= math.max(', S)
        self.assertIn('macroReadyCur = isGoldMode ?', S)

    def test_alerts_confirmed_edge_triggered(self):
        for kind in ('RuleLong', 'RuleShort', 'SignalLong', 'SignalShort'):
            self.assertRegex(S, rf'fire{kind} = barstate\.isconfirmed and macroReadyCur.*repeatAlerts or')

    def test_decision_is_closed_bar_and_safety_gated(self):
        self.assertIn("marketMode  = input.string('Auto'", S)
        self.assertIn('if barstate.isconfirmed\n    closedAt :=', S)
        self.assertIn('displayDecision = macroReadyCur ? closedDecision : "WAIT"', S)
        self.assertIn('else if sig_cur == "🟢 LONG"', S)
        self.assertIn('else if sig_cur == "🔴 SHORT"', S)
        self.assertIn('not a fixed inverse rule', S)
        self.assertIn('na(stamp) ? "NO DATA"', S)

    def test_ob_fallback_opt_in(self):
        self.assertIn('volumeFallback ? high - low : na', S)
        self.assertIn("volumeFallback = input.bool(false", S)

    def test_compact_matrix(self):
        self.assertIn('table.new(pos1, 6, 8', S)
        self.assertIn('table.new(overviewPos, 4, 11', S)
        self.assertIn('table.merge_cells(matrix, 0, 0, 5, 0)', S)
        self.assertIn("fibDisplay = input.string('Key levels'", S)
        self.assertIn('fibAvoidOverlap', S)
        for text in ('TREND', 'MACRO', 'BIAS', 'SCORE', 'SIGNAL'):
            self.assertIn('"' + text + '"', S)
        self.assertNotIn('```', S)

if __name__ == '__main__':
    unittest.main()
