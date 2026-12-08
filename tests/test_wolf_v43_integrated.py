"""Static preservation checks; no Pine compilation or runtime simulation."""
import re
import unittest
from pathlib import Path

BASE = Path('indicator/Wolf_MA_v4_3_original.pine').read_text()
NEW = Path('indicator/Wolf_MA_v43_Decision_Desk.pine').read_text()

# Extract balanced input expressions while respecting quoted strings.
def inputs(src):
    result = {}
    pattern = re.compile(r'^\s*(\w+)\s*=\s*input(?:\.\w+)?\(', re.M)
    for match in pattern.finditer(src):
        depth, quote, escaped, end = 1, None, False, match.end()
        while end < len(src) and depth:
            ch = src[end]
            if quote:
                if escaped: escaped = False
                elif ch == '\\': escaped = True
                elif ch == quote: quote = None
            elif ch in "\"'": quote = ch
            elif ch == '(': depth += 1
            elif ch == ')': depth -= 1
            end += 1
        if depth: raise ValueError(match.group(1))
        result[match.group(1)] = src[match.start():end].strip()
    return result


def _norm(x):
    # CE10117 token trim removed tooltip/minval/step/inline args from the new
    # file only; strip them from both sides (and collapse whitespace) before comparing.
    x = re.sub(r",\s*tooltip\s*=\s*'(?:[^'\\]|\\.)*'", "", x)
    x = re.sub(r",\s*minval\s*=\s*-?[\d.]+", "", x)
    x = re.sub(r",\s*step\s*=\s*-?[\d.]+", "", x)
    x = re.sub(r",\s*inline\s*=\s*'(?:[^'\\]|\\.)*'", "", x)
    x = re.sub(r"\s+", " ", x).strip()
    return re.sub(r"\s*([,()])\s*", r"\1", x)

class IntegratedV43Checks(unittest.TestCase):
    def test_original_inputs_retained_with_documented_label_and_tooltip_changes(self):
        original, merged = inputs(BASE), inputs(NEW)
        # sepColor/displayMode were dead inputs (only used by the removed
        # Original v4.3 style / never read); the Order Block + FVG input groups
        # were removed entirely per user request (OB/FVG systems deleted).
        removed_dead_inputs = {'sepColor', 'displayMode', 'confirmOnClose',
                               'ob_length', 'bull_ext_last', 'bg_bull_css', 'bull_css', 'bull_avg_css',
                               'bear_ext_last', 'bg_bear_css', 'bear_css', 'bear_avg_css',
                               'ob_line_style', 'ob_line_width', 'ob_mitigation',
                               'isFvgToShow', 'bullishFvgColor', 'bearishFvgColor',
                               'fvgHistoryNbr', 'isMitigatedFvgToReduce'}
        self.assertEqual(original.keys() - merged.keys(), removed_dead_inputs)
        changed = {'marketMode', 'enableMssCustom', 'structPbBars', 'structMinPbAtr', 'sweepUpdatesTarget'}
        # Intentional recommended-default changes (see FA guide / test_wolf_recommended_defaults.py):
        # TF defaults now target a 1m chart (5/15/60/240); per user order the HTF fibo lock
        # defaults off and Fibo Anchor Mode defaults to Mono-Color Wave (Auto TF).
        default_changed = {'ticker1TFCustom', 'ticker2TFCustom', 'ticker3TFCustom', 'ticker4TFCustom',
                           'htfSwingLock', 'fiboAnchorMode'}
        for name, value in original.items():
            if name in removed_dead_inputs:
                continue
            if name not in changed and name not in default_changed:
                self.assertEqual(_norm(merged[name]), _norm(value), name)
        for name in changed - {'marketMode'}:
            # These edits alter labels/tooltips only, not the input type or initial default.
            before = re.search(r'input(?:\.\w+)?\(\s*([^,]+)', original[name]).group(0)
            after = re.search(r'input(?:\.\w+)?\(\s*([^,]+)', merged[name]).group(0)
            self.assertEqual(before, after, name)
        self.assertIn("['Auto', 'Crypto', 'Gold/Forex']", merged['marketMode'])

    def test_profile_selector_and_default_resolver(self):
        original, merged = inputs(BASE), inputs(NEW)
        self.assertEqual(_norm(original['structProfile']), _norm(merged['structProfile']))
        self.assertIn('_effMssTag      = _isProfCustom ? enableMssCustom : enableMssPresets', NEW)
        self.assertIn("enableMssPresets   = input.bool(true", NEW)
        self.assertIn('_effSwPbBars    = (_isProfDual or _isProfAll)', NEW)
        self.assertIn('_effSweepShift  = (_isProfIdm or _isProfMss or _isProfAll) ? true', NEW)

    def test_original_structure_functions_preserved(self):
        for name in ('f_stepStructure', 'f_htfSwingState'):
            self.assertIn(name, BASE)
            self.assertIn(name, NEW)
        self.assertIn('chartBullMss', NEW)
        self.assertIn('chartBullIdmSweep', NEW)

    def test_modern_layout_and_data_guards(self):
        self.assertIn("deskPosInput = input.string('Bottom Left'", NEW)
        self.assertIn("matrixStyle = input.string('Violet Emerald'", NEW)
        self.assertNotIn("matrixStyle == 'Original v4.3'", NEW)
        self.assertIn("posInput1   = input.string('Bottom Right'", NEW)
        self.assertIn('deskPos == pos1 and Stable1', NEW)
        self.assertIn('table.new(pos1, 6, 8', NEW)
        self.assertIn('deskCompact ? 11 : 13', NEW)
        self.assertIn("fibVisualMode = input.string('Key levels'", NEW)
        self.assertIn('_matrixReady1 = _deskMarketOk and _matrixHigher1', NEW)
        self.assertIn('_matrixReady4 = _deskMarketOk and _matrixHigher4', NEW)
        self.assertIn('_matrixHigher4 = not na(_chartSec) and not na(_tfSec4)', NEW)
        self.assertNotIn('_aTf', NEW)
        self.assertIn('"TF≤CHART"', NEW)

    def test_desk_cell_does_not_use_reserved_text_parameter(self):
        self.assertIn('f_deskCell(int column, int row, string cellText, color fg, color bg)', NEW)
        self.assertNotRegex(NEW, r'\bstring\s+text\s*[,)]')

    def test_decision_and_alerts_are_gated(self):
        self.assertIn('not deskDataOkClosed ? "WAIT" : deskState == 0 and deskEarlyDir == 1 ? "EARLY LONG (" + deskEarlyKind + ")"', NEW)
        self.assertIn('and barstate.isconfirmed and _deskDataOkEff', NEW)
        self.assertIn('f_deskStatus(deskClosedDxyDir, deskClosedDxyTime)', NEW)
        self.assertEqual(len(re.findall(r'\brequest\.security\(', NEW)), 32)

if __name__ == '__main__': unittest.main()
