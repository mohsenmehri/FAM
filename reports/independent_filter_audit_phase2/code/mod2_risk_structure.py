#!/usr/bin/env python3
"""Module 2: Complete Real Risk Structure Analysis (Section 3 + Item 7 2025 Quarterly).

Generates:
  - 06_risk_structure_ladder_physics.csv (exact theoretical vs empirical 5-step ladder geometry, cum lots, cum loss, stop buffer)
  - 07_risk_structure_drawdown_concurrency.csv (closed DD, intraday/floating DD, opposite-direction overlap & simultaneous risk)
  - 08_risk_regime_gold_price_and_2025q.csv (gold price inflation 2014-2025 + Q1-Q4 2025 + P(Stop|S5) by D band)
"""
from __future__ import annotations

import pathlib
from typing import Dict

import numpy as np
import pandas as pd

from common_data import eval_filter_metrics, get_named_filter_masks


def run_ladder_physics_audit(df: pd.DataFrame, pos: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    """Verify V5.txt exact 5-step ladder algebra against raw PositionOpenDataset (11,644 fills) & RX_Labels."""
    # Exact V5.txt ReferenceBuildLadder & ReferenceStepLot constants:
    # Step multipliers = [1, 2, 3, 4, 5], base lot = 0.01 -> lots = [0.01, 0.02, 0.03, 0.04, 0.05]
    # Contract size XAUUSD = 100 oz/lot -> $1 move per 0.01 lot = $1.00
    # Step offsets from Step 1 = [0D, 1D, 3D, 6D, 11D] (increments: 1D, 2D, 3D, 5D)
    spec = [
        (1, 0, 0.01, 0.01, 0.0),
        (2, 1, 0.02, 0.03, 1.0),
        (3, 3, 0.03, 0.06, 7.0),
        (4, 6, 0.04, 0.10, 25.0),
        (5, 11, 0.05, 0.15, 75.0),
    ]
    rows = []
    n_total = len(df)
    pos_step_counts = pos.groupby("StepNo")["PositionID"].count().to_dict()
    pos_gap_med = pos.groupby("StepNo").apply(
        lambda g: float((pd.to_numeric(g["StepGapFromStep1Points"], errors="coerce") * 0.01 / pd.to_numeric(g["BaseATRDistance"], errors="coerce")).median()),
        include_groups=False,
    ).to_dict()

    prev_reach = n_total
    for step, off_d, lot, cum_lot, loss_mult_d in spec:
        reach = df[df["MaxStep_int"] >= step]
        term = df[df["MaxStep_int"] == step]
        n_reach = len(reach)
        n_term = len(term)
        st_term = int(term["IsStop"].sum())
        st_reach = int(reach["IsStop"].sum())
        bso_term = int(term["IsBrokerStopOut"].sum())
        med_d = float(term["D"].median()) if n_term else np.nan
        med_px = float(term["Price"].median()) if n_term else np.nan
        rows.append({
            "Section": "LadderStepPhysics",
            "StepNo": step,
            "Offset_in_D_Theory": off_d,
            "Offset_in_D_EmpiricalMed": round(pos_gap_med.get(step, np.nan), 3),
            "StepLot": lot,
            "CumLot": cum_lot,
            "CumOz_XAUUSD": int(round(cum_lot * 100)),
            "USD_Per_1DollarMove_AfterFill": round(cum_lot * 100.0, 2),
            "LossAtFill_Theory_xD": loss_mult_d,
            "PositionOpenRows_File2": int(pos_step_counts.get(step, 0)),
            "SetupsReachingStep": n_reach,
            "ProbReachStepPct": round(100.0 * n_reach / n_total, 2),
            "CondProbFromPrevStepPct": round(100.0 * n_reach / max(1, prev_reach), 2),
            "SetupsTerminatingAtMaxStep": n_term,
            "StopsAtThisMaxStep": st_term,
            "BrokerStopOutAtMaxStep": bso_term,
            "StopRateGivenMaxStepPct": round(100.0 * st_term / max(1, n_term), 2),
            "StopRateGivenReachedStepPct": round(100.0 * st_reach / max(1, n_reach), 2),
            "Median_D_AtMaxStep_USD": round(med_d, 3),
            "Median_StepOffset_PctGoldPrice": round(100.0 * (off_d * med_d) / med_px, 4) if pd.notna(med_px) and med_px > 0 else np.nan,
            "Median_LossAtFill_USD_Theory": round(loss_mult_d * med_d, 2) if pd.notna(med_d) else np.nan,
            "Median_MaxDDMoney_Empirical": round(float(term["MaxDDMoney_num"].median()), 2) if n_term else np.nan,
            "NetPnL_AtMaxStep_USD": round(float(term["NetPnL_True"].sum()), 2),
            "AvgPnL_AtMaxStep_USD": round(float(term["NetPnL_True"].mean()), 2) if n_term else np.nan,
        })
        prev_reach = n_reach

    # Add analytical $300 Dollar-Stop Buffer schedule across D values
    for d_val in [0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 2.50, 3.00, 3.50, 4.00, 5.39]:
        loss_s4 = 25.0 * d_val
        loss_s5 = 75.0 * d_val
        buf_after_s5_usd = 300.0 - loss_s5
        # After Step 5 fill, cum volume is 15 oz -> $15 per $1 adverse move
        adverse_room_after_s5_price = buf_after_s5_usd / 15.0 if buf_after_s5_usd > 0 else 0.0
        adverse_room_after_s5_in_D = adverse_room_after_s5_price / d_val if d_val > 0 else 0.0
        # If loss_s5 >= 300, stop triggers between Step 4 (6D, 10 oz, loss=25D) and Step 5 (11D)
        if loss_s5 >= 300.0:
            stop_trigger_offset_D = 6.0 + max(0.0, (300.0 - loss_s4) / (10.0 * d_val))
        else:
            stop_trigger_offset_D = 11.0 + adverse_room_after_s5_in_D
        rows.append({
            "Section": "Stop300BudgetSchedule",
            "StepNo": np.nan,
            "Offset_in_D_Theory": round(stop_trigger_offset_D, 2),
            "Offset_in_D_EmpiricalMed": round(adverse_room_after_s5_in_D, 2),
            "StepLot": np.nan,
            "CumLot": 0.15,
            "CumOz_XAUUSD": 15,
            "USD_Per_1DollarMove_AfterFill": 15.0,
            "LossAtFill_Theory_xD": 75.0,
            "PositionOpenRows_File2": np.nan,
            "SetupsReachingStep": np.nan,
            "ProbReachStepPct": round(100.0 * loss_s5 / 300.0, 1),  # % of $300 budget consumed AT Step 5 fill
            "CondProbFromPrevStepPct": round(adverse_room_after_s5_price, 2),  # $ gold move room after S5
            "SetupsTerminatingAtMaxStep": np.nan,
            "StopsAtThisMaxStep": np.nan,
            "BrokerStopOutAtMaxStep": np.nan,
            "StopRateGivenMaxStepPct": np.nan,
            "StopRateGivenReachedStepPct": np.nan,
            "Median_D_AtMaxStep_USD": d_val,
            "Median_StepOffset_PctGoldPrice": round(loss_s4, 2),  # Loss at S4 ($)
            "Median_LossAtFill_USD_Theory": round(loss_s5, 2),   # Loss at S5 ($)
            "Median_MaxDDMoney_Empirical": round(max(0.0, buf_after_s5_usd), 2),  # Remaining $ buffer after S5
            "NetPnL_AtMaxStep_USD": np.nan,
            "AvgPnL_AtMaxStep_USD": np.nan,
        })

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "06_risk_structure_ladder_physics.csv", index=False)
    return res


def compute_equity_and_concurrency_metrics(sub: pd.DataFrame, start_cap: float = 10000.0) -> Dict[str, float]:
    """Compute closed-trade DD, intraday/floating DD (with overlapping setups), and opposite-direction overlap."""
    if len(sub) == 0:
        return {}
    s = sub.sort_values("Step1Time_dt").reset_index(drop=True)

    # 1. Closed-trade equity curve (ordered by CloseTime)
    s_close = s.sort_values("CloseTime_dt").reset_index(drop=True)
    closed_eq = start_cap + s_close["NetPnL_True"].cumsum().to_numpy()
    closed_eq_full = np.concatenate([[start_cap], closed_eq])
    closed_peak = np.maximum.accumulate(closed_eq_full)
    closed_dd_usd = closed_peak - closed_eq_full
    closed_dd_pct = np.where(closed_peak > 0, 100.0 * closed_dd_usd / closed_peak, 0.0)

    # 2. Intraday/floating equity DD lower-bound & concurrency sweep-line across [Step1Time, CloseTime]
    # Note: MaxDDMoney in RX_Labels is reported as negative (or positive magnitude); inspect sign safely
    raw_dd = np.abs(s["MaxDDMoney_num"].to_numpy())
    # Map cumulative lots by MaxStep: 1->0.01, 2->0.03, 3->0.06, 4->0.10, 5->0.15
    lot_map = {1: 0.01, 2: 0.03, 3: 0.06, 4: 0.10, 5: 0.15}
    cum_lots = s["MaxStep_int"].map(lot_map).to_numpy()

    # Sweep-line events: (+1 open, -1 close)
    events = []
    t_open = s["Step1Time_dt"].to_numpy()
    t_close = s["CloseTime_dt"].fillna(s["Step1Time_dt"]).to_numpy()
    is_buy = s["IsBuy"].to_numpy()
    pnl_arr = s["NetPnL_True"].to_numpy()

    for i in range(len(s)):
        events.append((t_open[i], 1, i))   # open before close if same instant? Use close (0) then open (1) to avoid false overlap
        events.append((t_close[i], 0, i))
    events.sort(key=lambda x: (x[0], x[1]))

    active = set()
    overlap_flags = np.zeros(len(s), dtype=bool)
    opp_overlap_flags = np.zeros(len(s), dtype=bool)
    max_conc_setups = 0
    max_conc_lots = 0.0
    max_combined_worst_dd = 0.0
    realized_bal = start_cap
    peak_eq_approx = start_cap
    max_intraday_dd_usd = 0.0
    max_intraday_dd_pct = 0.0
    min_equity_approx = start_cap

    for _, etype, idx in events:
        if etype == 0:
            if idx in active:
                active.remove(idx)
            realized_bal += pnl_arr[idx]
            if realized_bal > peak_eq_approx:
                peak_eq_approx = realized_bal
        else:
            if len(active) > 0:
                overlap_flags[idx] = True
                for a in active:
                    overlap_flags[a] = True
                    if is_buy[a] != is_buy[idx]:
                        opp_overlap_flags[idx] = True
                        opp_overlap_flags[a] = True
            active.add(idx)
            if len(active) > max_conc_setups:
                max_conc_setups = len(active)
            cur_lots = float(sum(cum_lots[a] for a in active))
            if cur_lots > max_conc_lots:
                max_conc_lots = cur_lots
            # Worst-case simultaneous floating DD bound (sum of MaxDDMoney of concurrently open setups)
            cur_dd = float(sum(raw_dd[a] for a in active))
            if cur_dd > max_combined_worst_dd:
                max_combined_worst_dd = cur_dd
            est_low_eq = realized_bal - cur_dd
            if est_low_eq < min_equity_approx:
                min_equity_approx = est_low_eq
            dd_now = peak_eq_approx - est_low_eq
            if dd_now > max_intraday_dd_usd:
                max_intraday_dd_usd = dd_now
                if peak_eq_approx > 0:
                    max_intraday_dd_pct = max(max_intraday_dd_pct, 100.0 * dd_now / peak_eq_approx)

    # Also compute single-setup sequential floating DD (without summing non-simultaneous peaks)
    seq_bal = start_cap
    seq_peak = start_cap
    seq_max_dd = 0.0
    for i in range(len(s)):
        low_eq = seq_bal - raw_dd[i]
        seq_max_dd = max(seq_max_dd, seq_peak - low_eq)
        seq_bal += pnl_arr[i]
        seq_peak = max(seq_peak, seq_bal)

    return {
        "MaxDD_Closed_USD": round(float(np.max(closed_dd_usd)), 2),
        "MaxDD_Closed_Pct": round(float(np.max(closed_dd_pct)), 2),
        "MaxDD_SingleSetupFloating_USD": round(float(seq_max_dd), 2),
        "MaxDD_ConcurrentFloatingBound_USD": round(float(max_intraday_dd_usd), 2),
        "MaxDD_ConcurrentFloatingBound_Pct": round(float(max_intraday_dd_pct), 2),
        "MinClosedEquity_Start10k": round(float(np.min(closed_eq_full)), 2),
        "MinIntradayEquityBound_Start10k": round(float(min_equity_approx), 2),
        "Survives_Start1000_Closed": int(float(np.min(closed_eq_full - 9000.0)) > 0),
        "Survives_Start3000_Closed": int(float(np.min(closed_eq_full - 7000.0)) > 0),
        "OverlapAnyPct": round(100.0 * float(overlap_flags.mean()), 2),
        "OverlapOppositeDirPct": round(100.0 * float(opp_overlap_flags.mean()), 2),
        "MaxConcurrentSetups": int(max_conc_setups),
        "MaxConcurrentCumLots": round(float(max_conc_lots), 2),
        "MaxCombinedOpenDD_USD": round(float(max_combined_worst_dd), 2),
        "Median_MaxDDMoney_Setup": round(float(np.median(raw_dd)), 2),
        "P95_MaxDDMoney_Setup": round(float(np.percentile(raw_dd, 95)), 2),
        "Max_MaxDDMoney_Setup": round(float(np.max(raw_dd)), 2),
    }


def run_drawdown_and_concurrency_audit(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    masks = get_named_filter_masks(df)
    target_rules = [
        "Baseline", "A0_D_1_3", "Phys_Dbps_ge_6_D_lt_3", "Phys_SpreadToD_le_033_D_lt_3",
        "H_D_and_H1_gt_0", "H_str_D_and_H1_ge_5", "Phys_H5_Dbps6_D3_H1ge5",
        "A_D_and_RSI10_or_H1", "B_FilterB_Proposed",
    ]
    rows = []
    for r in target_rules:
        sub = df[masks[r]]
        met = eval_filter_metrics(sub)
        dd = compute_equity_and_concurrency_metrics(sub, start_cap=10000.0)
        rows.append({"Rule": r, **met, **dd})
    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "07_risk_structure_drawdown_concurrency.csv", index=False)
    return res


def run_gold_regime_and_2025q_audit(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    """Section 3.9 + Section 2.7: Gold price inflation impact across 2014-2025, 2025 Q1-Q4, and P(Stop|S5) by D band."""
    masks = get_named_filter_masks(df)
    rows = []

    def summarize_slice(section: str, period: str, sub: pd.DataFrame):
        if len(sub) == 0:
            return
        idx = sub.index
        met_base = eval_filter_metrics(sub)
        met_a0 = eval_filter_metrics(sub[masks["A0_D_1_3"].loc[idx]])
        met_h = eval_filter_metrics(sub[masks["H_D_and_H1_gt_0"].loc[idx]])
        met_h5 = eval_filter_metrics(sub[masks["H_str_D_and_H1_ge_5"].loc[idx]])
        met_ph5 = eval_filter_metrics(sub[masks["Phys_H5_Dbps6_D3_H1ge5"].loc[idx]])
        met_b = eval_filter_metrics(sub[masks["B_FilterB_Proposed"].loc[idx]])
        rows.append({
            "Section": section,
            "Period": period,
            "MedianGoldUSD": round(float(sub["Price"].median()), 2),
            "MaxGoldUSD": round(float(sub["Price"].max()), 2),
            "Median_D_USD": round(float(sub["D"].median()), 3),
            "P90_D_USD": round(float(sub["D"].quantile(0.90)), 3),
            "Median_D_bps": round(float(sub["D_bps"].median()), 2),
            "Median_11D_PctPrice": round(100.0 * float((11.0 * sub["D"] / sub["Price"]).median()), 3),
            "Median_SpreadToD_Pct": round(100.0 * float(sub["SpreadToD"].median()), 2),
            "Median_75D_LossAtS5_USD": round(float((75.0 * sub["D"]).median()), 2),
            "Pct_D_lt_1": round(100.0 * float((sub["D"] < 1.0).mean()), 2),
            "Pct_D_1_3": round(100.0 * float(((sub["D"] >= 1.0) & (sub["D"] < 3.0)).mean()), 2),
            "Pct_D_ge_3": round(100.0 * float((sub["D"] >= 3.0).mean()), 2),
            "Pct_D_ge_4": round(100.0 * float((sub["D"] >= 4.0).mean()), 2),
            "Base_N": met_base["N"], "Base_S4Pct": met_base["S4Pct"], "Base_S5Pct": met_base["S5Pct"],
            "Base_Stop": met_base["Stop"], "Base_StopPct": met_base["StopPct"], "Base_StopGivenS5Pct": met_base["StopGivenS5Pct"],
            "Base_NetUSD": met_base["NetUSD"],
            "A0_N": met_a0["N"], "A0_S4Pct": met_a0["S4Pct"], "A0_S5Pct": met_a0["S5Pct"], "A0_Stop": met_a0["Stop"], "A0_NetUSD": met_a0["NetUSD"],
            "H_N": met_h["N"], "H_S4Pct": met_h["S4Pct"], "H_S5Pct": met_h["S5Pct"], "H_Stop": met_h["Stop"], "H_NetUSD": met_h["NetUSD"],
            "H5_N": met_h5["N"], "H5_S4Pct": met_h5["S4Pct"], "H5_S5Pct": met_h5["S5Pct"], "H5_Stop": met_h5["Stop"], "H5_NetUSD": met_h5["NetUSD"],
            "PhysH5_N": met_ph5["N"], "PhysH5_S4Pct": met_ph5["S4Pct"], "PhysH5_S5Pct": met_ph5["S5Pct"], "PhysH5_Stop": met_ph5["Stop"], "PhysH5_NetUSD": met_ph5["NetUSD"],
            "B_N": met_b["N"], "B_S4Pct": met_b["S4Pct"], "B_S5Pct": met_b["S5Pct"], "B_Stop": met_b["Stop"], "B_NetUSD": met_b["NetUSD"],
        })

    # 1. Yearly 2014-2025
    for y in range(2014, 2026):
        summarize_slice("Yearly", str(y), df[df["Year"] == y])

    # 2. Macro Periods (2014-2018, 2019-2024, 2025)
    summarize_slice("MacroPeriod", "2014-2018", df[df["Year"] <= 2018])
    summarize_slice("MacroPeriod", "2019-2024", df[(df["Year"] >= 2019) & (df["Year"] <= 2024)])
    summarize_slice("MacroPeriod", "2025", df[df["Year"] == 2025])

    # 3. 2025 Quarterly (Q1..Q4 2025)
    for q in ["2025Q1", "2025Q2", "2025Q3", "2025Q4"]:
        summarize_slice("2025_Quarterly", q, df[df["Quarter"] == q])

    # 4. P(Stop | Step 5) & risk breakdown by D band across full 12y
    for lbl, lo, hi in [
        ("D < $1.00", 0.0, 1.0),
        ("$1.00 <= D < $2.00", 1.0, 2.0),
        ("$2.00 <= D < $3.00", 2.0, 3.0),
        ("$3.00 <= D < $4.00", 3.0, 4.0),
        ("D >= $4.00", 4.0, 999.0),
    ]:
        summarize_slice("D_Band_Physics", lbl, df[(df["D"] >= lo) & (df["D"] < hi)])

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "08_risk_regime_gold_price_and_2025q.csv", index=False)
    return res
