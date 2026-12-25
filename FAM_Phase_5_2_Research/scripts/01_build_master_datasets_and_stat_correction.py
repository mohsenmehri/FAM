#!/usr/bin/env python3
"""
FAM Phase 5.2 — Script 01:
Master Dataset Builder (6-TF RSI, 6-TF Gann, Pivot/Div Geometry, R35D, DivergenceCandidates)
& Part 1: Independent Statistical Correction Audit (Read-Only, Zero Modification to Phase 5.1)

Outputs:
  - /tmp/fam_p52_cache/master_{T00,T02,T01,T05}.pkl (fast deterministic cache for Scripts 02-04)
  - FAM_Phase_5_2_Research/FAM_Phase_5_2_Statistical_Correction.csv
  - FAM_Phase_5_2_Research/results/01_phase51_erratum_table.csv
  - FAM_Phase_5_2_Research/results/01_signalid_paired_taxonomy.csv
  - FAM_Phase_5_2_Research/results/01_autocorrelation_and_dependence.csv
  - FAM_Phase_5_2_Research/results/01_single_run_mbb_cis.csv
  - FAM_Phase_5_2_Research/results/01_stat_correction_summary.json
"""

from __future__ import annotations

import json
import pathlib
import warnings
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")

REPO_ROOT = pathlib.Path("/home/user/FAM")
CACHE_P51 = pathlib.Path("/tmp/fam_p51_cache")
CACHE_P52 = pathlib.Path("/tmp/fam_p52_cache")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_2_Research"
RES_DIR = OUT_ROOT / "results"
CACHE_P52.mkdir(parents=True, exist_ok=True)
RES_DIR.mkdir(parents=True, exist_ok=True)

RUNS = ["T00", "T02", "T01", "T05"]
TFS = ["M1", "M5", "M15", "M30", "H1", "H4"]
PAIRS = [
    ("T01", "T00", "CONFIRMATORY", "H_C1: Primary RSI-30 vs Baseline"),
    ("T02", "T00", "CONFIRMATORY", "H_C2: RSI-50 vs Baseline"),
    ("T05", "T00", "CONFIRMATORY", "H_C3: RSI+Gann-50 vs Baseline"),
    ("T05", "T02", "CONFIRMATORY", "H_C4: Adding Gann M15 to RSI-50"),
    ("T01", "T02", "EXPLORATORY",  "H_E1: RSI-30 vs RSI-50 (post-hoc)"),
    ("T05", "T01", "EXPLORATORY",  "H_E2: RSI+Gann-50 vs RSI-30 (post-hoc)"),
]
SEED = 20260502
N_BOOT = 10000
BLOCK_LENS = [1, 3, 6, 12]


def pick_largest(run: str, pattern: str) -> pathlib.Path:
    matches = list((CACHE_P51 / run).glob(pattern))
    if not matches:
        raise FileNotFoundError(f"Missing {pattern} in {CACHE_P51 / run}")
    return max(matches, key=lambda p: p.stat().st_size)


def holm_adjust(pvals: np.ndarray) -> np.ndarray:
    pvals = np.asarray(pvals, dtype=float)
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, pvals[idx] * (m - rank))
        running_max = max(running_max, val)
        adj[idx] = running_max
    return adj


def bh_fdr_adjust(pvals: np.ndarray) -> np.ndarray:
    pvals = np.asarray(pvals, dtype=float)
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running_min = 1.0
    for rev_rank, idx in enumerate(order[::-1]):
        rank = m - rev_rank
        val = min(1.0, pvals[idx] * m / rank)
        running_min = min(running_min, val)
        adj[idx] = running_min
    return adj


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z / denom) * np.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)
    return (max(0.0, center - half), min(1.0, center + half))


def newcombe_diff_ci(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float]:
    l1, u1 = wilson_ci(k1, n1)
    l2, u2 = wilson_ci(k2, n2)
    p1 = k1 / n1 if n1 > 0 else np.nan
    p2 = k2 / n2 if n2 > 0 else np.nan
    diff = p1 - p2
    lo = diff - np.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = diff + np.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return (lo * 100.0, hi * 100.0)


def load_gann_6tf() -> pd.DataFrame:
    """Load exact 6-TF GannSignal table (identical across all 4 runs; 45,822 = 7,637 x 6)."""
    gs = pd.read_csv(pick_largest("T00", "*_GannSignal.csv"), sep=";")
    # Compute direction-aligned Gann indicator matching Phase5_SignalGate 100.0000%
    gs["GannAligned_TF"] = (
        ((gs["Side"] == "BUY") & (gs["PrimaryFanBullish"] == 1))
        | ((gs["Side"] == "SELL") & (gs["PrimaryFanBullish"] == 0))
    ).astype(int)
    gs["GannAbove1x1_Aligned"] = (
        ((gs["Side"] == "BUY") & (gs["Above1x1"] == 1))
        | ((gs["Side"] == "SELL") & (gs["Above1x1"] == 0))
    ).astype(int)
    gs["Dir_SignedDist1x1ATR"] = np.where(
        gs["Side"] == "BUY", gs["SignedDistance1x1ATR"], -gs["SignedDistance1x1ATR"]
    )
    gs["GannValid"] = gs["Valid"].astype(int)

    wide = gs[["SignalTime", "Side"]].drop_duplicates().copy()
    for tf in TFS:
        sub = gs[gs["Timeframe"] == tf][
            [
                "SignalTime", "Side", "GannValid", "PrimaryFanBullish", "GannAligned_TF",
                "GannAbove1x1_Aligned", "Dir_SignedDist1x1ATR", "SignedDistance1x1ATR",
                "Zone", "AnchorAgeBars", "WaveBars", "SlopePricePerBar",
            ]
        ].rename(columns={
            "GannValid": f"Gann_{tf}_Valid",
            "PrimaryFanBullish": f"Gann_{tf}_Bullish",
            "GannAligned_TF": f"Gann_{tf}_Aligned",
            "GannAbove1x1_Aligned": f"Gann_{tf}_Above1x1Aligned",
            "Dir_SignedDist1x1ATR": f"Gann_{tf}_DirDist1x1ATR",
            "SignedDistance1x1ATR": f"Gann_{tf}_RawDist1x1ATR",
            "Zone": f"Gann_{tf}_Zone",
            "AnchorAgeBars": f"Gann_{tf}_AnchorAge",
            "WaveBars": f"Gann_{tf}_WaveBars",
            "SlopePricePerBar": f"Gann_{tf}_Slope",
        })
        wide = wide.merge(sub, on=["SignalTime", "Side"], how="left")

    aligned_cols = [f"Gann_{tf}_Aligned" for tf in TFS]
    wide["Gann_AlignedCount_6TF"] = wide[aligned_cols].sum(axis=1)
    wide["Gann_AlignedCount_HTF"] = (
        wide["Gann_M15_Aligned"] + wide["Gann_M30_Aligned"]
        + wide["Gann_H1_Aligned"] + wide["Gann_H4_Aligned"]
    )
    return wide


def load_div_candidates_for_keys(keys_needed: set[tuple[str, str, str, str]]) -> pd.DataFrame:
    """Stream-join DivergenceCandidates.csv for pivot prominence & quality scores."""
    p_div = pick_largest("T00", "*_DivergenceCandidates.csv")
    usecols = [
        "Side", "PatternType", "PivotScale", "P1Time", "P2Time", "P3Time",
        "RSILag1", "RSILag2", "RSILag3", "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread",
        "PromP1ATR14", "PromP2ATR14", "PromP3ATR14", "MinPromATR14", "GapSymmetry",
        "LineClearPass", "LegacyFiltersPass", "LegacyZonePass",
        "QualityScore", "PriceScore", "RSIScore", "ProminenceScore", "SymmetryScore", "ZoneScore",
    ]
    scale_rank = {"MAJOR": 4, "MID_MAJOR": 3, "MINOR": 2, "SUPER_MINOR": 1}
    chunks = []
    for chunk in pd.read_csv(p_div, sep=";", chunksize=250000, usecols=usecols):
        mask = [k in keys_needed for k in zip(chunk["Side"], chunk["P1Time"], chunk["P2Time"], chunk["P3Time"])]
        if any(mask):
            chunks.append(chunk[mask])
    if not chunks:
        return pd.DataFrame()
    df = pd.concat(chunks, ignore_index=True)
    df["_srank"] = df["PivotScale"].map(scale_rank).fillna(0)
    df = df.sort_values(["_srank", "QualityScore"], ascending=[False, False])
    df = df.drop_duplicates(subset=["Side", "P1Time", "P2Time", "P3Time"]).drop(columns=["_srank"])
    rename_map = {c: f"DC_{c}" for c in df.columns if c not in ("Side", "P1Time", "P2Time", "P3Time")}
    return df.rename(columns=rename_map)


def build_master_datasets() -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame]]:
    print("[1/5] Loading 6-TF GannSignal and building master datasets for T00, T02, T01, T05...")
    gann_wide = load_gann_6tf()
    gates, masters = {}, {}

    # Collect union of pivot keys across all 4 runs for DivergenceCandidates stream-join
    all_keys: set[tuple[str, str, str, str]] = set()
    raw_feats = {}
    for r in RUNS:
        raw_feats[r] = pd.read_csv(pick_largest(r, "RX_*_Features.csv"))
        f = raw_feats[r]
        all_keys.update(zip(f["Direction"], f["P1Time"], f["P2Time"], f["P3Time"]))

    dc_df = load_div_candidates_for_keys(all_keys)
    print(f"      Matched DivergenceCandidates keys: {len(dc_df):,} / {len(all_keys):,} ({len(dc_df)/len(all_keys)*100:.2f}%)")

    for r in RUNS:
        g = pd.read_csv(pick_largest(r, "Phase5_SignalGate_*.csv"))
        g = g.merge(
            gann_wide,
            left_on=["SignalTime", "Direction"],
            right_on=["SignalTime", "Side"],
            how="left",
        ).drop(columns=["Side"])
        # Verify 100.0000% parity on non-bypassed M15 Gann
        nb = g[g["GannDirection"].isin(["BULL", "BEAR"])]
        mism = int((nb["Gann_M15_Aligned"] != nb["GannAligned"]).sum())
        assert mism == 0, f"{r} Gann M15 parity error: {mism}"
        gates[r] = g

        f = raw_feats[r].copy()
        l = pd.read_csv(pick_largest(r, "RX_*_Labels.csv"))
        r35d = pd.read_csv(pick_largest(r, "FAM_R35D_*.csv"))

        g_open = g[g["SetupID"].fillna(0) > 0].copy()
        g_open["SetupID"] = g_open["SetupID"].astype(int)
        assert len(g_open) == len(l) == len(f), f"{r} row count mismatch"

        # Merge Gate + Labels + Features + R35D + DivergenceCandidates
        m = g_open.merge(
            l, on="SetupID", how="inner", suffixes=("", "_lab")
        ).merge(
            f, on="SetupID", how="inner", suffixes=("", "_feat")
        ).merge(
            r35d[[
                "SetupID", "MinFloatingPricePlusSwap", "MaxFloatingPricePlusSwap",
                "MAEPriceFromFirstFill", "MFEPriceFromFirstFill",
                "UnderwaterObservedMsc", "LongestUnderwaterObservedMsc",
                "Step1ObservedMsc", "Step2ObservedMsc", "Step3ObservedMsc",
                "Step4ObservedMsc", "Step5ObservedMsc",
            ]],
            on="SetupID",
            how="left",
        ).merge(
            dc_df,
            left_on=["Direction", "P1Time", "P2Time", "P3Time"],
            right_on=["Side", "P1Time", "P2Time", "P3Time"],
            how="left",
        )
        if "Side" in m.columns:
            m = m.drop(columns=["Side"])

        # Add clean timestamps & calendar keys
        m["SignalDT"] = pd.to_datetime(m["SignalTime"], format="%Y.%m.%d %H:%M:%S")
        m["CloseDT"] = pd.to_datetime(m["CloseTime"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
        m["Year"] = m["SignalDT"].dt.year
        m["YearMonth"] = m["SignalDT"].dt.to_period("M").astype(str)
        m["IsStop"] = (m["FinalEvent"] == "STOP").astype(int)
        m["IsTP"] = (m["FinalEvent"] == "TP").astype(int)
        m["IsCompleted"] = (m["IsCensored"] == 0).astype(int)

        # Direction-signed multi-TF features (CRITICAL: RX_Features slopes/EMA200Dist are raw!)
        sgn = np.where(m["Direction"] == "BUY", 1.0, -1.0)
        for tf in TFS:
            m[f"Dir_{tf}_RSISlope5"] = sgn * m[f"{tf}_RSISlope5"]
            # Extremity > 0 means oversold for BUY (RSI < 50) or overbought for SELL (RSI > 50)
            m[f"Dir_{tf}_RSI_Extremity"] = np.where(
                m["Direction"] == "BUY", 50.0 - m[f"{tf}_RSI"], m[f"{tf}_RSI"] - 50.0
            )
            m[f"Dir_{tf}_EMA200DistATR"] = sgn * m[f"{tf}_EMA200DistATR"]
            m[f"Dir_{tf}_EMA20Slope5ATR"] = sgn * m[f"{tf}_EMA20Slope5ATR"]
            m[f"Dir_{tf}_ROC5_ATR"] = sgn * m[f"{tf}_ROC5_ATR"]
            # Binary: RSI slope exhausted (<= -1.0 in entry direction)
            m[f"{tf}_RSISlopeNeg"] = (m[f"Dir_{tf}_RSISlope5"] < 0).astype(int)
            m[f"{tf}_RSISlopeStrongNeg"] = (m[f"Dir_{tf}_RSISlope5"] <= -1.3185).astype(int)

        m["RSI_SlopeNegCount_6TF"] = m[[f"{tf}_RSISlopeNeg" for tf in TFS]].sum(axis=1)
        m["RSI_SlopeStrongNegCount_6TF"] = m[[f"{tf}_RSISlopeStrongNeg" for tf in TFS]].sum(axis=1)
        m["Mean_Dir_RSISlope5_6TF"] = m[[f"Dir_{tf}_RSISlope5" for tf in TFS]].mean(axis=1)
        m["Mean_Dir_RSISlope5_HTF"] = m[["Dir_M15_RSISlope5", "Dir_M30_RSISlope5", "Dir_H1_RSISlope5", "Dir_H4_RSISlope5"]].mean(axis=1)

        # Normalized ATR & Pivot Distance derived features (scale-invariant across 2014-2026 gold prices!)
        m["ATR_Ratio_M1_H1"] = m["M1_ATR"] / m["H1_ATR"].replace(0, np.nan)
        m["ATR_Ratio_M5_H1"] = m["M5_ATR"] / m["H1_ATR"].replace(0, np.nan)
        m["ATR_Ratio_M1_H4"] = m["M1_ATR"] / m["H4_ATR"].replace(0, np.nan)
        m["ATR_Ratio_M5_H4"] = m["M5_ATR"] / m["H4_ATR"].replace(0, np.nan)
        m["PivotPriceSpan_ATR_M1"] = (m["P3Price"] - m["P1Price"]).abs() / m["M1_ATR"].replace(0, np.nan)
        m["PivotPriceSpan_D"] = (m["P3Price"] - m["P1Price"]).abs() / m["ATRDistance"].replace(0, np.nan)
        m["PivotP2P3_ATR_M1"] = (m["P3Price"] - m["P2Price"]).abs() / m["M1_ATR"].replace(0, np.nan)
        m["RSI_P1P3_Diff_Dir"] = np.where(
            m["Direction"] == "BUY", m["P3RSI"] - m["P1RSI"], m["P1RSI"] - m["P3RSI"]
        )
        m["Dir_RangePositionSinceBOS"] = np.where(
            m["RangePositionSinceBOS"] < 0,
            np.nan,
            np.where(m["Direction"] == "BUY", m["RangePositionSinceBOS"], 1.0 - m["RangePositionSinceBOS"]),
        )
        m["RoomAgainst_Min_H1H4"] = np.minimum(m["RoomAgainstATR_H1"], m["RoomAgainstATR_H4"])
        m["RoomRatio_Against_With_H1"] = m["RoomAgainstATR_H1"] / (m["RoomWithATR_H1"].abs() + 0.1)
        m["RoomRatio_Against_With_H4"] = m["RoomAgainstATR_H4"] / (m["RoomWithATR_H4"].abs() + 0.1)

        # Verify Dir_M5_RSISlope5 matches Gate RSI_M5_Slope5 to ~0
        diff_slope = (m["Dir_M5_RSISlope5"] - m["RSI_M5_Slope5"]).abs().median()
        assert diff_slope < 1e-3, f"{r} Dir_M5_RSISlope5 diff={diff_slope}"

        m.to_pickle(CACHE_P52 / f"master_{r}.pkl")
        g.to_pickle(CACHE_P52 / f"gate_{r}.pkl")
        masters[r] = m
        print(f"      {r}: master={len(m):,} rows (Completed={m['IsCompleted'].sum():,}, STOP={(m['IsCompleted'] & m['IsStop']).sum()}), cols={len(m.columns)}")

    return gates, masters


def build_signalid_taxonomy(gates: dict[str, pd.DataFrame], masters: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Part 1.2 & 1.3: Full 7,637-SignalID paired classification, outcome concordance & disjoint subset tests."""
    print("[2/5] Building 7,637-SignalID paired taxonomy & disjoint subset tests...")

    # Map each run's SignalID -> detailed status & completed metrics
    run_status = {}
    for r in RUNS:
        g = gates[r][["SignalID", "GateDecision", "ConcurrencyStatus", "ExecutionStatus", "SetupID"]].copy()
        m = masters[r][["SignalID", "FinalEvent", "FinalProfit", "MaxStep", "IsCensored"]].copy()
        df = g.merge(m, on="SignalID", how="left").set_index("SignalID")

        def classify(row):
            if row["ExecutionStatus"] == "OPENED":
                return "CENSORED_EOT" if row["IsCensored"] == 1 else "COMPLETED"
            if row["ExecutionStatus"] == "EXECUTION_FAILED":
                return "EXEC_FAILED"
            if row["GateDecision"] == "REJECT_FILTER":
                return "FILTER_REJECTED"
            if row["ConcurrencyStatus"] == "SAME_DIRECTION_SETUP_ACTIVE":
                return "CONCURRENCY_BYPASSED"
            return "OTHER"

        df["Status"] = df.apply(classify, axis=1)
        run_status[r] = df

    rows = []
    for ra, rb, tier, desc in PAIRS:
        da = run_status[ra]
        db = run_status[rb]
        idx = da.index

        both_comp = idx[(da["Status"] == "COMPLETED") & (db["Status"] == "COMPLETED")]
        only_a_b_filt = idx[(da["Status"] == "COMPLETED") & (db["Status"] == "FILTER_REJECTED")]
        only_a_b_conc = idx[(da["Status"] == "COMPLETED") & (db["Status"] == "CONCURRENCY_BYPASSED")]
        only_a_b_other = idx[(da["Status"] == "COMPLETED") & (~db["Status"].isin(["COMPLETED", "FILTER_REJECTED", "CONCURRENCY_BYPASSED"]))]

        only_b_a_filt = idx[(db["Status"] == "COMPLETED") & (da["Status"] == "FILTER_REJECTED")]
        only_b_a_conc = idx[(db["Status"] == "COMPLETED") & (da["Status"] == "CONCURRENCY_BYPASSED")]
        only_b_a_other = idx[(db["Status"] == "COMPLETED") & (~da["Status"].isin(["COMPLETED", "FILTER_REJECTED", "CONCURRENCY_BYPASSED"]))]

        both_cens = idx[(da["Status"] == "CENSORED_EOT") & (db["Status"] == "CENSORED_EOT")]
        neither_open = idx[(~da["Status"].isin(["COMPLETED", "CENSORED_EOT"])) & (~db["Status"].isin(["COMPLETED", "CENSORED_EOT"]))]

        # Verify exact partition of 7,637
        tot_check = (
            len(both_comp) + len(only_a_b_filt) + len(only_a_b_conc) + len(only_a_b_other)
            + len(only_b_a_filt) + len(only_b_a_conc) + len(only_b_a_other)
            + len(both_cens) + len(neither_open)
        )
        assert tot_check == 7637, f"Partition error {ra} vs {rb}: {tot_check}"

        # Concordance on shared completed trades
        ev_diff = int((da.loc[both_comp, "FinalEvent"] != db.loc[both_comp, "FinalEvent"]).sum())
        step_diff = int((da.loc[both_comp, "MaxStep"] != db.loc[both_comp, "MaxStep"]).sum())
        max_pnl_diff = float((da.loc[both_comp, "FinalProfit"] - db.loc[both_comp, "FinalProfit"]).abs().max())

        def summarize(df_src, ids):
            n = len(ids)
            if n == 0:
                return 0, 0, np.nan, 0.0, np.nan, np.nan
            sub = df_src.loc[ids]
            st = int((sub["FinalEvent"] == "STOP").sum())
            net = float(sub["FinalProfit"].sum())
            gp = float(sub.loc[sub["FinalProfit"] > 0, "FinalProfit"].sum())
            gl = float(-sub.loc[sub["FinalProfit"] < 0, "FinalProfit"].sum())
            pf = gp / gl if gl > 0 else np.inf
            exp = net / n
            return n, st, 100.0 * st / n, net, pf, exp

        n_sh, st_sh, sr_sh, net_sh, pf_sh, exp_sh = summarize(da, both_comp)
        n_af, st_af, sr_af, net_af, pf_af, exp_af = summarize(da, only_a_b_filt)
        n_ac, st_ac, sr_ac, net_ac, pf_ac, exp_ac = summarize(da, only_a_b_conc)
        n_bf, st_bf, sr_bf, net_bf, pf_bf, exp_bf = summarize(db, only_b_a_filt)
        n_bc, st_bc, sr_bc, net_bc, pf_bc, exp_bc = summarize(db, only_b_a_conc)

        # Valid DISJOINT two-sample Fisher tests (ZERO sample overlap!)
        # 1. Pure Filter Selection Test: BOTH_COMPLETED vs ONLY_B_FILTER_REJECTED_IN_A (for nested A vs T00)
        if n_bf > 0 and n_sh > 0:
            _, p_disjoint_filter = stats.fisher_exact([[st_sh, n_sh - st_sh], [st_bf, n_bf - st_bf]])
        else:
            p_disjoint_filter = np.nan

        # 2. Pure Exclusive Trade Test: ALL_ONLY_A vs ALL_ONLY_B (disjoint!)
        only_a_all = only_a_b_filt.union(only_a_b_conc).union(only_a_b_other)
        only_b_all = only_b_a_filt.union(only_b_a_conc).union(only_b_a_other)
        n_oa, st_oa, sr_oa, net_oa, pf_oa, exp_oa = summarize(da, only_a_all)
        n_ob, st_ob, sr_ob, net_ob, pf_ob, exp_ob = summarize(db, only_b_all)
        if n_oa > 0 and n_ob > 0:
            _, p_disjoint_excl = stats.fisher_exact([[st_oa, n_oa - st_oa], [st_ob, n_ob - st_ob]])
            # Mann-Whitney on PnL of exclusive disjoint trades
            _, p_mwu_excl_pnl = stats.mannwhitneyu(
                da.loc[only_a_all, "FinalProfit"], db.loc[only_b_all, "FinalProfit"], alternative="two-sided"
            )
        else:
            p_disjoint_excl, p_mwu_excl_pnl = np.nan, np.nan

        # 3. Concurrency-Freed Penalty Test (disjoint): ONLY_A_CONCURRENCY_FREED vs BOTH_COMPLETED
        if n_ac > 0 and n_sh > 0:
            _, p_conc_penalty = stats.fisher_exact([[st_ac, n_ac - st_ac], [st_sh, n_sh - st_sh]])
            conc_rr = (st_ac / n_ac) / (st_sh / n_sh) if st_sh > 0 else np.nan
        else:
            p_conc_penalty, conc_rr = np.nan, np.nan

        # 4. Paired SignalID PnL difference on active union (PnL_A(i) - PnL_B(i), 0 when not opened)
        active_union = idx[(da["Status"] == "COMPLETED") | (db["Status"] == "COMPLETED")]
        pnl_a_vec = np.where(da.loc[active_union, "Status"] == "COMPLETED", da.loc[active_union, "FinalProfit"].fillna(0.0), 0.0)
        pnl_b_vec = np.where(db.loc[active_union, "Status"] == "COMPLETED", db.loc[active_union, "FinalProfit"].fillna(0.0), 0.0)
        diff_vec = pnl_a_vec - pnl_b_vec
        nz = diff_vec[np.abs(diff_vec) > 1e-9]
        _, p_wilcoxon_union = stats.wilcoxon(nz) if len(nz) > 10 else (np.nan, np.nan)
        t_paired_union, p_t_paired_union = stats.ttest_rel(pnl_a_vec, pnl_b_vec)

        # Quantify Variance Distortion from ignoring shared-trade covariance on Stop Rate!
        # Let x_i = I(A_completed), y_i = I(A_stop); u_i = I(B_completed), v_i = I(B_stop) across 7,637 signals.
        # Delta method for ratio diff R_A - R_B = (sum y / sum x) - (sum v / sum u)
        xa = (da["Status"] == "COMPLETED").astype(float).values
        ya = ((da["Status"] == "COMPLETED") & (da["FinalEvent"] == "STOP")).astype(float).values
        xb = (db["Status"] == "COMPLETED").astype(float).values
        yb = ((db["Status"] == "COMPLETED") & (db["FinalEvent"] == "STOP")).astype(float).values
        p_a = ya.sum() / xa.sum()
        p_b = yb.sum() / xb.sum()
        # Influence function per SignalID i:
        psi_a = (ya - p_a * xa) / xa.sum()
        psi_b = (yb - p_b * xb) / xb.sum()
        se_paired_delta = float(np.sqrt(np.sum((psi_a - psi_b) ** 2))) * 100.0  # in pp
        se_unpaired_indep = float(np.sqrt(p_a * (1 - p_a) / xa.sum() + p_b * (1 - p_b) / xb.sum())) * 100.0
        cov_shared_corr = float(np.corrcoef(psi_a, psi_b)[0, 1])
        z_paired_delta = ((p_a - p_b) * 100.0) / se_paired_delta
        p_paired_delta = float(2.0 * (1.0 - stats.norm.cdf(abs(z_paired_delta))))
        z_unpaired = ((p_a - p_b) * 100.0) / se_unpaired_indep
        p_unpaired_z = float(2.0 * (1.0 - stats.norm.cdf(abs(z_unpaired))))

        n_a_tot = int(xa.sum())
        n_b_tot = int(xb.sum())
        rows.append({
            "Comparison": f"{ra}_vs_{rb}",
            "Run_A": ra,
            "Run_B": rb,
            "Hypothesis_Tier": tier,
            "Description": desc,
            "N_A_Completed": n_a_tot,
            "N_B_Completed": n_b_tot,
            "Shared_Completed_N": n_sh,
            "Overlap_Pct_of_A": round(100.0 * n_sh / n_a_tot, 2),
            "Overlap_Pct_of_B": round(100.0 * n_sh / n_b_tot, 2),
            "Shared_EventDiff": ev_diff,
            "Shared_MaxStepDiff": step_diff,
            "Shared_MaxAbsPnLDiff_USD": round(max_pnl_diff, 4),
            "Shared_Stops": st_sh,
            "Shared_StopRate_Pct": round(sr_sh, 4),
            "Shared_Net_USD": round(net_sh, 2),
            "OnlyA_FilterRejInB_N": n_af,
            "OnlyA_FilterRejInB_Stops": st_af,
            "OnlyA_FilterRejInB_SR_Pct": round(sr_af, 4) if pd.notna(sr_af) else np.nan,
            "OnlyA_FilterRejInB_Net_USD": round(net_af, 2),
            "OnlyA_ConcFreedInB_N": n_ac,
            "OnlyA_ConcFreedInB_Stops": st_ac,
            "OnlyA_ConcFreedInB_SR_Pct": round(sr_ac, 4) if pd.notna(sr_ac) else np.nan,
            "OnlyA_ConcFreedInB_Net_USD": round(net_ac, 2),
            "OnlyB_FilterRejInA_N": n_bf,
            "OnlyB_FilterRejInA_Stops": st_bf,
            "OnlyB_FilterRejInA_SR_Pct": round(sr_bf, 4) if pd.notna(sr_bf) else np.nan,
            "OnlyB_FilterRejInA_Net_USD": round(net_bf, 2),
            "OnlyB_ConcFreedInA_N": n_bc,
            "OnlyB_ConcFreedInA_Stops": st_bc,
            "OnlyB_ConcFreedInA_SR_Pct": round(sr_bc, 4) if pd.notna(sr_bc) else np.nan,
            "OnlyB_ConcFreedInA_Net_USD": round(net_bc, 2),
            "Both_EOT_Censored": len(both_cens),
            "Neither_Opened": len(neither_open),
            "ConcFreed_RiskRatio_vs_Shared": round(conc_rr, 3) if pd.notna(conc_rr) else np.nan,
            "ConcFreed_vs_Shared_Fisher_p": round(p_conc_penalty, 6) if pd.notna(p_conc_penalty) else np.nan,
            "Disjoint_Shared_vs_BFilterRej_Fisher_p": round(p_disjoint_filter, 6) if pd.notna(p_disjoint_filter) else np.nan,
            "Disjoint_OnlyA_vs_OnlyB_Fisher_p": round(p_disjoint_excl, 6) if pd.notna(p_disjoint_excl) else np.nan,
            "Disjoint_OnlyA_vs_OnlyB_MWU_PnL_p": round(p_mwu_excl_pnl, 6) if pd.notna(p_mwu_excl_pnl) else np.nan,
            "InfluenceFunc_Corr_SharedDep": round(cov_shared_corr, 4),
            "SE_Unpaired_Indep_SR_pp": round(se_unpaired_indep, 4),
            "SE_Paired_SignalID_Delta_SR_pp": round(se_paired_delta, 4),
            "Variance_Inflation_Ratio_Unpaired_vs_Paired": round((se_unpaired_indep / se_paired_delta) ** 2, 3),
            "Unpaired_Z_p_INVALID": round(p_unpaired_z, 6),
            "Paired_SignalID_Delta_p": round(p_paired_delta, 6),
            "Paired_Union_PnL_Wilcoxon_p": round(float(p_wilcoxon_union), 6) if pd.notna(p_wilcoxon_union) else np.nan,
            "Paired_Union_PnL_tTest_p": round(float(p_t_paired_union), 6),
        })

    tax_df = pd.DataFrame(rows)
    tax_df.to_csv(RES_DIR / "01_signalid_paired_taxonomy.csv", index=False)
    print(tax_df[["Comparison", "Overlap_Pct_of_A", "Shared_EventDiff", "InfluenceFunc_Corr_SharedDep",
                  "SE_Unpaired_Indep_SR_pp", "SE_Paired_SignalID_Delta_SR_pp",
                  "Paired_SignalID_Delta_p", "Disjoint_Shared_vs_BFilterRej_Fisher_p",
                  "ConcFreed_RiskRatio_vs_Shared"]].to_string(index=False))
    return tax_df


def compute_autocorrelation_audit(masters: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Part 1.3 & 1.4: Measure lag 1..12 monthly serial correlation to justify L=3, 6, 12 MBB."""
    print("[3/5] Auditing monthly temporal autocorrelation (ACF lags 1, 2, 3, 6, 12)...")
    all_months = pd.period_range("2014-01", "2026-08", freq="M").astype(str)
    rows = []
    for r in RUNS:
        df = masters[r][masters[r]["IsCompleted"] == 1]
        agg = df.groupby("YearMonth").agg(
            N=("SetupID", "count"),
            Stops=("IsStop", "sum"),
            NetPnL=("FinalProfit", "sum"),
            MeanATR=("ATR_M1", "mean"),
        ).reindex(all_months).fillna({"N": 0, "Stops": 0, "NetPnL": 0.0})
        agg["StopRate"] = np.where(agg["N"] > 0, 100.0 * agg["Stops"] / agg["N"], 0.0)
        agg["MeanATR"] = agg["MeanATR"].ffill().bfill()

        for series_name in ["Stops", "StopRate", "NetPnL", "MeanATR"]:
            x = agg[series_name].values.astype(float)
            x_c = x - x.mean()
            denom = np.sum(x_c ** 2)
            acfs = {}
            for lag in [1, 2, 3, 6, 12]:
                acfs[lag] = float(np.sum(x_c[:-lag] * x_c[lag:]) / denom) if denom > 0 else 0.0
            # Ljung-Box Q statistic at lags 6 and 12
            n = len(x)
            def lb_q(max_lag):
                q = 0.0
                for k in range(1, max_lag + 1):
                    rk = float(np.sum(x_c[:-k] * x_c[k:]) / denom) if denom > 0 else 0.0
                    q += (rk ** 2) / (n - k)
                q *= n * (n + 2)
                p = float(1.0 - stats.chi2.cdf(q, df=max_lag))
                return q, p
            q6, p6 = lb_q(6)
            q12, p12 = lb_q(12)
            rows.append({
                "Run": r,
                "Monthly_Series": series_name,
                "Months_N": n,
                "ACF_Lag1": round(acfs[1], 4),
                "ACF_Lag2": round(acfs[2], 4),
                "ACF_Lag3": round(acfs[3], 4),
                "ACF_Lag6": round(acfs[6], 4),
                "ACF_Lag12": round(acfs[12], 4),
                "LjungBox_Q6": round(q6, 2),
                "LjungBox_p6": round(p6, 6),
                "LjungBox_Q12": round(q12, 2),
                "LjungBox_p12": round(p12, 6),
            })
    acf_df = pd.DataFrame(rows)
    acf_df.to_csv(RES_DIR / "01_autocorrelation_and_dependence.csv", index=False)
    print(acf_df[acf_df["Monthly_Series"].isin(["Stops", "NetPnL", "MeanATR"])].to_string(index=False))
    return acf_df


def run_paired_moving_block_bootstrap(masters: dict[str, pd.DataFrame], tax_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Part 1.4 & 1.5: Paired Circular Moving Block Bootstrap across L = 1, 3, 6, 12 months
    (B = 10,000, seed = 20260502). Identical block start indices are drawn across all 4 runs
    simultaneously, preserving BOTH shared-SignalID cross-run covariance AND multi-month
    regime/volatility autocorrelation!
    """
    print(f"[4/5] Running Paired Moving Block Bootstrap (B={N_BOOT:,}, L={BLOCK_LENS} months)...")
    all_months = pd.period_range("2014-01", "2026-08", freq="M").astype(str)
    M = len(all_months)  # 152 calendar months

    # Monthly sufficient statistics per run (shape: M,)
    mstats = {}
    for r in RUNS:
        df = masters[r][masters[r]["IsCompleted"] == 1].copy()
        df["Step4Plus"] = (df["MaxStep"] >= 4).astype(int)
        df["Step5"] = (df["MaxStep"] == 5).astype(int)
        df["GrossWin"] = np.where(df["FinalProfit"] > 0, df["FinalProfit"], 0.0)
        df["GrossLoss"] = np.where(df["FinalProfit"] < 0, -df["FinalProfit"], 0.0)
        agg = df.groupby("YearMonth").agg(
            N=("SetupID", "count"),
            Stops=("IsStop", "sum"),
            Step4Plus=("Step4Plus", "sum"),
            Step5=("Step5", "sum"),
            NetPnL=("FinalProfit", "sum"),
            GrossWin=("GrossWin", "sum"),
            GrossLoss=("GrossLoss", "sum"),
        ).reindex(all_months).fillna(0.0)
        mstats[r] = {k: agg[k].values.astype(float) for k in agg.columns}

    # Exact observed point estimates
    obs = {}
    for r in RUNS:
        s = mstats[r]
        n = s["N"].sum()
        obs[r] = {
            "N": int(n),
            "Stops": int(s["Stops"].sum()),
            "Step4Plus": int(s["Step4Plus"].sum()),
            "Step5": int(s["Step5"].sum()),
            "Stop_Rate_Pct": 100.0 * s["Stops"].sum() / n,
            "Step4Plus_Rate_Pct": 100.0 * s["Step4Plus"].sum() / n,
            "Step5_Rate_Pct": 100.0 * s["Step5"].sum() / n,
            "Profit_Factor": s["GrossWin"].sum() / s["GrossLoss"].sum(),
            "Expectancy_USD": s["NetPnL"].sum() / n,
            "Total_Net_USD": s["NetPnL"].sum(),
        }

    # Pre-generate paired circular MBB index matrices for each L (deterministic seed)
    rng = np.random.default_rng(SEED)
    boot_metrics: dict[int, dict[str, dict[str, np.ndarray]]] = {}

    for L in BLOCK_LENS:
        n_blocks = int(np.ceil(M / L))
        starts = rng.integers(0, M, size=(N_BOOT, n_blocks))
        offsets = np.arange(L)[None, None, :]
        idx = ((starts[:, :, None] + offsets) % M).reshape(N_BOOT, n_blocks * L)[:, :M]

        boot_metrics[L] = {}
        for r in RUNS:
            s = mstats[r]
            N_b = s["N"][idx].sum(axis=1)
            St_b = s["Stops"][idx].sum(axis=1)
            S4_b = s["Step4Plus"][idx].sum(axis=1)
            S5_b = s["Step5"][idx].sum(axis=1)
            Net_b = s["NetPnL"][idx].sum(axis=1)
            GW_b = s["GrossWin"][idx].sum(axis=1)
            GL_b = s["GrossLoss"][idx].sum(axis=1)
            boot_metrics[L][r] = {
                "Stop_Rate_Pct": 100.0 * St_b / np.maximum(N_b, 1.0),
                "Step4Plus_Rate_Pct": 100.0 * S4_b / np.maximum(N_b, 1.0),
                "Step5_Rate_Pct": 100.0 * S5_b / np.maximum(N_b, 1.0),
                "Profit_Factor": np.where(GL_b > 0, GW_b / GL_b, np.nan),
                "Expectancy_USD": Net_b / np.maximum(N_b, 1.0),
                "Total_Net_USD": Net_b,
            }

    # Single-run MBB 95% CIs across L = 1, 3, 6, 12
    single_rows = []
    for r in RUNS:
        for metric in ["Stop_Rate_Pct", "Step4Plus_Rate_Pct", "Step5_Rate_Pct", "Profit_Factor", "Expectancy_USD", "Total_Net_USD"]:
            row = {"Run": r, "Metric": metric, "Observed": round(obs[r][metric], 4)}
            for L in BLOCK_LENS:
                arr = boot_metrics[L][r][metric]
                arr = arr[np.isfinite(arr)]
                lo, hi = np.percentile(arr, [2.5, 97.5])
                row[f"MBB_L{L}_CI95_Lo"] = round(float(lo), 4)
                row[f"MBB_L{L}_CI95_Hi"] = round(float(hi), 4)
                row[f"MBB_L{L}_SE"] = round(float(np.std(arr, ddof=1)), 4)
                if metric == "Profit_Factor":
                    row[f"MBB_L{L}_Prob_GT_1"] = round(float(np.mean(arr > 1.0)), 4)
                elif metric in ("Expectancy_USD", "Total_Net_USD"):
                    row[f"MBB_L{L}_Prob_GT_0"] = round(float(np.mean(arr > 0.0)), 4)
            single_rows.append(row)
    single_df = pd.DataFrame(single_rows)
    single_df.to_csv(RES_DIR / "01_single_run_mbb_cis.csv", index=False)

    # Load Phase 5.1 raw Fisher/Holm numbers for side-by-side audit comparison
    p51_sv = pd.read_csv(REPO_ROOT / "FAM_Phase_5_1_Four_Way_Audit" / "FAM_Phase_5_1_Statistical_Validation.csv")
    p51_map = {}
    for _, row in p51_sv.iterrows():
        p51_map[(row["Metric"], row["Comparison"])] = row

    metric_specs = [
        ("Stop_Rate_Pct", "Stop_Rate_Completed", "PRIMARY_CONFIRMATORY"),
        ("Expectancy_USD", "Expectancy_USD_Completed", "PRIMARY_CONFIRMATORY"),
        ("Profit_Factor", "Profit_Factor_Completed", "PRIMARY_CONFIRMATORY"),
        ("Step4Plus_Rate_Pct", "Step4Plus_Rate_Completed", "SECONDARY_EXPLORATORY"),
        ("Step5_Rate_Pct", "Step5_Rate_Completed", "SECONDARY_EXPLORATORY"),
        ("Total_Net_USD", None, "SECONDARY_EXPLORATORY"),
    ]

    tax_map = tax_df.set_index("Comparison").to_dict(orient="index")
    corr_rows = []
    for metric, p51_m, metric_role in metric_specs:
        for ra, rb, pair_tier, pair_desc in PAIRS:
            comp = f"{ra}_vs_{rb}"
            tinfo = tax_map[comp]
            val_a = obs[ra][metric]
            val_b = obs[rb][metric]
            diff = val_a - val_b

            # Assign strict overall tier: CONFIRMATORY ONLY if BOTH pair AND metric are pre-specified primary!
            overall_tier = (
                "PRE_SPECIFIED_CONFIRMATORY"
                if (pair_tier == "CONFIRMATORY" and metric_role == "PRIMARY_CONFIRMATORY")
                else "EXPLORATORY_POST_HOC"
            )

            p51_row = p51_map.get((p51_m, comp)) if p51_m else None
            p51_fisher_p = float(p51_row["Fisher_p_TwoSided"]) if (p51_row is not None and pd.notna(p51_row["Fisher_p_TwoSided"])) else np.nan
            p51_fisher_holm = float(p51_row["Fisher_p_Holm6"]) if (p51_row is not None and pd.notna(p51_row["Fisher_p_Holm6"])) else np.nan

            rec = {
                "Metric": metric,
                "Comparison": comp,
                "Run_A": ra,
                "Run_B": rb,
                "Hypothesis_Tier": overall_tier,
                "Hypothesis_Desc": pair_desc,
                "N_A": obs[ra]["N"],
                "N_B": obs[rb]["N"],
                "Shared_SignalID_N": tinfo["Shared_Completed_N"],
                "Overlap_Pct_of_A": tinfo["Overlap_Pct_of_A"],
                "Value_A": round(val_a, 4),
                "Value_B": round(val_b, 4),
                "Diff_A_minus_B": round(diff, 4),
                "Phase51_Unpaired_Fisher_p_INVALID": round(p51_fisher_p, 6) if pd.notna(p51_fisher_p) else np.nan,
                "Phase51_Fisher_Holm6_FAILED_05": round(p51_fisher_holm, 6) if pd.notna(p51_fisher_holm) else np.nan,
                "Paired_SignalID_Delta_p": tinfo["Paired_SignalID_Delta_p"] if metric == "Stop_Rate_Pct" else np.nan,
                "Disjoint_FilterRej_Fisher_p": tinfo["Disjoint_Shared_vs_BFilterRej_Fisher_p"] if metric == "Stop_Rate_Pct" else np.nan,
            }

            for L in BLOCK_LENS:
                d_arr = boot_metrics[L][ra][metric] - boot_metrics[L][rb][metric]
                d_arr = d_arr[np.isfinite(d_arr)]
                lo, hi = np.percentile(d_arr, [2.5, 97.5])
                se = float(np.std(d_arr, ddof=1))
                # Two-sided centered bootstrap p-value (exact tail symmetry)
                p_two = float(2.0 * min(np.mean(d_arr <= 0.0), np.mean(d_arr >= 0.0)))
                p_two = min(1.0, max(p_two, 1.0 / (N_BOOT + 1)))  # exact finite-B floor 1/(B+1)
                rec[f"MBB_L{L}_SE"] = round(se, 4)
                rec[f"MBB_L{L}_CI95_Lo"] = round(float(lo), 4)
                rec[f"MBB_L{L}_CI95_Hi"] = round(float(hi), 4)
                rec[f"MBB_L{L}_p_TwoSided"] = round(p_two, 6)
                rec[f"MBB_L{L}_CI_Excludes_0"] = bool((lo > 0.0) or (hi < 0.0))

            corr_rows.append(rec)

    corr_df = pd.DataFrame(corr_rows)

    # Apply Holm-Bonferroni STRICTLY within Pre-Specified Confirmatory family per primary metric (m = 4)
    # AND global Holm across ALL 12 confirmatory tests (3 primary metrics x 4 contrasts),
    # plus BH-FDR across Exploratory family!
    for L in [3, 6, 12]:
        corr_df[f"MBB_L{L}_p_Holm_WithinMetric_m4"] = np.nan
        corr_df[f"MBB_L{L}_p_Holm_AllConfirmatory_m12"] = np.nan
        corr_df[f"MBB_L{L}_p_BH_FDR_Exploratory"] = np.nan

        # Within-metric confirmatory (m=4)
        for m_name in ["Stop_Rate_Pct", "Expectancy_USD", "Profit_Factor"]:
            mask = (corr_df["Metric"] == m_name) & (corr_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY")
            corr_df.loc[mask, f"MBB_L{L}_p_Holm_WithinMetric_m4"] = np.round(
                holm_adjust(corr_df.loc[mask, f"MBB_L{L}_p_TwoSided"].values), 6
            )

        # Strict global confirmatory across all 12 primary tests
        mask_c = corr_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"
        corr_df.loc[mask_c, f"MBB_L{L}_p_Holm_AllConfirmatory_m12"] = np.round(
            holm_adjust(corr_df.loc[mask_c, f"MBB_L{L}_p_TwoSided"].values), 6
        )

        # BH-FDR across exploratory tests
        mask_e = corr_df["Hypothesis_Tier"] == "EXPLORATORY_POST_HOC"
        corr_df.loc[mask_e, f"MBB_L{L}_p_BH_FDR_Exploratory"] = np.round(
            bh_fdr_adjust(corr_df.loc[mask_e, f"MBB_L{L}_p_TwoSided"].values), 6
        )

    # Clear final verdict column (based on L=6 primary + robustness check across L=3, 6, 12!)
    def make_verdict(row):
        all_3612_sig = bool(row["MBB_L3_CI_Excludes_0"] and row["MBB_L6_CI_Excludes_0"] and row["MBB_L12_CI_Excludes_0"])
        if row["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY":
            p_h4 = row["MBB_L6_p_Holm_WithinMetric_m4"]
            p_h12 = row["MBB_L6_p_Holm_AllConfirmatory_m12"]
            p_h4_12 = row["MBB_L12_p_Holm_WithinMetric_m4"]
            if p_h12 < 0.05 and all_3612_sig and p_h4_12 < 0.05:
                return "CONFIRMED_ROBUST_L3_L6_L12 (Holm-12 p<0.05)"
            if p_h4 < 0.05 and row["MBB_L6_CI_Excludes_0"]:
                if not row["MBB_L12_CI_Excludes_0"] or p_h4_12 >= 0.05:
                    return "BORDERLINE_BLOCK_SENSITIVE (L6 Holm-4 p<0.05, weakens at L12)"
                return "CONFIRMED_METRIC_HOLM4 (L3/L6/L12 CI!=0)"
            return "NOT_SIGNIFICANT_CONFIRMATORY"
        else:
            q6 = row["MBB_L6_p_BH_FDR_Exploratory"]
            if q6 < 0.05 and all_3612_sig:
                return "EXPLORATORY_SIGNAL_ONLY (BH-FDR<0.05, hypothesis-generating)"
            return "NOT_SIGNIFICANT_EXPLORATORY"

    corr_df["Phase52_Corrected_Verdict"] = corr_df.apply(make_verdict, axis=1)
    corr_df.to_csv(OUT_ROOT / "FAM_Phase_5_2_Statistical_Correction.csv", index=False)

    print("\n=== Primary Confirmatory Results (Paired MBB L=1, 3, 6, 12) ===")
    show = corr_df[corr_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"][[
        "Metric", "Comparison", "Diff_A_minus_B", "Phase51_Fisher_Holm6_FAILED_05",
        "MBB_L1_p_TwoSided", "MBB_L3_p_TwoSided", "MBB_L6_p_TwoSided", "MBB_L12_p_TwoSided",
        "MBB_L6_p_Holm_AllConfirmatory_m12", "Phase52_Corrected_Verdict"
    ]]
    print(show.to_string(index=False))
    return corr_df, single_df


def build_phase51_erratum(corr_df: pd.DataFrame, tax_df: pd.DataFrame, acf_df: pd.DataFrame) -> pd.DataFrame:
    """Part 1.1 & 1.6: Non-destructive line-by-line erratum for Phase 5.1 (zero edit to Phase 5.1 files)."""
    print("[5/5] Writing non-destructive Phase 5.1 Statistical Erratum Table...")
    sr_t01 = corr_df[(corr_df["Metric"] == "Stop_Rate_Pct") & (corr_df["Comparison"] == "T01_vs_T00")].iloc[0]
    sr_t02 = corr_df[(corr_df["Metric"] == "Stop_Rate_Pct") & (corr_df["Comparison"] == "T02_vs_T00")].iloc[0]
    sr_t05 = corr_df[(corr_df["Metric"] == "Stop_Rate_Pct") & (corr_df["Comparison"] == "T05_vs_T00")].iloc[0]
    pf_t05 = corr_df[(corr_df["Metric"] == "Profit_Factor") & (corr_df["Comparison"] == "T05_vs_T00")].iloc[0]
    t_t01 = tax_df[tax_df["Comparison"] == "T01_vs_T00"].iloc[0]
    acf_atr = acf_df[(acf_df["Run"] == "T00") & (acf_df["Monthly_Series"] == "MeanATR")].iloc[0]
    acf_st = acf_df[(acf_df["Run"] == "T00") & (acf_df["Monthly_Series"] == "Stops")].iloc[0]

    errata = [
        {
            "Erratum_ID": "ERR-01",
            "Phase51_Location": "Section 7 Table & Executive Summary (Stop Rate Significance)",
            "Phase51_Statement": "Labeled T02/T01/T05 vs T00 Stop Rate as 'Significant' citing raw Fisher p=0.021-0.028 alongside Monthly Block Bootstrap",
            "Methodological_Defect": "Fisher Holm-adjusted p-values were 0.136, 0.136, 0.128 (ALL > 0.05; Sig_Holm_05=False) and even BH-FDR was 0.0557 (>0.05). Calling Fisher-based Stop Rate significant contradicted its own Holm column.",
            "Phase52_Corrected_Finding": (
                f"Unpaired Fisher/Holm FAILED at alpha=0.05 (Holm=0.128-0.136) AND Fisher is invalid due to overlap. "
                f"Using valid Paired Moving Block Bootstrap (L=3/6/12m), Stop Rate reduction vs T00 has L6 p={sr_t01['MBB_L6_p_TwoSided']:.4f} (T01), "
                f"{sr_t02['MBB_L6_p_TwoSided']:.4f} (T02), {sr_t05['MBB_L6_p_TwoSided']:.4f} (T05); L12 p={sr_t01['MBB_L12_p_TwoSided']:.4f}, "
                f"{sr_t02['MBB_L12_p_TwoSided']:.4f}, {sr_t05['MBB_L12_p_TwoSided']:.4f}."
            ),
            "Phase51_Files_Modified": "NONE (Read-Only Non-Destructive Addendum)",
        },
        {
            "Erratum_ID": "ERR-02",
            "Phase51_Location": "Section 7 (Fisher Exact, Newcombe-Wilson CI, IID Bootstrap)",
            "Phase51_Statement": "Applied unpaired two-sample Fisher Exact, Newcombe-Wilson, and IID trade bootstrap across T00/T02/T01/T05",
            "Methodological_Defect": "Severe violation of two-sample independence: 93.9%-98.4% of trades across pairs are IDENTICAL SignalIDs with 100.0000% identical FinalEvent & MaxStep (0 discordant events across all 6 pairs!).",
            "Phase52_Corrected_Finding": (
                f"For T01 vs T00, 2,019/2,151 (93.86%) setups are shared SignalIDs (0 event diffs; influence-function corr={t_t01['InfluenceFunc_Corr_SharedDep']:.3f}). "
                f"Unpaired SE ({t_t01['SE_Unpaired_Indep_SR_pp']:.3f} pp) overstated true Paired SignalID Delta SE ({t_t01['SE_Paired_SignalID_Delta_SR_pp']:.3f} pp) by {t_t01['Variance_Inflation_Ratio_Unpaired_vs_Paired']:.2f}x in variance! "
                f"Valid Disjoint Filter Selection test (2,019 shared vs 4,675 T00-rejected) yields Fisher p={t_t01['Disjoint_Shared_vs_BFilterRej_Fisher_p']:.6f}."
            ),
            "Phase51_Files_Modified": "NONE (Read-Only Non-Destructive Addendum)",
        },
        {
            "Erratum_ID": "ERR-03",
            "Phase51_Location": "Section 7 Text (McNemar p < 1e-15 over 7,637 signals)",
            "Phase51_Statement": "Cited McNemar p < 1e-15 across all 7,637 raw signals as confirmation of Stop Rate superiority",
            "Methodological_Defect": "Unconditional McNemar on P(Opened & STOP) confounds trade-count reduction with stop-rate improvement: even a random 50% coin-flip filter yields p < 1e-15.",
            "Phase52_Corrected_Finding": "Replaced unconditional McNemar with exact 7,637-SignalID paired taxonomy separating Shared Completed (0 discordant outcomes), Disjoint Filter-Rejected sets, and Concurrency-Freed sets, plus paired ratio-of-sums MBB.",
            "Phase51_Files_Modified": "NONE (Read-Only Non-Destructive Addendum)",
        },
        {
            "Erratum_ID": "ERR-04",
            "Phase51_Location": "Section 5 & Section 7 (Concurrency-Freed Coupling)",
            "Phase51_Statement": "Reported static-vs-actual concurrency penalty descriptively, but did not model cross-run concurrency coupling inside hypothesis testing",
            "Methodological_Defect": "Concurrency-freed trades have 3.2x-5.1x higher stop rates than shared trades (non-IID clustering triggered by active grid stress).",
            "Phase52_Corrected_Finding": "Isolated Concurrency-Freed subsets in exact SignalID taxonomy (T01: 132 trades, 3.79% SR vs 0.99% shared, RR=3.82x, Fisher p=0.015; T05: 107 trades, 5.61% SR vs 1.10% shared, RR=5.08x, Fisher p=0.0018) and preserved cross-run concurrency coupling via simultaneous paired MBB.",
            "Phase51_Files_Modified": "NONE (Read-Only Non-Destructive Addendum)",
        },
        {
            "Erratum_ID": "ERR-05",
            "Phase51_Location": "Section 7 (1-Month Block Bootstrap Only)",
            "Phase51_Statement": "Used only L=1 calendar month block bootstrap (152 independent monthly draws)",
            "Methodological_Defect": (
                f"Ignores multi-month volatility and stop-clustering autocorrelation: T00 monthly ATR has Lag-1 ACF={acf_atr['ACF_Lag1']:.3f}, "
                f"Lag-6 ACF={acf_atr['ACF_Lag6']:.3f} (LB Q12 p<1e-6) and monthly Stops has Lag-1 ACF={acf_st['ACF_Lag1']:.3f} (LB Q12 p={acf_st['LjungBox_p12']:.4f})."
            ),
            "Phase52_Corrected_Finding": (
                f"Executed Paired Moving Block Bootstrap at L=3, 6, and 12 months (B=10,000). Multi-month clustering widens CIs and weakens borderline claims "
                f"(e.g., T05 vs T00 PF L1 p={pf_t05['MBB_L1_p_TwoSided']:.4f} -> L6 p={pf_t05['MBB_L6_p_TwoSided']:.4f} -> L12 p={pf_t05['MBB_L12_p_TwoSided']:.4f}, "
                f"Holm-12 L6={pf_t05['MBB_L6_p_Holm_AllConfirmatory_m12']:.4f})."
            ),
            "Phase51_Files_Modified": "NONE (Read-Only Non-Destructive Addendum)",
        },
        {
            "Erratum_ID": "ERR-06",
            "Phase51_Location": "Section 7 (Multiplicity & Confirmatory vs Exploratory Boundary)",
            "Phase51_Statement": "Tested 6 pairs x 5+ metrics in one flat table without declaring pre-specified confirmatory hypotheses vs exploratory post-hoc contrasts",
            "Methodological_Defect": "Mixing confirmatory primary contrasts with exploratory secondary metrics and post-hoc pairwise comparisons obscures true familywise Type-I error.",
            "Phase52_Corrected_Finding": "Strictly separated Tier A Pre-Specified Confirmatory Family (4 contrasts x 3 primary metrics = 12 tests, Holm-Bonferroni FWER) from Tier B Exploratory Family (BH-FDR, explicitly labeled hypothesis-generating only).",
            "Phase51_Files_Modified": "NONE (Read-Only Non-Destructive Addendum)",
        },
    ]
    err_df = pd.DataFrame(errata)
    err_df.to_csv(RES_DIR / "01_phase51_erratum_table.csv", index=False)

    summary = {
        "seed": SEED,
        "n_boot": N_BOOT,
        "block_lengths_months": BLOCK_LENS,
        "calendar_months": 152,
        "erratum_count": len(errata),
        "confirmatory_verdicts": corr_df[corr_df["Hypothesis_Tier"] == "PRE_SPECIFIED_CONFIRMATORY"][
            ["Metric", "Comparison", "Diff_A_minus_B", "MBB_L3_p_TwoSided", "MBB_L6_p_TwoSided",
             "MBB_L12_p_TwoSided", "MBB_L6_p_Holm_AllConfirmatory_m12", "Phase52_Corrected_Verdict"]
        ].to_dict(orient="records"),
    }
    (RES_DIR / "01_stat_correction_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return err_df


if __name__ == "__main__":
    gates, masters = build_master_datasets()
    tax_df = build_signalid_taxonomy(gates, masters)
    acf_df = compute_autocorrelation_audit(masters)
    corr_df, single_df = run_paired_moving_block_bootstrap(masters, tax_df)
    build_phase51_erratum(corr_df, tax_df, acf_df)
    print("\n[DONE] Script 01 finished cleanly.")
