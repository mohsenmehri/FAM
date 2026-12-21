#!/usr/bin/env python3
"""
Phase 3 — Master Reproducible Pipeline Runner (Parts 1 through 6)
Executes all independent quantitative research modules against origin/main@316d0ac:File2
and verifies MQ5 4bf0b86 bit-identity before and after execution.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_quant_research.build_deliverables import build_all
from scripts.phase3_quant_research.common import (
    FILE2_ROOT_DEFAULT,
    OUT_DIR_DEFAULT,
    verify_mq5_untouched,
)
from scripts.phase3_quant_research.part1_stop_forensics import run_part1
from scripts.phase3_quant_research.part2_divergence_research import run_part2
from scripts.phase3_quant_research.part3_gann_research import run_part3
from scripts.phase3_quant_research.part4_risk_prediction import run_part4
from scripts.phase3_quant_research.part5_ladder_exit_research import run_part5


def main() -> int:
    ap = argparse.ArgumentParser(description="Run full Phase 3 Independent Quantitative Research pipeline.")
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()

    sha_before = verify_mq5_untouched()
    print(f"[Phase 3] MQ5 4bf0b86 verified untouched: {sha_before}")

    print("[Phase 3] 1/6 Running Part 1: Stop Forensics & 178 Screenshots Audit...")
    run_part1(args.file2_root, args.out_dir)

    print("[Phase 3] 2/6 Running Part 2: Divergence Research (1,091,196 candidates / 8 horizons)...")
    run_part2(args.file2_root, args.out_dir)

    print("[Phase 3] 3/6 Running Part 3: Gann Research (7,053 signals / 42,318 rows)...")
    run_part3(args.file2_root, args.out_dir)

    print("[Phase 3] 4/6 Running Part 4: Risk Prediction & Causal Walk-Forward (3 targets x 7 models)...")
    run_part4(args.file2_root, args.out_dir)

    print("[Phase 3] 5/6 Running Part 5: Ladder & Exit Research...")
    run_part5(args.file2_root, args.out_dir)

    print("[Phase 3] 6/6 Building Master CSVs & 14-sheet Excel Workbook...")
    build_all(args.file2_root, args.out_dir)

    sha_after = verify_mq5_untouched()
    assert sha_before == sha_after
    print(f"[Phase 3] ALL 6 PARTS COMPLETED SUCCESSFULLY. MQ5 SHA-256 unchanged: {sha_after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
