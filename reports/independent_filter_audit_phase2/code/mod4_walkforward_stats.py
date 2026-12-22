#!/usr/bin/env python3
"""Module 4: Unified Pre-Registered 3-Way Walk-Forward, Regime Stability & Multiple-Testing Suite.

Generates:
  - 11_walkforward_reconciliation_3way.csv (Exact reconciliation of Audit #1 WF, Audit #2 WF,
    Unified 3-Way Rolling Train/Val/Test WF, and Unified 3-Way Fixed Macro Train/Val/Test WF)
  - 12_walkforward_regime_stability.csv (Stability across Gold price regimes & volatility regimes)
  - 13_statistical_tests_master.csv (Fisher 1/2-sided, Welch-t, Multivariate Logistic, BH-FDR,
    10,000-iter matched-rate permutations, 5,000-iter monthly block bootstraps, White's Reality Check Max-T!)
"""
from __future__ import annotations

import itertools
import pathlib
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from common_data import eval_filter_metrics, get_named_filter_masks
from mod1_reconciliation import fisher_1_and_2
from mod2_risk_structure import compute_equity_and_concurrency_metrics
from mod3_divergence_quality import bh_fdr


SEED = 20261222


def build_preregistered_49_rules(df: pd.DataFrame) -> List[Tuple[str, pd.Series]]:
    """Pre-registered 49-rule disciplined candidate family (frozen BEFORE inspecting any test fold).

    Structure:
      4 lower bounds (D>=0.75, D>=1.00, D>=1.25, D_bps>=6.0)
      x 2 stop-budget upper bounds (D<3.00 [75% of $300], D<3.50 [87.5% of $300])
      x 6 causal confirmation gates (None, H1>0, H1>=5, RSI>=10, RSI>=10|H1>0, H1>0&Lag<=1)
      = 48 rules + Rule #49: Filter B (D[1,3) & (RSI>=10|H1>0) & Lag==0) included explicitly for fair test.
    """
    lowers = [
        ("D>=0.75", df["D"] >= 0.75),
        ("D>=1.00", df["D"] >= 1.00),
        ("D>=1.25", df["D"] >= 1.25),
        ("Dbps>=6", df["D_bps"] >= 6.0),
    ]
    uppers = [
        ("D<3.0", df["D"] < 3.0),
        ("D<3.5", df["D"] < 3.5),
    ]
    cH1_0 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0)
    cH1_5 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 5.0)
    cRSI10 = df["RSISpread_abs"] >= 10.0
    cLag01 = df["RSILag3_int"] <= 1
    cLag0 = df["RSILag3_int"] == 0
    gates = [
        ("D_only", pd.Series(True, index=df.index)),
        ("H1>0", cH1_0),
        ("H1>=5", cH1_5),
        ("RSI>=10", cRSI10),
        ("RSI10|H1>0", cRSI10 | cH1_0),
        ("H1>0&Lag<=1", cH1_0 & cLag01),
    ]
    rules: List[Tuple[str, pd.Series]] = []
    for ln, lm in lowers:
        for un, um in uppers:
            for gn, gm in gates:
                rules.append((f"{ln}&{un}&{gn}", lm & um & gm))
    # Rule #49: Filter B explicitly included so it can be selected if Train+Val endorse it
    rules.append(("FilterB_D[1,3)&(RSI10|H1>0)&Lag0", (df["D"] >= 1.0) & (df["D"] < 3.0) & (cRSI10 | cH1_0) & cLag0))
    return rules


def closed_max_dd(pnl_series: pd.Series) -> float:
    if len(pnl_series) == 0:
        return 0.0
    eq = np.concatenate([[0.0], pnl_series.cumsum().to_numpy()])
    pk = np.maximum.accumulate(eq)
    return float(np.max(pk - eq))


def run_walkforward_reconciliation(df: pd.DataFrame, out_dir: pathlib.Path) -> Tuple[pd.DataFrame, pd.Series]:
    """Run and reconcile:
      (A) Exact Audit #2 2-way WF (2017-2025, 360-rule grid incl. dmax=99)
      (B) Exact Audit #1 2-way WF (2019-2025, 96-rule capped grid)
      (C) Unified Pre-Registered 3-Way Rolling WF (Train -> Val -> Untouched Test, 2019-2025)
      (D) Unified Pre-Registered 3-Way Fixed Macro WF (Train 2014-18 -> Val 2019-21 -> Test 2022-24 & 2025)
    Returns (summary_df, rolling_3way_oos_mask_on_df).
    """
    rules49 = build_preregistered_49_rules(df)
    rule49_dict = dict(rules49)
    masks_named = get_named_filter_masks(df)
    rows = []

    # ------------------------------------------------------------------
    # (A) Exact Audit #2 2-Way Expanding WF (2017-2025, 360-rule grid from audit/filter-b-2026-12-22/repro/wf.py)
    # ------------------------------------------------------------------
    grid360 = list(itertools.product([0, 0.75, 1, 1.25, 1.5], [2.5, 3, 3.5, 4, 99], [0, 5, 8, 10, 12, 15], ["none", "or", "and"], [False, True]))
    def mask_a2(sub: pd.DataFrame, p) -> pd.Series:
        dmin, dmax, r, h, lag = p
        m = (sub["D"] >= dmin) & (sub["D"] < dmax)
        rs = (sub["RSISpread_abs"] >= r) if r > 0 else pd.Series(True, index=sub.index)
        hh = sub["H1_Valid_Bool"] & (sub["H1_DI_Signed"] > 0.0)
        if h == "none":
            c = rs
        elif h == "or":
            c = (rs | hh) if r > 0 else rs
        else:
            c = rs & hh
        m = m & c
        if lag:
            m = m & (sub["RSILag3_int"] == 0)
        return m

    a2_oos_mask = pd.Series(False, index=df.index)
    for Y in range(2017, 2026):
        tr = df[df["Year"] < Y]
        te = df[df["Year"] == Y]
        best = None
        for p in grid360:
            m = mask_a2(tr, p)
            if int(m.sum()) < 0.15 * len(tr):
                continue
            sc = float(tr.loc[m, "NetPnL_True"].sum())
            if best is None or sc > best[0]:
                best = (sc, p)
        chosen_p = best[1]
        m_te = mask_a2(te, chosen_p)
        a2_oos_mask.loc[te.index] = m_te
        met = eval_filter_metrics(te[m_te])
        rows.append({
            "Protocol": "Audit2_2Way_Grid360_InclDmax99",
            "SplitType": "RollingYear",
            "TrainPeriod": f"2014-{Y-1}",
            "ValPeriod": "NONE (2-Way)",
            "TestPeriod": str(Y),
            "ChosenRule": str(chosen_p),
            **met,
        })
    for lbl, yrs in [("2017-2024 (Pre-2025)", (df["Year"] >= 2017) & (df["Year"] <= 2024)),
                     ("2017-2025 (All 9Y)", df["Year"] >= 2017),
                     ("2019-2025 (7Y Overlap)", df["Year"] >= 2019)]:
        met = eval_filter_metrics(df[yrs & a2_oos_mask])
        rows.append({
            "Protocol": "Audit2_2Way_Grid360_InclDmax99",
            "SplitType": "PooledSummary",
            "TrainPeriod": "Expanding",
            "ValPeriod": "NONE (2-Way)",
            "TestPeriod": lbl,
            "ChosenRule": "POOLED_OOS",
            **met,
        })

    # ------------------------------------------------------------------
    # (B) Exact Audit #1 2-Way Expanding WF (2019-2025, 96-rule capped grid)
    # ------------------------------------------------------------------
    cH1_0 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0)
    cH1_5 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 5.0)
    cRSI10 = df["RSISpread_abs"] >= 10.0
    cLag0 = df["RSILag3_int"] == 0
    grid96: List[Tuple[str, pd.Series]] = []
    for lo, hi in [(0.75, 2.5), (0.75, 3.0), (0.75, 3.5), (1.0, 2.5), (1.0, 3.0), (1.0, 3.5), (1.0, 4.0), (1.25, 3.0), (1.25, 3.5), (1.25, 4.0), (0.5, 3.0), (0.0, 3.0)]:
        dm = (df["D"] >= lo) & (df["D"] < hi)
        for gn, gm in [("D_only", pd.Series(True, index=df.index)), ("RSI10", cRSI10), ("H1_0", cH1_0), ("H1_5", cH1_5), ("H1_or_RSI10", cH1_0 | cRSI10), ("H1_and_RSI10", cH1_0 & cRSI10)]:
            for lag_flag, lm in [("", pd.Series(True, index=df.index)), ("_lag0", cLag0)]:
                if len(grid96) < 96:
                    grid96.append((f"D[{lo},{hi})_{gn}{lag_flag}", dm & gm & lm))

    a1_oos_mask = pd.Series(False, index=df.index)
    for Y in range(2019, 2026):
        tr_idx = df["Year"] < Y
        te_idx = df["Year"] == Y
        best = None
        for rname, rmask in grid96:
            m_tr = tr_idx & rmask
            if int(m_tr.sum()) < 0.12 * int(tr_idx.sum()):
                continue
            sc = float(df.loc[m_tr, "NetPnL_True"].sum())
            if best is None or sc > best[0]:
                best = (sc, rname, rmask)
        _, cname, cmask = best
        a1_oos_mask.loc[te_idx] = cmask.loc[te_idx]
        met = eval_filter_metrics(df[te_idx & cmask])
        rows.append({
            "Protocol": "Audit1_2Way_Grid96_CappedD",
            "SplitType": "RollingYear",
            "TrainPeriod": f"2014-{Y-1}",
            "ValPeriod": "NONE (2-Way)",
            "TestPeriod": str(Y),
            "ChosenRule": cname,
            **met,
        })
    rows.append({
        "Protocol": "Audit1_2Way_Grid96_CappedD",
        "SplitType": "PooledSummary",
        "TrainPeriod": "Expanding",
        "ValPeriod": "NONE (2-Way)",
        "TestPeriod": "2019-2025 (7Y Overlap)",
        "ChosenRule": "POOLED_OOS",
        **eval_filter_metrics(df[(df["Year"] >= 2019) & a1_oos_mask]),
    })

    # ------------------------------------------------------------------
    # (C) UNIFIED PRE-REGISTERED 3-WAY ROLLING WF (Train -> Val -> Untouched Test, 2019-2025)
    # ------------------------------------------------------------------
    u3_rolling_mask = pd.Series(False, index=df.index)
    for Y in range(2019, 2026):
        tr_idx = df["Year"] <= (Y - 3)
        val_idx = (df["Year"] >= (Y - 2)) & (df["Year"] <= (Y - 1))
        te_idx = df["Year"] == Y
        tr_n = int(tr_idx.sum())

        # Stage 1 (Train): rank all 49 pre-registered rules by Train risk-adjusted score, keep Top-K=8
        train_scored = []
        base_tr_s4 = float(df.loc[tr_idx, "IsStep4"].mean())
        for rname, rmask in rules49:
            m_tr = tr_idx & rmask
            n_tr = int(m_tr.sum())
            if n_tr < max(50, int(0.12 * tr_n)):
                continue
            s4_tr = float(df.loc[m_tr, "IsStep4"].mean())
            net_tr = float(df.loc[m_tr, "NetPnL_True"].sum())
            dd_tr = max(150.0, closed_max_dd(df.loc[m_tr, "NetPnL_True"]))
            # Pre-registered Train screening score: risk-adjusted return + S4 improvement
            sc_tr = (net_tr / dd_tr) + 10.0 * (base_tr_s4 - s4_tr)
            train_scored.append((sc_tr, rname, rmask))
        train_scored.sort(key=lambda z: z[0], reverse=True)
        finalists = train_scored[:8]

        # Stage 2 (Validation): pick SINGLE winner among Top-8 using pre-registered Val objective
        # Objective = Val_Net / max(150, Val_ClosedMaxDD) + 5*(Val_Base_S4 - Val_Rule_S4)
        base_val_s4 = float(df.loc[val_idx, "IsStep4"].mean())
        best_val = None
        for _, rname, rmask in finalists:
            m_val = val_idx & rmask
            n_val = int(m_val.sum())
            if n_val < 20:
                continue
            s4_val = float(df.loc[m_val, "IsStep4"].mean())
            net_val = float(df.loc[m_val, "NetPnL_True"].sum())
            dd_val = max(150.0, closed_max_dd(df.loc[m_val, "NetPnL_True"]))
            sc_val = (net_val / dd_val) + 5.0 * (base_val_s4 - s4_val)
            if best_val is None or sc_val > best_val[0]:
                best_val = (sc_val, rname, rmask)
        if best_val is None:
            _, cname, cmask = finalists[0]
        else:
            _, cname, cmask = best_val

        # Stage 3 (Untouched Test = Year Y): evaluate ONCE, frozen
        u3_rolling_mask.loc[te_idx] = cmask.loc[te_idx]
        met = eval_filter_metrics(df[te_idx & cmask])
        rows.append({
            "Protocol": "Unified_3Way_Rolling_TrainValTest_49Rules",
            "SplitType": "RollingYear",
            "TrainPeriod": f"2014-{Y-3}",
            "ValPeriod": f"{Y-2}-{Y-1}",
            "TestPeriod": str(Y),
            "ChosenRule": cname,
            **met,
        })

    for lbl, yrs in [("2019-2024 (6Y OOS)", (df["Year"] >= 2019) & (df["Year"] <= 2024)),
                     ("2025 (Stress OOS)", df["Year"] == 2025),
                     ("2019-2025 (7Y Pooled OOS)", df["Year"] >= 2019)]:
        rows.append({
            "Protocol": "Unified_3Way_Rolling_TrainValTest_49Rules",
            "SplitType": "PooledSummary",
            "TrainPeriod": "2014..Y-3",
            "ValPeriod": "Y-2..Y-1",
            "TestPeriod": lbl,
            "ChosenRule": "POOLED_3WAY_OOS",
            **eval_filter_metrics(df[yrs & u3_rolling_mask]),
        })

    # ------------------------------------------------------------------
    # (D) UNIFIED PRE-REGISTERED 3-WAY FIXED MACRO SPLIT:
    #     Train=2014-2018 -> Val=2019-2021 -> Untouched Test=2022-2024 & Stress=2025
    # ------------------------------------------------------------------
    tr_m = df["Year"] <= 2018
    val_m = (df["Year"] >= 2019) & (df["Year"] <= 2021)
    te1_m = (df["Year"] >= 2022) & (df["Year"] <= 2024)
    te2_m = df["Year"] == 2025

    base_tr_s4 = float(df.loc[tr_m, "IsStep4"].mean())
    tr_list = []
    for rname, rmask in rules49:
        m = tr_m & rmask
        if int(m.sum()) < max(100, int(0.10 * int(tr_m.sum()))):
            continue
        s4 = float(df.loc[m, "IsStep4"].mean())
        net = float(df.loc[m, "NetPnL_True"].sum())
        dd = max(150.0, closed_max_dd(df.loc[m, "NetPnL_True"]))
        tr_list.append(((net / dd) + 10.0 * (base_tr_s4 - s4), rname, rmask))
    tr_list.sort(key=lambda z: z[0], reverse=True)
    fin_macro = tr_list[:8]

    base_val_s4 = float(df.loc[val_m, "IsStep4"].mean())
    best_m = None
    for _, rname, rmask in fin_macro:
        m = val_m & rmask
        if int(m.sum()) < 50:
            continue
        s4 = float(df.loc[m, "IsStep4"].mean())
        net = float(df.loc[m, "NetPnL_True"].sum())
        dd = max(150.0, closed_max_dd(df.loc[m, "NetPnL_True"]))
        sc = (net / dd) + 5.0 * (base_val_s4 - s4)
        if best_m is None or sc > best_m[0]:
            best_m = (sc, rname, rmask)
    _, macro_winner_name, macro_winner_mask = best_m

    for lbl, pm in [("2014-2018 (Train)", tr_m), ("2019-2021 (Validation)", val_m),
                    ("2022-2024 (Untouched Test)", te1_m), ("2025 (Untouched Stress)", te2_m),
                    ("2022-2025 (All Untouched 4Y)", te1_m | te2_m)]:
        rows.append({
            "Protocol": "Unified_3Way_FixedMacro_49Rules",
            "SplitType": "FixedMacro",
            "TrainPeriod": "2014-2018",
            "ValPeriod": "2019-2021",
            "TestPeriod": lbl,
            "ChosenRule": macro_winner_name,
            **eval_filter_metrics(df[pm & macro_winner_mask]),
        })

    # Add Fixed Benchmarks over 2019-2025 & 2022-2025 for direct apples-to-apples comparison
    for bname in ["Baseline", "A0_D_1_3", "H_D_and_H1_gt_0", "H_str_D_and_H1_ge_5", "Phys_H5_Dbps6_D3_H1ge5", "A_D_and_RSI10_or_H1", "B_FilterB_Proposed"]:
        bm = masks_named[bname]
        for lbl, yrs in [("2014-2018", df["Year"] <= 2018),
                         ("2019-2024", (df["Year"] >= 2019) & (df["Year"] <= 2024)),
                         ("2025", df["Year"] == 2025),
                         ("2019-2025 (7Y Overlap)", df["Year"] >= 2019),
                         ("2022-2025 (4Y Untouched)", df["Year"] >= 2022)]:
            rows.append({
                "Protocol": f"FixedBenchmark_{bname}",
                "SplitType": "Benchmark",
                "TrainPeriod": "InSampleFixed" if bname == "B_FilterB_Proposed" else "FixedRule",
                "ValPeriod": "NONE",
                "TestPeriod": lbl,
                "ChosenRule": bname,
                **eval_filter_metrics(df[yrs & bm]),
            })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "11_walkforward_reconciliation_3way.csv", index=False)
    return res, u3_rolling_mask


def run_regime_stability(df: pd.DataFrame, u3_mask: pd.Series, out_dir: pathlib.Path) -> pd.DataFrame:
    """Section 5.6: Stability across Gold Price regimes and Volatility (M1 ATRRegime) regimes."""
    masks = get_named_filter_masks(df)
    eval_rules = [
        ("Baseline", masks["Baseline"]),
        ("A0_D_1_3", masks["A0_D_1_3"]),
        ("H_D_and_H1_gt_0", masks["H_D_and_H1_gt_0"]),
        ("H_str_D_and_H1_ge_5", masks["H_str_D_and_H1_ge_5"]),
        ("Phys_H5_Dbps6_D3_H1ge5", masks["Phys_H5_Dbps6_D3_H1ge5"]),
        ("A_D_and_RSI10_or_H1", masks["A_D_and_RSI10_or_H1"]),
        ("B_FilterB_Proposed", masks["B_FilterB_Proposed"]),
        ("Unified_3Way_RollingWF_19_25", u3_mask),
    ]
    regimes = [
        ("GoldPrice", "R1_LowGold_lt1500", df["Price"] < 1500.0),
        ("GoldPrice", "R2_MidGold_1500_2200", (df["Price"] >= 1500.0) & (df["Price"] < 2200.0)),
        ("GoldPrice", "R3_HighGold_2200_3000", (df["Price"] >= 2200.0) & (df["Price"] < 3000.0)),
        ("GoldPrice", "R4_ExtremeGold_ge3000", df["Price"] >= 3000.0),
    ]
    # Volatility regime based on M1_ATRRegime (strictly shift=1 causal)
    atr_reg = pd.to_numeric(df["M1_ATRRegime"], errors="coerce")
    q33, q67 = np.nanpercentile(atr_reg, [33.3, 66.7])
    regimes.extend([
        ("VolRegime_M1ATR", f"V1_Calm_le_{q33:.2f}", atr_reg <= q33),
        ("VolRegime_M1ATR", f"V2_Normal_{q33:.2f}_{q67:.2f}", (atr_reg > q33) & (atr_reg <= q67)),
        ("VolRegime_M1ATR", f"V3_HighVol_gt_{q67:.2f}", atr_reg > q67),
    ])

    rows = []
    for rtype, rlbl, rmask in regimes:
        for fname, fmask in eval_rules:
            sub = df[rmask & fmask]
            if fname == "Unified_3Way_RollingWF_19_25":
                sub = df[rmask & (df["Year"] >= 2019) & fmask]
            met = eval_filter_metrics(sub)
            rows.append({
                "RegimeType": rtype,
                "Regime": rlbl,
                "RegimeTotalN": int(rmask.sum()),
                "Rule": fname,
                **met,
            })
    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "12_walkforward_regime_stability.csv", index=False)
    return res


def run_master_statistical_tests(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    """Section 5.5 & Section 6.7: Comprehensive statistical inference & multiple-testing correction."""
    rng = np.random.default_rng(SEED)
    masks = get_named_filter_masks(df)
    rows = []

    # ------------------------------------------------------------------
    # 1. Exact Marginal Fisher (1-sided & 2-sided) + Welch t-test on NetPnL
    # ------------------------------------------------------------------
    marginal_specs = [
        ("D[1,3) vs outside D[1,3)", masks["A0_D_1_3"], masks["Baseline"]),
        ("RSI>=10 vs <10 (Full 5742)", masks["RSI10_only"], masks["Baseline"]),
        ("RSI>=10 vs <10 (Inside D[1,3))", masks["RSI10_only"], masks["A0_D_1_3"]),
        ("H1_DI>0 vs <=0 (Full 5742)", masks["H1_DI_gt_0_only"], masks["Baseline"]),
        ("H1_DI>0 vs <=0 (Inside D[1,3))", masks["H1_DI_gt_0_only"], masks["A0_D_1_3"]),
        ("H1_DI>=+5 vs <+5 (Full 5742)", masks["H1_DI_ge_5_only"], masks["Baseline"]),
        ("H1_DI>=+5 vs <+5 (Inside D[1,3))", masks["H1_DI_ge_5_only"], masks["A0_D_1_3"]),
        ("H1_DI>=+10 vs <+10 (Inside D[1,3))", masks["H1_DI_ge_10_only"], masks["A0_D_1_3"]),
        ("H1_DI>=+20 vs <+20 (Inside D[1,3))", masks["H1_DI_ge_20_only"], masks["A0_D_1_3"]),
        ("RSILag3==0 vs >0 (Full 5742)", masks["RSILag3_eq_0_only"], masks["Baseline"]),
        ("RSILag3==0 vs >0 (Inside D[1,3))", masks["RSILag3_eq_0_only"], masks["A0_D_1_3"]),
        ("RSILag3==0 vs >0 (Inside A: B vs A\\B)", masks["RSILag3_eq_0_only"], masks["A_D_and_RSI10_or_H1"]),
        ("RSILag3<=1 vs >=2 (Full 5742)", masks["RSILag3_le_1_only"], masks["Baseline"]),
        ("(RSI>=10|H1>0) vs neither (Inside D[1,3): A vs A0\\A)", masks["RSI10_or_H1_noD"], masks["A0_D_1_3"]),
    ]
    for desc, cond, univ in marginal_specs:
        in_sub = df[univ & cond]
        out_sub = df[univ & (~cond)]
        p1_s4, p2_s4 = fisher_1_and_2(cond, df["IsStep4"], universe=univ)
        p1_s5, p2_s5 = fisher_1_and_2(cond, df["IsStep5"], universe=univ)
        p1_st, p2_st = fisher_1_and_2(cond, df["IsStop"], universe=univ)
        t_stat, t_p = stats.ttest_ind(in_sub["NetPnL_True"], out_sub["NetPnL_True"], equal_var=False)
        rows.append({
            "TestCategory": "Marginal_Fisher_Welch",
            "TestName": desc,
            "N_In": len(in_sub), "N_Out": len(out_sub),
            "Metric_In": f"S4={100*in_sub['IsStep4'].mean():.2f}%, S5={100*in_sub['IsStep5'].mean():.2f}%, St={100*in_sub['IsStop'].mean():.2f}%, Avg=${in_sub['NetPnL_True'].mean():.2f}",
            "Metric_Out": f"S4={100*out_sub['IsStep4'].mean():.2f}%, S5={100*out_sub['IsStep5'].mean():.2f}%, St={100*out_sub['IsStop'].mean():.2f}%, Avg=${out_sub['NetPnL_True'].mean():.2f}",
            "Stat_Value": round(float(t_stat), 3),
            "p_1sided_S4": p1_s4, "p_2sided_S4": p2_s4,
            "p_1sided_S5": p1_s5, "p_2sided_S5": p2_s5,
            "p_1sided_Stop": p1_st, "p_2sided_Stop": p2_st,
            "p_Net_or_Main": round(float(t_p), 6),
            "q_BH_or_CI": "",
        })

    # ------------------------------------------------------------------
    # 2. Matched-Rate Random Subsample Permutations (B = 10,000, seed = 20261222)
    # ------------------------------------------------------------------
    B_PERM = 10000
    perm_specs = [
        ("Filter B (956) sampled from Baseline (5742)", masks["B_FilterB_Proposed"], masks["Baseline"]),
        ("Filter B (956) sampled from A0 D[1,3) (2718)", masks["B_FilterB_Proposed"], masks["A0_D_1_3"]),
        ("Filter B (956) sampled from Filter A (1857)", masks["B_FilterB_Proposed"], masks["A_D_and_RSI10_or_H1"]),
        ("H_str D[1,3)&H1>=5 (812) sampled from Baseline (5742)", masks["H_str_D_and_H1_ge_5"], masks["Baseline"]),
        ("H_str D[1,3)&H1>=5 (812) sampled from A0 D[1,3) (2718)", masks["H_str_D_and_H1_ge_5"], masks["A0_D_1_3"]),
        ("Phys_H5 Dbps>=6&D<3&H1>=5 (814) sampled from Baseline (5742)", masks["Phys_H5_Dbps6_D3_H1ge5"], masks["Baseline"]),
        ("Phys_H5 Dbps>=6&D<3&H1>=5 (814) sampled from Phys_Dbps>=6&D<3 (2721)", masks["Phys_H5_Dbps6_D3_H1ge5"], masks["Phys_Dbps_ge_6_D_lt_3"]),
    ]
    for desc, target_m, univ_m in perm_specs:
        u_df = df[univ_m].reset_index(drop=True)
        obs_df = df[univ_m & target_m]
        k = len(obs_df)
        N = len(u_df)
        obs_s4 = int(obs_df["IsStep4"].sum())
        obs_s5 = int(obs_df["IsStep5"].sum())
        obs_st = int(obs_df["IsStop"].sum())
        obs_net = float(obs_df["NetPnL_True"].sum())

        arr_s4 = u_df["IsStep4"].to_numpy(dtype=np.int32)
        arr_s5 = u_df["IsStep5"].to_numpy(dtype=np.int32)
        arr_st = u_df["IsStop"].to_numpy(dtype=np.int32)
        arr_net = u_df["NetPnL_True"].to_numpy(dtype=np.float64)

        c_s4 = c_s5 = c_st = c_net = 0
        for _ in range(B_PERM):
            idx = rng.choice(N, size=k, replace=False)
            if int(arr_s4[idx].sum()) <= obs_s4:
                c_s4 += 1
            if int(arr_s5[idx].sum()) <= obs_s5:
                c_s5 += 1
            if int(arr_st[idx].sum()) <= obs_st:
                c_st += 1
            if float(arr_net[idx].sum()) >= obs_net:
                c_net += 1
        rows.append({
            "TestCategory": f"MatchedRate_Permutation_B{B_PERM}",
            "TestName": desc,
            "N_In": k, "N_Out": N,
            "Metric_In": f"Obs: S4={obs_s4} ({100*obs_s4/k:.2f}%), S5={obs_s5} ({100*obs_s5/k:.2f}%), St={obs_st} ({100*obs_st/k:.2f}%), Net=${obs_net:.2f}",
            "Metric_Out": f"Universe N={N}",
            "Stat_Value": round(obs_net, 2),
            "p_1sided_S4": round((c_s4 + 1) / (B_PERM + 1), 6), "p_2sided_S4": np.nan,
            "p_1sided_S5": round((c_s5 + 1) / (B_PERM + 1), 6), "p_2sided_S5": np.nan,
            "p_1sided_Stop": round((c_st + 1) / (B_PERM + 1), 6), "p_2sided_Stop": np.nan,
            "p_Net_or_Main": round((c_net + 1) / (B_PERM + 1), 6),
            "q_BH_or_CI": f"Seed={SEED}",
        })

    # ------------------------------------------------------------------
    # 3. Monthly Block Bootstrap (142 calendar months, B = 5,000)
    # ------------------------------------------------------------------
    B_BOOT = 5000
    all_months = sorted(df["YearMonth"].unique())
    m_to_i = {m: i for i, m in enumerate(all_months)}
    n_mo = len(all_months)
    boot_idx = rng.integers(0, n_mo, size=(B_BOOT, n_mo))

    def monthly_vec(mask: pd.Series, col: str = "NetPnL_True") -> np.ndarray:
        v = np.zeros(n_mo, dtype=np.float64)
        grp = df[mask].groupby("YearMonth")[col].sum()
        for ym, val in grp.items():
            v[m_to_i[ym]] = float(val)
        return v

    for desc, rname in [
        ("Filter B NetUSD (142-month Block Bootstrap)", "B_FilterB_Proposed"),
        ("Filter A NetUSD (142-month Block Bootstrap)", "A_D_and_RSI10_or_H1"),
        ("H_str (D[1,3)&H1>=5) NetUSD (142-month Block Bootstrap)", "H_str_D_and_H1_ge_5"),
        ("Phys_H5 (Dbps>=6&D<3&H1>=5) NetUSD (142-month Block Bootstrap)", "Phys_H5_Dbps6_D3_H1ge5"),
        ("A0 (D[1,3)) NetUSD (142-month Block Bootstrap)", "A0_D_1_3"),
    ]:
        mv = monthly_vec(masks[rname])
        sums = mv[boot_idx].sum(axis=1)
        lo, med, hi = np.percentile(sums, [2.5, 50.0, 97.5])
        p_pos = float(np.mean(sums > 0.0))
        rows.append({
            "TestCategory": f"MonthlyBlockBootstrap_B{B_BOOT}",
            "TestName": desc,
            "N_In": int(masks[rname].sum()), "N_Out": n_mo,
            "Metric_In": f"Obs=${mv.sum():.2f}, BootMed=${med:.2f}",
            "Metric_Out": f"P(Net>0)={100*p_pos:.2f}%",
            "Stat_Value": round(float(mv.sum()), 2),
            "p_1sided_S4": np.nan, "p_2sided_S4": np.nan,
            "p_1sided_S5": np.nan, "p_2sided_S5": np.nan,
            "p_1sided_Stop": np.nan, "p_2sided_Stop": np.nan,
            "p_Net_or_Main": round(1.0 - p_pos, 6),
            "q_BH_or_CI": f"95% CI=[${lo:.1f}, ${hi:.1f}]",
        })

    # Difference B - A and H_str - B monthly block bootstrap
    for desc, r1, r2 in [
        ("Net Difference: Filter B minus Filter A (Monthly Bootstrap)", "B_FilterB_Proposed", "A_D_and_RSI10_or_H1"),
        ("Net Difference: Filter B minus H_str (Monthly Bootstrap)", "B_FilterB_Proposed", "H_str_D_and_H1_ge_5"),
        ("StopRate Difference: Filter B minus Filter A (pp, Monthly Bootstrap)", "B_FilterB_Proposed", "A_D_and_RSI10_or_H1"),
    ]:
        if "StopRate" in desc:
            st1 = monthly_vec(masks[r1], "IsStop"); n1 = monthly_vec(masks[r1], "IsBuy") + monthly_vec(masks[r1] & (~df["IsBuy"]), "SetupID").clip(0, 0)
            # Proper monthly count vectors
            cnt1 = np.zeros(n_mo); cnt2 = np.zeros(n_mo)
            for ym, v in df[masks[r1]].groupby("YearMonth").size().items(): cnt1[m_to_i[ym]] = v
            for ym, v in df[masks[r2]].groupby("YearMonth").size().items(): cnt2[m_to_i[ym]] = v
            st2 = monthly_vec(masks[r2], "IsStop")
            r1_boot = 100.0 * st1[boot_idx].sum(axis=1) / np.maximum(1.0, cnt1[boot_idx].sum(axis=1))
            r2_boot = 100.0 * st2[boot_idx].sum(axis=1) / np.maximum(1.0, cnt2[boot_idx].sum(axis=1))
            diff = r1_boot - r2_boot
            obs_diff = 100.0 * st1.sum() / cnt1.sum() - 100.0 * st2.sum() / cnt2.sum()
            lo, hi = np.percentile(diff, [2.5, 97.5])
            p_imp = float(np.mean(diff >= 0.0))
            rows.append({
                "TestCategory": f"MonthlyBlockBootstrap_B{B_BOOT}",
                "TestName": desc,
                "N_In": int(cnt1.sum()), "N_Out": int(cnt2.sum()),
                "Metric_In": f"ObsDiff={obs_diff:+.3f}pp", "Metric_Out": f"Includes 0? {lo <= 0 <= hi}",
                "Stat_Value": round(float(obs_diff), 3),
                "p_1sided_S4": np.nan, "p_2sided_S4": np.nan, "p_1sided_S5": np.nan, "p_2sided_S5": np.nan,
                "p_1sided_Stop": round(p_imp, 6), "p_2sided_Stop": np.nan,
                "p_Net_or_Main": round(p_imp, 6),
                "q_BH_or_CI": f"95% CI=[{lo:+.3f}pp, {hi:+.3f}pp]",
            })
        else:
            dvec = monthly_vec(masks[r1]) - monthly_vec(masks[r2])
            sums = dvec[boot_idx].sum(axis=1)
            lo, hi = np.percentile(sums, [2.5, 97.5])
            p_gt0 = float(np.mean(sums > 0.0))
            rows.append({
                "TestCategory": f"MonthlyBlockBootstrap_B{B_BOOT}",
                "TestName": desc,
                "N_In": int(masks[r1].sum()), "N_Out": int(masks[r2].sum()),
                "Metric_In": f"ObsDiff=${dvec.sum():+.2f}", "Metric_Out": f"P(Diff>0)={100*p_gt0:.2f}%",
                "Stat_Value": round(float(dvec.sum()), 2),
                "p_1sided_S4": np.nan, "p_2sided_S4": np.nan, "p_1sided_S5": np.nan, "p_2sided_S5": np.nan,
                "p_1sided_Stop": np.nan, "p_2sided_Stop": np.nan,
                "p_Net_or_Main": round(1.0 - p_gt0, 6),
                "q_BH_or_CI": f"95% CI=[${lo:+.1f}, ${hi:+.1f}]",
            })

    # ------------------------------------------------------------------
    # 4. BH-FDR & White's Reality Check / Max-T Data-Snooping Test across the 49 Pre-Registered Rules
    # ------------------------------------------------------------------
    rules49 = build_preregistered_49_rules(df)
    p_s4_list, p_s5_list, p_st_list = [], [], []
    mat_mo = np.zeros((len(rules49), n_mo), dtype=np.float64)
    for idx_r, (rname, rmask) in enumerate(rules49):
        p1_s4, _ = fisher_1_and_2(rmask, df["IsStep4"])
        p1_s5, _ = fisher_1_and_2(rmask, df["IsStep5"])
        p1_st, _ = fisher_1_and_2(rmask, df["IsStop"])
        p_s4_list.append(p1_s4); p_s5_list.append(p1_s5); p_st_list.append(p1_st)
        mat_mo[idx_r] = monthly_vec(rmask)

    q_s4 = bh_fdr(np.array(p_s4_list))
    q_s5 = bh_fdr(np.array(p_s5_list))
    q_st = bh_fdr(np.array(p_st_list))

    # Report key rules' BH-FDR q-values across the 49-rule family
    for key_r in ["FilterB_D[1,3)&(RSI10|H1>0)&Lag0", "D>=1.00&D<3.0&H1>=5", "Dbps>=6&D<3.0&H1>=5", "D>=1.00&D<3.0&H1>0", "D>=1.00&D<3.0&D_only"]:
        i = [r[0] for r in rules49].index(key_r)
        rows.append({
            "TestCategory": "BH_FDR_49RuleFamily",
            "TestName": f"BH-FDR ({key_r})",
            "N_In": int(rules49[i][1].sum()), "N_Out": len(rules49),
            "Metric_In": f"Raw p: S4={p_s4_list[i]:.5f}, S5={p_s5_list[i]:.5f}, St={p_st_list[i]:.5f}",
            "Metric_Out": f"Survivors q<0.05 in 49 rules: S4={int((q_s4<0.05).sum())}, S5={int((q_s5<0.05).sum())}, St={int((q_st<0.05).sum())}",
            "Stat_Value": round(float(q_st[i]), 5),
            "p_1sided_S4": p_s4_list[i], "p_2sided_S4": round(float(q_s4[i]), 6),
            "p_1sided_S5": p_s5_list[i], "p_2sided_S5": round(float(q_s5[i]), 6),
            "p_1sided_Stop": p_st_list[i], "p_2sided_Stop": round(float(q_st[i]), 6),
            "p_Net_or_Main": round(float(q_st[i]), 6),
            "q_BH_or_CI": f"q_S4={q_s4[i]:.4f}, q_S5={q_s5[i]:.4f}, q_Stop={q_st[i]:.4f}",
        })

    # White's Reality Check (centered monthly bootstrap Max-T across all 49 rules!)
    # H0: max_{k=1..49} E[Net_k - Benchmark] <= 0
    for bench_lbl, bench_vec in [
        ("vs_Zero ($0 Breakeven)", np.zeros(n_mo)),
        ("vs_A0 (D[1,3) Net)", monthly_vec(masks["A0_D_1_3"])),
    ]:
        diff_mat = mat_mo - bench_vec[None, :]  # (49, 142)
        obs_means = diff_mat.mean(axis=1)
        obs_sds = diff_mat.std(axis=1, ddof=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            obs_t = np.where(obs_sds > 0, np.sqrt(n_mo) * obs_means / obs_sds, -999.0)
        best_idx = int(np.argmax(obs_t))
        obs_max_t = float(obs_t[best_idx])
        obs_max_net = float(diff_mat[best_idx].sum())

        # Center each rule under null H0
        centered = diff_mat - obs_means[:, None]
        max_t_boot = np.empty(B_BOOT)
        with np.errstate(divide="ignore", invalid="ignore"):
            for b in range(B_BOOT):
                samp = centered[:, boot_idx[b]]  # (49, 142)
                bm = samp.mean(axis=1)
                bs = samp.std(axis=1, ddof=1)
                bt = np.where(bs > 0, np.sqrt(n_mo) * bm / bs, -999.0)
                max_t_boot[b] = float(np.max(bt))
        wrc_p = float((np.sum(max_t_boot >= obs_max_t) + 1) / (B_BOOT + 1))
        rows.append({
            "TestCategory": f"WhitesRealityCheck_MaxT_49Rules_B{B_BOOT}",
            "TestName": f"WRC Max-T Best Rule {bench_lbl}",
            "N_In": len(rules49), "N_Out": n_mo,
            "Metric_In": f"Best={rules49[best_idx][0]} (Diff=${obs_max_net:+.1f}, t={obs_max_t:.2f})",
            "Metric_Out": f"95% Null Max-T Crit={np.percentile(max_t_boot, 95):.2f}",
            "Stat_Value": round(obs_max_t, 3),
            "p_1sided_S4": np.nan, "p_2sided_S4": np.nan, "p_1sided_S5": np.nan, "p_2sided_S5": np.nan,
            "p_1sided_Stop": np.nan, "p_2sided_Stop": np.nan,
            "p_Net_or_Main": round(wrc_p, 6),
            "q_BH_or_CI": f"WRC p={wrc_p:.4f} (controls searching all 49 rules)",
        })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "13_statistical_tests_master.csv", index=False)
    return res
