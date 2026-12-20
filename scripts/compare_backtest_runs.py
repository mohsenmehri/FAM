#!/usr/bin/env python3
"""
FAM A/B Backtest Equivalence Comparator (Phase 2.1.2 vs Phase 2.2)
==================================================================
Independently compares a baseline MT5 Strategy Tester run folder (e.g. Phase 2.1.2)
against a candidate run folder (e.g. Phase 2.2) to prove bit-exact / cell-exact
research and trading equivalence.

Key Guarantees:
  1. Records BOTH `Raw SHA256` (exact unmodified file bytes on disk) AND
     `Canonical SHA256` (normalized ONLY on explicitly enumerated run-identity
     metadata columns: `RunId` in DS-02/DS-03, `RunID` in DS-05a/DS-05b/DS-05c).
     ZERO research or trading columns are ever removed, rounded, or altered.
     For datasets with no RunID column (e.g. DS-06 PositionOpenDataset,
     DS-07 StepPlacementResearch), `Canonical SHA256` is strictly raw cell-exact
     (and `Raw SHA256` matches identically when bytes are identical).
  2. Streams every CSV pair row-by-row in O(1) RAM (safe for 12-year runs),
     verifying exact header column names/order, line endings, row counts,
     and exact cell-by-cell string equality across EVERY dataset:
     DivergenceCandidates (DS-02), GannSignal (DS-03), MarketEdge (DS-04),
     RX_Features (DS-05a), RX_Labels (DS-05b), RX_SetupLifecycleEvents (DS-05c),
     PositionOpenDataset (DS-06), StepPlacementResearch (DS-07),
     Step1_OutcomeComparison (DS-06b), Step1_OutcomeSummary (DS-06c),
     StepPlacementSummary (DS-06d), Step1_TopLossDiagnostics (DS-06e),
     and ProfileStatistics (DS-08).
  3. On ANY difference, reports the EXACT first mismatch:
     dataset_id, 1-based data row number, column name, baseline value,
     and candidate value (plus total differing rows and cells).
  4. Performs an explicit Trading & Research Domain Audit comparing:
     - Signal counts & DivergenceCandidates breakdown (Regular/Hidden, BUY/SELL, scales)
     - GannSignal count
     - Entry/exit times & prices
     - Exact count & chronological order of all 5 steps (Step1..Step5) per setup
     - Partial-fill / lifecycle event sequences & position/fill parity
     - TP / STOP / BE levels, outcomes, per-setup PnL, and total realized PnL
     - EA input settings parity (all 219 inputs in FAM_RunManifest)
  5. Prints a side-by-side informational Profiler (`PERF_AUDIT`) & Phase 2.2
     `div_stream_metrics` table (informational only; never relaxes equivalence).

Usage:
  python3 scripts/compare_backtest_runs.py <baseline_dir> <candidate_dir> [--json] [--verify-contracts]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from dataset_contract_schema import (  # noqa: E402
    CSV_COLUMN_V3_1_EXTENSIONS,
    CSV_COLUMN_V3_2_EXTENSIONS,
    CSV_COLUMN_V3_3_EXTENSIONS,
    CSV_COLUMN_V3_EXTENSIONS,
    DATASET_CATALOG,
    is_phase_2_3 as schema_is_phase_2_3,
    is_phase_2_3_1 as schema_is_phase_2_3_1,
    is_phase_2_3_2 as schema_is_phase_2_3_2,
    is_phase_2_3_3 as schema_is_phase_2_3_3,
    resolve_expected_columns,
)
from verify_dataset_contract import resolve_run_input, verify_phase_2_1_run  # noqa: E402

# Explicitly authorized run-identity metadata columns normalized ONLY for Canonical SHA256
# and cell-by-cell A/B comparison across two distinct RunIDs.
# ZERO trading, price, time, volume, indicator, or research columns are EVER listed here.
AUTHORIZED_RUN_ID_NORMALIZATION: Dict[str, Tuple[str, ...]] = {
    "DS-02": ("RunId",),
    "DS-03": ("RunId",),
    "DS-05a": ("RunID",),
    "DS-05b": ("RunID",),
    "DS-05c": ("RunID",),
    "DS-04": (),
    "DS-06": (),
    "DS-06b": (),
    "DS-06c": (),
    "DS-06d": (),
    "DS-06f": (),
    "DS-07": (),
    "DS-08": (),
    "DS-10": ("RunId",),
}

# Ordered list of all research & trading CSV datasets compared for A/B equivalence
# (DS-09 PERF_AUDIT is compared separately in the informational performance table).
EQUIVALENCE_CSV_DATASETS: Tuple[str, ...] = (
    "DS-02",
    "DS-03",
    "DS-05a",
    "DS-05b",
    "DS-05c",
    "DS-06",
    "DS-07",
    "DS-06b",
    "DS-06c",
    "DS-06d",
    "DS-06f",
    "DS-04",
    "DS-08",
    "DS-10",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def detect_line_endings(path: Path) -> str:
    crlf = 0
    lf_only = 0
    prev_cr = False
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            if prev_cr and chunk.startswith(b"\n"):
                crlf += 1
                chunk = chunk[1:]
            prev_cr = False
            i = 0
            n = len(chunk)
            while i < n:
                nl = chunk.find(b"\n", i)
                if nl == -1:
                    break
                if nl > 0 and chunk[nl - 1] == 13:
                    crlf += 1
                else:
                    lf_only += 1
                i = nl + 1
            if chunk.endswith(b"\r"):
                prev_cr = True
    if crlf > 0 and lf_only == 0:
        return "CRLF"
    if lf_only > 0 and crlf == 0:
        return "LF"
    if crlf == 0 and lf_only == 0:
        return "NONE"
    return "MIXED"


def load_run_manifest(run_dir: Path) -> Tuple[Path, Dict[str, Any]]:
    manifests = sorted(run_dir.glob("FAM_RunManifest_*.json"))
    if len(manifests) != 1:
        raise RuntimeError(
            f"Expected exactly 1 FAM_RunManifest_*.json in {run_dir}, found {len(manifests)}"
        )
    mf_path = manifests[0]
    data = json.loads(mf_path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise RuntimeError(f"Manifest {mf_path} is not a JSON object")
    return mf_path, data


def index_manifest_files(manifest: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for entry in manifest.get("files") or []:
        if isinstance(entry, dict) and entry.get("dataset_id"):
            out[str(entry["dataset_id"])] = entry
    return out


def _open_csv_rows(path: Path, delimiter: str):
    """Yield (header_tuple, sep_preamble, row_iterator) streaming in O(1) RAM."""
    csv.field_size_limit(min(sys.maxsize, 16 * 1024 * 1024))
    with path.open("rb") as fb:
        has_bom = fb.read(3).startswith(b"\xef\xbb\xbf")
    encoding = "utf-8-sig" if has_bom else "utf-8"
    fh = path.open("r", encoding=encoding, errors="strict", newline="")
    first_line = fh.readline()
    sep_preamble = ""
    if first_line.strip().lower().startswith("sep="):
        sep_preamble = first_line.strip()
        header_line = fh.readline()
    else:
        header_line = first_line
    header = tuple(next(csv.reader([header_line], delimiter=delimiter))) if header_line else ()
    reader = csv.reader(fh, delimiter=delimiter)
    return fh, has_bom, sep_preamble, header, reader


def _canonicalize_row(
    row: List[str],
    header: Tuple[str, ...],
    norm_indices: Tuple[int, ...],
    expected_run_token: Optional[str],
    placeholder: str,
) -> Tuple[List[str], Optional[str]]:
    """Normalize ONLY authorized RunID column(s) when value matches the run's own RunID."""
    if not norm_indices:
        return row, None
    out = list(row)
    for idx in norm_indices:
        if idx < len(out):
            val = out[idx]
            if expected_run_token and val != expected_run_token:
                return out, (
                    f"RunID column {header[idx]!r} value {val!r} != run token {expected_run_token!r} "
                    "(refusing to mask unexpected RunID mismatch)"
                )
            out[idx] = placeholder
    return out, None


def _hash_canonical_record(hasher: "hashlib._Hash", fields: Iterable[str]) -> None:
    # Length-prefixed unambiguous canonical record encoding (prevents delimiter/boundary collisions)
    first = True
    for cell in fields:
        if not first:
            hasher.update(b"\x1f")
        first = False
        b = cell.encode("utf-8")
        hasher.update(str(len(b)).encode("ascii"))
        hasher.update(b":")
        hasher.update(b)
    hasher.update(b"\x1e")


@dataclass
class DatasetComparison:
    dataset_id: str
    name: str
    status: str  # "MATCH", "MATCH_WITH_NOT_COMPARABLE", "DIFF", "BOTH_ABSENT", "MISSING_SIDE", "INTENTIONAL_PHASE_2_3_UPGRADE"
    baseline_file: Optional[str] = None
    candidate_file: Optional[str] = None
    baseline_bytes: int = 0
    candidate_bytes: int = 0
    raw_sha256_baseline: Optional[str] = None
    raw_sha256_candidate: Optional[str] = None
    raw_identical: bool = False
    canonical_sha256_baseline: Optional[str] = None
    canonical_sha256_candidate: Optional[str] = None
    canonical_identical: bool = False
    normalized_columns: List[str] = field(default_factory=list)
    line_ending_baseline: Optional[str] = None
    line_ending_candidate: Optional[str] = None
    line_ending_match: bool = True
    header_match: bool = True
    rows_baseline: int = 0
    rows_candidate: int = 0
    differing_rows: int = 0
    differing_cells: int = 0
    first_diff: Optional[Dict[str, Any]] = None
    not_comparable_fields: int = 0
    not_comparable_events: int = 0
    not_comparable_columns: List[str] = field(default_factory=list)
    not_comparable_details: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


PHASE_2_3_RX_LABEL_FIX_COLS: Tuple[str, ...] = (
    "HitTP1",
    "HitTP2",
    "HitTP3",
    "HitEMA200",
    "TP1Time",
    "TP2Time",
    "TP3Time",
    "EMA200Time",
    "CloseTime",
    "EventPath",
    "IsExternalClose",
)

# Narrower subset of DS-05b columns whose semantics changed between Phase 2.3.1 -> Phase 2.3.2
# (independent EMA200AtEntry vs EMA200DynamicTarget separation; TP1..TP5, CloseTime, IsExternalClose MUST match 100% strictly!)
PHASE_2_3_2_RX_LABEL_EMA200_FIX_COLS: Tuple[str, ...] = (
    "HitEMA200",
    "EMA200Time",
    "EMA200TouchPrice",
    "EventPath",
    "TouchPriceSource",
)

# Exact research-only columns updated in Phase 2.3.3 (First-Touch 3-definition semantics + exact-only CandidateID linkage;
# ALL trading columns — SetupID, PositionID, Step1..5 times, MaxStep, CloseTime, FinalEvent, FinalProfit, ClosePrice — remain 100% strictly compared!)
PHASE_2_3_3_RX_LABEL_FIX_COLS: Tuple[str, ...] = (
    "CandidateID",
    "HitTP1", "HitTP2", "HitTP3", "HitTP4", "HitTP5",
    "TP1Time", "TP2Time", "TP3Time", "TP4Time", "TP5Time",
    "TP1TouchPrice", "TP2TouchPrice", "TP3TouchPrice", "TP4TouchPrice", "TP5TouchPrice",
    "HitEMA200", "EMA200Time", "EMA200TouchPrice",
    "HitEMA200DynamicTarget", "EMA200DynamicTouchTime", "EMA200DynamicTouchPrice", "EMA200DynamicTouchSource",
    "EventPath", "TouchPriceSource",
)

# Datasets where Phase 2.3.3 replaced non-exact fallback CandidateID with strictly empty "" (exact-match only)
PHASE_2_3_3_CANDIDATE_ID_FIX_DATASETS = frozenset({"DS-03", "DS-05a", "DS-05b", "DS-06", "DS-07"})

# Strictly classified DS-05c event families for cross-phase shared-trading-event comparison:
# ONLY explicitly documented research-label events may differ across phases;
# EVERY shared trading event is strictly verified by order, time, step, price, SetupID, and PositionID!
DS05C_RESEARCH_LABEL_ONLY_EVENTS = frozenset({
    "TP1_TOUCH",
    "TP2_TOUCH",
    "TP3_TOUCH",
    "TP4_TOUCH",
    "TP5_TOUCH",
    "EMA200_TOUCH",
    "EMA200_ENTRY_TOUCH",
    "EMA200_DYNAMIC_TOUCH",
    "STEP2_PARTIAL_FILL",
    "STEP3_PARTIAL_FILL",
    "STEP4_PARTIAL_FILL",
    "STEP5_PARTIAL_FILL",
})
DS05C_OPEN_AND_REQUEST_EVENTS = frozenset({
    "STEP1_OPEN",
    "STEP2_OPEN",
    "STEP3_OPEN",
    "STEP4_OPEN",
    "STEP5_OPEN",
    "EXIT_REQUESTED",
})
DS05C_CLOSE_EVENTS = frozenset({
    "EXIT_COMPLETED",
    "BROKER_TP_CLOSE",
    "BROKER_SL_CLOSE",
    "EXTERNAL_CLOSE",
    "UNKNOWN_CLOSE",
    "CENSORED_EOT_OPEN",
})
DS05C_SHARED_TRADING_EVENTS = DS05C_OPEN_AND_REQUEST_EVENTS | DS05C_CLOSE_EVENTS


def _expected_additive_extension(ds_id: str, base_phase: str, cand_phase: str) -> Tuple[str, ...]:
    """Return exact authorized additive tail columns when upgrading from base_phase -> cand_phase."""
    b_cols = resolve_expected_columns(ds_id, contract_phase=base_phase)
    c_cols = resolve_expected_columns(ds_id, contract_phase=cand_phase)
    if len(c_cols) >= len(b_cols) and c_cols[: len(b_cols)] == b_cols:
        return c_cols[len(b_cols) :]
    return ()


def _phase_rank(contract_phase: str) -> int:
    p = (contract_phase or "").strip()
    if schema_is_phase_2_3_3(p):
        return 4
    if schema_is_phase_2_3_2(p):
        return 3
    if schema_is_phase_2_3_1(p):
        return 2
    if schema_is_phase_2_3(p):
        return 1
    return 0


def _is_absent_or_zero_price(val: str) -> bool:
    s = (val or "").strip()
    if not s:
        return True
    try:
        return float(s) <= 0.0
    except ValueError:
        return False


def _compare_ds05c_shared_trading_events(
    hdr_b: Tuple[str, ...],
    rdr_b: Iterable[List[str]],
    hdr_c: Tuple[str, ...],
    rdr_c: Iterable[List[str]],
    base_phase: str,
    cand_phase: str,
    comp: DatasetComparison,
) -> DatasetComparison:
    """Strictly compare ALL valid shared trading event fields in DS-05c across phases (NEVER silently strip valid exit fields!).

    Rules (Phase 2.3.2 P2 — Honest Cross-Phase Comparator):
    - Open & exit-request trading events (STEP1..5_OPEN, EXIT_REQUESTED): compare EVERY field strictly.
    - Close events:
        * SetupID and Step are ALWAYS compared strictly.
        * PositionID is compared strictly when present in both phases; if absent in baseline (v2.2), recorded as NOT_COMPARABLE.
        * EventPrice: if baseline has a valid positive price (> 0.0, e.g. EXIT_COMPLETED in v2.2 or any close in v2.3+),
          compare strictly! Exclude ONLY when baseline price is genuinely absent/invalid ("" or <= 0.0, e.g. v2.2 EXTERNAL_CLOSE 0.00),
          recording explicit NOT_COMPARABLE status and exact field count.
        * EventTime: if baseline is v2.2 EXTERNAL_CLOSE (which logged detection-tick TimeCurrent() rather than broker DEAL_TIME)
          or baseline EventTime is empty, record EventTime as NOT_COMPARABLE when differing; for EXIT_COMPLETED, CENSORED_EOT_OPEN,
          and all v2.3+ close events, compare EventTime strictly!
        * EventName: if baseline is v2.2 EXTERNAL_CLOSE (which conflated broker TP/SL/manual closes) or v2.3 EXTERNAL_CLOSE -> v2.3.1+ UNKNOWN_CLOSE,
          record EventName as NOT_COMPARABLE when taxonomy differs; for EXIT_COMPLETED and CENSORED_EOT_OPEN, compare strictly!
    - Whenever ANY field is NOT_COMPARABLE, status MUST be "MATCH_WITH_NOT_COMPARABLE" (never plain "MATCH" / "100% EQUIVALENT").
    """
    exp_ext = _expected_additive_extension("DS-05c", base_phase, cand_phase)
    if hdr_c != hdr_b + exp_ext:
        comp.header_match = False
        comp.status = "DIFF"
        comp.first_diff = {
            "row": 0,
            "column": "<HEADER>",
            "baseline_value": str(hdr_b),
            "candidate_value": str(hdr_c),
        }
        return comp

    ci_b = {c: i for i, c in enumerate(hdr_b)}
    ci_c = {c: i for i, c in enumerate(hdr_c)}
    both_v23_plus = schema_is_phase_2_3(base_phase) and schema_is_phase_2_3(cand_phase)
    have_pos_both = ("PositionID" in ci_b) and ("PositionID" in ci_c)

    def _extract_raw_trading_events(
        rdr: Iterable[List[str]], ci: Dict[str, int], side_label: str
    ) -> Tuple[int, List[Tuple[str, str, str, str, str, str]], Optional[Dict[str, Any]]]:
        total = 0
        evts: List[Tuple[str, str, str, str, str, str]] = []
        unknown_err: Optional[Dict[str, Any]] = None
        for rno, row in enumerate(rdr, start=1):
            total += 1
            en = row[ci["EventName"]].strip() if "EventName" in ci and ci["EventName"] < len(row) else ""
            if en in DS05C_RESEARCH_LABEL_ONLY_EVENTS:
                continue
            if en not in DS05C_SHARED_TRADING_EVENTS:
                if unknown_err is None:
                    unknown_err = {
                        "row": rno,
                        "column": "EventName",
                        "baseline_value": en if side_label == "baseline" else "<KNOWN_EVENT>",
                        "candidate_value": en if side_label == "candidate" else "<KNOWN_EVENT>",
                    }
                continue
            sid = row[ci["SetupID"]].strip() if ci["SetupID"] < len(row) else ""
            step = row[ci["Step"]].strip() if ci["Step"] < len(row) else ""
            et = row[ci["EventTime"]].strip() if ci["EventTime"] < len(row) else ""
            ep = row[ci["EventPrice"]].strip() if ci["EventPrice"] < len(row) else ""
            pid = row[ci["PositionID"]].strip() if "PositionID" in ci and ci["PositionID"] < len(row) else ""
            evts.append((sid, step, en, et, ep, pid))
        return total, evts, unknown_err

    n_b, raw_b, unk_b = _extract_raw_trading_events(rdr_b, ci_b, "baseline")
    n_c, raw_c, unk_c = _extract_raw_trading_events(rdr_c, ci_c, "candidate")
    comp.rows_baseline = n_b
    comp.rows_candidate = n_c
    comp.header_match = True

    if unk_b or unk_c:
        comp.status = "DIFF"
        comp.differing_rows = 1
        comp.differing_cells = 1
        comp.first_diff = unk_b or unk_c
        return comp

    hb = hashlib.sha256()
    hc = hashlib.sha256()
    cols_lbl = ("SetupID", "Step", "EventName", "EventTime", "EventPrice", "PositionID")
    diff_rows = 0
    diff_cells = 0
    nc_fields = 0
    nc_events = 0
    nc_cols_seen: set = set()
    nc_details: List[Dict[str, Any]] = []

    def _record_nc(row_idx: int, setup_id: str, fld: str, vb: str, vc: str, reason: str) -> None:
        nonlocal nc_fields
        nc_fields += 1
        nc_cols_seen.add(fld)
        if len(nc_details) < 50:
            nc_details.append({
                "status": "NOT_COMPARABLE",
                "row": row_idx,
                "setup_id": setup_id,
                "field": fld,
                "baseline_value": vb,
                "candidate_value": vc,
                "reason": reason,
            })

    for idx, (tb, tc) in enumerate(itertools.zip_longest(raw_b, raw_c, fillvalue=None), start=1):
        if tb is None or tc is None:
            diff_rows += 1
            diff_cells += 1
            if tb is not None:
                _hash_canonical_record(hb, tb)
            if tc is not None:
                _hash_canonical_record(hc, tc)
            if comp.first_diff is None:
                comp.first_diff = {
                    "row": idx,
                    "column": "<SHARED_TRADING_EVENT_COUNT>",
                    "baseline_value": "<EOF>" if tb is None else str(tb),
                    "candidate_value": "<EOF>" if tc is None else str(tc),
                }
            continue

        sid_b, step_b, en_b, et_b, ep_b, pid_b = tb
        sid_c, step_c, en_c, et_c, ep_c, pid_c = tc
        is_close_pair = (en_b in DS05C_CLOSE_EVENTS) and (en_c in DS05C_CLOSE_EVENTS)
        event_had_nc = False

        # Determine per-field comparability strictly (ONLY genuinely invalid/absent baseline fields are NOT_COMPARABLE)
        can_b: List[str] = [sid_b, step_b]
        can_c: List[str] = [sid_c, step_c]

        # EventName
        if is_close_pair and not both_v23_plus and en_b == "EXTERNAL_CLOSE" and en_c in ("BROKER_TP_CLOSE", "BROKER_SL_CLOSE", "EXTERNAL_CLOSE", "UNKNOWN_CLOSE"):
            if en_b != en_c:
                _record_nc(idx, sid_b, "EventName", en_b, en_c, "baseline_v2_2_conflated_external_close_taxonomy")
                event_had_nc = True
                can_b.append("<NOT_COMPARABLE:EventName>")
                can_c.append("<NOT_COMPARABLE:EventName>")
            else:
                can_b.append(en_b)
                can_c.append(en_c)
        elif is_close_pair and both_v23_plus and en_b == "EXTERNAL_CLOSE" and en_c == "UNKNOWN_CLOSE":
            _record_nc(idx, sid_b, "EventName", en_b, en_c, "baseline_v2_3_external_close_refined_to_unknown_close")
            event_had_nc = True
            can_b.append("<NOT_COMPARABLE:EventName>")
            can_c.append("<NOT_COMPARABLE:EventName>")
        else:
            can_b.append(en_b)
            can_c.append(en_c)

        # EventTime
        if is_close_pair and not both_v23_plus and (en_b == "EXTERNAL_CLOSE" or not et_b):
            if et_b != et_c:
                _record_nc(idx, sid_b, "EventTime", et_b, et_c, "baseline_v2_2_external_close_uses_detection_time_not_broker_deal_time")
                event_had_nc = True
                can_b.append("<NOT_COMPARABLE:EventTime>")
                can_c.append("<NOT_COMPARABLE:EventTime>")
            else:
                can_b.append(et_b)
                can_c.append(et_c)
        else:
            can_b.append(et_b)
            can_c.append(et_c)

        # EventPrice
        if is_close_pair and not both_v23_plus and _is_absent_or_zero_price(ep_b):
            _record_nc(idx, sid_b, "EventPrice", ep_b, ep_c, "baseline_close_price_absent_or_zero")
            event_had_nc = True
            can_b.append("<NOT_COMPARABLE:EventPrice>")
            can_c.append("<NOT_COMPARABLE:EventPrice>")
        else:
            can_b.append(ep_b)
            can_c.append(ep_c)

        # PositionID
        if have_pos_both:
            can_b.append(pid_b)
            can_c.append(pid_c)
        else:
            # Absent in v2.2 baseline schema (added in Phase 2.3)
            if "PositionID" in ci_c:
                _record_nc(idx, sid_b, "PositionID", "<ABSENT_IN_BASELINE>", pid_c, "column_absent_in_baseline_schema")
                event_had_nc = True
            can_b.append("<NOT_COMPARABLE:PositionID>")
            can_c.append("<NOT_COMPARABLE:PositionID>")

        if event_had_nc:
            nc_events += 1

        _hash_canonical_record(hb, can_b)
        _hash_canonical_record(hc, can_c)

        if can_b != can_c:
            diff_rows += 1
            for ci_k, (vb, vc) in enumerate(zip(can_b, can_c)):
                if vb != vc:
                    diff_cells += 1
                    if comp.first_diff is None:
                        comp.first_diff = {
                            "row": idx,
                            "column": cols_lbl[ci_k],
                            "baseline_value": vb,
                            "candidate_value": vc,
                        }

    comp.canonical_sha256_baseline = hb.hexdigest()
    comp.canonical_sha256_candidate = hc.hexdigest()
    comp.differing_rows = diff_rows
    comp.differing_cells = diff_cells
    comp.not_comparable_fields = nc_fields
    comp.not_comparable_events = nc_events
    comp.not_comparable_columns = sorted(nc_cols_seen)
    comp.not_comparable_details = nc_details
    comp.canonical_identical = (diff_rows == 0 and comp.canonical_sha256_baseline == comp.canonical_sha256_candidate)

    if comp.canonical_identical:
        if nc_fields > 0:
            comp.status = "MATCH_WITH_NOT_COMPARABLE"
            comp.notes.append(
                f"DS-05c comparable trading fields matched ({len(raw_b)}/{len(raw_c)} shared events), "
                f"with {nc_fields} field(s) across {nc_events} event(s) explicitly marked NOT_COMPARABLE "
                f"(columns={sorted(nc_cols_seen)}); NOT a 100% full-field match."
            )
        else:
            comp.status = "MATCH"
            comp.notes.append(
                f"Strict DS-05c shared trading event verification PASSED: {len(raw_b)}/{len(raw_c)} shared trading events "
                f"matched 100% by order/SetupID/Step/EventName/EventTime/EventPrice/PositionID (0 NOT_COMPARABLE fields; "
                f"total rows base={n_b}, cand={n_c} incl. research-only touch/partial events)"
            )
    else:
        comp.status = "DIFF"
        comp.notes.append(
            f"Strict DS-05c shared trading event verification FAILED: {diff_rows} differing trading events "
            f"(base_trading={len(raw_b)}, cand_trading={len(raw_c)}, not_comparable_fields={nc_fields})"
        )
    return comp


def compare_csv_pair(
    ds_id: str,
    base_path: Optional[Path],
    cand_path: Optional[Path],
    base_run_id: str,
    cand_run_id: str,
    cross_phase_23: bool = False,
    base_phase: str = "",
    cand_phase: str = "",
) -> DatasetComparison:
    cat = DATASET_CATALOG[ds_id]
    comp = DatasetComparison(
        dataset_id=ds_id,
        name=cat["name"],
        status="BOTH_ABSENT",
        normalized_columns=list(AUTHORIZED_RUN_ID_NORMALIZATION.get(ds_id, ())),
    )
    if base_path is None and cand_path is None:
        return comp
    if base_path is None and cand_path is not None and cross_phase_23 and ds_id == "DS-10" and schema_is_phase_2_3_3(cand_phase) and not schema_is_phase_2_3_3(base_phase):
        comp.status = "INTENTIONAL_PHASE_2_3_UPGRADE"
        comp.candidate_file = cand_path.name
        comp.candidate_bytes = cand_path.stat().st_size
        comp.raw_sha256_candidate = sha256_file(cand_path)
        comp.line_ending_candidate = detect_line_endings(cand_path)
        fh_c, _, _, _, rdr_c = _open_csv_rows(cand_path, cat["delimiter"])
        try:
            comp.rows_candidate = sum(1 for _ in rdr_c)
        finally:
            fh_c.close()
        comp.notes.append(
            f"New Phase 2.3.3 dataset DS-10 TradingDivergenceSignals ({base_phase}->{cand_phase}, candidate_rows={comp.rows_candidate})"
        )
        return comp
    if base_path is None or cand_path is None:
        comp.status = "MISSING_SIDE"
        comp.baseline_file = base_path.name if base_path else None
        comp.candidate_file = cand_path.name if cand_path else None
        comp.first_diff = {
            "row": 0,
            "column": "<FILE_PRESENCE>",
            "baseline_value": comp.baseline_file or "<MISSING>",
            "candidate_value": comp.candidate_file or "<MISSING>",
        }
        return comp

    comp.baseline_file = base_path.name
    comp.candidate_file = cand_path.name
    comp.baseline_bytes = base_path.stat().st_size
    comp.candidate_bytes = cand_path.stat().st_size
    comp.raw_sha256_baseline = sha256_file(base_path)
    comp.raw_sha256_candidate = sha256_file(cand_path)
    comp.raw_identical = (comp.raw_sha256_baseline == comp.raw_sha256_candidate)
    comp.line_ending_baseline = detect_line_endings(base_path)
    comp.line_ending_candidate = detect_line_endings(cand_path)
    comp.line_ending_match = (comp.line_ending_baseline == comp.line_ending_candidate)

    delimiter = cat["delimiter"]
    norm_cols = AUTHORIZED_RUN_ID_NORMALIZATION.get(ds_id, ())
    if cat["runid_mode"] == "rx_prefix":
        base_tok = f"RX_{base_run_id}"
        cand_tok = f"RX_{cand_run_id}"
        placeholder = "<RX_RUN_ID>"
    elif cat["runid_mode"] == "exact":
        base_tok = base_run_id
        cand_tok = cand_run_id
        placeholder = "<RUN_ID>"
    else:
        base_tok = None
        cand_tok = None
        placeholder = ""

    fh_b, bom_b, sep_b, hdr_b, rdr_b = _open_csv_rows(base_path, delimiter)
    fh_c, bom_c, sep_c, hdr_c, rdr_c = _open_csv_rows(cand_path, delimiter)
    try:
        if bom_b != bom_c:
            comp.notes.append(f"BOM differs: baseline={bom_b} candidate={bom_c}")
        if sep_b != sep_c:
            comp.notes.append(f"sep= preamble differs: baseline={sep_b!r} candidate={sep_c!r}")
        if not comp.line_ending_match:
            comp.notes.append(
                f"Line endings differ: baseline={comp.line_ending_baseline} candidate={comp.line_ending_candidate}"
            )

        if cross_phase_23 and ds_id == "DS-05c":
            return _compare_ds05c_shared_trading_events(
                hdr_b, rdr_b, hdr_c, rdr_c, base_phase, cand_phase, comp
            )

        if cross_phase_23 and ds_id == "DS-04":
            comp.rows_baseline = sum(1 for _ in rdr_b)
            comp.rows_candidate = sum(1 for _ in rdr_c)
            comp.header_match = (hdr_b == hdr_c)
            comp.status = "INTENTIONAL_PHASE_2_3_UPGRADE"
            comp.notes.append(
                f"Intentional MarketEdge research schema upgrade ({base_phase}->{cand_phase}, baseline_rows={comp.rows_baseline}, candidate_rows={comp.rows_candidate})"
            )
            return comp

        # Cross-phase additive column projection (2.2->2.3/2.3.1/2.3.2, 2.3->2.3.1/2.3.2, 2.3.1->2.3.2):
        # Compare all shared comparable columns cell-by-cell while verifying candidate only appended exact authorized columns,
        # and explicitly tracking any non-comparable columns with exact NOT_COMPARABLE field counts.
        expected_ext = (
            _expected_additive_extension(ds_id, base_phase, cand_phase)
            if cross_phase_23
            else ()
        )
        proj_b_idx: Optional[Tuple[int, ...]] = None
        proj_c_idx: Optional[Tuple[int, ...]] = None
        proj_hdr: Tuple[str, ...] = hdr_b
        skip_cols: set = set()
        if cross_phase_23 and (hdr_c == hdr_b + expected_ext):
            if ds_id == "DS-05b":
                if _phase_rank(base_phase) == 3 and _phase_rank(cand_phase) == 4:
                    # 2.3.2 -> 2.3.3: First-Touch 3-definition & exact-only CandidateID research columns are NOT_COMPARABLE;
                    # ALL trading columns (MaxStep, Step2..5Time, CloseTime, FinalEvent, FinalProfit, ClosePrice) compared strictly!
                    skip_cols = set(c for c in PHASE_2_3_3_RX_LABEL_FIX_COLS if c in hdr_b)
                elif _phase_rank(base_phase) == 2 and _phase_rank(cand_phase) == 3:
                    # 2.3.1 -> 2.3.2: ONLY EMA200 semantic-separation columns are non-comparable; TP1..TP5, CloseTime, IsExternalClose compared strictly!
                    skip_cols = set(c for c in PHASE_2_3_2_RX_LABEL_EMA200_FIX_COLS if c in hdr_b)
                else:
                    skip_cols = set(c for c in PHASE_2_3_RX_LABEL_FIX_COLS if c in hdr_b)
                    if _phase_rank(cand_phase) >= 4 and "CandidateID" in hdr_b:
                        skip_cols.add("CandidateID")
            elif (
                _phase_rank(base_phase) in (1, 2, 3)
                and _phase_rank(cand_phase) >= 4
                and ds_id in PHASE_2_3_3_CANDIDATE_ID_FIX_DATASETS
                and "CandidateID" in hdr_b
            ):
                # 2.3..2.3.2 -> 2.3.3: non-exact fallback CandidateID replaced with empty "" (exact-match only)
                skip_cols = {"CandidateID"}
            if expected_ext or skip_cols:
                proj_b_idx = tuple(i for i, c in enumerate(hdr_b) if c not in skip_cols)
                proj_c_idx = tuple(i for i, c in enumerate(hdr_b) if c not in skip_cols)
                proj_hdr = tuple(hdr_b[i] for i in proj_b_idx)
                comp.notes.append(
                    f"Cross-phase projection ({base_phase}->{cand_phase}): verified exact +{len(expected_ext)} additive columns"
                    + (f" and marked {len(skip_cols)} research-label columns NOT_COMPARABLE ({sorted(skip_cols)})" if skip_cols else "")
                )

        hb = hashlib.sha256()
        hc = hashlib.sha256()
        _hash_canonical_record(hb, proj_hdr if proj_b_idx is not None else hdr_b)
        _hash_canonical_record(hc, proj_hdr if proj_c_idx is not None else hdr_c)

        if proj_b_idx is None and hdr_b != hdr_c:
            comp.header_match = False
            for idx, (cb, cc) in enumerate(itertools.zip_longest(hdr_b, hdr_c, fillvalue="<MISSING_COL>")):
                if cb != cc:
                    comp.first_diff = {
                        "row": 0,
                        "column": f"<HEADER[{idx}]>",
                        "baseline_value": cb,
                        "candidate_value": cc,
                    }
                    break

        norm_idx_b = tuple(hdr_b.index(c) for c in norm_cols if c in hdr_b)
        norm_idx_c = tuple(hdr_c.index(c) for c in norm_cols if c in hdr_c)

        row_no = 0
        for rb, rc in itertools.zip_longest(rdr_b, rdr_c, fillvalue=None):
            row_no += 1
            if rb is not None:
                comp.rows_baseline += 1
                nb, err_b = _canonicalize_row(rb, hdr_b, norm_idx_b, base_tok, placeholder)
                if proj_b_idx is not None:
                    nb = [nb[i] if i < len(nb) else "" for i in proj_b_idx]
                _hash_canonical_record(hb, nb)
                if err_b and comp.first_diff is None:
                    comp.first_diff = {
                        "row": row_no,
                        "column": norm_cols[0] if norm_cols else "<RUN_ID>",
                        "baseline_value": err_b,
                        "candidate_value": "",
                    }
                    comp.differing_rows += 1
                    comp.differing_cells += 1
            else:
                nb = None

            if rc is not None:
                comp.rows_candidate += 1
                nc, err_c = _canonicalize_row(rc, hdr_c, norm_idx_c, cand_tok, placeholder)
                if proj_c_idx is not None:
                    nc = [nc[i] if i < len(nc) else "" for i in proj_c_idx]
                _hash_canonical_record(hc, nc)
                if err_c and comp.first_diff is None:
                    comp.first_diff = {
                        "row": row_no,
                        "column": norm_cols[0] if norm_cols else "<RUN_ID>",
                        "baseline_value": "",
                        "candidate_value": err_c,
                    }
                    comp.differing_rows += 1
                    comp.differing_cells += 1
            else:
                nc = None

            if nb is None or nc is None:
                comp.differing_rows += 1
                comp.differing_cells += 1
                if comp.first_diff is None:
                    comp.first_diff = {
                        "row": row_no,
                        "column": "<ROW_COUNT>",
                        "baseline_value": "<EOF>" if nb is None else f"<ROW_PRESENT len={len(nb)}>",
                        "candidate_value": "<EOF>" if nc is None else f"<ROW_PRESENT len={len(nc)}>",
                    }
                continue

            if nb != nc:
                comp.differing_rows += 1
                row_diffs = 0
                hdr_for_diff = proj_hdr if proj_b_idx is not None else hdr_b
                for col_i, (vb, vc) in enumerate(itertools.zip_longest(nb, nc, fillvalue="<MISSING_CELL>")):
                    if vb != vc:
                        row_diffs += 1
                        if comp.first_diff is None:
                            col_name = (
                                hdr_for_diff[col_i]
                                if col_i < len(hdr_for_diff)
                                else (hdr_c[col_i] if col_i < len(hdr_c) else f"col[{col_i}]")
                            )
                            comp.first_diff = {
                                "row": row_no,
                                "column": col_name,
                                "baseline_value": vb,
                                "candidate_value": vc,
                            }
                comp.differing_cells += row_diffs

        comp.canonical_sha256_baseline = hb.hexdigest()
        comp.canonical_sha256_candidate = hc.hexdigest()
        comp.canonical_identical = (
            comp.canonical_sha256_baseline == comp.canonical_sha256_candidate
            and comp.header_match
            and comp.differing_rows == 0
            and comp.rows_baseline == comp.rows_candidate
        )
        if skip_cols and comp.rows_baseline > 0:
            comp.not_comparable_columns = sorted(skip_cols)
            comp.not_comparable_events = comp.rows_baseline
            comp.not_comparable_fields = len(skip_cols) * comp.rows_baseline
            comp.not_comparable_details = [
                {
                    "status": "NOT_COMPARABLE",
                    "field": col,
                    "rows_affected": comp.rows_baseline,
                    "reason": f"documented_cross_phase_research_label_change_{base_phase}_to_{cand_phase}",
                }
                for col in comp.not_comparable_columns
            ]
        # Strict verdict: canonical match + exact line endings + exact BOM/sep preamble
        if comp.canonical_identical and comp.line_ending_match and bom_b == bom_c and sep_b == sep_c:
            comp.status = "MATCH_WITH_NOT_COMPARABLE" if comp.not_comparable_fields > 0 else "MATCH"
        else:
            comp.status = "DIFF"
            if comp.first_diff is None and not comp.line_ending_match:
                comp.first_diff = {
                    "row": 0,
                    "column": "<LINE_ENDING>",
                    "baseline_value": comp.line_ending_baseline,
                    "candidate_value": comp.line_ending_candidate,
                }
            elif comp.first_diff is None and (bom_b != bom_c or sep_b != sep_c):
                comp.first_diff = {
                    "row": 0,
                    "column": "<CSV_PREAMBLE>",
                    "baseline_value": f"bom={bom_b}, sep={sep_b!r}",
                    "candidate_value": f"bom={bom_c}, sep={sep_c!r}",
                }
    finally:
        fh_b.close()
        fh_c.close()

    return comp


def extract_domain_summary(
    run_dir: Path,
    manifest: Dict[str, Any],
    files_by_id: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute exact domain-level research & trading audit summary from disk CSVs + manifest."""
    summary: Dict[str, Any] = {
        "symbol": manifest.get("symbol"),
        "timeframe": manifest.get("timeframe"),
        "contract_phase": manifest.get("contract_phase"),
        "divergence_candidates": {"rows": 0, "by_pattern": {}, "by_side": {}, "by_scale": {}},
        "gann_signals": {"rows": 0},
        "trade_summary_manifest": manifest.get("trade_summary") or {},
        "setups": {
            "count": 0,
            "outcomes": {},
            "total_final_profit": 0.0,
            "step_counts": {f"step{i}": 0 for i in range(1, 6)},
            "step_sequence_sha256": None,
            "lifecycle_event_counts": {},
            "lifecycle_sequence_sha256": None,
            "per_setup_pnl_sha256": None,
            "partial_fill_events": 0,
        },
    }

    def _path_for(ds_id: str) -> Optional[Path]:
        ent = files_by_id.get(ds_id)
        if not ent or not ent.get("filename"):
            return None
        p = run_dir / ent["filename"]
        return p if p.is_file() else None

    # DS-02 DivergenceCandidates breakdown
    p_div = _path_for("DS-02")
    if p_div is not None:
        fh, _, _, hdr, rdr = _open_csv_rows(p_div, DATASET_CATALOG["DS-02"]["delimiter"])
        try:
            ci = {c: i for i, c in enumerate(hdr)}
            pat_i, side_i, scale_i = ci.get("PatternType"), ci.get("Side"), ci.get("PivotScale")
            by_pat: Dict[str, int] = {}
            by_side: Dict[str, int] = {}
            by_scale: Dict[str, int] = {}
            n = 0
            for row in rdr:
                n += 1
                if pat_i is not None and pat_i < len(row):
                    by_pat[row[pat_i]] = by_pat.get(row[pat_i], 0) + 1
                if side_i is not None and side_i < len(row):
                    by_side[row[side_i]] = by_side.get(row[side_i], 0) + 1
                if scale_i is not None and scale_i < len(row):
                    by_scale[row[scale_i]] = by_scale.get(row[scale_i], 0) + 1
            summary["divergence_candidates"] = {
                "rows": n,
                "by_pattern": dict(sorted(by_pat.items())),
                "by_side": dict(sorted(by_side.items())),
                "by_scale": dict(sorted(by_scale.items())),
            }
        finally:
            fh.close()

    # DS-03 GannSignal count
    p_gann = _path_for("DS-03")
    if p_gann is not None:
        fh, _, _, _hdr, rdr = _open_csv_rows(p_gann, DATASET_CATALOG["DS-03"]["delimiter"])
        try:
            summary["gann_signals"]["rows"] = sum(1 for _ in rdr)
        finally:
            fh.close()

    # DS-05b RX_Labels: per-setup entry/exit time, MaxStep, TP/STOP outcome, per-setup PnL & total PnL
    p_lbl = _path_for("DS-05b")
    if p_lbl is not None:
        fh, _, _, hdr, rdr = _open_csv_rows(p_lbl, DATASET_CATALOG["DS-05b"]["delimiter"])
        try:
            ci = {c: i for i, c in enumerate(hdr)}
            h_pnl = hashlib.sha256()
            h_trade = hashlib.sha256()
            outcomes: Dict[str, int] = {}
            total_pnl = 0.0
            cnt = 0
            key_cols = (
                "SetupID",
                "PositionID",
                "Step1FillTime",
                "CloseTime",
                "MaxStep",
                "Step2Time",
                "Step3Time",
                "Step4Time",
                "Step5Time",
                "FinalEvent",
                "EventPath",
                "FinalProfit",
                "IsCensored",
            )
            trade_key_cols = (
                "SetupID",
                "PositionID",
                "Step1FillTime",
                "MaxStep",
                "Step2Time",
                "Step3Time",
                "Step4Time",
                "Step5Time",
                "FinalEvent",
                "FinalProfit",
                "IsCensored",
            )
            key_idx = [ci[c] for c in key_cols if c in ci]
            trade_key_idx = [ci[c] for c in trade_key_cols if c in ci]
            ev_i = ci.get("FinalEvent")
            pr_i = ci.get("FinalProfit")
            cens_i = ci.get("IsCensored")
            for row in rdr:
                cnt += 1
                _hash_canonical_record(h_pnl, (row[i] if i < len(row) else "" for i in key_idx))
                _hash_canonical_record(h_trade, (row[i] if i < len(row) else "" for i in trade_key_idx))
                ev = row[ev_i].strip() if ev_i is not None and ev_i < len(row) else ""
                outcomes[ev] = outcomes.get(ev, 0) + 1
                is_cens = (
                    row[cens_i].strip().lower() in ("1", "true", "yes")
                    if cens_i is not None and cens_i < len(row)
                    else False
                )
                if not is_cens and "EOT_OPEN" not in ev.upper() and pr_i is not None and pr_i < len(row):
                    try:
                        total_pnl += float(row[pr_i].strip())
                    except ValueError:
                        pass
            summary["setups"]["count"] = cnt
            summary["setups"]["outcomes"] = dict(sorted(outcomes.items()))
            summary["setups"]["total_final_profit"] = round(total_pnl, 6)
            summary["setups"]["per_setup_pnl_sha256"] = h_pnl.hexdigest()
            summary["setups"]["per_setup_trade_sha256"] = h_trade.hexdigest()
        finally:
            fh.close()

    # DS-06 PositionOpenDataset: exact count & order of Step1..Step5, entry time/price, TP/STOP, position PnL
    p_po = _path_for("DS-06")
    if p_po is not None:
        fh, _, _, hdr, rdr = _open_csv_rows(p_po, DATASET_CATALOG["DS-06"]["delimiter"])
        try:
            ci = {c: i for i, c in enumerate(hdr)}
            h_steps = hashlib.sha256()
            step_cols = (
                "RecordID",
                "SetupID",
                "PositionID",
                "StepNo",
                "OpenTime",
                "Signal",
                "FillPrice",
                "PlannedEntryLevel",
                "DollarStopUSD",
                "TP1",
                "TP2",
                "TP3",
                "TP4",
                "TP5",
                "ActualBasketBE",
                "SetupFinalEvent",
                "SetupMaxStep",
                "SetupFinalProfit",
                "PositionRealizedProfit",
            )
            step_idx = [ci[c] for c in step_cols if c in ci]
            st_i = ci.get("StepNo")
            step_counts = {f"step{i}": 0 for i in range(1, 6)}
            for row in rdr:
                _hash_canonical_record(h_steps, (row[i] if i < len(row) else "" for i in step_idx))
                if st_i is not None and st_i < len(row):
                    k = f"step{row[st_i].strip()}"
                    if k in step_counts:
                        step_counts[k] += 1
            summary["setups"]["step_counts"] = step_counts
            summary["setups"]["step_sequence_sha256"] = h_steps.hexdigest()
        finally:
            fh.close()

    # DS-05c RX_SetupLifecycleEvents: exact lifecycle event sequence, exit prices/times, partial fills
    p_ev = _path_for("DS-05c")
    if p_ev is not None:
        fh, _, _, hdr, rdr = _open_csv_rows(p_ev, DATASET_CATALOG["DS-05c"]["delimiter"])
        try:
            ci = {c: i for i, c in enumerate(hdr)}
            h_lc = hashlib.sha256()
            lc_cols = ("SetupID", "Sequence", "EventName", "EventTime", "EventPrice", "Step", "Source")
            lc_idx = [ci[c] for c in lc_cols if c in ci]
            en_i = ci.get("EventName")
            ev_counts: Dict[str, int] = {}
            partial_cnt = 0
            for row in rdr:
                _hash_canonical_record(h_lc, (row[i] if i < len(row) else "" for i in lc_idx))
                if en_i is not None and en_i < len(row):
                    en = row[en_i].strip()
                    ev_counts[en] = ev_counts.get(en, 0) + 1
                    if "PARTIAL" in en.upper():
                        partial_cnt += 1
            summary["setups"]["lifecycle_event_counts"] = dict(sorted(ev_counts.items()))
            summary["setups"]["lifecycle_sequence_sha256"] = h_lc.hexdigest()
            summary["setups"]["partial_fill_events"] = partial_cnt
        finally:
            fh.close()

    return summary


def load_perf_audit(run_dir: Path, files_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Read DS-09 PERF_AUDIT CSV for side-by-side informational comparison."""
    out: Dict[str, Any] = {"functions": {}, "ops": {}, "counters": {}}
    ent = files_by_id.get("DS-09")
    if not ent or not ent.get("filename"):
        return out
    p = run_dir / ent["filename"]
    if not p.is_file():
        return out
    fh, _, _, hdr, rdr = _open_csv_rows(p, ",")
    try:
        ci = {c: i for i, c in enumerate(hdr)}
        for row in rdr:
            if len(row) < 6:
                continue
            rt = row[ci["record_type"]].strip()
            nm = row[ci["name"]].strip()
            if rt == "FUNCTION":
                out["functions"][nm] = {
                    "calls": int(row[ci["calls"]]),
                    "total_us": int(row[ci["total_us"]]),
                    "avg_us": float(row[ci["avg_us"]]),
                    "max_us": int(row[ci["max_us"]]),
                }
            elif rt == "OP":
                out["ops"][nm] = int(row[ci["calls"]])
            elif rt == "COUNTER":
                out["counters"][nm] = int(row[ci["calls"]])
    finally:
        fh.close()
    return out


def compare_inputs(base_mf: Dict[str, Any], cand_mf: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    bi = base_mf.get("inputs") or {}
    ci = cand_mf.get("inputs") or {}
    diffs: List[Dict[str, Any]] = []
    for k in sorted(set(bi.keys()) | set(ci.keys())):
        if bi.get(k) != ci.get(k):
            diffs.append({"input": k, "baseline": bi.get(k), "candidate": ci.get(k)})
    return (len(diffs) == 0), diffs


COMPARABLE_TEST_CONDITION_KEYS: Tuple[str, ...] = (
    "symbol",
    "timeframe",
    "digits",
    "point",
    "first_processed_bar",
    "last_processed_bar",
    "bars_processed",
    "initial_deposit",
    "account_currency",
    "tester_mode",
    "is_tester",
    "is_visual",
    "is_optimization",
)


def compare_runs(
    baseline_dir: Path,
    candidate_dir: Path,
    verify_contracts: bool = False,
) -> Dict[str, Any]:
    with resolve_run_input(baseline_dir) as (b_dir, b_err), resolve_run_input(candidate_dir) as (c_dir, c_err):
        if b_err or b_dir is None:
            raise RuntimeError(f"Baseline input error: {b_err}")
        if c_err or c_dir is None:
            raise RuntimeError(f"Candidate input error: {c_err}")
        rep = _compare_run_dirs(b_dir, c_dir, verify_contracts=verify_contracts)
        rep["baseline"]["dir"] = str(baseline_dir)
        rep["candidate"]["dir"] = str(candidate_dir)
        return rep


def _compare_run_dirs(
    baseline_dir: Path,
    candidate_dir: Path,
    verify_contracts: bool = False,
) -> Dict[str, Any]:
    mf_b_path, mf_b = load_run_manifest(baseline_dir)
    mf_c_path, mf_c = load_run_manifest(candidate_dir)
    files_b = index_manifest_files(mf_b)
    files_c = index_manifest_files(mf_c)

    run_id_b = str(mf_b.get("run_id", ""))
    run_id_c = str(mf_c.get("run_id", ""))

    inputs_match, input_diffs = compare_inputs(mf_b, mf_c)
    meta_diffs: List[str] = []
    for k in COMPARABLE_TEST_CONDITION_KEYS:
        vb = mf_b.get(k)
        vc = mf_c.get(k)
        if vb != vc:
            meta_diffs.append(f"{k}: baseline={vb!r} != candidate={vc!r}")

    contract_reports: Dict[str, Any] = {}
    if verify_contracts:
        rb = verify_phase_2_1_run(baseline_dir)
        rc = verify_phase_2_1_run(candidate_dir)
        contract_reports = {
            "baseline": {"passed": rb.passed, "mode": rb.mode, "errors": rb.errors},
            "candidate": {"passed": rc.passed, "mode": rc.mode, "errors": rc.errors},
        }

    def _resolve_existing(run_dir: Path, files_map: Dict[str, Dict[str, Any]], ds_id: str) -> Optional[Path]:
        ent = files_map.get(ds_id)
        if not ent or not ent.get("filename"):
            return None
        p = run_dir / ent["filename"]
        return p if p.is_file() else None

    base_phase = str(mf_b.get("contract_phase") or "").strip()
    cand_phase = str(mf_c.get("contract_phase") or "").strip()
    cross_phase_23 = _phase_rank(cand_phase) > _phase_rank(base_phase)

    dataset_results: List[DatasetComparison] = []
    for ds_id in EQUIVALENCE_CSV_DATASETS:
        pb = _resolve_existing(baseline_dir, files_b, ds_id)
        pc = _resolve_existing(candidate_dir, files_c, ds_id)
        dataset_results.append(
            compare_csv_pair(
                ds_id,
                pb,
                pc,
                run_id_b,
                run_id_c,
                cross_phase_23=cross_phase_23,
                base_phase=base_phase,
                cand_phase=cand_phase,
            )
        )

    dom_b = extract_domain_summary(baseline_dir, mf_b, files_b)
    dom_c = extract_domain_summary(candidate_dir, mf_c, files_c)

    domain_diffs: List[Dict[str, Any]] = []
    for section in ("divergence_candidates", "gann_signals", "trade_summary_manifest", "setups"):
        vb = dom_b[section]
        vc = dom_c[section]
        if cross_phase_23 and section == "setups":
            # Keep count, outcomes, total_final_profit, per_setup_trade_sha256, step_counts, and step_sequence_sha256
            # 100% strictly equal! DS-05c shared trading events are verified strictly in _compare_ds05c_shared_trading_events().
            vb = {
                k: v
                for k, v in vb.items()
                if k not in ("per_setup_pnl_sha256", "lifecycle_events_count", "lifecycle_event_counts", "lifecycle_sequence_sha256", "partial_fill_events")
            }
            vc = {
                k: v
                for k, v in vc.items()
                if k not in ("per_setup_pnl_sha256", "lifecycle_events_count", "lifecycle_event_counts", "lifecycle_sequence_sha256", "partial_fill_events")
            }
        if vb != vc:
            domain_diffs.append(
                {
                    "section": section,
                    "baseline": vb,
                    "candidate": vc,
                }
            )

    perf_b = load_perf_audit(baseline_dir, files_b)
    perf_c = load_perf_audit(candidate_dir, files_c)

    ok_statuses = (
        ("MATCH", "MATCH_WITH_NOT_COMPARABLE", "BOTH_ABSENT", "INTENTIONAL_PHASE_2_3_UPGRADE")
        if cross_phase_23
        else ("MATCH", "BOTH_ABSENT")
    )
    all_datasets_ok = all(r.status in ok_statuses for r in dataset_results)
    contracts_ok = (
        True
        if not verify_contracts
        else (contract_reports["baseline"]["passed"] and contract_reports["candidate"]["passed"])
    )
    equivalent = inputs_match and not meta_diffs and all_datasets_ok and not domain_diffs and contracts_ok

    total_nc_fields = sum(r.not_comparable_fields for r in dataset_results)
    total_nc_events = sum(r.not_comparable_events for r in dataset_results)
    upgraded_ds = [r.dataset_id for r in dataset_results if r.status == "INTENTIONAL_PHASE_2_3_UPGRADE"]
    has_not_comparable = (total_nc_fields > 0) or bool(upgraded_ds)
    nc_by_dataset = {
        r.dataset_id: {
            "status": r.status,
            "not_comparable_fields": r.not_comparable_fields,
            "not_comparable_events": r.not_comparable_events,
            "not_comparable_columns": list(r.not_comparable_columns),
        }
        for r in dataset_results
        if r.not_comparable_fields > 0 or r.status == "INTENTIONAL_PHASE_2_3_UPGRADE"
    }
    if not equivalent:
        verdict_str = "FAIL (DIFFERENCES DETECTED)"
    elif has_not_comparable:
        verdict_str = (
            f"PASS_COMPARABLE_FIELDS_ONLY ({total_nc_fields} NOT_COMPARABLE field(s) across "
            f"{total_nc_events} row/event(s); upgraded_datasets={upgraded_ds} — partial cross-phase comparison)"
        )
    else:
        verdict_str = "PASS (100% EQUIVALENT)"

    return {
        "equivalent": equivalent,
        "verdict": verdict_str,
        "cross_phase_2_3_mode": cross_phase_23,
        "not_comparable_summary": {
            "has_not_comparable": has_not_comparable,
            "total_not_comparable_fields": total_nc_fields,
            "total_not_comparable_events": total_nc_events,
            "upgraded_datasets": upgraded_ds,
            "by_dataset": nc_by_dataset,
        },
        "baseline": {
            "dir": str(baseline_dir),
            "manifest": mf_b_path.name,
            "run_id": run_id_b,
            "contract_phase": mf_b.get("contract_phase"),
            "symbol": mf_b.get("symbol"),
            "timeframe": mf_b.get("timeframe"),
        },
        "candidate": {
            "dir": str(candidate_dir),
            "manifest": mf_c_path.name,
            "run_id": run_id_c,
            "contract_phase": mf_c.get("contract_phase"),
            "symbol": mf_c.get("symbol"),
            "timeframe": mf_c.get("timeframe"),
        },
        "inputs_match": inputs_match,
        "input_diffs": input_diffs,
        "meta_diffs": meta_diffs,
        "contract_verification": contract_reports,
        "datasets": [r.__dict__ for r in dataset_results],
        "domain_summary": {
            "baseline": dom_b,
            "candidate": dom_c,
            "diffs": domain_diffs,
        },
        "profiler_comparison": {
            "baseline": perf_b,
            "candidate": perf_c,
            "candidate_div_stream_metrics": mf_c.get("div_stream_metrics"),
            "candidate_me_stream_metrics": mf_c.get("me_stream_metrics"),
        },
    }


def _print_report(rep: Dict[str, Any]) -> None:
    nc_sum = rep.get("not_comparable_summary") or {}
    verdict = rep.get("verdict") or (
        "FAIL (DIFFERENCES DETECTED)"
        if not rep["equivalent"]
        else (
            f"PASS_COMPARABLE_FIELDS_ONLY ({nc_sum.get('total_not_comparable_fields', 0)} NOT_COMPARABLE field(s) — partial cross-phase comparison)"
            if nc_sum.get("has_not_comparable")
            else "PASS (100% EQUIVALENT)"
        )
    )
    print("=" * 84)
    print(f"FAM A/B BACKTEST EQUIVALENCE COMPARISON — {verdict}")
    print("=" * 84)
    b = rep["baseline"]
    c = rep["candidate"]
    print(f"Baseline : {b['dir']} (phase={b['contract_phase']}, run_id={b['run_id']}, {b['symbol']} {b['timeframe']})")
    print(f"Candidate: {c['dir']} (phase={c['contract_phase']}, run_id={c['run_id']}, {c['symbol']} {c['timeframe']})")
    print(f"Inputs Match: {'YES' if rep['inputs_match'] else 'NO'} (diffs={len(rep['input_diffs'])})")
    if rep["meta_diffs"]:
        print(f"Metadata Diffs: {rep['meta_diffs']}")
    if rep["input_diffs"]:
        for d in rep["input_diffs"][:10]:
            print(f"  INPUT DIFF: {d['input']}: baseline={d['baseline']!r} vs candidate={d['candidate']!r}")

    print("\n--- Dataset-by-Dataset SHA256 & Cell-by-Cell Equivalence ---")
    for d in rep["datasets"]:
        if d["status"] == "BOTH_ABSENT":
            continue
        norm_s = ",".join(d["normalized_columns"]) if d["normalized_columns"] else "NONE (strict raw)"
        print(
            f"[{d['status']:12s}] {d['dataset_id']:6s} {d['name']:28s} | "
            f"rows={d['rows_baseline']}/{d['rows_candidate']} | "
            f"bytes={d['baseline_bytes']}/{d['candidate_bytes']} | "
            f"EOL={d['line_ending_baseline']}/{d['line_ending_candidate']} | "
            f"norm={norm_s}"
        )
        print(f"    Raw SHA256       : base={d['raw_sha256_baseline']}  cand={d['raw_sha256_candidate']}  match={d['raw_identical']}")
        print(f"    Canonical SHA256 : base={d['canonical_sha256_baseline']}  cand={d['canonical_sha256_candidate']}  match={d['canonical_identical']}")
        if d["first_diff"]:
            fd = d["first_diff"]
            print(
                f"    FIRST MISMATCH   : row={fd['row']} col={fd['column']!r} "
                f"baseline={fd['baseline_value']!r} candidate={fd['candidate_value']!r} "
                f"(total_diff_rows={d['differing_rows']}, total_diff_cells={d['differing_cells']})"
            )
        if d.get("not_comparable_fields", 0) > 0:
            print(
                f"    NOT_COMPARABLE   : {d['not_comparable_fields']} field(s) across {d.get('not_comparable_events', 0)} event(s)/row(s) "
                f"(columns={d.get('not_comparable_columns', [])})"
            )

    if nc_sum.get("has_not_comparable"):
        print("\n--- Non-Comparable Fields Audit (NOT_COMPARABLE) ---")
        print(f"  Total NOT_COMPARABLE Fields : {nc_sum.get('total_not_comparable_fields', 0)}")
        print(f"  Total NOT_COMPARABLE Events : {nc_sum.get('total_not_comparable_events', 0)}")
        print(f"  Upgraded Datasets           : {nc_sum.get('upgraded_datasets', [])}")
        for ds_k, ds_v in (nc_sum.get("by_dataset") or {}).items():
            print(
                f"  {ds_k:6s} [{ds_v['status']}]: fields={ds_v['not_comparable_fields']}, "
                f"events={ds_v['not_comparable_events']}, cols={ds_v['not_comparable_columns']}"
            )

    print("\n--- Trading & Research Domain Summary ---")
    db = rep["domain_summary"]["baseline"]
    dc = rep["domain_summary"]["candidate"]
    print(f"  DivergenceCandidates : base={db['divergence_candidates']}  cand={dc['divergence_candidates']}")
    print(f"  GannSignal rows      : base={db['gann_signals']['rows']}  cand={dc['gann_signals']['rows']}")
    print(f"  Setups / Steps       : base={db['setups']['count']} {db['setups']['step_counts']}  cand={dc['setups']['count']} {dc['setups']['step_counts']}")
    print(f"  Total Realized PnL   : base={db['setups']['total_final_profit']}  cand={dc['setups']['total_final_profit']}")
    print(f"  Outcomes             : base={db['setups']['outcomes']}  cand={dc['setups']['outcomes']}")
    print(f"  Partial Fill Events  : base={db['setups']['partial_fill_events']}  cand={dc['setups']['partial_fill_events']}")
    print(f"  Domain Diffs Count   : {len(rep['domain_summary']['diffs'])}")

    print("\n--- Side-by-Side Profiler (Informational Only) ---")
    pb = rep["profiler_comparison"]["baseline"]
    pc = rep["profiler_comparison"]["candidate"]
    for fn in ("OnTick", "ReferenceResearchLogCandidates", "ReferenceResearchFindBest"):
        tb = pb["functions"].get(fn, {}).get("total_us")
        tc = pc["functions"].get(fn, {}).get("total_us")
        if tb is not None or tc is not None:
            sb = f"{tb/1e6:.4f}s" if tb is not None else "N/A"
            sc = f"{tc/1e6:.4f}s" if tc is not None else "N/A"
            print(f"  FUNCTION {fn:34s}: baseline={sb:>10s}   candidate={sc:>10s}")
    for op in ("FileOpen", "FileWrite", "FileClose"):
        ob = pb["ops"].get(op)
        oc = pc["ops"].get(op)
        if ob is not None or oc is not None:
            print(f"  OP       {op:34s}: baseline={str(ob):>10s}   candidate={str(oc):>10s}")
    if pc["counters"]:
        print("  Phase 2.2 DivStream Counters:")
        for k, v in pc["counters"].items():
            print(f"    {k:36s}: {v}")
    div_fns = [k for k in pc["functions"] if k.startswith("DivStream_")]
    if div_fns:
        print("  Phase 2.2 DivStream Timers:")
        for fn in div_fns:
            m = pc["functions"][fn]
            kind = "INCLUSIVE" if fn == "DivStream_FinalBufferDrain" else "EXCLUSIVE"
            print(f"    {fn:30s} [{kind:9s}]: calls={m['calls']:<8d} total={m['total_us']/1e6:.6f}s  max={m['max_us']}us")
    print("=" * 84)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compare two FAM MT5 backtest runs for exact A/B equivalence.")
    parser.add_argument("baseline_dir", type=Path, help="Path to baseline run folder (e.g. Phase 2.1.2)")
    parser.add_argument("candidate_dir", type=Path, help="Path to candidate run folder (e.g. Phase 2.2)")
    parser.add_argument("--json", action="store_true", help="Print full structured JSON comparison report")
    parser.add_argument(
        "--verify-contracts",
        action="store_true",
        help="Also run verify_dataset_contract.py on both runs and require both to PASS",
    )
    args = parser.parse_args(argv)

    rep = compare_runs(args.baseline_dir, args.candidate_dir, verify_contracts=args.verify_contracts)
    if args.json:
        print(json.dumps(rep, indent=2, sort_keys=False))
    else:
        _print_report(rep)
    return 0 if rep["equivalent"] else 1


if __name__ == "__main__":
    sys.exit(main())
