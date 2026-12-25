#!/usr/bin/env python3
"""Deterministic unit checks; synthetic only, not FAM performance evidence."""
import numpy as np
from paired_mbb_corrected import paired_mbb_test, holm_adjust, circular_block_indices


def run():
    idx = circular_block_indices(24, 3, 100, np.random.default_rng(7))
    assert idx.shape == (100, 24)
    assert np.all((idx >= 0) & (idx < 24))

    a = {"N": np.full(24, 10), "Stops": np.full(24, 1),
         "NetPnL": np.full(24, 20.0), "GrossWin": np.full(24, 30.0),
         "GrossLoss": np.full(24, 10.0)}
    b = {"N": np.full(24, 10), "Stops": np.full(24, 2),
         "NetPnL": np.full(24, 10.0), "GrossWin": np.full(24, 20.0),
         "GrossLoss": np.full(24, 10.0)}
    for metric in ("Stop_Rate_Pct", "Expectancy_USD", "Profit_Factor"):
        out = paired_mbb_test(a, b, metric, block_len=3, n_boot=500, seed=11)
        assert np.isfinite(out["p_two_sided_centered"])
        assert 0 < out["p_two_sided_centered"] <= 1
        assert out["ci95_percentile_low"] <= out["ci95_percentile_high"]

    adjusted = holm_adjust([0.01, 0.04, 0.03, 0.20])
    assert np.allclose(adjusted, [0.04, 0.09, 0.09, 0.20])
    print("PASS: synthetic unit checks only; no empirical FAM results generated.")


if __name__ == "__main__":
    run()
