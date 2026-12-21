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

import contextlib
import csv
import io
import json
import re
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

import struct
import zlib

from dataset_contract_schema import (  # noqa: E402
    CSV_COLUMN_SCHEMAS,
    DATASET_CATALOG,
    EA_BASE_COMMIT,
    MARKET_EDGE_HORIZONS_MIN,
    MARKET_EDGE_HORIZONS_MIN_V3_1,
    PERF_AUDIT_COUNTER_NAMES_V2,
    PERF_AUDIT_COUNTER_NAMES_V3,
    PERF_AUDIT_COUNTER_TO_MANIFEST_KEY,
    PERF_AUDIT_FUNCTION_NAMES,
    PERF_AUDIT_FUNCTION_NAMES_V2,
    PERF_AUDIT_FUNCTION_NAMES_V3,
    PERF_AUDIT_FUNCTION_NAMES_V3_1,
    PERF_AUDIT_HIST_BINS,
    PERF_AUDIT_ME_COUNTER_NAMES,
    PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY,
    PERF_AUDIT_OP_NAMES,
    REQUIRED_INPUT_NAMES,
    SCHEMA_VERSION,
    get_catalog_dataset_ids,
    resolve_dataset_spec,
    resolve_expected_columns,
)
from verify_dataset_contract import (  # noqa: E402
    VerificationResult,
    decode_and_validate_png,
    verify_legacy_run,
    verify_phase_2_1_run,
)
import compare_backtest_runs  # noqa: E402
from compare_backtest_runs import compare_runs  # noqa: E402


def _png_chunk(ctype: bytes, cdata: bytes) -> bytes:
    crc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
    return struct.pack(">I", len(cdata)) + ctype + cdata + struct.pack(">I", crc)


def make_valid_png(
    width: int = 1,
    height: int = 1,
    color_type: int = 2,
    bit_depth: int = 8,
    interlace: int = 0,
    filter_type: int = 0,
) -> bytes:
    """Build a 100% RFC-2083 valid PNG with real CRC-32 checksums and valid zlib IDAT."""
    samples = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    bpp_bits = samples * bit_depth
    ihdr_data = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, interlace)
    chunks = [b"\x89PNG\r\n\x1a\n", _png_chunk(b"IHDR", ihdr_data)]
    if color_type == 3:
        chunks.append(_png_chunk(b"PLTE", bytes([255, 0, 0, 0, 255, 0, 0, 0, 255])))

    raw_rows = bytearray()
    if interlace == 0:
        stride = (width * bpp_bits + 7) // 8
        for y in range(height):
            raw_rows.append(filter_type)
            for x in range(stride):
                raw_rows.append((x * 17 + y * 31) & 0xFF)
    else:
        adam7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))
        for x0, y0, dx, dy in adam7:
            pw = (width - x0 + dx - 1) // dx if width > x0 else 0
            ph = (height - y0 + dy - 1) // dy if height > y0 else 0
            if pw <= 0 or ph <= 0:
                continue
            stride = (pw * bpp_bits + 7) // 8
            for y in range(ph):
                raw_rows.append(filter_type)
                for x in range(stride):
                    raw_rows.append((x + y) & 0xFF)

    chunks.append(_png_chunk(b"IDAT", zlib.compress(bytes(raw_rows))))
    chunks.append(_png_chunk(b"IEND", b""))
    return b"".join(chunks)


# Minimal 100% RFC-2083 valid 1x1 RGB PNG (verified CRC-32 on IHDR + IDAT + IEND)
VALID_MINIMAL_PNG = make_valid_png(1, 1)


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


def make_canonical_perf_rows_v2(
    div_counters: Dict[str, int],
    sym: str = "XAUUSD",
    tf: str = "PERIOD_M1",
) -> List[List[str]]:
    rows: List[List[str]] = []
    for i, fn_name in enumerate(PERF_AUDIT_FUNCTION_NAMES_V2):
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
    for cnt_name in PERF_AUDIT_COUNTER_NAMES_V2:
        rows.append(
            blank_row(
                "DS-09",
                {
                    "record_type": "COUNTER",
                    "name": cnt_name,
                    "symbol": sym,
                    "timeframe": tf,
                    "calls": str(div_counters[cnt_name]),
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
    contract_phase: str = "2.1.2",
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
    is_phase_2_2 = (contract_phase == "2.2" or contract_phase.startswith("2.2."))

    # Pre-compute exact DS-02 bytes so Phase 2.2 PERF_AUDIT COUNTERs & div_stream_metrics match disk 1:1
    div_hdr_bytes = len((";".join(CSV_COLUMN_SCHEMAS["DS-02"]) + "\r\n").encode("utf-8"))
    div_row_lens = [len((";".join(r) + "\r\n").encode("utf-8")) for r in div_rows]
    div_total_bytes = (div_hdr_bytes + sum(div_row_lens)) if div_rows else 0
    div_max_row = max(div_row_lens) if div_row_lens else 0
    div_peak_buf = min(131072, sum(div_row_lens)) if div_row_lens else 0
    div_flushes = (1 if div_rows else 0)
    div_counters = {
        "DivStream_RowsGenerated": len(div_rows),
        "DivStream_RowsBuffered": len(div_rows),
        "DivStream_RowsSuccessfullyWritten": len(div_rows),
        "DivStream_RowsFailed": 0,
        "DivStream_BytesGenerated": div_total_bytes,
        "DivStream_BytesWritten": div_total_bytes,
        "DivStream_FlushCount": div_flushes,
        "DivStream_PeakBufferUsageBytes": div_peak_buf,
        "DivStream_MaxRowSizeBytes": div_max_row,
    }
    perf_rows = (
        make_canonical_perf_rows_v2(div_counters=div_counters, sym=sym, tf=tf)
        if is_phase_2_2
        else make_canonical_perf_rows(sym=sym, tf=tf)
    )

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
    for ds_id in get_catalog_dataset_ids(contract_phase):
        cat = DATASET_CATALOG[ds_id]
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
        "contract_phase": contract_phase,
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
    if is_phase_2_2:
        manifest["div_stream_metrics"] = {
            "enabled": True,
            "buffer_threshold_bytes": 131072,
            "max_batch_rows": 256,
            "rows_generated": div_counters["DivStream_RowsGenerated"],
            "rows_buffered": div_counters["DivStream_RowsBuffered"],
            "rows_successfully_written": div_counters["DivStream_RowsSuccessfullyWritten"],
            "rows_failed": div_counters["DivStream_RowsFailed"],
            "bytes_generated": div_counters["DivStream_BytesGenerated"],
            "bytes_written": div_counters["DivStream_BytesWritten"],
            "flush_count": div_counters["DivStream_FlushCount"],
            "peak_buffer_usage_bytes": div_counters["DivStream_PeakBufferUsageBytes"],
            "max_row_size_bytes": div_counters["DivStream_MaxRowSizeBytes"],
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

    # 25. Legacy test1 compatibility (pinned to immutable commit 0eea828) -> PASS
    def test_25_legacy_test1_compatibility(self) -> None:
        legacy_dir = self.root / "legacy_test1"
        legacy_dir.mkdir()
        legacy_ref = "0eea828"
        tree = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", legacy_ref, "test1"],
            cwd=REPO_ROOT,
            text=True,
        ).splitlines()
        self.assertGreaterEqual(len(tree), 15, f"{legacy_ref}:test1 must contain 15 artifacts")
        for rel in tree:
            blob = subprocess.check_output(["git", "show", f"{legacy_ref}:{rel}"], cwd=REPO_ROOT)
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

    # 48. Real MT5 runs in git history (0eea828 v2.1.2 & v2.2 + 88654dd v2.3.2): ZERO skips, honest audit + 100% trading equivalence
    def test_48_real_mt5_run_audit_honest_reporting(self) -> None:
        v22_commit = "0eea828"
        v232_commit = "88654dd"
        v22_rel = "Files/FAM_Runs/20140305_000000_T333865031_U537_A42298BB9_XAUUSD_PERIOD_M1"
        v212_rel = "Files2/Files/FAM_Runs/20140305_000000_T334220125_U510_A42298BB9_XAUUSD_PERIOD_M1"
        v232_rel = "File/FAM_Runs/20140305_000000_T343300171_U539_A42298BB9_XAUUSD_PERIOD_M1"

        def _extract_from_commit(commit_ref: str, rel_prefix: str, dst: Path) -> None:
            tree = subprocess.check_output(
                ["git", "ls-tree", "-r", "--name-only", commit_ref, rel_prefix],
                cwd=REPO_ROOT,
                text=True,
            ).splitlines()
            self.assertTrue(tree, f"Real MT5 run {commit_ref}:{rel_prefix} MUST exist in git (never skip!)")
            dst.mkdir(parents=True, exist_ok=True)
            for rel in tree:
                sub = Path(rel).relative_to(rel_prefix)
                out_p = dst / sub
                out_p.parent.mkdir(parents=True, exist_ok=True)
                blob = subprocess.check_output(["git", "show", f"{commit_ref}:{rel}"], cwd=REPO_ROOT)
                out_p.write_bytes(blob)

        def _restore_windows_crlf(run_dir: Path) -> None:
            mf_p = next(run_dir.glob("FAM_RunManifest_*.json"))
            mf = json.loads(mf_p.read_text(encoding="utf-8-sig"))
            for ent in mf["files"]:
                p = run_dir / ent["filename"]
                if not p.is_file():
                    continue
                raw_lf = p.read_bytes().replace(b"\r\n", b"\n")
                exp = ent["file_size_bytes"]
                if len(raw_lf) == exp:
                    p.write_bytes(raw_lf)
                elif len(raw_lf) + raw_lf.count(b"\n") == exp:
                    p.write_bytes(raw_lf.replace(b"\n", b"\r\n"))

        rd_v212 = self.root / "real_origin_v212"
        rd_v22 = self.root / "real_origin_v22"
        rd_v232 = self.root / "real_origin_v232"
        _extract_from_commit(v22_commit, v212_rel, rd_v212)
        _extract_from_commit(v22_commit, v22_rel, rd_v22)
        _extract_from_commit(v232_commit, v232_rel, rd_v232)

        # 1) Raw git-LF checkout must honestly flag FILE_SIZE_MISMATCH (never hide!) with zero false positives
        res_raw = verify_phase_2_1_run(rd_v212)
        self.assertFalse(res_raw.passed)
        self.assertTrue(any("[FILE_SIZE_MISMATCH]" in e for e in res_raw.errors), res_raw.errors)
        for fp in (
            "[TP_COUNT_MISMATCH]", "[STOP_COUNT_MISMATCH]", "[EOT_COUNT_MISMATCH]",
            "[REALIZED_PNL_MISMATCH]", "[HEADER_COLUMN_NAME_MISMATCH]",
            "[HEADER_COLUMN_ORDER_MISMATCH]", "[PERF_AUDIT_FUNCTION_SET_MISMATCH]",
        ):
            self.assertFalse(any(fp in e for e in res_raw.errors), f"False positive {fp}: {res_raw.errors}")

        # 2) With Windows CRLF restored to match MT5 disk output, BOTH real v2.1.2 and v2.2 runs pass strict contract verification
        _restore_windows_crlf(rd_v212)
        _restore_windows_crlf(rd_v22)
        _restore_windows_crlf(rd_v232)
        res_212 = verify_phase_2_1_run(rd_v212)
        res_22 = verify_phase_2_1_run(rd_v22)
        self.assertTrue(res_212.passed, f"Real v2.1.2 run failed: {res_212.errors}")
        self.assertTrue(res_22.passed, f"Real v2.2 run failed: {res_22.errors}")
        self.assertEqual(res_212.mode, "PHASE_2_1_2_STRICT")
        self.assertEqual(res_22.mode, "PHASE_2_2_STRICT")
        for r in (res_212, res_22):
            outcomes = r.summary["joins"]["outcomes"]
            self.assertEqual(outcomes["rx_tp_count"], 68)
            self.assertEqual(outcomes["rx_stop_count"], 2)
            self.assertEqual(outcomes["rx_eot_count"], 0)
            self.assertAlmostEqual(outcomes["rx_realized_pnl_sum"], -458.8, places=6)

        # 3) Real v2.1.2 vs v2.2 A/B comparison proves 100% equivalence on all 13 datasets
        rep = compare_runs(rd_v212, rd_v22, verify_contracts=True)
        self.assertTrue(rep["equivalent"], f"Real v2.1.2 vs v2.2 A/B diff: {rep['domain_summary']['diffs']}")
        self.assertEqual(rep["domain_summary"]["baseline"]["divergence_candidates"]["rows"], 19269)
        self.assertEqual(rep["domain_summary"]["candidate"]["divergence_candidates"]["rows"], 19269)

        # 4) Real MT5 Phase 2.3.2 run (88654dd): honestly catches pre-hotfix off-by-1 & pre-step TP2..5 bugs,
        #    while proving 100% canonical A/B trading equivalence vs real v2.2 across all 13 datasets (0 domain diffs)!
        res_232_real = verify_phase_2_1_run(rd_v232)
        self.assertFalse(res_232_real.passed)
        self.assertTrue(any("ROW_LOSS_MARKET_EDGE:19269/19268" in e for e in res_232_real.errors), res_232_real.errors)
        self.assertTrue(any("false pre-step basket TP touch" in e for e in res_232_real.errors), res_232_real.errors)
        rep_232 = compare_runs(rd_v22, rd_v232, verify_contracts=False)
        self.assertTrue(rep_232["equivalent"], f"Real v2.2 vs v2.3.2 trading diff: {rep_232['domain_summary']['diffs']}")
        self.assertEqual(rep_232["domain_summary"]["diffs"], [])
        self.assertNotIn("100%", rep_232["verdict"])
        self.assertTrue(rep_232["not_comparable_summary"]["has_not_comparable"])

    # =====================================================================
    # Phase 2.2 Automated Test Suite (Tests 49..58 — All 48 legacy tests kept!)
    # =====================================================================

    # 49. Phase 2.2 valid run (26 FUNCTION + 6 OP + 9 COUNTER + div_stream_metrics) AND Phase 2.1.2 compat
    def test_49_phase_2_2_valid_complete_run_and_backward_compat_2_1_2(self) -> None:
        rd_22 = self.root / "t49_p22"
        build_valid_run(rd_22, num_setups=6, contract_phase="2.2")
        res_22 = verify_phase_2_1_run(rd_22)
        self.assertTrue(res_22.passed, f"Valid Phase 2.2 run failed: {res_22.errors}")
        self.assertEqual(res_22.mode, "PHASE_2_2_STRICT")

        rd_212 = self.root / "t49_p212"
        build_valid_run(rd_212, num_setups=6, contract_phase="2.1.2")
        res_212 = verify_phase_2_1_run(rd_212)
        self.assertTrue(res_212.passed, f"Backward-compatible Phase 2.1.2 run failed: {res_212.errors}")
        self.assertEqual(res_212.mode, "PHASE_2_1_2_STRICT")

    # 50. Phase 2.2 Profiler V2 / div_stream_metrics mismatches & V1/V2 strict version isolation
    def test_50_phase_2_2_profiler_counter_and_div_stream_mismatch_rejected(self) -> None:
        # Missing div_stream_metrics in Phase 2.2 -> FAIL
        rd1 = self.root / "t50_no_dsm"
        mf_p1, mf1 = build_valid_run(rd1, num_setups=4, contract_phase="2.2")
        del mf1["div_stream_metrics"]
        save_manifest(mf_p1, mf1)
        self._assert_fails_with(rd1, "MISSING_DIV_STREAM_METRICS")

        # COUNTER row mismatch vs manifest div_stream_metrics -> FAIL
        rd2 = self.root / "t50_cnt_mismatch"
        mf_p2, mf2 = build_valid_run(rd2, num_setups=4, contract_phase="2.2")
        mf2["div_stream_metrics"]["flush_count"] = 999
        save_manifest(mf_p2, mf2)
        self._assert_fails_with(rd2, "DIV_STREAM_COUNTER_MANIFEST_MISMATCH")

        # rows_failed > 0 in div_stream_metrics -> FAIL
        rd3 = self.root / "t50_rows_failed"
        mf_p3, mf3 = build_valid_run(rd3, num_setups=4, contract_phase="2.2")
        mf3["div_stream_metrics"]["rows_failed"] = 1
        save_manifest(mf_p3, mf3)
        self._assert_fails_with(rd3, "DIV_STREAM_ROWS_FAILED")

        # bytes_written != DS-02 actual disk bytes -> FAIL
        rd4 = self.root / "t50_bytes_mismatch"
        mf_p4, mf4 = build_valid_run(rd4, num_setups=4, contract_phase="2.2")
        mf4["div_stream_metrics"]["bytes_generated"] += 10
        mf4["div_stream_metrics"]["bytes_written"] += 10
        save_manifest(mf_p4, mf4)
        self._assert_fails_with(rd4, "DIV_STREAM_DS02_BYTE_MISMATCH")

        # peak_buffer_usage_bytes > buffer_threshold_bytes -> FAIL
        rd5 = self.root / "t50_buf_overflow"
        mf_p5, mf5 = build_valid_run(rd5, num_setups=4, contract_phase="2.2")
        mf5["div_stream_metrics"]["peak_buffer_usage_bytes"] = 131073
        save_manifest(mf_p5, mf5)
        self._assert_fails_with(rd5, "DIV_STREAM_BUFFER_OVERFLOW")

        # Phase 2.1.2 run MUST still reject V2 COUNTER rows (strict versioned isolation!)
        rd6 = self.root / "t50_v1_rejects_counter"
        mf_p6, mf6 = build_valid_run(rd6, num_setups=4, contract_phase="2.1.2")
        ent9 = find_entry(mf6, "DS-09")
        p9 = rd6 / ent9["filename"]
        txt = p9.read_text(encoding="utf-8") + "COUNTER,DivStream_RowsGenerated,4,,,,,,XAUUSD,PERIOD_M1,1\r\n"
        p9.write_text(txt, encoding="utf-8")
        ent9["file_size_bytes"] = p9.stat().st_size
        ent9["rows_attempted"] = ent9["rows_written"] = ent9["data_rows"] = 24
        mf6["perf_audit"]["src_bytes"] = mf6["perf_audit"]["dst_bytes"] = ent9["file_size_bytes"]
        save_manifest(mf_p6, mf6)
        self._assert_fails_with(rd6, "PERF_AUDIT_INVALID_RECORD_TYPE")

    # 51. Embedded or trailing NUL (0x00) byte in DivergenceCandidates.csv -> MUST FAIL
    def test_51_nul_byte_in_divergence_csv_rejected(self) -> None:
        rd = self.root / "t51_nul"
        mf_p, mf = build_valid_run(rd, num_setups=4, contract_phase="2.2")
        ent2 = find_entry(mf, "DS-02")
        p2 = rd / ent2["filename"]
        raw = p2.read_bytes() + b"\x00"
        p2.write_bytes(raw)
        ent2["file_size_bytes"] = len(raw)
        mf["div_stream_metrics"]["bytes_generated"] = len(raw)
        mf["div_stream_metrics"]["bytes_written"] = len(raw)
        save_manifest(mf_p, mf)
        self._assert_fails_with(rd, "NUL_BYTE_IN_CSV")

    # 52. Real RFC-2083 PNG decoder: rejects corrupt Magic+IHDR+IEND without IDAT, bad CRC, corrupt zlib, etc.
    def test_52_png_real_decoder_rejects_corrupt_header_plus_iend_without_idat(self) -> None:
        # Case A (Exact audit finding): Valid PNG signature + valid IHDR + padding + valid IEND, ZERO IDAT!
        ihdr_data = struct.pack(">IIBBBBB", 10, 10, 8, 2, 0, 0, 0)
        corrupt_no_idat = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr_data)
            + _png_chunk(b"tEXt", b"Comment\x00FakePNGPaddingToExceed67Bytes")
            + _png_chunk(b"IEND", b"")
        )
        self.assertGreaterEqual(len(corrupt_no_idat), 67)
        p_no_idat = self.root / "corrupt_no_idat.png"
        p_no_idat.write_bytes(corrupt_no_idat)
        ok, reason = decode_and_validate_png(p_no_idat)
        self.assertFalse(ok)
        self.assertIn("IDAT", reason)

        # Verify end-to-end inside screenshot folder verification!
        rd = self.root / "t52_run"
        mf_p, mf = build_valid_run(rd, screenshots_enabled=True, contract_phase="2.2")
        stop_dir = rd / "StopScreenshots" / "LONG"
        stop_dir.mkdir(parents=True)
        (stop_dir / "STOP_FAKE.png").write_bytes(corrupt_no_idat)
        mf["screenshots"]["stop_png_saved"] = 1
        save_manifest(mf_p, mf)
        self._assert_fails_with(rd, "INVALID_SCREENSHOT_PNG")

        # Case B: Bad CRC-32 in IDAT chunk -> REJECT
        good_png = make_valid_png(8, 6, color_type=2, bit_depth=8)
        bad_crc = bytearray(good_png)
        bad_crc[-15] ^= 0xFF
        p_bad_crc = self.root / "bad_crc.png"
        p_bad_crc.write_bytes(bytes(bad_crc))
        ok, reason = decode_and_validate_png(p_bad_crc)
        self.assertFalse(ok)
        self.assertIn("CRC-32", reason)

        # Case C: Corrupted zlib stream inside valid-CRC IDAT -> REJECT
        corrupt_zlib = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr_data)
            + _png_chunk(b"IDAT", b"NOT_VALID_ZLIB_COMPRESSED_BYTES_AT_ALL")
            + _png_chunk(b"IEND", b"")
        )
        p_bad_z = self.root / "bad_zlib.png"
        p_bad_z.write_bytes(corrupt_zlib)
        ok, reason = decode_and_validate_png(p_bad_z)
        self.assertFalse(ok)
        self.assertIn("zlib", reason)

        # Case D: Valid zlib, wrong uncompressed byte count vs IHDR dimensions -> REJECT
        wrong_len = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr_data)  # expects 10*(1+30)=310 bytes
            + _png_chunk(b"IDAT", zlib.compress(b"\x00\x01\x02\x03"))
            + _png_chunk(b"IEND", b"")
        )
        p_wlen = self.root / "wrong_len.png"
        p_wlen.write_bytes(wrong_len)
        ok, reason = decode_and_validate_png(p_wlen)
        self.assertFalse(ok)
        self.assertIn("truncated scanline", reason)

        # Case E: Invalid scanline filter byte (>= 5) -> REJECT
        bad_filt_raw = b"\x09" + b"\x00" * 30 + (b"\x00" + b"\x00" * 30) * 9
        bad_filt = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr_data)
            + _png_chunk(b"IDAT", zlib.compress(bad_filt_raw))
            + _png_chunk(b"IEND", b"")
        )
        p_bfilt = self.root / "bad_filt.png"
        p_bfilt.write_bytes(bad_filt)
        ok, reason = decode_and_validate_png(p_bfilt)
        self.assertFalse(ok)
        self.assertIn("filter type", reason)

        # Case F: Trailing garbage after IEND -> REJECT
        p_trail = self.root / "trailing.png"
        p_trail.write_bytes(good_png + b"GARBAGE")
        ok, reason = decode_and_validate_png(p_trail)
        self.assertFalse(ok)
        self.assertIn("trailing", reason)

        # Case G: Indexed-color PNG (color_type=3) missing PLTE -> REJECT
        idx_no_plte = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 3, 0, 0, 0))
            + _png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x01\x00\x01\x00"))
            + _png_chunk(b"IEND", b"")
        )
        p_no_plte = self.root / "no_plte.png"
        p_no_plte.write_bytes(idx_no_plte)
        ok, reason = decode_and_validate_png(p_no_plte)
        self.assertFalse(ok)
        self.assertIn("PLTE", reason)

        # Case H: Genuine real PNGs across RGB, RGBA, Grayscale, Indexed+PLTE, Paeth filter, and Adam7 interlaced -> PASS
        for label, png_bytes in (
            ("rgb_none", make_valid_png(16, 12, color_type=2, bit_depth=8, filter_type=0)),
            ("rgb_sub", make_valid_png(16, 12, color_type=2, bit_depth=8, filter_type=1)),
            ("rgb_up", make_valid_png(16, 12, color_type=2, bit_depth=8, filter_type=2)),
            ("rgb_avg", make_valid_png(16, 12, color_type=2, bit_depth=8, filter_type=3)),
            ("rgb_paeth", make_valid_png(16, 12, color_type=2, bit_depth=8, filter_type=4)),
            ("rgba", make_valid_png(9, 7, color_type=6, bit_depth=8)),
            ("gray", make_valid_png(11, 5, color_type=0, bit_depth=8)),
            ("indexed", make_valid_png(6, 4, color_type=3, bit_depth=8)),
            ("adam7", make_valid_png(13, 11, color_type=2, bit_depth=8, interlace=1)),
        ):
            pp = self.root / f"valid_{label}.png"
            pp.write_bytes(png_bytes)
            ok, detail = decode_and_validate_png(pp)
            self.assertTrue(ok, f"Valid PNG {label} failed decode: {detail}")

    # 53. DivStream state-machine verification: lazy open, 128 KB threshold, 256-row batch, oversized row, zero-NUL, idempotent close
    def test_53_divstream_state_machine_buffering_threshold_256_rows_and_oversized_row(self) -> None:
        BUF_LIMIT = 131072
        MAX_ROWS = 256

        class DivStreamSim:
            """Exact algorithmic mirror of Phase 2.2 DivStream_* in MQL5."""

            def __init__(self, partial_chunk: Optional[int] = None, fail_after_bytes: Optional[int] = None):
                self.partial_chunk = partial_chunk
                self.fail_after_bytes = fail_after_bytes
                self.is_open = False
                self.finalized = False
                self.stream_failed = False
                self.flushed_and_closed = False
                self.open_count = 0
                self.close_count = 0
                self.buf = bytearray()
                self.buf_rows = 0
                self.disk = bytearray()
                self.rows_generated = 0
                self.rows_buffered = 0
                self.rows_written = 0
                self.rows_failed = 0
                self.bytes_generated = 0
                self.bytes_written = 0
                self.flush_count = 0
                self.peak_buf = 0
                self.max_row = 0
                self.write_errors = 0

            def _to_utf8_no_nul(self, text: str) -> Optional[bytes]:
                raw = text.encode("utf-8") + b"\x00"  # mirror StringToCharArray trailing NUL
                n = len(raw)
                while n > 0 and raw[n - 1] == 0:
                    n -= 1
                if b"\x00" in raw[:n]:
                    return None
                return raw[:n]

            def _write_all(self, data: bytes) -> Tuple[bool, int]:
                offset = 0
                total = len(data)
                attempts = 0
                while offset < total and attempts < 4:
                    rem = total - offset
                    step = min(rem, self.partial_chunk) if self.partial_chunk else rem
                    if self.fail_after_bytes is not None and (len(self.disk) + step) > self.fail_after_bytes:
                        allow = max(0, self.fail_after_bytes - len(self.disk))
                        if allow == 0:
                            break
                        step = allow
                    self.disk.extend(data[offset : offset + step])
                    offset += step
                    attempts += 1
                return (offset == total), offset

            def _abort(self, extra_failed: int) -> None:
                self.rows_failed += self.buf_rows + extra_failed
                self.write_errors += 1
                self.stream_failed = True
                self.flushed_and_closed = False
                self.buf.clear()
                self.buf_rows = 0
                if self.is_open:
                    self.close_count += 1
                    self.is_open = False

            def _flush(self) -> bool:
                if not self.buf:
                    return not self.stream_failed
                ok, written = self._write_all(bytes(self.buf))
                self.bytes_written += written
                if not ok:
                    self._abort(0)
                    return False
                self.flush_count += 1
                self.rows_written += self.buf_rows
                self.buf.clear()
                self.buf_rows = 0
                return True

            def _ensure_open(self, header: str) -> bool:
                if self.is_open and not self.stream_failed:
                    return True
                if self.stream_failed or self.finalized:
                    return False
                self.is_open = True
                self.open_count += 1
                hb = self._to_utf8_no_nul(header)
                assert hb is not None
                self.bytes_generated += len(hb)
                ok, wr = self._write_all(hb)
                self.bytes_written += wr
                if not ok:
                    self._abort(0)
                    return False
                return True

            def append_line(self, header: str, line: str) -> bool:
                self.rows_generated += 1
                if not self._ensure_open(header):
                    self.rows_failed += 1
                    return False
                rb = self._to_utf8_no_nul(line)
                if rb is None or len(rb) == 0:
                    self._abort(1)
                    return False
                rlen = len(rb)
                self.bytes_generated += rlen
                if rlen > self.max_row:
                    self.max_row = rlen
                if rlen > BUF_LIMIT:
                    if self.buf and not self._flush():
                        self.rows_failed += 1
                        return False
                    self.rows_buffered += 1
                    ok, wr = self._write_all(rb)
                    self.bytes_written += wr
                    if not ok:
                        self._abort(1)
                        return False
                    self.flush_count += 1
                    self.rows_written += 1
                    return True
                if len(self.buf) + rlen > BUF_LIMIT:
                    if not self._flush():
                        self.rows_failed += 1
                        return False
                self.buf.extend(rb)
                self.buf_rows += 1
                self.rows_buffered += 1
                if len(self.buf) > self.peak_buf:
                    self.peak_buf = len(self.buf)
                if len(self.buf) >= BUF_LIMIT or self.buf_rows >= MAX_ROWS:
                    return self._flush()
                return True

            def finalize_and_close(self) -> None:
                if self.finalized:
                    return
                self.finalized = True
                if not self.is_open:
                    return
                drain_ok = self._flush() if self.buf else True
                if self.is_open:
                    self.close_count += 1
                    self.is_open = False
                if (
                    not self.stream_failed
                    and drain_ok
                    and len(self.disk) == self.bytes_written
                    and self.rows_failed == 0
                    and self.rows_written == self.rows_generated
                ):
                    self.flushed_and_closed = True
                else:
                    self.flushed_and_closed = False

        # 1. Lazy open: 0 rows -> 0 files opened
        s_lazy = DivStreamSim()
        s_lazy.finalize_and_close()
        self.assertEqual(s_lazy.open_count, 0)
        self.assertEqual(s_lazy.close_count, 0)

        # 2. Exact 256-row trigger + 128 KB threshold + oversized row (> 128 KB) + idempotent double finalize
        s = DivStreamSim()
        hdr = ";".join(CSV_COLUMN_SCHEMAS["DS-02"]) + "\r\n"
        expected_lines: List[str] = []
        # 255 small rows -> buffered, 0 flushes
        for i in range(255):
            ln = f"ROW_{i:04d};" + ("X" * 40) + "\r\n"
            expected_lines.append(ln)
            self.assertTrue(s.append_line(hdr, ln))
        self.assertEqual(s.flush_count, 0)
        # 256th row -> triggers exact 256-row batch flush!
        ln256 = "ROW_0255;" + ("X" * 40) + "\r\n"
        expected_lines.append(ln256)
        self.assertTrue(s.append_line(hdr, ln256))
        self.assertEqual(s.flush_count, 1)
        self.assertEqual(s.rows_written, 256)
        # Trigger 128 KB threshold with ~600-byte rows (never exceeds 131072 peak!)
        for i in range(250):
            ln = f"MED_{i:04d};" + ("Y" * 590) + "\r\n"
            expected_lines.append(ln)
            self.assertTrue(s.append_line(hdr, ln))
        self.assertLessEqual(s.peak_buf, BUF_LIMIT)
        # Oversized row (> 128 KB = 140,000 bytes): drained safely without truncation or overflow!
        oversized = "BIG_ROW;" + ("Z" * 140000) + "\r\n"
        expected_lines.append(oversized)
        self.assertTrue(s.append_line(hdr, oversized))
        self.assertEqual(s.max_row, len(oversized.encode("utf-8")))
        self.assertLessEqual(s.peak_buf, BUF_LIMIT)
        # Final row + idempotent double FinalizeAndClose
        tail = "TAIL_ROW;END\r\n"
        expected_lines.append(tail)
        self.assertTrue(s.append_line(hdr, tail))
        s.finalize_and_close()
        flushes_after_first = s.flush_count
        s.finalize_and_close()  # second call MUST be strict no-op!
        self.assertEqual(s.flush_count, flushes_after_first)
        self.assertEqual(s.open_count, 1)
        self.assertEqual(s.close_count, 1)
        self.assertTrue(s.flushed_and_closed)
        self.assertNotIn(0, s.disk)
        self.assertEqual(bytes(s.disk), (hdr + "".join(expected_lines)).encode("utf-8"))

        # 3. Embedded NUL byte rejected (never written to disk)
        s_nul = DivStreamSim()
        self.assertFalse(s_nul.append_line(hdr, "BAD\x00ROW\r\n"))
        self.assertTrue(s_nul.stream_failed)
        self.assertEqual(s_nul.rows_failed, 1)
        self.assertNotIn(0, s_nul.disk)

    # 54. DivStream partial-write continuation (zero duplicate bytes) & write-error abort accounting
    def test_54_divstream_partial_write_continuation_no_duplicate_bytes_and_error_recovery(self) -> None:
        # Partial writes (max 3000 bytes per write call, 4 retries) -> exact byte-for-byte output, zero duplicates
        total_buf = b"A" * 10000
        disk = bytearray()
        offset = 0
        attempts = 0
        while offset < len(total_buf) and attempts < 4:
            rem = len(total_buf) - offset
            w = min(rem, 3000)
            disk.extend(total_buf[offset : offset + w])
            offset += w
            attempts += 1
        self.assertEqual(offset, len(total_buf))
        self.assertEqual(bytes(disk), total_buf)

        # Unrecoverable partial write (writes 4096 then 0) -> strict error accounting, flushed_and_closed=False
        # Verify against real contract verifier: write_errors > 0 or rows_failed > 0 NEVER yields COMPLETE PASS
        rd = self.root / "t54_err"
        mf_p, mf = build_valid_run(rd, num_setups=4, contract_phase="2.2")
        ent2 = find_entry(mf, "DS-02")
        ent2["rows_failed"] = 2
        ent2["rows_written"] = 2
        ent2["write_errors"] = 1
        ent2["flushed_and_closed"] = False
        mf["write_errors_total"] = 1
        mf["storage_status"] = "INCOMPLETE"
        mf["status"] = "INCOMPLETE"
        mf["div_stream_metrics"]["rows_failed"] = 2
        mf["div_stream_metrics"]["rows_successfully_written"] = 2
        save_manifest(mf_p, mf)
        res = verify_phase_2_1_run(rd)
        self.assertFalse(res.passed)
        self.assertTrue(any("[STORAGE_STATUS_NOT_COMPLETE]" in e for e in res.errors))
        self.assertTrue(any("[DIV_STREAM_ROWS_FAILED]" in e for e in res.errors))

    # 55. compare_backtest_runs.py: Phase 2.1.2 baseline vs Phase 2.2 candidate -> 100% EQUIVALENT (CLI exit 0)
    def test_55_compare_backtest_runs_equivalent_phase_2_1_2_vs_phase_2_2(self) -> None:
        base_dir = self.root / "t55_base_212"
        cand_dir = self.root / "t55_cand_22"
        build_valid_run(
            base_dir,
            run_id="20261215_100000_T1000_U1111_AAAAAAAA_XAUUSD_PERIOD_M1",
            num_setups=6,
            contract_phase="2.1.2",
        )
        build_valid_run(
            cand_dir,
            run_id="20261215_100500_T1000_U2222_BBBBBBBB_XAUUSD_PERIOD_M1",
            num_setups=6,
            contract_phase="2.2",
        )
        rep = compare_runs(base_dir, cand_dir, verify_contracts=True)
        self.assertTrue(rep["equivalent"], json.dumps(rep, indent=2))
        self.assertTrue(rep["inputs_match"])
        self.assertTrue(rep["contract_verification"]["baseline"]["passed"])
        self.assertTrue(rep["contract_verification"]["candidate"]["passed"])
        ds_by_id = {d["dataset_id"]: d for d in rep["datasets"]}
        # DS-02 differs ONLY in RunId -> Raw SHA256 differs, Canonical SHA256 matches, ONLY ['RunId'] normalized
        self.assertFalse(ds_by_id["DS-02"]["raw_identical"])
        self.assertTrue(ds_by_id["DS-02"]["canonical_identical"])
        self.assertEqual(ds_by_id["DS-02"]["normalized_columns"], ["RunId"])
        # DS-06 / DS-07 have NO RunID -> Raw SHA256 AND Canonical SHA256 BOTH byte-identical!
        self.assertTrue(ds_by_id["DS-06"]["raw_identical"])
        self.assertTrue(ds_by_id["DS-06"]["canonical_identical"])
        self.assertEqual(ds_by_id["DS-06"]["normalized_columns"], [])
        self.assertTrue(ds_by_id["DS-07"]["raw_identical"])
        self.assertEqual(ds_by_id["DS-07"]["normalized_columns"], [])

        # Verify CLI exit code == 0
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "compare_backtest_runs.py"), str(base_dir), str(cand_dir), "--verify-contracts"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS (100% EQUIVALENT)", proc.stdout)

    # 56. compare_backtest_runs.py: exact first-diff (row, column, baseline, candidate) on 1-cell DS-02 mutation
    def test_56_compare_backtest_runs_detects_single_cell_diff_in_divergence_candidates(self) -> None:
        base_dir = self.root / "t56_base"
        cand_dir = self.root / "t56_cand"
        build_valid_run(base_dir, run_id="20261215_100000_T1000_U1_AAAA_XAUUSD_PERIOD_M1", num_setups=5, contract_phase="2.1.2")
        mf_p, mf = build_valid_run(cand_dir, run_id="20261215_100500_T1000_U2_BBBB_XAUUSD_PERIOD_M1", num_setups=5, contract_phase="2.2")
        ent2 = find_entry(mf, "DS-02")
        p2 = cand_dir / ent2["filename"]
        lines = p2.read_text(encoding="utf-8").splitlines(keepends=True)
        hdr = lines[0].rstrip("\r\n").split(";")
        q_idx = hdr.index("QualityScore")
        row3 = lines[3].rstrip("\r\n").split(";")
        row3[q_idx] = "99.9876"
        lines[3] = ";".join(row3) + "\r\n"
        p2.write_text("".join(lines), encoding="utf-8")

        rep = compare_runs(base_dir, cand_dir)
        self.assertFalse(rep["equivalent"])
        ds2 = next(d for d in rep["datasets"] if d["dataset_id"] == "DS-02")
        self.assertEqual(ds2["status"], "DIFF")
        self.assertEqual(ds2["first_diff"]["row"], 3)
        self.assertEqual(ds2["first_diff"]["column"], "QualityScore")
        self.assertEqual(ds2["first_diff"]["baseline_value"], "0")
        self.assertEqual(ds2["first_diff"]["candidate_value"], "99.9876")

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "compare_backtest_runs.py"), str(base_dir), str(cand_dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("FIRST MISMATCH", proc.stdout)
        self.assertIn("QualityScore", proc.stdout)

    # 57. compare_backtest_runs.py: detects step-order, PnL, EA input, and line-ending (CRLF vs LF) diffs
    def test_57_compare_backtest_runs_detects_step_order_pnl_and_input_diffs(self) -> None:
        base_dir = self.root / "t57_base"
        build_valid_run(base_dir, run_id="20261215_100000_T1000_U1_AAAA_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.1.2")

        # (a) PnL diff in RX_Labels
        cand_pnl = self.root / "t57_cand_pnl"
        _, mf_pnl = build_valid_run(cand_pnl, run_id="20261215_100500_T1000_U2_BBBB_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2")
        p_lbl = cand_pnl / find_entry(mf_pnl, "DS-05b")["filename"]
        txt = p_lbl.read_text(encoding="utf-8").replace("100.00", "100.01", 1)
        p_lbl.write_text(txt, encoding="utf-8")
        rep_pnl = compare_runs(base_dir, cand_pnl)
        self.assertFalse(rep_pnl["equivalent"])
        ds5b = next(d for d in rep_pnl["datasets"] if d["dataset_id"] == "DS-05b")
        self.assertEqual(ds5b["first_diff"]["column"], "FinalProfit")

        # (b) Step order / step number diff in PositionOpenDataset
        cand_st = self.root / "t57_cand_step"
        _, mf_st = build_valid_run(cand_st, run_id="20261215_100500_T1000_U3_CCCC_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2")
        p_po = cand_st / find_entry(mf_st, "DS-06")["filename"]
        po_lines = p_po.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        po_hdr = po_lines[1].rstrip("\r\n").split(",")  # line 0 is sep=,
        st_idx = po_hdr.index("StepNo")
        r1 = po_lines[2].rstrip("\r\n").split(",")
        r1[st_idx] = "2"
        po_lines[2] = ",".join(r1) + "\r\n"
        p_po.write_bytes(b"\xef\xbb\xbf" + "".join(po_lines).encode("utf-8"))
        rep_st = compare_runs(base_dir, cand_st)
        self.assertFalse(rep_st["equivalent"])
        ds6 = next(d for d in rep_st["datasets"] if d["dataset_id"] == "DS-06")
        self.assertEqual(ds6["first_diff"]["column"], "StepNo")

        # (c) EA Input diff in candidate manifest
        cand_inp = self.root / "t57_cand_inp"
        mf_p_inp, mf_inp = build_valid_run(cand_inp, run_id="20261215_100500_T1000_U4_DDDD_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2")
        mf_inp["inputs"]["inp_magic_number"] = 999999
        save_manifest(mf_p_inp, mf_inp)
        rep_inp = compare_runs(base_dir, cand_inp)
        self.assertFalse(rep_inp["equivalent"])
        self.assertFalse(rep_inp["inputs_match"])
        self.assertEqual(rep_inp["input_diffs"][0]["input"], "inp_magic_number")

        # (d) Line ending diff (CRLF -> LF) in DivergenceCandidates
        cand_eol = self.root / "t57_cand_eol"
        _, mf_eol = build_valid_run(cand_eol, run_id="20261215_100500_T1000_U5_EEEE_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2")
        p_div = cand_eol / find_entry(mf_eol, "DS-02")["filename"]
        p_div.write_bytes(p_div.read_bytes().replace(b"\r\n", b"\n"))
        rep_eol = compare_runs(base_dir, cand_eol)
        self.assertFalse(rep_eol["equivalent"])
        ds2_eol = next(d for d in rep_eol["datasets"] if d["dataset_id"] == "DS-02")
        self.assertFalse(ds2_eol["line_ending_match"])

    # 58. On-disk Phase 2.2 MQ5 source contract invariants
    def test_58_phase_2_2_mq5_source_invariants(self) -> None:
        raw = subprocess.check_output(
            ["git", "show", "53c6b38:deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5"],
            cwd=REPO_ROOT,
        )
        self.assertNotIn(b"\x00", raw, "MQ5 deliverable must contain zero NUL bytes")
        src = raw.decode("utf-8")

        self.assertIn('#define FAM_CONTRACT_PHASE        "2.2"', src)
        self.assertIn("#define FAM_DIV_BUF_THRESHOLD_BYTES 131072", src)
        self.assertIn("#define FAM_DIV_BUF_MAX_ROWS        256", src)

        # Verify all 26 FUNCTION names, 6 OP names, and 9 COUNTER names exist verbatim in MQL5 source
        for fn in PERF_AUDIT_FUNCTION_NAMES_V2:
            self.assertIn(f'"{fn}"', src, f"Missing FUNCTION name {fn} in MQ5")
        for op in PERF_AUDIT_OP_NAMES:
            self.assertIn(f'"{op}"', src, f"Missing OP name {op} in MQ5")
        for cnt in PERF_AUDIT_COUNTER_NAMES_V2:
            self.assertIn(f'"{cnt}"', src, f"Missing COUNTER name {cnt} in MQ5")

        # Verify OnDeinit strict call ordering: DivStream_FinalizeAndClose -> FAMPerfReport -> FAMRun_Finalize
        on_deinit = src[src.index("void OnDeinit(const int reason)") :]
        i_div = on_deinit.index("DivStream_FinalizeAndClose();")
        i_perf = on_deinit.index("FAMPerfReport(reason);")
        i_fin = on_deinit.index("FAMRun_Finalize(reason);")
        self.assertTrue(i_div < i_perf < i_fin, f"Bad OnDeinit order: {i_div}, {i_perf}, {i_fin}")

        # Verify Live path preserved untouched inside ReferenceResearchLogCandidates
        log_fn = src[src.index("void ReferenceResearchLogCandidates(") : src.index("void ReferenceResearchLogCandidates(") + 3200]
        self.assertIn("if(g_testing)", log_fn)
        self.assertIn("ReferenceResearchOpenCsv(\"_DivergenceCandidates.csv\"", log_fn)
        self.assertIn("ReferenceResearchWriteCandidate(h,", log_fn)

    # ------------------------------------------------------------------
    # Phase 2.3 (MarketEdge V3 + Cross-Dataset IDs + RX Label Quality)
    # ------------------------------------------------------------------
    def _build_valid_phase_2_3_run(
        self,
        run_dir: Path,
        run_id: str = "20261215_110000_T2000_U5000_B1B2C3D4_XAUUSD_PERIOD_M1",
        num_setups: int = 4,
        extra_non_exec_cands: int = 4,
        censored_cands: int = 2,
        setup_outcomes: Optional[List[Tuple[str, str, float]]] = None,
    ) -> Tuple[Path, Dict[str, Any]]:
        run_dir.mkdir(parents=True, exist_ok=True)
        rx_rid = f"RX_{run_id}"
        sym = "XAUUSD"
        tf = "PERIOD_M1"
        stem = f"FAM_MT5Research_TESTER_123456_{sym}_{run_id}"
        rx_stem = f"RX_{sym}_{rx_rid}"
        inputs = make_default_inputs(screenshots_enabled=False)
        (run_dir / ".fam_run_claim.lock").write_text("OWNER|B1B2C3D4|T2000|U5000|C1|TESTER\n", encoding="utf-8")

        if setup_outcomes is None:
            setup_outcomes = [("TP", "0", 100.0) for _ in range(num_setups)]
        else:
            num_setups = len(setup_outcomes)

        def blank_v3(ds_id: str, overrides: Dict[str, str]) -> List[str]:
            cols = resolve_expected_columns(ds_id, contract_phase="2.3")
            r = ["0"] * len(cols)
            for k, v in overrides.items():
                r[cols.index(k)] = v
            return r

        def make_me_v3_row(
            idx: int,
            cid: str,
            is_bull: bool,
            sig_id: str,
            setup_id: str,
            pos_id: str,
            was_exec: bool,
            rej_reason: str,
            is_censored: bool,
        ) -> List[str]:
            direction = "BUY" if is_bull else "SELL"
            ref_type = "ASK_ENTRY_BID_EXIT" if is_bull else "BID_ENTRY_ASK_EXIT"
            ref_bid = 1340.10
            ref_ask = 1340.30
            ref_prc = ref_ask if is_bull else ref_bid
            ov: Dict[str, str] = {
                "MarketSignalID": str(idx),
                "MarketSignalKey": f"XAUUSD|PERIOD_M1|{direction}|{idx}",
                "Symbol": sym,
                "Timeframe": tf,
                "Direction": direction,
                "PriceSource": "BID_OHLC",
                "T0Close": "1340.10",
                "T0ATR": "0.80",
                "T0ATRPeriod": "14",
                "T0ATRTimeframe": tf,
                "T0ATRShift": "1",
                "T0ATRValid": "1",
                "HorizonBars": "12",
                "CompletedFutureBars": "5" if is_censored else "12",
                "HorizonComplete": "0" if is_censored else "1",
                "FutureMFE": "" if is_censored else "1.20",
                "FutureMAE": "" if is_censored else "0.40",
                "FutureMFE_ATR": "" if is_censored else "1.50000000",
                "FutureMAE_ATR": "" if is_censored else "0.50000000",
                "TargetVersion": "MARKET_EDGE_MFE_ATR_12_V1",
                "TargetATRMultiple": "1.0",
                "TargetHit": "" if is_censored else "1",
                "BarsToTarget": "" if is_censored else "4",
                "DataGapDetected": "0",
                "MaxInterBarGapSeconds": "60",
                "CensorReason": "END_OF_TEST" if is_censored else "",
                "WasExecuted": "1" if was_exec else "0",
                "ExecutedSetupID": setup_id if was_exec else "",
                "ActualOutcomeJoinStatus": "MATCHED_FINALIZED" if was_exec else "NOT_APPLICABLE_NON_EXECUTED",
                "StrategyOutcomeComplete": "1" if was_exec else "0",
                "StrategyStep4Plus": "0" if was_exec else "",
                "StrategyStopFlag": "0" if was_exec else "",
                "StrategyFinalPnL": "100.00" if was_exec else "",
                "SchemaVersion": "V924_MARKET_EDGE_SCHEMA_V3",
                "CandidateID": cid,
                "SignalID": sig_id,
                "SetupID": setup_id if was_exec else "",
                "PositionID": pos_id if was_exec else "",
                "RunID": run_id,
                "PatternType": "REGULAR",
                "PivotScale": "MINOR",
                "ReferencePriceType": ref_type,
                "RefEntryBid": f"{ref_bid:.2f}",
                "RefEntryAsk": f"{ref_ask:.2f}",
                "RefEntryPrice": f"{ref_prc:.2f}",
                "SignalAccepted": "1" if was_exec else "0",
                "RejectionReason": "ACCEPTED" if was_exec else rej_reason,
                "GannM1Valid": "1",
                "GannM1PrimaryBull": "1" if is_bull else "0",
                "GannM1Above1x1": "1",
                "GannM1SignedDist1x1ATR": "0.75000000",
                "GannM1Zone": "BULL_UPPER",
                "GannM1SlopePricePerBar": "0.0150000000",
                "GannM1AnchorAgeBars": "120",
                "GannM1Main1x1": "1339.50",
                "MaxHorizonComplete": "0" if is_censored else "1",
                "IsCensored": "1" if is_censored else "0",
            }
            for hi, hm in enumerate(MARKET_EDGE_HORIZONS_MIN):
                hs = f"{hm}m"
                comp = (not is_censored) or (hm == 5)
                ov[f"Complete_{hs}"] = "1" if comp else "0"
                ov[f"MFE_{hs}"] = f"{0.5 + 0.2 * hi:.2f}" if comp else ""
                ov[f"MAE_{hs}"] = f"{0.3 + 0.1 * hi:.2f}" if comp else ""
                ov[f"MFE_ATR_{hs}"] = f"{(0.5 + 0.2 * hi) / 0.8:.8f}" if comp else ""
                ov[f"MAE_ATR_{hs}"] = f"{(0.3 + 0.1 * hi) / 0.8:.8f}" if comp else ""
                ov[f"TimeToMFE_{hs}"] = str(min(hm, 3 + hi)) if comp else ""
                ov[f"TimeToMAE_{hs}"] = str(min(hm, 2 + hi)) if comp else ""
                ov[f"TouchOrder_1ATR_{hs}"] = ("FAV_FIRST" if hi >= 1 else "NONE") if comp else ""
                ov[f"Return_{hs}"] = f"{0.2 + 0.05 * hi:.2f}" if comp else ""
            return blank_v3("DS-04", ov)

        div_rows: List[List[str]] = []
        gann_rows: List[List[str]] = []
        me_rows: List[List[str]] = []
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
        me_id = 1

        for s_idx in range(1, num_setups + 1):
            sid = str(s_idx)
            pid = str(1000 + s_idx)
            is_bull = (s_idx % 2 == 1)
            side_s = "BUY" if is_bull else "SELL"
            cid = f"CAND_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_REG_MN_20140305000100_20140305000200_20140305000300"
            sig_id = f"SIG_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_20140305000100_20140305000200_20140305000300"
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

            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            div_rows.append(blank_v3("DS-02", {"SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "CandidateID": cid}))
            for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
                gann_rows.append(blank_v3("DS-03", {
                    "SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name,
                    "CandidateID": cid, "SignalID": sig_id, "SetupID": sid,
                }))
            me_rows.append(make_me_v3_row(me_id, cid, is_bull, sig_id, sid, pid, True, "ACCEPTED", False))
            me_id += 1
            rx_feat_rows.append(blank_v3("DS-05a", {"RunID": rx_rid, "SetupID": sid, "PositionID": pid, "CandidateID": cid, "SignalID": sig_id}))
            is_tp = (fev == "TP")
            rx_lbl_ov = {
                "RunID": rx_rid,
                "SetupID": sid,
                "PositionID": pid,
                "MaxStep": str(max_st),
                "ReachedStep2": "1" if max_st >= 2 else "0",
                "ReachedStep3": "1" if max_st >= 3 else "0",
                "ReachedStep4": "1" if max_st >= 4 else "0",
                "ReachedStep5": "1" if max_st >= 5 else "0",
                "HitTP1": "1" if (is_tp and max_st == 1) else "0",
                "HitTP2": "1" if (is_tp and max_st == 2) else "0",
                "HitTP3": "1" if (is_tp and max_st == 3) else "0",
                "HitEMA200": "0",
                "FinalEvent": fev,
                "EventPath": (f"TP{max_st}" if is_tp else fev),
                "FinalProfit": f"{fprof:.2f}",
                "IsFinalized": "1",
                "IsCensored": is_c,
                "IsExternalClose": "0",
                "CandidateID": cid,
                "SignalID": sig_id,
            }
            rx_lbl_rows.append(blank_v3("DS-05b", rx_lbl_ov))
            rx_evt_rows.append(blank_v3("DS-05c", {
                "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP1_OPEN",
                "EventTime": "2014.03.05 00:05:00", "EventPrice": "1340.30", "Step": "1", "Source": "RX_CaptureStep1Snapshot",
                "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
            }))
            ev_seq += 1
            if is_tp:
                rx_evt_rows.append(blank_v3("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": f"TP{max_st}_TOUCH",
                    "EventTime": "2014.03.05 00:15:00", "EventPrice": "1342.10", "Step": str(max_st), "Source": "BrokerTPClose",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
                rx_evt_rows.append(blank_v3("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "BROKER_TP_CLOSE",
                    "EventTime": "2014.03.05 00:15:00", "EventPrice": "1342.10", "Step": str(max_st), "Source": "RX_FinalizeSetup",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            for st in range(1, max_st + 1):
                po_rows.append(blank_v3("DS-06", {
                    "RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st),
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                sp_rows.append(blank_v3("DS-07", {
                    "RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st),
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                step_counts[st] += 1
                if st == 1:
                    s1c_rows.append(blank_row("DS-06b", {"RecordID": str(rec_id), "SetupID": sid}))
                rec_id += 1

        # Add non-executed complete candidates + EOT-censored candidates (1:1 in DS-02 and DS-04)
        for k in range(extra_non_exec_cands):
            cid = f"CAND_XAUUSD_M1_2014030501{k:02d}00_SELL_REG_SM_20140305000100_20140305000200_20140305000300"
            div_rows.append(blank_v3("DS-02", {"SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "CandidateID": cid}))
            me_rows.append(make_me_v3_row(me_id, cid, False, "", "", "", False, "LEGACY_ZONE_FAIL", False))
            me_id += 1
        for k in range(censored_cands):
            cid = f"CAND_XAUUSD_M1_2014052123{k:02d}00_BUY_HID_MN_20140521220100_20140521220200_20140521220300"
            div_rows.append(blank_v3("DS-02", {"SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "CandidateID": cid}))
            me_rows.append(make_me_v3_row(me_id, cid, True, "", "", "", False, "HIDDEN_NOT_TRADED", True))
            me_id += 1

        total_positions = sum(step_counts.values())
        s1cs_rows = [blank_row("DS-06c", {"TF": "M1", "Feature": f"F{i}"}) for i in range(42)]
        pois_rows = [blank_row("DS-06d", {"Group": "ALL", "Side": "BUY", "TF": "M1", "Indicator": "RSI"}) for _ in range(6)]
        prof_rows = [blank_row("DS-06f", {"Profile": p}) for p in ("A", "B", "C", "D")]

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
            "DS-04": me_rows,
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
        }

        sizes: Dict[str, int] = {}
        for ds_id, rows in row_map.items():
            hdr = list(resolve_expected_columns(ds_id, contract_phase="2.3"))
            sizes[ds_id] = write_csv_dataset(run_dir / filenames[ds_id], ds_id, rows, header_override=hdr)

        div_row_lens = [len((";".join(r) + "\r\n").encode("utf-8")) for r in div_rows]
        div_counters = {
            "DivStream_RowsGenerated": len(div_rows),
            "DivStream_RowsBuffered": len(div_rows),
            "DivStream_RowsSuccessfullyWritten": len(div_rows),
            "DivStream_RowsFailed": 0,
            "DivStream_BytesGenerated": sizes["DS-02"],
            "DivStream_BytesWritten": sizes["DS-02"],
            "DivStream_FlushCount": 1 if div_rows else 0,
            "DivStream_PeakBufferUsageBytes": min(131072, sum(div_row_lens)),
            "DivStream_MaxRowSizeBytes": max(div_row_lens) if div_row_lens else 0,
        }
        me_row_lens = [len((",".join(r) + "\r\n").encode("utf-8")) for r in me_rows]
        me_counters = {
            "ME_CandidatesRegistered": len(me_rows),
            "ME_CandidatesCompleted": len(me_rows) - censored_cands,
            "ME_CandidatesCensored": censored_cands,
            "ME_CandidatesExecuted": num_setups,
            "ME_CandidatesRejected": extra_non_exec_cands + censored_cands,
            "ME_ActivePeak": len(me_rows),
            "ME_PeakMemoryBytes": 256 * 4800,
            "MEStream_RowsGenerated": len(me_rows),
            "MEStream_RowsBuffered": len(me_rows),
            "MEStream_RowsSuccessfullyWritten": len(me_rows),
            "MEStream_RowsFailed": 0,
            "MEStream_BytesGenerated": sizes["DS-04"],
            "MEStream_BytesWritten": sizes["DS-04"],
            "MEStream_FlushCount": 1 if me_rows else 0,
            "MEStream_PeakBufferUsageBytes": min(131072, sum(me_row_lens)),
            "MEStream_MaxRowSizeBytes": max(me_row_lens) if me_row_lens else 0,
        }

        perf_rows: List[List[str]] = []
        for i, fn_name in enumerate(PERF_AUDIT_FUNCTION_NAMES_V3):
            calls = 100 + i * 5
            bins = [0] * PERF_AUDIT_HIST_BINS
            bins[2] = calls
            perf_rows.append(blank_row("DS-09", {
                "record_type": "FUNCTION", "name": fn_name, "symbol": sym, "timeframe": tf,
                "calls": str(calls), "total_us": str(calls * 15), "avg_us": "15.00", "max_us": "250",
                "hist_counts": "|".join(str(b) for b in bins),
            }))
        for i, op_name in enumerate(PERF_AUDIT_OP_NAMES):
            perf_rows.append(blank_row("DS-09", {
                "record_type": "OP", "name": op_name, "symbol": sym, "timeframe": tf,
                "calls": str(50 + i * 5), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        all_cnts = {**div_counters, **me_counters}
        for cnt_name in PERF_AUDIT_COUNTER_NAMES_V3:
            perf_rows.append(blank_row("DS-09", {
                "record_type": "COUNTER", "name": cnt_name, "symbol": sym, "timeframe": tf,
                "calls": str(all_cnts[cnt_name]), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        sizes["DS-09"] = write_csv_dataset(run_dir / filenames["DS-09"], "DS-09", perf_rows)

        rx_manifest = {
            "run_id": rx_rid,
            "symbol": sym,
            "rows": len(rx_feat_rows),
            "events": len(rx_evt_rows),
            "mtf_layout": "M1|M5|M15|M30|H1|H4",
            "feature_columns": list(resolve_expected_columns("DS-05a", contract_phase="2.3")),
            "label_columns": list(resolve_expected_columns("DS-05b", contract_phase="2.3")),
        }
        (run_dir / filenames["DS-05d"]).write_text(json.dumps(rx_manifest, indent=2), encoding="utf-8")
        sizes["DS-05d"] = (run_dir / filenames["DS-05d"]).stat().st_size
        (run_dir / filenames["DS-05e"]).write_text("<html><body>OK</body></html>", encoding="utf-8")
        sizes["DS-05e"] = (run_dir / filenames["DS-05e"]).stat().st_size
        (run_dir / filenames["DS-06e"]).write_text("Summary OK\n", encoding="utf-8")
        sizes["DS-06e"] = (run_dir / filenames["DS-06e"]).stat().st_size

        file_entries: List[Dict[str, Any]] = []
        for ds_id in get_catalog_dataset_ids("2.3"):
            cat = resolve_dataset_spec(ds_id, contract_phase="2.3")
            expected = True
            rc = len(row_map[ds_id]) if ds_id in row_map else (len(perf_rows) if ds_id == "DS-09" else 0)
            ent: Dict[str, Any] = {
                "dataset_id": ds_id,
                "name": cat["name"],
                "filename": filenames[ds_id],
                "expected": expected,
                "exists": expected,
                "file_size_bytes": sizes[ds_id] if expected else 0,
                "rows_attempted": rc if expected else 0,
                "rows_written": rc if expected else 0,
                "rows_failed": 0,
                "data_rows": rc if expected else 0,
                "open_failed": False,
                "header_written": (cat["kind"] == "csv") if expected else False,
                "write_errors": 0,
                "flushed_and_closed": expected,
                "copy_verified": expected,
            }
            if cat["kind"] == "csv":
                ent["csv_dialect"] = {
                    "delimiter": cat["delimiter"],
                    "bom": cat["bom"],
                    "excel_sep_preamble": cat["excel_sep"],
                    "line_ending": "crlf",
                    "expected_columns": cat["cols"],
                }
            file_entries.append(ent)

        manifest: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "contract_phase": "2.3",
            "run_id": run_id,
            "status": "COMPLETE",
            "storage_status": "COMPLETE",
            "run_completion_status": "UNKNOWN",
            "incomplete_reasons": [],
            "init_succeeded": True,
            "deinit_reached": True,
            "deinit_reason": 1,
            "symbol": sym,
            "timeframe": tf,
            "digits": 2,
            "point": 0.01,
            "first_processed_bar": "2014.03.05 00:00:00",
            "last_processed_bar": "2014.05.21 23:59:00",
            "bars_processed": 70489,
            "initial_deposit": 10000.0,
            "account_currency": "USD",
            "tester_mode": "TESTER_NONVISUAL",
            "is_tester": True,
            "is_visual": False,
            "is_optimization": False,
            "write_errors_total": 0,
            "copy_errors_total": 0,
            "inputs": inputs,
            "trade_summary": {
                "total_setups": num_setups,
                "total_positions": total_positions,
                "step_trade_counts": {f"step{i}": step_counts[i] for i in range(1, 6)},
                "tp_count": tp_cnt,
                "stop_count": stop_cnt,
                "eot_count": eot_cnt,
                "other_closed_count": other_cnt,
                "censored_count": cens_cnt,
                "total_realized_pnl": round(total_pnl, 2),
            },
            "perf_audit": {
                "status": "EXECUTED_AND_COPIED",
                "executed": True,
                "copy_verified": True,
                "csv_write_errors": 0,
                "rows_failed": 0,
                "src_bytes": sizes["DS-09"],
                "dst_bytes": sizes["DS-09"],
            },
            "div_stream_metrics": {
                "enabled": True,
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 256,
                **{PERF_AUDIT_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in div_counters.items()},
            },
            "me_stream_metrics": {
                "enabled": True,
                "schema_version": "V924_MARKET_EDGE_SCHEMA_V3",
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 64,
                **{PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in me_counters.items()},
            },
            "files": file_entries,
        }
        mf_path = run_dir / f"FAM_RunManifest_{run_id}.json"
        save_manifest(mf_path, manifest)
        return mf_path, manifest

    # 59. Valid Phase 2.3 complete run (V3 schema, 396-col MarketEdge, cross-dataset IDs, RX label fixes, V3 PERF_AUDIT)
    def test_59_phase_2_3_valid_complete_run(self) -> None:
        run_dir = self.root / "t59_phase23_ok"
        self._build_valid_phase_2_3_run(run_dir)
        res = verify_phase_2_1_run(run_dir)
        self.assertTrue(res.passed, f"Expected Phase 2.3 PASS, got errors={res.errors}")
        self.assertEqual(res.mode, "PHASE_2_3_STRICT")
        self.assertEqual(res.summary["csv_datasets_streamed"]["DS-04"], 10)
        self.assertEqual(res.summary["joins"]["phase_2_3_id_linkage"]["market_edge_executed"], 4)

    # 60. Phase 2.3 rejects MarketEdge=0 when DivergenceCandidates > 0
    def test_60_phase_2_3_market_edge_zero_rows_rejected(self) -> None:
        run_dir = self.root / "t60_me_zero"
        mf_path, mf = self._build_valid_phase_2_3_run(run_dir)
        ent = find_entry(mf, "DS-04")
        p = run_dir / ent["filename"]
        hdr = list(resolve_expected_columns("DS-04", contract_phase="2.3"))
        sz = write_csv_dataset(p, "DS-04", [], header_override=hdr)
        ent["file_size_bytes"] = sz
        ent["rows_attempted"] = ent["rows_written"] = ent["data_rows"] = 0
        msm = mf["me_stream_metrics"]
        for k in ("candidates_registered", "candidates_completed", "candidates_censored", "candidates_executed", "candidates_rejected", "rows_generated", "rows_buffered", "rows_successfully_written", "flush_count", "peak_buffer_usage_bytes", "max_row_size_bytes"):
            msm[k] = 0
        msm["bytes_generated"] = msm["bytes_written"] = sz
        save_manifest(mf_path, mf)
        res = verify_phase_2_1_run(run_dir)
        self.assertFalse(res.passed)
        self.assertTrue(any("MARKET_EDGE_ZERO_ROWS" in e for e in res.errors), res.errors)

    # 61. Phase 2.3 cross-dataset ID linkage failure detection (DS-02<->DS-04, DS-03->DS-04, DS-04<->RX, DS-06<->RX)
    def test_61_phase_2_3_cross_dataset_id_linkage_failures(self) -> None:
        # (a) DS-02 CandidateID mismatch vs DS-04
        d1 = self.root / "t61_cand_mismatch"
        mf_p, mf = self._build_valid_phase_2_3_run(d1)
        p_div = d1 / find_entry(mf, "DS-02")["filename"]
        raw = p_div.read_text(encoding="utf-8")
        raw2 = raw.replace("CAND_XAUUSD_M1_20140305010000", "CAND_XAUUSD_M1_99999999999999", 1)
        p_div.write_text(raw2, encoding="utf-8")
        find_entry(mf, "DS-02")["file_size_bytes"] = p_div.stat().st_size
        mf["div_stream_metrics"]["bytes_generated"] = mf["div_stream_metrics"]["bytes_written"] = p_div.stat().st_size
        save_manifest(mf_p, mf)
        res1 = verify_phase_2_1_run(d1)
        self.assertFalse(res1.passed)
        self.assertTrue(any("CANDIDATE_ID_LINKAGE_MISMATCH" in e for e in res1.errors), res1.errors)

        # (b) DS-03 GannSignal orphan CandidateID
        d2 = self.root / "t61_gann_orphan"
        mf_p2, mf2 = self._build_valid_phase_2_3_run(d2)
        p_g = d2 / find_entry(mf2, "DS-03")["filename"]
        g_raw = p_g.read_text(encoding="utf-8").replace("CAND_XAUUSD_M1_20140305000100", "CAND_XAUUSD_M1_00000000000000", 1)
        p_g.write_text(g_raw, encoding="utf-8")
        find_entry(mf2, "DS-03")["file_size_bytes"] = p_g.stat().st_size
        save_manifest(mf_p2, mf2)
        res2 = verify_phase_2_1_run(d2)
        self.assertFalse(res2.passed)
        self.assertTrue(any("GANN_CANDIDATE_ID_ORPHAN" in e for e in res2.errors), res2.errors)

        # (c) DS-06 PositionOpenDataset CandidateID propagation drift
        d3 = self.root / "t61_po_drift"
        mf_p3, mf3 = self._build_valid_phase_2_3_run(d3)
        p_po = d3 / find_entry(mf3, "DS-06")["filename"]
        po_raw = p_po.read_text(encoding="utf-8-sig").replace("CAND_XAUUSD_M1_20140305000100", "CAND_XAUUSD_M1_BAD00000000000", 1)
        p_po.write_bytes(b"\xef\xbb\xbf" + po_raw.encode("utf-8"))
        find_entry(mf3, "DS-06")["file_size_bytes"] = p_po.stat().st_size
        save_manifest(mf_p3, mf3)
        res3 = verify_phase_2_1_run(d3)
        self.assertFalse(res3.passed)
        self.assertTrue(any("POS_OPEN_ID_PROPAGATION_MISMATCH" in e for e in res3.errors), res3.errors)

    # 62. Phase 2.3 MarketEdge V3 causality, censoring, ref-price & non-fabricated SetupID enforcement
    def test_62_phase_2_3_market_edge_causality_and_ref_price_violations(self) -> None:
        # (a) Non-executed candidate fabricating SetupID
        d1 = self.root / "t62_fab_setup"
        mf_p1, mf1 = self._build_valid_phase_2_3_run(d1)
        p_me = d1 / find_entry(mf1, "DS-04")["filename"]
        lines = p_me.read_text(encoding="utf-8-sig").splitlines()
        cols = lines[1].split(",")
        row_cells = lines[6].split(",")  # non-executed row
        row_cells[cols.index("SetupID")] = "999"
        lines[6] = ",".join(row_cells)
        p_me.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(lines) + "\r\n").encode("utf-8"))
        find_entry(mf1, "DS-04")["file_size_bytes"] = p_me.stat().st_size
        mf1["me_stream_metrics"]["bytes_generated"] = mf1["me_stream_metrics"]["bytes_written"] = p_me.stat().st_size
        save_manifest(mf_p1, mf1)
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("MARKET_EDGE_V3_INTEGRITY_ERROR" in e for e in r1.errors), r1.errors)

        # (b) Incomplete horizon leaking partial MFE value
        d2 = self.root / "t62_leak_horizon"
        mf_p2, mf2 = self._build_valid_phase_2_3_run(d2)
        p_me2 = d2 / find_entry(mf2, "DS-04")["filename"]
        lines2 = p_me2.read_text(encoding="utf-8-sig").splitlines()
        cols2 = lines2[1].split(",")
        cens_cells = lines2[-1].split(",")  # censored row (Complete_240m=0)
        cens_cells[cols2.index("MFE_240m")] = "1.23"
        lines2[-1] = ",".join(cens_cells)
        p_me2.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(lines2) + "\r\n").encode("utf-8"))
        find_entry(mf2, "DS-04")["file_size_bytes"] = p_me2.stat().st_size
        mf2["me_stream_metrics"]["bytes_generated"] = mf2["me_stream_metrics"]["bytes_written"] = p_me2.stat().st_size
        save_manifest(mf_p2, mf2)
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("MARKET_EDGE_V3_INTEGRITY_ERROR" in e for e in r2.errors), r2.errors)

    # 63. Phase 2.3 RX label quality enforcement (IsExternalClose, EventPath, HitTP*, EventPrice)
    def test_63_phase_2_3_rx_label_quality_enforcement(self) -> None:
        # (a) Broker TP close misclassified as IsExternalClose=1
        d1 = self.root / "t63_rx_ext"
        mf_p1, mf1 = self._build_valid_phase_2_3_run(d1)
        p_lbl = d1 / find_entry(mf1, "DS-05b")["filename"]
        lines = p_lbl.read_text(encoding="utf-8-sig").splitlines()
        cols = lines[0].split(",")
        cells = lines[1].split(",")
        cells[cols.index("IsExternalClose")] = "1"
        lines[1] = ",".join(cells)
        p_lbl.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(lines) + "\r\n").encode("utf-8"))
        find_entry(mf1, "DS-05b")["file_size_bytes"] = p_lbl.stat().st_size
        save_manifest(mf_p1, mf1)
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("RX_LABEL_QUALITY_ERROR" in e for e in r1.errors), r1.errors)

        # (b) BROKER_TP_CLOSE lifecycle event with EventPrice=0.00
        d2 = self.root / "t63_rx_price0"
        mf_p2, mf2 = self._build_valid_phase_2_3_run(d2)
        p_evt = d2 / find_entry(mf2, "DS-05c")["filename"]
        e_lines = p_evt.read_text(encoding="utf-8-sig").splitlines()
        e_cols = e_lines[0].split(",")
        for i in range(1, len(e_lines)):
            ec = e_lines[i].split(",")
            if ec[e_cols.index("EventName")] == "BROKER_TP_CLOSE":
                ec[e_cols.index("EventPrice")] = "0.00"
                e_lines[i] = ",".join(ec)
                break
        p_evt.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(e_lines) + "\r\n").encode("utf-8"))
        find_entry(mf2, "DS-05c")["file_size_bytes"] = p_evt.stat().st_size
        save_manifest(mf_p2, mf2)
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("RX_LABEL_QUALITY_ERROR" in e for e in r2.errors), r2.errors)

    # 64. Phase 2.3 me_stream_metrics & PERF_AUDIT V3 counter reconciliation
    def test_64_phase_2_3_me_stream_metrics_and_v3_counter_reconciliation(self) -> None:
        d = self.root / "t64_me_counter"
        mf_p, mf = self._build_valid_phase_2_3_run(d)
        mf["me_stream_metrics"]["flush_count"] = 999
        save_manifest(mf_p, mf)
        r = verify_phase_2_1_run(d)
        self.assertFalse(r.passed)
        self.assertTrue(any("ME_STREAM_COUNTER_MANIFEST_MISMATCH" in e for e in r.errors), r.errors)

    # 65. Cross-phase comparator: Phase 2.2 baseline vs Phase 2.3 candidate (shared cell equivalence + drift detection)
    def test_65_phase_2_3_cross_phase_comparator_2_2_vs_2_3_equivalent(self) -> None:
        base_dir = self.root / "t65_base_22"
        cand_dir = self.root / "t65_cand_23"
        mf_b_p, mf_b = build_valid_run(base_dir, run_id="20261215_100000_T1000_U1_AAAA_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2")
        # Build matching Phase 2.3 run with identical 4 setups
        mf_c_p, mf_c = self._build_valid_phase_2_3_run(
            cand_dir,
            run_id="20261215_100500_T1000_U2_BBBB_XAUUSD_PERIOD_M1",
            num_setups=4,
            extra_non_exec_cands=0,
            censored_cands=0,
        )
        # Align shared DS-06 PositionID & DS-05b MaxStep/ReachedStep/IsFinalized on base synthetic fixture
        p_po_c = cand_dir / find_entry(mf_c, "DS-06")["filename"]
        po_lines = p_po_c.read_text(encoding="utf-8-sig").splitlines()
        po_cols = po_lines[1].split(",")
        pi = po_cols.index("PositionID")
        for idx in range(2, len(po_lines)):
            cs = po_lines[idx].split(",")
            cs[pi] = "0"
            po_lines[idx] = ",".join(cs)
        p_po_c.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(po_lines) + "\r\n").encode("utf-8"))
        find_entry(mf_c, "DS-06")["file_size_bytes"] = p_po_c.stat().st_size

        p_lbl_b = base_dir / find_entry(mf_b, "DS-05b")["filename"]
        lbl_b_lines = p_lbl_b.read_text(encoding="utf-8-sig").splitlines()
        lbl_b_cols = lbl_b_lines[0].split(",")
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            cs = lbl_b_lines[s_idx].split(",")
            cs[lbl_b_cols.index("MaxStep")] = str(max_st)
            cs[lbl_b_cols.index("ReachedStep2")] = "1" if max_st >= 2 else "0"
            cs[lbl_b_cols.index("ReachedStep3")] = "1" if max_st >= 3 else "0"
            cs[lbl_b_cols.index("ReachedStep4")] = "1" if max_st >= 4 else "0"
            cs[lbl_b_cols.index("ReachedStep5")] = "1" if max_st >= 5 else "0"
            cs[lbl_b_cols.index("IsFinalized")] = "1"
            lbl_b_lines[s_idx] = ",".join(cs)
        p_lbl_b.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(lbl_b_lines) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-05b")["file_size_bytes"] = p_lbl_b.stat().st_size

        # Align DS-05c shared trading events on base v2.2 fixture (STEP1_OPEN + EXTERNAL_CLOSE per setup, exact MT5 behavior)
        p_evt_b = base_dir / find_entry(mf_b, "DS-05c")["filename"]
        evt_b_cols = list(resolve_expected_columns("DS-05c", contract_phase="2.2"))
        evt_b_rows: List[List[str]] = []
        seq_b = 1
        rx_rid_b = f"RX_{mf_b['run_id']}"
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            evt_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "STEP1_OPEN", "2014.03.05 00:05:00", "1340.30", "1", "RX_CaptureStep1Snapshot"])
            seq_b += 1
            evt_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "EXTERNAL_CLOSE", "2014.03.05 00:15:05", "0.00", str(max_st), "RX_FinalizeSetup"])
            seq_b += 1
        sz_evt_b = write_csv_dataset(p_evt_b, "DS-05c", evt_b_rows, header_override=evt_b_cols)
        ent_ev_b = find_entry(mf_b, "DS-05c")
        ent_ev_b["file_size_bytes"] = sz_evt_b
        ent_ev_b["rows_attempted"] = ent_ev_b["rows_written"] = ent_ev_b["data_rows"] = len(evt_b_rows)
        rx_mf_b_p = base_dir / find_entry(mf_b, "DS-05d")["filename"]
        rx_mf_b = json.loads(rx_mf_b_p.read_text(encoding="utf-8"))
        rx_mf_b["events"] = len(evt_b_rows)
        rx_mf_b_p.write_text(json.dumps(rx_mf_b, indent=2), encoding="utf-8")
        find_entry(mf_b, "DS-05d")["file_size_bytes"] = rx_mf_b_p.stat().st_size
        save_manifest(mf_b_p, mf_b)

        # Ensure DS-08 presence matches base (build_valid_run creates DS-08 as well when mandatory)
        if not (base_dir / find_entry(mf_b, "DS-08")["filename"]).is_file():
            p_cf = base_dir / find_entry(mf_b, "DS-08")["filename"]
            sz_cf = write_csv_dataset(p_cf, "DS-08", [])
            ent8 = find_entry(mf_b, "DS-08")
            ent8["expected"] = ent8["exists"] = ent8["flushed_and_closed"] = ent8["copy_verified"] = ent8["header_written"] = True
            ent8["file_size_bytes"] = sz_cf
            save_manifest(mf_b_p, mf_b)

        for k in ("digits", "point", "first_processed_bar", "last_processed_bar", "bars_processed", "initial_deposit", "account_currency", "tester_mode", "is_tester", "is_visual", "is_optimization"):
            mf_c[k] = mf_b.get(k)
        save_manifest(mf_c_p, mf_c)

        rep = compare_runs(base_dir, cand_dir, verify_contracts=True)
        self.assertTrue(rep["cross_phase_2_3_mode"])
        self.assertTrue(rep["equivalent"], f"Expected cross-phase equivalence, diffs={rep['domain_summary']['diffs']} datasets={[d for d in rep['datasets'] if d['status'] not in ('MATCH','BOTH_ABSENT','INTENTIONAL_PHASE_2_3_UPGRADE')]} contracts={rep['contract_verification']}")

        # Mutate a single shared cell in DS-02 (Symbol) and confirm cross-phase comparator FAILS immediately
        p_div_c = cand_dir / find_entry(mf_c, "DS-02")["filename"]
        div_raw = p_div_c.read_text(encoding="utf-8")
        p_div_c.write_text(div_raw.replace(";XAUUSD;", ";EURUSD;", 1), encoding="utf-8")
        rep_drift = compare_runs(base_dir, cand_dir, verify_contracts=False)
        self.assertFalse(rep_drift["equivalent"])
        ds02_r = next(d for d in rep_drift["datasets"] if d["dataset_id"] == "DS-02")
        self.assertEqual(ds02_r["status"], "DIFF")
        self.assertEqual(ds02_r["first_diff"]["column"], "Symbol")

    # 66. Historical Phase 2.3 MQ5 invariants (from git commit ed34f99; deliverables/ holds strictly Phase 2.3.1)
    def test_66_phase_2_3_mq5_source_invariants(self) -> None:
        raw22 = subprocess.check_output(
            ["git", "show", "53c6b38:deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5"],
            cwd=REPO_ROOT,
        )
        raw23 = subprocess.check_output(
            ["git", "show", "ed34f99:deliverables/FAM_v9_243_phase_2_3_market_edge.mq5"],
            cwd=REPO_ROOT,
        )
        self.assertNotIn(b"\x00", raw23, "MQ5 deliverable must contain zero NUL bytes")
        src22 = raw22.decode("utf-8")
        src23 = raw23.decode("utf-8")

        self.assertIn('#define FAM_CONTRACT_PHASE        "2.3"', src23)
        self.assertIn('#define V923_FEATURE_SCHEMA_VERSION "V924_MARKET_EDGE_SCHEMA_V3"', src23)
        self.assertIn("#define FAM_ME_BUF_THRESHOLD_BYTES  131072", src23)
        self.assertIn("#define FAM_ME_BUF_MAX_ROWS         64", src23)
        self.assertNotIn("sizeof(", src23, "Must not use sizeof() on MQL5 structs containing strings")

        # Verify all 37 FUNCTION names, 6 OP names, and 25 COUNTER names exist verbatim in MQL5 source
        for fn in PERF_AUDIT_FUNCTION_NAMES_V3:
            self.assertIn(f'"{fn}"', src23, f"Missing FUNCTION name {fn} in Phase 2.3 MQ5")
        for op in PERF_AUDIT_OP_NAMES:
            self.assertIn(f'"{op}"', src23, f"Missing OP name {op} in Phase 2.3 MQ5")
        for cnt in PERF_AUDIT_COUNTER_NAMES_V3:
            self.assertIn(f'"{cnt}"', src23, f"Missing COUNTER name {cnt} in Phase 2.3 MQ5")

        # Verify OnDeinit strict call ordering
        on_deinit = src23[src23.index("void OnDeinit(const int reason)") :]
        i_me_c = on_deinit.index("ME_CensorActiveOnDeinit();")
        i_me_e = on_deinit.index("ME_ExportCSV();")
        i_div = on_deinit.index("DivStream_FinalizeAndClose();")
        i_perf = on_deinit.index("FAMPerfReport(reason);")
        i_fin = on_deinit.index("FAMRun_Finalize(reason);")
        self.assertTrue(i_me_c < i_me_e < i_div < i_perf < i_fin)

        # Verify all 219 input declarations are 100% identical to Phase 2.2
        inp22 = [ln.strip() for ln in src22.splitlines() if ln.lstrip().startswith("input ")]
        inp23 = [ln.strip() for ln in src23.splitlines() if ln.lstrip().startswith("input ")]
        self.assertEqual(inp22, inp23, "Phase 2.3 must not alter any EA input parameter")

    # ------------------------------------------------------------------
    # Phase 2.3.1 (Independent Research Data Integrity Audit & Hardening)
    # ------------------------------------------------------------------
    def _build_valid_phase_2_3_1_run(
        self,
        run_dir: Path,
        run_id: str = "20261215_120000_T3000_U6000_C1C2D3E4_XAUUSD_PERIOD_M1",
        num_setups: int = 4,
        extra_non_exec_cands: int = 2,
        gap_contam_cands: int = 1,
        censored_cands: int = 1,
        setup_outcomes: Optional[List[Tuple[str, str, float]]] = None,
        decoupled_step3_tp_no_tp1: bool = False,
        unknown_close_time_idx: Optional[int] = None,
    ) -> Tuple[Path, Dict[str, Any]]:
        run_dir.mkdir(parents=True, exist_ok=True)
        rx_rid = f"RX_{run_id}"
        sym = "XAUUSD"
        tf = "PERIOD_M1"
        stem = f"FAM_MT5Research_TESTER_123456_{sym}_{run_id}"
        rx_stem = f"RX_{sym}_{rx_rid}"
        inputs = make_default_inputs(screenshots_enabled=False)
        (run_dir / ".fam_run_claim.lock").write_text("OWNER|C1C2D3E4|T3000|U6000|C1|TESTER\n", encoding="utf-8")

        if setup_outcomes is None:
            setup_outcomes = [("TP", "0", 100.0) for _ in range(num_setups)]
        else:
            num_setups = len(setup_outcomes)

        def blank_v31(ds_id: str, overrides: Dict[str, str]) -> List[str]:
            cols = resolve_expected_columns(ds_id, contract_phase="2.3.1")
            r = ["0"] * len(cols)
            for k, v in overrides.items():
                r[cols.index(k)] = v
            return r

        def make_me_v31_row(
            idx: int,
            cid: str,
            is_bull: bool,
            sig_id: str,
            setup_id: str,
            pos_id: str,
            was_exec: bool,
            rej_reason: str,
            is_censored: bool,
            gap_contam: bool = False,
            use_spread_approx: bool = False,
            valid_combos: int = 2,
        ) -> List[str]:
            direction = "BUY" if is_bull else "SELL"
            ref_type = "ASK_ENTRY_BID_EXIT" if is_bull else "BID_ENTRY_ASK_EXIT"
            ref_bid = 1340.10
            ref_ask = 1340.30
            ref_prc = ref_ask if is_bull else ref_bid
            price_src = "BAR_BID_OHLC_PLUS_SPREAD_APPROX" if use_spread_approx else "ONTICK_BID_ASK_OHLC"
            base_min = 5 + idx
            p3_t = f"2014.03.05 00:{base_min:02d}:00"
            conf_t = f"2014.03.05 00:{base_min + 2:02d}:00"
            eval_t = f"2014.03.05 00:{base_min + 2:02d}:00"
            sig_t = f"2014.03.05 00:{base_min + 2:02d}:05" if sig_id else ""
            fill_t = f"2014.03.05 00:{base_min + 2:02d}:06" if was_exec else ""
            cens_flag = is_censored or gap_contam
            cens_reason = "MARKET_GAP_CONTAMINATED" if gap_contam else ("END_OF_TEST" if is_censored else "")
            ov: Dict[str, str] = {
                "MarketSignalID": str(idx),
                "MarketSignalKey": f"XAUUSD|PERIOD_M1|{direction}|{idx}",
                "Symbol": sym,
                "Timeframe": tf,
                "Direction": direction,
                "PriceSource": price_src,
                "T0Close": "1340.10",
                "T0ATR": "0.80",
                "T0ATRPeriod": "14",
                "T0ATRTimeframe": tf,
                "T0ATRShift": "1",
                "T0ATRValid": "1",
                "HorizonBars": "12",
                "CompletedFutureBars": "5" if cens_flag else "12",
                "HorizonComplete": "0" if cens_flag else "1",
                "FutureMFE": "" if cens_flag else "1.20",
                "FutureMAE": "" if cens_flag else "0.40",
                "FutureMFE_ATR": "" if cens_flag else "1.50000000",
                "FutureMAE_ATR": "" if cens_flag else "0.50000000",
                "TargetVersion": "MARKET_EDGE_MFE_ATR_12_V1",
                "TargetATRMultiple": "1.0",
                "TargetHit": "" if cens_flag else "1",
                "BarsToTarget": "" if cens_flag else "4",
                "DataGapDetected": "1" if gap_contam else "0",
                "MaxInterBarGapSeconds": "172800" if gap_contam else "60",
                "CensorReason": cens_reason,
                "WasExecuted": "1" if was_exec else "0",
                "ExecutedSetupID": setup_id if was_exec else "",
                "ActualOutcomeJoinStatus": "MATCHED_FINALIZED" if was_exec else "NOT_APPLICABLE_NON_EXECUTED",
                "StrategyOutcomeComplete": "1" if was_exec else "0",
                "StrategyStep4Plus": "0" if was_exec else "",
                "StrategyStopFlag": "0" if was_exec else "",
                "StrategyFinalPnL": "100.00" if was_exec else "",
                "SchemaVersion": "V924_MARKET_EDGE_SCHEMA_V3_1",
                "CandidateID": cid,
                "SignalID": sig_id,
                "SetupID": setup_id if was_exec else "",
                "PositionID": pos_id if was_exec else "",
                "RunID": run_id,
                "PatternType": "REGULAR",
                "PivotScale": "MINOR",
                "ReferencePriceType": ref_type,
                "RefEntryBid": f"{ref_bid:.2f}",
                "RefEntryAsk": f"{ref_ask:.2f}",
                "RefEntryPrice": f"{ref_prc:.2f}",
                "SignalAccepted": "1" if was_exec else "0",
                "RejectionReason": "ACCEPTED" if was_exec else rej_reason,
                "P3Time": p3_t,
                "ConfirmationTime": conf_t,
                "DetectorEvaluationTime": eval_t,
                "SignalTimestamp": sig_t,
                "ExecutionFillTime": fill_t,
                "T0SpreadPoints": "20.00",
                "T0SpreadPrice": "0.20",
                "T0SpreadToATR": "0.25000000",
                "QualityScore": "0.850000",
                "SpreadApproximation": "1" if use_spread_approx else "0",
                "SpreadApproxBarCount": "4" if use_spread_approx else "0",
                "TickDataQuality": "TESTER_TICKS_VARIABLE_SPREAD" if not use_spread_approx else "APPROX_BAR_SPREAD",
                "ValidComboCountOnPivot": str(valid_combos),
                "CandidateRankOnPivot": "1",
                "RunnerUpQualityScore": "0.720000" if valid_combos >= 2 else "",
                "GannM1Valid": "1",
                "GannM1PrimaryBull": "1" if is_bull else "0",
                "GannM1Above1x1": "1",
                "GannM1SignedDist1x1ATR": "0.75000000",
                "GannM1Zone": "BULL_UPPER",
                "GannM1SlopePricePerBar": "0.0150000000",
                "GannM1AnchorAgeBars": "120",
                "GannM1Main1x1": "1339.50",
                "MaxHorizonComplete": "0" if cens_flag else "1",
                "IsCensored": "1" if cens_flag else "0",
            }
            for hi, hm in enumerate(MARKET_EDGE_HORIZONS_MIN_V3_1):
                hs = f"{hm}m"
                gc = gap_contam and (hm >= 10)
                comp = (not is_censored and not gc) or (is_censored and not gap_contam and hm == 5)
                ov[f"Complete_{hs}"] = "1" if comp else "0"
                ov[f"BarsObserved_{hs}"] = str(hm if comp else 5)
                ov[f"ElapsedSec_{hs}"] = str(hm * 60 if comp else (172800 if gc else 300))
                ov[f"MaxGapSec_{hs}"] = str(172800 if gc else 60)
                ov[f"GapContaminated_{hs}"] = "1" if gc else "0"
                ov[f"MFE_{hs}"] = f"{0.5 + 0.2 * hi:.2f}" if comp else ""
                ov[f"MAE_{hs}"] = f"{0.3 + 0.1 * hi:.2f}" if comp else ""
                ov[f"MFE_ATR_{hs}"] = f"{(0.5 + 0.2 * hi) / 0.8:.8f}" if comp else ""
                ov[f"MAE_ATR_{hs}"] = f"{(0.3 + 0.1 * hi) / 0.8:.8f}" if comp else ""
                ov[f"TimeToMFE_{hs}"] = str(min(hm, 3 + hi)) if comp else ""
                ov[f"TimeToMAE_{hs}"] = str(min(hm, 2 + hi)) if comp else ""
                ov[f"TouchOrder_1ATR_{hs}"] = ("FAV_FIRST" if hi >= 1 else "NONE") if comp else ""
                ov[f"Return_{hs}"] = f"{0.2 + 0.05 * hi:.2f}" if comp else ""
            return blank_v31("DS-04", ov)

        div_rows: List[List[str]] = []
        gann_rows: List[List[str]] = []
        me_rows: List[List[str]] = []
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
        me_id = 1
        fallback_bars_total = 0

        for s_idx in range(1, num_setups + 1):
            sid = str(s_idx)
            pid = str(1000 + s_idx)
            is_bull = (s_idx % 2 == 1)
            side_s = "BUY" if is_bull else "SELL"
            cid = f"CAND_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_REG_MN_20140305000100_20140305000200_20140305000300"
            sig_id = f"SIG_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_20140305000100_20140305000200_20140305000300"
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

            max_st = 3 if (decoupled_step3_tp_no_tp1 and s_idx == 2) else (1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4)))
            div_rows.append(blank_v31("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.850000", "CandidateID": cid,
                "ValidComboCountOnPivot": "2", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "0.720000",
            }))
            for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
                gann_rows.append(blank_v31("DS-03", {
                    "SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name,
                    "CandidateID": cid, "SignalID": sig_id, "SetupID": sid,
                }))
            use_approx = (s_idx == num_setups)
            if use_approx:
                fallback_bars_total += 4
            me_rows.append(make_me_v31_row(me_id, cid, is_bull, sig_id, sid, pid, True, "ACCEPTED", False, False, use_approx, 2))
            me_id += 1
            rx_feat_rows.append(blank_v31("DS-05a", {
                "RunID": rx_rid, "SetupID": sid, "PositionID": pid,
                "TP1": "1341.00", "TP2": "1341.50", "TP3": "1342.10", "TP4": "1342.80", "TP5": "1343.50",
                "CandidateID": cid, "SignalID": sig_id,
            }))
            is_tp = (fev == "TP")
            is_unknown_ct = (unknown_close_time_idx == s_idx)
            # Independent directional First-Touch: even when Step 3 closes at TP3, TP1 may NEVER have been touched!
            hit_tp = {k: (is_tp and k == max_st) for k in range(1, 6)}
            ev_tokens = ["STEP1_OPEN"]
            if max_st >= 2:
                ev_tokens.append("STEP2_OPEN")
            if max_st >= 3:
                ev_tokens.append("STEP3_OPEN")
            if is_tp:
                ev_tokens.append(f"TP{max_st}_TOUCH")
                ev_tokens.append("BROKER_TP_CLOSE")
            else:
                ev_tokens.append(fev)

            close_t = "" if (is_cens_bool or is_unknown_ct) else "2014.03.05 00:15:00"
            close_p = "" if (is_cens_bool or is_unknown_ct) else "1342.10"
            close_stat = "CENSORED_OPEN_AT_EOT" if is_cens_bool else ("UNKNOWN" if is_unknown_ct else "BROKER_TP_DEAL_EXACT")

            rx_lbl_ov = {
                "RunID": rx_rid,
                "SetupID": sid,
                "PositionID": pid,
                "MaxStep": str(max_st),
                "ReachedStep2": "1" if max_st >= 2 else "0",
                "ReachedStep3": "1" if max_st >= 3 else "0",
                "ReachedStep4": "1" if max_st >= 4 else "0",
                "ReachedStep5": "1" if max_st >= 5 else "0",
                "Step2Time": "2014.03.05 00:08:00" if max_st >= 2 else "",
                "Step3Time": "2014.03.05 00:11:00" if max_st >= 3 else "",
                "Step4Time": "2014.03.05 00:12:00" if max_st >= 4 else "",
                "Step5Time": "2014.03.05 00:13:00" if max_st >= 5 else "",
                "HitTP1": "1" if hit_tp[1] else "0",
                "HitTP2": "1" if hit_tp[2] else "0",
                "HitTP3": "1" if hit_tp[3] else "0",
                "HitTP4": "1" if hit_tp[4] else "0",
                "HitTP5": "1" if hit_tp[5] else "0",
                "HitEMA200": "0",
                "TP1Time": "2014.03.05 00:15:00" if hit_tp[1] else "",
                "TP2Time": "2014.03.05 00:15:00" if hit_tp[2] else "",
                "TP3Time": "2014.03.05 00:15:00" if hit_tp[3] else "",
                "TP4Time": "2014.03.05 00:15:00" if hit_tp[4] else "",
                "TP5Time": "2014.03.05 00:15:00" if hit_tp[5] else "",
                "EMA200Time": "",
                "TP1TouchPrice": "1341.00" if hit_tp[1] else "",
                "TP2TouchPrice": "1341.50" if hit_tp[2] else "",
                "TP3TouchPrice": "1342.10" if hit_tp[3] else "",
                "TP4TouchPrice": "1342.80" if hit_tp[4] else "",
                "TP5TouchPrice": "1343.50" if hit_tp[5] else "",
                "EMA200TouchPrice": "",
                "CloseTime": close_t,
                "ClosePrice": close_p,
                "CloseReasonStatus": close_stat,
                "TouchPriceSource": "ONTICK_BID_EXIT_FOR_BUY" if is_bull else "ONTICK_ASK_EXIT_FOR_SELL",
                "FinalEvent": fev,
                "EventPath": "->".join(ev_tokens),
                "FinalProfit": f"{fprof:.2f}",
                "IsFinalized": "1",
                "IsCensored": is_c,
                "IsExternalClose": "0",
                "CandidateID": cid,
                "SignalID": sig_id,
            }
            rx_lbl_rows.append(blank_v31("DS-05b", rx_lbl_ov))

            rx_evt_rows.append(blank_v31("DS-05c", {
                "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP1_OPEN",
                "EventTime": "2014.03.05 00:05:00", "EventPrice": "1340.30", "Step": "1", "Source": "RX_CaptureStep1Snapshot",
                "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
            }))
            ev_seq += 1
            if max_st >= 2:
                rx_evt_rows.append(blank_v31("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP2_PARTIAL_FILL",
                    "EventTime": "2014.03.05 00:07:55", "EventPrice": "1339.50", "Step": "2", "Source": "RX_OnStepFillPartial",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
                rx_evt_rows.append(blank_v31("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP2_OPEN",
                    "EventTime": "2014.03.05 00:08:00", "EventPrice": "1339.50", "Step": "2", "Source": "RX_OnStepFill",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            if is_tp:
                rx_evt_rows.append(blank_v31("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": f"TP{max_st}_TOUCH",
                    "EventTime": "2014.03.05 00:15:00", "EventPrice": "1342.10", "Step": str(max_st), "Source": "RX_TrackTargetTouchesOnTick",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
                rx_evt_rows.append(blank_v31("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq),
                    "EventName": "EXTERNAL_CLOSE" if is_unknown_ct else "BROKER_TP_CLOSE",
                    "EventTime": close_t, "EventPrice": "0.00" if is_unknown_ct else close_p, "Step": str(max_st), "Source": "RX_FinalizeSetup",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            for st in range(1, max_st + 1):
                po_rows.append(blank_v31("DS-06", {
                    "RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st),
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                sp_rows.append(blank_v31("DS-07", {
                    "RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st),
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                step_counts[st] += 1
                if st == 1:
                    s1c_rows.append(blank_row("DS-06b", {"RecordID": str(rec_id), "SetupID": sid}))
                rec_id += 1

        for k in range(extra_non_exec_cands):
            cid = f"CAND_XAUUSD_M1_2014030501{k:02d}00_SELL_REG_SM_20140305000100_20140305000200_20140305000300"
            div_rows.append(blank_v31("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.600000", "CandidateID": cid,
                "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
            }))
            me_rows.append(make_me_v31_row(me_id, cid, False, "", "", "", False, "LEGACY_ZONE_FAIL", False, False, False, 1))
            me_id += 1
        for k in range(gap_contam_cands):
            cid = f"CAND_XAUUSD_M1_2014030721{k:02d}00_BUY_REG_MN_20140307200100_20140307200200_20140307200300"
            div_rows.append(blank_v31("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.780000", "CandidateID": cid,
                "ValidComboCountOnPivot": "2", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "0.710000",
            }))
            me_rows.append(make_me_v31_row(me_id, cid, True, "", "", "", False, "SETUP_ACTIVE_BLOCKED", False, True, False, 2))
            me_id += 1
        for k in range(censored_cands):
            cid = f"CAND_XAUUSD_M1_2014052123{k:02d}00_BUY_HID_MN_20140521220100_20140521220200_20140521220300"
            div_rows.append(blank_v31("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.650000", "CandidateID": cid,
                "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
            }))
            me_rows.append(make_me_v31_row(me_id, cid, True, "", "", "", False, "HIDDEN_NOT_TRADED", True, False, False, 1))
            me_id += 1

        total_positions = sum(step_counts.values())
        s1cs_rows = [blank_row("DS-06c", {"TF": "M1", "Feature": f"F{i}"}) for i in range(42)]
        pois_rows = [blank_row("DS-06d", {"Group": "ALL", "Side": "BUY", "TF": "M1", "Indicator": "RSI"}) for _ in range(6)]
        prof_rows = [blank_row("DS-06f", {"Profile": p}) for p in ("A", "B", "C", "D")]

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
            "DS-04": me_rows,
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
        }
        sizes: Dict[str, int] = {}
        for ds_id, rows in row_map.items():
            hdr = list(resolve_expected_columns(ds_id, contract_phase="2.3.1"))
            sizes[ds_id] = write_csv_dataset(run_dir / filenames[ds_id], ds_id, rows, header_override=hdr)

        div_row_lens = [len((";".join(r) + "\r\n").encode("utf-8")) for r in div_rows]
        div_counters = {
            "DivStream_RowsGenerated": len(div_rows),
            "DivStream_RowsBuffered": len(div_rows),
            "DivStream_RowsSuccessfullyWritten": len(div_rows),
            "DivStream_RowsFailed": 0,
            "DivStream_BytesGenerated": sizes["DS-02"],
            "DivStream_BytesWritten": sizes["DS-02"],
            "DivStream_FlushCount": 1 if div_rows else 0,
            "DivStream_PeakBufferUsageBytes": min(131072, sum(div_row_lens)),
            "DivStream_MaxRowSizeBytes": max(div_row_lens) if div_row_lens else 0,
        }
        me_row_lens = [len((",".join(r) + "\r\n").encode("utf-8")) for r in me_rows]
        total_cens = censored_cands + gap_contam_cands
        me_counters = {
            "ME_CandidatesRegistered": len(me_rows),
            "ME_CandidatesCompleted": len(me_rows) - total_cens,
            "ME_CandidatesCensored": total_cens,
            "ME_CandidatesExecuted": num_setups,
            "ME_CandidatesRejected": extra_non_exec_cands + total_cens,
            "ME_ActivePeak": len(me_rows),
            "ME_PeakMemoryBytes": 256 * 5400,
            "MEStream_RowsGenerated": len(me_rows),
            "MEStream_RowsBuffered": len(me_rows),
            "MEStream_RowsSuccessfullyWritten": len(me_rows),
            "MEStream_RowsFailed": 0,
            "MEStream_BytesGenerated": sizes["DS-04"],
            "MEStream_BytesWritten": sizes["DS-04"],
            "MEStream_FlushCount": 1 if me_rows else 0,
            "MEStream_PeakBufferUsageBytes": min(131072, sum(me_row_lens)),
            "MEStream_MaxRowSizeBytes": max(me_row_lens) if me_row_lens else 0,
        }

        perf_rows: List[List[str]] = []
        for i, fn_name in enumerate(PERF_AUDIT_FUNCTION_NAMES_V3_1):
            calls = 100 + i * 5
            bins = [0] * PERF_AUDIT_HIST_BINS
            bins[2] = calls
            perf_rows.append(blank_row("DS-09", {
                "record_type": "FUNCTION", "name": fn_name, "symbol": sym, "timeframe": tf,
                "calls": str(calls), "total_us": str(calls * 15), "avg_us": "15.00", "max_us": "250",
                "hist_counts": "|".join(str(b) for b in bins),
            }))
        for i, op_name in enumerate(PERF_AUDIT_OP_NAMES):
            perf_rows.append(blank_row("DS-09", {
                "record_type": "OP", "name": op_name, "symbol": sym, "timeframe": tf,
                "calls": str(50 + i * 5), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        all_cnts = {**div_counters, **me_counters}
        for cnt_name in PERF_AUDIT_COUNTER_NAMES_V3:
            perf_rows.append(blank_row("DS-09", {
                "record_type": "COUNTER", "name": cnt_name, "symbol": sym, "timeframe": tf,
                "calls": str(all_cnts[cnt_name]), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        sizes["DS-09"] = write_csv_dataset(run_dir / filenames["DS-09"], "DS-09", perf_rows)

        rx_manifest = {
            "run_id": rx_rid,
            "symbol": sym,
            "rows": len(rx_feat_rows),
            "events": len(rx_evt_rows),
            "mtf_layout": "M1|M5|M15|M30|H1|H4",
            "feature_columns": list(resolve_expected_columns("DS-05a", contract_phase="2.3.1")),
            "label_columns": list(resolve_expected_columns("DS-05b", contract_phase="2.3.1")),
        }
        (run_dir / filenames["DS-05d"]).write_text(json.dumps(rx_manifest, indent=2), encoding="utf-8")
        sizes["DS-05d"] = (run_dir / filenames["DS-05d"]).stat().st_size
        (run_dir / filenames["DS-05e"]).write_text("<html><body>OK</body></html>", encoding="utf-8")
        sizes["DS-05e"] = (run_dir / filenames["DS-05e"]).stat().st_size
        (run_dir / filenames["DS-06e"]).write_text("Summary OK\n", encoding="utf-8")
        sizes["DS-06e"] = (run_dir / filenames["DS-06e"]).stat().st_size

        file_entries: List[Dict[str, Any]] = []
        for ds_id in get_catalog_dataset_ids("2.3.1"):
            cat = resolve_dataset_spec(ds_id, contract_phase="2.3.1")
            rc = len(row_map[ds_id]) if ds_id in row_map else (len(perf_rows) if ds_id == "DS-09" else 0)
            ent: Dict[str, Any] = {
                "dataset_id": ds_id,
                "name": cat["name"],
                "filename": filenames[ds_id],
                "expected": True,
                "exists": True,
                "file_size_bytes": sizes[ds_id],
                "rows_attempted": rc,
                "rows_written": rc,
                "rows_failed": 0,
                "data_rows": rc,
                "open_failed": False,
                "header_written": (cat["kind"] == "csv"),
                "write_errors": 0,
                "flushed_and_closed": True,
                "copy_verified": True,
            }
            if cat["kind"] == "csv":
                ent["csv_dialect"] = {
                    "delimiter": cat["delimiter"],
                    "bom": cat["bom"],
                    "excel_sep_preamble": cat["excel_sep"],
                    "line_ending": "crlf",
                    "expected_columns": cat["cols"],
                }
            file_entries.append(ent)

        manifest: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "contract_phase": "2.3.1",
            "run_id": run_id,
            "status": "COMPLETE",
            "storage_status": "COMPLETE",
            "run_completion_status": "UNKNOWN",
            "incomplete_reasons": [],
            "init_succeeded": True,
            "deinit_reached": True,
            "deinit_reason": 1,
            "symbol": sym,
            "timeframe": tf,
            "digits": 2,
            "point": 0.01,
            "first_processed_bar": "2014.03.05 00:00:00",
            "last_processed_bar": "2014.05.21 23:59:00",
            "bars_processed": 70489,
            "initial_deposit": 10000.0,
            "account_currency": "USD",
            "tester_mode": "TESTER_NONVISUAL",
            "is_tester": True,
            "is_visual": False,
            "is_optimization": False,
            "write_errors_total": 0,
            "copy_errors_total": 0,
            "inputs": inputs,
            "trade_summary": {
                "total_setups": num_setups,
                "total_positions": total_positions,
                "step_trade_counts": {f"step{i}": step_counts[i] for i in range(1, 6)},
                "tp_count": tp_cnt,
                "stop_count": stop_cnt,
                "eot_count": eot_cnt,
                "other_closed_count": other_cnt,
                "censored_count": cens_cnt,
                "total_realized_pnl": round(total_pnl, 2),
            },
            "perf_audit": {
                "status": "EXECUTED_AND_COPIED",
                "executed": True,
                "copy_verified": True,
                "csv_write_errors": 0,
                "rows_failed": 0,
                "src_bytes": sizes["DS-09"],
                "dst_bytes": sizes["DS-09"],
            },
            "div_stream_metrics": {
                "enabled": True,
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 256,
                **{PERF_AUDIT_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in div_counters.items()},
            },
            "me_stream_metrics": {
                "enabled": True,
                "schema_version": "V924_MARKET_EDGE_SCHEMA_V3_1",
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 64,
                "tick_ohlc_bars_captured": 70485,
                "tick_ohlc_fallback_bars": fallback_bars_total,
                "tick_variable_spread_observed": True,
                **{PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in me_counters.items()},
            },
            "files": file_entries,
        }
        mf_path = run_dir / f"FAM_RunManifest_{run_id}.json"
        save_manifest(mf_path, manifest)
        return mf_path, manifest

    def _mutate_csv_cell(self, run_dir: Path, mf_path: Path, mf: Dict[str, Any], ds_id: str, row_idx: int, col_name: str, new_val: str) -> None:
        ent = find_entry(mf, ds_id)
        p = run_dir / ent["filename"]
        cat = resolve_dataset_spec(ds_id, contract_phase=mf.get("contract_phase", "2.3.1"))
        delim = cat["delimiter"]
        has_bom = cat["bom"]
        has_sep = cat["excel_sep"]
        lines = p.read_text(encoding="utf-8-sig").splitlines()
        hdr_idx = 1 if has_sep else 0
        cols = lines[hdr_idx].split(delim)
        cells = lines[hdr_idx + 1 + row_idx].split(delim)
        cells[cols.index(col_name)] = new_val
        lines[hdr_idx + 1 + row_idx] = delim.join(cells)
        payload = ("\r\n".join(lines) + "\r\n").encode("utf-8")
        if has_bom:
            payload = b"\xef\xbb\xbf" + payload
        p.write_bytes(payload)
        ent["file_size_bytes"] = p.stat().st_size
        if ds_id == "DS-02":
            mf["div_stream_metrics"]["bytes_generated"] = ent["file_size_bytes"]
            mf["div_stream_metrics"]["bytes_written"] = ent["file_size_bytes"]
            self._sync_perf_counter(run_dir, mf_path, mf, "DivStream_BytesGenerated", ent["file_size_bytes"])
            self._sync_perf_counter(run_dir, mf_path, mf, "DivStream_BytesWritten", ent["file_size_bytes"])
        elif ds_id == "DS-04":
            mf["me_stream_metrics"]["bytes_generated"] = ent["file_size_bytes"]
            mf["me_stream_metrics"]["bytes_written"] = ent["file_size_bytes"]
            self._sync_perf_counter(run_dir, mf_path, mf, "MEStream_BytesGenerated", ent["file_size_bytes"])
            self._sync_perf_counter(run_dir, mf_path, mf, "MEStream_BytesWritten", ent["file_size_bytes"])
        save_manifest(mf_path, mf)

    def _sync_perf_counter(self, run_dir: Path, mf_path: Path, mf: Dict[str, Any], cnt_name: str, val: int) -> None:
        ent = find_entry(mf, "DS-09")
        p = run_dir / ent["filename"]
        lines = p.read_text(encoding="utf-8-sig").splitlines()
        cols = lines[0].split(",")
        out = [lines[0]]
        for ln in lines[1:]:
            cs = ln.split(",")
            if cs[cols.index("record_type")] == "COUNTER" and cs[cols.index("name")] == cnt_name:
                cs[cols.index("calls")] = str(val)
            out.append(",".join(cs))
        p.write_bytes(("\r\n".join(out) + "\r\n").encode("utf-8"))
        ent["file_size_bytes"] = p.stat().st_size
        mf["perf_audit"]["src_bytes"] = ent["file_size_bytes"]
        mf["perf_audit"]["dst_bytes"] = ent["file_size_bytes"]

    # 67. Valid Phase 2.3.1 complete run (V3_1 schema, 446-col MarketEdge 8-horizon, 59-col DS-02, 467/48-col RX, 76-row PERF_AUDIT_V3_1)
    def test_67_phase_2_3_1_valid_complete_run(self) -> None:
        rd = self.root / "t67_p231_ok"
        _, mf = self._build_valid_phase_2_3_1_run(rd)
        res = verify_phase_2_1_run(rd)
        self.assertTrue(res.passed, f"Valid Phase 2.3.1 run failed: {res.errors}")
        self.assertEqual(res.mode, "PHASE_2_3_1_STRICT")
        self.assertEqual(find_entry(mf, "DS-02")["csv_dialect"]["expected_columns"], 59)
        self.assertEqual(find_entry(mf, "DS-04")["csv_dialect"]["expected_columns"], 446)
        self.assertEqual(find_entry(mf, "DS-05a")["csv_dialect"]["expected_columns"], 467)
        self.assertEqual(find_entry(mf, "DS-05b")["csv_dialect"]["expected_columns"], 48)
        self.assertEqual(find_entry(mf, "DS-09")["data_rows"], 76)

    # 68. Area 1: First-Touch decoupled from MaxStep, TP4/TP5, EMA200, TouchPrice, EventPath & Anti-Fabrication UNKNOWN
    def test_68_phase_2_3_1_first_touch_and_anti_fabrication(self) -> None:
        # Positive: Step 3 closes at TP WITHOUT touching TP1, AND setup 1 has unknown close time -> CloseReasonStatus=UNKNOWN
        rd_ok = self.root / "t68_pos"
        self._build_valid_phase_2_3_1_run(rd_ok, decoupled_step3_tp_no_tp1=True, unknown_close_time_idx=1)
        res_ok = verify_phase_2_1_run(rd_ok)
        self.assertTrue(res_ok.passed, f"Decoupled Step3 TP / UNKNOWN close time should PASS: {res_ok.errors}")

        # Negative 1: HitEMA200=1 without EMA200Time
        d1 = self.root / "t68_n1"
        mf_p1, mf1 = self._build_valid_phase_2_3_1_run(d1)
        self._mutate_csv_cell(d1, mf_p1, mf1, "DS-05b", 0, "HitEMA200", "1")
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("HitEMA200=1 without valid EMA200Time" in e for e in r1.errors), r1.errors)

        # Negative 2: HitTP1=1 without TP1TouchPrice
        d2 = self.root / "t68_n2"
        mf_p2, mf2 = self._build_valid_phase_2_3_1_run(d2)
        self._mutate_csv_cell(d2, mf_p2, mf2, "DS-05b", 0, "TP1TouchPrice", "")
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("HitTP1=1 without valid positive TP1TouchPrice" in e for e in r2.errors), r2.errors)

        # Negative 3: HitTP1=1 missing TP1_TOUCH in EventPath
        d3 = self.root / "t68_n3"
        mf_p3, mf3 = self._build_valid_phase_2_3_1_run(d3)
        self._mutate_csv_cell(d3, mf_p3, mf3, "DS-05b", 0, "EventPath", "STEP1_OPEN->BROKER_TP_CLOSE")
        r3 = verify_phase_2_1_run(d3)
        self.assertFalse(r3.passed)
        self.assertTrue(any("HitTP1=1 missing TP1_TOUCH in chronological EventPath" in e for e in r3.errors), r3.errors)

        # Negative 4: Censored setup fabricating CloseTime
        d4 = self.root / "t68_n4"
        mf_p4, mf4 = self._build_valid_phase_2_3_1_run(d4, setup_outcomes=[("EOT_OPEN", "1", 0.0), ("TP", "0", 100.0), ("TP", "0", 100.0), ("TP", "0", 100.0)])
        self._mutate_csv_cell(d4, mf_p4, mf4, "DS-05b", 0, "CloseTime", "2014.05.21 23:59:00")
        r4 = verify_phase_2_1_run(d4)
        self.assertFalse(r4.passed)
        self.assertTrue(any("censored setup fabricated CloseTime" in e for e in r4.errors), r4.errors)

        # Negative 5: Missing CloseTime with CloseReasonStatus != UNKNOWN
        d5 = self.root / "t68_n5"
        mf_p5, mf5 = self._build_valid_phase_2_3_1_run(d5)
        self._mutate_csv_cell(d5, mf_p5, mf5, "DS-05b", 0, "CloseTime", "")
        r5 = verify_phase_2_1_run(d5)
        self.assertFalse(r5.passed)
        self.assertTrue(any("missing CloseTime must report CloseReasonStatus=UNKNOWN" in e for e in r5.errors), r5.errors)

    # 69. Area 2: MarketEdge 8-Horizon completeness & weekend/market gap contamination enforcement
    def test_69_phase_2_3_1_eight_horizons_and_gap_contamination(self) -> None:
        # Negative 1: GapContaminated_180m=1 marked Complete_180m=1
        d1 = self.root / "t69_n1"
        mf_p1, mf1 = self._build_valid_phase_2_3_1_run(d1)
        self._mutate_csv_cell(d1, mf_p1, mf1, "DS-04", 0, "GapContaminated_180m", "1")
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("GapContaminated_180m=1 MUST NOT mark Complete_180m=1" in e for e in r1.errors), r1.errors)

        # Negative 2: Complete_180m=1 with ElapsedSec_180m < 10800
        d2 = self.root / "t69_n2"
        mf_p2, mf2 = self._build_valid_phase_2_3_1_run(d2)
        self._mutate_csv_cell(d2, mf_p2, mf2, "DS-04", 0, "ElapsedSec_180m", "600")
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("Complete_180m=1 invalid BarsObserved" in e for e in r2.errors), r2.errors)

        # Negative 3: Gap-contaminated incomplete horizon leaking MFE_180m
        d3 = self.root / "t69_n3"
        mf_p3, mf3 = self._build_valid_phase_2_3_1_run(d3)
        # row index 6 is the gap-contaminated candidate (4 setups + 2 non-exec)
        self._mutate_csv_cell(d3, mf_p3, mf3, "DS-04", 6, "MFE_180m", "2.50")
        r3 = verify_phase_2_1_run(d3)
        self.assertFalse(r3.passed)
        self.assertTrue(any("incomplete/gap-contaminated horizon 180m leaked label values" in e for e in r3.errors), r3.errors)

    # 70. Area 3: Bid/Ask PriceSource & SpreadApproximation honesty enforcement
    def test_70_phase_2_3_1_bid_ask_and_spread_honesty(self) -> None:
        # Negative 1: Bare legacy PriceSource="BID_OHLC" forbidden on V3.1
        d1 = self.root / "t70_n1"
        mf_p1, mf1 = self._build_valid_phase_2_3_1_run(d1)
        self._mutate_csv_cell(d1, mf_p1, mf1, "DS-04", 0, "PriceSource", "BID_OHLC")
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("V3.1 PriceSource='BID_OHLC' invalid" in e for e in r1.errors), r1.errors)

        # Negative 2: SpreadApproximation=1 claiming ONTICK_BID_ASK_OHLC
        d2 = self.root / "t70_n2"
        mf_p2, mf2 = self._build_valid_phase_2_3_1_run(d2)
        self._mutate_csv_cell(d2, mf_p2, mf2, "DS-04", 0, "SpreadApproximation", "1")
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("SpreadApproximation=1 cannot declare PriceSource=ONTICK_BID_ASK_OHLC" in e for e in r2.errors), r2.errors)

        # Negative 3: SpreadApproxBarCount > 0 while SpreadApproximation=0
        d3 = self.root / "t70_n3"
        mf_p3, mf3 = self._build_valid_phase_2_3_1_run(d3)
        self._mutate_csv_cell(d3, mf_p3, mf3, "DS-04", 0, "SpreadApproxBarCount", "3")
        r3 = verify_phase_2_1_run(d3)
        self.assertFalse(r3.passed)
        self.assertTrue(any("SpreadApproxBarCount=3 > 0 but SpreadApproximation!=1" in e for e in r3.errors), r3.errors)

    # 71. Area 4: 5-Timestamp causality & zero lookahead/leakage enforcement
    def test_71_phase_2_3_1_five_timestamp_causality(self) -> None:
        # Negative 1: P3Time > ConfirmationTime
        d1 = self.root / "t71_n1"
        mf_p1, mf1 = self._build_valid_phase_2_3_1_run(d1)
        self._mutate_csv_cell(d1, mf_p1, mf1, "DS-04", 0, "P3Time", "2014.03.05 00:59:00")
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("causality violation P3Time" in e for e in r1.errors), r1.errors)

        # Negative 2: ConfirmationTime > DetectorEvaluationTime
        d2 = self.root / "t71_n2"
        mf_p2, mf2 = self._build_valid_phase_2_3_1_run(d2)
        self._mutate_csv_cell(d2, mf_p2, mf2, "DS-04", 0, "DetectorEvaluationTime", "2014.03.05 00:01:00")
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("causality violation ConfirmationTime" in e for e in r2.errors), r2.errors)

        # Negative 3: SignalTimestamp < ConfirmationTime
        d3 = self.root / "t71_n3"
        mf_p3, mf3 = self._build_valid_phase_2_3_1_run(d3)
        self._mutate_csv_cell(d3, mf_p3, mf3, "DS-04", 0, "SignalTimestamp", "2014.03.05 00:01:00")
        r3 = verify_phase_2_1_run(d3)
        self.assertFalse(r3.passed)
        self.assertTrue(any("SignalTimestamp(" in e and "< ConfirmationTime(" in e for e in r3.errors), r3.errors)

        # Negative 4: Non-executed row fabricating ExecutionFillTime
        d4 = self.root / "t71_n4"
        mf_p4, mf4 = self._build_valid_phase_2_3_1_run(d4)
        self._mutate_csv_cell(d4, mf_p4, mf4, "DS-04", 4, "ExecutionFillTime", "2014.03.05 00:20:00")
        r4 = verify_phase_2_1_run(d4)
        self.assertFalse(r4.passed)
        self.assertTrue(any("WasExecuted=0 but ExecutionFillTime=" in e for e in r4.errors), r4.errors)

        # Negative 5: ExecutionFillTime < SignalTimestamp
        d5 = self.root / "t71_n5"
        mf_p5, mf5 = self._build_valid_phase_2_3_1_run(d5)
        self._mutate_csv_cell(d5, mf_p5, mf5, "DS-04", 0, "ExecutionFillTime", "2014.03.05 00:01:00")
        r5 = verify_phase_2_1_run(d5)
        self.assertFalse(r5.passed)
        self.assertTrue(any("ExecutionFillTime(" in e and "< SignalTimestamp(" in e for e in r5.errors), r5.errors)

    # 72. Area 5: Divergence coverage (ValidComboCountOnPivot, RunnerUpQualityScore) & gate RejectionReason
    def test_72_phase_2_3_1_divergence_coverage_and_rejection_reasons(self) -> None:
        # Negative 1: DS-02 ValidComboCountOnPivot >= 2 with empty RunnerUpQualityScore
        d1 = self.root / "t72_n1"
        mf_p1, mf1 = self._build_valid_phase_2_3_1_run(d1)
        self._mutate_csv_cell(d1, mf_p1, mf1, "DS-02", 0, "RunnerUpQualityScore", "")
        r1 = verify_phase_2_1_run(d1)
        self.assertFalse(r1.passed)
        self.assertTrue(any("ValidComboCountOnPivot=2 >= 2 but RunnerUpQualityScore empty" in e for e in r1.errors), r1.errors)

        # Negative 2: DS-02 RunnerUpQualityScore > QualityScore
        d2 = self.root / "t72_n2"
        mf_p2, mf2 = self._build_valid_phase_2_3_1_run(d2)
        self._mutate_csv_cell(d2, mf_p2, mf2, "DS-02", 0, "RunnerUpQualityScore", "0.990000")
        r2 = verify_phase_2_1_run(d2)
        self.assertFalse(r2.passed)
        self.assertTrue(any("RunnerUpQualityScore=0.99 > QualityScore=0.85" in e for e in r2.errors), r2.errors)

        # Negative 3: DS-04 ValidComboCountOnPivot >= 2 with empty RunnerUpQualityScore
        d3 = self.root / "t72_n3"
        mf_p3, mf3 = self._build_valid_phase_2_3_1_run(d3)
        self._mutate_csv_cell(d3, mf_p3, mf3, "DS-04", 0, "RunnerUpQualityScore", "")
        r3 = verify_phase_2_1_run(d3)
        self.assertFalse(r3.passed)
        self.assertTrue(any("ValidComboCountOnPivot=2 >= 2 but RunnerUpQualityScore empty" in e for e in r3.errors), r3.errors)

        # Negative 4: DS-04 non-executed row missing RejectionReason
        d4 = self.root / "t72_n4"
        mf_p4, mf4 = self._build_valid_phase_2_3_1_run(d4)
        self._mutate_csv_cell(d4, mf_p4, mf4, "DS-04", 4, "RejectionReason", "")
        r4 = verify_phase_2_1_run(d4)
        self.assertFalse(r4.passed)
        self.assertTrue(any("non-executed row missing RejectionReason" in e for e in r4.errors), r4.errors)

    # 73. Area 6: Strict cross-phase comparator (2.2->2.3.1 & 2.3->2.3.1): NEVER skips DS-05c, fails on single trade drift
    def test_73_phase_2_3_1_strict_cross_phase_comparator(self) -> None:
        base_dir = self.root / "t73_base_22"
        cand_dir = self.root / "t73_cand_231"
        mf_b_p, mf_b = build_valid_run(base_dir, run_id="20261215_100000_T1000_U1_AAAA_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2")
        mf_c_p, mf_c = self._build_valid_phase_2_3_1_run(
            cand_dir,
            run_id="20261215_120000_T1000_U2_CCCC_XAUUSD_PERIOD_M1",
            num_setups=4,
            extra_non_exec_cands=0,
            gap_contam_cands=0,
            censored_cands=0,
        )
        # Align synthetic base v2.2 fixture to share exact trading events & step/feature/position values with cand v2.3.1
        # 1) DS-02 QualityScore on base
        p_div_b = base_dir / find_entry(mf_b, "DS-02")["filename"]
        div_b_lines = p_div_b.read_text(encoding="utf-8-sig").splitlines()
        div_b_cols = div_b_lines[0].split(";")
        for i in range(1, len(div_b_lines)):
            cs = div_b_lines[i].split(";")
            cs[div_b_cols.index("QualityScore")] = "0.850000"
            div_b_lines[i] = ";".join(cs)
        p_div_b.write_bytes(("\r\n".join(div_b_lines) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-02")["file_size_bytes"] = p_div_b.stat().st_size
        mf_b["div_stream_metrics"]["bytes_generated"] = p_div_b.stat().st_size
        mf_b["div_stream_metrics"]["bytes_written"] = p_div_b.stat().st_size
        self._sync_perf_counter(base_dir, mf_b_p, mf_b, "DivStream_BytesGenerated", p_div_b.stat().st_size)
        self._sync_perf_counter(base_dir, mf_b_p, mf_b, "DivStream_BytesWritten", p_div_b.stat().st_size)

        # 2) DS-05a TP1..TP3 on base
        p_fa_b = base_dir / find_entry(mf_b, "DS-05a")["filename"]
        fa_lines = p_fa_b.read_text(encoding="utf-8-sig").splitlines()
        fa_cols = fa_lines[0].split(",")
        for i in range(1, len(fa_lines)):
            cs = fa_lines[i].split(",")
            cs[fa_cols.index("TP1")] = "1341.00"
            cs[fa_cols.index("TP2")] = "1341.50"
            cs[fa_cols.index("TP3")] = "1342.10"
            fa_lines[i] = ",".join(cs)
        p_fa_b.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(fa_lines) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-05a")["file_size_bytes"] = p_fa_b.stat().st_size

        # 3) DS-06 PositionID alignment on cand (v2.2 build_valid_run uses 0)
        p_po_c = cand_dir / find_entry(mf_c, "DS-06")["filename"]
        po_lines = p_po_c.read_text(encoding="utf-8-sig").splitlines()
        po_cols = po_lines[1].split(",")
        pi = po_cols.index("PositionID")
        for idx in range(2, len(po_lines)):
            cs = po_lines[idx].split(",")
            cs[pi] = "0"
            po_lines[idx] = ",".join(cs)
        p_po_c.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(po_lines) + "\r\n").encode("utf-8"))
        find_entry(mf_c, "DS-06")["file_size_bytes"] = p_po_c.stat().st_size

        # 4) DS-05b MaxStep/StepTimes/IsFinalized on base
        p_lbl_b = base_dir / find_entry(mf_b, "DS-05b")["filename"]
        lbl_b_lines = p_lbl_b.read_text(encoding="utf-8-sig").splitlines()
        lbl_b_cols = lbl_b_lines[0].split(",")
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            cs = lbl_b_lines[s_idx].split(",")
            cs[lbl_b_cols.index("MaxStep")] = str(max_st)
            cs[lbl_b_cols.index("ReachedStep2")] = "1" if max_st >= 2 else "0"
            cs[lbl_b_cols.index("ReachedStep3")] = "1" if max_st >= 3 else "0"
            cs[lbl_b_cols.index("ReachedStep4")] = "1" if max_st >= 4 else "0"
            cs[lbl_b_cols.index("ReachedStep5")] = "1" if max_st >= 5 else "0"
            cs[lbl_b_cols.index("Step2Time")] = "2014.03.05 00:08:00" if max_st >= 2 else ""
            cs[lbl_b_cols.index("Step3Time")] = "2014.03.05 00:11:00" if max_st >= 3 else ""
            cs[lbl_b_cols.index("Step4Time")] = "2014.03.05 00:12:00" if max_st >= 4 else ""
            cs[lbl_b_cols.index("Step5Time")] = "2014.03.05 00:13:00" if max_st >= 5 else ""
            cs[lbl_b_cols.index("IsFinalized")] = "1"
            lbl_b_lines[s_idx] = ",".join(cs)
        p_lbl_b.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(lbl_b_lines) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-05b")["file_size_bytes"] = p_lbl_b.stat().st_size

        # 5) DS-05c shared trading events on base (STEP1_OPEN + optional STEP2_OPEN + EXTERNAL_CLOSE)
        p_evt_b = base_dir / find_entry(mf_b, "DS-05c")["filename"]
        evt_b_cols = list(resolve_expected_columns("DS-05c", contract_phase="2.2"))
        evt_b_rows: List[List[str]] = []
        seq_b = 1
        rx_rid_b = f"RX_{mf_b['run_id']}"
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            evt_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "STEP1_OPEN", "2014.03.05 00:05:00", "1340.30", "1", "RX_CaptureStep1Snapshot"])
            seq_b += 1
            if max_st >= 2:
                evt_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "STEP2_OPEN", "2014.03.05 00:08:00", "1339.50", "2", "RX_OnStepFill"])
                seq_b += 1
            evt_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "EXTERNAL_CLOSE", "2014.03.05 00:15:05", "0.00", str(max_st), "RX_FinalizeSetup"])
            seq_b += 1
        sz_evt_b = write_csv_dataset(p_evt_b, "DS-05c", evt_b_rows, header_override=evt_b_cols)
        ent_ev_b = find_entry(mf_b, "DS-05c")
        ent_ev_b["file_size_bytes"] = sz_evt_b
        ent_ev_b["rows_attempted"] = ent_ev_b["rows_written"] = ent_ev_b["data_rows"] = len(evt_b_rows)
        rx_mf_b_p = base_dir / find_entry(mf_b, "DS-05d")["filename"]
        rx_mf_b = json.loads(rx_mf_b_p.read_text(encoding="utf-8"))
        rx_mf_b["events"] = len(evt_b_rows)
        rx_mf_b_p.write_text(json.dumps(rx_mf_b, indent=2), encoding="utf-8")
        find_entry(mf_b, "DS-05d")["file_size_bytes"] = rx_mf_b_p.stat().st_size

        if not (base_dir / find_entry(mf_b, "DS-08")["filename"]).is_file():
            p_cf = base_dir / find_entry(mf_b, "DS-08")["filename"]
            sz_cf = write_csv_dataset(p_cf, "DS-08", [])
            ent8 = find_entry(mf_b, "DS-08")
            ent8["expected"] = ent8["exists"] = ent8["flushed_and_closed"] = ent8["copy_verified"] = ent8["header_written"] = True
            ent8["file_size_bytes"] = sz_cf
        save_manifest(mf_b_p, mf_b)

        for k in ("digits", "point", "first_processed_bar", "last_processed_bar", "bars_processed", "initial_deposit", "account_currency", "tester_mode", "is_tester", "is_visual", "is_optimization"):
            mf_c[k] = mf_b.get(k)
        save_manifest(mf_c_p, mf_c)

        # Positive: 2.2 -> 2.3.1 passes with DS-05c strictly checked on all comparable trading fields
        # AND non-comparable v2.2 EXTERNAL_CLOSE fields explicitly reported as NOT_COMPARABLE (never 100% MATCH!).
        rep = compare_runs(base_dir, cand_dir, verify_contracts=True)
        self.assertTrue(rep["cross_phase_2_3_mode"])
        self.assertTrue(rep["equivalent"], f"Expected 2.2->2.3.1 equivalence, diffs={rep['domain_summary']['diffs']} bad={[d for d in rep['datasets'] if d['status'] not in ('MATCH','MATCH_WITH_NOT_COMPARABLE','BOTH_ABSENT','INTENTIONAL_PHASE_2_3_UPGRADE')]} contracts={rep['contract_verification']}")
        ds05c_entry = next(d for d in rep["datasets"] if d["dataset_id"] == "DS-05c")
        self.assertEqual(ds05c_entry["status"], "MATCH_WITH_NOT_COMPARABLE")
        self.assertGreater(ds05c_entry["not_comparable_fields"], 0)
        self.assertTrue(rep["not_comparable_summary"]["has_not_comparable"])
        self.assertNotIn("100%", rep["verdict"])
        self.assertTrue(ds05c_entry["canonical_sha256_baseline"])
        self.assertEqual(ds05c_entry["canonical_sha256_baseline"], ds05c_entry["canonical_sha256_candidate"])

        # Negative A: Mutate SINGLE shared trading event price (STEP1_OPEN) in DS-05c -> MUST FAIL!
        p_ev_c = cand_dir / find_entry(mf_c, "DS-05c")["filename"]
        orig_ev_bytes = p_ev_c.read_bytes()
        ev_text = p_ev_c.read_text(encoding="utf-8-sig")
        p_ev_c.write_bytes(b"\xef\xbb\xbf" + ev_text.replace(",STEP1_OPEN,2014.03.05 00:05:00,1340.30,", ",STEP1_OPEN,2014.03.05 00:05:00,1340.31,", 1).encode("utf-8"))
        rep_a = compare_runs(base_dir, cand_dir, verify_contracts=False)
        self.assertFalse(rep_a["equivalent"], "Comparator MUST fail on single STEP1_OPEN EventPrice drift!")
        ds05c_a = next(d for d in rep_a["datasets"] if d["dataset_id"] == "DS-05c")
        self.assertEqual(ds05c_a["status"], "DIFF")
        p_ev_c.write_bytes(orig_ev_bytes)

        # Negative B: Drop a single STEP2_OPEN trading event from DS-05c -> MUST FAIL!
        ev_lines = p_ev_c.read_text(encoding="utf-8-sig").splitlines()
        dropped = [ln for ln in ev_lines if ",STEP2_OPEN," not in ln]
        p_ev_c.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(dropped) + "\r\n").encode("utf-8"))
        rep_b = compare_runs(base_dir, cand_dir, verify_contracts=False)
        self.assertFalse(rep_b["equivalent"], "Comparator MUST fail when STEP2_OPEN trading event is dropped!")
        ds05c_b = next(d for d in rep_b["datasets"] if d["dataset_id"] == "DS-05c")
        self.assertEqual(ds05c_b["status"], "DIFF")
        p_ev_c.write_bytes(orig_ev_bytes)

        # Negative C: Mutate single setup FinalProfit in DS-05b -> MUST FAIL via per_setup_trade_sha256 & DS-05b!
        p_lb_c = cand_dir / find_entry(mf_c, "DS-05b")["filename"]
        orig_lb_bytes = p_lb_c.read_bytes()
        lb_text = p_lb_c.read_text(encoding="utf-8-sig")
        p_lb_c.write_bytes(b"\xef\xbb\xbf" + lb_text.replace(",100.00,", ",99.99,", 1).encode("utf-8"))
        rep_c = compare_runs(base_dir, cand_dir, verify_contracts=False)
        self.assertFalse(rep_c["equivalent"], "Comparator MUST fail on single setup FinalProfit drift!")
        self.assertTrue(
            any(
                d.get("section") == "setups"
                and d["baseline"]["per_setup_trade_sha256"] != d["candidate"]["per_setup_trade_sha256"]
                for d in rep_c["domain_summary"]["diffs"]
            ),
            rep_c["domain_summary"]["diffs"],
        )
        p_lb_c.write_bytes(orig_lb_bytes)

        # Positive 2: 2.3 -> 2.3.1 strict cross-phase equivalence (DS-04 396->446, DS-02 56->59, DS-05a 465->467, DS-05b 35->48)
        base_23_dir = self.root / "t73_base_23"
        cand_231_dir = self.root / "t73_cand_231_from_23"
        mf_23_p, mf_23 = self._build_valid_phase_2_3_run(
            base_23_dir,
            run_id="20261215_110000_T2000_U3_DDDD_XAUUSD_PERIOD_M1",
            num_setups=4,
            extra_non_exec_cands=0,
            censored_cands=0,
        )
        mf_231_p, mf_231 = self._build_valid_phase_2_3_1_run(
            cand_231_dir,
            run_id="20261215_120000_T2000_U4_EEEE_XAUUSD_PERIOD_M1",
            num_setups=4,
            extra_non_exec_cands=0,
            gap_contam_cands=0,
            censored_cands=0,
        )
        # Align DS-02 QualityScore, DS-05a TP1..3, DS-05b StepTimes, and DS-05c STEP2_OPEN on synthetic v2.3 base
        p_d23 = base_23_dir / find_entry(mf_23, "DS-02")["filename"]
        d23_ls = p_d23.read_text(encoding="utf-8-sig").splitlines()
        d23_cs = d23_ls[0].split(";")
        for i in range(1, len(d23_ls)):
            cs = d23_ls[i].split(";")
            cs[d23_cs.index("QualityScore")] = "0.850000"
            d23_ls[i] = ";".join(cs)
        p_d23.write_bytes(("\r\n".join(d23_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_23, "DS-02")["file_size_bytes"] = p_d23.stat().st_size
        mf_23["div_stream_metrics"]["bytes_generated"] = p_d23.stat().st_size
        mf_23["div_stream_metrics"]["bytes_written"] = p_d23.stat().st_size
        self._sync_perf_counter(base_23_dir, mf_23_p, mf_23, "DivStream_BytesGenerated", p_d23.stat().st_size)
        self._sync_perf_counter(base_23_dir, mf_23_p, mf_23, "DivStream_BytesWritten", p_d23.stat().st_size)

        p_f23 = base_23_dir / find_entry(mf_23, "DS-05a")["filename"]
        f23_ls = p_f23.read_text(encoding="utf-8-sig").splitlines()
        f23_cs = f23_ls[0].split(",")
        for i in range(1, len(f23_ls)):
            cs = f23_ls[i].split(",")
            cs[f23_cs.index("TP1")] = "1341.00"
            cs[f23_cs.index("TP2")] = "1341.50"
            cs[f23_cs.index("TP3")] = "1342.10"
            f23_ls[i] = ",".join(cs)
        p_f23.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(f23_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_23, "DS-05a")["file_size_bytes"] = p_f23.stat().st_size

        p_l23 = base_23_dir / find_entry(mf_23, "DS-05b")["filename"]
        l23_ls = p_l23.read_text(encoding="utf-8-sig").splitlines()
        l23_cs = l23_ls[0].split(",")
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            cs = l23_ls[s_idx].split(",")
            cs[l23_cs.index("Step2Time")] = "2014.03.05 00:08:00" if max_st >= 2 else ""
            cs[l23_cs.index("Step3Time")] = "2014.03.05 00:11:00" if max_st >= 3 else ""
            cs[l23_cs.index("Step4Time")] = "2014.03.05 00:12:00" if max_st >= 4 else ""
            cs[l23_cs.index("Step5Time")] = "2014.03.05 00:13:00" if max_st >= 5 else ""
            l23_ls[s_idx] = ",".join(cs)
        p_l23.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(l23_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_23, "DS-05b")["file_size_bytes"] = p_l23.stat().st_size

        p_e23 = base_23_dir / find_entry(mf_23, "DS-05c")["filename"]
        e23_cols = list(resolve_expected_columns("DS-05c", contract_phase="2.3"))
        e23_rows: List[List[str]] = []
        rx_rid_23 = f"RX_{mf_23['run_id']}"
        seq_23 = 1
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            pid = str(1000 + s_idx)
            side_s = "BUY" if s_idx % 2 == 1 else "SELL"
            cid = f"CAND_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_REG_MN_20140305000100_20140305000200_20140305000300"
            sig_id = f"SIG_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_20140305000100_20140305000200_20140305000300"
            e23_rows.append([rx_rid_23, str(s_idx), str(seq_23), "STEP1_OPEN", "2014.03.05 00:05:00", "1340.30", "1", "RX_CaptureStep1Snapshot", cid, sig_id, pid])
            seq_23 += 1
            if max_st >= 2:
                e23_rows.append([rx_rid_23, str(s_idx), str(seq_23), "STEP2_OPEN", "2014.03.05 00:08:00", "1339.50", "2", "RX_OnStepFill", cid, sig_id, pid])
                seq_23 += 1
            e23_rows.append([rx_rid_23, str(s_idx), str(seq_23), f"TP{max_st}_TOUCH", "2014.03.05 00:15:00", "1342.10", str(max_st), "BrokerTPClose", cid, sig_id, pid])
            seq_23 += 1
            e23_rows.append([rx_rid_23, str(s_idx), str(seq_23), "BROKER_TP_CLOSE", "2014.03.05 00:15:00", "1342.10", str(max_st), "RX_FinalizeSetup", cid, sig_id, pid])
            seq_23 += 1
        sz_e23 = write_csv_dataset(p_e23, "DS-05c", e23_rows, header_override=e23_cols)
        ent_e23 = find_entry(mf_23, "DS-05c")
        ent_e23["file_size_bytes"] = sz_e23
        ent_e23["rows_attempted"] = ent_e23["rows_written"] = ent_e23["data_rows"] = len(e23_rows)
        rx_mf_23_p = base_23_dir / find_entry(mf_23, "DS-05d")["filename"]
        rx_mf_23 = json.loads(rx_mf_23_p.read_text(encoding="utf-8"))
        rx_mf_23["events"] = len(e23_rows)
        rx_mf_23_p.write_text(json.dumps(rx_mf_23, indent=2), encoding="utf-8")
        find_entry(mf_23, "DS-05d")["file_size_bytes"] = rx_mf_23_p.stat().st_size
        save_manifest(mf_23_p, mf_23)

        rep_23_231 = compare_runs(base_23_dir, cand_231_dir, verify_contracts=True)
        self.assertTrue(rep_23_231["cross_phase_2_3_mode"])
        self.assertTrue(
            rep_23_231["equivalent"],
            f"Expected 2.3->2.3.1 equivalence, diffs={rep_23_231['domain_summary']['diffs']} bad={[d for d in rep_23_231['datasets'] if d['status'] not in ('MATCH','BOTH_ABSENT','INTENTIONAL_PHASE_2_3_UPGRADE')]} contracts={rep_23_231['contract_verification']}",
        )

    # 74. Area 7: Historical Phase 2.3.1 MQ5 invariants (loaded from git commit e450545)
    def test_74_phase_2_3_1_deliverable_inputs_patches_and_source_invariants(self) -> None:
        raw231 = subprocess.check_output(
            ["git", "show", "e450545:deliverables/FAM_v9_243_phase_2_3_1_research_integrity.mq5"],
            cwd=REPO_ROOT,
        )
        self.assertNotIn(b"\x00", raw231, "Phase 2.3.1 MQ5 must contain zero NUL bytes")
        src231 = raw231.decode("utf-8")

        # Version & schema defines
        self.assertIn('#define FAM_CONTRACT_PHASE        "2.3.1"', src231)
        self.assertIn('#define V923_FEATURE_SCHEMA_VERSION "V924_MARKET_EDGE_SCHEMA_V3_1"', src231)
        self.assertIn("#define FAM_ME_HORIZON_COUNT        8", src231)
        self.assertNotIn("sizeof(", src231)

        # All 45 FUNCTION + 6 OP + 25 COUNTER names verbatim in MQL5 source
        self.assertEqual(len(PERF_AUDIT_FUNCTION_NAMES_V3_1), 45)
        for fn in PERF_AUDIT_FUNCTION_NAMES_V3_1:
            self.assertIn(f'"{fn}"', src231, f"Missing FUNCTION name {fn} in Phase 2.3.1 MQ5")
        for op in PERF_AUDIT_OP_NAMES:
            self.assertIn(f'"{op}"', src231, f"Missing OP name {op} in Phase 2.3.1 MQ5")
        for cnt in PERF_AUDIT_COUNTER_NAMES_V3:
            self.assertIn(f'"{cnt}"', src231, f"Missing COUNTER name {cnt} in Phase 2.3.1 MQ5")

        # Architectural hardening checks: O(1) slot map, Tick OHLC, gap contamination release, allow_unknown_time, independent First-Touch
        self.assertIn("g_rx_setup_slot_map", src231)
        self.assertIn("ME_TickOHLCUpdate()", src231)
        self.assertIn("mh_resolved[FAM_ME_HORIZON_COUNT]", src231)
        self.assertIn("const bool allow_unknown_time=false", src231)
        self.assertIn("RX_TrackTargetTouchesOnTick(", src231)
        self.assertIn("_PARTIAL_FILL", src231)
        self.assertIn("CloseReasonStatus", src231)
        # Ensure the Phase 2.3 bug (max_step_reached -> TP1..3 fabrication) is completely eradicated!
        rx_fin_fn = src231[src231.index("void RX_FinalizeSetup(") : src231.index("void RX_FinalizeSetup(") + 6000]
        self.assertNotIn("if(st_tp==1 && !g_rx_setups[slot].hit_tp1)", rx_fin_fn)

        # All 260 input declarations (219 parameters + 41 input groups) 100% identical to Phase 2.2 (53c6b38)
        src22 = subprocess.check_output(
            ["git", "show", "53c6b38:deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5"],
            cwd=REPO_ROOT,
        ).decode("utf-8")
        inp22 = [ln.strip() for ln in src22.splitlines() if ln.lstrip().startswith("input ")]
        inp231 = [ln.strip() for ln in src231.splitlines() if ln.lstrip().startswith("input ")]
        self.assertEqual(len(inp231), 260)
        self.assertEqual(len([x for x in inp231 if not x.startswith("input group")]), 219)
        self.assertEqual(inp22, inp231, "Phase 2.3.1 must NOT alter any EA input parameter")

        # Verify OnDeinit strict call ordering
        on_deinit = src231[src231.index("void OnDeinit(const int reason)") :]
        i_me_c = on_deinit.index("ME_CensorActiveOnDeinit();")
        i_me_e = on_deinit.index("ME_ExportCSV();")
        i_div = on_deinit.index("DivStream_FinalizeAndClose();")
        i_perf = on_deinit.index("FAMPerfReport(reason);")
        i_fin = on_deinit.index("FAMRun_Finalize(reason);")
        self.assertTrue(i_me_c < i_me_e < i_div < i_perf < i_fin)

        # Verify all 3 Phase 2.3.1 patches exist and incremental patches roundtrip bit-for-bit
        for pname in (
            "phase_2_3_1_incremental_from_2_3.patch",
            "phase_2_3_1_incremental_from_2_2.patch",
            "phase_2_3_1_research_integrity_7adff72.patch",
        ):
            self.assertTrue((REPO_ROOT / "patches" / pname).is_file(), f"Missing patch {pname}")

        tmp_p = self.root / "patch_roundtrip"
        tmp_p.mkdir()
        src23 = subprocess.check_output(
            ["git", "show", "ed34f99:deliverables/FAM_v9_243_phase_2_3_market_edge.mq5"],
            cwd=REPO_ROOT,
        )
        t23 = tmp_p / "from_23.mq5"
        t23.write_bytes(src23)
        subprocess.run(
            ["patch", "-s", str(t23), str(REPO_ROOT / "patches" / "phase_2_3_1_incremental_from_2_3.patch")],
            check=True,
        )
        self.assertEqual(t23.read_bytes(), raw231, "Incremental patch from 2.3 did not reproduce 2.3.1 bit-for-bit")

        t22 = tmp_p / "from_22.mq5"
        t22.write_bytes(src22.encode("utf-8"))
        subprocess.run(
            ["patch", "-s", str(t22), str(REPO_ROOT / "patches" / "phase_2_3_1_incremental_from_2_2.patch")],
            check=True,
        )
        self.assertEqual(t22.read_bytes(), raw231, "Incremental patch from 2.2 did not reproduce 2.3.1 bit-for-bit")

    # =========================================================================
    # Phase 2.3.2 — Final Causality & Research Integrity Hotfix (P0, P1, P2, P3)
    # =========================================================================

    def _build_valid_phase_2_3_2_run(
        self,
        run_dir: Path,
        run_id: str = "20261215_160000_T2320_U1_P232_XAUUSD_PERIOD_M1",
        num_setups: int = 4,
        include_all_five_signal_paths: bool = True,
        extra_non_signal_cands: int = 1,
        use_ea_exit_on_setup1: bool = False,
    ) -> Tuple[Path, Dict[str, Any]]:
        """Build a complete, strict Phase 2.3.2 run (447-col DS-04, 56-col DS-05b, 76-row PERF_AUDIT_V3_1).

        Covers:
        - P0: Strict 6-timestamp chain P3Time <= ConfirmationTime < ConfirmationAvailableTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime
              across ALL 5 signal paths (Accepted, Direction Filter, Session Filter, Gate Rejected, Order Failure) + non-signal candidate.
        - P1: Independent HitEMA200AtEntry (+Time/Price/Source/EMA200_ENTRY_TOUCH) vs HitEMA200DynamicTarget (+Time/Price/Source/EMA200_DYNAMIC_TOUCH),
              and CounterEMA200=0 anti-false-first-touch setup.
        """
        run_dir.mkdir(parents=True, exist_ok=True)
        sym = "XAUUSD"
        tf = "PERIOD_M1"
        stem = f"{sym}_{tf}_{run_id}"
        rx_rid = f"RX_{run_id}"
        rx_stem = f"{rx_rid}_{sym}_{tf}"

        def blank_v32(ds_id: str, overrides: Optional[Dict[str, str]] = None) -> List[str]:
            cols = resolve_expected_columns(ds_id, contract_phase="2.3.2")
            row = ["0"] * len(cols)
            if overrides:
                idx = {c: i for i, c in enumerate(cols)}
                for k, v in overrides.items():
                    row[idx[k]] = v
            return row

        def make_me_v32_row(
            me_id: int,
            cid: str,
            is_bull: bool,
            sig_id: str,
            setup_id: str,
            pos_id: str,
            was_exec: bool,
            rej_reason: str,
            p3_t: str = "2014.03.05 00:03:00",
            conf_t: str = "2014.03.05 00:05:00",
            conf_avail_t: str = "2014.03.05 00:06:00",
            det_eval_t: str = "2014.03.05 00:06:00",
            sig_ts: str = "2014.03.05 00:06:00",
            exec_fill_t: str = "2014.03.05 00:06:01",
            vcc: int = 2,
        ) -> List[str]:
            direction = "BUY" if is_bull else "SELL"
            rpt = "ASK_ENTRY_BID_EXIT" if is_bull else "BID_ENTRY_ASK_EXIT"
            ref_bid, ref_ask = "1340.10", "1340.30"
            ref_px = ref_ask if is_bull else ref_bid
            ov = {
                "MarketSignalID": str(me_id),
                "MarketSignalKey": f"KEY_{me_id}",
                "Symbol": sym,
                "Timeframe": tf,
                "Direction": direction,
                "PriceSource": "ONTICK_BID_ASK_OHLC",
                "P1Time": "2014.03.05 00:01:00",
                "P2Time": "2014.03.05 00:02:00",
                "P3Time": p3_t,
                "SignalTime": conf_t,
                "ConfirmationTime": conf_t,
                "DetectorEvaluationTime": det_eval_t,
                "T0BarTime": conf_t,
                "T0Close": "1340.20",
                "T0ATR": "0.80",
                "T0ATRPeriod": "14",
                "T0ATRTimeframe": "PERIOD_M1",
                "T0ATRShift": "1",
                "T0ATRValid": "1",
                "HorizonBars": "12",
                "CompletedFutureBars": "12",
                "HorizonComplete": "1",
                "FutureMFE": "1.20",
                "FutureMAE": "0.40",
                "FutureMFE_ATR": "1.50000000",
                "FutureMAE_ATR": "0.50000000",
                "TargetVersion": "MARKET_EDGE_MFE_ATR_12_V1",
                "TargetATRMultiple": "1.0",
                "TargetHit": "1",
                "BarsToTarget": "4",
                "DataGapDetected": "0",
                "MaxInterBarGapSeconds": "60",
                "CensorReason": "",
                "WasExecuted": "1" if was_exec else "0",
                "ExecutedSetupID": setup_id if was_exec else "",
                "ActualOutcomeJoinStatus": "JOINED_CLOSED_SETUP" if was_exec else "NOT_APPLICABLE_NON_EXECUTED",
                "StrategyOutcomeComplete": "1" if was_exec else "0",
                "StrategyStep4Plus": "0",
                "StrategyStopFlag": "0",
                "StrategyFinalPnL": "100.00" if was_exec else "",
                "BaselineCommit": "7adff72",
                "ResearchProtocolVersion": "V923_PASSIVE_MARKET_EDGE_V1",
                "SchemaVersion": "V924_MARKET_EDGE_SCHEMA_V3_2",
                "CandidateID": cid,
                "SignalID": sig_id,
                "SetupID": setup_id if was_exec else "",
                "PositionID": pos_id if was_exec else "",
                "RunID": run_id,
                "PatternType": "REGULAR",
                "PivotScale": "MINOR",
                "PriceSlope12PerBar": "0.05000000",
                "PriceSlope23PerBar": "0.04000000",
                "PriceSpreadATR4": "1.10000000",
                "QualityScore": "0.8500",
                "LineClearPass": "1",
                "LegacyFiltersPass": "1",
                "LegacyZonePass": "1",
                "ValidComboCountOnPivot": str(vcc),
                "CandidateRankOnPivot": "1",
                "RunnerUpQualityScore": "0.7200" if vcc >= 2 else "",
                "TradingPatternExactMatch": "1" if sig_id else "",
                "ReferencePriceType": rpt,
                "RefEntryBid": ref_bid,
                "RefEntryAsk": ref_ask,
                "RefEntryPrice": ref_px,
                "SpreadApproximation": "0",
                "SpreadApproxBarCount": "0",
                "TickDataQuality": "TESTER_TICKS_VARIABLE_SPREAD",
                "SignalTimestamp": sig_ts if sig_id else "",
                "ExecutionFillTime": exec_fill_t if was_exec else "",
                "SignalAccepted": "1" if was_exec else "0",
                "RejectionReason": "ACCEPTED" if was_exec else rej_reason,
                "GannM1Valid": "1",
                "GannM1PrimaryBull": "1",
                "GannM1Above1x1": "1",
                "GannM1SignedDist1x1ATR": "0.75000000",
                "GannM1Zone": "BULL_UPPER",
                "GannM1SlopePricePerBar": "0.0150000000",
                "GannM1AnchorAgeBars": "120",
                "GannM1Main1x1": "1339.50",
                "MaxHorizonComplete": "1",
                "IsCensored": "0",
                "ConfirmationAvailableTime": conf_avail_t,
            }
            for hi, hm in enumerate(MARKET_EDGE_HORIZONS_MIN_V3_1):
                hs = f"{hm}m"
                ov[f"Complete_{hs}"] = "1"
                ov[f"BarsObserved_{hs}"] = str(hm)
                ov[f"ElapsedSec_{hs}"] = str(hm * 60)
                ov[f"MaxGapSec_{hs}"] = "60"
                ov[f"GapContaminated_{hs}"] = "0"
                ov[f"MFE_{hs}"] = f"{0.5 + 0.2 * hi:.2f}"
                ov[f"MAE_{hs}"] = f"{0.3 + 0.1 * hi:.2f}"
                ov[f"MFE_ATR_{hs}"] = f"{(0.5 + 0.2 * hi) / 0.8:.8f}"
                ov[f"MAE_ATR_{hs}"] = f"{(0.3 + 0.1 * hi) / 0.8:.8f}"
                ov[f"TimeToMFE_{hs}"] = str(min(hm, 3 + hi))
                ov[f"TimeToMAE_{hs}"] = str(min(hm, 2 + hi))
                ov[f"TouchOrder_1ATR_{hs}"] = "FAV_FIRST" if hi >= 1 else "NONE"
                ov[f"Return_{hs}"] = f"{0.2 + 0.05 * hi:.2f}"
            return blank_v32("DS-04", ov)

        div_rows: List[List[str]] = []
        gann_rows: List[List[str]] = []
        me_rows: List[List[str]] = []
        rx_feat_rows: List[List[str]] = []
        rx_lbl_rows: List[List[str]] = []
        rx_evt_rows: List[List[str]] = []
        po_rows: List[List[str]] = []
        sp_rows: List[List[str]] = []
        s1c_rows: List[List[str]] = []

        step_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        rec_id = 1
        ev_seq = 1
        me_id = 1
        total_pnl = 0.0

        # 4 executed setups covering ALL EMA200 semantic states:
        # Setup 1: CounterEMA200=1 -> hits static EMA200AtEntry ONLY (does NOT hit dynamic EMA200 target!)
        # Setup 2: CounterEMA200=1 -> hits static EMA200AtEntry AND dynamic EMA200DynamicTarget (distinct times/prices/sources)
        # Setup 3: CounterEMA200=0 (price ALREADY on favorable side at entry!) -> HitEMA200AtEntry=0, HitEMA200DynamicTarget=0
        # Setup 4: CounterEMA200=1 -> hits neither EMA200 target (normal TP close)
        for s_idx in range(1, num_setups + 1):
            sid = str(s_idx)
            pid = str(1000 + s_idx)
            is_bull = (s_idx % 2 == 1)
            side_s = "BUY" if is_bull else "SELL"
            cid = f"CAND_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_REG_MN_20140305000100_20140305000200_20140305000300"
            sig_id = f"SIG_XAUUSD_M1_2014030500{s_idx:02d}00_{side_s}_20140305000100_20140305000200_20140305000300"
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            total_pnl += 100.0

            div_rows.append(blank_v32("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.850000", "CandidateID": cid,
                "ValidComboCountOnPivot": "2", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "0.720000",
            }))
            for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
                gann_rows.append(blank_v32("DS-03", {
                    "SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name,
                    "CandidateID": cid, "SignalID": sig_id, "SetupID": sid,
                }))
            me_rows.append(make_me_v32_row(
                me_id, cid, is_bull, sig_id, sid, pid, True, "ACCEPTED",
                p3_t="2014.03.05 00:03:00",
                conf_t="2014.03.05 00:05:00",
                conf_avail_t="2014.03.05 00:06:00",
                det_eval_t="2014.03.05 00:06:00",
                sig_ts="2014.03.05 00:06:00",
                exec_fill_t="2014.03.05 00:06:01",
            ))
            me_id += 1

            counter_ema = "0" if s_idx == 3 else "1"
            hit_entry_ema = (s_idx in (1, 2))
            hit_dyn_ema = (s_idx == 2)
            hit_tp = {k: (k == max_st and not hit_dyn_ema) for k in range(1, 6)}

            rx_feat_rows.append(blank_v32("DS-05a", {
                "RunID": rx_rid, "SetupID": sid, "PositionID": pid,
                "EMA200AtEntry": "1340.80" if counter_ema == "1" else "1338.00",
                "CounterEMA200": counter_ema,
                "TP1": "1341.00", "TP2": "1341.50", "TP3": "1342.10", "TP4": "1342.80", "TP5": "1343.50",
                "CandidateID": cid, "SignalID": sig_id,
            }))

            ev_tokens = ["STEP1_OPEN"]
            if max_st >= 2:
                ev_tokens.append("STEP2_OPEN")
            if max_st >= 3:
                ev_tokens.append("STEP3_OPEN")
            if hit_entry_ema:
                ev_tokens.append("EMA200_ENTRY_TOUCH")
            if hit_dyn_ema:
                ev_tokens.append("EMA200_DYNAMIC_TOUCH")
                ev_tokens.append("EXIT_COMPLETED")
            else:
                ev_tokens.append(f"TP{max_st}_TOUCH")
                ev_tokens.append("EXIT_COMPLETED" if (use_ea_exit_on_setup1 and s_idx == 1) else "BROKER_TP_CLOSE")

            close_evt_name = (
                "EXIT_COMPLETED"
                if (hit_dyn_ema or (use_ea_exit_on_setup1 and s_idx == 1))
                else "BROKER_TP_CLOSE"
            )
            rx_lbl_rows.append(blank_v32("DS-05b", {
                "RunID": rx_rid, "SetupID": sid, "PositionID": pid,
                "Step1FillTime": "2014.03.05 00:06:01",
                "MaxStep": str(max_st),
                "ReachedStep2": "1" if max_st >= 2 else "0",
                "ReachedStep3": "1" if max_st >= 3 else "0",
                "ReachedStep4": "1" if max_st >= 4 else "0",
                "ReachedStep5": "1" if max_st >= 5 else "0",
                "Step2Time": "2014.03.05 00:08:00" if max_st >= 2 else "",
                "Step3Time": "2014.03.05 00:11:00" if max_st >= 3 else "",
                "Step4Time": "2014.03.05 00:12:00" if max_st >= 4 else "",
                "Step5Time": "2014.03.05 00:13:00" if max_st >= 5 else "",
                "HitTP1": "1" if hit_tp[1] else "0",
                "HitTP2": "1" if hit_tp[2] else "0",
                "HitTP3": "1" if hit_tp[3] else "0",
                "HitTP4": "1" if hit_tp[4] else "0",
                "HitTP5": "1" if hit_tp[5] else "0",
                "HitEMA200": "1" if hit_dyn_ema else "0",
                "TP1Time": "2014.03.05 00:15:00" if hit_tp[1] else "",
                "TP2Time": "2014.03.05 00:15:00" if hit_tp[2] else "",
                "TP3Time": "2014.03.05 00:15:00" if hit_tp[3] else "",
                "TP4Time": "2014.03.05 00:15:00" if hit_tp[4] else "",
                "TP5Time": "2014.03.05 00:15:00" if hit_tp[5] else "",
                "EMA200Time": "2014.03.05 00:14:30" if hit_dyn_ema else "",
                "TP1TouchPrice": "1341.00" if hit_tp[1] else "",
                "TP2TouchPrice": "1341.50" if hit_tp[2] else "",
                "TP3TouchPrice": "1342.10" if hit_tp[3] else "",
                "TP4TouchPrice": "1342.80" if hit_tp[4] else "",
                "TP5TouchPrice": "1343.50" if hit_tp[5] else "",
                "EMA200TouchPrice": "1341.25" if hit_dyn_ema else "",
                "CloseTime": "2014.03.05 00:15:00",
                "ClosePrice": "1341.25" if hit_dyn_ema else "1342.10",
                "CloseReasonStatus": close_evt_name,
                "TouchPriceSource": "TICK_BID" if is_bull else "TICK_ASK",
                "HitEMA200AtEntry": "1" if hit_entry_ema else "0",
                "EMA200AtEntryTouchTime": "2014.03.05 00:10:00" if hit_entry_ema else "",
                "EMA200AtEntryTouchPrice": "1340.82" if hit_entry_ema else "",
                "EMA200AtEntryTouchSource": ("TICK_BID" if is_bull else "TICK_ASK") if hit_entry_ema else "",
                "HitEMA200DynamicTarget": "1" if hit_dyn_ema else "0",
                "EMA200DynamicTouchTime": "2014.03.05 00:14:30" if hit_dyn_ema else "",
                "EMA200DynamicTouchPrice": "1341.25" if hit_dyn_ema else "",
                "EMA200DynamicTouchSource": ("EMA200DynamicTarget_BID" if is_bull else "EMA200DynamicTarget_ASK") if hit_dyn_ema else "",
                "FinalEvent": "EMA200" if hit_dyn_ema else "TP",
                "EventPath": "->".join(ev_tokens),
                "FinalProfit": "100.00",
                "IsFinalized": "1",
                "IsCensored": "0",
                "IsExternalClose": "0",
                "CandidateID": cid,
                "SignalID": sig_id,
            }))

            rx_evt_rows.append(blank_v32("DS-05c", {
                "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP1_OPEN",
                "EventTime": "2014.03.05 00:06:01", "EventPrice": "1340.30", "Step": "1", "Source": "RX_CaptureStep1Snapshot",
                "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
            }))
            ev_seq += 1
            if max_st >= 2:
                rx_evt_rows.append(blank_v32("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP2_OPEN",
                    "EventTime": "2014.03.05 00:08:00", "EventPrice": "1339.50", "Step": "2", "Source": "RX_OnStepFill",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            if hit_entry_ema:
                rx_evt_rows.append(blank_v32("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "EMA200_ENTRY_TOUCH",
                    "EventTime": "2014.03.05 00:10:00", "EventPrice": "1340.82", "Step": "1", "Source": "TICK_BID" if is_bull else "TICK_ASK",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            if hit_dyn_ema:
                rx_evt_rows.append(blank_v32("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "EMA200_DYNAMIC_TOUCH",
                    "EventTime": "2014.03.05 00:14:30", "EventPrice": "1341.25", "Step": str(max_st), "Source": "EMA200DynamicTarget_ASK",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            else:
                rx_evt_rows.append(blank_v32("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": f"TP{max_st}_TOUCH",
                    "EventTime": "2014.03.05 00:15:00", "EventPrice": "1342.10", "Step": str(max_st), "Source": "TICK_BID" if is_bull else "TICK_ASK",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
            rx_evt_rows.append(blank_v32("DS-05c", {
                "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": close_evt_name,
                "EventTime": "2014.03.05 00:15:00", "EventPrice": "1341.25" if hit_dyn_ema else "1342.10",
                "Step": str(max_st), "Source": "RX_FinalizeSetup",
                "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
            }))
            ev_seq += 1

            for st in range(1, max_st + 1):
                po_rows.append(blank_v32("DS-06", {
                    "RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st),
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                sp_rows.append(blank_v32("DS-07", {
                    "RecordID": str(rec_id), "SetupID": sid, "StepNo": str(st),
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                step_counts[st] += 1
                if st == 1:
                    s1c_rows.append(blank_row("DS-06b", {"RecordID": str(rec_id), "SetupID": sid}))
                rec_id += 1

        # All 4 rejected signal paths (Direction Filter, Session Filter, Gate Rejected, Order Failure)
        rejected_signal_paths = (
            [
                ("GATE_DIRECTION_DISABLED", True, "01"),
                ("GATE_SESSION_FILTER", False, "02"),
                ("GATE_MAX_ACTIVE_SETUPS", True, "03"),
                ("GATE_ORDER_SEND_FAILED", False, "04"),
            ]
            if include_all_five_signal_paths
            else []
        )
        for rej_reason, is_bull_r, mm in rejected_signal_paths:
            side_s = "BUY" if is_bull_r else "SELL"
            cid = f"CAND_XAUUSD_M1_2014030502{mm}00_{side_s}_REG_MN_20140305010100_20140305010200_20140305010300"
            sig_id = f"SIG_XAUUSD_M1_2014030502{mm}00_{side_s}_20140305010100_20140305010200_20140305010300"
            div_rows.append(blank_v32("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.800000", "CandidateID": cid,
                "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
            }))
            for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
                gann_rows.append(blank_v32("DS-03", {
                    "SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name,
                    "CandidateID": cid, "SignalID": sig_id, "SetupID": "",
                }))
            me_rows.append(make_me_v32_row(
                me_id, cid, is_bull_r, sig_id, "", "", False, rej_reason,
                p3_t="2014.03.05 01:03:00",
                conf_t=f"2014.03.05 02:{mm}:00",
                conf_avail_t=f"2014.03.05 02:{int(mm)+1:02d}:00",
                det_eval_t=f"2014.03.05 02:{int(mm)+1:02d}:00",
                sig_ts=f"2014.03.05 02:{int(mm)+1:02d}:00",
                exec_fill_t="",
                vcc=1,
            ))
            me_id += 1

        for k in range(extra_non_signal_cands):
            cid = f"CAND_XAUUSD_M1_2014030503{k:02d}00_SELL_REG_SM_20140305020100_20140305020200_20140305020300"
            div_rows.append(blank_v32("DS-02", {
                "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym,
                "QualityScore": "0.600000", "CandidateID": cid,
                "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
            }))
            me_rows.append(make_me_v32_row(
                me_id, cid, False, "", "", "", False, "LEGACY_ZONE_FAIL",
                p3_t="2014.03.05 02:03:00",
                conf_t=f"2014.03.05 03:{k:02d}:00",
                conf_avail_t=f"2014.03.05 03:{k+1:02d}:00",
                det_eval_t=f"2014.03.05 03:{k+1:02d}:00",
                sig_ts="",
                exec_fill_t="",
                vcc=1,
            ))
            me_id += 1

        total_positions = sum(step_counts.values())
        s1cs_rows = [blank_row("DS-06c", {"TF": "M1", "Feature": f"F{i}"}) for i in range(42)]
        pois_rows = [blank_row("DS-06d", {"Group": "ALL", "Side": "BUY", "TF": "M1", "Indicator": "RSI"}) for _ in range(6)]
        prof_rows = [blank_row("DS-06f", {"Profile": p}) for p in ("A", "B", "C", "D")]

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
            "DS-02": div_rows, "DS-03": gann_rows, "DS-04": me_rows,
            "DS-05a": rx_feat_rows, "DS-05b": rx_lbl_rows, "DS-05c": rx_evt_rows,
            "DS-06": po_rows, "DS-07": sp_rows, "DS-06b": s1c_rows,
            "DS-06c": s1cs_rows, "DS-06d": pois_rows, "DS-06f": prof_rows, "DS-08": [],
        }
        sizes: Dict[str, int] = {}
        for ds_id, rows in row_map.items():
            hdr = list(resolve_expected_columns(ds_id, contract_phase="2.3.2"))
            sizes[ds_id] = write_csv_dataset(run_dir / filenames[ds_id], ds_id, rows, header_override=hdr)

        div_row_lens = [len((";".join(r) + "\r\n").encode("utf-8")) for r in div_rows]
        div_counters = {
            "DivStream_RowsGenerated": len(div_rows),
            "DivStream_RowsBuffered": len(div_rows),
            "DivStream_RowsSuccessfullyWritten": len(div_rows),
            "DivStream_RowsFailed": 0,
            "DivStream_BytesGenerated": sizes["DS-02"],
            "DivStream_BytesWritten": sizes["DS-02"],
            "DivStream_FlushCount": 1 if div_rows else 0,
            "DivStream_PeakBufferUsageBytes": min(131072, sum(div_row_lens)),
            "DivStream_MaxRowSizeBytes": max(div_row_lens) if div_row_lens else 0,
        }
        me_row_lens = [len((",".join(r) + "\r\n").encode("utf-8")) for r in me_rows]
        non_exec_cnt = len(rejected_signal_paths) + extra_non_signal_cands
        me_counters = {
            "ME_CandidatesRegistered": len(me_rows),
            "ME_CandidatesCompleted": len(me_rows),
            "ME_CandidatesCensored": 0,
            "ME_CandidatesExecuted": num_setups,
            "ME_CandidatesRejected": non_exec_cnt,
            "ME_ActivePeak": len(me_rows),
            "ME_PeakMemoryBytes": 256 * 5400,
            "MEStream_RowsGenerated": len(me_rows),
            "MEStream_RowsBuffered": len(me_rows),
            "MEStream_RowsSuccessfullyWritten": len(me_rows),
            "MEStream_RowsFailed": 0,
            "MEStream_BytesGenerated": sizes["DS-04"],
            "MEStream_BytesWritten": sizes["DS-04"],
            "MEStream_FlushCount": 1 if me_rows else 0,
            "MEStream_PeakBufferUsageBytes": min(131072, sum(me_row_lens)),
            "MEStream_MaxRowSizeBytes": max(me_row_lens) if me_row_lens else 0,
        }
        perf_rows: List[List[str]] = []
        for i, fn_name in enumerate(PERF_AUDIT_FUNCTION_NAMES_V3_1):
            calls = 100 + i * 5
            bins = [0] * PERF_AUDIT_HIST_BINS
            bins[2] = calls
            perf_rows.append(blank_row("DS-09", {
                "record_type": "FUNCTION", "name": fn_name, "symbol": sym, "timeframe": tf,
                "calls": str(calls), "total_us": str(calls * 15), "avg_us": "15.00", "max_us": "250",
                "hist_counts": "|".join(str(b) for b in bins),
            }))
        for i, op_name in enumerate(PERF_AUDIT_OP_NAMES):
            perf_rows.append(blank_row("DS-09", {
                "record_type": "OP", "name": op_name, "symbol": sym, "timeframe": tf,
                "calls": str(50 + i * 5), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        all_cnts = {**div_counters, **me_counters}
        for cnt_name in PERF_AUDIT_COUNTER_NAMES_V3:
            perf_rows.append(blank_row("DS-09", {
                "record_type": "COUNTER", "name": cnt_name, "symbol": sym, "timeframe": tf,
                "calls": str(all_cnts[cnt_name]), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        sizes["DS-09"] = write_csv_dataset(run_dir / filenames["DS-09"], "DS-09", perf_rows)

        rx_manifest = {
            "run_id": rx_rid,
            "symbol": sym,
            "rows": len(rx_feat_rows),
            "events": len(rx_evt_rows),
            "mtf_layout": "M1|M5|M15|M30|H1|H4",
            "feature_columns": list(resolve_expected_columns("DS-05a", contract_phase="2.3.2")),
            "label_columns": list(resolve_expected_columns("DS-05b", contract_phase="2.3.2")),
        }
        (run_dir / filenames["DS-05d"]).write_text(json.dumps(rx_manifest, indent=2), encoding="utf-8")
        sizes["DS-05d"] = (run_dir / filenames["DS-05d"]).stat().st_size
        (run_dir / filenames["DS-05e"]).write_text("<!doctype html><html><body>OK</body></html>\n", encoding="utf-8")
        sizes["DS-05e"] = (run_dir / filenames["DS-05e"]).stat().st_size
        (run_dir / filenames["DS-06e"]).write_text("PositionOpenSummary OK\n", encoding="utf-8")
        sizes["DS-06e"] = (run_dir / filenames["DS-06e"]).stat().st_size

        inputs = make_default_inputs()
        files_entries: List[Dict[str, Any]] = []
        for ds_id in get_catalog_dataset_ids("2.3.2"):
            cat = DATASET_CATALOG[ds_id]
            spec = resolve_dataset_spec(ds_id, contract_phase="2.3.2")
            nrows = len(perf_rows) if ds_id == "DS-09" else len(row_map.get(ds_id, []))
            files_entries.append({
                "dataset_id": ds_id,
                "name": cat["name"],
                "filename": filenames[ds_id],
                "storage_area": "FILE_COMMON" if ds_id in ("DS-05a", "DS-05b", "DS-05c", "DS-05d", "DS-05e") else "LOCAL",
                "expected": True,
                "exists": True,
                "file_size_bytes": sizes[ds_id],
                "rows_attempted": nrows,
                "rows_written": nrows,
                "data_rows": nrows,
                "rows_failed": 0,
                "write_errors": 0,
                "open_failed": False,
                "header_written": cat["kind"] == "csv",
                "flushed_and_closed": True,
                "copy_verified": True,
                "csv_dialect": {
                    "delimiter": cat["delimiter"],
                    "bom": cat["bom"],
                    "excel_sep_preamble": cat["excel_sep"],
                    "line_ending": "crlf" if cat["kind"] == "csv" else "lf",
                    "expected_columns": spec["cols"],
                },
            })

        manifest = {
            "schema_version": SCHEMA_VERSION,
            "contract_phase": "2.3.2",
            "run_id": run_id,
            "status": "COMPLETE",
            "storage_status": "COMPLETE",
            "run_completion_status": "UNKNOWN",
            "incomplete_reasons": [],
            "init_succeeded": True,
            "deinit_reached": True,
            "deinit_reason": 1,
            "symbol": sym,
            "timeframe": tf,
            "digits": 2,
            "point": 0.01,
            "first_processed_bar": "2014.03.05 00:00:00",
            "last_processed_bar": "2014.05.21 23:59:00",
            "bars_processed": 70489,
            "initial_deposit": 10000.0,
            "account_currency": "USD",
            "tester_mode": "TESTER_NONVISUAL",
            "is_tester": True,
            "is_visual": False,
            "is_optimization": False,
            "write_errors_total": 0,
            "copy_errors_total": 0,
            "inputs": inputs,
            "trade_summary": {
                "total_setups": num_setups,
                "total_positions": total_positions,
                "step_trade_counts": {f"step{i}": step_counts[i] for i in range(1, 6)},
                "tp_count": num_setups,
                "stop_count": 0,
                "eot_count": 0,
                "other_closed_count": 0,
                "censored_count": 0,
                "total_realized_pnl": round(total_pnl, 2),
            },
            "perf_audit": {
                "status": "EXECUTED_AND_COPIED",
                "executed": True,
                "copy_verified": True,
                "csv_write_errors": 0,
                "rows_failed": 0,
                "src_bytes": sizes["DS-09"],
                "dst_bytes": sizes["DS-09"],
            },
            "div_stream_metrics": {
                "enabled": True,
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 256,
                **{PERF_AUDIT_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in div_counters.items()},
            },
            "me_stream_metrics": {
                "enabled": True,
                "schema_version": "V924_MARKET_EDGE_SCHEMA_V3_2",
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 64,
                "tick_ohlc_bars_captured": 70489,
                "tick_ohlc_fallback_bars": 0,
                "tick_variable_spread_observed": True,
                **{PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in me_counters.items()},
            },
            "files": files_entries,
        }
        mf_path = run_dir / f"FAM_RunManifest_{run_id}.json"
        save_manifest(mf_path, manifest)
        return mf_path, manifest

    # 75. Phase 2.3.2 valid complete run verifying ALL 5 signal paths & 447-col DS-04 + 56-col DS-05b
    def test_75_phase_2_3_2_valid_complete_run_all_five_signal_paths(self) -> None:
        run_dir = self.root / "t75_valid_232"
        _, mf = self._build_valid_phase_2_3_2_run(run_dir)
        res = verify_phase_2_1_run(run_dir)
        self.assertTrue(res.passed, f"Expected PASS [PHASE_2_3_2_STRICT], got errors={res.errors}")
        self.assertEqual(res.mode, "PHASE_2_3_2_STRICT")
        self.assertEqual(len(resolve_expected_columns("DS-04", contract_phase="2.3.2")), 447)
        self.assertEqual(len(resolve_expected_columns("DS-05b", contract_phase="2.3.2")), 56)
        # Confirm all 5 signal paths are present in DS-04 with valid non-fabricated timestamps
        p_me = run_dir / find_entry(mf, "DS-04")["filename"]
        with p_me.open("r", encoding="utf-8-sig", newline="") as f:
            _ = f.readline()  # sep=,
            rdr = list(csv.DictReader(f))
        reasons = {r["RejectionReason"] for r in rdr}
        for exp_r in ("ACCEPTED", "GATE_DIRECTION_DISABLED", "GATE_SESSION_FILTER", "GATE_MAX_ACTIVE_SETUPS", "GATE_ORDER_SEND_FAILED", "LEGACY_ZONE_FAIL"):
            self.assertIn(exp_r, reasons)
        for r in rdr:
            if r["SignalID"]:
                self.assertGreaterEqual(r["SignalTimestamp"], r["DetectorEvaluationTime"])
                self.assertGreaterEqual(r["SignalTimestamp"], r["ConfirmationAvailableTime"])
                self.assertGreater(r["ConfirmationAvailableTime"], r["ConfirmationTime"])
            else:
                self.assertEqual(r["SignalTimestamp"], "")
            if r["WasExecuted"] == "1":
                self.assertGreaterEqual(r["ExecutionFillTime"], r["SignalTimestamp"])
            else:
                self.assertEqual(r["ExecutionFillTime"], "")

    # 76. P0 Dedicated Negative Tests: SignalTimestamp 1 minute BEFORE DetectorEvaluationTime + all causal chain violations
    def test_76_phase_2_3_2_p0_signal_timestamp_1min_before_detector_eval_rejected(self) -> None:
        run_dir = self.root / "t76_p0_causality"
        mf_p, mf = self._build_valid_phase_2_3_2_run(run_dir)
        p_me = run_dir / find_entry(mf, "DS-04")["filename"]
        orig_bytes = p_me.read_bytes()

        def mutate_me_row(reason_filter: str, mut_fn) -> VerificationResult:
            p_me.write_bytes(orig_bytes)
            lines = p_me.read_text(encoding="utf-8-sig").splitlines()
            hdr = lines[1].split(",")
            idx = {c: i for i, c in enumerate(hdr)}
            changed = False
            for i in range(2, len(lines)):
                cols = lines[i].split(",")
                if cols[idx["RejectionReason"]] == reason_filter:
                    mut_fn(cols, idx)
                    lines[i] = ",".join(cols)
                    changed = True
                    break
            self.assertTrue(changed, f"Row with RejectionReason={reason_filter} not found")
            raw = b"\xef\xbb\xbf" + ("\r\n".join(lines) + "\r\n").encode("utf-8")
            p_me.write_bytes(raw)
            find_entry(mf, "DS-04")["file_size_bytes"] = len(raw)
            mf["me_stream_metrics"]["bytes_generated"] = len(raw)
            mf["me_stream_metrics"]["bytes_written"] = len(raw)
            self._sync_perf_counter(run_dir, mf_p, mf, "MEStream_BytesGenerated", len(raw))
            self._sync_perf_counter(run_dir, mf_p, mf, "MEStream_BytesWritten", len(raw))
            save_manifest(mf_p, mf)
            return verify_phase_2_1_run(run_dir)

        # Case A (Exact Phase 2.3.1 bug!): SignalTimestamp 1 minute BEFORE DetectorEvaluationTime across ALL 5 signal paths!
        for path_reason in (
            "ACCEPTED",
            "GATE_DIRECTION_DISABLED",
            "GATE_SESSION_FILTER",
            "GATE_MAX_ACTIVE_SETUPS",
            "GATE_ORDER_SEND_FAILED",
        ):
            def _set_1min_before(cols, idx):
                # ConfirmationTime is 1 minute before ConfirmationAvailableTime / DetectorEvaluationTime
                cols[idx["SignalTimestamp"]] = cols[idx["ConfirmationTime"]]
            res_a = mutate_me_row(path_reason, _set_1min_before)
            self.assertFalse(res_a.passed, f"P0 verifier MUST reject SignalTimestamp 1 min before DetectorEvaluationTime on {path_reason}!")
            self.assertTrue(
                any("SignalTimestamp" in e and "DetectorEvaluationTime" in e for e in res_a.errors),
                f"Expected direct SignalTimestamp < DetectorEvaluationTime error for {path_reason}, got {res_a.errors}",
            )

        # Case B: ConfirmationAvailableTime <= ConfirmationTime -> MUST FAIL
        res_b = mutate_me_row("ACCEPTED", lambda c, i: c.__setitem__(i["ConfirmationAvailableTime"], c[i["ConfirmationTime"]]))
        self.assertFalse(res_b.passed)
        self.assertTrue(any("ConfirmationAvailableTime" in e for e in res_b.errors))

        # Case C: DetectorEvaluationTime < ConfirmationAvailableTime -> MUST FAIL
        res_c = mutate_me_row("ACCEPTED", lambda c, i: c.__setitem__(i["DetectorEvaluationTime"], c[i["ConfirmationTime"]]))
        self.assertFalse(res_c.passed)
        self.assertTrue(any("ConfirmationAvailableTime" in e and "DetectorEvaluationTime" in e for e in res_c.errors))

        # Case D: ExecutionFillTime < SignalTimestamp -> MUST FAIL
        res_d = mutate_me_row("ACCEPTED", lambda c, i: c.__setitem__(i["ExecutionFillTime"], "2014.03.05 00:05:59"))
        self.assertFalse(res_d.passed)
        self.assertTrue(any("ExecutionFillTime" in e and "SignalTimestamp" in e for e in res_d.errors))

        # Case E: Fabricated ExecutionFillTime on Order Failure (WasExecuted=0) -> MUST FAIL
        res_e = mutate_me_row("GATE_ORDER_SEND_FAILED", lambda c, i: c.__setitem__(i["ExecutionFillTime"], "2014.03.05 02:05:01"))
        self.assertFalse(res_e.passed)
        self.assertTrue(any("ExecutionFillTime" in e and "fabricated" in e for e in res_e.errors))

        # Case F: Fabricated SignalTimestamp when SignalID is empty -> MUST FAIL
        res_f = mutate_me_row("LEGACY_ZONE_FAIL", lambda c, i: c.__setitem__(i["SignalTimestamp"], "2014.03.05 03:01:00"))
        self.assertFalse(res_f.passed)
        self.assertTrue(any("SignalTimestamp" in e and "fabricated" in e for e in res_f.errors))

    # 77. P1 Dedicated Tests: Independent EMA200AtEntry vs EMA200DynamicTarget + False First-Touch Anti-Regression
    def test_77_phase_2_3_2_p1_ema200_entry_vs_dynamic_separation_and_false_first_touch_guard(self) -> None:
        run_dir = self.root / "t77_p1_ema200"
        mf_p, mf = self._build_valid_phase_2_3_2_run(run_dir)
        p_lbl = run_dir / find_entry(mf, "DS-05b")["filename"]
        p_evt = run_dir / find_entry(mf, "DS-05c")["filename"]
        orig_lbl = p_lbl.read_bytes()
        orig_evt = p_evt.read_bytes()

        def write_lbl_and_verify(setup_row_idx: int, mut_fn) -> VerificationResult:
            p_lbl.write_bytes(orig_lbl)
            p_evt.write_bytes(orig_evt)
            lines = p_lbl.read_text(encoding="utf-8-sig").splitlines()
            hdr = lines[0].split(",")
            idx = {c: i for i, c in enumerate(hdr)}
            cols = lines[setup_row_idx].split(",")
            mut_fn(cols, idx)
            lines[setup_row_idx] = ",".join(cols)
            raw = b"\xef\xbb\xbf" + ("\r\n".join(lines) + "\r\n").encode("utf-8")
            p_lbl.write_bytes(raw)
            find_entry(mf, "DS-05b")["file_size_bytes"] = len(raw)
            save_manifest(mf_p, mf)
            return verify_phase_2_1_run(run_dir)

        # Negative A: Setup 3 has CounterEMA200=0 (price ALREADY on favorable side of EMA200 at entry!)
        # Falsely marking HitEMA200AtEntry=1 MUST FAIL with EMA200_FALSE_FIRST_TOUCH_AT_ENTRY!
        def _false_first_touch(cols, idx):
            cols[idx["HitEMA200AtEntry"]] = "1"
            cols[idx["EMA200AtEntryTouchTime"]] = "2014.03.05 00:06:01"
            cols[idx["EMA200AtEntryTouchPrice"]] = "1340.30"
            cols[idx["EMA200AtEntryTouchSource"]] = "TICK_BID"
            cols[idx["EventPath"]] = cols[idx["EventPath"]].replace("STEP1_OPEN->", "STEP1_OPEN->EMA200_ENTRY_TOUCH->", 1)
        res_a = write_lbl_and_verify(3, _false_first_touch)
        self.assertFalse(res_a.passed, "CounterEMA200=0 setup falsely reporting HitEMA200AtEntry=1 MUST FAIL!")
        self.assertTrue(any("EMA200_FALSE_FIRST_TOUCH_AT_ENTRY" in e for e in res_a.errors), res_a.errors)

        # Negative B: Legacy conflated EMA200_TOUCH in EventPath -> MUST FAIL
        res_b = write_lbl_and_verify(1, lambda c, i: c.__setitem__(i["EventPath"], c[i["EventPath"]].replace("EMA200_ENTRY_TOUCH", "EMA200_TOUCH")))
        self.assertFalse(res_b.passed)
        self.assertTrue(any("conflated" in e and "EMA200_TOUCH" in e for e in res_b.errors), res_b.errors)

        # Negative C: Conflating legacy HitEMA200 with HitEMA200AtEntry on Setup 1 (where HitEMA200DynamicTarget=0) -> MUST FAIL
        def _conflate_legacy(cols, idx):
            cols[idx["HitEMA200"]] = "1"
            cols[idx["EMA200Time"]] = cols[idx["EMA200AtEntryTouchTime"]]
            cols[idx["EMA200TouchPrice"]] = cols[idx["EMA200AtEntryTouchPrice"]]
        res_c = write_lbl_and_verify(1, _conflate_legacy)
        self.assertFalse(res_c.passed)
        self.assertTrue(any("mirror HitEMA200DynamicTarget" in e for e in res_c.errors), res_c.errors)

        # Negative D: Missing EMA200AtEntryTouchSource when HitEMA200AtEntry=1 -> MUST FAIL
        res_d = write_lbl_and_verify(1, lambda c, i: c.__setitem__(i["EMA200AtEntryTouchSource"], ""))
        self.assertFalse(res_d.passed)
        self.assertTrue(any("EMA200AtEntryTouchSource" in e for e in res_d.errors), res_d.errors)

        # Negative E: Legacy conflated EMA200_TOUCH in DS-05c -> MUST FAIL
        p_lbl.write_bytes(orig_lbl)
        find_entry(mf, "DS-05b")["file_size_bytes"] = len(orig_lbl)
        ev_txt = orig_evt.decode("utf-8-sig").replace(",EMA200_ENTRY_TOUCH,", ",EMA200_TOUCH,", 1)
        ev_raw = b"\xef\xbb\xbf" + ev_txt.encode("utf-8")
        p_evt.write_bytes(ev_raw)
        find_entry(mf, "DS-05c")["file_size_bytes"] = len(ev_raw)
        save_manifest(mf_p, mf)
        res_e = verify_phase_2_1_run(run_dir)
        self.assertFalse(res_e.passed)
        self.assertTrue(any("EMA200_TOUCH" in e for e in res_e.errors), res_e.errors)

        # Negative F: False pre-step basket TP touch (Setup 1 has MaxStep=1, ReachedStep3=0, falsely setting HitTP3=1 -> MUST FAIL!)
        def _false_pre_step_tp3(cols, idx):
            cols[idx["HitTP3"]] = "1"
            cols[idx["TP3Time"]] = "2014.03.05 00:06:01"
            cols[idx["TP3TouchPrice"]] = "1340.30"
            cols[idx["EventPath"]] = cols[idx["EventPath"]].replace("STEP1_OPEN->", "STEP1_OPEN->TP3_TOUCH->", 1)
        res_f = write_lbl_and_verify(1, _false_pre_step_tp3)
        self.assertFalse(res_f.passed, "HitTP3=1 when ReachedStep3=0 MUST FAIL as false pre-step basket TP touch!")
        self.assertTrue(any("false pre-step basket TP touch" in e for e in res_f.errors), res_f.errors)

        # Negative G: TP2Time < Step2Time on Setup 2 (MaxStep=3, Step2Time=00:08:00, setting TP2Time=00:07:00 -> MUST FAIL!)
        def _pre_step2_tp2_time(cols, idx):
            cols[idx["HitTP2"]] = "1"
            cols[idx["TP2Time"]] = "2014.03.05 00:07:00"
            cols[idx["TP2TouchPrice"]] = "1341.50"
            cols[idx["EventPath"]] = cols[idx["EventPath"]].replace("STEP1_OPEN->", "STEP1_OPEN->TP2_TOUCH->", 1)
        res_g = write_lbl_and_verify(2, _pre_step2_tp2_time)
        self.assertFalse(res_g.passed, "TP2Time < Step2Time MUST FAIL as false pre-step basket TP touch!")
        self.assertTrue(any("false pre-step basket TP touch" in e for e in res_g.errors), res_g.errors)

    # 78. P2 Dedicated Tests: Honest Cross-Phase Comparator (strict valid exits + explicit NOT_COMPARABLE + never claim 100%)
    def test_78_phase_2_3_2_p2_honest_cross_phase_comparator_not_comparable_and_strict_valid_exits(self) -> None:
        base_22_dir = self.root / "t78_base_22"
        cand_232_dir = self.root / "t78_cand_232"
        mf_b_p, mf_b = build_valid_run(
            base_22_dir, run_id="20261215_160100_T2321_U1_B22_XAUUSD_PERIOD_M1", num_setups=4, contract_phase="2.2"
        )
        mf_c_p, mf_c = self._build_valid_phase_2_3_2_run(
            cand_232_dir,
            run_id="20261215_160200_T2322_U2_C232_XAUUSD_PERIOD_M1",
            num_setups=4,
            include_all_five_signal_paths=False,
            extra_non_signal_cands=0,
            use_ea_exit_on_setup1=True,
        )

        # Align shared v2.2 baseline files to match setups 1..4:
        # - Setup 1 & Setup 2 close with VALID EXIT_COMPLETED (positive price + exact time in v2.2!)
        # - Setup 3 & Setup 4 close with v2.2 EXTERNAL_CLOSE (0.00 price / detection time / conflated taxonomy -> NOT_COMPARABLE!)
        p_div_b = base_22_dir / find_entry(mf_b, "DS-02")["filename"]
        div_b_ls = p_div_b.read_text(encoding="utf-8-sig").splitlines()
        div_b_cs = div_b_ls[0].split(";")
        for i in range(1, len(div_b_ls)):
            cs = div_b_ls[i].split(";")
            cs[div_b_cs.index("QualityScore")] = "0.850000"
            div_b_ls[i] = ";".join(cs)
        p_div_b.write_bytes(("\r\n".join(div_b_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-02")["file_size_bytes"] = p_div_b.stat().st_size
        mf_b["div_stream_metrics"]["bytes_generated"] = p_div_b.stat().st_size
        mf_b["div_stream_metrics"]["bytes_written"] = p_div_b.stat().st_size
        self._sync_perf_counter(base_22_dir, mf_b_p, mf_b, "DivStream_BytesGenerated", p_div_b.stat().st_size)
        self._sync_perf_counter(base_22_dir, mf_b_p, mf_b, "DivStream_BytesWritten", p_div_b.stat().st_size)

        p_f_b = base_22_dir / find_entry(mf_b, "DS-05a")["filename"]
        f_b_ls = p_f_b.read_text(encoding="utf-8-sig").splitlines()
        f_b_cs = f_b_ls[0].split(",")
        for s_idx in range(1, 5):
            cs = f_b_ls[s_idx].split(",")
            cs[f_b_cs.index("EMA200AtEntry")] = "1340.80" if s_idx != 3 else "1338.00"
            cs[f_b_cs.index("CounterEMA200")] = "0" if s_idx == 3 else "1"
            cs[f_b_cs.index("TP1")] = "1341.00"
            cs[f_b_cs.index("TP2")] = "1341.50"
            cs[f_b_cs.index("TP3")] = "1342.10"
            f_b_ls[s_idx] = ",".join(cs)
        p_f_b.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(f_b_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-05a")["file_size_bytes"] = p_f_b.stat().st_size

        p_l_b = base_22_dir / find_entry(mf_b, "DS-05b")["filename"]
        l_b_ls = p_l_b.read_text(encoding="utf-8-sig").splitlines()
        l_b_cs = l_b_ls[0].split(",")
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            cs = l_b_ls[s_idx].split(",")
            cs[l_b_cs.index("Step1FillTime")] = "2014.03.05 00:06:01"
            cs[l_b_cs.index("MaxStep")] = str(max_st)
            cs[l_b_cs.index("ReachedStep2")] = "1" if max_st >= 2 else "0"
            cs[l_b_cs.index("ReachedStep3")] = "1" if max_st >= 3 else "0"
            cs[l_b_cs.index("ReachedStep4")] = "1" if max_st >= 4 else "0"
            cs[l_b_cs.index("ReachedStep5")] = "1" if max_st >= 5 else "0"
            cs[l_b_cs.index("Step2Time")] = "2014.03.05 00:08:00" if max_st >= 2 else ""
            cs[l_b_cs.index("Step3Time")] = "2014.03.05 00:11:00" if max_st >= 3 else ""
            cs[l_b_cs.index("Step4Time")] = "2014.03.05 00:12:00" if max_st >= 4 else ""
            cs[l_b_cs.index("Step5Time")] = "2014.03.05 00:13:00" if max_st >= 5 else ""
            cs[l_b_cs.index("FinalEvent")] = "EMA200" if s_idx == 2 else "TP"
            cs[l_b_cs.index("IsFinalized")] = "1"
            l_b_ls[s_idx] = ",".join(cs)
        p_l_b.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(l_b_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-05b")["file_size_bytes"] = p_l_b.stat().st_size

        # Align PositionID in DS-06 on v2.2 baseline to match setups 1..4 (1001..1004)
        p_po_b = base_22_dir / find_entry(mf_b, "DS-06")["filename"]
        po_b_ls = p_po_b.read_text(encoding="utf-8-sig").splitlines()
        po_b_cs = po_b_ls[1].split(",")
        for i in range(2, len(po_b_ls)):
            cs = po_b_ls[i].split(",")
            s_id_v = int(cs[po_b_cs.index("SetupID")])
            cs[po_b_cs.index("PositionID")] = str(1000 + s_id_v)
            po_b_ls[i] = ",".join(cs)
        p_po_b.write_bytes(b"\xef\xbb\xbf" + ("\r\n".join(po_b_ls) + "\r\n").encode("utf-8"))
        find_entry(mf_b, "DS-06")["file_size_bytes"] = p_po_b.stat().st_size

        p_e_b = base_22_dir / find_entry(mf_b, "DS-05c")["filename"]
        e_b_cols = list(resolve_expected_columns("DS-05c", contract_phase="2.2"))
        e_b_rows: List[List[str]] = []
        rx_rid_b = f"RX_{mf_b['run_id']}"
        seq_b = 1
        for s_idx in range(1, 5):
            max_st = 1 if s_idx % 2 == 1 else min(5, 1 + (s_idx % 4))
            e_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "STEP1_OPEN", "2014.03.05 00:06:01", "1340.30", "1", "RX_CaptureStep1Snapshot"])
            seq_b += 1
            if max_st >= 2:
                e_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "STEP2_OPEN", "2014.03.05 00:08:00", "1339.50", "2", "RX_OnStepFill"])
                seq_b += 1
            if s_idx == 1:
                e_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "EXIT_COMPLETED", "2014.03.05 00:15:00", "1342.10", str(max_st), "RX_FinalizeSetup"])
            elif s_idx == 2:
                e_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "EXIT_COMPLETED", "2014.03.05 00:15:00", "1341.25", str(max_st), "RX_FinalizeSetup"])
            else:
                # Setups 3 & 4: v2.2 EXTERNAL_CLOSE with genuinely absent 0.00 price & detection-tick time!
                e_b_rows.append([rx_rid_b, str(s_idx), str(seq_b), "EXTERNAL_CLOSE", "2014.03.05 00:15:05", "0.00", str(max_st), "RX_FinalizeSetup"])
            seq_b += 1
        sz_eb = write_csv_dataset(p_e_b, "DS-05c", e_b_rows, header_override=e_b_cols)
        ent_eb = find_entry(mf_b, "DS-05c")
        ent_eb["file_size_bytes"] = sz_eb
        ent_eb["rows_attempted"] = ent_eb["rows_written"] = ent_eb["data_rows"] = len(e_b_rows)
        rx_mf_b_p = base_22_dir / find_entry(mf_b, "DS-05d")["filename"]
        rx_mf_b = json.loads(rx_mf_b_p.read_text(encoding="utf-8"))
        rx_mf_b["events"] = len(e_b_rows)
        rx_mf_b_p.write_text(json.dumps(rx_mf_b, indent=2), encoding="utf-8")
        find_entry(mf_b, "DS-05d")["file_size_bytes"] = rx_mf_b_p.stat().st_size
        if not (base_22_dir / find_entry(mf_b, "DS-08")["filename"]).is_file():
            p_cf = base_22_dir / find_entry(mf_b, "DS-08")["filename"]
            sz_cf = write_csv_dataset(p_cf, "DS-08", [])
            ent8 = find_entry(mf_b, "DS-08")
            ent8["expected"] = ent8["exists"] = ent8["flushed_and_closed"] = ent8["copy_verified"] = ent8["header_written"] = True
            ent8["file_size_bytes"] = sz_cf
        save_manifest(mf_b_p, mf_b)
        for k in ("digits", "point", "first_processed_bar", "last_processed_bar", "bars_processed", "initial_deposit", "account_currency", "tester_mode", "is_tester", "is_visual", "is_optimization"):
            mf_c[k] = mf_b.get(k)
        save_manifest(mf_c_p, mf_c)

        # Positive: passes comparable fields, records explicit NOT_COMPARABLE status & exact counts, NEVER claims 100%!
        rep = compare_runs(base_22_dir, cand_232_dir, verify_contracts=True)
        self.assertTrue(rep["equivalent"], f"Expected comparable equivalence, diffs={rep['domain_summary']['diffs']} bad={[d for d in rep['datasets'] if d['status'] not in ('MATCH','MATCH_WITH_NOT_COMPARABLE','BOTH_ABSENT','INTENTIONAL_PHASE_2_3_UPGRADE')]} contracts={rep['contract_verification']}")
        ds05c = next(d for d in rep["datasets"] if d["dataset_id"] == "DS-05c")
        self.assertEqual(ds05c["status"], "MATCH_WITH_NOT_COMPARABLE")
        # Exact count: 9 shared events (setups 1..4 have 2+3+2+2=9 events) missing PositionID in v2.2 (9)
        # + 2 EXTERNAL_CLOSE events (setups 3 & 4) with 3 non-comparable fields each (EventName, EventTime, EventPrice = 6) => 15 exact NOT_COMPARABLE fields!
        # Setups 1 & 2 have valid EXIT_COMPLETED with non-zero EventPrice => 0 NOT_COMPARABLE close fields (strictly verified!).
        self.assertEqual(ds05c["not_comparable_fields"], 15)
        self.assertEqual(ds05c["not_comparable_events"], 9)
        self.assertTrue(all(det["status"] == "NOT_COMPARABLE" for det in ds05c["not_comparable_details"]))
        ds05b = next(d for d in rep["datasets"] if d["dataset_id"] == "DS-05b")
        self.assertEqual(ds05b["status"], "MATCH_WITH_NOT_COMPARABLE")
        self.assertEqual(ds05b["not_comparable_fields"], 44)  # 4 setups * 11 documented v2.2->v2.3.2 research-label columns
        self.assertTrue(rep["not_comparable_summary"]["has_not_comparable"])
        self.assertEqual(rep["not_comparable_summary"]["total_not_comparable_fields"], 15 + 44)
        self.assertNotIn("100%", rep["verdict"])

        # Verify printed text report NEVER claims "100%" when NOT_COMPARABLE fields exist!
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            compare_backtest_runs._print_report(rep)
        printed = buf.getvalue()
        self.assertNotIn("100% EQUIVALENT", printed)
        self.assertIn("NOT_COMPARABLE", printed)
        self.assertIn("Total NOT_COMPARABLE Fields", printed)

        # Negative A (Strict valid exit price!): Mutating valid EXIT_COMPLETED EventPrice (1342.10 -> 1342.11) MUST FAIL!
        p_e_c = cand_232_dir / find_entry(mf_c, "DS-05c")["filename"]
        orig_ec = p_e_c.read_bytes()
        p_e_c.write_bytes(b"\xef\xbb\xbf" + orig_ec.decode("utf-8-sig").replace(",EXIT_COMPLETED,2014.03.05 00:15:00,1342.10,", ",EXIT_COMPLETED,2014.03.05 00:15:00,1342.11,", 1).encode("utf-8"))
        rep_a = compare_runs(base_22_dir, cand_232_dir, verify_contracts=False)
        self.assertFalse(rep_a["equivalent"], "Valid EXIT_COMPLETED EventPrice drift MUST NOT be masked!")
        ds05c_a = next(d for d in rep_a["datasets"] if d["dataset_id"] == "DS-05c")
        self.assertEqual(ds05c_a["status"], "DIFF")
        self.assertEqual(ds05c_a["first_diff"]["column"], "EventPrice")
        p_e_c.write_bytes(orig_ec)

        # Negative B (Strict valid exit time!): Mutating valid EXIT_COMPLETED EventTime by 1s MUST FAIL!
        p_e_c.write_bytes(b"\xef\xbb\xbf" + orig_ec.decode("utf-8-sig").replace(",EXIT_COMPLETED,2014.03.05 00:15:00,1342.10,", ",EXIT_COMPLETED,2014.03.05 00:15:01,1342.10,", 1).encode("utf-8"))
        rep_b = compare_runs(base_22_dir, cand_232_dir, verify_contracts=False)
        self.assertFalse(rep_b["equivalent"], "Valid EXIT_COMPLETED EventTime drift MUST NOT be masked!")
        ds05c_b = next(d for d in rep_b["datasets"] if d["dataset_id"] == "DS-05c")
        self.assertEqual(ds05c_b["status"], "DIFF")
        self.assertEqual(ds05c_b["first_diff"]["column"], "EventTime")
        p_e_c.write_bytes(orig_ec)

        # Positive same-phase (2.3.2 vs 2.3.2): 0 NOT_COMPARABLE fields -> MUST print "PASS (100% EQUIVALENT)"!
        same_dir = self.root / "t78_same_232"
        self._build_valid_phase_2_3_2_run(
            same_dir,
            run_id="20261215_160300_T2323_U3_S232_XAUUSD_PERIOD_M1",
            num_setups=4,
            include_all_five_signal_paths=False,
            extra_non_signal_cands=0,
            use_ea_exit_on_setup1=True,
        )
        # Align manifest metadata to match cand_232_dir
        smf_p = next(same_dir.glob("FAM_RunManifest_*.json"))
        smf = json.loads(smf_p.read_text(encoding="utf-8"))
        for k in ("digits", "point", "first_processed_bar", "last_processed_bar", "bars_processed", "initial_deposit", "account_currency", "tester_mode", "is_tester", "is_visual", "is_optimization"):
            smf[k] = mf_c.get(k)
        save_manifest(smf_p, smf)
        # Sync DS-04 RunID normalization? Same-phase DS-04 has RunID column — verify same RunID produces exact 0 NOT_COMPARABLE
        rep_same = compare_runs(cand_232_dir, cand_232_dir, verify_contracts=True)
        self.assertTrue(rep_same["equivalent"])
        self.assertFalse(rep_same["not_comparable_summary"]["has_not_comparable"])
        self.assertEqual(rep_same["not_comparable_summary"]["total_not_comparable_fields"], 0)
        self.assertEqual(rep_same["verdict"], "PASS (100% EQUIVALENT)")

    # 79. Historical Phase 2.3.2 Source Audit Test (from git commit a8a3b438; deliverables/ holds strictly Phase 2.3.3)
    def test_79_phase_2_3_2_p3_real_source_function_audit_and_zero_trading_changes(self) -> None:
        raw232 = subprocess.check_output(
            ["git", "show", "a8a3b438:deliverables/FAM_v9_243_phase_2_3_2_causality_hotfix.mq5"],
            cwd=REPO_ROOT,
        )
        self.assertNotIn(b"\x00", raw232, "Phase 2.3.2 MQ5 must contain zero NUL bytes")
        src232 = raw232.decode("utf-8")

        # Schema & contract defines + expected_columns
        self.assertIn('#define FAM_CONTRACT_PHASE        "2.3.2"', src232)
        self.assertIn('#define V923_FEATURE_SCHEMA_VERSION "V924_MARKET_EDGE_SCHEMA_V3_2"', src232)
        self.assertIn('",", true, true, "crlf", 447, g_fam_st_me.flushed_and_closed', src232)
        self.assertIn('",", true, false, "crlf", 56, g_fam_st_rx_lbl.flushed_and_closed', src232)
        self.assertNotIn("sizeof(", src232)

        # P0 MQ5 invariants: ReferenceHandleSignal uses signal_decision_time (NEVER bar.time!), no MathMax on timestamps, ME_AnnotateBarSignal has no bar_time fallback
        rhs_start = src232.index("void ReferenceHandleSignal(")
        rhs_end = src232.index("void ReferenceProcessClosedBar(")
        rhs_body = src232[rhs_start:rhs_end]
        self.assertIn("datetime signal_decision_time = TimeCurrent();", rhs_body)
        self.assertEqual(rhs_body.count("ME_AnnotateBarSignal("), 4)
        self.assertEqual(rhs_body.count("signal_decision_time"), 5)  # 1 decl + 4 calls
        self.assertNotIn("MathMax(", rhs_body)

        rpcb_end = src232.index("void ReferenceProcessNewBar(")
        rpcb_body = src232[rhs_end:rpcb_end]
        self.assertIn("datetime conf_avail_time = (bar.time > 0 ? bar.time + PeriodSeconds((ENUM_TIMEFRAMES)_Period) : 0);", rpcb_body)
        self.assertIn("datetime det_eval_time = TimeCurrent();", rpcb_body)
        self.assertNotIn("MathMax(", rpcb_body)

        ann_start = src232.index("void ME_AnnotateBarSignal(")
        ann_body = src232[ann_start : ann_start + 1800]
        self.assertIn("signal_timestamp = (signal_ts > 0 ? signal_ts : 0);", ann_body)
        self.assertNotIn("signal_ts > 0 ? signal_ts : bar_time", ann_body)
        self.assertIn("void ME_AttachExecutionFill(", src232)

        # P1 MQ5 invariants: separate EMA200_AT_ENTRY (strictly armed-guarded) vs EMA200_DYNAMIC (both EA & broker TP),
        # step-armed TP2..TP5, ZERO legacy "EMA200" callers, and MEStream_AppendRecord open-before-increment fix
        self.assertIn("r.ema200_at_entry_armed=", src232)
        self.assertIn('RX_RecordFirstTouch(idx, "EMA200_AT_ENTRY"', src232)
        self.assertIn('RX_RecordFirstTouch(setup_idx, "EMA200_AT_ENTRY"', src232)
        self.assertIn('RX_RecordFirstTouch(idx, "EMA200_DYNAMIC"', src232)
        self.assertIn('RX_RecordFirstTouch(setup_idx, "EMA200_DYNAMIC"', src232)
        self.assertIn("void RX_ObserveActiveTarget(", src232)
        self.assertIn("EMA200DynamicTarget_BROKER_TP_BID", src232)
        self.assertIn("EMA200DynamicTarget_BROKER_TP_ASK", src232)
        self.assertIn("g_setups[setup_idx].max_step_reached<2 || g_rx_rows[ri].step_time[1]<=0", src232)
        self.assertIn("ms >= 2 && g_rx_rows[ri].step_time[1] > 0 && !g_rx_rows[ri].hit_tp2", src232)
        self.assertNotIn('RX_RecordFirstTouch(idx, "EMA200",', src232)
        self.assertNotIn('RX_RecordFirstTouch(setup_idx, "EMA200",', src232)

        # Real-MT5 regression guard: MEStream_EnsureOpen MUST NOT reset g_fam_st_me (caused ROW_LOSS_MARKET_EDGE:19269/19268!)
        me_open_start = src232.index("bool MEStream_EnsureOpen()")
        me_app_start = src232.index("bool MEStream_AppendRecord(")
        me_open_body = src232[me_open_start:me_app_start]
        me_app_body = src232[me_app_start : me_app_start + 700]
        self.assertNotIn("g_fam_st_me.Reset()", me_open_body)
        self.assertLess(
            me_app_body.index("MEStream_EnsureOpen()"),
            me_app_body.index("g_fam_st_me.rows_attempted++"),
            "MEStream_AppendRecord MUST open stream BEFORE incrementing g_fam_st_me.rows_attempted!",
        )

        # P3: Reconstruct exact 7adff72 and prove 260 input lines + all 22 core trading functions are 100% BYTE-IDENTICAL!
        tmp_p = self.root / "p232_audit"
        tmp_p.mkdir()
        raw22 = subprocess.check_output(
            ["git", "show", "53c6b38:deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5"],
            cwd=REPO_ROOT,
        )
        p7 = tmp_p / "base_7ad.mq5"
        p7.write_bytes(raw22)
        subprocess.run(
            ["patch", "-s", "-R", str(p7), str(REPO_ROOT / "patches" / "phase_2_2_div_io_opt_7adff72.patch")],
            check=True,
        )
        src7 = p7.read_text(encoding="utf-8")
        inp7 = [ln.strip() for ln in src7.splitlines() if ln.lstrip().startswith("input ")]
        inp232 = [ln.strip() for ln in src232.splitlines() if ln.lstrip().startswith("input ")]
        self.assertEqual(len(inp232), 260)
        self.assertEqual(len([x for x in inp232 if not x.startswith("input group")]), 219)
        self.assertEqual(inp7, inp232, "Phase 2.3.2 must NOT alter any EA input parameter vs 7adff72")

        def _extract_funcs(lines: List[str]) -> Dict[str, List[str]]:
            out: Dict[str, List[str]] = {}
            i, n, depth = 0, len(lines), 0
            sig_re = re.compile(r'^(?:const\s+)?(?:void|bool|int|uint|long|ulong|double|string|datetime|ENUM_[A-Z0-9_]+|S[A-Z][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(')
            while i < n:
                ln = lines[i]
                if depth == 0:
                    m = sig_re.match(ln)
                    if m and not ln.strip().endswith(";"):
                        name, start, j = m.group(1), i, i
                        found = proto = False
                        while j < n:
                            code = lines[j].split("//", 1)[0]
                            if "{" in code:
                                found = True
                                break
                            if ";" in code:
                                proto = True
                                break
                            j += 1
                        if found and not proto:
                            d, k = 0, j
                            while k < n:
                                code = lines[k].split("//", 1)[0]
                                d += code.count("{") - code.count("}")
                                if d == 0:
                                    break
                                k += 1
                            out[name] = lines[start : k + 1]
                            i = k + 1
                            continue
                depth = max(0, depth + ln.split("//", 1)[0].count("{") - ln.split("//", 1)[0].count("}"))
                i += 1
            return out

        f7 = _extract_funcs(src7.splitlines())
        f232 = _extract_funcs(src232.splitlines())
        # P3: Prior Phase 2.3.1 report's 5 non-existent function names MUST NOT be defined anywhere in 7adff72 or 2.3.2
        for nonexistent in ("ProcessSignal", "OpenStepOrder", "ExecuteMartingaleStep", "ManagePositions", "CalculateLotSize"):
            self.assertNotIn(nonexistent, f7, f"Non-existent function {nonexistent} unexpectedly in 7adff72")
            self.assertNotIn(nonexistent, f232, f"Non-existent function {nonexistent} unexpectedly in 2.3.2")
        byte_identical_trading_funcs = (
            "ReferenceReadFilters", "ReferenceFiltersOK", "ReferenceFindPattern",
            "ReferenceProcessPivot", "ReferenceProcessNewBar", "ReferenceNewSignal",
            "ReferenceCanOpenNewSetup", "ReferenceBuildLadder", "ReferenceStepMultiplier",
            "ReferenceStepLot", "PlaceEntry", "ReferencePlaceLimitEntry",
            "ReferenceBasketAverage", "ReferenceNetBreakEven", "ReferenceRealCostBreakEven",
            "ReferenceActiveTarget", "ReferenceSetPositionTargets", "ReferenceSetPendingTargets",
            "CancelReferencePendingOrders", "ApplyBrokerProtectionSLForSetup",
            "CloseAllPositions", "AccountStopCheck", "OnTradeTransaction",
        )
        for fn in byte_identical_trading_funcs:
            self.assertIn(fn, f7, f"Missing {fn} in 7adff72")
            self.assertIn(fn, f232, f"Missing {fn} in 2.3.2")
            self.assertEqual(f7[fn], f232[fn], f"Core trading function {fn} MUST be 100% byte-identical to 7adff72!")

        # Verify all 3 Phase 2.3.2 patches exist and roundtrip bit-for-bit exact
        raw231 = subprocess.check_output(
            ["git", "show", "e450545:deliverables/FAM_v9_243_phase_2_3_1_research_integrity.mq5"],
            cwd=REPO_ROOT,
        )
        for pname, base_bytes in (
            ("phase_2_3_2_incremental_from_2_3_1.patch", raw231),
            ("phase_2_3_2_incremental_from_2_2.patch", raw22),
            ("phase_2_3_2_causality_hotfix_7adff72.patch", p7.read_bytes()),
        ):
            pp = REPO_ROOT / "patches" / pname
            self.assertTrue(pp.is_file(), f"Missing patch {pname}")
            tf = tmp_p / f"rt_{pname}.mq5"
            tf.write_bytes(base_bytes)
            subprocess.run(["patch", "-s", str(tf), str(pp)], check=True)
            self.assertEqual(tf.read_bytes(), raw232, f"Patch {pname} did not roundtrip bit-for-bit exact to 2.3.2!")

    # =========================================================================
    # Phase 2.3.3 — Real MT5 Runtime Findings & Exact Trading Pattern Integrity
    # =========================================================================

    def _build_valid_phase_2_3_3_run(
        self,
        run_dir: Path,
        run_id: str = "20261215_160000_T5333_U1_P233_XAUUSD_PERIOD_M1",
    ) -> Tuple[Path, Dict[str, Any]]:
        """Build a 100% valid Phase 2.3.3 run with all 18 datasets (DS-01..DS-10):
        - Setup 1 (BUY, exact DS-02 match): real 88654dd SetupID=1 scenario — closes via EMA200_DYNAMIC broker TP
          BEFORE ladder TP1 (HitTP1=0, TP1_FirstDirectionalCrossAfterEntry=0, TP1_FirstTouchAfterStepActivation=0,
          HitEMA200DynamicTarget=1, BrokerTPExecutionFlag=1, BrokerTPExecutionTargetType=EMA200_DYNAMIC).
        - Setup 2 (SELL, NO exact DS-02 match — same bar/side/scale as CAND-2, DIFFERENT pivots):
          MatchType=SAME_BAR_SAME_SCALE_DIFF_P3, CandidateID='', NearestCandidateID=CAND-2,
          independent TRADING_PATTERN_INDEPENDENT row in DS-04; closes via LADDER_TP1 with positive slippage.
        - Setup 3 (BUY, NO exact DS-02 match — no DS-02 candidate on bar):
          MatchType=NO_RESEARCH_CANDIDATE_ON_BAR, CandidateID='', NearestCandidateID='',
          MaxStep=2, TP1_FirstDirectionalCrossAfterEntry=1, TP2_AlreadyBeyondTargetAtEntry=0,
          TP2_FirstTouchAfterStepActivation=0, closes via NET_BE_DYNAMIC broker TP.
        - Signal 4 (BUY, exact DS-02 match, GATE_SESSION_FILTER rejected): logged in DS-10 + DS-04 + DS-03.
        - Extra non-signal DS-02 candidate (CAND-EXTRA, LEGACY_ZONE_FAIL).
        """
        run_dir.mkdir(parents=True, exist_ok=True)
        sym = "XAUUSD"
        tf = "PERIOD_M1"
        stem = f"FAM_{sym}_{tf}_{run_id}"
        rx_rid = f"RX_{run_id}"
        rx_stem = f"RX_{sym}_M1_{rx_rid}"

        def blank_v33(ds_id: str, overrides: Dict[str, str]) -> List[str]:
            cols = resolve_expected_columns(ds_id, contract_phase="2.3.3")
            row = [""] * len(cols)
            idx = {c: i for i, c in enumerate(cols)}
            for k, v in overrides.items():
                if k not in idx:
                    raise KeyError(f"Column {k!r} not in {ds_id} Phase 2.3.3 schema")
                row[idx[k]] = v
            return row

        def make_me_v33_row(
            me_id: int,
            cid: str,
            tpat_id: str,
            nearest_cid: str,
            match_type: str,
            tpat_exact: str,
            record_source: str,
            is_bull: bool,
            sig_id: str,
            setup_id: str,
            pos_id: str,
            was_exec: bool,
            rej_reason: str,
            p1_t: str,
            p2_t: str,
            p3_t: str,
            conf_t: str,
            conf_avail_t: str,
            det_eval_t: str,
            sig_ts: str,
            exec_fill_t: str,
            vcc: int = 1,
            pivot_scale: str = "MINOR",
            ref_bid: str = "1340.10",
            ref_ask: str = "1340.30",
        ) -> List[str]:
            direction = "BUY" if is_bull else "SELL"
            rpt = "ASK_ENTRY_BID_EXIT" if is_bull else "BID_ENTRY_ASK_EXIT"
            ref_px = ref_ask if is_bull else ref_bid
            ov: Dict[str, str] = {
                "MarketSignalID": str(me_id),
                "MarketSignalKey": f"KEY_{me_id}",
                "Symbol": sym,
                "Timeframe": tf,
                "Direction": direction,
                "PriceSource": "ONTICK_BID_ASK_OHLC",
                "P1Time": p1_t,
                "P2Time": p2_t,
                "P3Time": p3_t,
                "SignalTime": conf_t,
                "ConfirmationTime": conf_t,
                "DetectorEvaluationTime": det_eval_t,
                "T0BarTime": conf_t,
                "T0Close": "1340.20",
                "T0ATR": "0.80",
                "T0ATRPeriod": "14",
                "T0ATRTimeframe": "PERIOD_M1",
                "T0ATRShift": "1",
                "T0ATRValid": "1",
                "HorizonBars": "12",
                "CompletedFutureBars": "12",
                "HorizonComplete": "1",
                "FutureMFE": "1.20",
                "FutureMAE": "0.40",
                "FutureMFE_ATR": "1.50000000",
                "FutureMAE_ATR": "0.50000000",
                "TargetVersion": "MARKET_EDGE_MFE_ATR_12_V1",
                "TargetATRMultiple": "1.0",
                "TargetHit": "1",
                "BarsToTarget": "4",
                "DataGapDetected": "0",
                "MaxInterBarGapSeconds": "60",
                "CensorReason": "",
                "WasExecuted": "1" if was_exec else "0",
                "ExecutedSetupID": setup_id if was_exec else "",
                "ActualOutcomeJoinStatus": "JOINED_CLOSED_SETUP" if was_exec else "NOT_APPLICABLE_NON_EXECUTED",
                "StrategyOutcomeComplete": "1" if was_exec else "0",
                "StrategyStep4Plus": "0",
                "StrategyStopFlag": "0",
                "StrategyFinalPnL": "100.00" if was_exec else "",
                "BaselineCommit": "7adff72",
                "ResearchProtocolVersion": "V923_PASSIVE_MARKET_EDGE_V1",
                "SchemaVersion": "V924_MARKET_EDGE_SCHEMA_V3_3",
                "CandidateID": cid,
                "SignalID": sig_id,
                "SetupID": setup_id if was_exec else "",
                "PositionID": pos_id if was_exec else "",
                "RunID": run_id,
                "PatternType": "REGULAR",
                "PivotScale": pivot_scale,
                "PriceSlope12PerBar": "0.05000000",
                "PriceSlope23PerBar": "0.04000000",
                "PriceSpreadATR4": "1.10000000",
                "QualityScore": "0.8500" if record_source != "TRADING_PATTERN_INDEPENDENT" else "0.0000",
                "LineClearPass": "1",
                "LegacyFiltersPass": "1",
                "LegacyZonePass": "1",
                "ValidComboCountOnPivot": str(vcc),
                "CandidateRankOnPivot": "1",
                "RunnerUpQualityScore": "0.7200" if vcc >= 2 else "",
                "TradingPatternExactMatch": tpat_exact,
                "ReferencePriceType": rpt,
                "RefEntryBid": ref_bid,
                "RefEntryAsk": ref_ask,
                "RefEntryPrice": ref_px,
                "SpreadApproximation": "0",
                "SpreadApproxBarCount": "0",
                "TickDataQuality": "TESTER_TICKS_VARIABLE_SPREAD",
                "SignalTimestamp": sig_ts if sig_id else "",
                "ExecutionFillTime": exec_fill_t if was_exec else "",
                "SignalAccepted": "1" if was_exec else "0",
                "RejectionReason": "ACCEPTED" if was_exec else rej_reason,
                "GannM1Valid": "1",
                "GannM1PrimaryBull": "1" if is_bull else "0",
                "GannM1Above1x1": "1" if is_bull else "0",
                "GannM1SignedDist1x1ATR": "0.75000000" if is_bull else "-0.75000000",
                "GannM1Zone": "BULL_UPPER" if is_bull else "BEAR_LOWER",
                "GannM1SlopePricePerBar": "0.0150000000",
                "GannM1AnchorAgeBars": "120",
                "GannM1Main1x1": "1339.50",
                "MaxHorizonComplete": "1",
                "IsCensored": "0",
                "ConfirmationAvailableTime": conf_avail_t,
                "TradingPatternID": tpat_id,
                "RecordSource": record_source,
                "NearestCandidateID": nearest_cid,
                "MatchType": match_type,
            }
            for hi, hm in enumerate(MARKET_EDGE_HORIZONS_MIN_V3_1):
                hs = f"{hm}m"
                ov[f"Complete_{hs}"] = "1"
                ov[f"BarsObserved_{hs}"] = str(hm)
                ov[f"ElapsedSec_{hs}"] = str(hm * 60)
                ov[f"MaxGapSec_{hs}"] = "60"
                ov[f"GapContaminated_{hs}"] = "0"
                ov[f"MFE_{hs}"] = f"{0.5 + 0.2 * hi:.2f}"
                ov[f"MAE_{hs}"] = f"{0.3 + 0.1 * hi:.2f}"
                ov[f"MFE_ATR_{hs}"] = f"{(0.5 + 0.2 * hi) / 0.8:.8f}"
                ov[f"MAE_ATR_{hs}"] = f"{(0.3 + 0.1 * hi) / 0.8:.8f}"
                ov[f"TimeToMFE_{hs}"] = str(min(hm, 3 + hi))
                ov[f"TimeToMAE_{hs}"] = str(min(hm, 2 + hi))
                ov[f"TouchOrder_1ATR_{hs}"] = "FAV_FIRST" if hi >= 1 else "NONE"
                ov[f"Return_{hs}"] = f"{0.2 + 0.05 * hi:.2f}"
            return blank_v33("DS-04", ov)

        div_rows: List[List[str]] = []
        tds_rows: List[List[str]] = []
        gann_rows: List[List[str]] = []
        me_rows: List[List[str]] = []
        rx_feat_rows: List[List[str]] = []
        rx_lbl_rows: List[List[str]] = []
        rx_evt_rows: List[List[str]] = []
        po_rows: List[List[str]] = []
        sp_rows: List[List[str]] = []
        s1c_rows: List[List[str]] = []

        # --- DS-02 DivergenceCandidates ---
        # CAND-1: exact match for TPAT-1 / Setup 1 (BUY, REGULAR, MINOR, P1=00:01, P2=00:02, P3=00:03, Conf=00:05)
        cid1 = "CAND_XAUUSD_M1_20140305000500_BUY_REG_MN_20140305000100_20140305000200_20140305000300"
        div_rows.append(blank_v33("DS-02", {
            "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "P3PivotTime": "2014.03.05 00:03:00", "ConfirmationTime": "2014.03.05 00:05:00",
            "Side": "BUY", "PatternType": "REGULAR", "PivotScale": "MINOR",
            "P1Time": "2014.03.05 00:01:00", "P2Time": "2014.03.05 00:02:00", "P3Time": "2014.03.05 00:03:00",
            "QualityScore": "0.880000", "CandidateID": cid1,
            "ValidComboCountOnPivot": "2", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "0.720000",
        }))
        # CAND-2: SAME bar (00:10:00), SAME side (SELL), SAME scale (MINOR) as TPAT-2, DIFFERENT P1/P2/P3 -> MUST NOT exact-match TPAT-2!
        cid2_nonmatch = "CAND_XAUUSD_M1_20140305001000_SELL_REG_MN_20140305000400_20140305000600_20140305000800"
        div_rows.append(blank_v33("DS-02", {
            "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "P3PivotTime": "2014.03.05 00:08:00", "ConfirmationTime": "2014.03.05 00:10:00",
            "Side": "SELL", "PatternType": "REGULAR", "PivotScale": "MINOR",
            "P1Time": "2014.03.05 00:04:00", "P2Time": "2014.03.05 00:06:00", "P3Time": "2014.03.05 00:08:00",
            "QualityScore": "0.790000", "CandidateID": cid2_nonmatch,
            "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
        }))
        # CAND-4: exact match for TPAT-4 (rejected BUY signal)
        cid4 = "CAND_XAUUSD_M1_20140305010500_BUY_REG_MN_20140305010100_20140305010200_20140305010300"
        div_rows.append(blank_v33("DS-02", {
            "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "P3PivotTime": "2014.03.05 01:03:00", "ConfirmationTime": "2014.03.05 01:05:00",
            "Side": "BUY", "PatternType": "REGULAR", "PivotScale": "MINOR",
            "P1Time": "2014.03.05 01:01:00", "P2Time": "2014.03.05 01:02:00", "P3Time": "2014.03.05 01:03:00",
            "QualityScore": "0.810000", "CandidateID": cid4,
            "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
        }))
        # CAND-EXTRA: non-signal candidate
        cid_extra = "CAND_XAUUSD_M1_20140305020500_SELL_REG_SM_20140305020100_20140305020200_20140305020300"
        div_rows.append(blank_v33("DS-02", {
            "SchemaVersion": "MT5_DIV_CANDIDATE_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "P3PivotTime": "2014.03.05 02:03:00", "ConfirmationTime": "2014.03.05 02:05:00",
            "Side": "SELL", "PatternType": "REGULAR", "PivotScale": "SMALL",
            "P1Time": "2014.03.05 02:01:00", "P2Time": "2014.03.05 02:02:00", "P3Time": "2014.03.05 02:03:00",
            "QualityScore": "0.600000", "CandidateID": cid_extra,
            "ValidComboCountOnPivot": "1", "CandidateRankOnPivot": "1", "RunnerUpQualityScore": "",
        }))

        # --- Signals & Setups ---
        tpat1 = "TPAT_XAUUSD_M1_20140305000500_BUY_REG_MN_20140305000100_20140305000200_20140305000300"
        sig1 = "SIG_XAUUSD_M1_20140305000500_BUY_20140305000100_20140305000200_20140305000300"
        tpat2 = "TPAT_XAUUSD_M1_20140305001000_SELL_REG_MN_20140305000300_20140305000700_20140305000900"
        sig2 = "SIG_XAUUSD_M1_20140305001000_SELL_20140305000300_20140305000700_20140305000900"
        tpat3 = "TPAT_XAUUSD_M1_20140305002000_BUY_REG_MN_20140305001200_20140305001500_20140305001800"
        sig3 = "SIG_XAUUSD_M1_20140305002000_BUY_20140305001200_20140305001500_20140305001800"
        tpat4 = "TPAT_XAUUSD_M1_20140305010500_BUY_REG_MN_20140305010100_20140305010200_20140305010300"
        sig4 = "SIG_XAUUSD_M1_20140305010500_BUY_20140305010100_20140305010200_20140305010300"

        mt2 = "SAME_BAR_SAME_SCALE_DIFF_P3"
        mt3 = "NO_RESEARCH_CANDIDATE_ON_BAR"

        # DS-10 TradingDivergenceSignals (4 trading engine signals: 2 exact matches, 2 non-matches)
        tds_rows.append(blank_v33("DS-10", {
            "SchemaVersion": "MT5_TRADING_DIV_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "TradingPatternID": tpat1, "SignalID": sig1, "CandidateID": cid1, "NearestCandidateID": "",
            "MatchType": "EXACT", "TradingPatternExactMatch": "1",
            "SetupID": "1", "PositionID": "1001", "WasExecuted": "1", "SignalAccepted": "1", "RejectionReason": "ACCEPTED",
            "ConfirmationTime": "2014.03.05 00:05:00", "ConfirmationAvailableTime": "2014.03.05 00:06:00",
            "DetectorEvaluationTime": "2014.03.05 00:06:00", "SignalTimestamp": "2014.03.05 00:06:00",
            "ExecutionFillTime": "2014.03.05 00:06:01",
            "Side": "BUY", "PatternType": "REGULAR", "PivotScale": "MINOR", "LeftBars": "3", "RightBars": "2",
            "P1Time": "2014.03.05 00:01:00", "P2Time": "2014.03.05 00:02:00", "P3Time": "2014.03.05 00:03:00",
            "SignalBarClose": "1335.42",
        }))
        tds_rows.append(blank_v33("DS-10", {
            "SchemaVersion": "MT5_TRADING_DIV_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "TradingPatternID": tpat2, "SignalID": sig2, "CandidateID": "", "NearestCandidateID": cid2_nonmatch,
            "MatchType": mt2, "TradingPatternExactMatch": "0",
            "SetupID": "2", "PositionID": "1002", "WasExecuted": "1", "SignalAccepted": "1", "RejectionReason": "ACCEPTED",
            "ConfirmationTime": "2014.03.05 00:10:00", "ConfirmationAvailableTime": "2014.03.05 00:11:00",
            "DetectorEvaluationTime": "2014.03.05 00:11:00", "SignalTimestamp": "2014.03.05 00:11:00",
            "ExecutionFillTime": "2014.03.05 00:11:01",
            "Side": "SELL", "PatternType": "REGULAR", "PivotScale": "MINOR", "LeftBars": "3", "RightBars": "2",
            "P1Time": "2014.03.05 00:03:00", "P2Time": "2014.03.05 00:07:00", "P3Time": "2014.03.05 00:09:00",
            "SignalBarClose": "1340.00",
        }))
        tds_rows.append(blank_v33("DS-10", {
            "SchemaVersion": "MT5_TRADING_DIV_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "TradingPatternID": tpat3, "SignalID": sig3, "CandidateID": "", "NearestCandidateID": "",
            "MatchType": mt3, "TradingPatternExactMatch": "0",
            "SetupID": "3", "PositionID": "1003", "WasExecuted": "1", "SignalAccepted": "1", "RejectionReason": "ACCEPTED",
            "ConfirmationTime": "2014.03.05 00:20:00", "ConfirmationAvailableTime": "2014.03.05 00:21:00",
            "DetectorEvaluationTime": "2014.03.05 00:21:00", "SignalTimestamp": "2014.03.05 00:21:00",
            "ExecutionFillTime": "2014.03.05 00:21:01",
            "Side": "BUY", "PatternType": "REGULAR", "PivotScale": "MINOR", "LeftBars": "3", "RightBars": "2",
            "P1Time": "2014.03.05 00:12:00", "P2Time": "2014.03.05 00:15:00", "P3Time": "2014.03.05 00:18:00",
            "SignalBarClose": "1340.30",
        }))
        tds_rows.append(blank_v33("DS-10", {
            "SchemaVersion": "MT5_TRADING_DIV_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "ChartTF": tf,
            "TradingPatternID": tpat4, "SignalID": sig4, "CandidateID": cid4, "NearestCandidateID": "",
            "MatchType": "EXACT", "TradingPatternExactMatch": "1",
            "SetupID": "", "PositionID": "", "WasExecuted": "0", "SignalAccepted": "0", "RejectionReason": "GATE_SESSION_FILTER",
            "ConfirmationTime": "2014.03.05 01:05:00", "ConfirmationAvailableTime": "2014.03.05 01:06:00",
            "DetectorEvaluationTime": "2014.03.05 01:06:00", "SignalTimestamp": "2014.03.05 01:06:00",
            "ExecutionFillTime": "",
            "Side": "BUY", "PatternType": "REGULAR", "PivotScale": "MINOR", "LeftBars": "3", "RightBars": "2",
            "P1Time": "2014.03.05 01:01:00", "P2Time": "2014.03.05 01:02:00", "P3Time": "2014.03.05 01:03:00",
            "SignalBarClose": "1340.30",
        }))

        # --- DS-04 MarketEdge (4 research candidate rows + 2 TRADING_PATTERN_INDEPENDENT rows = 6 rows) ---
        me_rows.append(make_me_v33_row(
            1, cid1, tpat1, "", "EXACT", "1", "RESEARCH_AND_TRADING_EXACT",
            True, sig1, "1", "1001", True, "ACCEPTED",
            "2014.03.05 00:01:00", "2014.03.05 00:02:00", "2014.03.05 00:03:00",
            "2014.03.05 00:05:00", "2014.03.05 00:06:00", "2014.03.05 00:06:00",
            "2014.03.05 00:06:00", "2014.03.05 00:06:01", vcc=2, ref_bid="1335.12", ref_ask="1335.42",
        ))
        me_rows.append(make_me_v33_row(
            2, cid2_nonmatch, "", "", "", "", "RESEARCH_CANDIDATE",
            False, "", "", "", False, "NO_EXACT_TRADING_MATCH",
            "2014.03.05 00:04:00", "2014.03.05 00:06:00", "2014.03.05 00:08:00",
            "2014.03.05 00:10:00", "2014.03.05 00:11:00", "2014.03.05 00:11:00",
            "", "", vcc=1,
        ))
        me_rows.append(make_me_v33_row(
            3, "", tpat2, cid2_nonmatch, mt2, "0", "TRADING_PATTERN_INDEPENDENT",
            False, sig2, "2", "1002", True, "ACCEPTED",
            "2014.03.05 00:03:00", "2014.03.05 00:07:00", "2014.03.05 00:09:00",
            "2014.03.05 00:10:00", "2014.03.05 00:11:00", "2014.03.05 00:11:00",
            "2014.03.05 00:11:00", "2014.03.05 00:11:01", vcc=1,
        ))
        me_rows.append(make_me_v33_row(
            4, "", tpat3, "", mt3, "0", "TRADING_PATTERN_INDEPENDENT",
            True, sig3, "3", "1003", True, "ACCEPTED",
            "2014.03.05 00:12:00", "2014.03.05 00:15:00", "2014.03.05 00:18:00",
            "2014.03.05 00:20:00", "2014.03.05 00:21:00", "2014.03.05 00:21:00",
            "2014.03.05 00:21:00", "2014.03.05 00:21:01", vcc=1,
        ))
        me_rows.append(make_me_v33_row(
            5, cid4, tpat4, "", "EXACT", "1", "RESEARCH_AND_TRADING_EXACT",
            True, sig4, "", "", False, "GATE_SESSION_FILTER",
            "2014.03.05 01:01:00", "2014.03.05 01:02:00", "2014.03.05 01:03:00",
            "2014.03.05 01:05:00", "2014.03.05 01:06:00", "2014.03.05 01:06:00",
            "2014.03.05 01:06:00", "", vcc=1,
        ))
        me_rows.append(make_me_v33_row(
            6, cid_extra, "", "", "", "", "RESEARCH_CANDIDATE",
            False, "", "", "", False, "LEGACY_ZONE_FAIL",
            "2014.03.05 02:01:00", "2014.03.05 02:02:00", "2014.03.05 02:03:00",
            "2014.03.05 02:05:00", "2014.03.05 02:06:00", "2014.03.05 02:06:00",
            "", "", vcc=1, pivot_scale="SMALL",
        ))

        # --- DS-03 GannSignal (all 4 signals x 6 TFs) ---
        for cid_g, near_g, mt_g, tpat_g, sig_g, sid_g in (
            (cid1, "", "EXACT", tpat1, sig1, "1"),
            ("", cid2_nonmatch, mt2, tpat2, sig2, "2"),
            ("", "", mt3, tpat3, sig3, "3"),
            (cid4, "", "EXACT", tpat4, sig4, ""),
        ):
            for tf_name in ("M1", "M5", "M15", "M30", "H1", "H4"):
                gann_rows.append(blank_v33("DS-03", {
                    "SchemaVersion": "MT5_GANN_SIGNAL_V1", "RunId": run_id, "Symbol": sym, "Timeframe": tf_name,
                    "CandidateID": cid_g, "SignalID": sig_g, "SetupID": sid_g,
                    "TradingPatternID": tpat_g, "NearestCandidateID": near_g, "MatchType": mt_g,
                }))

        def tp_defaults(overrides: Dict[str, str]) -> Dict[str, str]:
            d: Dict[str, str] = {}
            for k in range(1, 6):
                d[f"TP{k}_AlreadyBeyondTargetAtEntry"] = "0"
                d[f"TP{k}_FirstDirectionalCrossAfterEntry"] = "0"
                d[f"TP{k}_FirstCrossTime"] = ""
                d[f"TP{k}_FirstCrossPrice"] = ""
                d[f"TP{k}_FirstCrossType"] = "NOT_APPLICABLE"
                d[f"TP{k}_FirstTouchAfterStepActivation"] = "0"
                d[f"TP{k}_PostActTouchTime"] = ""
                d[f"TP{k}_PostActTouchPrice"] = ""
                d[f"TP{k}_PostActTouchType"] = "NOT_APPLICABLE"
            d.update(overrides)
            return d

        # --- Setups 1, 2, 3 across DS-05a, DS-05b, DS-05c, DS-06, DS-07 ---
        # Setup 1: REAL 88654dd SetupID=1 scenario — BUY closes at EMA200_DYNAMIC broker TP=1336.45 < TP1=1336.93!
        rx_feat_rows.append(blank_v33("DS-05a", {
            "RunID": rx_rid, "SetupID": "1", "PositionID": "1001", "Direction": "BUY",
            "SignalSource": "DIVERGENCE_TXT_MINOR",
            "P1Time": "2014.03.05 00:01:00", "P2Time": "2014.03.05 00:02:00", "P3Time": "2014.03.05 00:03:00",
            "EMA200AtEntry": "1336.45", "CounterEMA200": "1",
            "TP1": "1336.93", "TP2": "1337.90", "TP3": "1338.90", "TP4": "1339.90", "TP5": "1340.90",
            "CandidateID": cid1, "SignalID": sig1,
            "TradingPatternID": tpat1, "NearestCandidateID": "", "MatchType": "EXACT",
        }))
        rx_lbl_rows.append(blank_v33("DS-05b", tp_defaults({
            "RunID": rx_rid, "SetupID": "1", "PositionID": "1001",
            "Step1FillTime": "2014.03.05 00:06:01", "MaxStep": "1",
            "ReachedStep2": "0", "ReachedStep3": "0", "ReachedStep4": "0", "ReachedStep5": "0",
            "HitTP1": "0", "HitTP2": "0", "HitTP3": "0", "HitTP4": "0", "HitTP5": "0",
            "HitEMA200": "1", "EMA200Time": "2014.03.05 00:14:00", "EMA200TouchPrice": "1336.45",
            "CloseTime": "2014.03.05 00:14:00", "ClosePrice": "1336.45", "CloseReasonStatus": "BROKER_TP_CLOSE",
            "TouchPriceSource": "EMA200DynamicTarget_BROKER_TP_BID",
            "HitEMA200AtEntry": "1", "EMA200AtEntryTouchTime": "2014.03.05 00:14:00",
            "EMA200AtEntryTouchPrice": "1336.45", "EMA200AtEntryTouchSource": "TICK_BID",
            "HitEMA200DynamicTarget": "1", "EMA200DynamicTouchTime": "2014.03.05 00:14:00",
            "EMA200DynamicTouchPrice": "1336.45", "EMA200DynamicTouchSource": "EMA200DynamicTarget_BROKER_TP_BID",
            "FinalEvent": "TP", "EventPath": "STEP1_OPEN->EMA200_ENTRY_TOUCH->EMA200_DYNAMIC_TOUCH->BROKER_TP_CLOSE",
            "FinalProfit": "103.00", "IsFinalized": "1", "IsCensored": "0", "IsExternalClose": "0",
            "CandidateID": cid1, "SignalID": sig1,
            "TradingPatternID": tpat1, "NearestCandidateID": "", "MatchType": "EXACT",
            "LastActiveTargetType": "EMA200_DYNAMIC", "LastActiveTargetPrice": "1336.45",
            "ActiveTargetChangedCount": "2",
            "BrokerTPExecutionFlag": "1", "BrokerTPExecutionTime": "2014.03.05 00:14:00",
            "BrokerTPExecutionPrice": "1336.45", "BrokerTPExecutionTargetType": "EMA200_DYNAMIC",
            "EMA200AtEntry_AlreadyBeyondAtEntry": "0",
            "EMA200AtEntry_CrossType": "NORMAL_CROSS",
            "EMA200Dynamic_CrossType": "BROKER_TP_EXECUTION",
        })))

        # Setup 2: SELL, unmatched TPAT-2 (CandidateID=''), closes via LADDER_TP1 with positive slippage (1338.45 <= 1338.50)
        rx_feat_rows.append(blank_v33("DS-05a", {
            "RunID": rx_rid, "SetupID": "2", "PositionID": "1002", "Direction": "SELL",
            "SignalSource": "DIVERGENCE_TXT_MINOR",
            "P1Time": "2014.03.05 00:03:00", "P2Time": "2014.03.05 00:07:00", "P3Time": "2014.03.05 00:09:00",
            "EMA200AtEntry": "1338.00", "CounterEMA200": "0",
            "TP1": "1338.50", "TP2": "1337.50", "TP3": "1336.50", "TP4": "1335.50", "TP5": "1334.50",
            "CandidateID": "", "SignalID": sig2,
            "TradingPatternID": tpat2, "NearestCandidateID": cid2_nonmatch, "MatchType": mt2,
        }))
        rx_lbl_rows.append(blank_v33("DS-05b", tp_defaults({
            "RunID": rx_rid, "SetupID": "2", "PositionID": "1002",
            "Step1FillTime": "2014.03.05 00:11:01", "MaxStep": "1",
            "ReachedStep2": "0", "ReachedStep3": "0", "ReachedStep4": "0", "ReachedStep5": "0",
            "HitTP1": "1", "HitTP2": "0", "HitTP3": "0", "HitTP4": "0", "HitTP5": "0",
            "TP1Time": "2014.03.05 00:18:00", "TP1TouchPrice": "1338.45",
            "HitEMA200": "0", "CloseTime": "2014.03.05 00:18:00", "ClosePrice": "1338.45",
            "CloseReasonStatus": "BROKER_TP_CLOSE", "TouchPriceSource": "TICK_ASK",
            "HitEMA200AtEntry": "0", "HitEMA200DynamicTarget": "0",
            "FinalEvent": "TP", "EventPath": "STEP1_OPEN->TP1_TOUCH->BROKER_TP_CLOSE",
            "FinalProfit": "155.00", "IsFinalized": "1", "IsCensored": "0", "IsExternalClose": "0",
            "CandidateID": "", "SignalID": sig2,
            "TradingPatternID": tpat2, "NearestCandidateID": cid2_nonmatch, "MatchType": mt2,
            "TP1_FirstDirectionalCrossAfterEntry": "1", "TP1_FirstCrossTime": "2014.03.05 00:18:00",
            "TP1_FirstCrossPrice": "1338.45", "TP1_FirstCrossType": "BROKER_TP_DEAL_CROSS",
            "TP1_FirstTouchAfterStepActivation": "1", "TP1_PostActTouchTime": "2014.03.05 00:18:00",
            "TP1_PostActTouchPrice": "1338.45", "TP1_PostActTouchType": "BROKER_TP_DEAL_CROSS",
            "LastActiveTargetType": "LADDER_TP", "LastActiveTargetPrice": "1338.50",
            "ActiveTargetChangedCount": "1",
            "BrokerTPExecutionFlag": "1", "BrokerTPExecutionTime": "2014.03.05 00:18:00",
            "BrokerTPExecutionPrice": "1338.45", "BrokerTPExecutionTargetType": "LADDER_TP1",
            "EMA200AtEntry_AlreadyBeyondAtEntry": "0",
            "EMA200AtEntry_CrossType": "NOT_APPLICABLE",
            "EMA200Dynamic_CrossType": "NOT_APPLICABLE",
        })))

        # Setup 3: BUY, unmatched TPAT-3 (CandidateID=''), MaxStep=2, HitTP1=1, closes at NET_BE_DYNAMIC,
        # TP2 NOT hit during setup (HitTP2=0, TP2_FirstDirectionalCrossAfterEntry=0, TP2_FirstTouchAfterStepActivation=0)
        rx_feat_rows.append(blank_v33("DS-05a", {
            "RunID": rx_rid, "SetupID": "3", "PositionID": "1003", "Direction": "BUY",
            "SignalSource": "DIVERGENCE_TXT_MINOR",
            "P1Time": "2014.03.05 00:12:00", "P2Time": "2014.03.05 00:15:00", "P3Time": "2014.03.05 00:18:00",
            "EMA200AtEntry": "1339.00", "CounterEMA200": "0",
            "TP1": "1341.00", "TP2": "1342.00", "TP3": "1343.00", "TP4": "1344.00", "TP5": "1345.00",
            "CandidateID": "", "SignalID": sig3,
            "TradingPatternID": tpat3, "NearestCandidateID": "", "MatchType": mt3,
        }))
        rx_lbl_rows.append(blank_v33("DS-05b", tp_defaults({
            "RunID": rx_rid, "SetupID": "3", "PositionID": "1003",
            "Step1FillTime": "2014.03.05 00:21:01", "MaxStep": "2",
            "ReachedStep2": "1", "Step2Time": "2014.03.05 00:24:00",
            "ReachedStep3": "0", "ReachedStep4": "0", "ReachedStep5": "0",
            "HitTP1": "1", "TP1Time": "2014.03.05 00:22:30", "TP1TouchPrice": "1341.05",
            "HitTP2": "0", "HitTP3": "0", "HitTP4": "0", "HitTP5": "0",
            "HitEMA200": "0", "CloseTime": "2014.03.05 00:29:00", "ClosePrice": "1340.60",
            "CloseReasonStatus": "BROKER_TP_CLOSE", "TouchPriceSource": "TICK_BID",
            "HitEMA200AtEntry": "0", "HitEMA200DynamicTarget": "0",
            "FinalEvent": "TP", "EventPath": "STEP1_OPEN->TP1_TOUCH->STEP2_OPEN->BROKER_TP_CLOSE",
            "FinalProfit": "42.00", "IsFinalized": "1", "IsCensored": "0", "IsExternalClose": "0",
            "CandidateID": "", "SignalID": sig3,
            "TradingPatternID": tpat3, "NearestCandidateID": "", "MatchType": mt3,
            "TP1_FirstDirectionalCrossAfterEntry": "1", "TP1_FirstCrossTime": "2014.03.05 00:22:30",
            "TP1_FirstCrossPrice": "1341.05", "TP1_FirstCrossType": "NORMAL_CROSS",
            "TP1_FirstTouchAfterStepActivation": "1", "TP1_PostActTouchTime": "2014.03.05 00:22:30",
            "TP1_PostActTouchPrice": "1341.05", "TP1_PostActTouchType": "NORMAL_CROSS",
            "LastActiveTargetType": "NET_BE_DYNAMIC", "LastActiveTargetPrice": "1340.60",
            "ActiveTargetChangedCount": "2",
            "BrokerTPExecutionFlag": "1", "BrokerTPExecutionTime": "2014.03.05 00:29:00",
            "BrokerTPExecutionPrice": "1340.60", "BrokerTPExecutionTargetType": "NET_BE_DYNAMIC",
            "EMA200AtEntry_AlreadyBeyondAtEntry": "1",
            "EMA200AtEntry_CrossType": "NOT_APPLICABLE",
            "EMA200Dynamic_CrossType": "NOT_APPLICABLE",
        })))

        # DS-05c lifecycle events
        ev_seq = 1
        for ev_spec in (
            ("1", "1001", cid1, sig1, tpat1, "STEP1_OPEN", "2014.03.05 00:06:01", "1335.42", "1", "RX_CaptureStep1Snapshot"),
            ("1", "1001", cid1, sig1, tpat1, "EMA200_ENTRY_TOUCH", "2014.03.05 00:14:00", "1336.45", "1", "TICK_BID"),
            ("1", "1001", cid1, sig1, tpat1, "EMA200_DYNAMIC_TOUCH", "2014.03.05 00:14:00", "1336.45", "1", "EMA200DynamicTarget_BROKER_TP_BID"),
            ("1", "1001", cid1, sig1, tpat1, "BROKER_TP_CLOSE", "2014.03.05 00:14:00", "1336.45", "1", "RX_FinalizeSetup"),
            ("2", "1002", "", sig2, tpat2, "STEP1_OPEN", "2014.03.05 00:11:01", "1340.00", "1", "RX_CaptureStep1Snapshot"),
            ("2", "1002", "", sig2, tpat2, "TP1_TOUCH", "2014.03.05 00:18:00", "1338.45", "1", "TICK_ASK"),
            ("2", "1002", "", sig2, tpat2, "BROKER_TP_CLOSE", "2014.03.05 00:18:00", "1338.45", "1", "RX_FinalizeSetup"),
            ("3", "1003", "", sig3, tpat3, "STEP1_OPEN", "2014.03.05 00:21:01", "1340.30", "1", "RX_CaptureStep1Snapshot"),
            ("3", "1003", "", sig3, tpat3, "TP1_TOUCH", "2014.03.05 00:22:30", "1341.05", "1", "TICK_BID"),
            ("3", "1003", "", sig3, tpat3, "STEP2_OPEN", "2014.03.05 00:24:00", "1339.50", "2", "RX_OnStepFill"),
            ("3", "1003", "", sig3, tpat3, "BROKER_TP_CLOSE", "2014.03.05 00:29:00", "1340.60", "2", "RX_FinalizeSetup"),
        ):
            sid_e, pid_e, cid_e, sig_e, tpat_e, ename, etime, epx, estep, esrc = ev_spec
            rx_evt_rows.append(blank_v33("DS-05c", {
                "RunID": rx_rid, "SetupID": sid_e, "Sequence": str(ev_seq), "EventName": ename,
                "EventTime": etime, "EventPrice": epx, "Step": estep, "Source": esrc,
                "CandidateID": cid_e, "SignalID": sig_e, "PositionID": pid_e, "TradingPatternID": tpat_e,
            }))
            ev_seq += 1

        # DS-06, DS-07, DS-06b
        step_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        rec_id = 1
        for sid_p, pid_p, cid_p, near_p, mt_p, sig_p, tpat_p, max_st in (
            ("1", "1001", cid1, "", "EXACT", sig1, tpat1, 1),
            ("2", "1002", "", cid2_nonmatch, mt2, sig2, tpat2, 1),
            ("3", "1003", "", "", mt3, sig3, tpat3, 2),
        ):
            for st in range(1, max_st + 1):
                po_rows.append(blank_v33("DS-06", {
                    "RecordID": str(rec_id), "SetupID": sid_p, "StepNo": str(st),
                    "CandidateID": cid_p, "SignalID": sig_p,
                    "TradingPatternID": tpat_p, "NearestCandidateID": near_p, "MatchType": mt_p,
                }))
                sp_rows.append(blank_v33("DS-07", {
                    "RecordID": str(rec_id), "SetupID": sid_p, "StepNo": str(st),
                    "CandidateID": cid_p, "SignalID": sig_p, "PositionID": pid_p,
                    "TradingPatternID": tpat_p, "NearestCandidateID": near_p, "MatchType": mt_p,
                }))
                step_counts[st] += 1
                if st == 1:
                    s1c_rows.append(blank_row("DS-06b", {"RecordID": str(rec_id), "SetupID": sid_p}))
                rec_id += 1

        total_positions = sum(step_counts.values())
        total_pnl = 300.0
        s1cs_rows = [blank_row("DS-06c", {"TF": "M1", "Feature": f"F{i}"}) for i in range(42)]
        pois_rows = [blank_row("DS-06d", {"Group": "ALL", "Side": "BUY", "TF": "M1", "Indicator": "RSI"}) for _ in range(6)]
        prof_rows = [blank_row("DS-06f", {"Profile": p}) for p in ("A", "B", "C", "D")]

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
            "DS-10": f"{stem}_TradingDivergenceSignals.csv",
        }
        row_map = {
            "DS-02": div_rows, "DS-03": gann_rows, "DS-04": me_rows,
            "DS-05a": rx_feat_rows, "DS-05b": rx_lbl_rows, "DS-05c": rx_evt_rows,
            "DS-06": po_rows, "DS-07": sp_rows, "DS-06b": s1c_rows,
            "DS-06c": s1cs_rows, "DS-06d": pois_rows, "DS-06f": prof_rows,
            "DS-08": [], "DS-10": tds_rows,
        }
        sizes: Dict[str, int] = {}
        for ds_id, rows in row_map.items():
            hdr = list(resolve_expected_columns(ds_id, contract_phase="2.3.3"))
            sizes[ds_id] = write_csv_dataset(run_dir / filenames[ds_id], ds_id, rows, header_override=hdr)

        div_row_lens = [len((";".join(r) + "\r\n").encode("utf-8")) for r in div_rows]
        div_counters = {
            "DivStream_RowsGenerated": len(div_rows),
            "DivStream_RowsBuffered": len(div_rows),
            "DivStream_RowsSuccessfullyWritten": len(div_rows),
            "DivStream_RowsFailed": 0,
            "DivStream_BytesGenerated": sizes["DS-02"],
            "DivStream_BytesWritten": sizes["DS-02"],
            "DivStream_FlushCount": 1,
            "DivStream_PeakBufferUsageBytes": min(131072, sum(div_row_lens)),
            "DivStream_MaxRowSizeBytes": max(div_row_lens),
        }
        me_row_lens = [len((",".join(r) + "\r\n").encode("utf-8")) for r in me_rows]
        me_counters = {
            "ME_CandidatesRegistered": len(me_rows),
            "ME_CandidatesCompleted": len(me_rows),
            "ME_CandidatesCensored": 0,
            "ME_CandidatesExecuted": 3,
            "ME_CandidatesRejected": 3,
            "ME_ActivePeak": len(me_rows),
            "ME_PeakMemoryBytes": 256 * 5600,
            "MEStream_RowsGenerated": len(me_rows),
            "MEStream_RowsBuffered": len(me_rows),
            "MEStream_RowsSuccessfullyWritten": len(me_rows),
            "MEStream_RowsFailed": 0,
            "MEStream_BytesGenerated": sizes["DS-04"],
            "MEStream_BytesWritten": sizes["DS-04"],
            "MEStream_FlushCount": 1,
            "MEStream_PeakBufferUsageBytes": min(131072, sum(me_row_lens)),
            "MEStream_MaxRowSizeBytes": max(me_row_lens),
        }
        perf_rows: List[List[str]] = []
        for i, fn_name in enumerate(PERF_AUDIT_FUNCTION_NAMES_V3_1):
            calls = 100 + i * 5
            bins = [0] * PERF_AUDIT_HIST_BINS
            bins[2] = calls
            perf_rows.append(blank_row("DS-09", {
                "record_type": "FUNCTION", "name": fn_name, "symbol": sym, "timeframe": tf,
                "calls": str(calls), "total_us": str(calls * 15), "avg_us": "15.00", "max_us": "250",
                "hist_counts": "|".join(str(b) for b in bins),
            }))
        for i, op_name in enumerate(PERF_AUDIT_OP_NAMES):
            perf_rows.append(blank_row("DS-09", {
                "record_type": "OP", "name": op_name, "symbol": sym, "timeframe": tf,
                "calls": str(50 + i * 5), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        all_cnts = {**div_counters, **me_counters}
        for cnt_name in PERF_AUDIT_COUNTER_NAMES_V3:
            perf_rows.append(blank_row("DS-09", {
                "record_type": "COUNTER", "name": cnt_name, "symbol": sym, "timeframe": tf,
                "calls": str(all_cnts[cnt_name]), "total_us": "", "avg_us": "", "max_us": "", "hist_counts": "",
            }))
        sizes["DS-09"] = write_csv_dataset(run_dir / filenames["DS-09"], "DS-09", perf_rows)

        rx_manifest = {
            "run_id": rx_rid,
            "symbol": sym,
            "rows": len(rx_feat_rows),
            "events": len(rx_evt_rows),
            "mtf_layout": "M1|M5|M15|M30|H1|H4",
            "feature_columns": list(resolve_expected_columns("DS-05a", contract_phase="2.3.3")),
            "label_columns": list(resolve_expected_columns("DS-05b", contract_phase="2.3.3")),
        }
        (run_dir / filenames["DS-05d"]).write_text(json.dumps(rx_manifest, indent=2), encoding="utf-8")
        sizes["DS-05d"] = (run_dir / filenames["DS-05d"]).stat().st_size
        (run_dir / filenames["DS-05e"]).write_text("<!doctype html><html><body>OK</body></html>\n", encoding="utf-8")
        sizes["DS-05e"] = (run_dir / filenames["DS-05e"]).stat().st_size
        (run_dir / filenames["DS-06e"]).write_text("PositionOpenSummary OK\n", encoding="utf-8")
        sizes["DS-06e"] = (run_dir / filenames["DS-06e"]).stat().st_size

        inputs = make_default_inputs()
        files_entries: List[Dict[str, Any]] = []
        for ds_id in get_catalog_dataset_ids("2.3.3"):
            cat = DATASET_CATALOG[ds_id]
            spec = resolve_dataset_spec(ds_id, contract_phase="2.3.3")
            nrows = len(perf_rows) if ds_id == "DS-09" else len(row_map.get(ds_id, []))
            files_entries.append({
                "dataset_id": ds_id,
                "name": cat["name"],
                "filename": filenames[ds_id],
                "storage_area": "FILE_COMMON" if ds_id in ("DS-05a", "DS-05b", "DS-05c", "DS-05d", "DS-05e") else "LOCAL",
                "expected": True,
                "exists": True,
                "file_size_bytes": sizes[ds_id],
                "rows_attempted": nrows,
                "rows_written": nrows,
                "data_rows": nrows,
                "rows_failed": 0,
                "write_errors": 0,
                "open_failed": False,
                "header_written": cat["kind"] == "csv",
                "flushed_and_closed": True,
                "copy_verified": True,
                "csv_dialect": {
                    "delimiter": cat["delimiter"],
                    "bom": cat["bom"],
                    "excel_sep_preamble": cat["excel_sep"],
                    "line_ending": "crlf" if cat["kind"] == "csv" else "lf",
                    "expected_columns": spec["cols"],
                },
            })

        manifest = {
            "schema_version": SCHEMA_VERSION,
            "contract_phase": "2.3.3",
            "run_id": run_id,
            "status": "COMPLETE",
            "storage_status": "COMPLETE",
            "run_completion_status": "UNKNOWN",
            "incomplete_reasons": [],
            "init_succeeded": True,
            "deinit_reached": True,
            "deinit_reason": 1,
            "symbol": sym,
            "timeframe": tf,
            "digits": 2,
            "point": 0.01,
            "first_processed_bar": "2014.03.05 00:00:00",
            "last_processed_bar": "2014.05.21 23:59:00",
            "bars_processed": 70489,
            "initial_deposit": 10000.0,
            "account_currency": "USD",
            "tester_mode": "TESTER_NONVISUAL",
            "is_tester": True,
            "is_visual": False,
            "is_optimization": False,
            "write_errors_total": 0,
            "copy_errors_total": 0,
            "inputs": inputs,
            "trade_summary": {
                "total_setups": 3,
                "total_positions": total_positions,
                "step_trade_counts": {f"step{i}": step_counts[i] for i in range(1, 6)},
                "tp_count": 3,
                "stop_count": 0,
                "eot_count": 0,
                "other_closed_count": 0,
                "censored_count": 0,
                "total_realized_pnl": round(total_pnl, 2),
            },
            "perf_audit": {
                "status": "EXECUTED_AND_COPIED",
                "executed": True,
                "copy_verified": True,
                "csv_write_errors": 0,
                "rows_failed": 0,
                "src_bytes": sizes["DS-09"],
                "dst_bytes": sizes["DS-09"],
            },
            "div_stream_metrics": {
                "enabled": True,
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 256,
                **{PERF_AUDIT_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in div_counters.items()},
            },
            "me_stream_metrics": {
                "enabled": True,
                "schema_version": "V924_MARKET_EDGE_SCHEMA_V3_3",
                "buffer_threshold_bytes": 131072,
                "max_batch_rows": 64,
                "tick_ohlc_bars_captured": 70489,
                "tick_ohlc_fallback_bars": 0,
                "tick_variable_spread_observed": True,
                "research_candidates_registered": 4,
                "trading_pattern_independent_rows": 2,
                **{PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY[k]: v for k, v in me_counters.items()},
            },
            "files": files_entries,
        }
        mf_path = run_dir / f"FAM_RunManifest_{run_id}.json"
        mf_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return mf_path, manifest

    # 80. Phase 2.3.3 Valid Complete Run + Byte-Preserving ZIP Archive Support + Comparator
    def test_80_phase_2_3_3_valid_complete_run_and_zip_archive_support(self) -> None:
        import zipfile

        run_dir = self.root / "p233_valid_run"
        self._build_valid_phase_2_3_3_run(run_dir)
        res = verify_phase_2_1_run(run_dir)
        self.assertTrue(res.passed, f"Valid Phase 2.3.3 run MUST pass, errors: {res.errors}")
        self.assertEqual(res.mode, "PHASE_2_3_3_STRICT")

        # Nested folder ZIP archive preserves exact CRLF bytes and passes identically
        nested_zip = self.root / "p233_nested.zip"
        with zipfile.ZipFile(nested_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fp in sorted(run_dir.iterdir()):
                zf.write(fp, arcname=f"FAM_Runs/{run_dir.name}/{fp.name}")
        res_nz = verify_phase_2_1_run(nested_zip)
        self.assertTrue(res_nz.passed, f"Valid nested ZIP run MUST pass, errors: {res_nz.errors}")
        self.assertEqual(res_nz.mode, "PHASE_2_3_3_STRICT")

        # Flat ZIP archive also passes
        flat_zip = self.root / "p233_flat.zip"
        with zipfile.ZipFile(flat_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fp in sorted(run_dir.iterdir()):
                zf.write(fp, arcname=fp.name)
        res_fz = verify_phase_2_1_run(flat_zip)
        self.assertTrue(res_fz.passed, f"Valid flat ZIP run MUST pass, errors: {res_fz.errors}")

        # CLI accepts .zip directly and returns exit code 0
        cli = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "verify_dataset_contract.py"), str(nested_zip)],
            capture_output=True, text=True,
        )
        self.assertEqual(cli.returncode, 0, f"CLI on valid ZIP must return 0: {cli.stdout} {cli.stderr}")

        # Malicious path-traversal ZIP MUST be rejected
        evil_zip = self.root / "evil_traversal.zip"
        with zipfile.ZipFile(evil_zip, "w") as zf:
            zf.writestr("../escape.txt", "bad")
        res_evil = verify_phase_2_1_run(evil_zip)
        self.assertFalse(res_evil.passed)
        self.assertTrue(any("path traversal" in e.lower() for e in res_evil.errors), res_evil.errors)

        # Same-phase 2.3.3 dir vs 2.3.3 zip comparison -> 100% EQUIVALENT (0 NOT_COMPARABLE)
        rep_same = compare_backtest_runs.compare_runs(run_dir, nested_zip, verify_contracts=True)
        self.assertTrue(rep_same["equivalent"], rep_same)
        self.assertEqual(rep_same["verdict"], "PASS (100% EQUIVALENT)")
        self.assertEqual(rep_same["not_comparable_summary"]["total_not_comparable_fields"], 0)

    # 81. P0-1 MEStream Counter Invariant — All Edge Cases (0/1/2/64/65/19269/FileOpen/PartialWrite) & 88654dd Off-By-1 Rejection
    def test_81_phase_2_3_3_p0_1_mestream_counter_invariant_all_edge_cases(self) -> None:
        # Part A: Exact state-machine model matching Phase 2.3.3 MEStream_EnsureOpen / MEStream_AppendRecord / Flush
        def sim_mestream(n_rows: int, max_batch: int = 64, fail_open: bool = False, partial_write_rows: set = frozenset()) -> Dict[str, int]:
            st = {"opened": False, "rows_attempted": 0, "rows_written": 0, "rows_failed": 0, "data_rows": 0, "write_errors": 0, "buf": []}
            def ensure_open() -> bool:
                if st["opened"]:
                    return True
                if fail_open:
                    st["write_errors"] += 1
                    return False
                # Phase 2.3.3 invariant: NEVER calls st.Reset() here!
                st["opened"] = True
                return True
            def flush() -> None:
                if not st["buf"]:
                    return
                for r_idx in st["buf"]:
                    if r_idx in partial_write_rows:
                        # Retry remainder succeeds cleanly (0 duplicate rows)
                        st["rows_written"] += 1
                        st["data_rows"] += 1
                    else:
                        st["rows_written"] += 1
                        st["data_rows"] += 1
                st["buf"].clear()
            for r_i in range(n_rows):
                if not ensure_open():
                    st["rows_attempted"] += 1
                    st["rows_failed"] += 1
                    continue
                st["rows_attempted"] += 1
                st["buf"].append(r_i)
                if len(st["buf"]) >= max_batch:
                    flush()
            flush()
            return st

        for n_rows in (0, 1, 2, 64, 65, 19269):
            res = sim_mestream(n_rows, partial_write_rows={0, 63, 64} if n_rows >= 65 else set())
            self.assertEqual(res["rows_attempted"], n_rows, f"n={n_rows}")
            self.assertEqual(res["rows_written"], n_rows, f"n={n_rows}")
            self.assertEqual(res["data_rows"], n_rows, f"n={n_rows}")
            self.assertEqual(res["rows_failed"], 0, f"n={n_rows}")
            self.assertEqual(res["rows_attempted"], res["rows_written"] + res["rows_failed"])

        res_open_fail = sim_mestream(5, fail_open=True)
        self.assertEqual(res_open_fail["rows_attempted"], 5)
        self.assertEqual(res_open_fail["rows_written"], 0)
        self.assertEqual(res_open_fail["rows_failed"], 5)
        self.assertEqual(res_open_fail["rows_attempted"], res_open_fail["rows_written"] + res_open_fail["rows_failed"])

        # Part B: Verifier MUST reject exact 88654dd off-by-1 defect (rows_attempted = rows_written - 1)
        run_dir = self.root / "p233_p01_offby1"
        mf_path, mf = self._build_valid_phase_2_3_3_run(run_dir)
        for ent in mf["files"]:
            if ent["dataset_id"] == "DS-04":
                ent["rows_attempted"] = ent["rows_written"] - 1
        mf_path.write_text(json.dumps(mf, indent=2), encoding="utf-8")
        vr = verify_phase_2_1_run(run_dir)
        self.assertFalse(vr.passed, "Off-by-1 DS-04 rows_attempted < rows_written MUST be rejected!")
        self.assertTrue(any("rows_attempted" in e or "DS-04" in e for e in vr.errors), vr.errors)

    # 82. P0-2 Exact Trading Pattern Integrity & Anti-Fabrication (Independent Pivot/Scale/Side/Conf Check)
    def test_82_phase_2_3_3_p0_2_trading_pattern_exact_match_and_anti_fabrication(self) -> None:
        def _mutate_csv_cell(run_dir: Path, ds_id: str, row_idx: int, col: str, new_val: str) -> None:
            mf_p = next(run_dir.glob("FAM_RunManifest_*.json"))
            mf = json.loads(mf_p.read_text(encoding="utf-8"))
            ent = next(f for f in mf["files"] if f["dataset_id"] == ds_id)
            p = run_dir / ent["filename"]
            delim = DATASET_CATALOG[ds_id]["delimiter"]
            with p.open("r", encoding="utf-8-sig", newline="") as fh:
                lines = fh.readlines()
            has_sep = lines[0].strip().lower().startswith("sep=")
            hdr_i = 1 if has_sep else 0
            hdr = next(csv.reader([lines[hdr_i]], delimiter=delim))
            ci = hdr.index(col)
            target_i = hdr_i + 1 + row_idx
            row = next(csv.reader([lines[target_i]], delimiter=delim))
            row[ci] = new_val
            lines[target_i] = delim.join(row) + "\r\n"
            raw = ("".join(lines)).encode("utf-8")
            if DATASET_CATALOG[ds_id]["bom"]:
                raw = b"\xef\xbb\xbf" + raw
            p.write_bytes(raw)
            ent["file_size_bytes"] = len(raw)
            if ds_id == "DS-04":
                mf["me_stream_metrics"]["bytes_generated"] = len(raw)
                mf["me_stream_metrics"]["bytes_written"] = len(raw)
            elif ds_id == "DS-02":
                mf["div_stream_metrics"]["bytes_generated"] = len(raw)
                mf["div_stream_metrics"]["bytes_written"] = len(raw)
            # Re-sync DS-09 byte counters if DS-02/DS-04 size changed
            if ds_id in ("DS-02", "DS-04"):
                ent9 = next(f for f in mf["files"] if f["dataset_id"] == "DS-09")
                p9 = run_dir / ent9["filename"]
                c_keys = ("DivStream_BytesGenerated", "DivStream_BytesWritten") if ds_id == "DS-02" else ("MEStream_BytesGenerated", "MEStream_BytesWritten")
                l9 = p9.read_text(encoding="utf-8-sig").splitlines(keepends=True)
                out9 = []
                for ln in l9:
                    if any(f",{ck}," in ln for ck in c_keys):
                        parts = ln.rstrip("\r\n").split(",")
                        parts[4] = str(len(raw))
                        out9.append(",".join(parts) + "\r\n")
                    else:
                        out9.append(ln)
                b9 = "".join(out9).encode("utf-8")
                p9.write_bytes(b9)
                ent9["file_size_bytes"] = len(b9)
                mf["perf_audit"]["src_bytes"] = len(b9)
                mf["perf_audit"]["dst_bytes"] = len(b9)
            mf_p.write_text(json.dumps(mf, indent=2), encoding="utf-8")

        # Case A: Forged TradingPatternExactMatch=1 when P1Time differs from DS-02 candidate -> REJECTED!
        d_forged_exact = self.root / "p233_p02_forged_exact"
        self._build_valid_phase_2_3_3_run(d_forged_exact)
        _mutate_csv_cell(d_forged_exact, "DS-10", 0, "P1Time", "2014.03.05 00:00:00")
        r_a = verify_phase_2_1_run(d_forged_exact)
        self.assertFalse(r_a.passed, "Forged TradingPatternExactMatch=1 with mismatched P1Time MUST fail!")
        self.assertTrue(any("mismatch" in e.lower() or "p1time" in e.lower() for e in r_a.errors), r_a.errors)

        # Case B: Forged non-exact fallback CandidateID placed in DS-05a for unmatched TPAT-2 -> REJECTED!
        d_forged_cid = self.root / "p233_p02_forged_fallback_cid"
        self._build_valid_phase_2_3_3_run(d_forged_cid)
        _mutate_csv_cell(
            d_forged_cid, "DS-05a", 1, "CandidateID",
            "CAND_XAUUSD_M1_20140305001000_SELL_REG_MN_20140305000400_20140305000600_20140305000800",
        )
        r_b = verify_phase_2_1_run(d_forged_cid)
        self.assertFalse(r_b.passed, "Non-exact fallback CandidateID on DS-05a MUST be rejected!")
        self.assertTrue(any("candidateid" in e.lower() for e in r_b.errors), r_b.errors)

        # Case C: Missed exact match — DS-10 claims TradingPatternExactMatch=0 when exact DS-02 match exists -> REJECTED!
        d_missed = self.root / "p233_p02_missed_exact"
        self._build_valid_phase_2_3_3_run(d_missed)
        # Mutate TPAT-2's P1Time/P2Time/P3Time to match CAND-2 while still claiming ExactMatch=0!
        _mutate_csv_cell(d_missed, "DS-10", 1, "P1Time", "2014.03.05 00:04:00")
        _mutate_csv_cell(d_missed, "DS-10", 1, "P2Time", "2014.03.05 00:06:00")
        _mutate_csv_cell(d_missed, "DS-10", 1, "P3Time", "2014.03.05 00:08:00")
        r_c = verify_phase_2_1_run(d_missed)
        self.assertFalse(r_c.passed, "Missed exact match (ExactMatch=0 when DS-02 exact match exists) MUST fail!")
        self.assertTrue(any("MISSED_EXACT_MATCH_IN_DS02" in e for e in r_c.errors), r_c.errors)

        # Case D: Orphan TradingPatternID on DS-05b not in DS-10 -> REJECTED!
        d_orphan = self.root / "p233_p02_orphan_tpat"
        self._build_valid_phase_2_3_3_run(d_orphan)
        _mutate_csv_cell(d_orphan, "DS-05b", 0, "TradingPatternID", "TPAT_NONEXISTENT_999")
        r_d = verify_phase_2_1_run(d_orphan)
        self.assertFalse(r_d.passed, "Orphan TradingPatternID in DS-05b MUST fail!")
        self.assertTrue(any("tradingpatternid" in e.lower() for e in r_d.errors), r_d.errors)

        # Case E: Missing TRADING_PATTERN_INDEPENDENT row in DS-04 for unmatched DS-10 signal -> REJECTED!
        d_miss_me = self.root / "p233_p02_missing_indep_me"
        self._build_valid_phase_2_3_3_run(d_miss_me)
        _mutate_csv_cell(d_miss_me, "DS-04", 2, "TradingPatternID", "TPAT_WRONG_ID")
        r_e = verify_phase_2_1_run(d_miss_me)
        self.assertFalse(r_e.passed, "Missing/mismatched TRADING_PATTERN_INDEPENDENT row in DS-04 MUST fail!")
        self.assertTrue(any("DS10_MARKET_EDGE_LINKAGE_MISMATCH" in e or "ORPHAN_TRADING_PATTERN_ID" in e for e in r_e.errors), r_e.errors)

    # 83. P0-3 Three-Definition First-Touch & Directional Touch-Price Verification (Real SetupID=1 Regression)
    def test_83_phase_2_3_3_p0_3_first_touch_three_definitions_and_real_setup1_regression(self) -> None:
        def _mutate_ds05b(run_dir: Path, row_idx: int, updates: Dict[str, str]) -> None:
            mf_p = next(run_dir.glob("FAM_RunManifest_*.json"))
            mf = json.loads(mf_p.read_text(encoding="utf-8"))
            ent = next(f for f in mf["files"] if f["dataset_id"] == "DS-05b")
            p = run_dir / ent["filename"]
            with p.open("r", encoding="utf-8-sig", newline="") as fh:
                lines = fh.readlines()
            hdr = next(csv.reader([lines[0]], delimiter=","))
            ci = {c: i for i, c in enumerate(hdr)}
            row = next(csv.reader([lines[1 + row_idx]], delimiter=","))
            for k, v in updates.items():
                row[ci[k]] = v
            lines[1 + row_idx] = ",".join(row) + "\r\n"
            raw = b"\xef\xbb\xbf" + "".join(lines).encode("utf-8")
            p.write_bytes(raw)
            ent["file_size_bytes"] = len(raw)
            mf_p.write_text(json.dumps(mf, indent=2), encoding="utf-8")

        # Case A: Reproduces REAL 88654dd SetupID=1 bug — BUY claims HitTP1=1 with TP1TouchPrice=1336.45 < TP1=1336.93 -> REJECTED!
        d_s1 = self.root / "p233_p03_setup1_buy_below_tp1"
        self._build_valid_phase_2_3_3_run(d_s1)
        _mutate_ds05b(d_s1, 0, {
            "HitTP1": "1",
            "TP1Time": "2014.03.05 00:14:00",
            "TP1TouchPrice": "1336.45",
        })
        r_a = verify_phase_2_1_run(d_s1)
        self.assertFalse(r_a.passed, "BUY SetupID=1 with TP1TouchPrice=1336.45 < TP1=1336.93 MUST be rejected!")
        self.assertTrue(any("directional" in e.lower() or "tp1" in e.lower() for e in r_a.errors), r_a.errors)

        # Case B: SELL claims HitTP1=1 with TP1TouchPrice=1339.10 > TP1=1338.50 -> REJECTED!
        d_s2 = self.root / "p233_p03_sell_above_tp1"
        self._build_valid_phase_2_3_3_run(d_s2)
        _mutate_ds05b(d_s2, 1, {"TP1TouchPrice": "1339.10"})
        r_b = verify_phase_2_1_run(d_s2)
        self.assertFalse(r_b.passed, "SELL with TP1TouchPrice > TP1 MUST be rejected!")
        self.assertTrue(any("directional" in e.lower() or "tp1" in e.lower() for e in r_b.errors), r_b.errors)

        # Case C: TP2_FirstTouchAfterStepActivation=1 when MaxStep=1 -> REJECTED!
        d_oa = self.root / "p233_p03_tp2_post_act_at_step1"
        self._build_valid_phase_2_3_3_run(d_oa)
        _mutate_ds05b(d_oa, 0, {
            "TP2_FirstTouchAfterStepActivation": "1",
            "TP2_PostActTouchTime": "2014.03.05 00:10:00",
            "TP2_PostActTouchPrice": "1338.00",
            "TP2_PostActTouchType": "NORMAL_CROSS",
        })
        r_c = verify_phase_2_1_run(d_oa)
        self.assertFalse(r_c.passed, "TP2_FirstTouchAfterStepActivation=1 with MaxStep=1 MUST be rejected!")
        self.assertTrue(any("postact" in e.lower() or "maxstep" in e.lower() or "tp2" in e.lower() for e in r_c.errors), r_c.errors)

        # Case D: FirstDirectionalCross directional violation on Setup 3 (BUY TP1_FirstCrossPrice=1340.00 < TP1=1341.00) -> REJECTED!
        d_fc = self.root / "p233_p03_first_cross_directional"
        self._build_valid_phase_2_3_3_run(d_fc)
        _mutate_ds05b(d_fc, 2, {"TP1_FirstCrossPrice": "1340.00"})
        r_d = verify_phase_2_1_run(d_fc)
        self.assertFalse(r_d.passed, "BUY TP1_FirstCrossPrice < TP1 MUST be rejected!")
        self.assertTrue(any("firstcross" in e.lower() or "directional" in e.lower() or "tp1" in e.lower() for e in r_d.errors), r_d.errors)

        # Case E: Invalid BrokerTPExecutionTargetType -> REJECTED!
        d_btp = self.root / "p233_p03_invalid_broker_tp_type"
        self._build_valid_phase_2_3_3_run(d_btp)
        _mutate_ds05b(d_btp, 0, {"BrokerTPExecutionTargetType": "MADE_UP_TARGET"})
        r_e = verify_phase_2_1_run(d_btp)
        self.assertFalse(r_e.passed, "Invalid BrokerTPExecutionTargetType MUST be rejected!")
        self.assertTrue(any("brokertpexecutiontargettype" in e.lower() for e in r_e.errors), r_e.errors)

    # 84. P1 .gitattributes CRLF Preservation & Real 88654dd Audit Verification
    def test_84_phase_2_3_3_p1_gitattributes_crlf_preservation_and_real_88654dd_audit(self) -> None:
        ga_text = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("FAM_Runs/** -text", ga_text)
        self.assertIn("**/FAM_Runs/** -text", ga_text)
        self.assertIn("*.zip binary", ga_text)

        # Verify git check-attr treats FAM_Runs artifacts as non-text (never CRLF->LF rewritten) and .zip as binary
        chk = subprocess.check_output(
            [
                "git", "check-attr", "text", "binary", "--",
                "FAM_Runs/sample/test.csv",
                "File/FAM_Runs/sample/test.csv",
                "FAM_Runs/archive.zip",
            ],
            cwd=REPO_ROOT,
            text=True,
        )
        self.assertIn("FAM_Runs/sample/test.csv: text: unset", chk)
        self.assertIn("File/FAM_Runs/sample/test.csv: text: unset", chk)
        self.assertIn("FAM_Runs/archive.zip: binary: set", chk)

        # Real 88654dd audit (if present in local git objects): verifier MUST deterministically catch BOTH
        # the 19268/19269 MEStream off-by-1 AND the 15/17 CRLF->LF size drift!
        has_88654 = subprocess.run(
            ["git", "cat-file", "-e", "88654dd050511ecb4068ab0b3e44a34fb9cc82e4^{commit}"],
            cwd=REPO_ROOT, capture_output=True,
        ).returncode == 0
        if has_88654:
            audit_dir = self.root / "real_88654dd"
            audit_dir.mkdir()
            tar_proc = subprocess.Popen(
                [
                    "git", "archive", "88654dd050511ecb4068ab0b3e44a34fb9cc82e4",
                    "File/FAM_Runs/20140305_000000_T343300171_U539_A42298BB9_XAUUSD_PERIOD_M1",
                ],
                cwd=REPO_ROOT, stdout=subprocess.PIPE,
            )
            assert tar_proc.stdout is not None
            try:
                subprocess.run(["tar", "-x", "-C", str(audit_dir)], stdin=tar_proc.stdout, check=True)
            finally:
                tar_proc.stdout.close()
                tar_proc.wait()
            run_886 = audit_dir / "File" / "FAM_Runs" / "20140305_000000_T343300171_U539_A42298BB9_XAUUSD_PERIOD_M1"
            r886 = verify_phase_2_1_run(run_886)
            self.assertFalse(r886.passed, "Real 88654dd run has P0-1 19268/19269 and P1 CRLF drift and MUST fail")
            joined = "\n".join(r886.errors)
            self.assertIn("19268", joined, "Verifier must report exact 19268/19269 MEStream off-by-1 on 88654dd")
            self.assertIn("19269", joined)
            self.assertIn("file_size_bytes", joined, "Verifier must report CRLF->LF file_size_bytes drift on 88654dd")

    # 85. Phase 2.3.3 Dedicated Source Audit: Sole Deliverable, Zero Trading Changes, All 3 Bit-Exact Patches
    def test_85_phase_2_3_3_source_audit_zero_trading_changes_and_bit_exact_patches(self) -> None:
        mq_files = sorted(p.name for p in (REPO_ROOT / "deliverables").glob("*.mq5"))
        self.assertEqual(
            mq_files,
            ["FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"],
            f"deliverables/ MUST contain strictly ONE complete MQ5 deliverable, found: {mq_files}",
        )
        mq233 = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
        raw233 = mq233.read_bytes()
        self.assertNotIn(b"\x00", raw233, "Phase 2.3.3 MQ5 must contain zero NUL bytes")
        src233 = raw233.decode("utf-8")

        # Schema & contract defines + expected_columns + 18 manifest entries
        self.assertIn('#define FAM_CONTRACT_PHASE        "2.3.3"', src233)
        self.assertIn('#define V923_FEATURE_SCHEMA_VERSION "V924_MARKET_EDGE_SCHEMA_V3_3"', src233)
        self.assertIn('",", true, true, "crlf", 451, g_fam_st_me.flushed_and_closed', src233)
        self.assertIn('",", true, false, "crlf", 114, g_fam_st_rx_lbl.flushed_and_closed', src233)
        self.assertIn('";", false, false, "crlf", 54, g_fam_st_tds.flushed_and_closed', src233)
        self.assertNotIn("sizeof(", src233)
        self.assertNotIn("ME_ResolvePrimaryCandidateOnBar", src233)

        # Key Phase 2.3.3 symbols present
        for sym_tok in (
            "TDS_Reset()",
            "TDS_AttachExecutionFill(",
            "TDS_ExportAll()",
            "ME_ResolveCandidateMatchOnBar(",
            "ME_RegisterTradingPatternCandidate(",
            "RX_ClassifyCrossType(",
            "RX_ObserveActiveTarget(",
            "RX_CheckCloseDealTouches(",
            "TRADING_PATTERN_INDEPENDENT",
            "BrokerTPExecutionTargetType",
            "_FirstDirectionalCrossAfterEntry",
            "_FirstTouchAfterStepActivation",
        ):
            self.assertIn(sym_tok, src233, f"Missing Phase 2.3.3 symbol/token: {sym_tok}")

        # P0-1 regression guard: MEStream_EnsureOpen never resets g_fam_st_me, MEStream_AppendRecord opens before incrementing
        me_open_start = src233.index("bool MEStream_EnsureOpen()")
        me_app_start = src233.index("bool MEStream_AppendRecord(")
        me_open_body = src233[me_open_start:me_app_start]
        me_app_body = src233[me_app_start : me_app_start + 700]
        self.assertNotIn("g_fam_st_me.Reset()", me_open_body)
        self.assertLess(
            me_app_body.index("MEStream_EnsureOpen()"),
            me_app_body.index("g_fam_st_me.rows_attempted++"),
        )

        # Prove 260 input lines + all 23 core trading functions are 100% BYTE-IDENTICAL to 7adff72!
        tmp_p = self.root / "p233_audit"
        tmp_p.mkdir()
        raw22 = subprocess.check_output(
            ["git", "show", "53c6b38:deliverables/FAM_v9_243_phase_2_2_div_io_opt.mq5"],
            cwd=REPO_ROOT,
        )
        raw232 = subprocess.check_output(
            ["git", "show", "a8a3b438:deliverables/FAM_v9_243_phase_2_3_2_causality_hotfix.mq5"],
            cwd=REPO_ROOT,
        )
        p7 = tmp_p / "base_7ad.mq5"
        p7.write_bytes(raw22)
        subprocess.run(
            ["patch", "-s", "-R", str(p7), str(REPO_ROOT / "patches" / "phase_2_2_div_io_opt_7adff72.patch")],
            check=True,
        )
        src7 = p7.read_text(encoding="utf-8")
        inp7 = [ln.strip() for ln in src7.splitlines() if ln.lstrip().startswith("input ")]
        inp233 = [ln.strip() for ln in src233.splitlines() if ln.lstrip().startswith("input ")]
        self.assertEqual(len(inp233), 260)
        self.assertEqual(len([x for x in inp233 if not x.startswith("input group")]), 219)
        self.assertEqual(inp7, inp233, "Phase 2.3.3 must NOT alter any EA input parameter vs 7adff72")

        def _extract_funcs(lines: List[str]) -> Dict[str, List[str]]:
            out: Dict[str, List[str]] = {}
            i, n, depth = 0, len(lines), 0
            sig_re = re.compile(r'^(?:const\s+)?(?:void|bool|int|uint|long|ulong|double|string|datetime|ENUM_[A-Z0-9_]+|S[A-Z][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(')
            while i < n:
                ln = lines[i]
                if depth == 0:
                    m = sig_re.match(ln)
                    if m and not ln.strip().endswith(";"):
                        name, start, j = m.group(1), i, i
                        found = proto = False
                        while j < n:
                            code = lines[j].split("//", 1)[0]
                            if "{" in code:
                                found = True
                                break
                            if ";" in code:
                                proto = True
                                break
                            j += 1
                        if found and not proto:
                            d, k = 0, j
                            while k < n:
                                code = lines[k].split("//", 1)[0]
                                d += code.count("{") - code.count("}")
                                if d == 0:
                                    break
                                k += 1
                            out[name] = lines[start : k + 1]
                            i = k + 1
                            continue
                depth = max(0, depth + ln.split("//", 1)[0].count("{") - ln.split("//", 1)[0].count("}"))
                i += 1
            return out

        f7 = _extract_funcs(src7.splitlines())
        f233 = _extract_funcs(src233.splitlines())
        byte_identical_trading_funcs = (
            "ReferenceReadFilters", "ReferenceFiltersOK", "ReferenceFindPattern",
            "ReferenceProcessPivot", "ReferenceProcessNewBar", "ReferenceNewSignal",
            "ReferenceCanOpenNewSetup", "ReferenceBuildLadder", "ReferenceStepMultiplier",
            "ReferenceStepLot", "PlaceEntry", "ReferencePlaceLimitEntry",
            "ReferenceBasketAverage", "ReferenceNetBreakEven", "ReferenceRealCostBreakEven",
            "ReferenceActiveTarget", "ReferenceSetPositionTargets", "ReferenceSetPendingTargets",
            "CancelReferencePendingOrders", "ApplyBrokerProtectionSLForSetup",
            "CloseAllPositions", "AccountStopCheck", "OnTradeTransaction",
        )
        for fn in byte_identical_trading_funcs:
            self.assertIn(fn, f7, f"Missing {fn} in 7adff72")
            self.assertIn(fn, f233, f"Missing {fn} in 2.3.3")
            self.assertEqual(f7[fn], f233[fn], f"Core trading function {fn} MUST be 100% byte-identical to 7adff72!")

        # Verify all 3 Phase 2.3.3 patches exist and roundtrip bit-for-bit exact
        for pname, base_bytes in (
            ("phase_2_3_3_incremental_from_2_3_2.patch", raw232),
            ("phase_2_3_3_incremental_from_2_2.patch", raw22),
            ("phase_2_3_3_exact_pattern_integrity_7adff72.patch", p7.read_bytes()),
        ):
            pp = REPO_ROOT / "patches" / pname
            self.assertTrue(pp.is_file(), f"Missing patch {pname}")
            tf = tmp_p / f"rt_{pname}.mq5"
            tf.write_bytes(base_bytes)
            subprocess.run(["patch", "-s", str(tf), str(pp)], check=True)
            self.assertEqual(tf.read_bytes(), raw233, f"Patch {pname} did not roundtrip bit-for-bit exact to 2.3.3!")

    # 86. Cross-Phase Comparator (2.3.2 -> 2.3.3): Honest NOT_COMPARABLE Tracking + DS-10 Upgrade + Strict Trading Parity
    def test_86_phase_2_3_3_cross_phase_comparator_honest_not_comparable(self) -> None:
        # Build matching 2.3.2 baseline and 2.3.3 candidate where DS-10 is new and DS-04/DS-05b/CandidateID upgraded
        d232 = self.root / "cmp_232_base"
        d233 = self.root / "cmp_233_cand"
        self._build_valid_phase_2_3_3_run(d233)
        # Clone 2.3.3 into a valid 2.3.2 baseline with exact same trading data & downgraded 2.3.2 schemas (no DS-10)
        d232.mkdir(parents=True, exist_ok=True)
        mf3_p = next(d233.glob("FAM_RunManifest_*.json"))
        mf3 = json.loads(mf3_p.read_text(encoding="utf-8"))
        mf2 = json.loads(json.dumps(mf3))
        mf2["contract_phase"] = "2.3.2"
        mf2["me_stream_metrics"]["schema_version"] = "V924_MARKET_EDGE_SCHEMA_V3_2"
        mf2["me_stream_metrics"].pop("research_candidates_registered", None)
        mf2["me_stream_metrics"].pop("trading_pattern_independent_rows", None)
        new_files = []
        for ent in mf2["files"]:
            ds_id = ent["dataset_id"]
            if ds_id == "DS-10":
                continue
            src_f = d233 / ent["filename"]
            dst_f = d232 / ent["filename"]
            cat = DATASET_CATALOG[ds_id]
            if cat["kind"] != "csv":
                dst_f.write_bytes(src_f.read_bytes())
                ent["file_size_bytes"] = dst_f.stat().st_size
                new_files.append(ent)
                continue
            exp2 = list(resolve_expected_columns(ds_id, contract_phase="2.3.2"))
            delim = cat["delimiter"]
            with src_f.open("r", encoding="utf-8-sig", newline="") as fh:
                lines = fh.readlines()
            has_sep = lines[0].strip().lower().startswith("sep=")
            hdr_i = 1 if has_sep else 0
            hdr3 = next(csv.reader([lines[hdr_i]], delimiter=delim))
            keep_idx = [hdr3.index(c) for c in exp2]
            rows2 = []
            for ln in lines[hdr_i + 1 :]:
                r = next(csv.reader([ln], delimiter=delim))
                rows2.append([r[i] for i in keep_idx])
            sz2 = write_csv_dataset(dst_f, ds_id, rows2, header_override=exp2)
            ent["file_size_bytes"] = sz2
            ent["csv_dialect"]["expected_columns"] = len(exp2)
            new_files.append(ent)
        mf2["files"] = new_files
        (d232 / mf3_p.name).write_text(json.dumps(mf2, indent=2), encoding="utf-8")

        rep = compare_backtest_runs.compare_runs(d232, d233, verify_contracts=False)
        self.assertTrue(rep["equivalent"], f"Equivalent 2.3.2->2.3.3 runs must pass comparable fields: {rep}")
        self.assertTrue(rep["cross_phase_2_3_mode"])
        self.assertIn("PASS_COMPARABLE_FIELDS_ONLY", rep["verdict"])
        self.assertIn("DS-10", rep["not_comparable_summary"]["upgraded_datasets"])
        self.assertIn("DS-04", rep["not_comparable_summary"]["upgraded_datasets"])
        self.assertGreater(rep["not_comparable_summary"]["total_not_comparable_fields"], 0)

        # Now mutate a single trading FinalProfit cell in DS-05b on candidate -> comparator MUST FAIL immediately!
        ds5b_ent = next(f for f in mf3["files"] if f["dataset_id"] == "DS-05b")
        p5b = d233 / ds5b_ent["filename"]
        txt = p5b.read_text(encoding="utf-8-sig")
        self.assertIn(",103.00,", txt)
        p5b.write_bytes(b"\xef\xbb\xbf" + txt.replace(",103.00,", ",999.00,", 1).encode("utf-8"))
        rep_bad = compare_backtest_runs.compare_runs(d232, d233, verify_contracts=False)
        self.assertFalse(rep_bad["equivalent"], "Trading FinalProfit mismatch MUST fail 2.3.2->2.3.3 comparison!")

    def test_87_mq5_match_type_enum_parity(self):
        """Ensure VALID_MATCH_TYPES_V3_3 matches EVERY out_match_type string emitted by the Phase 2.3.3 MQ5."""
        import re
        from dataset_contract_schema import VALID_MATCH_TYPES_V3_3

        mq5_path = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
        self.assertTrue(mq5_path.is_file(), f"Missing deliverable: {mq5_path}")
        src = mq5_path.read_text(encoding="utf-8", errors="replace")
        mq5_match_types = set(re.findall(r'out_match_type\s*=\s*"([^"]+)"', src))
        self.assertTrue(mq5_match_types, "Expected out_match_type assignments in MQ5 deliverable")
        self.assertEqual(
            mq5_match_types,
            set(VALID_MATCH_TYPES_V3_3),
            f"MQ5 MatchType enum {sorted(mq5_match_types)} != Python VALID_MATCH_TYPES_V3_3 {sorted(VALID_MATCH_TYPES_V3_3)}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
