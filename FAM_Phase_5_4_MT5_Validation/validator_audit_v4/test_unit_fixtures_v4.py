#!/usr/bin/env python3
"""
FAM Phase 5.4 — Portable Unit, V3-Preserved & V4 Fault-Injection Test Suite (Validator v4)
------------------------------------------------------------------------------------------
100% self-contained & portable (ZERO dependency on external /tmp archives; ZERO backtests run).
Real Phase 5.1 archive tests live separately in `test_real_phase51_compat_v4.py` with explicit SKIP.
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
from unittest import mock

import pandas as pd

THIS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parents[1]
sys.path.insert(0, str(THIS_DIR))

v4 = importlib.import_module("02_validate_p54_real_mt5_outputs_v4")


def _write_utf16_mt5_log(
    path: pathlib.Path,
    *,
    ticks: int = 556_507_598,
    bars: int = 4_131_559,
    test_passed: bool = True,
    fatal_line: str | None = None,
    broker: str = "LiteFinance-MT5-Demo",
    build: int = 6410,
    symbol: str = "XAUUSD",
    period: str = "M1",
    modeling_line: str = "generating based on real ticks",
    deposit: str = "100000.00 USD",
    leverage: str = "1:100",
    eff_start: str = "2014.01.03 00:00",
    hist_range: str = "2014.01.01 to 2026.08.20",
    tick_range: str = "2014.01.01 to 2026.08.20",
    debug_build: bool = False,
    ea_name: str = "FAM_P54_T01_CONTROL.ex5",
) -> None:
    lines = [
        "OL\t0\t08:43:54.386\tTester\tCloud servers switched off",
    ]
    if debug_build:
        lines.append(f'RH\t3\t08:45:42.103\tTester\tdebug version of "{ea_name}" detected')
    lines.extend([
        f"PD\t0\t08:45:44.182\tCore 1\tauthorized (agent build {build})",
        f"ID\t0\t08:45:44.188\tTester\t{symbol},{period} ({broker}): testing of Experts\\{ea_name} from 2014.01.01 00:00 to 2026.08.21 00:00",
        f"IG\t0\t08:45:51.584\tCore 1\texpert file added: Experts\\{ea_name}. 3552956 bytes loaded",
        f"NF\t0\t08:45:51.584\tCore 1\tinitial deposit {deposit}, leverage {leverage}",
        f"HM\t0\t08:45:51.584\tCore 1\t{symbol}: history synchronized from {hist_range}",
        f"FS\t0\t08:45:51.584\tCore 1\t{symbol}: history ticks synchronized from {tick_range}",
        f"DE\t3\t08:45:51.584\tCore 1\t{symbol}: start time changed to {eff_start} to provide data at beginning",
        f"NN\t0\t08:45:51.584\tCore 1\t{symbol},{period} ({broker}): {modeling_line}",
    ])
    if fatal_line:
        lines.append(f"XX\t0\t09:10:00.000\tCore 1\t{fatal_line}")
    if test_passed:
        lines.append(
            f"OE\t0\t09:15:44.720\tCore 1\t{symbol},{period}: {ticks} ticks, {bars} bars generated. Environment synchronized in 0:00:00.040. Test passed in 0:30:00.486."
        )
    else:
        lines.append(f"OE\t0\t09:15:44.720\tCore 1\t{symbol},{period}: {ticks} ticks, {bars} bars generated. Aborted unexpectedly.")
    lines.append(f"DP\t0\t09:15:46.390\tCore 1\ttest Experts\\{ea_name} on {symbol},{period} thread finished")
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


def _build_clean_3run_fixture(
    root: pathlib.Path,
    *,
    cand_has_loss: bool = True,
    include_forward: bool = False,
    log_kwargs: dict | None = None,
) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, dict]:
    """
    Build 3 valid synthetic 45-column MT5 run folders (T01_CONTROL, H5A, H4A) matching ALL pinned
    Phase 5.4 Release Build 6410 environment fields, with optional zero-loss candidate or forward rows.
    """
    t01_dir = root / "P54_T01_CONTROL"
    h5a_dir = root / "P54_H5A_DI_LE5"
    h4a_dir = root / "P54_H4A_CONDGANN"
    for d in (t01_dir, h5a_dir, h4a_dir):
        d.mkdir(parents=True, exist_ok=True)

    t01_gate_rows = [
        _make_45col_gate_row(1, "2020.01.10 10:00:00", "BUY", "P1", "ALLOW", "OPENED", 1, "P54_T01"),
        _make_45col_gate_row(2, "2020.02.10 10:00:00", "SELL", "P2", "ALLOW", "OPENED", 2, "P54_T01"),
        _make_45col_gate_row(3, "2020.04.10 10:00:00", "BUY", "P3", "BYPASSED", "NOT_ATTEMPTED", 0, "P54_T01"),
        _make_45col_gate_row(4, "2020.06.10 10:00:00", "BUY", "P4", "ALLOW", "OPENED", 3, "P54_T01"),
    ]
    t01_lbl_rows = [
        {"SetupID": 1, "Step1FillTime": "2020.01.10 10:00:05", "CloseTime": "2020.01.10 12:00:00", "FinalEvent": "TP", "FinalProfit": 100.0, "MaxStep": 1, "MFEMoney": 110.0, "MAEMoney": 10.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 2, "Step1FillTime": "2020.02.10 10:00:05", "CloseTime": "2020.02.10 12:00:00", "FinalEvent": "STOP", "FinalProfit": -40.0, "MaxStep": 5, "MFEMoney": 5.0, "MAEMoney": 45.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 3, "Step1FillTime": "2020.06.10 10:00:05", "CloseTime": "2020.06.30 23:59:57", "FinalEvent": "EOT_OPEN", "FinalProfit": -250.0, "MaxStep": 3, "MFEMoney": 10.0, "MAEMoney": 260.0, "IsFinalized": 1, "IsCensored": 1, "CensorReason": "EOT_OPEN"},
    ]
    t01_r35_rows = [
        {"SetupID": 1, "MinAccountMarginLevelPct": 95000.0},
        {"SetupID": 2, "MinAccountMarginLevelPct": 88000.0},
        {"SetupID": 3, "MinAccountMarginLevelPct": 91000.0},
    ]

    cand_gate_rows = [
        _make_45col_gate_row(1, "2020.01.10 10:00:00", "BUY", "P1", "ALLOW", "OPENED", 1, "P54_CAND"),
        _make_45col_gate_row(2, "2020.02.10 10:00:00", "SELL", "P2", "REJECT_FILTER", "SKIPPED_BY_FILTER", 0, "P54_CAND"),
        _make_45col_gate_row(3, "2020.04.10 10:00:00", "BUY", "P3", "ALLOW", "OPENED", 2, "P54_CAND"),
        _make_45col_gate_row(4, "2020.06.10 10:00:00", "BUY", "P4", "ALLOW", "OPENED", 3, "P54_CAND"),
    ]
    # Include a small loss (-10.0) when cand_has_loss=True so PF is finite & estimable; otherwise +50.0 (zero loss -> PF NOT_ESTIMABLE)
    cand_s2_event = "STOP" if cand_has_loss else "TP"
    cand_s2_profit = -10.0 if cand_has_loss else 50.0
    cand_lbl_rows = [
        {"SetupID": 1, "Step1FillTime": "2020.01.10 10:00:05", "CloseTime": "2020.01.10 12:00:00", "FinalEvent": "TP", "FinalProfit": 100.0, "MaxStep": 1, "MFEMoney": 110.0, "MAEMoney": 10.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 2, "Step1FillTime": "2020.04.10 10:00:05", "CloseTime": "2020.04.10 14:00:00", "FinalEvent": cand_s2_event, "FinalProfit": cand_s2_profit, "MaxStep": 2, "MFEMoney": 60.0, "MAEMoney": 12.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""},
        {"SetupID": 3, "Step1FillTime": "2020.06.10 10:00:05", "CloseTime": "2020.06.30 23:59:57", "FinalEvent": "EOT_OPEN", "FinalProfit": -250.0, "MaxStep": 3, "MFEMoney": 10.0, "MAEMoney": 260.0, "IsFinalized": 1, "IsCensored": 1, "CensorReason": "EOT_OPEN"},
    ]
    cand_r35_rows = [
        {"SetupID": 1, "MinAccountMarginLevelPct": 95000.0},
        {"SetupID": 2, "MinAccountMarginLevelPct": 92000.0},
        {"SetupID": 3, "MinAccountMarginLevelPct": 91000.0},
    ]

    if include_forward:
        # Forward signal >= 2026-08-21 across ALL 3 tables (SignalGate, Labels, R35D) with huge +$9999 profit
        # MUST be cleanly quarantined, NOT flagged as Cohort orphan, and 0% leaked into Cohort metrics!
        t01_gate_rows.append(_make_45col_gate_row(5, "2026.09.15 10:00:00", "BUY", "P5_FWD", "ALLOW", "OPENED", 4, "P54_T01"))
        t01_lbl_rows.append({"SetupID": 4, "Step1FillTime": "2026.09.15 10:00:05", "CloseTime": "2026.09.15 12:00:00", "FinalEvent": "TP", "FinalProfit": 9999.0, "MaxStep": 1, "MFEMoney": 9999.0, "MAEMoney": 0.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""})
        t01_r35_rows.append({"SetupID": 4, "MinAccountMarginLevelPct": 99000.0})

        cand_gate_rows.append(_make_45col_gate_row(5, "2026.09.15 10:00:00", "BUY", "P5_FWD", "ALLOW", "OPENED", 4, "P54_CAND"))
        cand_lbl_rows.append({"SetupID": 4, "Step1FillTime": "2026.09.15 10:00:05", "CloseTime": "2026.09.15 12:00:00", "FinalEvent": "TP", "FinalProfit": 9999.0, "MaxStep": 1, "MFEMoney": 9999.0, "MAEMoney": 0.0, "IsFinalized": 1, "IsCensored": 0, "CensorReason": ""})
        cand_r35_rows.append({"SetupID": 4, "MinAccountMarginLevelPct": 99000.0})

    lkw = dict(log_kwargs or {})
    pd.DataFrame(t01_gate_rows, columns=v4.P54_SIGNAL_GATE_45_COLUMNS).to_csv(t01_dir / "Phase5_SignalGate_P54_T01.csv", index=False)
    pd.DataFrame(t01_lbl_rows).to_csv(t01_dir / "RX_XAUUSD_Labels.csv", index=False)
    pd.DataFrame(t01_r35_rows).to_csv(t01_dir / "FAM_R35D_XAUUSD.csv", index=False)
    _write_utf16_mt5_log(t01_dir / "20261225.log", ea_name="FAM_P54_T01_CONTROL.ex5", **lkw)

    for d, ea in ((h5a_dir, "FAM_P54_H5A_DI_LE5.ex5"), (h4a_dir, "FAM_P54_H4A_CONDGANN.ex5")):
        pd.DataFrame(cand_gate_rows, columns=v4.P54_SIGNAL_GATE_45_COLUMNS).to_csv(d / f"Phase5_SignalGate_{d.name}.csv", index=False)
        pd.DataFrame(cand_lbl_rows).to_csv(d / "RX_XAUUSD_Labels.csv", index=False)
        pd.DataFrame(cand_r35_rows).to_csv(d / "FAM_R35D_XAUUSD.csv", index=False)
        _write_utf16_mt5_log(d / "20261225.log", ea_name=ea, **lkw)

    fixture_t01_ref = {
        "raw_signals": 4,
        "opened_setups": 3,
        "completed_setups": 2,
        "completed_stops": 1,
        "completed_net_usd": 60.0,
        "completed_pf": 2.5,
        "completed_maxdd_closedt_usd": 40.0,
        "ticks_generated": lkw.get("ticks", 556_507_598),
        "bars_generated": lkw.get("bars", 4_131_559),
    }
    return t01_dir, h5a_dir, h4a_dir, fixture_t01_ref


class TestValidatorV4CoreUnit(unittest.TestCase):
    """Portable core unit tests (all v2/v3 unit checks preserved + v4 Holm policy unit checks)."""

    def test_01_deterministic_seed_ast_no_hash_and_cross_pythonhashseed(self):
        src_text = (THIS_DIR / "02_validate_p54_real_mt5_outputs_v4.py").read_text(encoding="utf-8")
        tree = ast.parse(src_text)
        hash_calls = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "hash"
        ]
        self.assertEqual(hash_calls, [])

        seen = set()
        for metric in ("NetPnL", "Expectancy", "Stop_Rate", "PF", "MaxDD"):
            for L in (1, 3, 6, 12):
                s = v4.deterministic_boot_seed(metric, L)
                self.assertNotIn(s, seen)
                seen.add(s)

        probe = (
            "import json, sys, pandas as pd, importlib; "
            f"sys.path.insert(0, {str(THIS_DIR)!r}); "
            "v4 = importlib.import_module('02_validate_p54_real_mt5_outputs_v4'); "
            "df0 = pd.DataFrame({'SignalMonth':['2020-01','2020-03','2020-04'], 'FinalProfit':[10.0,-4.0,8.0], 'FinalEvent':['TP','STOP','TP']}); "
            "df1 = pd.DataFrame({'SignalMonth':['2020-01','2020-03','2020-04'], 'FinalProfit':[12.0,-2.0,9.0], 'FinalEvent':['TP','STOP','TP']}); "
            "out = [v4.repaired_circular_mbb_pair(df1, df0, m, L=3, B=500, start_ym='2020-01', end_ym='2020-06') for m in ('NetPnL','Expectancy','Stop_Rate','PF')]; "
            "print(json.dumps(out, sort_keys=True))"
        )
        res = []
        for hseed in ("1", "987654321"):
            cp = subprocess.run([sys.executable, "-c", probe], env=dict(os.environ, PYTHONHASHSEED=hseed), capture_output=True, text=True, check=True)
            res.append(json.loads(cp.stdout))
        self.assertEqual(res[0], res[1])

    def test_02_contiguous_monthly_calendar_preserves_zero_trade_months(self):
        cal = v4.build_contiguous_monthly_calendar("2014-01", "2026-08")
        self.assertEqual(len(cal), 152)
        df_ctrl = pd.DataFrame({"SignalMonth": ["2020-01", "2020-04", "2020-06"], "FinalProfit": [10.0, -5.0, 7.0], "FinalEvent": ["TP", "STOP", "TP"]})
        df_cand = pd.DataFrame({"SignalMonth": ["2020-01", "2020-06"], "FinalProfit": [12.0, 9.0], "FinalEvent": ["TP", "TP"]})
        mbb = v4.repaired_circular_mbb_pair(df_cand, df_ctrl, "NetPnL", L=3, B=500, start_ym="2020-01", end_ym="2020-06")
        self.assertEqual(mbb["Calendar_Months_T"], 6)
        self.assertEqual(mbb["Both_ZeroTrade_Months_Preserved"], 3)

    def test_03_realized_maxdd_strictly_ordered_by_closedt(self):
        df = pd.DataFrame({
            "SetupID": [1, 2, 3],
            "CloseTime": ["2020.01.02 10:00:00", "2020.01.04 10:00:00", "2020.01.03 10:00:00"],
            "FinalProfit": [-100.0, +150.0, -100.0],
            "FinalEvent": ["STOP", "TP", "STOP"],
        })
        dd = v4.compute_realized_maxdd(df, initial_deposit=100_000.0)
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
            "CensorReason": ["", "", "EOT_OPEN"],
        })
        mat, exc, _ = v4.partition_realized_vs_censored(cand_labels)
        res = v4.compute_freed_slot_telemetry(
            {"label": "T01", "gate_df": g_ctrl},
            {"label": "H5A", "gate_df": g_cand, "matured_df": mat, "excluded_df": exc},
        )
        self.assertEqual(res["Freed_Slot_Opened_Real_MT5"], 2)
        self.assertEqual(res["Freed_Slot_Realized_Completed"], 1)
        self.assertEqual(res["Freed_Slot_Excluded_EOT_Or_Censored"], 1)
        self.assertEqual(res["Freed_Slot_Unmatched_SetupIDs"], 0)
        self.assertEqual(res["Freed_Slot_Realized_Net_USD"], 15.50)

    def test_05_45_column_schema_matches_all_3_mq5_builds(self):
        self.assertEqual(len(v4.P54_SIGNAL_GATE_45_COLUMNS), 45)
        for rel in (
            "FAM_Phase_5_4_MT5_Validation/builds/P54_T01_CONTROL/FAM_P54_T01_CONTROL.mq5",
            "FAM_Phase_5_4_MT5_Validation/builds/P54_H5A_DI_LE5/FAM_P54_H5A_DI_LE5.mq5",
            "FAM_Phase_5_4_MT5_Validation/builds/P54_H4A_CONDGANN/FAM_P54_H4A_CONDGANN.mq5",
        ):
            src = (REPO_ROOT / rel).read_bytes().decode("utf-8")
            m = re.search(r"uint hdr_written = FileWrite\(g_p5_gate_file,(.*?)\);", src, re.S)
            self.assertIsNotNone(m)
            self.assertEqual(re.findall(r'"([^"]+)"', m.group(1)), v4.P54_SIGNAL_GATE_45_COLUMNS)

    def test_06_partition_mandatory_columns_no_permissive_fallback(self):
        base = pd.DataFrame({
            "SetupID": [1, 2],
            "FinalEvent": ["TP", "EOT_OPEN"],
            "CloseTime": ["2020.01.02 10:00:00", "2026.08.20 23:59:57"],
            "FinalProfit": [50.0, -999.0],
            "IsCensored": [0, 1],
            "IsFinalized": [1, 1],
            "CensorReason": ["", "EOT_OPEN"],
        })
        for col in v4.REQUIRED_LABEL_COLUMNS:
            with self.subTest(missing_column=col):
                with self.assertRaises(ValueError):
                    v4.partition_realized_vs_censored(base.drop(columns=[col]))
        for col, bad_val in (("IsCensored", None), ("IsFinalized", None), ("IsCensored", 2)):
            bad = base.copy()
            bad[col] = bad[col].astype(object)
            bad.loc[0, col] = bad_val
            with self.assertRaises(ValueError):
                v4.partition_realized_vs_censored(bad)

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
        mat, exc, audit = v4.partition_realized_vs_censored(labels)
        self.assertEqual(len(mat), 2)
        self.assertEqual(len(exc), 3)
        self.assertAlmostEqual(float(mat["FinalProfit"].sum()), 60.0)
        self.assertEqual(audit["eot_open_rows"], 1)

    def test_08_utf16le_build6410_fixture_journal_parser(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "20261225.log"
            _write_utf16_mt5_log(p, debug_build=False)
            m = v4.parse_mt5_tester_log_file(p)
            self.assertEqual(m["broker_server"], "LiteFinance-MT5-Demo")
            self.assertEqual(m["agent_build"], 6410)
            self.assertFalse(m["is_debug_build"])
            self.assertEqual(m["ticks_generated"], 556_507_598)
            self.assertEqual(m["bars_generated"], 4_131_559)

    def test_09_holm_policy_preserves_full_family_conservative_and_fail_closed(self):
        """[v4 FIX 4] Verify conservative Holm keeps full M_planned (ZERO silent family shrinkage!)."""
        res = v4.holm_adjust_with_policy([0.01, 0.02, None, None], policy=v4.HOLM_POLICY_CONSERVATIVE)
        self.assertEqual(res["M_planned"], 4)
        self.assertEqual(res["M_estimable"], 2)
        self.assertEqual(res["M_not_estimable"], 2)
        # MUST multiply by full M_planned=4 and M_planned-1=3 -> [0.04, 0.06], NOT shrunk [0.02, 0.02]!
        self.assertEqual(res["adjusted_p"], [0.04, 0.06, None, None])
        self.assertEqual(
            res["statuses"],
            [
                "ESTIMABLE_ADJUSTED_FULL_M",
                "ESTIMABLE_ADJUSTED_FULL_M",
                "NOT_ESTIMABLE_CONSERVATIVE_M_PRESERVED",
                "NOT_ESTIMABLE_CONSERVATIVE_M_PRESERVED",
            ],
        )

        # Strict fail-closed policy MUST raise ValueError on None / NaN
        with self.assertRaises(ValueError):
            v4.holm_adjust_with_policy([0.01, None], policy=v4.HOLM_POLICY_FAIL_CLOSED)
        with self.assertRaises(ValueError):
            v4.holm_adjust_with_policy([0.01, float("nan")], policy=v4.HOLM_POLICY_FAIL_CLOSED)
        # Invalid p outside [0,1] MUST fail under ALL policies
        with self.assertRaises(ValueError):
            v4.holm_adjust_with_policy([-0.01, 0.5], policy=v4.HOLM_POLICY_CONSERVATIVE)
        with self.assertRaises(ValueError):
            v4.holm_adjust_with_policy([1.05, 0.5], policy=v4.HOLM_POLICY_CONSERVATIVE)


class TestValidatorV4FailClosedV3Carried(unittest.TestCase):
    """All 10 Fail-Closed tests carried forward from v3."""

    def _assert_fail_closed(self, out_dir: pathlib.Path, exit_code: int, result: dict, expected_substr: str):
        self.assertNotEqual(exit_code, 0)
        self.assertEqual(result["overall_verdict"], "FAIL_CLOSED_BLOCKED")
        self.assertFalse(result["comparison_report_authorized"])
        for fname in v4.FINAL_COMPARISON_OUTPUTS:
            self.assertFalse((out_dir / fname).exists(), f"Unauthorized file remained: {fname}")
        blocked = out_dir / v4.BLOCKED_AUDIT_FILE
        self.assertTrue(blocked.exists())
        payload = json.loads(blocked.read_text(encoding="utf-8"))
        self.assertFalse(payload["comparison_report_authorized"])
        self.assertIn(expected_substr, " | ".join(payload["failed_gates"]))

    def test_fc_00_positive_control_all_gates_pass_authorizes_reports(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=200, block_lengths=[1, 3], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self.assertEqual(rc, 0, f"Positive control failed: {res}")
            self.assertTrue(res["comparison_report_authorized"])
            self.assertFalse((out / v4.BLOCKED_AUDIT_FILE).exists())
            for fname in v4.FINAL_COMPARISON_OUTPUTS:
                self.assertTrue((out / fname).exists())
            # Zero leftover .tmp_* files
            self.assertEqual([p.name for p in out.glob(".tmp_*")], [])

    def test_fc_01_tick_mismatch_across_runs_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            _write_utf16_mt5_log(h5a / "20261225.log", ticks=556_507_599, ea_name="FAM_P54_H5A_DI_LE5.ex5")
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "CrossRunParity:ticks_generated_MISMATCH")

    def test_fc_02_test_not_passed_in_journal_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            _write_utf16_mt5_log(h4a / "20261225.log", test_passed=False, ea_name="FAM_P54_H4A_CONDGANN.ex5")
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H4A_CONDGANN:Gate1:test_passed_FAILED")

    def test_fc_03_fatal_runtime_error_in_journal_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            _write_utf16_mt5_log(h5a / "20261225.log", fatal_line="array out of range in FAM.mq5", ea_name="FAM_P54_H5A_DI_LE5.ex5")
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H5A_DI_LE5:Gate1:zero_fatal_errors_FAILED")

    def test_fc_04_t01_control_parity_violation_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            lp = t01 / "RX_XAUUSD_Labels.csv"
            df = pd.read_csv(lp)
            df.loc[0, "FinalProfit"] = 100.50
            df.to_csv(lp, index=False)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "Gate2:T01_Parity:completed_net_usd_FAILED")

    def test_fc_05_signalid_mismatch_and_identity_drift_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            gp = h5a / "Phase5_SignalGate_P54_H5A_DI_LE5.csv"
            df = pd.read_csv(gp)
            df.loc[0, "Direction"] = "SELL"
            df.to_csv(gp, index=False)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "SignalID identity mismatch")

    def test_fc_06_orphan_setupids_in_labels_and_r35d_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            lp = h5a / "RX_XAUUSD_Labels.csv"
            df = pd.read_csv(lp)
            orphan = df.iloc[[0]].copy()
            orphan["SetupID"] = 999
            pd.concat([df, orphan], ignore_index=True).to_csv(lp, index=False)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H5A_DI_LE5:Gate3:cohort_setupid_3way_bijection_ok_FAILED")

    def test_fc_07_missing_each_mandatory_label_column_fails_closed(self):
        for col in ("IsCensored", "IsFinalized", "CensorReason", "CloseTime", "FinalProfit"):
            with self.subTest(dropped_col=col):
                with tempfile.TemporaryDirectory() as td:
                    root = pathlib.Path(td)
                    t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
                    lp = h5a / "RX_XAUUSD_Labels.csv"
                    pd.read_csv(lp).drop(columns=[col]).to_csv(lp, index=False)
                    out = root / "out"
                    rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
                    self._assert_fail_closed(out, rc, res, "PIPELINE_STAGE_EXCEPTION:ValueError")

    def test_fc_08_unclosed_not_logged_for_unopened_nan_di_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            gp = t01 / "Phase5_SignalGate_P54_T01.csv"
            df = pd.read_csv(gp)
            df.loc[df["GateDecision"] == "BYPASSED", "DI_AgainstCount"] = None
            df.to_csv(gp, index=False)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_T01_CONTROL:Gate3:zero_nan_di_raw_FAILED")

    def test_fc_09_cli_subprocess_nonzero_exit_and_no_reports(self):
        script = THIS_DIR / "02_validate_p54_real_mt5_outputs_v4.py"
        self.assertEqual(subprocess.run([sys.executable, str(script)], capture_output=True, text=True).returncode, 2)
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, _ = _build_clean_3run_fixture(root)
            out = root / "cli_out"
            cp = subprocess.run([sys.executable, str(script), "--t01-dir", str(t01), "--h5a-dir", str(h5a), "--h4a-dir", str(h4a), "--out-dir", str(out)], capture_output=True, text=True)
            self.assertEqual(cp.returncode, 1)
            for fname in v4.FINAL_COMPARISON_OUTPUTS:
                self.assertFalse((out / fname).exists())
            self.assertTrue((out / v4.BLOCKED_AUDIT_FILE).exists())


class TestValidatorV4NewAuditItems(unittest.TestCase):
    """Dedicated positive-control & fault-injection tests for ALL FOUR v4 audit requirements."""

    def _assert_fail_closed(self, out_dir: pathlib.Path, exit_code: int, result: dict, expected_substr: str):
        self.assertNotEqual(exit_code, 0)
        self.assertEqual(result["overall_verdict"], "FAIL_CLOSED_BLOCKED")
        self.assertFalse(result["comparison_report_authorized"])
        for fname in v4.FINAL_COMPARISON_OUTPUTS:
            self.assertFalse((out_dir / fname).exists(), f"Partial/stale file leaked on failure: {fname}")
        blocked = out_dir / v4.BLOCKED_AUDIT_FILE
        self.assertTrue(blocked.exists())
        payload = json.loads(blocked.read_text(encoding="utf-8"))
        self.assertFalse(payload["comparison_report_authorized"])
        self.assertIn(expected_substr, " | ".join(payload["failed_gates"]))

    # [v4 FIX 1] Atomic Output Tests
    def test_v4_01_atomic_output_mbb_exception_leaves_zero_comparison_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            out = root / "out"
            out.mkdir(parents=True, exist_ok=True)
            # Pre-seed stale comparison CSVs to prove atomic rollback purges them too!
            for fname in v4.FINAL_COMPARISON_OUTPUTS:
                (out / fname).write_text("STALE_DATA", encoding="utf-8")

            with mock.patch.object(v4, "repaired_circular_mbb_pair", side_effect=RuntimeError("INJECTED_MBB_CRASH")):
                rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "INJECTED_MBB_CRASH")

    def test_v4_02_atomic_output_holm_exception_leaves_zero_comparison_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            out = root / "out"
            with mock.patch.object(v4, "holm_adjust_with_policy", side_effect=RuntimeError("INJECTED_HOLM_CRASH")):
                rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "INJECTED_HOLM_CRASH")

    # [v4 FIX 2] Environment Pinning Tests (ALL 3 runs share the SAME wrong value -> STILL FAILS CLOSED!)
    def test_v4_03_environment_pinning_blocks_wrong_broker_build_dates_modeling_and_debug_even_when_all_3_match(self):
        pinned_faults = [
            ("wrong_broker", {"broker": "MetaQuotes-Demo"}, "pinned_broker_server_FAILED"),
            ("wrong_build", {"build": 6400}, "pinned_agent_build_FAILED"),
            ("wrong_symbol", {"symbol": "EURUSD"}, "pinned_symbol_FAILED"),
            ("wrong_period", {"period": "M5"}, "pinned_period_FAILED"),
            ("wrong_modeling", {"modeling_line": "generating based on 1 minute OHLC"}, "pinned_modeling_real_ticks_FAILED"),
            ("wrong_deposit", {"deposit": "50000.00 USD"}, "pinned_deposit_and_currency_FAILED"),
            ("wrong_leverage", {"leverage": "1:500"}, "pinned_leverage_FAILED"),
            ("wrong_effective_start", {"eff_start": "2015.01.02 00:00"}, "pinned_effective_start_time_FAILED"),
            ("wrong_history_range", {"hist_range": "2014.01.01 to 2025.12.31"}, "pinned_history_sync_range_FAILED"),
            ("wrong_ticks_range", {"tick_range": "2014.01.01 to 2025.12.31"}, "pinned_ticks_sync_range_FAILED"),
            ("debug_ex5_build", {"debug_build": True}, "pinned_release_not_debug_build_FAILED"),
        ]
        for case_name, lkw, expected_err in pinned_faults:
            with self.subTest(pinned_case=case_name):
                with tempfile.TemporaryDirectory() as td:
                    root = pathlib.Path(td)
                    t01, h5a, h4a, ref = _build_clean_3run_fixture(root, log_kwargs=lkw)
                    out = root / "out"
                    rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
                    self._assert_fail_closed(out, rc, res, expected_err)

    # [v4 FIX 3] Unified Forward Quarantine Tests (Positive Control + Fault Injections)
    def test_v4_04_unified_forward_quarantine_positive_control_not_flagged_as_orphan(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root, include_forward=True)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=200, block_lengths=[1, 3], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self.assertEqual(rc, 0, f"Valid forward rows wrongly blocked pipeline: {res}")
            self.assertTrue(res["comparison_report_authorized"])

            summary = pd.read_csv(out / "01_p54_threeway_real_mt5_summary.csv")
            t01_row = summary[summary["Run"] == "P54_T01_CONTROL"].iloc[0]
            # Forward rows quarantined cleanly -> NOT Cohort orphans, ZERO leakage of +$9999 into Cohort PnL!
            self.assertEqual(int(t01_row["Orphan_Setup_Count"]), 0)
            self.assertTrue(bool(t01_row["Bijection_3Way_OK"]))
            self.assertTrue(bool(t01_row["Forward_Bijection_3Way_OK"]))
            self.assertEqual(float(t01_row["Net_PnL_USD"]), 60.0)
            self.assertEqual(int(t01_row["Forward_Quarantined_Raw_Signals"]), 1)
            self.assertEqual(int(t01_row["Forward_Quarantined_Opened_Setups"]), 1)
            self.assertEqual(int(t01_row["Forward_Quarantined_Labels_Rows"]), 1)
            self.assertEqual(int(t01_row["Forward_Quarantined_R35D_Rows"]), 1)
            self.assertEqual(str(t01_row["Forward_Sample_Status"]), "INSUFFICIENT_FORWARD_SAMPLE_QUARANTINED")

    def test_v4_05_unified_forward_quarantine_fault_injection_forward_mismatch_and_true_cohort_orphan(self):
        # Fault A: Forward setup present in SignalGate & Labels, but missing from R35D -> FAIL-CLOSED
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root, include_forward=True)
            rp = h5a / "FAM_R35D_XAUUSD.csv"
            df = pd.read_csv(rp)
            df[df["SetupID"] != 4].to_csv(rp, index=False)  # drop forward SetupID=4 from R35D
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H5A_DI_LE5:Gate3:forward_quarantine_3way_bijection_ok_FAILED")

        # Fault B: True Cohort orphan (SetupID=777 in Labels with Step1FillTime < cutoff) while valid forward rows also exist -> FAIL-CLOSED
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root, include_forward=True)
            lp = h4a / "RX_XAUUSD_Labels.csv"
            df = pd.read_csv(lp)
            orphan = df.iloc[[0]].copy()
            orphan["SetupID"] = 777
            pd.concat([df, orphan], ignore_index=True).to_csv(lp, index=False)
            out = root / "out"
            rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "P54_H4A_CONDGANN:Gate3:zero_cohort_orphan_setups_FAILED")

    # [v4 FIX 4] Holm Adjustment for NOT_ESTIMABLE Hypotheses (Positive Control + Strict Fail-Closed Fault)
    def test_v4_06_holm_not_estimable_conservative_positive_control_and_fail_closed_policy(self):
        # Positive Control: Zero-loss candidate -> PF is NOT_ESTIMABLE; default conservative policy preserves M_planned=8
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root, cand_has_loss=False)
            out = root / "out_cons"
            rc, res = v4.run_validation_pipeline(
                t01, h5a, h4a, out, boot_b=200, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06",
                holm_policy=v4.HOLM_POLICY_CONSERVATIVE,
            )
            self.assertEqual(rc, 0, f"Conservative Holm policy unexpectedly failed: {res}")
            mbb_df = pd.read_csv(out / "03_p54_repaired_mbb_inference.csv")
            self.assertEqual(len(mbb_df), 8)
            self.assertTrue((mbb_df["Holm_Policy"] == v4.HOLM_POLICY_CONSERVATIVE).all())
            self.assertTrue((mbb_df["Holm_Family_M_Planned"] == 8).all())
            self.assertTrue((mbb_df["Holm_Family_M_Estimable"] == 6).all())
            self.assertTrue((mbb_df["Holm_Family_M_NotEstimable"] == 2).all())
            pf_rows = mbb_df[mbb_df["Metric"] == "PF"]
            self.assertTrue((pf_rows["Estimability_Status"] == "NOT_ESTIMABLE").all())
            self.assertTrue((pf_rows["Holm_Status"] == "NOT_ESTIMABLE_CONSERVATIVE_M_PRESERVED").all())
            self.assertTrue(pf_rows["Holm_Adj_p"].isna().all())

            # Strict Fail-Closed Policy on the EXACT same zero-loss candidate MUST block & leave ZERO comparison files!
            out_fc = root / "out_fc"
            rc2, res2 = v4.run_validation_pipeline(
                t01, h5a, h4a, out_fc, boot_b=200, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06",
                holm_policy=v4.HOLM_POLICY_FAIL_CLOSED,
            )
            self._assert_fail_closed(out_fc, rc2, res2, "FAIL_CLOSED_ON_NOT_ESTIMABLE")

    def test_v4_07_atomic_publish_midway_io_error_rolls_back_all_comparison_files(self):
        """[v4 FIX 1] Even if atomic publish fails on file #3 after files #1 & #2 were replaced, ALL comparison files are rolled back."""
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            t01, h5a, h4a, ref = _build_clean_3run_fixture(root)
            out = root / "out_midfail"
            real_write = v4._atomic_write_bytes
            call_count = {"n": 0}

            def flaky_write(target: pathlib.Path, data: bytes) -> None:
                call_count["n"] += 1
                if call_count["n"] == 3 and target.name != v4.BLOCKED_AUDIT_FILE:
                    raise OSError("INJECTED_MIDWAY_DISK_ERROR")
                real_write(target, data)

            with mock.patch.object(v4, "_atomic_write_bytes", side_effect=flaky_write):
                rc, res = v4.run_validation_pipeline(t01, h5a, h4a, out, boot_b=100, block_lengths=[1], t01_ref=ref, cohort_start_ym="2020-01", cohort_end_ym="2020-06")
            self._assert_fail_closed(out, rc, res, "ATOMIC_PUBLISH_IO_ERROR:OSError:INJECTED_MIDWAY_DISK_ERROR")
            self.assertEqual([p.name for p in out.glob(".tmp_*")], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
