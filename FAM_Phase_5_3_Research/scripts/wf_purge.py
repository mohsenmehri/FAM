#!/usr/bin/env python3
"""Leakage-safe temporal window helpers for Phase 5.3 Nested WF."""
from __future__ import annotations
import pandas as pd


def select_signal_window(df: pd.DataFrame, start, end,
                         signal_col: str = "SignalDT") -> pd.DataFrame:
    """Select signals in [start, end), independent of their eventual outcomes."""
    if signal_col not in df:
        raise KeyError(f"Missing {signal_col}")
    s = pd.to_datetime(df[signal_col], utc=True, errors="coerce")
    lo, hi = pd.Timestamp(start), pd.Timestamp(end)
    if lo.tzinfo is None: lo = lo.tz_localize("UTC")
    else: lo = lo.tz_convert("UTC")
    if hi.tzinfo is None: hi = hi.tz_localize("UTC")
    else: hi = hi.tz_convert("UTC")
    return df.loc[(s >= lo) & (s < hi)].copy()


def purge_outcomes_at_boundary(df: pd.DataFrame, outcome_cutoff,
                               close_col: str = "CloseDT",
                               completed_col: str | None = None):
    """Return (usable, purged/censored); usable outcomes must close strictly before cutoff.

    If completed_col is supplied, rows not marked completed are censored as well.
    Missing/invalid CloseDT is never treated as a completed outcome.
    """
    if close_col not in df:
        raise KeyError(f"Missing {close_col}")
    cutoff = pd.Timestamp(outcome_cutoff)
    if cutoff.tzinfo is None: cutoff = cutoff.tz_localize("UTC")
    else: cutoff = cutoff.tz_convert("UTC")
    close = pd.to_datetime(df[close_col], utc=True, errors="coerce")
    eligible = close.notna() & (close < cutoff)
    if completed_col is not None:
        if completed_col not in df:
            raise KeyError(f"Missing {completed_col}")
        eligible &= df[completed_col].astype(bool)
    return df.loc[eligible].copy(), df.loc[~eligible].copy()
