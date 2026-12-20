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

import struct
import zlib

from dataset_contract_schema import (  # noqa: E402
    CSV_COLUMN_SCHEMAS,
    DATASET_CATALOG,
    MARKET_EDGE_HORIZONS_MIN,
    PERF_AUDIT_COUNTER_NAMES_V2,
    PERF_AUDIT_COUNTER_NAMES_V3,
    PERF_AUDIT_COUNTER_TO_MANIFEST_KEY,
    PERF_AUDIT_FUNCTION_NAMES,
    PERF_AUDIT_FUNCTION_NAMES_V2,
    PERF_AUDIT_FUNCTION_NAMES_V3,
    PERF_AUDIT_HIST_BINS,
    PERF_AUDIT_ME_COUNTER_NAMES,
    PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY,
    PERF_AUDIT_OP_NAMES,
    REQUIRED_INPUT_NAMES,
    SCHEMA_VERSION,
    resolve_dataset_spec,
    resolve_expected_columns,
)
from verify_dataset_contract import (  # noqa: E402
    decode_and_validate_png,
    verify_legacy_run,
    verify_phase_2_1_run,
)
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
        mq5 = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_2_div_io_opt.mq5"
        self.assertTrue(mq5.is_file(), f"Missing Phase 2.2 deliverable: {mq5}")
        raw = mq5.read_bytes()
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
                "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "STEP1_FILL",
                "EventPrice": "1340.30", "Step": "1", "Source": "TEST",
                "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
            }))
            ev_seq += 1
            if is_tp:
                rx_evt_rows.append(blank_v3("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": f"TP{max_st}_TOUCH",
                    "EventPrice": "1342.10", "Step": str(max_st), "Source": "BrokerTPClose",
                    "CandidateID": cid, "SignalID": sig_id, "PositionID": pid,
                }))
                ev_seq += 1
                rx_evt_rows.append(blank_v3("DS-05c", {
                    "RunID": rx_rid, "SetupID": sid, "Sequence": str(ev_seq), "EventName": "BROKER_TP_CLOSE",
                    "EventPrice": "1342.10", "Step": str(max_st), "Source": "RX_FinalizeSetup",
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
        for ds_id in DATASET_CATALOG:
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

    # 66. On-disk Phase 2.3 MQ5 source invariants & strategy immutability vs Phase 2.2
    def test_66_phase_2_3_mq5_source_invariants(self) -> None:
        mq22 = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_2_div_io_opt.mq5"
        mq23 = REPO_ROOT / "deliverables" / "FAM_v9_243_phase_2_3_market_edge.mq5"
        self.assertTrue(mq23.is_file(), f"Missing Phase 2.3 deliverable: {mq23}")
        raw23 = mq23.read_bytes()
        self.assertNotIn(b"\x00", raw23, "MQ5 deliverable must contain zero NUL bytes")
        src22 = mq22.read_text(encoding="utf-8")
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

        # Verify all 260 input declarations are 100% identical to Phase 2.2
        inp22 = [ln.strip() for ln in src22.splitlines() if ln.lstrip().startswith("input ")]
        inp23 = [ln.strip() for ln in src23.splitlines() if ln.lstrip().startswith("input ")]
        self.assertEqual(inp22, inp23, "Phase 2.3 must not alter any EA input parameter")


if __name__ == "__main__":
    unittest.main(verbosity=2)
