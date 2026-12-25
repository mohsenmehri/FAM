#!/usr/bin/env python3
"""
FAM Phase 5.3 — Script 01 (Part 1: Statistical Repair)
Reloads real MT5 Phase 5.1 datasets (T00, T02, T01, T05), runs paired_mbb_corrected.py
with L = [1, 3, 6, 12] months and B = 20,000 replications (>= 10,000),
applies Holm-Bonferroni across all 12 pre-specified confirmatory tests,
and conducts a complete side-by-side audit comparing Phase 5.2 (legacy uncentered) vs Phase 5.3 (repaired centered).
"""

from __future__ import annotations

import pathlib
import sys
import numpy as np
import pandas as pd

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from paired_mbb_corrected import run_paired_mbb_suite, PRIMARY_METRICS, ALL_METRICS

REPO_ROOT = pathlib.Path("/home/user/FAM")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_3_Statistical_Repair"
RES_DIR = OUT_ROOT / "results"
CACHE_DIR = pathlib.Path("/tmp/fam_p53_cache")
RES_DIR.mkdir(parents=True, exist_ok=True)

RUNS = ("T00", "T02", "T01", "T05")
BLOCK_LENS = (1, 3, 6, 12)
N_BOOT = 20000
SEED = 20260503

PAIRS = [
    # 4 Pre-Specified Confirmatory Contrasts (x 3 Primary Metrics = 12 Confirmatory Tests!)
    ("T01", "T00", "CONFIRMATORY", "Strict RSI filter (T01) vs Unfiltered Baseline (T00)"),
    ("T02", "T00", "CONFIRMATORY", "Moderate RSI filter (T02) vs Unfiltered Baseline (T00)"),
    ("T05", "T00", "CONFIRMATORY", "Additive RSI+Gann filter (T05) vs Unfiltered Baseline (T00)"),
    ("T05", "T02", "CONFIRMATORY", "Additive Gann B3 subsidy (T05) vs Moderate RSI (T02)"),
    # 2 Exploratory Post-Hoc Filter-vs-Filter Contrasts
    ("T01", "T02", "EXPLORATORY", "Strict RSI (T01) vs Moderate RSI (T02)"),
    ("T05", "T01", "EXPLORATORY", "Additive RSI+Gann (T05) vs Strict RSI (T01)"),
]


def main():
    print(f"=== FAM Phase 5.3 Part 1: Paired Circular MBB Repair (B={N_BOOT:,}, L={BLOCK_LENS}m) ===")
    run_dfs = {}
    for r in RUNS:
        m = pd.read_pickle(CACHE_DIR / f"master_{r}.pkl")
        run_dfs[r] = m[m["IsCompleted"] == 1].copy()
        print(f"  Loaded {r}: {len(run_dfs[r]):,} completed setups, Net={run_dfs[r]['FinalProfit'].sum():+,.2f}")

    month_grid = pd.period_range("2014-01", "2026-08", freq="M").astype(str)
    assert len(month_grid) == 152

    pair_df, single_df = run_paired_mbb_suite(
        run_dfs=run_dfs,
        pairs=PAIRS,
        month_grid=month_grid,
        block_lengths=BLOCK_LENS,
        n_boot=N_BOOT,
        seed=SEED,
        metrics=ALL_METRICS,
        primary_metrics=PRIMARY_METRICS,
    )

    # Save top-level required deliverable: FAM_Phase_5_3_Bootstrap_Results.csv
    boot_csv = OUT_ROOT / "FAM_Phase_5_3_Bootstrap_Results.csv"
    pair_df.to_csv(boot_csv, index=False)
    single_df.to_csv(RES_DIR / "01_mbb_single_run_cis_repaired.csv", index=False)
    print(f"\nSaved {boot_csv} ({len(pair_df)} rows = 4 block lengths x 6 metrics x 6 pairs)")

    # Side-by-side comparison vs Phase 5.2 FAM_Phase_5_2_Statistical_Correction.csv
    p52_path = REPO_ROOT / "FAM_Phase_5_2_Research" / "FAM_Phase_5_2_Statistical_Correction.csv"
    p52 = pd.read_csv(p52_path)

    diff_rows = []
    for _, r52 in p52.iterrows():
        metric = r52["Metric"]
        comp = r52["Comparison"]
        tier = r52["Hypothesis_Tier"]
        for L in BLOCK_LENS:
            sub = pair_df[(pair_df["Block_L_Months"] == L) & (pair_df["Metric"] == metric) & (pair_df["Comparison"] == comp)]
            assert len(sub) == 1
            r53 = sub.iloc[0]

            p52_raw = float(r52[f"MBB_L{L}_p_TwoSided"])
            if tier == "PRE_SPECIFIED_CONFIRMATORY":
                p52_adj = float(r52[f"MBB_L{L}_p_Holm_AllConfirmatory_m12"]) if L in (3, 6, 12) else np.nan
                p53_adj = float(r53["p_Holm_Confirmatory_m12"])
                adj_label = "Holm12"
            else:
                p52_adj = float(r52[f"MBB_L{L}_p_BH_FDR_Exploratory"]) if L in (3, 6, 12) else np.nan
                p53_adj = float(r53["p_BH_FDR_Exploratory"])
                adj_label = "BH_FDR"

            sig52 = (p52_adj < 0.05) if pd.notna(p52_adj) else np.nan
            sig53 = p53_adj < 0.05
            flip = bool(sig52 != sig53) if pd.notna(sig52) else False

            diff_rows.append({
                "Block_L_Months": L,
                "Metric": metric,
                "Comparison": comp,
                "Hypothesis_Tier": tier,
                "Adjustment_Method": adj_label,
                "Diff_Obs": r53["Diff_Obs"],
                "Boot_Bias": r53["Boot_Bias"],
                "Boot_Skewness": r53["Boot_Skewness"],
                "P52_CI95_Lo": r52[f"MBB_L{L}_CI95_Lo"],
                "P52_CI95_Hi": r52[f"MBB_L{L}_CI95_Hi"],
                "P53_CI95_Pct_Lo": r53["CI95_Pct_Lo"],
                "P53_CI95_Pct_Hi": r53["CI95_Pct_Hi"],
                "P53_CI95_Basic_Lo": r53["CI95_Basic_Lo"],
                "P53_CI95_Basic_Hi": r53["CI95_Basic_Hi"],
                "P52_Raw_p_Uncentered": round(p52_raw, 6),
                "P53_Raw_p_Centered_Obs": r53["p_Raw_Centered_Obs"],
                "Delta_Raw_p_P53_minus_P52": round(r53["p_Raw_Centered_Obs"] - p52_raw, 6),
                "P52_Adj_p": round(p52_adj, 6) if pd.notna(p52_adj) else np.nan,
                "P53_Adj_p_Centered_Obs": round(p53_adj, 6),
                "Delta_Adj_p_P53_minus_P52": round(p53_adj - p52_adj, 6) if pd.notna(p52_adj) else np.nan,
                "P53_Adj_p_Centered_Mean_Diag": r53["p_Holm_MeanDiag_m12"] if tier == "PRE_SPECIFIED_CONFIRMATORY" else np.nan,
                "P52_Sig_05": sig52,
                "P53_Sig_05": sig53,
                "Significance_Flipped_05": flip,
                "NullTail_Left_Frac": r53["NullTail_Left_Frac"],
                "NullTail_Right_Frac": r53["NullTail_Right_Frac"],
            })

    diff_df = pd.DataFrame(diff_rows)
    diff_df.to_csv(RES_DIR / "01_mbb_p52_vs_p53_diff_audit.csv", index=False)

    print("\n=== ALL 12 PRE-SPECIFIED CONFIRMATORY TESTS AT L=6m: PHASE 5.2 (UNCENTERED) vs PHASE 5.3 (CENTERED) ===")
    c6 = diff_df[(diff_df["Block_L_Months"] == 6) & (diff_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY")]
    print(c6[[
        "Metric", "Comparison", "Diff_Obs", "Boot_Skewness",
        "P52_Raw_p_Uncentered", "P53_Raw_p_Centered_Obs",
        "P52_Adj_p", "P53_Adj_p_Centered_Obs", "P53_Adj_p_Centered_Mean_Diag",
        "P52_Sig_05", "P53_Sig_05", "Significance_Flipped_05"
    ]].to_string(index=False))

    print("\n=== BLOCK-LENGTH SENSITIVITY (L=1, 3, 6, 12m) FOR ALL 12 CONFIRMATORY TESTS (Holm-12 p) ===")
    c_all = pair_df[pair_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"]
    piv_h = c_all.pivot(index=["Metric", "Comparison"], columns="Block_L_Months", values="p_Holm_Confirmatory_m12")
    piv_r = c_all.pivot(index=["Metric", "Comparison"], columns="Block_L_Months", values="p_Raw_Centered_Obs")
    out_sens = pd.concat({"Raw_p": piv_r, "Holm12_p": piv_h}, axis=1)
    print(out_sens.to_string())

    flips = diff_df[diff_df["Significance_Flipped_05"] == True]
    print(f"\n=== TOTAL SIGNIFICANCE FLIPS (alpha=0.05) BETWEEN PHASE 5.2 AND PHASE 5.3: {len(flips)} ===")
    if len(flips):
        print(flips[["Block_L_Months", "Metric", "Comparison", "P52_Adj_p", "P53_Adj_p_Centered_Obs", "P52_Sig_05", "P53_Sig_05"]].to_string(index=False))

    print("\n[DONE] Script 01 finished cleanly.")


if __name__ == "__main__":
    main()
