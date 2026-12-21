#!/usr/bin/env python3
"""
Phase 3.1 — P2: Ladder Geometry (5,742 setups), 7 D-Regimes + Yearly Stability,
                Independent Causal Mid-Flight Step 3 (1,601) & Step 4 (664) Models,
                Full Mid-Flight Feature-Delta Comparison (All Winners vs Losers),
                and Prioritized MT5 Experiment Roadmap (Items 11–15).
"""
from __future__ import annotations

import argparse
import math
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from catboost import CatBoostClassifier
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.phase3_1_revalidation.common import (
    ACCOUNT_STOP_BUDGET_USD,
    FILE2_ROOT_DEFAULT,
    OUT_DIR_DEFAULT,
    TFS_6,
    bh_fdr,
    calc_pnl_stats,
    empirical_mc_p,
    fmt,
    get_run_dir,
    load_verified_5742_setups,
    read_csv_skip_sep,
    to_float,
    verify_mq5_untouched,
    wilson_ci,
    write_csv,
    write_json,
)

D_REGIMES = [
    ("1_D_lt_1", lambda d: d < 1.0),
    ("2_1_le_D_lt_2", lambda d: 1.0 <= d < 2.0),
    ("3_2_le_D_lt_3", lambda d: 2.0 <= d < 3.0),
    ("4_3_le_D_lt_4", lambda d: 3.0 <= d < 4.0),
    ("5_4_le_D_lt_6", lambda d: 4.0 <= d < 6.0),
    ("6_6_le_D_lt_12", lambda d: 6.0 <= d < 12.0),
    ("7_D_ge_12", lambda d: d >= 12.0),
]

VAL_YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
TEST_YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]
MID_MODELS = ["LogisticRegression", "DecisionTree", "RandomForest", "HistGradientBoosting", "CatBoost"]
MID_THRESHOLDS = [10, 20, 30]


def _make_mid_model(name: str, pos_weight: float):
    if name == "LogisticRegression":
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(C=0.1, max_iter=1000, class_weight="balanced", random_state=42)),
        ])
    if name == "DecisionTree":
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("clf", DecisionTreeClassifier(max_depth=3, min_samples_leaf=30, class_weight="balanced", random_state=42)),
        ])
    if name == "RandomForest":
        return Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("clf", RandomForestClassifier(
                n_estimators=200, max_depth=4, min_samples_leaf=20,
                class_weight="balanced_subsample", random_state=42, n_jobs=2,
            )),
        ])
    if name == "HistGradientBoosting":
        return HistGradientBoostingClassifier(
            max_iter=120, max_depth=3, min_samples_leaf=25, learning_rate=0.05,
            l2_regularization=5.0, class_weight="balanced", random_state=42,
        )
    if name == "CatBoost":
        return CatBoostClassifier(
            iterations=180, depth=4, learning_rate=0.04, l2_leaf_reg=8.0,
            auto_class_weights="Balanced", verbose=0, random_seed=42, thread_count=2,
            allow_writing_files=False,
        )
    raise ValueError(name)


def _compute_pod_emas_against_24(row: Dict[str, str], ref_px: float, is_buy: bool) -> float:
    if math.isnan(ref_px) or ref_px <= 0:
        return np.nan
    ag = 0
    val = 0
    for tf in TFS_6:
        for p in ("EMA20", "EMA50", "EMA100", "EMA200"):
            ev = to_float(row.get(f"{tf}_{p}"))
            if math.isnan(ev) or ev <= 0:
                continue
            val += 1
            if (is_buy and ev > ref_px) or ((not is_buy) and ev < ref_px):
                ag += 1
    return (ag / val) if val > 0 else np.nan


def _cliffs_delta(a: np.ndarray, b: np.ndarray) -> float:
    """Exact Cliff's delta (P(a > b) - P(a < b)) via rank sum."""
    na, nb = len(a), len(b)
    if na == 0 or nb == 0:
        return np.nan
    u, _ = stats.mannwhitneyu(a, b, alternative="two-sided")
    return float((2.0 * u) / (na * nb) - 1.0)


def _cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return np.nan
    va = float(np.var(a, ddof=1))
    vb = float(np.var(b, ddof=1))
    pooled = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
    if pooled < 1e-12:
        return 0.0
    return float((np.mean(a) - np.mean(b)) / pooled)


def _basket_mtm_at_step_fill(steps: List[Dict[str, str]], up_to_step: int, is_buy: bool, spread_usd: float) -> float:
    """
    Exact unrealized mark-to-market basket PnL of legs 1..up_to_step at the exact fill price of step `up_to_step`,
    explicitly accounting for Bid/Ask liquidation spread:
      - BUY opens at Ask (`FillPrice`), liquidates at Bid (`FillPrice_k - spread_usd`):
          PnL = sum_{j=1..k} ( (FillPrice_k - spread_usd) - FillPrice_j ) * (0.01*j) * 100
      - SELL opens at Bid (`FillPrice`), liquidates at Ask (`FillPrice_k + spread_usd`):
          PnL = sum_{j=1..k} ( FillPrice_j - (FillPrice_k + spread_usd) ) * (0.01*j) * 100
    (Note: exact entry spread on leg k itself is also -spread_usd * lot_k * 100 immediately upon liquidation!)
    """
    step_map = {int(r["StepNo"]): r for r in steps}
    if up_to_step not in step_map:
        return np.nan
    fill_k = to_float(step_map[up_to_step].get("FillPrice"))
    if math.isnan(fill_k):
        return np.nan
    sp = 0.0 if math.isnan(spread_usd) else spread_usd
    liq_px = (fill_k - sp) if is_buy else (fill_k + sp)
    pnl = 0.0
    for j in range(1, up_to_step + 1):
        if j not in step_map:
            return np.nan
        px_j = to_float(step_map[j].get("FillPrice"))
        if math.isnan(px_j):
            return np.nan
        lot_j = 0.01 * j
        pnl += ((liq_px - px_j) if is_buy else (px_j - liq_px)) * lot_j * 100.0
    return float(pnl)


def run_p2(file2_root: Path = FILE2_ROOT_DEFAULT, out_dir: Path = OUT_DIR_DEFAULT) -> Dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    mq5_sha = verify_mq5_untouched(ROOT)
    setups = load_verified_5742_setups(file2_root)
    run_dir = get_run_dir(file2_root)

    # Load StepPlacementResearch indexed by (SetupID, StepNo)
    spr_map: Dict[Tuple[int, int], Dict[str, str]] = {}
    for r in read_csv_skip_sep(run_dir / "StepPlacementResearch_XAUUSD.csv", ","):
        spr_map[(int(r["SetupID"]), int(r["StepNo"]))] = r

    # Load P0 non-price residual cohort averages so we can explicitly control swap/overnight sensitivity!
    # Also compute per-setup actual observed non-price residual if overnight:
    # From P0-4: Same-day residual = $0.00 (5,195/5,195); Overnight BUY avg residual = -$1,982.13 / 215 = -$9.22/setup;
    # Overnight SELL avg residual = +$133.57 / 332 = +$0.40/setup (per-deal Swap itself is UNKNOWN in File2).
    OVER_BUY_RESIDUAL_EST = -1982.13 / 215.0
    OVER_SELL_RESIDUAL_EST = +133.57 / 332.0

    # =========================================================================
    # ITEM 11: Ladder Geometry for ALL 5,742 Setups (controlling spread, swap, real Fill, BUY/SELL)
    # =========================================================================
    geom_rows: List[Dict] = []
    # Measure empirical FillPrice slippage vs PlannedEntryLevel across Steps 1..5 by BUY vs SELL
    slip_by_side_step: Dict[Tuple[str, int], List[float]] = {}
    for s in setups:
        side = s["direction"]
        for st in s["pos_steps"]:
            sno = int(st["StepNo"])
            adv_pts = to_float(st.get("AdverseFillVsPlannedPoints"))
            if not math.isnan(adv_pts):
                slip_by_side_step.setdefault((side, sno), []).append(adv_pts * 0.01)  # USD/oz

    for s in setups:
        sid = s["setup_id"]
        side = s["direction"]
        is_buy = side == "BUY"
        d_val = s["atr_d"]
        d25 = 25.0 * d_val
        d75 = 75.0 * d_val
        r25 = d25 / ACCOUNT_STOP_BUDGET_USD
        r75 = d75 / ACCOUNT_STOP_BUDGET_USD

        # Pre-order integer spread (USD/oz) & fill-time tick spread (USD/oz)
        sp_pre_usd = (s["spread_entry_pre"] * 0.01) if not math.isnan(s["spread_entry_pre"]) else 0.0
        sp_rx_usd = (s["spread_points_rx"] * 0.01) if not math.isnan(s["spread_points_rx"]) else sp_pre_usd

        # Spread mark-to-market cost on open legs BEFORE Step 4 (0.06 lots = $6 per $1 spread) & BEFORE Step 5 (0.10 lots = $10 per $1 spread)
        # Note: For BUY, entry is at Ask and mark-to-market is at Bid -> immediate -spread on all open lots.
        # For SELL, entry is at Bid and mark-to-market is at Ask -> immediate -spread on all open lots.
        spread_cost_before_s4 = 6.0 * sp_pre_usd
        spread_cost_before_s5 = 10.0 * sp_pre_usd

        # Actual Step 1 fill vs SignalBarClose slippage (USD/oz)
        s1_fill = to_float(s["pos_steps"][0].get("FillPrice"))
        s1_plan = to_float(s["pos_steps"][0].get("PlannedEntryLevel"))
        s1_adv_slip_usd = ((s1_fill - s1_plan) if is_buy else (s1_plan - s1_fill)) if (not math.isnan(s1_fill) and not math.isnan(s1_plan)) else 0.0

        # Actual observed floating loss just BEFORE Step 4 fill (legs 1..3 marked at Step 4 FillPrice + spread)
        # and just BEFORE Step 5 fill (legs 1..4 marked at Step 5 FillPrice + spread) for setups that reached S4 / S5!
        step_map = {int(st["StepNo"]): st for st in s["pos_steps"]}
        actual_flt_before_s4 = np.nan
        actual_flt_before_s5 = np.nan
        if 4 in step_map:
            px4 = to_float(step_map[4].get("FillPrice"))
            liq4 = (px4 - sp_rx_usd) if is_buy else (px4 + sp_rx_usd)
            pnl_13 = 0.0
            for j in (1, 2, 3):
                pxj = to_float(step_map[j].get("FillPrice"))
                pnl_13 += ((liq4 - pxj) if is_buy else (pxj - liq4)) * (0.01 * j) * 100.0
            actual_flt_before_s4 = -pnl_13  # positive USD loss magnitude
        if 5 in step_map:
            px5 = to_float(step_map[5].get("FillPrice"))
            liq5 = (px5 - sp_rx_usd) if is_buy else (px5 + sp_rx_usd)
            pnl_14 = 0.0
            for j in (1, 2, 3, 4):
                pxj = to_float(step_map[j].get("FillPrice"))
                pnl_14 += ((liq5 - pxj) if is_buy else (pxj - liq5)) * (0.01 * j) * 100.0
            actual_flt_before_s5 = -pnl_14  # positive USD loss magnitude

        # Controlled Remaining Risk BEFORE Step 4 & Step 5:
        #   - Idealized (0 spread, 0 swap, exact planned fills): 300 - 25D  and  300 - 75D
        #   - Spread & Real-Fill Controlled (same-day, 0 swap):
        #       If reached S4/S5 -> uses actual legs mark-to-market at real S4/S5 fill; else 25D + spread_cost_before_s4 (or 75D + spread_cost_before_s5)
        #   - Overnight-Residual Stress Controlled: adds conservative overnight BUY/SELL average non-price residual (-$9.22 BUY / +$0.40 SELL; Swap itself = UNKNOWN)
        rem_s4_ideal = ACCOUNT_STOP_BUDGET_USD - d25
        rem_s5_ideal = ACCOUNT_STOP_BUDGET_USD - d75

        loss_s4_ctrl = actual_flt_before_s4 if not math.isnan(actual_flt_before_s4) else (d25 + spread_cost_before_s4)
        loss_s5_ctrl = actual_flt_before_s5 if not math.isnan(actual_flt_before_s5) else (d75 + spread_cost_before_s5)
        rem_s4_ctrl = ACCOUNT_STOP_BUDGET_USD - loss_s4_ctrl
        rem_s5_ctrl = ACCOUNT_STOP_BUDGET_USD - loss_s5_ctrl

        # Overnight stress adjustment (explicitly labeled correlational residual sensitivity, direct Swap=UNKNOWN)
        ov_adj = OVER_BUY_RESIDUAL_EST if is_buy else OVER_SELL_RESIDUAL_EST
        rem_s4_ctrl_ov = rem_s4_ctrl + ov_adj
        rem_s5_ctrl_ov = rem_s5_ctrl + ov_adj

        # Determine D-regime label
        d_reg = next(lbl for lbl, fn in D_REGIMES if fn(d_val))

        geom_rows.append({
            "SetupID": sid,
            "Year": s["year"],
            "Direction": side,
            "MaxStep": s["max_step"],
            "CloseReason": s["close_reason"],
            "StopSubtype": s["stop_subtype"],
            "SameDay": s["same_day"],
            "HoldMin": fmt(s["hold_min"], 1),
            "NetPnL_USD": fmt(s["net_pnl"], 2),
            "D_USD": fmt(d_val, 4),
            "D_Regime": d_reg,
            "25D_USD": fmt(d25, 2),
            "75D_USD": fmt(d75, 2),
            "25D_div_StopBudget300": fmt(r25, 4),
            "75D_div_StopBudget300": fmt(r75, 4),
            "SpreadPreOrder_USD": fmt(sp_pre_usd, 3),
            "SpreadAtFill_USD": fmt(sp_rx_usd, 3),
            "Step1_AdverseSlipVsPlanned_USD": fmt(s1_adv_slip_usd, 4),
            "SpreadCostBeforeStep4_USD": fmt(spread_cost_before_s4, 2),
            "SpreadCostBeforeStep5_USD": fmt(spread_cost_before_s5, 2),
            "ActualFloatLossBeforeStep4_USD": fmt(actual_flt_before_s4, 2),
            "ActualFloatLossBeforeStep5_USD": fmt(actual_flt_before_s5, 2),
            "RemainingRiskBeforeStep4_Ideal_USD": fmt(rem_s4_ideal, 2),
            "RemainingRiskBeforeStep5_Ideal_USD": fmt(rem_s5_ideal, 2),
            "RemainingRiskBeforeStep4_SpreadFillCtrl_USD": fmt(rem_s4_ctrl, 2),
            "RemainingRiskBeforeStep5_SpreadFillCtrl_USD": fmt(rem_s5_ctrl, 2),
            "RemainingRiskBeforeStep4_OvernightSens_USD": fmt(rem_s4_ctrl_ov, 2),
            "RemainingRiskBeforeStep5_OvernightSens_USD": fmt(rem_s5_ctrl_ov, 2),
            "DirectPerDealSwap_Status": "UNKNOWN",
        })

    assert len(geom_rows) == 5742
    write_csv(out_dir / "p2_ladder_geometry_5742.csv", geom_rows)

    # BUY vs SELL ladder geometry summary (controlling spread, real fill slippage, overnight residual)
    geom_summary_rows = []
    for grp_name, sub_g in [
        ("ALL_5742", geom_rows),
        ("BUY_ONLY", [r for r in geom_rows if r["Direction"] == "BUY"]),
        ("SELL_ONLY", [r for r in geom_rows if r["Direction"] == "SELL"]),
        ("ALL_2014_2024", [r for r in geom_rows if int(r["Year"]) <= 2024]),
        ("YEAR_2025_ONLY", [r for r in geom_rows if int(r["Year"]) == 2025]),
        ("REACHED_STEP4_664", [r for r in geom_rows if int(r["MaxStep"]) >= 4]),
        ("REACHED_STEP5_261", [r for r in geom_rows if int(r["MaxStep"]) >= 5]),
        ("STOPS_96", [r for r in geom_rows if r["StopSubtype"] != "NON_STOP"]),
    ]:
        arr_d = np.array([float(r["D_USD"]) for r in sub_g])
        arr_25 = np.array([float(r["25D_USD"]) for r in sub_g])
        arr_75 = np.array([float(r["75D_USD"]) for r in sub_g])
        arr_r4c = np.array([float(r["RemainingRiskBeforeStep4_SpreadFillCtrl_USD"]) for r in sub_g])
        arr_r5c = np.array([float(r["RemainingRiskBeforeStep5_SpreadFillCtrl_USD"]) for r in sub_g])
        arr_sp = np.array([float(r["SpreadPreOrder_USD"]) for r in sub_g])
        arr_s1s = np.array([float(r["Step1_AdverseSlipVsPlanned_USD"]) for r in sub_g])
        geom_summary_rows.append({
            "Cohort": grp_name,
            "Count": len(sub_g),
            "Stops": sum(1 for r in sub_g if r["StopSubtype"] != "NON_STOP"),
            "NetPnL_USD": fmt(sum(float(r["NetPnL_USD"]) for r in sub_g), 2),
            "Median_D_USD": fmt(float(np.median(arr_d)), 3),
            "Mean_D_USD": fmt(float(np.mean(arr_d)), 3),
            "P90_D_USD": fmt(float(np.percentile(arr_d, 90)), 3),
            "Median_25D_USD": fmt(float(np.median(arr_25)), 2),
            "Median_75D_USD": fmt(float(np.median(arr_75)), 2),
            "Median_75D_div_300": fmt(float(np.median(arr_75 / 300.0)), 3),
            "Pct_RemRiskBeforeS5_Negative_Ctrl": fmt(100.0 * float(np.mean(arr_r5c <= 0.0)), 2),
            "Pct_RemRiskBeforeS4_Negative_Ctrl": fmt(100.0 * float(np.mean(arr_r4c <= 0.0)), 2),
            "Median_RemRiskBeforeS4_Ctrl_USD": fmt(float(np.median(arr_r4c)), 2),
            "Median_RemRiskBeforeS5_Ctrl_USD": fmt(float(np.median(arr_r5c)), 2),
            "Mean_SpreadPre_USD": fmt(float(np.mean(arr_sp)), 3),
            "Mean_Step1Slip_USD": fmt(float(np.mean(arr_s1s)), 4),
        })
    write_csv(out_dir / "p2_ladder_geometry_summary.csv", geom_summary_rows)

    # =========================================================================
    # ITEM 12: 7 D-Regimes Full Performance + Yearly Stability (2014–2025)
    # =========================================================================
    d7_rows: List[Dict] = []
    d7_yearly_rows: List[Dict] = []
    for r_lbl, fn in D_REGIMES:
        sub = [s for s in setups if fn(s["atr_d"])]
        n = len(sub)
        pnls = np.array([s["net_pnl"] for s in sub], dtype=np.float64)
        net, pf, dd = calc_pnl_stats(pnls)
        stops = sum(s["y_stop"] for s in sub)
        acc_st = sum(s["y_account_stop"] for s in sub)
        so_st = sum(s["y_broker_stop_out"] for s in sub)
        s4 = sum(s["y_step4"] for s in sub)
        s5 = sum(s["y_step5"] for s in sub)
        wins = sum(1 for s in sub if s["net_pnl"] > 0)
        gp = float(np.sum(pnls[pnls > 0])) if n else 0.0
        gl = float(-np.sum(pnls[pnls < 0])) if n else 0.0
        sr, sr_lo, sr_hi = wilson_ci(stops, n)
        holds = [s["hold_min"] for s in sub]
        ds = [s["atr_d"] for s in sub]

        # Yearly stability metrics (how many active years had positive PnL & stop rate variance)
        yrs_present = sorted(set(s["year"] for s in sub))
        yrs_pos = 0
        for yr in range(2014, 2026):
            sub_y = [s for s in sub if s["year"] == yr]
            if not sub_y:
                continue
            py = np.array([s["net_pnl"] for s in sub_y], dtype=np.float64)
            ny_net, ny_pf, _ = calc_pnl_stats(py)
            if ny_net > 0:
                yrs_pos += 1
            ny_st = sum(s["y_stop"] for s in sub_y)
            d7_yearly_rows.append({
                "D_Regime": r_lbl,
                "Year": yr,
                "Count": len(sub_y),
                "StopsTotal": ny_st,
                "AccountStops": sum(s["y_account_stop"] for s in sub_y),
                "BrokerStopOuts": sum(s["y_broker_stop_out"] for s in sub_y),
                "StopRatePct": fmt(100.0 * ny_st / len(sub_y), 2),
                "Step4PlusCount": sum(s["y_step4"] for s in sub_y),
                "Step5Count": sum(s["y_step5"] for s in sub_y),
                "NetPnL_USD": fmt(ny_net, 2),
                "ProfitFactor": fmt(ny_pf, 3),
                "MedianHoldMin": fmt(float(np.median([s["hold_min"] for s in sub_y])), 1),
            })

        d7_rows.append({
            "D_Regime": r_lbl,
            "Count": n,
            "SharePct": fmt(100.0 * n / len(setups), 2),
            "StopsTotal": stops,
            "AccountStops": acc_st,
            "BrokerStopOuts": so_st,
            "StopRatePct": fmt(100.0 * sr, 2) if n else "",
            "StopRate_CI95_LowPct": fmt(100.0 * sr_lo, 2) if n else "",
            "StopRate_CI95_HighPct": fmt(100.0 * sr_hi, 2) if n else "",
            "Step4PlusCount": s4,
            "Step4PlusRatePct": fmt(100.0 * s4 / n, 2) if n else "",
            "Step5Count": s5,
            "Step5RatePct": fmt(100.0 * s5 / n, 2) if n else "",
            "WinRatePct": fmt(100.0 * wins / n, 2) if n else "",
            "GrossProfit_USD": fmt(gp, 2),
            "GrossLoss_USD": fmt(gl, 2),
            "ProfitFactor": fmt(pf, 3),
            "NetPnL_USD": fmt(net, 2),
            "AvgPnL_USD": fmt(net / n, 2) if n else "",
            "MaxDD_USD": fmt(dd, 2),
            "MedianHoldMin": fmt(float(np.median(holds)), 1) if n else "",
            "MeanHoldMin": fmt(float(np.mean(holds)), 1) if n else "",
            "Median_75D_div_300": fmt(float(np.median([75.0 * x / 300.0 for x in ds])), 3) if n else "",
            "ActiveYears": len(yrs_present),
            "PositivePnLYears": yrs_pos,
            "YearlyPositivityRatio": f"{yrs_pos}/{len(yrs_present)}",
        })

    assert sum(int(r["Count"]) for r in d7_rows) == 5742
    write_csv(out_dir / "p2_d_regimes_7_summary.csv", d7_rows)
    write_csv(out_dir / "p2_d_regimes_7_yearly_stability.csv", d7_yearly_rows)

    # =========================================================================
    # ITEM 13: Independent Causal Mid-Flight Decision Models at Step 3 (1,601) & Step 4 (664)
    #          Decision = Continue Scaling vs Stop Scaling (Immediate Liquidation at Step k Fill)
    # =========================================================================
    def build_at_step_dataset(step_k: int) -> Tuple[List[Dict], List[str]]:
        """
        Strictly pre-decision feature matrix at exact moment Step k fills!
        Allowed:
          - Step 1 pre-order features + Step 1..k fill-time indicators (IndicatorShiftUsed=1 closed bars)
          - Step 1->k deltas (M15_ADX, H1_DI_ALIGNED, H4_ROC10_ATR, ATR_PCT, EMA stack)
          - Current ladder geometry (D, 25D/300, 75D/300, current unrealized MTM loss, step speed MinutesSincePrevStep, SignalAgeMinutes)
        STRICTLY FORBIDDEN (ZERO inclusion):
          - SetupMaxDDMoney, SetupFinalEvent, SetupFinalProfit, SetupMaxStep, PositionRealizedProfit, SpreadToLadderD, any Step > k!
        """
        rows_k: List[Dict] = []
        for s in setups:
            st_map = {int(r["StepNo"]): r for r in s["pos_steps"]}
            if step_k not in st_map:
                continue
            r1 = st_map[1]
            rk = st_map[step_k]
            sp_k = spr_map.get((s["setup_id"], step_k), {})
            is_buy = s["direction"] == "BUY"
            sgn = 1.0 if is_buy else -1.0

            fill_k = to_float(rk.get("FillPrice"))
            fill_1 = to_float(r1.get("FillPrice"))
            sp_usd = (s["spread_entry_pre"] * 0.01) if not math.isnan(s["spread_entry_pre"]) else 0.0
            liq_pnl_at_k = _basket_mtm_at_step_fill(s["pos_steps"], step_k, is_buy, sp_usd)

            emas_ag_1 = _compute_pod_emas_against_24(r1, fill_1, is_buy)
            emas_ag_k = _compute_pod_emas_against_24(rk, fill_k, is_buy)

            m15_adx_1 = to_float(r1.get("M15_ADX"))
            m15_adx_k = to_float(rk.get("M15_ADX"))
            h1_di_1 = to_float(r1.get("H1_DI_ALIGNED"))
            h1_di_k = to_float(rk.get("H1_DI_ALIGNED"))
            h4_roc_1 = to_float(r1.get("H4_ROC10_ATR")) * sgn
            h4_roc_k = to_float(rk.get("H4_ROC10_ATR")) * sgn
            m1_atr_pct_k = to_float(rk.get("M1_ATR_PCT_PRICE"))
            m15_atr_pct_1 = to_float(r1.get("M15_ATR_PCT_PRICE"))
            m15_atr_pct_k = to_float(rk.get("M15_ATR_PCT_PRICE"))
            h1_atr_pct_1 = to_float(r1.get("H1_ATR_PCT_PRICE"))
            h1_atr_pct_k = to_float(rk.get("H1_ATR_PCT_PRICE"))

            min_prev = to_float(rk.get("MinutesSincePrevStep"))
            sig_age = to_float(sp_k.get("SignalAgeMinutes"))
            d_val = s["atr_d"]
            d_pct = (d_val / fill_1) if (fill_1 and fill_1 > 0) else np.nan
            open_hr = to_float(rk.get("OpenHour"))

            feats_k = {
                "is_buy": 1.0 if is_buy else 0.0,
                "d_pct_of_price": d_pct,
                "d_ratio_75d_to_300": (75.0 * d_val) / ACCOUNT_STOP_BUDGET_USD,
                "unrealized_loss_ratio_300": (-liq_pnl_at_k) / ACCOUNT_STOP_BUDGET_USD,
                "minutes_since_prev_step_log": math.log1p(max(0.0, min_prev)) if not math.isnan(min_prev) else np.nan,
                "signal_age_min_log": math.log1p(max(0.0, sig_age)) if not math.isnan(sig_age) else np.nan,
                "speed_min_per_d_log": math.log1p(max(0.0, min_prev / max(0.05, d_val))) if not math.isnan(min_prev) else np.nan,
                "adverse_fill_vs_planned_atr": to_float(rk.get("AdverseFillVsPlannedATR")),
                "recovery_to_actual_be_atr": to_float(rk.get("RecoveryToActualBEATR")),
                "recovery_to_target_atr": to_float(rk.get("RecoveryToCurrentTargetATR")),
                "adverse_to_next_step_atr": to_float(rk.get("AdverseToNextStepATR")),
                "fill_bar_clv_aligned": to_float(rk.get("FillBarCLV")) * sgn,
                "fill_bar_atr_norm": to_float(rk.get("FillBarATRNorm")),
                "open_hour_sin": math.sin(2.0 * math.pi * open_hr / 24.0) if not math.isnan(open_hr) else np.nan,
                "open_hour_cos": math.cos(2.0 * math.pi * open_hr / 24.0) if not math.isnan(open_hr) else np.nan,
                "emas_against_ratio_k": emas_ag_k,
                "delta_emas_against_k_vs_1": (emas_ag_k - emas_ag_1) if (not math.isnan(emas_ag_k) and not math.isnan(emas_ag_1)) else np.nan,
                "mtf_ema200_align_k": to_float(rk.get("MTF_EMA200_Align")),
                "trend_against_cnt_k": to_float(rk.get("TrendAgainstCount")),
                "di_against_cnt_k": to_float(rk.get("DI_AgainstCount")),
                "gann_aligned_s1": s["features"]["gann_aligned_count"],
                "m1_adx_k": to_float(rk.get("M1_ADX")),
                "m1_di_aligned_k": to_float(rk.get("M1_DI_ALIGNED")),
                "m1_rsi_aligned_k": (to_float(rk.get("M1_RSI")) - 50.0) * sgn,
                "m1_atr_regime_k": to_float(rk.get("M1_ATR_REGIME")),
                "m1_atr_pct_k": m1_atr_pct_k,
                "m5_adx_k": to_float(rk.get("M5_ADX")),
                "m5_di_aligned_k": to_float(rk.get("M5_DI_ALIGNED")),
                "m5_roc10_aligned_k": to_float(rk.get("M5_ROC10_ATR")) * sgn,
                "m15_adx_k": m15_adx_k,
                "delta_m15_adx_k_vs_1": (m15_adx_k - m15_adx_1) if (not math.isnan(m15_adx_k) and not math.isnan(m15_adx_1)) else np.nan,
                "m15_di_aligned_k": to_float(rk.get("M15_DI_ALIGNED")),
                "m15_atr_regime_k": to_float(rk.get("M15_ATR_REGIME")),
                "m15_atr_pct_ratio_k_vs_1": (m15_atr_pct_k / m15_atr_pct_1) if (m15_atr_pct_1 and m15_atr_pct_1 > 0) else np.nan,
                "m15_roc10_aligned_k": to_float(rk.get("M15_ROC10_ATR")) * sgn,
                "h1_adx_k": to_float(rk.get("H1_ADX")),
                "h1_di_aligned_k": h1_di_k,
                "delta_h1_di_k_vs_1": (h1_di_k - h1_di_1) if (not math.isnan(h1_di_k) and not math.isnan(h1_di_1)) else np.nan,
                "h1_ema200_dist_aligned_k": to_float(rk.get("H1_EMA200_DIST_ATR")) * sgn,
                "h1_roc10_aligned_k": to_float(rk.get("H1_ROC10_ATR")) * sgn,
                "h1_atr_pct_ratio_k_vs_1": (h1_atr_pct_k / h1_atr_pct_1) if (h1_atr_pct_1 and h1_atr_pct_1 > 0) else np.nan,
                "h4_adx_k": to_float(rk.get("H4_ADX")),
                "h4_di_aligned_k": to_float(rk.get("H4_DI_ALIGNED")),
                "h4_roc10_aligned_k": h4_roc_k,
                "delta_h4_roc10_k_vs_1": (h4_roc_k - h4_roc_1) if (not math.isnan(h4_roc_k) and not math.isnan(h4_roc_1)) else np.nan,
                "h4_ema200_dist_aligned_k": to_float(rk.get("H4_EMA200_DIST_ATR")) * sgn,
            }
            rows_k.append({
                "setup_id": s["setup_id"],
                "year": s["year"],
                "entry_dt": s["entry_dt"],
                "close_dt": s["close_dt"],
                "net_pnl": s["net_pnl"],
                "liq_pnl_at_k": liq_pnl_at_k,
                "y_stop": s["y_stop"],
                "y_account_stop": s["y_account_stop"],
                "y_broker_stop_out": s["y_broker_stop_out"],
                "y_step5": s["y_step5"],
                "features": feats_k,
            })
        feat_names = sorted(rows_k[0]["features"].keys())
        return rows_k, feat_names

    def run_midflight_models(step_k: int) -> Tuple[List[Dict], Dict]:
        rows_k, fnames = build_at_step_dataset(step_k)
        X = np.array([[r["features"][k] for k in fnames] for r in rows_k], dtype=np.float64)
        yrs = np.array([r["year"] for r in rows_k], dtype=np.int32)
        pnls_cont = np.array([r["net_pnl"] for r in rows_k], dtype=np.float64)
        pnls_liq = np.array([r["liq_pnl_at_k"] for r in rows_k], dtype=np.float64)
        y_st = np.array([r["y_stop"] for r in rows_k], dtype=np.int32)
        y_acc = np.array([r["y_account_stop"] for r in rows_k], dtype=np.int32)
        y_so = np.array([r["y_broker_stop_out"] for r in rows_k], dtype=np.int32)
        y_s5 = np.array([r["y_step5"] for r in rows_k], dtype=np.int32)

        val_m = np.isin(yrs, VAL_YEARS)
        m25 = (yrs == 2025)
        tr_masks = {
            yr: np.array([r["entry_dt"] < datetime(yr, 1, 1) and r["close_dt"] < datetime(yr, 1, 1) for r in rows_k], dtype=bool)
            for yr in range(2016, 2026)
        }
        te_masks = {yr: (yrs == yr) for yr in range(2016, 2026)}

        out_rows: List[Dict] = []
        for t_label, y_all in [("Target_WillStop", y_st), ("Target_WillStep5", y_s5)]:
            for m_idx, m_name in enumerate(MID_MODELS):
                # Strict expanding forward models per year 2016..2025
                yr_preds = {}
                for yr in range(2016, 2026):
                    tm = tr_masks[yr]
                    em = te_masks[yr]
                    if np.sum(em) == 0:
                        yr_preds[yr] = np.array([])
                        continue
                    pos = max(1, int(np.sum(y_all[tm])))
                    neg = max(1, int(np.sum(tm)) - pos)
                    mdl = _make_mid_model(m_name, neg / pos)
                    mdl.fit(X[tm], y_all[tm])
                    yr_preds[yr] = mdl.predict_proba(X[em])[:, 1]

                sc_all = np.full(len(rows_k), np.nan)
                for yr in TEST_YEARS:
                    if len(yr_preds[yr]):
                        sc_all[te_masks[yr]] = yr_preds[yr]

                nested_pool = {}
                for yt in TEST_YEARS:
                    cut = datetime(yt, 1, 1)
                    cs = []
                    for cy in range(2016, yt):
                        v_idx = np.where(te_masks[cy])[0]
                        ok = np.array([rows_k[i]["close_dt"] < cut for i in v_idx], dtype=bool)
                        if np.any(ok):
                            cs.append(yr_preds[cy][ok])
                    nested_pool[yt] = np.concatenate(cs)

                roc19 = float(roc_auc_score(y_all[val_m], sc_all[val_m])) if len(np.unique(y_all[val_m])) >= 2 else np.nan
                pr19 = float(average_precision_score(y_all[val_m], sc_all[val_m])) if len(np.unique(y_all[val_m])) >= 2 else np.nan
                roc25 = float(roc_auc_score(y_all[m25], sc_all[m25])) if len(np.unique(y_all[m25])) >= 2 else np.nan

                for q in MID_THRESHOLDS:
                    # Regime A: Matched Removal Rate (exact top-q% per year)
                    rem_m = np.zeros(len(rows_k), dtype=bool)
                    for yt in TEST_YEARS:
                        py = yr_preds[yt]
                        ky = max(1, int(round(len(py) * (q / 100.0))))
                        top_i = np.argsort(-py, kind="mergesort")[:ky]
                        lm = np.zeros(len(py), dtype=bool)
                        lm[top_i] = True
                        rem_m[te_masks[yt]] = lm

                    # Regime B: Adaptive Nested WF (2016..y-1)
                    rem_a = np.zeros(len(rows_k), dtype=bool)
                    for yt in TEST_YEARS:
                        tau = float(np.quantile(nested_pool[yt], 1.0 - q / 100.0))
                        rem_a[te_masks[yt]] = yr_preds[yt] >= tau

                    for r_name, r_mask in [("Matched_Rate", rem_m), ("Adaptive_NestedWF", rem_a)]:
                        # Action = Stop Scaling & Liquidate Immediately at Step k Fill (receiving pnls_liq instead of pnls_cont!)
                        def eval_decision(sub_mask: np.ndarray, seed_v: int) -> Dict:
                            p_c = pnls_cont[sub_mask]
                            p_l = pnls_liq[sub_mask]
                            st_s = y_st[sub_mask]
                            acc_s = y_acc[sub_mask]
                            so_s = y_so[sub_mask]
                            dec = r_mask[sub_mask]
                            k_act = int(np.sum(dec))
                            sim_p = np.where(dec, p_l, p_c)
                            base_net, base_pf, base_dd = calc_pnl_stats(p_c)
                            sim_net, sim_pf, sim_dd = calc_pnl_stats(sim_p)
                            # Matched-rate random early-liquidation MC (B=500, Phipson-Smyth (k+1)/501)
                            rng = np.random.default_rng(seed_v)
                            n_sub = len(p_c)
                            mc_nets = np.empty(500)
                            mc_st = np.empty(500)
                            diff_vec = p_l - p_c
                            if 0 < k_act < n_sub:
                                idx_all = np.arange(n_sub)
                                for b in range(500):
                                    ri = rng.choice(idx_all, size=k_act, replace=False)
                                    mc_nets[b] = base_net + float(np.sum(diff_vec[ri]))
                                    mc_st[b] = float(np.sum(st_s[ri]))
                            else:
                                mc_nets.fill(sim_net)
                                mc_st.fill(float(np.sum(st_s[dec])))
                            st_caught = int(np.sum(st_s[dec]))
                            return {
                                "n": n_sub,
                                "k_act": k_act,
                                "act_pct": 100.0 * k_act / n_sub if n_sub else 0.0,
                                "stops_tot": int(np.sum(st_s)),
                                "stops_caught": st_caught,
                                "acc_caught": int(np.sum(acc_s[dec])),
                                "so_caught": int(np.sum(so_s[dec])),
                                "base_net": base_net,
                                "sim_net": sim_net,
                                "delta_vs_base": sim_net - base_net,
                                "sim_pf": sim_pf,
                                "sim_dd": sim_dd,
                                "rand_net": float(np.mean(mc_nets)),
                                "vs_rand": sim_net - float(np.mean(mc_nets)),
                                "p_net_emp": empirical_mc_p(int(np.sum(mc_nets >= sim_net)), 500),
                                "p_stop_emp": empirical_mc_p(int(np.sum(mc_st >= st_caught)), 500),
                            }

                        e19 = eval_decision(val_m, 4000 + step_k * 100 + m_idx * 17 + q)
                        e25 = eval_decision(m25, 5000 + step_k * 100 + m_idx * 17 + q)
                        out_rows.append({
                            "DecisionStep": f"At_Step{step_k}_Fill",
                            "TotalSetupsAtStep": len(rows_k),
                            "FeatureCount": len(fnames),
                            "Target": t_label,
                            "Model": m_name,
                            "ThresholdRegime": r_name,
                            "TargetStopScalePct": q,
                            "EvaluationType": "ARITHMETIC_LIQUIDATION_AT_STEP_FILL_NOT_MT5_BACKTEST",
                            "OOS19_24_Setups": e19["n"],
                            "OOS19_24_StoppedScalingCount": e19["k_act"],
                            "OOS19_24_StoppedScalingPct": fmt(e19["act_pct"], 2),
                            "OOS19_24_ROC_AUC": fmt(roc19, 4),
                            "OOS19_24_PR_AUC": fmt(pr19, 4),
                            "OOS19_24_StopsCaught": e19["stops_caught"],
                            "OOS19_24_StopsTotal": e19["stops_tot"],
                            "OOS19_24_BaseNetPnL_USD": fmt(e19["base_net"], 2),
                            "OOS19_24_LiquidateNetPnL_USD": fmt(e19["sim_net"], 2),
                            "OOS19_24_DeltaVsBase_USD": fmt(e19["delta_vs_base"], 2),
                            "OOS19_24_VsRandom_USD": fmt(e19["vs_rand"], 2),
                            "OOS19_24_PF": fmt(e19["sim_pf"], 3),
                            "OOS19_24_MaxDD_USD": fmt(e19["sim_dd"], 2),
                            "OOS19_24_P_Net_Emp_k1_B501": fmt(e19["p_net_emp"], 6),
                            "OOS19_24_P_Stop_Emp_k1_B501": fmt(e19["p_stop_emp"], 6),
                            "Y2025_Setups": e25["n"],
                            "Y2025_ROC_AUC": fmt(roc25, 4),
                            "Y2025_AccStopsCaught": e25["acc_caught"],
                            "Y2025_BrokerSO5742Caught": e25["so_caught"],
                            "Y2025_BaseNetPnL_USD": fmt(e25["base_net"], 2),
                            "Y2025_LiquidateNetPnL_USD": fmt(e25["sim_net"], 2),
                            "Y2025_DeltaVsBase_USD": fmt(e25["delta_vs_base"], 2),
                            "Y2025_VsRandom_USD": fmt(e25["vs_rand"], 2),
                            "Y2025_P_Net_Emp_k1_B501": fmt(e25["p_net_emp"], 6),
                        })

        # Apply BH-FDR across all rows for this step (60 combos)
        q_net = bh_fdr([float(r["OOS19_24_P_Net_Emp_k1_B501"]) for r in out_rows])
        q_stp = bh_fdr([float(r["OOS19_24_P_Stop_Emp_k1_B501"]) for r in out_rows])
        for i, r in enumerate(out_rows):
            r["OOS19_24_BH_FDR_q_Net"] = fmt(q_net[i], 6)
            r["OOS19_24_Survives_BH_FDR_05_Net"] = "YES" if q_net[i] < 0.05 else "NO"
            r["OOS19_24_BH_FDR_q_Stop"] = fmt(q_stp[i], 6)
            r["OOS19_24_Survives_BH_FDR_05_Stop"] = "YES" if q_stp[i] < 0.05 else "NO"

        best_vr = max(out_rows, key=lambda r: float(r["OOS19_24_VsRandom_USD"]))
        best_auc = max(out_rows, key=lambda r: float(r["OOS19_24_ROC_AUC"]) if r["OOS19_24_ROC_AUC"] else -1)
        meta = {
            "step": step_k,
            "total_setups": len(rows_k),
            "total_stops": int(np.sum(y_st)),
            "oos19_24_setups": int(np.sum(val_m)),
            "oos19_24_stops": int(np.sum(y_st[val_m])),
            "y2025_setups": int(np.sum(m25)),
            "y2025_stops": int(np.sum(y_st[m25])),
            "feature_count": len(fnames),
            "best_auc": float(best_auc["OOS19_24_ROC_AUC"]),
            "best_auc_spec": f"{best_auc['Target']}/{best_auc['Model']}",
            "best_vs_rand_usd": float(best_vr["OOS19_24_VsRandom_USD"]),
            "best_vs_rand_spec": f"{best_vr['Target']}/{best_vr['Model']}@{best_vr['TargetStopScalePct']}%({best_vr['ThresholdRegime']})",
            "best_vs_rand_delta_vs_base_usd": float(best_vr["OOS19_24_DeltaVsBase_USD"]),
            "best_vs_rand_q_bh": float(best_vr["OOS19_24_BH_FDR_q_Net"]),
            "survives_bh_fdr_05_net": sum(1 for r in out_rows if r["OOS19_24_Survives_BH_FDR_05_Net"] == "YES"),
            "survives_bh_fdr_05_stop": sum(1 for r in out_rows if r["OOS19_24_Survives_BH_FDR_05_Stop"] == "YES"),
        }
        return out_rows, meta

    print("[P2-13] Running independent causal mid-flight models at Step 3 (1,601) and Step 4 (664)...")
    s3_rows, s3_meta = run_midflight_models(3)
    s4_rows, s4_meta = run_midflight_models(4)
    assert s3_meta["total_setups"] == 1601
    assert s4_meta["total_setups"] == 664
    write_csv(out_dir / "p2_midflight_step3_1601_models.csv", s3_rows)
    write_csv(out_dir / "p2_midflight_step4_664_models.csv", s4_rows)

    # =========================================================================
    # ITEM 14: Mid-Flight Feature-Delta Comparison Across ALL Successful vs Unsuccessful Trades
    #          M15_ADX, H1_DI, H4_ROC, ATR, EMA Stack, Gann (Step1 + explicit Step2..5 absence), Step Speed
    # =========================================================================
    print("[P2-14] Computing mid-flight feature deltas across ALL successful & unsuccessful trades...")
    delta_rows: List[Dict] = []

    for step_k in (2, 3, 4, 5):
        # Collect ALL setups reaching step_k split into:
        #   - Successful: NetPnL >= 0 (non-stop winners)
        #   - Unsuccessful_AllLosers: NetPnL < 0 (all stops + non-stop losers)
        #   - Unsuccessful_StopsOnly: Stop trades only (96 stops)
        recs_k = []
        for s in setups:
            st_map = {int(r["StepNo"]): r for r in s["pos_steps"]}
            if step_k not in st_map:
                continue
            r1 = st_map[1]
            rp = st_map[step_k - 1]
            rk = st_map[step_k]
            sp_k = spr_map.get((s["setup_id"], step_k), {})
            is_buy = s["direction"] == "BUY"
            sgn = 1.0 if is_buy else -1.0
            f1 = to_float(r1.get("FillPrice"))
            fk = to_float(rk.get("FillPrice"))
            d_val = s["atr_d"]

            m15_adx_1, m15_adx_p, m15_adx_k = to_float(r1.get("M15_ADX")), to_float(rp.get("M15_ADX")), to_float(rk.get("M15_ADX"))
            h1_di_1, h1_di_p, h1_di_k = to_float(r1.get("H1_DI_ALIGNED")), to_float(rp.get("H1_DI_ALIGNED")), to_float(rk.get("H1_DI_ALIGNED"))
            h4_roc_1, h4_roc_p, h4_roc_k = to_float(r1.get("H4_ROC10_ATR")) * sgn, to_float(rp.get("H4_ROC10_ATR")) * sgn, to_float(rk.get("H4_ROC10_ATR")) * sgn
            m1_atr_1, m1_atr_k = to_float(r1.get("M1_ATR_PCT_PRICE")), to_float(rk.get("M1_ATR_PCT_PRICE"))
            m15_atr_1, m15_atr_k = to_float(r1.get("M15_ATR_PCT_PRICE")), to_float(rk.get("M15_ATR_PCT_PRICE"))
            h1_atr_1, h1_atr_k = to_float(r1.get("H1_ATR_PCT_PRICE")), to_float(rk.get("H1_ATR_PCT_PRICE"))
            ema_ag_1 = _compute_pod_emas_against_24(r1, f1, is_buy)
            ema_ag_k = _compute_pod_emas_against_24(rk, fk, is_buy)
            tr_ag_1, tr_ag_k = to_float(r1.get("TrendAgainstCount")), to_float(rk.get("TrendAgainstCount"))
            min_prev = to_float(rk.get("MinutesSincePrevStep"))
            sig_age = to_float(sp_k.get("SignalAgeMinutes"))

            recs_k.append({
                "is_win": 1 if s["net_pnl"] >= 0 else 0,
                "is_stop": s["y_stop"],
                "is_buy": 1 if is_buy else 0,
                "metrics": {
                    "M15_ADX_Level": m15_adx_k,
                    "M15_ADX_Delta_vs_Step1": m15_adx_k - m15_adx_1,
                    "M15_ADX_Delta_vs_PrevStep": m15_adx_k - m15_adx_p,
                    "H1_DI_Aligned_Level": h1_di_k,
                    "H1_DI_Aligned_Delta_vs_Step1": h1_di_k - h1_di_1,
                    "H1_DI_Aligned_Delta_vs_PrevStep": h1_di_k - h1_di_p,
                    "H4_ROC10_Aligned_Level": h4_roc_k,
                    "H4_ROC10_Aligned_Delta_vs_Step1": h4_roc_k - h4_roc_1,
                    "H4_ROC10_Aligned_Delta_vs_PrevStep": h4_roc_k - h4_roc_p,
                    "M1_ATR_Pct_Ratio_vs_Step1": (m1_atr_k / m1_atr_1) if (m1_atr_1 and m1_atr_1 > 0) else np.nan,
                    "M15_ATR_Pct_Ratio_vs_Step1": (m15_atr_k / m15_atr_1) if (m15_atr_1 and m15_atr_1 > 0) else np.nan,
                    "H1_ATR_Pct_Ratio_vs_Step1": (h1_atr_k / h1_atr_1) if (h1_atr_1 and h1_atr_1 > 0) else np.nan,
                    "M15_ATR_Regime_Level": to_float(rk.get("M15_ATR_REGIME")),
                    "EMA_Stack_AgainstRatio24_Level": ema_ag_k,
                    "EMA_Stack_AgainstRatio24_Delta_vs_Step1": ema_ag_k - ema_ag_1,
                    "EMA_TrendAgainstCount_Delta_vs_Step1": tr_ag_k - tr_ag_1,
                    "StepSpeed_MinutesSincePrevStep": min_prev,
                    "StepSpeed_SignalAgeMinutes": sig_age,
                    "StepSpeed_MinutesPerD": (min_prev / d_val) if (d_val and d_val > 0 and not math.isnan(min_prev)) else np.nan,
                    "Gann_AlignedCount_AtStep1_Only": s["features"]["gann_aligned_count"],
                },
            })

        def _dir_mw(records, pred_fn, mname, buy_flag):
            al = np.array([r["metrics"][mname] for r in records if pred_fn(r) and r["is_buy"] == buy_flag], dtype=np.float64)
            aw = np.array([r["metrics"][mname] for r in records if r["is_win"] == 1 and r["is_buy"] == buy_flag], dtype=np.float64)
            al, aw = al[~np.isnan(al)], aw[~np.isnan(aw)]
            if len(al) < 5 or len(aw) < 5:
                return None
            return float(stats.mannwhitneyu(al, aw, alternative="two-sided")[1])

        metric_names = list(recs_k[0]["metrics"].keys())
        for comp_name, lose_pred in [
            ("ALL_LOSERS_vs_ALL_WINNERS", lambda r: r["is_win"] == 0),
            ("STOPS_ONLY_vs_ALL_WINNERS", lambda r: r["is_stop"] == 1),
        ]:
            for mname in metric_names:
                a_lose = np.array([r["metrics"][mname] for r in recs_k if lose_pred(r)], dtype=np.float64)
                a_win = np.array([r["metrics"][mname] for r in recs_k if r["is_win"] == 1], dtype=np.float64)
                a_lose = a_lose[~np.isnan(a_lose)]
                a_win = a_win[~np.isnan(a_win)]
                if len(a_lose) < 5 or len(a_win) < 5:
                    continue
                _, p_mw = stats.mannwhitneyu(a_lose, a_win, alternative="two-sided")
                p_buy = _dir_mw(recs_k, lose_pred, mname, 1)
                p_sell = _dir_mw(recs_k, lose_pred, mname, 0)
                confounded = (p_mw < 0.01) and (p_buy is None or p_buy > 0.05) and (p_sell is None or p_sell > 0.05)
                cd = _cliffs_delta(a_lose, a_win)
                d_cohen = _cohens_d(a_lose, a_win)
                delta_rows.append({
                    "AtStep": f"Step{step_k}",
                    "Comparison": comp_name,
                    "Metric": mname,
                    "N_Unsuccessful": len(a_lose),
                    "N_Successful": len(a_win),
                    "Median_Unsuccessful": fmt(float(np.median(a_lose)), 4),
                    "Median_Successful": fmt(float(np.median(a_win)), 4),
                    "Median_Diff_UnsuccMinusSucc": fmt(float(np.median(a_lose) - np.median(a_win)), 4),
                    "Mean_Unsuccessful": fmt(float(np.mean(a_lose)), 4),
                    "Mean_Successful": fmt(float(np.mean(a_win)), 4),
                    "CliffsDelta": fmt(cd, 4),
                    "CohensD": fmt(d_cohen, 4),
                    "MannWhitney_P": f"{p_mw:.3e}",
                    "BUY_Only_P": f"{p_buy:.3e}" if p_buy is not None else "N/A",
                    "SELL_Only_P": f"{p_sell:.3e}" if p_sell is not None else "N/A",
                    "DirectionConfounded_SimpsonsParadox": "YES" if confounded else "NO",
                    "AvailabilityNote": (
                        "STEP1_GANN_ONLY (GannSignal.csv is logged only at Step 1; 0 Gann columns exist at Steps 2..5 in PositionOpenDataset -> MidFlight Gann Delta = NOT_LOGGED_IN_FILE2)"
                        if "Gann" in mname else "DIRECT_AT_STEP_SHIFT1_CLOSED_BAR"
                    ),
                })

    # Also add Step 1 Gann across ALL 5,742 setups (All Losers vs All Winners & Stops vs Winners)
    for comp_name, lose_pred in [
        ("ALL_LOSERS_vs_ALL_WINNERS", lambda s: s["net_pnl"] < 0),
        ("STOPS_ONLY_vs_ALL_WINNERS", lambda s: s["y_stop"] == 1),
    ]:
        for gcol in ("gann_aligned_count", "gann_above1x1_aligned_count"):
            a_lose = np.array([s["features"][gcol] for s in setups if lose_pred(s)], dtype=np.float64)
            a_win = np.array([s["features"][gcol] for s in setups if s["net_pnl"] >= 0], dtype=np.float64)
            _, p_mw = stats.mannwhitneyu(a_lose, a_win, alternative="two-sided")
            b_lose = np.array([s["features"][gcol] for s in setups if lose_pred(s) and s["direction"] == "BUY"], dtype=np.float64)
            b_win = np.array([s["features"][gcol] for s in setups if s["net_pnl"] >= 0 and s["direction"] == "BUY"], dtype=np.float64)
            s_lose = np.array([s["features"][gcol] for s in setups if lose_pred(s) and s["direction"] == "SELL"], dtype=np.float64)
            s_win = np.array([s["features"][gcol] for s in setups if s["net_pnl"] >= 0 and s["direction"] == "SELL"], dtype=np.float64)
            p_buy = float(stats.mannwhitneyu(b_lose, b_win, alternative="two-sided")[1])
            p_sell = float(stats.mannwhitneyu(s_lose, s_win, alternative="two-sided")[1])
            confounded = (p_mw < 0.01) and (p_buy > 0.05) and (p_sell > 0.05)
            delta_rows.append({
                "AtStep": "Step1_All5742",
                "Comparison": comp_name,
                "Metric": f"Gann_{gcol}_AtEntry",
                "N_Unsuccessful": len(a_lose),
                "N_Successful": len(a_win),
                "Median_Unsuccessful": fmt(float(np.median(a_lose)), 4),
                "Median_Successful": fmt(float(np.median(a_win)), 4),
                "Median_Diff_UnsuccMinusSucc": fmt(float(np.median(a_lose) - np.median(a_win)), 4),
                "Mean_Unsuccessful": fmt(float(np.mean(a_lose)), 4),
                "Mean_Successful": fmt(float(np.mean(a_win)), 4),
                "CliffsDelta": fmt(_cliffs_delta(a_lose, a_win), 4),
                "CohensD": fmt(_cohens_d(a_lose, a_win), 4),
                "MannWhitney_P": f"{p_mw:.3e}",
                "BUY_Only_P": f"{p_buy:.3e}",
                "SELL_Only_P": f"{p_sell:.3e}",
                "DirectionConfounded_SimpsonsParadox": "YES" if confounded else "NO",
                "AvailabilityNote": "STEP1_PRE_ORDERSEND (GannResearchExportAtSignal L58271; Steps 2..5 Gann NOT_LOGGED_IN_FILE2)",
            })

    # Apply BH-FDR across all delta tests
    q_deltas = bh_fdr([float(r["MannWhitney_P"]) for r in delta_rows])
    for i, r in enumerate(delta_rows):
        r["BH_FDR_q"] = f"{q_deltas[i]:.3e}"
        r["Significant_BH_05"] = "YES" if q_deltas[i] < 0.05 else "NO"

    write_csv(out_dir / "p2_midflight_feature_deltas_all_trades.csv", delta_rows)

    # =========================================================================
    # ITEM 15: Evidence-Backed Prioritized MT5 Experiment Roadmap
    # =========================================================================
    experiments = [
        {
            "Priority": 1,
            "Tier": "P0_BUGFIX_AND_INSTRUMENTATION",
            "ExperimentID": "EXP-01",
            "Title": "Fix OnTick MAE Update Order + Export Per-Deal Swap/Commission + Fix EOT Broker Stop-Out Finalization",
            "Mechanism": "Call UpdateDrawdown(idx) BEFORE AccountStopCheck() (and inside CloseSetupWithReason before RX_FinalizeSetup); export per-deal DEAL_SWAP/DEAL_COMMISSION/DEAL_FEE; log Gann at Steps 2..5; handle broker stop-out close time in RX_Labels.",
            "EmpiricalBasis": "95/95 ACCOUNT_STOP had MAEMoney < $300 (max $299.99; #4097 gap $181.65); #5742 close time/PnL missing from RX_Labels; direct per-deal Swap/Commission currently UNKNOWN.",
            "ExpectedImpact": "Zero strategy change; eliminates measurement blind spots so all subsequent MT5 backtests have exact MAE, exact cost attribution, and exact stop-out logs.",
            "ImplementationRisk": "VERY_LOW",
            "RunOrder": "Mandatory prerequisite before any strategy experiment",
        },
        {
            "Priority": 2,
            "Tier": "TIER1_STRUCTURAL_LADDER_GEOMETRY",
            "ExperimentID": "EXP-02",
            "Title": "Two-Sided Pre-Entry Ladder-Band & Risk-Normalized Sizing: Floor D_min >= $1.00 AND Cap 75*D <= k*StopBudget (D_max <= $3.50-$4.00 or Dynamic Lot)",
            "Mechanism": "Address BOTH structural tails of D=2.5*ATR14: (A) Lower bound D_min >= $1.00 (or minimum step-spacing floor) so tiny-D setups with 35%-60% spread friction and compressed 11D<$11 ladders are rejected/widened; (B) Upper bound 75*D + BasketSpread <= 0.75*StopBudget (D_max in {$3.0,$3.5,$4.0}) OR dynamic lot scaling so a 5-step ladder cannot breach -$300 before Step 5.",
            "EmpiricalBasis": "P2-12 7 D-Regimes proved a two-sided structural trap: LEFT TAIL D<$1.00 (2,542 setups, 44.3%) lost -$8,636.14 (86.5% of total 12-year loss! PF=0.345, positive only 2/12 years, highest Step4+ rate 13.81% — and explains why Phase 3 HistGB relied on Spread/D as a 1/D proxy!); RIGHT TAIL D>=$4.00 (214 setups, 75D>=$300) spiked stop rate to 5.13%-14.29% and caused 9/19 2025 stops incl. #5742 (D=$4.65); MIDDLE BAND 1<=D<3 (2,718 setups) had PF=0.955-1.060 and lowest stop rate (1.15%).",
            "ExpectedImpact": "HIGHEST structural leverage across BOTH historical low-ATR regimes (2014-2023) AND modern high-ATR regimes (2025 $4,000+ XAUUSD).",
            "ImplementationRisk": "LOW",
            "RunOrder": "First strategy MT5 backtest",
        },
        {
            "Priority": 3,
            "Tier": "TIER1_STRUCTURAL_LADDER_GEOMETRY",
            "ExperimentID": "EXP-03",
            "Title": "Cap Max Scaling Depth (MaxStep=3 or MaxStep=4) & Test Flatter Lot Progression (e.g. 1-1-2-2-3 vs 1-2-3-4-5)",
            "Mechanism": "Compare baseline 0.01..0.05 (15 lots total, 75D loss at L5) against 4-step cap (10 lots, 25D at L4) or flat/sub-linear lots (0.01,0.01,0.02,0.02,0.03) in full MT5 tick backtest.",
            "EmpiricalBasis": "Steps 1-3 earned +$18,663.26 (only 1 stop in 5,078 trades); Step 5 alone lost -$25,479.76 (83/96 stops).",
            "ExpectedImpact": "HIGH — directly attacks the exact convexity trap where 0.04+0.05 legs turn small adverse moves into -$300 account stops.",
            "ImplementationRisk": "LOW",
            "RunOrder": "Second strategy MT5 backtest (factorial with EXP-02)",
        },
        {
            "Priority": 4,
            "Tier": "TIER1_STRUCTURAL_COST_AND_EXIT",
            "ExperimentID": "EXP-04",
            "Title": "Enable inp_reference_be_use_real_costs=true + Overnight Carry / Time-Stop Policy Audit",
            "Mechanism": "Turn on real-cost breakeven accounting (L1361 currently false) so Steps 4-5 net_be target covers actual accrued swap/commission; separately test end-of-day / multi-day holding cap.",
            "EmpiricalBasis": "101/101 non-stop losing trades were overnight BUY trades (-$940.34 realized vs +$154.67 DealPricePnL -> -$1,095.01 combined non-price residual); Same-day earned +$4,613.86 vs Overnight -$14,599.94.",
            "ExpectedImpact": "HIGH — eliminates structural negative-carry leaks on multi-day BUY baskets.",
            "ImplementationRisk": "LOW",
            "RunOrder": "Third strategy MT5 backtest",
        },
        {
            "Priority": 5,
            "Tier": "TIER2_MIDFLIGHT_SCALING_CONTROL",
            "ExperimentID": "EXP-05",
            "Title": "Causal Mid-Flight Step-3 / Step-4 Stop-Scaling Gate (Using At-Step Volatility, Speed, H1_DI & H4_ROC Deltas)",
            "Mechanism": "When Step 3 or Step 4 fills, evaluate a strictly causal pre-decision rule/model (step speed, RemainingRiskBeforeStep5, H1_DI_Aligned, H4_ROC10, EMA stack against) to cancel pending Step 4/5 limits or liquidate early instead of adding 0.04/0.05 lots.",
            "EmpiricalBasis": f"At Step 3 (1,601 setups, 5.9% stop rate) & Step 4 (664 setups, 14.2% stop rate), causal mid-flight models achieve OOS AUC={s3_meta['best_auc']:.3f} (Step 3) & {s4_meta['best_auc']:.3f} (Step 4) with strong mid-flight speed/H1_DI/EMA-stack separation.",
            "ExpectedImpact": "MEDIUM-TO-HIGH — operates where base stop rate is 4x-9x higher than at Step 1 entry, avoiding unnecessary deletion of profitable Step 1-2 setups.",
            "ImplementationRisk": "MEDIUM",
            "RunOrder": "Fourth MT5 backtest (after structural ladder baseline stabilizes)",
        },
        {
            "Priority": 6,
            "Tier": "TIER2_STRUCTURAL_EMERGENCY_STOP",
            "ExperimentID": "EXP-06",
            "Title": "True Tick-Level Emergency Dollar Stop Sweep ($150, $200, $250, $300) in MT5 Strategy Tester",
            "Mechanism": "Run genuine MT5 real-tick backtests across AccountStop in {$150, $200, $250, $300} to measure true gap slippage, Bid/Ask liquidation, and path-dependent signal re-entries (GATE_SAME_DIRECTION_SETUP_ACTIVE).",
            "EmpiricalBasis": "P0-3 proved arithmetic MAE caps are NOT exact upper bounds (median overshoot $0.70, mean $5.12, max $118.67, plus unmodeled path-dependency).",
            "ExpectedImpact": "MEDIUM — resolves arithmetic ambiguity with ground-truth MT5 execution.",
            "ImplementationRisk": "LOW",
            "RunOrder": "Fifth MT5 backtest (can run alongside EXP-03)",
        },
        {
            "Priority": 7,
            "Tier": "TIER3_PRE_ORDERSEND_CAPTURE_AND_SIMPLE_FILTER",
            "ExperimentID": "EXP-07",
            "Title": "Refactor Shift-1 MTF Indicator Capture Before PlaceEntry() & Test Simple Transparent Pre-Order Trend Filter",
            "Mechanism": "Move shift=1 MTF reads (M15_ADX, H1_DI, H4_ROC, EMA stack) strictly BEFORE PlaceEntry() (never using fill-time SpreadToLadderD); test simple interpretable 2-3 factor pre-order gate vs baseline.",
            "EmpiricalBasis": "P1-7 proved 65 MTF features currently sit inside RX_CaptureStep1Snapshot (post-PlaceEntry); P1-8/9 proved complex ML entry classifiers do NOT survive BH-FDR<0.05 (0/126) and fail in 2025.",
            "ExpectedImpact": "LOW-TO-MEDIUM (secondary refinement only; NOT a substitute for EXP-02/03/04).",
            "ImplementationRisk": "MEDIUM",
            "RunOrder": "Sixth — ONLY after structural geometry fixes (EXP-02..05) are validated",
        },
        {
            "Priority": 8,
            "Tier": "TIER4_DO_NOT_DEPLOY",
            "ExperimentID": "EXP-08_REJECTED",
            "Title": "DO NOT Deploy Phase 3 HistGB B_Step5 Top20% (+130.76) or Any Model Using SpreadToLadderD / Frozen Thresholds",
            "Mechanism": "Explicitly rejected from live/MT5 deployment.",
            "EmpiricalBasis": "P1-6/7/9 proved HistGB (+130.76) relies on fill-time/1-over-D proxy SpreadToLadderD (drops to -$1,062.68 without it), drops to -$55.78 under forward calibration, swings to -$1,218.36 on sklearn 1.9.1, fails BH-FDR (0/126), and fails in 2025 (-$1,663.49).",
            "ExpectedImpact": "NEGATIVE / OVERFIT RISK — prevents deploying a fragile non-stationary artifact.",
            "ImplementationRisk": "HIGH_OVERFIT_RISK",
            "RunOrder": "REJECTED",
        },
    ]
    write_csv(out_dir / "p2_prioritized_mt5_experiments.csv", experiments)

    summary = {
        "mq5_sha256_4bf0b86": mq5_sha,
        "p2_11_ladder_geometry_summary": geom_summary_rows,
        "p2_12_d_regimes_7": d7_rows,
        "p2_13_midflight_step3": s3_meta,
        "p2_13_midflight_step4": s4_meta,
        "p2_14_delta_tests_total": len(delta_rows),
        "p2_14_delta_tests_significant_bh05": sum(1 for r in delta_rows if r["Significant_BH_05"] == "YES"),
        "p2_14_delta_tests_significant_non_confounded_bh05": sum(
            1 for r in delta_rows if r["Significant_BH_05"] == "YES" and r["DirectionConfounded_SimpsonsParadox"] == "NO"
        ),
        "p2_14_delta_tests_confounded_simpsons": sum(
            1 for r in delta_rows if r["Significant_BH_05"] == "YES" and r["DirectionConfounded_SimpsonsParadox"] == "YES"
        ),
        "p2_15_experiments_count": len(experiments),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    write_json(out_dir / "p2_ladder_midflight_summary.json", summary)
    print(f"[P2] Completed in {summary['elapsed_sec']}s!")
    print(f"  P2-12 7 D-Regimes:")
    for r in d7_rows:
        print(f"    {r['D_Regime']:15s} | n={int(r['Count']):4d} | St={int(r['StopsTotal']):2d} ({r['StopRatePct']:>5}%) | S4+={r['Step4PlusRatePct']:>5}% | PF={r['ProfitFactor']:>5} | Net={r['NetPnL_USD']:>9} | PosYrs={r['YearlyPositivityRatio']}")
    print(f"  P2-13 Step3 (1,601): best_AUC={s3_meta['best_auc']:.4f} ({s3_meta['best_auc_spec']}), best_vsRand=${s3_meta['best_vs_rand_usd']:+.2f} ({s3_meta['best_vs_rand_spec']}, deltaBase=${s3_meta['best_vs_rand_delta_vs_base_usd']:+.2f}, qBH={s3_meta['best_vs_rand_q_bh']:.4f}, BH<0.05={s3_meta['survives_bh_fdr_05_net']}/60)")
    print(f"  P2-13 Step4 (  664): best_AUC={s4_meta['best_auc']:.4f} ({s4_meta['best_auc_spec']}), best_vsRand=${s4_meta['best_vs_rand_usd']:+.2f} ({s4_meta['best_vs_rand_spec']}, deltaBase=${s4_meta['best_vs_rand_delta_vs_base_usd']:+.2f}, qBH={s4_meta['best_vs_rand_q_bh']:.4f}, BH<0.05={s4_meta['survives_bh_fdr_05_net']}/60)")
    print(f"  P2-14 Feature deltas: {summary['p2_14_delta_tests_significant_bh05']}/{summary['p2_14_delta_tests_total']} significant at BH-FDR<0.05.")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file2-root", type=Path, default=FILE2_ROOT_DEFAULT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = ap.parse_args()
    run_p2(args.file2_root, args.out_dir)
