#!/usr/bin/env python3
"""
FAM Stage 5 & 6 — Script 03: Independent/Interaction Causal Analysis (R1/R2 & R3/R4),
Pre-Entry Rescue Mechanism Screening, Adaptive Hybrid Filter Discovery (Conservative,
Balanced, High Retention, 70%/80%/90% Feasibility), T01 RSI-Rejected Structural Audit
(ZERO fabricated outcomes), and Multi-Objective Pareto Frontier.

Deliverables produced:
  - FAM_Adaptive_Hybrid_Filter_Candidates.csv
  - FAM_Pareto_Frontier.csv
  - results/03a_real_mt5_causal_effects_m30slope_dbps.csv
  - results/03b_clause_interaction_logistic_analysis.csv
  - results/03c_preentry_rescue_feature_screening_b1_b2.csv
  - results/03d_retention_targets_70_80_90_feasibility.csv
  - results/03e_t01_rsi_rejected_structural_audit.csv
"""
from __future__ import annotations

import math
import pathlib
import sys
from typing import Any, Callable, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = pathlib.Path("/home/user/FAM")
RAW_ROOT = pathlib.Path("/tmp/fam_s56_raw")
CACHE_DIR = RAW_ROOT / "cache"
OUT_ROOT = REPO_ROOT / "FAM_Stage5_6_Adaptive_Hybrid_Research"
RES_DIR = OUT_ROOT / "results"


def build_preentry_features(df: pd.DataFrame) -> pd.DataFrame:
    """Construct STRICTLY pre-entry direction-aligned features (zero look-ahead)."""
    d = df.copy()
    is_b = d["Direction"].astype(str).str.upper() == "BUY"
    tfs = ["M1", "M5", "M15", "M30", "H1", "H4"]
    for tf in tfs:
        d[f"{tf}_ADX_Ag"] = np.where(
            is_b,
            np.where(d[f"{tf}_DIMinus"] > d[f"{tf}_DIPlus"], d[f"{tf}_ADX"], 0.0),
            np.where(d[f"{tf}_DIPlus"] > d[f"{tf}_DIMinus"], d[f"{tf}_ADX"], 0.0),
        )
        d[f"{tf}_DI_With"] = np.where(
            is_b, (d[f"{tf}_DIPlus"] >= d[f"{tf}_DIMinus"]).astype(int), (d[f"{tf}_DIMinus"] >= d[f"{tf}_DIPlus"]).astype(int)
        )
        d[f"{tf}_DI_AgSpread"] = np.where(is_b, d[f"{tf}_DIMinus"] - d[f"{tf}_DIPlus"], d[f"{tf}_DIPlus"] - d[f"{tf}_DIMinus"])
        d[f"{tf}_EMA20Slope_Ag"] = np.where(is_b, -d[f"{tf}_EMA20Slope5ATR"], d[f"{tf}_EMA20Slope5ATR"])
        d[f"{tf}_EMA200Dist_Ag"] = np.where(is_b, -d[f"{tf}_EMA200DistATR"], d[f"{tf}_EMA200DistATR"])
        # Exact full-ordered EMA stack against trade: BUY against = E200>E100>E50>E20; SELL against = E20>E50>E100>E200
        eo = d[f"{tf}_EMAOrder"].astype(str).str.strip()
        d[f"{tf}_FullStack_Ag"] = np.where(is_b, (eo == "E200>E100>E50>E20").astype(int), (eo == "E20>E50>E100>E200").astype(int))
        # Price position against all 4 EMAs (20,50,100,200) using pre-entry S4_PreEntry_RefPrice (strictly pre-entry!)
        ref_p = pd.to_numeric(d["S4_PreEntry_RefPrice"], errors="coerce")
        ag_cnt = np.zeros(len(d), dtype=int)
        for p in (20, 50, 100, 200):
            ag_cnt += np.where(is_b, (ref_p < d[f"{tf}_EMA{p}"]).astype(int), (ref_p > d[f"{tf}_EMA{p}"]).astype(int))
        d[f"{tf}_EMAs_Ag4"] = ag_cnt
        d[f"{tf}_PriceAgEMA200"] = np.where(is_b, (ref_p < d[f"{tf}_EMA200"]).astype(int), (ref_p > d[f"{tf}_EMA200"]).astype(int))

    d["Total_EMAs_Ag24"] = sum(d[f"{tf}_EMAs_Ag4"] for tf in tfs)
    d["HTF_EMAs_Ag16"] = sum(d[f"{tf}_EMAs_Ag4"] for tf in ["M15", "M30", "H1", "H4"])
    d["All6_FullStacks_Ag6"] = sum(d[f"{tf}_FullStack_Ag"] for tf in tfs)
    d["HTF_FullStacks_Ag4"] = sum(d[f"{tf}_FullStack_Ag"] for tf in ["M15", "M30", "H1", "H4"])
    d["HTF_PriceAgEMA200_4"] = sum(d[f"{tf}_PriceAgEMA200"] for tf in ["M15", "M30", "H1", "H4"])
    d["Max_HTF_ADX_Ag"] = d[["M15_ADX_Ag", "M30_ADX_Ag", "H1_ADX_Ag", "H4_ADX_Ag"]].max(axis=1)
    d["IsStop"] = (d["FinalEvent"].astype(str).str.upper() == "STOP").astype(int)
    d["IsWin"] = (d["FinalProfit"] > 0.0).astype(int)
    d["IsTP"] = (d["FinalEvent"].astype(str).str.upper() == "TP").astype(int)
    d["IsS4p"] = (d["MaxStep"].astype(int) >= 4).astype(int)
    d["IsS5"] = (d["MaxStep"].astype(int) >= 5).astype(int)
    return d.copy()


def closedt_maxdd(sub: pd.DataFrame) -> float:
    if len(sub) == 0:
        return 0.0
    s = sub.sort_values(["CloseDT", "Batch", "SetupID"], kind="mergesort")
    cum = np.cumsum(s["FinalProfit"].to_numpy(float))
    pk = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return round(float(np.max(pk - cum)), 2)


def est_eqdd(sub: pd.DataFrame) -> float:
    if len(sub) == 0:
        return 0.0
    s = sub.sort_values(["CloseDT", "Batch", "SetupID"], kind="mergesort")
    p = s["FinalProfit"].to_numpy(float)
    mdd = pd.to_numeric(s["MaxDDMoney"], errors="coerce").fillna(0.0).to_numpy(float)
    cum = np.cumsum(p)
    bal_dd = float(np.max(np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:] - cum))
    pre_b = np.concatenate([[0.0], cum[:-1]])
    pk_pre = np.maximum.accumulate(np.concatenate([[0.0], cum]))[:-1]
    return round(float(max(bal_dd, np.max(pk_pre - (pre_b - mdd)))), 2)


def eval_subset(
    r0: pd.DataFrame,
    fs_stop_row: pd.DataFrame,
    cand_id: str,
    family: str,
    name: str,
    epistemic_cat: str,
    n_params: int,
    uses_gann: bool,
    rule_formula: str,
    mask_fn: Callable[[pd.DataFrame], pd.Series],
) -> Dict[str, Any]:
    """Evaluate any filter candidate on R0 realized subset (2,151) + B1/B2 splits + Freed-Slot stop check."""
    m = mask_fn(r0).fillna(False).astype(bool)
    sub = r0.loc[m]
    sub_b1 = sub.loc[sub["Batch"] == "B1"]
    sub_b2 = sub.loc[sub["Batch"] == "B2"]
    r0_h_tot = int(r0["IsWin"].sum())  # 2,084

    n = len(sub)
    wins = int(sub["IsWin"].sum())
    tps = int(sub["IsTP"].sum())
    stops = int(sub["IsStop"].sum())
    s4p = int(sub["IsS4p"].sum())
    s5 = int(sub["IsS5"].sum())
    pnl = sub["FinalProfit"].to_numpy(float)
    net = float(pnl.sum()) if n else 0.0
    gp = float(pnl[pnl > 0].sum()) if n else 0.0
    gl = float(-pnl[pnl < 0].sum()) if n else 0.0
    pf = gp / gl if gl > 0 else 999.0
    exp_u = net / n if n else 0.0

    # Check if the Freed-Slot Stop B1_SIG1861 would pass or be blocked by this filter!
    fs_pass = bool(mask_fn(fs_stop_row).fillna(False).iloc[0])

    # B1 / B2 split stats
    n1, st1, net1 = len(sub_b1), int(sub_b1["IsStop"].sum()), round(float(sub_b1["FinalProfit"].sum()), 2)
    n2, st2, net2 = len(sub_b2), int(sub_b2["IsStop"].sum()), round(float(sub_b2["FinalProfit"].sum()), 2)
    gp1, gl1 = float(sub_b1.loc[sub_b1["FinalProfit"] > 0, "FinalProfit"].sum()), float(-sub_b1.loc[sub_b1["FinalProfit"] < 0, "FinalProfit"].sum())
    gp2, gl2 = float(sub_b2.loc[sub_b2["FinalProfit"] > 0, "FinalProfit"].sum()), float(-sub_b2.loc[sub_b2["FinalProfit"] < 0, "FinalProfit"].sum())
    pf1 = round(gp1 / gl1, 3) if gl1 > 0 else 999.0
    pf2 = round(gp2 / gl2, 3) if gl2 > 0 else 999.0

    # MAE/MFE & Margin
    mae_p95 = round(float(sub["MAEMoney"].quantile(0.95)), 2) if n else 0.0
    mae_mean = round(float(sub["MAEMoney"].mean()), 2) if n else 0.0
    atr_d = pd.to_numeric(sub["ATRDistance"], errors="coerce").replace(0.0, np.nan)
    mae_d_p95 = round(float((pd.to_numeric(sub["MAEPriceFromFirstFill"], errors="coerce") / atr_d).quantile(0.95)), 3) if n else 0.0
    ml_pos = pd.to_numeric(sub["MinAccountMarginLevelPct"], errors="coerce")
    min_ml = round(float(ml_pos[ml_pos > 0].min()), 2) if (ml_pos > 0).any() else np.nan

    bal_dd = closedt_maxdd(sub)
    eq_dd = est_eqdd(sub)
    ret_pct = round(100.0 * wins / r0_h_tot, 2)
    st_rate = round(100.0 * stops / n, 4) if n else 0.0
    s4p_rate = round(100.0 * s4p / n, 3) if n else 0.0
    s5_rate = round(100.0 * s5 / n, 3) if n else 0.0

    return {
        "CandidateID": cand_id,
        "Family": family,
        "Name": name,
        "EpistemicCategory": epistemic_cat,
        "ParamCount_DOF": n_params,
        "UsesGann": int(uses_gann),
        "RuleFormula": rule_formula,
        "R0_Subset_Setups": n,
        "R0_HealthyWins_GT0": wins,
        "R0_HealthyRetention_Pct": ret_pct,
        "Delta_HealthyWins_vs_R1": wins - 1053,
        "R0_TP_Count": tps,
        "R0_Stops_of25": stops,
        "R0_StopsRemoved_of25": 25 - stops,
        "StopRate_Pct": st_rate,
        "FreedSlot_Stop_B1_SIG1861_Blocked": int(not fs_pass),
        "Step4Plus_Count": s4p,
        "Step4Plus_Rate_Pct": s4p_rate,
        "Step5_Count": s5,
        "Step5_Rate_Pct": s5_rate,
        "NetProfit_USD": round(net, 2),
        "Delta_Net_vs_R1_USD": round(net - 2908.99, 2),
        "GrossProfit_USD": round(gp, 2),
        "GrossLoss_USD": round(gl, 2),
        "ProfitFactor": round(pf, 4),
        "Expectancy_USD": round(exp_u, 4),
        "CloseDT_BalMaxDD_USD": bal_dd,
        "Est_SingleSeq_EqDD_USD": eq_dd,
        "Net_to_BalDD_Ratio": round(net / bal_dd, 3) if bal_dd > 0 else 999.0,
        "MAE_USD_Mean": mae_mean,
        "MAE_USD_P95": mae_p95,
        "MAE_in_D_P95": mae_d_p95,
        "MinMarginLevel_R35D_Pct": min_ml,
        "B1_Setups": n1, "B1_Stops": st1, "B1_Net_USD": net1, "B1_PF": pf1,
        "B2_Setups": n2, "B2_Stops": st2, "B2_Net_USD": net2, "B2_PF": pf2,
        "BothHalves_Profitable": int((net1 > 0) and (net2 > 0)),
        "BothHalves_PF_GT_1_5": int((pf1 >= 1.5) and (pf2 >= 1.5)),
    }


def main() -> int:
    RES_DIR.mkdir(parents=True, exist_ok=True)
    r0_raw = pd.read_pickle(CACHE_DIR / "r0_real_enriched.pkl")
    j1 = pd.read_pickle(CACHE_DIR / "joined_R1_M14.pkl")
    mat = pd.read_pickle(CACHE_DIR / "all_signals_matrix.pkl")
    comp = pd.read_csv(RES_DIR / "01d_five_backtests_real_comparison_full_and_batches.csv")
    comp_full = comp.loc[comp["Scope"] == "FULL_B1_B2"].set_index("Build")

    r0 = build_preentry_features(r0_raw)
    r0.to_pickle(CACHE_DIR / "r0_preentry_full.pkl")

    # Build enriched row for Freed-Slot stop B1_SIG1861
    dc_cols = [c for c in mat.columns if c.startswith("DC_") or c.startswith("Gann_")]
    fs_stop = j1.loc[j1["GlobalSignalID"] == "B1_SIG1861"].merge(
        mat[["GlobalSignalID", "Fail_M15ADX30", "Fail_M30Slope05", "Fail_DBps22"] + dc_cols],
        on="GlobalSignalID", how="left",
    )
    fs_stop = build_preentry_features(fs_stop)
    fs_stop.to_pickle(CACHE_DIR / "fs_stop_enriched.pkl")

    print("=== [1/5] Item #8: Independent & Interaction Causal Effects from Real MT5 R1/R2 & R3/R4 ===")
    pairs = [
        ("D_bps <= 22 | (M15_ADX<=30 & M30_Slope<=0.5)", "R1_M14", "R2_M14_NO_DBPS", "Adding D_bps<=22 ON TOP of M30_Slope<=0.5"),
        ("D_bps <= 22 | (M15_ADX<=30 ONLY)", "R3_S01", "R4_M15_ADX_ONLY", "Adding D_bps<=22 WITHOUT M30_Slope<=0.5"),
        ("M30_Slope <= 0.5 | (M15_ADX<=30 & D_bps<=22)", "R1_M14", "R3_S01", "Adding M30_Slope<=0.5 ON TOP of D_bps<=22"),
        ("M30_Slope <= 0.5 | (M15_ADX<=30 ONLY)", "R2_M14_NO_DBPS", "R4_M15_ADX_ONLY", "Adding M30_Slope<=0.5 WITHOUT D_bps<=22"),
        ("M15_ADX <= 30 | Baseline R0", "R4_M15_ADX_ONLY", "R0_CONTROL", "Baseline M15_ADX_AgainstOnly<=30 alone"),
        ("Full R1_M14 | Baseline R0", "R1_M14", "R0_CONTROL", "Combined 3-clause Stage 4 filter"),
    ]
    causal_rows = []
    for eff, b_with, b_base, note in pairs:
        w, b = comp_full.loc[b_with], comp_full.loc[b_base]
        causal_rows.append({
            "EffectTested": eff,
            "Build_WithClause": b_with,
            "Build_Baseline": b_base,
            "Delta_RealizedSetups": int(w["Realized_Setups"] - b["Realized_Setups"]),
            "Delta_ProfitWins": int(w["ProfitWins_GT0"] - b["ProfitWins_GT0"]),
            "Delta_Stops": int(w["STOP_Count"] - b["STOP_Count"]),
            "Delta_StopRate_pp": round(float(w["StopRate_Pct"] - b["StopRate_Pct"]), 4),
            "Delta_Step4Plus_Rate_pp": round(float(w["Step4Plus_Rate_Pct"] - b["Step4Plus_Rate_Pct"]), 3),
            "Delta_Step5_Rate_pp": round(float(w["Step5_Rate_Pct"] - b["Step5_Rate_Pct"]), 3),
            "Delta_NetProfit_USD": round(float(w["NetProfit_USD"] - b["NetProfit_USD"]), 2),
            "Delta_PF": round(float(w["ProfitFactor"] - b["ProfitFactor"]), 4),
            "Delta_CloseDT_BalDD_USD": round(float(w["Realized_CloseDT_BalanceMaxDD_USD"] - b["Realized_CloseDT_BalanceMaxDD_USD"]), 2),
            "Delta_Observed_EqDD_USD": round(float(w["Observed_MT5_EquityDD_MaxUSD"] - b["Observed_MT5_EquityDD_MaxUSD"]), 2),
            "Delta_FreedSlot_Net_USD": round(float(w["FreedSlot_Net_USD"] - b["FreedSlot_Net_USD"]), 2),
            "Interpretation": note,
        })
    causal_df = pd.DataFrame(causal_rows)
    causal_df.to_csv(RES_DIR / "03a_real_mt5_causal_effects_m30slope_dbps.csv", index=False)
    print(causal_df[["EffectTested", "Delta_RealizedSetups", "Delta_Stops", "Delta_NetProfit_USD", "Delta_PF", "Delta_Observed_EqDD_USD"]].to_string(index=False))

    # Statistical interaction tests (Fisher exact + relative risk on 2x2 ADX x Slope & 3-way with D_bps!)
    a = r0["Fail_M15ADX30"].astype(int)
    s = r0["Fail_M30Slope05"].astype(int)
    d = r0["Fail_DBps22"].astype(int)
    y = r0["IsStop"].astype(int)
    cells = [
        ("Safe_Core (ADX<=30 & Slope<=0.5 & DBps<=22)", (a == 0) & (s == 0) & (d == 0)),
        ("DBps>22 ONLY (ADX<=30 & Slope<=0.5)", (a == 0) & (s == 0) & (d == 1)),
        ("M30Slope>0.5 ONLY (ADX<=30)", (a == 0) & (s == 1)),
        ("M15ADX>30 ONLY (Slope<=0.5)", (a == 1) & (s == 0)),
        ("TOXIC_CORE (ADX>30 & Slope>0.5, all DBps)", (a == 1) & (s == 1)),
        ("TOXIC_TRIPLE (ADX>30 & Slope>0.5 & DBps>22)", (a == 1) & (s == 1) & (d == 1)),
    ]
    base_mask = (a == 0) & (s == 0) & (d == 0)
    b_st, b_ok = int(y[base_mask].sum()), int((1 - y[base_mask]).sum())
    b_rate = b_st / (b_st + b_ok)
    inter_rows = []
    for lbl, cm in cells:
        st_c = int(y[cm].sum())
        ok_c = int((1 - y[cm]).sum())
        n_c = st_c + ok_c
        rate_c = st_c / n_c if n_c else 0.0
        or_val, p_val = stats.fisher_exact([[st_c, ok_c], [b_st, b_ok]]) if lbl != cells[0][0] else (1.0, 1.0)
        inter_rows.append({
            "Zone": lbl, "Setups": n_c, "HealthyWins": int(r0.loc[cm, "IsWin"].sum()),
            "Stops": st_c, "StopRate_Pct": round(100.0 * rate_c, 3),
            "RelativeRisk_vs_SafeCore": round(rate_c / b_rate, 2) if b_rate > 0 else np.nan,
            "Fisher_OddsRatio_vs_SafeCore": round(float(or_val), 2),
            "Fisher_p_value": round(float(p_val), 6),
            "Step4Plus_Rate_Pct": round(100.0 * r0.loc[cm, "IsS4p"].mean(), 2),
            "Step5_Rate_Pct": round(100.0 * r0.loc[cm, "IsS5"].mean(), 2),
            "NetProfit_USD": round(float(r0.loc[cm, "FinalProfit"].sum()), 2),
        })
    inter_df = pd.DataFrame(inter_rows)
    inter_df.to_csv(RES_DIR / "03b_clause_interaction_logistic_analysis.csv", index=False)
    print("\n  Clause Interaction Risk Matrix (vs Safe Core):")
    print(inter_df[["Zone", "Setups", "Stops", "StopRate_Pct", "RelativeRisk_vs_SafeCore", "Fisher_p_value", "NetProfit_USD"]].to_string(index=False))

    # Item #12 explicit verification: OR(R1, R2, R3, R4) == R4!
    or_all = (mat["S4_WouldPass_R1"] | mat["S4_WouldPass_R2"] | mat["S4_WouldPass_R3"] | mat["S4_WouldPass_R4"])
    assert (or_all == mat["S4_WouldPass_R4"]).all(), "OR(R1..R4) should equal R4!"
    print("\n  [Item #12 Verified] Mathematically confirmed on all 7,637 signals: OR(R1, R2, R3, R4) === R4 (100.00% identical, REJECTED as non-novel).")

    print("\n=== [2/5] Item #9: Systematic Pre-Entry Rescue Feature Screening (B1 & B2 Consistency) ===")
    # Screen ALL 8 Item #9 feature families inside the single-clause gray zones (Zone B1 + Zone B2 = 681 trades, 7 stops!)
    gray = r0[((a == 1) & (s == 0)) | ((a == 0) & (s == 1))].copy()
    screen_specs = [
        ("DI_Direction", "ZoneB2: M15_DIAligned >= 0 (M15_ADX_Ag==0)", ((a == 0) & (s == 1) & (r0["S4_M15_ADX_AgainstOnly"] == 0.0))),
        ("DI_Direction", "ZoneB2: M15_ADX_Ag <= 15", ((a == 0) & (s == 1) & (r0["S4_M15_ADX_AgainstOnly"] <= 15.0))),
        ("DI_Direction", "ZoneB2: M15_ADX_Ag <= 20 & M30_Slope <= 1.2", ((a == 0) & (s == 1) & (r0["S4_M15_ADX_AgainstOnly"] <= 20.0) & (r0["S4_M30_ADXSlope5"] <= 1.2))),
        ("Trend_State", "ZoneB1: M15_ADX_Ag <= 38 (mild exhaustion)", ((a == 1) & (s == 0) & (r0["S4_M15_ADX_AgainstOnly"] <= 38.0))),
        ("EMA_Stack", "ZoneB1: M15_ADX_Ag <= 38 & Total_EMAs_Ag24 <= 20", ((a == 1) & (s == 0) & (r0["S4_M15_ADX_AgainstOnly"] <= 38.0) & (r0["Total_EMAs_Ag24"] <= 20))),
        ("EMA_Stack", "ZoneB1: M15_ADX_Ag <= 38 & HTF_PriceAgEMA200 <= 2", ((a == 1) & (s == 0) & (r0["S4_M15_ADX_AgainstOnly"] <= 38.0) & (r0["HTF_PriceAgEMA200_4"] <= 2))),
        ("Gann_MTF", "ZoneB1: M15_ADX_Ag <= 38 & Gann_HTF4 >= 1", ((a == 1) & (s == 0) & (r0["S4_M15_ADX_AgainstOnly"] <= 38.0) & (r0["Gann_FanAlignedCount_HTF4"] >= 1))),
        ("Gann_MTF", "ZoneB1: Gann_HTF4 >= 2", ((a == 1) & (s == 0) & (r0["Gann_FanAlignedCount_HTF4"] >= 2))),
        ("Gann_MTF", "ZoneB2: Gann_HTF4 >= 2", ((a == 0) & (s == 1) & (r0["Gann_FanAlignedCount_HTF4"] >= 2))),
        ("Divergence_Geom", "ZoneB1: DC_BestQualityScore >= 65", ((a == 1) & (s == 0) & (r0["DC_BestQualityScore"] >= 65.0))),
        ("Divergence_Geom", "ZoneB2: DC_BestQualityScore >= 65", ((a == 0) & (s == 1) & (r0["DC_BestQualityScore"] >= 65.0))),
        ("Divergence_Geom", "ZoneB1+B2: RSIDivStrength >= median", (((a == 1) ^ (s == 1)) & (r0["RSIDivStrength"] >= r0["RSIDivStrength"].median()))),
        ("MultiScale_Pivot", "ZoneB1+B2: DC_HasMidMajorOrMajor == 1", (((a == 1) ^ (s == 1)) & (r0["DC_HasMidMajorOrMajor"] == 1))),
        ("MultiScale_Pivot", "ZoneB1+B2: DC_UniqueScalesCount >= 3", (((a == 1) ^ (s == 1)) & (r0["DC_UniqueScalesCount"] >= 3))),
        ("RSI_EMA_Slope", "ZoneB1: M15_EMA20Slope_Ag <= 0.15", ((a == 1) & (s == 0) & (r0["M15_EMA20Slope_Ag"] <= 0.15))),
        ("RSI_EMA_Slope", "ZoneB2: M15_EMA20Slope_Ag <= 0.10", ((a == 0) & (s == 1) & (r0["M15_EMA20Slope_Ag"] <= 0.10))),
        ("Volatility_D", "ZoneB1+B2: D_bps <= 15.0", (((a == 1) ^ (s == 1)) & (r0["S4_PreEntry_D_bps"] <= 15.0))),
        ("Steamroller_Veto", "Inside R1: Total_EMAs_Ag24>=23 & H4_ADX_Ag>=20 & Gann_HTF4<=1 (VETO TARGET)", ((a == 0) & (s == 0) & (d == 0) & (r0["Total_EMAs_Ag24"] >= 23) & (r0["H4_ADX_Ag"] >= 20.0) & (r0["Gann_FanAlignedCount_HTF4"] <= 1))),
    ]
    scr_rows = []
    for fam, lbl, msk in screen_specs:
        sub = r0.loc[msk.fillna(False)]
        s1, s2 = sub[sub["Batch"] == "B1"], sub[sub["Batch"] == "B2"]
        scr_rows.append({
            "FeatureFamily": fam, "RescueOrVetoRule": lbl,
            "Total_N": len(sub), "Wins": int(sub["IsWin"].sum()), "Stops": int(sub["IsStop"].sum()),
            "StopRate_Pct": round(100.0 * sub["IsStop"].mean(), 3) if len(sub) else 0.0,
            "Step4Plus_Rate_Pct": round(100.0 * sub["IsS4p"].mean(), 2) if len(sub) else 0.0,
            "Step5_Rate_Pct": round(100.0 * sub["IsS5"].mean(), 2) if len(sub) else 0.0,
            "Net_USD": round(float(sub["FinalProfit"].sum()), 2),
            "B1_N": len(s1), "B1_Stops": int(s1["IsStop"].sum()), "B1_Net_USD": round(float(s1["FinalProfit"].sum()), 2),
            "B2_N": len(s2), "B2_Stops": int(s2["IsStop"].sum()), "B2_Net_USD": round(float(s2["FinalProfit"].sum()), 2),
            "BothHalves_Positive": int((s1["FinalProfit"].sum() > 0) and (s2["FinalProfit"].sum() > 0)),
        })
    scr_df = pd.DataFrame(scr_rows)
    scr_df.to_csv(RES_DIR / "03c_preentry_rescue_feature_screening_b1_b2.csv", index=False)
    print(scr_df[["FeatureFamily", "RescueOrVetoRule", "Total_N", "Stops", "Step4Plus_Rate_Pct", "Net_USD", "B1_Net_USD", "B2_Net_USD", "BothHalves_Positive"]].to_string(index=False))

    print("\n=== [3/5] Item #10: Evaluating Full Candidate Universe (Baselines + Conservative + Balanced + High Retention + 90% Stress) ===")
    # Helper closures using strictly pre-entry columns!
    def safe_r1(x):
        return (x["S4_M15_ADX_AgainstOnly"] <= 30.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["S4_PreEntry_D_bps"] <= 22.0)

    def dir_r1(x):
        # Direction-aware R1: ONLY apply M30_Slope<=0.5 when M15 DI is against trade (M15_ADX_Ag > 0)!
        return (x["S4_M15_ADX_AgainstOnly"] <= 30.0) & ((x["S4_M15_ADX_AgainstOnly"] == 0.0) | (x["S4_M30_ADXSlope5"] <= 0.5)) & (x["S4_PreEntry_D_bps"] <= 22.0)

    def steam_veto_gann(x):
        # Catches BOTH R1-surviving parabolic steamroller stops (B2_SIG3864 & Freed-Slot B1_SIG1861!)
        return (x["Total_EMAs_Ag24"] >= 23) & (x["H4_ADX_Ag"] >= 20.0) & (x["Gann_FanAlignedCount_HTF4"] <= 1)

    def steam_veto_pure_mt5(x):
        # Pure MT5 (no Gann!) steamroller veto: 23-24/24 EMAs against + H4 macro ADX>=20 against + price against all 4 HTF EMA200!
        return (x["Total_EMAs_Ag24"] >= 23) & (x["H4_ADX_Ag"] >= 20.0) & (x["HTF_PriceAgEMA200_4"] >= 3)

    candidates_spec = [
        # --- BASELINES (Stage 4 Real Backtest Equivalents on R0 Subset) ---
        ("BASE_R0", "Baseline_Stage4", "R0_CONTROL (No Stage 4 Filter)", "B_Historical_Subset_of_Real_R0", 0, False,
         "PASS ALL (T01 baseline)", lambda x: pd.Series(True, index=x.index)),
        ("BASE_R1", "Baseline_Stage4", "R1_M14 (Hard 3-Clause AND)", "B_Historical_Subset_of_Real_R0", 3, False,
         "M15_ADX_Ag<=30 & M30_Slope<=0.5 & D_bps<=22", safe_r1),
        ("BASE_R2", "Baseline_Stage4", "R2_M14_NO_DBPS", "B_Historical_Subset_of_Real_R0", 2, False,
         "M15_ADX_Ag<=30 & M30_Slope<=0.5", lambda x: (x["S4_M15_ADX_AgainstOnly"] <= 30.0) & (x["S4_M30_ADXSlope5"] <= 0.5)),
        ("BASE_R3", "Baseline_Stage4", "R3_S01 (M15_ADX + D_bps)", "B_Historical_Subset_of_Real_R0", 2, False,
         "M15_ADX_Ag<=30 & D_bps<=22", lambda x: (x["S4_M15_ADX_AgainstOnly"] <= 30.0) & (x["S4_PreEntry_D_bps"] <= 22.0)),
        ("BASE_R4", "Baseline_Stage4", "R4_M15_ADX_ONLY (=== OR(R1..R4))", "B_Historical_Subset_of_Real_R0", 1, False,
         "M15_ADX_Ag<=30 [Trivial OR(R1..R4) collapses here]", lambda x: (x["S4_M15_ADX_AgainstOnly"] <= 30.0)),

        # --- FAMILY 1: HYBRID CONSERVATIVE (Beat R1 on Healthy Trades, Net, PF, Step4/5 & Stops!) ---
        ("HC1_DirAware_R1", "Hybrid_Conservative", "HC1: Direction-Aware R1 (Zero New Params!)", "C_Rescue_Hypothesis_Requires_MT5", 3, False,
         "M15_ADX_Ag<=30 & (M15_DI_With | M30_Slope<=0.5) & D_bps<=22", dir_r1),

        ("HC2_DirAware_R1_SteamPureMT5", "Hybrid_Conservative", "HC2: Direction-Aware R1 + Pure-MT5 Steamroller Guard", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "HC1 & NOT(EMAs_Ag24>=23 & H4_ADX_Ag>=20 & HTF_PriceAgEMA200>=3)",
         lambda x: dir_r1(x) & (~steam_veto_pure_mt5(x))),

        ("HC3_DirAware_R1_SteamGann", "Hybrid_Conservative", "HC3: Direction-Aware R1 + Gann Steamroller Guard", "C_Rescue_Hypothesis_Requires_MT5", 4, True,
         "HC1 & NOT(EMAs_Ag24>=23 & H4_ADX_Ag>=20 & Gann_HTF4<=1)",
         lambda x: dir_r1(x) & (~steam_veto_gann(x))),

        ("HC4_DirAware_ExhaustEMA20_PureMT5", "Hybrid_Conservative", "HC4: DirAware R1 + Pure-MT5 Exhaustion Rescue (EMA<=20)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "HC1 | (M15_ADX_Ag<=38 & M30_Slope<=0.5 & D_bps<=22 & EMAs_Ag24<=20)",
         lambda x: dir_r1(x) | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["S4_PreEntry_D_bps"] <= 22.0) & (x["Total_EMAs_Ag24"] <= 20))),

        ("HC5_DirAware_ExhaustGann", "Hybrid_Conservative", "HC5: DirAware R1 + Gann Exhaustion Rescue (GannHTF>=1)", "C_Rescue_Hypothesis_Requires_MT5", 4, True,
         "HC1 | (M15_ADX_Ag<=38 & M30_Slope<=0.5 & D_bps<=22 & Gann_HTF4>=1)",
         lambda x: dir_r1(x) | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["S4_PreEntry_D_bps"] <= 22.0) & (x["Gann_FanAlignedCount_HTF4"] >= 1))),

        ("HC6_DirAware_ExhaustEMA20_SteamPureMT5", "Hybrid_Conservative", "HC6: Pure-MT5 Conservative Flagship (DirAware + ExhaustEMA20 + SteamGuard)", "C_Rescue_Hypothesis_Requires_MT5", 5, False,
         "(HC1 | (M15_ADX_Ag<=38 & M30_Slope<=0.5 & D_bps<=22 & EMAs_Ag24<=20)) & NOT(SteamVeto_PureMT5)",
         lambda x: (dir_r1(x) | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["S4_PreEntry_D_bps"] <= 22.0) & (x["Total_EMAs_Ag24"] <= 20))) & (~steam_veto_pure_mt5(x))),

        # --- FAMILY 2: HYBRID BALANCED (~68%-76% R0 Healthy Retention — Testing 70% Target!) ---
        ("HB1_PureMT5_Balanced_70", "Hybrid_Balanced", "HB1: Pure-MT5 Balanced 70%+ (DirAware + Exhaust38 + MildSlope20)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "(D_bps<=22) & [ (M15_ADX_Ag<=38 & M30_Slope<=0.5) | (M15_ADX_Ag==0) | (M15_ADX_Ag<=20 & M30_Slope<=1.2) ]",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (
             ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5))
             | (x["S4_M15_ADX_AgainstOnly"] == 0.0)
             | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
         )),

        ("HB2_PureMT5_Balanced_70_EMA20_Steam", "Hybrid_Balanced", "HB2: Pure-MT5 Balanced Flagship (ExhaustEMA<=20 + MildSlope + SteamGuard)", "C_Rescue_Hypothesis_Requires_MT5", 5, False,
         "(D_bps<=22) & [ dir_r1 | (M15_ADX_Ag<=38 & M30_Slope<=0.5 & EMAs_Ag24<=20) | (M15_ADX_Ag<=22 & M30_Slope<=1.2 & EMAs_Ag24<=18) ] & NOT(SteamVeto_PureMT5)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (
             dir_r1(x)
             | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["Total_EMAs_Ag24"] <= 20))
             | ((x["S4_M15_ADX_AgainstOnly"] <= 22.0) & (x["S4_M30_ADXSlope5"] <= 1.2) & (x["Total_EMAs_Ag24"] <= 18))
         ) & (~steam_veto_pure_mt5(x))),

        ("HB3_Gann_Balanced_70", "Hybrid_Balanced", "HB3: Gann-Enhanced Balanced 70%+ (DirAware + GannExhaust38 + MildSlope)", "C_Rescue_Hypothesis_Requires_MT5", 5, True,
         "(D_bps<=22) & [ dir_r1 | (M15_ADX_Ag<=38 & M30_Slope<=0.5 & Gann_HTF4>=1) | (M15_ADX_Ag<=20 & M30_Slope<=1.2) ]",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (
             dir_r1(x)
             | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["Gann_FanAlignedCount_HTF4"] >= 1))
             | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
         )),

        ("HB4_Gann_Balanced_70_Steam", "Hybrid_Balanced", "HB4: Gann-Enhanced Balanced + Steamroller Guard", "C_Rescue_Hypothesis_Requires_MT5", 5, True,
         "HB3 & NOT(SteamVeto_Gann)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (
             dir_r1(x)
             | ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5) & (x["Gann_FanAlignedCount_HTF4"] >= 1))
             | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
         ) & (~steam_veto_gann(x))),

        ("HB5_PureMT5_NoDBps_Balanced_72", "Hybrid_Balanced", "HB5: Pure-MT5 Balanced 72% (No Hard D_bps except in Toxic/HighADX)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "(D_bps<=26) & [ (M15_ADX_Ag<=38 & M30_Slope<=0.5) | (M15_ADX_Ag==0) | (M15_ADX_Ag<=20 & M30_Slope<=1.2) ]",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0) & (
             ((x["S4_M15_ADX_AgainstOnly"] <= 38.0) & (x["S4_M30_ADXSlope5"] <= 0.5))
             | (x["S4_M15_ADX_AgainstOnly"] == 0.0)
             | ((x["S4_M15_ADX_AgainstOnly"] <= 20.0) & (x["S4_M30_ADXSlope5"] <= 1.2))
         )),

        ("HB6_SmoothContinuous_Budget", "Hybrid_Balanced", "HB6: Smooth Continuous Risk Score (No Cliff Thresholds, Pure-MT5)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "D_bps<=22 & [ (M15_ADX_Ag/38.0) + max(0, (M30_Slope+0.5)/2.5)*(M15_ADX_Ag>0) <= 1.05 ]",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (
             (x["S4_M15_ADX_AgainstOnly"] / 38.0)
             + np.where(x["S4_M15_ADX_AgainstOnly"] > 0.0, np.maximum(0.0, (x["S4_M30_ADXSlope5"] + 0.5) / 2.5), 0.0)
             <= 1.05
         )),

        ("HB7_PureMT5_Balanced_75", "Hybrid_Balanced", "HB7: Pure-MT5 Balanced 75% (Block Toxic Core + Extreme Tails + D_bps<=22)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "(D_bps<=22) & NOT(M15_ADX_Ag>30 & M30_Slope>0.5) & NOT(M15_ADX_Ag>38) & NOT(M15_ADX_Ag>20 & M30_Slope>1.2)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0)
         & (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5)))
         & (x["S4_M15_ADX_AgainstOnly"] <= 38.0)
         & (~((x["S4_M15_ADX_AgainstOnly"] > 20.0) & (x["S4_M30_ADXSlope5"] > 1.2)))),

        # --- FAMILY 3: HYBRID HIGH RETENTION (~78%-85% R0 Healthy Retention — Testing 80% Target!) ---
        ("HHR1_PureMT5_BlockToxicCore_DBps22", "Hybrid_HighRetention", "HHR1: Pure-MT5 80%+ Flagship (Block Toxic Core + D_bps<=22)", "C_Rescue_Hypothesis_Requires_MT5", 3, False,
         "NOT(M15_ADX_Ag>30 & M30_Slope>0.5) & D_bps<=22",
         lambda x: (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5))) & (x["S4_PreEntry_D_bps"] <= 22.0)),

        ("HHR2_PureMT5_BlockToxicCore_DBps26_ADX40", "Hybrid_HighRetention", "HHR2: Pure-MT5 80% (Block Toxic Core + D_bps<=26 + ADX<=40)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "NOT(M15_ADX_Ag>30 & M30_Slope>0.5) & D_bps<=26 & M15_ADX_Ag<=40",
         lambda x: (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5))) & (x["S4_PreEntry_D_bps"] <= 26.0) & (x["S4_M15_ADX_AgainstOnly"] <= 40.0)),

        ("HHR3_PureMT5_BlockToxicCore_NoDBps", "Hybrid_HighRetention", "HHR3: Pure-MT5 83.5% (Block ONLY Toxic Core ADX>30 & Slope>0.5)", "C_Rescue_Hypothesis_Requires_MT5", 2, False,
         "NOT(M15_ADX_Ag>30 & M30_Slope>0.5)",
         lambda x: ~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5))),

        ("HHR4_PureMT5_80Pct_SteamGuard", "Hybrid_HighRetention", "HHR4: Pure-MT5 79% (Block Toxic Core + D_bps<=22 + SteamVeto_PureMT5)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "NOT(M15_ADX_Ag>30 & M30_Slope>0.5) & D_bps<=22 & NOT(SteamVeto_PureMT5)",
         lambda x: (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5))) & (x["S4_PreEntry_D_bps"] <= 22.0) & (~steam_veto_pure_mt5(x))),

        ("HHR5_PureMT5_80Pct_ADX38_Slope15", "Hybrid_HighRetention", "HHR5: Pure-MT5 79% (Block Toxic Core + D_bps<=26 + ADX<=38 + TailSlope)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "D_bps<=26 & NOT(M15_ADX_Ag>30 & M30_Slope>0.5) & M15_ADX_Ag<=38 & NOT(M15_ADX_Ag>20 & M30_Slope>1.5)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0)
         & (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5)))
         & (x["S4_M15_ADX_AgainstOnly"] <= 38.0)
         & (~((x["S4_M15_ADX_AgainstOnly"] > 20.0) & (x["S4_M30_ADXSlope5"] > 1.5)))),

        ("HHR6_PureMT5_84Pct_ToxicCore_Plus_EMARescue", "Hybrid_HighRetention", "HHR6: Pure-MT5 84% (Block Toxic Core EXCEPT EMAs_Ag<=14, + D_bps<=22)", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "D_bps<=22 & NOT(M15_ADX_Ag>30 & M30_Slope>0.5 & EMAs_Ag24>14)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5) & (x["Total_EMAs_Ag24"] > 14)))),

        ("HHR7_Gann_84Pct_ToxicCore_Plus_Gann3", "Hybrid_HighRetention", "HHR7: Gann 85% (Block Toxic Core EXCEPT Gann_HTF4>=3, + D_bps<=22)", "C_Rescue_Hypothesis_Requires_MT5", 4, True,
         "D_bps<=22 & NOT(M15_ADX_Ag>30 & M30_Slope>0.5 & Gann_HTF4<3)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 22.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5) & (x["Gann_FanAlignedCount_HTF4"] < 3)))),

        # --- FAMILY 4: 90% RETENTION FEASIBILITY STRESS TEST (Explicit Honest Verdict!) ---
        ("R90_Stress1_Toxic35_10", "StressTest_90Pct", "90%-Test 1: Block Extreme Toxic Core (ADX>35 & Slope>1.0) + D_bps<=26", "C_Rescue_Hypothesis_Requires_MT5", 3, False,
         "D_bps<=26 & NOT(M15_ADX_Ag>35 & M30_Slope>1.0)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 35.0) & (x["S4_M30_ADXSlope5"] > 1.0)))),

        ("R90_Stress2_Toxic32_06_EMA18", "StressTest_90Pct", "90%-Test 2: Block Toxic Core ONLY When EMAs_Ag24>=18 + D_bps<=26", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "D_bps<=26 & NOT(M15_ADX_Ag>32 & M30_Slope>0.6 & EMAs_Ag24>=18)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 32.0) & (x["S4_M30_ADXSlope5"] > 0.6) & (x["Total_EMAs_Ag24"] >= 18)))),

        ("R90_Stress3_Toxic30_05_EMA20", "StressTest_90Pct", "90%-Test 3: Block Toxic Core ONLY When EMAs_Ag24>=20 + D_bps<=26", "C_Rescue_Hypothesis_Requires_MT5", 4, False,
         "D_bps<=26 & NOT(M15_ADX_Ag>30 & M30_Slope>0.5 & EMAs_Ag24>=20)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5) & (x["Total_EMAs_Ag24"] >= 20)))),

        ("R90_Stress4_Toxic30_05_Gann01", "StressTest_90Pct", "90%-Test 4: Block Toxic Core ONLY When Gann_HTF4<=1 + D_bps<=26", "C_Rescue_Hypothesis_Requires_MT5", 4, True,
         "D_bps<=26 & NOT(M15_ADX_Ag>30 & M30_Slope>0.5 & Gann_HTF4<=1)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 30.0) & (x["S4_M30_ADXSlope5"] > 0.5) & (x["Gann_FanAlignedCount_HTF4"] <= 1)))),

        ("R90_Stress5_True90Pct_ExtremeCore38_10", "StressTest_90Pct", "90%-Test 5 (>=90%): Block Extreme Core (ADX>38 & Slope>1.0) + D_bps<=26", "C_Rescue_Hypothesis_Requires_MT5", 3, False,
         "D_bps<=26 & NOT(M15_ADX_Ag>38 & M30_Slope>1.0)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 26.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 38.0) & (x["S4_M30_ADXSlope5"] > 1.0)))),

        ("R90_Stress6_True92Pct_ExtremeCore35_12_NoDBps", "StressTest_90Pct", "90%-Test 6: Block Extreme Core (ADX>35 & Slope>1.2) + D_bps<=30", "C_Rescue_Hypothesis_Requires_MT5", 3, False,
         "D_bps<=30 & NOT(M15_ADX_Ag>35 & M30_Slope>1.2)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 30.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 35.0) & (x["S4_M30_ADXSlope5"] > 1.2)))),

        ("R90_Stress7_True93Pct_UltraLight", "StressTest_90Pct", "90%-Test 7 (>=90%): Block Ultra-Extreme Core (ADX>40 & Slope>1.2) + D_bps<=35", "C_Rescue_Hypothesis_Requires_MT5", 3, False,
         "D_bps<=35 & NOT(M15_ADX_Ag>40 & M30_Slope>1.2)",
         lambda x: (x["S4_PreEntry_D_bps"] <= 35.0) & (~((x["S4_M15_ADX_AgainstOnly"] > 40.0) & (x["S4_M30_ADXSlope5"] > 1.2)))),
    ]

    cand_rows = [eval_subset(r0, fs_stop, *spec) for spec in candidates_spec]
    cand_df = pd.DataFrame(cand_rows)
    cand_df.to_csv(OUT_ROOT / "FAM_Adaptive_Hybrid_Filter_Candidates.csv", index=False)

    print("\n  ALL 25 EVALUATED CANDIDATES (R0 Subset Benchmark + B1/B2 Consistency):")
    show_c = [
        "CandidateID", "Family", "R0_HealthyRetention_Pct", "R0_Stops_of25", "StopRate_Pct",
        "FreedSlot_Stop_B1_SIG1861_Blocked", "Step4Plus_Rate_Pct", "Step5_Rate_Pct",
        "NetProfit_USD", "ProfitFactor", "CloseDT_BalMaxDD_USD", "B1_Net_USD", "B2_Net_USD",
    ]
    print(cand_df[show_c].to_string(index=False))

    print("\n=== [4/5] Computing Multi-Objective Pareto Frontier (Deliverable #6) ===")
    # 5 objectives (maximize HealthyRetention, minimize Stops, minimize Step4+ Rate, maximize NetProfit, minimize CloseDT_BalMaxDD)
    objs = np.column_stack([
        -cand_df["R0_HealthyRetention_Pct"].to_numpy(float),
        cand_df["R0_Stops_of25"].to_numpy(float),
        cand_df["Step4Plus_Rate_Pct"].to_numpy(float),
        -cand_df["NetProfit_USD"].to_numpy(float),
        cand_df["CloseDT_BalMaxDD_USD"].to_numpy(float),
    ])
    is_pareto = np.ones(len(cand_df), dtype=bool)
    for i in range(len(cand_df)):
        for j in range(len(cand_df)):
            if i == j:
                continue
            if np.all(objs[j] <= objs[i]) and np.any(objs[j] < objs[i]):
                is_pareto[i] = False
                break
    cand_df["IsParetoOptimal_5Obj"] = is_pareto.astype(int)
    cand_df.to_csv(OUT_ROOT / "FAM_Adaptive_Hybrid_Filter_Candidates.csv", index=False)

    # Also compute clean 3-objective Pareto (HealthyRetention ↑, Stops ↓, NetProfit ↑) for crisp trade-off clarity!
    objs3 = np.column_stack([
        -cand_df["R0_HealthyRetention_Pct"].to_numpy(float),
        cand_df["R0_Stops_of25"].to_numpy(float),
        -cand_df["NetProfit_USD"].to_numpy(float),
    ])
    is_p3 = np.ones(len(cand_df), dtype=bool)
    for i in range(len(cand_df)):
        for j in range(len(cand_df)):
            if i == j:
                continue
            if np.all(objs3[j] <= objs3[i]) and np.any(objs3[j] < objs3[i]):
                is_p3[i] = False
                break
    cand_df["IsParetoOptimal_3Obj"] = is_p3.astype(int)
    cand_df.to_csv(OUT_ROOT / "FAM_Adaptive_Hybrid_Filter_Candidates.csv", index=False)

    pareto_df = cand_df.loc[cand_df["IsParetoOptimal_5Obj"] == 1].sort_values("R0_HealthyRetention_Pct").reset_index(drop=True)
    pareto_df.to_csv(OUT_ROOT / "FAM_Pareto_Frontier.csv", index=False)
    print(f"  Pareto Frontier (5-obj): {len(pareto_df)} non-dominated candidates (3-obj: {int(is_p3.sum())})")
    print(pareto_df[["CandidateID", "R0_HealthyRetention_Pct", "R0_Stops_of25", "Step4Plus_Rate_Pct", "Step5_Rate_Pct", "NetProfit_USD", "ProfitFactor", "CloseDT_BalMaxDD_USD", "IsParetoOptimal_3Obj"]].to_string(index=False))

    # Explicit 70% / 80% / 90% Retention Target Feasibility Table (Item #10)
    feas_rows = []
    for target in (70.0, 80.0, 90.0):
        elig = cand_df[(cand_df["CandidateID"] != "BASE_R0") & (cand_df["R0_HealthyRetention_Pct"] >= target)]
        best = elig.sort_values(["R0_Stops_of25", "NetProfit_USD"], ascending=[True, False]).iloc[0] if len(elig) else None
        if best is not None:
            stops_b = int(best["R0_Stops_of25"])
            pf_b = float(best["ProfitFactor"])
            dd_b = float(best["CloseDT_BalMaxDD_USD"])
            supported = (
                "SUPPORTED_STRONGLY" if (stops_b <= 6 and pf_b >= 2.2 and best["BothHalves_Profitable"] == 1)
                else ("PARTIALLY_SUPPORTED_WITH_RISK_TRADEOFF" if (stops_b <= 10 and pf_b >= 1.6 and best["BothHalves_Profitable"] == 1)
                      else "NOT_SUPPORTED_WITHOUT_EXCESSIVE_STOP_RISK")
            )
            feas_rows.append({
                "RetentionTarget_Pct": target,
                "FeasibilityVerdict": supported,
                "BestCandidateID": best["CandidateID"],
                "Achieved_HealthyRetention_Pct": best["R0_HealthyRetention_Pct"],
                "R0_Stops_of25": stops_b,
                "StopReduction_vs_R0_Pct": round(100.0 * (25 - stops_b) / 25.0, 1),
                "Step4Plus_Rate_Pct": best["Step4Plus_Rate_Pct"],
                "Step5_Rate_Pct": best["Step5_Rate_Pct"],
                "NetProfit_USD": best["NetProfit_USD"],
                "ProfitFactor": pf_b,
                "CloseDT_BalMaxDD_USD": dd_b,
                "B1_Net_USD": best["B1_Net_USD"],
                "B2_Net_USD": best["B2_Net_USD"],
            })
    feas_df = pd.DataFrame(feas_rows)
    feas_df.to_csv(RES_DIR / "03d_retention_targets_70_80_90_feasibility.csv", index=False)
    print("\n  70% / 80% / 90% Healthy-Trade Retention Feasibility Verdict:")
    print(feas_df.to_string(index=False))

    print("\n=== [5/5] Item #11: Structural Pre-Entry Audit of T01 RSI-Rejected Signals (ZERO Fabricated Outcomes!) ===")
    t01 = mat.loc[mat["ObservedOutcomeStatus"] == "NEVER_EXECUTED_T01_RSI_REJECTED"].copy()
    r0_acc = mat.loc[mat["ObservedOutcomeStatus"] == "R0_REALIZED"].copy()
    t01_cutoff = float(r0_acc["RSI_M5_Slope5"].max())
    # Evaluate purely PRE-ENTRY Stage 4 / Hybrid gate pass rates on T01-rejected signals (ZERO trade outcomes fabricated!)
    t01_pass_r1 = (t01["S4_M15_ADX_AgainstOnly"] <= 30.0) & (t01["S4_M30_ADXSlope5"] <= 0.5) & (t01["S4_PreEntry_D_bps"] <= 22.0)
    t01_pass_dir_r1 = (t01["S4_M15_ADX_AgainstOnly"] <= 30.0) & ((t01["S4_M15_ADX_AgainstOnly"] == 0.0) | (t01["S4_M30_ADXSlope5"] <= 0.5)) & (t01["S4_PreEntry_D_bps"] <= 22.0)
    t01_pass_hb1 = (t01["S4_PreEntry_D_bps"] <= 22.0) & (
        ((t01["S4_M15_ADX_AgainstOnly"] <= 38.0) & (t01["S4_M30_ADXSlope5"] <= 0.5))
        | (t01["S4_M15_ADX_AgainstOnly"] == 0.0)
        | ((t01["S4_M15_ADX_AgainstOnly"] <= 20.0) & (t01["S4_M30_ADXSlope5"] <= 1.2))
    )
    t01_pass_hhr1 = (~((t01["S4_M15_ADX_AgainstOnly"] > 30.0) & (t01["S4_M30_ADXSlope5"] > 0.5))) & (t01["S4_PreEntry_D_bps"] <= 22.0)

    buckets = [
        ("ALL_T01_Rejected (RSI_M5_Slope5 > -1.32)", pd.Series(True, index=t01.index)),
        ("NearBoundary_Strict (-1.32 < Slope <= -0.80)", (t01["RSI_M5_Slope5"] <= -0.80)),
        ("NearBoundary_Moderate (-0.80 < Slope <= 0.00)", (t01["RSI_M5_Slope5"] > -0.80) & (t01["RSI_M5_Slope5"] <= 0.0)),
        ("Positive_RSI_Slope (Slope > 0.00)", (t01["RSI_M5_Slope5"] > 0.0)),
        ("T01_Rejected & High_Gann_HTF4>=3 & MultiScale>=3", (t01["Gann_FanAlignedCount_HTF4"] >= 3) & (t01["DC_UniqueScalesCount"] >= 3)),
    ]
    t01_rows = []
    for bl, bm in buckets:
        sub = t01.loc[bm]
        t01_rows.append({
            "T01_Subgroup": bl,
            "SignalCount": len(sub),
            "Pct_of_All_T01_Rejected": round(100.0 * len(sub) / len(t01), 2),
            "Observed_MT5_TradeOutcomes": 0,
            "Fabricated_Outcomes": 0,
            "PreEntry_Pass_R1_Count": int(t01_pass_r1.loc[bm].sum()),
            "PreEntry_Pass_R1_Pct": round(100.0 * t01_pass_r1.loc[bm].mean(), 2) if len(sub) else 0.0,
            "PreEntry_Pass_DirR1_Count": int(t01_pass_dir_r1.loc[bm].sum()),
            "PreEntry_Pass_HB1_Count": int(t01_pass_hb1.loc[bm].sum()),
            "PreEntry_Pass_HHR1_Count": int(t01_pass_hhr1.loc[bm].sum()),
            "Median_M15_ADX_Ag": round(float(sub["S4_M15_ADX_AgainstOnly"].median()), 2) if len(sub) else np.nan,
            "Median_M30_Slope": round(float(sub["S4_M30_ADXSlope5"].median()), 3) if len(sub) else np.nan,
            "Median_D_bps": round(float(sub["S4_PreEntry_D_bps"].median()), 2) if len(sub) else np.nan,
            "EpistemicStatus": "D_HYPOTHESIS_REQUIRES_DEDICATED_MT5_BACKTEST_NO_OUTCOME_DATA",
        })
    t01_df = pd.DataFrame(t01_rows)
    t01_df.to_csv(RES_DIR / "03e_t01_rsi_rejected_structural_audit.csv", index=False)
    print(f"  Observed R0_REALIZED max RSI_M5_Slope5 = {t01_cutoff:.4f} (T01 cutoff ~ -1.32)")
    print(t01_df[["T01_Subgroup", "SignalCount", "Observed_MT5_TradeOutcomes", "PreEntry_Pass_R1_Count", "PreEntry_Pass_HB1_Count", "PreEntry_Pass_HHR1_Count"]].to_string(index=False))

    print("\nSCRIPT 03 COMPLETED SUCCESSFULLY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
