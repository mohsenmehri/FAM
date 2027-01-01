#!/usr/bin/env python3
"""Stage 35.1, part 2 - the 419 alternative candidates that never reached the gate.

For every state where the engine enumerated more than one valid triple, compare the
executed (rank 1) triple with each discarded rival on the exact P1/P2/P3 and R1/R2/R3
index / time / price / RSI values, reconstruct *why* rank 1 won, and record what can
and cannot be attributed to the rivals.

Sources
  /tmp/fam/data/stage18_cand.tsv   (8,056 candidate rows, 48 columns)
  /tmp/fam/data/stage18_event.tsv  (7,637 event rows, incl. BestRank / BestScore)
  source: S18_Enumerate L50403-50440 and S18_RecordCandidate L50371 (weights 28/22/22/17/11)
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fam_common import REPO, TAB  # noqa: E402

CAND = "/tmp/fam/data/stage18_cand.tsv"
EVT = "/tmp/fam/data/stage18_event.tsv"


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    c = pd.read_csv(CAND, sep="\t")
    e = pd.read_csv(EVT, sep="\t")
    return c, e


def build(c: pd.DataFrame, e: pd.DataFrame) -> pd.DataFrame:
    rivals = c[c.Rank > 1].copy()
    sel = c[c.Rank == 1].set_index("EventID")
    rows = []
    for _, r in rivals.iterrows():
        s = sel.loc[r.EventID]
        ev = e[e.EventID == r.EventID].iloc[0]
        same = [k for k in ("P1", "P2", "P3")
                if (r[f"{k}Index"] == s[f"{k}Index"] and r[f"{k}Time"] == s[f"{k}Time"]
                    and abs(r[f"{k}Price"] - s[f"{k}Price"]) < 1e-9
                    and abs(r[f"{k}RSI"] - s[f"{k}RSI"]) < 1e-9)]
        # only the RSI pivot *indices* are exported; R1/R2/R3 RSI values are not in the
        # candidate log, so RSI-pivot identity is provable at index level only.
        same_rsi = [k for k in ("R1", "R2", "R3")
                    if r[f"{k}Index"] == s[f"{k}Index"]]
        atr = r.ATR14
        rows.append(dict(
            event_id=int(r.EventID), rival_rank=int(r.Rank), side=r.Side, scale=int(r.Scale),
            bar_time=r.BarTime, boundary=r.Boundary,
            # --- selected (executed) triple
            sel_p1=s.P1Time, sel_p1_price=s.P1Price, sel_p1_rsi=s.P1RSI,
            sel_p2=s.P2Time, sel_p2_price=s.P2Price, sel_p2_rsi=s.P2RSI,
            sel_p3=s.P3Time, sel_p3_price=s.P3Price, sel_p3_rsi=s.P3RSI,
            sel_r1=s.R1Time, sel_r2=s.R2Time, sel_r3=s.R3Time,
            sel_gap12=int(s.Gap12), sel_gap23=int(s.Gap23), sel_span=int(s.SpanBars),
            sel_score=None if pd.isna(s.Score) else round(float(s.Score), 6),
            # --- rival triple
            alt_p1_idx=int(r.P1Index), alt_p1=r.P1Time, alt_p1_price=r.P1Price,
            alt_p1_rsi=r.P1RSI,
            alt_p2_idx=int(r.P2Index), alt_p2=r.P2Time, alt_p2_price=r.P2Price,
            alt_p2_rsi=r.P2RSI,
            alt_p3_idx=int(r.P3Index), alt_p3=r.P3Time, alt_p3_price=r.P3Price,
            alt_p3_rsi=r.P3RSI,
            sel_p1_idx=int(s.P1Index), sel_p2_idx=int(s.P2Index), sel_p3_idx=int(s.P3Index),
            alt_r1_idx=int(r.R1Index), alt_r2_idx=int(r.R2Index), alt_r3_idx=int(r.R3Index),
            sel_r1_idx=int(s.R1Index), sel_r2_idx=int(s.R2Index), sel_r3_idx=int(s.R3Index),
            alt_gap12=int(r.Gap12), alt_gap23=int(r.Gap23), alt_span=int(r.SpanBars),
            alt_score=None if pd.isna(r.Score) else round(float(r.Score), 6),
            atr14=round(float(atr), 6) if pd.notna(atr) else None,
            # --- identity comparison
            pivots_identical="+".join(same) if same else "none",
            rsi_pivot_index_identical="+".join(same_rsi) if same_rsi else "none",
            shared_p3="YES" if "P3" in same else "NO",
            shared_p1="YES" if "P1" in same else "NO",
            shared_p2="YES" if "P2" in same else "NO",
            p1_shift_bars=int(r.P1Index - s.P1Index),
            p2_shift_bars=int(r.P2Index - s.P2Index),
            span_delta=int(r.SpanBars - s.SpanBars),
            selected_longer_span=bool(s.SpanBars >= r.SpanBars),
            selected_earlier_p1=bool(s.P1Index <= r.P1Index),
            # --- why rank 1 won: scan order + span, never score
            selection_rule="first valid triple in ascending P1 order (longest span)",
            score_delta=None if (pd.isna(r.Score) or pd.isna(s.Score))
            else round(float(r.Score - s.Score), 6),
            rival_beats_selected_score=bool(pd.notna(r.Score) and pd.notna(s.Score)
                                            and r.Score > s.Score),
            event_best_rank=int(ev.BestRank) if pd.notna(ev.BestRank) else None,
            event_best_score=None if pd.isna(ev.BestScore) else round(float(ev.BestScore), 6),
            event_first_score=None if pd.isna(ev.FirstScore) else round(float(ev.FirstScore), 6),
            # --- geometry strength comparison (dimensionless)
            sel_price_prom_atr=None if not atr else round(abs(s.P3Price - s.P1Price) / atr, 4),
            alt_price_prom_atr=None if not atr else round(abs(r.P3Price - r.P1Price) / atr, 4),
            sel_rsi_prom=round(abs(s.P3RSI - s.P1RSI), 4),
            alt_rsi_prom=round(abs(r.P3RSI - r.P1RSI), 4),
            # --- what can be attributed to a rival
            passed_same_geometry_limits=bool(8 <= r.Gap12 <= 150 and 8 <= r.Gap23 <= 150
                                             and r.SpanBars <= 90),
            has_gate_row="NO",
            trade_result_attributable="NO - no matched fill exists for this triple",
            verdict="VALID GEOMETRY, SILENTLY DISCARDED - outcome UNKNOWN",
        ))
    return pd.DataFrame(rows)


def summary(df: pd.DataFrame, c: pd.DataFrame, e: pd.DataFrame) -> pd.DataFrame:
    atr = df.atr14.replace(0, np.nan)
    rows = [
        dict(metric="alternative candidates (rows in stage18_cand with Rank>1)", value=len(df)),
        dict(metric="distinct states that had at least one rival",
             value=int(df.event_id.nunique())),
        dict(metric="states with a single candidate (no rival)",
             value=int((c.groupby("EventID").size() == 1).sum())),
        dict(metric="rivals that are valid under the same gap/span limits",
             value=int(df.passed_same_geometry_limits.sum())),
        dict(metric="rivals sharing P3 exactly (index+time+price+RSI)",
             value=int((df.shared_p3 == "YES").sum())),
        dict(metric="rivals sharing P1 exactly", value=int((df.shared_p1 == "YES").sum())),
        dict(metric="rivals sharing P2 exactly", value=int((df.shared_p2 == "YES").sum())),
        dict(metric="rivals sharing all three price pivots",
             value=int((df.pivots_identical == "P1+P2+P3").sum())),
        dict(metric="rivals sharing all three RSI pivot INDICES (RSI values not exported)",
             value=int((df.rsi_pivot_index_identical == "R1+R2+R3").sum())),
        dict(metric="states where the selected span >= rival span",
             value=int(df.selected_longer_span.sum())),
        dict(metric="states where the selected P1 is earlier (scan order)",
             value=int(df.selected_earlier_p1.sum())),
        dict(metric="median span advantage of the selected triple (bars)",
             value=float(-df.span_delta.median())),
        dict(metric="median P1 shift of a rival (bars later)",
             value=float(df.p1_shift_bars.median())),
        dict(metric="rivals with a HIGHER research score than the selected triple",
             value=int(df.rival_beats_selected_score.sum())),
        dict(metric="events whose BestRank != 1 (score-optimal was not executed)",
             value=int(((e.BestRank > 1) & e.BestRank.notna()).sum())),
        dict(metric="share of events where score-optimal != executed (%)",
             value=round(100 * ((e.BestRank > 1) & e.BestRank.notna()).mean(), 3)),
        dict(metric="median score advantage of selected over rival",
             value=float(df.score_delta.median())),
        dict(metric="rivals with a larger ATR-normalised price prominence",
             value=int((df.alt_price_prom_atr > df.sel_price_prom_atr).sum())),
        dict(metric="rivals with a larger RSI prominence",
             value=int((df.alt_rsi_prom > df.sel_rsi_prom).sum())),
        dict(metric="distinct rival triples (unique P1/P2/P3 index + side)",
             value=int(df.assign(k=df.alt_p1_idx.astype(str) + "-" + df.alt_p2_idx.astype(str)
                                 + "-" + df.alt_p3_idx.astype(str) + df.side).k.nunique())),
        dict(metric="rivals whose triple equals an executed rank-1 triple elsewhere",
             value=int(df.assign(k=df.alt_p1_idx.astype(str) + "-" + df.alt_p2_idx.astype(str)
                                 + "-" + df.alt_p3_idx.astype(str) + df.side).k.isin(
                 c[c.Rank == 1].assign(k=lambda x: x.P1Index.astype(str) + "-"
                                       + x.P2Index.astype(str) + "-" + x.P3Index.astype(str)
                                       + x.Side).k).sum())),
        dict(metric="rivals with any gate row", value=0),
        dict(metric="rivals with an attributable trade result", value=0),
        dict(metric="median |alt price prominence| in ATR", value=float(df.alt_price_prom_atr.median())),
        dict(metric="median |selected price prominence| in ATR",
             value=float(df.sel_price_prom_atr.median())),
    ]
    return pd.DataFrame(rows)


def main() -> None:
    c, e = load()
    df = build(c, e)
    df.to_csv(os.path.join(TAB, "ALTERNATIVE_419_CANDIDATES.csv"), index=False)
    s = summary(df, c, e)
    s.to_csv(os.path.join(TAB, "ALTERNATIVE_419_SUMMARY.csv"), index=False)
    print(s.to_string(index=False))
    print("\nscore check: rivals beating selected =",
          int(df.rival_beats_selected_score.sum()))


if __name__ == "__main__":
    main()
