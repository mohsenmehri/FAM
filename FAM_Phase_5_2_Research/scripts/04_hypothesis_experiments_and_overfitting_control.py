#!/usr/bin/env python3
"""
FAM Phase 5.2 — Script 04:
Part 4 (Pre-Specified Hypothesis Experiments on T01) & Part 5 (Overfitting Control)

STRICT ANTI-OVERFITTING DISCIPLINE:
  - All candidate hypotheses H1..H5 use pre-specified domain/structural thresholds (NOT tuned to history).
  - Development & Nested Walk-Forward run STRICTLY on 2014-2025 (N=2,014 real MT5 T01 setups).
  - 2026 YTD (N=137) is quarantined as a single-shot internal Forward Holdout (zero fitting on 2026),
    and 2026.08.21+ is formally specified as the true prospective untouched Forward Validation window.
  - EVERY offline result is explicitly labeled STATIC_SUBSET_SIMULATION_ON_T01 (NOT_REAL_MT5)
    with explicit Concurrency-Freed Exposure counts.
  - ALL rejected hypotheses are logged with exact failed gates. Zero live approval.

Outputs:
  - FAM_Phase_5_2_Research/FAM_Phase_5_2_Filter_Experiments.csv
  - FAM_Phase_5_2_Research/FAM_Phase_5_2_WalkForward.csv
  - FAM_Phase_5_2_Research/results/04_threshold_sensitivity.csv
  - FAM_Phase_5_2_Research/results/04_annual_performance_all_hypotheses.csv
  - FAM_Phase_5_2_Research/results/04_subperiod_matrix.csv
  - FAM_Phase_5_2_Research/results/04_rejected_hypotheses_register.csv
  - FAM_Phase_5_2_Research/results/04_overfitting_control_summary.json
"""

from __future__ import annotations

import json
import pathlib
import warnings
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

REPO_ROOT = pathlib.Path("/home/user/FAM")
CACHE_P52 = pathlib.Path("/tmp/fam_p52_cache")
OUT_ROOT = REPO_ROOT / "FAM_Phase_5_2_Research"
RES_DIR = OUT_ROOT / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

SEED = 20260502
N_BOOT = 5000


def calc_metrics(df: pd.DataFrame) -> dict:
    n = len(df)
    if n == 0:
        return {
            "N": 0, "Stops": 0, "SR_Pct": np.nan, "Step4P_Pct": np.nan, "Avg_TP": np.nan,
            "Net_USD": 0.0, "PF": np.nan, "Exp_USD": np.nan, "MaxDD_USD": 0.0,
            "BUY_Pct": np.nan, "ExTop5_Net": 0.0, "ExTop10_Net": 0.0, "ExTop20_Net": 0.0,
            "LOYO_Pos_Years": 0, "Total_Years": 0,
        }
    st = int((df["FinalEvent"] == "STOP").sum())
    s4 = int((df["MaxStep"] >= 4).sum())
    tp = df[df["FinalEvent"] == "TP"]
    avg_tp = float(tp["FinalProfit"].mean()) if len(tp) else np.nan
    pnl = df["FinalProfit"].values.astype(float)
    net = float(pnl.sum())
    gw = float(pnl[pnl > 0].sum())
    gl = float(-pnl[pnl < 0].sum())
    pf = gw / gl if gl > 0 else (np.inf if gw > 0 else np.nan)

    # Realized balance MaxDD ordered by CloseDT
    ord_df = df.sort_values(["CloseDT", "SetupID"])
    eq = np.cumsum(ord_df["FinalProfit"].values.astype(float))
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    dd = peak - eq
    maxdd = float(np.max(dd)) if len(dd) else 0.0

    # Ex-Top K wins
    wins_sorted = np.sort(pnl[pnl > 0])[::-1]
    ex5 = net - float(wins_sorted[:5].sum())
    ex10 = net - float(wins_sorted[:10].sum())
    ex20 = net - float(wins_sorted[:20].sum())

    # LOYO positive years
    yr_net = df.groupby("Year")["FinalProfit"].sum()
    loyo_pos = int(((net - yr_net) > 0).sum())

    return {
        "N": n,
        "Stops": st,
        "SR_Pct": round(100.0 * st / n, 3),
        "Step4P_Pct": round(100.0 * s4 / n, 2),
        "Avg_TP": round(avg_tp, 3) if pd.notna(avg_tp) else np.nan,
        "Net_USD": round(net, 2),
        "PF": round(pf, 3) if np.isfinite(pf) else np.nan,
        "Exp_USD": round(net / n, 3),
        "MaxDD_USD": round(maxdd, 2),
        "BUY_Pct": round(100.0 * (df["Direction"] == "BUY").mean(), 2),
        "ExTop5_Net": round(ex5, 2),
        "ExTop10_Net": round(ex10, 2),
        "ExTop20_Net": round(ex20, 2),
        "LOYO_Pos_Years": loyo_pos,
        "Total_Years": int(len(yr_net)),
    }


def paired_mbb_vs_control(df_ctrl: pd.DataFrame, mask_cand: pd.Series, L: int = 6, B: int = N_BOOT) -> dict:
    """Paired L-month Moving Block Bootstrap of (Candidate - Control) on the SAME calendar months."""
    months = pd.period_range(
        df_ctrl["YearMonth"].min(), df_ctrl["YearMonth"].max(), freq="M"
    ).astype(str)
    M = len(months)

    def monthly_vec(sub):
        g = sub.groupby("YearMonth").agg(
            N=("SetupID", "count"),
            Stops=("IsStop", "sum"),
            Net=("FinalProfit", "sum"),
            GW=("FinalProfit", lambda s: s[s > 0].sum()),
            GL=("FinalProfit", lambda s: -s[s < 0].sum()),
        ).reindex(months).fillna(0.0)
        return {k: g[k].values.astype(float) for k in g.columns}

    vc = monthly_vec(df_ctrl)
    vh = monthly_vec(df_ctrl[mask_cand])

    rng = np.random.default_rng(SEED + L)
    n_blocks = int(np.ceil(M / L))
    starts = rng.integers(0, M, size=(B, n_blocks))
    idx = ((starts[:, :, None] + np.arange(L)[None, None, :]) % M).reshape(B, n_blocks * L)[:, :M]

    nc, stc, netc = vc["N"][idx].sum(1), vc["Stops"][idx].sum(1), vc["Net"][idx].sum(1)
    nh, sth, neth = vh["N"][idx].sum(1), vh["Stops"][idx].sum(1), vh["Net"][idx].sum(1)
    gwc, glc = vc["GW"][idx].sum(1), vc["GL"][idx].sum(1)
    gwh, glh = vh["GW"][idx].sum(1), vh["GL"][idx].sum(1)

    d_sr = 100.0 * sth / np.maximum(nh, 1.0) - 100.0 * stc / np.maximum(nc, 1.0)
    d_exp = neth / np.maximum(nh, 1.0) - netc / np.maximum(nc, 1.0)
    d_pf = np.where(glh > 0, gwh / glh, np.nan) - np.where(glc > 0, gwc / glc, np.nan)
    d_pf = d_pf[np.isfinite(d_pf)]

    def stat_pack(arr):
        lo, hi = np.percentile(arr, [2.5, 97.5])
        p = float(2.0 * min(np.mean(arr <= 0.0), np.mean(arr >= 0.0)))
        return round(float(lo), 4), round(float(hi), 4), round(min(1.0, max(p, 1.0 / (B + 1))), 5)

    sr_lo, sr_hi, sr_p = stat_pack(d_sr)
    ex_lo, ex_hi, ex_p = stat_pack(d_exp)
    pf_lo, pf_hi, pf_p = stat_pack(d_pf)
    return {
        "MBB_L6_dSR_CI95_Lo": sr_lo, "MBB_L6_dSR_CI95_Hi": sr_hi, "MBB_L6_dSR_p": sr_p,
        "MBB_L6_dExp_CI95_Lo": ex_lo, "MBB_L6_dExp_CI95_Hi": ex_hi, "MBB_L6_dExp_p": ex_p,
        "MBB_L6_dPF_CI95_Lo": pf_lo, "MBB_L6_dPF_CI95_Hi": pf_hi, "MBB_L6_dPF_p": pf_p,
    }


def count_concurrency_exposure(df_t01: pd.DataFrame, mask_keep: pd.Series, bypassed_t01: pd.DataFrame) -> int:
    """Count how many T01 CONCURRENCY_BYPASSED signals fall during the lifespan [SignalDT, CloseDT] of newly blocked setups!"""
    blocked = df_t01[~mask_keep]
    if len(blocked) == 0 or len(bypassed_t01) == 0:
        return 0
    exposed_ids = set()
    for d in ["BUY", "SELL"]:
        b_dir = blocked[blocked["Direction"] == d]
        bp_dir = bypassed_t01[bypassed_t01["Direction"] == d]
        if len(b_dir) == 0 or len(bp_dir) == 0:
            continue
        bp_times = bp_dir["SignalDT"].values
        bp_sids = bp_dir["SignalID"].values
        for s_t, c_t in zip(b_dir["SignalDT"].values, b_dir["CloseDT"].values):
            hit = (bp_times >= s_t) & (bp_times <= c_t)
            if np.any(hit):
                exposed_ids.update(bp_sids[hit].tolist())
    return len(exposed_ids)


def define_hypotheses() -> list[dict]:
    """
    PRE-SPECIFIED DOMAIN/STRUCTURAL HYPOTHESES (ZERO HISTORICAL THRESHOLD OPTIMIZATION).
    Every threshold is justified strictly by structural/market-physics definitions.
    """
    return [
        # Control
        {
            "Hyp_ID": "H0_Control",
            "Family": "H0_Control",
            "Evidence_Type": "REAL_MT5_CONTROL",
            "Rule_Text": "T01 unchanged (RSI_M5_Slope5 <= -1.3185)",
            "Domain_Rationale": "Frozen Phase 5.0/5.1 best real-MT5 baseline control",
            "Mask_Fn": lambda d: pd.Series(True, index=d.index),
            "Perturb_Spec": None,
        },
        # H1: Market Structure
        {
            "Hyp_ID": "H1a_Struct_BOSMatch",
            "Family": "H1_MarketStructure",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "StructureEventDirectionMatch == 1",
            "Domain_Rationale": "Require valid directional Break-of-Structure reference (excludes no-structure undefined entries)",
            "Mask_Fn": lambda d: d["StructureEventDirectionMatch"] == 1,
            "Perturb_Spec": None,
        },
        {
            "Hyp_ID": "H1b_Struct_TrendAgainst_LE3",
            "Family": "H1_MarketStructure",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "TrendAgainstCount <= 3",
            "Domain_Rationale": "Natural midpoint of 6 TFs: avoid entering when majority (4-6 TFs) trend against entry",
            "Mask_Fn": lambda d: d["TrendAgainstCount"] <= 3,
            "Perturb_Spec": ("TrendAgainstCount", "<=", [2, 3, 4, 5]),
        },
        {
            "Hyp_ID": "H1c_Struct_TrendAgainst_LE4",
            "Family": "H1_MarketStructure",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "TrendAgainstCount <= 4",
            "Domain_Rationale": "Veto only extreme 5-6 TF trend unanimity against entry while retaining >80% volume",
            "Mask_Fn": lambda d: d["TrendAgainstCount"] <= 4,
            "Perturb_Spec": ("TrendAgainstCount", "<=", [3, 4, 5]),
        },
        {
            "Hyp_ID": "H1d_Struct_NoActiveBOS",
            "Family": "H1_MarketStructure",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "BreakOfStructureFlag == 0",
            "Domain_Rationale": "Test whether active BOS flag at entry helps or hurts reversal entries",
            "Mask_Fn": lambda d: d["BreakOfStructureFlag"] == 0,
            "Perturb_Spec": None,
        },
        {
            "Hyp_ID": "H1e_Struct_RangePos_LE067",
            "Family": "H1_MarketStructure",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "StructureEventDirectionMatch == 1 AND Dir_RangePositionSinceBOS <= 0.67",
            "Domain_Rationale": "Natural upper-tertile boundary: avoid entering in worst 1/3 edge of BOS range",
            "Mask_Fn": lambda d: (d["StructureEventDirectionMatch"] == 1) & (d["Dir_RangePositionSinceBOS"] <= 0.67),
            "Perturb_Spec": ("Dir_RangePositionSinceBOS", "<=", [0.50, 0.55, 0.60, 0.67, 0.75, 0.80]),
        },
        # H2: Normalized ATR (Scale-Invariant!)
        {
            "Hyp_ID": "H2a_NormATR_M1Regime_GE080",
            "Family": "H2_NormalizedATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "M1_ATRRegime >= 0.80",
            "Domain_Rationale": "Scale-invariant physics: veto compressed volatility (<80% of local baseline) where grid TP shrinks against fixed -$300 stop",
            "Mask_Fn": lambda d: d["M1_ATRRegime"] >= 0.80,
            "Perturb_Spec": ("M1_ATRRegime", ">=", [0.60, 0.70, 0.80, 0.90, 1.00]),
        },
        {
            "Hyp_ID": "H2b_NormATR_M1Band_080_200",
            "Family": "H2_NormalizedATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "0.80 <= M1_ATRRegime <= 2.00",
            "Domain_Rationale": "Normal-to-active volatility band: veto both dead compression (<0.8x) and extreme 2x spike shocks",
            "Mask_Fn": lambda d: (d["M1_ATRRegime"] >= 0.80) & (d["M1_ATRRegime"] <= 2.00),
            "Perturb_Spec": ("M1_ATRRegime_BandUpper", "band", [(0.70, 1.80), (0.75, 1.90), (0.80, 2.00), (0.85, 2.20), (0.90, 2.40)]),
        },
        {
            "Hyp_ID": "H2c_NormATR_M5Regime_GE080",
            "Family": "H2_NormalizedATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "M5_ATRRegime >= 0.80",
            "Domain_Rationale": "M5 scale-invariant volatility floor (>=80% of M5 baseline)",
            "Mask_Fn": lambda d: d["M5_ATRRegime"] >= 0.80,
            "Perturb_Spec": ("M5_ATRRegime", ">=", [0.60, 0.70, 0.80, 0.90, 1.00]),
        },
        {
            "Hyp_ID": "H2d_NormATR_SpreadToD_LE020",
            "Family": "H2_NormalizedATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "SpreadToLadderD <= 0.20",
            "Domain_Rationale": "Execution-friction physics: require spread <= 20% of grid spacing D",
            "Mask_Fn": lambda d: d["SpreadToLadderD"] <= 0.20,
            "Perturb_Spec": ("SpreadToLadderD", "<=", [0.14, 0.17, 0.20, 0.24, 0.28]),
        },
        {
            "Hyp_ID": "H2e_NormATR_RatioM1H1_LE020",
            "Family": "H2_NormalizedATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "ATR_Ratio_M1_H1 <= 0.20",
            "Domain_Rationale": "Avoid M1 micro-volatility surge exceeding 20% of H1 ATR",
            "Mask_Fn": lambda d: d["ATR_Ratio_M1_H1"].fillna(0.15) <= 0.20,
            "Perturb_Spec": ("ATR_Ratio_M1_H1", "<=", [0.14, 0.17, 0.20, 0.23, 0.26]),
        },
        # H3: Opposing Movement Space (RoomAgainstATR)
        {
            "Hyp_ID": "H3a_Room_H1_GE2",
            "Family": "H3_RoomAgainstATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "RoomAgainstATR_H1 >= 2.0 (missing early-2014 kept)",
            "Domain_Rationale": "Require >= 2 H1 ATRs of unobstructed opposing swing room before entry",
            "Mask_Fn": lambda d: d["RoomAgainstATR_H1"].isna() | (d["RoomAgainstATR_H1"] >= 2.0),
            "Perturb_Spec": ("RoomAgainstATR_H1", ">=", [1.4, 1.7, 2.0, 2.4, 2.8, 3.0]),
        },
        {
            "Hyp_ID": "H3b_Room_H4_GE2",
            "Family": "H3_RoomAgainstATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "RoomAgainstATR_H4 >= 2.0 (missing early-2014 kept)",
            "Domain_Rationale": "Require >= 2 H4 ATRs of unobstructed macro opposing swing room",
            "Mask_Fn": lambda d: d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 2.0),
            "Perturb_Spec": ("RoomAgainstATR_H4", ">=", [1.4, 1.7, 2.0, 2.4, 2.8, 3.0]),
        },
        {
            "Hyp_ID": "H3c_Room_Dual_H1H4_GE2",
            "Family": "H3_RoomAgainstATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "RoomAgainstATR_H1 >= 2.0 AND RoomAgainstATR_H4 >= 2.0",
            "Domain_Rationale": "Dual H1+H4 opposing-room clearance (veto cramped reversals on either HTF)",
            "Mask_Fn": lambda d: (d["RoomAgainstATR_H1"].isna() | (d["RoomAgainstATR_H1"] >= 2.0)) & (d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 2.0)),
            "Perturb_Spec": ("RoomAgainst_Min_H1H4", ">=", [1.2, 1.5, 1.8, 2.0, 2.4, 2.8]),
        },
        {
            "Hyp_ID": "H3d_Room_H4_GE3",
            "Family": "H3_RoomAgainstATR",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "RoomAgainstATR_H4 >= 3.0",
            "Domain_Rationale": "Stricter 3-ATR H4 room clearance (trade-retention stress test)",
            "Mask_Fn": lambda d: d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 3.0),
            "Perturb_Spec": None,
        },
        # H4: Conditional Gann (NOT Mandatory Gann!) + Mandatory Negative Control
        {
            "Hyp_ID": "H4a_CondGann_Borderline16_M15",
            "Family": "H4_ConditionalGann",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "(RSI_M5_Slope5 <= -1.60) OR (Gann_M15_Aligned == 1)",
            "Domain_Rationale": "Gann as conditional confirmation ONLY in borderline T01 RSI zone (-1.60..-1.3185]; deep RSI enters freely",
            "Mask_Fn": lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1),
            "Perturb_Spec": ("CondGann_M15_Border", "cond_gann_m15", [-1.45, -1.55, -1.60, -1.75, -1.90, -2.00]),
        },
        {
            "Hyp_ID": "H4b_CondGann_Borderline20_M15",
            "Family": "H4_ConditionalGann",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "(RSI_M5_Slope5 <= -2.00) OR (Gann_M15_Aligned == 1)",
            "Domain_Rationale": "Broader conditional confirmation zone (-2.00..-1.3185] requiring M15 Gann confirmation",
            "Mask_Fn": lambda d: (d["RSI_M5_Slope5"] <= -2.00) | (d["Gann_M15_Aligned"] == 1),
            "Perturb_Spec": None,
        },
        {
            "Hyp_ID": "H4c_CondGann_M5Confirm_Border16",
            "Family": "H4_ConditionalGann",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "(RSI_M5_Slope5 <= -1.60) OR (Gann_M5_Aligned == 1)",
            "Domain_Rationale": "Timeframe-matched M5 Gann conditional confirmation in borderline RSI zone (-1.60..-1.3185]",
            "Mask_Fn": lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M5_Aligned"] == 1),
            "Perturb_Spec": ("CondGann_M5_Border", "cond_gann_m5", [-1.45, -1.55, -1.60, -1.75, -1.90, -2.00]),
        },
        {
            "Hyp_ID": "H4d_CondGann_HTFVeto_H1H4",
            "Family": "H4_ConditionalGann",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "NOT (Gann_H1_Aligned == 0 AND Gann_H4_Aligned == 0)",
            "Domain_Rationale": "Conditional HTF Gann veto when both H1 & H4 oppose entry (tests whether HTF Gann helps)",
            "Mask_Fn": lambda d: ~((d["Gann_H1_Aligned"] == 0) & (d["Gann_H4_Aligned"] == 0)),
            "Perturb_Spec": None,
        },
        {
            "Hyp_ID": "H4_Ref_Mandatory_GannM15",
            "Family": "H4_ConditionalGann_NegCtrl",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "Gann_M15_Aligned == 1 (MANDATORY NEGATIVE CONTROL)",
            "Domain_Rationale": "Mandatory Gann AND gate — negative control demonstrating volume collapse & 81.7% BUY skew",
            "Mask_Fn": lambda d: d["Gann_M15_Aligned"] == 1,
            "Perturb_Spec": None,
        },
        # H5: Combined DI & EMA200
        {
            "Hyp_ID": "H5a_DI_NotAll6Against",
            "Family": "H5_DI_EMA200",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "DI_AgainstCount <= 5",
            "Domain_Rationale": "Veto ONLY unanimous 6/6 multi-TF DI directional opposition against entry",
            "Mask_Fn": lambda d: d["DI_AgainstCount"] <= 5,
            "Perturb_Spec": ("DI_AgainstCount", "<=", [3, 4, 5]),
        },
        {
            "Hyp_ID": "H5b_DI_LE5_AND_H1EMA_GE_m3",
            "Family": "H5_DI_EMA200",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "(DI_AgainstCount <= 5) AND (Dir_H1_EMA200DistATR >= -3.0)",
            "Domain_Rationale": "Avoid unanimous 6/6 DI opposition AND stretched >3 H1-ATR counter-EMA200 dislocation",
            "Mask_Fn": lambda d: (d["DI_AgainstCount"] <= 5) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= -3.0)),
            "Perturb_Spec": ("H1_EMA_with_DI5", "di5_h1ema", [-2.0, -2.5, -3.0, -3.5, -4.0]),
        },
        {
            "Hyp_ID": "H5c_DI_LE4_AND_M15EMA_GE_m4",
            "Family": "H5_DI_EMA200",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "(DI_AgainstCount <= 4) AND (Dir_M15_EMA200DistATR >= -4.0)",
            "Domain_Rationale": "Stricter combined DI (<=4/6 against) + M15 EMA200 stretch bound (-4 ATR)",
            "Mask_Fn": lambda d: (d["DI_AgainstCount"] <= 4) & (d["Dir_M15_EMA200DistATR"].isna() | (d["Dir_M15_EMA200DistATR"] >= -4.0)),
            "Perturb_Spec": None,
        },
        {
            "Hyp_ID": "H5d_DoubleHostile_Veto",
            "Family": "H5_DI_EMA200",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "NOT (DI_AgainstCount >= 5 AND CounterEMA200 == 1)",
            "Domain_Rationale": "Veto double-hostile entries (5-6/6 TFs DI against AND counter-EMA200)",
            "Mask_Fn": lambda d: ~((d["DI_AgainstCount"] >= 5) & (d["CounterEMA200"] == 1)),
            "Perturb_Spec": None,
        },
        {
            "Hyp_ID": "H5e_M5DIGap_GE10_AND_H1EMA_GE_m3",
            "Family": "H5_DI_EMA200",
            "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
            "Rule_Text": "(M5_DIGap >= 10.0) AND (Dir_H1_EMA200DistATR >= -3.0)",
            "Domain_Rationale": "Require clear M5 DI separation (>=10) without deep counter-H1-EMA200 dislocation",
            "Mask_Fn": lambda d: (d["M5_DIGap"] >= 10.0) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= -3.0)),
            "Perturb_Spec": None,
        },
    ]


def run_nested_walk_forward(t01_dev: pd.DataFrame) -> pd.DataFrame:
    """
    True Nested Walk-Forward across Outer Test Years 2019..2025 (strictly within 2014-2025; ZERO 2026 leakage!):
      For each Outer Test Year Y in [2019..2025]:
        - Inner Train = 2014 .. (Y - 3)
        - Inner Val   = (Y - 2) .. (Y - 1)
        - For each Family H1..H5, evaluate pre-specified family candidates ONLY on Inner Train + Inner Val.
        - Selection rule (pre-specified, zero peeking at Y):
            Candidate must satisfy:
              (a) Inner Train Retention >= 55% AND Inner Train Exp > H0_Train_Exp
              (b) Inner Val Retention >= 55% AND Inner Val Exp > H0_Val_Exp
            Pick candidate with highest Inner Val Exp; if NONE beats H0 on Inner Val, FALL BACK to H0_Control!
        - Evaluate that single frozen choice ONCE on unseen Outer Test Year Y!
    """
    print("[2/5] Running True Nested Walk-Forward (Outer OOS 2019-2025, strictly zero 2026 leakage)...")
    family_grids = {
        "H1_MarketStructure": [
            ("TrendAgainst<=3", lambda d: d["TrendAgainstCount"] <= 3),
            ("TrendAgainst<=4", lambda d: d["TrendAgainstCount"] <= 4),
            ("BOSMatch==1",     lambda d: d["StructureEventDirectionMatch"] == 1),
            ("RangePos<=0.67",  lambda d: (d["StructureEventDirectionMatch"] == 1) & (d["Dir_RangePositionSinceBOS"] <= 0.67)),
            ("RangePos<=0.75",  lambda d: (d["StructureEventDirectionMatch"] == 1) & (d["Dir_RangePositionSinceBOS"] <= 0.75)),
        ],
        "H2_NormalizedATR": [
            ("M1_ATRReg>=0.70",     lambda d: d["M1_ATRRegime"] >= 0.70),
            ("M1_ATRReg>=0.80",     lambda d: d["M1_ATRRegime"] >= 0.80),
            ("M1_ATRReg>=0.90",     lambda d: d["M1_ATRRegime"] >= 0.90),
            ("M1_Band[0.8,2.0]",    lambda d: (d["M1_ATRRegime"] >= 0.80) & (d["M1_ATRRegime"] <= 2.00)),
            ("M5_ATRReg>=0.80",     lambda d: d["M5_ATRRegime"] >= 0.80),
        ],
        "H3_RoomAgainstATR": [
            ("RoomH1>=1.5",         lambda d: d["RoomAgainstATR_H1"].isna() | (d["RoomAgainstATR_H1"] >= 1.5)),
            ("RoomH1>=2.0",         lambda d: d["RoomAgainstATR_H1"].isna() | (d["RoomAgainstATR_H1"] >= 2.0)),
            ("RoomH4>=1.5",         lambda d: d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 1.5)),
            ("RoomH4>=2.0",         lambda d: d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 2.0)),
            ("DualH1H4>=1.5",       lambda d: (d["RoomAgainstATR_H1"].isna() | (d["RoomAgainstATR_H1"] >= 1.5)) & (d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 1.5))),
            ("DualH1H4>=2.0",       lambda d: (d["RoomAgainstATR_H1"].isna() | (d["RoomAgainstATR_H1"] >= 2.0)) & (d["RoomAgainstATR_H4"].isna() | (d["RoomAgainstATR_H4"] >= 2.0))),
        ],
        "H4_ConditionalGann": [
            ("CondM15_RSI-1.50",    lambda d: (d["RSI_M5_Slope5"] <= -1.50) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM15_RSI-1.60",    lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM15_RSI-1.80",    lambda d: (d["RSI_M5_Slope5"] <= -1.80) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM15_RSI-2.00",    lambda d: (d["RSI_M5_Slope5"] <= -2.00) | (d["Gann_M15_Aligned"] == 1)),
            ("CondM5_RSI-1.60",     lambda d: (d["RSI_M5_Slope5"] <= -1.60) | (d["Gann_M5_Aligned"] == 1)),
        ],
        "H5_DI_EMA200": [
            ("DI<=5",               lambda d: d["DI_AgainstCount"] <= 5),
            ("DI<=4",               lambda d: d["DI_AgainstCount"] <= 4),
            ("DI<=5 & H1EMA>=-3",   lambda d: (d["DI_AgainstCount"] <= 5) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= -3.0))),
            ("DI<=5 & H1EMA>=-4",   lambda d: (d["DI_AgainstCount"] <= 5) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= -4.0))),
            ("Not(DI>=5&CntEMA)",   lambda d: ~((d["DI_AgainstCount"] >= 5) & (d["CounterEMA200"] == 1))),
        ],
    }

    outer_years = [2019, 2020, 2021, 2022, 2023, 2024, 2025]
    wf_rows = []
    # Also record H0_Control outer test rows for exact pairing
    for y in outer_years:
        tr = t01_dev[t01_dev["Year"] <= y - 3]
        va = t01_dev[(t01_dev["Year"] >= y - 2) & (t01_dev["Year"] <= y - 1)]
        te = t01_dev[t01_dev["Year"] == y]
        m_tr0, m_va0, m_te0 = calc_metrics(tr), calc_metrics(va), calc_metrics(te)

        wf_rows.append({
            "WF_Type": "NESTED_OUTER_OOS",
            "Family": "H0_Control",
            "Evidence_Type": "REAL_MT5_CONTROL",
            "Outer_Test_Year": y,
            "Inner_Train_Span": f"2014-{y-3}",
            "Inner_Val_Span": f"{y-2}-{y-1}",
            "Selected_Rule_On_InnerVal": "H0_T01_Unchanged",
            "Fallback_To_Control": False,
            "Inner_Train_Exp": m_tr0["Exp_USD"],
            "Inner_Val_Exp": m_va0["Exp_USD"],
            "OOS_Test_N": m_te0["N"],
            "OOS_Retention_Pct": 100.0,
            "OOS_Test_Stops": m_te0["Stops"],
            "OOS_Test_SR_Pct": m_te0["SR_Pct"],
            "OOS_Test_Net_USD": m_te0["Net_USD"],
            "OOS_Test_PF": m_te0["PF"],
            "OOS_Test_Exp_USD": m_te0["Exp_USD"],
            "OOS_Delta_Net_vs_H0": 0.0,
            "OOS_Delta_Exp_vs_H0": 0.0,
            "OOS_Delta_SR_vs_H0_pp": 0.0,
        })

        for fam, grid in family_grids.items():
            best_name = "FALLBACK_H0_Control"
            best_fn = lambda d: pd.Series(True, index=d.index)
            best_val_exp = m_va0["Exp_USD"]
            best_tr_exp = m_tr0["Exp_USD"]
            fell_back = True

            for cname, cfn in grid:
                mtr = calc_metrics(tr[cfn(tr)])
                mva = calc_metrics(va[cfn(va)])
                ret_tr = 100.0 * mtr["N"] / max(m_tr0["N"], 1)
                ret_va = 100.0 * mva["N"] / max(m_va0["N"], 1)
                if ret_tr >= 55.0 and ret_va >= 55.0 and mtr["Exp_USD"] > m_tr0["Exp_USD"] and mva["Exp_USD"] > best_val_exp:
                    best_val_exp = mva["Exp_USD"]
                    best_tr_exp = mtr["Exp_USD"]
                    best_name = cname
                    best_fn = cfn
                    fell_back = False

            mte = calc_metrics(te[best_fn(te)])
            wf_rows.append({
                "WF_Type": "NESTED_OUTER_OOS",
                "Family": fam,
                "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
                "Outer_Test_Year": y,
                "Inner_Train_Span": f"2014-{y-3}",
                "Inner_Val_Span": f"{y-2}-{y-1}",
                "Selected_Rule_On_InnerVal": best_name,
                "Fallback_To_Control": fell_back,
                "Inner_Train_Exp": best_tr_exp,
                "Inner_Val_Exp": best_val_exp,
                "OOS_Test_N": mte["N"],
                "OOS_Retention_Pct": round(100.0 * mte["N"] / max(m_te0["N"], 1), 2),
                "OOS_Test_Stops": mte["Stops"],
                "OOS_Test_SR_Pct": mte["SR_Pct"],
                "OOS_Test_Net_USD": mte["Net_USD"],
                "OOS_Test_PF": mte["PF"],
                "OOS_Test_Exp_USD": mte["Exp_USD"],
                "OOS_Delta_Net_vs_H0": round(mte["Net_USD"] - m_te0["Net_USD"], 2),
                "OOS_Delta_Exp_vs_H0": round(mte["Exp_USD"] - m_te0["Exp_USD"], 3),
                "OOS_Delta_SR_vs_H0_pp": round(mte["SR_Pct"] - m_te0["SR_Pct"], 3),
            })

    wf_df = pd.DataFrame(wf_rows)

    # Add pooled OOS summary rows (2019-2025 pooled!) to WF CSV
    pooled_rows = []
    h0_sub = wf_df[wf_df["Family"] == "H0_Control"]
    h0_n = int(h0_sub["OOS_Test_N"].sum())
    h0_st = int(h0_sub["OOS_Test_Stops"].sum())
    h0_net = float(h0_sub["OOS_Test_Net_USD"].sum())
    h0_exp = h0_net / h0_n
    h0_sr = 100.0 * h0_st / h0_n

    for fam in ["H0_Control"] + list(family_grids.keys()):
        sub = wf_df[wf_df["Family"] == fam]
        pn = int(sub["OOS_Test_N"].sum())
        pst = int(sub["OOS_Test_Stops"].sum())
        pnet = float(sub["OOS_Test_Net_USD"].sum())
        pexp = pnet / max(pn, 1)
        psr = 100.0 * pst / max(pn, 1)
        yr_beats = int((sub["OOS_Delta_Exp_vs_H0"] > 0).sum())
        fallbacks = int(sub["Fallback_To_Control"].sum())
        pooled_rows.append({
            "WF_Type": "NESTED_POOLED_2019_2025",
            "Family": fam,
            "Evidence_Type": "REAL_MT5_CONTROL" if fam == "H0_Control" else "STATIC_SUBSET_SIMULATION_ON_T01",
            "Outer_Test_Year": "2019-2025",
            "Inner_Train_Span": "Expanding",
            "Inner_Val_Span": "Rolling_2Y",
            "Selected_Rule_On_InnerVal": f"BeatsH0={yr_beats}/7 | Fallbacks={fallbacks}/7",
            "Fallback_To_Control": fallbacks > 0,
            "Inner_Train_Exp": np.nan,
            "Inner_Val_Exp": np.nan,
            "OOS_Test_N": pn,
            "OOS_Retention_Pct": round(100.0 * pn / h0_n, 2),
            "OOS_Test_Stops": pst,
            "OOS_Test_SR_Pct": round(psr, 3),
            "OOS_Test_Net_USD": round(pnet, 2),
            "OOS_Test_PF": np.nan,
            "OOS_Test_Exp_USD": round(pexp, 3),
            "OOS_Delta_Net_vs_H0": round(pnet - h0_net, 2),
            "OOS_Delta_Exp_vs_H0": round(pexp - h0_exp, 3),
            "OOS_Delta_SR_vs_H0_pp": round(psr - h0_sr, 3),
        })
    wf_full = pd.concat([wf_df, pd.DataFrame(pooled_rows)], ignore_index=True)
    wf_full.to_csv(OUT_ROOT / "FAM_Phase_5_2_WalkForward.csv", index=False)
    print(pd.DataFrame(pooled_rows)[[
        "Family", "Selected_Rule_On_InnerVal", "OOS_Test_N", "OOS_Retention_Pct",
        "OOS_Test_Stops", "OOS_Test_SR_Pct", "OOS_Test_Net_USD", "OOS_Test_Exp_USD", "OOS_Delta_Exp_vs_H0"
    ]].to_string(index=False))
    return wf_full


def run_threshold_sensitivity(t01_dev: pd.DataFrame, t01_26: pd.DataFrame, hyps: list[dict]) -> pd.DataFrame:
    """Part 5: Threshold perturbation stress test around each pre-specified threshold."""
    print("[3/5] Running Threshold Sensitivity Stress Tests (±10%..±30% perturbations)...")
    rows = []
    for h in hyps:
        spec = h["Perturb_Spec"]
        if spec is None:
            continue
        pname, mode, vals = spec
        for val in vals:
            def make_mask(d):
                if mode == "<=":
                    return d[pname].isna() | (d[pname] <= val) if pname in ("Dir_RangePositionSinceBOS", "ATR_Ratio_M1_H1") else (d[pname] <= val)
                if mode == ">=":
                    return d[pname].isna() | (d[pname] >= val)
                if mode == "band":
                    lo, hi = val
                    return (d["M1_ATRRegime"] >= lo) & (d["M1_ATRRegime"] <= hi)
                if mode == "cond_gann_m15":
                    return (d["RSI_M5_Slope5"] <= val) | (d["Gann_M15_Aligned"] == 1)
                if mode == "cond_gann_m5":
                    return (d["RSI_M5_Slope5"] <= val) | (d["Gann_M5_Aligned"] == 1)
                if mode == "di5_h1ema":
                    return (d["DI_AgainstCount"] <= 5) & (d["Dir_H1_EMA200DistATR"].isna() | (d["Dir_H1_EMA200DistATR"] >= val))
                raise ValueError(mode)

            m_dev = calc_metrics(t01_dev[make_mask(t01_dev)])
            m_26 = calc_metrics(t01_26[make_mask(t01_26)])
            rows.append({
                "Hyp_ID": h["Hyp_ID"],
                "Family": h["Family"],
                "Evidence_Type": "STATIC_SUBSET_SIMULATION_ON_T01",
                "Parameter": pname,
                "Threshold_Value": str(val),
                "Dev14_25_N": m_dev["N"],
                "Dev14_25_Retention_Pct": round(100.0 * m_dev["N"] / len(t01_dev), 2),
                "Dev14_25_Stops": m_dev["Stops"],
                "Dev14_25_SR_Pct": m_dev["SR_Pct"],
                "Dev14_25_Net_USD": m_dev["Net_USD"],
                "Dev14_25_PF": m_dev["PF"],
                "Dev14_25_Exp_USD": m_dev["Exp_USD"],
                "Dev14_25_ExTop10_Net": m_dev["ExTop10_Net"],
                "Y2026_Holdout_N": m_26["N"],
                "Y2026_Holdout_Net_USD": m_26["Net_USD"],
                "Y2026_Holdout_PF": m_26["PF"],
            })
    sens_df = pd.DataFrame(rows)
    sens_df.to_csv(RES_DIR / "04_threshold_sensitivity.csv", index=False)
    return sens_df


def main():
    t01 = pd.read_pickle(CACHE_P52 / "master_T01.pkl")
    g01 = pd.read_pickle(CACHE_P52 / "gate_T01.pkl")
    t01_c = t01[t01["IsCompleted"] == 1].copy()
    t01_dev = t01_c[t01_c["Year"] <= 2025].copy()
    t01_26 = t01_c[t01_c["Year"] == 2026].copy()

    # T01 concurrency-bypassed signals (for leakage exposure audit)
    bp01 = g01[g01["ConcurrencyStatus"] == "SAME_DIRECTION_SETUP_ACTIVE"][["SignalID", "SignalTime", "Direction"]].copy()
    bp01["SignalDT"] = pd.to_datetime(bp01["SignalTime"], format="%Y.%m.%d %H:%M:%S")

    hyps = define_hypotheses()
    wf_full = run_nested_walk_forward(t01_dev)
    sens_df = run_threshold_sensitivity(t01_dev, t01_26, hyps)

    # Pooled Nested WF gain lookup by family
    wf_pooled = wf_full[wf_full["WF_Type"] == "NESTED_POOLED_2019_2025"].set_index("Family").to_dict(orient="index")

    # Control baseline metrics across eras
    eras = [
        ("Era1_2014_2018", (t01_c["Year"] >= 2014) & (t01_c["Year"] <= 2018)),
        ("Era2_2019_2022", (t01_c["Year"] >= 2019) & (t01_c["Year"] <= 2022)),
        ("Era3_2023_2025", (t01_c["Year"] >= 2023) & (t01_c["Year"] <= 2025)),
        ("Holdout_2026_YTD", t01_c["Year"] == 2026),
    ]
    h0_dev = calc_metrics(t01_dev)
    h0_full = calc_metrics(t01_c)
    h0_26 = calc_metrics(t01_26)
    h0_eras = {elbl: calc_metrics(t01_c[em]) for elbl, em in eras}

    print("[1/5] Evaluating all 25 pre-specified hypotheses (Dev 2014-2025 + Eras + Quarantined 2026 + MBB)...")
    exp_rows = []
    subp_rows = []
    annual_rows = []

    for h in hyps:
        m_full_mask = h["Mask_Fn"](t01_c)
        m_dev_mask = h["Mask_Fn"](t01_dev)
        m_26_mask = h["Mask_Fn"](t01_26)

        m_dev = calc_metrics(t01_dev[m_dev_mask])
        m_full = calc_metrics(t01_c[m_full_mask])
        m_26 = calc_metrics(t01_26[m_26_mask])

        # Era breakdown
        era_metrics = {}
        for elbl, em in eras:
            sub_e = t01_c[em]
            me = calc_metrics(sub_e[h["Mask_Fn"](sub_e)])
            era_metrics[elbl] = me
            subp_rows.append({
                "Hyp_ID": h["Hyp_ID"], "Family": h["Family"], "Evidence_Type": h["Evidence_Type"],
                "Period": elbl, **me,
                "Delta_Exp_vs_H0": round(me["Exp_USD"] - h0_eras[elbl]["Exp_USD"], 3) if pd.notna(me["Exp_USD"]) else np.nan,
                "Delta_SR_vs_H0_pp": round(me["SR_Pct"] - h0_eras[elbl]["SR_Pct"], 3) if pd.notna(me["SR_Pct"]) else np.nan,
            })

        # Year-by-year breakdown (2014..2026)
        for yr in range(2014, 2027):
            sub_y = t01_c[t01_c["Year"] == yr]
            my = calc_metrics(sub_y[h["Mask_Fn"](sub_y)])
            annual_rows.append({
                "Hyp_ID": h["Hyp_ID"], "Family": h["Family"], "Evidence_Type": h["Evidence_Type"],
                "Year": yr, "Period_Role": "QUARANTINED_HOLDOUT_2026" if yr == 2026 else "DEV_2014_2025",
                "N": my["N"], "Stops": my["Stops"], "SR_Pct": my["SR_Pct"],
                "Net_USD": my["Net_USD"], "PF": my["PF"], "Exp_USD": my["Exp_USD"],
            })

        # Paired L=6 MBB vs H0_Control on 2014-2025 (strictly Dev!)
        if h["Hyp_ID"] == "H0_Control":
            mbb = {k: np.nan for k in [
                "MBB_L6_dSR_CI95_Lo", "MBB_L6_dSR_CI95_Hi", "MBB_L6_dSR_p",
                "MBB_L6_dExp_CI95_Lo", "MBB_L6_dExp_CI95_Hi", "MBB_L6_dExp_p",
                "MBB_L6_dPF_CI95_Lo", "MBB_L6_dPF_CI95_Hi", "MBB_L6_dPF_p",
            ]}
            conc_exp = 0
        else:
            mbb = paired_mbb_vs_control(t01_dev, m_dev_mask, L=6, B=N_BOOT)
            conc_exp = count_concurrency_exposure(t01_c, m_full_mask, bp01)

        # Threshold perturbation stability check (if continuous/ordinal perturbation exists)
        hs = sens_df[sens_df["Hyp_ID"] == h["Hyp_ID"]]
        if len(hs) > 0:
            perturb_pass = bool((hs["Dev14_25_Net_USD"] > h0_dev["Net_USD"]).mean() >= 0.60)
            perturb_min_dev_net = float(hs["Dev14_25_Net_USD"].min())
        else:
            perturb_pass = True  # binary structural rule has no continuous threshold
            perturb_min_dev_net = m_dev["Net_USD"]

        # Evaluate 6 Pre-Registered Overfitting Control Gates
        ret_dev = round(100.0 * m_dev["N"] / h0_dev["N"], 2)
        dev_eras_beat = sum(
            1 for e in ["Era1_2014_2018", "Era2_2019_2022", "Era3_2023_2025"]
            if era_metrics[e]["Exp_USD"] > h0_eras[e]["Exp_USD"]
        )
        worst_era_dexp = min(
            era_metrics[e]["Exp_USD"] - h0_eras[e]["Exp_USD"]
            for e in ["Era1_2014_2018", "Era2_2019_2022", "Era3_2023_2025"]
        )
        fam_wf = wf_pooled.get(h["Family"], None)
        wf_dexp = float(fam_wf["OOS_Delta_Exp_vs_H0"]) if fam_wf is not None else np.nan

        failed_gates = []
        if h["Hyp_ID"] != "H0_Control":
            if not (m_dev["Exp_USD"] > h0_dev["Exp_USD"] and m_dev["SR_Pct"] < h0_dev["SR_Pct"]):
                failed_gates.append("G1_NoDevImprovement")
            if not (ret_dev >= 60.0 and 40.0 <= m_dev["BUY_Pct"] <= 65.0):
                failed_gates.append("G2_RetentionOrDirSkew")
            if not (m_dev["ExTop10_Net"] > 0 and m_full["ExTop20_Net"] > 0):
                failed_gates.append("G3_FailsExTopWins")
            if not (dev_eras_beat >= 2 and worst_era_dexp >= -1.0):
                failed_gates.append("G4_SubPeriodInstability")
            if not ((pd.isna(wf_dexp) or wf_dexp > 0) and perturb_pass):
                failed_gates.append("G5_NestedWFOrPerturbFail")
            if not (m_26["Net_USD"] > 0 and m_26["PF"] > 1.0 and (m_26["Exp_USD"] >= h0_26["Exp_USD"] * 0.70)):
                failed_gates.append("G6_Quarantined2026Degradation")

        if h["Hyp_ID"] == "H0_Control":
            decision = "CONTROL_BASELINE_REAL_MT5"
        elif len(failed_gates) == 0:
            decision = "PASS_PRE_FILTER_CANDIDATE_NEEDS_REAL_MT5_AND_PROSPECTIVE_OOS (NOT_LIVE_APPROVED)"
        else:
            decision = "REJECTED"

        exp_rows.append({
            "Hyp_ID": h["Hyp_ID"],
            "Family": h["Family"],
            "Evidence_Type": h["Evidence_Type"],
            "Rule_Text": h["Rule_Text"],
            "Domain_Rationale": h["Domain_Rationale"],
            "Dev14_25_N": m_dev["N"],
            "Dev14_25_Retention_Pct": ret_dev,
            "Dev14_25_BUY_Pct": m_dev["BUY_Pct"],
            "Dev14_25_Stops": m_dev["Stops"],
            "Dev14_25_SR_Pct": m_dev["SR_Pct"],
            "Dev14_25_Step4P_Pct": m_dev["Step4P_Pct"],
            "Dev14_25_AvgTP": m_dev["Avg_TP"],
            "Dev14_25_Net_USD": m_dev["Net_USD"],
            "Dev14_25_PF": m_dev["PF"],
            "Dev14_25_Exp_USD": m_dev["Exp_USD"],
            "Dev14_25_MaxDD_USD": m_dev["MaxDD_USD"],
            "Dev14_25_ExTop10_Net": m_dev["ExTop10_Net"],
            "Dev14_25_ExTop20_Net": m_dev["ExTop20_Net"],
            "Dev14_25_LOYO_Pos_of_12": m_dev["LOYO_Pos_Years"],
            "Era1_14_18_Net": era_metrics["Era1_2014_2018"]["Net_USD"],
            "Era1_14_18_Exp": era_metrics["Era1_2014_2018"]["Exp_USD"],
            "Era2_19_22_Net": era_metrics["Era2_2019_2022"]["Net_USD"],
            "Era2_19_22_Exp": era_metrics["Era2_2019_2022"]["Exp_USD"],
            "Era3_23_25_Net": era_metrics["Era3_2023_2025"]["Net_USD"],
            "Era3_23_25_Exp": era_metrics["Era3_2023_2025"]["Exp_USD"],
            "Dev_Eras_Beating_H0_of_3": dev_eras_beat,
            "Holdout_2026_N": m_26["N"],
            "Holdout_2026_Stops": m_26["Stops"],
            "Holdout_2026_SR_Pct": m_26["SR_Pct"],
            "Holdout_2026_Net_USD": m_26["Net_USD"],
            "Holdout_2026_PF": m_26["PF"],
            "Holdout_2026_Exp_USD": m_26["Exp_USD"],
            "Full_14_26_N": m_full["N"],
            "Full_14_26_Stops": m_full["Stops"],
            "Full_14_26_SR_Pct": m_full["SR_Pct"],
            "Full_14_26_Net_USD": m_full["Net_USD"],
            "Full_14_26_PF": m_full["PF"],
            "Full_14_26_Exp_USD": m_full["Exp_USD"],
            "Full_14_26_ExTop10_Net": m_full["ExTop10_Net"],
            "Full_14_26_ExTop20_Net": m_full["ExTop20_Net"],
            "Full_14_26_LOYO_Pos_of_13": m_full["LOYO_Pos_Years"],
            "Family_NestedWF_OOS_dExp": round(wf_dexp, 3) if pd.notna(wf_dexp) else np.nan,
            "Perturb_Stability_Pass": perturb_pass,
            "Perturb_Min_Dev14_25_Net": round(perturb_min_dev_net, 2),
            "Concurrency_Bypassed_Signals_Exposed": conc_exp,
            **mbb,
            "Failed_Gates": ";".join(failed_gates) if failed_gates else "NONE",
            "Decision": decision,
        })

    exp_df = pd.DataFrame(exp_rows)
    exp_df.to_csv(OUT_ROOT / "FAM_Phase_5_2_Filter_Experiments.csv", index=False)
    pd.DataFrame(subp_rows).to_csv(RES_DIR / "04_subperiod_matrix.csv", index=False)
    pd.DataFrame(annual_rows).to_csv(RES_DIR / "04_annual_performance_all_hypotheses.csv", index=False)

    rej_df = exp_df[exp_df["Decision"] == "REJECTED"][[
        "Hyp_ID", "Family", "Rule_Text", "Dev14_25_N", "Dev14_25_Retention_Pct",
        "Dev14_25_BUY_Pct", "Dev14_25_SR_Pct", "Dev14_25_Net_USD", "Dev14_25_PF",
        "Dev14_25_ExTop10_Net", "Holdout_2026_Net_USD", "Failed_Gates"
    ]]
    rej_df.to_csv(RES_DIR / "04_rejected_hypotheses_register.csv", index=False)

    summary = {
        "total_hypotheses_excluding_control": int(len(exp_df) - 1),
        "passed_all_6_gates_candidates": exp_df[exp_df["Decision"].str.startswith("PASS")]["Hyp_ID"].tolist(),
        "rejected_count": int(len(rej_df)),
        "rejected_ids": rej_df["Hyp_ID"].tolist(),
        "forward_validation_protocol": {
            "internal_quarantined_holdout": "2026.01.01 - 2026.08.20 (137 T01 completed setups; untouched during Phase 5.2 fitting, transparently disclosed as previously seen in Phase 5.1 summaries)",
            "true_prospective_untouched_window": "2026.08.21 - 2027.08.31+ (minimum 12 calendar months AND >= 250 real MT5 completed setups on unseen future XAUUSD tick data)",
            "mandatory_mt5_retest_requirement": "Every passing candidate MUST be re-executed in real MT5 Strategy Tester to measure actual Concurrency-Freed Trap before any advancement; ZERO live approval granted.",
        },
    }
    (RES_DIR / "04_overfitting_control_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== ALL 25 HYPOTHESES SCORECARD (Dev 2014-2025 | Quarantined 2026 | Gates) ===")
    print(exp_df[[
        "Hyp_ID", "Dev14_25_N", "Dev14_25_Retention_Pct", "Dev14_25_BUY_Pct",
        "Dev14_25_SR_Pct", "Dev14_25_Net_USD", "Dev14_25_PF", "Dev14_25_ExTop10_Net",
        "Dev_Eras_Beating_H0_of_3", "Holdout_2026_Net_USD", "MBB_L6_dExp_p",
        "Concurrency_Bypassed_Signals_Exposed", "Failed_Gates"
    ]].to_string(index=False))

    print(f"\nPassed all 6 gates (candidate for FUTURE real-MT5 test ONLY — NOT Live): {summary['passed_all_6_gates_candidates']}")
    print(f"Rejected hypotheses logged: {summary['rejected_count']} / {summary['total_hypotheses_excluding_control']}")
    print("\n[DONE] Script 04 finished cleanly.")


if __name__ == "__main__":
    main()
