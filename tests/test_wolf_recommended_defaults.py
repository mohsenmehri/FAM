"""Recommended-default regressions.

Defaults below are the values suggested in
indicator/Wolf_MA_v43_Decision_Desk_FA.md for a 1m chart (the maintainer's
XAUUSD setup). Changing a Pine input default only affects new instances /
Defaults-reset; saved TradingView instances keep their stored inputs.
"""
import re
import unittest
from pathlib import Path

S = Path('indicator/Wolf_MA_v43_Decision_Desk.pine').read_text()


def first_arg(name):
    m = re.search(rf'^{name}\s*=\s*input(?:\.\w+)?\(\s*([^,]+)', S, re.M)
    assert m, name
    return m.group(1).strip()


class RecommendedDefaults(unittest.TestCase):
    def test_structure_profile_default_is_dual(self):
        # Profile 1 (Dual): strictest swing pullback (23.6% / 1.5 ATR / 4 bars)
        # filters 1m noise; MSS tagging stays available via enableMssPresets.
        self.assertEqual(first_arg('structProfile'),
                         "'1. Dual Structure (Swing + Internal)'")
        self.assertIn("dualSwingPbPct     = input.float(23.6,", S)
        self.assertIn("dualSwingPbAtr     = input.float(1.5,", S)
        self.assertIn("dualSwingPbBars    = input.int(4,", S)
        self.assertIn("enableMssPresets   = input.bool(true", S)

    def test_htf_fibo_lock_off_by_default_anchored_15m(self):
        self.assertEqual(first_arg('htfSwingLock'), 'false')
        self.assertEqual(first_arg('htfSwingTF'), "'15'")
        # Lock only activates strictly above the chart TF (inert on 15m+ charts).
        self.assertIn('_htfLockActive = htfSwingLock and _htfSwSec > _htfChartSec', S)

    def test_timeframe_defaults_for_1m_chart(self):
        self.assertEqual(first_arg('ticker1TFCustom'), "'5'")
        self.assertEqual(first_arg('ticker2TFCustom'), "'15'")
        self.assertEqual(first_arg('ticker3TFCustom'), "'60'")
        self.assertEqual(first_arg('ticker4TFCustom'), "'240'")

    def test_comment_header_removed_for_token_limit(self):
        # CE10117: comments do not count toward compiled tokens, but the user
        # requested a comment-free file; only the required //@version remains.
        # Compiled-size savings come from removed input tooltip/minval/step/inline args.
        self.assertNotIn('PASTE-READY', S)
        self.assertNotIn('HOW TO PASTE', S)
        self.assertTrue(S.startswith('//@version=6'))

    def test_desk_defaults_match_guide(self):
        self.assertEqual(first_arg('deskConfirmBars'), '3')
        self.assertEqual(first_arg('deskExitBars'), '3')
        self.assertEqual(first_arg('deskMaxAge'), '1')
        # confirmOnClose input removed: its only consumer (_barConfirmed) was dead code.
        self.assertNotIn('confirmOnClose = input', S)
        self.assertEqual(first_arg('matrixStyle'), "'Violet Emerald'")
        self.assertEqual(first_arg('deskPosInput'), "'Bottom Left'")


if __name__ == '__main__':
    unittest.main()
