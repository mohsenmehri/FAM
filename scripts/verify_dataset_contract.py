#!/usr/bin/env python3
"""
FAM Dataset Contract Verifier — Phase 2.1.1 (Hardened, Streaming + SQLite)
==========================================================================
Independently validates a FAM Strategy Tester run directory against the
FAM_RUN_MANIFEST_V1 contract (Phase 2.1.1, base v9.243 commit 7adff72).

Security & Integrity Guarantees:
  - NEVER blindly trusts FAM_RunManifest_<RunID>.json: derives mandatory
    datasets independently from schema_version, is_tester, inputs, and
    run trade conditions.
  - Validates all 219 exact EA input names from 7adff72.
  - Validates exact column count, exact column names, AND exact column order
    for all 14 CSV datasets via single-pass streaming (zero keep_rows / zero
    in-memory CSV caching).
  - Validates RunID consistency across DivergenceCandidates, GannSignal,
    RX_Features, RX_Labels, RX_SetupLifecycleEvents, and RX_Manifest against
    the top-level Manifest RunID (including exact `RX_` prefix rules).
  - Uses a bounded-RAM temporary on-disk SQLite database for duplicate-key
    detection and cross-file relational join verification, scaling to 12-year
    multi-hundred-thousand-row runs.
  - Rejects empty files lists, duplicate DatasetIDs, omitted mandatory entries,
    mandatory datasets flagged expected=false, missing physical files (incl.
    PERF_AUDIT), extra unlisted files, mismatched byte sizes, mismatched row
    counts, truncated CSV rows, write/copy errors, flushed_and_closed!=true,
    INCOMPLETE status, non-normal completion states, and corrupted JSON.
  - Preserves --legacy mode for pre-Phase-2.1 folders (e.g. origin/main:test1/).

Usage:
  python3 scripts/verify_dataset_contract.py <run_dir> [--legacy] [--json]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from dataset_contract_schema import (  # noqa: E402
    CSV_COLUMN_SCHEMAS,
    DATASET_CATALOG,
    REQUIRED_INPUT_NAMES,
    SCHEMA_VERSION,
    resolve_expected_columns,
)

REQUIRED_INPUT_SET = frozenset(REQUIRED_INPUT_NAMES)
BATCH_SIZE = 5000

DISALLOWED_COMPLETION_STATUSES = frozenset(
    {
        "IN_PROGRESS",
        "INIT_FAILED",
        "MANUAL_STOP_OR_REMOVED",
        "INTERRUPTED_BY_TERMINAL_EVENT",
        "NO_BARS_PROCESSED",
    }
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
            position_id TEXT
        );
        CREATE TABLE rx_labels (
            setup_id TEXT PRIMARY KEY,
            position_id TEXT,
            final_event TEXT,
            is_censored INTEGER
        );
        CREATE TABLE rx_event_setups (
            setup_id TEXT PRIMARY KEY
        );
        CREATE TABLE pos_open (
            record_id TEXT PRIMARY KEY,
            setup_id TEXT NOT NULL,
            step_no INTEGER NOT NULL
        );
        CREATE INDEX idx_pos_open_setup ON pos_open(setup_id);
        CREATE TABLE step_place (
            record_id TEXT PRIMARY KEY,
            setup_id TEXT NOT NULL,
            step_no INTEGER NOT NULL
        );
        CREATE INDEX idx_step_place_setup ON step_place(setup_id);
        CREATE TABLE s1_comp (
            record_id TEXT PRIMARY KEY,
            setup_id TEXT NOT NULL
        );
        CREATE INDEX idx_s1_comp_setup ON s1_comp(setup_id);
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
        # Slow path ONLY on collision so we pinpoint exact duplicate key(s)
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
) -> StreamedCSVStats:
    stats = StreamedCSVStats(dataset_id=dataset_id, filename=path.name)
    stats.file_size_bytes = path.stat().st_size
    if stats.file_size_bytes == 0:
        res.fail("EMPTY_FILE", f"{dataset_id} ({path.name}) is 0 bytes")
        return stats

    with path.open("rb") as fb:
        head = fb.read(32)
    stats.has_bom = head.startswith(b"\xef\xbb\xbf")
    if expect_bom is True and not stats.has_bom:
        res.fail("BOM_MISMATCH", f"{dataset_id} ({path.name}): expected UTF-8 BOM, missing")

    # Raise field size limit defensively without reading whole file into memory
    csv.field_size_limit(min(sys.maxsize, 16 * 1024 * 1024))

    batch: List[Tuple[Any, ...]] = []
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

            # Exact column count, exact column names, AND exact column order verification
            if header != expected_columns:
                if len(header) != len(expected_columns):
                    res.fail(
                        "HEADER_COLUMN_COUNT_MISMATCH",
                        f"{dataset_id} ({path.name}): got {len(header)} cols, expected {len(expected_columns)}",
                    )
                else:
                    # Distinguish column rename vs column reorder cleanly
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

            # Pre-resolve key column indices for SQLite streaming insert
            setup_i = col_idx.get("SetupID")
            rec_i = col_idx.get("RecordID")
            pos_i = col_idx.get("PositionID")
            step_i = col_idx.get("StepNo")
            fev_i = col_idx.get("FinalEvent")
            cens_i = col_idx.get("IsCensored", col_idx.get("Censored"))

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

                if conn is None:
                    continue

                if dataset_id == "DS-05a" and setup_i is not None:
                    pid = row[pos_i] if pos_i is not None else ""
                    batch.append((row[setup_i], pid))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO rx_features(setup_id, position_id) VALUES (?, ?)",
                            batch,
                            stats,
                            "SetupID",
                        )
                elif dataset_id == "DS-05b" and setup_i is not None:
                    pid = row[pos_i] if pos_i is not None else ""
                    fev = row[fev_i] if fev_i is not None else ""
                    cens_raw = row[cens_i].strip().lower() if cens_i is not None else "0"
                    cens_int = 1 if cens_raw in ("1", "true", "yes") else 0
                    batch.append((row[setup_i], pid, fev, cens_int))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO rx_labels(setup_id, position_id, final_event, is_censored) VALUES (?, ?, ?, ?)",
                            batch,
                            stats,
                            "SetupID",
                        )
                elif dataset_id == "DS-05c" and setup_i is not None:
                    batch.append((row[setup_i],))
                    if len(batch) >= BATCH_SIZE:
                        _flush_ignore_batch(
                            conn,
                            "INSERT OR IGNORE INTO rx_event_setups(setup_id) VALUES (?)",
                            batch,
                        )
                elif dataset_id == "DS-06" and rec_i is not None and setup_i is not None and step_i is not None:
                    try:
                        st_no = int(row[step_i])
                    except ValueError:
                        st_no = -1
                    if st_no < 1 or st_no > 5:
                        stats.invalid_steps += 1
                    batch.append((row[rec_i], row[setup_i], st_no))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO pos_open(record_id, setup_id, step_no) VALUES (?, ?, ?)",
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
                    batch.append((row[rec_i], row[setup_i], st_no))
                    if len(batch) >= BATCH_SIZE:
                        _flush_unique_batch(
                            conn,
                            "INSERT INTO step_place(record_id, setup_id, step_no) VALUES (?, ?, ?)",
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

            # Final SQLite batch flush
            if conn is not None and batch:
                if dataset_id == "DS-05a":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO rx_features(setup_id, position_id) VALUES (?, ?)",
                        batch,
                        stats,
                        "SetupID",
                    )
                elif dataset_id == "DS-05b":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO rx_labels(setup_id, position_id, final_event, is_censored) VALUES (?, ?, ?, ?)",
                        batch,
                        stats,
                        "SetupID",
                    )
                elif dataset_id == "DS-05c":
                    _flush_ignore_batch(
                        conn,
                        "INSERT OR IGNORE INTO rx_event_setups(setup_id) VALUES (?)",
                        batch,
                    )
                elif dataset_id == "DS-06":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO pos_open(record_id, setup_id, step_no) VALUES (?, ?, ?)",
                        batch,
                        stats,
                        "RecordID",
                    )
                elif dataset_id == "DS-07":
                    _flush_unique_batch(
                        conn,
                        "INSERT INTO step_place(record_id, setup_id, step_no) VALUES (?, ?, ?)",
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
        "DS-05a",  # RX_Features
        "DS-05b",  # RX_Labels
        "DS-05c",  # RX_SetupLifecycleEvents
        "DS-05d",  # RX_Manifest
        "DS-05e",  # RX_DatasetQualityReport
        "DS-06f",  # ProfileStats
    }

    if is_tester:
        mandatory.add("DS-09")  # PerformanceAudit

    if inputs.get("inp_enable_market_edge_collector", True) is True:
        mandatory.add("DS-04")  # MarketEdge

    if inputs.get("inp_export_position_open_dataset", True) is True:
        mandatory.add("DS-06b")  # Step1_OutcomeComparison
        mandatory.add("DS-06c")  # Step1_OutcomeComparison_Summary
        if total_positions > 0 or total_setups > 0:
            mandatory.update({"DS-06", "DS-07", "DS-06d", "DS-06e"})

    # Conditional datasets: mandatory if trades occurred with export enabled, OR attempted > 0, OR file exists on disk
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


def verify_sqlite_joins(
    conn: sqlite3.Connection,
    has_pos_open: bool,
    has_step_place: bool,
    has_s1_comp: bool,
    trade_summary: Optional[Dict[str, Any]],
    res: VerificationResult,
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

    # 6. Cross-check against Manifest trade_summary (never trust Manifest blindly!)
    if trade_summary is not None:
        m_setups = trade_summary.get("total_setups")
        m_positions = trade_summary.get("total_positions")
        m_steps = trade_summary.get("step_trade_counts") or {}
        if m_setups != rx_f_cnt:
            res.fail(
                "MANIFEST_TOTAL_SETUPS_MISMATCH",
                f"Manifest trade_summary.total_setups={m_setups} != actual RX_Features rows={rx_f_cnt}",
            )
        if has_pos_open and m_positions != po_cnt:
            res.fail(
                "MANIFEST_TOTAL_POSITIONS_MISMATCH",
                f"Manifest trade_summary.total_positions={m_positions} != actual PositionOpenDataset rows={po_cnt}",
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
            if not isinstance(mv, int) or mv < 0:
                res.fail("INVALID_MANIFEST_STEP_COUNT", f"trade_summary.step_trade_counts.{key}={mv!r}")
                continue
            sum_m_steps += mv
            if mv != step_counts[st_idx]:
                res.fail(
                    "STEP_COUNT_MISMATCH",
                    f"Manifest {key}={mv} != actual PositionOpenDataset {key}={step_counts[st_idx]}",
                )
        if sum_m_steps != m_positions:
            res.fail(
                "STEP_SUM_MISMATCH",
                f"Sum of manifest step1..step5 ({sum_m_steps}) != total_positions ({m_positions})",
            )

    return {
        "rx_features_setups": rx_f_cnt,
        "rx_labels_setups": rx_l_cnt,
        "rx_event_distinct_setups": rx_e_setups,
        "position_open_rows": po_cnt,
        "step_placement_rows": sp_cnt,
        "step1_outcome_comp_rows": s1_cnt,
        "step_counts": {f"step{k}": v for k, v in step_counts.items()},
    }


def verify_phase_2_1_run(run_dir: Path) -> VerificationResult:
    res = VerificationResult(run_dir=str(run_dir), mode="PHASE_2_1_1_STRICT")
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

    # 1. Required top-level schema & status checks
    req_top_keys = (
        "schema_version",
        "status",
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

    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        res.fail("INVALID_RUN_ID", f"Manifest run_id must be non-empty string, got {run_id!r}")
        return res

    expected_mf_name = f"FAM_RunManifest_{run_id}.json"
    if mf_path.name != expected_mf_name:
        res.fail("MANIFEST_FILENAME_RUNID_MISMATCH", f"Filename {mf_path.name} != {expected_mf_name}")

    status_val = manifest.get("status")
    storage_status_val = manifest.get("storage_status", status_val)
    if status_val != "COMPLETE":
        res.fail("MANIFEST_STATUS_NOT_COMPLETE", f"Manifest status={status_val!r} (must be 'COMPLETE')")
    if storage_status_val != "COMPLETE":
        res.fail("STORAGE_STATUS_NOT_COMPLETE", f"Manifest storage_status={storage_status_val!r} (must be 'COMPLETE')")

    if manifest.get("init_succeeded") is False:
        res.fail("INIT_FAILED", f"Manifest init_succeeded=false ({manifest.get('init_fail_reason', '')})")
    if manifest.get("deinit_reached") is not True:
        res.fail("DEINIT_NOT_REACHED", f"Manifest deinit_reached={manifest.get('deinit_reached')!r}")

    run_comp = manifest.get("run_completion_status")
    if run_comp in DISALLOWED_COMPLETION_STATUSES:
        res.fail("INVALID_RUN_COMPLETION_STATUS", f"run_completion_status={run_comp!r} indicates failed/aborted/empty run")

    inc_reasons = manifest.get("incomplete_reasons")
    if isinstance(inc_reasons, list) and len(inc_reasons) > 0:
        res.fail("NONEMPTY_INCOMPLETE_REASONS", f"incomplete_reasons={inc_reasons}")

    if manifest.get("write_errors_total", 0) != 0:
        res.fail("NONZERO_WRITE_ERRORS", f"Manifest write_errors_total={manifest.get('write_errors_total')}")
    if manifest.get("copy_errors_total", 0) != 0:
        res.fail("NONZERO_COPY_ERRORS", f"Manifest copy_errors_total={manifest.get('copy_errors_total')}")

    # 2. Exact 219 EA Inputs verification (never trust count alone — check exact names!)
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

    # Check ALL 17 catalog entries exist in manifest["files"]
    missing_catalog = sorted(set(DATASET_CATALOG.keys()) - set(entries_by_id.keys()))
    if missing_catalog:
        res.fail(
            "MISSING_CATALOG_DATASET_ENTRIES",
            f"Manifest files array omitted required catalog DatasetIDs: {missing_catalog}",
        )

    # 4. Independently derive mandatory datasets (NEVER trust entry["expected"] alone!)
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

    # 5. Check for unexpected / unlisted extra files in run_dir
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

    # 6. Pre-read RX_Manifest.json (DS-05d) so we know custom mtf_layout if any & validate it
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

    # 7. Verify PERF_AUDIT metadata & physical file (when is_tester)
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
            if not isinstance(src_b, int) or src_b <= 0 or src_b != dst_b:
                res.fail("PERF_AUDIT_BYTE_MISMATCH", f"perf_audit src_bytes={src_b}, dst_bytes={dst_b}")

    # 8. Stream-validate every expected/mandatory file + populate temporary SQLite DB
    csv_stats: Dict[str, StreamedCSVStats] = {}
    with tempfile.TemporaryDirectory(prefix="fam_contract_sqlite_") as tmp_dir:
        db_path = Path(tmp_dir) / "contract.sqlite3"
        conn = init_sqlite(db_path)
        try:
            for ds_id, cat in DATASET_CATALOG.items():
                if ds_id not in entries_by_id:
                    continue
                entry = entries_by_id[ds_id]
                is_expected = bool(entry.get("expected")) or (ds_id in mandatory_ids)
                fn = entry.get("filename", "")
                fpath = run_dir / fn if fn else None

                if not is_expected:
                    # Non-expected optional file must not have write errors
                    if entry.get("write_errors", 0) != 0:
                        res.fail("FILE_WRITE_ERRORS", f"{ds_id} has write_errors={entry.get('write_errors')}")
                    continue

                # Filename RunID binding check
                if cat["runid_mode"] == "exact" and run_id not in fn:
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

                # Row-counter internal consistency (RowsAttempted / RowsWritten / RowsFailed / data_rows)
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

                expected_cols = resolve_expected_columns(ds_id, rx_mtf_layout)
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
                )
                csv_stats[ds_id] = st

                # Actual streamed CSV row count MUST match Manifest rows_written & data_rows!
                expected_rows = r_wr if r_wr is not None else r_data
                if expected_rows is not None and st.row_count != expected_rows:
                    res.fail(
                        "ROW_COUNT_MISMATCH",
                        f"{ds_id} ({fn}): actual CSV rows={st.row_count} != manifest rows_written/data_rows={expected_rows}",
                    )
                if ds_id == "DS-09" and st.row_count == 0:
                    res.fail("EMPTY_PERF_AUDIT_CSV", f"{ds_id} ({fn}) has 0 data rows")

            # Cross-check RX_Manifest.json internal row counts & columns against actual CSVs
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

            # 9. SQLite Relational Joins & Step-Count Verification
            join_summary = verify_sqlite_joins(
                conn=conn,
                has_pos_open=("DS-06" in csv_stats),
                has_step_place=("DS-07" in csv_stats),
                has_s1_comp=("DS-06b" in csv_stats),
                trade_summary=manifest.get("trade_summary") if isinstance(manifest.get("trade_summary"), dict) else None,
                res=res,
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
    """Backward-compatible streaming + SQLite validator for pre-Phase-2.1 folders (e.g. test1/)."""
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
        "DS-09": "FAM_PerfAudit_*.csv",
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
        res.warn("LEGACY_NO_PERF_AUDIT", "No FAM_PerfAudit_*.csv in legacy folder (expected pre-Phase-2.1)")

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

            # Legacy consistency: DS-02 & DS-03 must share same RunId; DS-05a/b/c/d must share same RX RunID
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
    parser = argparse.ArgumentParser(description="FAM Phase 2.1.1 Hardened Dataset Contract Verifier")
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
