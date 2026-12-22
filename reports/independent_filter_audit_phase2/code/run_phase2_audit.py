#!/usr/bin/env python3
"""Master Runner for FAM Filter Research Phase 2 Independent Audit.

Reproduces ALL 17 output CSVs and the SHA-256 integrity manifest strictly from raw
File2 run files, V5.txt, and real 2014 MT5 tick CSV without modifying any EA source code.

Example usage:
  python run_phase2_audit.py \
    --run-dir /path/to/File2/Files/FAM_Runs/20140103_000000_T421755000_U889_A42298BB9_XAUUSD_PERIOD_M1 \
    --log-path /path/to/File2/Files/20261221.log \
    --ticks-csv /path/to/XAUUSD_201401012300_201405011138.csv \
    --v5-path /path/to/V5.txt \
    --atlas-dir /path/to/FAM_Stop_Atlas \
    --study-pdf /path/to/FAM_Stop_Study_FA.pdf \
    --out-dir ../results
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time

from common_data import build_unified_dataset
from mod1_reconciliation import (
    run_ablation_and_reconciliation,
    run_best_vs_first_audit,
    run_concurrency_unlocked_audit,
    run_h1_di_audit,
    run_rsi_and_lag_audit,
)
from mod2_risk_structure import (
    run_drawdown_and_concurrency_audit,
    run_gold_regime_and_2025q_audit,
    run_ladder_physics_audit,
)
from mod3_divergence_quality import run_divergence_quality_audit
from mod4_walkforward_stats import (
    run_master_statistical_tests,
    run_regime_stability,
    run_walkforward_reconciliation,
)
from mod5_export_decisions_and_hashes import (
    export_sha256_manifest,
    export_trade_decisions,
    export_yearly_comparison,
)


def main() -> None:
    t0 = time.time()
    ap = argparse.ArgumentParser(description="FAM Filter Research Phase 2 Independent Reproducible Audit")
    ap.add_argument("--run-dir", type=pathlib.Path, required=True, help="Extracted File2 FAM_Runs/<run_id> folder")
    ap.add_argument("--log-path", type=pathlib.Path, default=None, help="Optional raw MT5 UTF-16LE log (20261221.log)")
    ap.add_argument("--ticks-csv", type=pathlib.Path, default=None, help="Optional Jan-May 2014 MT5 tick CSV")
    ap.add_argument("--v5-path", type=pathlib.Path, default=None, help="Optional V5.txt source file (for SHA-256 manifest)")
    ap.add_argument("--atlas-dir", type=pathlib.Path, default=None, help="Optional FAM_Stop_Atlas dir (parity cross-check only)")
    ap.add_argument("--study-pdf", type=pathlib.Path, default=None, help="Optional FAM_Stop_Study_FA.pdf (for SHA-256 manifest)")
    ap.add_argument("--audit2-pdf", type=pathlib.Path, default=None, help="Optional Audit #2 PDF (for SHA-256 manifest)")
    ap.add_argument("--cache-dir", type=pathlib.Path, default=None, help="Optional temp cache dir for MarketEdge single-pass slice")
    ap.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent.parent / "results")
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    package_root = out_dir.parent

    print("[1/6] Building unified raw File2 dataset + streaming MarketEdge...")
    data = build_unified_dataset(
        run_dir=args.run_dir,
        log_path=args.log_path,
        atlas_dir=args.atlas_dir,
        cache_dir=args.cache_dir,
    )
    df = data["df"]
    print(f"      Loaded {len(df):,} setups | Stops={int(df['IsStop'].sum())} | Net=${df['NetPnL_True'].sum():.2f}")
    print(f"      Log StopOut check: {json.dumps(data['log_info'], default=str)}")
    print(f"      Atlas cross-check: {json.dumps(data['atlas_check'])}")

    print("[2/6] Running Module 1: Independent Reconciliation (Items 1-8)...")
    run_ablation_and_reconciliation(df, out_dir)
    run_h1_di_audit(df, out_dir)
    run_rsi_and_lag_audit(df, out_dir)
    conc_df, rej_df = run_concurrency_unlocked_audit(df, data["tds_all"], data["tds_me"], out_dir)
    run_best_vs_first_audit(df, data["paths"]["candidates"], args.ticks_csv, out_dir)

    print("[3/6] Running Module 2: Real Risk Structure & 2025 Quarterly Analysis...")
    run_ladder_physics_audit(df, data["pos"], out_dir)
    run_drawdown_and_concurrency_audit(df, out_dir)
    run_gold_regime_and_2025q_audit(df, out_dir)

    print("[4/6] Running Module 3: 9-Family Real-Time Divergence Quality & Dual LineClear Audit...")
    run_divergence_quality_audit(df, data["lc_me_summary"], out_dir)

    print("[5/6] Running Module 4: Unified Pre-Registered 3-Way Walk-Forward & Statistical Suite...")
    wf_df, u3_mask = run_walkforward_reconciliation(df, out_dir)
    run_regime_stability(df, u3_mask, out_dir)
    run_master_statistical_tests(df, out_dir)

    print("[6/6] Running Module 5: Exporting Per-Trade Ledger, Yearly Table & SHA-256 Manifest...")
    export_yearly_comparison(df, u3_mask, out_dir)
    export_trade_decisions(df, u3_mask, rej_df, out_dir)

    input_files = [
        ("Raw_RX_Features", data["paths"]["features"]),
        ("Raw_RX_Labels", data["paths"]["labels"]),
        ("Raw_TradingDivergenceSignals", data["paths"]["tds"]),
        ("Raw_GannSignal", data["paths"]["gann"]),
        ("Raw_PositionOpenDataset", data["paths"]["pos"]),
        ("Raw_StepPlacementResearch", data["paths"]["step"]),
        ("Raw_SetupLifecycleEvents", data["paths"]["lifecycle"]),
        ("Raw_DivergenceCandidates", data["paths"]["candidates"]),
        ("Raw_MarketEdge", data["paths"]["market_edge"]),
        ("Raw_MT5_Log", args.log_path),
        ("Raw_MT5_Ticks_2014Q1", args.ticks_csv),
        ("Source_V5_txt", args.v5_path),
        ("Ref_FAM_Stop_Study_PDF", args.study_pdf),
        ("Ref_Audit2_PDF", args.audit2_pdf),
    ]
    export_sha256_manifest(input_files, package_root, out_dir)
    print(f"DONE in {time.time() - t0:.1f}s! All 17 CSVs & SHA256SUMS.txt written to {out_dir}")


if __name__ == "__main__":
    main()
