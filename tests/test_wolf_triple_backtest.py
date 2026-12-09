"""Regression tests for the independent triple-divergence audit tool."""
import unittest
from pathlib import Path

from tools import wolf_triple_backtest as w


PINE_SOURCE = Path("indicator/WOLF_Triple_Divergence_MT5_v10.pine").read_text()


class ExecutionSemantics(unittest.TestCase):
    def test_pine_percent_commission_is_not_a_fractional_percent(self):
        execution = w.ExecutionConfig(model="pine", tick=0.01)
        self.assertEqual(execution.commission_rate, 0.000008)
        self.assertAlmostEqual(w.commission_for(2000.0, 1, execution), 0.016)
        self.assertAlmostEqual(w.commission_for(2000.0, 2, execution), 0.032)

    def test_pine_tick_rounding_is_half_up(self):
        self.assertEqual(w.round_tick(1822.785, 0.01), 1822.79)
        self.assertEqual(w.round_tick(1822.784, 0.01), 1822.78)

    def test_pine_fills_have_no_synthetic_spread_or_slippage(self):
        execution = w.ExecutionConfig(model="pine", tick=0.01)
        self.assertEqual(w.execute(1822.785, 0.20, 1, True, execution), 1822.79)
        self.assertEqual(w.execute(1822.785, 0.20, -1, False, execution), 1822.79)

    def test_conservative_fills_include_half_spread_and_adverse_slippage(self):
        execution = w.ExecutionConfig(model="conservative", tick=0.001,
                                      slippage=0.02, use_spread=True)
        self.assertAlmostEqual(w.execute(2000.0, 0.20, 1, True, execution), 2000.12)
        self.assertAlmostEqual(w.execute(2000.0, 0.20, 1, False, execution), 1999.88)
        self.assertAlmostEqual(w.execute(2000.0, 0.20, -1, True, execution), 1999.88)
        self.assertAlmostEqual(w.execute(2000.0, 0.20, -1, False, execution), 2000.12)

    def test_exploded_legs_preserve_setup_pnl(self):
        execution = w.ExecutionConfig(model="pine", tick=0.01)
        legs = [
            w.Leg(1, 2000.0, 2000.0, w.commission_for(2000.0, 1, execution), 10),
            w.Leg(2, 1999.0, 1999.0, w.commission_for(1999.0, 2, execution), 11),
        ]
        exit_fee = sum(w.commission_for(2001.0, leg.qty, execution) for leg in legs)
        gross = sum(leg.qty * (2001.0 - leg.price) for leg in legs)
        setup = w.SetupTrade(1, 9, 10, 12, legs, 2001.0, exit_fee, gross,
                             gross - sum(leg.commission for leg in legs) - exit_fee,
                             False, "all")
        exploded = w.explode_legs([setup], execution)
        self.assertEqual(len(exploded), 2)
        self.assertAlmostEqual(sum(t.net_pnl for t in exploded), setup.net_pnl)


class PineStructure(unittest.TestCase):
    def test_v10_keeps_minor_bearish_signal_path(self):
        self.assertIn("[minorBS, minorSS] = processPivot", PINE_SOURCE)
        self.assertIn("bearSignal = majorSS or midSS or minorSS or superSS", PINE_SOURCE)

    def test_v10_uses_same_bar_rsi_pivots_and_consecutive_structure(self):
        self.assertIn('rsiPivotLeft = input.int(2, "RSI pivot left bars"', PINE_SOURCE)
        self.assertIn("int p1 = k - 4", PINE_SOURCE)
        self.assertIn("int p2 = k - 2", PINE_SOURCE)
        self.assertIn("int p3 = k", PINE_SOURCE)
        self.assertIn("int h12 = k - 3", PINE_SOURCE)
        self.assertIn("int h23 = k - 1", PINE_SOURCE)

    def test_v10_quality_gates_are_explicit_and_slope_decay_optional(self):
        self.assertIn('engineMode = input.string("Advanced"', PINE_SOURCE)
        self.assertIn("minRsiStep = input.float(0.5", PINE_SOURCE)
        self.assertIn("minCorrectionAtr = input.float(0.25", PINE_SOURCE)
        self.assertIn("requireSlopeDecay = input.bool(false", PINE_SOURCE)


if __name__ == "__main__":
    unittest.main()
