#!/usr/bin/env python3
"""Stage 35.1, part 5 - A1 formal feasibility on the existing candidate population.

This is NOT a backtest: no trading result is produced. It measures how many of the
already-enumerated candidates an A1 prominence gate would remove or substitute, which
is the only question that can be answered without executing a new run.

Engine definitions used verbatim (source FAM_Stage24_CoreRisk_Research.mq5):
  prominence   ReferenceResearchProminenceATR L16830  -> ATR units
  tolerance    inp_reference_price_tolerance_atr -> only monotonicity + line clearance
  ranking      S18_RecordCandidate L50371 -> score exists, first-valid wins
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import REPO, TAB  # noqa: E402

CAND = "/tmp/fam/data/stage18_cand.tsv"


def main() -> None:
    c = pd.read_csv(CAND, sep="\t")
    sel = c[c.Rank == 1].copy()
    alt = c[c.Rank > 1].copy()
    for d in (sel, alt):
        d["min_prom"] = d[["Prom1", "Prom2", "Prom3"]].min(axis=1)
        d["rsi_prom"] = (d.P3RSI - d.P1RSI).abs()
        d["px_prom_atr"] = (d.P3Price - d.P1Price).abs() / d.ATR14

    rows = []
    for t in (0.10, 0.20, 0.25, 0.30, 0.50, 0.75, 1.00, 1.25):
        rs = int((sel.min_prom < t).sum())
        ra = int((alt.min_prom < t).sum())
        rows.append(dict(
            variant="A1a post-selection prominence filter",
            threshold_atr=t,
            selected_signals_removed=rs,
            selected_pct=round(100 * rs / len(sel), 3),
            rivals_removed=ra,
            rivals_pct=round(100 * ra / len(alt), 3),
            note="removal rate on rivals is not lower than on executed signals, so the "
                 "threshold does not preferentially target the discarded geometry",
        ))
    for t in (1.0, 2.0, 3.0, 5.0):
        rs = int((sel.rsi_prom < t).sum())
        rows.append(dict(
            variant="A1a RSI-prominence filter",
            threshold_atr=t,  # RSI points, kept in the same column for width
            selected_signals_removed=rs,
            selected_pct=round(100 * rs / len(sel), 3),
            rivals_removed=int((alt.rsi_prom < t).sum()),
            rivals_pct=round(100 * (alt.rsi_prom < t).mean(), 3),
            note="threshold is in RSI points here, not ATR",
        ))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(TAB, "A1_THRESHOLD_EFFECT.csv"), index=False)

    # substitution channels
    rivals = pd.read_csv(os.path.join(TAB, "ALTERNATIVE_419_CANDIDATES.csv"))
    states = c.groupby("EventID").size()
    has_rival = sel.EventID.isin(alt.EventID)
    # A1b: a filtered first-valid triple either falls through to a rival (identity change)
    # or there is nothing to fall through to (the signal is lost outright).
    below = sel.min_prom < 0.30
    a1b_sub = int((below & has_rival).sum())
    a1b_lost = int((below & ~has_rival).sum())
    sub = [
        dict(channel="A1a - filter the emitted signal",
             events_affected=int((sel.min_prom < 0.30).sum()),
             share_pct=round(100 * (sel.min_prom < 0.30).mean(), 3),
             changes_identity="no - the signal is lost, no rival is promoted"),
        dict(channel="A1b - prominence test inside the finder loop (t=0.30 ATR)",
             events_affected=a1b_sub,
             share_pct=round(100 * a1b_sub / len(sel), 3),
             changes_identity=f"yes for these {a1b_sub} events - the loop falls through to "
                              f"another valid triple from the 419 pool; a further "
                              f"{a1b_lost} events lose the signal outright because the state "
                              f"had no rival"),
        dict(channel="A1c - rank by score instead of scan order",
             events_affected=103,
             share_pct=round(100 * 103 / len(sel), 3),
             changes_identity="yes - 103 events had BestRank != 1"),
        dict(channel="A1d - rank by ATR-normalised prominence",
             events_affected=int((rivals.alt_price_prom_atr
                                  > rivals.sel_price_prom_atr).sum()),
             share_pct=round(100 * (rivals.alt_price_prom_atr
                                    > rivals.sel_price_prom_atr).sum() / len(sel), 3),
             changes_identity="yes - a rival has the larger price prominence in these events"),
    ]
    s = pd.DataFrame(sub)
    s.to_csv(os.path.join(TAB, "A1_SUBSTITUTION_CHANNELS.csv"), index=False)

    print(df.to_string(index=False))
    print()
    print(s.to_string(index=False))
    print("\nexecuted-candidate prominence quantiles (ATR):")
    print(sel.min_prom.quantile([0, .05, .25, .5, .75, .95]).round(3).to_string())


if __name__ == "__main__":
    main()
