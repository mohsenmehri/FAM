#!/usr/bin/env python3
"""
FAM Dataset Contract Verifier — Phase 2.1.2 (Hardened, Streaming + SQLite)
==========================================================================
Independently validates a FAM Strategy Tester run directory against the
FAM_RUN_MANIFEST_V1 contract (Phase 2.1.2, base v9.243 commit 7adff72).

Security & Integrity Guarantees:
  - NEVER blindly trusts FAM_RunManifest_<RunID>.json: derives mandatory
    datasets independently from schema_version, is_tester, inputs, and
    run trade conditions.
  - Strictly enforces independent storage_status == 'COMPLETE' AND
    run_completion_status against a closed allowlist
    ({'UNKNOWN', 'UNKNOWN_END_OF_RANGE_ZERO_TRADES'}) — rejecting missing
    keys, invalid/invented values, and explicit failure/abort statuses.
  - Validates all 219 exact EA input names from 7adff72.
  - Validates exact column count, exact column names, AND exact column order
    for all 14 CSV datasets via single-pass streaming (zero keep_rows / zero
    in-memory CSV caching).
  - Reconciles trade_summary (tp_count, stop_count, eot_count,
    other_closed_count, censored_count, total_realized_pnl) directly against
    streamed RX_Labels.csv using MQL5's exact event normalization & censoring
    rules and per-row 2-decimal rounding precision bounds.
  - Strictly validates PERF_AUDIT (DS-09) row-by-row: exact 17 FUNCTION names,
    exact 6 OP names, valid record_type ('FUNCTION'/'OP'), canonical order,
    non-negative metrics, symbol/timeframe binding, and 18-bin histogram sums.
  - Checks open_failed and header_written on file entries where applicable.
  - Validates RunID consistency across DivergenceCandidates, GannSignal,
    RX_Features, RX_Labels, RX_SetupLifecycleEvents, and RX_Manifest.
  - Validates screenshot folders & PNG integrity when enabled.
  - Uses a bounded-RAM temporary on-disk SQLite database for duplicate-key
    detection and cross-file relational join verification, scaling to 12-year
    multi-hundred-thousand-row runs.
  - Preserves --legacy mode for pre-Phase-2.1 folders (e.g. origin/main:test1/).

Usage:
  python3 scripts/verify_dataset_contract.py <run_dir> [--legacy] [--json]
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import json
import math
import sqlite3
import struct
import sys
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from dataset_contract_schema import (  # noqa: E402
    CSV_COLUMN_SCHEMAS,
    DATASET_CATALOG,
    DIV_STREAM_MANIFEST_KEYS,
    KNOWN_NONPASS_RUN_COMPLETION_STATUSES,
    MARKET_EDGE_HORIZONS_MIN,
    MARKET_EDGE_HORIZONS_MIN_V3_1,
    ME_STREAM_MANIFEST_KEYS,
    ME_STREAM_MANIFEST_KEYS_V3_1,
    ME_STREAM_MANIFEST_KEYS_V3_3,
    PERF_AUDIT_COUNTER_TO_MANIFEST_KEY,
    PERF_AUDIT_FUNCTION_NAMES,
    PERF_AUDIT_HIST_BINS,
    PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY,
    PERF_AUDIT_OP_NAMES,
    PERF_AUDIT_PROFILES,
    REQUIRED_INPUT_NAMES,
    SCHEMA_VERSION,
    VALID_ACTIVE_TARGET_TYPES_V3_3,
    VALID_BROKER_TP_TARGET_TYPES_V3_3,
    VALID_CROSS_TYPES_V3_3,
    VALID_MATCH_TYPES_V3_3,
    VALID_PASS_RUN_COMPLETION_STATUSES,
    VALID_PRICE_SOURCES_V3_1,
    VALID_RECORD_SOURCES_V3_3,
    VALID_REF_PRICE_TYPES,
    VALID_TICK_DATA_QUALITY_V3_1,
    VALID_TOUCH_ORDER_TOKENS,
    get_catalog_dataset_ids,
    is_phase_2_3 as schema_is_phase_2_3,
    is_phase_2_3_1 as schema_is_phase_2_3_1,
    is_phase_2_3_2 as schema_is_phase_2_3_2,
    is_phase_2_3_3 as schema_is_phase_2_3_3,
    resolve_dataset_spec,
    resolve_expected_columns,
    resolve_perf_audit_profile,
)

REQUIRED_INPUT_SET = frozenset(REQUIRED_INPUT_NAMES)
PERF_FN_SET = frozenset(PERF_AUDIT_FUNCTION_NAMES)
PERF_OP_SET = frozenset(PERF_AUDIT_OP_NAMES)
BATCH_SIZE = 5000
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PNG_VALID_BIT_DEPTHS = {
    0: (1, 2, 4, 8, 16),  # Grayscale
    2: (8, 16),           # Truecolour (RGB)
    3: (1, 2, 4, 8),      # Indexed-colour
    4: (8, 16),           # Grayscale + Alpha
    6: (8, 16),           # Truecolour + Alpha (RGBA)
}
PNG_SAMPLES_PER_PIXEL = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
PNG_ADAM7_PASSES = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)


# ---------------------------------------------------------------------------
# Exact MQL5 event-token parity helpers (mirroring 7adff72 L890/L46160/L59638)
# ---------------------------------------------------------------------------
def _normalize_event_token(tok: str) -> str:
    t = tok.strip()
    if not t:
        return ""
    u = t.upper()
    if u in ("TP1_ATR_TRAIL", "TRAIL_ARM", "TIME_STOP", "EOT_OPEN"):
        return u
    if "STOP" in u or u == "SO" or "MARGIN" in u:
        return "STOP"
    if "SL_DOLLAR" in u or "SL_$" in u or "SL$" in u:
        return "SL$"
    if "SL" in u:
        return "SL"
    if "EMA" in u:
        return "EMA"
    for k in ("TP1", "TP2", "TP3", "TP4", "TP5"):
        if k in u:
            return k
    if "TAKE_PROFIT" in u or "TARGET" in u or "PROFIT" in u:
        return "TP"
    return t


def _normalize_event_string(evt: str) -> str:
    if not evt:
        return ""
    if "->" in evt:
        out: List[str] = []
        last = ""
        for part in evt.split("->"):
            tok = _normalize_event_token(part)
            if not tok or tok == last:
                continue
            out.append(tok)
            last = tok
        return "->".join(out)
    return _normalize_event_token(evt)


def _os_get_final_token(evt: str) -> str:
    ev = _normalize_event_string(evt)
    if not ev:
        return ""
    return _normalize_event_token(ev.rsplit("->", 1)[-1])


def _os_is_stop_token(tok: str) -> bool:
    return _normalize_event_token(tok) in ("SL", "SL$", "STOP")


def _os_is_target_token(tok: str) -> bool:
    nt = _normalize_event_token(tok)
    return nt == "EMA" or nt == "TP" or nt.startswith("TP")


def _sanitize_file_token(raw: str) -> str:
    out = []
    for ch in raw.strip():
        if ch.isalnum() or ch in ("_", "-"):
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_finite_number(val: Any) -> bool:
    return (
        isinstance(val, (int, float))
        and not isinstance(val, bool)
        and math.isfinite(float(val))
    )


@dataclass
class VerificationResult:
    run_dir: str
    mode: str
    passed: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def fail(self, code: str, detail: str) -> None:
        self.passed = False
        self.errors.append(f"[{code}] {detail}")

    def warn(self, code: str, detail: str) -> None:
        self.warnings.append(f"[{code}] {detail}")


@dataclass
class StreamedCSVStats:
    dataset_id: str
    filename: str
    file_size_bytes: int = 0
    has_bom: bool = False
    has_sep_preamble: bool = False
    header: Tuple[str, ...] = ()
    row_count: int = 0
    malformed_rows: int = 0
    first_malformed_detail: str = ""
    distinct_runids: Set[str] = field(default_factory=set)
    runid_mismatches: int = 0
    first_runid_mismatch: str = ""
    duplicate_keys: int = 0
    first_duplicate_key: str = ""
    invalid_steps: int = 0
    # Streaming RX_Labels (DS-05b) outcome & PnL accumulators (O(1) RAM)
    rx_tp_count: int = 0
    rx_stop_count: int = 0
    rx_eot_count: int = 0
    rx_other_closed_count: int = 0
    rx_censored_count: int = 0
    rx_non_eot_count: int = 0
    rx_realized_pnl_sum: float = 0.0
    rx_invalid_profit_rows: int = 0
    # Streaming PERF_AUDIT (DS-09) row metadata (Versioned: V1=23 rows, V2=41 rows, V3=68 rows)
    perf_function_names: List[str] = field(default_factory=list)
    perf_op_names: List[str] = field(default_factory=list)
    perf_counter_names: List[str] = field(default_factory=list)
    perf_counter_values: Dict[str, int] = field(default_factory=dict)
    perf_invalid_record_types: List[str] = field(default_factory=list)
    perf_duplicate_keys: List[str] = field(default_factory=list)
    perf_metric_errors: List[str] = field(default_factory=list)
    perf_symbol_tf_mismatches: int = 0
    # Phase 2.3 MarketEdge V3 & RX Label Quality streaming counters (O(1) RAM)
    me_v3_errors: List[str] = field(default_factory=list)
    me_completed_rows: int = 0
    me_censored_rows: int = 0
    me_executed_rows: int = 0
    me_rejected_rows: int = 0
    me_research_rows: int = 0
    me_trading_independent_rows: int = 0
    rx_quality_errors: List[str] = field(default_factory=list)
    tds_errors: List[str] = field(default_factory=list)


@contextlib.contextmanager
def resolve_run_input(run_path: Path) -> Iterator[Tuple[Optional[Path], Optional[str]]]:
    """Resolve either a run directory or a byte-preserving .zip archive into an extracted directory.

    Strict byte preservation: ZIP entries are extracted raw (no CRLF/LF text translation),
    path traversal entries are rejected, and exactly one manifest directory must exist.
    """
    if run_path.is_dir():
        yield run_path, None
        return
    if run_path.is_file() and run_path.suffix.lower() == ".zip":
        with tempfile.TemporaryDirectory(prefix="fam_zip_verify_") as tmp:
            root = Path(tmp).resolve()
            try:
                with zipfile.ZipFile(run_path, "r") as zf:
                    for info in zf.infolist():
                        target = (root / info.filename).resolve()
                        try:
                            target.relative_to(root)
                        except ValueError:
                            yield None, f"ZIP path traversal rejected: {info.filename!r}"
                            return
                        if info.is_dir():
                            target.mkdir(parents=True, exist_ok=True)
                        else:
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with zf.open(info, "r") as src, target.open("wb") as dst:
                                while True:
                                    chunk = src.read(65536)
                                    if not chunk:
                                        break
                                    dst.write(chunk)
            except (zipfile.BadZipFile, OSError) as exc:
                yield None, f"Failed to read ZIP archive {run_path}: {exc}"
                return
            manifests = sorted(root.rglob("FAM_RunManifest_*.json"))
            if len(manifests) == 1:
                yield manifests[0].parent, None
                return
            if len(manifests) == 0:
                # Support legacy ZIP archives containing a single folder or root CSVs
                subdirs = [p for p in root.iterdir() if p.is_dir() and p.name != "__MACOSX"]
                top_files = [p for p in root.iterdir() if p.is_file()]
                if not top_files and len(subdirs) == 1:
                    yield subdirs[0], None
                else:
                    yield root, None
                return
            yield None, f"ZIP archive contains {len(manifests)} manifests (expected 1): {[str(m.relative_to(root)) for m in manifests]}"
            return
    yield None, f"Path does not exist or is neither a directory nor a .zip archive: {run_path}"


def init_sqlite(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("PRAGMA temp_store = FILE")
    conn.execute("PRAGMA cache_size = -16000")  # cap cache ~16 MB
    conn.executescript(
        """
        CREATE TABLE rx_features (
            setup_id TEXT PRIMARY KEY,
            position_id TEXT,
            candidate_id TEXT,
            signal_id TEXT,
            counter_ema200 INTEGER NOT NULL DEFAULT -1,
            trading_pattern_id TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT '',
            direction TEXT DEFAULT '',
            signal_source TEXT DEFAULT '',
            p1_time TEXT DEFAULT '',
            p2_time TEXT DEFAULT '',
            p3_time TEXT DEFAULT '',
            tp1 REAL DEFAULT 0.0,
            tp2 REAL DEFAULT 0.0,
            tp3 REAL DEFAULT 0.0,
            tp4 REAL DEFAULT 0.0,
            tp5 REAL DEFAULT 0.0
        );
        CREATE TABLE rx_labels (
            setup_id TEXT PRIMARY KEY,
            position_id TEXT,
            final_event TEXT,
            is_censored INTEGER,
            candidate_id TEXT,
            signal_id TEXT,
            hit_ema200_at_entry INTEGER NOT NULL DEFAULT -1,
            trading_pattern_id TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT '',
            tp1_cross_px REAL DEFAULT 0.0,
            tp2_cross_px REAL DEFAULT 0.0,
            tp3_cross_px REAL DEFAULT 0.0,
            tp4_cross_px REAL DEFAULT 0.0,
            tp5_cross_px REAL DEFAULT 0.0,
            tp1_post_px REAL DEFAULT 0.0,
            tp2_post_px REAL DEFAULT 0.0,
            tp3_post_px REAL DEFAULT 0.0,
            tp4_post_px REAL DEFAULT 0.0,
            tp5_post_px REAL DEFAULT 0.0
        );
        CREATE TABLE rx_event_setups (
            setup_id TEXT PRIMARY KEY
        );
        CREATE TABLE rx_event_tpats (
            setup_id TEXT NOT NULL,
            trading_pattern_id TEXT NOT NULL
        );
        CREATE TABLE pos_open (
            record_id TEXT PRIMARY KEY,
            setup_id TEXT NOT NULL,
            step_no INTEGER NOT NULL,
            candidate_id TEXT,
            signal_id TEXT,
            trading_pattern_id TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT ''
        );
        CREATE INDEX idx_pos_open_setup ON pos_open(setup_id);
        CREATE TABLE step_place (
            record_id TEXT PRIMARY KEY,
            setup_id TEXT NOT NULL,
            step_no INTEGER NOT NULL,
            candidate_id TEXT,
            signal_id TEXT,
            trading_pattern_id TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT ''
        );
        CREATE INDEX idx_step_place_setup ON step_place(setup_id);
        CREATE TABLE s1_comp (
            record_id TEXT PRIMARY KEY,
            setup_id TEXT NOT NULL
        );
        CREATE INDEX idx_s1_comp_setup ON s1_comp(setup_id);
        CREATE TABLE div_candidates (
            candidate_id TEXT PRIMARY KEY,
            p1_time TEXT DEFAULT '',
            p2_time TEXT DEFAULT '',
            p3_time TEXT DEFAULT '',
            conf_time TEXT DEFAULT '',
            side TEXT DEFAULT '',
            pivot_scale TEXT DEFAULT ''
        );
        CREATE INDEX idx_div_geom ON div_candidates(conf_time, side, pivot_scale, p1_time, p2_time, p3_time);
        CREATE TABLE me_candidates (
            row_key TEXT PRIMARY KEY,
            candidate_id TEXT NOT NULL DEFAULT '',
            signal_id TEXT,
            setup_id TEXT,
            position_id TEXT,
            was_executed INTEGER NOT NULL DEFAULT 0,
            trading_pattern_id TEXT DEFAULT '',
            record_source TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT '',
            exact_match INTEGER NOT NULL DEFAULT 0,
            p1_time TEXT DEFAULT '',
            p2_time TEXT DEFAULT '',
            p3_time TEXT DEFAULT '',
            conf_time TEXT DEFAULT '',
            side TEXT DEFAULT '',
            pivot_scale TEXT DEFAULT ''
        );
        CREATE INDEX idx_me_cid ON me_candidates(candidate_id);
        CREATE INDEX idx_me_tpat ON me_candidates(trading_pattern_id);
        CREATE INDEX idx_me_setup ON me_candidates(setup_id);
        CREATE TABLE gann_signals (
            candidate_id TEXT NOT NULL,
            signal_id TEXT NOT NULL,
            setup_id TEXT,
            trading_pattern_id TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT ''
        );
        CREATE TABLE trading_div_signals (
            trading_pattern_id TEXT PRIMARY KEY,
            signal_id TEXT NOT NULL,
            candidate_id TEXT DEFAULT '',
            nearest_candidate_id TEXT DEFAULT '',
            match_type TEXT DEFAULT '',
            exact_match INTEGER NOT NULL DEFAULT 0,
            setup_id TEXT DEFAULT '',
            position_id TEXT DEFAULT '',
            was_executed INTEGER NOT NULL DEFAULT 0,
            p1_time TEXT DEFAULT '',
            p2_time TEXT DEFAULT '',
            p3_time TEXT DEFAULT '',
            conf_time TEXT DEFAULT '',
            side TEXT DEFAULT '',
            pivot_scale TEXT DEFAULT ''
        );
        CREATE INDEX idx_tds_setup ON trading_div_signals(setup_id);
        """
    )
    return conn


def _flush_unique_batch(
    conn: sqlite3.Connection,
    sql: str,
    batch: List[Tuple[Any, ...]],
    stats: StreamedCSVStats,
    key_label: str,
) -> None:
    if not batch:
        return
    try:
        with conn:
            conn.executemany(sql, batch)
    except sqlite3.IntegrityError:
        with conn:
            for item in batch:
                try:
                    conn.execute(sql, item)
                except sqlite3.IntegrityError:
                    stats.duplicate_keys += 1
                    if not stats.first_duplicate_key:
                        stats.first_duplicate_key = f"{key_label}={item[0]}"
    batch.clear()


def _flush_ignore_batch(
    conn: sqlite3.Connection,
    sql: str,
    batch: List[Tuple[Any, ...]],
) -> None:
    if not batch:
        return
    with conn:
        conn.executemany(sql, batch)
    batch.clear()


def _validate_perf_audit_row(
    row: List[str],
    col_idx: Dict[str, int],
    row_no: int,
    expected_symbol: Optional[str],
    expected_timeframe: Optional[str],
    seen_perf_keys: Set[Tuple[str, str]],
    stats: StreamedCSVStats,
    perf_profile: Dict[str, Any],
) -> None:
    rt = row[col_idx["record_type"]].strip()
    name = row[col_idx["name"]].strip()
    sym = row[col_idx["symbol"]].strip()
    tf = row[col_idx["timeframe"]].strip()
    calls_s = row[col_idx["calls"]].strip()
    total_us_s = row[col_idx["total_us"]].strip()
    avg_us_s = row[col_idx["avg_us"]].strip()
    max_us_s = row[col_idx["max_us"]].strip()
    hist_s = row[col_idx["hist_counts"]].strip()

    if expected_symbol and sym != expected_symbol:
        stats.perf_symbol_tf_mismatches += 1
    if expected_timeframe and tf != expected_timeframe:
        stats.perf_symbol_tf_mismatches += 1

    if rt not in perf_profile["allowed_record_types"]:
        if len(stats.perf_invalid_record_types) < 10:
            stats.perf_invalid_record_types.append(f"row#{row_no}: record_type={rt!r} (name={name!r})")
        return

    key = (rt, name)
    if key in seen_perf_keys:
        if len(stats.perf_duplicate_keys) < 10:
            stats.perf_duplicate_keys.append(f"{rt}:{name}")
    else:
        seen_perf_keys.add(key)

    try:
        calls = int(calls_s)
        if calls < 0:
            raise ValueError("negative calls/value")
    except ValueError:
        if len(stats.perf_metric_errors) < 10:
            stats.perf_metric_errors.append(f"row#{row_no} ({rt}:{name}): invalid calls={calls_s!r}")
        calls = -1

    if rt == "FUNCTION":
        stats.perf_function_names.append(name)
        try:
            tot_u = int(total_us_s)
            max_u = int(max_us_s)
            avg_u = float(avg_us_s)
            if tot_u < 0 or max_u < 0 or not math.isfinite(avg_u) or avg_u < 0.0:
                raise ValueError("negative or non-finite timing")
        except ValueError:
            if len(stats.perf_metric_errors) < 10:
                stats.perf_metric_errors.append(
                    f"row#{row_no} (FUNCTION:{name}): invalid timing total_us={total_us_s!r} avg_us={avg_us_s!r} max_us={max_us_s!r}"
                )
        if hist_s:
            parts = hist_s.split("|")
            if len(parts) != PERF_AUDIT_HIST_BINS:
                if len(stats.perf_metric_errors) < 10:
                    stats.perf_metric_errors.append(
                        f"row#{row_no} (FUNCTION:{name}): hist_counts has {len(parts)} bins, expected {PERF_AUDIT_HIST_BINS}"
                    )
            else:
                try:
                    bins = [int(p) for p in parts]
                    if any(b < 0 for b in bins):
                        raise ValueError("negative bin")
                    if calls >= 0 and sum(bins) != calls:
                        if len(stats.perf_metric_errors) < 10:
                            stats.perf_metric_errors.append(
                                f"row#{row_no} (FUNCTION:{name}): sum(hist_counts)={sum(bins)} != calls={calls}"
                            )
                except ValueError:
                    if len(stats.perf_metric_errors) < 10:
                        stats.perf_metric_errors.append(
                            f"row#{row_no} (FUNCTION:{name}): non-integer hist_counts"
                        )
        else:
            if len(stats.perf_metric_errors) < 10:
                stats.perf_metric_errors.append(f"row#{row_no} (FUNCTION:{name}): empty hist_counts")
    elif rt == "OP":
        stats.perf_op_names.append(name)
    elif rt == "COUNTER":
        stats.perf_counter_names.append(name)
        if calls >= 0:
            stats.perf_counter_values[name] = calls


def validate_perf_audit_stats(
    stats: StreamedCSVStats,
    res: VerificationResult,
    perf_profile: Optional[Dict[str, Any]] = None,
) -> None:
    prof = perf_profile or PERF_AUDIT_PROFILES["V1"]
    exp_fns: Tuple[str, ...] = prof["functions"]
    exp_ops: Tuple[str, ...] = prof["ops"]
    exp_cnts: Tuple[str, ...] = prof["counters"]
    exp_fn_set = frozenset(exp_fns)
    exp_op_set = frozenset(exp_ops)
    exp_cnt_set = frozenset(exp_cnts)
    expected_total = prof["expected_rows"]

    if stats.perf_invalid_record_types:
        res.fail(
            "PERF_AUDIT_INVALID_RECORD_TYPE",
            f"DS-09 ({stats.filename}): invalid record_type values ({'; '.join(stats.perf_invalid_record_types)})",
        )
    if stats.perf_duplicate_keys:
        res.fail(
            "PERF_AUDIT_DUPLICATE_ROW",
            f"DS-09 ({stats.filename}): duplicate (record_type,name) rows: {stats.perf_duplicate_keys}",
        )
    if stats.perf_symbol_tf_mismatches > 0:
        res.fail(
            "PERF_AUDIT_SYMBOL_TIMEFRAME_MISMATCH",
            f"DS-09 ({stats.filename}): {stats.perf_symbol_tf_mismatches} rows have symbol/timeframe mismatch vs Manifest",
        )
    if stats.perf_metric_errors:
        res.fail(
            "PERF_AUDIT_INVALID_METRICS",
            f"DS-09 ({stats.filename}): invalid profiler metrics ({'; '.join(stats.perf_metric_errors[:5])})",
        )

    fn_set = set(stats.perf_function_names)
    op_set = set(stats.perf_op_names)
    cnt_set = set(stats.perf_counter_names)
    if fn_set != exp_fn_set or len(stats.perf_function_names) != len(exp_fns):
        missing_fn = sorted(exp_fn_set - fn_set)
        extra_fn = sorted(fn_set - exp_fn_set)
        res.fail(
            "PERF_AUDIT_FUNCTION_SET_MISMATCH",
            f"DS-09 ({stats.filename}): expected exact {len(exp_fns)} FUNCTION rows ({prof['version']}), "
            f"got {len(stats.perf_function_names)} (missing={missing_fn[:6]}, extra={extra_fn[:6]})",
        )
    elif tuple(stats.perf_function_names) != exp_fns:
        res.fail(
            "PERF_AUDIT_FUNCTION_ORDER_MISMATCH",
            f"DS-09 ({stats.filename}): FUNCTION rows are not in canonical FAMPerfReport ({prof['version']}) order",
        )

    if op_set != exp_op_set or len(stats.perf_op_names) != len(exp_ops):
        missing_op = sorted(exp_op_set - op_set)
        extra_op = sorted(op_set - exp_op_set)
        res.fail(
            "PERF_AUDIT_OP_SET_MISMATCH",
            f"DS-09 ({stats.filename}): expected exact {len(exp_ops)} OP rows, "
            f"got {len(stats.perf_op_names)} (missing={missing_op[:6]}, extra={extra_op[:6]})",
        )
    elif tuple(stats.perf_op_names) != exp_ops:
        res.fail(
            "PERF_AUDIT_OP_ORDER_MISMATCH",
            f"DS-09 ({stats.filename}): OP rows are not in canonical FAMPerfReport order",
        )

    if exp_cnts:
        if cnt_set != exp_cnt_set or len(stats.perf_counter_names) != len(exp_cnts):
            missing_cnt = sorted(exp_cnt_set - cnt_set)
            extra_cnt = sorted(cnt_set - exp_cnt_set)
            res.fail(
                "PERF_AUDIT_COUNTER_SET_MISMATCH",
                f"DS-09 ({stats.filename}): expected exact {len(exp_cnts)} COUNTER rows ({prof['version']}), "
                f"got {len(stats.perf_counter_names)} (missing={missing_cnt[:6]}, extra={extra_cnt[:6]})",
            )
        elif tuple(stats.perf_counter_names) != exp_cnts:
            res.fail(
                "PERF_AUDIT_COUNTER_ORDER_MISMATCH",
                f"DS-09 ({stats.filename}): COUNTER rows are not in canonical FAMPerfReport ({prof['version']}) order",
            )

    if stats.row_count != expected_total:
        res.fail(
            "PERF_AUDIT_ROW_COUNT_MISMATCH",
            f"DS-09 ({stats.filename}): got {stats.row_count} rows, expected exact {expected_total} "
            f"({prof['version']}: {len(exp_fns)} FUNCTION + {len(exp_ops)} OP + {len(exp_cnts)} COUNTER)",
        )


def _record_capped_err(bucket: List[str], msg: str, cap: int = 10) -> None:
    if len(bucket) < cap:
        bucket.append(msg)


def _validate_div_candidate_v3_1_row(
    row: List[str],
    col_idx: Dict[str, int],
    row_no: int,
    stats: StreamedCSVStats,
) -> None:
    errs = stats.me_v3_errors
    try:
        vcc = int(row[col_idx["ValidComboCountOnPivot"]].strip())
        crk = int(row[col_idx["CandidateRankOnPivot"]].strip())
        qs = float(row[col_idx["QualityScore"]].strip())
        if vcc < 1:
            _record_capped_err(errs, f"DS-02 row#{row_no}: ValidComboCountOnPivot={vcc} < 1")
        if crk != 1:
            _record_capped_err(errs, f"DS-02 row#{row_no}: CandidateRankOnPivot={crk} != 1")
        ru_s = row[col_idx["RunnerUpQualityScore"]].strip()
        if vcc >= 2:
            if not ru_s:
                _record_capped_err(errs, f"DS-02 row#{row_no}: ValidComboCountOnPivot={vcc} >= 2 but RunnerUpQualityScore empty")
            else:
                ru = float(ru_s)
                if not math.isfinite(ru) or ru > qs + 1e-3:
                    _record_capped_err(errs, f"DS-02 row#{row_no}: RunnerUpQualityScore={ru} > QualityScore={qs}")
        elif ru_s != "":
            _record_capped_err(errs, f"DS-02 row#{row_no}: ValidComboCountOnPivot=1 but RunnerUpQualityScore={ru_s!r} non-empty")
    except ValueError:
        _record_capped_err(errs, f"DS-02 row#{row_no}: non-numeric coverage fields")


def _validate_market_edge_v3_row(
    row: List[str],
    col_idx: Dict[str, int],
    row_no: int,
    stats: StreamedCSVStats,
    is_v3_1: bool = False,
    is_v3_2: bool = False,
    is_v3_3: bool = False,
) -> None:
    errs = stats.me_v3_errors
    exp_sv = (
        "V924_MARKET_EDGE_SCHEMA_V3_3" if is_v3_3
        else (
            "V924_MARKET_EDGE_SCHEMA_V3_2" if is_v3_2
            else ("V924_MARKET_EDGE_SCHEMA_V3_1" if is_v3_1 else "V924_MARKET_EDGE_SCHEMA_V3")
        )
    )
    sv = row[col_idx["SchemaVersion"]].strip()
    if sv != exp_sv:
        _record_capped_err(errs, f"row#{row_no}: SchemaVersion={sv!r} != {exp_sv}")

    cid = row[col_idx["CandidateID"]].strip()
    rec_src = row[col_idx["RecordSource"]].strip() if (is_v3_3 and "RecordSource" in col_idx) else ""
    tpat_id = row[col_idx["TradingPatternID"]].strip() if (is_v3_3 and "TradingPatternID" in col_idx) else ""
    ncid = row[col_idx["NearestCandidateID"]].strip() if (is_v3_3 and "NearestCandidateID" in col_idx) else ""
    mtype = row[col_idx["MatchType"]].strip() if (is_v3_3 and "MatchType" in col_idx) else ""
    tp_exact = row[col_idx["TradingPatternExactMatch"]].strip() if "TradingPatternExactMatch" in col_idx else ""

    if is_v3_3:
        if rec_src not in VALID_RECORD_SOURCES_V3_3:
            _record_capped_err(errs, f"row#{row_no}: invalid RecordSource={rec_src!r}")
        elif rec_src == "TRADING_PATTERN_INDEPENDENT":
            stats.me_trading_independent_rows += 1
            if cid != "":
                _record_capped_err(errs, f"row#{row_no}: TRADING_PATTERN_INDEPENDENT must have empty CandidateID, got {cid!r}")
            if not tpat_id.startswith("TPAT_"):
                _record_capped_err(errs, f"row#{row_no}: TRADING_PATTERN_INDEPENDENT invalid TradingPatternID={tpat_id!r}")
            if tp_exact != "0":
                _record_capped_err(errs, f"row#{row_no}: TRADING_PATTERN_INDEPENDENT must have TradingPatternExactMatch=0, got {tp_exact!r}")
            if mtype not in (VALID_MATCH_TYPES_V3_3 - {"EXACT"}):
                _record_capped_err(errs, f"row#{row_no}: TRADING_PATTERN_INDEPENDENT invalid MatchType={mtype!r}")
            if ncid and not ncid.startswith("CAND_"):
                _record_capped_err(errs, f"row#{row_no}: invalid NearestCandidateID={ncid!r}")
        elif rec_src == "RESEARCH_AND_TRADING_EXACT":
            stats.me_research_rows += 1
            if not cid.startswith("CAND_"):
                _record_capped_err(errs, f"row#{row_no}: RESEARCH_AND_TRADING_EXACT invalid CandidateID={cid!r}")
            if not tpat_id.startswith("TPAT_"):
                _record_capped_err(errs, f"row#{row_no}: RESEARCH_AND_TRADING_EXACT invalid TradingPatternID={tpat_id!r}")
            if tp_exact != "1":
                _record_capped_err(errs, f"row#{row_no}: RESEARCH_AND_TRADING_EXACT must have TradingPatternExactMatch=1, got {tp_exact!r}")
            if mtype != "EXACT":
                _record_capped_err(errs, f"row#{row_no}: RESEARCH_AND_TRADING_EXACT must have MatchType='EXACT', got {mtype!r}")
            if ncid != "":
                _record_capped_err(errs, f"row#{row_no}: RESEARCH_AND_TRADING_EXACT must have empty NearestCandidateID, got {ncid!r}")
        else:  # RESEARCH_CANDIDATE
            stats.me_research_rows += 1
            if not cid.startswith("CAND_"):
                _record_capped_err(errs, f"row#{row_no}: RESEARCH_CANDIDATE invalid CandidateID={cid!r}")
            if tpat_id != "" or mtype != "" or ncid != "":
                _record_capped_err(errs, f"row#{row_no}: non-trading RESEARCH_CANDIDATE must have empty TradingPatternID/MatchType/NearestCandidateID")
            if row[col_idx["WasExecuted"]].strip() == "1":
                _record_capped_err(errs, f"row#{row_no}: non-matching RESEARCH_CANDIDATE must NEVER be marked WasExecuted=1")
    else:
        if not cid.startswith("CAND_"):
            _record_capped_err(errs, f"row#{row_no}: invalid CandidateID={cid!r}")

    direction = row[col_idx["Direction"]].strip()
    rpt = row[col_idx["ReferencePriceType"]].strip()
    if rpt not in VALID_REF_PRICE_TYPES:
        _record_capped_err(errs, f"row#{row_no}: ReferencePriceType={rpt!r} invalid")
    elif (direction == "BUY" and rpt != "ASK_ENTRY_BID_EXIT") or (direction == "SELL" and rpt != "BID_ENTRY_ASK_EXIT"):
        _record_capped_err(errs, f"row#{row_no}: Direction={direction} mismatches ReferencePriceType={rpt}")

    try:
        rbid = float(row[col_idx["RefEntryBid"]].strip())
        rask = float(row[col_idx["RefEntryAsk"]].strip())
        rprc = float(row[col_idx["RefEntryPrice"]].strip())
        if not (math.isfinite(rbid) and math.isfinite(rask) and math.isfinite(rprc)):
            raise ValueError("non-finite")
        if rbid <= 0.0 or rask <= 0.0 or rask + 1e-9 < rbid:
            _record_capped_err(errs, f"row#{row_no}: invalid RefEntryBid={rbid}/RefEntryAsk={rask}")
        exp_ref = rask if direction == "BUY" else rbid
        if abs(rprc - exp_ref) > 1e-5:
            _record_capped_err(errs, f"row#{row_no}: RefEntryPrice={rprc} != expected {exp_ref} for {direction}")
    except ValueError:
        _record_capped_err(errs, f"row#{row_no}: non-numeric RefEntryBid/Ask/Price")

    was_exec = row[col_idx["WasExecuted"]].strip() == "1"
    sig_acc = row[col_idx["SignalAccepted"]].strip() == "1"
    rej = row[col_idx["RejectionReason"]].strip()
    sid_str = row[col_idx["SetupID"]].strip()
    pid_str = row[col_idx["PositionID"]].strip()
    sig_id = row[col_idx["SignalID"]].strip()
    if was_exec:
        stats.me_executed_rows += 1
        if not sid_str or not sid_str.isdigit() or int(sid_str) <= 0:
            _record_capped_err(errs, f"row#{row_no}: executed row missing positive SetupID={sid_str!r}")
        if sig_acc and rej != "ACCEPTED":
            _record_capped_err(errs, f"row#{row_no}: SignalAccepted=1 but RejectionReason={rej!r}")
        if not sig_id.startswith("SIG_"):
            _record_capped_err(errs, f"row#{row_no}: executed row missing valid SignalID={sig_id!r}")
    else:
        stats.me_rejected_rows += 1
        if sid_str != "" or pid_str != "":
            _record_capped_err(errs, f"row#{row_no}: non-executed row fabricated SetupID={sid_str!r}/PositionID={pid_str!r}")
        if not rej:
            _record_capped_err(errs, f"row#{row_no}: non-executed row missing RejectionReason")
        if is_v3_1 and sig_acc:
            _record_capped_err(errs, f"row#{row_no}: WasExecuted=0 but SignalAccepted=1")

    if is_v3_1:
        # Bid/Ask & Spread honesty
        psrc = row[col_idx["PriceSource"]].strip()
        if psrc not in VALID_PRICE_SOURCES_V3_1:
            _record_capped_err(errs, f"row#{row_no}: V3.1 PriceSource={psrc!r} invalid (approximated prices must never mask as plain BID_OHLC)")
        tdq = row[col_idx["TickDataQuality"]].strip()
        if tdq not in VALID_TICK_DATA_QUALITY_V3_1:
            _record_capped_err(errs, f"row#{row_no}: V3.1 TickDataQuality={tdq!r} invalid")
        sa_flag = row[col_idx["SpreadApproximation"]].strip()
        if sa_flag not in ("0", "1"):
            _record_capped_err(errs, f"row#{row_no}: invalid SpreadApproximation={sa_flag!r}")
        try:
            sa_cnt = int(row[col_idx["SpreadApproxBarCount"]].strip())
            if sa_cnt < 0:
                _record_capped_err(errs, f"row#{row_no}: negative SpreadApproxBarCount={sa_cnt}")
            if sa_cnt > 0 and sa_flag != "1":
                _record_capped_err(errs, f"row#{row_no}: SpreadApproxBarCount={sa_cnt} > 0 but SpreadApproximation!=1")
            if sa_flag == "1" and psrc == "ONTICK_BID_ASK_OHLC":
                _record_capped_err(errs, f"row#{row_no}: SpreadApproximation=1 cannot declare PriceSource=ONTICK_BID_ASK_OHLC")
        except ValueError:
            _record_capped_err(errs, f"row#{row_no}: non-integer SpreadApproxBarCount")

        # Coverage stats
        try:
            vcc = int(row[col_idx["ValidComboCountOnPivot"]].strip())
            crk = int(row[col_idx["CandidateRankOnPivot"]].strip())
            qs = float(row[col_idx["QualityScore"]].strip())
            ru_s = row[col_idx["RunnerUpQualityScore"]].strip()
            if vcc < 1 or crk != 1:
                _record_capped_err(errs, f"row#{row_no}: invalid ValidComboCountOnPivot={vcc}/CandidateRankOnPivot={crk}")
            if vcc >= 2 and not ru_s:
                _record_capped_err(errs, f"row#{row_no}: ValidComboCountOnPivot={vcc} >= 2 but RunnerUpQualityScore empty")
            if ru_s and float(ru_s) > qs + 1e-3:
                _record_capped_err(errs, f"row#{row_no}: RunnerUpQualityScore={ru_s} > QualityScore={qs}")
        except ValueError:
            _record_capped_err(errs, f"row#{row_no}: non-numeric coverage fields")

        # Strict causal timestamp separation (Phase 2.3.1 / 2.3.2):
        # P3Time <= ConfirmationTime < ConfirmationAvailableTime <= DetectorEvaluationTime <= SignalTimestamp <= ExecutionFillTime
        p3t = row[col_idx["P3Time"]].strip()
        conft = row[col_idx["ConfirmationTime"]].strip()
        conf_avail_t = row[col_idx["ConfirmationAvailableTime"]].strip() if (is_v3_2 and "ConfirmationAvailableTime" in col_idx) else ""
        evalt = row[col_idx["DetectorEvaluationTime"]].strip()
        sigts = row[col_idx["SignalTimestamp"]].strip()
        exect = row[col_idx["ExecutionFillTime"]].strip()
        if p3t and conft and p3t > conft:
            _record_capped_err(errs, f"row#{row_no}: causality violation P3Time({p3t}) > ConfirmationTime({conft})")
        if is_v3_2:
            if conft and not conf_avail_t:
                _record_capped_err(errs, f"row#{row_no}: ConfirmationAvailableTime empty while ConfirmationTime={conft}")
            if conft and conf_avail_t and conf_avail_t <= conft:
                _record_capped_err(errs, f"row#{row_no}: causality violation ConfirmationAvailableTime({conf_avail_t}) <= ConfirmationTime({conft})")
            if p3t and conf_avail_t and p3t > conf_avail_t:
                _record_capped_err(errs, f"row#{row_no}: causality violation P3Time({p3t}) > ConfirmationAvailableTime({conf_avail_t})")
            if conf_avail_t and evalt and conf_avail_t > evalt:
                _record_capped_err(errs, f"row#{row_no}: causality violation ConfirmationAvailableTime({conf_avail_t}) > DetectorEvaluationTime({evalt})")
        if conft and evalt and conft > evalt:
            _record_capped_err(errs, f"row#{row_no}: causality violation ConfirmationTime({conft}) > DetectorEvaluationTime({evalt})")
        if sig_id:
            if not sigts:
                _record_capped_err(errs, f"row#{row_no}: SignalID={sig_id} present but SignalTimestamp empty")
            else:
                if conft and sigts < conft:
                    _record_capped_err(errs, f"row#{row_no}: causality violation SignalTimestamp({sigts}) < ConfirmationTime({conft})")
                if conf_avail_t and sigts < conf_avail_t:
                    _record_capped_err(errs, f"row#{row_no}: causality violation SignalTimestamp({sigts}) < ConfirmationAvailableTime({conf_avail_t})")
                if evalt and sigts < evalt:
                    _record_capped_err(errs, f"row#{row_no}: causality violation SignalTimestamp({sigts}) < DetectorEvaluationTime({evalt})")
        else:
            if sigts != "":
                _record_capped_err(errs, f"row#{row_no}: SignalID empty but SignalTimestamp={sigts!r} fabricated")
        if was_exec:
            if not exect:
                _record_capped_err(errs, f"row#{row_no}: WasExecuted=1 but ExecutionFillTime empty")
            else:
                if sigts and exect < sigts:
                    _record_capped_err(errs, f"row#{row_no}: causality violation ExecutionFillTime({exect}) < SignalTimestamp({sigts})")
                if evalt and exect < evalt:
                    _record_capped_err(errs, f"row#{row_no}: causality violation ExecutionFillTime({exect}) < DetectorEvaluationTime({evalt})")
        else:
            if exect != "":
                _record_capped_err(errs, f"row#{row_no}: WasExecuted=0 but ExecutionFillTime={exect!r} fabricated")

    t0_atr_valid = row[col_idx["T0ATRValid"]].strip() == "1"
    horizons = MARKET_EDGE_HORIZONS_MIN_V3_1 if is_v3_1 else MARKET_EDGE_HORIZONS_MIN
    prev_comp = True
    all_comp = True
    last_comp = False
    for hm in horizons:
        hs = f"{hm}m"
        comp = row[col_idx[f"Complete_{hs}"]].strip() == "1"
        mfe_s = row[col_idx[f"MFE_{hs}"]].strip()
        mae_s = row[col_idx[f"MAE_{hs}"]].strip()
        tt_mfe_s = row[col_idx[f"TimeToMFE_{hs}"]].strip()
        tt_mae_s = row[col_idx[f"TimeToMAE_{hs}"]].strip()
        ret_s = row[col_idx[f"Return_{hs}"]].strip()
        to_s = row[col_idx[f"TouchOrder_1ATR_{hs}"]].strip()
        if not comp:
            all_comp = False
        if comp and not prev_comp:
            _record_capped_err(errs, f"row#{row_no}: horizon Complete_{hs}=1 while shorter horizon was incomplete")
        prev_comp = comp
        last_comp = comp

        if is_v3_1:
            gcontam_s = row[col_idx[f"GapContaminated_{hs}"]].strip()
            bars_s = row[col_idx[f"BarsObserved_{hs}"]].strip()
            elap_s = row[col_idx[f"ElapsedSec_{hs}"]].strip()
            mgap_s = row[col_idx[f"MaxGapSec_{hs}"]].strip()
            if gcontam_s == "1" and comp:
                _record_capped_err(errs, f"row#{row_no}: GapContaminated_{hs}=1 MUST NOT mark Complete_{hs}=1 (weekend/gap contamination)")
            if comp:
                if gcontam_s != "0":
                    _record_capped_err(errs, f"row#{row_no}: Complete_{hs}=1 requires GapContaminated_{hs}=0, got {gcontam_s!r}")
                try:
                    bo = int(bars_s)
                    el = int(elap_s)
                    mg = int(mgap_s)
                    if bo < 1 or el < hm * 60 or mg < 0:
                        _record_capped_err(errs, f"row#{row_no}: Complete_{hs}=1 invalid BarsObserved={bo}/ElapsedSec={el}/MaxGapSec={mg}")
                except ValueError:
                    _record_capped_err(errs, f"row#{row_no}: Complete_{hs}=1 non-integer horizon diagnostics")

        if comp:
            try:
                mfe_v = float(mfe_s)
                mae_v = float(mae_s)
                ret_v = float(ret_s)
                tt1 = int(tt_mfe_s)
                tt2 = int(tt_mae_s)
                if not (math.isfinite(mfe_v) and math.isfinite(mae_v) and math.isfinite(ret_v)):
                    raise ValueError("non-finite")
                if mfe_v < -1e-9 or mae_v < -1e-9:
                    _record_capped_err(errs, f"row#{row_no}: negative MFE/MAE at {hs}: {mfe_v}/{mae_v}")
                if tt1 < 0 or tt2 < 0:
                    _record_capped_err(errs, f"row#{row_no}: negative TimeToMFE/MAE at {hs}: {tt1}/{tt2}")
            except ValueError:
                _record_capped_err(errs, f"row#{row_no}: non-numeric complete horizon fields at {hs}")
            if t0_atr_valid and to_s not in VALID_TOUCH_ORDER_TOKENS:
                _record_capped_err(errs, f"row#{row_no}: invalid TouchOrder_1ATR_{hs}={to_s!r}")
        else:
            if any(v != "" for v in (mfe_s, mae_s, tt_mfe_s, tt_mae_s, ret_s, to_s)):
                _record_capped_err(errs, f"row#{row_no}: incomplete/gap-contaminated horizon {hs} leaked label values")

    h12_comp = row[col_idx["HorizonComplete"]].strip() == "1"
    max_comp = row[col_idx["MaxHorizonComplete"]].strip() == "1"
    is_cens = row[col_idx["IsCensored"]].strip() == "1"
    cens_reason = row[col_idx["CensorReason"]].strip()
    expected_max_comp = (all_comp and h12_comp) if is_v3_1 else (last_comp and h12_comp)
    if max_comp != expected_max_comp:
        _record_capped_err(errs, f"row#{row_no}: MaxHorizonComplete={max_comp} mismatches horizon completion={expected_max_comp}")
    if is_cens:
        stats.me_censored_rows += 1
        if not cens_reason:
            _record_capped_err(errs, f"row#{row_no}: IsCensored=1 but CensorReason is empty")
    else:
        stats.me_completed_rows += 1
        if not max_comp:
            _record_capped_err(errs, f"row#{row_no}: IsCensored=0 but MaxHorizonComplete=0")


def _validate_trading_div_signal_row(
    row: List[str],
    col_idx: Dict[str, int],
    row_no: int,
    stats: StreamedCSVStats,
) -> None:
    errs = stats.tds_errors
    sv = row[col_idx["SchemaVersion"]].strip()
    if sv != "MT5_TRADING_DIV_SIGNAL_V1":
        _record_capped_err(errs, f"DS-10 row#{row_no}: SchemaVersion={sv!r} != 'MT5_TRADING_DIV_SIGNAL_V1'")
    tpat = row[col_idx["TradingPatternID"]].strip()
    sig_id = row[col_idx["SignalID"]].strip()
    cid = row[col_idx["CandidateID"]].strip()
    ncid = row[col_idx["NearestCandidateID"]].strip()
    mtype = row[col_idx["MatchType"]].strip()
    exact_s = row[col_idx["TradingPatternExactMatch"]].strip()
    sid_s = row[col_idx["SetupID"]].strip()
    pid_s = row[col_idx["PositionID"]].strip()
    wex_s = row[col_idx["WasExecuted"]].strip()
    acc_s = row[col_idx["SignalAccepted"]].strip()
    rej = row[col_idx["RejectionReason"]].strip()
    side = row[col_idx["Side"]].strip()
    if not tpat.startswith("TPAT_"):
        _record_capped_err(errs, f"DS-10 row#{row_no}: invalid TradingPatternID={tpat!r}")
    if not sig_id.startswith("SIG_"):
        _record_capped_err(errs, f"DS-10 row#{row_no}: invalid SignalID={sig_id!r}")
    if side not in ("BUY", "SELL"):
        _record_capped_err(errs, f"DS-10 row#{row_no}: invalid Side={side!r}")
    if mtype not in VALID_MATCH_TYPES_V3_3:
        _record_capped_err(errs, f"DS-10 row#{row_no}: invalid MatchType={mtype!r}")
    elif mtype == "EXACT":
        if exact_s != "1":
            _record_capped_err(errs, f"DS-10 row#{row_no}: MatchType=EXACT requires TradingPatternExactMatch=1")
        if not cid.startswith("CAND_"):
            _record_capped_err(errs, f"DS-10 row#{row_no}: MatchType=EXACT requires valid CandidateID, got {cid!r}")
        if ncid != "":
            _record_capped_err(errs, f"DS-10 row#{row_no}: MatchType=EXACT requires empty NearestCandidateID, got {ncid!r}")
    else:
        if exact_s != "0":
            _record_capped_err(errs, f"DS-10 row#{row_no}: MatchType={mtype} requires TradingPatternExactMatch=0")
        if cid != "":
            _record_capped_err(errs, f"DS-10 row#{row_no}: non-exact MatchType={mtype} MUST leave CandidateID empty, got {cid!r}")
        if ncid and not ncid.startswith("CAND_"):
            _record_capped_err(errs, f"DS-10 row#{row_no}: invalid NearestCandidateID={ncid!r}")

    if wex_s not in ("0", "1") or acc_s not in ("0", "1") or wex_s != acc_s:
        _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted={wex_s!r} / SignalAccepted={acc_s!r} invalid or inconsistent")
    elif wex_s == "1":
        if not sid_s.isdigit() or int(sid_s) <= 0:
            _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted=1 missing positive SetupID={sid_s!r}")
        if rej != "ACCEPTED":
            _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted=1 requires RejectionReason='ACCEPTED', got {rej!r}")
    else:
        if sid_s != "" or pid_s != "":
            _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted=0 fabricated SetupID={sid_s!r}/PositionID={pid_s!r}")
        if not rej or rej == "ACCEPTED":
            _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted=0 requires non-ACCEPTED RejectionReason, got {rej!r}")

    p1t = row[col_idx["P1Time"]].strip()
    p2t = row[col_idx["P2Time"]].strip()
    p3t = row[col_idx["P3Time"]].strip()
    conft = row[col_idx["ConfirmationTime"]].strip()
    conf_av = row[col_idx["ConfirmationAvailableTime"]].strip()
    det_ev = row[col_idx["DetectorEvaluationTime"]].strip()
    sigts = row[col_idx["SignalTimestamp"]].strip()
    exect = row[col_idx["ExecutionFillTime"]].strip()
    if not (p1t and p2t and p3t and p1t < p2t < p3t):
        _record_capped_err(errs, f"DS-10 row#{row_no}: invalid pivot ordering P1({p1t}) < P2({p2t}) < P3({p3t})")
    if conft and p3t and p3t > conft:
        _record_capped_err(errs, f"DS-10 row#{row_no}: causality P3Time({p3t}) > ConfirmationTime({conft})")
    if conft and conf_av and conf_av <= conft:
        _record_capped_err(errs, f"DS-10 row#{row_no}: causality ConfirmationAvailableTime({conf_av}) <= ConfirmationTime({conft})")
    if conf_av and det_ev and conf_av > det_ev:
        _record_capped_err(errs, f"DS-10 row#{row_no}: causality ConfirmationAvailableTime({conf_av}) > DetectorEvaluationTime({det_ev})")
    if conf_av and sigts and sigts < conf_av:
        _record_capped_err(errs, f"DS-10 row#{row_no}: causality SignalTimestamp({sigts}) < ConfirmationAvailableTime({conf_av})")
    if wex_s == "1":
        if not exect:
            _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted=1 missing ExecutionFillTime")
        elif sigts and exect < sigts:
            _record_capped_err(errs, f"DS-10 row#{row_no}: causality ExecutionFillTime({exect}) < SignalTimestamp({sigts})")
    else:
        if exect != "":
            _record_capped_err(errs, f"DS-10 row#{row_no}: WasExecuted=0 fabricated ExecutionFillTime={exect!r}")


def _validate_rx_labels_v3_row(
    row: List[str],
    col_idx: Dict[str, int],
    row_no: int,
    stats: StreamedCSVStats,
    is_v3_1: bool = False,
    is_v3_2: bool = False,
    is_v3_3: bool = False,
) -> None:
    errs = stats.rx_quality_errors
    is_fin = row[col_idx["IsFinalized"]].strip() == "1"
    is_cens = row[col_idx["IsCensored"]].strip() == "1"
    fev = row[col_idx["FinalEvent"]].strip()
    epath = row[col_idx["EventPath"]].strip()
    is_ext = row[col_idx["IsExternalClose"]].strip() == "1"
    if is_v3_1:
        step1_t = row[col_idx["Step1FillTime"]].strip()
        close_t = row[col_idx["CloseTime"]].strip()
        close_p = row[col_idx["ClosePrice"]].strip()
        crs = row[col_idx["CloseReasonStatus"]].strip()
        if not crs:
            _record_capped_err(errs, f"RX_Labels row#{row_no}: CloseReasonStatus must never be empty (use UNKNOWN if unknown)")
        if is_cens:
            if close_t != "" or close_p != "":
                _record_capped_err(errs, f"RX_Labels row#{row_no}: censored setup fabricated CloseTime={close_t!r}/ClosePrice={close_p!r}")
        else:
            if close_t == "" and crs != "UNKNOWN":
                _record_capped_err(errs, f"RX_Labels row#{row_no}: missing CloseTime must report CloseReasonStatus=UNKNOWN, got {crs!r}")
            if close_t != "" and step1_t != "" and close_t < step1_t:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: CloseTime({close_t}) < Step1FillTime({step1_t})")

        path_tokens = [tok.strip() for tok in epath.split("->") if tok.strip()] if epath else []
        if is_fin and not epath:
            _record_capped_err(errs, f"RX_Labels row#{row_no}: finalized setup has empty EventPath")
        if is_fin and path_tokens and path_tokens[0] != "STEP1_OPEN":
            _record_capped_err(errs, f"RX_Labels row#{row_no}: chronological EventPath must begin with STEP1_OPEN, got {epath!r}")

        tp_targets = ("TP1", "TP2", "TP3", "TP4", "TP5") if is_v3_2 else ("TP1", "TP2", "TP3", "TP4", "TP5", "EMA200")
        for tgt in tp_targets:
            hit = row[col_idx[f"Hit{tgt}"]].strip() == "1"
            t_ts = row[col_idx[f"{tgt}Time"]].strip()
            t_px = row[col_idx[f"{tgt}TouchPrice"]].strip()
            tok = f"{tgt}_TOUCH"
            if hit:
                if not t_ts:
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: Hit{tgt}=1 without valid {tgt}Time (fabrication forbidden)")
                elif step1_t and t_ts < step1_t:
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: {tgt}Time({t_ts}) < Step1FillTime({step1_t})")
                try:
                    pv = float(t_px)
                    if not math.isfinite(pv) or pv <= 0.0:
                        raise ValueError("non-pos")
                except ValueError:
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: Hit{tgt}=1 without valid positive {tgt}TouchPrice={t_px!r}")
                if tok not in path_tokens:
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: Hit{tgt}=1 missing {tok} in chronological EventPath={epath!r}")
                if is_v3_2 and tgt in ("TP2", "TP3", "TP4", "TP5"):
                    step_k = int(tgt[2:])
                    reached_k = row[col_idx[f"ReachedStep{step_k}"]].strip() == "1"
                    step_k_t = row[col_idx[f"Step{step_k}Time"]].strip()
                    if not reached_k or not step_k_t:
                        _record_capped_err(
                            errs,
                            f"RX_Labels row#{row_no}: Hit{tgt}=1 before Step{step_k} opened (ReachedStep{step_k}={row[col_idx[f'ReachedStep{step_k}']].strip()!r}, Step{step_k}Time={step_k_t!r}) — false pre-step basket TP touch",
                        )
                    elif t_ts and t_ts < step_k_t:
                        _record_capped_err(
                            errs,
                            f"RX_Labels row#{row_no}: {tgt}Time({t_ts}) < Step{step_k}Time({step_k_t}) — false pre-step basket TP touch",
                        )
            else:
                if t_ts != "" or t_px != "":
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: Hit{tgt}=0 but {tgt}Time={t_ts!r}/{tgt}TouchPrice={t_px!r} non-empty")
                if tok in path_tokens:
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: Hit{tgt}=0 but {tok} appeared in EventPath={epath!r}")

        if is_v3_2:
            if "EMA200_TOUCH" in path_tokens:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: conflated legacy EMA200_TOUCH forbidden in Phase 2.3.2 EventPath={epath!r}")
            ema_specs = (
                ("HitEMA200AtEntry", "EMA200AtEntryTouchTime", "EMA200AtEntryTouchPrice", "EMA200AtEntryTouchSource", "EMA200_ENTRY_TOUCH"),
                ("HitEMA200DynamicTarget", "EMA200DynamicTouchTime", "EMA200DynamicTouchPrice", "EMA200DynamicTouchSource", "EMA200_DYNAMIC_TOUCH"),
            )
            for h_col, t_col, p_col, s_col, tok in ema_specs:
                hit = row[col_idx[h_col]].strip() == "1"
                t_ts = row[col_idx[t_col]].strip()
                t_px = row[col_idx[p_col]].strip()
                t_src = row[col_idx[s_col]].strip()
                if hit:
                    if not t_ts:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {h_col}=1 without valid {t_col}")
                    elif step1_t and t_ts < step1_t:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {t_col}({t_ts}) < Step1FillTime({step1_t})")
                    try:
                        pv = float(t_px)
                        if not math.isfinite(pv) or pv <= 0.0:
                            raise ValueError("non-pos")
                    except ValueError:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {h_col}=1 without valid positive {p_col}={t_px!r}")
                    if not t_src:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {h_col}=1 missing {s_col}")
                    if tok not in path_tokens:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {h_col}=1 missing {tok} in EventPath={epath!r}")
                else:
                    if t_ts != "" or t_px != "" or t_src != "":
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {h_col}=0 but {t_col}/{p_col}/{s_col} non-empty")
                    if tok in path_tokens:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {h_col}=0 but {tok} appeared in EventPath={epath!r}")

            # Legacy HitEMA200/EMA200Time/EMA200TouchPrice MUST strictly mirror EMA200DynamicTarget (never conflated with EMA200AtEntry)
            if (
                row[col_idx["HitEMA200"]].strip() != row[col_idx["HitEMA200DynamicTarget"]].strip()
                or row[col_idx["EMA200Time"]].strip() != row[col_idx["EMA200DynamicTouchTime"]].strip()
                or row[col_idx["EMA200TouchPrice"]].strip() != row[col_idx["EMA200DynamicTouchPrice"]].strip()
            ):
                _record_capped_err(
                    errs,
                    f"RX_Labels row#{row_no}: legacy HitEMA200/EMA200Time/EMA200TouchPrice must mirror HitEMA200DynamicTarget fields",
                )

        if is_v3_3:
            # Phase 2.3.3: Three independent First-Touch definitions per TP1..TP5 + active/broker/EMA200 separation
            try:
                mstep_v = int(row[col_idx["MaxStep"]].strip())
            except ValueError:
                mstep_v = 0
            tpat_lbl = row[col_idx["TradingPatternID"]].strip()
            mtype_lbl = row[col_idx["MatchType"]].strip()
            cid_lbl = row[col_idx["CandidateID"]].strip()
            if not tpat_lbl.startswith("TPAT_"):
                _record_capped_err(errs, f"RX_Labels row#{row_no}: invalid TradingPatternID={tpat_lbl!r}")
            if mtype_lbl not in VALID_MATCH_TYPES_V3_3:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: invalid MatchType={mtype_lbl!r}")
            elif mtype_lbl == "EXACT" and not cid_lbl.startswith("CAND_"):
                _record_capped_err(errs, f"RX_Labels row#{row_no}: MatchType=EXACT requires valid CandidateID")
            elif mtype_lbl != "EXACT" and cid_lbl != "":
                _record_capped_err(errs, f"RX_Labels row#{row_no}: non-exact MatchType={mtype_lbl} MUST leave CandidateID empty, got {cid_lbl!r}")

            for k in range(1, 6):
                p = f"TP{k}"
                beyond_s = row[col_idx[f"{p}_AlreadyBeyondTargetAtEntry"]].strip()
                if beyond_s not in ("0", "1", "UNKNOWN"):
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_AlreadyBeyondTargetAtEntry={beyond_s!r} invalid")
                fc_hit = row[col_idx[f"{p}_FirstDirectionalCrossAfterEntry"]].strip()
                fc_t = row[col_idx[f"{p}_FirstCrossTime"]].strip()
                fc_p = row[col_idx[f"{p}_FirstCrossPrice"]].strip()
                fc_ty = row[col_idx[f"{p}_FirstCrossType"]].strip()
                if fc_hit not in ("0", "1"):
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstDirectionalCrossAfterEntry={fc_hit!r} invalid")
                elif fc_hit == "1":
                    if not fc_t or (step1_t and fc_t < step1_t):
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstCrossTime({fc_t}) invalid or < Step1FillTime({step1_t})")
                    try:
                        pv = float(fc_p)
                        if not math.isfinite(pv) or pv <= 0.0:
                            raise ValueError("non-pos")
                    except ValueError:
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstCrossPrice={fc_p!r} invalid")
                    if fc_ty not in ("NORMAL_CROSS", "GAP_CROSS", "BROKER_TP_DEAL_CROSS"):
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstCrossType={fc_ty!r} invalid for hit=1")
                else:
                    if fc_t != "" or fc_p != "":
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstDirectionalCrossAfterEntry=0 but FirstCrossTime/Price non-empty")
                    if fc_ty != "NOT_APPLICABLE":
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstDirectionalCrossAfterEntry=0 requires FirstCrossType='NOT_APPLICABLE', got {fc_ty!r}")

                pa_hit = row[col_idx[f"{p}_FirstTouchAfterStepActivation"]].strip()
                pa_t = row[col_idx[f"{p}_PostActTouchTime"]].strip()
                pa_p = row[col_idx[f"{p}_PostActTouchPrice"]].strip()
                pa_ty = row[col_idx[f"{p}_PostActTouchType"]].strip()
                # Must strictly mirror legacy HitTP{k} / TP{k}Time / TP{k}TouchPrice
                if (
                    pa_hit != row[col_idx[f"Hit{p}"]].strip()
                    or pa_t != row[col_idx[f"{p}Time"]].strip()
                    or pa_p != row[col_idx[f"{p}TouchPrice"]].strip()
                ):
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstTouchAfterStepActivation fields must mirror Hit{p}/{p}Time/{p}TouchPrice")
                if pa_hit not in ("0", "1"):
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstTouchAfterStepActivation={pa_hit!r} invalid")
                elif pa_hit == "1":
                    if k >= 2:
                        if mstep_v < k or row[col_idx[f"ReachedStep{k}"]].strip() != "1":
                            _record_capped_err(errs, f"RX_Labels row#{row_no}: unactivated Step{k} (MaxStep={mstep_v}) cannot have {p}_FirstTouchAfterStepActivation=1")
                        sk_t = row[col_idx[f"Step{k}Time"]].strip()
                        if not sk_t or not pa_t or pa_t < sk_t:
                            _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_PostActTouchTime({pa_t}) < Step{k}Time({sk_t})")
                    else:
                        if not pa_t or (step1_t and pa_t < step1_t):
                            _record_capped_err(errs, f"RX_Labels row#{row_no}: TP1_PostActTouchTime({pa_t}) < Step1FillTime({step1_t})")
                    if pa_ty not in ("NORMAL_CROSS", "GAP_CROSS", "BROKER_TP_DEAL_CROSS", "ALREADY_BEYOND_AT_STEP_ACTIVATION"):
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_PostActTouchType={pa_ty!r} invalid for hit=1")
                else:
                    if pa_t != "" or pa_p != "":
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstTouchAfterStepActivation=0 but PostActTouchTime/Price non-empty")
                    if pa_ty != "NOT_APPLICABLE":
                        _record_capped_err(errs, f"RX_Labels row#{row_no}: {p}_FirstTouchAfterStepActivation=0 requires PostActTouchType='NOT_APPLICABLE', got {pa_ty!r}")

            latt = row[col_idx["LastActiveTargetType"]].strip()
            if latt not in VALID_ACTIVE_TARGET_TYPES_V3_3:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: LastActiveTargetType={latt!r} invalid")
            try:
                atcc = int(row[col_idx["ActiveTargetChangedCount"]].strip())
                if atcc < 0:
                    raise ValueError("neg")
            except ValueError:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: invalid ActiveTargetChangedCount")

            btp_f = row[col_idx["BrokerTPExecutionFlag"]].strip()
            btp_t = row[col_idx["BrokerTPExecutionTime"]].strip()
            btp_p = row[col_idx["BrokerTPExecutionPrice"]].strip()
            btp_ty = row[col_idx["BrokerTPExecutionTargetType"]].strip()
            if btp_f not in ("0", "1"):
                _record_capped_err(errs, f"RX_Labels row#{row_no}: BrokerTPExecutionFlag={btp_f!r} invalid")
            elif btp_f == "1":
                if not btp_t or (step1_t and btp_t < step1_t):
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: BrokerTPExecutionTime({btp_t}) invalid or < Step1FillTime({step1_t})")
                try:
                    pv = float(btp_p)
                    if not math.isfinite(pv) or pv <= 0.0:
                        raise ValueError("non-pos")
                except ValueError:
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: BrokerTPExecutionPrice={btp_p!r} invalid")
                if btp_ty not in (VALID_BROKER_TP_TARGET_TYPES_V3_3 - {"NOT_APPLICABLE"}):
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: BrokerTPExecutionTargetType={btp_ty!r} invalid for flag=1")
            else:
                if btp_t != "" or btp_p != "":
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: BrokerTPExecutionFlag=0 but Time/Price non-empty")
                if btp_ty != "NOT_APPLICABLE":
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: BrokerTPExecutionFlag=0 requires BrokerTPExecutionTargetType='NOT_APPLICABLE', got {btp_ty!r}")

            ema_bey = row[col_idx["EMA200AtEntry_AlreadyBeyondAtEntry"]].strip()
            ema_ect = row[col_idx["EMA200AtEntry_CrossType"]].strip()
            ema_dct = row[col_idx["EMA200Dynamic_CrossType"]].strip()
            if ema_bey not in ("0", "1", "UNKNOWN"):
                _record_capped_err(errs, f"RX_Labels row#{row_no}: EMA200AtEntry_AlreadyBeyondAtEntry={ema_bey!r} invalid")
            if ema_bey == "1" and row[col_idx["HitEMA200AtEntry"]].strip() == "1":
                _record_capped_err(errs, f"RX_Labels row#{row_no}: EMA200AtEntry_AlreadyBeyondAtEntry=1 forbids HitEMA200AtEntry=1")
            if ema_ect not in VALID_CROSS_TYPES_V3_3:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: EMA200AtEntry_CrossType={ema_ect!r} invalid")
            if row[col_idx["HitEMA200AtEntry"]].strip() == "0" and ema_ect != "NOT_APPLICABLE":
                _record_capped_err(errs, f"RX_Labels row#{row_no}: HitEMA200AtEntry=0 requires EMA200AtEntry_CrossType='NOT_APPLICABLE'")
            if ema_dct not in VALID_CROSS_TYPES_V3_3:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: EMA200Dynamic_CrossType={ema_dct!r} invalid")
            if row[col_idx["HitEMA200DynamicTarget"]].strip() == "0" and ema_dct != "NOT_APPLICABLE":
                _record_capped_err(errs, f"RX_Labels row#{row_no}: HitEMA200DynamicTarget=0 requires EMA200Dynamic_CrossType='NOT_APPLICABLE'")

        if is_fin and not is_cens:
            if fev == "TP" and is_ext:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: broker TP close misclassified as IsExternalClose=1")
            if fev == "STOP" and is_ext:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: STOP close misclassified as IsExternalClose=1")
        return

    if is_fin and not is_cens:
        if not epath:
            _record_capped_err(errs, f"RX_Labels row#{row_no}: finalized setup has empty EventPath")
        if fev == "TP":
            if is_ext:
                _record_capped_err(errs, f"RX_Labels row#{row_no}: broker TP close misclassified as IsExternalClose=1")
            try:
                mstep = int(row[col_idx["MaxStep"]].strip())
            except ValueError:
                mstep = 0
            if 1 <= mstep <= 3:
                h_col = f"HitTP{mstep}"
                if row[col_idx[h_col]].strip() != "1":
                    _record_capped_err(errs, f"RX_Labels row#{row_no}: FinalEvent=TP at MaxStep={mstep} but {h_col}!=1")
        if fev == "STOP" and is_ext:
            _record_capped_err(errs, f"RX_Labels row#{row_no}: STOP close misclassified as IsExternalClose=1")


def _validate_rx_events_v3_row(
    row: List[str],
    col_idx: Dict[str, int],
    row_no: int,
    stats: StreamedCSVStats,
    is_v3_1: bool = False,
    is_v3_2: bool = False,
) -> None:
    errs = stats.rx_quality_errors
    ename = row[col_idx["EventName"]].strip()
    eprice_s = row[col_idx["EventPrice"]].strip()
    etime_s = row[col_idx["EventTime"]].strip() if "EventTime" in col_idx else ""
    if is_v3_2 and ename == "EMA200_TOUCH":
        _record_capped_err(errs, f"RX_Events row#{row_no}: conflated EMA200_TOUCH forbidden in Phase 2.3.2 (use EMA200_ENTRY_TOUCH or EMA200_DYNAMIC_TOUCH)")
        return
    touch_evts = ("TP1_TOUCH", "TP2_TOUCH", "TP3_TOUCH", "TP4_TOUCH", "TP5_TOUCH", "EMA200_TOUCH", "EMA200_ENTRY_TOUCH", "EMA200_DYNAMIC_TOUCH")
    if ename in touch_evts:
        if is_v3_1 and not etime_s:
            _record_capped_err(errs, f"RX_Events row#{row_no}: {ename} has empty EventTime (fabrication forbidden)")
        try:
            ep = float(eprice_s)
            if not math.isfinite(ep) or ep <= 0.0:
                _record_capped_err(errs, f"RX_Events row#{row_no}: {ename} has non-positive EventPrice={eprice_s!r}")
        except ValueError:
            _record_capped_err(errs, f"RX_Events row#{row_no}: {ename} has non-numeric EventPrice={eprice_s!r}")
    elif ename in ("BROKER_TP_CLOSE", "BROKER_SL_CLOSE", "EXIT_COMPLETED"):
        try:
            ep = float(eprice_s)
            if not math.isfinite(ep) or ep <= 0.0:
                _record_capped_err(errs, f"RX_Events row#{row_no}: {ename} has non-positive EventPrice={eprice_s!r}")
        except ValueError:
            _record_capped_err(errs, f"RX_Events row#{row_no}: {ename} has non-numeric EventPrice={eprice_s!r}")


def stream_validate_csv(
    path: Path,
    dataset_id: str,
    delimiter: str,
    expected_columns: Tuple[str, ...],
    expected_runid: Optional[str],
    runid_col: Optional[str],
    conn: Optional[sqlite3.Connection],
    res: VerificationResult,
    expect_bom: Optional[bool] = None,
    expect_excel_sep: Optional[bool] = None,
    expected_symbol: Optional[str] = None,
    expected_timeframe: Optional[str] = None,
    perf_profile: Optional[Dict[str, Any]] = None,
    is_phase_2_3: bool = False,
    is_phase_2_3_1: bool = False,
    is_phase_2_3_2: bool = False,
    is_phase_2_3_3: bool = False,
) -> StreamedCSVStats:
    stats = StreamedCSVStats(dataset_id=dataset_id, filename=path.name)
    stats.file_size_bytes = path.stat().st_size
    if stats.file_size_bytes == 0:
        res.fail("EMPTY_FILE", f"{dataset_id} ({path.name}) is 0 bytes")
        return stats

    with path.open("rb") as fb:
        head = fb.read(32)
        if b"\x00" in head:
            res.fail("NUL_BYTE_IN_CSV", f"{dataset_id} ({path.name}): contains embedded or trailing NUL (0x00) byte")
            return stats
        while True:
            chunk = fb.read(65536)
            if not chunk:
                break
            if b"\x00" in chunk:
                res.fail("NUL_BYTE_IN_CSV", f"{dataset_id} ({path.name}): contains embedded or trailing NUL (0x00) byte")
                return stats
    stats.has_bom = head.startswith(b"\xef\xbb\xbf")
    if expect_bom is True and not stats.has_bom:
        res.fail("BOM_MISMATCH", f"{dataset_id} ({path.name}): expected UTF-8 BOM, missing")

    csv.field_size_limit(min(sys.maxsize, 16 * 1024 * 1024))

    batch: List[Tuple[Any, ...]] = []
    seen_perf_keys: Set[Tuple[str, str]] = set()
    encoding = "utf-8-sig" if stats.has_bom else "utf-8"

    try:
        with path.open("r", encoding=encoding, errors="strict", newline="") as f:
            first_line = f.readline()
            if not first_line:
                res.fail("EMPTY_CSV", f"{dataset_id} ({path.name}) has no header line")
                return stats
            stripped_first = first_line.strip()
            if stripped_first.lower().startswith("sep="):
                stats.has_sep_preamble = True
                sep_val = stripped_first[4:]
                if sep_val != delimiter:
                    res.fail(
                        "SEP_PREAMBLE_MISMATCH",
                        f"{dataset_id} ({path.name}): preamble sep={sep_val!r} != expected {delimiter!r}",
                    )
                header_line = f.readline()
            else:
                header_line = first_line

            if expect_excel_sep is True and not stats.has_sep_preamble:
                res.fail(
                    "SEP_PREAMBLE_MISSING",
                    f"{dataset_id} ({path.name}): expected sep={delimiter} preamble",
                )
            elif expect_excel_sep is False and stats.has_sep_preamble:
                res.fail(
                    "SEP_PREAMBLE_UNEXPECTED",
                    f"{dataset_id} ({path.name}): unexpected Excel sep= preamble",
                )

            if not header_line or not header_line.strip():
                res.fail("MISSING_HEADER", f"{dataset_id} ({path.name}) has no CSV header")
                return stats

            header = tuple(next(csv.reader([header_line], delimiter=delimiter)))
            stats.header = header

            if header != expected_columns:
                if len(header) != len(expected_columns):
                    res.fail(
                        "HEADER_COLUMN_COUNT_MISMATCH",
                        f"{dataset_id} ({path.name}): got {len(header)} cols, expected {len(expected_columns)}",
                    )
                else:
                    if sorted(header) == sorted(expected_columns):
                        diffs = [
                            f"col[{idx}]: got={a!r} expected={b!r}"
                            for idx, (a, b) in enumerate(zip(header, expected_columns))
                            if a != b
                        ]
                        res.fail(
                            "HEADER_COLUMN_ORDER_MISMATCH",
                            f"{dataset_id} ({path.name}): column order wrong ({'; '.join(diffs[:5])})",
                        )
                    else:
                        diffs = [
                            f"col[{idx}]: got={a!r} expected={b!r}"
                            for idx, (a, b) in enumerate(zip(header, expected_columns))
                            if a != b
                        ]
                        res.fail(
                            "HEADER_COLUMN_NAME_MISMATCH",
                            f"{dataset_id} ({path.name}): column names wrong ({'; '.join(diffs[:5])})",
                        )

            col_idx = {name: i for i, name in enumerate(header)}
            expected_n = len(expected_columns)
            rid_i = col_idx.get(runid_col) if runid_col else None

            setup_i = col_idx.get("SetupID")
            rec_i = col_idx.get("RecordID")
            pos_i = col_idx.get("PositionID")
            step_i = col_idx.get("StepNo")
            fev_i = col_idx.get("FinalEvent")
            cens_i = col_idx.get("IsCensored", col_idx.get("Censored"))
            pnl_i = col_idx.get("FinalProfit")
            cand_i = col_idx.get("CandidateID")
            sig_i = col_idx.get("SignalID")
            was_exec_i = col_idx.get("WasExecuted")
            counter_ema200_i = col_idx.get("CounterEMA200")
            hit_ema200_entry_i = col_idx.get("HitEMA200AtEntry")

            has_div_v3_1_cols = (
                is_phase_2_3_1
                and dataset_id == "DS-02"
                and "ValidComboCountOnPivot" in col_idx
                and "CandidateRankOnPivot" in col_idx
                and "RunnerUpQualityScore" in col_idx
            )
            has_me_v3_cols = (
                is_phase_2_3
                and dataset_id == "DS-04"
                and "CandidateID" in col_idx
                and "ReferencePriceType" in col_idx
                and "Complete_240m" in col_idx
            )
            has_rx_feat_v3_1_cols = (
                is_phase_2_3_1
                and dataset_id == "DS-05a"
                and "TP4" in col_idx
                and "TP5" in col_idx
            )
            has_rx_lbl_v3_cols = (
                is_phase_2_3
                and dataset_id == "DS-05b"
                and "EventPath" in col_idx
                and "IsExternalClose" in col_idx
            )
            has_rx_evt_v3_cols = (
                is_phase_2_3
                and dataset_id == "DS-05c"
                and "EventName" in col_idx
                and "EventPrice" in col_idx
            )

            has_perf_cols = (
                dataset_id == "DS-09"
                and all(
                    k in col_idx
                    for k in ("record_type", "name", "symbol", "timeframe", "calls", "total_us", "avg_us", "max_us", "hist_counts")
                )
            )

            reader = csv.reader(f, delimiter=delimiter)
            data_line_no = 0
            for row in reader:
                if not row or (len(row) == 1 and row[0] == ""):
                    continue
                data_line_no += 1
                if len(row) != expected_n:
                    stats.malformed_rows += 1
                    if not stats.first_malformed_detail:
                        stats.first_malformed_detail = (
                            f"row#{data_line_no}: got {len(row)} cols, expected {expected_n}"
                        )
                    continue
                stats.row_count += 1

                if rid_i is not None and rid_i < len(row):
                    rv = row[rid_i]
                    if len(stats.distinct_runids) < 20:
                        stats.distinct_runids.add(rv)
                    if expected_runid is not None and rv != expected_runid:
                        stats.runid_mismatches += 1
                        if not stats.first_runid_mismatch:
                            stats.first_runid_mismatch = (
                                f"row#{data_line_no}: got RunID={rv!r}, expected {expected_runid!r}"
                            )

                if has_perf_cols:
                    _validate_perf_audit_row(
                        row,
                        col_idx,
                        data_line_no,
                        expected_symbol,
                        expected_timeframe,
                        seen_perf_keys,
                        stats,
                        perf_profile or PERF_AUDIT_PROFILES["V1"],
                    )

                if dataset_id == "DS-05b":
                    fev = row[fev_i] if fev_i is not None else ""
                    cens_raw = row[cens_i].strip().lower() if cens_i is not None else "0"
                    is_cens = cens_raw in ("1", "true", "yes")
                    if is_cens:
                        stats.rx_censored_count += 1
                    ev_norm = _normalize_event_string(fev)
                    is_eot = is_cens or ("EOT_OPEN" in ev_norm) or ("EA_STOPPED_OPEN" in ev_norm)
                    if is_eot:
                        stats.rx_eot_count += 1
                    else:
                        stats.rx_non_eot_count += 1
                        ft = _os_get_final_token(ev_norm)
                        if _os_is_stop_token(ft):
                            stats.rx_stop_count += 1
                        elif _os_is_target_token(ft):
                            stats.rx_tp_count += 1
                        else:
                            stats.rx_other_closed_count += 1
                        if pnl_i is not None:
                            try:
                                pv = float(row[pnl_i].strip())
                                if not math.isfinite(pv):
                                    raise ValueError("non-finite")
                                stats.rx_realized_pnl_sum += pv
                            except ValueError:
                                stats.rx_invalid_profit_rows += 1

                if has_div_v3_1_cols:
                    _validate_div_candidate_v3_1_row(row, col_idx, data_line_no, stats)
                if has_me_v3_cols:
                    _validate_market_edge_v3_row(row, col_idx, data_line_no, stats, is_v3_1=is_phase_2_3_1, is_v3_2=is_phase_2_3_2, is_v3_3=is_phase_2_3_3)
                if is_phase_2_3_3 and dataset_id == "DS-10" and "TradingPatternID" in col_idx:
                    _validate_trading_div_signal_row(row, col_idx, data_line_no, stats)
                if has_rx_feat_v3_1_cols:
                    for tp_col in ("TP4", "TP5"):
                        v_s = row[col_idx[tp_col]].strip()
                        try:
                            v_f = float(v_s)
                            if not math.isfinite(v_f) or v_f < 0.0:
                                raise ValueError("invalid")
                        except ValueError:
                            _record_capped_err(stats.rx_quality_errors, f"RX_Features row#{data_line_no}: invalid {tp_col}={v_s!r}")
                if has_rx_lbl_v3_cols:
                    _validate_rx_labels_v3_row(row, col_idx, data_line_no, stats, is_v3_1=is_phase_2_3_1, is_v3_2=is_phase_2_3_2, is_v3_3=is_phase_2_3_3)
                if has_rx_evt_v3_cols:
                    _validate_rx_events_v3_row(row, col_idx, data_line_no, stats, is_v3_1=is_phase_2_3_1, is_v3_2=is_phase_2_3_2)

                if conn is None:
                    continue

                def _g(cname: str) -> str:
                    i = col_idx.get(cname)
                    return row[i].strip() if i is not None and i < len(row) else ""

                def _gf(cname: str) -> float:
                    s = _g(cname)
                    if not s:
                        return 0.0
                    try:
                        v = float(s)
                        return v if math.isfinite(v) else 0.0
                    except ValueError:
                        return 0.0

                if is_phase_2_3 and dataset_id == "DS-02" and cand_i is not None:
                    batch.append((
                        row[cand_i], _g("P1Time"), _g("P2Time"), _g("P3Time"),
                        _g("ConfirmationTime"), _g("Side"), _g("PivotScale"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO div_candidates(candidate_id, p1_time, p2_time, p3_time, conf_time, side, pivot_scale) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "CandidateID",
                        )
                elif is_phase_2_3 and dataset_id == "DS-03" and cand_i is not None and sig_i is not None:
                    sid_v = row[setup_i] if setup_i is not None else ""
                    batch.append((
                        row[cand_i], row[sig_i], sid_v,
                        _g("TradingPatternID"), _g("NearestCandidateID"), _g("MatchType"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_ignore_batch(
                            conn,
                            "INSERT INTO gann_signals(candidate_id, signal_id, setup_id, trading_pattern_id, nearest_candidate_id, match_type) VALUES (?, ?, ?, ?, ?, ?)",
                            batch,
                        )
                elif is_phase_2_3 and dataset_id == "DS-04" and cand_i is not None:
                    cid_v = row[cand_i].strip()
                    tpat_v = _g("TradingPatternID")
                    rkey = cid_v if cid_v else (f"TPAT:{tpat_v}" if tpat_v else f"ROW:{data_line_no}")
                    sig_v = row[sig_i] if sig_i is not None else ""
                    sid_v = row[setup_i] if setup_i is not None else ""
                    pid_v = row[pos_i] if pos_i is not None else ""
                    wex_v = 1 if (was_exec_i is not None and row[was_exec_i].strip() == "1") else 0
                    exm_v = 1 if _g("TradingPatternExactMatch") == "1" else 0
                    batch.append((
                        rkey, cid_v, sig_v, sid_v, pid_v, wex_v,
                        tpat_v, _g("RecordSource"), _g("NearestCandidateID"), _g("MatchType"), exm_v,
                        _g("P1Time"), _g("P2Time"), _g("P3Time"), _g("ConfirmationTime"),
                        _g("Direction"), _g("PivotScale"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO me_candidates(row_key, candidate_id, signal_id, setup_id, position_id, was_executed, trading_pattern_id, record_source, nearest_candidate_id, match_type, exact_match, p1_time, p2_time, p3_time, conf_time, side, pivot_scale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "CandidateID/TradingPatternID",
                        )
                elif is_phase_2_3_3 and dataset_id == "DS-10" and "TradingPatternID" in col_idx:
                    batch.append((
                        _g("TradingPatternID"), _g("SignalID"), _g("CandidateID"),
                        _g("NearestCandidateID"), _g("MatchType"),
                        1 if _g("TradingPatternExactMatch") == "1" else 0,
                        _g("SetupID"), _g("PositionID"),
                        1 if _g("WasExecuted") == "1" else 0,
                        _g("P1Time"), _g("P2Time"), _g("P3Time"), _g("ConfirmationTime"),
                        _g("Side"), _g("PivotScale"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO trading_div_signals(trading_pattern_id, signal_id, candidate_id, nearest_candidate_id, match_type, exact_match, setup_id, position_id, was_executed, p1_time, p2_time, p3_time, conf_time, side, pivot_scale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "TradingPatternID",
                        )
                elif dataset_id == "DS-05a" and setup_i is not None:
                    pid = row[pos_i] if pos_i is not None else ""
                    cid = row[cand_i] if cand_i is not None else ""
                    sid_str = row[sig_i] if sig_i is not None else ""
                    ce_raw = row[counter_ema200_i].strip().lower() if counter_ema200_i is not None else ""
                    ce_int = 1 if ce_raw in ("1", "true", "yes") else (0 if ce_raw in ("0", "false", "no") else -1)
                    batch.append((
                        row[setup_i], pid, cid, sid_str, ce_int,
                        _g("TradingPatternID"), _g("NearestCandidateID"), _g("MatchType"),
                        _g("Direction"), _g("SignalSource"), _g("P1Time"), _g("P2Time"), _g("P3Time"),
                        _gf("TP1"), _gf("TP2"), _gf("TP3"), _gf("TP4"), _gf("TP5"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO rx_features(setup_id, position_id, candidate_id, signal_id, counter_ema200, trading_pattern_id, nearest_candidate_id, match_type, direction, signal_source, p1_time, p2_time, p3_time, tp1, tp2, tp3, tp4, tp5) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "SetupID",
                        )
                elif dataset_id == "DS-05b" and setup_i is not None:
                    pid = row[pos_i] if pos_i is not None else ""
                    fev = row[fev_i] if fev_i is not None else ""
                    cens_raw = row[cens_i].strip().lower() if cens_i is not None else "0"
                    cens_int = 1 if cens_raw in ("1", "true", "yes") else 0
                    cid = row[cand_i] if cand_i is not None else ""
                    sid_str = row[sig_i] if sig_i is not None else ""
                    he_raw = row[hit_ema200_entry_i].strip().lower() if hit_ema200_entry_i is not None else ""
                    he_int = 1 if he_raw in ("1", "true", "yes") else (0 if he_raw in ("0", "false", "no") else -1)
                    batch.append((
                        row[setup_i], pid, fev, cens_int, cid, sid_str, he_int,
                        _g("TradingPatternID"), _g("NearestCandidateID"), _g("MatchType"),
                        _gf("TP1_FirstCrossPrice"), _gf("TP2_FirstCrossPrice"), _gf("TP3_FirstCrossPrice"),
                        _gf("TP4_FirstCrossPrice"), _gf("TP5_FirstCrossPrice"),
                        _gf("TP1_PostActTouchPrice"), _gf("TP2_PostActTouchPrice"), _gf("TP3_PostActTouchPrice"),
                        _gf("TP4_PostActTouchPrice"), _gf("TP5_PostActTouchPrice"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO rx_labels(setup_id, position_id, final_event, is_censored, candidate_id, signal_id, hit_ema200_at_entry, trading_pattern_id, nearest_candidate_id, match_type, tp1_cross_px, tp2_cross_px, tp3_cross_px, tp4_cross_px, tp5_cross_px, tp1_post_px, tp2_post_px, tp3_post_px, tp4_post_px, tp5_post_px) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "SetupID",
                        )
                elif dataset_id == "DS-05c" and setup_i is not None:
                    batch.append((row[setup_i], _g("TradingPatternID")))
                    if len(batch) >= BATCH_SIZE:
                        with conn:
                            conn.executemany("INSERT OR IGNORE INTO rx_event_setups(setup_id) VALUES (?)", [(b[0],) for b in batch])
                            if is_phase_2_3_3:
                                conn.executemany("INSERT INTO rx_event_tpats(setup_id, trading_pattern_id) VALUES (?, ?)", batch)
                        batch.clear()
                elif dataset_id == "DS-06" and rec_i is not None and setup_i is not None and step_i is not None:
                    try:
                        st_no = int(row[step_i])
                    except ValueError:
                        st_no = -1
                    if st_no < 1 or st_no > 5:
                        stats.invalid_steps += 1
                    cid = row[cand_i] if cand_i is not None else ""
                    sid_str = row[sig_i] if sig_i is not None else ""
                    batch.append((
                        row[rec_i], row[setup_i], st_no, cid, sid_str,
                        _g("TradingPatternID"), _g("NearestCandidateID"), _g("MatchType"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO pos_open(record_id, setup_id, step_no, candidate_id, signal_id, trading_pattern_id, nearest_candidate_id, match_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "RecordID",
                        )
                elif dataset_id == "DS-07" and rec_i is not None and setup_i is not None and step_i is not None:
                    try:
                        st_no = int(row[step_i])
                    except ValueError:
                        st_no = -1
                    if st_no < 1 or st_no > 5:
                        stats.invalid_steps += 1
                    cid = row[cand_i] if cand_i is not None else ""
                    sid_str = row[sig_i] if sig_i is not None else ""
                    batch.append((
                        row[rec_i], row[setup_i], st_no, cid, sid_str,
                        _g("TradingPatternID"), _g("NearestCandidateID"), _g("MatchType"),
                    ))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO step_place(record_id, setup_id, step_no, candidate_id, signal_id, trading_pattern_id, nearest_candidate_id, match_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            batch,
                            stats,
                            "RecordID",
                        )
                elif dataset_id == "DS-06b" and rec_i is not None and setup_i is not None:
                    batch.append((row[rec_i], row[setup_i]))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO s1_comp(record_id, setup_id) VALUES (?, ?)",
                            batch,
                            stats,
                            "RecordID",
                        )

            if conn is not None and batch:
                if is_phase_2_3 and dataset_id == "DS-02":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO div_candidates(candidate_id, p1_time, p2_time, p3_time, conf_time, side, pivot_scale) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "CandidateID",
                    )
                elif is_phase_2_3 and dataset_id == "DS-03":
                    _flush_ignore_batch(
                        conn,
                        "INSERT INTO gann_signals(candidate_id, signal_id, setup_id, trading_pattern_id, nearest_candidate_id, match_type) VALUES (?, ?, ?, ?, ?, ?)",
                        batch,
                    )
                elif is_phase_2_3 and dataset_id == "DS-04":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO me_candidates(row_key, candidate_id, signal_id, setup_id, position_id, was_executed, trading_pattern_id, record_source, nearest_candidate_id, match_type, exact_match, p1_time, p2_time, p3_time, conf_time, side, pivot_scale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "CandidateID/TradingPatternID",
                    )
                elif is_phase_2_3_3 and dataset_id == "DS-10":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO trading_div_signals(trading_pattern_id, signal_id, candidate_id, nearest_candidate_id, match_type, exact_match, setup_id, position_id, was_executed, p1_time, p2_time, p3_time, conf_time, side, pivot_scale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "TradingPatternID",
                    )
                elif dataset_id == "DS-05a":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO rx_features(setup_id, position_id, candidate_id, signal_id, counter_ema200, trading_pattern_id, nearest_candidate_id, match_type, direction, signal_source, p1_time, p2_time, p3_time, tp1, tp2, tp3, tp4, tp5) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "SetupID",
                    )
                elif dataset_id == "DS-05b":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO rx_labels(setup_id, position_id, final_event, is_censored, candidate_id, signal_id, hit_ema200_at_entry, trading_pattern_id, nearest_candidate_id, match_type, tp1_cross_px, tp2_cross_px, tp3_cross_px, tp4_cross_px, tp5_cross_px, tp1_post_px, tp2_post_px, tp3_post_px, tp4_post_px, tp5_post_px) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "SetupID",
                    )
                elif dataset_id == "DS-05c":
                    with conn:
                        conn.executemany("INSERT OR IGNORE INTO rx_event_setups(setup_id) VALUES (?)", [(b[0],) for b in batch])
                        if is_phase_2_3_3:
                            conn.executemany("INSERT INTO rx_event_tpats(setup_id, trading_pattern_id) VALUES (?, ?)", batch)
                    batch.clear()
                elif dataset_id == "DS-06":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO pos_open(record_id, setup_id, step_no, candidate_id, signal_id, trading_pattern_id, nearest_candidate_id, match_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "RecordID",
                    )
                elif dataset_id == "DS-07":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO step_place(record_id, setup_id, step_no, candidate_id, signal_id, trading_pattern_id, nearest_candidate_id, match_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        batch,
                        stats,
                        "RecordID",
                    )
                elif dataset_id == "DS-06b":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO s1_comp(record_id, setup_id) VALUES (?, ?)",
                        batch,
                        stats,
                        "RecordID",
                    )

    except (UnicodeDecodeError, csv.Error) as exc:
        res.fail("CSV_PARSE_OR_TRUNCATION_ERROR", f"{dataset_id} ({path.name}): {exc}")
        return stats

    if stats.malformed_rows > 0:
        res.fail(
            "TRUNCATED_OR_MALFORMED_CSV",
            f"{dataset_id} ({path.name}): {stats.malformed_rows} malformed/truncated rows ({stats.first_malformed_detail})",
        )
    if stats.runid_mismatches > 0:
        res.fail(
            "RUNID_MISMATCH",
            f"{dataset_id} ({path.name}): {stats.runid_mismatches} rows have wrong RunID ({stats.first_runid_mismatch})",
        )
    if stats.duplicate_keys > 0:
        res.fail(
            "DUPLICATE_PRIMARY_KEY",
            f"{dataset_id} ({path.name}): {stats.duplicate_keys} duplicate keys ({stats.first_duplicate_key})",
        )
    if stats.invalid_steps > 0:
        res.fail(
            "INVALID_STEP_NUMBER",
            f"{dataset_id} ({path.name}): {stats.invalid_steps} rows have StepNo outside 1..5",
        )
    if stats.rx_invalid_profit_rows > 0:
        res.fail(
            "RX_LABELS_INVALID_PROFIT",
            f"{dataset_id} ({path.name}): {stats.rx_invalid_profit_rows} non-EOT rows have non-numeric/non-finite FinalProfit",
        )
    if stats.me_v3_errors:
        res.fail(
            "MARKET_EDGE_V3_INTEGRITY_ERROR",
            f"{dataset_id} ({path.name}): {'; '.join(stats.me_v3_errors[:5])}",
        )
    if stats.rx_quality_errors:
        res.fail(
            "RX_LABEL_QUALITY_ERROR",
            f"{dataset_id} ({path.name}): {'; '.join(stats.rx_quality_errors[:5])}",
        )
    if stats.tds_errors:
        res.fail(
            "TRADING_DIV_SIGNALS_ERROR",
            f"{dataset_id} ({path.name}): {'; '.join(stats.tds_errors[:5])}",
        )
    if dataset_id == "DS-09" and has_perf_cols:
        validate_perf_audit_stats(stats, res, perf_profile=perf_profile)
    return stats


def derive_mandatory_datasets(
    manifest: Dict[str, Any],
    entries_by_id: Dict[str, Dict[str, Any]],
    run_dir: Path,
) -> Set[str]:
    """Independently compute which DatasetIDs MUST be expected=True and present on disk."""
    inputs = manifest.get("inputs") or {}
    ts = manifest.get("trade_summary") or {}
    is_tester = bool(manifest.get("is_tester", True))
    total_setups = int(ts.get("total_setups", 0) or 0)
    total_positions = int(ts.get("total_positions", 0) or 0)

    mandatory: Set[str] = {
        "DS-05a",
        "DS-05b",
        "DS-05c",
        "DS-05d",
        "DS-05e",
        "DS-06f",
    }

    if is_tester:
        mandatory.add("DS-09")
        if schema_is_phase_2_3_3(str(manifest.get("contract_phase", ""))):
            mandatory.add("DS-10")

    if inputs.get("inp_enable_market_edge_collector", True) is True:
        mandatory.add("DS-04")

    if inputs.get("inp_export_position_open_dataset", True) is True:
        mandatory.add("DS-06b")
        mandatory.add("DS-06c")
        if total_positions > 0 or total_setups > 0:
            mandatory.update({"DS-06", "DS-07", "DS-06d", "DS-06e"})

    def _file_on_disk(ds_id: str) -> bool:
        ent = entries_by_id.get(ds_id)
        if not ent or not ent.get("filename"):
            return False
        return (run_dir / ent["filename"]).is_file()

    def _rows_attempted(ds_id: str) -> int:
        ent = entries_by_id.get(ds_id)
        if not ent:
            return 0
        return int(ent.get("rows_attempted", ent.get("data_rows", 0)) or 0)

    if (
        (inputs.get("inp_div_research_export", False) is True and total_setups > 0)
        or _rows_attempted("DS-02") > 0
        or _file_on_disk("DS-02")
    ):
        mandatory.add("DS-02")

    if (
        (
            inputs.get("inp_gann_enable", False) is True
            and inputs.get("inp_gann_research_export", False) is True
            and total_setups > 0
        )
        or _rows_attempted("DS-03") > 0
        or _file_on_disk("DS-03")
    ):
        mandatory.add("DS-03")

    if _rows_attempted("DS-08") > 0 or _file_on_disk("DS-08"):
        mandatory.add("DS-08")

    return mandatory


def verify_trade_summary_outcomes(
    trade_summary: Dict[str, Any],
    rx_labels_stats: Optional[StreamedCSVStats],
    actual_setups: int,
    res: VerificationResult,
) -> Dict[str, Any]:
    """Reconcile trade_summary outcome counters and realized PnL against RX_Labels.csv."""
    outcome_keys = ("tp_count", "stop_count", "eot_count", "other_closed_count", "censored_count")
    vals: Dict[str, Optional[int]] = {}
    all_valid_ints = True
    for k in outcome_keys:
        v = trade_summary.get(k)
        if not _is_strict_int(v) or v < 0:
            res.fail("INVALID_TRADE_SUMMARY_COUNTER", f"trade_summary.{k}={v!r} must be a non-negative integer")
            vals[k] = None
            all_valid_ints = False
        else:
            vals[k] = v

    if all_valid_ints:
        tp_m = vals["tp_count"] or 0
        stop_m = vals["stop_count"] or 0
        eot_m = vals["eot_count"] or 0
        other_m = vals["other_closed_count"] or 0
        cens_m = vals["censored_count"] or 0

        outcome_sum = tp_m + stop_m + eot_m + other_m
        m_setups = trade_summary.get("total_setups")
        if _is_strict_int(m_setups) and outcome_sum != m_setups:
            res.fail(
                "OUTCOME_COUNT_SUM_MISMATCH",
                f"tp({tp_m})+stop({stop_m})+eot({eot_m})+other({other_m})={outcome_sum} != manifest total_setups({m_setups})",
            )
        if outcome_sum != actual_setups:
            res.fail(
                "OUTCOME_SUM_VS_RX_MISMATCH",
                f"tp({tp_m})+stop({stop_m})+eot({eot_m})+other({other_m})={outcome_sum} != actual RX setups({actual_setups})",
            )
        if cens_m > eot_m:
            res.fail(
                "CENSORED_EXCEEDS_EOT",
                f"trade_summary.censored_count ({cens_m}) > eot_count ({eot_m})",
            )

        if rx_labels_stats is not None:
            if tp_m != rx_labels_stats.rx_tp_count:
                res.fail(
                    "TP_COUNT_MISMATCH",
                    f"Manifest tp_count={tp_m} != actual RX_Labels tp_count={rx_labels_stats.rx_tp_count}",
                )
            if stop_m != rx_labels_stats.rx_stop_count:
                res.fail(
                    "STOP_COUNT_MISMATCH",
                    f"Manifest stop_count={stop_m} != actual RX_Labels stop_count={rx_labels_stats.rx_stop_count}",
                )
            if eot_m != rx_labels_stats.rx_eot_count:
                res.fail(
                    "EOT_COUNT_MISMATCH",
                    f"Manifest eot_count={eot_m} != actual RX_Labels eot_count={rx_labels_stats.rx_eot_count}",
                )
            if other_m != rx_labels_stats.rx_other_closed_count:
                res.fail(
                    "OTHER_CLOSED_COUNT_MISMATCH",
                    f"Manifest other_closed_count={other_m} != actual RX_Labels other_closed_count={rx_labels_stats.rx_other_closed_count}",
                )
            if cens_m != rx_labels_stats.rx_censored_count:
                res.fail(
                    "CENSORED_COUNT_MISMATCH",
                    f"Manifest censored_count={cens_m} != actual RX_Labels censored_count={rx_labels_stats.rx_censored_count}",
                )

    m_pnl = trade_summary.get("total_realized_pnl")
    if not _is_finite_number(m_pnl):
        res.fail(
            "INVALID_TOTAL_REALIZED_PNL",
            f"trade_summary.total_realized_pnl={m_pnl!r} must be a finite number",
        )
    elif rx_labels_stats is not None:
        non_eot_n = rx_labels_stats.rx_non_eot_count
        # Each non-EOT row in RX_Labels.csv is formatted with DoubleToString(final_profit, 2),
        # so worst-case rounding delta vs raw double sum is <= 0.005 * non_eot_n (+ float eps).
        tol = (0.005 * non_eot_n + 1e-6) if non_eot_n > 0 else 1e-6
        diff = abs(float(m_pnl) - rx_labels_stats.rx_realized_pnl_sum)
        if diff > tol:
            res.fail(
                "REALIZED_PNL_MISMATCH",
                f"Manifest total_realized_pnl={float(m_pnl):.6f} != actual RX_Labels non-EOT sum="
                f"{rx_labels_stats.rx_realized_pnl_sum:.6f} (diff={diff:.6f} > tol={tol:.6f}, non_eot_rows={non_eot_n})",
            )

    if rx_labels_stats is None:
        return {}
    return {
        "rx_tp_count": rx_labels_stats.rx_tp_count,
        "rx_stop_count": rx_labels_stats.rx_stop_count,
        "rx_eot_count": rx_labels_stats.rx_eot_count,
        "rx_other_closed_count": rx_labels_stats.rx_other_closed_count,
        "rx_censored_count": rx_labels_stats.rx_censored_count,
        "rx_realized_pnl_sum": round(rx_labels_stats.rx_realized_pnl_sum, 6),
    }


def verify_sqlite_joins(
    conn: sqlite3.Connection,
    has_pos_open: bool,
    has_step_place: bool,
    has_s1_comp: bool,
    trade_summary: Optional[Dict[str, Any]],
    rx_labels_stats: Optional[StreamedCSVStats],
    res: VerificationResult,
    is_phase_2_3: bool = False,
    has_div_cands: bool = False,
    has_gann: bool = False,
    has_market_edge: bool = False,
    is_phase_2_3_2: bool = False,
    is_phase_2_3_3: bool = False,
    has_trading_div_signals: bool = False,
) -> Dict[str, Any]:
    cur = conn.cursor()

    rx_f_cnt = cur.execute("SELECT COUNT(*) FROM rx_features").fetchone()[0]
    rx_l_cnt = cur.execute("SELECT COUNT(*) FROM rx_labels").fetchone()[0]
    rx_e_setups = cur.execute("SELECT COUNT(*) FROM rx_event_setups").fetchone()[0]
    po_cnt = cur.execute("SELECT COUNT(*) FROM pos_open").fetchone()[0]
    sp_cnt = cur.execute("SELECT COUNT(*) FROM step_place").fetchone()[0]
    s1_cnt = cur.execute("SELECT COUNT(*) FROM s1_comp").fetchone()[0]

    # 1. RX_Features <-> RX_Labels exact 1:1 SetupID join
    f_only = cur.execute(
        "SELECT COUNT(*) FROM rx_features f LEFT JOIN rx_labels l ON f.setup_id = l.setup_id WHERE l.setup_id IS NULL"
    ).fetchone()[0]
    l_only = cur.execute(
        "SELECT COUNT(*) FROM rx_labels l LEFT JOIN rx_features f ON l.setup_id = f.setup_id WHERE f.setup_id IS NULL"
    ).fetchone()[0]
    if f_only > 0 or l_only > 0 or rx_f_cnt != rx_l_cnt:
        res.fail(
            "RX_FEATURES_LABELS_MISMATCH",
            f"RX_Features ({rx_f_cnt}) vs RX_Labels ({rx_l_cnt}): features_only={f_only}, labels_only={l_only}",
        )

    # 2. RX_SetupLifecycleEvents orphan check
    ev_orphans = cur.execute(
        "SELECT COUNT(*) FROM rx_event_setups e LEFT JOIN rx_features f ON e.setup_id = f.setup_id WHERE f.setup_id IS NULL"
    ).fetchone()[0]
    if ev_orphans > 0:
        res.fail("ORPHAN_SETUP_ID_RX_EVENTS", f"{ev_orphans} orphan SetupIDs in RX_SetupLifecycleEvents")

    # 3. PositionOpenDataset orphan check & step distribution
    step_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    if has_pos_open:
        po_orphans = cur.execute(
            "SELECT COUNT(*) FROM pos_open p LEFT JOIN rx_features f ON p.setup_id = f.setup_id WHERE f.setup_id IS NULL"
        ).fetchone()[0]
        if po_orphans > 0:
            sample = cur.execute(
                "SELECT p.setup_id FROM pos_open p LEFT JOIN rx_features f ON p.setup_id = f.setup_id WHERE f.setup_id IS NULL LIMIT 5"
            ).fetchall()
            res.fail(
                "ORPHAN_SETUP_ID_POSITION_OPEN",
                f"{po_orphans} orphan SetupIDs in PositionOpenDataset (sample: {[r[0] for r in sample]})",
            )
        for st, cnt in cur.execute("SELECT step_no, COUNT(*) FROM pos_open GROUP BY step_no").fetchall():
            if st in step_counts:
                step_counts[st] = cnt
        if step_counts[1] != rx_f_cnt:
            res.fail(
                "STEP1_SETUP_COUNT_MISMATCH",
                f"PositionOpenDataset step1 count ({step_counts[1]}) != RX_Features SetupID count ({rx_f_cnt})",
            )

    # 4. StepPlacementResearch orphan check & 1:1 PositionOpenDataset join
    if has_step_place:
        sp_orphans = cur.execute(
            "SELECT COUNT(*) FROM step_place s LEFT JOIN rx_features f ON s.setup_id = f.setup_id WHERE f.setup_id IS NULL"
        ).fetchone()[0]
        if sp_orphans > 0:
            res.fail("ORPHAN_SETUP_ID_STEP_PLACEMENT", f"{sp_orphans} orphan SetupIDs in StepPlacementResearch")
        if has_pos_open:
            po_not_sp = cur.execute(
                "SELECT COUNT(*) FROM pos_open p LEFT JOIN step_place s "
                "ON p.record_id = s.record_id AND p.setup_id = s.setup_id AND p.step_no = s.step_no "
                "WHERE s.record_id IS NULL"
            ).fetchone()[0]
            sp_not_po = cur.execute(
                "SELECT COUNT(*) FROM step_place s LEFT JOIN pos_open p "
                "ON s.record_id = p.record_id AND s.setup_id = p.setup_id AND s.step_no = p.step_no "
                "WHERE p.record_id IS NULL"
            ).fetchone()[0]
            if po_not_sp > 0 or sp_not_po > 0 or po_cnt != sp_cnt:
                res.fail(
                    "POSITION_STEP_PLACEMENT_MISMATCH",
                    f"PositionOpenDataset ({po_cnt}) vs StepPlacementResearch ({sp_cnt}): po_only={po_not_sp}, sp_only={sp_not_po}",
                )

    # 5. Step1_OutcomeComparison orphan check
    if has_s1_comp:
        s1_orphans = cur.execute(
            "SELECT COUNT(*) FROM s1_comp c LEFT JOIN rx_features f ON c.setup_id = f.setup_id WHERE f.setup_id IS NULL"
        ).fetchone()[0]
        if s1_orphans > 0:
            res.fail("ORPHAN_SETUP_ID_STEP1_COMP", f"{s1_orphans} orphan SetupIDs in Step1_OutcomeComparison")

    # 6. Cross-check against Manifest trade_summary (setups, positions, steps, outcomes & realized PnL)
    outcome_summary: Dict[str, Any] = {}
    if trade_summary is not None:
        m_setups = trade_summary.get("total_setups")
        m_positions = trade_summary.get("total_positions")
        m_steps = trade_summary.get("step_trade_counts") or {}
        if not _is_strict_int(m_setups) or m_setups != rx_f_cnt:
            res.fail(
                "MANIFEST_TOTAL_SETUPS_MISMATCH",
                f"Manifest trade_summary.total_setups={m_setups!r} != actual RX_Features rows={rx_f_cnt}",
            )
        if has_pos_open and (not _is_strict_int(m_positions) or m_positions != po_cnt):
            res.fail(
                "MANIFEST_TOTAL_POSITIONS_MISMATCH",
                f"Manifest trade_summary.total_positions={m_positions!r} != actual PositionOpenDataset rows={po_cnt}",
            )
        elif not has_pos_open and m_positions not in (0, None):
            res.fail(
                "MANIFEST_POSITIONS_WITHOUT_DATASET",
                f"Manifest reports total_positions={m_positions} but PositionOpenDataset is absent",
            )
        sum_m_steps = 0
        for st_idx in range(1, 6):
            key = f"step{st_idx}"
            mv = m_steps.get(key)
            if not _is_strict_int(mv) or mv < 0:
                res.fail("INVALID_MANIFEST_STEP_COUNT", f"trade_summary.step_trade_counts.{key}={mv!r}")
                continue
            sum_m_steps += mv
            if mv != step_counts[st_idx]:
                res.fail(
                    "STEP_COUNT_MISMATCH",
                    f"Manifest {key}={mv} != actual PositionOpenDataset {key}={step_counts[st_idx]}",
                )
        if _is_strict_int(m_positions) and sum_m_steps != m_positions:
            res.fail(
                "STEP_SUM_MISMATCH",
                f"Sum of manifest step1..step5 ({sum_m_steps}) != total_positions ({m_positions})",
            )

        outcome_summary = verify_trade_summary_outcomes(
            trade_summary=trade_summary,
            rx_labels_stats=rx_labels_stats,
            actual_setups=rx_f_cnt,
            res=res,
        )

    # 7. Phase 2.3 Cross-Dataset ID Linkage Verification (CandidateID / SignalID / SetupID / PositionID)
    me_join_summary: Dict[str, Any] = {}
    if is_phase_2_3:
        div_cnt = cur.execute("SELECT COUNT(*) FROM div_candidates").fetchone()[0] if has_div_cands else 0
        me_cnt = cur.execute("SELECT COUNT(*) FROM me_candidates").fetchone()[0] if has_market_edge else 0
        me_exec_cnt = cur.execute("SELECT COUNT(*) FROM me_candidates WHERE was_executed = 1").fetchone()[0] if has_market_edge else 0
        gann_cnt = cur.execute("SELECT COUNT(*) FROM gann_signals").fetchone()[0] if has_gann else 0

        if has_div_cands and has_market_edge:
            if div_cnt > 0 and me_cnt == 0:
                res.fail("MARKET_EDGE_ZERO_ROWS", f"DivergenceCandidates has {div_cnt} rows but MarketEdge has 0 rows")
            div_not_in_me = cur.execute(
                "SELECT COUNT(*) FROM div_candidates d LEFT JOIN me_candidates m ON d.candidate_id = m.candidate_id AND m.candidate_id != '' WHERE m.candidate_id IS NULL"
            ).fetchone()[0]
            if is_phase_2_3_3:
                # Phase 2.3.3: all research DS-04 rows (candidate_id != '') must match DS-02 1:1;
                # TRADING_PATTERN_INDEPENDENT rows intentionally have candidate_id == '' and join DS-10 by TradingPatternID!
                me_not_in_div = cur.execute(
                    "SELECT COUNT(*) FROM me_candidates m LEFT JOIN div_candidates d ON m.candidate_id = d.candidate_id WHERE m.candidate_id != '' AND d.candidate_id IS NULL"
                ).fetchone()[0]
            else:
                me_not_in_div = cur.execute(
                    "SELECT COUNT(*) FROM me_candidates m LEFT JOIN div_candidates d ON m.candidate_id = d.candidate_id WHERE d.candidate_id IS NULL"
                ).fetchone()[0]
            if div_not_in_me > 0 or me_not_in_div > 0:
                res.fail(
                    "CANDIDATE_ID_LINKAGE_MISMATCH",
                    f"DS-02 <-> DS-04 CandidateID mismatch: {div_not_in_me} in DS-02 missing from DS-04, {me_not_in_div} in DS-04 missing from DS-02",
                )

        if has_market_edge and has_gann and gann_cnt > 0:
            if is_phase_2_3_3:
                gann_missing_cid = cur.execute(
                    "SELECT COUNT(*) FROM gann_signals g LEFT JOIN me_candidates m ON g.candidate_id = m.candidate_id AND m.candidate_id != '' WHERE g.candidate_id != '' AND m.candidate_id IS NULL"
                ).fetchone()[0]
                if gann_missing_cid > 0:
                    res.fail(
                        "GANN_CANDIDATE_ID_ORPHAN",
                        f"{gann_missing_cid} DS-03 GannSignal rows reference a non-empty CandidateID absent from DS-04 MarketEdge",
                    )
                if has_trading_div_signals:
                    gann_missing_tpat = cur.execute(
                        "SELECT COUNT(*) FROM gann_signals g LEFT JOIN trading_div_signals t ON g.trading_pattern_id = t.trading_pattern_id WHERE g.trading_pattern_id = '' OR t.trading_pattern_id IS NULL OR g.candidate_id != t.candidate_id OR g.nearest_candidate_id != t.nearest_candidate_id OR g.match_type != t.match_type"
                    ).fetchone()[0]
                    if gann_missing_tpat > 0:
                        res.fail(
                            "GANN_TRADING_PATTERN_MISMATCH",
                            f"{gann_missing_tpat} DS-03 GannSignal rows failed TradingPatternID/CandidateID/MatchType join against DS-10",
                        )
            else:
                gann_missing = cur.execute(
                    "SELECT COUNT(*) FROM gann_signals g LEFT JOIN me_candidates m ON g.candidate_id = m.candidate_id WHERE m.candidate_id IS NULL"
                ).fetchone()[0]
                if gann_missing > 0:
                    res.fail(
                        "GANN_CANDIDATE_ID_ORPHAN",
                        f"{gann_missing} DS-03 GannSignal rows reference a CandidateID absent from DS-04 MarketEdge",
                    )

        if has_market_edge and rx_f_cnt > 0:
            me_exec_missing_rx = cur.execute(
                "SELECT COUNT(*) FROM me_candidates m LEFT JOIN rx_features f ON m.setup_id = f.setup_id WHERE m.was_executed = 1 AND f.setup_id IS NULL"
            ).fetchone()[0]
            if me_exec_missing_rx > 0:
                res.fail(
                    "MARKET_EDGE_EXECUTED_SETUP_ORPHAN",
                    f"{me_exec_missing_rx} executed DS-04 rows reference a SetupID absent from RX_Features",
                )
            rx_missing_me = cur.execute(
                "SELECT COUNT(*) FROM rx_features f LEFT JOIN me_candidates m ON f.candidate_id = m.candidate_id AND m.candidate_id != '' WHERE f.candidate_id != '' AND (m.candidate_id IS NULL OR m.setup_id != f.setup_id)"
            ).fetchone()[0]
            if rx_missing_me > 0:
                res.fail(
                    "RX_CANDIDATE_ID_JOIN_MISMATCH",
                    f"{rx_missing_me} RX_Features setups failed CandidateID/SetupID join to DS-04 MarketEdge",
                )
            rx_pos_mismatch = cur.execute(
                "SELECT COUNT(*) FROM rx_features f JOIN me_candidates m ON f.setup_id = m.setup_id WHERE m.was_executed = 1 AND m.position_id != '' AND f.position_id != '' AND m.position_id != f.position_id"
            ).fetchone()[0]
            if rx_pos_mismatch > 0:
                res.fail(
                    "MARKET_EDGE_POSITION_ID_MISMATCH",
                    f"{rx_pos_mismatch} executed DS-04 rows have PositionID != RX_Features Step1 PositionID",
                )
            if has_pos_open:
                po_cand_mismatch = cur.execute(
                    "SELECT COUNT(*) FROM pos_open p JOIN rx_features f ON p.setup_id = f.setup_id WHERE p.candidate_id != f.candidate_id OR p.signal_id != f.signal_id"
                    + (" OR p.trading_pattern_id != f.trading_pattern_id OR p.nearest_candidate_id != f.nearest_candidate_id OR p.match_type != f.match_type" if is_phase_2_3_3 else "")
                ).fetchone()[0]
                if po_cand_mismatch > 0:
                    res.fail(
                        "POS_OPEN_ID_PROPAGATION_MISMATCH",
                        f"{po_cand_mismatch} PositionOpenDataset rows have ID/MatchType propagation mismatch vs RX_Features",
                    )
            if has_step_place:
                sp_cand_mismatch = cur.execute(
                    "SELECT COUNT(*) FROM step_place s JOIN rx_features f ON s.setup_id = f.setup_id WHERE s.candidate_id != f.candidate_id OR s.signal_id != f.signal_id"
                    + (" OR s.trading_pattern_id != f.trading_pattern_id OR s.nearest_candidate_id != f.nearest_candidate_id OR s.match_type != f.match_type" if is_phase_2_3_3 else "")
                ).fetchone()[0]
                if sp_cand_mismatch > 0:
                    res.fail(
                        "STEP_PLACE_ID_PROPAGATION_MISMATCH",
                        f"{sp_cand_mismatch} StepPlacementResearch rows have ID/MatchType propagation mismatch vs RX_Features",
                    )
            if is_phase_2_3_2:
                false_ema200_touch = cur.execute(
                    "SELECT COUNT(*) FROM rx_features f JOIN rx_labels l ON f.setup_id = l.setup_id WHERE f.counter_ema200 = 0 AND l.hit_ema200_at_entry = 1"
                ).fetchone()[0]
                if false_ema200_touch > 0:
                    res.fail(
                        "EMA200_FALSE_FIRST_TOUCH_AT_ENTRY",
                        f"{false_ema200_touch} setups with CounterEMA200=0 (price already on favorable side of EMA200 at entry) falsely reported HitEMA200AtEntry=1",
                    )

        # Phase 2.3.3: INDEPENDENT Pivot-Timestamp & Pivot-Scale Verification + Exact Trading Pattern Integrity
        if is_phase_2_3_3:
            tds_cnt = cur.execute("SELECT COUNT(*) FROM trading_div_signals").fetchone()[0] if has_trading_div_signals else 0
            tds_exec_cnt = cur.execute("SELECT COUNT(*) FROM trading_div_signals WHERE was_executed = 1").fetchone()[0] if has_trading_div_signals else 0
            tds_exact_cnt = cur.execute("SELECT COUNT(*) FROM trading_div_signals WHERE match_type = 'EXACT'").fetchone()[0] if has_trading_div_signals else 0
            me_indep_cnt = cur.execute("SELECT COUNT(*) FROM me_candidates WHERE record_source = 'TRADING_PATTERN_INDEPENDENT'").fetchone()[0] if has_market_edge else 0

            # 1) Never trust TradingPatternExactMatch — independently verify EVERY CandidateID link against DS-02 pivot timestamps & scale!
            if has_trading_div_signals and has_div_cands:
                # 1a) Every DS-10 row with CandidateID != '' OR exact_match == 1 MUST match DS-02 on ALL 6 fields: (P1Time, P2Time, P3Time, ConfirmationTime, Side, PivotScale)
                bad_exact_tds = cur.execute(
                    """
                    SELECT COUNT(*) FROM trading_div_signals t
                    LEFT JOIN div_candidates d ON t.candidate_id = d.candidate_id
                    WHERE (t.candidate_id != '' OR t.exact_match = 1)
                      AND (
                          d.candidate_id IS NULL
                          OR t.p1_time != d.p1_time
                          OR t.p2_time != d.p2_time
                          OR t.p3_time != d.p3_time
                          OR t.conf_time != d.conf_time
                          OR t.side != d.side
                          OR t.pivot_scale != d.pivot_scale
                      )
                    """
                ).fetchone()[0]
                if bad_exact_tds > 0:
                    res.fail(
                        "EXACT_MATCH_PIVOT_OR_SCALE_MISMATCH",
                        f"{bad_exact_tds} DS-10 TradingDivergenceSignals rows claimed CandidateID/ExactMatch without matching DS-02 (P1Time, P2Time, P3Time, ConfirmationTime, Side, PivotScale)",
                    )
                # 1b) Every DS-10 non-exact row MUST NOT have an identical exact candidate hiding in DS-02!
                missed_exact_tds = cur.execute(
                    """
                    SELECT COUNT(*) FROM trading_div_signals t
                    JOIN div_candidates d
                      ON t.conf_time = d.conf_time AND t.side = d.side AND t.pivot_scale = d.pivot_scale
                     AND t.p1_time = d.p1_time AND t.p2_time = d.p2_time AND t.p3_time = d.p3_time
                    WHERE t.match_type != 'EXACT'
                    """
                ).fetchone()[0]
                if missed_exact_tds > 0:
                    res.fail(
                        "MISSED_EXACT_MATCH_IN_DS02",
                        f"{missed_exact_tds} DS-10 non-exact rows actually have an exact (P1/P2/P3/Conf/Side/Scale) match in DS-02",
                    )
                # 1c) Non-empty NearestCandidateID must exist in DS-02 and NOT be a full exact match
                bad_nearest = cur.execute(
                    """
                    SELECT COUNT(*) FROM trading_div_signals t
                    LEFT JOIN div_candidates d ON t.nearest_candidate_id = d.candidate_id
                    WHERE t.nearest_candidate_id != '' AND d.candidate_id IS NULL
                    """
                ).fetchone()[0]
                if bad_nearest > 0:
                    res.fail(
                        "NEAREST_CANDIDATE_ID_ORPHAN",
                        f"{bad_nearest} DS-10 rows reference a NearestCandidateID absent from DS-02",
                    )

            # 2) Independent verification of DS-04 rows (research exact AND independent trading pattern) against DS-10 & DS-02
            if has_market_edge and has_trading_div_signals:
                # 2a) Every DS-10 row MUST have exactly 1 matching row in DS-04 by TradingPatternID with identical geometry & linkage
                tds_missing_me = cur.execute(
                    """
                    SELECT COUNT(*) FROM trading_div_signals t
                    LEFT JOIN me_candidates m ON t.trading_pattern_id = m.trading_pattern_id
                    WHERE m.trading_pattern_id IS NULL
                       OR t.candidate_id != m.candidate_id
                       OR t.nearest_candidate_id != m.nearest_candidate_id
                       OR t.match_type != m.match_type
                       OR t.was_executed != m.was_executed
                       OR t.setup_id != m.setup_id
                       OR t.p1_time != m.p1_time
                       OR t.p2_time != m.p2_time
                       OR t.p3_time != m.p3_time
                       OR t.conf_time != m.conf_time
                       OR t.side != m.side
                       OR t.pivot_scale != m.pivot_scale
                    """
                ).fetchone()[0]
                if tds_missing_me > 0:
                    res.fail(
                        "DS10_MARKET_EDGE_LINKAGE_MISMATCH",
                        f"{tds_missing_me} DS-10 TradingDivergenceSignals rows missing or mismatched in DS-04 MarketEdge",
                    )
                me_extra_tpat = cur.execute(
                    """
                    SELECT COUNT(*) FROM me_candidates m
                    LEFT JOIN trading_div_signals t ON m.trading_pattern_id = t.trading_pattern_id
                    WHERE m.trading_pattern_id != '' AND t.trading_pattern_id IS NULL
                    """
                ).fetchone()[0]
                if me_extra_tpat > 0:
                    res.fail(
                        "MARKET_EDGE_ORPHAN_TRADING_PATTERN_ID",
                        f"{me_extra_tpat} DS-04 MarketEdge rows carry a TradingPatternID absent from DS-10",
                    )
                # Duplicate non-empty TradingPatternID or CandidateID inside DS-04 forbidden
                dup_me_cid = cur.execute(
                    "SELECT COUNT(*) FROM (SELECT candidate_id FROM me_candidates WHERE candidate_id != '' GROUP BY candidate_id HAVING COUNT(*) > 1)"
                ).fetchone()[0]
                dup_me_tpat = cur.execute(
                    "SELECT COUNT(*) FROM (SELECT trading_pattern_id FROM me_candidates WHERE trading_pattern_id != '' GROUP BY trading_pattern_id HAVING COUNT(*) > 1)"
                ).fetchone()[0]
                if dup_me_cid > 0 or dup_me_tpat > 0:
                    res.fail(
                        "MARKET_EDGE_DUPLICATE_ID",
                        f"DS-04 MarketEdge duplicate non-empty IDs: duplicate_candidate_ids={dup_me_cid}, duplicate_trading_pattern_ids={dup_me_tpat}",
                    )
                # Also independently verify DS-04 exact rows against DS-02!
                if has_div_cands:
                    bad_me_exact = cur.execute(
                        """
                        SELECT COUNT(*) FROM me_candidates m
                        JOIN div_candidates d ON m.candidate_id = d.candidate_id
                        WHERE m.candidate_id != ''
                          AND (
                              m.p1_time != d.p1_time OR m.p2_time != d.p2_time OR m.p3_time != d.p3_time
                              OR m.conf_time != d.conf_time OR m.side != d.side OR m.pivot_scale != d.pivot_scale
                          )
                        """
                    ).fetchone()[0]
                    if bad_me_exact > 0:
                        res.fail(
                            "MARKET_EDGE_DS02_GEOMETRY_MISMATCH",
                            f"{bad_me_exact} DS-04 rows with CandidateID disagree with DS-02 on (P1Time/P2Time/P3Time/ConfirmationTime/Side/PivotScale)",
                        )

            # 3) RX_Features <-> DS-10 independent pivot/scale/direction & TradingPatternID verification
            if has_trading_div_signals and rx_f_cnt > 0:
                if tds_exec_cnt != rx_f_cnt:
                    res.fail(
                        "DS10_EXECUTED_VS_RX_COUNT_MISMATCH",
                        f"DS-10 executed signals ({tds_exec_cnt}) != RX_Features setups ({rx_f_cnt})",
                    )
                rx_tds_mismatch = cur.execute(
                    """
                    SELECT COUNT(*) FROM rx_features f
                    LEFT JOIN trading_div_signals t ON f.setup_id = t.setup_id AND t.was_executed = 1
                    WHERE t.trading_pattern_id IS NULL
                       OR f.trading_pattern_id != t.trading_pattern_id
                       OR f.candidate_id != t.candidate_id
                       OR f.signal_id != t.signal_id
                       OR f.nearest_candidate_id != t.nearest_candidate_id
                       OR f.match_type != t.match_type
                       OR f.p1_time != t.p1_time
                       OR f.p2_time != t.p2_time
                       OR f.p3_time != t.p3_time
                       OR f.direction != t.side
                       OR (f.signal_source != '' AND f.signal_source != ('DIVERGENCE_TXT_' || t.pivot_scale))
                    """
                ).fetchone()[0]
                if rx_tds_mismatch > 0:
                    res.fail(
                        "RX_FEATURES_DS10_GEOMETRY_OR_ID_MISMATCH",
                        f"{rx_tds_mismatch} RX_Features setups disagree with DS-10 TradingDivergenceSignals on TradingPatternID/CandidateID/P1..P3/Side/Scale",
                    )

            # 4) RX_Labels & RX_Events TradingPatternID propagation + Directional Touch Price Consistency
            if rx_f_cnt > 0:
                lbl_id_mismatch = cur.execute(
                    """
                    SELECT COUNT(*) FROM rx_features f JOIN rx_labels l ON f.setup_id = l.setup_id
                    WHERE f.trading_pattern_id != l.trading_pattern_id
                       OR f.candidate_id != l.candidate_id
                       OR f.nearest_candidate_id != l.nearest_candidate_id
                       OR f.match_type != l.match_type
                    """
                ).fetchone()[0]
                if lbl_id_mismatch > 0:
                    res.fail(
                        "RX_LABELS_ID_PROPAGATION_MISMATCH",
                        f"{lbl_id_mismatch} RX_Labels rows disagree with RX_Features on TradingPatternID/CandidateID/MatchType",
                    )
                evt_tpat_mismatch = cur.execute(
                    """
                    SELECT COUNT(*) FROM rx_event_tpats e JOIN rx_features f ON e.setup_id = f.setup_id
                    WHERE e.trading_pattern_id != f.trading_pattern_id
                    """
                ).fetchone()[0]
                if evt_tpat_mismatch > 0:
                    res.fail(
                        "RX_EVENTS_TRADING_PATTERN_MISMATCH",
                        f"{evt_tpat_mismatch} RX_SetupLifecycleEvents rows disagree with RX_Features TradingPatternID",
                    )
                # Directional touch-price sanity against RX_Features TP1..TP5 (BUY uses Bid >= TP, SELL uses Ask <= TP)
                for k in range(1, 6):
                    bad_dir = cur.execute(
                        f"""
                        SELECT COUNT(*) FROM rx_features f JOIN rx_labels l ON f.setup_id = l.setup_id
                        WHERE f.tp{k} > 0.0 AND (
                            (l.tp{k}_cross_px > 0.0 AND (
                                (f.direction = 'BUY' AND l.tp{k}_cross_px < f.tp{k} - 1e-4)
                                OR (f.direction = 'SELL' AND l.tp{k}_cross_px > f.tp{k} + 1e-4)
                            ))
                            OR (l.tp{k}_post_px > 0.0 AND (
                                (f.direction = 'BUY' AND l.tp{k}_post_px < f.tp{k} - 1e-4)
                                OR (f.direction = 'SELL' AND l.tp{k}_post_px > f.tp{k} + 1e-4)
                            ))
                        )
                        """
                    ).fetchone()[0]
                    if bad_dir > 0:
                        res.fail(
                            "FIRST_TOUCH_DIRECTIONAL_PRICE_VIOLATION",
                            f"{bad_dir} setups reported TP{k} FirstCrossPrice/PostActTouchPrice on the wrong side of TP{k} for Direction (BUY>=TP, SELL<=TP)",
                        )

            me_join_summary["trading_div_signals"] = tds_cnt
            me_join_summary["trading_div_executed"] = tds_exec_cnt
            me_join_summary["trading_div_exact_matches"] = tds_exact_cnt
            me_join_summary["market_edge_independent_trading_rows"] = me_indep_cnt

        me_join_summary.update({
            "div_candidates": div_cnt,
            "market_edge_candidates": me_cnt,
            "market_edge_executed": me_exec_cnt,
            "gann_signal_rows": gann_cnt,
        })

    out = {
        "rx_features_setups": rx_f_cnt,
        "rx_labels_setups": rx_l_cnt,
        "rx_event_distinct_setups": rx_e_setups,
        "position_open_rows": po_cnt,
        "step_placement_rows": sp_cnt,
        "step1_outcome_comp_rows": s1_cnt,
        "step_counts": {f"step{k}": v for k, v in step_counts.items()},
    }
    if outcome_summary:
        out["outcomes"] = outcome_summary
    if me_join_summary:
        out["phase_2_3_id_linkage"] = me_join_summary
    return out


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_png_pass(
    raw: memoryview,
    offset: int,
    pass_w: int,
    pass_h: int,
    bpp_bits: int,
) -> Tuple[bool, int, str]:
    stride = (pass_w * bpp_bits + 7) // 8
    filter_bpp = max(1, bpp_bits // 8)
    expected_bytes = pass_h * (1 + stride)
    if offset + expected_bytes > len(raw):
        return False, offset, f"truncated scanline data (need {expected_bytes} B, have {len(raw) - offset} B)"
    prev_row = bytearray(stride)
    pos = offset
    for y in range(pass_h):
        ftype = raw[pos]
        pos += 1
        if ftype > 4:
            return False, pos, f"invalid PNG scanline filter type {ftype} at row {y}"
        row_in = raw[pos : pos + stride]
        pos += stride
        cur_row = bytearray(stride)
        if ftype == 0:
            cur_row[:] = row_in
        elif ftype == 1:
            for i in range(stride):
                a = cur_row[i - filter_bpp] if i >= filter_bpp else 0
                cur_row[i] = (row_in[i] + a) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur_row[i] = (row_in[i] + prev_row[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = cur_row[i - filter_bpp] if i >= filter_bpp else 0
                b = prev_row[i]
                cur_row[i] = (row_in[i] + ((a + b) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = cur_row[i - filter_bpp] if i >= filter_bpp else 0
                b = prev_row[i]
                c = prev_row[i - filter_bpp] if i >= filter_bpp else 0
                cur_row[i] = (row_in[i] + _paeth_predictor(a, b, c)) & 0xFF
        prev_row = cur_row
    return True, pos, ""


def decode_and_validate_png(path: Path) -> Tuple[bool, str]:
    """Full RFC-2083 PNG decoder & integrity verifier (pure Python stdlib: zlib + struct).

    Verifies:
      1. Exact 8-byte PNG signature
      2. Complete chunk structure & CRC-32 checksum of EVERY chunk
      3. Mandatory IHDR first chunk, valid non-zero dimensions, valid bit-depth/color-type,
         compression=0, filter=0, interlace in {0, 1}
      4. Mandatory PLTE for indexed-color images (color_type=3)
      5. Mandatory non-empty contiguous IDAT stream (rejects header+IEND-without-IDAT files)
      6. Exact IEND terminator at EOF with zero trailing bytes
      7. Full zlib.decompress(IDAT) + exact uncompressed scanline byte length + filter-byte
         validation (0..4) + complete scanline unfiltering reconstruction (None/Sub/Up/Avg/Paeth)
    """
    try:
        data = path.read_bytes()
    except OSError as exc:
        return False, f"read error: {exc}"

    if len(data) < 67:
        return False, f"file too small ({len(data)} bytes)"
    if data[:8] != PNG_MAGIC:
        return False, "invalid PNG magic signature"

    pos = 8
    chunk_index = 0
    ihdr: Optional[Tuple[int, int, int, int, int, int, int]] = None
    has_plte = False
    idat_chunks: List[bytes] = []
    idat_started = False
    idat_ended = False
    saw_iend = False

    while pos < len(data):
        if pos + 12 > len(data):
            return False, f"truncated chunk header at byte offset {pos}"
        chunk_len, = struct.unpack(">I", data[pos : pos + 4])
        if chunk_len > 0x7FFFFFFF:
            return False, f"invalid chunk length {chunk_len} at offset {pos}"
        ctype = data[pos + 4 : pos + 8]
        cdata_start = pos + 8
        cdata_end = cdata_start + chunk_len
        if cdata_end + 4 > len(data):
            return False, f"truncated chunk payload for {ctype!r} at offset {pos}"
        cdata = data[cdata_start:cdata_end]
        stored_crc, = struct.unpack(">I", data[cdata_end : cdata_end + 4])
        calc_crc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if stored_crc != calc_crc:
            return False, f"CRC-32 mismatch in chunk {ctype!r} (stored=0x{stored_crc:08x}, calc=0x{calc_crc:08x})"

        if chunk_index == 0:
            if ctype != b"IHDR":
                return False, f"first chunk is {ctype!r}, expected b'IHDR'"
            if chunk_len != 13:
                return False, f"IHDR chunk length={chunk_len}, expected 13"
            w, h, bit_depth, color_type, comp_m, filt_m, interlace_m = struct.unpack(">IIBBBBB", cdata)
            if w <= 0 or h <= 0 or w > 32768 or h > 32768:
                return False, f"invalid PNG dimensions {w}x{h}"
            if color_type not in PNG_VALID_BIT_DEPTHS or bit_depth not in PNG_VALID_BIT_DEPTHS[color_type]:
                return False, f"invalid color_type={color_type}/bit_depth={bit_depth}"
            if comp_m != 0 or filt_m != 0 or interlace_m not in (0, 1):
                return False, f"invalid IHDR methods comp={comp_m} filt={filt_m} interlace={interlace_m}"
            ihdr = (w, h, bit_depth, color_type, comp_m, filt_m, interlace_m)
        else:
            if ctype == b"IHDR":
                return False, "duplicate IHDR chunk"
            elif ctype == b"PLTE":
                if chunk_len == 0 or chunk_len % 3 != 0 or chunk_len > 768:
                    return False, f"invalid PLTE chunk length {chunk_len}"
                has_plte = True
            elif ctype == b"IDAT":
                if idat_ended:
                    return False, "non-contiguous IDAT chunks"
                idat_started = True
                idat_chunks.append(cdata)
            elif ctype == b"IEND":
                if chunk_len != 0:
                    return False, f"IEND chunk must be 0 bytes, got {chunk_len}"
                saw_iend = True
                pos = cdata_end + 4
                if pos != len(data):
                    return False, f"{len(data) - pos} trailing bytes after IEND"
                break
            else:
                if idat_started:
                    idat_ended = True

        pos = cdata_end + 4
        chunk_index += 1

    if ihdr is None:
        return False, "missing IHDR chunk"
    if not saw_iend:
        return False, "missing IEND chunk"
    if not idat_chunks:
        return False, "missing IDAT image data chunk"

    idat_stream = b"".join(idat_chunks)
    if len(idat_stream) == 0:
        return False, "empty IDAT image data stream"

    w, h, bit_depth, color_type, _cm, _fm, interlace_m = ihdr
    if color_type == 3 and not has_plte:
        return False, "indexed-color PNG missing required PLTE chunk"

    try:
        decompressed = zlib.decompress(idat_stream)
    except zlib.error as exc:
        return False, f"IDAT zlib decompression failed: {exc}"

    bpp_bits = PNG_SAMPLES_PER_PIXEL[color_type] * bit_depth
    raw_view = memoryview(decompressed)
    offset = 0
    if interlace_m == 0:
        ok, offset, err = _unfilter_png_pass(raw_view, 0, w, h, bpp_bits)
        if not ok:
            return False, err
    else:
        for x0, y0, dx, dy in PNG_ADAM7_PASSES:
            pw = (w - x0 + dx - 1) // dx if w > x0 else 0
            ph = (h - y0 + dy - 1) // dy if h > y0 else 0
            if pw <= 0 or ph <= 0:
                continue
            ok, offset, err = _unfilter_png_pass(raw_view, offset, pw, ph, bpp_bits)
            if not ok:
                return False, f"Adam7 pass error: {err}"

    if offset != len(decompressed):
        return False, f"decompressed IDAT length={len(decompressed)} != expected {offset} bytes for {w}x{h}"

    return True, f"{w}x{h} color_type={color_type} bit_depth={bit_depth}"


def _verify_png_file(path: Path) -> bool:
    ok, _ = decode_and_validate_png(path)
    return ok


def verify_screenshots_folder(
    run_dir: Path,
    inputs: Dict[str, Any],
    manifest: Dict[str, Any],
    res: VerificationResult,
) -> None:
    ss_meta = manifest.get("screenshots")
    if isinstance(ss_meta, dict):
        if ss_meta.get("png_write_errors", 0) != 0:
            res.fail("NONZERO_PNG_ERRORS", f"screenshots.png_write_errors={ss_meta.get('png_write_errors')}")

    stop_raw = str(inputs.get("inp_stop_screenshot_folder", "StopScreenshots") or "")
    win_raw = str(inputs.get("inp_win_screenshot_folder", "WinScreenshots") or "")
    stop_dir_name = _sanitize_file_token(stop_raw)
    win_dir_name = _sanitize_file_token(win_raw)

    allowed_dirs: Set[str] = set()
    if stop_dir_name:
        allowed_dirs.add(stop_dir_name)
    else:
        allowed_dirs.update({"LONG", "SHORT"})
    if win_dir_name:
        allowed_dirs.add(win_dir_name)
    else:
        allowed_dirs.update({"LONG", "SHORT"})

    stop_png_count = 0
    win_png_count = 0
    for child in sorted(run_dir.iterdir()):
        if not child.is_dir():
            continue
        if child.name not in allowed_dirs:
            res.fail("UNEXPECTED_SUBDIRECTORY", f"Unexpected subdirectory in run folder: {child.name}")
            continue
        for p in sorted(child.rglob("*")):
            if p.is_dir():
                continue
            if p.suffix.lower() != ".png":
                res.fail("INVALID_SCREENSHOT_PNG", f"Non-PNG file inside screenshot folder: {p.relative_to(run_dir)}")
                continue
            png_ok, png_detail = decode_and_validate_png(p)
            if not png_ok:
                res.fail(
                    "INVALID_SCREENSHOT_PNG",
                    f"Invalid/corrupt PNG inside screenshot folder ({p.relative_to(run_dir)}): {png_detail}",
                )
                continue
            if stop_dir_name and child.name == stop_dir_name:
                stop_png_count += 1
            elif win_dir_name and child.name == win_dir_name:
                win_png_count += 1
            else:
                if p.name.startswith("STOP_"):
                    stop_png_count += 1
                elif p.name.startswith("WIN_"):
                    win_png_count += 1

    copy_common = inputs.get("inp_stop_screenshot_copy_common", True) is True
    if copy_common and isinstance(ss_meta, dict):
        if _is_strict_int(ss_meta.get("stop_png_saved")) and ss_meta["stop_png_saved"] != stop_png_count:
            res.fail(
                "SCREENSHOT_COUNT_MISMATCH",
                f"Manifest stop_png_saved={ss_meta['stop_png_saved']} != actual STOP PNG files on disk={stop_png_count}",
            )
        if _is_strict_int(ss_meta.get("win_png_saved")) and ss_meta["win_png_saved"] != win_png_count:
            res.fail(
                "SCREENSHOT_COUNT_MISMATCH",
                f"Manifest win_png_saved={ss_meta['win_png_saved']} != actual WIN PNG files on disk={win_png_count}",
            )


def verify_phase_2_1_run(run_dir: Path) -> VerificationResult:
    with resolve_run_input(run_dir) as (resolved_dir, err):
        if err or resolved_dir is None:
            res = VerificationResult(run_dir=str(run_dir), mode="PHASE_2_1_2_STRICT")
            res.fail("MISSING_RUN_DIR", err or f"Directory does not exist: {run_dir}")
            return res
        res = _verify_phase_2_1_run_dir(resolved_dir)
        res.run_dir = str(run_dir)
        return res


def _verify_phase_2_1_run_dir(run_dir: Path) -> VerificationResult:
    res = VerificationResult(run_dir=str(run_dir), mode="PHASE_2_1_2_STRICT")
    if not run_dir.is_dir():
        res.fail("MISSING_RUN_DIR", f"Directory does not exist: {run_dir}")
        return res

    manifests = sorted(run_dir.glob("FAM_RunManifest_*.json"))
    if len(manifests) == 0:
        res.fail("MISSING_MANIFEST", f"No FAM_RunManifest_*.json found in {run_dir}")
        return res
    if len(manifests) > 1:
        res.fail("MULTIPLE_MANIFESTS", f"Expected 1 manifest, found {len(manifests)}: {[m.name for m in manifests]}")
        return res

    mf_path = manifests[0]
    try:
        manifest = json.loads(mf_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        res.fail("CORRUPTED_MANIFEST_JSON", f"Failed to parse {mf_path.name}: {exc}")
        return res

    if not isinstance(manifest, dict):
        res.fail("INVALID_MANIFEST_TYPE", "Manifest root must be a JSON object")
        return res

    # 1. Required top-level schema & status checks (storage_status + run_completion_status strictly mandatory!)
    req_top_keys = (
        "schema_version",
        "status",
        "storage_status",
        "run_completion_status",
        "run_id",
        "symbol",
        "timeframe",
        "is_tester",
        "deinit_reached",
        "write_errors_total",
        "copy_errors_total",
        "trade_summary",
        "perf_audit",
        "inputs",
        "files",
    )
    for k in req_top_keys:
        if k not in manifest:
            res.fail("MISSING_MANIFEST_KEY", f"Missing required top-level key: {k}")

    if manifest.get("schema_version") != SCHEMA_VERSION:
        res.fail(
            "INVALID_SCHEMA_VERSION",
            f"schema_version={manifest.get('schema_version')!r}, expected {SCHEMA_VERSION!r}",
        )

    contract_phase = str(manifest.get("contract_phase", ""))
    is_phase_2_2 = (contract_phase == "2.2" or contract_phase.startswith("2.2."))
    is_phase_2_3 = schema_is_phase_2_3(contract_phase)
    is_phase_2_3_1 = schema_is_phase_2_3_1(contract_phase)
    is_phase_2_3_2 = schema_is_phase_2_3_2(contract_phase)
    is_phase_2_3_3 = schema_is_phase_2_3_3(contract_phase)
    is_phase_2_2_plus = (is_phase_2_2 or is_phase_2_3)
    require_v212_entry_flags = (contract_phase == "2.1.2" or is_phase_2_2_plus)
    perf_profile = resolve_perf_audit_profile(contract_phase)
    if is_phase_2_3_3:
        res.mode = "PHASE_2_3_3_STRICT"
    elif is_phase_2_3_2:
        res.mode = "PHASE_2_3_2_STRICT"
    elif is_phase_2_3_1:
        res.mode = "PHASE_2_3_1_STRICT"
    elif is_phase_2_3:
        res.mode = "PHASE_2_3_STRICT"
    elif is_phase_2_2:
        res.mode = "PHASE_2_2_STRICT"

    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        res.fail("INVALID_RUN_ID", f"Manifest run_id must be non-empty string, got {run_id!r}")
        return res

    expected_mf_name = f"FAM_RunManifest_{run_id}.json"
    if mf_path.name != expected_mf_name:
        res.fail("MANIFEST_FILENAME_RUNID_MISMATCH", f"Filename {mf_path.name} != {expected_mf_name}")

    status_val = manifest.get("status")
    storage_status_val = manifest.get("storage_status")
    if status_val != "COMPLETE":
        res.fail("MANIFEST_STATUS_NOT_COMPLETE", f"Manifest status={status_val!r} (must be 'COMPLETE')")
    if storage_status_val != "COMPLETE":
        res.fail("STORAGE_STATUS_NOT_COMPLETE", f"Manifest storage_status={storage_status_val!r} (must be 'COMPLETE')")

    if manifest.get("init_succeeded") is False:
        res.fail("INIT_FAILED", f"Manifest init_succeeded=false ({manifest.get('init_fail_reason', '')})")
    if manifest.get("deinit_reached") is not True:
        res.fail("DEINIT_NOT_REACHED", f"Manifest deinit_reached={manifest.get('deinit_reached')!r}")

    # Strict closed-allowlist enforcement for run_completion_status
    if "run_completion_status" in manifest:
        run_comp = manifest.get("run_completion_status")
        if run_comp in KNOWN_NONPASS_RUN_COMPLETION_STATUSES:
            res.fail(
                "INVALID_RUN_COMPLETION_STATUS",
                f"run_completion_status={run_comp!r} indicates failed/aborted/empty run",
            )
        elif not isinstance(run_comp, str) or run_comp not in VALID_PASS_RUN_COMPLETION_STATUSES:
            res.fail(
                "UNKNOWN_RUN_COMPLETION_STATUS",
                f"run_completion_status={run_comp!r} is not in allowed passing values {sorted(VALID_PASS_RUN_COMPLETION_STATUSES)}",
            )
        elif run_comp == "UNKNOWN_END_OF_RANGE_ZERO_TRADES":
            ts_obj = manifest.get("trade_summary") if isinstance(manifest.get("trade_summary"), dict) else {}
            if (ts_obj.get("total_setups") or 0) != 0 or (ts_obj.get("total_positions") or 0) != 0:
                res.fail(
                    "ZERO_TRADES_STATUS_MISMATCH",
                    f"run_completion_status='UNKNOWN_END_OF_RANGE_ZERO_TRADES' contradicts non-zero trade_summary",
                )
    else:
        run_comp = None

    inc_reasons = manifest.get("incomplete_reasons")
    if isinstance(inc_reasons, list) and len(inc_reasons) > 0:
        res.fail("NONEMPTY_INCOMPLETE_REASONS", f"incomplete_reasons={inc_reasons}")

    if manifest.get("write_errors_total", 0) != 0:
        res.fail("NONZERO_WRITE_ERRORS", f"Manifest write_errors_total={manifest.get('write_errors_total')}")
    if manifest.get("copy_errors_total", 0) != 0:
        res.fail("NONZERO_COPY_ERRORS", f"Manifest copy_errors_total={manifest.get('copy_errors_total')}")

    # 2. Exact 219 EA Inputs verification
    inputs = manifest.get("inputs")
    if not isinstance(inputs, dict):
        res.fail("INVALID_INPUTS_OBJECT", "Manifest inputs must be a JSON object")
        inputs = {}
    else:
        present_keys = set(inputs.keys())
        missing_inps = sorted(REQUIRED_INPUT_SET - present_keys)
        extra_inps = sorted(present_keys - REQUIRED_INPUT_SET)
        if missing_inps:
            res.fail(
                "MISSING_REQUIRED_INPUTS",
                f"Missing {len(missing_inps)} of {len(REQUIRED_INPUT_NAMES)} required EA inputs: {missing_inps[:10]}",
            )
        if extra_inps:
            res.fail(
                "UNEXPECTED_EXTRA_INPUTS",
                f"Found {len(extra_inps)} unknown EA inputs not in 7adff72: {extra_inps[:10]}",
            )

    # 3. Validate files array structure, non-empty, uniqueness, catalog completeness
    files_list = manifest.get("files")
    if not isinstance(files_list, list) or len(files_list) == 0:
        res.fail("EMPTY_FILES_LIST", "Manifest 'files' list is missing or empty")
        return res

    entries_by_id: Dict[str, Dict[str, Any]] = {}
    seen_filenames: Set[str] = set()
    for idx, entry in enumerate(files_list):
        if not isinstance(entry, dict):
            res.fail("INVALID_FILE_ENTRY", f"files[{idx}] is not a JSON object")
            continue
        ds_id = entry.get("dataset_id")
        fn = entry.get("filename")
        if not isinstance(ds_id, str) or not ds_id:
            res.fail("MISSING_DATASET_ID", f"files[{idx}] missing valid dataset_id")
            continue
        if ds_id in entries_by_id:
            res.fail("DUPLICATE_DATASET_ID", f"Duplicate dataset_id in manifest files: {ds_id}")
            continue
        if ds_id not in DATASET_CATALOG:
            res.fail("UNKNOWN_DATASET_ID", f"Unknown dataset_id in manifest files: {ds_id}")
            continue
        entries_by_id[ds_id] = entry
        if isinstance(fn, str) and fn:
            if fn in seen_filenames:
                res.fail("DUPLICATE_FILENAME", f"Duplicate filename in manifest files: {fn}")
            seen_filenames.add(fn)

    catalog_ids = get_catalog_dataset_ids(contract_phase)
    missing_catalog = sorted(set(catalog_ids) - set(entries_by_id.keys()))
    if missing_catalog:
        res.fail(
            "MISSING_CATALOG_DATASET_ENTRIES",
            f"Manifest files array omitted required catalog DatasetIDs: {missing_catalog}",
        )

    # 4. Independently derive mandatory datasets
    mandatory_ids = derive_mandatory_datasets(manifest, entries_by_id, run_dir)
    for ds_id in sorted(mandatory_ids):
        if ds_id not in entries_by_id:
            res.fail("MISSING_MANDATORY_DATASET", f"Mandatory dataset {ds_id} omitted from manifest files")
            continue
        if entries_by_id[ds_id].get("expected") is not True:
            res.fail(
                "MANDATORY_DATASET_MARKED_NOT_EXPECTED",
                f"Mandatory dataset {ds_id} ({DATASET_CATALOG[ds_id]['name']}) is marked expected={entries_by_id[ds_id].get('expected')!r}",
            )

    # 5. Check for unexpected / unlisted extra files (including leftover .tmp / .prev.bak) & screenshots
    allowed_top_files = {mf_path.name}
    claim_lock_name = manifest.get("claim_lock_file")
    if isinstance(claim_lock_name, str) and claim_lock_name:
        allowed_top_files.add(claim_lock_name)
    else:
        allowed_top_files.add(".fam_run_claim.lock")
    for ent in entries_by_id.values():
        fn = ent.get("filename")
        if isinstance(fn, str) and fn and (ent.get("expected") is True or ent.get("exists") is True):
            allowed_top_files.add(fn)

    screenshots_enabled = bool(inputs.get("inp_tester_screenshot_enable", False))
    for child in sorted(run_dir.iterdir()):
        if child.is_dir():
            if not screenshots_enabled:
                res.fail("UNEXPECTED_SUBDIRECTORY", f"Unexpected subdirectory in run folder: {child.name}")
            continue
        if child.name not in allowed_top_files:
            res.fail("UNLISTED_EXTRA_FILE", f"Unexpected unlisted file in run folder: {child.name}")
    if screenshots_enabled:
        verify_screenshots_folder(run_dir, inputs, manifest, res)
    else:
        ss_meta = manifest.get("screenshots")
        if isinstance(ss_meta, dict) and ss_meta.get("png_write_errors", 0) != 0:
            res.fail("NONZERO_PNG_ERRORS", f"screenshots.png_write_errors={ss_meta.get('png_write_errors')}")

    # 6. Pre-read RX_Manifest.json (DS-05d)
    rx_run_id = f"RX_{run_id}"
    rx_mtf_layout: Optional[str] = None
    rx_manifest_obj: Optional[Dict[str, Any]] = None
    if "DS-05d" in entries_by_id:
        rx_mf_fn = entries_by_id["DS-05d"].get("filename", "")
        rx_mf_path = run_dir / rx_mf_fn if rx_mf_fn else None
        if rx_mf_path and rx_mf_path.is_file():
            try:
                rx_manifest_obj = json.loads(rx_mf_path.read_text(encoding="utf-8-sig"))
                if not isinstance(rx_manifest_obj, dict):
                    res.fail("INVALID_RX_MANIFEST", f"{rx_mf_fn} root must be a JSON object")
                else:
                    rx_mtf_layout = rx_manifest_obj.get("mtf_layout")
                    if rx_manifest_obj.get("run_id") != rx_run_id:
                        res.fail(
                            "RX_MANIFEST_RUNID_MISMATCH",
                            f"RX_Manifest run_id={rx_manifest_obj.get('run_id')!r} != expected {rx_run_id!r}",
                        )
            except Exception as exc:
                res.fail("CORRUPTED_RX_MANIFEST_JSON", f"Failed to parse {rx_mf_fn}: {exc}")

    # 7. Verify PERF_AUDIT metadata (when is_tester)
    perf_meta = manifest.get("perf_audit")
    if manifest.get("is_tester", True):
        if not isinstance(perf_meta, dict):
            res.fail("MISSING_PERF_AUDIT_META", "Manifest perf_audit object missing")
        else:
            if perf_meta.get("status") != "EXECUTED_AND_COPIED":
                res.fail("PERF_AUDIT_BAD_STATUS", f"perf_audit.status={perf_meta.get('status')!r}")
            if perf_meta.get("executed") is not True:
                res.fail("PERF_AUDIT_NOT_EXECUTED", f"perf_audit.executed={perf_meta.get('executed')!r}")
            if perf_meta.get("copy_verified") is not True:
                res.fail("PERF_AUDIT_COPY_NOT_VERIFIED", f"perf_audit.copy_verified={perf_meta.get('copy_verified')!r}")
            if perf_meta.get("csv_write_errors", 0) != 0:
                res.fail("PERF_AUDIT_WRITE_ERRORS", f"perf_audit.csv_write_errors={perf_meta.get('csv_write_errors')}")
            if perf_meta.get("rows_failed", 0) != 0:
                res.fail("PERF_AUDIT_ROWS_FAILED", f"perf_audit.rows_failed={perf_meta.get('rows_failed')}")
            src_b = perf_meta.get("src_bytes", 0)
            dst_b = perf_meta.get("dst_bytes", 0)
            if not _is_strict_int(src_b) or src_b <= 0 or src_b != dst_b:
                res.fail("PERF_AUDIT_BYTE_MISMATCH", f"perf_audit src_bytes={src_b}, dst_bytes={dst_b}")

    # 8. Stream-validate every expected/mandatory file + populate temporary SQLite DB
    manifest_sym = manifest.get("symbol") if isinstance(manifest.get("symbol"), str) else None
    manifest_tf = manifest.get("timeframe") if isinstance(manifest.get("timeframe"), str) else None
    csv_stats: Dict[str, StreamedCSVStats] = {}
    with tempfile.TemporaryDirectory(prefix="fam_contract_sqlite_") as tmp_dir:
        db_path = Path(tmp_dir) / "contract.sqlite3"
        conn = init_sqlite(db_path)
        try:
            for ds_id in catalog_ids:
                cat = resolve_dataset_spec(ds_id, contract_phase)
                if ds_id not in entries_by_id:
                    continue
                entry = entries_by_id[ds_id]
                is_expected = bool(entry.get("expected")) or (ds_id in mandatory_ids)
                fn = entry.get("filename", "")
                fpath = run_dir / fn if fn else None

                # open_failed must NEVER be True on any entry (even optional)
                if "open_failed" in entry:
                    if not isinstance(entry["open_failed"], bool):
                        res.fail("INVALID_OPEN_FAILED_FLAG", f"{ds_id} ({fn}) open_failed={entry['open_failed']!r} must be bool")
                    elif entry["open_failed"] is True:
                        res.fail("FILE_OPEN_FAILED", f"{ds_id} ({fn}) reported open_failed=true")

                if not is_expected:
                    if entry.get("write_errors", 0) != 0:
                        res.fail("FILE_WRITE_ERRORS", f"{ds_id} has write_errors={entry.get('write_errors')}")
                    continue

                if require_v212_entry_flags and "open_failed" not in entry:
                    res.fail("MISSING_OPEN_FAILED_FIELD", f"{ds_id} ({fn}) missing open_failed field in Phase 2.1.2 manifest")

                # Check header_written on CSV datasets (mandatory in Phase 2.1.2, checked whenever present on older phases)
                if cat["kind"] == "csv":
                    if "header_written" in entry:
                        if entry["header_written"] is not True:
                            res.fail(
                                "FILE_HEADER_NOT_WRITTEN",
                                f"{ds_id} ({fn}) header_written={entry['header_written']!r} (must be true for CSV)",
                            )
                    elif require_v212_entry_flags:
                        res.fail(
                            "MISSING_HEADER_WRITTEN_FIELD",
                            f"{ds_id} ({fn}) missing header_written field in Phase 2.1.2 manifest",
                        )

                # Filename RunID binding check (DS-04 MarketEdge binds RunID in-column, not in filename)
                if cat["runid_mode"] == "exact" and ds_id != "DS-04" and run_id not in fn:
                    res.fail("FILENAME_RUNID_MISMATCH", f"{ds_id} filename {fn!r} does not contain RunID {run_id!r}")
                elif cat["runid_mode"] == "rx_prefix" and rx_run_id not in fn:
                    res.fail("FILENAME_RUNID_MISMATCH", f"{ds_id} filename {fn!r} does not contain {rx_run_id!r}")

                # Per-entry integrity flags
                if entry.get("exists") is not True:
                    res.fail("MANIFEST_EXISTS_FALSE", f"{ds_id} ({fn}) is expected=true but exists={entry.get('exists')!r}")
                if entry.get("write_errors", 0) != 0:
                    res.fail("FILE_WRITE_ERRORS", f"{ds_id} ({fn}) write_errors={entry.get('write_errors')}")
                if entry.get("flushed_and_closed") is not True:
                    res.fail("FILE_NOT_FLUSHED_CLOSED", f"{ds_id} ({fn}) flushed_and_closed={entry.get('flushed_and_closed')!r}")
                if entry.get("copy_verified") is not True:
                    res.fail("FILE_COPY_NOT_VERIFIED", f"{ds_id} ({fn}) copy_verified={entry.get('copy_verified')!r}")

                # Physical existence & exact byte size match
                if not fpath or not fpath.is_file():
                    res.fail("MISSING_PHYSICAL_FILE", f"{ds_id} ({fn}) is missing on disk")
                    continue
                actual_sz = fpath.stat().st_size
                manifest_sz = entry.get("file_size_bytes")
                if actual_sz <= 0:
                    res.fail("EMPTY_PHYSICAL_FILE", f"{ds_id} ({fn}) is 0 bytes on disk")
                    continue
                if manifest_sz != actual_sz:
                    res.fail(
                        "FILE_SIZE_MISMATCH",
                        f"{ds_id} ({fn}): manifest file_size_bytes={manifest_sz} != actual disk size={actual_sz}",
                    )
                if ds_id == "DS-09" and isinstance(perf_meta, dict):
                    if perf_meta.get("dst_bytes") != actual_sz:
                        res.fail(
                            "PERF_AUDIT_DISK_SIZE_MISMATCH",
                            f"perf_audit.dst_bytes={perf_meta.get('dst_bytes')} != actual disk size={actual_sz}",
                        )

                # Row-counter internal consistency
                r_att = entry.get("rows_attempted")
                r_wr = entry.get("rows_written")
                r_fail = entry.get("rows_failed")
                r_data = entry.get("data_rows")
                if r_fail not in (0, None):
                    res.fail("FILE_ROWS_FAILED", f"{ds_id} ({fn}) rows_failed={r_fail}")
                if r_att is not None and r_wr is not None and r_att != r_wr:
                    res.fail("ROW_ATTEMPT_WRITTEN_MISMATCH", f"{ds_id} ({fn}) rows_attempted={r_att} != rows_written={r_wr}")
                if r_wr is not None and r_data is not None and r_wr != r_data:
                    res.fail("ROW_WRITTEN_DATA_MISMATCH", f"{ds_id} ({fn}) rows_written={r_wr} != data_rows={r_data}")

                if cat["kind"] != "csv":
                    continue

                expected_cols = resolve_expected_columns(ds_id, rx_mtf_layout, contract_phase=contract_phase)
                exp_rid = None
                if cat["runid_mode"] == "exact":
                    exp_rid = run_id
                elif cat["runid_mode"] == "rx_prefix":
                    exp_rid = rx_run_id

                dialect = entry.get("csv_dialect") or {}
                if dialect.get("delimiter") and dialect["delimiter"] != cat["delimiter"]:
                    res.fail(
                        "DIALECT_DELIMITER_MISMATCH",
                        f"{ds_id} manifest delimiter={dialect['delimiter']!r} != contract {cat['delimiter']!r}",
                    )
                if dialect.get("expected_columns") and dialect["expected_columns"] != len(expected_cols):
                    res.fail(
                        "DIALECT_COLCOUNT_MISMATCH",
                        f"{ds_id} manifest expected_columns={dialect['expected_columns']} != contract {len(expected_cols)}",
                    )

                st = stream_validate_csv(
                    path=fpath,
                    dataset_id=ds_id,
                    delimiter=cat["delimiter"],
                    expected_columns=expected_cols,
                    expected_runid=exp_rid,
                    runid_col=cat["runid_col"],
                    conn=conn,
                    res=res,
                    expect_bom=cat["bom"],
                    expect_excel_sep=cat["excel_sep"],
                    expected_symbol=manifest_sym if ds_id == "DS-09" else None,
                    expected_timeframe=manifest_tf if ds_id == "DS-09" else None,
                    perf_profile=perf_profile if ds_id == "DS-09" else None,
                    is_phase_2_3=is_phase_2_3,
                    is_phase_2_3_1=is_phase_2_3_1,
                    is_phase_2_3_2=is_phase_2_3_2,
                    is_phase_2_3_3=is_phase_2_3_3,
                )
                csv_stats[ds_id] = st

                expected_rows = r_wr if r_wr is not None else r_data
                if expected_rows is not None and st.row_count != expected_rows:
                    res.fail(
                        "ROW_COUNT_MISMATCH",
                        f"{ds_id} ({fn}): actual CSV rows={st.row_count} != manifest rows_written/data_rows={expected_rows}",
                    )
                if ds_id == "DS-09" and st.row_count == 0:
                    res.fail("EMPTY_PERF_AUDIT_CSV", f"{ds_id} ({fn}) has 0 data rows")

            # Phase 2.2+: Independent verification of div_stream_metrics & PERF_AUDIT COUNTER reconciliation
            if is_phase_2_2_plus:
                dsm = manifest.get("div_stream_metrics")
                if not isinstance(dsm, dict):
                    res.fail("MISSING_DIV_STREAM_METRICS", "Phase 2.2 manifest missing required div_stream_metrics object")
                else:
                    missing_dsm = [k for k in DIV_STREAM_MANIFEST_KEYS if k not in dsm]
                    if missing_dsm:
                        res.fail(
                            "INCOMPLETE_DIV_STREAM_METRICS",
                            f"div_stream_metrics missing keys: {missing_dsm}",
                        )
                    else:
                        if not isinstance(dsm["enabled"], bool):
                            res.fail("INVALID_DIV_STREAM_METRIC", f"div_stream_metrics.enabled={dsm['enabled']!r} must be bool")
                        for k in DIV_STREAM_MANIFEST_KEYS:
                            if k == "enabled":
                                continue
                            if not _is_strict_int(dsm[k]) or dsm[k] < 0:
                                res.fail("INVALID_DIV_STREAM_METRIC", f"div_stream_metrics.{k}={dsm[k]!r} must be non-negative int")
                        if dsm["buffer_threshold_bytes"] != 131072:
                            res.fail(
                                "INVALID_DIV_STREAM_CONFIG",
                                f"div_stream_metrics.buffer_threshold_bytes={dsm['buffer_threshold_bytes']} != 131072",
                            )
                        if dsm["max_batch_rows"] != 256:
                            res.fail(
                                "INVALID_DIV_STREAM_CONFIG",
                                f"div_stream_metrics.max_batch_rows={dsm['max_batch_rows']} != 256",
                            )
                        if dsm["rows_failed"] != 0:
                            res.fail(
                                "DIV_STREAM_ROWS_FAILED",
                                f"div_stream_metrics.rows_failed={dsm['rows_failed']} != 0",
                            )
                        if dsm["rows_generated"] != dsm["rows_successfully_written"]:
                            res.fail(
                                "DIV_STREAM_ROW_MISMATCH",
                                f"rows_generated={dsm['rows_generated']} != rows_successfully_written={dsm['rows_successfully_written']}",
                            )
                        if dsm["rows_buffered"] != dsm["rows_generated"]:
                            res.fail(
                                "DIV_STREAM_BUFFERED_MISMATCH",
                                f"rows_buffered={dsm['rows_buffered']} != rows_generated={dsm['rows_generated']}",
                            )
                        if dsm["bytes_generated"] != dsm["bytes_written"]:
                            res.fail(
                                "DIV_STREAM_BYTE_MISMATCH",
                                f"bytes_generated={dsm['bytes_generated']} != bytes_written={dsm['bytes_written']}",
                            )
                        if dsm["peak_buffer_usage_bytes"] > dsm["buffer_threshold_bytes"]:
                            res.fail(
                                "DIV_STREAM_BUFFER_OVERFLOW",
                                f"peak_buffer_usage_bytes={dsm['peak_buffer_usage_bytes']} > buffer_threshold_bytes={dsm['buffer_threshold_bytes']}",
                            )
                        if "DS-02" in csv_stats and manifest.get("is_tester", True):
                            ds2_st = csv_stats["DS-02"]
                            if dsm["rows_successfully_written"] != ds2_st.row_count:
                                res.fail(
                                    "DIV_STREAM_DS02_ROW_MISMATCH",
                                    f"div_stream_metrics.rows_successfully_written={dsm['rows_successfully_written']} != DS-02 actual rows={ds2_st.row_count}",
                                )
                            if dsm["bytes_written"] != ds2_st.file_size_bytes:
                                res.fail(
                                    "DIV_STREAM_DS02_BYTE_MISMATCH",
                                    f"div_stream_metrics.bytes_written={dsm['bytes_written']} != DS-02 actual disk bytes={ds2_st.file_size_bytes}",
                                )
                            if ds2_st.row_count > 0 and dsm["flush_count"] < 1:
                                res.fail("DIV_STREAM_ZERO_FLUSHES", "DS-02 has rows but div_stream_metrics.flush_count < 1")
                            if ds2_st.row_count > 0 and dsm["max_row_size_bytes"] <= 0:
                                res.fail("DIV_STREAM_INVALID_MAX_ROW", "DS-02 has rows but max_row_size_bytes <= 0")
                        if "DS-09" in csv_stats:
                            p_cnts = csv_stats["DS-09"].perf_counter_values
                            for c_name, m_key in PERF_AUDIT_COUNTER_TO_MANIFEST_KEY.items():
                                if c_name in p_cnts and p_cnts[c_name] != dsm[m_key]:
                                    res.fail(
                                        "DIV_STREAM_COUNTER_MANIFEST_MISMATCH",
                                        f"PERF_AUDIT COUNTER {c_name}={p_cnts[c_name]} != manifest div_stream_metrics.{m_key}={dsm[m_key]}",
                                    )

            # Phase 2.3 / 2.3.1 / 2.3.2 / 2.3.3: Independent verification of me_stream_metrics & PERF_AUDIT MarketEdge COUNTER reconciliation
            if is_phase_2_3:
                msm = manifest.get("me_stream_metrics")
                exp_msm_keys = (
                    ME_STREAM_MANIFEST_KEYS_V3_3 if is_phase_2_3_3
                    else (ME_STREAM_MANIFEST_KEYS_V3_1 if is_phase_2_3_1 else ME_STREAM_MANIFEST_KEYS)
                )
                exp_me_sv = (
                    "V924_MARKET_EDGE_SCHEMA_V3_3" if is_phase_2_3_3
                    else (
                        "V924_MARKET_EDGE_SCHEMA_V3_2" if is_phase_2_3_2
                        else ("V924_MARKET_EDGE_SCHEMA_V3_1" if is_phase_2_3_1 else "V924_MARKET_EDGE_SCHEMA_V3")
                    )
                )
                if not isinstance(msm, dict):
                    res.fail("MISSING_ME_STREAM_METRICS", "Phase 2.3+ manifest missing required me_stream_metrics object")
                else:
                    missing_msm = [k for k in exp_msm_keys if k not in msm]
                    if missing_msm:
                        res.fail(
                            "INCOMPLETE_ME_STREAM_METRICS",
                            f"me_stream_metrics missing keys: {missing_msm}",
                        )
                    else:
                        if not isinstance(msm["enabled"], bool):
                            res.fail("INVALID_ME_STREAM_METRIC", f"me_stream_metrics.enabled={msm['enabled']!r} must be bool")
                        if is_phase_2_3_1 and not isinstance(msm["tick_variable_spread_observed"], bool):
                            res.fail("INVALID_ME_STREAM_METRIC", f"me_stream_metrics.tick_variable_spread_observed={msm['tick_variable_spread_observed']!r} must be bool")
                        if msm["schema_version"] != exp_me_sv:
                            res.fail("INVALID_ME_SCHEMA_VERSION", f"me_stream_metrics.schema_version={msm['schema_version']!r} != {exp_me_sv}")
                        for k in exp_msm_keys:
                            if k in ("enabled", "schema_version", "tick_variable_spread_observed"):
                                continue
                            if not _is_strict_int(msm[k]) or msm[k] < 0:
                                res.fail("INVALID_ME_STREAM_METRIC", f"me_stream_metrics.{k}={msm[k]!r} must be non-negative int")
                        if msm["buffer_threshold_bytes"] != 131072:
                            res.fail("INVALID_ME_STREAM_CONFIG", f"me_stream_metrics.buffer_threshold_bytes={msm['buffer_threshold_bytes']} != 131072")
                        if msm["max_batch_rows"] != 64:
                            res.fail("INVALID_ME_STREAM_CONFIG", f"me_stream_metrics.max_batch_rows={msm['max_batch_rows']} != 64")
                        if msm["rows_failed"] != 0:
                            res.fail("ME_STREAM_ROWS_FAILED", f"me_stream_metrics.rows_failed={msm['rows_failed']} != 0")
                        if msm["rows_generated"] != msm["rows_successfully_written"]:
                            res.fail("ME_STREAM_ROW_MISMATCH", f"me rows_generated={msm['rows_generated']} != rows_successfully_written={msm['rows_successfully_written']}")
                        if msm["rows_buffered"] != msm["rows_generated"]:
                            res.fail("ME_STREAM_BUFFERED_MISMATCH", f"me rows_buffered={msm['rows_buffered']} != rows_generated={msm['rows_generated']}")
                        if msm["candidates_registered"] != msm["rows_generated"]:
                            res.fail("ME_STREAM_REGISTERED_MISMATCH", f"candidates_registered={msm['candidates_registered']} != rows_generated={msm['rows_generated']}")
                        if is_phase_2_3_3:
                            if msm["research_candidates_registered"] + msm["trading_pattern_independent_rows"] != msm["candidates_registered"]:
                                res.fail(
                                    "ME_STREAM_SOURCE_SPLIT_MISMATCH",
                                    f"research_candidates_registered({msm['research_candidates_registered']})+trading_pattern_independent_rows({msm['trading_pattern_independent_rows']}) != candidates_registered({msm['candidates_registered']})",
                                )
                            if "DS-04" in csv_stats:
                                ds4_st = csv_stats["DS-04"]
                                if msm["research_candidates_registered"] != ds4_st.me_research_rows:
                                    res.fail(
                                        "ME_STREAM_RESEARCH_COUNT_MISMATCH",
                                        f"me_stream_metrics.research_candidates_registered={msm['research_candidates_registered']} != DS-04 research rows={ds4_st.me_research_rows}",
                                    )
                                if msm["trading_pattern_independent_rows"] != ds4_st.me_trading_independent_rows:
                                    res.fail(
                                        "ME_STREAM_TRADING_INDEP_COUNT_MISMATCH",
                                        f"me_stream_metrics.trading_pattern_independent_rows={msm['trading_pattern_independent_rows']} != DS-04 independent rows={ds4_st.me_trading_independent_rows}",
                                    )
                        if msm["candidates_completed"] + msm["candidates_censored"] != msm["candidates_registered"]:
                            res.fail("ME_STREAM_COMPLETION_SUM_MISMATCH", f"completed({msm['candidates_completed']})+censored({msm['candidates_censored']}) != registered({msm['candidates_registered']})")
                        if msm["candidates_executed"] + msm["candidates_rejected"] != msm["candidates_registered"]:
                            res.fail("ME_STREAM_EXECUTION_SUM_MISMATCH", f"executed({msm['candidates_executed']})+rejected({msm['candidates_rejected']}) != registered({msm['candidates_registered']})")
                        if msm["bytes_generated"] != msm["bytes_written"]:
                            res.fail("ME_STREAM_BYTE_MISMATCH", f"me bytes_generated={msm['bytes_generated']} != bytes_written={msm['bytes_written']}")
                        if msm["peak_buffer_usage_bytes"] > msm["buffer_threshold_bytes"]:
                            res.fail("ME_STREAM_BUFFER_OVERFLOW", f"me peak_buffer_usage_bytes={msm['peak_buffer_usage_bytes']} > buffer_threshold_bytes={msm['buffer_threshold_bytes']}")
                        if "DS-04" in csv_stats:
                            ds4_st = csv_stats["DS-04"]
                            if msm["rows_successfully_written"] != ds4_st.row_count:
                                res.fail("ME_STREAM_DS04_ROW_MISMATCH", f"me_stream_metrics.rows_successfully_written={msm['rows_successfully_written']} != DS-04 actual rows={ds4_st.row_count}")
                            if msm["bytes_written"] != ds4_st.file_size_bytes:
                                res.fail("ME_STREAM_DS04_BYTE_MISMATCH", f"me_stream_metrics.bytes_written={msm['bytes_written']} != DS-04 actual disk bytes={ds4_st.file_size_bytes}")
                            if msm["candidates_completed"] != ds4_st.me_completed_rows or msm["candidates_censored"] != ds4_st.me_censored_rows:
                                res.fail("ME_STREAM_CENSOR_COUNT_MISMATCH", f"me_stream_metrics completed/censored ({msm['candidates_completed']}/{msm['candidates_censored']}) != DS-04 ({ds4_st.me_completed_rows}/{ds4_st.me_censored_rows})")
                            if msm["candidates_executed"] != ds4_st.me_executed_rows or msm["candidates_rejected"] != ds4_st.me_rejected_rows:
                                res.fail("ME_STREAM_EXEC_COUNT_MISMATCH", f"me_stream_metrics executed/rejected ({msm['candidates_executed']}/{msm['candidates_rejected']}) != DS-04 ({ds4_st.me_executed_rows}/{ds4_st.me_rejected_rows})")
                            if ds4_st.row_count > 0 and msm["flush_count"] < 1:
                                res.fail("ME_STREAM_ZERO_FLUSHES", "DS-04 has rows but me_stream_metrics.flush_count < 1")
                            if ds4_st.row_count > 0 and msm["max_row_size_bytes"] <= 0:
                                res.fail("ME_STREAM_INVALID_MAX_ROW", "DS-04 has rows but max_row_size_bytes <= 0")
                        if "DS-09" in csv_stats:
                            p_cnts = csv_stats["DS-09"].perf_counter_values
                            for c_name, m_key in PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY.items():
                                if c_name in p_cnts and p_cnts[c_name] != msm[m_key]:
                                    res.fail(
                                        "ME_STREAM_COUNTER_MANIFEST_MISMATCH",
                                        f"PERF_AUDIT COUNTER {c_name}={p_cnts[c_name]} != manifest me_stream_metrics.{m_key}={msm[m_key]}",
                                    )

            # Cross-check RX_Manifest.json internal row counts & columns
            if isinstance(rx_manifest_obj, dict):
                if "DS-05a" in csv_stats:
                    if rx_manifest_obj.get("rows") != csv_stats["DS-05a"].row_count:
                        res.fail(
                            "RX_MANIFEST_ROWS_MISMATCH",
                            f"RX_Manifest rows={rx_manifest_obj.get('rows')} != actual RX_Features rows={csv_stats['DS-05a'].row_count}",
                        )
                    fc = rx_manifest_obj.get("feature_columns")
                    if isinstance(fc, list) and tuple(fc) != csv_stats["DS-05a"].header:
                        res.fail("RX_MANIFEST_FEATURE_COLS_MISMATCH", "RX_Manifest feature_columns != RX_Features header")
                if "DS-05b" in csv_stats:
                    lc = rx_manifest_obj.get("label_columns")
                    if isinstance(lc, list) and tuple(lc) != csv_stats["DS-05b"].header:
                        res.fail("RX_MANIFEST_LABEL_COLS_MISMATCH", "RX_Manifest label_columns != RX_Labels header")
                if "DS-05c" in csv_stats:
                    if rx_manifest_obj.get("events") != csv_stats["DS-05c"].row_count:
                        res.fail(
                            "RX_MANIFEST_EVENTS_MISMATCH",
                            f"RX_Manifest events={rx_manifest_obj.get('events')} != actual RX_Events rows={csv_stats['DS-05c'].row_count}",
                        )

            # 9. SQLite Relational Joins, Step-Count, Outcome & PnL Verification
            join_summary = verify_sqlite_joins(
                conn=conn,
                has_pos_open=("DS-06" in csv_stats),
                has_step_place=("DS-07" in csv_stats),
                has_s1_comp=("DS-06b" in csv_stats),
                trade_summary=manifest.get("trade_summary") if isinstance(manifest.get("trade_summary"), dict) else None,
                rx_labels_stats=csv_stats.get("DS-05b"),
                res=res,
                is_phase_2_3=is_phase_2_3,
                has_div_cands=("DS-02" in csv_stats),
                has_gann=("DS-03" in csv_stats),
                has_market_edge=("DS-04" in csv_stats),
                is_phase_2_3_2=is_phase_2_3_2,
                is_phase_2_3_3=is_phase_2_3_3,
                has_trading_div_signals=("DS-10" in csv_stats),
            )

            res.summary = {
                "run_id": run_id,
                "storage_status": storage_status_val,
                "run_completion_status": run_comp,
                "symbol": manifest.get("symbol"),
                "timeframe": manifest.get("timeframe"),
                "inputs_verified": len(inputs),
                "mandatory_datasets": sorted(mandatory_ids),
                "csv_datasets_streamed": {k: v.row_count for k, v in csv_stats.items()},
                "joins": join_summary,
            }
        finally:
            conn.close()

    return res


def verify_legacy_run(run_dir: Path) -> VerificationResult:
    """Backward-compatible streaming + SQLite validator for pre-Phase-2.1 folders or .zip archives."""
    with resolve_run_input(run_dir) as (resolved_dir, err):
        if err or resolved_dir is None:
            res = VerificationResult(run_dir=str(run_dir), mode="LEGACY_PRE_PHASE_2_1")
            res.fail("MISSING_RUN_DIR", err or f"Directory does not exist: {run_dir}")
            return res
        res = _verify_legacy_run_dir(resolved_dir)
        res.run_dir = str(run_dir)
        return res


def _verify_legacy_run_dir(run_dir: Path) -> VerificationResult:
    res = VerificationResult(run_dir=str(run_dir), mode="LEGACY_PRE_PHASE_2_1")
    if not run_dir.is_dir():
        res.fail("MISSING_RUN_DIR", f"Directory does not exist: {run_dir}")
        return res

    res.warn("LEGACY_NO_MANIFEST", "Pre-Phase-2.1 legacy directory: no FAM_RunManifest_<RunID>.json expected")

    patterns = {
        "DS-02": "*_DivergenceCandidates.csv",
        "DS-03": "*_GannSignal.csv",
        "DS-04": "MarketEdge_*.csv",
        "DS-05a": "RX_*_Features.csv",
        "DS-05b": "RX_*_Labels.csv",
        "DS-05c": "RX_*_SetupLifecycleEvents.csv",
        "DS-05d": "RX_*_Manifest.json",
        "DS-05e": "RX_*_DatasetQualityReport.html",
        "DS-06": "PositionOpenDataset_*.csv",
        "DS-07": "StepPlacementResearch_*.csv",
        "DS-06b": "Step1_OutcomeComparison_*.csv",
        "DS-06c": "Step1_OutcomeComparison_Summary_*.csv",
        "DS-06d": "PositionOpenIndicatorStats_*.csv",
        "DS-06e": "PositionOpenSummary_*.txt",
        "DS-06f": "ProfileStats_*.csv",
        "DS-08": "CF_events_*.csv",
        "DS-09": "PERF_AUDIT_*.csv",
    }

    found: Dict[str, Path] = {}
    for ds_id, pat in patterns.items():
        matches = sorted(run_dir.glob(pat))
        if ds_id == "DS-06b":
            matches = [m for m in matches if "_Summary_" not in m.name]
        if len(matches) == 1:
            found[ds_id] = matches[0]
        elif len(matches) > 1:
            res.fail("MULTIPLE_LEGACY_FILES", f"{ds_id} matched multiple files: {[m.name for m in matches]}")

    if "DS-09" not in found:
        res.warn("LEGACY_NO_PERF_AUDIT", "No PERF_AUDIT_*.csv in legacy folder (expected pre-Phase-2.1)")

    rx_mtf_layout = None
    rx_manifest_obj = None
    if "DS-05d" in found:
        try:
            rx_manifest_obj = json.loads(found["DS-05d"].read_text(encoding="utf-8-sig"))
            rx_mtf_layout = rx_manifest_obj.get("mtf_layout")
        except Exception as exc:
            res.fail("CORRUPTED_RX_MANIFEST_JSON", f"{found['DS-05d'].name}: {exc}")

    csv_stats: Dict[str, StreamedCSVStats] = {}
    with tempfile.TemporaryDirectory(prefix="fam_legacy_sqlite_") as tmp_dir:
        conn = init_sqlite(Path(tmp_dir) / "legacy.sqlite3")
        try:
            for ds_id in ("DS-02", "DS-03", "DS-04", "DS-05a", "DS-05b", "DS-05c", "DS-06", "DS-07", "DS-06b", "DS-06c", "DS-06d", "DS-06f", "DS-08", "DS-09"):
                if ds_id not in found:
                    if ds_id in ("DS-05a", "DS-05b", "DS-05c", "DS-06f"):
                        res.fail("MISSING_LEGACY_CORE_FILE", f"Missing required legacy dataset {ds_id}")
                    continue
                cat = DATASET_CATALOG[ds_id]
                st = stream_validate_csv(
                    path=found[ds_id],
                    dataset_id=ds_id,
                    delimiter=cat["delimiter"],
                    expected_columns=resolve_expected_columns(ds_id, rx_mtf_layout),
                    expected_runid=None,
                    runid_col=cat["runid_col"],
                    conn=conn,
                    res=res,
                    expect_bom=None,
                    expect_excel_sep=None,
                )
                csv_stats[ds_id] = st
                if cat["runid_col"] and len(st.distinct_runids) > 1:
                    res.fail("MIXED_RUNIDS_IN_FILE", f"{ds_id} contains multiple RunIDs: {sorted(st.distinct_runids)}")

            if "DS-02" in csv_stats and "DS-03" in csv_stats:
                if csv_stats["DS-02"].distinct_runids and csv_stats["DS-03"].distinct_runids:
                    if csv_stats["DS-02"].distinct_runids != csv_stats["DS-03"].distinct_runids:
                        res.fail(
                            "LEGACY_DIV_GANN_RUNID_MISMATCH",
                            f"Divergence {csv_stats['DS-02'].distinct_runids} != Gann {csv_stats['DS-03'].distinct_runids}",
                        )
            rx_rids = set()
            for ds_id in ("DS-05a", "DS-05b", "DS-05c"):
                if ds_id in csv_stats:
                    rx_rids |= csv_stats[ds_id].distinct_runids
            if isinstance(rx_manifest_obj, dict) and rx_manifest_obj.get("run_id"):
                rx_rids.add(rx_manifest_obj["run_id"])
            if len(rx_rids) > 1:
                res.fail("LEGACY_RX_RUNID_MISMATCH", f"Inconsistent RX RunIDs across RX files: {sorted(rx_rids)}")

            join_summary = verify_sqlite_joins(
                conn=conn,
                has_pos_open=("DS-06" in csv_stats),
                has_step_place=("DS-07" in csv_stats),
                has_s1_comp=("DS-06b" in csv_stats),
                trade_summary=None,
                rx_labels_stats=csv_stats.get("DS-05b"),
                res=res,
            )
            res.summary = {
                "files_found": sorted(found.keys()),
                "csv_datasets_streamed": {k: v.row_count for k, v in csv_stats.items()},
                "joins": join_summary,
            }
        finally:
            conn.close()

    return res


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="FAM Phase 2.1.2 Hardened Dataset Contract Verifier")
    parser.add_argument("run_dir", type=Path, help="Path to FAM run folder")
    parser.add_argument("--legacy", action="store_true", help="Validate pre-Phase-2.1 legacy folder (no manifest)")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Print JSON output")
    args = parser.parse_args(argv)

    result = verify_legacy_run(args.run_dir) if args.legacy else verify_phase_2_1_run(args.run_dir)

    if args.as_json:
        print(
            json.dumps(
                {
                    "run_dir": result.run_dir,
                    "mode": result.mode,
                    "passed": result.passed,
                    "errors": result.errors,
                    "warnings": result.warnings,
                    "summary": result.summary,
                },
                indent=2,
            )
        )
    else:
        status = "PASS" if result.passed else "FAIL"
        print(f"FAM Dataset Contract Verification [{result.mode}]: {status}")
        print(f"  Directory: {result.run_dir}")
        if result.summary:
            print(f"  Summary:   {json.dumps(result.summary, sort_keys=True)}")
        for w in result.warnings:
            print(f"  WARN: {w}")
        for e in result.errors:
            print(f"  FAIL: {e}")

    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
