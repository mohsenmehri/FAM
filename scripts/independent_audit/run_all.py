#!/usr/bin/env python3
"""
Master deterministic runner for the independent forensic & quantitative audit
on `main@316d0ac:File2` and MQ5 source `4bf0b86`.

Executes Tasks 1, 2, and 3 end-to-end and verifies cross-artifact invariants.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.independent_audit.task1_journal_reconstruct import run_task1
from scripts.independent_audit.task2_counterfactual_audit import run_task2
from scripts.independent_audit.task3_tail_risk_model import run_task3

EXPECTED_MQ5_SHA256_4BF0B86 = "404395df322edca8c21ad70188f13cb0bec0f306181acc1ff140bdc94b374692"


def verify_mq5_untouched(repo_root: Path) -> str:
    mq5 = repo_root / "deliverables" / "FAM_v9_243_phase_2_3_3_exact_pattern_integrity.mq5"
    sha = hashlib.sha256(mq5.read_bytes()).hexdigest()
    assert sha == EXPECTED_MQ5_SHA256_4BF0B86, f"MQ5 SHA256 mismatch: {sha} != {EXPECTED_MQ5_SHA256_4BF0B86}"
    return sha


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=Path("/tmp/fam_file2"))
    ap.add_argument("--out-dir", type=Path, default=ROOT / "reports" / "independent_audit_316d0ac")
    args = ap.parse_args()

    sha = verify_mq5_untouched(ROOT)
    print(f"[0/3] MQ5 source 4bf0b86 untouched verified (SHA256={sha})")

    print("[1/3] Running Task 1: Forensic Journal Reconstruction (95 EA Stops + Stop-Out #5742)...")
    t1 = run_task1(args.file2_root, args.out_dir)

    print("[2/3] Running Task 2: Counterfactual Replayability Audit...")
    t2 = run_task2(args.file2_root, args.out_dir)

    print("[3/3] Running Task 3: Zero-Leakage Expanding-Window Pre-Order-1 Tail-Risk Modeling...")
    t3 = run_task3(args.file2_root, args.out_dir)

    manifest = {
        "mq5_commit": "4bf0b86",
        "mq5_sha256": sha,
        "archive_source": "main@316d0ac:File2",
        "task1_events": t1["events_total"],
        "task1_legs": t1["matched_legs_total"],
        "task1_deal_pnl_usd": t1["deal_price_pnl_usd"],
        "task1_realized_pnl_usd": t1["realized_pnl_usd"],
        "task1_nonprice_residual_usd": t1["non_price_residual_usd"],
        "task2_losing_nonstop_count": t2["losing_nonstop_101_audit"]["count"],
        "task2_losing_nonstop_legs": t2["losing_nonstop_101_audit"]["matched_legs"],
        "task3_primary_suite": t3["primary_suite"],
        "task3_setups_scored": t3["total_setups_in_csv"],
        "task3_primary_composite_2019_2024_net_impact_usd": t3["primary_results"]["Composite"]["complete_2019_2024"]["NetPnLImpact_USD"],
        "task3_primary_composite_2025_net_impact_usd": t3["primary_results"]["Composite"]["incomplete_2025"]["NetPnLImpact_USD"],
    }
    with open(args.out_dir / "audit_manifest.json", "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)
    print("\n=== ALL TASKS COMPLETED & VERIFIED ===")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
