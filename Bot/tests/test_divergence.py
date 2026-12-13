"""Run with python3 Bot/tests/test_divergence.py (Python 3 + g++, no terminal or broker)."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
EA = (HERE.parent / 'v2_research_export_v2_live_p3_multimode_default_aggressive_step_features_patched.mq5').read_text(encoding='utf-8')


def section(start, end):
    i = EA.index(start)
    return EA[i:EA.index(end, i + len(start))]


def portable_source():
    # Compile actual EA code, not a Python reimplementation. Replace terminal
    # I/O (render, journal, broker entry) with the test's recording callbacks.
    source = '\n'.join((
        section('enum ENUM_PIVOT_CONFIG ', ';') + ';',
        section('enum ENUM_REFERENCE_MA_MODE ', 'input group "=============== General Settings'),
        '\n'.join(re.findall(r'^input [^\n]+? (?:inp_rsi_over\w+|inp_pivot_zone_config_\d|inp_trade_(?:long|short)_positions)\s*=.*?;', EA, re.M)),
        section('bool CheckZoneConfig(', 'bool CheckRSIRange('),
        section('bool ReferenceMAValid(', 'bool ValidateInputs('),
        section('// --- Divergence.txt: closed-bar signal engine', 'void ReferenceReplayLog('),
        'void ReferenceReplayLog(string, datetime, double);',
        section('void ReferenceReplayFill(', 'void ReferenceDrawPattern('),
        'void ReferenceDrawPattern(bool, const SReferencePattern &);',
        'void ReferenceHandleSignal(bool, const SReferencePattern &, const MqlRates &);',
        section('void ReferenceProcessClosedBar(', 'bool DIV3_SelectAlignedRSI('),
    ))
    source = re.sub(r'^input group .*$', '', source, flags=re.M)
    source = re.sub(r'^input ', '', source, flags=re.M)
    return re.sub(r'\b(double|MqlRates) (closes|rates|bars)\[\];', r'std::vector<\1> \2;', source)


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        path = Path(temp.name)
        (path / 'reference.inc').write_text(portable_source(), encoding='utf-8')
        (path / 'positions.inc').write_text(
            section('bool ReferenceModificationOK(', 'bool ReferenceSetPendingTargets(') +
            section('bool ReferenceBasketAverage(', 'void ManageReferenceSetup('), encoding='utf-8')
        cls.runner = path / 'cases'
        subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-pedantic',
                        '-I', path, HERE / 'divergence_cases.cpp', '-o', cls.runner], check=True)

    def test_strategy(self):
        for case in ('indicators', 'ties', 'pairs', 'filters', 'bull', 'bear', 'zones',
                     'overlap', 'ladder', 'fees', 'path', 'gaps', 'positions'):
            with self.subTest(case=case):
                subprocess.run([self.runner, case], check=True)

    def test_live_path_separation(self):
        live = section('void ManageReferenceSetup(', 'void CheckTakeProfit(')
        self.assertNotRegex(live, r'\b(?:iHigh|iLow|ProcessNominalBasketTarget|CheckTakeProfit)\(')
        self.assertIn('ReferenceSetPositionTargets(idx, target)', live)
        self.assertIn('ReferenceBasketAverage(idx, average)', live)
        self.assertIn('CancelReferencePendingOrders(idx)', live)
        orders = section('bool ReferencePlaceLimitEntry(', 'bool ReferenceBasketAverage(')
        self.assertIn('g_trade.BuyLimit(', orders)
        self.assertIn('g_trade.SellLimit(', orders)
        self.assertNotIn('PlaceEntry(', orders)
        fills = section('void OnTradeTransaction(', 'void OnTrade()')
        self.assertIn('ManageReferenceSetup(i)', fills)
        self.assertNotIn('ReferenceProcessNewBar', fills)
        self.assertNotIn('g_trade.', section('// --- Tester-only', '// --- request.security'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
