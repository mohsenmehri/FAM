#!/usr/bin/env python3
"""Master Runner for Phase 2.1 Methodological Corrections (100% Isolated from Phase 2).

Addresses all 7 methodological review items without modifying any EA code or any Phase 2 outputs:
  1. CloseTime-ordered closed_max_dd & event-driven overlapping-trade equity DD fix
  2. Moving Block Bootstrap (MBB), Stationary Bootstrap (SB), & Circular Block Bootstrap (CBB)
     with Politis-White (2004/2009) automatic optimal block length diagnostics
  3. Temporally-dependent White's Reality Check (Max-Mean, Studentized Max-T, HAC & Hansen SPA)
  4. Full sensitivity to block length L in {1, 2, 3, 4, 5, 6, 9, 12} months
  5. Strict In-Sample (2014-2018) vs Out-of-Sample (2019-2024, 2025, 2019-2025) Logistic Regression
     + separate BH-FDR + zero-refit Frozen-IS OOS LogLoss/Brier/AUC predictive lift
  6. Exhaustive Walk-Forward sensitivity to Top-K (1..49), Train/Val window design, DD fix, & objective
  7. Direct numerical Before-vs-After comparison + Phase 2 immutability check + SHA-256 manifest
"""
from __future__ import annotations

import argparse
import pathlib
import time

from fix_common import load_phase2_1_dataset
from fix1_drawdown_audit import run_drawdown_fix_audit
from fix2_block_bootstrap_and_wrc import run_block_bootstrap_and_wrc
from fix3_logistic_is_oos_fdr import run_logistic_is_oos_audit
from fix4_walkforward_sensitivity import run_walkforward_sensitivity
from fix5_comparison_and_manifest import (
    build_before_vs_after_table,
    export_phase2_1_sha256_manifest,
    verify_phase2_untouched,
)


def main() -> None:
    t0 = time.time()
    ap = argparse.ArgumentParser(description="FAM Phase 2.1 Methodological Corrections Audit")
    ap.add_argument("--run-dir", type=pathlib.Path, required=True)
    ap.add_argument("--log-path", type=pathlib.Path, default=None)
    ap.add_argument("--cache-dir", type=pathlib.Path, default=None)
    ap.add_argument(
        "--phase2-root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parents[2] / "independent_filter_audit_phase2",
    )
    ap.add_argument(
        "--out-dir",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parent.parent / "results",
    )
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    package_root = out_dir.parent
    phase2_root = args.phase2_root.resolve()

    print("[0/6] Verifying Phase 2 outputs are 100% untouched (SHA-256 check)...")
    checked, matched, mismatches = verify_phase2_untouched(phase2_root)
    print(f"      Phase 2 files verified: {matched}/{checked} exact SHA-256 match; mismatches={len(mismatches)}")
    if mismatches:
        raise RuntimeError(f"Phase 2 immutability violation: {mismatches}")

    print("[1/6] Loading unified raw File2 dataset + patching SetupID=5742 CloseTime_dt...")
    data = load_phase2_1_dataset(run_dir=args.run_dir, log_path=args.log_path, cache_dir=args.cache_dir)
    df = data["df"]
    print(f"      Loaded {len(df):,} setups | NaT CloseTime={int(df['CloseTime_dt'].isna().sum())} | Net=${df['NetPnL_True'].sum():.2f}")

    print("[2/6] Running Fix 1: CloseTime-ordered & Overlap-Aware Drawdown Audit...")
    dd_df = run_drawdown_fix_audit(df, out_dir)

    print("[3/6] Running Fixes 2, 3 & 4: Temporal Dependence, MBB/SB/CBB Sensitivity & Dependent White's Reality Check...")
    diag_df, boot_df, wrc_df = run_block_bootstrap_and_wrc(df, out_dir)

    print("[4/6] Running Fix 5: Strict IS/OOS Logistic Regression, Separate BH-FDR & Frozen-IS Predictive Lift...")
    logit_df = run_logistic_is_oos_audit(df, out_dir)

    print("[5/6] Running Fix 6: Walk-Forward Sensitivity to Top-K, Train/Val Windows, DD Fix & Objective...")
    wf_df = run_walkforward_sensitivity(df, out_dir)

    print("[6/6] Running Fix 7: Before-vs-After Numerical Comparison & SHA-256 Manifest...")
    build_before_vs_after_table(dd_df, boot_df, wrc_df, logit_df, wf_df, phase2_root, out_dir)

    input_files = [
        ("Raw_RX_Features", data["paths"]["features"]),
        ("Raw_RX_Labels", data["paths"]["labels"]),
        ("Raw_TradingDivergenceSignals", data["paths"]["tds"]),
        ("Raw_GannSignal", data["paths"]["gann"]),
        ("Raw_PositionOpenDataset", data["paths"]["pos"]),
        ("Raw_StepPlacementResearch", data["paths"]["step"]),
        ("Raw_SetupLifecycleEvents", data["paths"]["lifecycle"]),
        ("Raw_MarketEdge", data["paths"]["market_edge"]),
        ("Raw_MT5_Log", args.log_path),
    ]
    export_phase2_1_sha256_manifest(input_files, phase2_root, package_root, out_dir)
    print(f"DONE in {time.time() - t0:.1f}s! All 8 CSVs & SHA256SUMS.txt written to {out_dir}")


if __name__ == "__main__":
    main()
