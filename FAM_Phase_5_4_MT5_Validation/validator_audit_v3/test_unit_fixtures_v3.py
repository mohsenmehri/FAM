#!/usr/bin/env python3
"""
FAM Phase 5.4 — Portable Unit & Fail-Closed Fault-Injection Test Suite (Validator v3)
-------------------------------------------------------------------------------------
100% self-contained & portable (ZERO dependency on external /tmp archives; ZERO backtests run).
Real Phase 5.1 archive tests live separately in `test_real_phase51_compat_v3.py` with explicit SKIP.
"""

from __future__ import annotations

import ast
import codecs
import importlib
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

v3 = importlib.import_module("02_validate_p54_real_mt5_outputs_v3")


def _write_utf16_mt5_log(
    path: pathlib.Path,
    *,
    ticks: int = 556_507_598,
    bars: int = 4_131_559,
    test_passed: bool = True,
    fatal_line: str | None = None,
    broker: str = "LiteFinance-MT5-Demo",
    ea_name: str = "FAM_P54_T01_CONTROL.ex5",
) -> None:
    lines = [
        "OL\t0\t08:43:54.386\tTester\tCloud servers switched off",
        "PD\t0\t08:45:44.182\tCore 1\tauthorized (agent build 6410)",
        f"ID\t0\t08:45:44.188\tTester\tXAUUSD,M1 ({broker}): testing of Experts\\{ea_name} from 2014.01.01 00:00 to 2026.08.21 00:00",
        f"IG\t0\t08:45:51.584\tCore 1\texpert file added: Experts\\{ea_name}. 3552956 bytes loaded",
        "NF\t0\t08:45:51.584\tCore 1\tinitial deposit 100000.00 USD, leverage 1:100",
        "HM\t0\t08:45:51.584\tCore 1\tXAUUSD: history synchronized from 2014.01.01 to 2026.08.20",
        "FS\t0\t08:45:51.584\tCore 1\tXAUUSD: history ticks synchronized from 2014.01.01 to 2026.08.20",
        "DE\t3\t08:45:51.584\tCore 1\tXAUUSD: start time changed to 2014.01.03 00:00 to provide data at beginning",
        f"NN\t0\t08:45:51.584\tCore 1\tXAUUSD,M1 ({broker}): generating based on real ticks",
    ]
    if fatal_line:
        lines.append(f"XX\t0\t09:10:00.000\tCore 1\t{fatal_line}")
    if test_passed:
        lines.append(
            f"OE\t0\t09:15:44.720\tCore 1\tXAUUSD,M1: {ticks} ticks, {bars} bars generated. Environment synchronized in 0:00:00.040. Test passed in 0:30:00.486."
        )
    else:
        lines.append(f"OE\t0\t09:15:44.720\tCore 1\tXAUUSD,M1: {ticks} ticks, {bars} bars generated. Aborted unexpectedly.")
    lines.append(f"DP\t0\t09:15:46.390\tCore 1\ttest Experts\\{ea_name} on XAUUSD,M1 thread finished")
    path.write_bytes(codecs.BOM_UTF16_LE + "\r\n".join(lines).encode("utf-16-le"))


def _make_45col_gate_row(
    sig_id: int,
    sig_time: str,
    direction: str,
    pivot: str,
    gate_dec: str,
    exec_st: str,
    setup_id: int,
    run_id: str,
    di_against: float | str = 3,
) -> dict:
    return {
        "SignalID": sig_id,
        "SignalTime": sig_time,
        "Direction": direction,
        "PivotKeys": pivot,
        "RSI_M5_Shift1": 40.0,
        "RSI_M5_Shift6": 48.0,
        "RSI_M5_Slope5": -1.60,
        "GannDirection": "BULL",
        "GannAligned": 1,
        "GannCalcMode": "M1_REBUILD",
        "ATR_M1": 0.45,
        "ReferencePrice": 2000.0,
        "RiskScore": -1.60,
        "Threshold": -1.3185,
        "GateDecision": gate_dec,
        "RejectReason": "NONE" if gate_dec == "ALLOW" else ("CONCURRENCY_SAME_DIR_ACTIVE" if gate_dec == "BYPASSED" else "SCORE_ABOVE_THRESHOLD"),
        "FeatureValidity": "VALID",
        "FeatureAsOfTime": sig_time,
        "ConcurrencyStatus": "AVAILABLE" if gate_dec != "BYPASSED" else "BLOCKED",
        "ExecutionStatus": exec_st,
        "SetupID": setup_id,
        "RunID": run_id,
        "DecisionTime": sig_time,
        "RSI_M5_Shift1_Time": sig_time,
        "RSI_M5_Shift6_Time": sig_time,
        "ATR_M1_Shift1_Time": sig_time,
        "Gann_M15_LastBarTime": sig_time,
        "Gann_M15_BarsUsed": 1200,
        "DI_AgainstCount": di_against,
        "DI_WithCount": 3,
        "DI_ValidTFs": 6,
        "DI_Valid": 1,
        "DI_TFMask": "WWWAAA",
        "WouldAllowIfSlotFree": 1,
        "ActiveSetupsTotal": 0 if gate_dec != "BYPASSED" else 1,
        "ActiveSameDirSetups": 0 if gate_dec != "BYPASSED" else 1,
        "ActiveOppDirSetups": 0,
        "ActiveSetupIDs": "" if gate_dec != "BYPASSED" else "1:B:St1",
        "AccountBalance": 100000.0,
        "AccountEquity": 100000.0,
        "AccountMargin": 0.0,
        "AccountFreeMargin": 100000.0,
        "AccountMarginLevel": 0.0,
        "AccountFloatingPnL": 0.0,
        "SpreadPoints": 18,
    }


def _build_clean_3run_fixture(root: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, dict]:
    """
    Build 3 valid synthetic 45-column MT5 run folders (T01_CONTROL, H5A, H4A) with exact
    cross-run SignalID parity, 3-way SetupID bijection, EOT_OPEN separation, and matching reference.
    """
    t01_dir = root / "P54_T01_CONTROL"
    h5a_dir = root / "P54_H5A_DI_LE5"
    h4a_dir = root / "P54_H4A_CONDGANN"
    for d in (t01_dir, h5a_dir, h4a_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 4 shared raw signals across 2020-01 .. 2020-06
    # Signal 1: OPENED in all 3 (TP +100)
    # Signal 2: OPENED in T01 (STOP -40), REJECTED in H5A/H4A
    # Signal 3: BYPASSED in T01, OPENED in H5A & H4A (FREED SLOT! TP +50)
    # Signal 4: OPENED in all 3 -> EOT_OPEN (IsCensored=1, FinalProfit=-250, MUST BE EXCLUDED!)
    t01_gate = pd.DataFrame([
        _make_45col_gate_row(1, "2020.01.10 10:00:00", "BUY", "P1", "ALLOW", "OPENED", 1, "P54_T01"),
        _make_45col_gate_row(2, "2020.02.10 10:00:00", "SELL", "P2", "ALLOW", "OPENED", 2, "P54_T01"),
        _make_45col_gate_row(3, "2020.04.10 10:00:00", "BUY", "P3", "BYPASSED", "NOT_ATTEMPTED", 0, "P54_T01"),
        _make_45col_gate_row(4, "2020.06.10 10:00:00", "BUY", "P4", "ALLOW", "OPENED", 3, "P54_T01"),
    ], columns=v3.P54_SIGNAL_GATE_45_COLUMNS)

    t01_lbl = pd.DataFrame([
        {"SetupID": 1, "CloseTime": "2020.01.10 12:00:00", "FinalEvent": "TP", "FinalProfit": 100.0, "MaxStep": 1, "MFEMoney": 110.0, "MAEMoney": 10.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 2, "CloseTime": "2020.02.10 12:00:00", "FinalEvent": "STOP", "FinalProfit": -40.0, "MaxStep": 5, "MFEMoney": 5.0, "MAEMoney": 45.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 3, "CloseTime": "2020.06.30 23:59:57", "FinalEvent": "EOT_OPEN", "FinalProfit": -250.0, "MaxStep": 3, "MFEMoney": 10.0, "MAEMoney": 260.0, "IsFinalized": 1, "IsCensored": 1, "CensorReason": "EOT_OPEN"},
    ])
    t01_r35 = pd.DataFrame([
        {"SetupID": 1, "MinAccountMarginLevelPct": 95000.0},
        {"SetupID": 2, "MinAccountMarginLevelPct": 88000.0},
        {"SetupID": 3, "MinAccountMarginLevelPct": 91000.0},
    ])

    cand_gate = pd.DataFrame([
        _make_45col_gate_row(1, "2020.01.10 10:00:00", "BUY", "P1", "ALLOW", "OPENED", 1, "P54_CAND"),
        _make_45col_gate_row(2, "2020.02.10 10:00:00", "SELL", "P2", "REJECT_FILTER", "SKIPPED_BY_FILTER", 0, "P54_CAND"),
        _make_45col_gate_row(3, "2020.04.10 10:00:00", "BUY", "P3", "ALLOW", "OPENED", 2, "P54_CAND"),
        _make_45col_gate_row(4, "2020.06.10 10:00:00", "BUY", "P4", "ALLOW", "OPENED", 3, "P54_CAND"),
    ], columns=v3.P54_SIGNAL_GATE_45_COLUMNS)

    cand_lbl = pd.DataFrame([
        {"SetupID": 1, "CloseTime": "2020.01.10 12:00:00", "FinalEvent": "TP", "FinalProfit": 100.0, "MaxStep": 1, "MFEMoney": 110.0, "MAEMoney": 10.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 2, "CloseTime": "2020.04.10 14:00:00", "FinalEvent": "TP", "FinalProfit": 50.0, "MaxStep": 2, "MFEMoney": 60.0, "MAEMoney": 12.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 3, "CloseTime": "2020.06.30 23:59:57", "FinalEvent": "EOT_OPEN", "FinalProfit": -250.0, "MaxStep": 3, "MFEMoney": 10.0, "MAEMoney": 260.0, "IsFinalized": 1, "IsCensored": 1, "CensorReason": "EOT_OPEN"},
    ])
    cand_r35 = pd.DataFrame([
        {"SetupID": 1, "MinAccountMarginLevelPct": 95000.0},
        {"SetupID": 2, "MinAccountMarginLevelPct": 92000.0},
        {"SetupID": 3, "MinAccountMarginLevelPct": 91000.0},
    ])

    t01_gate.to_csv(t01_dir / "Phase5_SignalGate_P54_T01.csv", index=False)
    t01_lbl.to_csv(t01_dir / "RX_XAUUSD_Labels.csv", index=False)
    t01_r35.to_csv(t01_dir / "FAM_R35D_XAUUSD.csv", index=False)
    _write_utf16_mt5_log(t01_dir / "20261225.log", ea_name="FAM_P54_T01_CONTROL.ex5")

    for d, ea in ((h5a_dir, "FAM_P54_H5A_DI_LE5.ex5"), (h4a_dir, "FAM_P54_H4A_CONDGANN.ex5")):
        cand_gate.to_csv(d / f"Phase5_SignalGate_{d.name}.csv", index=False)
        cand_lbl.to_csv(d / "RX_XAUUSD_Labels.csv", index=False)
        cand_r35.to_csv(d / "FAM_R35D_XAUUSD.csv", index=False)
        _write_utf16_mt5_log(d / "20261225.log", ea_name=ea)

    fixture_t01_ref = {
        "raw_signals": 4,
        "opened_setups": 3,
        "completed_setups": 2,
        "completed_stops": 1,
        "completed_net_usd": 60.0,
        "completed_pf": 2.5,
        "completed_maxdd_closedt_usd": 40.0,
        "ticks_generated": 556_507_598,
        "bars_generated": 4_131_559,
    }
    return t01_dir, h5a_dir, h4a_dir, fixture_t01_ref


class TestValidatorV3UnitFixtures(unittest.TestCase):
    """Portable unit tests for all core fixes (ZERO external archive dependency)."""

    def test_01_deterministic_seed_ast_no_hash_and_cross_pythonhashseed(self):
        src_text = (THIS_DIR / "02_validate_p54_real_mt5_outputs_v3.py").read_text(encoding="utf-8")
        tree = ast.parse(src_text)
        hash_calls = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "hash"
        ]
        self.assertEqual(hash_calls, [], f"Forbidden built-in hash() call(s) found at lines: {hash_calls}")

        seen = set()
        for metric in ("NetPnL", "Expectancy", "Stop_Rate", "PF", "MaxDD"):
            for L in (1, 3, 6, 12):
                s = v3.deterministic_boot_seed(metric, L)
                self.assertNotIn(s, seen)
                seen.add(s)

        with self.assertRaises(KeyError):
            v3.deterministic_boot_seed("INVALID", 3)
        with self.assertRaises(ValueError):
            v3.deterministic_boot_seed("NetPnL", 0)

        probe = (
            "import json, sys, pandas as pd, importlib; "
            f"sys.path.insert(0, {str(THIS_DIR)!r}); "
            "v3 = importlib.import_module('02_validate_p54_real_mt5_outputs_v3'); "
            "df0 = pd.DataFrame({'SignalMonth':['2020-01','2020-03','2020-04'], 'FinalProfit':[10.0,-4.0,8.0], 'FinalEvent':['TP','STOP','TP']}); "
            "df1 = pd.DataFrame({'SignalMonth':['2020-01','2020-03','2020-04'], 'FinalProfit':[12.0,-2.0,9.0], 'FinalEvent':['TP','STOP','TP']}); "
            "out = [v3.repaired_circular_mbb_pair(df1, df0, m, L=3, B=500, start_ym='2020-01', end_ym='2020-06') for m in ('NetPnL','Expectancy','Stop_Rate','PF')]; "
            "print(json.dumps(out, sort_keys=True))"
        )
        res = []
        for hseed in ("1", "987654321"):
            cp = subprocess.run([sys.executable, "-c", probe], env=dict(os.environ, PYTHONHASHSEED=hseed), capture_output=True, text=True, check=True)
            res.append(json.loads(cp.stdout))
        self.assertEqual(res[0], res[1])

    def test_02_contiguous_monthly_calendar_preserves_zero_trade_months(self):
        cal = v3.build_contiguous_monthly_calendar("2014-01", "2026-08")
        self.assertEqual(len(cal), 152)
        df_ctrl = pd.DataFrame({"SignalMonth": ["2020-01", "2020-04", "2020-06"], "FinalProfit": [10.0, -5.0, 7.0], "FinalEvent": ["TP", "STOP", "TP"]})
        df_cand = pd.DataFrame({"SignalMonth": ["2020-01", "2020-06"], "FinalProfit": [12.0, 9.0], "FinalEvent": ["TP", "TP"]})
        mbb = v3.repaired_circular_mbb_pair(df_cand, df_ctrl, "NetPnL", L=3, B=500, start_ym="2020-01", end_ym="2020-06")
        self.assertEqual(mbb["Calendar_Months_T"], 6)
        self.assertEqual(mbb["Both_ZeroTrade_Months_Preserved"], 3)
        with self.assertRaises(ValueError):
            v3.aggregate_monthly_contiguous(pd.DataFrame({"SignalMonth": ["2026-09"], "FinalProfit": [1.0], "FinalEvent": ["TP"]}), cal)

    def test_03_realized_maxdd_strictly_ordered_by_closedt(self):
        df = pd.DataFrame({
            "SetupID": [1, 2, 3],
            "CloseTime": ["2020.01.02 10:00:00", "2020.01.04 10:00:00", "2020.01.03 10:00:00"],
            "FinalProfit": [-100.0, +150.0, -100.0],
            "FinalEvent": ["STOP", "TP", "STOP"],
        })
        dd = v3.compute_realized_maxdd(df, initial_deposit=100_000.0)
        self.assertEqual(dd["MaxDD_Realized_CloseDT_USD"], 200.0)
        self.assertEqual(dd["MaxDD_Trough_SetupID"], 3)
        self.assertEqual(dd["OutOfOrder_CloseDT_vs_SetupID_Count"], 2)

    def test_04_freed_slot_strict_signalid_uniqueness_and_identity(self):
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
        mat, exc, _ = v3.partition_realized_vs_censored(cand_labels)
        res = v3.compute_freed_slot_telemetry(
            {"label": "T01", "gate_df": g_ctrl},
            {"label": "H5A", "gate_df": g_cand, "matured_df": mat, "excluded_df": exc},
        )
        self.assertEqual(res["Freed_Slot_Opened_Real_MT5"], 2)
        self.assertEqual(res["Freed_Slot_Realized_Completed"], 1)
        self.assertEqual(res["Freed_Slot_Excluded_EOT_Or_Censored"], 1)
        self.assertEqual(res["Freed_Slot_Unmatched_SetupIDs"], 0)
        self.assertEqual(res["Freed_Slot_Realized_Net_USD"], 15.50)

        # Duplicate SignalID -> ValueError
        with self.assertRaises(ValueError):
            v3.compute_freed_slot_telemetry(
                {"label": "T01", "gate_df": g_ctrl},
                {"label": "H5A", "gate_df": pd.concat([g_cand, g_cand.iloc[[0]]], ignore_index=True), "matured_df": mat, "excluded_df": exc},
            )

    def test_05_45_column_schema_matches_all_3_mq5_builds(self):
        self.assertEqual(len(v3.P54_SIGNAL_GATE_45_COLUMNS), 45)
        for rel in (
            "FAM_Phase_5_4_MT5_Validation/builds/P54_T01_CONTROL/FAM_P54_T01_CONTROL.mq5",
            "FAM_Phase_5_4_MT5_Validation/builds/P54_H5A_DI_LE5/FAM_P54_H5A_DI_LE5.mq5",
            "FAM_Phase_5_4_MT5_Validation/builds/P54_H4A_CONDGANN/FAM_P54_H4A_CONDGANN.mq5",
        ):
            src = (REPO_ROOT / rel).read_bytes().decode("utf-8")
            m = re.search(r"uint hdr_written = FileWrite\(g_p5_gate_file,(.*?)\);", src, re.S)
            self.assertIsNotNone(m)
            self.assertEqual(re.findall(r'"([^"]+)"', m.group(1)), v3.P54_SIGNAL_GATE_45_COLUMNS)

    def test_06_partition_mandatory_columns_no_permissive_fallback(self):
        """[v3 FIX 1] Missing ANY required label column or null/non-binary IsCensored/IsFinalized MUST raise ValueError."""
        base = pd.DataFrame({
            "SetupID": [1, 2],
            "FinalEvent": ["TP", "EOT_OPEN"],
            "CloseTime": ["2020.01.02 10:00:00", "2026.08.20 23:59:57"],
            "FinalProfit": [50.0, -999.0],
            "IsCensored": [0, 1],
            "IsFinalized": [1, 1],
            "CensorReason": ["", "EOT_OPEN"],
        })
        # Every single one of the 7 mandatory columns dropped individually MUST fail!
        for col in ("IsCensored", "IsFinalized", "CensorReason", "CloseTime", "FinalProfit", "SetupID", "FinalEvent"):
            with self.subTest(missing_column=col):
                with self.assertRaises(ValueError):
                    v3.partition_realized_vs_censored(base.drop(columns=[col]))

        # Null or non-binary IsCensored / IsFinalized MUST fail (no permissive fillna!)
        for col, bad_val in (("IsCensored", None), ("IsFinalized", None), ("IsCensored", 2), ("IsFinalized", -1)):
            with self.subTest(corrupted_flag=col, bad_val=bad_val):
                bad = base.copy()
                bad[col] = bad[col].astype(object)
                bad.loc[0, col] = bad_val
                with self.assertRaises(ValueError):
                    v3.partition_realized_vs_censored(bad)

    def test_07_eot_open_and_censored_excluded_from_realized(self):
        labels = pd.DataFrame({
            "SetupID": [1, 2, 3, 4, 5],
            "CloseTime": ["2020.01.02 10:00:00", "2020.01.03 10:00:00", "2026.08.20 23:59:57", "2020.01.04 10:00:00", "2020.01.05 10:00:00"],
            "FinalEvent": ["TP", "STOP", "EOT_OPEN", "TP", "TP"],
            "FinalProfit": [100.0, -40.0, -999.0, 5000.0, -3000.0],
            "IsFinalized": [1, 1, 1, 1, 0],
            "IsCensored": [0, 0, 1, 1, 0],
            "CensorReason": ["", "", "EOT_OPEN", "MANUAL", ""],
        })
        mat, exc, audit = v3.partition_realized_vs_censored(labels)
        self.assertEqual(len(mat), 2)
        self.assertEqual(len(exc), 3)
        self.assertAlmostEqual(float(mat["FinalProfit"].sum()), 60.0)
        self.assertEqual(audit["eot_open_rows"], 1)
        self.assertEqual(v3.compute_realized_maxdd(mat)["MaxDD_Realized_CloseDT_USD"], 40.0)

    def test_08_utf16le_build6410_fixture_journal_parser(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "20261225.log"
            _write_utf16_mt5_log(p)
            m = v3.parse_mt5_tester_log_file(p)
            self.assertEqual(m["log_encoding"], "utf-16-le")
            self.assertEqual(m["symbol"], "XAUUSD")
            self.assertEqual(m["period"], "M1")
            self.assertEqual(m["broker_server"], "LiteFinance-MT5-Demo")
            self.assertEqual(m["agent_build"], 6410)
            self.assertEqual(m["ticks_generated"], 556_507_598)
            self.assertEqual(m["bars_generated"], 4_131_559)
            self.assertTrue(m["test_passed"])
            self.assertEqual(m["fatal_error_mentions"], 0)


class TestFailClosedFaultInjectionV3(unittest.TestCase):
    """
    [v3 FIX 2] Exhaustive end-to-end Fail-Closed fault-injection tests proving that ANY single gate
    violation returns non-zero exit code, emits ZERO final comparison reports, and writes ONLY
    `00_FAIL_CLOSED_AUDIT_BLOCKED.json` with `comparison_report_authorized == False`.
    """

    def _assert_fail_closed(self, out_dir: pathlib.Path, exit_code: int, result: dict, expected_substr: str):
        self.assertNotEqual(exit_code, 0, "Expected non-zero exit code on fail-closed block!")
        self.assertEqual(result["overall_verdict"], "FAIL_CLOSED_BLOCKED")
        self.assertFalse(result["comparison_report_authorized"])
        # ZERO final comparison outputs may exist!
        for fname in v3.FINAL_COMPARISON_OUTPUTS:
            self.assertFalse((out_dir / fname).exists(), f"Unauthorized comparison file created on FAIL: {fname}")
        blocked = out_dir / v3.BLOCKED_AUDIT_FILE
        self.assertTrue(blocked.exists(), "Missing 00_FAIL_CLOSED_AUDIT_BLOCKED.json!")
        payload = json.loads(blocked.read_text(encoding="utf-8"))
        self.assertFalse(payload["comparison_report_authorized"])
        joined = " | ".join(payload["failed_gates"])
        self.assertIn(expected_substr, joined, f"Expected '{expected_substr}' in failed_gates={payload['failed_gates']}")

    def test_fc_00_positive_control_all_gates_pass_authorizes_reports(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            out = root / "out"
            rc, res = v3.run_validation_pipeline(
                t01, h5a, h4a, out, boot_b=200, block_lengths=[1, 3], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06"
            )
            self.assertEqual(rc, 0, f"Positive control unexpectedly failed: {res}")
            self.assertTrue(res["comparison_report_authorized"])
            self.assertEqual(res["live_approval"], "NO_LIVE_APPROVAL")
            self.assertFalse((out / v3.BLOCKED_AUDIT_FILE).exists())
            for fname in v3.FINAL_COMPARISON_OUTPUTS:
                self.assertTrue((out / fname).exists(), f"Expected authorized output missing: {fname}")

    def test_fc_01_tick_mismatch_across_runs_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            _write_utf16_mt5_log(h5a / "20261225.log", ticks=556_507_599, ea_name="FAM_P54_H5A_DI_LE5.ex5")
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "CrossRunParity:ticks_generated_MISMATCH")

    def test_fc_02_test_not_passed_in_journal_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            _write_utf16_mt5_log(h4a / "20261225.log", test_passed=False, ea_name="FAM_P54_H4A_CONDGANN.ex5")
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H4A_CONDGANN:Gate1:test_passed_FAILED")

    def test_fc_03_fatal_runtime_error_in_journal_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            _write_utf16_mt5_log(h5a / "20261225.log", fatal_line="array out of range in FAM_P54_H5A_DI_LE5.mq5", ea_name="FAM_P54_H5A_DI_LE5.ex5")
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H5A_DI_LE5:Gate1:zero_fatal_errors_FAILED")

    def test_fc_04_t01_control_parity_violation_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            lbl_p = t01 / "RX_XAUUSD_Labels.csv"
            df = pd.read_csv(lbl_p)
            df.loc[0, "FinalProfit"] = 100.50  # +$0.50 drift > $0.05 tolerance
            df.to_csv(lbl_p, index=False)
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "Gate2:T01_Parity:completed_net_usd_FAILED")

    def test_fc_05_signalid_mismatch_and_identity_drift_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            # Case A: Direction flipped on SignalID=1 in H5A
            gp = h5a / "Phase5_SignalGate_P54_H5A_DI_LE5.csv"
            df = pd.read_csv(gp)
            df.loc[0, "Direction"] = "SELL"
            df.to_csv(gp, index=False)
            out = root / "out_dir"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "SignalID identity mismatch")

            # Case B: Missing SignalID=2 in H4A
            gp4 = h4a / "Phase5_SignalGate_P54_H4A_CONDGANN.csv"
            df4 = pd.read_csv(gp4)
            df4[df4["SignalID"] != 2].to_csv(gp4, index=False)
            out2 = root / "out_set"
            rc2, res2 = v3.run_validation_pipeline(t01, h5a, h4a, out2, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out2, rc2, res2, "SignalID set mismatch")

    def test_fc_06_orphan_setupids_in_labels_opened_and_r35d_fail_closed(self):
        # Case A: Orphan SetupID=999 in RX_*_Labels without matching OPENED signal
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            lp = h5a / "RX_XAUUSD_Labels.csv"
            df = pd.read_csv(lp)
            orphan = df.iloc[[0]].copy()
            orphan["SetupID"] = 999
            pd.concat([df, orphan], ignore_index=True).to_csv(lp, index=False)
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H5A_DI_LE5:Gate3:setupid_3way_bijection_ok_FAILED")

        # Case B: Missing SetupID in FAM_R35D (orphan OPENED setup without R35D telemetry)
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            rp = h4a / "FAM_R35D_XAUUSD.csv"
            df = pd.read_csv(rp)
            df[df["SetupID"] != 2].to_csv(rp, index=False)
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H4A_CONDGANN:Gate3:zero_orphan_setups_FAILED")

    def test_fc_07_missing_each_mandatory_label_column_fails_closed(self):
        for col in ("IsCensored", "IsFinalized", "CensorReason", "CloseTime", "FinalProfit"):
            with self.subTest(dropped_label_col=col):
                with tempfile.TemporaryDirectory() as td:
                    root = pathlib.Path(td)
                    t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
                    lp = h5a / "RX_XAUUSD_Labels.csv"
                    pd.read_csv(lp).drop(columns=[col]).to_csv(lp, index=False)
                    out = root / "out"
                    rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
                    self._assert_fail_closed(out, rc, res, "INGESTION_OR_SCHEMA_ERROR:ValueError")

    def test_fc_08_unclosed_not_logged_for_unopened_nan_di_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            gp = t01 / "Phase5_SignalGate_P54_T01.csv"
            df = pd.read_csv(gp)
            df.loc[df["GateDecision"] == "BYPASSED", "DI_AgainstCount"] = None
            df.to_csv(gp, index=False)
            out = root / "out"
            rc, res = v3.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_T01_CONTROL:Gate3:zero_nan_di_raw_FAILED")

    def test_fc_09_cli_subprocess_nonzero_exit_and_no_reports(self):
        script = THIS_DIR / "02_validate_p54_real_mt5_outputs_v3.py"
        # Missing CLI args -> exit 2
        cp_noargs = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
        self.assertEqual(cp_noargs.returncode, 2)

        # Real CLI invocation on fixture (will fail Gate 2 vs frozen Phase 5.1 7637-signal reference -> exit 1 & ZERO reports!)
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, _ = _build_clean_3run_fixture(root)
            out = root / "cli_out"
            cp = subprocess.run(
                [sys.executable, str(script), "--t01-dir", str(t01), "--h5a-dir", str(h5a), "--h4a-dir", str(h4a), "--out-dir", str(out)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(cp.returncode, 1)
            for fname in v3.FINAL_COMPARISON_OUTPUTS:
                self.assertFalse((out / fname).exists())
            self.assertTrue((out / v3.BLOCKED_AUDIT_FILE).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
