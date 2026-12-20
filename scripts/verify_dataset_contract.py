#!/usr/bin/env python3
"""
FAM Dataset Contract & RunManifest Verifier (Phase 2.1 — Observational Infrastructure)

Supports two modes:
  1. Phase 2.1 RunFolder / Manifest mode (default):
       python3 scripts/verify_dataset_contract.py <run_folder>
       python3 scripts/verify_dataset_contract.py --manifest <FAM_RunManifest_*.json>
  2. Legacy pre-Phase-2.1 folder mode (e.g., origin/main:test1/):
       python3 scripts/verify_dataset_contract.py --legacy <folder>

Zero external dependencies (Python 3 standard library only).
Exit codes:
  0 = PASS (zero contract errors; warnings may be present)
  1 = FAIL (one or more contract errors)
  2 = Usage / path error
"""

import argparse
import csv
import glob
import io
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


# Expected Phase 2.1 / v9.243 dataset schemas (from DATASET_CONTRACT.md)
EXPECTED_SCHEMAS = {
    "DivergenceCandidates": {
        "dataset_id": "DS-02",
        "delimiter": ";",
        "bom": False,
        "excel_sep": False,
        "expected_cols": 55,
    },
    "GannSignal": {
        "dataset_id": "DS-03",
        "delimiter": ";",
        "bom": False,
        "excel_sep": False,
        "expected_cols": 31,
    },
    "MarketEdge": {
        "dataset_id": "DS-04",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 303,
    },
    "RX_Features": {
        "dataset_id": "DS-05a",
        "delimiter": ",",
        "bom": True,
        "excel_sep": False,
        "expected_cols": 463,
    },
    "RX_Labels": {
        "dataset_id": "DS-05b",
        "delimiter": ",",
        "bom": True,
        "excel_sep": False,
        "expected_cols": 33,
    },
    "RX_SetupLifecycleEvents": {
        "dataset_id": "DS-05c",
        "delimiter": ",",
        "bom": True,
        "excel_sep": False,
        "expected_cols": 8,
    },
    "PositionOpenDataset": {
        "dataset_id": "DS-06",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 483,
    },
    "StepPlacementResearch": {
        "dataset_id": "DS-07",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 76,
    },
    "Step1_OutcomeComparison": {
        "dataset_id": "DS-06b",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 279,
    },
    "Step1_OutcomeComparison_Summary": {
        "dataset_id": "DS-06c",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 7,
    },
    "PositionOpenIndicatorStats": {
        "dataset_id": "DS-06d",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 11,
    },
    "ProfileStats": {
        "dataset_id": "DS-06f",
        "delimiter": ",",
        "bom": True,
        "excel_sep": True,
        "expected_cols": 20,
    },
    "CF_Events": {
        "dataset_id": "DS-08",
        "delimiter": ";",
        "bom": False,
        "excel_sep": False,
        "expected_cols": 28,
    },
    "PerformanceAudit": {
        "dataset_id": "DS-09",
        "delimiter": ",",
        "bom": False,
        "excel_sep": False,
        "expected_cols": 11,
    },
}


@dataclass
class CsvInspectResult:
    name: str
    path: str
    exists: bool = False
    size_bytes: int = 0
    has_bom: bool = False
    has_excel_sep: bool = False
    excel_sep_value: str = ""
    delimiter: str = ","
    header_cols: int = 0
    header: List[str] = field(default_factory=list)
    data_rows: int = 0
    malformed_rows: List[Tuple[int, int, str]] = field(default_factory=list)  # (line_no, got_cols, reason)
    nul_byte_present: bool = False
    rows: List[Dict[str, str]] = field(default_factory=list, repr=False)


@dataclass
class VerificationReport:
    mode: str
    target_path: str
    run_id: str = ""
    manifest_status: str = ""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    info: List[str] = field(default_factory=list)
    file_summaries: List[Dict] = field(default_factory=list)
    linkage_summary: Dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0


def inspect_csv(
    name: str,
    path: Path,
    expected_delimiter: str,
    expected_cols: int,
    keep_rows: bool = True,
) -> CsvInspectResult:
    res = CsvInspectResult(name=name, path=str(path), delimiter=expected_delimiter)
    if not path.is_file():
        return res
    res.exists = True
    raw = path.read_bytes()
    res.size_bytes = len(raw)
    res.nul_byte_present = (b"\x00" in raw)
    res.has_bom = raw.startswith(b"\xef\xbb\xbf")
    if res.size_bytes == 0:
        return res

    text = raw.decode("utf-8-sig", errors="replace")
    # Preserve line tracking while supporting proper CSV quoting
    lines = text.splitlines()
    if not lines:
        return res

    start_idx = 0
    first_stripped = lines[0].strip()
    if first_stripped.lower().startswith("sep=") and len(first_stripped) <= 8:
        res.has_excel_sep = True
        res.excel_sep_value = first_stripped.split("=", 1)[1]
        start_idx = 1

    if start_idx >= len(lines):
        return res

    # Reconstruct payload from header line onward so csv.reader handles quoted fields properly
    csv_body = "\n".join(lines[start_idx:])
    reader = csv.reader(io.StringIO(csv_body), delimiter=expected_delimiter)

    try:
        header = next(reader)
    except StopIteration:
        return res
    except csv.Error as exc:
        res.malformed_rows.append((start_idx + 1, 0, f"header_csv_error:{exc}"))
        return res

    res.header = header
    res.header_cols = len(header)
    target_cols = expected_cols if expected_cols > 0 else res.header_cols

    row_num = 0
    while True:
        try:
            row = next(reader)
        except StopIteration:
            break
        except csv.Error as exc:
            res.malformed_rows.append((start_idx + 2 + row_num, 0, f"csv_parse_error:{exc}"))
            break
        if len(row) == 0:
            # Skip completely empty trailing blank line only if at EOF
            continue
        row_num += 1
        phys_line = start_idx + 1 + row_num
        if len(row) != res.header_cols or (target_cols > 0 and len(row) != target_cols):
            if len(res.malformed_rows) < 25:
                res.malformed_rows.append(
                    (phys_line, len(row), f"col_mismatch(expected={target_cols},header={res.header_cols})")
                )
            else:
                # Still count total malformed rows via sentinel? Track exact count separately below
                res.malformed_rows.append((phys_line, len(row), "col_mismatch"))
        elif keep_rows:
            res.rows.append(dict(zip(header, row)))

    res.data_rows = row_num
    return res


def check_duplicates(
    rows: List[Dict[str, str]],
    key_cols: List[str],
    skip_empty: bool = False,
) -> Tuple[int, List[Tuple[str, int]]]:
    counter = Counter()
    for r in rows:
        vals = tuple(r.get(c, "").strip() for c in key_cols)
        if skip_empty and all(v == "" or v == "0" for v in vals):
            continue
        counter[vals] += 1
    dups = [( "|".join(k), cnt ) for k, cnt in counter.items() if cnt > 1]
    dups.sort(key=lambda x: (-x[1], x[0]))
    total_extra = sum(cnt - 1 for _, cnt in dups)
    return total_extra, dups[:10]


def discover_legacy_files(folder: Path) -> Dict[str, List[Path]]:
    """Map logical dataset names to discovered file paths in a folder."""
    all_files = sorted(p for p in folder.iterdir() if p.is_file())
    found: Dict[str, List[Path]] = {k: [] for k in EXPECTED_SCHEMAS}
    found["RX_Manifest"] = []
    found["RX_DatasetQualityReport"] = []
    found["PositionOpenSummary"] = []
    found["FAM_RunManifest"] = []

    for p in all_files:
        n = p.name
        if re.match(r"^FAM_RunManifest_.*\.json$", n):
            found["FAM_RunManifest"].append(p)
        elif n.endswith("_DivergenceCandidates.csv"):
            found["DivergenceCandidates"].append(p)
        elif n.endswith("_GannSignal.csv"):
            found["GannSignal"].append(p)
        elif n.startswith("MarketEdge_") and n.endswith(".csv"):
            found["MarketEdge"].append(p)
        elif n.startswith("RX_") and n.endswith("_Features.csv"):
            found["RX_Features"].append(p)
        elif n.startswith("RX_") and n.endswith("_Labels.csv"):
            found["RX_Labels"].append(p)
        elif n.startswith("RX_") and n.endswith("_SetupLifecycleEvents.csv"):
            found["RX_SetupLifecycleEvents"].append(p)
        elif n.startswith("RX_") and n.endswith("_Manifest.json"):
            found["RX_Manifest"].append(p)
        elif n.startswith("RX_") and n.endswith("_DatasetQualityReport.html"):
            found["RX_DatasetQualityReport"].append(p)
        elif n.startswith("PositionOpenDataset_") and n.endswith(".csv"):
            found["PositionOpenDataset"].append(p)
        elif n.startswith("StepPlacementResearch_") and n.endswith(".csv"):
            found["StepPlacementResearch"].append(p)
        elif n.startswith("Step1_OutcomeComparison_Summary_") and n.endswith(".csv"):
            found["Step1_OutcomeComparison_Summary"].append(p)
        elif n.startswith("Step1_OutcomeComparison_") and n.endswith(".csv"):
            found["Step1_OutcomeComparison"].append(p)
        elif n.startswith("PositionOpenIndicatorStats_") and n.endswith(".csv"):
            found["PositionOpenIndicatorStats"].append(p)
        elif n.startswith("PositionOpenSummary_") and n.endswith(".txt"):
            found["PositionOpenSummary"].append(p)
        elif n.startswith("ProfileStats_") and n.endswith(".csv"):
            found["ProfileStats"].append(p)
        elif n.startswith("CF_events_") and n.endswith(".csv"):
            found["CF_Events"].append(p)
        elif n.startswith("PERF_AUDIT_") and n.endswith(".csv"):
            found["PerformanceAudit"].append(p)
    return found


def validate_csv_structure(
    rep: VerificationReport,
    csv_res: CsvInspectResult,
    schema: Dict,
    manifest_entry: Optional[Dict] = None,
) -> None:
    name = csv_res.name
    exp_cols = schema["expected_cols"]
    exp_delim = schema["delimiter"]
    exp_bom = schema["bom"]
    exp_sep = schema["excel_sep"]

    if manifest_entry is not None:
        dial = manifest_entry.get("csv_dialect", {})
        if dial.get("expected_columns"):
            exp_cols = int(dial["expected_columns"])
        if dial.get("delimiter"):
            exp_delim = dial["delimiter"]
        if "bom" in dial:
            exp_bom = bool(dial["bom"])
        if "excel_sep_header" in dial:
            exp_sep = bool(dial["excel_sep_header"])

    summary = {
        "name": name,
        "filename": Path(csv_res.path).name,
        "exists": csv_res.exists,
        "size_bytes": csv_res.size_bytes,
        "bom": csv_res.has_bom,
        "excel_sep": csv_res.has_excel_sep,
        "delimiter": csv_res.delimiter,
        "header_cols": csv_res.header_cols,
        "expected_cols": exp_cols,
        "data_rows": csv_res.data_rows,
        "malformed_rows": len(csv_res.malformed_rows),
        "status": "OK",
    }

    if not csv_res.exists:
        summary["status"] = "MISSING"
        rep.file_summaries.append(summary)
        return

    file_err = False
    if csv_res.size_bytes == 0:
        rep.errors.append(f"[{name}] Empty file (0 bytes): {Path(csv_res.path).name}")
        file_err = True
    if csv_res.nul_byte_present:
        rep.errors.append(f"[{name}] Contains NUL (0x00) bytes — truncated/corrupt write")
        file_err = True
    if csv_res.header_cols != exp_cols:
        rep.errors.append(
            f"[{name}] Column count mismatch: header has {csv_res.header_cols} cols, expected {exp_cols}"
        )
        file_err = True
    if csv_res.has_bom != exp_bom:
        rep.warnings.append(
            f"[{name}] BOM mismatch: actual={csv_res.has_bom}, expected={exp_bom}"
        )
    if csv_res.has_excel_sep != exp_sep:
        rep.warnings.append(
            f"[{name}] Excel 'sep=' preamble mismatch: actual={csv_res.has_excel_sep}, expected={exp_sep}"
        )
    if csv_res.has_excel_sep and csv_res.excel_sep_value != exp_delim:
        rep.errors.append(
            f"[{name}] Excel preamble sep={csv_res.excel_sep_value!r} != expected delimiter {exp_delim!r}"
        )
        file_err = True
    if csv_res.malformed_rows:
        sample = ", ".join(
            f"L{ln}(cols={gc},{rsn})" for ln, gc, rsn in csv_res.malformed_rows[:5]
        )
        rep.errors.append(
            f"[{name}] {len(csv_res.malformed_rows)} malformed/incomplete row(s): {sample}"
        )
        file_err = True

    if manifest_entry is not None:
        m_size = int(manifest_entry.get("file_size_bytes", -1))
        m_rows = int(manifest_entry.get("data_rows", -1))
        m_werr = int(manifest_entry.get("write_errors", 0))
        if m_size >= 0 and csv_res.size_bytes != m_size:
            rep.errors.append(
                f"[{name}] Manifest file_size_bytes={m_size} != actual disk bytes={csv_res.size_bytes}"
            )
            file_err = True
        if m_rows >= 0 and csv_res.data_rows != m_rows:
            rep.errors.append(
                f"[{name}] Manifest data_rows={m_rows} != actual CSV data rows={csv_res.data_rows}"
            )
            file_err = True
        if m_werr > 0:
            rep.errors.append(f"[{name}] Manifest recorded write_errors={m_werr}")
            file_err = True
        if not manifest_entry.get("flushed_and_closed", True):
            rep.errors.append(f"[{name}] Manifest indicates flushed_and_closed=false")
            file_err = True
        if manifest_entry.get("storage_scope") == "AGENT_SANDBOX_AND_FILE_COMMON" and manifest_entry.get("expected"):
            if not manifest_entry.get("copy_verified", False):
                rep.errors.append(f"[{name}] Manifest indicates Agent->FILE_COMMON copy_verified=false")
                file_err = True

    summary["status"] = "FAIL" if file_err else "OK"
    rep.file_summaries.append(summary)


def validate_cross_dataset_integrity(
    rep: VerificationReport,
    parsed: Dict[str, CsvInspectResult],
    rx_manifest_path: Optional[Path],
    manifest: Optional[Dict] = None,
) -> None:
    link: Dict = {}

    # 1. Duplicate primary / natural key checks
    if "RX_Features" in parsed and parsed["RX_Features"].exists:
        rows = parsed["RX_Features"].rows
        extra, dups = check_duplicates(rows, ["SetupID"])
        link["rx_features_rows"] = len(rows)
        link["rx_features_dup_setup_ids"] = extra
        if extra > 0:
            rep.errors.append(f"[RX_Features] {extra} duplicate SetupID(s): {dups[:5]}")

    if "RX_Labels" in parsed and parsed["RX_Labels"].exists:
        rows = parsed["RX_Labels"].rows
        extra, dups = check_duplicates(rows, ["SetupID"])
        link["rx_labels_rows"] = len(rows)
        link["rx_labels_dup_setup_ids"] = extra
        if extra > 0:
            rep.errors.append(f"[RX_Labels] {extra} duplicate SetupID(s): {dups[:5]}")

    if "RX_SetupLifecycleEvents" in parsed and parsed["RX_SetupLifecycleEvents"].exists:
        rows = parsed["RX_SetupLifecycleEvents"].rows
        extra, dups = check_duplicates(rows, ["Sequence"])
        link["rx_events_rows"] = len(rows)
        link["rx_events_dup_sequence"] = extra
        if extra > 0:
            rep.errors.append(f"[RX_SetupLifecycleEvents] {extra} duplicate Sequence(s): {dups[:5]}")

    if "PositionOpenDataset" in parsed and parsed["PositionOpenDataset"].exists:
        rows = parsed["PositionOpenDataset"].rows
        extra_rec, dups_rec = check_duplicates(rows, ["RecordID"])
        extra_pos, dups_pos = check_duplicates(rows, ["PositionID"], skip_empty=True)
        extra_ss, dups_ss = check_duplicates(rows, ["SetupID", "StepNo"])
        link["position_open_rows"] = len(rows)
        link["position_open_dup_record_id"] = extra_rec
        link["position_open_dup_position_id"] = extra_pos
        link["position_open_dup_setup_step"] = extra_ss
        if extra_rec > 0:
            rep.errors.append(f"[PositionOpenDataset] {extra_rec} duplicate RecordID(s): {dups_rec[:5]}")
        if extra_pos > 0:
            rep.errors.append(f"[PositionOpenDataset] {extra_pos} duplicate PositionID(s): {dups_pos[:5]}")
        if extra_ss > 0:
            rep.warnings.append(
                f"[PositionOpenDataset] {extra_ss} repeated (SetupID, StepNo) pair(s) "
                f"(expected only on partial fills with distinct PositionID): {dups_ss[:5]}"
            )

    if "StepPlacementResearch" in parsed and parsed["StepPlacementResearch"].exists:
        rows = parsed["StepPlacementResearch"].rows
        extra, dups = check_duplicates(rows, ["RecordID"])
        link["step_placement_rows"] = len(rows)
        link["step_placement_dup_record_id"] = extra
        if extra > 0:
            rep.errors.append(f"[StepPlacementResearch] {extra} duplicate RecordID(s): {dups[:5]}")

    if "Step1_OutcomeComparison" in parsed and parsed["Step1_OutcomeComparison"].exists:
        rows = parsed["Step1_OutcomeComparison"].rows
        extra, dups = check_duplicates(rows, ["RecordID"])
        link["step1_comparison_rows"] = len(rows)
        if extra > 0:
            rep.errors.append(f"[Step1_OutcomeComparison] {extra} duplicate RecordID(s): {dups[:5]}")

    if "DivergenceCandidates" in parsed and parsed["DivergenceCandidates"].exists:
        rows = parsed["DivergenceCandidates"].rows
        run_ids = sorted({r.get("RunId", "") for r in rows if r.get("RunId", "")})
        extra, dups = check_duplicates(rows, ["P3PivotTime", "Side", "PatternType", "PivotScale"])
        link["divergence_rows"] = len(rows)
        link["divergence_distinct_run_ids"] = len(run_ids)
        link["divergence_dup_natural_key"] = extra
        if len(run_ids) > 1:
            rep.errors.append(
                f"[DivergenceCandidates] Cross-run contamination detected: {len(run_ids)} distinct RunId values: {run_ids[:5]}"
            )
        if extra > 0:
            rep.warnings.append(
                f"[DivergenceCandidates] {extra} duplicate natural key(s) (P3PivotTime|Side|PatternType|PivotScale): {dups[:5]}"
            )

    if "GannSignal" in parsed and parsed["GannSignal"].exists:
        rows = parsed["GannSignal"].rows
        run_ids = sorted({r.get("RunId", "") for r in rows if r.get("RunId", "")})
        extra, dups = check_duplicates(rows, ["SignalTime", "Side", "Timeframe"])
        link["gann_rows"] = len(rows)
        link["gann_distinct_run_ids"] = len(run_ids)
        link["gann_dup_natural_key"] = extra
        if len(run_ids) > 1:
            rep.errors.append(
                f"[GannSignal] Cross-run contamination detected: {len(run_ids)} distinct RunId values: {run_ids[:5]}"
            )
        if extra > 0:
            rep.warnings.append(
                f"[GannSignal] {extra} duplicate natural key(s) (SignalTime|Side|Timeframe): {dups[:5]}"
            )

    if "MarketEdge" in parsed and parsed["MarketEdge"].exists:
        rows = parsed["MarketEdge"].rows
        link["market_edge_rows"] = len(rows)
        if len(rows) == 0:
            rep.warnings.append(
                "[MarketEdge] 0 data rows exported (known pre-Phase-2.2 collector orphan state when ME_RegisterSignal is not called by reference path)"
            )
        else:
            extra, dups = check_duplicates(rows, ["MarketSignalID"])
            link["market_edge_dup_id"] = extra
            if extra > 0:
                rep.errors.append(f"[MarketEdge] {extra} duplicate MarketSignalID(s): {dups[:5]}")

    # 2. SetupID & RecordID relational linkage checks
    rx_feat_ids: Optional[Set[str]] = None
    rx_lbl_ids: Optional[Set[str]] = None
    po_setup_ids: Optional[Set[str]] = None

    if "RX_Features" in parsed and parsed["RX_Features"].exists:
        rx_feat_ids = {r["SetupID"].strip() for r in parsed["RX_Features"].rows if r.get("SetupID", "").strip()}
    if "RX_Labels" in parsed and parsed["RX_Labels"].exists:
        rx_lbl_ids = {r["SetupID"].strip() for r in parsed["RX_Labels"].rows if r.get("SetupID", "").strip()}

    if rx_feat_ids is not None and rx_lbl_ids is not None:
        only_feat = sorted(rx_feat_ids - rx_lbl_ids)
        only_lbl = sorted(rx_lbl_ids - rx_feat_ids)
        link["rx_features_vs_labels_exact_match"] = (len(only_feat) == 0 and len(only_lbl) == 0)
        if only_feat or only_lbl:
            rep.errors.append(
                f"[Linkage RX_Features<->RX_Labels] SetupID mismatch: "
                f"only_in_features={only_feat[:10]}, only_in_labels={only_lbl[:10]}"
            )
        # Also verify row-for-row order parity
        feat_order = [r.get("SetupID", "").strip() for r in parsed["RX_Features"].rows]
        lbl_order = [r.get("SetupID", "").strip() for r in parsed["RX_Labels"].rows]
        if feat_order != lbl_order:
            rep.warnings.append("[Linkage RX_Features<->RX_Labels] SetupID row ordering differs between Features and Labels")

    if "RX_SetupLifecycleEvents" in parsed and parsed["RX_SetupLifecycleEvents"].exists and rx_feat_ids is not None:
        ev_ids = {r["SetupID"].strip() for r in parsed["RX_SetupLifecycleEvents"].rows if r.get("SetupID", "").strip()}
        orphan_ev = sorted(ev_ids - rx_feat_ids)
        link["rx_events_orphan_setup_ids"] = len(orphan_ev)
        if orphan_ev:
            rep.errors.append(f"[Linkage RX_Events->RX_Features] {len(orphan_ev)} orphan SetupID(s): {orphan_ev[:10]}")

    if "PositionOpenDataset" in parsed and parsed["PositionOpenDataset"].exists:
        po_rows = parsed["PositionOpenDataset"].rows
        po_setup_ids = {r["SetupID"].strip() for r in po_rows if r.get("SetupID", "").strip()}
        link["position_open_unique_setups"] = len(po_setup_ids)

        if rx_feat_ids is not None:
            only_po = sorted(po_setup_ids - rx_feat_ids)
            only_rx = sorted(rx_feat_ids - po_setup_ids)
            link["position_open_vs_rx_exact_match"] = (len(only_po) == 0 and len(only_rx) == 0)
            if only_po or only_rx:
                rep.errors.append(
                    f"[Linkage PositionOpen<->RX_Features] SetupID mismatch: "
                    f"only_in_PositionOpen={only_po[:10]}, only_in_RX={only_rx[:10]}"
                )

        if "StepPlacementResearch" in parsed and parsed["StepPlacementResearch"].exists:
            sp_rows = parsed["StepPlacementResearch"].rows
            po_keys = [(r.get("RecordID", "").strip(), r.get("SetupID", "").strip(), r.get("StepNo", "").strip()) for r in po_rows]
            sp_keys = [(r.get("RecordID", "").strip(), r.get("SetupID", "").strip(), r.get("StepNo", "").strip()) for r in sp_rows]
            exact_sp = (po_keys == sp_keys)
            link["step_placement_vs_position_open_exact_1to1"] = exact_sp
            if not exact_sp:
                rep.errors.append(
                    f"[Linkage StepPlacement<->PositionOpen] (RecordID, SetupID, StepNo) 1:1 mismatch "
                    f"(PositionOpen={len(po_keys)}, StepPlacement={len(sp_keys)})"
                )

        if "Step1_OutcomeComparison" in parsed and parsed["Step1_OutcomeComparison"].exists:
            s1_ids = {r["SetupID"].strip() for r in parsed["Step1_OutcomeComparison"].rows if r.get("SetupID", "").strip()}
            orphan_s1 = sorted(s1_ids - po_setup_ids)
            link["step1_comparison_orphan_setup_ids"] = len(orphan_s1)
            if orphan_s1:
                rep.errors.append(f"[Linkage Step1_Comparison->PositionOpen] {len(orphan_s1)} orphan SetupID(s): {orphan_s1[:10]}")

    if "CF_Events" in parsed and parsed["CF_Events"].exists and rx_feat_ids is not None:
        cf_ids = {r["SetupID"].strip() for r in parsed["CF_Events"].rows if r.get("SetupID", "").strip()}
        orphan_cf = sorted(cf_ids - rx_feat_ids)
        link["cf_events_orphan_setup_ids"] = len(orphan_cf)
        if orphan_cf:
            rep.errors.append(f"[Linkage CF_Events->RX_Features] {len(orphan_cf)} orphan SetupID(s): {orphan_cf[:10]}")

    if "MarketEdge" in parsed and parsed["MarketEdge"].exists and rx_feat_ids is not None:
        me_exec_ids = {
            r["ExecutedSetupID"].strip()
            for r in parsed["MarketEdge"].rows
            if r.get("WasExecuted", "").strip() in ("1", "true", "TRUE")
            and r.get("ExecutedSetupID", "").strip() not in ("", "0", "-1")
        }
        orphan_me = sorted(me_exec_ids - rx_feat_ids)
        link["market_edge_orphan_exec_setup_ids"] = len(orphan_me)
        if orphan_me:
            rep.errors.append(f"[Linkage MarketEdge->RX_Features] {len(orphan_me)} orphan ExecutedSetupID(s): {orphan_me[:10]}")

    # 3. Verify RX_*_Manifest.json internal consistency
    if rx_manifest_path is not None and rx_manifest_path.is_file():
        try:
            rxm = json.loads(rx_manifest_path.read_text(encoding="utf-8-sig"))
            m_rows = rxm.get("rows")
            m_ev = rxm.get("events")
            m_fcols = len(rxm.get("feature_columns", []))
            m_lcols = len(rxm.get("label_columns", []))
            if "RX_Features" in parsed and parsed["RX_Features"].exists:
                if m_rows != parsed["RX_Features"].data_rows:
                    rep.errors.append(f"[RX_Manifest] rows={m_rows} != RX_Features data_rows={parsed['RX_Features'].data_rows}")
                if m_fcols != parsed["RX_Features"].header_cols:
                    rep.errors.append(f"[RX_Manifest] feature_columns={m_fcols} != RX_Features cols={parsed['RX_Features'].header_cols}")
            if "RX_Labels" in parsed and parsed["RX_Labels"].exists:
                if m_rows != parsed["RX_Labels"].data_rows:
                    rep.errors.append(f"[RX_Manifest] rows={m_rows} != RX_Labels data_rows={parsed['RX_Labels'].data_rows}")
                if m_lcols != parsed["RX_Labels"].header_cols:
                    rep.errors.append(f"[RX_Manifest] label_columns={m_lcols} != RX_Labels cols={parsed['RX_Labels'].header_cols}")
            if "RX_SetupLifecycleEvents" in parsed and parsed["RX_SetupLifecycleEvents"].exists:
                if m_ev != parsed["RX_SetupLifecycleEvents"].data_rows:
                    rep.errors.append(f"[RX_Manifest] events={m_ev} != RX_SetupLifecycleEvents data_rows={parsed['RX_SetupLifecycleEvents'].data_rows}")
            link["rx_manifest_verified"] = True
        except Exception as exc:
            rep.errors.append(f"[RX_Manifest] Invalid JSON in {rx_manifest_path.name}: {exc}")
            link["rx_manifest_verified"] = False

    # 4. Verify RunManifest trade_summary against actual CSV data (Phase 2.1 mode)
    if manifest is not None:
        ts = manifest.get("trade_summary", {})
        if "RX_Features" in parsed and parsed["RX_Features"].exists:
            if int(ts.get("total_setups", -1)) != parsed["RX_Features"].data_rows:
                rep.errors.append(
                    f"[RunManifest trade_summary] total_setups={ts.get('total_setups')} != RX_Features rows={parsed['RX_Features'].data_rows}"
                )
        if "PositionOpenDataset" in parsed and parsed["PositionOpenDataset"].exists:
            po_rows = parsed["PositionOpenDataset"].rows
            if int(ts.get("total_positions", -1)) != len(po_rows):
                rep.errors.append(
                    f"[RunManifest trade_summary] total_positions={ts.get('total_positions')} != PositionOpenDataset rows={len(po_rows)}"
                )
            step_counts = Counter(int(r["StepNo"]) for r in po_rows if r.get("StepNo", "").isdigit())
            m_steps = ts.get("step_trade_counts", {})
            for s in range(1, 6):
                got = int(m_steps.get(f"step{s}", -1))
                exp = step_counts.get(s, 0)
                if got != exp:
                    rep.errors.append(
                        f"[RunManifest trade_summary] step{s}={got} != PositionOpenDataset StepNo=={s} count ({exp})"
                    )
        if "RX_Labels" in parsed and parsed["RX_Labels"].exists:
            censored_csv = sum(
                1 for r in parsed["RX_Labels"].rows
                if (r.get("IsCensored") or r.get("Censored") or "").strip() in ("1", "true", "TRUE")
            )
            if int(ts.get("censored_count", -1)) != censored_csv:
                rep.errors.append(
                    f"[RunManifest trade_summary] censored_count={ts.get('censored_count')} != RX_Labels IsCensored==1 ({censored_csv})"
                )
        sum_outcomes = (
            int(ts.get("tp_count", 0))
            + int(ts.get("stop_count", 0))
            + int(ts.get("eot_count", 0))
            + int(ts.get("other_closed_count", 0))
        )
        if sum_outcomes != int(ts.get("total_setups", -1)):
            rep.errors.append(
                f"[RunManifest trade_summary] tp({ts.get('tp_count')})+stop({ts.get('stop_count')})"
                f"+eot({ts.get('eot_count')})+other({ts.get('other_closed_count')})={sum_outcomes} != total_setups({ts.get('total_setups')})"
            )

    rep.linkage_summary = link


def verify_manifest_mode(target: Path, explicit_manifest: Optional[Path] = None) -> VerificationReport:
    if explicit_manifest is not None:
        mf_path = explicit_manifest
        run_dir = mf_path.parent
    else:
        run_dir = target
        mfs = sorted(run_dir.glob("FAM_RunManifest_*.json"))
        if not mfs:
            rep = VerificationReport(mode="MANIFEST_PHASE_2_1", target_path=str(target))
            rep.errors.append(
                f"No FAM_RunManifest_*.json found in {run_dir}. "
                f"If this is a pre-Phase-2.1 output folder (like test1/), re-run with --legacy."
            )
            return rep
        if len(mfs) > 1:
            rep = VerificationReport(mode="MANIFEST_PHASE_2_1", target_path=str(target))
            rep.errors.append(
                f"Multiple FAM_RunManifest_*.json files in same folder ({[p.name for p in mfs]}) — run folder is not isolated!"
            )
            return rep
        mf_path = mfs[0]

    rep = VerificationReport(mode="MANIFEST_PHASE_2_1", target_path=str(run_dir))

    try:
        manifest = json.loads(mf_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        rep.errors.append(f"[RunManifest] Failed to parse JSON {mf_path.name}: {exc}")
        return rep

    # Required top-level manifest fields
    required_keys = [
        "schema_version", "contract_phase", "status", "run_id", "run_folder_common",
        "ea_version", "build_commit", "compile_date", "symbol", "timeframe",
        "tester_mode", "initial_deposit", "first_processed_bar", "last_processed_bar",
        "deinit_reached", "trade_summary", "perf_audit", "write_errors_total",
        "copy_errors_total", "inputs", "files",
    ]
    for k in required_keys:
        if k not in manifest:
            rep.errors.append(f"[RunManifest] Missing required key: {k}")

    run_id = str(manifest.get("run_id", ""))
    status = str(manifest.get("status", ""))
    rep.run_id = run_id
    rep.manifest_status = status

    if manifest.get("schema_version") != "FAM_RUN_MANIFEST_V1":
        rep.errors.append(f"[RunManifest] Unexpected schema_version={manifest.get('schema_version')!r}")
    if not run_id:
        rep.errors.append("[RunManifest] Empty run_id")
    elif mf_path.name != f"FAM_RunManifest_{run_id}.json":
        rep.errors.append(f"[RunManifest] Filename {mf_path.name} does not match run_id {run_id}")
    if run_id and run_dir.name != run_id:
        rep.warnings.append(f"[RunManifest] Folder name '{run_dir.name}' differs from run_id '{run_id}'")

    if status != "COMPLETE":
        rep.errors.append(
            f"[RunManifest] status={status!r} (expected 'COMPLETE'); incomplete_reasons={manifest.get('incomplete_reasons')}"
        )
    if manifest.get("deinit_reached") is not True:
        rep.errors.append("[RunManifest] deinit_reached is not true (backtest crashed or terminated before OnDeinit)")
    if int(manifest.get("write_errors_total", 0)) != 0:
        rep.errors.append(f"[RunManifest] write_errors_total={manifest.get('write_errors_total')} (expected 0)")
    if int(manifest.get("copy_errors_total", 0)) != 0:
        rep.errors.append(f"[RunManifest] copy_errors_total={manifest.get('copy_errors_total')} (expected 0)")

    bc = str(manifest.get("build_commit", ""))
    if not bc:
        rep.errors.append("[RunManifest] build_commit is empty (must be commit hash or 'UNKNOWN')")
    elif bc == "UNKNOWN":
        rep.info.append("[RunManifest] build_commit='UNKNOWN' (honest compile-time default; define FAM_BUILD_COMMIT if injecting git SHA)")

    inputs_obj = manifest.get("inputs")
    if not isinstance(inputs_obj, dict) or len(inputs_obj) == 0:
        rep.errors.append("[RunManifest] inputs map is missing or empty")
    else:
        rep.info.append(f"[RunManifest] Recorded {len(inputs_obj)} runtime EA inputs")
        if len(inputs_obj) < 200:
            rep.warnings.append(f"[RunManifest] Expected ~219 inputs for v9.243, found {len(inputs_obj)}")

    # Check PERF_AUDIT section
    pa = manifest.get("perf_audit", {})
    if manifest.get("is_tester") is True:
        if pa.get("status") != "EXECUTED_AND_COPIED":
            rep.errors.append(f"[PERF_AUDIT] Expected status='EXECUTED_AND_COPIED', got {pa.get('status')!r}")
        if not pa.get("copy_verified"):
            rep.errors.append(f"[PERF_AUDIT] copy_verified=false (copy_error={pa.get('copy_error')!r})")
        if int(pa.get("src_bytes", 0)) <= 0 or int(pa.get("src_bytes", 0)) != int(pa.get("dst_bytes", -1)):
            rep.errors.append(
                f"[PERF_AUDIT] Byte-size verification mismatch: src_bytes={pa.get('src_bytes')} vs dst_bytes={pa.get('dst_bytes')}"
            )

    # Validate every listed file
    parsed: Dict[str, CsvInspectResult] = {}
    rx_manifest_path: Optional[Path] = None

    for entry in manifest.get("files", []):
        name = entry.get("name", "UNKNOWN")
        filename = entry.get("filename", "")
        expected = bool(entry.get("expected", False))
        fpath = run_dir / filename

        if not fpath.is_file():
            if expected:
                rep.errors.append(f"[{name}] Expected file missing in run folder: {filename}")
            rep.file_summaries.append({
                "name": name, "filename": filename, "exists": False,
                "size_bytes": 0, "data_rows": 0, "header_cols": 0,
                "expected_cols": entry.get("csv_dialect", {}).get("expected_columns", 0),
                "malformed_rows": 0,
                "status": "MISSING_EXPECTED" if expected else "ABSENT_OPTIONAL",
            })
            continue

        actual_sz = fpath.stat().st_size
        if name in EXPECTED_SCHEMAS:
            schema = EXPECTED_SCHEMAS[name]
            dial = entry.get("csv_dialect", {})
            delim = dial.get("delimiter") or schema["delimiter"]
            ecols = int(dial.get("expected_columns") or schema["expected_cols"])
            res = inspect_csv(name, fpath, delim, ecols, keep_rows=True)
            parsed[name] = res
            validate_csv_structure(rep, res, schema, manifest_entry=entry)
        else:
            # Non-CSV companion files (RX_Manifest.json, RX_DatasetQualityReport.html, PositionOpenSummary.txt)
            m_sz = int(entry.get("file_size_bytes", -1))
            ok = True
            if actual_sz == 0:
                rep.errors.append(f"[{name}] Non-CSV deliverable is 0 bytes: {filename}")
                ok = False
            if m_sz >= 0 and actual_sz != m_sz:
                rep.errors.append(f"[{name}] Manifest size {m_sz} != actual size {actual_sz}")
                ok = False
            if name == "RX_Manifest":
                rx_manifest_path = fpath
            rep.file_summaries.append({
                "name": name, "filename": filename, "exists": True,
                "size_bytes": actual_sz, "data_rows": 0, "header_cols": 0,
                "expected_cols": 0, "malformed_rows": 0,
                "status": "OK" if ok else "FAIL",
            })

    validate_cross_dataset_integrity(rep, parsed, rx_manifest_path, manifest=manifest)
    return rep


def verify_legacy_mode(folder: Path) -> VerificationReport:
    rep = VerificationReport(mode="LEGACY_PRE_PHASE_2_1", target_path=str(folder))
    discovered = discover_legacy_files(folder)

    if not discovered["FAM_RunManifest"]:
        rep.warnings.append("[Legacy] No FAM_RunManifest_<RunID>.json present (pre-Phase-2.1 output folder)")
    if not discovered["PerformanceAudit"]:
        rep.warnings.append("[Legacy] No PERF_AUDIT_*.csv present (Agent Sandbox file not copied in legacy runs)")
    if not discovered["CF_Events"]:
        rep.warnings.append("[Legacy] No CF_events_m*.csv present (Agent Sandbox file not copied or CF not triggered)")

    # Detect multi-run pollution (multiple stems in same folder)
    for key in ("DivergenceCandidates", "GannSignal", "RX_Features", "RX_Labels", "RX_SetupLifecycleEvents"):
        if len(discovered[key]) > 1:
            rep.errors.append(
                f"[{key}] Multiple files in folder ({[p.name for p in discovered[key]]}) — multi-run collision/mixing!"
            )

    parsed: Dict[str, CsvInspectResult] = {}
    core_required = [
        "DivergenceCandidates", "GannSignal", "MarketEdge",
        "RX_Features", "RX_Labels", "RX_SetupLifecycleEvents",
        "PositionOpenDataset", "StepPlacementResearch",
        "Step1_OutcomeComparison", "Step1_OutcomeComparison_Summary",
        "PositionOpenIndicatorStats", "ProfileStats",
    ]
    for name, schema in EXPECTED_SCHEMAS.items():
        paths = discovered.get(name, [])
        if not paths:
            if name in core_required:
                rep.errors.append(f"[{name}] Missing core dataset CSV in legacy folder")
            rep.file_summaries.append({
                "name": name, "filename": "(missing)", "exists": False,
                "size_bytes": 0, "data_rows": 0, "header_cols": 0,
                "expected_cols": schema["expected_cols"], "malformed_rows": 0,
                "status": "MISSING" if name in core_required else "ABSENT_OPTIONAL",
            })
            continue
        p = paths[0]
        res = inspect_csv(name, p, schema["delimiter"], schema["expected_cols"], keep_rows=True)
        parsed[name] = res
        validate_csv_structure(rep, res, schema, manifest_entry=None)

    # Check non-CSV companions
    rx_mf_path = discovered["RX_Manifest"][0] if discovered["RX_Manifest"] else None
    for cname in ("RX_Manifest", "RX_DatasetQualityReport", "PositionOpenSummary"):
        paths = discovered.get(cname, [])
        if not paths:
            rep.warnings.append(f"[{cname}] Companion file absent in legacy folder")
        else:
            p = paths[0]
            sz = p.stat().st_size
            if sz == 0:
                rep.errors.append(f"[{cname}] Empty companion file (0 bytes): {p.name}")
            rep.file_summaries.append({
                "name": cname, "filename": p.name, "exists": True,
                "size_bytes": sz, "data_rows": 0, "header_cols": 0,
                "expected_cols": 0, "malformed_rows": 0,
                "status": "OK" if sz > 0 else "FAIL",
            })

    validate_cross_dataset_integrity(rep, parsed, rx_mf_path, manifest=None)
    return rep


def print_report(rep: VerificationReport) -> None:
    print("=" * 96)
    print(f"FAM DATASET CONTRACT VERIFICATION REPORT")
    print("=" * 96)
    print(f"Mode            : {rep.mode}")
    print(f"Target Path     : {rep.target_path}")
    if rep.run_id:
        print(f"RunID           : {rep.run_id}")
    if rep.manifest_status:
        print(f"Manifest Status : {rep.manifest_status}")
    print(f"Overall Verdict : {'PASS' if rep.passed else 'FAIL'} "
          f"(errors={len(rep.errors)}, warnings={len(rep.warnings)})")
    print("-" * 96)
    print(f"{'Dataset':32s} {'Status':16s} {'Cols':>9s} {'Rows':>8s} {'Malformed':>9s} {'Bytes':>11s}  File")
    print("-" * 96)
    for fs in rep.file_summaries:
        cols_s = f"{fs['header_cols']}/{fs['expected_cols']}" if fs["expected_cols"] > 0 else "-"
        print(
            f"{fs['name']:32s} {fs['status']:16s} {cols_s:>9s} {fs['data_rows']:>8d} "
            f"{fs['malformed_rows']:>9d} {fs['size_bytes']:>11d}  {fs['filename']}"
        )
    print("-" * 96)
    if rep.linkage_summary:
        print("Relational & Primary-Key Summary:")
        for k, v in rep.linkage_summary.items():
            print(f"  - {k}: {v}")
        print("-" * 96)
    if rep.info:
        print("Info:")
        for m in rep.info:
            print(f"  [INFO] {m}")
    if rep.warnings:
        print("Warnings:")
        for m in rep.warnings:
            print(f"  [WARN] {m}")
    if rep.errors:
        print("Errors:")
        for m in rep.errors:
            print(f"  [ERR ] {m}")
    print("=" * 96)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Verify FAM Phase 2.1 RunFolder/Manifest or --legacy dataset folder against DATASET_CONTRACT.md."
    )
    ap.add_argument("target", nargs="?", help="Path to FAM run folder (or legacy output folder with --legacy)")
    ap.add_argument("--manifest", type=str, default=None, help="Explicit path to FAM_RunManifest_<RunID>.json")
    ap.add_argument("--legacy", action="store_true", help="Legacy mode for pre-Phase-2.1 output folders (e.g., test1/)")
    ap.add_argument("--json-report", type=str, default=None, help="Optional path to write full JSON verification report")
    args = ap.parse_args()

    if args.manifest:
        mf = Path(args.manifest).resolve()
        if not mf.is_file():
            print(f"ERROR: Manifest file not found: {mf}", file=sys.stderr)
            return 2
        rep = verify_manifest_mode(mf.parent, explicit_manifest=mf)
    else:
        if not args.target:
            ap.print_help()
            return 2
        folder = Path(args.target).resolve()
        if not folder.is_dir():
            print(f"ERROR: Directory not found: {folder}", file=sys.stderr)
            return 2
        if args.legacy:
            rep = verify_legacy_mode(folder)
        else:
            rep = verify_manifest_mode(folder)

    print_report(rep)

    if args.json_report:
        out_p = Path(args.json_report)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(rep)
        payload["passed"] = rep.passed
        out_p.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
