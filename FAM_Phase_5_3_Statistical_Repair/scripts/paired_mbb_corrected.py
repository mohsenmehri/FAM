#!/usr/bin/env python3
"""
FAM Phase 5.3 — Reusable Module: paired_mbb_corrected.py
---------------------------------------------------------------------------
Paired Circular Moving Block Bootstrap (MBB) with:
  1) Exact reconstruction of Stop Rate, Expectancy, Profit Factor (and Step4+/Step5/Net)
     STRICTLY from summed monthly sufficient statistics (NEVER averaging monthly rates).
  2) Null-centered two-sided Bootstrap p-values centered around the observed effect d_obs
     (Hall & Wilson, 1991, Biometrics 47(2):757-762; Phipson & Smyth, 2010 finite-B +1):
         d_null* = d_boot* - d_obs
         p_centered = (1 + count(|d_boot* - d_obs| >= |d_obs|)) / (B_valid + 1)
     Alongside transparent diagnostic metrics:
       - p_centered_mean  : (1 + count(|d_boot* - mean(d_boot*)| >= |d_obs|)) / (B_valid + 1)
       - p_legacy_uncent  : 2 * min(P(d_boot* <= 0), P(d_boot* >= 0))  [Phase 5.2 legacy check]
       - 95% Percentile CI [q2.5, q97.5] AND 95% Basic/Pivotal CI [2*d_obs - q97.5, 2*d_obs - q2.5]
       - Bootstrap bias (mean(d*) - d_obs) and skewness
  3) Exact Holm-Bonferroni step-down adjustment (and Benjamini-Hochberg FDR for exploratory tests).

All methods are pure, deterministic, vectorized, and self-verified against trade-level totals.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Sequence, Tuple
import numpy as np
import pandas as pd
from scipy import stats


PRIMARY_METRICS = ("Stop_Rate_Pct", "Expectancy_USD", "Profit_Factor")
ALL_METRICS = (
    "Stop_Rate_Pct",
    "Expectancy_USD",
    "Profit_Factor",
    "Step4Plus_Rate_Pct",
    "Step5_Rate_Pct",
    "Total_Net_USD",
)


def holm_bonferroni(pvals: Sequence[float]) -> np.ndarray:
    """Exact Holm-Bonferroni step-down FWER-adjusted p-values."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    if m == 0:
        return np.array([], dtype=float)
    order = np.argsort(p)
    adj_sorted = np.empty(m, dtype=float)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = (m - rank) * p[idx]
        running_max = max(running_max, val)
        adj_sorted[rank] = min(1.0, running_max)
    out = np.empty(m, dtype=float)
    out[order] = adj_sorted
    return out


def bh_fdr(pvals: Sequence[float]) -> np.ndarray:
    """Exact Benjamini-Hochberg step-up FDR q-values."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    if m == 0:
        return np.array([], dtype=float)
    order = np.argsort(p)
    q_sorted = np.empty(m, dtype=float)
    running_min = 1.0
    for rank in range(m - 1, -1, -1):
        idx = order[rank]
        val = (m / (rank + 1.0)) * p[idx]
        running_min = min(running_min, val)
        q_sorted[rank] = min(1.0, running_min)
    out = np.empty(m, dtype=float)
    out[order] = q_sorted
    return out


def build_monthly_sufficient_stats(
    df_completed: pd.DataFrame,
    month_grid: pd.Index,
    ym_col: str = "YearMonth",
) -> Dict[str, np.ndarray]:
    """
    Build exact monthly sufficient-statistic totals on a common calendar month grid.
    Averaging monthly rates is STRICTLY FORBIDDEN: only additive monthly sums are stored.
    """
    d = df_completed.copy()
    d["_Step4Plus"] = (pd.to_numeric(d["MaxStep"], errors="coerce") >= 4).astype(float)
    d["_Step5"] = (pd.to_numeric(d["MaxStep"], errors="coerce") == 5).astype(float)
    d["_GrossWin"] = np.where(d["FinalProfit"] > 0.0, d["FinalProfit"], 0.0)
    d["_GrossLoss"] = np.where(d["FinalProfit"] < 0.0, -d["FinalProfit"], 0.0)

    agg = (
        d.groupby(ym_col)
        .agg(
            N=("FinalProfit", "count"),
            Stops=("IsStop", "sum"),
            Step4Plus=("_Step4Plus", "sum"),
            Step5=("_Step5", "sum"),
            NetPnL=("FinalProfit", "sum"),
            GrossWin=("_GrossWin", "sum"),
            GrossLoss=("_GrossLoss", "sum"),
        )
        .reindex(month_grid)
        .fillna(0.0)
    )

    out = {k: agg[k].to_numpy(dtype=float) for k in agg.columns}

    # Self-audit: monthly sums must match trade-level sums to machine precision!
    assert abs(out["N"].sum() - len(d)) < 1e-9, "Monthly N sum mismatch!"
    assert abs(out["Stops"].sum() - d["IsStop"].sum()) < 1e-9, "Monthly Stops sum mismatch!"
    assert abs(out["NetPnL"].sum() - d["FinalProfit"].sum()) < 1e-6, "Monthly NetPnL sum mismatch!"
    return out


def reconstruct_metrics_from_totals(
    N: np.ndarray | float,
    Stops: np.ndarray | float,
    Step4Plus: np.ndarray | float,
    Step5: np.ndarray | float,
    NetPnL: np.ndarray | float,
    GrossWin: np.ndarray | float,
    GrossLoss: np.ndarray | float,
) -> Dict[str, np.ndarray | float]:
    """
    Reconstruct Stop Rate (%), Expectancy ($), Profit Factor, Step4+ (%), Step5 (%), and Total Net ($)
    strictly from summed totals. Never averages monthly ratios.
    """
    n_safe = np.where(np.asarray(N) > 0.0, N, np.nan)
    gl_safe = np.where(np.asarray(GrossLoss) > 0.0, GrossLoss, np.nan)
    return {
        "Stop_Rate_Pct": 100.0 * np.asarray(Stops) / n_safe,
        "Expectancy_USD": np.asarray(NetPnL) / n_safe,
        "Profit_Factor": np.asarray(GrossWin) / gl_safe,
        "Step4Plus_Rate_Pct": 100.0 * np.asarray(Step4Plus) / n_safe,
        "Step5_Rate_Pct": 100.0 * np.asarray(Step5) / n_safe,
        "Total_Net_USD": np.asarray(NetPnL, dtype=float),
    }


def generate_circular_mbb_indices(
    M: int,
    block_len: int,
    n_boot: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Generate paired circular Moving Block Bootstrap index matrix of shape (n_boot, M).
    Identical indices are shared across all compared series within replicate b.
    """
    if block_len < 1 or block_len > M:
        raise ValueError(f"Invalid block_len={block_len} for M={M}")
    n_blocks = int(np.ceil(M / block_len))
    starts = rng.integers(0, M, size=(n_boot, n_blocks))
    offsets = np.arange(block_len, dtype=np.int64)[None, None, :]
    idx = ((starts[:, :, None] + offsets) % M).reshape(n_boot, n_blocks * block_len)[:, :M]
    return idx


def centered_bootstrap_inference(
    d_boot: np.ndarray,
    d_obs: float,
    alpha: float = 0.05,
) -> Dict[str, float | int | bool]:
    """
    Compute exact corrected bootstrap inference for paired contrast d = theta_A - theta_B:
      - Primary p-value (Hall & Wilson 1991, centered around observed effect d_obs):
            d_null* = d_boot* - d_obs
            p_centered_obs = (1 + sum(|d_boot* - d_obs| >= |d_obs|)) / (B_valid + 1)
      - Diagnostic mean-centered p-value:
            p_centered_mean = (1 + sum(|d_boot* - mean(d_boot*)| >= |d_obs|)) / (B_valid + 1)
      - Legacy uncentered percentile tail (Phase 5.2 comparison only):
            p_uncentered_legacy = min(1.0, max(2 * min(P(d*<=0), P(d*>=0)), 1/(B_valid+1)))
      - Percentile 95% CI: [q_{alpha/2}, q_{1-alpha/2}]
      - Basic/Pivotal 95% CI: [2*d_obs - q_{1-alpha/2}, 2*d_obs - q_{alpha/2}]
    """
    finite_mask = np.isfinite(d_boot)
    arr = d_boot[finite_mask]
    B_tot = int(len(d_boot))
    B_val = int(len(arr))
    if B_val < 100:
        raise RuntimeError(f"Insufficient finite bootstrap replicates: {B_val}/{B_tot}")

    boot_mean = float(np.mean(arr))
    boot_se = float(np.std(arr, ddof=1))
    boot_bias = boot_mean - float(d_obs)
    boot_skew = float(stats.skew(arr)) if boot_se > 0 else 0.0

    q_lo, q_hi = np.percentile(arr, [100.0 * alpha / 2.0, 100.0 * (1.0 - alpha / 2.0)])
    # Basic (pivotal) CI reflects asymmetry via 2*d_obs - q
    basic_lo = 2.0 * float(d_obs) - float(q_hi)
    basic_hi = 2.0 * float(d_obs) - float(q_lo)

    # CORRECTED PRIMARY P-VALUE: centered around observed effect d_obs (Hall & Wilson 1991)
    d_null_obs = arr - float(d_obs)
    count_ext_obs = int(np.sum(np.abs(d_null_obs) >= abs(float(d_obs))))
    p_centered_obs = float((1 + count_ext_obs) / (B_val + 1))

    # Diagnostic: centered around bootstrap mean (removes finite-sample ratio bias)
    d_null_mean = arr - boot_mean
    count_ext_mean = int(np.sum(np.abs(d_null_mean) >= abs(float(d_obs))))
    p_centered_mean = float((1 + count_ext_mean) / (B_val + 1))

    # Legacy Phase 5.2 uncentered percentile tail (for exact diff audit ONLY)
    p_legacy = float(2.0 * min(np.mean(arr <= 0.0), np.mean(arr >= 0.0)))
    p_legacy = min(1.0, max(p_legacy, 1.0 / (B_val + 1)))

    # Right vs left tail breakdown of |d* - d_obs| >= |d_obs| (illuminates skewness impact!)
    frac_left_exceed = float(np.mean((arr - float(d_obs)) <= -abs(float(d_obs))))
    frac_right_exceed = float(np.mean((arr - float(d_obs)) >= abs(float(d_obs))))

    return {
        "B_Total": B_tot,
        "B_Valid": B_val,
        "B_Invalid_NaN": B_tot - B_val,
        "Boot_Mean": boot_mean,
        "Boot_SE": boot_se,
        "Boot_Bias": boot_bias,
        "Boot_Skewness": boot_skew,
        "CI95_Pct_Lo": float(q_lo),
        "CI95_Pct_Hi": float(q_hi),
        "CI95_Pct_Excludes_0": bool((q_lo > 0.0) or (q_hi < 0.0)),
        "CI95_Basic_Lo": float(basic_lo),
        "CI95_Basic_Hi": float(basic_hi),
        "CI95_Basic_Excludes_0": bool((basic_lo > 0.0) or (basic_hi < 0.0)),
        "p_Centered_Obs": p_centered_obs,
        "p_Centered_Mean_Diag": p_centered_mean,
        "p_Uncentered_Legacy_P52": p_legacy,
        "NullTail_Left_Frac": frac_left_exceed,
        "NullTail_Right_Frac": frac_right_exceed,
    }


def run_paired_mbb_suite(
    run_dfs: Dict[str, pd.DataFrame],
    pairs: Sequence[Tuple[str, str, str, str]],
    month_grid: pd.Index,
    block_lengths: Sequence[int] = (1, 3, 6, 12),
    n_boot: int = 20000,
    seed: int = 20260503,
    metrics: Sequence[str] = ALL_METRICS,
    primary_metrics: Sequence[str] = PRIMARY_METRICS,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Execute full Paired Circular Moving Block Bootstrap suite across all block_lengths,
    all pairs, and all metrics.

    Parameters
    ----------
    run_dfs : dict[run_name -> DataFrame of completed trades]
    pairs   : list of (run_A, run_B, pair_tier ['CONFIRMATORY'|'EXPLORATORY'], description)
    month_grid : common calendar YearMonth index (e.g. 2014-01 .. 2026-08, M=152)
    block_lengths : tuple of block lengths in months, e.g. (1, 3, 6, 12)
    n_boot : >= 10,000 bootstrap replications
    seed   : fixed RNG seed for exact reproducibility

    Returns
    -------
    (pairwise_df, single_run_df)
    """
    assert n_boot >= 10000, "n_boot must be >= 10,000"
    M = len(month_grid)
    runs = list(run_dfs.keys())

    # 1. Build additive monthly sufficient statistics & observed point estimates
    mstats: Dict[str, Dict[str, np.ndarray]] = {}
    obs: Dict[str, Dict[str, float]] = {}
    for r in runs:
        s = build_monthly_sufficient_stats(run_dfs[r], month_grid)
        mstats[r] = s
        rec = reconstruct_metrics_from_totals(
            s["N"].sum(),
            s["Stops"].sum(),
            s["Step4Plus"].sum(),
            s["Step5"].sum(),
            s["NetPnL"].sum(),
            s["GrossWin"].sum(),
            s["GrossLoss"].sum(),
        )
        obs[r] = {k: float(v) for k, v in rec.items()}
        obs[r]["N"] = int(s["N"].sum())
        obs[r]["Stops"] = int(s["Stops"].sum())

    # 2. Run Paired Circular MBB per block length L
    rng = np.random.default_rng(seed)
    boot_store: Dict[int, Dict[str, Dict[str, np.ndarray]]] = {}
    for L in block_lengths:
        idx = generate_circular_mbb_indices(M=M, block_len=L, n_boot=n_boot, rng=rng)
        boot_store[L] = {}
        for r in runs:
            s = mstats[r]
            rec_b = reconstruct_metrics_from_totals(
                s["N"][idx].sum(axis=1),
                s["Stops"][idx].sum(axis=1),
                s["Step4Plus"][idx].sum(axis=1),
                s["Step5"][idx].sum(axis=1),
                s["NetPnL"][idx].sum(axis=1),
                s["GrossWin"][idx].sum(axis=1),
                s["GrossLoss"][idx].sum(axis=1),
            )
            boot_store[L][r] = rec_b

    # 3. Single-run MBB 95% CIs (Percentile + Basic) across all L
    single_rows = []
    for r in runs:
        for m in metrics:
            val = obs[r][m]
            for L in block_lengths:
                arr = boot_store[L][r][m]
                fin = arr[np.isfinite(arr)]
                q_lo, q_hi = np.percentile(fin, [2.5, 97.5])
                b_lo = 2.0 * val - float(q_hi)
                b_hi = 2.0 * val - float(q_lo)
                rec_s = {
                    "Run": r,
                    "Metric": m,
                    "Block_L_Months": L,
                    "B_Valid": int(len(fin)),
                    "Observed": round(val, 5),
                    "Boot_Mean": round(float(np.mean(fin)), 5),
                    "Boot_SE": round(float(np.std(fin, ddof=1)), 5),
                    "Boot_Bias": round(float(np.mean(fin) - val), 5),
                    "CI95_Pct_Lo": round(float(q_lo), 5),
                    "CI95_Pct_Hi": round(float(q_hi), 5),
                    "CI95_Basic_Lo": round(float(b_lo), 5),
                    "CI95_Basic_Hi": round(float(b_hi), 5),
                    "Prob_PF_GT_1": round(float(np.mean(fin > 1.0)), 5) if m == "Profit_Factor" else np.nan,
                    "Prob_GT_0": round(float(np.mean(fin > 0.0)), 5) if m in ("Expectancy_USD", "Total_Net_USD") else np.nan,
                }
                single_rows.append(rec_s)
    single_df = pd.DataFrame(single_rows)

    # 4. Pairwise contrasts across all (L, Metric, Pair)
    pair_rows = []
    for L in block_lengths:
        for m in metrics:
            m_is_primary = m in primary_metrics
            for ra, rb, pair_tier, desc in pairs:
                overall_tier = (
                    "PRE_SPECIFIED_CONFIRMATORY"
                    if (pair_tier == "CONFIRMATORY" and m_is_primary)
                    else "EXPLORATORY_POST_HOC"
                )
                va = obs[ra][m]
                vb = obs[rb][m]
                d_obs = va - vb
                d_boot = boot_store[L][ra][m] - boot_store[L][rb][m]
                inf = centered_bootstrap_inference(d_boot, d_obs, alpha=0.05)

                pair_rows.append({
                    "Block_L_Months": L,
                    "Metric": m,
                    "Comparison": f"{ra}_vs_{rb}",
                    "Run_A": ra,
                    "Run_B": rb,
                    "Hypothesis_Tier": overall_tier,
                    "Description": desc,
                    "N_A": obs[ra]["N"],
                    "N_B": obs[rb]["N"],
                    "Value_A": round(va, 5),
                    "Value_B": round(vb, 5),
                    "Diff_Obs": round(d_obs, 5),
                    "B_Total": inf["B_Total"],
                    "B_Valid": inf["B_Valid"],
                    "Boot_Mean": round(inf["Boot_Mean"], 5),
                    "Boot_SE": round(inf["Boot_SE"], 5),
                    "Boot_Bias": round(inf["Boot_Bias"], 5),
                    "Boot_Skewness": round(inf["Boot_Skewness"], 4),
                    "CI95_Pct_Lo": round(inf["CI95_Pct_Lo"], 5),
                    "CI95_Pct_Hi": round(inf["CI95_Pct_Hi"], 5),
                    "CI95_Pct_Excludes_0": inf["CI95_Pct_Excludes_0"],
                    "CI95_Basic_Lo": round(inf["CI95_Basic_Lo"], 5),
                    "CI95_Basic_Hi": round(inf["CI95_Basic_Hi"], 5),
                    "CI95_Basic_Excludes_0": inf["CI95_Basic_Excludes_0"],
                    "p_Raw_Centered_Obs": round(inf["p_Centered_Obs"], 6),
                    "p_Raw_Centered_Mean_Diag": round(inf["p_Centered_Mean_Diag"], 6),
                    "p_Raw_Uncentered_Legacy_P52": round(inf["p_Uncentered_Legacy_P52"], 6),
                    "NullTail_Left_Frac": round(inf["NullTail_Left_Frac"], 5),
                    "NullTail_Right_Frac": round(inf["NullTail_Right_Frac"], 5),
                })

    pair_df = pd.DataFrame(pair_rows)

    # 5. Apply Holm-Bonferroni STRICTLY across ALL 12 Pre-Specified Confirmatory tests per L
    #    (plus within-metric m=4 Holm, plus BH-FDR across Exploratory family per L)
    pair_df["p_Holm_Confirmatory_m12"] = np.nan
    pair_df["p_Holm_WithinMetric_m4"] = np.nan
    pair_df["p_Holm_MeanDiag_m12"] = np.nan
    pair_df["p_Holm_LegacyP52_m12"] = np.nan
    pair_df["p_BH_FDR_Exploratory"] = np.nan

    for L in block_lengths:
        # Global 12 confirmatory tests (3 primary metrics x 4 confirmatory pairs)
        m_conf = (pair_df["Block_L_Months"] == L) & (pair_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY")
        n_conf = int(m_conf.sum())
        if n_conf > 0:
            pair_df.loc[m_conf, "p_Holm_Confirmatory_m12"] = np.round(
                holm_bonferroni(pair_df.loc[m_conf, "p_Raw_Centered_Obs"].to_numpy()), 6
            )
            pair_df.loc[m_conf, "p_Holm_MeanDiag_m12"] = np.round(
                holm_bonferroni(pair_df.loc[m_conf, "p_Raw_Centered_Mean_Diag"].to_numpy()), 6
            )
            pair_df.loc[m_conf, "p_Holm_LegacyP52_m12"] = np.round(
                holm_bonferroni(pair_df.loc[m_conf, "p_Raw_Uncentered_Legacy_P52"].to_numpy()), 6
            )
        # Within-metric confirmatory (m=4 per primary metric)
        for m in primary_metrics:
            mm = m_conf & (pair_df["Metric"] == m)
            if int(mm.sum()) > 0:
                pair_df.loc[mm, "p_Holm_WithinMetric_m4"] = np.round(
                    holm_bonferroni(pair_df.loc[mm, "p_Raw_Centered_Obs"].to_numpy()), 6
                )
        # Exploratory BH-FDR
        m_expl = (pair_df["Block_L_Months"] == L) & (pair_df["Hypothesis_Tier"] == "EXPLORATORY_POST_HOC")
        if int(m_expl.sum()) > 0:
            pair_df.loc[m_expl, "p_BH_FDR_Exploratory"] = np.round(
                bh_fdr(pair_df.loc[m_expl, "p_Raw_Centered_Obs"].to_numpy()), 6
            )

    def _verdict(row):
        if row["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY":
            if row["p_Holm_Confirmatory_m12"] < 0.05:
                return "CONFIRMATORY_SIGNIFICANT_HOLM12"
            elif row["p_Raw_Centered_Obs"] < 0.05:
                return "NOMINAL_ONLY_FAILS_HOLM12"
            return "NOT_SIGNIFICANT"
        else:
            if row["p_BH_FDR_Exploratory"] < 0.05:
                return "EXPLORATORY_FDR_SIG"
            return "EXPLORATORY_NULL"

    pair_df["Verdict_Corrected"] = pair_df.apply(_verdict, axis=1)
    return pair_df, single_df
