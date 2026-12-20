#!/usr/bin/env python3
"""
FAM Phase 2.1.2 Automated Contract Verification Test Suite
==========================================================
Covers all 25 core contract tests (01..25), storage-integrity hardening &
streaming scalability benchmark (26..30), AND all 18 Phase 2.1.2 audit-closure
tests (31..48):
  - stop_count=999 with 4 setups -> FAIL
  - missing run_completion_status -> FAIL
  - run_completion_status='INVALID_VALUE' / 'COMPLETE' -> FAIL
  - PERF_AUDIT all FUNCTION record_type='XXXXXXXX' -> FAIL
  - Exact 17 Profiler functions + 6 Profiler ops + 18-bin histogram sums
  - Exact RX_Labels tp/stop/eot/other/censored + realized PnL with 2-decimal
    per-row rounding bounds & censored-record exclusion
  - open_failed & header_written enforcement
  - Independent storage_status='COMPLETE' with deinit_reason=1 &
    run_completion_status='UNKNOWN' -> PASS
  - Leftover .tmp / .prev.bak manifest backup artifacts -> FAIL
  - Enabled Tester screenshots folder & PNG signature/count verification
  - Real MT5 run check confirming real errors are NEVER hidden while genuine
    RX_Labels outcomes/PnL & PERF_AUDIT 17+6 rows pass with zero false positives

Run:
  python3 -m unittest -v tests/test_verify_dataset_contract.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from dataset_contract_schema import (  # noqa: E402
    CSV_COLUMN_SCHEMAS,
    DATASET_CATALOG,
    PERF_AUDIT_FUNCTION_NAMES,
    PERF_AUDIT_HIST_BINS,
    PERF_AUDIT_OP_NAMES,
    REQUIRED_INPUT_NAMES,
    SCHEMA_VERSION,
)
from verify_dataset_contract import (  # noqa: E402
    verify_legacy_run,
    verify_phase_2_1_run,
)

# Minimal valid 67-byte 1x1 PNG (header + IHDR + IDAT + IEND)
VALID_MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make_default_inputs(screenshots_enabled: bool = False) -> Dict[str, Any]:
    inps: Dict[str, Any] = {}
    for name in REQUIRED_INPUT_NAMES:
        if name in (
            "inp_enable_market_edge_collector",
            "inp_export_position_open_dataset",
            "inp_div_research_export",
            "inp_gann_enable",
            "inp_gann_research_export",
            "inp_fast_backtest_mode",
            "inp_stop_screenshot_copy_common",
        ):
            inps[name] = True
        elif name == "inp_tester_screenshot_enable":
            inps[name] = screenshots_enabled
        elif name == "inp_stop_screenshot_folder":
            inps[name] = "StopScreenshots"
        elif name == "inp_win_screenshot_folder":
            inps[name] = "WinScreenshots"
        elif name == "inp_market_edge_version":
            inps[name] = "MARKET_EDGE_MFE_ATR_12_V1"
        elif name == "inp_magic_number":
            inps[name] = 123456
        else:
            inps[name] = 0
    return inps


def write_csv_dataset(
    path: Path,
    ds_id: str,
    rows: List[List[str]],
    header_override: Optional[List[str]] = None,
) -> int:
    cat = DATASET_CATALOG[ds_id]
    delim = cat["delimiter"]
    cols = header_override if header_override is not None else list(CSV_COLUMN_SCHEMAS[ds_id])
    parts: List[bytes] = []
    if cat["bom"]:
        parts.append(b"\xef\xbb\xbf")
    if cat["excel_sep"]:
        parts.append(f"sep={delim}\r\n".encode("utf-8"))
    parts.append((delim.join(cols) + "\r\n").encode("utf-8"))
    for r in rows:
        parts.append((delim.join(r) + "\r\n").encode("utf-8"))
    data = b"".join(parts)
    path.write_bytes(data)
    return len(data)


def blank_row(ds_id: str, overrides: Dict[str, str]) -> List[str]:
    cols = CSV_COLUMN_SCHEMAS[ds_id]
    row = ["0"] * len(cols)
    for k, v in overrides.items():
        row[cols.index(k)] = v
    return row


def make_canonical_perf_rows(sym: str = "XAUUSD", tf: str = "PERIOD_M1") -> List[List[str]]:
    rows: List[List[str]] = []
    for i, fn_name in enumerate(PERF_AUDIT_FUNCTION_NAMES):
        calls = 100 + i * 10
        bins = [0] * PERF_AUDIT_HIST_BINS
        bins[2] = calls
        rows.append(
            blank_row(
                "DS-09",
                {
                    "record_type": "FUNCTION",
                    "name": fn_name,
                    "symbol": sym,
                    "timeframe": tf,
                    "calls": str(calls),
                    "total_us": str(calls * 15),
                    "avg_us": "15.00",
                    "max_us": "250",
                    "hist_counts": "|".join(str(b) for b in bins),
                },
            )
        )
    for i, op_name in enumerate(PERF_AUDIT_OP_NAMES):
        rows.append(
            blank_row(
                "DS-09",
                {
                    "record_type": "OP",
                    "name": op_name,
                    "symbol": sym,
                    "timeframe": tf,
                    "calls": str(50 + i * 5),
                    "total_us": "",
                    "avg_us": "",
                    "max_us": "",
                    "hist_counts": "",
                },
            )
        )
    return rows


def build_valid_run(
    run_dir: Path,
    run_id: str = "20261215_101500_T1000_U5000_A1A2B3C4_XAUUSD_PERIOD_M1",
    zero_trades: bool = False,
    num_setups: int = 4,
    deinit_reason: int = 1,
    setup_outcomes: Optional[List[Tuple[str, str, float]]] = None,
    screenshots_enabled: bool = False,
) -> Tuple[Path, Dict[str, Any]]:
    """Create a 100% contract-compliant Phase 2.1.2 synthetic run folder.

    `setup_outcomes`, if given, is a list of `(FinalEvent, IsCensored, FinalProfit)`
    tuples (length overrides `num_setups`).
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    rx_rid = f"RX_{run_id}"
    sym = "XAUUSD"
    tf = "PERIOD_M1"
    stem = f"FAM_MT5Research_TESTER_123456_{sym}_{run_id}"
    rx_stem = f"RX_{sym}_{rx_rid}"
    inputs = make_default_inputs(screenshots_enabled=screenshots_enabled)

    (run_dir / ".fam_run_claim.lock").write_text("OWNER|A1A2B3C4|T1000|U5000|C1|TESTER\n", encoding="utf-8")

    if zero_trades:
        num_setups = 0
        setup_outcomes = []
    elif setup_outcomes is not None:
        num_setups = len(setup_outcomes)
    else:
        setup_outcomes = [("TP", "0", 100.0) for _ in range(num_setups)]

    div_rows: List[List[str]] = []
    gann_rows: List[List[str]] = []
    rx_feat_rows: List[List[str]] = []
    rx_lbl_rows: List[List[str]] = []
    rx_evt_rows: List[List[str]] = []
    po_rows: List[List[str]] = []
    sp_rows: List[List[str]] = []
    s1c_rows: List[List[str]] = []

    step_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    tp_cnt = stop_cnt = eot_cnt = other_cnt = cens_cnt = 0
    total_pnl = 0.0
    rec_id = 1
    ev_seq = 1
    for s_idx in range(1, num_setups + 1):
        sid = str(s_idx)
        pid = str(1000 + s_idx)
        fev, is_c, fprof = setup_outcomes[s_idx - 1]
        is_cens_bool = is_c.strip().lower() in ("1", "true", "yes")
        if is_cens_bool:
            cens_cnt += 1
        if is_cens_bool or ("EOT_OPEN" in fev.upper()) or ("EA_STOPPED_OPEN" in fev.upper()):
            eot_cnt += 1
        else:
            ft = fev.upper().split("->")[-1].strip()
            if "SL" in ft or "STOP" in ft:
                stop_cnt += 1
            elif "TP" in ft or "EMA" in ft:
                tp_cnt += 1
            else:
                other_cnt += 1
            total_pnl += fprof

        div_rows.append(blank_row("DS-02", {"SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym}))
        for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
            gann_rows.append(
                blank_row("DS-03", {"SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name})
            )
        rx_feat_rows.append(blank_row("DS-05a", {"RunID": rx_rid, "SetupID": sid, "PositionID": pid}))
        rx_lbl_rows.append(
            blank_row(
                "DS-05b",
                {
                    "RunID": rx_rid,
                    "SetupID": sid,
                    "PositionID": pid,
                    "FinalEvent": fev,
                    "FinalProfit": f"{fprof:.2f}",
                    "IsCensored": is_c,
                },
            )
        )
        rx_evt_rows.append(
            blank_row(
                "DS-05c",
                {"RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP1_FILL", "Step": "1", "Source": "TEST"},
            )
        )
        ev_seq += 1
        max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
        for st in range(1, max_st + 1):
            po_rows.append(blank_row("DS-06", {"RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st)}))
            sp_rows.append(blank_row("DS-07", {"RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st)}))
            step_counts[st] += 1
            if st == 1:
                s1c_rows.append(blank_row("DS-06b", {"RecordID": str(rec_id), "SetupID": sid}))
            rec_id += 1

    total_positions = sum(step_counts.values())
    s1cs_rows = [blank_row("DS-06c", {"TF": "M1", "Feature": f"F{i}"}) for i in range(42)]
    pois_rows = [blank_row("DS-06d", {"Group": "ALL", "Side": "BUY", "TF": "M1", "Indicator": "RSI"}) for _ in range(6)]
    prof_rows = [blank_row("DS-06f", {"Profile": p}) for p in ("A", "B", "C", "D")]
    perf_rows = make_canonical_perf_rows(sym=sym, tf=tf)

    filenames = {
        "DS-02": f"{stem}_DivergenceCandidates.csv",
        "DS-03": f"{stem}_GannSignal.csv",
        "DS-04": f"MarketEdge_MARKET_EDGE_MFE_ATR_12_V1_{sym}.csv",
        "DS-05a": f"{rx_stem}_Features.csv",
        "DS-05b": f"{rx_stem}_Labels.csv",
        "DS-05c": f"{rx_stem}_SetupLifecycleEvents.csv",
        "DS-05d": f"{rx_stem}_Manifest.json",
        "DS-05e": f"{rx_stem}_DatasetQualityReport.html",
        "DS-06": f"PositionOpenDataset_{sym}.csv",
        "DS-07": f"StepPlacementResearch_{sym}.csv",
        "DS-06b": f"Step1_OutcomeComparison_{sym}.csv",
        "DS-06c": f"Step1_OutcomeComparison_Summary_{sym}.csv",
        "DS-06d": f"PositionOpenIndicatorStats_{sym}.csv",
        "DS-06e": f"PositionOpenSummary_{sym}.txt",
        "DS-06f": f"ProfileStats_{sym}_D_FULL.csv",
        "DS-08": "CF_events_m0.csv",
        "DS-09": "PERF_AUDIT_1000_2000.csv",
    }

    row_map = {
        "DS-02": div_rows,
        "DS-03": gann_rows,
        "DS-04": [],
        "DS-05a": rx_feat_rows,
        "DS-05b": rx_lbl_rows,
        "DS-05c": rx_evt_rows,
        "DS-06": po_rows,
        "DS-07": sp_rows,
        "DS-06b": s1c_rows,
        "DS-06c": s1cs_rows,
        "DS-06d": pois_rows,
        "DS-06f": prof_rows,
        "DS-08": [],
        "DS-09": perf_rows,
    }

    expected_map = {
        "DS-02": len(div_rows) > 0,
        "DS-03": len(gann_rows) > 0,
        "DS-04": True,
        "DS-05a": True,
        "DS-05b": True,
        "DS-05c": True,
        "DS-05d": True,
        "DS-05e": True,
        "DS-06": total_positions > 0,
        "DS-07": total_positions > 0,
        "DS-06b": True,
        "DS-06c": True,
        "DS-06d": total_positions > 0,
        "DS-06e": total_positions > 0,
        "DS-06f": True,
        "DS-08": False,
        "DS-09": True,
    }

    file_entries: List[Dict[str, Any]] = []
    perf_size = 0
    for ds_id, cat in DATASET_CATALOG.items():
        fn = filenames[ds_id]
        fpath = run_dir / fn
        is_exp = expected_map[ds_id]
        sz = 0
        rc = 0
        if is_exp:
            if cat["kind"] == "csv":
                rows = row_map[ds_id]
                sz = write_csv_dataset(fpath, ds_id, rows)
                rc = len(rows)
            elif ds_id == "DS-05d":
                rx_mf = {
                    "schema_version": "RX_V1",
                    "layer_version": "1.0",
                    "run_id": rx_rid,
                    "symbol": sym,
                    "mtf_layout": "M1|M5|M15|M30|H1|H4",
                    "rows": len(rx_feat_rows),
                    "events": len(rx_evt_rows),
                    "feature_columns": list(CSV_COLUMN_SCHEMAS["DS-05a"]),
                    "label_columns": list(CSV_COLUMN_SCHEMAS["DS-05b"]),
                }
                b = (json.dumps(rx_mf, indent=2) + "\n").encode("utf-8")
                fpath.write_bytes(b)
                sz = len(b)
            elif ds_id == "DS-05e":
                b = f"<html><body><h1>RX Dataset Quality</h1><p>RunID: {rx_rid}</p></body></html>".encode("utf-8")
                fpath.write_bytes(b)
                sz = len(b)
            elif ds_id == "DS-06e":
                b = f"PositionOpenSummary {sym} total={total_positions}\n".encode("utf-8")
                fpath.write_bytes(b)
                sz = len(b)
        if ds_id == "DS-09":
            perf_size = sz

        is_csv = (cat["kind"] == "csv")
        file_entries.append(
            {
                "dataset_id": ds_id,
                "name": cat["name"],
                "filename": fn,
                "relative_path": f"FAM_Runs\\{run_id}\\{fn}",
                "storage_scope": "AGENT_SANDBOX_AND_FILE_COMMON" if ds_id in ("DS-08", "DS-09") else "FILE_COMMON",
                "expected": is_exp,
                "exists": is_exp,
                "open_failed": False,
                "header_written": (is_exp if is_csv else None),
                "rows_attempted": rc,
                "rows_written": rc,
                "rows_failed": 0,
                "data_rows": rc,
                "file_size_bytes": sz,
                "csv_dialect": {
                    "delimiter": cat["delimiter"],
                    "bom": cat["bom"],
                    "excel_sep_header": cat["excel_sep"],
                    "line_terminator": "crlf",
                    "expected_columns": cat["cols"],
                },
                "write_errors": 0,
                "flushed_and_closed": True,
                "copy_verified": True,
            }
        )

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "contract_phase": "2.1.2",
        "status": "COMPLETE",
        "storage_status": "COMPLETE",
        "run_completion_status": "UNKNOWN_END_OF_RANGE_ZERO_TRADES" if zero_trades else "UNKNOWN",
        "run_completion_note": "In MT5 Strategy Tester, REASON_REMOVE (1) fires on both natural end and manual Stop; storage_status is independent.",
        "init_succeeded": True,
        "init_fail_reason": "",
        "run_id": run_id,
        "run_folder_common": f"FAM_Runs\\{run_id}",
        "claim_lock_file": ".fam_run_claim.lock",
        "ea_version": "9.243",
        "build_commit": "7adff724d5d3a3fca39da28beaf4cd96a6a43180",
        "source_sha256": "UNKNOWN",
        "ex5_sha256": "UNKNOWN",
        "compile_date": "2026.12.15",
        "compile_time": "10:00:00",
        "terminal_build": 4600,
        "mql_debug": False,
        "symbol": sym,
        "timeframe": tf,
        "digits": 2,
        "point": 0.01,
        "tester_mode": "TESTER_NONVISUAL",
        "is_tester": True,
        "is_visual": False,
        "is_optimization": False,
        "initial_deposit": 10000.0,
        "account_currency": "USD",
        "first_processed_bar": "2025.01.02 00:00:00",
        "last_processed_bar": "2025.01.31 23:59:00",
        "bars_processed": 30000,
        "deinit_reached": True,
        "deinit_reason": deinit_reason,
        "incomplete_reasons": [],
        "trade_summary": {
            "total_setups": num_setups,
            "total_positions": total_positions,
            "step_trade_counts": {f"step{k}": v for k, v in step_counts.items()},
            "tp_count": tp_cnt,
            "stop_count": stop_cnt,
            "eot_count": eot_cnt,
            "other_closed_count": other_cnt,
            "censored_count": cens_cnt,
            "total_realized_pnl": round(total_pnl, 6),
        },
        "perf_audit": {
            "status": "EXECUTED_AND_COPIED",
            "executed": True,
            "local_filename": filenames["DS-09"],
            "common_relative_path": f"FAM_Runs\\{run_id}\\{filenames['DS-09']}",
            "rows_attempted": len(perf_rows),
            "rows_written": len(perf_rows),
            "rows_failed": 0,
            "data_rows": len(perf_rows),
            "src_bytes": perf_size,
            "dst_bytes": perf_size,
            "copy_verified": True,
            "csv_write_errors": 0,
            "copy_error": "",
        },
        "screenshots": {
            "tester_screenshots_enabled": screenshots_enabled,
            "stop_png_saved": 0,
            "win_png_saved": 0,
            "png_write_errors": 0,
        },
        "write_errors_total": 0,
        "copy_errors_total": 0,
        "inputs": inputs,
        "files": file_entries,
    }
    mf_path = run_dir / f"FAM_RunManifest_{run_id}.json"
    mf_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return mf_path, manifest


def save_manifest(mf_path: Path, mf: Dict[str, Any]) -> None:
    mf_path.write_text(json.dumps(mf, indent=2) + "\n", encoding="utf-8")


def find_entry(mf: Dict[str, Any], ds_id: str) -> Dict[str, Any]:
    for e in mf["files"]:
        if e["dataset_id"] == ds_id:
            return e
    raise KeyError(ds_id)


class TestFAMDatasetContractPhase212(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="fam_test212_")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_fails_with(self, run_dir: Path, expected_code: str) -> None:
        res = verify_phase_2_1_run(run_dir)
        self.assertFalse(res.passed, f"Expected FAIL [{expected_code}], but verifier PASSED!")
        self.assertTrue(
            any(f"[{expected_code}]" in e for e in res.errors),
            f"Expected error code [{expected_code}], got errors: {res.errors}",
        )

    # 01. Valid complete run -> PASS
    def test_01_valid_complete_run(self) -> None:
        rd = self.root / "t01"
        build_valid_run(rd)
        res = verify_phase_2_1_run(rd)
        self.assertTrue(res.passed, f"Valid complete run failed: {res.errors}")

    # 02. Empty files list -> FAIL
    def test_02_empty_files_list(self) -> None:
        rd = self.root / "t02"
        mf_path, mf = build_valid_run(rd)
        mf["files"] = []
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "EMPTY_FILES_LIST")

    # 03. Missing mandatory entry in Manifest -> FAIL
    def test_03_missing_mandatory_entry(self) -> None:
        rd = self.root / "t03"
        mf_path, mf = build_valid_run(rd)
        mf["files"] = [e for e in mf["files"] if e["dataset_id"] != "DS-05a"]
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "MISSING_CATALOG_DATASET_ENTRIES")

    # 04. Missing physical file -> FAIL
    def test_04_missing_physical_file(self) -> None:
        rd = self.root / "t04"
        _, mf = build_valid_run(rd)
        (rd / find_entry(mf, "DS-05b")["filename"]).unlink()
        self._assert_fails_with(rd, "MISSING_PHYSICAL_FILE")

    # 05. Duplicate DatasetID -> FAIL
    def test_05_duplicate_dataset_id(self) -> None:
        rd = self.root / "t05"
        mf_path, mf = build_valid_run(rd)
        dup = dict(find_entry(mf, "DS-05a"))
        mf["files"].append(dup)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "DUPLICATE_DATASET_ID")

    # 06. Wrong RunID in Divergence -> FAIL
    def test_06_wrong_runid_in_divergence(self) -> None:
        rd = self.root / "t06"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-02")
        p = rd / ent["filename"]
        b = p.read_text(encoding="utf-8").replace(mf["run_id"], "OTHER_RUN_999999").encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "RUNID_MISMATCH")

    # 07. Wrong RunID in Gann -> FAIL
    def test_07_wrong_runid_in_gann(self) -> None:
        rd = self.root / "t07"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-03")
        p = rd / ent["filename"]
        b = p.read_text(encoding="utf-8").replace(mf["run_id"], "OTHER_RUN_888888").encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "RUNID_MISMATCH")

    # 08. Wrong RunID in RX -> FAIL
    def test_08_wrong_runid_in_rx(self) -> None:
        rd = self.root / "t08"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-05a")
        p = rd / ent["filename"]
        txt = p.read_text(encoding="utf-8-sig").replace(f"RX_{mf['run_id']}", mf["run_id"])
        b = b"\xef\xbb\xbf" + txt.encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "RUNID_MISMATCH")

    # 09. Truncated CSV -> FAIL
    def test_09_truncated_csv(self) -> None:
        rd = self.root / "t09"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-06")
        p = rd / ent["filename"]
        truncated = p.read_bytes()[:-120]
        p.write_bytes(truncated)
        ent["file_size_bytes"] = len(truncated)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "TRUNCATED_OR_MALFORMED_CSV")

    # 10. Wrong column names -> FAIL
    def test_10_wrong_column_names(self) -> None:
        rd = self.root / "t10"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-02")
        p = rd / ent["filename"]
        bad_hdr = list(CSV_COLUMN_SCHEMAS["DS-02"])
        bad_hdr[10] = "WrongColumnName"
        rows = [blank_row("DS-02", {"SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": mf["run_id"], "Symbol": "XAUUSD"}) for _ in range(ent["rows_written"])]
        ent["file_size_bytes"] = write_csv_dataset(p, "DS-02", rows, header_override=bad_hdr)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "HEADER_COLUMN_NAME_MISMATCH")

    # 11. Wrong column order -> FAIL
    def test_11_wrong_column_order(self) -> None:
        rd = self.root / "t11"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-03")
        p = rd / ent["filename"]
        swapped = list(CSV_COLUMN_SCHEMAS["DS-03"])
        swapped[18], swapped[19] = swapped[19], swapped[18]
        rows = [blank_row("DS-03", {"SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": mf["run_id"], "Symbol": "XAUUSD"}) for _ in range(ent["rows_written"])]
        ent["file_size_bytes"] = write_csv_dataset(p, "DS-03", rows, header_override=swapped)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "HEADER_COLUMN_ORDER_MISMATCH")

    # 12. Wrong row count -> FAIL
    def test_12_wrong_row_count(self) -> None:
        rd = self.root / "t12"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-02")
        ent["rows_attempted"] += 1
        ent["rows_written"] += 1
        ent["data_rows"] += 1
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "ROW_COUNT_MISMATCH")

    # 13. Missing physical Profiler file -> FAIL
    def test_13_missing_physical_profiler_file(self) -> None:
        rd = self.root / "t13"
        _, mf = build_valid_run(rd)
        (rd / find_entry(mf, "DS-09")["filename"]).unlink()
        self._assert_fails_with(rd, "MISSING_PHYSICAL_FILE")

    # 14. Manifest status INCOMPLETE -> FAIL
    def test_14_manifest_status_incomplete(self) -> None:
        rd = self.root / "t14"
        mf_path, mf = build_valid_run(rd)
        mf["status"] = "INCOMPLETE"
        mf["storage_status"] = "INCOMPLETE"
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "MANIFEST_STATUS_NOT_COMPLETE")

    # 15. Nonzero write errors -> FAIL
    def test_15_nonzero_write_errors(self) -> None:
        rd = self.root / "t15"
        mf_path, mf = build_valid_run(rd)
        mf["write_errors_total"] = 1
        find_entry(mf, "DS-06")["write_errors"] = 1
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "NONZERO_WRITE_ERRORS")

    # 16. Nonzero copy errors -> FAIL
    def test_16_nonzero_copy_errors(self) -> None:
        rd = self.root / "t16"
        mf_path, mf = build_valid_run(rd)
        mf["copy_errors_total"] = 1
        find_entry(mf, "DS-09")["copy_verified"] = False
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "NONZERO_COPY_ERRORS")

    # 17. Duplicate SetupID -> FAIL
    def test_17_duplicate_setup_id(self) -> None:
        rd = self.root / "t17"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-05a")
        rx_rid = f"RX_{mf['run_id']}"
        rows = [
            blank_row("DS-05a", {"RunID": rx_rid, "SetupID": "1", "PositionID": "1001"}),
            blank_row("DS-05a", {"RunID": rx_rid, "SetupID": "1", "PositionID": "1002"}),
            blank_row("DS-05a", {"RunID": rx_rid, "SetupID": "3", "PositionID": "1003"}),
            blank_row("DS-05a", {"RunID": rx_rid, "SetupID": "4", "PositionID": "1004"}),
        ]
        ent["file_size_bytes"] = write_csv_dataset(rd / ent["filename"], "DS-05a", rows)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "DUPLICATE_PRIMARY_KEY")

    # 18. Orphan SetupID -> FAIL
    def test_18_orphan_setup_id(self) -> None:
        rd = self.root / "t18"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-06")
        p = rd / ent["filename"]
        lines = p.read_text(encoding="utf-8-sig").splitlines()
        parts = lines[-1].split(",")
        parts[1] = "99999"
        lines[-1] = ",".join(parts)
        b = b"\xef\xbb\xbf" + ("\r\n".join(lines) + "\r\n").encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "ORPHAN_SETUP_ID_POSITION_OPEN")

    # 19. Wrong step counts -> FAIL
    def test_19_wrong_step_counts(self) -> None:
        rd = self.root / "t19"
        mf_path, mf = build_valid_run(rd)
        sc = mf["trade_summary"]["step_trade_counts"]
        sc["step1"] -= 1
        sc["step2"] += 1
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "STEP_COUNT_MISMATCH")

    # 20. Missing required Input -> FAIL
    def test_20_missing_required_input(self) -> None:
        rd = self.root / "t20"
        mf_path, mf = build_valid_run(rd)
        del mf["inputs"]["inp_magic_number"]
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "MISSING_REQUIRED_INPUTS")

    # 21. Mandatory dataset marked expected=false -> FAIL
    def test_21_mandatory_dataset_expected_false(self) -> None:
        rd = self.root / "t21"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-09")
        (rd / ent["filename"]).unlink()
        ent["expected"] = False
        ent["exists"] = False
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "MANDATORY_DATASET_MARKED_NOT_EXPECTED")

    # 22. Corrupted JSON -> FAIL
    def test_22_corrupted_json(self) -> None:
        rd = self.root / "t22"
        mf_path, _ = build_valid_run(rd)
        raw = mf_path.read_text(encoding="utf-8")
        mf_path.write_text(raw[: len(raw) // 2], encoding="utf-8")
        self._assert_fails_with(rd, "CORRUPTED_MANIFEST_JSON")

    # 23. Mismatched file sizes -> FAIL
    def test_23_mismatched_file_sizes(self) -> None:
        rd = self.root / "t23"
        mf_path, mf = build_valid_run(rd)
        find_entry(mf, "DS-05a")["file_size_bytes"] += 77
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "FILE_SIZE_MISMATCH")

    # 24. Legitimate zero-trade run -> PASS
    def test_24_legitimate_zero_trade_run(self) -> None:
        rd = self.root / "t24"
        build_valid_run(rd, zero_trades=True)
        res = verify_phase_2_1_run(rd)
        self.assertTrue(res.passed, f"Legitimate zero-trade run should PASS, got: {res.errors}")
        self.assertEqual(res.summary["run_completion_status"], "UNKNOWN_END_OF_RANGE_ZERO_TRADES")
        self.assertEqual(res.summary["joins"]["rx_features_setups"], 0)

    # 25. Legacy test1 compatibility -> PASS
    def test_25_legacy_test1_compatibility(self) -> None:
        legacy_dir = self.root / "legacy_test1"
        legacy_dir.mkdir()
        tree = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "origin/main", "test1"],
            cwd=REPO_ROOT,
            text=True,
        ).splitlines()
        self.assertGreaterEqual(len(tree), 15, "origin/main:test1 must contain 15 artifacts")
        for rel in tree:
            blob = subprocess.check_output(["git", "show", f"origin/main:{rel}"], cwd=REPO_ROOT)
            (legacy_dir / Path(rel).name).write_bytes(blob)
        res = verify_legacy_run(legacy_dir)
        self.assertTrue(res.passed, f"Legacy test1 failed: {res.errors}")
        self.assertEqual(res.summary["joins"]["rx_features_setups"], 92)
        self.assertEqual(res.summary["joins"]["position_open_rows"], 175)
        self.assertEqual(
            res.summary["joins"]["step_counts"],
            {"step1": 92, "step2": 53, "step3": 20, "step4": 7, "step5": 3},
        )

    # 26. Extra unlisted file -> FAIL
    def test_26_extra_unlisted_file_rejected(self) -> None:
        rd = self.root / "t26"
        build_valid_run(rd)
        (rd / "stray_foreign_run.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        self._assert_fails_with(rd, "UNLISTED_EXTRA_FILE")

    # 27. flushed_and_closed != true -> FAIL
    def test_27_not_flushed_and_closed_rejected(self) -> None:
        rd = self.root / "t27"
        mf_path, mf = build_valid_run(rd)
        find_entry(mf, "DS-06")["flushed_and_closed"] = False
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "FILE_NOT_FLUSHED_CLOSED")

    # 28. Aborted run_completion_status disguised as COMPLETE -> FAIL
    def test_28_aborted_run_completion_status_rejected(self) -> None:
        rd = self.root / "t28"
        mf_path, mf = build_valid_run(rd)
        mf["run_completion_status"] = "MANUAL_STOP_OR_REMOVED"
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "INVALID_RUN_COMPLETION_STATUS")

    # 29. Large synthetic dataset streaming memory & throughput benchmark
    def test_29_streaming_scalability_memory_benchmark(self) -> None:
        rd = self.root / "t29_bench"
        t_gen0 = time.perf_counter()
        build_valid_run(rd, num_setups=12000)
        t_gen = time.perf_counter() - t_gen0
        total_disk_bytes = sum(p.stat().st_size for p in rd.iterdir() if p.is_file())

        tracemalloc.start()
        t0 = time.perf_counter()
        res = verify_phase_2_1_run(rd)
        elapsed = time.perf_counter() - t0
        _, peak_py_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        peak_py_mb = peak_py_bytes / (1024 * 1024)
        total_disk_mb = total_disk_bytes / (1024 * 1024)
        total_rows = sum(res.summary["csv_datasets_streamed"].values())
        print(
            f"\n[BENCHMARK] total_rows={total_rows:,} | disk={total_disk_mb:.2f} MB | "
            f"gen={t_gen:.2f}s | verify={elapsed:.2f}s | peak_python_heap={peak_py_mb:.2f} MB"
        )
        self.assertTrue(res.passed, f"Large benchmark run failed: {res.errors}")
        self.assertGreaterEqual(total_rows, 150000)
        self.assertLess(peak_py_mb, 25.0, f"Peak Python heap too high: {peak_py_mb:.2f} MB")

    # 30. CLI subprocess exit-code contract check
    def test_30_cli_exit_codes(self) -> None:
        rd_ok = self.root / "t30_ok"
        build_valid_run(rd_ok)
        p_ok = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "verify_dataset_contract.py"), str(rd_ok), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
        self.assertTrue(json.loads(p_ok.stdout)["passed"])

        rd_bad = self.root / "t30_bad"
        mf_path, mf = build_valid_run(rd_bad)
        mf["files"] = []
        save_manifest(mf_path, mf)
        p_bad = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "verify_dataset_contract.py"), str(rd_bad), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_bad.returncode, 1, p_bad.stdout + p_bad.stderr)
        self.assertFalse(json.loads(p_bad.stdout)["passed"])

    # =========================================================================
    # PHASE 2.1.2 AUDIT-CLOSURE TESTS (31..48)
    # =========================================================================

    # 31. stop_count=999 with only 4 setups -> MUST FAIL
    def test_31_stop_count_999_with_4_setups_fails(self) -> None:
        rd = self.root / "t31"
        mf_path, mf = build_valid_run(rd, num_setups=4)
        mf["trade_summary"]["stop_count"] = 999
        save_manifest(mf_path, mf)
        res = verify_phase_2_1_run(rd)
        self.assertFalse(res.passed)
        self.assertTrue(any("[OUTCOME_COUNT_SUM_MISMATCH]" in e for e in res.errors), res.errors)
        self.assertTrue(any("[STOP_COUNT_MISMATCH]" in e for e in res.errors), res.errors)

    # 32. Missing run_completion_status -> MUST FAIL
    def test_32_missing_run_completion_status_fails(self) -> None:
        rd = self.root / "t32"
        mf_path, mf = build_valid_run(rd)
        del mf["run_completion_status"]
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "MISSING_MANIFEST_KEY")

    # 33. run_completion_status="INVALID_VALUE" or falsely "COMPLETE" -> MUST FAIL
    def test_33_invalid_run_completion_status_value_fails(self) -> None:
        for bad_val in ("INVALID_VALUE", "COMPLETE", "", None, 123):
            rd = self.root / f"t33_{str(bad_val)}"
            mf_path, mf = build_valid_run(rd)
            mf["run_completion_status"] = bad_val
            save_manifest(mf_path, mf)
            self._assert_fails_with(rd, "UNKNOWN_RUN_COMPLETION_STATUS")

    # 34. Changing all FUNCTION record_type in PERF_AUDIT to XXXXXXXX -> MUST FAIL
    def test_34_perf_audit_all_function_record_type_xxxxxxxx_fails(self) -> None:
        rd = self.root / "t34"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-09")
        p = rd / ent["filename"]
        txt = p.read_text(encoding="utf-8").replace("FUNCTION,", "XXXXXXXX,")
        b = txt.encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        mf["perf_audit"]["src_bytes"] = len(b)
        mf["perf_audit"]["dst_bytes"] = len(b)
        save_manifest(mf_path, mf)
        res = verify_phase_2_1_run(rd)
        self.assertFalse(res.passed)
        self.assertTrue(any("[PERF_AUDIT_INVALID_RECORD_TYPE]" in e for e in res.errors), res.errors)
        self.assertTrue(any("[PERF_AUDIT_FUNCTION_SET_MISMATCH]" in e for e in res.errors), res.errors)

    # 35. Wrong Profiler function name (1 of 17 renamed) -> MUST FAIL
    def test_35_perf_audit_wrong_function_name_fails(self) -> None:
        rd = self.root / "t35"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-09")
        p = rd / ent["filename"]
        txt = p.read_text(encoding="utf-8").replace("CalculateVARSI", "FakeFunctionX")
        b = txt.encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        mf["perf_audit"]["src_bytes"] = len(b)
        mf["perf_audit"]["dst_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "PERF_AUDIT_FUNCTION_SET_MISMATCH")

    # 36. Wrong Profiler OP name / missing OP row -> MUST FAIL
    def test_36_perf_audit_wrong_op_name_or_count_fails(self) -> None:
        rd = self.root / "t36"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-09")
        p = rd / ent["filename"]
        txt = p.read_text(encoding="utf-8").replace("OP,FileClose,", "OP,WrongOp,")
        b = txt.encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        mf["perf_audit"]["src_bytes"] = len(b)
        mf["perf_audit"]["dst_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "PERF_AUDIT_OP_SET_MISMATCH")

    # 37. Profiler histogram sum mismatch (sum(hist_counts) != calls) -> MUST FAIL
    def test_37_perf_audit_histogram_sum_mismatch_fails(self) -> None:
        rd = self.root / "t37"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-09")
        p = rd / ent["filename"]
        rows = make_canonical_perf_rows()
        # Break bin sum on OnTick row
        hist_col = CSV_COLUMN_SCHEMAS["DS-09"].index("hist_counts")
        rows[0][hist_col] = "|".join(["0"] * PERF_AUDIT_HIST_BINS)
        sz = write_csv_dataset(p, "DS-09", rows)
        ent["file_size_bytes"] = sz
        mf["perf_audit"]["src_bytes"] = sz
        mf["perf_audit"]["dst_bytes"] = sz
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "PERF_AUDIT_INVALID_METRICS")

    # 38. Swapped TP vs STOP counts (sum still == 4, but mismatches RX_Labels) -> MUST FAIL
    def test_38_tp_stop_swapped_vs_rx_labels_fails(self) -> None:
        rd = self.root / "t38"
        mf_path, mf = build_valid_run(
            rd,
            setup_outcomes=[
                ("TP1", "0", 120.50),
                ("EMA", "0", 80.25),
                ("SL$", "0", -250.00),
                ("STOP", "0", -190.75),
            ],
        )
        # Swap tp_count (2) -> 3 and stop_count (2) -> 1 so sum stays 4!
        mf["trade_summary"]["tp_count"] = 3
        mf["trade_summary"]["stop_count"] = 1
        save_manifest(mf_path, mf)
        res = verify_phase_2_1_run(rd)
        self.assertFalse(res.passed)
        self.assertTrue(any("[TP_COUNT_MISMATCH]" in e for e in res.errors), res.errors)
        self.assertTrue(any("[STOP_COUNT_MISMATCH]" in e for e in res.errors), res.errors)

    # 39. EOT + censored records excluded from realized PnL + 2-decimal rounding tolerance respected
    def test_39_eot_censored_and_pnl_precision_reconciliation(self) -> None:
        rd = self.root / "t39"
        # 2 TP + 1 SL$ + 1 censored EOT_OPEN (whose unrealized profit 999.99 MUST be excluded from realized PnL!)
        mf_path, mf = build_valid_run(
            rd,
            setup_outcomes=[
                ("BE->TP1", "0", 112.344),   # printed as 112.34 in CSV -> drift +0.004
                ("EMA", "0", 88.124),        # printed as 88.12 in CSV  -> drift +0.004
                ("SL$", "0", -210.504),      # printed as -210.50 in CSV -> drift -0.004
                ("EOT_OPEN", "1", 999.99),   # censored -> MUST NOT be summed into realized PnL
            ],
        )
        # Raw MQL5 double sum of non-EOT rows = 112.344 + 88.124 - 210.504 = -10.036
        # CSV 2-decimal sum = 112.34 + 88.12 - 210.50 = -10.04 (diff = 0.004 <= 0.005*3 = 0.015) -> PASS!
        res_ok = verify_phase_2_1_run(rd)
        self.assertTrue(res_ok.passed, f"Valid EOT/censored & rounding tolerance failed: {res_ok.errors}")

        # Now tamper total_realized_pnl by +1.00 (far above 0.015 rounding bound) -> MUST FAIL!
        mf["trade_summary"]["total_realized_pnl"] += 1.00
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "REALIZED_PNL_MISMATCH")

        # Also test wrong eot_count -> MUST FAIL!
        mf["trade_summary"]["total_realized_pnl"] -= 1.00
        mf["trade_summary"]["eot_count"] = 0
        mf["trade_summary"]["tp_count"] += 1
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "EOT_COUNT_MISMATCH")

    # 40. open_failed=true on file entry -> MUST FAIL
    def test_40_open_failed_true_rejected(self) -> None:
        rd = self.root / "t40"
        mf_path, mf = build_valid_run(rd)
        find_entry(mf, "DS-04")["open_failed"] = True
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "FILE_OPEN_FAILED")

    # 41. header_written=false on CSV entry -> MUST FAIL
    def test_41_header_written_false_on_csv_rejected(self) -> None:
        rd = self.root / "t41"
        mf_path, mf = build_valid_run(rd)
        find_entry(mf, "DS-02")["header_written"] = False
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "FILE_HEADER_NOT_WRITTEN")

    # 42. Missing open_failed or header_written in Phase 2.1.2 manifest -> MUST FAIL
    def test_42_missing_open_failed_or_header_written_in_212_rejected(self) -> None:
        rd1 = self.root / "t42a"
        mf_path1, mf1 = build_valid_run(rd1)
        del find_entry(mf1, "DS-05a")["open_failed"]
        save_manifest(mf_path1, mf1)
        self._assert_fails_with(rd1, "MISSING_OPEN_FAILED_FIELD")

        rd2 = self.root / "t42b"
        mf_path2, mf2 = build_valid_run(rd2)
        del find_entry(mf2, "DS-05a")["header_written"]
        save_manifest(mf_path2, mf2)
        self._assert_fails_with(rd2, "MISSING_HEADER_WRITTEN_FIELD")

    # 43. Independent storage_status=COMPLETE with Tester deinit_reason=1 & run_completion_status=UNKNOWN -> PASS
    def test_43_tester_reason_remove_1_independent_storage_complete_passes(self) -> None:
        rd = self.root / "t43"
        build_valid_run(rd, deinit_reason=1)
        res = verify_phase_2_1_run(rd)
        self.assertTrue(res.passed, f"Tester REASON_REMOVE=1 healthy storage should PASS: {res.errors}")
        self.assertEqual(res.summary["storage_status"], "COMPLETE")
        self.assertEqual(res.summary["run_completion_status"], "UNKNOWN")

    # 44. Missing storage_status -> MUST FAIL
    def test_44_missing_storage_status_fails(self) -> None:
        rd = self.root / "t44"
        mf_path, mf = build_valid_run(rd)
        del mf["storage_status"]
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "MISSING_MANIFEST_KEY")

    # 45. Leftover manifest .tmp or .prev.bak backup artifact -> MUST FAIL
    def test_45_leftover_manifest_tmp_or_bak_rejected(self) -> None:
        for suffix in (".tmp", ".prev.bak"):
            rd = self.root / f"t45_{suffix.replace('.', '_')}"
            mf_path, _ = build_valid_run(rd)
            (rd / (mf_path.name + suffix)).write_text("{}", encoding="utf-8")
            self._assert_fails_with(rd, "UNLISTED_EXTRA_FILE")

    # 46. Screenshots enabled: valid PNGs in isolated StopScreenshots/WinScreenshots -> PASS; corrupt/count/stray -> FAIL
    def test_46_screenshots_enabled_valid_and_invalid_cases(self) -> None:
        rd = self.root / "t46"
        mf_path, mf = build_valid_run(rd, screenshots_enabled=True)
        stop_dir = rd / "StopScreenshots" / "LONG"
        win_dir = rd / "WinScreenshots" / "SHORT"
        stop_dir.mkdir(parents=True)
        win_dir.mkdir(parents=True)
        (stop_dir / "STOP_SIG_XAUUSD_M1_S1.png").write_bytes(VALID_MINIMAL_PNG)
        (win_dir / "WIN_SIG_XAUUSD_M1_S2.png").write_bytes(VALID_MINIMAL_PNG)
        mf["screenshots"]["stop_png_saved"] = 1
        mf["screenshots"]["win_png_saved"] = 1
        save_manifest(mf_path, mf)
        res_ok = verify_phase_2_1_run(rd)
        self.assertTrue(res_ok.passed, f"Valid isolated screenshots failed: {res_ok.errors}")

        # Count mismatch -> FAIL
        mf["screenshots"]["stop_png_saved"] = 2
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "SCREENSHOT_COUNT_MISMATCH")
        mf["screenshots"]["stop_png_saved"] = 1
        save_manifest(mf_path, mf)

        # Corrupted PNG bytes -> FAIL
        (stop_dir / "STOP_SIG_XAUUSD_M1_S1.png").write_bytes(b"NOT_A_PNG_FILE_AT_ALL" * 5)
        self._assert_fails_with(rd, "INVALID_SCREENSHOT_PNG")
        (stop_dir / "STOP_SIG_XAUUSD_M1_S1.png").write_bytes(VALID_MINIMAL_PNG)

        # Unexpected stray subdirectory -> FAIL
        (rd / "ForeignSubdir").mkdir()
        self._assert_fails_with(rd, "UNEXPECTED_SUBDIRECTORY")

    # 47. UNKNOWN_END_OF_RANGE_ZERO_TRADES with non-zero setups -> MUST FAIL
    def test_47_zero_trades_status_with_nonzero_trades_fails(self) -> None:
        rd = self.root / "t47"
        mf_path, mf = build_valid_run(rd, num_setups=4)
        mf["run_completion_status"] = "UNKNOWN_END_OF_RANGE_ZERO_TRADES"
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "ZERO_TRADES_STATUS_MISMATCH")

    # 48. Real MT5 run audit: validator NEVER hides real size/status errors, while RX_Labels & PERF_AUDIT pass cleanly
    def test_48_real_mt5_run_audit_honest_reporting(self) -> None:
        run_rel = "FAM_Runs/20140305_000000_T325868234_U664_A42298BB9_XAUUSD_PERIOD_M1"
        tree = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "origin/main", run_rel],
            cwd=REPO_ROOT,
            text=True,
        ).splitlines()
        if not tree:
            self.skipTest("Real MT5 run not present in origin/main")
        rd = self.root / "real_mt5"
        rd.mkdir()
        for rel in tree:
            blob = subprocess.check_output(["git", "show", f"origin/main:{rel}"], cwd=REPO_ROOT)
            (rd / Path(rel).name).write_bytes(blob)

        res = verify_phase_2_1_run(rd)
        # Must NOT hide real prior Phase 2.1.1 / Git CRLF discrepancies:
        self.assertFalse(res.passed)
        self.assertTrue(any("[FILE_SIZE_MISMATCH]" in e for e in res.errors), res.errors)
        self.assertTrue(any("[INVALID_RUN_COMPLETION_STATUS]" in e for e in res.errors), res.errors)
        # Must produce ZERO false-positive outcome, PnL, join, schema, or PERF_AUDIT errors:
        forbidden_false_positives = (
            "[TP_COUNT_MISMATCH]",
            "[STOP_COUNT_MISMATCH]",
            "[EOT_COUNT_MISMATCH]",
            "[REALIZED_PNL_MISMATCH]",
            "[PERF_AUDIT_INVALID_RECORD_TYPE]",
            "[PERF_AUDIT_FUNCTION_SET_MISMATCH]",
            "[PERF_AUDIT_OP_SET_MISMATCH]",
            "[PERF_AUDIT_INVALID_METRICS]",
            "[HEADER_COLUMN_NAME_MISMATCH]",
            "[HEADER_COLUMN_ORDER_MISMATCH]",
        )
        for fp in forbidden_false_positives:
            self.assertFalse(any(fp in e for e in res.errors), f"False positive {fp} on real MT5 run: {res.errors}")
        outcomes = res.summary["joins"]["outcomes"]
        self.assertEqual(outcomes["rx_tp_count"], 68)
        self.assertEqual(outcomes["rx_stop_count"], 2)
        self.assertEqual(outcomes["rx_eot_count"], 0)
        self.assertAlmostEqual(outcomes["rx_realized_pnl_sum"], -458.8, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
