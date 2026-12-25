#!/usr/bin/env python3
"""Corrected paired circular MBB inference helpers for FAM Phase 5.3.

Input: monthly sufficient-statistic arrays aligned to the SAME ordered calendar.
No raw trades are changed. This module intentionally does not load project data.
"""
from __future__ import annotations
import numpy as np


def circular_block_indices(n_months: int, block_len: int, n_boot: int,
                           rng: np.random.Generator) -> np.ndarray:
    if n_months < 1 or block_len < 1 or n_boot < 1:
        raise ValueError("n_months, block_len and n_boot must be positive")
    n_blocks = int(np.ceil(n_months / block_len))
    starts = rng.integers(0, n_months, size=(n_boot, n_blocks))
    offsets = np.arange(block_len)[None, None, :]
    return ((starts[:, :, None] + offsets) % n_months).reshape(
        n_boot, n_blocks * block_len
    )[:, :n_months]


def _metric_from_monthly(stats: dict[str, np.ndarray], idx: np.ndarray,
                         metric: str) -> np.ndarray:
    def boot_sum(key: str) -> np.ndarray:
        a = np.asarray(stats[key], dtype=float)
        if a.ndim != 1 or a.size != idx.shape[1]:
            raise ValueError(f"{key} must be 1-D and match calendar length")
        return a[idx].sum(axis=1)

    n = boot_sum("N")
    if np.any(n <= 0):
        raise ValueError("Bootstrap replicate has zero completed trades")
    if metric == "Stop_Rate_Pct":
        return 100.0 * boot_sum("Stops") / n
    if metric == "Expectancy_USD":
        return boot_sum("NetPnL") / n
    if metric == "Profit_Factor":
        gw, gl = boot_sum("GrossWin"), boot_sum("GrossLoss")
        # Infinite PF is mathematically correct when GL=0; report separately upstream.
        return np.divide(gw, gl, out=np.full_like(gw, np.inf), where=gl > 0)
    raise ValueError(f"Unsupported metric: {metric}")


def paired_mbb_test(monthly_a: dict[str, np.ndarray],
                    monthly_b: dict[str, np.ndarray], metric: str,
                    block_len: int = 6, n_boot: int = 10_000,
                    seed: int = 20260502) -> dict[str, float]:
    """Two-sided centered-bootstrap test of H0: metric(A)-metric(B)=0.

    Same circular block indices are applied to A and B, preserving paired
    month-level covariance. Point estimates are ratios of total sufficient
    statistics, not means of monthly ratios.
    """
    required = ("N", "Stops", "NetPnL", "GrossWin", "GrossLoss")
    for run in (monthly_a, monthly_b):
        missing = [k for k in required if k not in run]
        if missing:
            raise ValueError(f"Missing monthly sufficient statistics: {missing}")
    n_months = len(np.asarray(monthly_a["N"]))
    for run in (monthly_a, monthly_b):
        for key in required:
            arr = np.asarray(run[key])
            if arr.ndim != 1 or len(arr) != n_months:
                raise ValueError("Both runs must share one aligned monthly calendar")

    def point(stats: dict[str, np.ndarray]) -> float:
        s = {k: float(np.asarray(stats[k], dtype=float).sum()) for k in required}
        if s["N"] <= 0:
            raise ValueError("No completed trades in observed period")
        if metric == "Stop_Rate_Pct":
            return 100.0 * s["Stops"] / s["N"]
        if metric == "Expectancy_USD":
            return s["NetPnL"] / s["N"]
        if metric == "Profit_Factor":
            return s["GrossWin"] / s["GrossLoss"] if s["GrossLoss"] > 0 else np.inf
        raise ValueError(f"Unsupported metric: {metric}")

    observed = point(monthly_a) - point(monthly_b)
    rng = np.random.default_rng(seed)
    idx = circular_block_indices(n_months, block_len, n_boot, rng)
    boot_a = _metric_from_monthly(monthly_a, idx, metric)
    boot_b = _metric_from_monthly(monthly_b, idx, metric)
    delta = boot_a - boot_b
    finite = np.isfinite(delta)
    delta = delta[finite]
    if len(delta) < 0.95 * n_boot:
        raise ValueError("Too many non-finite bootstrap replicates; inspect denominator stability")
    # Center bootstrap errors under H0. Do NOT count tails around zero directly.
    centered_error = delta - float(np.mean(delta))
    k = int(np.count_nonzero(np.abs(centered_error) >= abs(observed)))
    p_value = (k + 1.0) / (len(centered_error) + 1.0)
    lo, hi = np.percentile(delta, [2.5, 97.5])
    return {
        "observed_A_minus_B": float(observed),
        "ci95_percentile_low": float(lo),
        "ci95_percentile_high": float(hi),
        "p_two_sided_centered": float(p_value),
        "n_boot_valid": int(len(delta)),
        "block_len_months": int(block_len),
    }


def holm_adjust(p_values: list[float] | np.ndarray) -> np.ndarray:
    p = np.asarray(p_values, dtype=float)
    if p.ndim != 1 or np.any(~np.isfinite(p)) or np.any((p < 0) | (p > 1)):
        raise ValueError("p_values must be finite values in [0,1]")
    m = len(p)
    order = np.argsort(p)
    adjusted = np.empty(m, dtype=float)
    running = 0.0
    for rank, ix in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[ix]))
        adjusted[ix] = running
    return adjusted
