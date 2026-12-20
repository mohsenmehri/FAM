#!/usr/bin/env python3
"""
FAM Phase 2.1.1 Automated Contract Verification Test Suite
==========================================================
Covers all 25 mandatory numbered tests (01..25) plus extra storage-integrity
hardening tests (26..28) and a large-dataset streaming scalability & RAM
measurement benchmark (29).

Run:
  python3 -m unittest -v tests/test_verify_dataset_contract.py
"""

from __future__ import annotations

import json
import os
import resource
import shutil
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
    REQUIRED_INPUT_NAMES,
    SCHEMA_VERSION,
)
from verify_dataset_contract import (  # noqa: E402
    verify_legacy_run,
    verify_phase_2_1_run,
)


def make_default_inputs() -> Dict[str, Any]:
    inps: Dict[str, Any] = {}
    for name in REQUIRED_INPUT_NAMES:
        if name in (
            "inp_enable_market_edge_collector",
            "inp_export_position_open_dataset",
            "inp_div_research_export",
            "inp_gann_enable",
            "inp_gann_research_export",
            "inp_fast_backtest_mode",
        ):
            inps[name] = True
        elif name == "inp_tester_screenshot_enable":
            inps[name] = False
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


def build_valid_run(
    run_dir: Path,
    run_id: str = "20261215_101500_T1000_U5000_A1A2B3C4_XAUUSD_PERIOD_M1",
    zero_trades: bool = False,
    num_setups: int = 4,
) -> Tuple[Path, Dict[str, Any]]:
    """Create a 100% contract-compliant Phase 2.1.1 synthetic run folder."""
    run_dir.mkdir(parents=True, exist_ok=True)
    rx_rid = f"RX_{run_id}"
    sym = "XAUUSD"
    stem = f"FAM_MT5Research_TESTER_123456_{sym}_{run_id}"
    rx_stem = f"RX_{sym}_{rx_rid}"
    inputs = make_default_inputs()

    # Claim lock file
    (run_dir / ".fam_run_claim.lock").write_text("OWNER|A1A2B3C4|T1000|U5000|C1|TESTER\n", encoding="utf-8")

    # Build setup/position fixture
    if zero_trades:
        num_setups = 0

    div_rows: List[List[str]] = []
    gann_rows: List[List[str]] = []
    rx_feat_rows: List[List[str]] = []
    rx_lbl_rows: List[List[str]] = []
    rx_evt_rows: List[List[str]] = []
    po_rows: List[List[str]] = []
    sp_rows: List[List[str]] = []
    s1c_rows: List[List[str]] = []

    step_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    rec_id = 1
    ev_seq = 1
    for s_idx in range(1, num_setups + 1):
        sid = str(s_idx)
        pid = str(1000 + s_idx)
        div_rows.append(blank_row("DS-02", {"SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym}))
        for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
            gann_rows.append(
                blank_row("DS-03", {"SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name})
            )
        rx_feat_rows.append(blank_row("DS-05a", {"RunID": rx_rid, "SetupID": sid, "PositionID": pid}))
        rx_lbl_rows.append(
            blank_row("DS-05b", {"RunID": rx_rid, "SetupID": sid, "PositionID": pid, "FinalEvent": "TP", "IsCensored": "0"})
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
    perf_rows = [blank_row("DS-09", {"record_type": "FUNCTION", "name": f"FN_{i}", "symbol": sym}) for i in range(14)] + [
        blank_row("DS-09", {"record_type": "OP", "name": f"OP_{i}", "symbol": sym}) for i in range(9)
    ]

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
        "DS-09": f"FAM_PerfAudit_{sym}_PERIOD_M1_1000.csv",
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

        file_entries.append(
            {
                "dataset_id": ds_id,
                "name": cat["name"],
                "filename": fn,
                "relative_path": f"FAM_Runs\\{run_id}\\{fn}",
                "storage_scope": "AGENT_SANDBOX_AND_FILE_COMMON" if ds_id in ("DS-08", "DS-09") else "FILE_COMMON",
                "expected": is_exp,
                "exists": is_exp,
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
        "contract_phase": "2.1.1",
        "status": "COMPLETE",
        "storage_status": "COMPLETE",
        "run_completion_status": "UNKNOWN_END_OF_RANGE_ZERO_TRADES" if zero_trades else "UNKNOWN",
        "run_completion_note": "MQL5 cannot prove Strategy Tester ToDate inside EA.",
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
        "timeframe": "PERIOD_M1",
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
        "deinit_reason": 0,
        "incomplete_reasons": [],
        "trade_summary": {
            "total_setups": num_setups,
            "total_positions": total_positions,
            "step_trade_counts": {f"step{k}": v for k, v in step_counts.items()},
            "tp_count": num_setups,
            "stop_count": 0,
            "eot_count": 0,
            "other_closed_count": 0,
            "censored_count": 0,
            "total_realized_pnl": 100.0 * num_setups,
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
            "tester_screenshots_enabled": False,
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


class TestFAMDatasetContract25Plus(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="fam_test25_")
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

    # 06. Wrong RunID in Divergence (single consistent wrong RunID from another run) -> FAIL
    def test_06_wrong_runid_in_divergence(self) -> None:
        rd = self.root / "t06"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-02")
        p = rd / ent["filename"]
        txt = p.read_text(encoding="utf-8").replace(mf["run_id"], "OTHER_RUN_999999")
        b = txt.encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "RUNID_MISMATCH")

    # 07. Wrong RunID in Gann (single consistent wrong RunID from another run) -> FAIL
    def test_07_wrong_runid_in_gann(self) -> None:
        rd = self.root / "t07"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-03")
        p = rd / ent["filename"]
        txt = p.read_text(encoding="utf-8").replace(mf["run_id"], "OTHER_RUN_888888")
        b = txt.encode("utf-8")
        p.write_bytes(b)
        ent["file_size_bytes"] = len(b)
        save_manifest(mf_path, mf)
        self._assert_fails_with(rd, "RUNID_MISMATCH")

    # 08. Wrong RunID in RX (missing RX_ prefix or foreign RX RunID) -> FAIL
    def test_08_wrong_runid_in_rx(self) -> None:
        rd = self.root / "t08"
        mf_path, mf = build_valid_run(rd)
        ent = find_entry(mf, "DS-05a")
        p = rd / ent["filename"]
        # Strip RX_ prefix so every row has bare run_id instead of RX_<run_id>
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
        raw = p.read_bytes()
        truncated = raw[:-120]  # cut mid-row inside last record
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
            blank_row("DS-05a", {"RunID": rx_rid, "SetupID": "1", "PositionID": "1002"}),  # duplicate!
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
        # Replace SetupID=1 in last PositionOpen row with orphan SetupID=99999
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
        mf_path.write_text(raw[: len(raw) // 2], encoding="utf-8")  # truncated half-written JSON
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

    # 26. Extra unlisted file in run folder -> FAIL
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
        # 12,000 setups (~24,000 PositionOpen + 24,000 StepPlacement + 12,000 RX_Features + 12,000 RX_Labels
        # + 12,000 Divergence + 72,000 Gann + 12,000 RX_Events + 12,000 S1C = ~168,000 CSV rows, ~51 MB on disk)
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
        # Prove streaming + SQLite stays tightly bounded well below dataset size on disk
        self.assertLess(peak_py_mb, 25.0, f"Peak Python heap too high: {peak_py_mb:.2f} MB")

    # 30. CLI subprocess exit-code contract check (0 on PASS, 1 on FAIL)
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
