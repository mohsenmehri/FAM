"""Reference inventory, not a TradingView or Pine runtime test."""
import re
import unittest
from pathlib import Path

BASE = Path('indicator/Wolf_MA_v4_3_original.pine').read_text()

class V43ReferenceChecks(unittest.TestCase):
    def test_reference_profile_selector_and_real_engines_exist(self):
        for label in ('1. Dual Structure (Swing + Internal)', '2. Inducement SMC (IDM)',
                      '3. Institutional MSS ★ (Sweep+Disp+FVG)', '4. ATR ZigZag + Asymmetric Pivot',
                      '5. All-in-One Pro (هر ۴ تا با هم)', '6. Custom (تنظیم دستی)'):
            self.assertIn(label, BASE)
        for variable in ('structProfile', 'htfSwingLock', 'enableIdmCustom', 'mssMinScore',
                         'atrZzMult', 'fiboAnchorMode'):
            self.assertGreater(len(re.findall(r'\b' + variable + r'\b', BASE)), 1)

if __name__ == '__main__':
    unittest.main()
