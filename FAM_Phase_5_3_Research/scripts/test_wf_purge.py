#!/usr/bin/env python3
"""Synthetic-only tests for wf_purge.py; no FAM empirical claims."""
import pandas as pd
from wf_purge import select_signal_window, purge_outcomes_at_boundary


def run():
    df = pd.DataFrame({
        "SignalDT": ["2020-12-30T00:00:00Z", "2020-12-31T12:00:00Z",
                     "2021-01-01T00:00:00Z"],
        "CloseDT": ["2020-12-31T00:00:00Z", "2021-01-02T00:00:00Z",
                    None],
        "Completed": [True, True, False],
    })
    w = select_signal_window(df, "2020-01-01", "2021-01-01")
    assert len(w) == 2
    usable, censored = purge_outcomes_at_boundary(
        w, "2021-01-01", completed_col="Completed")
    assert len(usable) == 1 and len(censored) == 1
    print("PASS: synthetic temporal purge checks only.")


if __name__ == "__main__":
    run()
