#!/usr/bin/env python3
"""Fix 1: Chronological CloseTime Drawdown & Overlapping-Trade Equity Drawdown Audit.

Generates:
  - 01_drawdown_fix_closetime_and_overlap.csv
    Quantifies exact numerical differences between:
      (a) Phase 2 legacy mod4 closed_max_dd (ordered by SetupID / Step1Time)
      (b) Fixed strict CloseTime-ordered closed MaxDD (with atomic timestamp batching & SetupID=5742 stopout fix)
      (c) Phase 2 open-event-only floating DD vs Fixed full event-driven (open + close) overlap-aware floating DD
    across all named filters, macro periods (2014-2018, 2019-2024, 2025, 12Y), and all 49 pre-registered rules.
"""
from __future__ import annotations

import pathlib

import pandas as pd

from fix_common import (
    compute_overlap_aware_drawdown,
    get_named_filter_masks,
)

# Import read-only 49-rule builder from Phase 2
from mod4_walkforward_stats import build_preregistered_49_rules  # noqa: E402


def run_drawdown_fix_audit(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    masks = get_named_filter_masks(df)
    rules49 = build_preregistered_49_rules(df)

    key_rules = [
        "Baseline",
        "A0_D_1_3",
        "Phys_Dbps_ge_6_D_lt_3",
        "Phys_SpreadToD_le_033_D_lt_3",
        "H_D_and_H1_gt_0",
        "H_str_D_and_H1_ge_5",
        "Phys_H5_Dbps6_D3_H1ge5",
        "A_D_and_RSI10_or_H1",
        "B_FilterB_Proposed",
    ]
    periods = [
        ("Full_12Y_2014_2025", pd.Series(True, index=df.index)),
        ("Train_2014_2018", df["Year"] <= 2018),
        ("Val_2019_2021", (df["Year"] >= 2019) & (df["Year"] <= 2021)),
        ("OOS_2019_2024", (df["Year"] >= 2019) & (df["Year"] <= 2024)),
        ("Test_2022_2024", (df["Year"] >= 2022) & (df["Year"] <= 2024)),
        ("Stress_2025", df["Year"] == 2025),
    ]

    rows = []
    # 1. Named filters across all macro periods
    for plbl, pmask in periods:
        for rname in key_rules:
            sub = df[pmask & masks[rname]]
            if len(sub) == 0:
                continue
            met = compute_overlap_aware_drawdown(sub, start_cap=10000.0)
            rows.append({
                "Scope": "NamedFilters_ByPeriod",
                "Period": plbl,
                "Rule": rname,
                "NetUSD": round(float(sub["NetPnL_True"].sum()), 2),
                **met,
            })

    # 2. All 49 pre-registered rules across Full 12Y & Train 2014-2018 & Val 2019-2021 (where WF uses closed_max_dd!)
    for plbl, pmask in [("Full_12Y_2014_2025", pd.Series(True, index=df.index)),
                        ("Train_2014_2018", df["Year"] <= 2018),
                        ("Val_2019_2021", (df["Year"] >= 2019) & (df["Year"] <= 2021))]:
        for rname, rmask in rules49:
            sub = df[pmask & rmask]
            if len(sub) == 0:
                continue
            met = compute_overlap_aware_drawdown(sub, start_cap=10000.0)
            rows.append({
                "Scope": "PreReg49_WF_Audit",
                "Period": plbl,
                "Rule": rname,
                "NetUSD": round(float(sub["NetPnL_True"].sum()), 2),
                **met,
            })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "01_drawdown_fix_closetime_and_overlap.csv", index=False)
    return res
