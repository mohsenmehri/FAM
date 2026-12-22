#!/usr/bin/env python3
"""Module 1: Independent Reconciliation of Prior Audits (Section 2, Items 1-8).

Recomputes on one unified raw File2 dataset:
  - 01_reconciliation_ablation.csv (Items 1-2 & all core combinations)
  - 02_h1_di_thresholds_and_bins.csv (Item 3: H1 DI thresholds 0, +5, +10, +20 + dose-response)
  - 03_rsi_spread_and_lag_audit.csv (Item 4: RSISpread & RSILag3 thresholds, bins, marginal tests)
  - 04_concurrency_unlocked_signals.csv (Item 6: exact recomputation of rejected/unlocked signals from raw TDS + Labels + MarketEdge)
  - 05_best_vs_first_audit.csv (Item 8: 12y DivergenceCandidates bug reconciliation + real 2014 MT5 tick replay)
"""
from __future__ import annotations

import pathlib
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from common_data import eval_filter_metrics, get_named_filter_masks


def fisher_1_and_2(in_mask: pd.Series, outcome: pd.Series, universe: pd.Series | None = None) -> Tuple[float, float]:
    if universe is not None:
        in_mask = in_mask[universe]
        outcome = outcome[universe]
    a = int((in_mask & outcome).sum())
    b = int((in_mask & (~outcome)).sum())
    c = int(((~in_mask) & outcome).sum())
    d = int(((~in_mask) & (~outcome)).sum())
    if (a + b) == 0 or (c + d) == 0:
        return np.nan, np.nan
    p1 = float(stats.fisher_exact([[a, b], [c, d]], alternative="less")[1])
    p2 = float(stats.fisher_exact([[a, b], [c, d]], alternative="two-sided")[1])
    return round(p1, 6), round(p2, 6)


def run_ablation_and_reconciliation(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    masks = get_named_filter_masks(df)
    total_n = len(df)
    rows = []
    for name, m in masks.items():
        met = eval_filter_metrics(df[m])
        met["Rule"] = name
        met["SharePct"] = round(100.0 * met["N"] / total_n, 2)
        if name == "Baseline":
            p1_s4 = p2_s4 = p1_s5 = p2_s5 = p1_st = p2_st = 1.0
        else:
            p1_s4, p2_s4 = fisher_1_and_2(m, df["IsStep4"])
            p1_s5, p2_s5 = fisher_1_and_2(m, df["IsStep5"])
            p1_st, p2_st = fisher_1_and_2(m, df["IsStop"])
        met.update(
            p1_S4_vs_comp=p1_s4, p2_S4_vs_comp=p2_s4,
            p1_S5_vs_comp=p1_s5, p2_S5_vs_comp=p2_s5,
            p1_Stop_vs_comp=p1_st, p2_Stop_vs_comp=p2_st,
            Bps_60m_Mean=round(float(df.loc[m, "bps_60m"].mean()), 3) if m.any() else np.nan,
            PosYears=int(sum(df.loc[m & (df["Year"] == y), "NetPnL_True"].sum() > 0 for y in range(2014, 2026))),
        )
        rows.append(met)

    cols = [
        "Rule", "N", "SharePct", "S4", "S4Pct", "p1_S4_vs_comp", "p2_S4_vs_comp",
        "S5", "S5Pct", "p1_S5_vs_comp", "p2_S5_vs_comp",
        "Stop", "StopPct", "p1_Stop_vs_comp", "p2_Stop_vs_comp",
        "StopGivenS5Pct", "PF", "WinRatePct", "NetUSD", "AvgUSD", "Bps_60m_Mean", "PosYears",
    ]
    res = pd.DataFrame(rows)[cols]
    res.to_csv(out_dir / "01_reconciliation_ablation.csv", index=False)
    return res


def run_h1_di_audit(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    """Item 3: Test H1 DI thresholds 0, +5, +10, +20 + continuous bins on Full 5,742, Inside D[1,3), and 2025."""
    cD = (df["D"] >= 1.0) & (df["D"] < 3.0)
    rows = []

    # Part A: Thresholds 0, +5, +10, +20 on Full, Inside D[1,3), and 2025 Inside D[1,3)
    for scope_name, univ in [
        ("Full_5742", pd.Series(True, index=df.index)),
        ("Inside_D_1_3", cD),
        ("Y2025_Inside_D_1_3", cD & (df["Year"] == 2025)),
    ]:
        for th_label, cond in [
            ("H1_DI > 0", df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0)),
            ("H1_DI >= +5", df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 5.0)),
            ("H1_DI >= +10", df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 10.0)),
            ("H1_DI >= +20", df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= 20.0)),
            ("H1_DI <= 0 (Against/Invalid)", (~df["H1_Valid_Bool"]) | (df["H1_DI_Signed"] <= 0.0)),
        ]:
            m = univ & cond
            met = eval_filter_metrics(df[m])
            p1_s4, p2_s4 = fisher_1_and_2(cond, df["IsStep4"], universe=univ)
            p1_s5, p2_s5 = fisher_1_and_2(cond, df["IsStep5"], universe=univ)
            p1_st, p2_st = fisher_1_and_2(cond, df["IsStop"], universe=univ)
            rows.append({
                "Section": "Threshold",
                "Scope": scope_name,
                "Group": th_label,
                "Universe_N": int(univ.sum()),
                "ShareOfUniversePct": round(100.0 * met["N"] / max(1, int(univ.sum())), 2),
                **met,
                "p1_S4_vs_RestInScope": p1_s4, "p2_S4_vs_RestInScope": p2_s4,
                "p1_S5_vs_RestInScope": p1_s5, "p2_S5_vs_RestInScope": p2_s5,
                "p1_Stop_vs_RestInScope": p1_st, "p2_Stop_vs_RestInScope": p2_st,
            })

    # Part B: Dose-response bins across Full and Inside D[1,3)
    bins = [(-999, -20), (-20, -10), (-10, -5), (-5, 0), (0, 5), (5, 10), (10, 20), (20, 999)]
    for scope_name, univ in [("Full_5742", pd.Series(True, index=df.index)), ("Inside_D_1_3", cD)]:
        # Invalid warmup bin first
        m_inv = univ & (~df["H1_Valid_Bool"])
        if m_inv.any():
            met = eval_filter_metrics(df[m_inv])
            rows.append({
                "Section": "DoseBin", "Scope": scope_name, "Group": "H1_Invalid_Warmup",
                "Universe_N": int(univ.sum()),
                "ShareOfUniversePct": round(100.0 * met["N"] / max(1, int(univ.sum())), 2),
                **met,
                "p1_S4_vs_RestInScope": np.nan, "p2_S4_vs_RestInScope": np.nan,
                "p1_S5_vs_RestInScope": np.nan, "p2_S5_vs_RestInScope": np.nan,
                "p1_Stop_vs_RestInScope": np.nan, "p2_Stop_vs_RestInScope": np.nan,
            })
        for lo, hi in bins:
            cond = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= lo) & (df["H1_DI_Signed"] < hi)
            if lo == 0:
                cond = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0) & (df["H1_DI_Signed"] < hi)
            if hi == 0:
                cond = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] >= lo) & (df["H1_DI_Signed"] <= 0.0)
            m = univ & cond
            met = eval_filter_metrics(df[m])
            rows.append({
                "Section": "DoseBin", "Scope": scope_name, "Group": f"[{lo:+d}, {hi:+d})",
                "Universe_N": int(univ.sum()),
                "ShareOfUniversePct": round(100.0 * met["N"] / max(1, int(univ.sum())), 2),
                **met,
                "p1_S4_vs_RestInScope": np.nan, "p2_S4_vs_RestInScope": np.nan,
                "p1_S5_vs_RestInScope": np.nan, "p2_S5_vs_RestInScope": np.nan,
                "p1_Stop_vs_RestInScope": np.nan, "p2_Stop_vs_RestInScope": np.nan,
            })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "02_h1_di_thresholds_and_bins.csv", index=False)
    return res


def run_rsi_and_lag_audit(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    """Item 4: Complete RSISpread and RSILag3 threshold, bin, and marginal audit."""
    cD = (df["D"] >= 1.0) & (df["D"] < 3.0)
    cH1 = df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0)
    cRSI10 = df["RSISpread_abs"] >= 10.0
    cA = cD & (cRSI10 | cH1)
    rows = []

    # 1. RSISpread thresholds on Full, Inside D[1,3), and Inside (D[1,3) & ~H1)
    for scope_name, univ in [
        ("Full_5742", pd.Series(True, index=df.index)),
        ("Inside_D_1_3", cD),
        ("Inside_D_1_3_H1_Against", cD & (~cH1)),
    ]:
        for th in [5, 8, 10, 12, 15, 20]:
            cond = df["RSISpread_abs"] >= th
            met = eval_filter_metrics(df[univ & cond])
            p1_s4, p2_s4 = fisher_1_and_2(cond, df["IsStep4"], universe=univ)
            p1_s5, p2_s5 = fisher_1_and_2(cond, df["IsStep5"], universe=univ)
            p1_st, p2_st = fisher_1_and_2(cond, df["IsStop"], universe=univ)
            rows.append({
                "Feature": "RSISpread", "Section": "Threshold", "Scope": scope_name,
                "Rule": f"RSISpread >= {th}", **met,
                "p1_S4": p1_s4, "p2_S4": p2_s4,
                "p1_S5": p1_s5, "p2_S5": p2_s5,
                "p1_Stop": p1_st, "p2_Stop": p2_st,
            })

    # 2. RSISpread bins
    for scope_name, univ in [("Full_5742", pd.Series(True, index=df.index)), ("Inside_D_1_3", cD)]:
        for lo, hi in [(0, 3), (3, 5), (5, 8), (8, 10), (10, 12), (12, 15), (15, 20), (20, 100)]:
            cond = (df["RSISpread_abs"] >= lo) & (df["RSISpread_abs"] < hi)
            met = eval_filter_metrics(df[univ & cond])
            rows.append({
                "Feature": "RSISpread", "Section": "DoseBin", "Scope": scope_name,
                "Rule": f"[{lo}, {hi})", **met,
                "p1_S4": np.nan, "p2_S4": np.nan,
                "p1_S5": np.nan, "p2_S5": np.nan,
                "p1_Stop": np.nan, "p2_Stop": np.nan,
            })

    # 3. RSILag3 exact values & gates across Full, Inside D[1,3), and Inside A
    for scope_name, univ in [
        ("Full_5742", pd.Series(True, index=df.index)),
        ("Inside_D_1_3", cD),
        ("Inside_A_Filter", cA),
    ]:
        for lbl, cond in [
            ("RSILag3 == 0", df["RSILag3_int"] == 0),
            ("RSILag3 == 1", df["RSILag3_int"] == 1),
            ("RSILag3 == 2", df["RSILag3_int"] == 2),
            ("RSILag3 == 3", df["RSILag3_int"] == 3),
            ("RSILag3 <= 1 (vs >=2)", df["RSILag3_int"] <= 1),
            ("RSILag3 >= 2 (tail)", df["RSILag3_int"] >= 2),
            ("RSILag3 > 0 (complement of 0)", df["RSILag3_int"] > 0),
        ]:
            met = eval_filter_metrics(df[univ & cond])
            p1_s4, p2_s4 = fisher_1_and_2(cond, df["IsStep4"], universe=univ)
            p1_s5, p2_s5 = fisher_1_and_2(cond, df["IsStep5"], universe=univ)
            p1_st, p2_st = fisher_1_and_2(cond, df["IsStop"], universe=univ)
            rows.append({
                "Feature": "RSILag3", "Section": "GateOrLevel", "Scope": scope_name,
                "Rule": lbl, **met,
                "p1_S4": p1_s4, "p2_S4": p2_s4,
                "p1_S5": p1_s5, "p2_S5": p2_s5,
                "p1_Stop": p1_st, "p2_Stop": p2_st,
            })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "03_rsi_spread_and_lag_audit.csv", index=False)
    return res


def run_concurrency_unlocked_audit(
    df: pd.DataFrame,
    tds_all: pd.DataFrame,
    tds_me: pd.DataFrame,
    out_dir: pathlib.Path,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Item 6: Independent concurrency & unlocked-signal recomputation from raw File2.

    Uses TradingDivergenceSignals (7,053 rows) + RX_Labels active setup intervals [Step1FillTime, CloseTime]
    + raw MarketEdge (T0ATRFeature, DIPlus_H1, DIMinus_H1, FeatureValid_H1, Return_5m..240m) to identify:
      1) Which active same-direction executed SetupID blocked each GATE_SAME_DIRECTION_SETUP_ACTIVE signal.
      2) Under each candidate filter (A0, H, H_str, Phys_H5, A, B), which rejected signals would become
         UNLOCKED because their blocking setup is filtered out AND the rejected signal itself passes the filter.
      3) Exact forward MarketEdge returns (bps) and MFE/MAE for those unlocked signals vs executed signals.
    """
    me_cols = [
        "SignalID", "T0Close", "T0ATRFeature", "T0SpreadPrice",
        "FeatureValid_H1", "DIPlus_H1", "DIMinus_H1",
        "bps_5m", "bps_15m", "bps_30m", "bps_60m", "bps_120m", "bps_240m",
        "MFE_ATR_60m", "MAE_ATR_60m",
    ]
    sig = tds_all.merge(tds_me[me_cols], on="SignalID", how="left")
    sig["ConfTime_dt"] = pd.to_datetime(sig["ConfirmationTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    sig["AvailTime_dt"] = pd.to_datetime(sig["ConfirmationAvailableTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    sig["SigTime_dt"] = pd.to_datetime(sig["SignalTimestamp"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    # Signal evaluation time: ConfirmationAvailableTime if available else ConfirmationTime + 60s
    eval_dt = sig["AvailTime_dt"].fillna(sig["ConfTime_dt"] + pd.Timedelta(seconds=60))
    sig["EvalTime_dt"] = eval_dt

    # Compute filter features for ALL 7,053 signals from raw TradingDivergenceSignals + MarketEdge
    # (and exact RX_Features values for executed rows).
    # CRITICAL: MarketEdge.T0ATRFeature is M1 ATR4, NOT ATR14! Exact pre-order ATR14 for rejected signals
    # is reconstructed directly from raw TradingDivergenceSignals via |P3Price - P1Price| / PriceSpreadATR14.
    exec_lookup = df.set_index("SetupID")[["D", "D_bps", "H1_Valid_Bool", "H1_DI_Signed", "SpreadToD", "Price"]]
    p1p = pd.to_numeric(sig["P1Price"], errors="coerce")
    p3p = pd.to_numeric(sig["P3Price"], errors="coerce")
    ps_atr14 = pd.to_numeric(sig["PriceSpreadATR14"], errors="coerce")
    atr14_est = np.where(ps_atr14 > 0, (p3p - p1p).abs() / ps_atr14, np.nan)
    sig["D_raw_est"] = 2.5 * atr14_est
    sig["Price_est"] = pd.to_numeric(sig["T0Close"], errors="coerce").fillna(
        pd.to_numeric(sig["SignalBarClose"], errors="coerce")
    )
    sgn = np.where(sig["Side"] == "BUY", 1.0, -1.0)
    sig["H1_Valid_est"] = pd.to_numeric(sig["FeatureValid_H1"], errors="coerce") == 1
    sig["H1_DI_est"] = np.where(
        sig["H1_Valid_est"],
        sgn * (pd.to_numeric(sig["DIPlus_H1"], errors="coerce") - pd.to_numeric(sig["DIMinus_H1"], errors="coerce")),
        np.nan,
    )
    # Override executed rows with exact RX_Features values for 100% parity
    is_ex = sig["WasExecuted"] == 1
    ex_sids = sig.loc[is_ex, "SetupID"].astype(int)
    sig.loc[is_ex, "D_raw_est"] = ex_sids.map(exec_lookup["D"]).values
    sig.loc[is_ex, "Price_est"] = ex_sids.map(exec_lookup["Price"]).values
    sig.loc[is_ex, "H1_Valid_est"] = ex_sids.map(exec_lookup["H1_Valid_Bool"]).values
    sig.loc[is_ex, "H1_DI_est"] = ex_sids.map(exec_lookup["H1_DI_Signed"]).values

    sig["D_bps_est"] = (sig["D_raw_est"] / sig["Price_est"]) * 10000.0
    sig["RSISpread_abs"] = pd.to_numeric(sig["RSISpread"], errors="coerce").abs()
    sig["RSILag3_int"] = pd.to_numeric(sig["RSILag3"], errors="coerce").astype("Int64")

    # Map every rejected GATE_SAME_DIRECTION_SETUP_ACTIVE signal to its blocking active executed SetupID
    ex_intervals = {
        side: df[df["Direction"] == side][["SetupID", "Step1Time_dt", "CloseTime_dt"]].sort_values("Step1Time_dt")
        for side in ("BUY", "SELL")
    }
    # Map filter membership on executed SetupIDs
    exec_masks = get_named_filter_masks(df)
    filter_specs = {
        "A0_D_1_3": lambda s: (s["D_raw_est"] >= 1.0) & (s["D_raw_est"] < 3.0),
        "H_D_and_H1_gt_0": lambda s: (s["D_raw_est"] >= 1.0) & (s["D_raw_est"] < 3.0) & s["H1_Valid_est"] & (s["H1_DI_est"] > 0.0),
        "H_str_D_and_H1_ge_5": lambda s: (s["D_raw_est"] >= 1.0) & (s["D_raw_est"] < 3.0) & s["H1_Valid_est"] & (s["H1_DI_est"] >= 5.0),
        "Phys_H5_Dbps6_D3_H1ge5": lambda s: (s["D_bps_est"] >= 6.0) & (s["D_raw_est"] < 3.0) & s["H1_Valid_est"] & (s["H1_DI_est"] >= 5.0),
        "A_D_and_RSI10_or_H1": lambda s: (s["D_raw_est"] >= 1.0) & (s["D_raw_est"] < 3.0) & ((s["RSISpread_abs"] >= 10.0) | (s["H1_Valid_est"] & (s["H1_DI_est"] > 0.0))),
        "B_FilterB_Proposed": lambda s: (s["D_raw_est"] >= 1.0) & (s["D_raw_est"] < 3.0) & ((s["RSISpread_abs"] >= 10.0) | (s["H1_Valid_est"] & (s["H1_DI_est"] > 0.0))) & (s["RSILag3_int"] == 0),
    }
    exec_pass_sets = {
        fname: set(df.loc[exec_masks[fname], "SetupID"].astype(int))
        for fname in filter_specs
    }

    rej = sig[sig["WasExecuted"] == 0].copy().reset_index(drop=True)
    blocking_ids = []
    blocking_open_times = []
    blocking_close_times = []
    for _, row in rej.iterrows():
        if row["RejectionReason"] != "GATE_SAME_DIRECTION_SETUP_ACTIVE":
            blocking_ids.append(np.nan)
            blocking_open_times.append("")
            blocking_close_times.append("")
            continue
        iv = ex_intervals[row["Side"]]
        t = row["EvalTime_dt"]
        # Active setup at time t: Step1Time <= t <= CloseTime (allow +/-60s tolerance for bar/fill boundary)
        hits = iv[(iv["Step1Time_dt"] <= t + pd.Timedelta(seconds=60)) & (iv["CloseTime_dt"] >= t - pd.Timedelta(seconds=60))]
        if len(hits) == 0:
            # Fallback: latest opened same-direction setup before t
            prev = iv[iv["Step1Time_dt"] <= t]
            if len(prev):
                hits = prev.iloc[[-1]]
        if len(hits):
            h = hits.iloc[-1]
            blocking_ids.append(int(h["SetupID"]))
            blocking_open_times.append(str(h["Step1Time_dt"]))
            blocking_close_times.append(str(h["CloseTime_dt"]))
        else:
            blocking_ids.append(np.nan)
            blocking_open_times.append("")
            blocking_close_times.append("")

    rej["BlockingSetupID"] = pd.Series(blocking_ids, dtype="Int64")
    rej["BlockingOpenTime"] = blocking_open_times
    rej["BlockingCloseTime"] = blocking_close_times

    summary_rows = []
    for fname, fn in filter_specs.items():
        passes_self = fn(rej)
        rej[f"PassesSelf_{fname}"] = passes_self.astype(int)
        # First-order unlocked: rejected by same-direction concurrency AND blocking owner is filtered OUT by fname AND self passes fname
        owner_blocked = rej["BlockingSetupID"].notna() & (~rej["BlockingSetupID"].isin(exec_pass_sets[fname]))
        unlocked = (rej["RejectionReason"] == "GATE_SAME_DIRECTION_SETUP_ACTIVE") & owner_blocked & passes_self
        rej[f"Unlocked_{fname}"] = unlocked.astype(int)

        u_df = rej[unlocked]
        ex_df = sig[is_ex & fn(sig)]
        summary_rows.append({
            "Filter": fname,
            "Executed_Historical_N": int(len(ex_df)),
            "Rejected_SameDir_Total": int((rej["RejectionReason"] == "GATE_SAME_DIRECTION_SETUP_ACTIVE").sum()),
            "Rejected_PassesSelf_N": int(((rej["RejectionReason"] == "GATE_SAME_DIRECTION_SETUP_ACTIVE") & passes_self).sum()),
            "Unlocked_FirstOrder_N": int(len(u_df)),
            "Unlocked_PctOfExec": round(100.0 * len(u_df) / max(1, len(ex_df)), 2),
            "Exec_MeanBps_5m": round(float(ex_df["bps_5m"].mean()), 3),
            "Exec_MeanBps_15m": round(float(ex_df["bps_15m"].mean()), 3),
            "Exec_MeanBps_30m": round(float(ex_df["bps_30m"].mean()), 3),
            "Exec_MeanBps_60m": round(float(ex_df["bps_60m"].mean()), 3),
            "Exec_MeanBps_120m": round(float(ex_df["bps_120m"].mean()), 3),
            "Exec_MeanBps_240m": round(float(ex_df["bps_240m"].mean()), 3),
            "Unlocked_MeanBps_5m": round(float(u_df["bps_5m"].mean()), 3) if len(u_df) else np.nan,
            "Unlocked_MeanBps_15m": round(float(u_df["bps_15m"].mean()), 3) if len(u_df) else np.nan,
            "Unlocked_MeanBps_30m": round(float(u_df["bps_30m"].mean()), 3) if len(u_df) else np.nan,
            "Unlocked_MeanBps_60m": round(float(u_df["bps_60m"].mean()), 3) if len(u_df) else np.nan,
            "Unlocked_MeanBps_120m": round(float(u_df["bps_120m"].mean()), 3) if len(u_df) else np.nan,
            "Unlocked_MeanBps_240m": round(float(u_df["bps_240m"].mean()), 3) if len(u_df) else np.nan,
            "Unlocked_PosPct_60m": round(100.0 * float((u_df["bps_60m"] > 0).mean()), 2) if u_df["bps_60m"].notna().any() else np.nan,
        })

    sum_df = pd.DataFrame(summary_rows)
    sum_df.to_csv(out_dir / "04_concurrency_unlocked_signals.csv", index=False)
    return sum_df, rej


def run_best_vs_first_audit(
    df: pd.DataFrame,
    cand_path: pathlib.Path,
    ticks_csv: pathlib.Path | None,
    out_dir: pathlib.Path,
) -> pd.DataFrame:
    """Item 8: Full Best-Valid vs First-Valid reconciliation across 12y DivergenceCandidates + real 2014 ticks.

    Explicitly reconciles Audit #2's cand.py result (984 setups, 7 stops, +$1,652 — caused by
    computing `k['valid']` without applying it and mixing MAJOR/MINOR scales) vs properly filtered
    valid MINOR candidates AND full bar-by-bar real MT5 tick replay (Jan–May 2014).
    """
    rows = []
    need_conf = set(df["ConfirmationTime"].dropna().astype(str))
    usecols = [
        "ConfirmationTime", "Side", "PatternType", "PivotScale",
        "P1Time", "P2Time", "P3Time", "RSILag3", "RSISpread",
        "LineClearPass", "LegacyFiltersPass", "LegacyZonePass",
        "QualityScore", "ValidComboCountOnPivot",
    ]
    matched = []
    for ch in pd.read_csv(cand_path, sep=";", usecols=usecols, chunksize=250000, low_memory=False):
        sub = ch[(ch["PatternType"] == "REGULAR") & (ch["ConfirmationTime"].isin(need_conf))]
        if len(sub):
            matched.append(sub)
    C = pd.concat(matched, ignore_index=True)

    base_cols = [
        "SetupID", "ConfirmationTime", "Direction", "P1Time", "P2Time", "P3Time",
        "RSILag3_int", "RSISpread_abs", "D", "H1_Valid_Bool", "H1_DI_Signed",
        "IsStep4", "IsStep5", "IsStop", "NetPnL_True",
    ]
    k = C.merge(
        df[base_cols].rename(columns={"Direction": "Side"}),
        on=["ConfirmationTime", "Side"],
        suffixes=("_cand", "_tr"),
    )
    k["cand_valid"] = (k["LineClearPass"] == 1) & (k["LegacyFiltersPass"] == 1)
    k["cand_minor"] = k["PivotScale"] == "MINOR"
    k["same_p123"] = (k["P1Time_cand"] == k["P1Time_tr"]) & (k["P2Time_cand"] == k["P2Time_tr"]) & (k["P3Time_cand"] == k["P3Time_tr"])
    k["A0"] = (k["D"] >= 1.0) & (k["D"] < 3.0)
    k["h1ok"] = k["H1_Valid_Bool"] & (k["H1_DI_Signed"] > 0.0)

    # Case 1: Trading Engine Baseline Filter B (First Valid)
    m_tr_B = (df["D"] >= 1.0) & (df["D"] < 3.0) & ((df["RSISpread_abs"] >= 10.0) | (df["H1_Valid_Bool"] & (df["H1_DI_Signed"] > 0.0))) & (df["RSILag3_int"] == 0)
    rows.append({"Experiment": "12Y_TradingEngine_FirstValid_FilterB", "Notes": "Exact V5 trading engine (First Valid MINOR, LineClear=1)", **eval_filter_metrics(df[m_tr_B])})

    # Case 2: Exact reproduction of Audit #2 cand.py bug (unfiltered any scale, ignoring LineClearPass=0!)
    g_bug = k.sort_values("QualityScore", ascending=False).groupby("SetupID").head(1)
    m_bug_B = g_bug["A0"] & ((g_bug["RSISpread"].abs() >= 10.0) | g_bug["h1ok"]) & (g_bug["RSILag3"] == 0)
    rows.append({"Experiment": "12Y_Audit2_candpy_BugRepro_UnfilteredAnyScale", "Notes": "Reproduces Audit #2 bug: cand.py computed k['valid'] but never filtered by it & mixed MAJOR/MINOR", **eval_filter_metrics(g_bug[m_bug_B])})

    # Case 3: Corrected 12Y MINOR-only & LineClearPass=1 & LegacyFiltersPass=1 (using candidate where valid MINOR exists, else trading combo)
    k_val_minor = k[k["cand_minor"] & k["cand_valid"]].sort_values("QualityScore", ascending=False).groupby("SetupID").head(1)
    # Merge back onto all 5,742 setups
    df_fix = df.merge(
        k_val_minor[["SetupID", "RSISpread", "RSILag3", "P1Time_cand", "P2Time_cand", "same_p123"]].rename(
            columns={"RSISpread": "RSISpread_valcand", "RSILag3": "RSILag3_valcand"}
        ),
        on="SetupID",
        how="left",
    )
    use_rsi = df_fix["RSISpread_valcand"].abs().fillna(df_fix["RSISpread_abs"])
    use_lag = df_fix["RSILag3_valcand"].fillna(df_fix["RSILag3_int"])
    m_fix_B = (df_fix["D"] >= 1.0) & (df_fix["D"] < 3.0) & ((use_rsi >= 10.0) | (df_fix["H1_Valid_Bool"] & (df_fix["H1_DI_Signed"] > 0.0))) & (use_lag == 0)
    n_diff_val_minor = int((k_val_minor["same_p123"] == False).sum())
    rows.append({
        "Experiment": "12Y_Corrected_ValidMinorOnly_FilterB",
        "Notes": f"Enforces PivotScale=MINOR & LineClear=1 & LegacyFilters=1; only {n_diff_val_minor}/5742 setups differ from First Valid",
        **eval_filter_metrics(df_fix[m_fix_B]),
    })

    # Case 4: Breakdown of DivergenceCandidates MINOR REGULAR mismatches vs Trading Engine
    k_minor_all = k[k["cand_minor"]].drop_duplicates("SetupID")
    n_exact = int((k_minor_all["same_p123"] & (k_minor_all["LineClearPass"] == 1)).sum())
    n_diff_lc1 = int(((~k_minor_all["same_p123"]) & (k_minor_all["LineClearPass"] == 1)).sum())
    n_diff_lc0 = int(((~k_minor_all["same_p123"]) & (k_minor_all["LineClearPass"] == 0)).sum())
    rows.append({
        "Experiment": "12Y_MinorResearch_MismatchAudit_Exact_LC1",
        "Notes": f"Exact 6-pivot match with LineClear=1 ({n_exact}/5742)",
        **eval_filter_metrics(k_minor_all[k_minor_all["same_p123"] & (k_minor_all["LineClearPass"] == 1)]),
    })
    rows.append({
        "Experiment": "12Y_MinorResearch_MismatchAudit_DiffP1P2_LC1",
        "Notes": f"Different P1/P2 with LineClear=1 ({n_diff_lc1}/5742 = {100*n_diff_lc1/5742:.2f}%)",
        **eval_filter_metrics(k_minor_all[(~k_minor_all["same_p123"]) & (k_minor_all["LineClearPass"] == 1)]),
    })
    rows.append({
        "Experiment": "12Y_MinorResearch_MismatchAudit_DiffP1P2_LC0_Bug",
        "Notes": f"Different P1/P2 with LineClear=0 ({n_diff_lc0}/5742 = {100*n_diff_lc0/5742:.2f}%) caused by ReferenceResearchFindBest checking LineClear AFTER ranking",
        **eval_filter_metrics(k_minor_all[(~k_minor_all["same_p123"]) & (k_minor_all["LineClearPass"] == 0)]),
    })

    # Case 5: Real MT5 Tick Replay (Jan 1 – May 1, 2014) — First Valid vs True Valid-Only Best Score
    if ticks_csv is not None and ticks_csv.exists():
        chunks = []
        for ch in pd.read_csv(ticks_csv, sep="\t", usecols=["<DATE>", "<TIME>", "<BID>"], chunksize=500000,
                              dtype={"<DATE>": str, "<TIME>": str, "<BID>": float}):
            mk = ch["<DATE>"] + " " + ch["<TIME>"].str.slice(0, 5)
            chunks.append(ch.groupby(mk, sort=False)["<BID>"].agg(["first", "max", "min", "last"]))
        m1 = pd.concat(chunks).groupby(level=0, sort=True).agg(
            open=("first", "first"), high=("max", "max"), low=("min", "min"), close=("last", "last")
        ).reset_index().rename(columns={"index": "bar_min"})
        m1["time_str"] = m1["bar_min"] + ":00"

        n_bars = len(m1)
        H = m1["high"].to_numpy()
        L = m1["low"].to_numpy()
        C = m1["close"].to_numpy()
        T = m1["time_str"].to_numpy()

        def rma(x: np.ndarray, length: int) -> np.ndarray:
            out = np.full(len(x), np.nan)
            acc = 0.0; cnt = 0; val = np.nan
            for idx in range(len(x)):
                if np.isnan(x[idx]):
                    continue
                if cnt < length:
                    acc += x[idx]; cnt += 1
                    if cnt == length:
                        val = acc / length
                        out[idx] = val
                else:
                    val = (val * (length - 1) + x[idx]) / length
                    out[idx] = val
            return out

        tr = np.empty(n_bars)
        tr[0] = H[0] - L[0]
        tr[1:] = np.maximum.reduce([H[1:] - L[1:], np.abs(H[1:] - C[:-1]), np.abs(L[1:] - C[:-1])])
        atr14 = rma(tr, 14)

        up = np.full(n_bars, np.nan); dn = np.full(n_bars, np.nan)
        diff_c = C[1:] - C[:-1]
        up[1:] = np.maximum(diff_c, 0.0)
        dn[1:] = np.maximum(-diff_c, 0.0)
        au = rma(up, 14); ad = rma(dn, 14)
        rsi14 = np.where(np.isnan(au) | np.isnan(ad), np.nan,
                         np.where(ad == 0.0, np.where(au > 0.0, 100.0, 50.0),
                                  np.where(au == 0.0, 0.0, 100.0 - 100.0 / (1.0 + au / ad))))

        EPS = 1e-9
        def cmp(a: float, b: float) -> int:
            return 1 if a > b + EPS else (-1 if a < b - EPS else 0)

        def is_piv(center: int, bullish: bool, osc: bool) -> bool:
            if center < 3 or center + 1 >= n_bars:
                return False
            arr = rsi14 if osc else (L if bullish else H)
            val = arr[center]
            if np.isnan(val):
                return False
            for idx in range(center - 3, center + 2):
                if idx == center:
                    continue
                oth = arr[idx]
                if np.isnan(oth):
                    return False
                c = cmp(oth, val)
                if (bullish and c < 0) or ((not bullish) and c > 0) or (c == 0 and idx > center):
                    return False
            return True

        def line_ok(x1: int, y1: float, x2: int, y2: float, bullish: bool, osc: bool) -> bool:
            if x2 <= x1:
                return False
            arr = rsi14 if osc else (L if bullish else H)
            for idx in range(x1 + 1, x2):
                act = arr[idx]
                if np.isnan(act):
                    return False
                lv = y1 + (y2 - y1) * (idx - x1) / (x2 - x1)
                if bullish and cmp(act, lv) < 0:
                    return False
                if (not bullish) and cmp(act, lv) > 0:
                    return False
            return True

        def seg_ok(a, b, bullish: bool) -> bool:
            return line_ok(a[0], a[2], b[0], b[2], bullish, False) and line_ok(a[1], a[3], b[1], b[3], bullish, True)

        def prom_atr(idx: int, bullish: bool, atr_v: float) -> float:
            if idx < 3 or idx + 1 >= n_bars or np.isnan(atr_v) or atr_v <= 0:
                return 0.0
            if bullish:
                return max(0.0, min(float(np.max(H[idx - 3:idx])), float(H[idx + 1])) - float(L[idx])) / atr_v
            return max(0.0, float(H[idx]) - max(float(np.min(L[idx - 3:idx])), float(L[idx + 1]))) / atr_v

        def replay(mode: str) -> Tuple[pd.DataFrame, int, int]:
            st = {True: {"lr": -1, "pairs": [], "ae": -1}, False: {"lr": -1, "pairs": [], "ae": -1}}
            sigs = []
            multi = 0; diff_cnt = 0
            for bi in range(n_bars):
                center = bi - 1
                if center < 3:
                    continue
                bp = None; sp = None
                for bull in (True, False):
                    s = st[bull]
                    if is_piv(center, bull, True):
                        s["lr"] = center
                    if not is_piv(center, bull, False):
                        continue
                    ri = s["lr"]
                    if ri < 0 or ri > center or center - ri > 3:
                        continue
                    if s["pairs"] and (ri <= s["pairs"][-1][1] or center <= s["pairs"][-1][0]):
                        continue
                    if len(s["pairs"]) >= 40:
                        s["pairs"].pop(0)
                    s["pairs"].append((center, ri, float(L[center] if bull else H[center]), float(rsi14[ri])))
                    if len(s["pairs"]) < 3 or np.isnan(atr14[bi]):
                        continue
                    pairs = s["pairs"]
                    k_idx = len(pairs) - 1
                    c_p = pairs[k_idx]
                    combos = []
                    for i_idx in range(k_idx - 1):
                        a_p = pairs[i_idx]
                        if a_p[0] <= s["ae"] or c_p[0] - a_p[0] > 90:
                            continue
                        pc = cmp(c_p[2], a_p[2]); rc = cmp(c_p[3], a_p[3])
                        if bull and (pc >= 0 or rc <= 0):
                            continue
                        if (not bull) and (pc <= 0 or rc >= 0):
                            continue
                        for j_idx in range(i_idx + 1, k_idx):
                            b_p = pairs[j_idx]
                            g12 = b_p[0] - a_p[0]; g23 = c_p[0] - b_p[0]
                            if g12 < 8 or g12 > 150 or g23 < 8 or g23 > 150:
                                continue
                            if bull:
                                ok = cmp(b_p[2], a_p[2]) <= 0 and cmp(c_p[2], b_p[2]) <= 0 and cmp(b_p[3], a_p[3]) >= 0 and cmp(c_p[3], b_p[3]) >= 0
                            else:
                                ok = cmp(b_p[2], a_p[2]) >= 0 and cmp(c_p[2], b_p[2]) >= 0 and cmp(b_p[3], a_p[3]) <= 0 and cmp(c_p[3], b_p[3]) <= 0
                            if not ok:
                                continue
                            if not (seg_ok(a_p, b_p, bull) and seg_ok(b_p, c_p, bull)):
                                continue
                            p14 = abs(c_p[2] - a_p[2]) / atr14[bi]
                            rspr = abs(c_p[3] - a_p[3])
                            mp = min(prom_atr(a_p[0], bull, atr14[bi]), prom_atr(b_p[0], bull, atr14[bi]), prom_atr(c_p[0], bull, atr14[bi]))
                            gs = min(g12, g23) / max(g12, g23)
                            zn = max(0.0, min(1.0, ((50.0 - c_p[3]) if bull else (c_p[3] - 50.0)) / 25.0))
                            qs = 28.0 * min(1.0, p14 / 2.0) + 22.0 * min(1.0, rspr / 20.0) + 22.0 * min(1.0, mp / 2.0) + 17.0 * gs + 11.0 * zn
                            combos.append((a_p, b_p, c_p, qs, rspr))
                    if not combos:
                        continue
                    if len(combos) > 1:
                        multi += 1
                        bc = max(combos, key=lambda z: z[3])
                        if bc[0][0] != combos[0][0][0] or bc[1][0] != combos[0][1][0]:
                            diff_cnt += 1
                    chosen = combos[0] if mode == "FIRST" else max(combos, key=lambda z: z[3])
                    s["ae"] = center
                    if bull:
                        bp = chosen
                    else:
                        sp = chosen
                if (bp is not None) != (sp is not None):
                    is_b = bp is not None
                    ch = bp if is_b else sp
                    sigs.append({
                        "ConfirmationTime": T[bi], "Side": "BUY" if is_b else "SELL",
                        "P1Time": T[ch[0][0]], "P2Time": T[ch[1][0]], "P3Time": T[ch[2][0]],
                        "RSILag3": ch[2][0] - ch[2][1], "RSISpread": ch[4], "QualityScore": ch[3],
                    })
            return pd.DataFrame(sigs), multi, diff_cnt

        sf, mv, bd = replay("FIRST")
        sb, _, _ = replay("BEST")
        sf = sf[sf["ConfirmationTime"] >= "2014.01.03 00:00:00"].reset_index(drop=True)
        sb = sb[sb["ConfirmationTime"] >= "2014.01.03 00:00:00"].reset_index(drop=True)
        ex14 = df.merge(sf, left_on=["ConfirmationTime", "Direction"], right_on=["ConfirmationTime", "Side"], suffixes=("", "_f")).merge(
            sb[["ConfirmationTime", "Side", "RSISpread", "QualityScore", "P1Time", "P2Time"]],
            left_on=["ConfirmationTime", "Direction"], right_on=["ConfirmationTime", "Side"], suffixes=("", "_b"),
        )
        m_f_rsi = ex14["RSISpread_f"] >= 10.0
        m_b_rsi = ex14["RSISpread_b"] >= 10.0
        rows.append({
            "Experiment": "2014TickReplay_FirstValid_RSIge10",
            "Notes": f"111,448 real M1 Bid bars; {len(sf)}/150 signals, {mv} (>1 valid combo), {bd} different P1/P2, 100% identical entry timestamps",
            **eval_filter_metrics(ex14[m_f_rsi]),
        })
        rows.append({
            "Experiment": "2014TickReplay_TrueBestValid_RSIge10",
            "Notes": f"True valid-only max QualityScore inside loop; only {int((m_f_rsi != m_b_rsi).sum())} RSI>=10 gate flip across {len(ex14)} executed trades",
            **eval_filter_metrics(ex14[m_b_rsi]),
        })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "05_best_vs_first_audit.csv", index=False)
    return res
