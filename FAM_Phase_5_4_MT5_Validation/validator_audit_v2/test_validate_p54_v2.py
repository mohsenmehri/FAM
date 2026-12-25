#!/usr/bin/env python3
"""
FAM Phase 5.4 — Unit & Real-Format Compatibility Test Suite for Audited Validator v2
------------------------------------------------------------------------------------
Verifies ALL 4 audited fixes + 4 mandatory hardening requirements WITHOUT running any backtest:
  1. Deterministic explicit MBB seed (no hash(), identical across PYTHONHASHSEED subprocesses)
  2. Complete contiguous monthly calendar in MBB (never drops zero-trade months)
  3. Realized MaxDD strictly ordered by real CloseDT (exit chronology vs entry/SetupID order)
  4. Freed-Slot matching strictly on unique SignalID with identity guards & EOT/censor exclusion
  5. Full 45-column Phase 5.4 CSV schema parity against all 3 isolated .mq5 sources
  6. Strict EOT_OPEN & censored/unfinalized trade exclusion from realized PnL/MaxDD/MBB
  7. Real Phase 5.1 / MetaTester 5 Build 6410 UTF-16LE journal compatibility
  8. T01_CONTROL vs Phase 5.1 T01 parity gate with pre-defined explicit tolerances
"""

from __future__ import annotations

import codecs
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

import pandas as pd

THIS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parents[1]
sys.path.insert(0, str(THIS_DIR))

import importlib
v2 = importlib.import_module("02_validate_p54_real_mt5_outputs_v2")


REAL_PHASE51_T01_DIR = pathlib.Path("/tmp/fam_p53_cache/raw/T01")


class TestPhase54ValidatorV2(unittest.TestCase):
    # ------------------------------------------------------------------
    # TEST 1: Fix 1 — Deterministic Explicit Seed (NO Python hash())
    # ------------------------------------------------------------------
    def test_01_deterministic_seed_no_hash_and_cross_pythonhashseed(self):
        import ast
        src_text = (THIS_DIR / "02_validate_p54_real_mt5_outputs_v2.py").read_text(encoding="utf-8")
        tree = ast.parse(src_text)
        hash_calls = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "hash"
        ]
        self.assertEqual(hash_calls, [], f"Found forbidden AST call(s) to built-in hash() at lines: {hash_calls}")

        # Distinct deterministic seeds per (metric, L)
        seen = set()
        for metric in ("NetPnL", "Expectancy", "Stop_Rate", "PF", "MaxDD"):
            for L in (1, 3, 6, 12):
                s = v2.deterministic_boot_seed(metric, L)
                self.assertNotIn(s, seen)
                seen.add(s)

        with self.assertRaises(KeyError):
            v2.deterministic_boot_seed("UNKNOWN_METRIC", 3)
        with self.assertRaises(ValueError):
            v2.deterministic_boot_seed("NetPnL", 0)

        # Cross-process reproducibility under DIFFERENT PYTHONHASHSEED values
        probe = (
            "import json, sys, pandas as pd; "
            f"sys.path.insert(0, {str(THIS_DIR)!r}); "
            "import importlib; v2 = importlib.import_module('02_validate_p54_real_mt5_outputs_v2'); "
            "df0 = pd.DataFrame({'SignalMonth':['2020-01','2020-01','2020-03','2020-04'], 'FinalProfit':[10.0,-4.0,8.0,-2.0], 'FinalEvent':['TP','STOP','TP','TP']}); "
            "df1 = pd.DataFrame({'SignalMonth':['2020-01','2020-03','2020-04'], 'FinalProfit':[12.0,9.0,-1.0], 'FinalEvent':['TP','TP','TP']}); "
            "out = [v2.repaired_circular_mbb_pair(df1, df0, m, L=3, B=500, start_ym='2020-01', end_ym='2020-06') for m in ('NetPnL','Expectancy','Stop_Rate','PF')]; "
            "print(json.dumps(out, sort_keys=True))"
        )
        results = []
        for hseed in ("1", "987654321"):
            env = dict(os.environ, PYTHONHASHSEED=hseed)
            cp = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, check=True)
            results.append(json.loads(cp.stdout))
        self.assertEqual(results[0], results[1], "MBB results varied across PYTHONHASHSEED!")

    # ------------------------------------------------------------------
    # TEST 2: Fix 2 — Complete Contiguous Monthly Calendar (Zero Months Kept)
    # ------------------------------------------------------------------
    def test_02_contiguous_monthly_calendar_preserves_zero_trade_months(self):
        full_cal = v2.build_contiguous_monthly_calendar("2014-01", "2026-08")
        self.assertEqual(len(full_cal), 152)
        self.assertEqual(full_cal[0], "2014-01")
        self.assertEqual(full_cal[-1], "2026-08")

        # 6-month window [2020-01..2020-06] where BOTH series have 0 trades in 2020-02, 2020-03, 2020-05
        df_ctrl = pd.DataFrame({
            "SignalMonth": ["2020-01", "2020-04", "2020-06"],
            "FinalProfit": [10.0, -5.0, 7.0],
            "FinalEvent": ["TP", "STOP", "TP"],
        })
        df_cand = pd.DataFrame({
            "SignalMonth": ["2020-01", "2020-06"],
            "FinalProfit": [12.0, 9.0],
            "FinalEvent": ["TP", "TP"],
        })

        agg_ctrl = v2.aggregate_monthly_contiguous(df_ctrl, v2.build_contiguous_monthly_calendar("2020-01", "2020-06"))
        agg_cand = v2.aggregate_monthly_contiguous(df_cand, v2.build_contiguous_monthly_calendar("2020-01", "2020-06"))
        self.assertEqual(len(agg_ctrl["n"]), 6)
        self.assertEqual(agg_ctrl["zero_trade_months"], 3)
        self.assertEqual(agg_cand["zero_trade_months"], 4)
        # Verify 2020-02 (idx 1), 2020-03 (idx 2), 2020-05 (idx 4) are explicitly zero
        for idx in (1, 2, 4):
            self.assertEqual(agg_ctrl["n"][idx], 0.0)
            self.assertEqual(agg_ctrl["net"][idx], 0.0)
            self.assertEqual(agg_cand["n"][idx], 0.0)
            self.assertEqual(agg_cand["net"][idx], 0.0)

        mbb = v2.repaired_circular_mbb_pair(df_cand, df_ctrl, "NetPnL", L=3, B=500, start_ym="2020-01", end_ym="2020-06")
        self.assertEqual(mbb["Calendar_Months_T"], 6)
        self.assertEqual(mbb["Both_ZeroTrade_Months_Preserved"], 3)

        # Out-of-range month must raise ValueError rather than silently dropping
        df_oob = pd.DataFrame({"SignalMonth": ["2026-09"], "FinalProfit": [5.0], "FinalEvent": ["TP"]})
        with self.assertRaises(ValueError):
            v2.aggregate_monthly_contiguous(df_oob, full_cal)

    # ------------------------------------------------------------------
    # TEST 3: Fix 3 — Realized MaxDD Strictly Ordered by Real CloseDT
    # ------------------------------------------------------------------
    def test_03_realized_maxdd_strictly_ordered_by_closedt(self):
        # Overlapping trades whose CloseDT order differs from SetupID order:
        #   SetupID order : -100, +150, -100 -> equity: 99900, 100050, 99950 -> WRONG MaxDD = $100
        #   CloseDT order : -100 (Jan 2), -100 (Jan 3), +150 (Jan 4) -> equity: 99900, 99800, 99950 -> TRUE MaxDD = $200!
        df = pd.DataFrame({
            "SetupID": [1, 2, 3],
            "CloseTime": [
                "2020.01.02 10:00:00",
                "2020.01.04 10:00:00",
                "2020.01.03 10:00:00",
            ],
            "FinalProfit": [-100.0, +150.0, -100.0],
            "FinalEvent": ["STOP", "TP", "STOP"],
        })
        dd = v2.compute_realized_maxdd(df, initial_deposit=100_000.0)
        self.assertEqual(dd["MaxDD_Realized_CloseDT_USD"], 200.0)
        self.assertEqual(dd["MaxDD_Realized_CloseDT_Pct"], 0.2)
        self.assertEqual(dd["MaxDD_Trough_SetupID"], 3)
        self.assertEqual(dd["MaxDD_Trough_CloseDT"], "2020-01-03 10:00:00")
        self.assertEqual(dd["OutOfOrder_CloseDT_vs_SetupID_Count"], 2)

        # Missing CloseDT must fail loudly
        df_bad = df.copy()
        df_bad.loc[0, "CloseTime"] = "INVALID_DATE"
        with self.assertRaises(ValueError):
            v2.compute_realized_maxdd(df_bad)

    # ------------------------------------------------------------------
    # TEST 4: Fix 4 — Freed-Slot Strictly by Unique SignalID + Identity Guards
    # ------------------------------------------------------------------
    def test_04_freed_slot_strict_signalid_uniqueness_and_identity(self):
        # Two signals with IDENTICAL SignalTime & Direction distinguished strictly by SignalID (10 vs 11)
        g_ctrl = pd.DataFrame({
            "SignalID": [10, 11, 12],
            "SignalTime": ["2020.05.01 10:00:00", "2020.05.01 10:00:00", "2026.08.20 13:00:00"],
            "Direction": ["BUY", "BUY", "SELL"],
            "PivotKeys": ["P10", "P11", "P12"],
            "GateDecision": ["BYPASSED", "ALLOW", "BYPASSED"],
            "RejectReason": ["CONCURRENCY_SAME_DIR_ACTIVE", "NONE", "CONCURRENCY_SAME_DIR_ACTIVE"],
            "ExecutionStatus": ["NOT_ATTEMPTED", "OPENED", "NOT_ATTEMPTED"],
            "SetupID": [0, 100, 0],
        })
        g_cand = pd.DataFrame({
            "SignalID": [10, 11, 12],
            "SignalTime": ["2020.05.01 10:00:00", "2020.05.01 10:00:00", "2026.08.20 13:00:00"],
            "Direction": ["BUY", "BUY", "SELL"],
            "PivotKeys": ["P10", "P11", "P12"],
            "GateDecision": ["ALLOW", "ALLOW", "ALLOW"],
            "RejectReason": ["NONE", "NONE", "NONE"],
            "ExecutionStatus": ["OPENED", "OPENED", "OPENED"],
            "SetupID": [201, 202, 203],
        })
        cand_labels = pd.DataFrame({
            "SetupID": [201, 202, 203],
            "CloseTime": ["2020.05.01 11:00:00", "2020.05.01 12:00:00", "2026.08.20 23:59:57"],
            "FinalEvent": ["TP", "STOP", "EOT_OPEN"],
            "FinalProfit": [15.50, -30.00, -500.00],
            "IsFinalized": [1, 1, 1],
            "IsCensored": [0, 0, 1],
            "CensorReason": [None, None, "EOT_OPEN"],
        })
        matured, excluded, _ = v2.partition_realized_vs_censored(cand_labels)
        ctrl_run = {"label": "T01_CONTROL", "gate_df": g_ctrl}
        cand_run = {"label": "H5A", "gate_df": g_cand, "matured_df": matured, "excluded_df": excluded}

        res = v2.compute_freed_slot_telemetry(ctrl_run, cand_run)
        self.assertEqual(res["Matched_Raw_SignalIDs"], 3)
        self.assertTrue(res["SignalID_Identity_Verified"])
        self.assertEqual(res["Freed_Slot_Opened_Real_MT5"], 2)  # SignalID 10 & 12
        self.assertEqual(res["Freed_Slot_Realized_Completed"], 1)  # SignalID 10 only
        self.assertEqual(res["Freed_Slot_Excluded_EOT_Or_Censored"], 1)  # SignalID 12 (EOT_OPEN excluded!)
        self.assertEqual(res["Freed_Slot_Unmatched_SetupIDs"], 0)
        self.assertEqual(res["Freed_Slot_Realized_Net_USD"], 15.50)  # -500 EOT_OPEN NOT leaked!

        # Duplicate SignalID must raise ValueError
        g_dup = pd.concat([g_cand, g_cand.iloc[[0]]], ignore_index=True)
        with self.assertRaises(ValueError):
            v2.compute_freed_slot_telemetry(ctrl_run, {**cand_run, "gate_df": g_dup})

        # Missing/extra SignalID set mismatch must raise ValueError
        g_missing = g_cand.iloc[:2].copy()
        with self.assertRaises(ValueError):
            v2.compute_freed_slot_telemetry(ctrl_run, {**cand_run, "gate_df": g_missing})

        # Identity mismatch (same SignalID, different Direction or SignalTime) must raise ValueError
        g_mismatch = g_cand.copy()
        g_mismatch.loc[0, "Direction"] = "SELL"
        with self.assertRaises(ValueError):
            v2.compute_freed_slot_telemetry(ctrl_run, {**cand_run, "gate_df": g_mismatch})

    # ------------------------------------------------------------------
    # TEST 5: Full 45-Column Phase 5.4 CSV Schema Matches All 3 .mq5 Builds
    # ------------------------------------------------------------------
    def test_05_45_column_schema_matches_all_3_mq5_builds(self):
        self.assertEqual(len(v2.P54_SIGNAL_GATE_45_COLUMNS), 45)
        for rel in (
            "FAM_Phase_5_4_MT5_Validation/builds/P54_T01_CONTROL/FAM_P54_T01_CONTROL.mq5",
            "FAM_Phase_5_4_MT5_Validation/builds/P54_H5A_DI_LE5/FAM_P54_H5A_DI_LE5.mq5",
            "FAM_Phase_5_4_MT5_Validation/builds/P54_H4A_CONDGANN/FAM_P54_H4A_CONDGANN.mq5",
        ):
            src = (REPO_ROOT / rel).read_bytes().decode("utf-8")
            m = re.search(r"uint hdr_written = FileWrite\(g_p5_gate_file,(.*?)\);", src, re.S)
            self.assertIsNotNone(m, f"Missing CSV header FileWrite in {rel}")
            mq5_cols = re.findall(r'"([^"]+)"', m.group(1))
            self.assertEqual(mq5_cols, v2.P54_SIGNAL_GATE_45_COLUMNS, f"45-col schema mismatch vs {rel}")

        df_ok = pd.DataFrame(columns=v2.P54_SIGNAL_GATE_45_COLUMNS)
        audit = v2.validate_signal_gate_schema(df_ok, strict_p54_45=True)
        self.assertTrue(audit["has_all_p54_45_columns"])
        self.assertEqual(audit["column_count"], 45)

        # Missing column -> fail
        with self.assertRaises(ValueError):
            v2.validate_signal_gate_schema(df_ok.drop(columns=["DI_AgainstCount"]), strict_p54_45=True)
        # Extra column -> fail
        df_extra = df_ok.copy()
        df_extra["UnexpectedCol"] = 1
        with self.assertRaises(ValueError):
            v2.validate_signal_gate_schema(df_extra, strict_p54_45=True)
        # Swapped order -> fail
        swapped = list(v2.P54_SIGNAL_GATE_45_COLUMNS)
        swapped[0], swapped[1] = swapped[1], swapped[0]
        with self.assertRaises(ValueError):
            v2.validate_signal_gate_schema(pd.DataFrame(columns=swapped), strict_p54_45=True)

    # ------------------------------------------------------------------
    # TEST 6: EOT_OPEN & Censored / Unfinalized Trade Exclusion
    # ------------------------------------------------------------------
    def test_06_eot_open_and_censored_trades_strictly_excluded(self):
        labels = pd.DataFrame({
            "SetupID": [1, 2, 3, 4, 5],
            "CloseTime": [
                "2020.01.02 10:00:00",
                "2020.01.03 10:00:00",
                "2026.08.20 23:59:57",
                "2020.01.04 10:00:00",
                "2020.01.05 10:00:00",
            ],
            "FinalEvent": ["TP", "STOP", "EOT_OPEN", "TP", "TP"],
            "FinalProfit": [100.0, -40.0, -999.0, 5000.0, -3000.0],
            "IsFinalized": [1, 1, 1, 1, 0],
            "IsCensored": [0, 0, 1, 1, 0],
            "CensorReason": [None, None, "EOT_OPEN", "MANUAL_CUT", None],
            "SignalMonth": ["2020-01", "2020-01", "2026-08", "2020-01", "2020-01"],
            "SignalYear": [2020, 2020, 2026, 2020, 2020],
            "MaxStep": [1, 5, 3, 2, 1],
        })
        matured, excluded, audit = v2.partition_realized_vs_censored(labels)
        self.assertEqual(len(matured), 2)
        self.assertEqual(len(excluded), 3)
        self.assertEqual(audit["eot_open_rows"], 1)
        self.assertEqual(audit["censored_flag_rows"], 2)
        self.assertEqual(audit["unfinalized_rows"], 1)
        self.assertAlmostEqual(float(matured["FinalProfit"].sum()), 60.0, places=6)

        # Ensure realized MaxDD sees ONLY the 2 uncensored realized trades ($40 DD, NOT $999 or $3000!)
        dd = v2.compute_realized_maxdd(matured)
        self.assertEqual(dd["MaxDD_Realized_CloseDT_USD"], 40.0)

    # ------------------------------------------------------------------
    # TEST 7: Real Phase 5.1 UTF-16LE MT5 Build 6410 Journal Compatibility
    # ------------------------------------------------------------------
    def test_07_real_phase51_mt5_journal_format_and_live_log(self):
        # Portable UTF-16LE fixture with exact Phase 5.1 MetaTester 5 Build 6410 lines
        sample_log = "\r\n".join([
            "OL\t0\t08:43:54.386\tTester\tCloud servers switched off",
            "PD\t0\t08:45:44.182\tCore 1\tauthorized (agent build 6410)",
            "ID\t0\t08:45:44.188\tTester\tXAUUSD,M1 (LiteFinance-MT5-Demo): testing of Experts\\FAM_P54_T01_CONTROL.ex5 from 2014.01.01 00:00 to 2026.08.21 00:00",
            "IG\t0\t08:45:51.584\tCore 1\texpert file added: Experts\\FAM_P54_T01_CONTROL.ex5. 3552956 bytes loaded",
            "NF\t0\t08:45:51.584\tCore 1\tinitial deposit 100000.00 USD, leverage 1:100",
            "HM\t0\t08:45:51.584\tCore 1\tXAUUSD: history synchronized from 2014.01.01 to 2026.08.20",
            "FS\t0\t08:45:51.584\tCore 1\tXAUUSD: history ticks synchronized from 2014.01.01 to 2026.08.20",
            "DE\t3\t08:45:51.584\tCore 1\tXAUUSD: start time changed to 2014.01.03 00:00 to provide data at beginning",
            "NN\t0\t08:45:51.584\tCore 1\tXAUUSD,M1 (LiteFinance-MT5-Demo): generating based on real ticks",
            "OE\t0\t09:15:44.720\tCore 1\tXAUUSD,M1: 556507598 ticks, 4131559 bars generated. Environment synchronized in 0:00:00.040. Test passed in 0:30:00.486 (including ticks preprocessing 0:00:59.796).",
            "DP\t0\t09:15:46.390\tCore 1\ttest Experts\\FAM_P54_T01_CONTROL.ex5 on XAUUSD,M1 thread finished",
        ])
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "20261225.log"
            p.write_bytes(codecs.BOM_UTF16_LE + sample_log.encode("utf-16-le"))
            meta = v2.parse_mt5_tester_log_file(p)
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

            # Fault-injected journal must detect Margin Call, Stop Out, and Runtime Error
            fault_log = sample_log + "\r\nXX\t0\t09:10:00\tCore 1\tMargin Call triggered\r\nYY\t0\t09:11:00\tCore 1\tStop Out occurred\r\nZZ\t0\t09:12:00\tCore 1\tarray out of range in FAM.mq5"
            pf = pathlib.Path(td) / "fault.log"
            pf.write_bytes(codecs.BOM_UTF16_LE + fault_log.encode("utf-16-le"))
            fmeta = v2.parse_mt5_tester_log_file(pf)
            self.assertEqual(fmeta["margin_call_mentions"], 1)
            self.assertEqual(fmeta["stop_out_mentions"], 1)
            self.assertEqual(fmeta["fatal_error_mentions"], 1)

        # Read-only compatibility check on the ACTUAL 270 MB Phase 5.1 T01 journal if present in workspace cache
        if (REAL_PHASE51_T01_DIR / "20261225.log").exists():
            real_meta = v2.parse_mt5_tester_log_file(REAL_PHASE51_T01_DIR / "20261225.log")
            self.assertEqual(real_meta["symbol"], "XAUUSD")
            self.assertEqual(real_meta["period"], "M1")
            self.assertEqual(real_meta["broker_server"], "LiteFinance-MT5-Demo")
            self.assertEqual(real_meta["agent_build"], 6410)
            self.assertEqual(real_meta["ticks_generated"], 556_507_598)
            self.assertEqual(real_meta["bars_generated"], 4_131_559)
            self.assertEqual(real_meta["initial_deposit_usd"], 100_000.0)
            self.assertEqual(real_meta["leverage"], "1:100")
            self.assertTrue(real_meta["test_passed"])
            self.assertEqual(real_meta["margin_call_mentions"], 0)
            self.assertEqual(real_meta["stop_out_mentions"], 0)
            self.assertEqual(real_meta["fatal_error_mentions"], 0)

    # ------------------------------------------------------------------
    # TEST 8: T01_CONTROL vs Phase 5.1 T01 Parity Gate & Tolerances
    # ------------------------------------------------------------------
    def test_08_t01_control_parity_gate_tolerances_and_real_phase51_reproduction(self):
        exact_metrics = {
            "Raw_Signals": 7637,
            "Opened_Setups": 2152,
            "Completed_Realized_Setups": 2151,
            "Stops": 25,
            "Net_PnL_USD": 1446.87,
            "Profit_Factor": 1.182976,
            "MaxDD_Realized_CloseDT_USD": 1080.89,
        }
        exact_log = {"ticks_generated": 556_507_598, "bars_generated": 4_131_559}
        g_ok = v2.evaluate_t01_control_parity_gate(exact_metrics, exact_log)
        self.assertTrue(g_ok["gate2_t01_control_parity_pass"])

        # Within tiny float tolerance (+$0.03 Net, +$0.02 MaxDD) -> PASS
        within_tol = {**exact_metrics, "Net_PnL_USD": 1446.90, "MaxDD_Realized_CloseDT_USD": 1080.91}
        self.assertTrue(v2.evaluate_t01_control_parity_gate(within_tol, exact_log)["gate2_t01_control_parity_pass"])

        # Breach any single pre-defined tolerance -> FAIL
        for field, bad_val in (
            ("Raw_Signals", 7638),
            ("Stops", 26),
            ("Net_PnL_USD", 1447.00),
            ("MaxDD_Realized_CloseDT_USD", 1081.50),
            ("Profit_Factor", 1.1900),
        ):
            bad_m = {**exact_metrics, field: bad_val}
            res = v2.evaluate_t01_control_parity_gate(bad_m, exact_log)
            self.assertFalse(res["gate2_t01_control_parity_pass"], f"Expected Gate 2 FAIL when {field}={bad_val}")

        # Breach ticks_generated -> FAIL
        self.assertFalse(
            v2.evaluate_t01_control_parity_gate(exact_metrics, {**exact_log, "ticks_generated": 556_507_599})[
                "gate2_t01_control_parity_pass"
            ]
        )

        # Read-only end-to-end reproduction check on real Phase 5.1 T01 archive (legacy 28-col mode)
        if REAL_PHASE51_T01_DIR.exists():
            run = v2.load_run_artifacts(REAL_PHASE51_T01_DIR, "PHASE51_T01_READONLY_REF", strict_p54_45=False)
            metrics = v2.compute_run_metrics(run)
            gate2 = v2.evaluate_t01_control_parity_gate(metrics, run["log_meta"])
            self.assertTrue(gate2["gate2_t01_control_parity_pass"], f"Phase 5.1 T01 parity gate failed: {gate2}")
            self.assertEqual(metrics["Net_PnL_USD"], 1446.87)
            self.assertEqual(metrics["MaxDD_Realized_CloseDT_USD"], 1080.89)
            self.assertEqual(metrics["OutOfOrder_CloseDT_vs_SetupID"], 38)
            self.assertEqual(metrics["EOT_Open_Setups"], 1)
            self.assertEqual(metrics["Censored_Or_Excluded_Setups"], 1)
            self.assertEqual(metrics["Completed_Realized_Setups"], 2151)


if __name__ == "__main__":
    unittest.main(verbosity=2)
