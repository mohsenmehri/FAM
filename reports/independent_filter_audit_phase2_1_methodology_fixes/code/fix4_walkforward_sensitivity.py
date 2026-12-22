#!/usr/bin/env python3
"""Fix 6: Walk-Forward Sensitivity to Top-K Shortlist Size, Train/Validation Window Design,
Drawdown Ordering Fix (OpenTime vs CloseTime vs Overlap), and Objective Function.

Generates:
  - 06_walkforward_topk_window_sensitivity.csv
"""
from __future__ import annotations

import pathlib
from typing import Callable, Dict, List, Tuple

import numpy as np
import pandas as pd

from fix_common import (
    closed_max_dd_closetime,
    closed_max_dd_legacy_opentime,
    compute_overlap_aware_drawdown,
    eval_filter_metrics,
)
from mod4_walkforward_stats import build_preregistered_49_rules  # noqa: E402


def _dd_value(sub: pd.DataFrame, dd_mode: str) -> float:
    if len(sub) == 0:
        return 0.0
    if dd_mode == "Legacy_OpenTime":
        return closed_max_dd_legacy_opentime(sub)
    if dd_mode == "Fixed_CloseTime":
        return closed_max_dd_closetime(sub)[0]
    if dd_mode == "Fixed_OverlapEventDriven":
        return compute_overlap_aware_drawdown(sub)["Fixed_EventDriven_OpenClose_FloatingDD_USD"]
    raise ValueError(f"Unknown dd_mode={dd_mode}")


def _rank_train(
    df: pd.DataFrame,
    tr_idx: pd.Series,
    rules49: List[Tuple[str, pd.Series]],
    dd_mode: str,
    obj_mode: str,
    min_frac: float = 0.12,
    min_abs: int = 50,
) -> List[Tuple[float, str, pd.Series]]:
    tr_n = int(tr_idx.sum())
    base_s4 = float(df.loc[tr_idx, "IsStep4"].mean())
    base_st = float(df.loc[tr_idx, "IsStop"].mean())
    scored = []
    for rname, rmask in rules49:
        m = tr_idx & rmask
        n = int(m.sum())
        if n < max(min_abs, int(min_frac * tr_n)):
            continue
        sub = df.loc[m]
        s4 = float(sub["IsStep4"].mean())
        st = float(sub["IsStop"].mean())
        if obj_mode == "ObjA_Composite_NetDD_S4":
            net = float(sub["NetPnL_True"].sum())
            dd = max(150.0, _dd_value(sub, dd_mode))
            sc = (net / dd) + 10.0 * (base_s4 - s4)
        else:
            # ObjB: Pure risk-minimization (ZERO profit-chasing: S4 reduction + 3x Stop reduction)
            sc = (base_s4 - s4) + 3.0 * (base_st - st)
        scored.append((sc, rname, rmask))
    scored.sort(key=lambda z: z[0], reverse=True)
    return scored


def _pick_val(
    df: pd.DataFrame,
    val_idx: pd.Series,
    finalists: List[Tuple[float, str, pd.Series]],
    dd_mode: str,
    obj_mode: str,
    min_val_n: int = 20,
) -> Tuple[str, pd.Series]:
    if len(finalists) == 1:
        return finalists[0][1], finalists[0][2]
    base_s4 = float(df.loc[val_idx, "IsStep4"].mean())
    base_st = float(df.loc[val_idx, "IsStop"].mean())
    best = None
    for _, rname, rmask in finalists:
        m = val_idx & rmask
        if int(m.sum()) < min_val_n:
            continue
        sub = df.loc[m]
        s4 = float(sub["IsStep4"].mean())
        st = float(sub["IsStop"].mean())
        if obj_mode == "ObjA_Composite_NetDD_S4":
            net = float(sub["NetPnL_True"].sum())
            dd = max(150.0, _dd_value(sub, dd_mode))
            sc = (net / dd) + 5.0 * (base_s4 - s4)
        else:
            sc = (base_s4 - s4) + 3.0 * (base_st - st)
        if best is None or sc > best[0]:
            best = (sc, rname, rmask)
    if best is None:
        return finalists[0][1], finalists[0][2]
    return best[1], best[2]


def _eval_rolling_config(
    df: pd.DataFrame,
    rules49: List[Tuple[str, pd.Series]],
    win_name: str,
    win_fn: Callable[[int], Tuple[int, int, int, int]],
    top_k: int,
    dd_mode: str,
    obj_mode: str,
) -> Dict[str, object]:
    oos_mask = pd.Series(False, index=df.index)
    chosen_by_year = []
    top8_sets: List[set] = []
    for Y in range(2019, 2026):
        tr0, tr1, v0, v1 = win_fn(Y)
        tr_idx = (df["Year"] >= tr0) & (df["Year"] <= tr1)
        val_idx = (df["Year"] >= v0) & (df["Year"] <= v1)
        te_idx = df["Year"] == Y
        ranked = _rank_train(df, tr_idx, rules49, dd_mode=dd_mode, obj_mode=obj_mode, min_frac=0.12, min_abs=50)
        if top_k == 8:
            top8_sets.append({r[1] for r in ranked[:8]})
        finalists = ranked[:top_k]
        cname, cmask = _pick_val(df, val_idx, finalists, dd_mode=dd_mode, obj_mode=obj_mode, min_val_n=15)
        oos_mask.loc[te_idx] = cmask.loc[te_idx]
        chosen_by_year.append(cname)

    # Evaluate pooled 2019-2025, 2019-2024, and 2025
    sub_all = df[(df["Year"] >= 2019) & oos_mask]
    sub_pre25 = df[(df["Year"] >= 2019) & (df["Year"] <= 2024) & oos_mask]
    sub_25 = df[(df["Year"] == 2025) & oos_mask]

    met_all = eval_filter_metrics(sub_all)
    met_pre25 = eval_filter_metrics(sub_pre25)
    met_25 = eval_filter_metrics(sub_25)
    dd_all = compute_overlap_aware_drawdown(sub_all) if len(sub_all) > 0 else {}

    switches = sum(1 for a, b in zip(chosen_by_year[:-1], chosen_by_year[1:]) if a != b)
    fb_cnt = sum(1 for c in chosen_by_year if c == "FilterB_D[1,3)&(RSI10|H1>0)&Lag0")
    jaccard_adj = np.nan
    if len(top8_sets) >= 2:
        jacs = [len(a & b) / max(1, len(a | b)) for a, b in zip(top8_sets[:-1], top8_sets[1:])]
        jaccard_adj = round(float(np.mean(jacs)), 3)

    return {
        "Section": "Rolling_3Way_2019_2025",
        "WindowDesign": win_name,
        "Objective": obj_mode,
        "DD_Mode_In_Selection": dd_mode,
        "TopK": top_k,
        "TestSpan": "2019-2025",
        "N": met_all["N"],
        "S4Pct": met_all["S4Pct"],
        "S5Pct": met_all["S5Pct"],
        "Stop": met_all["Stop"],
        "StopPct": met_all["StopPct"],
        "PF": met_all["PF"],
        "NetUSD": met_all["NetUSD"],
        "OOS_Pre25_NetUSD": met_pre25["NetUSD"],
        "OOS_2025_NetUSD": met_25["NetUSD"],
        "OOS_2025_Stops": met_25["Stop"],
        "OOS_CloseTime_MaxDD_USD": dd_all.get("Fixed_CloseTime_ClosedDD_USD", np.nan),
        "OOS_EventDriven_FloatingDD_USD": dd_all.get("Fixed_EventDriven_OpenClose_FloatingDD_USD", np.nan),
        "UniqueRulesChosen": len(set(chosen_by_year)),
        "YearToYearRuleSwitches": switches,
        "FilterB_Selected_YearsOrFlag": fb_cnt,
        "Top8_MeanAdjJaccard": jaccard_adj,
        "ChosenRulesDetail": " | ".join(f"{2019+i}:{c}" for i, c in enumerate(chosen_by_year)),
    }


def _eval_macro_config(
    df: pd.DataFrame,
    rules49: List[Tuple[str, pd.Series]],
    split_name: str,
    tr_span: Tuple[int, int],
    val_span: Tuple[int, int],
    te_span: Tuple[int, int],
    top_k: int,
    dd_mode: str,
    obj_mode: str,
) -> Dict[str, object]:
    tr_idx = (df["Year"] >= tr_span[0]) & (df["Year"] <= tr_span[1])
    val_idx = (df["Year"] >= val_span[0]) & (df["Year"] <= val_span[1])
    te_idx = (df["Year"] >= te_span[0]) & (df["Year"] <= te_span[1])

    ranked = _rank_train(df, tr_idx, rules49, dd_mode=dd_mode, obj_mode=obj_mode, min_frac=0.10, min_abs=100)
    finalists = ranked[:top_k]
    cname, cmask = _pick_val(df, val_idx, finalists, dd_mode=dd_mode, obj_mode=obj_mode, min_val_n=40)

    sub_te = df[te_idx & cmask]
    sub_pre25 = df[te_idx & (df["Year"] <= 2024) & cmask]
    sub_25 = df[te_idx & (df["Year"] == 2025) & cmask]

    met_te = eval_filter_metrics(sub_te)
    met_pre25 = eval_filter_metrics(sub_pre25)
    met_25 = eval_filter_metrics(sub_25)
    dd_te = compute_overlap_aware_drawdown(sub_te) if len(sub_te) > 0 else {}

    top8_names = [r[1] for r in ranked[:8]]
    fb_in_top8 = int("FilterB_D[1,3)&(RSI10|H1>0)&Lag0" in top8_names)
    fb_rank = next((i + 1 for i, r in enumerate(ranked) if r[1] == "FilterB_D[1,3)&(RSI10|H1>0)&Lag0"), -1)

    return {
        "Section": "FixedMacro_3Way",
        "WindowDesign": split_name,
        "Objective": obj_mode,
        "DD_Mode_In_Selection": dd_mode,
        "TopK": top_k,
        "TestSpan": f"{te_span[0]}-{te_span[1]}",
        "N": met_te["N"],
        "S4Pct": met_te["S4Pct"],
        "S5Pct": met_te["S5Pct"],
        "Stop": met_te["Stop"],
        "StopPct": met_te["StopPct"],
        "PF": met_te["PF"],
        "NetUSD": met_te["NetUSD"],
        "OOS_Pre25_NetUSD": met_pre25["NetUSD"],
        "OOS_2025_NetUSD": met_25["NetUSD"],
        "OOS_2025_Stops": met_25["Stop"],
        "OOS_CloseTime_MaxDD_USD": dd_te.get("Fixed_CloseTime_ClosedDD_USD", np.nan),
        "OOS_EventDriven_FloatingDD_USD": dd_te.get("Fixed_EventDriven_OpenClose_FloatingDD_USD", np.nan),
        "UniqueRulesChosen": 1,
        "YearToYearRuleSwitches": 0,
        "FilterB_Selected_YearsOrFlag": int(cname == "FilterB_D[1,3)&(RSI10|H1>0)&Lag0"),
        "Top8_MeanAdjJaccard": float(fb_rank),  # For FixedMacro rows: stores exact Train rank of Filter B (1..49)
        "ChosenRulesDetail": f"Winner={cname} | FilterB_TrainRank={fb_rank} (InTop8={fb_in_top8})",
    }


def run_walkforward_sensitivity(df: pd.DataFrame, out_dir: pathlib.Path) -> pd.DataFrame:
    rules49 = build_preregistered_49_rules(df)
    rows = []

    # Rolling window functions returning (train_start, train_end, val_start, val_end) for test year Y in 2019..2025
    rolling_windows: List[Tuple[str, Callable[[int], Tuple[int, int, int, int]]]] = [
        ("Expanding_Val1Y", lambda Y: (2014, Y - 2, Y - 1, Y - 1)),
        ("Expanding_Val2Y_Phase2Base", lambda Y: (2014, Y - 3, Y - 2, Y - 1)),
        ("Expanding_Val3Y", lambda Y: (2014, max(2015, Y - 4), max(2016, Y - 3), Y - 1)),
        ("Sliding3Y_Val1Y", lambda Y: (max(2014, Y - 4), Y - 2, Y - 1, Y - 1)),
        ("Sliding3Y_Val2Y", lambda Y: (max(2014, Y - 5), Y - 3, Y - 2, Y - 1)),
        ("Sliding4Y_Val2Y", lambda Y: (max(2014, Y - 6), Y - 3, Y - 2, Y - 1)),
    ]

    macro_splits = [
        ("Tr14_17_Val18_20_Te21_25", (2014, 2017), (2018, 2020), (2021, 2025)),
        ("Tr14_18_Val19_20_Te21_25", (2014, 2018), (2019, 2020), (2021, 2025)),
        ("Tr14_18_Val19_21_Te22_25_Phase2Base", (2014, 2018), (2019, 2021), (2022, 2025)),
        ("Tr14_19_Val20_21_Te22_25", (2014, 2019), (2020, 2021), (2022, 2025)),
        ("Tr14_19_Val20_22_Te23_25", (2014, 2019), (2020, 2022), (2023, 2025)),
        ("Tr14_20_Val21_22_Te23_25", (2014, 2020), (2021, 2022), (2023, 2025)),
    ]

    # 1. Direct DD Fix Impact on Phase 2 baseline splits (Legacy_OpenTime vs Fixed_CloseTime vs Fixed_OverlapEventDriven)
    for dd_m in ["Legacy_OpenTime", "Fixed_CloseTime", "Fixed_OverlapEventDriven"]:
        r_roll = _eval_rolling_config(
            df, rules49, "Expanding_Val2Y_Phase2Base",
            lambda Y: (2014, Y - 3, Y - 2, Y - 1),
            top_k=8, dd_mode=dd_m, obj_mode="ObjA_Composite_NetDD_S4",
        )
        r_roll["Section"] = "DD_Fix_DirectImpact_Rolling"
        rows.append(r_roll)

        r_mac = _eval_macro_config(
            df, rules49, "Tr14_18_Val19_21_Te22_25_Phase2Base",
            (2014, 2018), (2019, 2021), (2022, 2025),
            top_k=8, dd_mode=dd_m, obj_mode="ObjA_Composite_NetDD_S4",
        )
        r_mac["Section"] = "DD_Fix_DirectImpact_FixedMacro"
        rows.append(r_mac)

    # 2. Full Top-K x Rolling Window Sensitivity Grid (using FIXED CloseTime DD)
    k_grid = [1, 3, 5, 8, 12, 20, 49]
    for wname, wfn in rolling_windows:
        for K in k_grid:
            rows.append(_eval_rolling_config(
                df, rules49, wname, wfn, top_k=K,
                dd_mode="Fixed_CloseTime", obj_mode="ObjA_Composite_NetDD_S4",
            ))
        # Also test Pure Risk objective at K=3, 5, 8, 12 for comparison
        for K in [3, 5, 8, 12]:
            rows.append(_eval_rolling_config(
                df, rules49, wname, wfn, top_k=K,
                dd_mode="Fixed_CloseTime", obj_mode="ObjB_PureRisk_MinS4_MinStop",
            ))

    # 3. Full Top-K x Fixed Macro Split Sensitivity Grid (using FIXED CloseTime DD)
    for sname, tr_s, val_s, te_s in macro_splits:
        for K in k_grid:
            rows.append(_eval_macro_config(
                df, rules49, sname, tr_s, val_s, te_s, top_k=K,
                dd_mode="Fixed_CloseTime", obj_mode="ObjA_Composite_NetDD_S4",
            ))
        for K in [3, 5, 8, 12]:
            rows.append(_eval_macro_config(
                df, rules49, sname, tr_s, val_s, te_s, top_k=K,
                dd_mode="Fixed_CloseTime", obj_mode="ObjB_PureRisk_MinS4_MinStop",
            ))

    res = pd.DataFrame(rows)
    res.to_csv(out_dir / "06_walkforward_topk_window_sensitivity.csv", index=False)
    return res
