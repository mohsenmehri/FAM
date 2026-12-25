#!/usr/bin/env python3
"""
FAM Phase 5.4 — Real Phase 5.1 Archive Compatibility Test Suite (Validator v3)
------------------------------------------------------------------------------
STRICTLY SEPARATED from synthetic/fixture unit tests (`test_unit_fixtures_v3.py`).
If the real Phase 5.1 MT5 archive directory is unavailable, every test reports an
explicit unittest SKIP (NEVER a false PASS!).

Archive root can be overridden via environment variable:
  FAM_REAL_PHASE51_DIR=/path/to/raw  (default: /tmp/fam_p53_cache/raw)
"""

from __future__ import annotations

import importlib
import os
import pathlib
import sys
import unittest

THIS_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(THIS_DIR))

v3 = importlib.import_module("02_validate_p54_real_mt5_outputs_v3")


def _get_real_p51_root() -> pathlib.Path:
    return pathlib.Path(os.environ.get("FAM_REAL_PHASE51_DIR", "/tmp/fam_p53_cache/raw"))


def _has_real_t01() -> bool:
    d = _get_real_p51_root() / "T01"
    return (d / "20261225.log").exists() and any(d.glob("RX_*_Labels.csv")) and any(d.glob("Phase5_SignalGate_*.csv"))


def _has_real_t01_and_t02() -> bool:
    d2 = _get_real_p51_root() / "T02"
    return _has_real_t01() and any(d2.glob("Phase5_SignalGate_*.csv")) and any(d2.glob("RX_*_Labels.csv"))


class TestRealPhase51ArchiveCompatibilityV3(unittest.TestCase):
    """Read-only compatibility tests against real Phase 5.1 MT5 outputs (explicit SKIP when unavailable)."""

    @unittest.skipUnless(_has_real_t01(), f"Real Phase 5.1 T01 archive not available under {_get_real_p51_root() / 'T01'}")
    def test_real_p51_01_journal_270mb_utf16le_build6410(self):
        log_p = _get_real_p51_root() / "T01" / "20261225.log"
        meta = v3.parse_mt5_tester_log_file(log_p)
        self.assertEqual(meta["log_encoding"], "utf-16-le")
        self.assertEqual(meta["symbol"], "XAUUSD")
        self.assertEqual(meta["period"], "M1")
        self.assertEqual(meta["broker_server"], "LiteFinance-MT5-Demo")
        self.assertEqual(meta["agent_build"], 6410)
        self.assertEqual(meta["modeling_mode"], "generating based on real ticks")
        self.assertEqual(meta["initial_deposit_usd"], 100_000.0)
        self.assertEqual(meta["deposit_currency"], "USD")
        self.assertEqual(meta["leverage"], "1:100")
        self.assertEqual(meta["effective_start_time"], "2014.01.03 00:00")
        self.assertEqual(meta["ticks_generated"], 556_507_598)
        self.assertEqual(meta["bars_generated"], 4_131_559)
        self.assertTrue(meta["test_passed"])
        self.assertTrue(meta["thread_finished"])
        self.assertEqual(meta["margin_call_mentions"], 0)
        self.assertEqual(meta["stop_out_mentions"], 0)
        self.assertEqual(meta["fatal_error_mentions"], 0)

    @unittest.skipUnless(_has_real_t01(), f"Real Phase 5.1 T01 archive not available under {_get_real_p51_root() / 'T01'}")
    def test_real_p51_02_t01_reproduction_closedt_maxdd_bijection_and_parity_gate(self):
        run = v3.load_run_artifacts(_get_real_p51_root() / "T01", "PHASE51_T01_READONLY_REF", strict_p54_45=False)
        metrics = v3.compute_run_metrics(run)
        gate2 = v3.evaluate_t01_control_parity_gate(metrics, run["log_meta"])
        self.assertTrue(gate2["gate2_t01_control_parity_pass"], f"Gate 2 failed on real Phase 5.1 T01: {gate2}")
        self.assertTrue(metrics["Bijection_3Way_OK"])
        self.assertEqual(metrics["Orphan_Setup_Count"], 0)
        self.assertEqual(metrics["Raw_Signals"], 7637)
        self.assertEqual(metrics["Opened_Setups"], 2152)
        self.assertEqual(metrics["Completed_Realized_Setups"], 2151)
        self.assertEqual(metrics["EOT_Open_Setups"], 1)
        self.assertEqual(metrics["Censored_Or_Excluded_Setups"], 1)
        self.assertEqual(metrics["Stops"], 25)
        self.assertEqual(metrics["Net_PnL_USD"], 1446.87)
        self.assertEqual(metrics["MaxDD_Realized_CloseDT_USD"], 1080.89)
        self.assertEqual(metrics["OutOfOrder_CloseDT_vs_SetupID"], 38)

    @unittest.skipUnless(_has_real_t01_and_t02(), f"Real Phase 5.1 T01/T02 archives not available under {_get_real_p51_root()}")
    def test_real_p51_03_t01_vs_t02_signalid_identity_7637_zero_unmatched(self):
        t01 = v3.load_run_artifacts(_get_real_p51_root() / "T01", "PHASE51_T01_READONLY", strict_p54_45=False)
        t02 = v3.load_run_artifacts(_get_real_p51_root() / "T02", "PHASE51_T02_READONLY", strict_p54_45=False)
        fs = v3.compute_freed_slot_telemetry(t01, t02)
        self.assertEqual(fs["Matched_Raw_SignalIDs"], 7637)
        self.assertEqual(fs["Unmatched_SignalIDs"], 0)
        self.assertTrue(fs["SignalID_Identity_Verified"])
        self.assertEqual(fs["Freed_Slot_Unmatched_SetupIDs"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
