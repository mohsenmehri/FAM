#!/usr/bin/env python3
"""
FAM Stage 8.0 — Independent MT5 Backtest Integrity & Completeness Audit
Script 01: Archive Integrity (CRC32 + SHA-256), Complete File Inventory, and 11-Build Completeness Matrix.

Strictly Read-Only over raw archives and extracted files in /tmp/stage8_0_raw
and frozen Stage 7 / Stage 7.1 reference artifacts.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import re
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "FAM_Stage8_0_Backtest_Integrity_Audit" / "results"
RAW_ARCHIVES_DIR = Path("/tmp/stage8_0_raw/archives")
RAW_EXTRACTED_DIR = Path("/tmp/stage8_0_raw/extracted")

PINNED_MAIN_SHA = "7f157cce61bc94da6091890d9147d3c452e85864"
PINNED_STAGE7_SHA = "0e9c6ebdaa2880feb8e2d6b6d99aca6ccdc3ad8f"
PINNED_STAGE7_1_SHA = "d0f47ef7222524e16274d25ac12a7706645eb486"


def load_expected_106_cols_from_frozen_v42() -> List[str]:
    """Read EXPECTED_106_COLS directly from frozen Validator v4.2 without modifying it."""
    v42_path = REPO_ROOT / "FAM_Stage7_Adaptive_Hybrid_MT5_Builds" / "validator" / "validate_stage7_v4_2.py"
    tree = ast.parse(v42_path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "EXPECTED_106_COLS":
                    return ast.literal_eval(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "EXPECTED_106_COLS":
            return ast.literal_eval(node.value)
    raise RuntimeError("EXPECTED_106_COLS not found in frozen validate_stage7_v4_2.py")


EXPECTED_106_COLS = load_expected_106_cols_from_frozen_v42()

ORDERED_11_BUILDS: List[Tuple[str, int, float]] = [
    ("S7_R0_CONTROL", 1, -1.3185),
    ("S7_R1_REFERENCE", 6, -1.3185),
    ("S7_HC1", 10, -1.3185),
    ("S7_HC4", 11, -1.3185),
    ("S7_HB1", 12, -1.3185),
    ("S7_HB5", 13, -1.3185),
    ("S7_HHR2", 14, -1.3185),
    ("S7_HB4_STEAM", 15, -1.3185),
    ("S7_HC6_STEAM", 16, -1.3185),
    ("S7_HB1_NO_DBPS", 17, -1.3185),
    ("S7_HB5_T01_SOFT", 18, -0.80),
]


def hash_file_crc32_sha256(path: Path) -> Tuple[int, str, str]:
    h = hashlib.sha256()
    crc = 0
    size = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            crc = zlib.crc32(chunk, crc)
            h.update(chunk)
    return size, f"{crc & 0xFFFFFFFF:08x}", h.hexdigest()


def detect_encoding(path: Path) -> str:
    with path.open("rb") as f:
        head = f.read(4)
    if head.startswith(b"\xff\xfe"):
        return "utf-16-le-bom"
    if head.startswith(b"\xfe\xff"):
        return "utf-16-be-bom"
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if len(head) >= 4 and head[1] == 0 and head[3] == 0:
        return "utf-16-le"
    return "utf-8"


def check_signalgate_schema(path: Path) -> Tuple[int, bool, int]:
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        header = next(csv.reader([f.readline()]))
        row_cnt = sum(1 for _ in f)
    return len(header), (header == EXPECTED_106_COLS), row_cnt


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Verify pinned origin/main Div/ tree directly from git
    git_div_tree = subprocess.check_output(
        ["git", "ls-tree", "-r", "-l", PINNED_MAIN_SHA, "--", "Div/"],
        cwd=REPO_ROOT,
        text=True,
    ).splitlines()
    git_all_tree = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", PINNED_MAIN_SHA],
        cwd=REPO_ROOT,
        text=True,
    ).splitlines()
    hhr2_hits_anywhere = [p for p in git_all_tree if "HHR2" in p.upper()]

    # 1. Hash all raw archive parts & verify combined ZIP CRC32
    archive_rows = []
    archive_summary_by_build: Dict[str, dict] = {}
    for bid, mode, thr in ORDERED_11_BUILDS:
        adir = RAW_ARCHIVES_DIR / bid
        if not adir.exists():
            archive_summary_by_build[bid] = {
                "folder_exists_on_main": False,
                "archive_parts": 0,
                "archive_total_bytes": 0,
                "zip_crc32_ok": False,
                "zip_bad_member": "MISSING",
            }
            continue
        parts = sorted(p for p in adir.iterdir() if p.is_file() and not p.name.endswith(".combined.zip"))
        main_zip = adir / f"{bid}.zip"
        comb_zip = Path("/tmp/stage8_0_raw") / f"{bid}_verify.zip"
        bad_member = "NO_ZIP"
        zip_crc_ok = False
        if main_zip.exists():
            if comb_zip.exists():
                comb_zip.unlink()
            if len(parts) > 1:
                subprocess.run(
                    ["zip", "-q", "-s", "0", str(main_zip), "--out", str(comb_zip)],
                    check=True,
                )
                target_zip = comb_zip
            else:
                target_zip = main_zip
            with zipfile.ZipFile(target_zip, "r") as zf:
                bad = zf.testzip()
                bad_member = "NONE" if bad is None else str(bad)
                zip_crc_ok = (bad is None)
            if comb_zip.exists():
                comb_zip.unlink()
        tot_b = 0
        for p in parts:
            sz, crc, sha = hash_file_crc32_sha256(p)
            tot_b += sz
            archive_rows.append({
                "BuildID": bid,
                "PartFile": p.name,
                "Bytes": sz,
                "CRC32": crc,
                "SHA256": sha,
                "CombinedZipTestCRC": "OK" if zip_crc_ok else f"FAIL:{bad_member}",
            })
        archive_summary_by_build[bid] = {
            "folder_exists_on_main": True,
            "archive_parts": len(parts),
            "archive_total_bytes": tot_b,
            "zip_crc32_ok": zip_crc_ok,
            "zip_bad_member": bad_member,
        }

    with (OUT_DIR / "01_archive_parts_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["BuildID", "PartFile", "Bytes", "CRC32", "SHA256", "CombinedZipTestCRC"])
        w.writeheader()
        w.writerows(archive_rows)

    # 2. Hash all extracted files & classify into completeness matrix
    extracted_rows = []
    matrix_rows = []

    for bid, mode, thr in ORDERED_11_BUILDS:
        asum = archive_summary_by_build[bid]
        edir = RAW_EXTRACTED_DIR / bid
        if not edir.exists():
            matrix_rows.append({
                "BuildID": bid,
                "ExpectedMode": mode,
                "ExpectedThreshold": thr,
                "FolderExistsOnMain": False,
                "ArchiveParts": 0,
                "ArchiveBytes": 0,
                "ArchiveCRC32_OK": False,
                "ExtractedFileCount": 0,
                "ExtractedTotalBytes": 0,
                "JournalLog_Count": 0,
                "JournalLog_File": "",
                "JournalLog_Bytes": 0,
                "JournalLog_Encoding": "",
                "SignalGate_Count": 0,
                "SignalGate_106Cols_Exact": False,
                "SignalGate_TotalRows": 0,
                "RX_Features_Count": 0,
                "RX_Labels_Count": 0,
                "RX_LifecycleEvents_Count": 0,
                "RX_Manifest_Count": 0,
                "RX_QualityReportHTML_Stub_Count": 0,
                "FAM_R33_Count": 0,
                "FAM_R34B_Count": 0,
                "FAM_R35C_Count": 0,
                "Limits_FAM_R35C_Count": 0,
                "FAM_R35D_Count": 0,
                "FAM_R36B_Count": 0,
                "DivergenceCandidates_Count": 0,
                "DivergenceCandidates_Bytes": 0,
                "GannSignal_Count": 0,
                "GannSignal_Bytes": 0,
                "ProfileStats_Count": 0,
                "StepPlacementResearch_Count": 0,
                "Step1_OutcomeComparison_Count": 0,
                "Step1_OutcomeComparison_Summary_Count": 0,
                "PositionOpenDataset_Count": 0,
                "PositionOpenIndicatorStats_Count": 0,
                "PositionOpenSummary_Count": 0,
                "MarketEdge_Count": 0,
                "StopScreenshots_PNG_Count": 0,
                "Official_MT5_HTML_XML_Report_Count": 0,
                "MQ5_File_Count": 0,
                "EX5_File_Count": 0,
                "SET_File_Count": 0,
                "CompileLog_Count": 0,
                "TimestampEpochsObserved": "",
                "Notes": "ABSENT from origin/main Div/ and entire repo tree",
            })
            continue

        files = sorted(p for p in edir.rglob("*") if p.is_file())
        tot_ext_bytes = 0
        for p in files:
            rel = str(p.relative_to(edir))
            sz, crc, sha = hash_file_crc32_sha256(p)
            tot_ext_bytes += sz
            extracted_rows.append({
                "BuildID": bid,
                "RelPath": rel,
                "Bytes": sz,
                "CRC32": crc,
                "SHA256": sha,
            })

        def match_names(pat: str) -> List[Path]:
            rx = re.compile(pat, re.I)
            return [p for p in files if rx.search(p.name)]

        logs = match_names(r"\.log$")
        sg_files = match_names(r"^Phase5_SignalGate_.*\.csv$")
        sg_all_106 = bool(sg_files)
        sg_total_rows = 0
        for sgp in sg_files:
            ncols, ok106, nrows = check_signalgate_schema(sgp)
            sg_all_106 = sg_all_106 and ok106 and (ncols == 106)
            sg_total_rows += nrows

        rx_feat = match_names(r"^RX_.*_Features\.csv$")
        rx_lbl = match_names(r"^RX_.*_Labels\.csv$")
        rx_ev = match_names(r"^RX_.*_SetupLifecycleEvents\.csv$")
        rx_man = match_names(r"^RX_.*_Manifest\.json$")
        rx_qhtml = match_names(r"^RX_.*_DatasetQualityReport\.html?$")

        r33 = match_names(r"^FAM_R33_.*\.csv$")
        r34b = match_names(r"^FAM_R34B_.*\.csv$")
        r35c = match_names(r"^FAM_R35C_.*\.csv$")
        lim_r35c = match_names(r"^Limits_FAM_R35C_.*\.csv$")
        r35d = match_names(r"^FAM_R35D_.*\.csv$")
        r36b = match_names(r"^FAM_R36B_.*\.csv$")

        divc = match_names(r"DivergenceCandidates\.csv$")
        gann = match_names(r"GannSignal\.csv$")
        prof = match_names(r"^ProfileStats_.*\.csv$")
        stepp = match_names(r"^StepPlacementResearch_.*\.csv$")
        step1 = match_names(r"^Step1_OutcomeComparison_XAUUSD\.csv$")
        step1_sum = match_names(r"^Step1_OutcomeComparison_Summary_.*\.csv$")
        posds = match_names(r"^PositionOpenDataset_.*\.csv$")
        posind = match_names(r"^PositionOpenIndicatorStats_.*\.csv$")
        possum = match_names(r"^PositionOpenSummary_.*\.txt$")
        medge = match_names(r"^MarketEdge_.*\.csv$")
        pngs = [p for p in files if p.suffix.lower() == ".png"]

        # Official MT5 Strategy Tester HTML/XML report (explicitly exclude RX_*_DatasetQualityReport.html stub!)
        off_reports = [
            p for p in files
            if p.suffix.lower() in (".htm", ".html", ".xml")
            and "DatasetQualityReport" not in p.name
        ]
        mq5s = [p for p in files if p.suffix.lower() == ".mq5"]
        ex5s = [p for p in files if p.suffix.lower() == ".ex5"]
        sets = [p for p in files if p.suffix.lower() == ".set"]
        compile_logs = [p for p in files if "compile" in p.name.lower()]

        epochs = sorted({
            m.group(1)
            for p in files
            for m in re.finditer(r"_(1\d{9})(?:_|\.)", p.name)
        })

        notes = []
        if len(epochs) > 1:
            notes.append(f"DUAL_TIMESTAMP_SETS:{'|'.join(epochs)}")
        if not off_reports:
            notes.append("NO_OFFICIAL_MT5_HTML_XML_REPORT")
        if not ex5s:
            notes.append("NO_EX5_MQ5_SET_COMPILELOG")

        matrix_rows.append({
            "BuildID": bid,
            "ExpectedMode": mode,
            "ExpectedThreshold": thr,
            "FolderExistsOnMain": True,
            "ArchiveParts": asum["archive_parts"],
            "ArchiveBytes": asum["archive_total_bytes"],
            "ArchiveCRC32_OK": asum["zip_crc32_ok"],
            "ExtractedFileCount": len(files),
            "ExtractedTotalBytes": tot_ext_bytes,
            "JournalLog_Count": len(logs),
            "JournalLog_File": "|".join(p.name for p in logs),
            "JournalLog_Bytes": sum(p.stat().st_size for p in logs),
            "JournalLog_Encoding": "|".join(detect_encoding(p) for p in logs),
            "SignalGate_Count": len(sg_files),
            "SignalGate_106Cols_Exact": sg_all_106,
            "SignalGate_TotalRows": sg_total_rows,
            "RX_Features_Count": len(rx_feat),
            "RX_Labels_Count": len(rx_lbl),
            "RX_LifecycleEvents_Count": len(rx_ev),
            "RX_Manifest_Count": len(rx_man),
            "RX_QualityReportHTML_Stub_Count": len(rx_qhtml),
            "FAM_R33_Count": len(r33),
            "FAM_R34B_Count": len(r34b),
            "FAM_R35C_Count": len(r35c),
            "Limits_FAM_R35C_Count": len(lim_r35c),
            "FAM_R35D_Count": len(r35d),
            "FAM_R36B_Count": len(r36b),
            "DivergenceCandidates_Count": len(divc),
            "DivergenceCandidates_Bytes": sum(p.stat().st_size for p in divc),
            "GannSignal_Count": len(gann),
            "GannSignal_Bytes": sum(p.stat().st_size for p in gann),
            "ProfileStats_Count": len(prof),
            "StepPlacementResearch_Count": len(stepp),
            "Step1_OutcomeComparison_Count": len(step1),
            "Step1_OutcomeComparison_Summary_Count": len(step1_sum),
            "PositionOpenDataset_Count": len(posds),
            "PositionOpenIndicatorStats_Count": len(posind),
            "PositionOpenSummary_Count": len(possum),
            "MarketEdge_Count": len(medge),
            "StopScreenshots_PNG_Count": len(pngs),
            "Official_MT5_HTML_XML_Report_Count": len(off_reports),
            "MQ5_File_Count": len(mq5s),
            "EX5_File_Count": len(ex5s),
            "SET_File_Count": len(sets),
            "CompileLog_Count": len(compile_logs),
            "TimestampEpochsObserved": "|".join(epochs),
            "Notes": "; ".join(notes),
        })

    with (OUT_DIR / "01_extracted_files_sha256_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["BuildID", "RelPath", "Bytes", "CRC32", "SHA256"])
        w.writeheader()
        w.writerows(extracted_rows)

    with (OUT_DIR / "01_file_completeness_matrix.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(matrix_rows[0].keys()))
        w.writeheader()
        w.writerows(matrix_rows)

    # Also check cross-build identical SHA256 for DivergenceCandidates / GannSignal / ProfileStats
    shared_hashes: Dict[str, Dict[str, str]] = {}
    for row in extracted_rows:
        bn = Path(row["RelPath"]).name
        if bn.endswith("DivergenceCandidates.csv"):
            key = "DivergenceCandidates"
        elif bn.endswith("GannSignal.csv"):
            key = "GannSignal"
        elif bn == "ProfileStats_XAUUSD_D_FULL.csv":
            key = "ProfileStats_XAUUSD_D_FULL.csv"
        else:
            continue
        shared_hashes.setdefault(key, {})[f"{row['BuildID']}::{bn}"] = f"{row['SHA256'][:16]} ({row['Bytes']}B)"

    summary = {
        "pinned_main_sha": PINNED_MAIN_SHA,
        "pinned_stage7_sha": PINNED_STAGE7_SHA,
        "pinned_stage7_1_sha": PINNED_STAGE7_1_SHA,
        "git_div_entry_count": len(git_div_tree),
        "hhr2_hits_anywhere_on_main": hhr2_hits_anywhere,
        "present_builds": sum(1 for r in matrix_rows if r["FolderExistsOnMain"]),
        "missing_builds": [r["BuildID"] for r in matrix_rows if not r["FolderExistsOnMain"]],
        "total_archive_parts": len(archive_rows),
        "total_extracted_files": len(extracted_rows),
        "total_extracted_bytes": sum(r["Bytes"] for r in extracted_rows),
        "all_archives_crc32_ok": all(r["ArchiveCRC32_OK"] for r in matrix_rows if r["FolderExistsOnMain"]),
        "shared_unprefixed_file_hashes": shared_hashes,
    }
    (OUT_DIR / "01_archive_inventory_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(json.dumps(summary, indent=2))
    print("\n11-Build Completeness Overview:")
    for r in matrix_rows:
        print(
            f"  {r['BuildID']:16s} | exists={str(r['FolderExistsOnMain']):5s} | parts={r['ArchiveParts']} | "
            f"files={r['ExtractedFileCount']:2d} | SG={r['SignalGate_Count']} (106={r['SignalGate_106Cols_Exact']}, rows={r['SignalGate_TotalRows']}) | "
            f"PNGs={r['StopScreenshots_PNG_Count']:2d} | OffRpt={r['Official_MT5_HTML_XML_Report_Count']} | "
            f"EX5={r['EX5_File_Count']} | epochs={r['TimestampEpochsObserved']}"
        )


if __name__ == "__main__":
    main()
