"""Executable specification of the intended latch; Pine runtime is not executed."""
import unittest
from pathlib import Path


def step(state, candidate, streak, weak, raw, valid, confirm=2, exit_bars=2):
    if not valid:
        return 0, 0, 0, 0
    if raw:
        streak = streak + 1 if candidate == raw else 1
        candidate = raw
    else:
        candidate, streak = 0, 0
    if raw and streak >= confirm:
        state, weak = raw, 0
    elif state and raw == state:
        weak = 0
    elif state:
        weak += 1
        if weak >= exit_bars:
            state, weak = 0, 0
    return state, candidate, streak, weak


class StabilizedDecisionTests(unittest.TestCase):
    def run_seq(self, seq, **kw):
        state = (0, 0, 0, 0)
        out = []
        for raw, valid in seq:
            state = step(*state, raw, valid, **kw)
            out.append(state[0])
        return out

    def test_confirm_and_tolerate_one_weak_bar(self):
        self.assertEqual(self.run_seq([(-1, True), (-1, True), (0, True), (0, True)]), [0, -1, -1, 0])

    def test_strong_reversal_after_confirmation(self):
        self.assertEqual(self.run_seq([(-1, True), (-1, True), (1, True), (1, True)]), [0, -1, -1, 1])

    def test_invalid_data_clears_and_requires_new_confirmation(self):
        self.assertEqual(self.run_seq([(-1, True), (-1, True), (-1, False), (-1, True), (-1, True)]), [0, -1, 0, 0, -1])

    def test_alternating_signals_do_not_confirm(self):
        self.assertEqual(self.run_seq([(1, True), (-1, True), (1, True), (-1, True)]), [0, 0, 0, 0])

    def test_pine_source_has_expected_gating_and_clear_hold_label(self):
        s = Path('indicator/Wolf_MA_v43_Decision_Desk.pine').read_text()
        self.assertIn('if barstate.isconfirmed\n    deskDataOkClosed := _deskDataOkEff\n    deskClosedTime', s)
        self.assertIn('deskStreak >= deskConfirmBars', s)
        self.assertIn('deskWeakBars >= deskExitBars', s)
        self.assertIn('not deskDataOkClosed ? "WAIT" : deskState == 0 and deskEarlyDir == 1 ? "EARLY LONG (" + deskEarlyKind + ")"', s)
        # Displayed decision must not revoke intrabar on live macro flicker.
        self.assertNotIn('live data now mixed/stale', s)
        self.assertIn('"DATA • CLOSE"', s)
        self.assertIn('Previous state only; no new entry', s)
        self.assertIn("'Decision Desk SHORT confirmed'", s)
        self.assertIn('TF RAW + CURRENT STABLE', s)

if __name__ == '__main__': unittest.main()
